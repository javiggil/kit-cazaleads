---
titulo: Fuentes de directorios de empresas (España primero)
fecha: 2026-11-22
---

# Directorios de empresas generales y de sector

Pruebas hechas el 2026-11-22 desde una IP residencial de España con `curl` y User-Agent de Safari de escritorio (`Accept-Language: es-ES`), una petición por fuente a `/robots.txt` y una a una búsqueda real («fontaneros» en Madrid, o el equivalente del sector), con 1,5 s de pausa. No se ha ejecutado código ajeno ni se ha rellenado ningún formulario. Los teléfonos y nombres de los ejemplos van recortados o anonimizados.

Convención de estados: `funciona-sin-clave` (un GET devuelve datos útiles) · `necesita-navegador` (JS o desafío que un GET no pasa) · `necesita-clave` (API de pago) · `bloqueada` (403/desafío incluso con cabeceras normales) · `sin comprobar`.

## Tabla resumen

| Fuente | País | Qué da (en un GET) | Coste | Estado de la prueba | Condiciones de uso / robots |
|---|---|---|---|---|---|
| Páginas Amarillas | ES | nada (solo desafío) | gratis | bloqueada (Incapsula; 200 con 958 bytes de JS) | robots.txt también devuelve el desafío; ToS sin comprobar |
| QDQ | ES | nombre, dirección, coordenadas, teléfono, valoración (payload Nuxt) | gratis | funciona-sin-clave (parcial) | robots: `Disallow: /search?query=*` (justo la URL que funciona) |
| Cylex | ES | nada | gratis | bloqueada (Cloudflare 403) | robots.txt también 403; ToS sin comprobar |
| Infobel | ES/mundo | nada | gratis (datos de pago) | bloqueada (Cloudflare «Just a moment») | robots prohíbe bots de IA; ToS sin comprobar |
| Yelp | ES | nada | gratis / API Fusion de pago | bloqueada (403) | robots remite a contactar con Yelp; ToS sin comprobar |
| Europages | UE | listado de empresas (HTML + JSON-LD de página, no por empresa) | gratis | funciona-sin-clave (parcial) | robots: `Disallow: /` para `*` salvo buscadores y bots de IA listados |
| Kompass | UE | nada | gratis (listas de pago) | bloqueada (403) | robots: `Disallow: /c/`, `/search*`, `/*?` |
| Hotfrog | ES | nombre, dirección parcial, teléfono, enlace de ficha | gratis | funciona-sin-clave | robots: solo `Disallow: /search/ankh/`; ToS sin comprobar |
| Doctoralia | ES | médicos/clínicas, dirección, servicios, precios; sin teléfono | gratis | funciona-sin-clave (parcial) | robots permisivo salvo `/ajax.php` y ranking; ToS sin comprobar |
| TripAdvisor | ES | nada | gratis / API de pago | bloqueada (403) | robots largo, 22 KB; ToS sin comprobar |
| TheFork | ES | nada | gratis | bloqueada (403) | robots: `Disallow: /search`, `/list*` |
| Booking | ES | nada | gratis / Affiliate API | necesita-navegador (202 + desafío AWS WAF) | robots 40 KB; ToS sin comprobar |
| Habitissimo | ES | nombre, URL de ficha, valoración, nº opiniones, años, **teléfono** (en HTML), JSON-LD LocalBusiness | gratis | funciona-sin-clave | robots no veta `/empresas/`; sí `/search?q=`, `*filter=*`, `*order=*` |
| Houzz | ES | nada | gratis | bloqueada (desafío «Client Challenge», 3 KB) | robots veta `/pro2/*`, `/proMatch/*`; ToS sin comprobar |
| Idealista (agencias) | ES | nada | gratis / API de pago | bloqueada (403) | robots 16 KB; ToS sin comprobar |
| Treatwell | ES | nombre, dirección, valoración (JSON-LD ItemList, 20 por página); sin teléfono en listado | gratis | funciona-sin-clave | `Crawl-delay: 5`; veta `/m/`, `codigo-postal-*` |
| Clutch | global | nada | gratis | bloqueada (Cloudflare «Just a moment») | robots.txt también 403 |
| Sortlist | global/ES | nada | gratis | bloqueada (Cloudflare 403 en /agencias/…; 404 en rutas inventadas) | robots 301 sin seguir; ToS sin comprobar |
| Franquicias (franquicias.es, tormo.com) | ES | franquicias.es: portada con JSON-LD WebSite; fichas sin comprobar | gratis | funciona-sin-clave solo portada; tormo.com 302 a dominio de aparcamiento (`ww38.tormo.com`) | franquicias.es robots: solo `/backend/` vetado |

