---
titulo: Fuentes hueco · fusión, deduplicación y confianza (motor de resolución de entidades)
fecha: 2026-11-22
---

# Motor de fusión de cazaleads: resolución de entidades, supervivencia y confianza

> Las fichas de fuentes hablan de «fusionar» y de «estados de evidencia» pero nadie diseñó el motor. Aquí está especificado, **escrito en Python estándar, ejecutado y medido** sobre 50 pares sintéticos anonimizados, junto con la prueba real de las fuentes que alimentan ese motor (OSM, BORME, DNS-over-HTTPS, Overture) y lo que dicen Overture, splink, dedupe, recordlinkage y OpenRefine. Todo el código está en este fichero (secciones 9 y 10) y copiado en `fusion-prototipo/`.

## 0. Qué hace esto, en llano

Cazaleads recibe la **misma empresa** varias veces: un nodo de OSM, una ficha de directorio, un anuncio de BORME, una web y un pin de mapas. Cada uno escribe el nombre distinto (`Talleres Mecánicos López, S.L.` / `Talleres Lopez` / `TALLERES MECANICOS LOPEZ SL`), el teléfono distinto (`976 555 012` / `+34976555012`) y la dirección distinta (`Avda. Navarra 45` / `Avenida de Navarra, 45`). El motor hace seis cosas, en este orden:

1. **Normaliza** cada dato a una forma canónica (sin acentos, sin forma jurídica, teléfono E.164, dominio limpio, CIF validado, geohash).
2. **Bloquea**: genera solo los pares que comparten una clave barata (teléfono, dominio, CIF, geohash de ~150 m, CP+inicial, dirección exacta). Así no compara todo con todo (en la prueba: 86 % menos pares con 100 % de recall; con 5 000 registros, 99,6 % menos).
3. **Puntúa** cada par candidato sumando pesos (estilo Fellegi-Sunter, fijados a mano) y lo clasifica en **misma / probable / dudosa / distinta**.
4. **Agrupa** con restricciones: no une A con C aunque A~B y B~C si A y C son claramente distintos.
5. **Decide qué dato sobrevive** por campo y calcula la **confianza por dato** (fuente, fuentes independientes, frescura, verificación DNS/HTTP, método) y **por ficha**, guardando la **procedencia** de cada dato (qué fuente, cuándo, cómo).
6. **Mantiene ids estables** entre ejecuciones (si mañana vuelve a salir el mismo taller, es la misma ficha, no un duplicado).

No envía nada, no hace red por sí solo (las verificaciones DNS/HTTP llegan ya hechas como `verif`), no depende de nada fuera de la librería estándar.

## 1. Cómo lo hemos hecho (método y honestidad)

1. **Leído** cómo lo resuelven Overture, splink, dedupe, recordlinkage y OpenRefine (sección 4) para copiar ideas, no código.
2. **Probadas hoy (2026-11-22)** las fuentes reales con una petición cada una (sección 3). Pocas, con pausa y User-Agent propio.
3. **Escrito el motor** (`fusion_engine.py`, ~600 líneas, solo `re`, `math`, `difflib`, `unicodedata`, `hashlib`, `datetime`, `itertools`).
4. **Construido un banco de 50 pares** (30 misma entidad, 20 distinta, casi todos difíciles: vecinos de la misma calle, cadenas, centralitas, CIF distinto, mudanzas, sucesión de negocios). Todo inventado: nombres genéricos, teléfonos `976 55x xxx` ficticios, dominios `.example`, CIF generados con el algoritmo de control. Cero datos personales.
5. **Medido dos veces**. La **v1** usó pesos fijados *a priori*. Tras ver los errores se hicieron **cuatro cambios** (v2). Ojo: la v2 está ajustada sobre el mismo banco, así que sus números son **optimistas (in-sample)**; la cifra honesta de producción saldrá de fichas revisadas por humanos (sección 7).

| | v1 (pesos a priori) | v2 (final) |
|---|---|---|
| Pares etiquetados: aceptados como misma/probable que eran distintos (FP) | 2 | **0** |
| Pares etiquetados: misma entidad rechazada como distinta (FN) | 0 | **0** |
| Precisión / recall de pares (dudosa cuenta como no aceptado) | 0,935 / 0,967 | **1,000 / 0,967** |
| Dudosas (van a revisión humana) | 8 (1 pos + 7 neg) | **5** (1 pos + 4 neg) |
| Pipeline completo, 100 registros: precisión / recall | 0,829 / 0,967 | **0,935 / 0,967** |

Cambios v1 → v2: (a) conflicto de rubro `cat!=` de −3 a −5 (`Clínica Dental Norte` vs `Gestoría Norte` en el mismo portal salía «probable»); (b) umbral de «distinta» de 1 a 2 (pares de 1-2 puntos no merecen revisión humana); (c) regla de **hermanas**: mismo CIF u mismo nombre lejos sin teléfono común = otro local, no se fusiona; (d) las centralitas 90x/80x no cuentan como teléfono común. En el camino aparecieron además tres bugs reales (sección 11, trampas 1-4) que ya están corregidos en el código.

## 2. Tabla resumen de fuentes probadas hoy

| Fuente | País | Qué da | Coste | Estado de la prueba (2026-11-22) | Condiciones de uso |
|---|---|---|---|---|---|
| Nominatim (OSM) `nominatim.openstreetmap.org/search` | Mundo | Un POI con dirección estructurada, `extratags` (pago, `check_date`), lat/lon | Gratis | **funciona-sin-clave** | Máx. 1 req/s, User-Agent propio obligatorio, sin consultas sistemáticas ni autocompletado; ODbL con atribución |
| Overpass API `overpass-api.de/api/interpreter` | Mundo | Todos los nodos OSM con una etiqueta en una caja (`name`, `phone`, `website`, `opening_hours`, `check_date`) | Gratis | **funciona-sin-clave** | ODbL; cortesía (timeout, cajas pequeñas); evitar barridos masivos |
| BORME API `boe.es/datosabiertos/api/borme/sumario/{AAAAMMDD}` + XML por acto | España | Constituciones, nombramientos, ceses, extinciones, capital, domicilio social, objeto/CNAE | Gratis | **funciona-sin-clave** (sumario JSON y XML por provincia) | Reutilización sujeta al aviso legal del BOE (la página de datos abiertos no detalla licencia: **sin comprobar** el texto exacto); contiene nombres de personas físicas: RGPD |
| DNS-over-HTTPS `dns.google/resolve` y `cloudflare-dns.com/dns-query` | Mundo | Registros MX/A para verificar dominio y correo | Gratis | **funciona-sin-clave** (ambos devolvieron MX de gmail.com) | Cortesía; es consulta de dominio, no dato personal |
| Python estándar `urllib` (HEAD) y `socket.getaddrinfo` | Mundo | HTTP 200 de la web y existencia del dominio (NXDOMAIN) | Gratis | **funciona-sin-clave** (probado sobre `example.com` y un dominio inexistente) | Una petición por web; respetar robots y no insistir |
| Overture Maps Places (S3 `overturemaps-us-west-2`) | Mundo | Lugares ya conflados, `confidence`, `sources[]`, `operating_status` | Gratis | **funciona-sin-clave** el listado de releases (última `2026-11-18.0`); la lectura del parquet **necesita herramienta externa** (DuckDB/pyarrow), no probada | Licencia por fuente dentro de Places (CDLA Permissive 2.0, Apache 2.0, CC0); sin requisito extra salvo el aviso de Foursquare |
| Docs de Overture, splink, recordlinkage, OpenRefine | — | Ideas de diseño | Gratis | Leídas (WebFetch) | Solo lectura |
| Docs de dedupe (`docs.dedupe.io`) | — | Ideas de diseño | Gratis | La URL pedida dio 404; contenido tomado de la búsqueda sobre `dedupe.readthedocs.io` (resumen, no lectura directa) | Solo lectura |
| Wiki OSM «Duplicated features» | — | Cómo dedupea OSM | Gratis | URL 404: **sin comprobar** | — |

## 3. Detalle por fuente (consulta exacta y respuesta recortada)

### 3.1 Nominatim (OSM) · funciona-sin-clave

```bash
curl -s -A "cazaleads-research/0.1 (contacto)" \
 "https://nominatim.openstreetmap.org/search?q=panader%C3%ADa+Calle+Mayor+Zaragoza&format=jsonv2&limit=2&addressdetails=1&extratags=1&countrycodes=es"
```
Respuesta recortada (un POI real y público, sin datos personales):
```json
[{"osm_type":"node","lat":"42.1687698","lon":"-1.1346451","category":"shop","type":"bakery","name":"Panadería",
  "address":{"house_number":"14","road":"Calle Mayor","city":"Ejea de los Caballeros","postcode":"50600","country_code":"es"},
  "extratags":{"check_date":"2026-08-08","payment:cash":"yes","payment:cards":"no"}}]
```
Para el motor aporta: coordenadas (geohash), dirección estructurada, **`check_date`** (frescura declarada) y `shop=bakery` (rubro, para el conflicto `cat!=`). No trae teléfono en este POI: normal en OSM. **Uso en cazaleads**: solo para geocodificar o consultar uno a uno; la política prohíbe barridos, así que la captura masiva va por Overpass o por un extracto.

### 3.2 Overpass API · funciona-sin-clave

```bash
curl -s -A "cazaleads-research/0.1" --data-urlencode \
 'data=[out:json][timeout:25];node["shop"="bakery"](41.650,-0.890,41.660,-0.875);out tags center 2;' \
 https://overpass-api.de/api/interpreter
```
```json
{"osm3s":{"timestamp_osm_base":"2026-11-22T01:33:38Z"},
 "elements":[{"type":"node","id":1792154610,"lat":41.6509235,"lon":-0.8851451,
   "tags":{"addr:street":"Calle Doctor Antonio Valcarreres","addr:housenumber":"1-3-5","brand":"Bakery&Cakes",
           "branch":"Val-Carreres","name":"Bakery&Cakes","opening_hours":"Mo-Fr 08:00-21:30; Sa 08:30-21:30","shop":"bakery"}},
  {"type":"node","id":4367683499,"tags":{"check_date":"2023-12-05","name":"Horno San Valero","shop":"bakery"}}]}
```
Lecciones para la fusión: aparecen `brand` y `branch` (señal directa de **cadena/sede**: dos nodos con el mismo `brand` y distinto `branch` son hermanas, no duplicados); el segundo nodo no tiene dirección ni teléfono (solo nombre y coordenadas: depende del geohash).

### 3.3 BORME (BOE datos abiertos) · funciona-sin-clave

```bash
curl -s -H "Accept: application/json" "https://www.boe.es/datosabiertos/api/borme/sumario/20261120"
```
Estructura (recortada): `data.sumario.diario[0].seccion[]` con `codigo` A (Empresarios. Actos inscritos), B, C; dentro de A, un `item` por provincia con `identificador` (`BORME-A-2026-223-01`), `url_pdf`, `url_html` y **`url_xml`**. Después:

```bash
curl -s "https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-223-01"
```
```xml
<documento fecha_actualizacion="20261120T071844Z"><metadatos><identificador>BORME-A-2026-223-01</identificador>
 <titulo>ARABA/ÁLAVA</titulo><fecha_publicacion>20261120</fecha_publicacion>...</metadatos>
 <texto>
  <p class="articulo">523471 - EMPRESA EJEMPLO INTEGRAL, SOCIEDAD LIMITADA.</p>
  <p class="parrafo">Constitución. Comienzo de operaciones: 29.10.26. Objeto social: ... Código C.N.A.E 70.20 ...
     Domicilio: C/ AVENIDA DE LOS OLMOS, número 1-A oficina 109 01 (VITORIA-GASTEIZ). Capital: 3.000,00 Euros.
     Nombramientos. Adm. Unico: [persona física, omitida]. Datos registrales. S 8 , H VI 23343, I/A 1 (13.11.26).</p>
```
Un id inexistente (`...-223-50`) devuelve HTTP 200 con `<error><descripcion>No se encontró el documento original.</descripcion></error>`: **hay que mirar el cuerpo, no el código HTTP** (trampa). Para el motor: razón social (nombre legal), domicilio **social** (no el local), CNAE, capital y administrador (decisor). **No trae CIF en el texto del acto** en este ejemplo: el CIF hay que obtenerlo de otra fuente (web, aviso legal) y casarlo por nombre+provincia: sin comprobar si algún campo del XML lo incluye en otros tipos de acto.

### 3.4 DNS-over-HTTPS (MX) · funciona-sin-clave

```bash
curl -s "https://dns.google/resolve?name=gmail.com&type=MX"
curl -s -H "accept: application/dns-json" "https://cloudflare-dns.com/dns-query?name=gmail.com&type=MX"
```
```json
{"Status":0,"Answer":[{"name":"gmail.com.","type":15,"TTL":2429,"data":"5 gmail-smtp-in.l.google.com."}, ...]}
```
Verificación en Python estándar: `socket.getaddrinfo(dominio, 443)` lanza `gaierror` si no existe (NXDOMAIN) y `urllib.request.Request(url, method='HEAD')` devolvió **200** sobre `example.com`. **Trampa probada**: `example.com` publica un **MX nulo** (`"data":"0 ."`), que significa «este dominio no recibe correo»; contar «hay registro MX» daría un falso positivo. La función `mx_ok()` del código lo trata.

