---
titulo: Ficha de repo · knadh/listmonk
fecha: 2026-11-22
---

# listmonk (knadh/listmonk)

Revisado: clon superficial, commit `e735e0b` (14 nov 2026), versión de migraciones hasta v7.0.0. Solo lectura, no se ha ejecutado nada. Alcance pedido: formato de importación de suscriptores (CSV/API), segmentación y atributos. Todo lo demás (campañas, bounces, SMTP, plantillas, roles) queda fuera y va como «sin comprobar».

## 1. Qué hace de verdad (frente a lo que promete)

- Promete: «gestor de newsletters y listas, self-hosted, un solo binario, con PostgreSQL». Es cierto: backend Go, frontend Vue/Buefy, todo el estado en Postgres.
- Es un **CRM de email mínimo**, no un CRM de leads: una tabla de suscriptores (email único, nombre, JSON libre de atributos, estado) y listas con membresía. No hay empresas, teléfonos, direcciones, pipeline ni deduplicación por nada que no sea el email.
- Lo valioso para nosotros: (a) importador CSV muy sencillo y robusto, (b) segmentación escribiendo SQL parcial sobre el JSON `attribs`, (c) el modelo «membresía por lista con estado propio» separado del estado global de la persona.
- Lo que NO hace: no valida que el email exista (solo sintaxis), no enriquece, no puntúa, no fusiona por nombre/teléfono/dominio, no decide canal. Solo email.

## 2. Licencia, actividad y madurez

- Licencia **AGPL v3** (README y `LICENSE`). Consecuencia: copiar código a un producto distribuido o servido arrastra AGPL. Copiar ideas y formatos es libre; copiar ficheros no. Para cazaleads: reescribir, no pegar.
- Actividad: último commit del clon 14-nov-2026; migraciones hasta v7.0.0 (`internal/migrations`). Proyecto de Zerodha, mantenedor principal activo. Estrellas/issues: sin comprobar (no he consultado la API de GitHub).
- Madurez: alta. Tiene tests (`tests/`), API documentada (`docs/docs/content/apis/`, swagger), i18n, roles y permisos.
- Stack: Go + Postgres. `go.mod` de ~62 líneas. Instalar exige Postgres: contradice nuestro «cero dependencias», así que se usa como inspiración, no como dependencia.

## 3. Fuentes de datos y cómo las consulta

No consulta fuentes externas. Sus «fuentes» de entrada son:

**a) Importación CSV masiva** (`internal/subimporter/importer.go`, `cmd/import.go`)
- `POST /api/import/subscribers`, multipart: campo `params` (JSON en texto) + campo `file` (CSV o ZIP con CSVs).
- `params`: `mode` (`subscribe` | `blocklist`), `delim` (un carácter, p. ej. `,`), `lists` (ids), `overwrite` (bool), y según la doc de ejemplo `subscription_status` (`confirmed`...). En código hay además `overwrite_userinfo` y `overwrite_subscription_status`; si `overwrite=true` activa ambos.
- Auth del API: HTTP Basic `api_user:token`.
- Progreso: `GET /api/import/subscribers` (`name,total,imported,status`) y `GET /api/import/subscribers/logs` (texto). Parar: `DELETE /api/import/subscribers`. Solo hay **una importación a la vez** (`ErrIsImporting`).

**b) Alta individual por API**: `POST /api/subscribers` con `email` (obl.), `name` (obl. según doc), `status` (`enabled`|`blocklisted`), `lists` (ids), `attribs` (JSON), `preconfirm_subscriptions`.

**c) Formulario público**: `POST /api/public/subscription` (fuera de alcance, sin leer en detalle).

**Cabeceras CSV reconocidas** (mapa `csvHeaders`): solo `email`, `name`, `attributes`. Cualquier otra columna se ignora con un log («ignoring unknown header»). Se limpian caracteres no ASCII de la cabecera (BOM) y espacios. El orden de columnas es libre porque se mapea por índice.

**Consulta/segmentación**: `GET /api/subscribers` con parámetros `query` (expresión SQL), `list_id` (repetible), `subscription_status`, `order_by` (name, status, created_at, updated_at), `order`, `page`, `per_page` (o `all`). Ejemplo de la doc:
`query=subscribers.name LIKE 'Test%' AND subscribers.attribs->>'city' = 'Bengaluru'`.

## 4. Lógica central (con detalle para reescribirla)

### 4.1 Importador CSV (`LoadCSV`)
1. Cuenta líneas (sin distinguir en blanco); `total = líneas - 1`. Fichero vacío → error.
2. Lee cabecera con `csv.Reader` y delimitador configurable. Si no hay columna `email` → aborta con «'email' column not found».
3. Por cada fila:
   - Comprueba parada (`stop`).
   - Fila con `ErrFieldCount` o menos columnas que cabeceras conocidas → **se salta y lo apunta al log** (no aborta todo).
   - Valores con UTF-8 inválido o carácter NUL → fila saltada.
   - `ValidateFields`: email máx. 1000 caracteres; `SanitizeEmail`; se guarda en minúsculas.
   - `attributes`: si trae texto se hace `json.Unmarshal`; si falla, **no se salta la fila**, solo se ignoran los atributos y se loguea.
