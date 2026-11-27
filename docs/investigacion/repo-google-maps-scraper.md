---
titulo: Ficha del repo gosom/google-maps-scraper
fecha: 2026-11-22
---

# gosom/google-maps-scraper

Repo: https://github.com/gosom/google-maps-scraper (existe, es público). Clonado superficial (`--depth 1`, 1 commit visible, así que el historial no se ha podido revisar). Solo lectura: no se ha instalado ni ejecutado nada. Los datos de actividad salen de una petición GET a `api.github.com/repos/gosom/google-maps-scraper` y a `/releases/latest`.

## 1. Qué hace de verdad (frente a lo que promete)

**Promete:** "extraer leads de Google Maps, emails, reseñas, teléfonos, webs, coordenadas... con CLI, Web UI, API REST y plataforma SaaS". El carrusel lo vende como "scraper de Google Maps a base de leads".

**Hace en realidad:**
- Es un **raspador de navegador** (Playwright/Chromium headless, vía la librería del mismo autor `gosom/scrapemate`). Abre `google.com/maps/search/<consulta>`, hace scroll infinito en el panel de resultados, abre la ficha de cada negocio y lee un JSON interno que Google mete en la página (`window.APP_INITIALIZATION_STATE`). No usa la Places API oficial.
- **No puntúa ni prioriza leads.** No hay fórmula de scoring, ni señales, ni clasificación de calidad. Solo extrae campos crudos, deduplica por URL y opcionalmente visita la web del negocio para sacar emails.
- **No decide canal ni genera guiones.** Es solo la capa de captura (equivale a una de nuestras fuentes). Lo único "lead" es una exportación a un SaaS del propio autor (LeadsDB, de pago, ver sección 7).
- La promesa de "33+ datos" es cierta en campos (README lista 37), pero muchos son relleno de Google (popular_times, about, images). Para prospección los útiles son: nombre, categoría, dirección, teléfono, web, valoración, nº reseñas, coordenadas, estado, horario, place_id/cid, y emails si se activa.
- Aviso propio del README (línea ~778): "Unauthorized scraping may violate terms of service". Raspar Google Maps incumple sus condiciones de uso; es un riesgo legal/de bloqueo asumido por el usuario.
- El README promete ~120 lugares/minuto (sin comprobar, no se ha ejecutado).
- Novedad relevante: el repo trae una **skill de agente** (`skills/google-maps-scraper/`, v1.12.1) que envuelve el binario en Docker. Detalle en sección 5.

## 2. Licencia, actividad y madurez

- Licencia: **MIT** (fichero LICENSE, copyright 2023 Georgios Komninos; la API de GitHub confirma `mit`). Se puede copiar código y adaptarlo. Dependencias principales (scrapemate, playwright-go, goquery, go-emailaddress, open-location-code): licencias sin comprobar.
- Lenguaje: Go (go.mod declara `go 1.27.4`), 142 ficheros .go.
- Creado 2023-04-22. Último push 2026-11-21 (el día anterior a esta ficha). Última release `v1.19.1` publicada 2026-11-21.
- 8.300 estrellas, 1.323 forks, 66 issues abiertas, no archivado (API de GitHub, 2026-11-22).
- Madurez: alta para el núcleo (tests por todas partes: `entry_test.go`, `emailjob_test.go`, `grid_test.go`, etc.). El autor vende además "puesta en marcha de pago" (cal.eu en el README) y tiene patrocinadores de proxies: es un proyecto con negocio detrás.
- **Fragilidad real:** el parser lee posiciones fijas dentro de un array anónimo de Google. Ejemplos en `gmaps/entry.go`: nombre `darray[11]`, categorías `[13]`, dirección `[18]`, web `[7][0]`, teléfono `[178][0][0]`, plus code `[183][2][2][0]`, rating `[4][7]`, nº reseñas `[4][8]`, lat/lon `[9][2]`/`[9][3]`, place_id `[78]`, data_id `[10]`. Hay comentarios que delatan roturas: el estado `[34][4][4]` "went dead ~2026-07" y ahora se lee `[88][0]`; el horario cambió de `[34][1]` a `[203][0]` "as of Nov 2025". Es decir, **Google cambia el formato cada pocos meses y el autor parchea**. Cualquier copia nuestra se rompería sin mantenimiento.

