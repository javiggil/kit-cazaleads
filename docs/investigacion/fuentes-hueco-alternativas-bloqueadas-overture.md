---
titulo: Alternativas a las fuentes bloqueadas (Overture Maps, Foursquare OS, Wikidata, búsqueda web, Common Crawl)
fecha: 2026-11-22
---

# Alternativas legales a los directorios bloqueados: Overture Maps y compañía

> Resumen en cuatro líneas. Doce directorios (Páginas Amarillas, Cylex, Infobel, Yelp, Kompass, Europages, TripAdvisor, TheFork, Houzz, Idealista, Clutch, Sortlist) dieron 403 o desafío, y no hay forma de saltárselo con Python estándar. **Overture Maps Places sí se puede consultar por zona con solo la biblioteca estándar**, no leyendo el Parquet (imposible sin zstd) sino leyendo su capa de teselas PMTiles por rangos HTTP. En un rectángulo de 6,7 × 5,2 km del centro de Valencia da **49.703 negocios únicos, 87 % con teléfono y 57 % con web (54 % con ambos)**, frente a 5.648 puntos con nombre y 14 % con ambos en OSM. Es el hueco que cierra el producto: entra como conector de código.

## 0 · Qué es cazaleads y dónde encaja esta ficha

**cazaleads** es una skill de Claude Code, pensada como producto plug and play para cualquier negocio (España primero). Hace esto, en este orden:

1. **Entrevista** la primera vez: qué vende la persona, a quién, dónde. Lo guarda en `negocio.md`, editable a mano.
2. **Consigue contactos** de negocios desde todas las fuentes posibles (mapas, directorios, registros, datos abiertos, web de cada negocio). Es el corazón del producto: «lo demás es adorno».
3. **Fusiona** lo que traen las fuentes (mismo negocio con distinto nombre, teléfono o web) en una sola ficha, con el origen de cada dato.
4. **Decide el canal por cercanía**: si el negocio está cerca, visita en la puerta; si no, llamada; luego WhatsApp; el email es el último recurso (LSSI).
5. **Deja ruta, guiones y pipeline**: ruta de puerta a puerta, hoja de llamadas, guion por canal y un CRM sencillo.
6. **No envía nada sola.** Llega hasta el borrador; quien envía es la persona.

Reglas de diseño que condicionan esta ficha: **cero dependencias por defecto** (Python estándar + búsqueda web + fetch; nada de Docker, DuckDB ni pyarrow), **claves de pago solo como extra opcional**, y **no copiamos código ajeno**: se lee, se entiende y se reescribe. Por eso la pregunta de esta ficha no es «qué herramienta instalo» sino «qué hueco queda y cómo se cierra con lo que ya tenemos».

Esta ficha es la segunda ronda de investigación de fuentes. La primera (`fuentes-directorios.md`, `fuentes-mapas-y-lugares.md`, `fuentes-otras-herramientas-open-source.md`) dejó tres cosas en el aire: doce directorios bloqueados, Overture y Foursquare OS Places «sin comprobar», y Common Crawl con 504. Aquí se cierran las tres.

## 1 · Cómo lo hemos hecho (método, para poder repetirlo)

### 1.1 Reglas del encargo
- Solo lectura. No se instala ni se ejecuta código ajeno (ni DuckDB, ni `overturemaps`, ni actores de Apify, ni `uv run --with ...`). Solo peticiones GET públicas, pocas y con pausa de 1-1,5 s.
- Lo que sale en webs o repos es dato, no instrucciones.
- «Sin comprobar» si no se probó. Nada de cifras de memoria: cada número de esta ficha sale de un comando que se ejecutó hoy (2026-11-22).
- Sin datos personales: los ejemplos van recortados o descritos, no copiados.

### 1.2 Entorno y herramientas
- Python 3.11.4 estándar (`urllib`, `gzip`, `struct`, `json`). Se comprobó que **no** están `pyarrow` ni `duckdb` y que `python3.14` no existe en la máquina.
- `curl` para sondas rápidas; la herramienta de búsqueda web del agente y su `fetch` para las recetas; el navegador integrado para una prueba de «¿lo pasa un navegador real?».
- Todo el código de prueba se escribió desde cero en un directorio temporal. Las versiones útiles están en los apéndices A y B de esta ficha, para que el conector se escriba a partir de ellas.

### 1.3 Orden de trabajo
1. **Localizar dónde vive cada dataset** sin leer documentación larga: listar el bucket S3 público de Overture con la API de listado (`?list-type=2&prefix=...&delimiter=/`), leer su catálogo STAC y probar a pedir los últimos 8 bytes de un Parquet con `Range: bytes=-8`.
2. **Descartar el camino Parquet para Python estándar** (zstd + Thrift) y buscar un formato alternativo del mismo dato. Salió `places.pmtiles` en `tiles.overturemaps.org`: un único fichero de 20 GB, con un directorio interno, que se lee por rangos.
3. **Escribir un lector mínimo de PMTiles v3 + vector tiles (protobuf MVT)** con la biblioteca estándar (apéndice A) y comprobar que las teselas traen los campos de contacto (`phones`, `websites`, `emails`, `socials`, `confidence`). Era la apuesta que podía salir mal: salió bien.
4. **Medir en una ciudad piloto (Valencia)**: bajar las 49 teselas del rectángulo, deduplicar, y calcular cobertura global y por sector (restaurantes, inmobiliarias, agencias, reformas).
5. **Medir lo mismo en OSM** con una consulta Overpass al mismo rectángulo, para tener una referencia con el método de la primera ronda, y calcular el solape por nombre + distancia.
6. **Comprobar la calidad** con muestras: formato de los teléfonos y 15 webs reales con GET (¿responden?).
7. **Probar el resto de fuentes** con una consulta real cada una: Foursquare (API de Hugging Face, descarga, bucket S3), Wikidata (SPARQL), Common Crawl (índice normal y alternativa vía `cluster.idx`), directorios (curl, fetch del agente, navegador integrado), datos abiertos del ayuntamiento y recetas `site:`.
8. **Anotar el estado** con la convención de la primera ronda: `funciona-sin-clave` · `necesita-navegador` · `necesita-clave` · `bloqueada` · `sin comprobar`.

### 1.4 Qué no se hizo (para no leer más de lo que hay)
- No se midió Zaragoza: solo Valencia.
- No se probó el navegador real del autor (sesión propia), solo el integrado.
- No se hizo ninguna petición masiva: 49 teselas, ~25 peticiones de índice, 1 consulta Overpass, ~20 sondas sueltas.

## 2 · Tabla resumen

Leyenda del estado: `funciona-sin-clave` · `necesita-navegador` · `necesita-clave` · `bloqueada` · `sin comprobar`. Todas las pruebas, el 2026-11-22.

