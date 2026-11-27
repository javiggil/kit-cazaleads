---
titulo: Ficha de repo · reacherhq/check-if-email-exists
fecha: 2026-11-22
---

# reacherhq/check-if-email-exists

Repo clonado superficial (`--depth 1`) en el scratchpad de la sesión, commit `906dc8a` (20-nov-2026). Solo lectura: no se ha instalado ni ejecutado nada del repo. Pruebas hechas: 1 GET a `api.github.com/repos/reacherhq/check-if-email-exists`, 2 consultas `dig MX` (example.com y gmail.com) y 1 conexión TCP al puerto 25 de un MX público de Google desde este Mac (solo leer el banner `220` y cerrar; sin enviar comandos). Los ejemplos de correos son anonimizados.

El carrusel lo vende como «verificar email sin enviar». Es exacto: conecta al servidor de correo del dominio y le pregunta si acepta al destinatario, sin mandar ningún mensaje.

## 1. Qué hace de verdad (frente a lo que promete)

**Promete:** «Check if an email address exists without sending any email». Cumple, con tres matices importantes.

1. **El truco es SMTP, no magia.** Resuelve el MX del dominio, abre una conexión TCP al puerto 25 del servidor de correo, hace `EHLO` → `MAIL FROM:<remitente>` → `RCPT TO:<destino>` y lee el código de respuesta. Si responde 250 al `RCPT TO`, el buzón «existe»; si responde 550 con texto tipo «user unknown», no existe. Cierra con `QUIT` sin llegar a `DATA`: no se envía nada.
2. **Es probabilístico, no una verdad.** Los grandes proveedores (Gmail, Microsoft 365, Yahoo) y las pasarelas antispam (Proofpoint, Mimecast) o aceptan todo, o bloquean IPs que sondean, o responden con retraso. Por eso el resultado es una de cuatro etiquetas (`safe`, `risky`, `invalid`, `unknown`), y `unknown` es frecuente.
3. **El hueco real es el puerto 25 saliente.** El propio repo avisa (`docs/self-hosting/install.md`): «Many ISPs and cloud providers block outgoing requests on port 25». Para volumen serio recomiendan proxies SOCKS5 (de pago, su afiliado proxy25.com). En esta máquina el 25 saliente hacia Google estaba abierto (banner `220 ... ESMTP` recibido); eso depende de cada red, **sin comprobar** que valga para el Mac de un usuario cualquiera ni para wifi doméstica de otro operador.

Lo que no hace aunque el README lo sugiera: Gmail ya no se puede verificar por HTTP (el método `check_gmail_via_api` está marcado `#[deprecated]` y con el test `#[ignore]`: «Google has patched the vulnerability»). La comprobación Microsoft 365 por OneDrive existe en el código pero tiene `#[allow(dead_code)]` (no se usa en la cascada). Honeypots y «free provider» figuran como 🔜 en el README.

Lo que sí añade más allá del SMTP: sintaxis, MX, desechable (lista), rol (lista), proveedor gratuito/B2C (lista), Gravatar y Have I Been Pwned (opcional), detección de catch-all, buzón lleno, cuenta deshabilitada.

Es un **verificador de un correo cada vez**, no una herramienta de leads: no busca correos, no los puntúa por negocio, no sabe de contactos.

## 2. Licencia, actividad y madurez

- **Licencia: MIT** (`LICENSE.md`, API de GitHub: `mit`). Cambio reciente: el CHANGELOG 0.11.9 (9-oct-2026) dice «Switch to the MIT license and remove the Commercial License Trial». Antes era AGPL/comercial, así que **ojo con versiones antiguas** que hayan copiado código. Con MIT se pueden copiar listas y lógica citando la licencia, pero para cazaleads conviene reescribirlo en Python propio y dejar una nota de atribución.
- **Actividad (API de GitHub, 22-nov-2026):** ~10.500 estrellas, ~800 forks, 62 issues abiertos, creado el 25-abr-2017, último push 20-nov-2026, no archivado. Versión del CHANGELOG: 0.11.11 (30-oct-2026). Se corrigen respuestas de servidores concretos casi cada semana (gmx, comcast, Microsoft `mx.microsoft`, greylisting, null MX): mantenimiento vivo.
- **Madurez:** alta. Rust, workspace con `core` (librería), `cli`, `backend` (HTTP con warp, cola RabbitMQ opcional, Postgres opcional), `sqs`. Se vende como SaaS (reacher.email, no2bounce.com), el repo es la versión abierta. Hay tests unitarios con mensajes reales de servidores, que son el verdadero tesoro del repo.
- **Rol para cazaleads:** repo de referencia de **lógica y de cadenas de error reales**; no se usa como dependencia (es Rust, cazaleads es Python estándar).

