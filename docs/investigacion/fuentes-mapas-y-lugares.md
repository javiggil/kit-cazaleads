---
titulo: Fuentes de mapas y lugares para sacar negocios por zona y categoría
fecha: 2026-11-22
---

# Mapas y APIs de lugares: fuentes para cazaleads

Ficha de investigación. Todo lo marcado como «probado hoy» se ejecutó el 2026-11-22 con peticiones GET/POST de lectura, pocas y con pausa, con User-Agent identificado. Lo que no se pudo comprobar está marcado como «sin comprobar». No hay datos personales: los ejemplos de respuesta están anonimizados o son de entidades públicas.

## 1. Veredicto en cinco líneas

1. **OpenStreetMap vía Overpass es la única fuente de lugares que funciona hoy sin clave, sin tarjeta y con datos de contacto**. Entra como conector en código (Python estándar, `urllib`).
2. **Pero la cobertura de contacto es floja y desigual**: en Segovia (probado) solo 24 % de los POIs tienen teléfono, 15 % web, 4 % email, y la categoría de peluquerías/estética tenía solo 6 resultados en una ciudad de unos 50.000 habitantes (la realidad son bastantes más; cifra real sin comprobar). OSM sirve para descubrir y localizar; no para completar teléfono/web.
3. **Google Places (New) es la mejor cobertura de teléfono/web**, con cuota gratis mensual por SKU, pero exige clave + cuenta de facturación y sus condiciones prohíben guardar/exportar contenido más allá de `place_id` y cachés cortas. Entra solo como extra opcional con clave, con aviso claro.
4. **Foursquare, HERE, TomTom, Azure Maps y Apple Maps** responden 401 sin clave (probado). Todos necesitan clave. Foursquare, HERE y TomTom son candidatos a extra opcional; Apple y Bing/Azure, descartar o dejar como curiosidad.
5. **Google Maps por navegador**: el HTML estático de búsqueda no trae listados (probado: 0 teléfonos en 232 KB). Sin API solo se ve con navegador real, y las condiciones de Google lo prohíben para listas de contactos. Receta con navegador manual y a mano, no automatizada masivamente.