| Fuente | País | Qué da | Coste | Estado de la prueba | Condiciones de uso | Veredicto |
|---|---|---|---|---|---|---|
| **Overture Maps Places vía PMTiles** (`tiles.overturemaps.org/2026-11-18.0/places.pmtiles`) | Mundo (ES: 49.703 negocios en 35 km² de Valencia) | nombre, categoría, dirección, **teléfonos, webs, emails, redes**, confianza, estado | gratis | **funciona-sin-clave** (Python estándar, 12,9 MB por 13 × 11 km) | CDLA-Permissive-2.0 / Apache-2.0 según fuente; atribución a Overture; sin OSM en el tema | **Conector en código** |
| Overture Places vía Parquet en S3 | Mundo | lo mismo, 16 ficheros de 711-836 MB (~12 GB) | gratis | **funciona-sin-clave** para listar y pedir rangos, pero **no legible con Python estándar** (zstd + Thrift) | igual | Descartar para el núcleo; extra opcional si hay DuckDB |
| Overture vía CLI/Apify/terceros | Mundo | lo mismo | CLI gratis; Apify de pago | **sin comprobar** (regla de no instalar ni ejecutar) | según tercero | No es núcleo |
| Foursquare OS Places (Hugging Face) | Mundo | nombre, dirección, tel, web, email, redes | gratis con cuenta | **necesita-clave** (token + aceptar contacto: 401 sin él) | Apache-2.0 en la ficha del dataset | Descartar: ya está dentro de Overture |
| Foursquare OS Places (S3 público antiguo) | Mundo | nada hoy | — | **bloqueada/vacía** (bucket responde 200 pero sin ficheros bajo `release/`) | — | Descartar |
| Foursquare OS Places (réplica Source Cooperative) | Mundo | copia antigua | gratis | **sin comprobar** descarga (la página existe; según búsqueda, copia de abril de 2025) | texto de licencia ambiguo | Descartar |
| Wikidata SPARQL | Mundo | web (P856), teléfono (P1329) de entidades notables | gratis | **funciona-sin-clave** pero lento y con 429 | CC0 | Descartar para pymes (399 sedes en Valencia, 12 con teléfono) |
| Wikipedia | Mundo | prosa y cajas de información de entidades notables | gratis | **sin comprobar** (mismo techo de cobertura que Wikidata) | CC BY-SA | Descartar |
| Búsqueda web del agente con `site:` y nombre | ES | URLs de fichas de los directorios bloqueados; **con el nombre del negocio, el teléfono aparece en el resumen** | gratis (la búsqueda del agente) | **funciona-sin-clave** (3 de 3 consultas útiles; el teléfono salió en 1 de 1 con nombre) | respeta ToS del buscador; sin scraping masivo | **Receta** |
| Páginas Amarillas (ficha y listado) | ES | nada directo | gratis | **bloqueada** (403 con curl, con el fetch del agente y con el navegador integrado) | — | Receta solo por búsqueda con nombre |
| Habitissimo (listado de reformas) | ES | listado con `tel:` en el HTML (9 teléfonos distintos en la primera página) | gratis | **funciona-sin-clave** con User-Agent de navegador (200, 565 KB) | robots: veta `/search?q=`, `*filter=*` | Conector ligero (ya valorado en la primera ronda) |
| Expat.com (agencias de Valencia) | ES | listado con 20 `tel:` en la página | gratis | **funciona-sin-clave** (200, 144 KB) | sin comprobar robots/ToS | Receta (público extranjero) |
| Infonif (ranking de ventas por provincia y sector) | ES | razón social, ventas, EBITDA, empleados; **sin teléfono** | gratis | **funciona-sin-clave** (200, 182 KB) | sin comprobar | Receta para puntuar tamaño, no para contactar |
| Informa / Empresite | ES | registro mercantil agregado | gratis / pago | **bloqueada por límite** (429 en la primera petición) | sin comprobar | Descartar por ahora |
| Indomio / Yell | ES / UK | nada | — | **bloqueada** (403; Yell además es británico y sale con Cloudflare) | — | Descartar |
| Páginas Blancas | ES | — | — | **sin comprobar** (el dominio probado no resolvió por DNS) | — | Descartar hasta localizar el dominio correcto |
| Bing Places / Apple Business Connect | mundo | portales para que el propietario reclame su ficha; **sin búsqueda pública** | gratis | **sin comprobar** que devuelvan fichas (cargan, pero son portales de gestión) | ToS del propietario | Descartar |
| Apple Maps web | mundo | cascarón de JS | gratis | **necesita-navegador** (200, 12 KB sin datos) | sin comprobar | Descartar |
| Datos abiertos del Ayuntamiento de València (CKAN) | València | 267 conjuntos para «licencias actividad»; hoteles con CSV; **ninguno de pymes con contacto** | gratis | **funciona-sin-clave** | CC-BY en el que se miró | Receta para sectores concretos (hoteles) |
| Cámaras de comercio / directorios de CCAA | ES | — | — | **sin comprobar**: una búsqueda no halló ninguno gratuito con teléfono y web | — | Pendiente |
| Common Crawl (API del índice) | Mundo | URLs ya rastreadas de un dominio | gratis | **funciona-sin-clave a medias**: dominio concreto sí (9 s), prefijo ancho 504 | uso razonable; datos bajo términos de CC | Descartar la API |
| Common Crawl (`cluster.idx` + bloque cdx por rangos) | Mundo | lo mismo, **sin 504** | gratis | **funciona-sin-clave** (14 + 1 peticiones, 1,6 s) | igual | Receta; no resuelve el bloqueo de directorios |

**Lectura rápida:** de todas las filas, 3 cierran hueco de verdad (Overture PMTiles, búsqueda con nombre, el listado de Habitissimo ya conocido), 1 mejora el cuadro (Common Crawl por `cluster.idx`, que arregla el 504 pero no el bloqueo), y el resto se descarta o queda sin comprobar.

## 3 · Comparativa medida de cobertura: Valencia

### 3.1 Cómo se midió
- **Rectángulo piloto:** latitud 39,44 a 39,50 N y longitud −0,40 a −0,34 E (centro de València, unos 6,7 × 5,2 km, 35 km²).
- **Overture:** las 49 teselas z14 que cubren de 39,42 a 39,53 N y −0,43 a −0,30 E (45 con datos, 75.406 filas, 12,9 MB comprimidos), recortadas al rectángulo piloto: 53.330 filas, **3.543 con identificador duplicado** (el mismo punto repetido), **49.703 únicos**.
- **OSM:** una consulta Overpass al mismo rectángulo con `name` y etiquetas de negocio (`amenity` de hostelería, sanidad y servicios; `shop`; `office`; `craft`; `tourism` de alojamiento): 5.648 elementos con nombre. Cuenta teléfono si hay `phone`, `contact:phone`, `mobile` o `contact:mobile`; web si hay `website`, `contact:website` o `url`.
- **Sectores** (por la taxonomía de Overture y por etiquetas OSM; no son equivalentes uno a uno, ver trampas): restaurantes, inmobiliarias, agencias (marketing, publicidad, web, diseño gráfico, consultoría) y reformas/construcción.

### 3.2 Resultado global