## 3. Fuentes de datos y cómo las consulta

| Fuente | Cómo | Dónde en el repo |
|---|---|---|
| **DNS MX** del dominio | Resolver del sistema (`hickory-resolver`, `read_system_conf`): `mx_lookup(dominio)`; luego `lookup_ip` de cada host MX | `core/src/mx/mod.rs` |
| **SMTP del MX de menor prioridad** | TCP a `host:25` (configurable, p. ej. 587 o por SOCKS5); `EHLO`, `MAIL FROM`, `RCPT TO` x2 (uno inventado, uno real), `QUIT`; `pipelining(false)` | `core/src/smtp/connect.rs` |
| **Lista de desechables** | Crate `mailchecker` (`mailchecker::is_valid`); no se pide a ningún servidor | `core/src/syntax/mod.rs`, `core/src/misc/mod.rs` |
| **Lista de roles** | Fichero incluido `core/src/misc/roles.txt` (944 líneas; muestra: `abuse`, `accounts`, `admin`...) | `misc/mod.rs` |
| **Lista de proveedores gratuitos (B2C)** | Fichero incluido `core/src/misc/b2c.txt` (96.639 líneas) | `misc/mod.rs` |
| **Gravatar** (opcional) | `GET https://www.gravatar.com/avatar/<md5(correo)>?d=404`; 200 = hay avatar, 404 = no | `core/src/misc/gravatar.rs` |
| **Have I Been Pwned** (opcional, de pago) | `GET https://haveibeenpwned.com/api/v3/breachedaccount/<correo>?truncateResponse=false`, cabeceras `User-Agent: reacher` y `hibp-api-key: <clave>`; 200 con lista = comprometido, 404 = no | `core/src/haveibeenpwned.rs` |
| **Yahoo por HTTP** | Formulario de alta: ver abajo | `core/src/smtp/yahoo/api.rs` |
| **Hotmail/Outlook personal, headless** | Navegador con WebDriver en `https://account.live.com/password/reset` | `core/src/smtp/outlook/headless.rs` |
| **Microsoft 365 por OneDrive** (código muerto) | `HEAD https://<tenant>-my.sharepoint.com/personal/<usuario con . -> _>_<dominio con . -> _>/_layouts/15/onedrive.aspx`; 403 = existe, otra cosa = ambiguo | `core/src/smtp/outlook/microsoft365.rs` |
| **Gmail por HTTP** (obsoleto) | `HEAD https://mail.google.com/mail/gxlu?email=<correo>`, existe si la respuesta trae `Set-Cookie` | `core/src/smtp/gmail.rs` (deprecado, parcheado por Google) |

Detalles de las dos rutas HTTP/navegador, por si se quisieran replicar (alta fragilidad, **sin comprobar** que sigan funcionando hoy):

**Yahoo (`yahoo/api.rs`):**
1. `GET https://login.yahoo.com/account/create?lang=en-US&src=ym&done=https%3A%2F%2Fmail.yahoo.com%2F&specId=yidregsimplified` con un `User-Agent` de Chrome. Del `Set-Cookie` se exige la cookie `AS` (sin ella el siguiente paso redirige a `/account/challenge/fail`).
2. Del HTML se extraen tres `<input type=hidden>` por nombre: `sessionIndex`, `acrumb`, `crumb` (regex sobre `<input[^>]*\bname="X"[^>]*>` y luego `value="..."`; sirven ambos órdenes de atributos).
3. `POST https://login.yahoo.com/account/validate?...&validateField=userId` (URL exacta en el código: `.../account/create/validate?lang=en-US&src=ym&done=...&specId=yidregsimplified&validateField=userId`) con formulario `acrumb, crumb, sessionIndex, specId=yidregsimplified, userId=<parte local>, yidDomain=yahoo.com`, cabeceras `Origin`, `Referer`, `X-Requested-With: XMLHttpRequest`, `Cookie`.
4. Respuesta JSON: si `fields.userId.error.id` es `IDENTIFIER_EXISTS` o `IDENTIFIER_NOT_AVAILABLE` el usuario existe; si no hay error, no existe; si la respuesta es `{"redirect": ...}` Yahoo rechazó (bot, límite) y el resultado es error.