## 2. Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba | Condiciones de uso |
|---|---|---|---|---|---|
| OSM / Overpass | Mundial (España: cobertura irregular) | Nombre, categoría, dirección, coords y, cuando existen, `phone`, `website`, `email`, `opening_hours`, a veces `contact:whatsapp` | Gratis | **funciona-sin-clave** (probado, 509 POIs en Segovia) | ODbL (atribución, share-alike en bases derivadas). Servidor público: máx. ~10.000 consultas/día, 1 GB/día; uso comercial: instancia propia o de pago |
| Nominatim (OSM) | Mundial | Geocodificar «zona» a lat/lon, bbox e id de relación OSM | Gratis | **funciona-sin-clave** (probado) | 1 petición/s máx., User-Agent propio, cachear; no es para listar negocios masivamente |
| Google Places API (New) | Mundial, mejor cobertura | Nombre, dirección, coords, teléfono, web, horario, rating, estado del negocio, tipo | Pago por SKU con cupo gratis mensual (ver detalle) | **necesita-clave** (probado: 403 sin clave) | No scraping, caché limitada, `place_id` guardable; prohibido para armar listas de telemarketing según resúmenes (sin verificar texto literal) |
| Google Maps (web, navegador) | Mundial | Lo que ve una persona: ficha con teléfono, web, horario, reseñas | Gratis | **necesita-navegador** (HTML estático sin listados) | Términos de usuario final: prohibido crear/aumentar bases de listados o listas de telemarketing para un servicio similar a Google Maps |
| Foursquare Places | Mundial | Nombre, dirección, categoría, tel, web, redes (según campos y tarifa) | Créditos mensuales de prueba (sin comprobar cifra exacta ver detalle) | **necesita-clave** (probado: 401 sin clave) | Términos de desarrollador; pueden cambiar/quitar créditos con aviso; almacenamiento: sin comprobar |
| Foursquare OS Places (dataset) | Mundial | Dataset descargable de POIs, 20+ atributos | Gratis | **sin comprobar** (acceso con aceptar contacto en Hugging Face; no entré) | Apache 2.0 según Hugging Face; campos de tel/web sin comprobar |
| Bing Maps for Enterprise | Mundial | LocalSearch POI | Retirado para cuentas nuevas | **bloqueada** (probado: NoCredentials; no hay altas desde 30-06-2024; cuentas básicas cortadas el 30-06-2025) | Solo licencias Enterprise antiguas hasta 30-06-2028 |
| Azure Maps | Mundial | Search POI con teléfono/web (campos exactos sin comprobar) | ~5.000 búsquedas gratis/mes (fuente secundaria) | **necesita-clave** (probado: 401) | Alta con cuenta Azure y tarjeta; condiciones sin comprobar |
| Apple Maps Server API | Mundial | Search, geocode, autocompletar | Gratis hasta 25.000 llamadas/día por equipo (junto con MapKit JS) | **necesita-clave** (probado: 401; requiere JWT y cuenta Apple Developer de pago) | Programa Apple Developer; condiciones de caché sin comprobar |
| HERE Discover/Search | Mundial | POIs con contactos | Plan gratuito: cifras contradictorias (2.500 o 5.000 búsquedas/mes) | **necesita-clave** (probado: 401) | Términos HERE; almacenamiento sin comprobar |
| TomTom Search / POI | Mundial | POI Search con datos de contacto (campos sin comprobar) | 2.500 peticiones no-tile gratis (¿al día o al mes?: contradictorio), POI search 2,50 USD/1.000 | **necesita-clave** (probado: 401) | Términos TomTom; sin comprobar |
| Wikidata (SPARQL) | Mundial | Solo entidades notables: web oficial (P856), teléfono (P1329) | Gratis | **funciona-sin-clave** (probado) | CC0; sirve para grandes empresas, no para negocio local |

## 3. Detalle por fuente

### 3.1 OpenStreetMap / Overpass (probado hoy, funciona sin clave)

**Endpoint**: `https://overpass-api.de/api/interpreter` (POST con `data=` la consulta). Estado: `GET https://overpass-api.de/api/status` devolvió «2 slots available now».

**Receta robusta para una ciudad (dos pasos, ambos probados)**

Paso 1, Nominatim: geocodificar el texto de la zona.

```
GET https://nominatim.openstreetmap.org/search?q=Segovia,España&format=jsonv2&limit=1
```

Respuesta recortada:

```json
[{"osm_type":"relation","osm_id":346134,"lat":"40.9481192","lon":"-4.1172101",
  "category":"boundary","type":"administrative","addresstype":"city",
  "display_name":"Segovia, Castilla y León, España",
  "boundingbox":["40.8347208","40.9879858","-4.3367483","-4.0524543"]}]
```

Paso 2, Overpass con el id de área = `3600000000 + osm_id` de la relación (346134 pasa a 3600346134). Esto evita el error típico de buscar el área por `name`, que puede coincidir con municipios homónimos.

```
[out:json][timeout:60];
nwr["shop"~"hairdresser|beauty"](area:3600346134);
out tags center;
```

La consulta amplia que midió la cobertura (por nombre, con `admin_level=8`):

```
[out:json][timeout:60];
area["name"="Segovia"]["admin_level"="8"]->.a;
(
  nwr["shop"](area.a);
  nwr["amenity"~"restaurant|cafe|bar|pharmacy|dentist|clinic|doctors|veterinary"](area.a);
  nwr["craft"](area.a);
  nwr["office"](area.a);
  nwr["healthcare"](area.a);
);
out tags center;
```

`out tags center` es lo importante: devuelve etiquetas y un punto (`center`) también para áreas y relaciones, sin geometría pesada.

Ejemplo de elemento recortado (una taquilla pública, no un particular):