4. Las filas válidas van a una cola (`subQueue`) y se insertan en lote con una sentencia preparada por fila (`upsert-subscriber`); el estado final queda `failed=false` solo si se llegó al final.
5. ZIP: `ExtractZIP(src, maxCSVs)` descomprime a un directorio temporal y procesa varios CSV (límite de CSVs; valor exacto sin comprobar).

### 4.2 Validación de email (`internal/utils`)
```
s = lower(trim(s)); em = mail.ParseAddress(s); válido solo si em.Address == s
```
Es decir: rechaza «Nombre <a@b.com>» (solo dirección desnuda). Solo sintaxis RFC, ni MX ni existencia.

### 4.3 Lista de permitidos/bloqueados de dominio
- `SanitizeEmail` del importador: si hay **allowlist**, el dominio debe estar en ella y la blocklist ni se mira; si no, se aplica blocklist.
- Comodines: una entrada `*.dominio.com` se guarda también como `dominio.com`; para un email con subdominio se sustituye la primera etiqueta por `*` y se busca (`checkInList`).

### 4.4 Nombre por defecto
Si falta `name`: parte local del email en minúsculas, puntos → espacios, cada palabra en Title Case. `juan.perez@x.es` → «Juan Perez». Idea reutilizable (con cuidado: en cazaleads un nombre inventado de un buzón genérico como `info@` sería ruido).

### 4.5 Upsert (queries/subscribers.sql, `upsert-subscriber`)
```sql
INSERT INTO subscribers (uuid,email,name,attribs,status) VALUES($1,$2,$3,$4,'enabled')
ON CONFLICT (email) DO UPDATE SET
  name   = CASE WHEN $7 THEN $3 ELSE s.name END,
  attribs= CASE WHEN $7 THEN $4 ELSE s.attribs END,
  updated_at = NOW()
```
- Clave de dedup: `email` (índice único sobre `LOWER(email)`).
- Si `overwrite` es falso, el existente **no se toca** (ni nombre ni atributos). Si es verdadero, los atributos se **reemplazan enteros**, no se fusionan: pérdida de datos si no se tiene cuidado. (Dato clave: nosotros debemos fusionar campo a campo.)
- Membresía: `subscriber_lists` con `ON CONFLICT (subscriber_id,list_id)`; el estado de suscripción solo cambia si `$8` (overwrite de estado). Si la persona está `blocklisted`, la suscripción se fuerza a `unsubscribed`.
- Modo `blocklist`: `upsert-blocklist-subscriber` crea o marca `blocklisted` y pone todas sus suscripciones a `unsubscribed`.

### 4.6 Segmentación por SQL parcial
- La consulta que escribe la persona se inyecta literalmente en `%query%` dentro de:
```sql
SELECT DISTINCT subscribers.* FROM subscribers
  LEFT JOIN subscriber_lists ON (... lista opcional ...)
  WHERE (CARDINALITY($1)=0 OR subscriber_lists.list_id = ANY($1))
    AND ($6='' OR subscribers.status=$6::subscriber_status)
    AND (CASE WHEN $3!='' THEN name ~* ('***=' || $3) OR email ~* ('***=' || $3) ELSE TRUE END)
    AND (%query%)
  ORDER BY %order% OFFSET $4 LIMIT ...
```
- Defensas observadas: `sanitizeSQLExp` solo recorta espacios y un `;` final; se ejecuta en **transacción de solo lectura** (`ReadOnly: true`); `validateQueryTables` hace `EXPLAIN (FORMAT JSON)` y recorre el plan para rechazar cualquier tabla fuera de una lista permitida (`subscribers`, `subscriber_lists`, otras en `core/subscribers.go` línea ~29, resto sin comprobar).
- Búsqueda de texto libre: regex insensible `~*` sobre nombre y email.
- Acciones masivas por consulta: `blocklist-subscribers-by-query`, `delete-subscribers-by-query`, y modificación de listas por consulta, con modo «dry-run» (`query-subscribers-template`, `LIMIT 1` si dry-run) para validar antes.
- Ejemplos de la doc: `subscribers.attribs->>'city' = 'X' AND (subscribers.attribs->>'projects')::INT > 3`; JSON anidado `attribs->'stack'->'languages' ? 'python'`; «vio la campaña»: `EXISTS(SELECT 1 FROM campaign_views WHERE ...)`.

### 4.7 Cómo lo reescribiríamos sin Postgres
Segmentación como pequeño lenguaje de filtros sobre un JSON/SQLite: `campo operador valor` con AND/OR, campos anidados con punto (`attribs.ciudad`), operadores `= != > < contiene en existe`. Sin SQL libre (evita inyección y dependencias).

## 5. Prompts literales

No hay prompts: listmonk no usa IA (sin comprobar a fondo en `cmd/` e `internal/`, pero ni README ni docs ni nombres de paquetes mencionan LLM). Nada que citar.