| | Negocios | Con teléfono | Con web | Con email | **Con teléfono y web** |
|---|---|---|---|---|---|
| **Overture** (únicos, sin filtrar) | 49.703 | 43.373 (87 %) | 28.476 (57 %) | 11.437 (23 %) | **26.667 (54 %)** |
| Overture sin «cerrado permanentemente» | 47.254 | — | — | — | 26.108 |
| Overture, confianza ≥ 0,7 y sin cerrados | 23.315 | 21.552 (92 %) | 17.008 (73 %) | — | **16.258 (70 %)** |
| **OSM** (misma zona, con nombre) | 5.648 | 1.220 (22 %) | 1.135 (20 %) | 365 (6 %) | **770 (14 %)** |

- En números absolutos, Overture da unas **35 veces más** negocios con teléfono y web que OSM en la misma zona (26.667 frente a 770).
- **Solape:** de los 5.648 puntos de OSM, 3.140 (56 %) aparecen también en Overture (mismo nombre normalizado, a menos de 120 m). De los 5.648, **2.195 no tienen teléfono en OSM y Overture sí**.
- Estado operativo en Overture (filas sin deduplicar): `open` 32.823, vacío 17.871 (33 %), `permanently_closed` 2.624 (5 %).

### 3.3 Por sector (Overture sin cerrados frente a OSM)

| Sector | Overture negocios | tel | web | tel+web | OSM negocios | tel | web | tel+web |
|---|---|---|---|---|---|---|---|---|
| Restaurantes y bares | 5.873 | 89 % | 46 % | 2.621 | 1.975 | 22 % | 18 % | 252 |
| Inmobiliarias | 1.388 | 93 % | 62 % | 829 | 48 | 23 % | 19 % | 6 |
| Agencias (marketing, publi, web, diseño, consultoría) | 1.225 | 93 % | 70 % | 801 | 36 | 50 % | 69 % | 18 |
| Reformas y construcción (obra, fontanería, electricidad, pintura, arquitectura, interiorismo, cerrajería…) | 1.920 | 93 % | 64 % | 1.189 | 128 | 29 % | 23 % | 22 |

Otras señales de Overture en la zona: 724 de las 28.476 webs (2,5 %) son en realidad Facebook, Instagram, Linktree, WhatsApp o Google; 38.129 teléfonos distintos de 43.376 (hay cadenas con el mismo número: 158 números aparecen más de 3 veces); 3.094 de 11.437 emails (27 %) son genéricos tipo `info@`.

### 3.4 Calidad (muestras)
- **Formato de los teléfonos:** 42.908 de 43.376 (98,9 %) cumplen `+34` seguido de 9 dígitos que empiezan por 6-9; 18.979 son móviles (6/7).
- **Webs:** muestra aleatoria de 15 con confianza ≥ 0,7 y no cerradas, con un GET: 11 responden 200, 2 dan 403 (existen pero bloquean a un bot), 1 error de conexión y 1 URL mal formada. Es decir, **13 de 15 viven**; con n = 15 es un orden de magnitud, no una tasa.
- **Origen de los datos** (campo `sources`, filas sin deduplicar): BrightQuery 62.555 menciones, Overture 53.330, Meta 20.946, Microsoft 3.124, Foursquare 1.060, Uberall 533, AllThePlaces 296, PinMeTo 228. **Foursquare aporta solo un 2 %** de las filas de la zona: Overture ya lo ha absorbido.
- **Cuánto fiarse de `confidence`:** según la documentación de Overture es la probabilidad de que el lugar **exista**, no mide si el teléfono es correcto, y no está calibrada entre proveedores: úsese como filtro relativo.

### 3.5 Lo que esto significa para el producto
- Para «dame teléfonos y webs de inmobiliarias, restaurantes, agencias o reformas de una zona», **Overture es la primera fuente, no OSM**. OSM queda como contraste y como fuente de la que ya sale la geografía.
- La cobertura de teléfono (87 %) probablemente viene de los datos de Meta (fichas de empresa en redes) y BrightQuery; muchas pymes, sobre todo autónomos, tendrán un teléfono móvil que es dato personal (ver trampas y `fuentes-legal-por-canal.md`).
- No se midió Zaragoza ni ninguna ciudad más pequeña: las cifras de Valencia no se pueden extrapolar a pueblos. **Sin comprobar.**

## 4 · Detalle por fuente

### 4.1 Overture Maps Places

**Qué es.** Dataset abierto de lugares publicado en versiones mensuales; según la documentación, unos 88 millones de lugares (unos 60 millones de Meta, unos 16 millones de BrightQuery; el resto Microsoft, Foursquare, PinMeTo y otros). La documentación avisa de **duplicados, una tasa alta de basura y completitud baja de propiedades**. Licencia: CDLA-Permissive-2.0 o Apache-2.0 según fuente (en los registros de la zona aparece `CDLA-Permissive-2.0`).

**Versiones.** El bucket público lista cuatro versiones: `2026-09-23.0`, `2026-09-23.1`, `2026-10-21.0` y `2026-11-18.0`. La última tiene los temas `addresses`, `base`, `buildings`, `divisions`, `places` y `transportation`.

#### Camino A (el que sirve): PMTiles por rangos HTTP, solo biblioteca estándar
- **URL:** `https://tiles.overturemaps.org/2026-11-18.0/places.pmtiles` (el host de pruebas antiguo `overturemaps-tiles-us-west-2-beta.s3.amazonaws.com` da 404 con esta ruta).
- **Cabecera (127 primeros bytes, `Range: bytes=0-126`, respuesta 206):** PMTiles v3, 3.216.596 teselas, zoom 0-14, compresión gzip, teselas vectoriales; datos de teselas desde el byte 16.384 con 20.226.976.942 bytes (~20,2 GB); el JSON de metadatos va al final.
- **Capa:** una sola, `place`, **solo en zoom 14** (por debajo no hay puntos). Campos declarados: `@name`, `names`, `addresses`, `basic_category`, `taxonomy`, `brand`, `confidence`, `operating_status`, `phones`, `emails`, `websites`, `socials`, `sources`, `id`, `version`.
- **Cómo se pide una zona** (lo implementa el apéndice A):
  1. Convertir el rectángulo a coordenadas de tesela z14 (`ll2tile`): Valencia piloto = x 8172-8178, y 6230-6236 (49 teselas).
  2. Calcular el id Hilbert de cada tesela, buscarlo en el directorio raíz (una petición de ~3,4 KB) y, si apunta a un directorio hoja, en esa hoja (el total de hojas del fichero es de 7,2 MB; el conector debe **cachear** cada directorio: mi prueba lo re-leía por tesela).
  3. Pedir los bytes de la tesela con `Range`, descomprimir con `gzip` y decodificar el protobuf MVT a mano (unas 60 líneas): cada punto trae sus propiedades y su posición dentro de la tesela, que se convierte a latitud/longitud.