### 3.5 Overture Maps · listado funciona-sin-clave; lectura necesita herramienta

```bash
curl -s "https://overturemaps-us-west-2.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/"
```
Devolvió releases `2026-09-23.0`, `2026-09-23.1`, `2026-10-21.0`, `2026-11-18.0`. Los datos son parquet: leerlos exige DuckDB o pyarrow, **fuera de la librería estándar** (candidato a extra opcional; no probado).

### 3.6 Lo que dicen los sistemas de referencia (resumen propio, ideas para copiar)

| Sistema | Idea que copiamos | Idea que NO copiamos |
|---|---|---|
| **Overture Maps** (conflation de Places) | Cuatro etapas: coincidencias con histórico (≈90 % se resuelven ahí) → **bloqueo** espacial + embeddings con recall alto → clasificador por pares (nombre, dirección, web, teléfono, categoría, distancia) → clustering. **No se mezclan atributos**: se promueve el registro de la fuente con más coincidencias. `confidence` 0-1 = probabilidad de que el lugar **exista**, no de que cada dato sea correcto; no comparable entre proveedores, se usa como filtro relativo | XGBoost y embeddings (no estándar). Nosotros **sí** mezclamos campo a campo, porque los datos están repartidos (teléfono en la web, CIF en BORME) |
| **Overture schema** | `sources[]` por dato: `dataset`, `record_id`, `update_time`, `confidence` → modelo de **procedencia** | — |
| **splink** (Fellegi-Sunter) | Niveles de comparación por campo en cascada (exacto / Jaro-Winkler >0,95 / >0,8 / resto), cada uno con un peso; los pesos se suman; **varias reglas de bloqueo unidas con OR** (muchas estrictas mejor que pocas laxas); entrenamiento no supervisado | EM y ajuste por frecuencia de términos: aquí pesos a mano (no hay datos para entrenar aún) |
| **dedupe** (según la búsqueda sobre sus docs; sin lectura directa) | Bloqueo con **predicados** (funciones que dan claves), reglas disyuntivas, objetivo de recall 0,95; aprendizaje activo pidiendo etiquetas a humano | Aprendizaje de reglas con regresión logística: lo dejamos para v2 cuando haya revisiones |
| **recordlinkage** | Separar *indexing* (pares candidatos) y *compare* (vector de características); métodos de cadena Jaro/Jaro-Winkler/Levenshtein con **umbral** que da 1/0; valor ausente → `missing_value` (0 por defecto), no penaliza | Dependencia de jellyfish/pandas |
| **OpenRefine** | **Fingerprint** de clave: recortar, minúsculas, quitar puntuación, ASCII, tokens ordenados y sin duplicados → «Cruise, Tom» = «Tom Cruise»; bloqueo por subcadena de 6 caracteres para vecinos cercanos; PPM como último recurso (muchos falsos positivos) | Metaphone (inglés); no sirve para nombres españoles |
| **Nominatim** | `importance` para ordenar resultados; la página consultada no cubre deduplicación (**sin comprobar** cómo dedupea OSM) | — |

## 4. Especificación del algoritmo

### 4.1 Normalización (salida real del código, sección 9)

```
--- normalizacion
'Talleres Mecánicos López, S.L.' -> ('talleres mecanicos lopez', 'lopez')
'MESON DEL CIERZO SOCIEDAD LIMITADA.' -> ('meson cierzo', 'meson cierzo')
'Reformas Beira S.L.U.' -> ('reformas beira', 'beira')
'Taller Chapa y Pintura Ebro C.B.' -> ('taller chapa pintura ebro', 'chapa pintura ebro')
'Panadería Horno S. Valero' -> ('panaderia horno san valero', 'san valero')
'Carnicería Hnos. Gómez S.C.P.' -> ('carniceria hermanos gomez', 'gomez')
'Cafetería Mª José & Hijos, S.A.' -> ('cafeteria maria jose hijos', 'maria jose hijos')
'(+34) 976 55 50 12' -> ('+34976555012', 'fijo')
'0034976555012' -> ('+34976555012', 'fijo')
'976-555-012' -> ('+34976555012', 'fijo')
'34 650 555 070' -> ('+34650555070', 'movil')
'902 123 456' -> ('+34902123456', 'centralita')
'12345' -> (None, None)
'+44 20 7946 0958' -> (None, None)
'https://www.Ejemplo-Bar.example/carta?utm_source=ig#x' -> ('ejemplo-bar.example', False)
'barlola.wixsite.com/inicio' -> ('barlola.wixsite.com', False)
'https://www.facebook.com/barpepe/' -> ('facebook.com/barpepe', True)
'http://shop.tienda.com.es:8080/a' -> ('tienda.com.es', False)
'C/ Conde de Aranda, nº 8, 1º' -> ('calle', 'conde aranda', '8')
'Avda. Alcalde Caballero 23' -> ('avenida', 'alcalde caballero', '23')
'Pº Independencia, 12' -> ('paseo', 'independencia', '12')
'Carretera de Castellón s/n' -> ('carretera', 'castellon', 'sn')
'Pol. Ind. Cogullada, nave 4' -> ('poligono', 'industrial cogullada nave', '4')
B12345674 -> (True, 'CIF')
B12345675 -> (False, 'CIF')
12345678Z -> (True, 'NIF')
X1234567L -> (True, 'NIE')
b-12.345.674 -> (True, 'CIF')
geohash ezrkgyp (0.001373291015625, 0.001373291015625) celda m 152.435302734375 113.983154296875
JW martha/marhta 0.9611 dixon/dicksonx 0.8133
```

Reglas: **nombre** = minúsculas, sin acentos, `&`→`y`, se quita la forma jurídica **solo al final** (S.L., SL, S.L.U., SLU, S.A., S.L.L., S.C.P., C.B., S.Coop., «Sociedad Limitada»…), se quitan artículos y se expanden abreviaturas (`S.`→san, `Hnos.`→hermanos, `Mª`→maria); salen **dos** versiones: `core` y `distintivo` (sin palabras de categoría como bar, taller, clínica). **Teléfono** a E.164 `+34XXXXXXXXX` (acepta `0034`, `34`, `(+34)`, espacios y guiones; 9 dígitos que empiecen por 6-9); móvil (6,7) vs fijo (8,9) vs **centralita** (900, 901, 902, 80x: no vale de clave). **Dominio**: sin esquema, sin `www.`, sin puerto, sin ruta, sin `utm_*`; dominio registrable (`com.es` y similares con 3 etiquetas); redes y agregadores (facebook, instagram, linktr.ee, directorios) usan `dominio/perfil` y **no** valen como dominio propio; en plataformas de webs (`*.wixsite.com`, `*.business.site`, `*.blogspot.com`) el **subdominio** es la identidad. El dominio de un correo propio (no gmail/hotmail) sirve de dominio si no hay web. **CIF/NIF/NIE** validados con su dígito de control (los inválidos se descartan como clave pero se conservan). **Dirección**: tipo de vía + nombre + número, con `C/`, `Avda.`, `Pº`, `Pza.`, `s/n`, `nº`, piso. **Geohash de 7 caracteres** (celda ≈ 152 × 114 m a 41° N) más sus 8 vecinos para no perder pares en el borde de celda.

### 4.2 Bloqueo

Claves baratas, **unidas con OR** (idea de splink): `tel:+34...`, `dom:...`, `soc:red/perfil`, `cif:...`, `geo:<geohash7>` (cada registro se inserta en su celda y vecinas), `cpi:<CP>|<inicial>`, `adr:<CP>|<calle>|<nº>`. Índice invertido `clave → registros`; se generan los pares de cada bloque. Los bloques de más de 60 registros se descartan (cadenas, centralitas). Resultado medido: **670 candidatos de 4 950 posibles (−86,5 %), recall de bloqueo 1,000** en el banco; en una prueba de humo de 5 048 registros sintéticos: **44 695 de 12,7 M (−99,65 %)**, normalizar 0,06 s, bloquear 0,24 s, puntuar y agrupar 2,9 s (la precisión/recall de ese test es trivial porque los nombres aleatorios no chocan: solo vale como medida de velocidad).

### 4.3 Similitud de nombre

`str_sim(a,b)` = **máximo** de: Jaro-Winkler (implementación propia, p=0,1, prefijo ≤4, solo si Jaro>0,7), `difflib.SequenceMatcher.ratio()`, Jaro-Winkler con **tokens ordenados** y un término de **inclusión de tokens** (`bar pepe` ⊂ `bar el rincon de pepe`, 0,9). `name_sim` = 0,35·sim(core) + 0,65·sim(distintivo): así `Peluquería Ana` vs `Peluquería Eva` no puntúa alto solo por compartir «peluquería». Comprobación: JW(`martha`,`marhta`) = 0,9611, el valor de referencia de la literatura.

### 4.4 Tabla de decisión

Puntuación = suma de pesos (ajustados a mano, escala log-odds aproximada):

| Evidencia | Peso | Evidencia | Peso |
|---|---|---|---|
| CIF válido igual | +12 | CIF válido distinto | −12 |
| Teléfono (no centralita) igual | +6 | Teléfonos distintos (ambos presentes) | −1,5 |
| Dominio propio igual | +5 | Dominio distinto | −1 |
| Perfil de red igual | +3 | Nombre ≥0,95 / ≥0,88 / ≥0,80 / ≥0,65 / ≥0,50 / <0,50 | +4 / +3 / +1,5 / 0 / −2 / −4 |
| Distancia ≤50 m / ≤150 / ≤400 / ≤1000 / más | +3 / +2 / +0,5 / −1 / −3 | Calle igual y número igual | +3 |
| Calle igual, número distinto | −3 | Calle igual sin número | +1 |
| CP igual / distinto | +0,5 / −1,5 | Rubro igual / distinto | +0,5 / −5 |

Notas: si uno de los registros es **BORME**, la dirección y el CP solo pueden **sumar** (el domicilio social no es el local). Si falta un dato en cualquiera de los dos, ese término no suma ni resta (idea de `missing_value`).

| Puntuación | Decisión | Qué pasa |
|---|---|---|
| ≥ 9 | **misma** | Se fusionan en automático |
| 5 a < 9 | **probable** | Se fusionan, marcando `enlace_probable` en la procedencia |
| > 2 a < 5 | **dudosa** | Cola de **revisión humana** (nunca se fusiona sola) |
| ≤ 2 | **distinta** | No se une |
| Flag `hermana_mismo_cif` | **distinta** (sede) | Mismo CIF, otra calle/CP/>150 m y sin teléfono común: misma empresa, otro local |
| Flag `posible_hermana` | **distinta** (o dudosa si ≥9) | Mismo nombre (≥0,88) a >400 m sin teléfono común: cadena/franquicia |

Conversión a probabilidad (**sin calibrar**, logística a ojo): `p = 1/(1+exp(-(score-5)/2.2))` → 9 ≈ 0,86; 5 = 0,50; 2 ≈ 0,20. Se calibrará con la cola de revisión.

### 4.5 Agrupación con restricciones

Se ordenan los pares aceptados (misma/probable) por puntuación descendente y se unen con union-find, **pero** antes de unir dos grupos se comprueban **todos los pares cruzados**: si alguno es «distinta» o tiene CIF válido distinto, la unión se rechaza y se anota (`conflicto_en_cluster`). Evita el encadenamiento A~B, B~C con A≠C. Los clusters son pequeños (≤6), así que el coste es despreciable. **BORME actúa de puente por CIF**: en la ficha de ejemplo, BORME–mapas puntúa solo 4,5 (dudosa), pero BORME–web (CIF) 16,5 y la web ata a todo el resto.

### 4.6 Supervivencia por campo (qué fuente gana)

El ganador de cada campo es el **valor con más confianza acumulada**, no la fuente «mejor» a ciegas; la tabla da el **prior** de cada (campo, fuente) (0 = no vale):

| Campo | Prioridad de fuentes (prior) | Regla |
|---|---|---|
| Teléfono | web propia .85 · mapas .80 · OSM .65 · directorio .55 · BORME 0 | Gana el de más confianza; si hay dos distintos se conserva el segundo como `alternativas` (canal 2). Móvil sobre fijo para WhatsApp |
| Web | web/mapas .80-.90 · OSM .65 · directorio .55 | Solo cuenta con verificación (HTTP 200 ×1,1; NXDOMAIN/404 ×0,2). Dominios de red no valen como web |
| Email | web .85 · OSM/mapas .60 · directorio .45 | MX válido ×1; sin MX ×0,3; no comprobado ×0,8 |
| Dirección del **local** | mapas .85 · web .80 · OSM .75 · directorio .60 | BORME **nunca**: va a `direccion_social` |
| Nombre comercial | mapas .85 · web .80 · OSM .75 · directorio .60 · BORME .50 | Variantes de escritura (sim ≥0,85) se suman como apoyo, no como conflicto |
| Razón social | BORME .95 · web .70 · directorio .50 | — |
| CIF | BORME .95 · web .80 · directorio .50 | Solo si pasa la validación del dígito de control |
| Decisor | BORME .75 · web .70 · directorio .40 | Datos personales: tratar con RGPD (ficha legal aparte), caduca a 365 días |