**Hotmail/Outlook personal (`outlook/headless.rs`):** abre la página de recuperar contraseña, rellena el campo de id `iSigninName`, pulsa `resetPwdHipAction` y espera uno de tres elementos: `iSigninNameError` (o `pMemberNameErr`) = no existe; `iSelectProofTitle` o `iEnterVerification` = existe. Exige chromedriver en `RCH_WEBDRIVER_ADDR` (por defecto `http://localhost:9515`). Es fuera de «Python estándar».

## 4. Lógica central

### 4.1 Cascada de `check_email` (`core/src/lib.rs`)

Orden exacto, con salidas tempranas:

1. **Sintaxis** (`check_syntax`). Si el correo no cumple RFC (parser `async_smtp::EmailAddress`) **o** `mailchecker::is_valid` lo rechaza (esa función falla también para desechables, ver 4.5) → `is_reachable = invalid`, fin.
2. **MX** (`check_mx`). Tres desenlaces:
   - Error interno del resolver (no «sin registros») → `unknown`, fin; antes añade sugerencia de dominio.
   - Sin registros MX, **MX nulo** (RFC 7505: todos los registros apuntan a `.`), o **ningún host MX resuelve a IP** (todas las búsquedas de IP devuelven «NoRecordsFound», p. ej. NXDOMAIN; los timeouts no cuentan como prueba) → `invalid`, fin, más sugerencia de dominio.
   - Si no: sigue. Comprobado con `dig`: `example.com` publica `0 .` (MX nulo) y `gmail.com` publica `10 alt1.gmail-smtp-in.l.google.com.` y más.
3. **Misc** (`check_misc`): desechable, rol, B2C, Gravatar y HIBP opcionales.
4. **SMTP** contra el **MX de menor preferencia** (`min_by_key(preference)`, es decir el principal, no el de respaldo). Ver 4.2.
5. **Veredicto** (`calculate_reachable`, ver 4.3).
6. Si el SMTP falló, intenta la **sugerencia de dominio** (4.6).

### 4.2 SMTP en detalle (`smtp/connect.rs`)

Parámetros por defecto (`VerifMethodSmtpConfig::default`): `from_email = "reacher@gmail.com"`, `hello_name = "gmail.com"`, `smtp_port = 25`, `smtp_timeout = None` (sin límite), `retries = 1`. En el backend de ejemplo: `hello_name = "localhost"`, `from_email = "hello@localhost"`, y el propio archivo recomienda que `hello_name` coincida con el DNS inverso de la IP y que el dominio de `from_email` coincida con `hello_name`.

Flujo de una sesión:
1. Quita el punto final del host MX (`mx.example.com.` → `mx.example.com`) porque con SOCKS5 daba errores.
2. TCP a `host:puerto`, directo o por SOCKS5 (DNS resuelto en el proxy; baraja las IPs del proxy y prueba hasta 3).
3. `EHLO <hello_name>`, `MAIL FROM:<from_email>` (si el remitente no es válido usa `user@example.org`). Sin pipelining.
4. **Prueba de catch-all:** si el dominio/MX no tiene la regla `SkipCatchAll`, genera un usuario aleatorio de **15 caracteres alfanuméricos** `@dominio` y le hace `RCPT TO`. Si lo aceptan → `is_catch_all = true` y **no se mira el correo real** (se da por entregable, sin buzón lleno ni deshabilitado).
5. Si no es catch-all, `RCPT TO:<correo real>` y se interpreta (4.4).
6. Si el servidor corta la sesión tras un error (error «io: incomplete»), **reconecta** una vez y repite solo el `RCPT TO`.
7. `QUIT`.
8. **Timeout** opcional por sesión (se aplica a toda la secuencia, incluido el proxy).
9. **Reintentos** (`check_smtp_with_retry`): ante error desconocido repite la sesión entera (por greylisting), si quedan intentos. No reintenta si el error es una IP en lista negra o falta de DNS inverso (los reintentos no lo arreglan), ni en rutas Yahoo/Gmail/headless. Si el reintento no obtiene respuesta del servidor pero el primer intento sí la tuvo, conserva el error del primer intento por ser más informativo.

**Enrutado por proveedor** (`EmailProvider::from_mx_host`, por **sufijo del host MX**, sin mirar el dominio del correo):