## 3. Fuentes de datos y cómo las consulta

Única fuente de captura: **Google Maps** (más la web propia de cada negocio para emails).

**Modo normal (navegador), `gmaps/job.go`:**
- URL de búsqueda: `https://www.google.com/maps/search/<query urlencoded>` con parámetro `hl=<idioma>` (p. ej. `es`).
- Con coordenadas: `https://www.google.com/maps/search/<q>/@<lat>,<lon>,<zoom>z` (geo y zoom deben ir juntos).
- También acepta URLs de Maps directas (`google.com/maps...`, `maps.google.com/maps?...`, `maps.app.goo.gl/...`) y ids propios al final de línea: `Nombre #!#MiId`.
- Cookies: ejecuta JS que pulsa el botón dentro de `form[action*="consent.google"]` o un botón cuyo texto contenga `reject`/`decline`/`ablehnen`.
- Selector de lista: `div[role=feed]` (espera hasta 10 s). Enlaces a fichas: `div[role=feed] div[jsaction]>a` (atributo `href`).
- Caso "un solo resultado": Google redirige a `/maps/place/...`; el código espera hasta 5 s a que la URL contenga `/maps/place/` y trata la página como ficha.
- Scroll (`scroll()`): fija `scrollTop = scrollHeight` en el feed, espera, y repite hasta `-depth` veces o hasta que la altura no crezca. Espera creciente 100 ms x1,5 con tope 2 s. `depth` por defecto 10; la skill recomienda 1 para pruebas.
- Ficha (`gmaps/place.go`): navega a la URL del lugar y evalúa JS que busca en `window.APP_INITIALIZATION_STATE[3]` el primer string que empiece por `)]}'` en los índices 6 o 5 de cada array. Quita el prefijo y parsea JSON. Si falla, reintenta 200 ms y, tras 30 s, recarga la página (2 intentos).
- Límite práctico de Google: ~120 resultados por búsqueda (lo dice el comentario de `grid/grid.go`). Por eso existe el modo rejilla.

**Modo rápido (beta), `gmaps/searchjob.go`:**
- Petición GET directa (sin abrir fichas) a `https://maps.google.com/search` con parámetros: `tbm=map`, `authuser=0`, `hl=<idioma>`, `q=<consulta>` y un parámetro `pb` enorme con plantilla: `!4m12!1m3!1d3826.902183192154!2d<lon>!3d<lat>!2m3!1f0!2f0!3f0!3m2!1i600!2i800!4f<zoom>!7i20!8i0!10b1!12m22...`. Devuelve JSON con la primera línea basura (se descarta la primera línea).
- Devuelve hasta **21 resultados por consulta**, ordenados por distancia (Haversine, radio por defecto 10.000 m), con datos básicos. `ParseSearchResults` (`gmaps/multiple.go`) lee: id `[0]`, título `[11]`, categorías `[13]`, web `[7][0]`, rating `[4][7]`, reseñas `[4][8]`, dirección `[2]`.
- No combinable con rejilla. El propio README avisa "puede bloquear".

**Emails (`gmaps/emailjob.go`), opcional con `-email`:**
- Solo se lanza si la ficha tiene web y esa web no contiene `facebook`, `instragram` (sic, con errata, así que Instagram nunca se filtra de verdad) o `twitter`.
- Normaliza URLs de redirección de Google: `/url?q=<destino>` se convierte en el destino.
- Hace **una sola petición GET a la URL de la web** (la que dio Maps), sin rastrear `/contacto`, sin reintentos (`MaxRetries 0`). Si falla, devuelve la ficha sin email.
- Extracción en dos pasos: 1) enlaces `a[href]` que empiecen por `mailto:` (corta en `?`, decodifica); 2) solo si no hay ninguno, regex sobre el HTML completo con la librería `go-emailaddress`.