### 4.7 Confianza por dato

Para cada evidencia: `conf = prior(campo,fuente) × decaimiento × método × verificación`, máx. 0,99.

* **Decaimiento** = `0,5^(edad_días / vida_media)` con suelo 0,2. Vidas medias: teléfono 540 d, web 720, email 365, dirección y nombre 1 500, razón social 3 000, CIF sin caducidad, decisor 365. Sin fecha: se supone 730 días.
* **Método**: API 1,0 · dump 0,95 · scrape estructurado 0,9 · scrape con regex 0,8 · LLM 0,7 · inferido 0,5 · manual 1,0.
* **Verificación**: web HTTP 200 ×1,1, 404/410/NXDOMAIN ×0,2; email con MX ×1, sin MX ×0,3; teléfono de centralita ×0,5.
* **Varias fuentes**: se agrupan por **familia** (`maps` y `google_places` son la misma; los directorios que copian de mapas, igual) y dentro de una familia se toma el **máximo** (no son independientes). Entre familias distintas: **noisy-OR** `1 − Π(1 − cᵢ)`.
* **Conflicto**: `conf_final = conf_ganador × (1 − 0,5 × conf_rival)`.

### 4.8 Confianza por ficha

`ficha = existencia × identidad × datos`.
* **existencia** = 0,60 + 0,10 × (familias de fuente distintas), tope 0,95; ×0,3 si hay señal de cierre (`CLOSED_PERMANENTLY`, `disused`, extinción/disolución/baja en BORME) → estado `posible_cierre`; ×0,8 si la web ya no responde. Es lo mismo que mide el `confidence` de Overture (probabilidad de que exista).
* **identidad** = mínimo, sobre los miembros, del **mejor** enlace de cada uno (un registro flojo atado por otro fuerte no hunde la ficha).
* **datos** = media ponderada de las confianzas de campo (teléfono .30, dirección .20, nombre .15, web .15, email .10, CIF .05, decisor .05) sobre la suma de pesos (lo que falta cuenta como 0).
* Además se expone **contacto** = mejor confianza entre teléfono, email y web, que es lo que decide el canal.

### 4.9 Procedencia por campo

Cada campo guarda `procedencia[]` con `fuente`, `fecha`, `metodo` y `verif`, y `alternativas[]` con los valores perdedores. Nunca se sobrescribe el valor original del registro (la normalización vive en `rec['n']`). Es el equivalente a `sources[]` de Overture, pero por campo.

### 4.10 Cadenas, franquicias, sedes, cierres y ejecuciones repetidas

* **Cadenas y franquicias**: mismo nombre (≥0,88), >400 m y **sin teléfono propio común** → `posible_hermana`, no se fusiona. El teléfono de centralita no cuenta como común. Los bloques de >60 registros (ej. un dominio de cadena) se descartan del bloqueo. Señales de cadena en OSM: `brand`, `brand:wikidata` y `branch`.
* **Múltiples sedes**: mismo CIF + distinta calle/CP/distancia = `hermana_mismo_cif` → **una empresa, varias fichas de local**; en el esquema, `empresa.cif` agrupa y cada local tiene su `id`. BORME se adjunta a la **empresa**, no a un local.
* **Cerrados**: señales de cierre bajan `existencia` ×0,3 y marcan `posible_cierre`; el registro viejo de un directorio que sigue «vivo» no gana sobre un `CLOSED_PERMANENTLY` fresco de mapas (por frescura). **Sucesión de negocio** (otro nombre en el mismo local): sale «dudosa» (4,5) y va a revisión.
* **Duplicados entre ejecuciones**: `assign_ids()` hace «history match» como Overture: el cluster hereda el id con más **claves fuertes** compartidas (CIF+CP, teléfono, dominio, geohash+nombre, nombre+CP, `fuente/id_origen`); las claves compartidas por varios ids (dominio de cadena) **no votan**; dos clusters de la misma ejecución nunca comparten id. Medido: con los mismos `src_id` y orden barajado, **100/100** registros conservan id; con todos los `src_id` cambiados (peor caso), **98/100**.

## 5. Resultados sobre los 50 pares (v2, final)

**Pares sueltos**: TP 29 · FP 0 · FN 0 · dudosas 5 (1 positiva + 4 negativas) → precisión **1,000**, recall **0,967** (1,000 si las dudosas se revisan a mano); 28 de 50 pares resueltos en automático. **Pipeline completo** (100 registros, bloqueo + clustering): precisión **0,935**, recall **0,967**; sus 2 «falsos positivos» son un único error real de cluster (`Bar Central` queda unido a `Café/Cafetería Central`, a 58 m y sin rubro en uno de los dos); el FN es el par 20.

Tabla por par (`lab` 1 = misma entidad, `OK` = decisión correcta; «dudosa» se marca `!!` porque no se resuelve sola):

```
 1 OK  lab=1 probable    8.0 abreviatura santo + sin coords      
 2 OK  lab=1 misma      13.5 forma juridica + telefono formatos  
 3 OK  lab=1 misma      19.5 CIF igual                           
 4 OK  lab=1 probable    7.5 Mª = Maria, 30 m                    
 5 OK  lab=1 probable    8.0 orden de tokens                     
 6 OK  lab=1 probable    7.5 web vs BORME solo nombre+direccion  
 7 OK  lab=1 probable    5.5 nombre comercial vs razon social:   
 8 OK  lab=1 misma      11.5 dominio con utm, 90 m               
 9 OK  lab=1 misma      13.5 prefijos de telefono                
10 OK  lab=1 probable    8.0 tokens reordenados                  
11 OK  lab=1 misma      13.5 solo CIF + nombre                   
12 OK  lab=1 probable    8.0 Hnos                                
13 OK  lab=1 probable    8.0 numero en letra/cifra no afecta     
14 OK  lab=1 misma      13.5 movil igual, 60 m                   
15 OK  lab=1 probable    7.5 articulo extra                      
16 OK  lab=1 probable    7.0 Lda. extra                          
17 OK  lab=1 probable    6.5 orden/palabras distintas            
18 OK  lab=1 misma       9.0 dos telefonos del mismo negocio     
19 OK  lab=1 probable    7.5 facil                               
20 !!  lab=1 dudosa      4.5 solo nombre + cp                    nom1.00+4.0 cp+0.5
21 OK  lab=1 probable    6.5 plural + orden, 70 m                
22 OK  lab=1 misma      13.5 telefono igual                      
23 OK  lab=1 misma      19.0 geocodificado a 150+ m              
24 OK  lab=1 misma      12.5 se mudo: direccion vieja            
25 OK  lab=1 probable    7.5 forma juridica larga                
26 OK  lab=1 probable    7.5 S. = San                            
27 OK  lab=1 misma       9.5 dominio del correo                  
28 OK  lab=1 misma       9.5 telefono + cp                       
29 OK  lab=1 probable    8.0 cafe/cafeteria                      
30 OK  lab=1 probable    7.5 cerrado en maps, vivo en directori  
31 OK  lab=0 distinta    1.0 vecinos misma calle                 
32 OK  lab=0 distinta    2.5 mismo nombre y calle, otra ciudad  posible_hermana 
33 OK  lab=0 distinta   -1.5 cadena: otro local 1,9 km          posible_hermana 
34 OK  lab=0 distinta    5.0 franquicia mismo dominio 600 m     posible_hermana 
35 OK  lab=0 distinta   14.5 misma empresa, otro local (hermana hermana_mismo_cif 
36 OK  lab=0 distinta   -1.0 centralita compartida               
37 OK  lab=0 distinta   -6.5 redes distintas                     
38 !!  lab=0 dudosa      3.0 mismo edificio, otro rubro          nom0.87+1.5 d5m+3.0 dir+3.0 cat!=-5.0 cp+0.5
39 OK  lab=0 distinta   -3.0 nombres casi iguales, 1,3 km       posible_hermana 
40 !!  lab=0 dudosa      4.5 sucesion en el mismo local          nom0.58-2.0 d2m+3.0 dir+3.0 cp+0.5
41 OK  lab=0 distinta   -8.0 CIF distinto                        
42 OK  lab=0 distinta   -4.5 telefonos casi iguales              
43 OK  lab=0 distinta   -2.5 misma plataforma de webs            
44 OK  lab=0 distinta   -0.5 mismo nombre, otro rubro            
45 OK  lab=0 distinta   -0.5 mismo local, otro rubro             
46 OK  lab=0 distinta    3.0 otra ciudad                        posible_hermana 
47 OK  lab=0 distinta    4.5 franquicia central                 posible_hermana 
48 OK  lab=0 distinta    2.5 mismo nombre y calle, 50 km        posible_hermana 
49 !!  lab=0 dudosa      2.5 nombres parecidos, 150 m            nom0.97+4.0 d151m+0.5 dir#!=-3.0 cat+0.5 cp+0.5
50 !!  lab=0 dudosa      2.5 mismo nombre, otro CP               nom1.00+4.0 cp!=-1.5
```

Los pares con `!!` son: **20** (solo nombre + CP, sin teléfono ni web: 4,5, dudosa; correcto que pida humano), **38** (mismo portal, `Dental Norte` vs `Gestoría Norte`), **40** (sucesión de negocio), **49** (`Óptica Sol` vs `Óptica Soler`, 150 m) y **50** (mismo nombre, otro CP, sin coordenadas). Ningún falso positivo automático.

**Qué NO demuestra**: 50 pares es muy poco, están diseñados por mí (conozco las trampas) y los pesos se ajustaron viendo los errores. Es una prueba de que el mecanismo funciona y de dónde están sus bordes, no una cifra de producción.

## 6. Ficha fusionada · esquema JSON con confianza por campo

Ejemplo real (salida del código) de una taller con cinco fuentes (BORME, mapas, OSM, directorio y web). Procedencia recortada para legibilidad; el decisor es anonimizado:

```json
{
 "id": "cz_a1b2c3d4e5",
 "estado": "activa",
 "campos": {
  "telefono": {
   "valor": "+34 976 555 012",
   "confianza": 0.889,
   "fuentes": [
    "google",
    "osm",
    "web"
   ],
   "n_fuentes_independientes": 3,
   "procedencia": [
    {
     "fuente": "web",
     "fecha": "2026-11-20",
     "metodo": "scrape_estructurado",
     "verif": {
      "http": 200,
      "mx": true
     }
    },
    {
     "fuente": "maps",
     "fecha": "2026-11-05",
     "metodo": "api",
     "verif": {
      "http": 200
     }
    },
    {
     "fuente": "osm",
     "fecha": "2025-03-02",
     "metodo": "api",
     "verif": null
    }
   ],
   "alternativas": [
    {
     "valor": "976 555 021",
     "confianza": 0.155,
     "fuentes": [
      "dir"
     ]
    }
   ]
  },
  "web": {
   "valor": "talleres-lopez.example",
   "confianza": 0.985,
   "fuentes": [
    "google",
    "web"
   ],
   "n_fuentes_independientes": 2,
   "procedencia": [
    {
     "fuente": "web",
     "fecha": "2026-11-20"
    },
    {
     "fuente": "maps",
     "fecha": "2026-11-05"
    }
   ],
   "alternativas": []
  },
  "email": {
   "valor": "info@talleres-lopez.example",
   "confianza": 0.781,
   "fuentes": [
    "dir",
    "web"
   ],
   "n_fuentes_independientes": 2,
   "procedencia": [
    {
     "fuente": "web",
     "fecha": "2026-11-20"
    },
    {
     "fuente": "directorio",
     "fecha": "2024-06-01"
    }
   ],
   "alternativas": []
  },
  "direccion": {
   "valor": "Avenida de Navarra 45",
   "confianza": 0.988,
   "fuentes": [
    "dir",
    "google",
    "osm",
    "web"
   ],
   "n_fuentes_independientes": 4,
   "procedencia": [
    {
     "fuente": "web",
     "fecha": "2026-11-20"
    },
    {
     "fuente": "maps",
     "fecha": "2026-11-05"
    },
    {
     "fuente": "osm",
     "fecha": "2025-03-02"
    }
   ],
   "alternativas": []
  },
  "nombre": {
   "valor": "Talleres López",
   "confianza": 0.992,
   "fuentes": [
    "dir",
    "google",
    "osm",
    "registro",
    "web"
   ],
   "n_fuentes_independientes": 5,
   "procedencia": [
    {
     "fuente": "web",
     "fecha": "2026-11-20"
    },
    {
     "fuente": "maps",
     "fecha": "2026-11-05"
    },
    {
     "fuente": "borme",
     "fecha": "2026-09-30"
    }
   ],
   "alternativas": []
  },
  "razon_social": {
   "valor": "TALLERES MECANICOS LOPEZ SL",
   "confianza": 0.751,
   "fuentes": [
    "registro"
   ],
   "n_fuentes_independientes": 1,
   "procedencia": [
    {
     "fuente": "borme",
     "fecha": "2026-09-30"
    }
   ],
   "alternativas": []
  },
  "cif": {
   "valor": "B50112234",
   "confianza": 0.932,
   "fuentes": [
    "registro",
    "web"
   ],
   "n_fuentes_independientes": 2,
   "procedencia": [
    {
     "fuente": "web",
     "fecha": "2026-11-20"
    },
    {
     "fuente": "borme",
     "fecha": "2026-09-30"
    }
   ],
   "alternativas": []
  },
  "decisor": {
   "valor": "Persona A (Adm. unico)",
   "confianza": 0.543,
   "fuentes": [
    "registro"
   ],
   "n_fuentes_independientes": 1,
   "procedencia": [
    {
     "fuente": "borme",
     "fecha": "2026-09-30"
    }
   ],
   "alternativas": []
  }
 },
 "confianza": {
  "existencia": 0.95,
  "identidad": 0.939,
  "contacto": 0.985,
  "datos": 0.913,
  "ficha": 0.814
 },
 "registros": [
  {
   "fuente": "borme",
   "src_id": "borme-1"
  },
  {
   "fuente": "maps",
   "src_id": "gp-77"
  },
  {
   "fuente": "osm",
   "src_id": "n-123"
  },
  {
   "fuente": "directorio",
   "src_id": "dir-9"
  },
  {
   "fuente": "web",
   "src_id": "web-1"
  }
 ]
}
```