```json
{"type":"node","lat":40.95,"lon":-4.13,
 "tags":{"name":"Taquilla (ejemplo)","shop":"ticket","phone":"+34 921 XX XX XX",
         "website":"https://ejemplo.es/","opening_hours":"Nov-Mar 10:00-18:00,Apr-Oct 10:00-20:00",
         "addr:street":"Plaza (ejemplo)"}}
```

**Resultado de cobertura medido (Segovia, 509 elementos, resultado de la consulta amplia)**

| Dato | Con dato | % |
|---|---|---|
| Teléfono (`phone` o `contact:phone`) | 120 | 24 % |
| Web (`website` o `contact:website`) | 76 | 15 % |
| Teléfono o web | 139 | 27 % |
| Email | 20 | 4 % |
| Horario (`opening_hours`) | 101 | 20 % |
| Calle (`addr:street`) | 171 | 34 % |
| WhatsApp (`contact:whatsapp`) | 1 | 0,2 % |

Categorías dominantes: restaurantes 96, bares 49, cafés 23, farmacias 22, supermercados 21, ropa 20, oficinas de administración 17, clínicas 12. Ojo: 17 de las oficinas son públicas, no son clientes.

Prueba de cola larga: `shop~"hairdresser|beauty"` devolvió solo **6 elementos** (1 con teléfono, 0 con web). Es el patrón general: restauración y farmacias están bien mapeadas; peluquerías, talleres, gestorías, academias, etc. están muy por debajo de la realidad. Solo probé una ciudad: no extrapolar a toda España sin repetir en 2 o 3 más (sin comprobar).

**Etiquetas útiles para elegir categoría**

- `shop=*`: hairdresser, beauty, bakery, car_repair (es `shop=car_repair`), clothes, florist, optician, etc.
- `amenity=*`: restaurant, cafe, bar, pharmacy, dentist, clinic, doctors, veterinary, driving_school.
- `craft=*`: carpenter, plumber, electrician, painter (oficios).
- `office=*`: lawyer, accountant, estate_agent, insurance, company (incluye públicos: filtrar `government`).
- `healthcare=*`: physiotherapist, dentist, etc.
- Contacto: `phone` (más extendido) y `contact:phone` (equivalente, 2010); también `website`/`contact:website`, `email`/`contact:email`, `contact:whatsapp`, `opening_hours`. El conector debe leer **ambas** claves.

**Límites y condiciones** (leídos hoy en la wiki de OSM)

- Servidor público: no más de 10.000 consultas/día ni 1 GB/día, 10 min de proceso al día; tras un 429/406 esperar 30 s; no paralelizar; identificarse con User-Agent; cachear.
- La propia wiki avisa de que el servidor principal está sobrecargado y puede fallar.
- Uso comercial: instancia propia o de pago. cazaleads corre en local para una persona con pocas consultas, pero conviene reconocerlo en la ficha de usuario.
- Instancias alternativas (según la wiki, sin probarlas): dresel.systems (gratis, sin clave, 4 consultas paralelas), Overpass.ch (gratis hasta 10.000/mes con clave), private.coffee (sin límite, avisar si es grande). `overpass.kumi.systems` no respondió hoy (probado, sin código HTTP): no depender de él.
- Licencia ODbL: atribución «© OpenStreetMap contributors» y, si se publica una base derivada, share-alike. Para uso interno de prospección no hay problema.

### 3.2 Nominatim (probado hoy, funciona sin clave)

- Endpoint: `https://nominatim.openstreetmap.org/search`. También `reverse`.
- Parámetros útiles: `q`, `format=jsonv2`, `limit`, `countrycodes=es`, `addressdetails=1`.
- Sirve para: convertir «Segovia» en id de relación, bbox y centro. No para sacar negocios por categoría en masa.
- Política (leída hoy): 1 petición/s, User-Agent propio (los agentes por defecto de librerías no valen), cachear todo, no hacer geocodificación masiva recurrente (máx. 4 peticiones/min si es larga). Atribución ODbL.
- Trampa: el primer resultado de una búsqueda ambigua («San Pedro») puede ser otro municipio; añadir `countrycodes=es` y mostrar `display_name` al usuario para confirmar.