Resultado: de 20 fuentes, **4 dan datos de contacto con un GET** (Hotfrog, Habitissimo, QDQ en parte, Doctoralia en parte sin teléfono), **1 da listado sin contacto** (Treatwell, Europages), y **12 están bloqueadas** o piden navegador.

## Detalle por fuente

### Páginas Amarillas (paginasamarillas.es)
- **URL de búsqueda**: `https://www.paginasamarillas.es/search/{que}/all-ma/{provincia}/all-is/{provincia}/all-ba/all-pu/all-nc/{pagina}?what={que}&where={donde}`
- **Consulta probada**: `/search/fontaneros/all-ma/madrid/all-is/madrid/all-ba/all-pu/all-nc/1?what=fontaneros&where=madrid`
- **Respuesta**: HTTP 200 pero 958 bytes. Solo un `<script src="/_Incapsula_Resource?SWJIYLWA=...">` y `<META NAME="ROBOTS" CONTENT="NOINDEX, NOFOLLOW">`. Es el desafío de Imperva Incapsula; sin ejecutar JS no hay datos. Lo mismo en `/` y en `/robots.txt`.
- **Anti-bot**: Imperva Incapsula.
- **Campos que daría en navegador** (sin comprobar hoy): teléfono, web, dirección, categoría.
- **JSON-LD**: sin comprobar.
- **Veredicto**: receta con navegador (lenta y frágil) o descartar.

### QDQ (qdq.com)
- **URL de búsqueda**: `https://www.qdq.com/search?query={que}&where={donde}`. La ruta tipo directorio `/fontaneros/madrid/` da 404.
- **Consulta que funcionó**: `https://www.qdq.com/search?query=fontaneros&where=madrid` → 200, 372 KB.
- **Respuesta**: página Nuxt con el payload serializado dentro del HTML (formato `devalue`, array plano con índices). Recorte real: `{"id":7,"name":8,"address":9,"category":19,"paid":562,...,"coordinates":564,"url":833,"ratings":834,"service_area":835,"opening_hours":874}` y, resuelto, `"Chacón Fontaneros"` con `postal_code`, `street`, `province`, `municipality`, coordenadas y horarios. 12 negocios por página en el HTML inicial. El teléfono no salió en claro en el payload que miré (clave `telephone` aparece una vez, sin resolver); sin comprobar si va tras un clic.
- **Ojo**: el sitio expone un `urlTemplate` de búsqueda en su JSON-LD `WebSite` (`/search?query={search_term_string}`) pero su robots.txt dice `Disallow: /search?query=*`. Es decir, el propio sitio invita a buscar y prohíbe a los bots esa ruta.
- **Veredicto**: no entra como conector por esa contradicción; sí como receta con navegador para sector concreto si el autor acepta el riesgo.

### Cylex (cylex.es)
- **URL tipo**: `https://www.cylex.es/{ciudad}/{categoria}.html`.
- **Consulta probada**: `/madrid/fontaneros.html` → 403, 5,6 KB, página «Attention Required! | Cloudflare». Robots.txt también 403.
- **Veredicto**: bloqueada. Descartar.

### Infobel (infobel.com)
- **URL probada**: `https://www.infobel.com/es/spain/business/search?q=fontaneros&where=madrid` → 403, «Just a moment...» de Cloudflare.
- **Robots**: veta de forma explícita a ExaBot, CCBot, ChatGPT-User, GPTBot, anthropic-ai, ClaudeBot, Omgili, FacebookBot (`Disallow: /`).
- **Veredicto**: descartar. Su negocio es vender los datos.