Enlaces entre las cinco fuentes (puntuación y razones, salida real):

```
scores enlaces min 4.5 max 18.5
borme maps 4.5 dudosa nom0.97+4.0 cp+0.5
borme osm 4.5 dudosa nom0.97+4.0 cp+0.5
borme directorio 4.5 dudosa nom1.00+4.0 cp+0.5
borme web 16.5 misma cif+12.0 nom0.97+4.0 cp+0.5
maps osm 16.5 misma tel+6.0 nom1.00+4.0 d13m+3.0 dir+3.0 cp+0.5
maps directorio 11.0 misma tel!=-1.5 dom+5.0 nom0.97+4.0 dir+3.0 cp+0.5
maps web 18.5 misma tel+6.0 dom+5.0 nom1.00+4.0 dir+3.0 cp+0.5
osm directorio 6.0 probable tel!=-1.5 nom0.97+4.0 dir+3.0 cp+0.5
osm web 13.5 misma tel+6.0 nom1.00+4.0 dir+3.0 cp+0.5
directorio web 11.0 misma tel!=-1.5 dom+5.0 nom0.97+4.0 dir+3.0 cp+0.5
```

Esquema (contrato propuesto para la ficha):

```json
{
  "id": "cz_xxxxxxxxxx",                         // estable entre ejecuciones
  "empresa": {"cif": "B50112234|null", "razon_social": "...", "sedes": ["cz_...", "cz_..."]},
  "estado": "activa | posible_cierre | cerrada_confirmada",
  "campos": {
    "<campo>": {                                  // nombre, razon_social, telefono, web, email, direccion, cif, decisor
      "valor": "texto original de la fuente ganadora",
      "valor_normalizado": "E.164, dominio, calle|numero...",
      "confianza": 0.0,                           // 0-1 tras conflicto
      "fuentes": ["google","osm","web"],          // FAMILIAS independientes
      "n_fuentes_independientes": 3,
      "procedencia": [{"fuente":"maps","fecha":"2026-11-05","metodo":"api","verif":{"http":200}}],
      "alternativas": [{"valor":"...","confianza":0.15,"fuentes":["dir"]}]
    }
  },
  "direccion_social": {"valor":"CALLE ARAGON 3","fuente":"borme"},   // domicilio social, no el local
  "relaciones": [{"tipo":"hermana","id":"cz_...","motivo":"mismo CIF, otro local"}],
  "confianza": {"existencia":0.95,"identidad":0.94,"contacto":0.99,"datos":0.91,"ficha":0.81},
  "revision": {"dudosas": [{"con":"src_id","puntos":4.5,"razones":"nom1.00+4.0 cp+0.5"}]},
  "registros": [{"fuente":"maps","src_id":"gp-77"}],
  "claves": ["cif+cp:...", "tel:+34...", "dom:..."],
  "visto_por_primera_vez": "2026-11-22", "ultima_fusion": "2026-11-22"
}
```
(El prototipo emite los campos `campos`, `estado`, `confianza`, `registros` e `id`; `empresa`, `direccion_social`, `relaciones`, `revision` y `claves` son la especificación que falta enchufar.)

## 7. Recomendación: conector, receta o descarte

| Pieza | Decisión | Motivo |
|---|---|---|
| Motor de fusión (`fusion_engine.py`) | **Conector en código** (núcleo del producto) | Estándar, rápido (5 000 registros ≈ 3 s), determinista, sin claves |
| Overpass API | **Conector en código** | Sin clave, JSON, trae `brand/branch/check_date` |
| BORME sumario + XML | **Conector en código** | Sin clave, estable; decisor y alta/baja; cuidado RGPD |
| Verificación DNS/HTTP (`socket`, `urllib`, DoH para MX) | **Conector en código** | Estándar; sube la confianza de web y email |
| Nominatim | **Conector en código solo para consultas sueltas** (geocodificar una dirección) | 1 req/s y sin barridos |
| Overture Maps | **Extra opcional** (DuckDB/pyarrow) | Gratis y ya conflado, pero fuera de estándar |
| Calibración de pesos (isotónica sobre revisiones humanas) y aprendizaje activo estilo dedupe | **Fase 2** | Hace falta ground truth del propio usuario |
| Embeddings/XGBoost como Overture | **Descartar** por defecto | Rompe «cero dependencias» |
| Fusionar «a la Overture» (promover un solo registro) | **Descartar** | Aquí los datos útiles están repartidos entre fuentes |

## 8. Cómo está montado el banco de prueba (50 pares)

30 positivos: abreviaturas (S./San, Hnos./Hermanos, Mª/María), formas jurídicas (S.L., S.L.U., S.C.P., C.B., «Sociedad Limitada»), orden de tokens, artículos, teléfonos en cuatro formatos, dominio con `utm`, dominio del correo, CIF igual entre BORME y web, nombre comercial vs razón social, coordenadas a 90-180 m, negocio que **se mudó**, registro cerrado frente a directorio viejo. 20 negativos: vecinos de calle, mismo nombre en otra ciudad (y a 50 km), cadena a 1,9 km, franquicia con mismo dominio, misma empresa otro local, centralita compartida, redes sociales distintas, mismo portal otro rubro, sucesión de negocio, CIF distinto, teléfonos casi iguales, plataforma de webs común, nombres casi iguales, franquicia con centralita común. Los registros llevan `source`, `name`, `address`, `cp`, `lat/lon`, `phone`, `web`, `cif`, `cat`, `email`, `status`, `fetched`, `method`, `verif`. Todo está en `fusion_eval.py` (sección 10).

## 9. Código del motor (`fusion_engine.py`, Python estándar)