### 3.3 Google Places API (New) (probado hoy: necesita-clave)

Consulta exacta de prueba y respuesta sin clave:

```
POST https://places.googleapis.com/v1/places:searchText
Content-Type: application/json
X-Goog-FieldMask: places.displayName

{"textQuery":"peluquería en Segovia"}
```

Respuesta: `403 PERMISSION_DENIED` («Permission denied on the service»). Con clave, el patrón correcto es añadir la cabecera `X-Goog-Api-Key: <CLAVE>` y una máscara de campos. No lo pude ejecutar con clave (sin comprobar la respuesta real).

Máscara de campos para nuestro caso (según la tabla de campos de Google leída hoy):

```
X-Goog-FieldMask: places.id,places.displayName,places.formattedAddress,places.location,places.nationalPhoneNumber,places.websiteUri,places.regularOpeningHours,places.businessStatus
```

**Importante**: teléfono (`nationalPhoneNumber`, `internationalPhoneNumber`), `websiteUri`, `regularOpeningHours` y `rating` caen en el nivel **Enterprise**, el más caro. Pedir solo `id`, nombre, dirección y coordenadas baja a Essentials/Pro.

**Cuota gratis y precios (página oficial de precios leída hoy, USD por 1.000 eventos, primer tramo 0 a 100.000)**

| SKU | Gratis/mes | Precio |
|---|---|---|
| Text Search Essentials (solo IDs) | Ilimitado | 0 |
| Text Search Pro | 5.000 | 32,00 |
| Text Search Enterprise | 1.000 | 35,00 |
| Nearby Search Pro | 5.000 | 32,00 |
| Nearby Search Enterprise | 1.000 | 35,00 |
| Place Details Essentials | 10.000 | 5,00 |
| Place Details Pro | 5.000 | 17,00 |
| Place Details Enterprise | 1.000 | 20,00 |

Lectura práctica: con teléfono y web pedidos en la misma búsqueda, el cupo gratis son ~1.000 búsquedas/mes (Enterprise). Cada búsqueda de texto devuelve hasta 20 lugares por página (límite por petición sin comprobar con clave). Una ciudad y una categoría cuestan pocas decenas de peticiones. Para 1.000 negocios con teléfono/web: unas 50 peticiones, dentro de lo gratis.

Trampas:
- Requiere proyecto en Google Cloud con **facturación activa (tarjeta)** aunque uses solo el cupo gratis.
- Las cifras de cupo han cambiado en 2025 y los resultados de búsqueda eran contradictorios; usar la página oficial en el momento de montar y poner un tope de gasto/cuota en la consola.
- **Condiciones**: el contrato de Maps Platform solo permite cachear `place_id` de forma indefinida; el resto, por tiempo limitado (un resultado menciona 30 días naturales) y fuera del EEE puede variar; hay prohibición de scraping y, según resúmenes secundarios, de usar el contenido para listas de leads/telemarketing. Esos puntos los leí en fuentes secundarias, **no en el texto literal del contrato**. Decisión de diseño: tratar Google como extra opcional con clave del propio usuario, no guardar sus campos de contacto en la base permanente más allá de lo que él decida y avisarle (de su responsabilidad), y no combinar nunca el resultado con scraping.

### 3.4 Google Maps por navegador (probado hoy: necesita-navegador)

Prueba: `GET https://www.google.com/maps/search/peluqueria+Segovia` con curl devolvió HTTP 200, 232 KB, y **0** apariciones de `+34` (es decir, sin teléfonos en el HTML estático). Los listados se pintan con JavaScript. No inspeccioné el resto del HTML, ni probé el consentimiento de cookies.

Qué se ve en navegador real (por conocimiento general, sin comprobar hoy en esta sesión): ficha con teléfono, web, horario, valoración, reseñas.