### Yelp (yelp.es)
- **URL probada**: `https://www.yelp.es/search?find_desc=fontaneros&find_loc=Madrid` → 403, 820 bytes. `yelp.com` raíz también 403.
- **Robots**: comentario que remite a contactar con Yelp para rastrear y reglas explícitas para crawlers de IA.
- **Alternativa oficial**: Yelp Fusion/Places API con clave, sin comprobar disponibilidad y cobertura en España. Yelp en España tiene poca densidad de negocios.
- **Veredicto**: descartar.

### Europages (europages.es)
- **URL que funcionó**: `https://www.europages.es/empresas/fontaneria.html` → 200, 967 KB, título «Fontanería — Fabricantes y Distribuidores». La ruta `/empresas/Espana/fontaneria.html` da 404 (no inventar el patrón de país). `/es/search?q=fontaneria` → 200 pero 183 KB sin listado (render en JS).
- **JSON-LD**: un `@graph` con `WebSite`, `BreadcrumbList` y `WebPage/CollectionPage/SearchResultsPage`. No hay teléfono ni email en el HTML (solo un DSN de Sentry, que no es dato de negocio).
- **Robots**: `User-agent: *` con `Disallow: /`, y un bloque aparte que permite Googlebot, bingbot, ChatGPT-User, GPTBot, etc. Un script propio es `*`, es decir, prohibido.
- **Es B2B de fabricantes y distribuidores**, poco útil para negocio local.
- **Veredicto**: descartar para cazaleads local.

### Kompass (es.kompass.com / kompass.com)
- **URL probada**: `https://es.kompass.com/a/fontaneria/` → 403, 771 bytes. Raíz también 403.
- **Robots** (200 vía `www.kompass.com`): veta `/c/`, `/o/`, `/search*`, `/searchCompanies`, `/*?`.
- **Veredicto**: descartar.

### Hotfrog (hotfrog.es)
- **URL de búsqueda**: `https://www.hotfrog.es/search/{ciudad}/{categoria}` (minúsculas, sin acentos).
- **Consulta que funcionó**: `https://www.hotfrog.es/search/madrid/fontaneros` → 200, 70 KB, título «Los 10 mejores fontaneros en madrid - Hotfrog ES».
- **Respuesta**, recorte (HTML, un bloque `div.surface.entity` por empresa, 10 por página):
  ```html
  <h3 class="entity-title"><a href="/company/ALu7V3…Q/alvaro-e-hijos-fontaneros/madrid">ÁLVARO E HIJOS FONTANEROS</a></h3>
  <p class="entity-address has-icon--map"><span>, 28001 Madrid, MADRID</span></p>
  <a href="tel:+346193xxxxx">
  ```
  Hoy: 10 enlaces `/company/...` y 9 `tel:` en una página. La calle suele venir vacía y la web de la empresa no aparece en el listado (hay que abrir la ficha `/company/{id}/{slug}/{ciudad}`, sin comprobar si trae web o email).
- **JSON-LD**: 0 en el listado.
- **Anti-bot**: ninguno visto con un GET.
- **Robots**: `User-agent: *` / `Disallow: /search/ankh/`. La ruta `/search/{ciudad}/{cat}` no está vetada. Sitemap en `hfassets.localboard.io`.
- **Calidad**: muchas fichas son de pymes que se dieron de alta ellas mismas, pero también agregadores («presupuestos online»). Hay que filtrar.
- **Veredicto**: conector en código (el más limpio de la tanda).