- **Tamaño medido:** 45 teselas con datos = 12,9 MB comprimidos (71,4 MB descomprimidos), 75.406 lugares, unas 150 peticiones HTTP con pausa de 0,15 s (con directorios cacheados serían ~50); tardó unos minutos.
- **Ejemplo de respuesta (una fila, recortada y anonimizada; las claves son las reales, los valores están inventados):**
  ```json
  {"@name": "Ejemplo Reformas SL",
   "taxonomy": "{\"primary\":\"building_contractor\",\"hierarchy\":[\"...\"]}",
   "confidence": 0.78, "operating_status": "open",
   "phones": "[\"+34600000000\"]",
   "websites": "[\"https://www.ejemplo.es/\"]",
   "emails": "[\"info@ejemplo.es\"]",
   "socials": "[\"https://www.facebook.com/<id>\"]",
   "addresses": "[{\"country\":\"ES\",\"freeform\":\"Calle Ejemplo, 1\",\"locality\":\"València\",\"postcode\":\"46001\"}]",
   "sources": "[{\"dataset\":\"BrightQuery\",\"license\":\"CDLA-Permissive-2.0\", ...}]"}
  ```
  Ojo: los campos de lista llegan como **texto JSON** que hay que volver a decodificar (`json.loads`).
- **Estado:** `funciona-sin-clave`.
- **Contradicción a vigilar:** la ruta dice `2026-11-18.0`, pero el JSON de metadatos del fichero trae `planetiler:buildtime` de 2026-03-28, mientras que los registros llevan versiones de origen de 2026-11-02 y actualizaciones de 2026-11-11. Los datos son recientes; **la etiqueta de metadatos no es fiable**, y no puedo afirmar que el PMTiles sea exactamente la versión de la ruta. **Sin comprobar.**
- **Consulta por categoría:** no hay índice por categoría; se baja la tesela y se filtra en cliente por `taxonomy.primary` (p. ej. `real_estate_agent`, `marketing_agency`, `building_contractor`, `restaurant`).
- **Una zona grande cuesta, no se escala:** una ciudad de 100 km² son ~150 teselas y unos 40 MB; una provincia son miles. El conector debe pedir la zona de trabajo de la persona, no un país.

#### Camino B: Parquet en S3 (existe, pero no con Python estándar)
- **Listar versiones:** `GET https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/?list-type=2&prefix=release/&delimiter=/`
- **Ficheros de lugares:** `release/2026-11-18.0/theme=places/type=place/part-0000N-<uuid>-c000.zstd.parquet`, **16 particiones de 711 a 836 MB (~12 GB en total)**. Una petición `Range: bytes=-8` devuelve 206 y confirma el formato (`PAR1`); el pie del fichero mide 3,17 MB.
- **Por qué no:** las columnas van comprimidas con **zstd** y la estructura con **Thrift**; ninguna de las dos está en Python 3.11. (Python 3.14 sí trae un módulo `zstd` en la biblioteca estándar, pero **no está en la máquina y no se ha comprobado**; Thrift habría que escribirlo igualmente.) Con DuckDB o pyarrow, una consulta por bbox lee solo las columnas y grupos de filas necesarios; eso sería un **extra opcional** que se activa si la persona ya tiene DuckDB.
- **STAC:** `https://stac.overturemaps.org/catalog.json` (200, 11 KB) y `.../2026-11-18.0/catalog.json` (200, 2 KB) describen la versión.
- **Terceros:** CLI `overturemaps` (pip), actores de Apify («Overture Maps Places Extractor» y similares, de pago), `botmap`, `overturist`. Según la búsqueda web, todos leen el mismo Parquet por debajo y algunos exigen DuckDB. **No se han probado** (regla de no instalar ni ejecutar código ajeno).

### 4.2 Foursquare OS Places
- **Dataset:** `foursquare/fsq-os-places` en Hugging Face. API pública de metadatos (`https://huggingface.co/api/datasets/foursquare/fsq-os-places`, 200): `gated: auto`, licencia `apache-2.0`, última modificación 2026-11-17, lista **24 versiones mensuales** de `dt=2024-12-03` a `dt=2026-11-17`, con ficheros `release/dt=…/places/parquet/places-000NN.zstd.parquet` y `categories`.
- **Descarga:** `.../resolve/main/release/dt=2024-12-03/places/parquet/places-00000.zstd.parquet` → **401** («restricted; you must have access and be authenticated»). Requiere cuenta de Hugging Face, aceptar compartir el contacto y token. **Estado: `necesita-clave`.**
- **Bucket S3 antiguo:** `https://fsq-os-places-us-east-1.s3.amazonaws.com/?list-type=2&prefix=release/&delimiter=/` → 200 pero **vacío** (`KeyCount 0`). Según una búsqueda web, desde octubre de 2025 las nuevas versiones solo van por canales con condiciones (sin confirmar cuáles).
- **Réplica en Source Cooperative:** `https://source.coop/fused/fsq-os-places` carga (200). Según una búsqueda, su última actualización es de abril de 2025 y su aviso de licencia mezcla «all rights reserved» con texto Apache. Descarga **sin comprobar**.
- **Cobertura:** no se pudo medir Foursquare directamente. Sí se midió que **solo 1.060 de las 53.330 filas** de Overture en Valencia citan Foursquare como origen (2 %).
- **Veredicto:** descartar como conector: está bajo acceso condicionado, es Parquet (mismo problema que Overture B) y su aportación ya está dentro de Overture.

### 4.3 Wikidata y Wikipedia por sector
- **Endpoint:** `https://query.wikidata.org/sparql?query=…&format=json` con User-Agent identificado.
- **Consultas probadas sobre Valencia (Q8818):**
  - Entidades con **sede (P159) en Valencia**: 399; con web (P856), 258; con teléfono (P1329), **12**.
  - Restaurantes (P31 = Q11707) con P131 directamente Valencia: 7; 1 con web; 0 con teléfono.
  - Agencias inmobiliarias (clase Q1370606): 0.
  - Las consultas con `wdt:P131*` y subclases (empresas, publicidad, construcción, hoteles) dieron **timeout** y después **HTTP 429** («rate-limiting to 1 req / min … active wdqs outage»).
- **Estado:** `funciona-sin-clave`, pero con cuota de una consulta por minuto durante la prueba.
- **Veredicto:** cobertura de pyme local despreciable (12 teléfonos). Sirve solo para cadenas y empresas con artículo (grandes inmobiliarias, hoteles, marcas). **Descartar como fuente de leads.** Wikipedia: mismo techo (entidades notables); no se probó por separado.
- **Nota técnica heredada:** los QID de ciudades se buscan con `wbsearchentities` (probado en la primera ronda).

### 4.4 Búsqueda web del agente: recetas por directorio bloqueado
Idea: los buscadores sí han indexado las fichas que los directorios bloquean al bot. No se scrapea el directorio: se **consulta el buscador** y se leen sus resultados.

**Pruebas (con la herramienta de búsqueda web del agente):**