```python
#!/usr/bin/env python3
"""cazaleads · motor de resolucion de entidades (solo libreria estandar de Python 3.9+).

Piezas: normalizacion -> bloqueo -> similitud -> decision -> clustering con restricciones
        -> supervivencia por campo -> confianza por dato y por ficha -> ids estables entre ejecuciones.
Ninguna parte envia nada ni hace red: las verificaciones DNS/HTTP llegan ya hechas en rec['verif'].
"""
import re, math, hashlib, unicodedata, datetime
from difflib import SequenceMatcher
from itertools import combinations

# ------------------------------------------------------------------ 1. NORMALIZACION
def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))

LEGAL_SUFFIX = re.compile(
    r'[\s,]+(sociedad limitada( unipersonal| laboral| profesional| nueva empresa)?|'
    r'sociedad anonima( laboral| unipersonal)?|sociedad civil( profesional)?|comunidad de bienes|'
    r'sociedad cooperativa|s ?\.? ?l ?\.? ?(u|l|p|ne)? ?\.?|s ?\.? ?a ?\.? ?(u|l)? ?\.?|'
    r's ?\.? ?c ?\.? ?p? ?\.?|c ?\.? ?b ?\.?|s ?\.? ?coop ?\.?)\s*\.?$')
ARTICLES = {'de', 'del', 'la', 'las', 'el', 'los', 'y', 'e', 'en', 'a'}
CATEGORY_WORDS = {'bar', 'restaurante', 'cafeteria', 'cafe', 'panaderia', 'horno', 'peluqueria', 'taller', 'talleres',
                  'tienda', 'clinica', 'centro', 'estudio', 'gestoria', 'asesoria', 'farmacia', 'ferreteria',
                  'fontaneria', 'carpinteria', 'electricidad', 'reformas', 'servicios', 'grupo', 'hermanos', 'hnos',
                  'dental', 'mecanicos', 'academia', 'floristeria', 'libreria', 'pasteleria', 'carniceria'}
ABBREV_TOKEN = {'s': 'san', 'sta': 'santa', 'sto': 'santo', 'hnos': 'hermanos', 'dr': 'doctor', 'dra': 'doctora',
                'gral': 'general', 'avda': 'avenida', 'av': 'avenida', 'cl': 'calle', 'c': 'calle', 'pza': 'plaza',
                'pl': 'plaza', 'plza': 'plaza', 'ctra': 'carretera', 'pso': 'paseo', 'pº': 'paseo', 'po': 'paseo',
                'mª': 'maria', 'ma': 'maria', 'urb': 'urbanizacion', 'pol': 'poligono', 'ind': 'industrial'}

def norm_text(s):
    s = strip_accents((s or '').lower().replace('º', 'o').replace('ª', 'a'))
    s = s.replace('&', ' y ')
    return re.sub(r'\s+', ' ', re.sub(r"[^\w\s./]", ' ', s)).strip()

def norm_name(raw):
    """-> (core, distintivo). core: sin forma juridica ni articulos; distintivo: ademas sin palabras de categoria."""
    s = norm_text(raw)
    s = re.sub(r'\.+$', '', s)
    for _ in range(2):                      # 'x s.l.u.' y 'x sociedad limitada.'
        s = LEGAL_SUFFIX.sub('', s)
    s = s.replace('.', '').replace('/', ' ')
    toks = [ABBREV_TOKEN.get(t, t) for t in s.split()]
    toks = [t for t in toks if t not in ARTICLES]
    core = ' '.join(toks)
    dist = ' '.join(t for t in toks if t not in CATEGORY_WORDS) or core
    return core, dist

def norm_phone(raw):
    """-> (e164 | None, tipo) tipo in movil|fijo|centralita|None. Solo Espana (+34)."""
    if not raw:
        return None, None
    d = re.sub(r'\D', '', raw.split('/')[0].split(';')[0])
    if d.startswith('0034'):
        d = d[4:]
    elif d.startswith('34') and len(d) == 11:
        d = d[2:]
    if len(d) != 9 or d[0] not in '6789':
        return None, None
    if d[:3] in ('900', '901', '902', '800', '803', '806', '807', '905') or d[:2] == '80':
        return '+34' + d, 'centralita'      # no sirve de clave: lo comparten cadenas y gestorias
    return '+34' + d, ('movil' if d[0] in '67' else 'fijo')

AGGREGATORS = {'facebook.com', 'instagram.com', 'linktr.ee', 'wixsite.com', 'business.site', 'google.com', 'goo.gl',
               'paginasamarillas.es', 'tripadvisor.es', 'tripadvisor.com', 'youtube.com', 'x.com', 'twitter.com',
               'tiktok.com', 'linkedin.com', 'wa.me', 'milanuncios.com', 'yelp.es', 'infoempresa.com', 'einforma.com',
               'ejemplo-directorio.example', 'sites.google.com', 'blogspot.com', 'wordpress.com', 'webnode.es'}
PLATFORM_SUBDOMAIN = {'wixsite.com', 'business.site', 'blogspot.com', 'wordpress.com', 'webnode.es', 'myshopify.com'}
FREE_MAIL = {'gmail.com', 'hotmail.com', 'hotmail.es', 'outlook.com', 'outlook.es', 'yahoo.es', 'yahoo.com', 'icloud.com',
             'telefonica.net', 'movistar.es', 'live.com', 'protonmail.com', 'terra.es'}
TWO_LEVEL = {'com.es', 'org.es', 'nom.es', 'gob.es', 'edu.es'}

def norm_domain(raw):
    """-> (clave, es_agregador). Quita esquema, www, puerto, ruta y utm. Redes: dominio+primer segmento."""
    if not raw:
        return None, False
    u = raw.strip().lower()
    u = re.sub(r'^[a-z]+://', '', u)
    u = u.split('?')[0].split('#')[0]
    host, _, path = u.partition('/')
    host = re.sub(r':\d+$', '', host).replace('www.', '', 1) if host.startswith('www.') else re.sub(r':\d+$', '', host)
    parts = host.split('.')
    last2 = '.'.join(parts[-2:])
    reg = '.'.join(parts[-3:]) if last2 in TWO_LEVEL and len(parts) >= 3 else last2
    if reg in PLATFORM_SUBDOMAIN:            # el subdominio ES la identidad: barlola.wixsite.com != barluna.wixsite.com
        return host, False
    if reg in AGGREGATORS:
        seg = path.strip('/').split('/')[0]
        return (reg + '/' + seg if seg else None), True
    return reg, False

def mx_ok(doh_json):
    """Respuesta de DNS-over-HTTPS (dns.google/resolve?type=MX) -> True/False. MX nulo '0 .' = el dominio NO recibe correo."""
    ans = [a['data'] for a in (doh_json or {}).get('Answer', []) if a.get('type') == 15]
    return any(not d.strip().endswith(' .') and d.split()[-1] != '.' for d in ans)

def norm_email_domain(email):
    if not email or '@' not in email:
        return None
    return email.rsplit('@', 1)[1].strip().lower()

def cif_valid(raw):
    """Valida CIF (personas juridicas), NIF y NIE. -> (valido, tipo)."""
    if not raw:
        return False, None
    c = re.sub(r'[\s.-]', '', raw.upper())
    if re.fullmatch(r'[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]', c):
        digs = [int(x) for x in c[1:8]]
        odd = sum(sum(divmod(2 * d, 10)) for d in digs[0::2])      # posiciones 1,3,5,7
        even = sum(digs[1::2])
        k = (10 - (odd + even) % 10) % 10
        letter = 'JABCDEFGHI'[k]
        if c[0] in 'PQRSNW':
            ok = c[8] == letter
        elif c[0] in 'ABEH':
            ok = c[8] == str(k)
        else:
            ok = c[8] in (str(k), letter)
        return ok, 'CIF'
    m = re.fullmatch(r'([XYZ]?)(\d{7,8})([A-Z])', c)
    if m:
        pre, num, l = m.groups()
        n = int(({'X': '0', 'Y': '1', 'Z': '2'}.get(pre, '')) + num)
        return 'TRWAGMYFPDXBNJZSQVHLCKE'[n % 23] == l, ('NIE' if pre else 'NIF')
    return False, None

STREET_TYPES = {'calle', 'avenida', 'plaza', 'carretera', 'paseo', 'camino', 'ronda', 'travesia', 'urbanizacion',
                'poligono', 'callejon', 'glorieta', 'bulevar'}

def norm_address(raw):
    """-> (tipo, nombre_calle, numero). Tolera 'C/', 'Avda.', 'n.o', 's/n', coma y piso."""
    if not raw:
        return None, None, None
    s = norm_text(raw)
    s = re.sub(r'\bc ?/', 'calle ', s)
    s = re.sub(r'\bs ?/ ?n\b', ' sn ', s)
    s = re.sub(r'\b(numero|num|nro|no)\b\.?', ' ', s)
    s = s.replace('/', ' ').replace('.', ' ')
    toks = [ABBREV_TOKEN.get(t, t) for t in s.split()]
    num = None
    for i, t in enumerate(toks):
        if re.fullmatch(r'\d+[a-z]?|sn', t) and i > 0:
            num = t
            toks = toks[:i]
            break
    tipo = toks[0] if toks and toks[0] in STREET_TYPES else None
    if tipo:
        toks = toks[1:]
    toks = [t for t in toks if t not in ARTICLES]
    return tipo, ' '.join(toks), num

_B32 = '0123456789bcdefghjkmnpqrstuvwxyz'
def geohash(lat, lon, prec=7):
    la, lo, bits, ch, even, out = [-90.0, 90.0], [-180.0, 180.0], 0, 0, True, []
    while len(out) < prec:
        rng, v = (lo, lon) if even else (la, lat)
        mid = (rng[0] + rng[1]) / 2
        if v >= mid:
            ch = ch * 2 + 1; rng[0] = mid
        else:
            ch = ch * 2; rng[1] = mid
        even = not even; bits += 1
        if bits == 5:
            out.append(_B32[ch]); bits = ch = 0
    return ''.join(out)

def geohash_cell(prec=7):
    # tamano de celda en grados: 5*prec bits repartidos entre lon (ceil) y lat (floor)
    b = 5 * prec
    return 180.0 / 2 ** (b // 2), 360.0 / 2 ** ((b + 1) // 2)

def geohash_with_neighbors(lat, lon, prec=7):
    dla, dlo = geohash_cell(prec)
    return {geohash(lat + i * dla, lon + j * dlo, prec) for i in (-1, 0, 1) for j in (-1, 0, 1)}

def haversine_m(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))

def normalize(rec):
    """Anade rec['n'] con todo lo normalizado; no toca los valores originales (procedencia intacta)."""
    n = {}
    n['core'], n['dist'] = norm_name(rec.get('name'))
    n['tel'], n['tel_tipo'] = norm_phone(rec.get('phone'))
    n['dom'], n['dom_agreg'] = norm_domain(rec.get('web'))
    n['mail_dom'] = norm_email_domain(rec.get('email'))
    if not n['dom'] and n['mail_dom'] and n['mail_dom'] not in FREE_MAIL:
        n['dom'], n['dom_agreg'] = n['mail_dom'], False      # el dominio del correo propio vale como dominio
    n['cat'] = rec.get('cat')
    ok, _ = cif_valid(rec.get('cif'))
    n['cif'] = re.sub(r'[\s.-]', '', rec['cif'].upper()) if ok else None
    n['cif_invalido'] = bool(rec.get('cif')) and not ok
    n['tipo'], n['calle'], n['num'] = norm_address(rec.get('address'))
    n['cp'] = rec.get('cp')
    n['pos'] = (rec['lat'], rec['lon']) if rec.get('lat') is not None else None
    n['geo7'] = geohash(rec['lat'], rec['lon'], 7) if n['pos'] else None
    rec['n'] = n
    return rec

# ------------------------------------------------------------------ 2. SIMILITUD
def jaro(a, b):
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    w = max(max(len(a), len(b)) // 2 - 1, 0)
    ma, mb = [False] * len(a), [False] * len(b)
    m = 0
    for i, ca in enumerate(a):
        for j in range(max(0, i - w), min(len(b), i + w + 1)):
            if not mb[j] and b[j] == ca:
                ma[i] = mb[j] = True; m += 1; break
    if not m:
        return 0.0
    t, k = 0, 0
    for i in range(len(a)):
        if ma[i]:
            while not mb[k]:
                k += 1
            if a[i] != b[k]:
                t += 1
            k += 1
    return (m / len(a) + m / len(b) + (m - t / 2) / m) / 3

def jaro_winkler(a, b, p=0.1):
    j = jaro(a, b)
    if j <= 0.7:
        return j
    l = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        l += 1
    return j + l * p * (1 - j)

def tok_sorted(s):
    return ' '.join(sorted(s.split()))

def str_sim(a, b):
    """Mejor de: Jaro-Winkler, SequenceMatcher, JW con tokens ordenados, solapamiento de tokens."""
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    overlap = len(ta & tb) / min(len(ta), len(tb))          # 'bar pepe' vs 'bar el rincon de pepe'
    contain = 0.9 * overlap if overlap == 1 and min(len(ta), len(tb)) >= 2 else 0.0
    return max(jaro_winkler(a, b), SequenceMatcher(None, a, b).ratio(),
               jaro_winkler(tok_sorted(a), tok_sorted(b)), contain)

def name_sim(na, nb):
    s_core = str_sim(na['core'], nb['core'])
    s_dist = str_sim(na['dist'], nb['dist'])
    if na['dist'] == na['core'] and nb['dist'] == nb['core']:
        return s_core
    return 0.35 * s_core + 0.65 * s_dist        # 'Peluqueria Ana' vs 'Peluqueria Eva' no deben puntuar alto

# ------------------------------------------------------------------ 3. BLOQUEO
def blocking_keys(rec):
    n, ks = rec['n'], set()
    if n['tel'] and n['tel_tipo'] != 'centralita':
        ks.add('tel:' + n['tel'])
    if n['dom'] and not n['dom_agreg']:
        ks.add('dom:' + n['dom'])
    elif n['dom'] and n['dom_agreg']:
        ks.add('soc:' + n['dom'])
    if n['cif']:
        ks.add('cif:' + n['cif'])
    if n['pos']:
        for g in geohash_with_neighbors(*n['pos']):
            ks.add('geo:' + g)
    if n['cp'] and n['dist']:
        ks.add('cpi:%s|%s' % (n['cp'], n['dist'][:1]))
    if n['calle'] and n['num'] and n['cp']:
        ks.add('adr:%s|%s|%s' % (n['cp'], n['calle'][:12], n['num']))
    return ks

def candidate_pairs(recs, max_block=60):
    """Indice invertido por clave; descarta bloques gigantes (cadenas) para no explotar."""
    idx, big = {}, set()
    for i, r in enumerate(recs):
        for k in blocking_keys(r):
            idx.setdefault(k, []).append(i)
    pairs = set()
    for k, ids in idx.items():
        if len(ids) > max_block:
            big.add(k); continue
        for a, b in combinations(ids, 2):
            if recs[a]['source'] == recs[b]['source'] and recs[a].get('src_id') == recs[b].get('src_id') and recs[a].get('src_id'):
                continue
            pairs.add((a, b))
    return pairs, big

# ------------------------------------------------------------------ 4. DECISION
W = dict(cif_eq=12, cif_conf=-12, tel_eq=6, tel_conf=-1.5, dom_eq=5, dom_conf=-1.0, soc_eq=3,
         dist50=3, dist150=2, dist400=0.5, dist1000=-1.0, dist_far=-3.0,
         adr_eq=3, adr_num_conf=-3, adr_street_eq=2, cp_eq=0.5, cp_conf=-1.5)
NAME_TABLE = [(0.95, 4.0), (0.88, 3.0), (0.80, 1.5), (0.65, 0.0), (0.50, -2.0), (0.0, -4.0)]
T_SAME, T_PROB, T_DIST = 9.0, 5.0, 2.0

def score_pair(a, b, w=W):
    """Suma de pesos tipo Fellegi-Sunter fijados a mano. -> (score, razones, flags)."""
    na, nb, s, why, fl = a['n'], b['n'], 0.0, [], set()
    def add(v, t):
        nonlocal s; s += v; why.append('%s%+.1f' % (t, v))
    if na['cif'] and nb['cif']:
        add(w['cif_eq'], 'cif') if na['cif'] == nb['cif'] else add(w['cif_conf'], 'cif!=')
    if na['tel'] and nb['tel'] and 'centralita' not in (na['tel_tipo'], nb['tel_tipo']):
        add(w['tel_eq'], 'tel') if na['tel'] == nb['tel'] else add(w['tel_conf'], 'tel!=')
    if na['dom'] and nb['dom']:
        if na['dom'] == nb['dom']:
            add(w['soc_eq'] if na['dom_agreg'] else w['dom_eq'], 'dom')
        elif not (na['dom_agreg'] or nb['dom_agreg']):
            add(w['dom_conf'], 'dom!=')
    social = 'borme' in (a['source'], b['source'])      # domicilio social != local: solo suma si coincide, nunca resta
    ns = name_sim(na, nb)
    add(next(v for th, v in NAME_TABLE if ns >= th), 'nom%.2f' % ns)
    d = None
    if na['pos'] and nb['pos']:
        d = haversine_m(na['pos'], nb['pos'])
        add(w['dist50'] if d <= 50 else w['dist150'] if d <= 150 else w['dist400'] if d <= 400
            else w['dist1000'] if d <= 1000 else w['dist_far'], 'd%dm' % d)
    if na['calle'] and nb['calle']:
        cs = str_sim(na['calle'], nb['calle'])
        if cs >= 0.85 and na['num'] and nb['num']:
            if na['num'] == nb['num']:
                add(w['adr_eq'], 'dir')
            elif not social:
                add(w['adr_num_conf'], 'dir#!=')
        elif cs >= 0.85:
            add(w['adr_street_eq'] - 1, 'calle')
    if na['cat'] and nb['cat']:
        add(0.5, 'cat') if na['cat'] == nb['cat'] else add(-5.0, 'cat!=')
    if na['cp'] and nb['cp']:
        if na['cp'] == nb['cp']:
            add(w['cp_eq'], 'cp')
        elif not social:
            add(w['cp_conf'], 'cp!=')
    tel_comun = bool(na['tel'] and na['tel'] == nb['tel'] and na['tel_tipo'] != 'centralita')
    if ns >= 0.88 and d is not None and d > 400 and not tel_comun:
        fl.add('posible_hermana')          # misma marca, otro local: cadena o franquicia
    if na['cif'] and na['cif'] == nb['cif'] and not tel_comun:
        otra_calle = not social and na['calle'] and nb['calle'] and str_sim(na['calle'], nb['calle']) < 0.6
        otro_cp = not social and na['cp'] and nb['cp'] and na['cp'] != nb['cp']
        if (d is not None and d > 150 and not social) or otra_calle or otro_cp:
            fl.add('hermana_mismo_cif')      # misma empresa (CIF), otro local: se enlaza como sede, no se fusiona
    return s, why, fl, ns

def decide(score, flags=(), t=(T_SAME, T_PROB, T_DIST)):
    if 'hermana_mismo_cif' in flags:
        return 'distinta'                                    # mismo CIF != mismo local
    if 'posible_hermana' in flags:
        return 'dudosa' if score >= t[0] else 'distinta'     # misma marca lejos y sin telefono comun: sede distinta
    return 'misma' if score >= t[0] else 'probable' if score >= t[1] else 'dudosa' if score > t[2] else 'distinta'

def p_match(score):
    """Logistica a ojo (SIN calibrar): 9 -> 0.85, 5 -> 0.5, 1 -> 0.12. Calibrar con revisiones humanas."""
    return 1 / (1 + math.exp(-(score - 5) / 2.2))

# ------------------------------------------------------------------ 5. CLUSTERING CON RESTRICCIONES
def cluster(recs, pairs, accept=('misma', 'probable')):
    parent = list(range(len(recs)))
    members = {i: {i} for i in range(len(recs))}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    scored = []
    for a, b in pairs:
        sc, why, fl, ns = score_pair(recs[a], recs[b])
        scored.append((sc, a, b, decide(sc, fl), fl, why))
    scored.sort(reverse=True)
    rejected = []
    for sc, a, b, dec, fl, why in scored:
        if dec not in accept:
            continue
        ra, rb = find(a), find(b)
        if ra == rb:
            continue
        # restriccion: ningun par cruzado puede ser claramente distinto (evita encadenamiento A~B, B~C, A!=C)
        bad = None
        for x in members[ra]:
            for y in members[rb]:
                s2, _, f2, _ = score_pair(recs[x], recs[y])
                if decide(s2, f2) == 'distinta' or (recs[x]['n']['cif'] and recs[y]['n']['cif'] and recs[x]['n']['cif'] != recs[y]['n']['cif']):
                    bad = (x, y); break
            if bad: break
        if bad:
            rejected.append((a, b, 'conflicto_en_cluster', bad)); continue
        parent[rb] = ra; members[ra] |= members.pop(rb)
    return [sorted(m) for m in members.values()], scored, rejected

# ------------------------------------------------------------------ 6. SUPERVIVENCIA Y CONFIANZA
SOURCE_FAMILY = {'osm': 'osm', 'maps': 'google', 'google_places': 'google', 'directorio': 'dir', 'paginasamarillas': 'dir',
                 'borme': 'registro', 'web': 'web', 'overture': 'overture', 'foursquare': 'overture'}
PRIOR = {  # fiabilidad base del (campo, fuente): 0 = no vale para ese campo
    'telefono':  {'web': .85, 'maps': .80, 'google_places': .80, 'osm': .65, 'directorio': .55, 'overture': .55, 'borme': 0},
    'web':       {'web': .90, 'maps': .80, 'google_places': .80, 'osm': .65, 'directorio': .55, 'overture': .55, 'borme': 0},
    'email':     {'web': .85, 'directorio': .45, 'osm': .60, 'maps': .60, 'borme': 0},
    'direccion': {'maps': .85, 'google_places': .85, 'web': .80, 'osm': .75, 'directorio': .60, 'overture': .60, 'borme': 0},
    'nombre':    {'maps': .85, 'google_places': .85, 'web': .80, 'osm': .75, 'directorio': .60, 'overture': .60, 'borme': .50},
    'razon_social': {'borme': .95, 'web': .70, 'directorio': .50},
    'cif':       {'borme': .95, 'web': .80, 'directorio': .50},
    'decisor':   {'borme': .75, 'web': .70, 'directorio': .40},
}
HALF_LIFE_DAYS = {'telefono': 540, 'web': 720, 'email': 365, 'direccion': 1500, 'nombre': 1500, 'razon_social': 3000,
                  'cif': 9999, 'decisor': 365}
METHOD = {'api': 1.0, 'dump': 0.95, 'scrape_estructurado': 0.9, 'scrape_regex': 0.8, 'llm': 0.7, 'inferido': 0.5, 'manual': 1.0}
FIELD_WEIGHT = {'nombre': .15, 'telefono': .30, 'web': .15, 'direccion': .20, 'email': .10, 'cif': .05, 'decisor': .05}

def age_days(date_s, today):
    if not date_s:
        return 730
    return max((today - datetime.date.fromisoformat(date_s)).days, 0)

def evidence_conf(field, ev, today):
    prior = PRIOR.get(field, {}).get(ev['source'], 0.4)
    decay = max(0.5 ** (age_days(ev.get('fetched'), today) / HALF_LIFE_DAYS[field]), 0.2)
    m = METHOD.get(ev.get('method', 'scrape_estructurado'), 0.8)
    v = ev.get('verif', {})
    vf = 1.0
    if field == 'web':
        vf = 1.1 if v.get('http') == 200 else 0.2 if v.get('http') in (404, 410, 0) or v.get('dns') is False else 1.0
    if field == 'email':
        vf = 1.0 if v.get('mx') else 0.3 if v.get('mx') is False else 0.8
    if field == 'telefono' and v.get('tipo') == 'centralita':
        vf = 0.5
    return min(prior * decay * m * vf, 0.99)

def noisy_or_by_family(items):
    """items: [(familia, conf)]. Dentro de una familia (maps y sus clones) se toma el maximo: no son independientes."""
    best = {}
    for fam, c in items:
        best[fam] = max(best.get(fam, 0), c)
    p = 1.0
    for c in best.values():
        p *= (1 - c)
    return 1 - p, sorted(best)

def field_value_key(field, value):
    if field == 'telefono': return norm_phone(value)[0]
    if field == 'web': return norm_domain(value)[0]
    if field == 'email': return (value or '').lower().strip()
    if field in ('nombre', 'razon_social'): return norm_name(value)[0]
    if field == 'direccion':
        t, c, n = norm_address(value); return '%s|%s' % (c, n)
    if field == 'cif': return re.sub(r'[\s.-]', '', value.upper())
    return norm_text(value)

def collect_evidence(cluster_recs):
    """Convierte registros en evidencias por campo (valor original + fuente + fecha + metodo)."""
    out = {f: [] for f in PRIOR}
    for r in cluster_recs:
        base = dict(source=r['source'], fetched=r.get('fetched'), method=r.get('method', 'scrape_estructurado'),
                    verif=r.get('verif', {}), src_id=r.get('src_id'))
        for f, key in (('telefono', 'phone'), ('web', 'web'), ('email', 'email'), ('direccion', 'address'),
                       ('cif', 'cif'), ('decisor', 'decisor')):
            if r.get(key) and (f != 'cif' or r['n']['cif']):
                out[f].append(dict(base, value=r[key]))
        if r.get('name'):
            out['razon_social' if r['source'] == 'borme' else 'nombre'].append(dict(base, value=r['name']))
            if r['source'] == 'borme':
                out['nombre'].append(dict(base, value=r['name']))
        if r['source'] == 'borme' and r.get('address'):       # domicilio social no es el local
            out['direccion'] = [e for e in out['direccion'] if not (e['source'] == 'borme' and e['value'] == r['address'])]
    return out

def survive(field, evidences, today):
    groups = {}
    for e in evidences:
        k = field_value_key(field, e['value'])
        if k:
            groups.setdefault(k, []).append(e)
    if not groups:
        return None
    if field in ('nombre', 'razon_social', 'direccion'):       # variantes de escritura = misma afirmacion, no conflicto
        keys = sorted(groups, key=lambda k: -len(groups[k]))
        for i, k in enumerate(keys):
            if k in groups:
                for k2 in keys[i + 1:]:
                    if k2 in groups and str_sim(k, k2) >= 0.85:
                        groups[k] += groups.pop(k2)
    scored = []
    for k, evs in groups.items():
        confs = [(SOURCE_FAMILY.get(e['source'], e['source']), evidence_conf(field, e, today)) for e in evs]
        c, fams = noisy_or_by_family(confs)
        newest = max(e.get('fetched') or '0000' for e in evs)
        scored.append((c, newest, k, evs, fams))
    scored.sort(reverse=True)
    c, newest, k, evs, fams = scored[0]
    rival = scored[1][0] if len(scored) > 1 else 0.0
    conf = round(c * (1 - 0.5 * rival), 3)         # valores en conflicto bajan la confianza del ganador
    win = max(evs, key=lambda e: (evidence_conf(field, e, today), e.get('fetched') or ''))
    return dict(valor=win['value'], confianza=conf, fuentes=fams, n_fuentes_independientes=len(fams),
                procedencia=[dict(fuente=e['source'], fecha=e.get('fetched'), metodo=e.get('method'),
                                  verif=e.get('verif') or None) for e in sorted(evs, key=lambda e: e.get('fetched') or '', reverse=True)],
                alternativas=[dict(valor=s[3][0]['value'], confianza=round(s[0], 3), fuentes=s[4]) for s in scored[1:3]])

CLOSED_WORDS = ('CLOSED_PERMANENTLY', 'disused', 'extincion', 'disolucion', 'cese', 'baja')

def existence(cluster_recs, today):
    fams = {SOURCE_FAMILY.get(r['source'], r['source']) for r in cluster_recs}
    p = min(0.60 + 0.10 * len(fams), 0.95)
    closed = [r for r in cluster_recs if any(w in (r.get('status') or '') for w in CLOSED_WORDS)]
    status = 'activa'
    if closed:
        p *= 0.3; status = 'posible_cierre'
    webs = [r for r in cluster_recs if r.get('verif', {}).get('http') in (404, 410, 0) or r.get('verif', {}).get('dns') is False]
    if webs and not closed:
        p *= 0.8
    return round(p, 3), status

def identity_conf(cluster_recs, link_scores):
    """link_scores: {(i,j): score} con indices locales. Cada registro debe estar bien atado a ALGUN otro:
    identidad = min sobre miembros del mejor enlace de cada uno (un registro flojo no hunde al resto si otro lo ata)."""
    n = len(cluster_recs)
    if n == 1:
        return 1.0
    best = [0.0] * n
    for (i, j), sc in link_scores.items():
        best[i] = max(best[i], p_match(sc)); best[j] = max(best[j], p_match(sc))
    return round(min(best), 3)

def merge_cluster(cluster_recs, link_scores, today, ficha_id=None):
    ev = collect_evidence(cluster_recs)
    campos = {}
    for f in ev:
        r = survive(f, ev[f], today)
        if r:
            campos[f] = r
    p_exist, status = existence(cluster_recs, today)
    ident = identity_conf(cluster_recs, link_scores)
    num = sum(FIELD_WEIGHT[f] * campos[f]['confianza'] for f in FIELD_WEIGHT if f in campos)
    den = sum(FIELD_WEIGHT.values())
    contacto = max([campos[f]['confianza'] for f in ('telefono', 'email', 'web') if f in campos] or [0])
    return dict(id=ficha_id, estado=status, campos=campos,
                confianza=dict(existencia=p_exist, identidad=ident, contacto=round(contacto, 3),
                               datos=round(num / den, 3), ficha=round(p_exist * ident * (num / den), 3)),
                registros=[dict(fuente=r['source'], src_id=r.get('src_id')) for r in cluster_recs])

# ------------------------------------------------------------------ 7. IDS ESTABLES ENTRE EJECUCIONES
def strong_keys(recs):
    ks = set()
    for r in recs:
        n = r['n']
        if n['cif'] and n['cp']: ks.add('cif+cp:%s|%s' % (n['cif'], n['cp']))
        if n['tel'] and n['tel_tipo'] != 'centralita': ks.add('tel:' + n['tel'])
        if n['dom'] and not n['dom_agreg']: ks.add('dom:' + n['dom'])
        if n['geo7'] and n['dist']: ks.add('geo+nom:%s|%s' % (n['geo7'], n['dist'][:8]))
        if n['cp'] and n['dist']: ks.add('nom+cp:%s|%s' % (n['dist'], n['cp']))      # clave debil: solo vota si es unica
        if r.get('src_id'): ks.add('src:%s/%s' % (r['source'], r['src_id']))
    return ks

def assign_ids(clusters_recs, registry):
    """registry: {id: set(claves)}. Un cluster hereda el id con mas claves fuertes en comun (history match).
    Claves compartidas por varios ids (dominio de cadena, centralita) son ambiguas: no votan ni se registran.
    Dos clusters de la misma ejecucion nunca comparten id."""
    owner = {}
    for fid, kk in registry.items():
        for k in kk:
            owner.setdefault(k, set()).add(fid)
    out, taken = [], set()
    for recs in clusters_recs:
        ks = strong_keys(recs)
        votes = {}
        for k in ks:
            o = owner.get(k, ())
            if len(o) == 1:
                fid = next(iter(o)); votes[fid] = votes.get(fid, 0) + 1
        cands = sorted((f for f in votes if f not in taken), key=lambda f: (-votes[f], f))
        if cands:
            fid = cands[0]
        else:
            fid = 'cz_' + hashlib.sha1(('|'.join(sorted(ks)) + str(len(registry))).encode()).hexdigest()[:10]
            registry[fid] = set()
        taken.add(fid)
        for k in ks:
            if not owner.get(k) or owner[k] == {fid}:
                registry[fid].add(k); owner.setdefault(k, set()).add(fid)
        out.append(fid)
    return out

# ------------------------------------------------------------------ 8. PIPELINE
def resolve(recs, today=None):
    today = today or datetime.date(2026, 11, 22)
    for r in recs:
        normalize(r)
    pairs, big = candidate_pairs(recs)
    cl, scored, rejected = cluster(recs, pairs)
    link = {(a, b): sc for sc, a, b, dec, fl, why in scored}
    fichas = []
    for members in cl:
        pos = {m: k for k, m in enumerate(members)}
        scs = {(pos[a], pos[b]): link[(a, b)] for a, b in combinations(members, 2) if (a, b) in link}
        fichas.append(merge_cluster([recs[i] for i in members], scs, today))
    dudosas = [(a, b, round(sc, 1), why) for sc, a, b, dec, fl, why in scored if dec == 'dudosa']
    return dict(clusters=cl, fichas=fichas, pairs=pairs, scored=scored, dudosas=dudosas, rejected=rejected, big_blocks=big)
```