## 6. Modelo de datos (`schema.sql`)

**subscribers**: `id`, `uuid` (único), `email` (único, índice sobre `LOWER(email)`), `name` (obligatorio), `attribs` JSONB (default `{}`), `status` enum (`enabled`, `disabled`, `blocklisted`), `created_at`, `updated_at`. Índices por status, created_at, updated_at.

**lists**: `id`, `uuid`, `name`, `type` (`public`, `private`, `temporary`), `optin` (`single`, `double`), `status` (`active`, `archived`), `tags` (varchar[100]), `description`, fechas.

**subscriber_lists** (PK `subscriber_id,list_id`): `meta` JSONB, `status` (`unconfirmed`, `confirmed`, `unsubscribed`), fechas. Dos niveles de estado: de la persona (global) y de la suscripción (por lista).

Otras tablas (campaigns, templates, bounces, links, users, roles, sessions...) fuera de alcance. Estados de campaña: `draft, running, scheduled, paused, cancelled, finished`.

**Atributos (`attribs`)**: JSON libre y anidado (cadenas, números, booleanos, listas, objetos). Ejemplo de la doc: `{"city":"...","likes_tea":true,"spoken_languages":[...],"projects":3,"stack":{...}}`. Se usan en plantillas y en la segmentación.

## 7. Qué necesita de pago y alternativa gratis

- Software gratis (AGPL). Necesita Postgres, un servidor y un SMTP para enviar (el envío real es de pago o con cuota gratis según proveedor: sin comprobar).
- Para cazaleads nada de esto es necesario: no enviamos. Alternativa gratis: CSV + SQLite/JSON en Python estándar (`csv`, `json`, `sqlite3`).

## 8. Ideas que merece la pena llevarnos

1. **CSV de entrada mínimo y tolerante**: columnas reconocidas por nombre (orden libre), BOM limpiado, columnas desconocidas ignoradas con aviso, una fila mala se salta y se registra, nunca aborta el lote. Para cazaleads: `email,nombre,telefono,web,direccion,...` + una columna `atributos` JSON.
2. **Columna `atributos` en JSON** para todo lo que no sea campo fijo (canal preferido, distancia, fuente, notas). Si el JSON está roto, se importa la fila igual sin atributos y se avisa.
3. **Clave única normalizada** (`lower(trim)`): para nosotros sería una clave compuesta (teléfono normalizado, dominio web, email, nombre+dirección) en vez de solo email.
4. **Overwrite explícito, y mejor fusionando**: listmonk reemplaza atributos enteros; nosotros debemos fusionar por campo y guardar de qué fuente vino cada dato.
5. **Doble nivel de estado**: estado de la persona/negocio (activo, bloqueado) y estado por campaña/ruta (pendiente, visitado, contestó). Un «no me llames» global anula todo lo demás (igual que blocklisted fuerza unsubscribed).
6. **Blocklist/allowlist de dominios con comodín** (`*.dominio.com`): útil para excluir cadenas, portales y directorios, y para no contactar competidores o clientes ya existentes.
7. **Dry-run antes de acciones masivas** y consultas en solo lectura: toda acción sobre un segmento muestra primero el recuento.
8. **Log de importación legible** con línea y motivo por fila rechazada, más contadores `total/imported/status`.

## 9. Trampas y lo que NO copiar

- **SQL libre del usuario** (`%query%` por sustitución de texto): la seguridad depende de transacción de solo lectura + EXPLAIN. Es potente pero frágil; no copiarlo. Mejor mini-filtros estructurados.
- **Solo email**: listmonk descarta todo lo que no sea correo. Un negocio sin email (la mayoría de pymes en España) quedaría fuera. No heredar esa clave única.
- **Overwrite que pisa atributos enteros**: pierde datos.
- **Validación solo sintáctica**: `info@`, `admin@` y cuentas genéricas pasan; ni MX ni existencia. Tampoco hay noción de email personal vs genérico.
- **Una sola importación a la vez** y dependencia de Postgres: no aplicable a Python estándar.
- **Nombre inventado desde el email**: aceptable en newsletters, malo en prospección personalizada.
- **AGPL**: no pegar código; reescribir.
- **Cumplimiento (RGPD/LSSI en España)**: listmonk modela consentimiento (opt-in simple/doble, estados `unconfirmed/confirmed/unsubscribed`) porque está pensado para quien ya tiene permiso. Una lista fría de leads no lo tiene; cazaleads no envía, pero debe dejar claro en la ruta que el contacto en frío por email exige base legal. Sin comprobar el detalle legal aquí.
- Sin comprobar: swagger completo, plantillas, bounces, límites de tamaño del CSV, valor exacto de `maxCSVs`, lista completa de tablas permitidas, número de estrellas e issues.

## Archivos de referencia clave (en el clon)
`internal/subimporter/importer.go` · `queries/subscribers.sql` · `schema.sql` · `internal/core/subscribers.go` · `internal/utils` (SanitizeEmail) · `docs/docs/content/querying-and-segmentation.md` · `docs/docs/content/apis/import.md` y `subscribers.md`.