**Reseñas extra (`-extra-reviews`):** observa las respuestas RPC que el propio navegador anónimo pide para reseñas y, como alternativa, lee las tarjetas del DOM. Devuelve `review_collection` con estado `complete`/`limited`/`partial`. Para nosotros es secundario.

**Rejilla (`grid/grid.go`):** ver sección 4.

## 4. Lógica central (para reescribirla)

### 4.1 Pipeline
1. Leer consultas (una por línea) → cada una es un `GmapJob` (prioridad baja, 3 reintentos).
2. `GmapJob`: abrir Maps, scroll, recoger enlaces de `div[role=feed]`.
3. Deduplicar enlaces con `deduper` (hash FNV-64 del href en un mapa con mutex; `AddIfNotExists`). Solo evita abrir dos veces el mismo href dentro de la ejecución; **no fusiona entre consultas ni entre fuentes**, y la clave es la URL, no el place_id.
4. Cada enlace nuevo → `PlaceJob` (prioridad media, 3 reintentos): extraer JSON de la ficha → `EntryFromJSON`.
5. Si `-email` y la web es válida → `EmailExtractJob` (prioridad alta, 0 reintentos), que completa `Emails` y emite la ficha.
6. Escritor (CSV/JSON/Postgres/S3/LeadsDB/plugin Go).
7. Salida por inactividad: `-exit-on-inactivity 3m` cancela si no hay actividad; el `exiter` cuenta semillas completadas y lugares encontrados/completados y termina cuando semillas ≥ total y lugares completados ≥ encontrados.

### 4.2 Rejilla para pasar el tope de ~120 resultados (reescribible tal cual)
Entrada: caja `minLat,minLon,maxLat,maxLon` y tamaño de celda en km.
- `kmPerDegreeLat = 111.32`.
- Paso de latitud = `celda_km / 111.32`.
- Paso de longitud = `celda_km / (111.32 * cos(latitud_media))` (con protección si cos ≈ 0).
- Nº de celdas por lado = `ceil(extensión / paso)`; luego se divide cada lado en celdas **iguales** (así la caja queda cubierta entera y ninguna celda supera el tamaño pedido).
- Centro de cada celda = esquina + (i + 0,5) × paso. Cada centro se usa como `-geo "lat,lon"` de una búsqueda con la misma consulta y zoom.
- Valores que recomienda la skill: 0,5 km zona urbana densa, 1,0 km ciudad grande, 2,0 km pueblo; depth 5-10; "puede tardar 30 min o más" y nunca prometer exhaustividad.
- `-grid-strict` descarta lugares fuera de la caja (`BoundingBox.Contains`, bordes incluidos); sin él las celdas "derraman" resultados fuera.

### 4.3 Filtrado por radio (modo rápido)
Haversine con R = 6.371.000 m entre el centro de búsqueda y cada lugar; se descartan los que superan el radio y se ordenan por distancia ascendente (`filterAndSortEntriesWithinRadius`).

### 4.4 Limpieza de emails (`cleanEmail`/`isUsableEmail`), muy reutilizable
- minúsculas, `Trim` de `"'<>`, rechazar caracteres de control, longitud 5-254, debe contener `@`, parsear con la librería.
- Rechazar si termina en extensión de recurso (falsos positivos tipo `logo@2x.png`): `.png .jpg .jpeg .gif .svg .webp .avif .jfif .bmp .ico .tif .tiff .heic .heif .css .js .mjs .json .xml .html .htm .pdf .doc .docx .zip .rar .mp4 .webm .mp3 .woff .woff2 .ttf .eot`.
- Rechazar dominios basura (y subdominios): `sentry.io`, `exceptions.doctolib.fr`, `vk-portal.net`, `wixpress.com`.
- Deduplicar manteniendo el orden.