## 10. Código de la evaluación (`fusion_eval.py`)

```python
#!/usr/bin/env python3
"""Banco sintetico anonimizado: 50 pares etiquetados (30 misma entidad, 20 distinta). Todo inventado.
Telefonos 976 55x xxx y dominios .example: ficticios. Coordenadas: rejilla alrededor del centro de Zaragoza."""
import sys, json, datetime
sys.path.insert(0, '.')
from itertools import combinations
import fusion_engine as fe

_n = [0]
def R(src, name, address=None, cp=None, ll=None, phone=None, web=None, cif=None, cat=None, email=None, status=None,
      fetched='2026-10-15', method=None, verif=None, decisor=None):
    _n[0] += 1
    return dict(source=src, src_id='%s-%03d' % (src, _n[0]), name=name, address=address, cp=cp,
                lat=ll[0] if ll else None, lon=ll[1] if ll else None, phone=phone, web=web, cif=cif, cat=cat,
                email=email, status=status, fetched=fetched, method=method or ('api' if src in ('osm', 'maps') else 'scrape_estructurado'),
                verif=verif or {}, decisor=decisor)

Z = (41.6500, -0.8800)      # origen; 0.001 lat = 111 m, 0.001 lon = 83 m
def at(dn_m=0, de_m=0):
    return (round(Z[0] + dn_m / 111000, 6), round(Z[1] + de_m / 83000, 6))

# (etiqueta 1=misma / 0=distinta, registro A, registro B, nota)
PAIRS = [
 # ---------------- misma entidad (30)
 (1, R('osm', 'Horno San Valero', 'Calle Mayor 14', '50001', at(0, 0), cat='panaderia'),
     R('directorio', 'Panadería Horno S. Valero', 'C/ Mayor, 14', '50001', None, '976 55 50 01', cat='panaderia'), 'abreviatura santo + sin coords'),
 (1, R('directorio', 'Talleres Mecánicos López, S.L.', 'Avda. Navarra 45', '50010', None, '976 555 012'),
     R('maps', 'Talleres Lopez', 'Avenida de Navarra, 45', '50010', at(900, 400), '+34976555012'), 'forma juridica + telefono formatos'),
 (1, R('borme', 'CLINICA DENTAL SONRISA SLP', 'CALLE CONDE ARANDA 8', '50003', None, cif='B12345674'),
     R('web', 'Clínica Dental Sonrisa', 'C/ Conde de Aranda, nº 8, 1º', '50003', None, cif='B12345674', web='https://www.clinicasonrisa.example/'), 'CIF igual'),
 (1, R('osm', 'Peluquería Mª Carmen', 'Calle Delicias 33', '50009', at(300, -500)),
     R('maps', 'Peluqueria Maria Carmen', None, '50009', at(320, -520)), 'Mª = Maria, 30 m'),
 (1, R('maps', 'Bar El Rincón de Pepe', 'Calle Alfonso I 21', '50003', at(-200, 100), cat='bar'),
     R('directorio', 'El Rincon De Pepe Bar', 'C/ Alfonso I, 21', '50003', None, cat='bar'), 'orden de tokens'),
 (1, R('web', 'Ferretería Industrial Arga', 'Av. Alcalde Caballero 23', '50014', None, web='arga-ferreteria.example'),
     R('borme', 'FERRETERIA INDUSTRIAL ARGA SL', 'AVDA. ALCALDE CABALLERO 23', '50014', None), 'web vs BORME solo nombre+direccion'),
 (1, R('maps', 'Gestoría Pilar R.', 'Calle Coso 60', '50004', at(50, 50), '976 555 040'),
     R('directorio', 'Asesoramientos y Servicios del Ebro S.L.', 'Calle Coso 60', '50004', None, '976555040'), 'nombre comercial vs razon social: solo tel+dir'),
 (1, R('osm', 'Cafetería Luna Plena', None, '50005', at(700, 300), web='https://www.cafeteria-lunaplena.example/?utm_source=google'),
     R('directorio', 'Cafeteria Luna Plena', None, '50005', at(780, 310), web='cafeteria-lunaplena.example'), 'dominio con utm, 90 m'),
 (1, R('maps', 'Floristería Las Delicias', 'Calle Delicias 10', '50009', at(310, -480), '(+34) 976 55 50 33'),
     R('directorio', 'Floristeria Delicias', 'C/ Delicias 10', '50009', None, '0034976555033'), 'prefijos de telefono'),
 (1, R('maps', 'Academia Idiomas Atlántico', 'Calle San Miguel 5', '50001', at(100, -60), cat='academia'),
     R('osm', 'Atlántico Academia de Idiomas', None, '50001', at(120, -30), cat='academia'), 'tokens reordenados'),
 (1, R('borme', 'REFORMAS INTEGRALES BEIRA, S.L.U.', 'CL GRAN VIA 40', '50005', None, cif='B50112234'),
     R('web', 'Reformas Beira', None, None, None, cif='B50112234', web='reformasbeira.example'), 'solo CIF + nombre'),
 (1, R('directorio', 'Carnicería Hermanos Gómez', 'Calle Predicadores 7', '50003', None, cat='carniceria'),
     R('maps', 'Carniceria Hnos. Gomez', 'Calle Predicadores 7', '50003', at(600, 150), cat='carniceria'), 'Hnos'),
 (1, R('osm', 'Restaurante La Parra', 'Calle Cinco de Marzo 9', '50004', at(-300, 250), cat='restaurante'),
     R('maps', 'La Parra Restaurante', 'Calle 5 de Marzo, 9', '50004', at(-290, 260), cat='restaurante'), 'numero en letra/cifra no afecta'),
 (1, R('directorio', 'Taller Chapa y Pintura Ebro C.B.', 'Pol. Ind. Cogullada, nave 4', '50014', None, '+34 650 55 50 70'),
     R('maps', 'Chapa y Pintura Ebro', 'Poligono Cogullada nave 4', '50014', at(1500, 900), '650555070'), 'movil igual, 60 m'),
 (1, R('maps', 'Librería Pasaje', 'Paseo Independencia 12', '50004', at(250, 120)),
     R('directorio', 'LIBRERIA EL PASAJE', 'Pº Independencia, 12', '50004', None), 'articulo extra'),
 (1, R('osm', 'Farmacia Lda. Ruiz', 'Calle Mayor 3', '50001', at(30, -10), cat='farmacia'),
     R('maps', 'Farmacia Ruiz', 'Calle Mayor 3', '50001', at(40, -20), cat='farmacia'), 'Lda. extra'),
 (1, R('web', 'Estudio Arquitectura Moreno y Asociados', 'Calle Costa 11', '50001', None, web='morenoasociados.example'),
     R('borme', 'MORENO Y ASOCIADOS ARQUITECTOS SLP', 'CALLE COSTA 11', '50001', None), 'orden/palabras distintas'),
 (1, R('maps', 'Pastelería Dulce Aragón', 'Calle Heroísmo 4', '50003', at(-500, 700), '976 555 091'),
     R('directorio', 'Pasteleria Dulce Aragon', 'C/ Heroismo 4', '50003', at(-500, 700), '612 555 092'), 'dos telefonos del mismo negocio'),
 (1, R('osm', 'Bar Los Arcos', None, '50006', at(520, 600)),
     R('maps', 'Bar Los Arcos', None, '50006', at(530, 610)), 'facil'),
 (1, R('directorio', 'Clínica Veterinaria Huellas', None, '50007', None, '976 555 110'),
     R('web', 'Clinica Veterinaria Huellas SL', None, '50007', None, web='huellasvet.example'), 'solo nombre + cp'),
 (1, R('maps', 'Taller Hnos. Ibáñez', 'Calle Pignatelli 2', '50004', at(200, -300)),
     R('osm', 'Talleres Ibañez Hermanos', None, '50004', at(260, -290)), 'plural + orden, 70 m'),
 (1, R('directorio', 'Peluquería Canina Guau', 'Calle Moncasi 8', '50006', None, '976 555 120'),
     R('maps', 'Guau Peluquería Canina', 'Calle Moncasi 8', '50006', at(400, 800), '+34 976 555 120'), 'telefono igual'),
 (1, R('maps', 'Informática Cierzo', 'Calle Boggiero 15', '50003', at(180, 500), '976 555 130', web='cierzoinformatica.example'),
     R('directorio', 'Cierzo Informática S.L.', 'Calle Boggiero 15', '50003', at(330, 480), '976555130', web='http://www.cierzoinformatica.example/'), 'geocodificado a 150+ m'),
 (1, R('directorio', 'Óptica Visión Clara', 'Calle Antiguo 3', '50001', at(0, 0), '976 555 140', web='opticavisionclara.example'),
     R('maps', 'Óptica Visión Clara', 'Avenida Goya 70', '50006', at(650, 400), '976555140', web='opticavisionclara.example'), 'se mudo: direccion vieja'),
 (1, R('borme', 'MESON DEL CIERZO SOCIEDAD LIMITADA.', 'C/ ALFONSO I, 21', '50003', None),
     R('maps', 'Mesón del Cierzo', 'Calle Alfonso I 21', '50003', at(-190, 90)), 'forma juridica larga'),
 (1, R('osm', 'Carpintería San José', None, '50008', at(-800, -200)),
     R('directorio', 'Carpinteria S. Jose', None, '50008', at(-780, -190)), 'S. = San'),
 (1, R('directorio', 'Asesoría Fiscal Aragón', None, '50002', None, email='info@asesoriafiscal-aragon.example'),
     R('web', 'Asesoría Fiscal Aragón', None, '50002', None, web='https://asesoriafiscal-aragon.example/contacto'), 'dominio del correo'),
 (1, R('directorio', 'Fontanería Aragón 24h', None, '50010', None, '976 555 150'),
     R('maps', 'Fontaneria Aragon 24 horas', None, '50010', at(1000, 1500), '976555150'), 'telefono + cp'),
 (1, R('osm', 'Cafetería Central', 'Plaza España 2', '50001', at(-50, 30), cat='cafeteria'),
     R('directorio', 'Café Central', 'Pza. España, 2', '50001', None, cat='cafeteria'), 'cafe/cafeteria'),
 (1, R('maps', 'Bar Ebro', 'Calle Mayor 28', '50001', at(60, 5), status='CLOSED_PERMANENTLY', fetched='2026-11-10'),
     R('directorio', 'Bar Ebro', 'C/ Mayor 28', '50001', None, '976 555 160', fetched='2024-02-01'), 'cerrado en maps, vivo en directorio viejo'),
 # ---------------- distinta (20)
 (0, R('maps', 'Peluquería Ana', 'Calle Delicias 12', '50009', at(300, -490), cat='peluqueria'),
     R('maps', 'Peluquería Eva', 'Calle Delicias 14', '50009', at(320, -470), cat='peluqueria'), 'vecinos misma calle'),
 (0, R('maps', 'Bar Central', 'Calle Mayor 5', '50001', at(0, 0)),
     R('osm', 'Bar Central', 'Calle Mayor 5', '22001', (42.140, -0.408)), 'mismo nombre y calle, otra ciudad'),
 (0, R('maps', 'Panadería Don Pan', 'Calle Mayor 20', '50001', at(10, 10), '976 555 201', cat='panaderia'),
     R('maps', 'Panadería Don Pan', 'Avda. Madrid 100', '50017', at(-1500, 1100), '976 555 202', cat='panaderia'), 'cadena: otro local 1,9 km'),
 (0, R('maps', 'Supermercados Ebro', 'Calle Coso 100', '50001', at(0, 0), '976 555 210', web='supermercadosebro.example'),
     R('directorio', 'Supermercados Ebro', 'Calle Sagasta 30', '50006', at(500, 300), '976 555 211', web='supermercadosebro.example'), 'franquicia mismo dominio 600 m'),
 (0, R('directorio', 'MUEBLES DELTA SL', 'CALLE ALFONSO I 1', '50003', None, cif='B99887762'),
     R('maps', 'Muebles Delta', 'Calle Duquesa Villahermosa 5', '50009', at(-2000, -1000), cif='B99887762'), 'misma empresa, otro local (hermana)'),
 (0, R('maps', 'Seguros Aurora', 'Calle Coso 5', '50003', at(0, 0), '902 123 456'),
     R('directorio', 'Reparaciones Aurora Hogar', 'Calle Salvador Minguijón 8', '50003', at(1500, 1200), '902 123 456'), 'centralita compartida'),
 (0, R('directorio', 'Bar Pepe', 'Calle Violante de Hungría 3', '50009', None, web='https://www.facebook.com/barpepe'),
     R('directorio', 'Bar Luis', 'Calle Violante de Hungria 7', '50009', None, web='https://www.facebook.com/barluis'), 'redes distintas'),
 (0, R('maps', 'Clínica Dental Norte', 'Calle Sanclemente 9', '50001', at(100, 40), cat='dental'),
     R('maps', 'Gestoría Norte', 'Calle Sanclemente 9', '50001', at(105, 42), cat='gestoria'), 'mismo edificio, otro rubro'),
 (0, R('maps', 'Taller Ruiz', 'Calle Franco y López 4', '50005', at(900, -200), '976 555 220'),
     R('maps', 'Taller Ruiz e Hijos', 'Calle Cadiz 30', '50004', at(-300, 100), '976 555 221'), 'nombres casi iguales, 1,3 km'),
 (0, R('maps', 'Bar Ribera', 'Calle Mayor 28', '50001', at(60, 5), status='CLOSED_PERMANENTLY'),
     R('osm', 'Cervecería Nueva Era', 'Calle Mayor 28', '50001', at(62, 6), fetched='2026-11-01'), 'sucesion en el mismo local'),
 (0, R('borme', 'BAR PEPE SL', 'CALLE PIGNATELLI 12', '50004', None, cif='B44200319'),
     R('web', 'Bar Pepe SL', 'Calle Cervantes 3', '50006', at(600, 400), cif='B71509921'), 'CIF distinto'),
 (0, R('maps', 'Bar Lola', 'Calle Alfonso I 3', '50003', at(0, 0), '976 555 012'),
     R('directorio', 'Cafetería Marina', 'Calle Zurita 4', '50003', at(300, 200), '976 555 021'), 'telefonos casi iguales'),
 (0, R('directorio', 'Bar Lola', None, '50003', None, web='https://barlola.wixsite.com/inicio'),
     R('directorio', 'Bar Luna', None, '50004', None, web='https://barluna.wixsite.com/inicio'), 'misma plataforma de webs'),
 (0, R('maps', 'Casa Pepe', 'Calle Cuarte 4', '50003', at(10, 0), cat='panaderia'),
     R('maps', 'Casa Pepe', 'Calle Cuarte 6', '50003', at(40, 0), cat='zapateria'), 'mismo nombre, otro rubro'),
 (0, R('maps', 'Hostal Pilar', 'Calle Pilar 1', '50003', at(0, 0), cat='alojamiento'),
     R('maps', 'Restaurante Pilar', 'Calle Pilar 1', '50003', at(5, 5), cat='restaurante'), 'mismo local, otro rubro'),
 (0, R('maps', 'Farmacia Mayor', 'Calle Mayor 14', '50001', at(0, 0), cat='farmacia'),
     R('maps', 'Farmacia Mayor', 'Calle Mayor 14', '50300', (41.353, -1.640), cat='farmacia'), 'otra ciudad'),
 (0, R('maps', 'Pizzería Napoli Express', 'Calle Gran Vía 3', '50005', at(0, 0), '902 555 300', web='napoliexpress.example'),
     R('maps', 'Pizzería Napoli Express', 'Calle Sagasta 9', '50006', at(1100, 800), '902 555 300', web='napoliexpress.example'), 'franquicia central'),
 (0, R('maps', 'Taller Gómez', 'Calle Mayor 5', '50001', at(0, 0)),
     R('osm', 'Taller Gómez', 'Calle Mayor 5', '50800', (41.60, -1.10)), 'mismo nombre y calle, 50 km'),
 (0, R('maps', 'Óptica Sol', 'Calle Cuarte 20', '50003', at(0, 0), cat='optica'),
     R('maps', 'Óptica Soler', 'Calle Cuarte 40', '50003', at(150, 20), cat='optica'), 'nombres parecidos, 150 m'),
 (0, R('directorio', 'Bar La Plaza', None, '50001', None),
     R('maps', 'Bar La Plaza', 'Calle Los Pinos 3', '50197', at(8000, 3000)), 'mismo nombre, otro CP'),
]

def evaluate(t=(fe.T_SAME, fe.T_PROB, fe.T_DIST), verbose=False):
    rows = []
    for lab, a, b, note in PAIRS:
        for r in (a, b):
            fe.normalize(r)
        sc, why, fl, ns = fe.score_pair(a, b)
        rows.append((lab, sc, fe.decide(sc, fl, t), note, ' '.join(why), sorted(fl)))
    return rows

def metrics(rows):
    tp = sum(1 for l, s, d, *_ in rows if l == 1 and d in ('misma', 'probable'))
    fp = sum(1 for l, s, d, *_ in rows if l == 0 and d in ('misma', 'probable'))
    fn = sum(1 for l, s, d, *_ in rows if l == 1 and d in ('distinta',))
    dud_p = sum(1 for l, s, d, *_ in rows if l == 1 and d == 'dudosa')
    dud_n = sum(1 for l, s, d, *_ in rows if l == 0 and d == 'dudosa')
    pos = sum(1 for r in rows if r[0] == 1)
    prec = tp / (tp + fp) if tp + fp else 1.0
    rec = tp / pos
    auto = sum(1 for l, s, d, *_ in rows if d in ('misma', 'distinta'))
    return dict(tp=tp, fp=fp, fn=fn, dudosa_pos=dud_p, dudosa_neg=dud_n, precision=round(prec, 3), recall=round(rec, 3),
                recall_si_dudosas_se_revisan=round((tp + dud_p) / pos, 3), pares_automaticos=auto, total=len(rows))

def full_pipeline():
    recs = []
    gold = {}
    for i, (lab, a, b, note) in enumerate(PAIRS):
        for r in (a, b):
            recs.append(r)
        if lab == 1:
            gold[len(recs) - 2] = gold[len(recs) - 1] = i
        else:
            gold[len(recs) - 2] = 1000 + 2 * i
            gold[len(recs) - 1] = 1001 + 2 * i
    res = fe.resolve(recs)
    pred = {}
    for ci, m in enumerate(res['clusters']):
        for x in m:
            pred[x] = ci
    allp = list(combinations(range(len(recs)), 2))
    tp = sum(1 for a, b in allp if gold[a] == gold[b] and pred[a] == pred[b])
    fp = sum(1 for a, b in allp if gold[a] != gold[b] and pred[a] == pred[b])
    fn = sum(1 for a, b in allp if gold[a] == gold[b] and pred[a] != pred[b])
    true_pairs = {(a, b) for a, b in allp if gold[a] == gold[b]}
    blk_rec = len(true_pairs & res['pairs']) / len(true_pairs)
    return recs, res, dict(registros=len(recs), pares_posibles=len(allp), pares_candidatos=len(res['pairs']),
                           reduccion=round(1 - len(res['pairs']) / len(allp), 4), recall_bloqueo=round(blk_rec, 3),
                           tp=tp, fp=fp, fn=fn, precision=round(tp / (tp + fp), 3) if tp + fp else 1,
                           recall=round(tp / (tp + fn), 3), fichas=len(res['fichas']), dudosas=len(res['dudosas']))

if __name__ == '__main__':
    rows = evaluate()
    print(json.dumps(metrics(rows), ensure_ascii=False))
    for i, (l, s, d, note, why, fl) in enumerate(rows, 1):
        ok = (l == 1 and d in ('misma', 'probable')) or (l == 0 and d in ('distinta',))
        print('%2d %s lab=%d %-8s %6.1f %-34s %s %s' % (i, 'OK ' if ok else '!! ', l, d, s, note[:34], ','.join(fl), '' if ok else why))
    recs, res, m = full_pipeline()
    print(json.dumps(m, ensure_ascii=False))
    print('bloques gigantes:', res['big_blocks'], 'rechazos:', len(res['rejected']))
```