Condiciones: los términos para usuario final (junio 2025, vistos en resumen de búsqueda) prohíben usar Google Maps para crear o aumentar una base de listados, lista de correo o de telemarketing para un servicio similar a Google Maps. Los términos de Maps Platform (3.2.3, citado por un blog, sin verificar) hablan de «no scraping».

Decisión: **receta manual con navegador, nunca automatizar extracción masiva**. Úsese solo para verificar a mano un lead concreto (¿existe?, ¿abierto?, ¿teléfono?) cuando la ruta ya está hecha.

### 3.5 Foursquare Places (probado hoy: necesita-clave)

Pruebas sin clave:

```
GET https://api.foursquare.com/v3/places/search?query=cafe&near=Segovia          -> 401
GET https://places-api.foursquare.com/places/search?query=cafe&near=Segovia
    (X-Places-Api-Version: 2025-06-17)                                            -> 401
```

La API antigua (`v3`) y la nueva (`places-api.foursquare.com`) coexisten; la nueva usa cabecera de versión. Autenticación con clave tipo Bearer (formato exacto sin comprobar).

Coste según búsqueda de hoy: sandbox con 200 USD de créditos gratis al mes que no se acumulan, luego pago por uso; fuentes secundarias hablan de 10.000 llamadas gratis en endpoints Pro y 15 USD por 1.000 después, contradictorias entre sí. Foursquare se reserva cambiar o quitar los créditos con aviso de 30 días. Campos de teléfono/web: **sin comprobar** (la documentación respondió 404 a mi petición).

**Foursquare OS Places**: dataset abierto (Apache 2.0 según Hugging Face, 20+ atributos, 1.000+ categorías) descargable en Parquet, pero ahora con acceso condicionado a dar un contacto en Hugging Face. Útil como descarga masiva para un extra futuro, pero pesada para el plug and play; sin comprobar tel/web ni cobertura en España.

### 3.6 Bing Maps y Azure Maps (probado hoy: bloqueada / necesita-clave)

```
GET https://dev.virtualearth.net/REST/v1/LocalSearch/?query=peluqueria&userLocation=40.95,-4.12
-> authenticationResultCode: "NoCredentials"
GET https://atlas.microsoft.com/search/poi/json?api-version=1.0&query=peluqueria&lat=40.95&lon=-4.12
-> 401 Unauthorized
```

- Bing Maps for Enterprise: sin altas nuevas desde 30-06-2024; cuentas básicas sin servicio desde 30-06-2025; clientes Enterprise hasta 30-06-2028. **Descartar**.
- Azure Maps: heredero. Search POI existe; ~5.000 búsquedas gratis/mes según una fuente secundaria. Alta con cuenta Azure y tarjeta. Campos de contacto y condiciones: sin comprobar. Prioridad baja.

### 3.7 Apple Maps (probado hoy: necesita-clave)

```
GET https://maps-api.apple.com/v1/search?q=peluqueria
-> 401 {"error":{"message":"Not Authorized"}}
```

Maps Server API: 25.000 llamadas al día por equipo compartidas con MapKit JS (documentación de Apple vía búsqueda). Exige token JWT firmado con clave privada de una cuenta Apple Developer (de pago). Sin comprobar qué campos de contacto devuelve el endpoint de búsqueda para negocios. Para un producto plug and play, la barrera de entrada es alta: **descartar**.

### 3.8 HERE (probado hoy: necesita-clave)

```
GET https://discover.search.hereapi.com/v1/discover?at=40.95,-4.12&q=peluqueria
-> 401 {"error":"Unauthorized","error_description":"No credentials found"}
```

Plan gratuito: geocodificación unos 30.000/mes; Search/Discover entre 2.500 y 5.000/mes según la página (fuentes contradictorias). Los resultados incluyen `contacts` (teléfonos, webs) según la documentación general de HERE (sin comprobar con clave). Extra opcional plausible.

### 3.9 TomTom (probado hoy: necesita-clave)

```
GET https://api.tomtom.com/search/2/poiSearch/peluqueria.json?lat=40.95&lon=-4.12
-> 401 "You are missing valid authentication credentials"
```