### 4.5 Otras comprobaciones
- `Validate()`: una ficha es válida solo si tiene título y categoría.
- `sanitizePlaceURL`: sustituye `/maps/place/../data=` por `/maps/place/_/data=` para que la normalización RFC 3986 no elimine el marcador `/maps/place/`.
- Reanudación (`-resume`): lee el CSV/JSONL previo, omite lugares ya escritos y guarda las consultas completadas en `<resultados>.resume.json`.
- Proxies: `socks5`, `socks5h`, `http`, `https`; el entrypoint de la skill pasa las credenciales por fichero montado como secreto, nunca en línea de comandos.

### 4.6 Lo que NO existe (importante para el diseño de cazaleads)
Sin scoring, sin señales de "necesita web/reseñas/etc.", sin normalización de teléfono (solo `cleanString`), sin validación de que el negocio siga abierto más allá del campo `status`, sin fusión multi-fuente, sin decisión de canal, sin guiones, sin pipeline. Todo eso lo tenemos que aportar nosotros.

## 5. Prompts literales que usa

No hay prompts a modelos dentro del código Go. La parte "IA" es una **skill de agente** (`skills/google-maps-scraper/SKILL.md`, formato Agent Skills, licencia MIT, `allowed-tools: Bash(node:*) Bash(bash:*) Bash(docker:*) Read Write`). Descripción de la skill (literal, recortado):

> "Find businesses, leads, emails, reviews, ratings, and contact details from Google Maps. Use for requests such as 'find dentists in Berlin', 'scrape Google Maps', 'get local business leads'..."

Reglas ("Guardrails", literales cortas):
- "Use plain language suitable for a nontechnical lead-generation or marketing user."
- "Never ask the user to paste proxy credentials into chat."
- "Do not ask for conversational permission before routine in-scope actions such as version checks, query preparation, validation, Docker execution, monitoring, or result inspection."
- "Start with conservative depth and concurrency."
- "Preserve partial output when a crawl fails or is interrupted."

Flujo en 6 fases: 0) actualizar la skill (`ensure-latest.sh`); 1) entender la petición (tipo de negocio, lugar, cobertura: muestra rápida / normal / zona completa) y "ask only for missing essentials"; 2) ofrecer proxy; 3) credenciales por prompt enmascarado en terminal; 4) **validar con una consulta de prueba a depth 1 antes de lanzar la buena** (éxito = el contenedor sale bien y hay ≥1 resultado); 5) lanzar y sondear sin volcar logs; 6) previsualizar máximo 20 filas y ofrecer guardar/filtrar/convertir.

`references/query-planning.md`: "Prefer `dentists in Berlin, Germany` over `dentists`." Para ciudades grandes, crear consultas por barrio (Mitte, Kreuzberg...). "Do not describe a scrape as exhaustive."

`references/results.md`: "Do not imply that absent contact information means the business has none; it means the crawl did not capture it."

`references/recovery.md`, orden ante cero resultados: 1) revisar redacción tipo+lugar, 2) usar el idioma local, 3) zona más amplia o barrios cercanos, 4) bajar concurrencia/cambiar proxy si se sospecha bloqueo, 5) subir depth solo cuando la consulta es sensata.

**Dato a vigilar (trampa comercial):** la skill incluye un selector de "patrocinadores de proxies" (`scripts/select-proxy-sponsors.mjs`): Webshare tiene 50 % de probabilidad y el resto reparte el otro 50 %, y la skill muestra un enlace de referido (lo declara como patrocinio). Es publicidad dentro de la skill. No copiar.

## 6. Modelo de datos