Cómo ejecutarlo: `python3 -I fusion_eval.py` (imprime métricas, tabla por par y pipeline completo).

## 11. Trampas (todas vistas o probadas hoy)

1. **BORME ≠ local**: su dirección es el domicilio social; si se compara con la del local, una empresa legítima aparece como «distinta» (pasó en la primera ficha de ejemplo: BORME–web salió «distinta» por la calle). Solución: BORME solo suma, nunca resta, y va a `direccion_social`.
2. **Palabras de categoría engañan**: quitarlas para comparar nombres hace que `Clínica Dental Norte` y `Gestoría Norte` parezcan idénticos. Hace falta conflicto de **rubro** (−5) y conservar la versión `core`.
3. **Subdominios de plataforma**: `barlola.wixsite.com` y `barluna.wixsite.com` colapsaban al mismo dominio registrable. En plataformas de webs, el subdominio es la identidad.
4. **Centralitas 90x/80x**: dos negocios distintos comparten teléfono; no es clave de bloqueo ni evidencia de igualdad ni «teléfono común» para descartar cadenas.
5. **Mismo CIF no es mismo local**: una empresa con tres tiendas tiene un CIF; fusionar por CIF crea una ficha con tres direcciones. CIF une la **empresa**, no el local.
6. **Mismo nombre lejos = cadena**, no duplicado; pero un negocio que se **muda** conserva nombre y teléfono: por eso la regla de hermana exige «sin teléfono común».
7. **Transitividad**: A~B y B~C no implica A~C. Hace falta comprobar los pares cruzados antes de unir.
8. **Fuentes no independientes**: Google Places y los directorios que lo copian no suman confianza; se agrupan por familia y se toma el máximo.
9. **Frescura**: un dato «vivo» de un directorio de 2024 no debe ganar a un `CLOSED_PERMANENTLY` de ayer.
10. **MX nulo** (`0 .`): `example.com` lo tiene; «tiene MX» no basta (probado hoy).
11. **HTTP 200 con error en el cuerpo**: el XML de BORME devuelve 200 con `<error>` para un id inexistente (probado hoy).
12. **Número de calle**: en el mismo portal con distinto número (`Calle Delicias 12` vs `14`) hay que penalizar; comparar solo la calle fusiona vecinos.
13. **Geohash**: una celda de ~150 m parte a un negocio en dos si está en el borde; hay que indexar también las 8 vecinas (hecho). Coordenadas de directorios suelen ser del **centroide del municipio o del CP**, no del local: no fiarse de `dist50` si dos registros comparten coordenada exacta con calle distinta (sin comprobar la frecuencia real).
14. **Abreviaturas ambiguas**: `S.` = San es válido en nombres de negocio pero `S.` también es inicial de persona; `Pol. Ind.` se convierte en «poligono industrial» y «nave» queda en la calle; letras sueltas se interpretan mal. Aceptado en v1.
15. **Nombres cortos**: `Óptica Sol` vs `Óptica Soler` sale 0,97 en JW por ser cadenas cortas con prefijo común; solo lo salva el número de calle. Mejora pendiente: penalizar prefijo con sufijo extra en tokens distintivos de ≤5 letras.
16. **Mismo local, dos marcas del mismo dueño** (gestoría e inmobiliaria con teléfono y portal comunes): el motor las fusiona si no hay conflicto de rubro; para un lead es aceptable (misma puerta, mismo decisor) pero hay que guardar ambos nombres como alias.
17. **IDs**: reusar un id cuando solo coincide una clave débil (nombre+CP) puede pegar fichas distintas; por eso las claves ambiguas no votan y las débiles solo valen si son únicas. Con claves 100 % nuevas se crea un id nuevo (98/100 en el peor caso medido).
18. **Probabilidades sin calibrar**: `p_match` es una logística a ojo. No presentar «0,86» como probabilidad real hasta calibrar con revisiones.
19. **Sobreajuste del banco**: la v2 se ajustó sobre los mismos 50 pares. Reservar un conjunto de prueba nuevo antes de fiarse de 1,000.
20. **Datos personales**: BORME incluye socios y administradores con nombre y apellidos; el decisor debe tratarse según la ficha legal por canal (`fuentes-legal-por-canal.md`), con base y minimización, y no entrar en el banco de pruebas ni en ejemplos.
21. **Nominatim**: no vale para barridos ni para autocompletar; cachear siempre; User-Agent propio (el de `curl`/`urllib` por defecto está prohibido).
22. **Overture**: su `confidence` mide existencia, no corrección de teléfono o web; no es comparable entre proveedores; y no mezcla atributos (nosotros sí).

## 12. Qué queda sin comprobar

Lectura real de parquet de Overture; texto exacto de la licencia de reutilización de BORME; cómo dedupea OSM (la wiki dio 404) y la página de indexación de recordlinkage (la página consultada no la cubre); contenido directo de las docs de dedupe (resumen vía búsqueda); la frecuencia real de coordenadas de directorio que son centroide del CP; presencia de CIF en otros tipos de acto del XML de BORME; comportamiento del motor con >50 000 registros reales.

## Ficheros

* Esta ficha: `/Users/javier/cazaleads/docs/investigacion/fuentes-hueco-fusion-dedupe-confianza.md`
* Código ejecutable: `/Users/javier/cazaleads/docs/investigacion/fusion-prototipo/` (`fusion_engine.py`, `fusion_eval.py`)