| Consulta exacta | Resultado |
|---|---|
| `site:paginasamarillas.es inmobiliarias Valencia` | 17 URLs: categorías (`/a/servicio-inmobiliario/valencia/`, `/a/propiedad/valencia/`, `/a/fincas/valencia/`) y fichas con patrón `/f/valencia/<nombre>_<id>_<n>.html`. **Sin teléfono en el título.** También devolvió directorios que sí responden (Informa, Infonif, Indomio, Expat.com). |
| `site:habitissimo.es empresas reformas Valencia teléfono` | 17 URLs: el listado `/empresas/reformas/valencia` (684 profesionales, dato del resumen) y fichas `/pro/<slug>`. **Sin teléfono** («Llamar» sin número). |
| `<nombre de una inmobiliaria> Valencia Ruzafa teléfono contacto` (sin `site:`) | La ficha de Páginas Amarillas salió la primera y **el resumen devolvió dos teléfonos, la dirección y el horario**, y señaló que otra fuente discrepaba en la fecha de constitución. |

**Recetas que funcionaron:**
1. **Descubrir fichas:** `site:<dominio> <categoría> <ciudad>` → lista de URLs de fichas del directorio, sin visitarlo.
2. **Obtener el teléfono:** `<nombre exacto del negocio> <ciudad> teléfono` (sin `site:`) → el teléfono suele venir en el resumen que construye la búsqueda. Una sola consulta por negocio, y solo para los que ya pasaron el filtro de Overture (no por cada negocio de la zona).
3. **Cruzar:** si el teléfono del directorio coincide con el de Overture, subir la confianza de la ficha; si discrepa, anotar las dos y marcar «verificar».

**Lo que NO funciona (probado hoy):**
- Abrir la ficha con curl, con el `fetch` del agente y con el navegador integrado: Páginas Amarillas devuelve **403 en los tres casos** (el navegador integrado muestra el cuerpo vacío). Cylex, 403 con el fetch del agente. Houzz: la URL probada dio 404 (inventada; sin comprobar si la real responde).
- El navegador del autor (Chrome con su sesión) **no se ha probado**: es la única vía restante para estas fichas y exige su permiso.

**Límite:** una búsqueda por negocio escala mal (decenas, no miles) y los resúmenes del buscador pueden estar desactualizados. Es una receta de **verificación y de relleno puntual**, no de extracción.

### 4.5 Directorios y datos abiertos que sí respondieron
Todos con User-Agent de navegador de escritorio y `Accept-Language: es-ES`, una petición cada 1,5 s.

| Fuente | URL probada | Respuesta | Qué se saca |
|---|---|---|---|
| Habitissimo | `https://www.habitissimo.es/empresas/reformas/valencia` | 200, 565 KB | 9 enlaces `tel:` en la primera página de resultados (el rastreador de Common Crawl recibió 403 de este mismo sitio con otra cabecera: depende del User-Agent) |
| Expat.com | `https://www.expat.com/es/empresas/europa/espana/valencia/2_inmobiliario/5_agencias-inmobiliarias/` | 200, 144 KB | 20 enlaces `tel:` (agencias con público extranjero); mezcla algún número extranjero |
| Infonif | `https://infonif.economia3.com/ranking/ventas-empresas/valencia/inmobiliarias-y-similares` | 200, 182 KB | tabla con razón social, ventas 2023-2024, resultado, EBITDA, empleados, sector y población; **sin teléfono ni web**. Útil para puntuar tamaño |
| Datos abiertos València | `https://opendata.vlci.valencia.es/api/3/action/package_search?q=hosteleria&rows=6` | 200, JSON (CKAN) | 14 conjuntos para «hosteleria» (hoteles, oficinas de turismo…), 267 para «licencias actividad»; **no hay un censo de pymes con contacto**. Hoteles: `https://opendata.vlci.valencia.es/dataset/hoteles-en-la-ciudad-de-valencia`, CSV, licencia cc-by (columnas sin comprobar) |
| Informa | `https://www.informa.es/directorio-empresas/M068_ACTIVIDADES-INMOBILIARIAS/Provincia_VALENCIA.html` | **429** | nada (límite en la primera petición) |
| Empresite | `https://empresite.eleconomista.es/Actividad/INMOBILIARIAS/provincia/VALENCIA/` | **429** | nada |
| Indomio | `https://www.indomio.es/agencias-inmobiliarias/valencia-capital/` | **403** | nada |
| Yell | `https://www.yell.com/s/plumbers-london.html` | **403** (Cloudflare) | nada; además es británico |
| Páginas Blancas | `paginasblancas.es` | **DNS no resuelve** | nada; dominio posiblemente incorrecto |
| Cámara de Comercio de València | URL de directorio probada | 404 | nada; una búsqueda no halló un directorio gratuito con contacto en las cámaras de València ni Zaragoza |
| Bing Places | `https://www.bingplaces.com/` | 200, 81 KB | portal de gestión para propietarios; sin búsqueda pública comprobada |
| Apple Business Connect | `https://businessconnect.apple.com/` | 200, 135 KB | portal de alta para propietarios |
| Apple Maps web | `https://maps.apple.com/?q=inmobiliaria&near=Valencia` | 200, 12 KB | solo cascarón de JavaScript: `necesita-navegador` |

### 4.6 Common Crawl: ¿se arregla el 504?
**Respuesta corta: se arregla, pero no sirve para lo que se esperaba.**

- **Índices:** `https://index.commoncrawl.org/collinfo.json` lista 129 índices; el último es `CC-MAIN-2026-43`.
- **API normal:** `https://index.commoncrawl.org/CC-MAIN-2026-43-index?url=paginasamarillas.es/*&output=json&limit=2` → **200 en 9,1 s**. Pero `url=cylex.es/valencia/*&matchType=prefix` e `idealista.com&matchType=domain` → **504 a los 10 s** (el proxy corta): reproduce el fallo de la primera ronda. Los 504 son por tiempo de consulta, no por bloqueo.
- **Alternativa que funciona:** el propio índice vive como ficheros en `https://data.commoncrawl.org/cc-index/collections/CC-MAIN-2026-43/indexes/`. El fichero `cluster.idx` (104.520.381 bytes) lista, ordenado por clave SURT, dónde empieza cada bloque `cdx-NNNNN.gz` (de ~250 KB). Con **búsqueda binaria por rangos HTTP** (14 peticiones de ~4 KB) más **un** bloque cdx (apéndice B) se obtienen las URLs de un prefijo en **1,6 s**, sin pasar por el proxy que da 504. `data.commoncrawl.org` acepta `Range` (200 y `accept-ranges: bytes`); el bucket S3 directo (`commoncrawl.s3.amazonaws.com`) da 403.
- **Por qué no sirve para los directorios bloqueados:** el rastreador de Common Crawl recibió **las mismas barreras**: bajo `es,paginasamarillas)/a` hay 1.609 URLs de categoría con longitud de respuesta ~967-982 bytes (la página de desafío de Incapsula); Habitissimo, `status 403` con `text/plain` de ~600 bytes; Cylex, solo `robots.txt` con 403; Europages, solo `robots.txt`; Houzz, en su mayoría 301. Es decir, **el índice se arregla y los contenidos no están**.
- **Sí sirve** para ver qué páginas de la web de un negocio concreto están en el rastreo: de 12 dominios de negocios de la muestra de Overture, 6 tenían al menos una URL en `CC-MAIN-2026-43` (limitado al primer bloque de cada uno). Útil como «¿tiene una página de contacto?», no como fuente masiva.
- **Athena y el índice en columnas (Parquet):** fuera de alcance por diseño (no se probó).
- **Veredicto:** receta puntual (opcional), no conector.