**`Entry`** (`gmaps/entry.go`), campos JSON: `input_id, link, cid, title, categories[], category, address, open_hours{día:[horas]}, popular_times{día:{hora:afluencia}}, web_site, phone, plus_code, review_count, review_rating, reviews_per_rating{1..5}, latitude, longtitude (errata; también emite longitude), status, description, reviews_link, thumbnail, timezone, price_range, data_id, street_view_url, place_id, images[{title,image}], reservations[{link,source}], order_online[], menu{link,source}, owner{id,name,link}, complete_address{borough,street,city,postal_code,state,country}, credit_cards_accepted[], about[{id,name,options[{name,enabled,values}]}], user_reviews[], user_reviews_extended[], emails[], review_collection{status,method,collected,expected,reason}`.

**Review:** `review_id, source, name, rating, rating_scale, rating_float, author_url, description/text_original/text_translated, language, posted_at_unix_micros, updated_at_unix_micros, published_at, images, reply_text(+idioma, fechas)` (respuesta del propietario incluida: útil como señal de "negocio que contesta").

**CSV:** una fila por negocio; JSON es JSON Lines. Los campos anidados van serializados en la celda. El CSV añade `review_collection` al final solo con `-extra-reviews`.

**Estados de trabajo (modo web, `web/job.go`):** `pending → working → ok | failed`. `JobData`: `keywords[], lang (2 letras), zoom, lat, lon, fast_mode, radius, depth, email, extra_reviews, max_time, proxies[]`. Validaciones: keywords y depth obligatorios, lang de 2 caracteres, max_time obligatorio, fast_mode exige coordenadas.

**Persistencia SaaS:** tablas por migraciones sql-migrate (`scrape_results`, colas River, admin, 2FA TOTP, rate limits). Nada de esto nos sirve para una skill local.

**Mapeo a LeadsDB** (`leadsdb/leadsdb.go`): `Name=title, Source="google_maps", SourceID=data_id, Phone, Website, Category, Email=primer email, Tags=categories, Rating, ReviewCount, lat/lon, dirección desglosada`; el resto (link, plus_code, status, price_range, timezone, owner, menu, emails adicionales) como atributos de texto. Buen ejemplo de esquema de lead normalizado.

## 7. Qué necesita de pago y alternativa gratis

| Pieza | ¿Pago? | Notas / alternativa para cazaleads |
|---|---|---|
| El scraper en sí | No (MIT) | Pero requiere Go o **Docker + Node.js** y Chromium: no encaja con "cero dependencias". |
| Proxies para volumen | Sí (Webshare, Evomi, NodeMaven, RapidProxy...) | Sin proxy funciona a poco volumen; a más, Google bloquea. Alternativa gratis: pocos resultados por zona, pausas, no repetir. |
| Alternativas de pago patrocinadoras (SerpApi, SearchApi, Scrap.io, HasData, TalorData, G Maps Extractor) | Sí | Hay `serpapi.md`, `scrap_io.md`, `talordata.md` en el repo; sin comprobar su precio. |
| LeadsDB (`LEADSDB_API_KEY`) | Sí (SaaS del autor) | No usar; exportar a nuestro CSV/pipeline. |
| Servicio de despliegue/consultoría | Sí | Irrelevante. |
| Alternativa gratis para obtener negocios | — | Sin tocar Google: **OpenStreetMap Overpass** (`https://overpass-api.de/api/interpreter`, POST con consulta Overpass QL: `[out:json];area["name"="..."]->.a;nwr["shop"](area.a);out center tags;`) devuelve nombre, dirección, teléfono, web, horario, coordenadas; **Nominatim** para geocodificar; búsqueda web + fetch de directorios y webs propias. Cobertura de teléfono/web en OSM en España: sin comprobar. No se han hecho peticiones de prueba a estas APIs en esta investigación. |

## 8. Las 5-8 ideas que merece la pena llevarnos