### Doctoralia (doctoralia.es)
- **URL de búsqueda**: `https://www.doctoralia.es/{especialidad}/{ciudad}` (también `/buscar?q=dentista&loc=Madrid`, que devolvió 200 con 979 KB pero es la portada del buscador, sin listado por empresa; sin comprobar que filtre).
- **Consulta que funcionó**: `https://www.doctoralia.es/dentista/madrid` → 200, 1 MB, título «Los 20 Dentistas de Madrid más recomendados».
- **Respuesta**: tarjetas con microdatos `itemscope itemtype="http://schema.org/Physician"`: `name`, `address`, `streetAddress`, `addressLocality`, `addressRegion`, `availableService`, enlace de perfil `https://www.doctoralia.es/perfil/{slug}-{n}`. 20 por página. Los `tel:` son 0: el teléfono se revela con clic (sin comprobar la llamada que lo carga; `/ajax.php` está vetada en robots).
- **JSON-LD**: 2 en la página (`BreadcrumbList`, `Organization` de Doctoralia). Los datos de médico van en microdatos, no en JSON-LD.
- **Robots**: `Allow: /`; veta `/ajax.php`, `/stats.php`, `*ranking-de-medicos*`; bloquea a `spbot` y `MLBot`. Tiene sitemap.
- **Datos personales**: son profesionales sanitarios con nombre propio. Con la LOPD/RGPD hay que tratarlos como datos de autónomo; no mezclar con datos de salud.
- **Veredicto**: conector de listado (nombre, dirección, especialidad) y la ficha de clínica/centro, no de médico individual. El teléfono solo con navegador o con otra fuente (web propia).

### TripAdvisor (tripadvisor.es)
- **URL probada**: `https://www.tripadvisor.es/Restaurants-g187514-Madrid.html` → 403, 777 bytes. Patrón: `Restaurants-g{geoId}-{Ciudad}.html`.
- **Alternativa oficial**: Content API con clave (necesita-clave, sin comprobar cuota gratuita actual).
- **Veredicto**: descartar el scraping; la API como extra opcional, sin comprobar.

### TheFork (thefork.es)
- **URL probada**: `https://www.thefork.es/restaurantes/madrid-c328022` → 403.
- **Robots**: veta `/search`, `/list*`, `/reservation/`, `/me/`, parámetros `select` y `_locale`.
- **Veredicto**: descartar.

### Booking (booking.com)
- **URL probada**: `https://www.booking.com/searchresults.es.html?ss=Madrid` → 202 con 8,8 KB (desafío de AWS WAF que exige JS). Robots (200, 40 KB).
- **Alternativa**: Demand/Affiliate API con aprobación (necesita-clave, sin comprobar).
- **Veredicto**: descartar.

### Habitissimo (habitissimo.es)
- **URL de búsqueda**: `https://www.habitissimo.es/empresas/{oficio}/{provincia}`. Paginación: sin comprobar (los parámetros `?filter=` y `?order=` están vetados en robots).
- **Consulta que funcionó**: `https://www.habitissimo.es/empresas/fontaneros/madrid` → 200, 623 KB, título «Fontaneros Madrid: Las 10 mejores empresas de fontanería».
- **Respuesta**, recorte real (JSON-LD, uno por empresa, todos en un `<script type="application/ld+json">` cada uno):
  ```json
  {"@type":["LocalBusiness","HomeAndConstructionBusiness"],
   "url":"https://www.habitissimo.es/pro/plomex-assistance-s-l","name":"Plomex Assistance, S.l.",
   "description":"Empresa especializada en Fontaneros en Madrid con 14 años de experiencia. Con 138 opiniones…",
   "areaServed":[{"@type":"State","name":"Madrid"}],
   "aggregateRating":{"ratingValue":4.5,"reviewCount":138}}
  ```
  Además hay un `Service` con `AggregateOffer` (`lowPrice 72`, `highPrice 400` EUR, precio medio del oficio en la ciudad). El **teléfono no va en el JSON-LD** sino en el HTML del botón: `<span data-href="tel:919012141" ...>`. En la página aparecen varios `tel:` (10 empresas por página). Web y email: no salen en el listado.
- **Anti-bot**: ninguno visto.
- **Robots**: no veta `/empresas/`. Veta `/search?q=`, `/session_js`, `/captcha`, `/p/api`, `*?*filter=*`, `*?*order=*`.
- **Veredicto**: conector en código (oficios del hogar: fontaneros, electricistas, reformas).