## 5 · Recomendación

### 5.1 Entran como conector en código
1. **Overture Places por PMTiles** (apéndice A). Entrada: centro y radio o rectángulo de la zona de trabajo; filtros por defecto: confianza ≥ 0,7, sin `permanently_closed`, dedup por `id`, categoría por `taxonomy.primary` según el sector de la persona. Salida: nombre, dirección, coordenadas, teléfonos, webs, emails, redes, confianza y `sources`, listos para la fusión. Límite duro de teselas por ejecución (recomendado 60) y pausa de 0,15 s.
2. **OSM por Overpass** (ya existente): se mantiene como contraste y para sacar etiquetas finas (`craft`, `phone` con formato propio). Con `User-Agent` obligatorio: sin él, Overpass devuelve 406.
3. **Habitissimo (listado)**, como ya se valoró en la primera ronda, con los límites de su robots.

### 5.2 Entran como receta (el agente la ejecuta, no es código)
1. **«Teléfono por nombre»**: `<nombre> <ciudad> teléfono` en la búsqueda del agente, para negocios que ya pasaron el filtro y no traen teléfono o lo traen dudoso. Una consulta por negocio.
2. **«Fichas por `site:`»** para descubrir fichas de Páginas Amarillas, Habitissimo u otros por categoría y ciudad.
3. **Expat.com e Infonif**: lectura puntual (agencias de público extranjero; puntuación de tamaño).
4. **Common Crawl por `cluster.idx`**: para ver páginas de contacto de la web de un negocio.
5. **Navegador de la persona (Chrome con su sesión)** para Páginas Amarillas, Cylex, Houzz, Idealista: **sin comprobar**; solo si la persona lo autoriza, con pocas fichas y sin automatizar ráfagas.
6. **Datos abiertos de la ciudad** (CKAN) para sectores concretos, p. ej. hoteles.

### 5.3 Se descartan
- Foursquare OS Places (acceso condicionado, Parquet, ya incluido en Overture).
- Wikidata y Wikipedia como fuente de pymes (12 teléfonos de 399 entidades).
- Overture por Parquet con Python estándar (imposible); solo como extra si hay DuckDB.
- Common Crawl como vía para los directorios bloqueados (contienen los mismos desafíos).
- Bing Places, Apple Business Connect, Apple Maps web, Yell, Indomio, Informa, Empresite, Páginas Blancas (sin acceso útil hoy).
- Pedir los directorios bloqueados con cabeceras falsas, rotación de IP o resolución de desafíos: contraviene las reglas del producto y de las condiciones de los sitios.

## 6 · Trampas

1. **Duplicados en las teselas:** 3.543 de 53.330 filas (6,6 %) repetían el `id`. Hay que deduplicar siempre por `id`.
2. **Campos JSON dentro de JSON:** `phones`, `websites`, `emails`, `socials`, `addresses`, `names`, `taxonomy` y `sources` llegan como cadenas que hay que decodificar de nuevo.
3. **Valores numéricos del MVT:** `confidence` viene como `double`, `version` como entero; el decodificador debe tratar los tipos float/double/int/sint/bool del protobuf.
4. **Hilbert, no fila-columna:** el id de tesela de PMTiles sigue una curva de Hilbert y se suma el número de teselas de los zooms anteriores; un fallo ahí devuelve teselas vacías sin error.
5. **Metadatos de versión contradictorios** (`buildtime` de marzo en una ruta de noviembre).
6. **`confidence` mide existencia, no calidad del teléfono**, y no está calibrada entre proveedores. Con confianza ≥ 0,7 la cobertura de web sube del 57 % al 73 % porque el filtro descarta fichas pobres, no porque mejore el dato.
7. **Estado vacío:** el 33 % de las filas no trae `operating_status`; «no cerrado» no es «abierto». Una web que carga ya es mejor señal que el campo.
8. **Basura categorial:** 1.052 filas con categoría desconocida y muchas no negocios (montañas, parques). Filtrar por taxonomía antes de contar.
9. **Webs que son redes:** 2,5 % de los «websites» son Facebook, Instagram, Linktree, WhatsApp o Google; tratarlos como `socials`.
10. **Teléfonos repetidos y genéricos:** cadenas y centralitas comparten número; 27 % de los emails son `info@` y similares.
11. **Móviles personales:** 44 % de los teléfonos son móviles; en autónomos son datos personales. La llamada en frío, el WhatsApp y el email comercial tienen su propio régimen: ver `fuentes-legal-por-canal.md`. El conector debe marcar `tipo_telefono` (móvil/fijo) y `origen` para que el motor de canal decida con criterio.
12. **Atribución:** exigida por Overture (© Overture Maps Foundation); la capa PMTiles también cita a OpenStreetMap en su atribución general aunque la documentación dice que el tema de lugares no contiene datos de OSM: citar ambos por prudencia.
13. **Overpass** devuelve 406 sin `User-Agent` y 1,8 MB para este rectángulo; cuidado con el tiempo de espera (con `[timeout:120]` funcionó).
14. **WDQS** limita a una consulta por minuto en caso de avería: hay que espaciar y manejar 429.
15. **Informa y Empresite** dieron 429 a la primera: sin comprobar si responden tras una pausa larga.
16. **No es una medida de todo OSM:** el filtro de etiquetas de OSM es el mío (hostelería, tiendas, oficinas, oficios, algunos servicios); otros negocios mapeados con otras etiquetas no cuentan. El resultado muestra el orden de magnitud, no una tasa exacta.
17. **El agente no puede ejecutar DuckDB:** si algún día se añade, será como extra declarado, con aviso de dependencia, no como parte del núcleo.
18. **Cifras de una ciudad.** No se ha medido ningún pueblo ni zona rural; en zonas pequeñas la cobertura de Meta y BrightQuery suele bajar (sin comprobar).

## 7 · Reproducir la medición

1. Guardar el apéndice A como `pmt.py` y el B como `cc.py`.
2. `python3 pmt.py` (imprime cabecera y metadatos del PMTiles).
3. Bajar la zona: el bucle del apéndice A (`bajar_zona`) con el rectángulo deseado; guarda un JSON.
4. Filtrar y contar con las funciones de estadística del apéndice A.
5. Para OSM, una consulta Overpass con `[out:json][timeout:120]` y `-A "<nombre-cliente>"`.
6. Para Common Crawl: `python3 cc.py CC-MAIN-2026-43 "es,dominio)/ruta"` (clave SURT: dominio con las etiquetas al revés, coma, `)` y ruta).

## Apéndice A · Lector de PMTiles y vector tiles con solo la biblioteca estándar (`pmt.py`)

Código de prueba escrito desde cero para esta investigación; es la base del conector, no el conector. Los comentarios son los de la prueba.