1. **Rejilla geográfica para saltar el tope de resultados.** Divide la zona en celdas y lanza una búsqueda por centro (fórmula exacta en 4.2). En nuestro caso sirve igual con Overpass (una consulta por celda con `bbox`) o con búsquedas web por barrio. Python estándar basta (`math`).
2. **Validar antes de gastar:** una consulta piloto pequeña, comprobar que da ≥1 resultado y luego lanzar el lote. Encaja con "no envía nada sola" y con ahorrar tiempo al usuario.
3. **Consultas por barrio con el idioma local** ("dentistas en Chamberí") en lugar de una consulta genérica; y reglas de recuperación en orden fijo ante cero resultados (4.5 y sección 5).
4. **Pipeline por trabajos con prioridad** (búsqueda → ficha → enriquecimiento de email), con salida por inactividad. Lo que importa es separar captura de enriquecimiento para poder parar y reanudar.
5. **Extracción de email en dos pasos + filtro de basura** (`mailto:` primero, regex de respaldo, rechazo de extensiones de recurso y dominios de telemetría). Lista literal en 4.4: se reescribe en 20 líneas de Python. Mejorar: probar también `/contacto`, `/aviso-legal`, `/contact`, cosa que este repo NO hace.
6. **Reanudación con fichero lateral** (`.resume.json` con consultas completadas + clave de deduplicación de lo ya escrito). Imprescindible para búsquedas largas.
7. **Honestidad sobre ausencia de dato:** "si falta el contacto, es que no se capturó, no que no exista"; nunca prometer exhaustividad. Va directo a la redacción de cazaleads.
8. **Esquema de lead normalizado** (sección 6, mapeo LeadsDB): fuente + id de fuente + campos fijos + atributos libres. Nos da la base para fusionar fuentes (usar `place_id`/`cid`/teléfono normalizado como claves de fusión; este repo solo deduplica por URL).

## 9. Trampas y lo que NO copiar

- **No copiar los índices del array de Google** (`[11]`, `[178][0][0]`...): se rompen cada pocos meses (hay parches fechados 2025-11 y 2026-07 en el código). Si usamos Maps, que sea como extra opcional y sin prometer estabilidad.
- **No depender de Docker/Chromium/Go:** choca con "cero dependencias". Las fuentes por defecto deben ser Overpass, búsqueda web y fetch.
- **Riesgo legal/ToS:** raspar Google Maps incumple sus condiciones; el propio README lo admite. Para España hay además RGPD/LSSI sobre prospección: cazaleads debe tratar los datos de empresa (no personas físicas) y respetar la opción de baja. Esto es observación mía, no verificada contra el texto legal.
- **Errata `instragram`** en el filtro de webs: Instagram no se filtra. Si copiamos el filtro, hacerlo bien (y añadir `linktr.ee`, `wa.me`, etc.).
- **Deduplicación débil** (solo por href, solo en memoria, no entre consultas ni fuentes). Nosotros necesitamos fusión real.
- **Una sola petición para el email, sin rastrear subpáginas, sin reintentos.** Quedarse corto da falsos "sin email".
- **Sin scoring ni canal:** no esperar inspiración aquí; es nuestro valor diferencial.
- **Publicidad/referidos de proxies en la skill:** no replicar.
- **Modo rápido** (`pb` con 600x800): beta, bloqueos probables y límite de 21; no merece la pena.
- **Ruido SaaS** (River, 2FA, Hetzner/DigitalOcean provisioning, S3, Lambda, PostHog telemetría): descartar entero. Nota: el `go.mod` incluye `posthog-go`; telemetría en la versión SaaS, sin comprobar si el CLI envía algo.
- Fichas de usuarios reales: los campos `user_reviews` y `owner` contienen datos personales; no almacenarlos por defecto.

## Sin comprobar
- Rendimiento anunciado (~120 lugares/min) y tasa real de bloqueo sin proxy.
- Licencias de las dependencias.
- Qué envía exactamente la telemetría (si existe) en el CLI.
- Si Overpass cubre bien teléfono/web de pequeño comercio español.
- Historial de commits (clon superficial).