| Proveedor | Condición sobre el host MX (en minúsculas, con punto final) | Método por defecto |
|---|---|---|
| Hotmail B2C | acaba en `.olc.protection.outlook.com.` o `.mx.microsoft.` con primera etiqueta `hotmail/outlook/live/msn/windowslive` + código de país de 2-3 letras (`outlook-cz`, `hotmail-co-uk`) | headless (si no hay WebDriver: error) o SMTP |
| Hotmail B2B (Microsoft 365) | acaba en `.protection.outlook.com.` o `.mx.microsoft.` y no es B2C | SMTP |
| Gmail / Google Workspace | acaba en `.google.com.` | SMTP |
| Yahoo | acaba en `.yahoodns.net.` | API HTTP, headless o SMTP |
| Proofpoint | `.pphosted.com.` o `ppe-hosted.com.` (insensible a mayúsculas) | SMTP |
| Mimecast | `.mimecast.com.` | SMTP |
| Resto | cualquier otro | SMTP |

(Hoy todos los métodos SMTP comparten el mismo código; la separación está preparada para dar a cada proveedor proxy y parámetros distintos.)

### 4.3 Fórmula de puntuación (`calculate_reachable`)

No hay puntos, es un árbol de decisión. El propio comentario dice «Maybe we can switch to a points-based system? (issue #935)». Lógica literal:

```
si el SMTP devolvió resultado (Ok):
    si es_desechable o es_rol o es_catch_all o tiene_buzon_lleno  → RISKY
    si no es_entregable o no se_pudo_conectar o está_deshabilitado → INVALID
    si no                                                          → SAFE
si el SMTP devolvió error                                          → UNKNOWN
```

Observaciones útiles: el orden hace que «catch-all» o «rol» ganen sobre «inválido»; un correo de rol con buzón inexistente sale `risky`, no `invalid` (comportamiento discutible, no copiar a ciegas). Y como el catch-all marca `is_deliverable = true`, un dominio catch-all nunca sale `invalid`.

### 4.4 Cómo se interpretan las respuestas al `RCPT TO` (`check_email_deliverability`)

Orden de decisión (el orden importa, hay un comentario explícito sobre ello):

1. Respuesta 2xx positiva → entregable.
2. Error: si es el **código 421** (el servidor cierra el canal) → error, no se concluye nada. Se mira el código antes que el texto.
3. Texto en minúsculas contiene **greylist/graylist/grey-list/gray-list/postgrey** → error (se reintenta y acaba como `unknown`). Debe ir antes que «invalid» porque esos mensajes suelen incluir «recipient address rejected».
4. **Deshabilitado** si contiene `disabled`, `discontinued` o `inactive`.
5. **Buzón lleno** si contiene `insufficient`, `mailbox full`, `quota exceeded`, `over quota`, `too many messages`, `out of storage space`, `exceeded storage allocation`.
6. **Existe pero limita** (cuenta como entregable): `the user you are trying to contact is receiving mail at a rate that`.
7. **No existe** si contiene alguna de ~50 cadenas (`parser.rs::is_invalid`), por ejemplo: `address rejected`, `unrouteable`, `does not exist`, `invalid address`, `invalid recipient`, `user unknown`, `unknown user`, `no such user`, `no such recipient`, `mailbox not found`, `invalid mailbox`, `no mailbox`, `no such mailbox`, `not our customer`, `account closed`, `mailbox unavailable`, `not a valid mailbox`, `have an account`, `unknown local part`, `no longer available`, `could not be found`, `no such person`, `address error`, `address is not handled`, `recipient not found`, `email doesn't exist`, `verify address failed`, `unable to verify user`, `utilisateur inconnu`, `no mail-enabled subscriptions`, y la cadena con el propio correo `mailbox <correo> unknown`; además los literales `permanent: 5.1.1` y `permanent: 5.7.1` (esta última de 0.11.7, ene-2026).
8. Cualquier otra cosa → error sin clasificar (→ `unknown`).

**Errores de IP/entorno** (`is_err_ip_blacklisted`, `is_err_needs_rdns`), no reintentables: contienen `blacklist`, `black list`, `block list`, `spam`, `abusix`, `relaying denied`, `access denied`, `administratively denied`, `banned`, `blocked`, `connection rejected`, `poor reputation`, `junkmail`, `refused by proofpoint`, `dnsbl`, `sbrs score too low`, `spamhaus`, `relay not permitted`, `not yet authorized` → «IP en lista negra»; `cannot find your reverse hostname` o `reverse dns entry` → «necesita DNS inverso».

### 4.5 Sintaxis y normalización

- `check_syntax`: parser RFC + `mailchecker::is_valid`. Ese crate rechaza dominios desechables, por eso un desechable **sale como sintaxis inválida** en el paso 1 y `misc.is_disposable` (que repite `!mailchecker::is_valid`) casi nunca se verá en `true` en la salida final. Incoherencia a evitar al reescribir.
- `normalize_email` (solo Gmail y googlemail.com): minúsculas, quita todo desde `+`, quita puntos de la parte local, fuerza `@gmail.com`. Es idempotente (hay test).

### 4.6 Sugerencia de dominio (typos)

`MAIL_PROVIDERS = [gmail.com, yahoo.com, outlook.com, hotmail.com, protonmail.com, icloud.com, yandex.com]`. Si la distancia de Levenshtein entre el dominio y alguno de la lista es **< 3**, propone `usuario@proveedor` (el primero que cumpla). Solo se calcula cuando falla el MX o el SMTP. Cuidado: con umbral 3 y dominios cortos puede sugerir cosas absurdas (p. ej. dominios de 5-6 letras casi cualquiera queda a distancia 2).

### 4.7 Reglas por dominio/MX (`core/src/rules.json`)

Fichero JSON con tres mapas: `by_domain`, `by_mx` (host exacto), `by_mx_suffix` (sufijo). Dos reglas: `SkipCatchAll` y `SmtpTimeout45s`. Hoy: `SkipCatchAll` para `gmail.com`, `hotmail.com/.fr/.nl`, `yahoo.com/.fr`; para MX con sufijo `.antispamcloud.com.` además `SmtpTimeout45s`, con este comentario: «Some <RCPT TO> take 30s to respond (sometimes only on 2nd attempt, not deterministic), so we skip the catch-all one, and bump the timeout to well over 30s.». Idea reutilizable: una tabla pequeña de excepciones conocidas.

### 4.8 Backend HTTP (opcional)

`POST /v0/check_email` y `POST /v1/check_email` (`{"to_email": "...", "proxy": {...}}`), endpoints de bulk, throttling por segundo/minuto/hora/día (`RCH__THROTTLE__MAX_REQUESTS_PER_*`), secreto en cabecera `x-reacher-secret`, cola RabbitMQ y Postgres. Nada de esto hace falta para cazaleads.

## 5. Prompts literales que usa

**Ninguno.** No hay LLM, ni prompts, ni IA en el repo (búsqueda de «prompt/llm/openai» sin resultados relevantes fuera de Cargo.lock, b2c.txt y CHANGELOG). Todo es lógica determinista, listas de texto y cadenas de error de servidores reales. Lo equivalente a «prompts» aquí son las **cadenas de error** de la sección 4.4, que son el conocimiento valioso.

## 6. Modelo de datos

Salida JSON (README y `util/input_output.rs`):

```
{
  "input": "<correo>",
  "is_reachable": "safe | risky | invalid | unknown",
  "misc":  { "is_disposable", "is_role_account", "is_b2c", "gravatar_url?", "haveibeenpwned?" },
  "mx":    { "accepts_mail": bool, "records": ["host1.", "host2."] },
  "smtp":  { "can_connect_smtp", "has_full_inbox", "is_catch_all", "is_deliverable", "is_disabled" },
  "syntax":{ "address", "domain", "is_valid_syntax", "username", "normalized_email", "suggestion?" },
  "debug": { "start_time", "end_time", "duration", "backend_name", "reacher_version", "smtp": {"verif_method": {"type": "Smtp|Api|Headless|Skipped", ...}} }
}
```

- **`is_reachable`:** `safe` (seguro de enviar), `risky` (existe pero con catch-all, desechable, rol o buzón lleno), `invalid` (no existe o mal escrito), `unknown` (no se obtuvo respuesta válida).
- **Cada bloque puede ser un error** serializado `{"type": "...", "message": "..."}` (`SmtpError`: Yahoo, Gmail, Headless, Microsoft365, AsyncSmtp, IO, Timeout, Socks5, Anyhow) en lugar de datos; por eso `unknown`.
- **Entrada:** `CheckEmailInput { to_email, verif_method (proxies + método por proveedor), check_gravatar, haveibeenpwned_api_key, webdriver_addr, webdriver_config, backend_name, sentry_dsn }`.
- Descripciones de error conocidas: `IpBlacklisted`, `NeedsRDNS`.

## 7. Qué necesita de pago y alternativa gratis

| Necesidad | De pago en su ecosistema | Alternativa gratis para cazaleads |
|---|---|---|
| Puerto 25 saliente desde nube o ISP que lo bloquea | Proxies SOCKS5 (proxy25.com, afiliado) o SaaS reacher.email / no2bounce.com | Ejecutar en el ordenador del usuario si su red deja el 25 (se comprueba con un `socket.create_connection((mx, 25), timeout=6)`); si no, **degradar a solo sintaxis + MX** y marcar «sin comprobar buzón». Alternativa de pago opcional del usuario (clave de verificador). |
| Verificar Hotmail/Outlook personal y Yahoo | WebDriver/Chrome (infra) o frágil HTTP | No replicar en Python estándar. Marcar `unknown` y no inventar. |
| Volumen y rotación de IP | Pool de proxies | No hacer volumen: cazaleads verifica unos pocos correos por negocio. |
| Have I Been Pwned | Clave de pago | Descartar: no aporta a la decisión de enviar. |
| Gravatar | Gratis | Opcional; un GET por correo, bajo valor en B2B. |
| Listas de desechables y roles | Incluidas | Lista corta propia (roles en español incluidos: `info`, `contacto`, `administracion`, `ventas`, `reservas`, `hola`) y lista corta de desechables. |

## 8. Las 5-8 ideas que merece la pena llevarnos

1. **Cascada con salidas tempranas y orden barato→caro:** sintaxis → MX → (TCP 25) → SMTP. Cada paso que falla corta y guarda su razón. En Python estándar: regex de sintaxis, `socket` para el 25, y para MX se necesita DNS (ver idea 2).
2. **MX sin dependencias:** el módulo estándar no hace consultas MX. Opciones sin instalar nada: DNS sobre HTTPS por `urllib` (p. ej. `https://dns.google/resolve?name=<dominio>&type=MX`, formato JSON; **sin comprobar** aquí, pero es API pública de Google) o `dig`/`nslookup` por `subprocess` si existen. Respetar la lógica: elegir el MX de menor preferencia, detectar **MX nulo** (`0 .`) y MX que no resuelven.
3. **Catch-all por sonda aleatoria:** pedir `RCPT TO` a un usuario inexistente de 15 caracteres aleatorios; si lo aceptan, el dominio acepta todo y ningún resultado del buzón real es fiable. Esto es lo que más protege de falsos «válidos».
4. **Tabla de cadenas de error de servidores reales** (sección 4.4): copiar la idea y la lista como datos (un JSON), no como código; con el orden correcto (421 antes que texto; greylisting antes que «rechazado»; deshabilitado, lleno, existe-pero-limita, inexistente).
5. **Detección de proveedor por sufijo del MX** (tabla 4.2) en vez de por dominio: sirve además para decidir canal (un negocio con MX de Google o Microsoft probablemente usa correo corporativo, uno con `.ionos`/`.ovh` suele ser web de pequeña empresa; esto último es ideación nuestra, **sin comprobar**).
6. **Veredicto en cuatro estados con la regla de oro «ante la duda, `unknown`»**, y distinguir `risky` (rol, catch-all, lleno, desechable). Para cazaleads, mapearlo a confianza de canal: `safe` → email viable; `risky`/`unknown` → email solo como plan B tras visita, llamada o WhatsApp.
7. **Sugerencia de typos de dominio por Levenshtein** (`gmial.com` → `gmail.com`) con la lista de proveedores comunes. Útil en España añadiendo `telefonica.net`, `movistar.es`, `terra.es`, `ono.com`, `icloud.com`, `hotmail.es`, `outlook.es`, y con umbral más estricto (≤ 2 y solo si el dominio original no tiene MX).
8. **Tabla de excepciones por dominio/MX** (`rules.json`) como fichero de datos editable, y **config explícita de EHLO/MAIL FROM coherentes con el DNS inverso** para no parecer spam.

## 9. Trampas y lo que NO copiar

- **No lanzar sondeos masivos desde la IP del usuario.** Muchas sesiones `RCPT TO` seguidas desde una IP residencial la meten en listas negras (los mensajes de bloqueo están en 4.4) y pueden afectar al correo normal del usuario. Límite sugerido de cazaleads: un puñado de correos por negocio y pausa entre conexiones; y avisar antes de empezar.
- **Puerto 25 y red del usuario:** no asumir que está abierto (lo está en este Mac, pero muchos operadores y wifis lo bloquean). Comprobar antes con un TCP corto y, si falla, saltar a «solo MX».
- **`EHLO`/`MAIL FROM` falsos.** El repo usa por defecto `gmail.com` y `reacher@gmail.com` (suplantan a Google): **no copiar**. Usar el dominio real del usuario o un dominio propio con DNS inverso coherente; es una cuestión ética y de reputación.
- **No es un envío, pero tampoco es «invisible»:** el servidor registra la conexión y la IP. Para cazaleads, que **no envía nada sola**, es coherente, pero hay que decirlo en la documentación.
- **Falsos positivos de existencia:** catch-all, greylisting (4xx temporal que parece rechazo), servidores que mienten a IPs desconocidas y pasarelas (Proofpoint, Mimecast) que aceptan todo. Nunca decir «el correo existe»; decir «el servidor lo acepta».
- **Orden del veredicto:** `risky` pisa a `invalid` (un rol inexistente sale `risky`). No copiarlo; mejor `invalid` primero.
- **Incoherencia desechable:** el paso 1 ya marca desechables como sintaxis inválida (4.5). Reescribirlo con un estado propio.
- **Rutas frágiles muertas o casi:** Gmail HTTP (parcheado), Microsoft 365 por OneDrive (código muerto, un 403 solo vale como positivo), Yahoo por formulario de alta y Hotmail por página de recuperar contraseña (dependen de HTML/IDs que cambian, exigen cookies y navegador, y **automatizan formularios de cuentas de terceros**). No replicarlas en una skill plug and play.
- **Datos personales:** un correo es dato personal (RGPD). Para España: verificar para prospección B2B a direcciones corporativas genéricas es defendible, pero a correos personales (`B2C`: gmail/hotmail) no. Usar la lista B2C del repo como **filtro para descartar o degradar** correos de particulares, y no guardar más de lo necesario. Esto es orientación, **no asesoramiento legal**, sin comprobar con jurista.
- **Licencia:** MIT hoy, pero el historial incluía licencia comercial hasta 0.11.8. Si algún día se copia texto o listas, citar el repo; mejor reescribir.
- **Rendimiento:** timeout por defecto de Reacher = ninguno. En Python usar siempre timeouts (6-10 s por conexión) y un máximo de reintentos (1).
- **Listas enormes:** `b2c.txt` tiene 96.639 líneas; no incluirla entera en la skill. Bastan las ~50 de proveedores gratuitos más usados en España.

## 10. Esqueleto replicable en Python estándar (borrador de referencia, no ejecutado)

```python
# Pseudo-código de la cascada; usa solo socket, re, json, urllib, random, string.
def verificar(correo):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo): return "invalid", "sintaxis"
    dom = correo.split("@")[1].lower()
    mx = consultar_mx(dom)             # dns.google/resolve o dig; ordenar por preferencia
    if not mx or mx == ["."]:          # sin MX o MX nulo (RFC 7505)
        return "invalid", "sin MX / MX nulo"
    host = mx[0].rstrip(".")
    try:
        s = socket.create_connection((host, 25), timeout=8)   # si falla: "unknown", puerto 25 bloqueado
    except OSError:
        return "unknown", "puerto 25 saliente bloqueado"
    # banner 220; EHLO <tu_dominio>; MAIL FROM:<tu_remitente>
    # RCPT TO:<15 caracteres aleatorios>@dom   -> 250 = catch-all (risky)
    # RCPT TO:<correo>                          -> 250 safe; 5xx -> clasificar con tabla de cadenas; 4xx/421/greylist -> unknown
    # QUIT
```

## 11. Qué dejamos sin comprobar

- Que los endpoints de Yahoo, Hotmail y OneDrive sigan funcionando hoy (no se han llamado: automatizar formularios de cuentas de terceros queda fuera de las reglas de esta investigación).
- La consulta MX por `https://dns.google/resolve` (propuesta, no probada en esta sesión).
- Que el 25 saliente esté abierto en redes de usuarios españoles (solo comprobado en este Mac, hacia Google).
- Las cifras de precio del SaaS (reacher.email, no2bounce.com) y de proxy25.com: no consultadas.