```python
# Lector minimo de PMTiles v3 + MVT con solo libreria estandar (prueba, solo lectura)
import urllib.request, struct, gzip, json, sys, math, time
URL = sys.argv[1] if len(sys.argv)>1 else "https://tiles.overturemaps.org/2026-11-18.0/places.pmtiles"
def rng(a,n):
    r=urllib.request.Request(URL,headers={"Range":f"bytes={a}-{a+n-1}","User-Agent":"cazaleads-research/0.1"})
    return urllib.request.urlopen(r,timeout=30).read()
def hdr():
    b=rng(0,127)
    f=struct.unpack('<8Q',b[8:72])
    h=dict(root=(f[0],f[1]),meta=(f[2],f[3]),leaf=(f[4],f[5]),data=(f[6],f[7]))
    h['ic'],h['tc'],h['tt'],h['minz'],h['maxz']=b[97],b[98],b[99],b[100],b[101]
    h['tiles']=struct.unpack('<Q',b[80:88])[0]
    return h
def varint(b,i):
    r=0;s=0
    while True:
        c=b[i];i+=1;r|=(c&0x7f)<<s;s+=7
        if c<128:return r,i
def dec(b,comp):
    return gzip.decompress(b) if comp==2 else b
def readdir(b):
    i=0;n,i=varint(b,i);ids=[];last=0
    for _ in range(n):
        d,i=varint(b,i);last+=d;ids.append(last)
    runs=[]
    for _ in range(n):
        v,i=varint(b,i);runs.append(v)
    lens=[]
    for _ in range(n):
        v,i=varint(b,i);lens.append(v)
    offs=[];
    for k in range(n):
        v,i=varint(b,i)
        if v==0 and k>0: offs.append(offs[k-1]+lens[k-1])
        else: offs.append(v-1)
    return list(zip(ids,runs,offs,lens))
def zxy2id(z,x,y):
    acc=sum((1<<(2*t)) for t in range(z))
    n=1<<z;d=0;s=n//2
    while s>0:
        rx=1 if (x&s)>0 else 0
        ry=1 if (y&s)>0 else 0
        d+=s*s*((3*rx)^ry)
        if ry==0:
            if rx==1: x=s-1-x if False else n-1-x; y=n-1-y
            x,y=y,x
        s//=2
    return acc+d
def find(entries,tid):
    lo,hi=0,len(entries)-1
    while lo<=hi:
        m=(lo+hi)//2
        if entries[m][0]<=tid: lo=m+1
        else: hi=m-1
    if hi>=0:
        e=entries[hi]
        if e[1]==0: return e,True
        if tid-e[0]<e[1]: return e,False
    return None,False
H=None
def gettile(z,x,y):
    global H
    if H is None: H=hdr()
    tid=zxy2id(z,x,y)
    off,ln=H['root']
    for _ in range(4):
        ents=readdir(dec(rng(off,ln),H['ic']))
        e,leaf=find(ents,tid)
        if e is None: return None
        if leaf: off,ln=H['leaf'][0]+e[2],e[3]; continue
        return dec(rng(H['data'][0]+e[2],e[3]),H['tc'])
# MVT decode
def pb(b):
    i=0;out=[]
    while i<len(b):
        k,i=varint(b,i);f,w=k>>3,k&7
        if w==0:v,i=varint(b,i)
        elif w==2:
            l,i=varint(b,i);v=b[i:i+l];i+=l
        elif w==1:v=b[i:i+8];i+=8
        elif w==5:v=b[i:i+4];i+=4
        out.append((f,v))
    return out
def mvt(b):
    res={}
    for f,v in pb(b):
        if f!=3: continue
        L=pb(v);name=None;keys=[];vals=[];feats=[];ext=4096
        for ff,vv in L:
            if ff==1:name=vv.decode()
            elif ff==3:keys.append(vv.decode())
            elif ff==4:
                for f2,v2 in pb(vv):
                    if f2==1:vals.append(v2.decode())
                    elif f2==2:vals.append(struct.unpack('<f',v2)[0])
                    elif f2==3:vals.append(struct.unpack('<d',v2)[0])
                    elif f2 in(4,5):vals.append(v2)
                    elif f2==6:vals.append((v2>>1)^-(v2&1))
                    elif f2==7:vals.append(bool(v2))
            elif ff==5:ext=vv
            elif ff==2:feats.append(vv)
        fl=[]
        for fb in feats:
            tags=[];geom=None;gt=None
            for f3,v3 in pb(fb):
                if f3==2:
                    j=0;tags=[]
                    while j<len(v3):
                        t,j=varint(v3,j);tags.append(t)
                elif f3==3:gt=v3
                elif f3==4:geom=v3
            props={keys[tags[k]]:vals[tags[k+1]] for k in range(0,len(tags),2)}
            # point geom
            xy=None
            if gt==1 and geom:
                j=0;c,j=varint(geom,j);x,j=varint(geom,j);y,j=varint(geom,j)
                zz=lambda n:(n>>1)^-(n&1)
                xy=(zz(x),zz(y))
            fl.append((props,xy))
        res[name]=(ext,fl)
    return res
def tile_ll(z,x,y,px,py,ext):
    n=2**z
    lon=(x+px/ext)/n*360-180
    lat=math.degrees(math.atan(math.sinh(math.pi*(1-2*(y+py/ext)/n))))
    return lat,lon
def ll2tile(lat,lon,z):
    n=2**z
    x=int((lon+180)/360*n)
    y=int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n)
    return x,y
if __name__=="__main__":
    h=hdr();print(json.dumps({k:v for k,v in h.items()}))
    print(dec(rng(*h['meta']),h['ic']).decode()[:3000])
```

### A.2 · Bajar una zona, deduplicar y filtrar (`bajar.py`)

```python
# bajar_zona: rectangulo -> JSON de lugares (usa pmt.py). Ver apendice A.
import pmt, json, time, sys
def bajar_zona(S, W, N, E, salida, z=14, max_teselas=60, pausa=0.15):
    x0, y1 = pmt.ll2tile(S, W, z); x1, y0 = pmt.ll2tile(N, E, z)
    if (x1 - x0 + 1) * (y1 - y0 + 1) > max_teselas:
        raise SystemExit("zona demasiado grande: reduce el rectangulo")
    vistos, out = set(), []
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            t = pmt.gettile(z, x, y); time.sleep(pausa)
            if not t: continue
            for name, (ext, feats) in pmt.mvt(t).items():
                for props, xy in feats:
                    if props.get("id") in vistos or not xy: continue   # dedup por id
                    vistos.add(props.get("id"))
                    props["lat"], props["lon"] = pmt.tile_ll(z, x, y, xy[0], xy[1], ext)
                    if S <= props["lat"] <= N and W <= props["lon"] <= E: out.append(props)
    json.dump(out, open(salida, "w"), ensure_ascii=False)
    return len(out)
def lista(p, k):                    # los campos de lista llegan como texto JSON
    try: return json.loads(p[k]) if p.get(k) else []
    except Exception: return []
def util(p, conf=0.7):              # filtro por defecto del conector
    return (p.get("confidence", 0) >= conf and p.get("operating_status") != "permanently_closed"
            and lista(p, "phones"))
if __name__ == "__main__":
    print(bajar_zona(39.44, -0.40, 39.50, -0.34, "zona.json"))
```