Precios: 2.500 peticiones no-tile gratis (diarias según la tienda, mensuales según el aviso de precios: contradictorio) y POI Search a 2,50 USD por 1.000. La API «Points of Interest» (ratings, fotos, horarios) está en preview privada. Extra opcional posible.

### 3.10 Wikidata (probado hoy: funciona-sin-clave)

Endpoint SPARQL: `https://query.wikidata.org/sparql` (GET con `query=`, `Accept: application/sparql-results+json`).

Consulta probada: empresas con sede en Sevilla (Q8717) y web oficial.

```
SELECT ?i ?iLabel ?w ?p WHERE {
  ?i wdt:P159 wd:Q8717 ; wdt:P856 ?w .
  OPTIONAL { ?i wdt:P1329 ?p }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "es". }
} LIMIT 3
```

Respuesta recortada: 3 resultados con `w` = web oficial (empresas medianas/grandes de energía y servicios) y sin `p` (teléfono). Trampa: las consultas complejas con `P31/P279*` (recorrido de jerarquía) dieron timeout a 60-90 s; usar propiedades directas y `LIMIT`. Utilidad para cazaleads: casi nula para negocio local; solo grandes empresas. Conector opcional muy bajo en prioridad.

Atención: la primera consulta que probé («en Segovia», Q1768) no devolvió resultados porque no sabía el QID correcto de la ciudad; los QID se buscan con `wbsearchentities` (probado: funciona).

### 3.11 Overture Maps (extra, solo búsqueda; no probado)

Dataset abierto de lugares (más de 64 millones, con teléfonos, webs, emails, redes en arrays), publicado mensualmente en GeoParquet y BigQuery, licencia mixta (la fuente indicaba ODbL en Earth Engine; sin comprobar en origen). Consulta típica: leer el Parquet con DuckDB filtrando por bbox. Cobertura de contacto en España: sin comprobar. Requiere DuckDB o pyarrow (dependencia), así que no entra en el núcleo con cero dependencias; candidata a extra opcional futura y a medir en cuanto se pueda.

## 4. Comparativa de cobertura de teléfono y web

Medido hoy solo en OSM (Segovia): 24 % teléfono, 15 % web, 4 % email. En el resto de fuentes **no pude medirlo** porque todas exigen clave (probado, 401/403).

Cualitativo (no medido, a verificar por el usuario con una prueba de 50 negocios): el consenso general es que Google tiene la mayor cobertura de teléfono y web en España, que Foursquare/HERE/TomTom/Azure van por detrás, y que OSM es la más irregular. Tratarlo como hipótesis, no como dato.

Prueba propuesta para la skill (barata): al arrancar, si hay clave de otro proveedor, hacer 20 peticiones en la zona y calcular el % de teléfono y web contra OSM. Así el producto mide en lugar de suponer.

## 5. Recomendación

### Conector en código (Python estándar, cero dependencias, sin clave)

1. **`osm_overpass`** (principal): Nominatim → id de área → Overpass por categorías → normalizar a `{nombre, categoria, direccion, lat, lon, telefono, web, email, horario, osm_id, fuente}`. Leer `phone` y `contact:phone`, `website` y `contact:website`, `email` y `contact:email`, `contact:whatsapp`.
2. **`nominatim`**: parte del anterior, también para pasar de dirección a coordenadas en la ruta.

Reglas del conector: User-Agent propio y fijo; una petición a la vez; pausa mínima de 1 s entre Nominatim, 30 s tras 429/406; caché en disco por consulta; reintento con otra instancia pública (dresel.systems) si overpass-api.de falla; `timeout` de 60 s; mostrar al usuario qué área se resolvió.

Esquema de la llamada (sin ejecutar como código, solo la forma; la consulta Overpass sí se probó con curl):