### Houzz (houzz.es)
- **URL probada**: `https://www.houzz.es/professionals/fontaneros/c/Madrid--Spain` → 200 pero 3 KB, título «Client Challenge». Es un desafío JS. `/professionals` raíz devolvió 200 (sin mirar contenido).
- **Robots**: veta `/pro2/*`, `/proMatch/*`, `*/badges/*`.
- **Veredicto**: descartar (poco volumen de pyme local en España).

### Idealista, listado de agencias (idealista.com)
- **URL probada**: `https://www.idealista.com/agencias-inmobiliarias/madrid-madrid/` → 403, 773 bytes (DataDome o similar; sin comprobar el proveedor).
- **Alternativa**: API oficial con clave bajo solicitud (necesita-clave, sin comprobar).
- **Veredicto**: descartar el scraping; inmobiliarias se sacan mejor de Google Maps y de sus webs.

### Treatwell (treatwell.es)
- **URL de búsqueda**: `https://www.treatwell.es/establecimientos/en-{ciudad}-es/` (la ruta `/salones/peluquerias/en-madrid-es/` da 404 y `/establecimientos/tratamiento-peluqueria/en-madrid-es/` también). Los patrones del sitemap están en `https://www.treatwell.es/site-map-index.xml` (200).
- **Consulta que funcionó**: `https://www.treatwell.es/establecimientos/en-madrid-es/` → 200, 1,3 MB, título «Top 20 Peluquería y Belleza en Madrid».
- **Respuesta**, JSON-LD `ItemList` con 20 elementos, recorte:
  ```json
  {"@type":"HealthAndBeautyBusiness","@id":"https://www.treatwell.es/establecimiento/velvet-aesthetic-clinic/",
   "aggregateRating":{"ratingValue":4.9,"reviewCount":1443},
   "address":{"@type":"PostalAddress","streetAddress":"C. del Conde de Peñalver, 51, Salamanca, 28006 Madrid, España","postalCode":"28006","addressCountry":"ES"},
   "name":"Velvet Aesthetic Clinic"}
  ```
  Sin teléfono ni web en el listado (la clave `telephone` aparece en la página pero no en los elementos del listado; sin comprobar la ficha individual).
- **Robots**: `Crawl-delay: 5`; veta `/m/`, `/lookbook/`, `*codigo-postal-*`, `*geocode-*`. Permite explícitamente a bots de IA.
- **Veredicto**: conector secundario (belleza y bienestar), obligando la pausa de 5 s. Para el teléfono hay que ir a la web propia.

### Clutch (clutch.co)
- **URL probada**: `https://clutch.co/es/agencies/digital-marketing` → 403, «Just a moment...» (Cloudflare). Robots también 403.
- **Veredicto**: descartar. Además es B2B de agencias, no de pymes locales.

### Sortlist (sortlist.es)
- **URLs probadas**: `/agencias/marketing-digital/madrid` → 403 Cloudflare; `/s/agencias-marketing-digital/madrid` y `/s/marketing-digital/spain` → 404 (patrón mal inventado). Robots: 301 a otra URL, no seguido.
- **Veredicto**: descartar.

### Directorios de franquicias
- **franquicias.es**: portada 200, 498 KB, JSON-LD `WebSite` solo. `/franquicias/` da 404. Robots: solo `/backend/` vetado. Listados por sector y datos de contacto: sin comprobar.
- **tormo.com**: redirige con 302 a `ww38.tormo.com` (dominio de aparcamiento). Robots (`tormo.com`) solo veta scripts internos, pero la web que hoy responde no es el directorio. Sin comprobar a qué dominio se ha mudado.
- **Para qué sirven**: no son leads de negocio local, son **marcas franquiciadoras**. Para cazaleads solo interesan si el cliente vende a franquicias. **Veredicto**: receta opcional, fuera del núcleo.

## Recomendación