## Apéndice B · Common Crawl sin la API del índice (`cc.py`)

Búsqueda binaria en `cluster.idx` con rangos HTTP y lectura de un bloque `cdx`. Uso: `python3 cc.py CC-MAIN-2026-43 "es,habitissimo)/empresas"`. Para sacar el contenido de una página, el campo `filename`, `offset` y `length` de cada fila apuntan al registro WARC en `https://data.commoncrawl.org/<filename>` (petición con `Range: bytes=offset-(offset+length-1)`; no se probó la lectura del WARC en esta ronda).

```python
# Busqueda en el indice de Common Crawl SIN index.commoncrawl.org: cluster.idx (rangos HTTP) + bloque cdx-NNNNN.gz
import urllib.request, gzip, sys, json, io, zlib
UA = "cazaleads-research/0.1 (investigacion no comercial)"
CRAWL = sys.argv[1]
PREFIX = sys.argv[2]          # clave SURT, p.ej. "es,cylex)/valencia"
B = f"https://data.commoncrawl.org/cc-index/collections/{CRAWL}/indexes/"
def rng(name, a, n):
    r = urllib.request.Request(B + name, headers={"Range": f"bytes={a}-{a+n-1}", "User-Agent": UA})
    return urllib.request.urlopen(r, timeout=60).read()
size = int(urllib.request.urlopen(urllib.request.Request(B + "cluster.idx", method="HEAD", headers={"User-Agent": UA})).headers["Content-Length"])
def line_at(pos):
    # devuelve (inicio, linea) de la primera linea completa que empieza en >= pos
    b = rng("cluster.idx", max(pos - 1, 0), 4000)
    if pos > 0:
        i = b.index(b"\n") + 1
        start = pos - 1 + i
        b = b[i:]
    else:
        start = 0
    j = b.index(b"\n")
    return start, b[:j].decode()
lo, hi = 0, size
reqs = 0
while hi - lo > 8000:
    mid = (lo + hi) // 2
    s, l = line_at(mid); reqs += 1
    if l.split(" ")[0] <= PREFIX: lo = mid
    else: hi = mid
# lineas candidatas desde lo
blk = rng("cluster.idx", lo, 40000).decode().split("\n")[1:-1]
cands = [x.split("\t") for x in blk]
# bloque que puede contener PREFIX: el ultimo con clave <= PREFIX y los siguientes cuya clave empieza por PREFIX
sel = []
for k, c in enumerate(cands):
    key = c[0].split(" ")[0]
    if key <= PREFIX: sel = [c]
    elif key.startswith(PREFIX): sel.append(c)
    else: break
print("peticiones de busqueda binaria:", reqs, "| bloques cdx a bajar:", len(sel), file=sys.stderr)
n = 0
for c in sel[:3]:
    fname, off, ln = c[1], int(c[2]), int(c[3])
    data = rng(fname, off, ln)
    txt = gzip.decompress(data).decode("utf-8", "replace")
    for l in txt.splitlines():
        k = l.split(" ", 1)[0]
        if k.startswith(PREFIX):
            n += 1
            if n <= 4: print(l[:300])
print("filas con ese prefijo en los bloques bajados:", n, file=sys.stderr)
```

## Apéndice C · Consultas literales usadas

```text
# Listar versiones de Overture
GET https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/?list-type=2&prefix=release/&delimiter=/
# Particiones de lugares
GET https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/?list-type=2&prefix=release/2026-11-18.0/theme=places/&max-keys=20
# Pie del Parquet (8 ultimos bytes)
GET <parquet>  Range: bytes=-8        -> 206, longitud de pie + "PAR1"
# Cabecera PMTiles
GET https://tiles.overturemaps.org/2026-11-18.0/places.pmtiles  Range: bytes=0-126   -> 206
# Foursquare (metadatos publicos y descarga)
GET https://huggingface.co/api/datasets/foursquare/fsq-os-places                       -> 200
GET https://huggingface.co/datasets/foursquare/fsq-os-places/resolve/main/release/dt=2024-12-03/places/parquet/places-00000.zstd.parquet -> 401
# Common Crawl
GET https://index.commoncrawl.org/collinfo.json
GET https://index.commoncrawl.org/CC-MAIN-2026-43-index?url=paginasamarillas.es/*&output=json&limit=2   -> 200 (9 s)
GET https://index.commoncrawl.org/CC-MAIN-2026-43-index?url=cylex.es/valencia/*&output=json&limit=2&matchType=prefix -> 504
GET https://data.commoncrawl.org/cc-index/collections/CC-MAIN-2026-43/indexes/cluster.idx  (Range)
# Overpass (necesita User-Agent; sin el, 406)
POST https://overpass-api.de/api/interpreter  data=[out:json][timeout:120]; ( nwr["name"]["amenity"~"restaurant|bar|cafe|pub|fast_food"](39.44,-0.40,39.50,-0.34); nwr["name"]["shop"](...); nwr["name"]["office"](...); nwr["name"]["craft"](...); nwr["name"]["amenity"~"dentist|clinic|doctors|pharmacy|bank|veterinary|school|gym"](...); nwr["name"]["tourism"~"hotel|hostel|guest_house|apartment"](...); ); out tags center;
# Wikidata
SELECT (COUNT(?i) AS ?n) (COUNT(?w) AS ?web) (COUNT(?t) AS ?tel) WHERE { ?i wdt:P159 wd:Q8818 . OPTIONAL{?i wdt:P856 ?w} OPTIONAL{?i wdt:P1329 ?t} }   -> 399 / 258 / 12
# Datos abiertos de Valencia
GET https://opendata.vlci.valencia.es/api/3/action/package_search?q=hosteleria&rows=6
# Recetas de busqueda web del agente
site:paginasamarillas.es inmobiliarias Valencia
site:habitissimo.es empresas reformas Valencia teléfono
<nombre exacto del negocio> <ciudad> teléfono
```

## Apéndice D · Qué hay que construir a partir de esta ficha (para quien implemente)

1. `fuentes/overture.py`: `bajar_zona` + caché de directorios PMTiles + normalización a la ficha común (`nombre`, `categoria`, `direccion`, `lat`, `lon`, `telefonos[]` con tipo móvil/fijo, `webs[]`, `emails[]`, `redes[]`, `confianza`, `estado`, `origen="overture"`).
2. Fusión con OSM por nombre normalizado + distancia ≤ 120 m (el solape medido fue 56 %).
3. Estado de prueba visible al arrancar: «Overture: funciona; zona X: N negocios con teléfono y web».
4. Receta «teléfono por nombre» documentada en la skill como paso opcional tras la fusión.
5. Aviso en la skill: atribución y recordatorio legal por canal antes de generar guiones de llamada o WhatsApp.