```python
import json, time, urllib.parse, urllib.request
UA = "cazaleads/0.1 (uso local)"
def overpass(q):
    data = urllib.parse.urlencode({"data": q}).encode()
    req = urllib.request.Request("https://overpass-api.de/api/interpreter", data, {"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["elements"]
```

### Receta con navegador (sin automatizar en masa)

- **Google Maps en navegador**: solo verificación manual de un lead concreto (existe, abierto, teléfono). Dejar la receta como paso opcional en la ficha del lead, nunca como bucle de extracción.
- **Páginas Amarillas y webs propias del negocio** quedan fuera de esta ficha (otra investigación).

### Extra opcional con clave del usuario

- **Google Places (New)**: la mejor para completar teléfono y web de los leads ya descubiertos; usar `places.nationalPhoneNumber` y `places.websiteUri` con máscara mínima; tope de cuota y aviso de condiciones.
- **Foursquare Places**, **HERE** y **TomTom**: conectores opcionales de segunda línea si el usuario ya tiene clave. Verificar campos de contacto en cuanto haya clave.

### Descartar

- **Bing Maps** (retirado) y **Apple Maps** (JWT y cuenta de pago de desarrollador).
- **Azure Maps** de momento (tarjeta + sin ventaja demostrada).
- **Wikidata**: no entra salvo que algún día se quiera prospectar grandes empresas.
- **Foursquare OS Places** y **Overture**: pesados y con dependencias; futuro, no núcleo.

## 6. Trampas (resumen)

1. **OSM subestima la cola larga**: 6 peluquerías en una capital provincial. Avisar al usuario de «cobertura baja en este sector» cuando el recuento sea bajo y sugerir otras fuentes.
2. **Teléfono en dos claves** (`phone` y `contact:phone`) y formatos de número irregulares (`+34 921 21 05 15` o sin prefijo). Normalizar a E.164 español antes de fusionar.
3. **Áreas por nombre**: usar el id de relación de Nominatim (3600000000 + osm_id), no `area["name"=...]`.
4. **Oficinas públicas** (`office=government`) entran en la consulta de `office`: filtrarlas.
5. **Nodos, vías y relaciones**: usar `nwr` y `out tags center`; si no, se pierden negocios mapeados como edificios.
6. **Overpass sobrecargado**: guardar caché y reintentar; 30 s de pausa tras 429/406.
7. **Google**: facturación obligatoria, SKU Enterprise por pedir teléfono/web, caché limitada y prohibición de scraping. Sin comprobar el texto literal de los contratos; remitir al usuario a leerlos.
8. **Cifras de planes gratuitos contradictorias** entre fuentes (HERE, TomTom, Foursquare). No prometerlas en la documentación al usuario: «consulta tu consola».
9. **Datos personales**: los autónomos aparecen en OSM/Google con su nombre; el teléfono de un autónomo es dato personal (RGPD). La ficha de cazaleads debe decir que el uso es de prospección B2B con interés legítimo y que no envía nada sola (sin comprobar el encaje jurídico; es una cuestión legal para el usuario).
10. **No hay datos de ejemplo con personas**: los de esta ficha son anonimizados.

## 7. Fuentes consultadas

- https://wiki.openstreetmap.org/wiki/Overpass_API
- https://wiki.openstreetmap.org/wiki/Key:contact:phone
- https://operations.osmfoundation.org/policies/nominatim/
- https://developers.google.com/maps/billing-and-pricing/pricing
- https://developers.google.com/maps/documentation/places/web-service/data-fields
- https://cloud.google.com/maps-platform/terms/maps-service-terms
- https://www.google.com/help/terms_maps
- https://location.foursquare.com/pricing/
- https://learn.microsoft.com/bingmaps/getting-started/
- https://blogs.bing.com/maps/2025-01/What-are-my-options-regarding-Bing-Maps-for-Enterprise-Retirement
- https://developer.apple.com/documentation/applemapsserverapi
- https://developer.tomtom.com/pricing
- https://developers.here.com/plans
- https://docs.overturemaps.org/guides/places
- https://huggingface.co/datasets/foursquare/fsq-os-places