**Conector en código** (Python estándar `urllib`, pausa ≥ 2 s, User-Agent honesto o neutro, cache en disco):
1. **Hotfrog** — `https://www.hotfrog.es/search/{ciudad}/{categoria}`; teléfono en `href="tel:"`; dirección parcial.
2. **Habitissimo** — `https://www.habitissimo.es/empresas/{oficio}/{provincia}`; JSON-LD `LocalBusiness` + `tel:` en el HTML; solo oficios del hogar.
3. **Treatwell** (secundario) — JSON-LD `ItemList`; sin teléfono, exige `Crawl-delay: 5`.
4. **Doctoralia** (secundario, solo salud) — microdatos `Physician`, sin teléfono; tratar con cuidado por ser datos de profesionales.

**Receta con navegador** (el agente la ejecuta con el navegador del usuario, a ritmo humano, sin automatizar contra robots):
- Páginas Amarillas (el mejor volumen de teléfonos en España, pero con Incapsula).
- QDQ (solo si se asume la contradicción de su robots).
- Franquicias.es, si el cliente vende a franquicias.

**Descartar**: Cylex, Infobel, Yelp, Europages, Kompass, TripAdvisor, TheFork, Booking, Houzz, Idealista, Clutch, Sortlist. Seis por 403 o desafío, tres por robots hostil y tres por ser de otro nicho (B2B europeo o agencias).

## Trampas

- **El código HTTP miente.** Páginas Amarillas devuelve 200 con 958 bytes de desafío, Booking devuelve 202, Houzz devuelve 200 con 3 KB. Un conector debe validar el tamaño y el título («Just a moment», «Attention Required», «Client Challenge», «Incapsula»), no solo el código.
- **El robots.txt también está tras el muro** en Páginas Amarillas, Cylex y Clutch: no se puede leer ni para cumplirlo. Regla propuesta: si no se puede leer el robots, no se extrae.
- **Rutas inventadas dan 404 con HTML enorme** (Europages 186 KB, Sortlist 202 KB, Treatwell 70 KB). Nunca fiarse del tamaño.
- **Las URLs «bonitas» cambian**: Treatwell `/establecimientos/en-{ciudad}-es/` sí, `/salones/...` no; Europages sin `/Espana/`.
- **Los teléfonos no siempre están donde los pide la regex.** Regex genérica de teléfono da falsos positivos (números de hashes y de imágenes en cada página). Usar `href="tel:"` o `telephone` de JSON-LD, y validar con 9 dígitos y prefijo 6/7/8/9.
- **Muchos listados ocultan el teléfono tras un clic** (Doctoralia, QDQ): requiere navegador o llamada a un endpoint que el robots veta.
- **Agregadores disfrazados de empresa** (Hotfrog: «presupuestos online»): filtrar por nombre y dominio.
- **Datos duplicados entre directorios** (la misma empresa en Hotfrog, Habitissimo y QDQ): fusionar por teléfono normalizado a 9 dígitos y por dominio.
- **Términos de uso**: no he leído ni resumido los ToS de ninguna fuente (marcados «sin comprobar»). Antes de dar un conector por bueno hay que leerlos; lo único comprobado hoy son los robots.txt. Tratar los datos como contactos de empresa para prospección B2B, con base legítima y opción de baja; autónomos y médicos son personas físicas.
- **IPs y ritmo**: una IP residencial con 20 peticiones pasó donde un servidor suele ser bloqueado. No hay garantía de que un uso masivo siga pasando.

## Cómo se hizo (reproducible)

1. `curl -s -m 15 -A "Mozilla/5.0 … Safari/605.1.15" https://{host}/robots.txt` para cada dominio y lectura del contenido.
2. `curl -sL -m 20 -A "<mismo UA>" -H "Accept-Language: es-ES,es;q=0.9" -o {fuente}.html -w "%{http_code} %{size_download} %{url_effective}" "<URL de búsqueda>"` con `sleep 1.5` entre peticiones.
3. Para cada HTML: título, número de bloques `application/ld+json`, y análisis con `python3 -I` (JSON-LD, `href="tel:"`, microdatos).
4. Se anota estado por tamaño y título, no solo por código HTTP.
