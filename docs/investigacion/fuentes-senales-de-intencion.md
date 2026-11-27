---
titulo: Fuentes de señales de intención («por qué ahora») para cazaleads
fecha: 2026-11-22
---

# Señales de «por qué ahora» detectables gratis

> Objetivo: que cazaleads no solo diga «este negocio existe», sino «este negocio tiene un motivo para escucharte esta semana». Cada señal habilita una frase de apertura concreta. Todas las pruebas se hicieron el 2026-11-22 con GET educados desde el Mac (pausa de 0,4 a 1 s, sin cuentas, sin claves). Lo que no se pudo probar está marcado como «sin comprobar». Los ejemplos de respuesta están anonimizados o recortados; no hay datos personales.

## 1. Tabla resumen

Estados: **FSC** = funciona sin clave · **NAV** = necesita navegador (JS o antibot) · **CLAVE** = necesita clave (gratis salvo que se diga) · **BLOQ** = bloqueada o sin acceso programático · **SC** = sin comprobar.

| Fuente | País | Qué da | Coste | Estado de la prueba (22-nov-2026) | Condiciones de uso |
|---|---|---|---|---|---|
| BORME, API de datos abiertos del BOE (`/datosabiertos/api/borme/sumario/{AAAAMMDD}` + XML por provincia) | ES | Sociedades constituidas, ceses/nombramientos, ampliaciones, disoluciones; objeto social, CNAE, domicilio, capital, socio único/administrador | 0 | **FSC** (200, JSON y XML) | Datos reutilizables del BOE (aviso legal). Contiene nombres de personas físicas (administradores): tratar con RGPD, no volcar a la ficha |
| BDNS / InfoSubvenciones (`/bdnstrans/api/convocatorias/busqueda`, `/concesiones/busqueda`) | ES | Convocatorias y concesiones de subvenciones con beneficiario, importe, fecha | 0 | **FSC** con la ruta nueva `bdnstrans`; la antigua `bdnsapi` devuelve «Autorización requerida» | Aviso legal propio: reutilización con restricciones, datos dinámicos |
| LinkedIn Jobs, endpoint «guest» (`/jobs-guest/jobs/api/seeMoreJobPostings/search`) | Global | Ofertas por palabra clave + ciudad + antigüedad: puesto, empresa, fecha, enlace | 0 | **FSC** hoy, devuelve HTML con 50 tarjetas | Los Términos de LinkedIn prohíben scraping; es un endpoint no documentado, puede cerrarse o poner 429/CAPTCHA en cualquier momento |
| InfoJobs (web) | ES | Ofertas | 0 web; API oficial con client id/secret | **BLOQ** (405 a petición plana) | API oficial en developer.infojobs.net (registro): **SC** |
| Indeed (web) | Global | Ofertas | 0 | **BLOQ** (403) | Antibot; no insistir |
| Google Noticias RSS (`news.google.com/rss/search`) | Global | Noticias locales por consulta: aperturas, rondas, adjudicaciones, cambios de dueño | 0 | **FSC** (5 items con fecha para «nueva apertura» + ciudad, ventana `when:7d`) | El propio feed dice «solo uso personal no comercial»; zona gris para un producto. Mejor usarlo como receta del usuario, no como servicio alojado |
| OpenStreetMap vía Overpass (`overpass-api.de`) | Global | Negocios con etiquetas `shop`/`amenity`, teléfono, web, horario; filtro `newer:` por fecha de edición | 0 | **FSC con trampas**: 406 sin User-Agent propio, 502 si el servidor está saturado, 200 al reintentar | ODbL (atribución). Endpoint «para uso humano»: pausas y reintento con espera exponencial |
| Nominatim (OSM) | Global | Geocodificar y buscar sitios | 0 | **FSC** (1 petición/s máx., User-Agent propio obligatorio) | Política de uso de Nominatim: sin lotes masivos |
| crt.sh (Certificate Transparency) | Global | Certificados TLS emitidos por dominio: fecha del primer certificado = web nueva | 0 | **FSC** para dominio concreto (`%25.dominio.com`, devuelve JSON); consulta `%25.peluqueria-ejemplo.es` devuelve `[]` (sin certificados) | Servicio de voluntarios, lento y a veces 502; no sirve para listar «todos los .es nuevos» |
| RDAP / WHOIS de dominios | Global / ES | Fecha de registro de dominio | 0 | **FSC para .com** (`rdap.org/domain/...` redirige a Verisign); **para .es no hay RDAP público** (rdap.org responde 404 «No RDAP service») y `rdap.nic.es` no respondió | Para .es la edad del dominio se infiere por crt.sh y Wayback |
| Wayback Machine (disponibilidad y CDX) | Global | Primera captura = edad aproximada de la web | 0 | **FSC** (`archive.org/wayback/available`, `web.archive.org/cdx/search/cdx?...limit=1&fl=timestamp`) | Uso razonable; sin límite documentado |
| PageSpeed Insights API v5 | Global | Rendimiento móvil, LCP, accesibilidad, SEO, HTTPS, viewport | 0 con clave de Google Cloud | **CLAVE**: sin clave hoy devuelve 429 «Quota exceeded … Queries per day» (cuota compartida agotada) | ~25.000 consultas/día por proyecto con clave (cifra de fuentes de terceros, **sin comprobar en documentación oficial**) |
| Detección de tecnología propia (cabeceras + HTML) | Global | CMS, pixel de Meta, GTM/GA, HTTPS, viewport, WhatsApp, motor de reservas, año de copyright | 0 | **FSC** (script Python estándar probado en 2 webs) | Una petición normal por web; respetar robots.txt si se rastrea más de la home |
| DNS (MX, SPF, TXT) con `dig` o DoH | Global | Proveedor de correo (Microsoft 365, Google, hosting básico), correo con dominio propio o no | 0 | **FSC** (`dig +short MX`) | Sin restricción |
| Meta Ad Library, web | Global | Anuncios activos por anunciante o palabra clave, fecha de inicio | 0 | **NAV** (la ruta `/ads/library/api/` da 403 a petición plana; la UI es JavaScript) | Términos de Meta; consulta manual |
| Meta Ad Library API (`graph.facebook.com/vXX/ads_archive`) | UE | Anuncios comerciales que llegaron a la UE (sin gasto ni impresiones en comerciales) | 0 | **CLAVE** (token de desarrollador con verificación de identidad). **SC**: no tengo token | Los anuncios políticos de la UE están congelados desde el 6-oct-2025 (según fuentes de terceros, **sin comprobar**) |
| Google Ads Transparency Center (web) | Global | Anunciantes y creatividades por dominio o nombre | 0 | **NAV** (`adstransparency.google.com` devuelve 200 con una SPA de 2,6 MB, sin datos en el HTML) | Sin API pública |
| Google Ads Transparency en BigQuery (`bigquery-public-data.google_ads_transparency_center`) | UE/EEE | Tabla `creative_stats`: anunciantes que sirvieron anuncios en el EEE | Gratis hasta la cuota de BigQuery, exige cuenta de Google Cloud | **CLAVE** (cuenta GCP). **SC** | Datos «pueden estar retrasados y no ser completos» según foros |
| OEPM (marcas nacionales) | ES | Solicitudes de marca, titular, clases | 0 | **BLOQ** a petición plana (403); **NAV** por la web del Localizador. Descargas de datos abiertos: **SC** | Web de OEPM |
| EUIPO (marcas de la UE) | UE | Solicitudes con titular y clases Nice | API gratis con registro | **CLAVE** (portal dev.euipo.europa.eu, client id/secret); `euipo.europa.eu/eSearch/` dio timeout. **SC** | Condiciones de uso del portal de API |
| Plataforma de Contratación del Sector Público (PLACSP, atom de sindicación) | ES | Licitaciones, adjudicaciones, adjudicatarios | 0 | **SC**: las dos URL probadas dieron timeout desde esta red (código 000). No concluyente | Reutilización con aviso legal |
| datos.gob.es (API de catálogo) | ES | Catálogo de datasets abiertos (no los datos) | 0 | **FSC** (`/apidata/catalog/dataset/title/licitaciones`; el parámetro `_q` no existe) | Licencias por dataset |
| Google Places / reseñas | Global | Valoración, nº de reseñas, últimas reseñas, horarios | Crédito gratis mensual de Google; exige clave y tarjeta | **CLAVE**. **SC** | Términos de Google Maps Platform: no cachear más de lo permitido |
| Google Maps (web, reseñas sin responder) | Global | Reseñas y si el dueño responde | 0 | **NAV**. **SC**: no probado | Términos de Google; consulta manual o navegador |
| Directorios de «nuevas empresas» de terceros (einforma y similares) | ES | Listados de constituciones | Muchos de pago | La ruta probada dio 404. **SC** | Sustituidos por BORME, que es la fuente primaria y gratis |

## 2. Detalle por fuente

### 2.1 BORME (sociedad recién constituida, cambios de administrador, ampliaciones)

- **Cómo se detecta**: dos pasos.
  1. Sumario del día: `GET https://www.boe.es/datosabiertos/api/borme/sumario/20261120` con cabecera `Accept: application/json` (sin ella devuelve XML). Estructura: `data.sumario.diario[0].seccion[]`, con sección `A` (actos inscritos) con un `item` por provincia (31 el día probado), `B` (anuncios) y `C`. Cada `item` trae `identificador`, `titulo` (provincia), `url_pdf` y `url_xml`.
  2. Texto del item por provincia: `GET https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-223-01` (usa el `url_xml` del sumario tal cual; un id inventado devuelve `<error>No se encontró el documento original</error>` con HTTP 200). Dentro: `<p class="articulo">NNNNNN - NOMBRE SL.</p>` seguido de `<p class="parrafo">Constitución. Comienzo de operaciones: 29.10.26. Objeto social: ... Domicilio: ... Capital: 3.000,00 Euros. ... Datos registrales...</p>`.
- **Consulta que funcionó** (Python estándar, `urllib`): leer el sumario del 20-11-2026, recorrer los 8 primeros `item` de la sección A (pausa 0,4 s): 604 actos, **144 constituciones** (23,8 %). Regex útiles, probadas:
  - Constitución: el párrafo empieza por `Constitución.`
  - CNAE: `C\.?N\.?A\.?E\.? (\d{2}\.\d{2})` apareció solo en 1 de las 6 primeras (la mayoría de las constituciones **no** declaran CNAE; hay que inferir sector desde el objeto social).
  - Domicilio: `Domicilio: (.*?)\. Capital`.
- **Ejemplo de respuesta (anonimizado, recortado)**:
  `523471 - EJEMPLO GESTION INDUSTRIAL, SOCIEDAD LIMITADA. | Constitución. Comienzo de operaciones: 29.10.26. Objeto social: ... Código C.N.A.E 70.20 ... Domicilio: C/ ... (VITORIA-GASTEIZ). Capital: 3.000,00 Euros. Declaración de unipersonalidad. ... Datos registrales. S 8, H VI 23343, I/A 1 (13.11.26).`
- **Fiabilidad**: alta en lo que dice (es registro oficial). Retraso: la fecha de inscripción es del 13.11 y se publica el 20.11, o sea **~1 semana de retraso**, y la sociedad puede llevar semanas constituida ante notario. Un domicilio puede ser una gestoría o un coworking. **No trae teléfono, web ni email**: hay que cruzarlo con Maps, OSM y búsqueda web por nombre comercial (que casi nunca coincide con la razón social).
- **Sirve para**: cualquier oferta de «arranque»: web, identidad, alta en Google, contabilidad, seguros, mobiliario, software de gestión, alarmas, TPV. Es la mejor señal gratuita de España.
- **Condiciones**: datos de personas físicas (administradores, socio único) presentes en el texto. Para cazaleads: guardar solo razón social, domicilio, CNAE/objeto, fecha; no persistir ni mostrar nombres de personas.

### 2.2 BDNS (subvención concedida o convocada)

- **Consulta que funcionó**:
  - Convocatorias: `GET https://www.infosubvenciones.gob.es/bdnstrans/api/convocatorias/busqueda?pageSize=2&fechaDesde=01/11/2026&vpd=GE` (fecha `dd/mm/aaaa`).
  - Concesiones: `GET https://www.infosubvenciones.gob.es/bdnstrans/api/concesiones/busqueda?pageSize=1&fechaDesde=15/11/2026&vpd=GE`.
- **Ejemplo de respuesta (concesión, recortado)**: `{"content":[{"codConcesion":"SB1599…","fechaConcesion":"2026-11-20","beneficiario":"P4317300D AJUNTAMENT DE …","importe":80000,"convocatoria":"…","nivel1":"AUTONOMICA","nivel2":"CATALUÑA"}],"totalElements":…}`. El campo `beneficiario` empieza con el NIF/CIF; el NIF distingue persona jurídica (letra) de física.
- **Trampa**: la ruta antigua `/bdnsapi/...` devuelve una página HTML «Autorización requerida» con HTTP 200, no un error: validar el `Content-Type`. Parámetros de filtro avanzados (por beneficiario, CNAE, región): **sin comprobar**; el catálogo de parámetros se ve en la web de InfoSubvenciones.
- **Fiabilidad**: alta; el beneficiario es nombre oficial; retraso de 1 a 3 días.
- **Sirve para**: autónomos y pymes que recibieron ayuda (Kit Digital, ayudas a la contratación, a la modernización): «tienen dinero asignado a digitalizar o contratar». Convocatorias sirven para ofertar gestión de subvenciones a empresas del sector.

### 2.3 Ofertas de empleo

- **LinkedIn guest (único que funcionó)**:
  `GET https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=community%20manager&location=Valencia%2C%20Spain&f_TPR=r604800&start=0` con User-Agent de navegador. `f_TPR=r604800` = últimos 7 días (`r86400` = 24 h). Paginación con `start=0,25,50…`. Respuesta: fragmento HTML con `<li>` de clase `job-search-card`. Campos extraíbles por regex: `base-search-card__title` (puesto), `base-search-card__subtitle` (empresa), `<time datetime="2026-11-20">` (fecha), enlace `jobs/view/...-<id>`. El script de prueba extrajo 4 de 4 tarjetas con título, empresa y fecha. Ejemplo anonimizado: `Prácticas Community Manager | <Empresa> | 2026-11-20`.
- **InfoJobs**: 405 a GET plano de `infojobs.net/ofertas-trabajo/...`. API oficial con registro (client id/secret): sin comprobar. **Indeed**: 403. Vía alternativa sin comprobar: búsqueda web `site:infojobs.net "community manager" Valencia`.
- **Fiabilidad**: alta de que hay una necesidad real; **baja de que el decisor contrate un externo** (pueden querer un empleado). Empresas grandes y reclutadoras (ETT) ensucian: filtrar por tamaño y por «confidencial».
- **Qué puesto indica qué necesidad** (heurística, sin validar con datos):

| Puesto publicado | Necesidad probable | Oferta que habilita |
|---|---|---|
| Community manager, social media, creador de contenido | No tienen contenido o no dan abasto | Gestión de redes, contenido, vídeo corto |
| Diseñador gráfico, diseñador web, desarrollador web | Web nueva o rehacer | Web, rediseño, mantenimiento |
| Marketing digital, SEM/SEO, performance | Quieren captar online | Auditoría SEO/Ads, landing, tracking |
| Comercial, SDR, captación | Falta de leads | Generación de contactos (como cazaleads), CRM |
| Recepcionista, administrativo, atención al cliente | Saturación de llamadas | Asistente de voz, WhatsApp automático, citas |
| Contable, administrativo-contable | Papeleo | Facturación/contabilidad automatizada |
| Operario, técnico, camarero, cocinero (alta rotación) | Crecimiento o rotación | Poco útil para digital; sí para software de turnos |
| Ecommerce manager, logística | Venta online en crecimiento | Integraciones, automatización de pedidos |

### 2.4 Negocio recién abierto (mapas, directorios, noticias)

- **OSM / Overpass** (único que se pudo probar sin clave). Consulta que funcionó (POST con `data=`):
  `[out:json][timeout:25];node(newer:"2026-10-01T00:00:00Z")["shop"="hairdresser"](40.30,-3.80,40.50,-3.60);out meta 2;` a `https://overpass-api.de/api/interpreter` **con User-Agent propio**.
  - Sin User-Agent válido: HTTP 406. Saturado: 502 con texto «at capacity»; reintentar a los 5 s funcionó.
  - Respuesta recortada: `{"type":"node","id":…,"timestamp":"2026-11-15T…","version":11,"tags":{"shop":"hairdresser","name":"…","phone":"+34 …","addr:street":"…","old_name":"…","opening_hours":"…"}}`.
  - **Aviso de fiabilidad**: `newer:` filtra por **fecha de última edición del elemento, no por fecha de apertura**. `version` alto = editado muchas veces (viejo). Una señal mejor: tag `old_name` (cambio de nombre = **cambio de dueño o de negocio**; el ejemplo probado traía una antigua agencia de viajes convertida a peluquería) y `version=1` con `timestamp` reciente (elemento recién creado). Cobertura de OSM en comercio pequeño español: irregular, **sin comprobar**.
- **Google Maps**: no hay campo «fecha de apertura»; heurísticas: pocas reseñas + todas recientes, fotos recientes, a veces etiqueta «Nuevo» / «Recién abierto». Solo con navegador o API de Places (clave): **sin comprobar**.
- **Noticias**: `GET https://news.google.com/rss/search?q=%22nueva+apertura%22+Valencia+when:7d&hl=es&gl=ES&ceid=ES:es` funcionó (items con `<title>`, `<pubDate>`, `<link>`). Mezcla supermercados de cadena con apertura real: filtrar cadenas conocidas. Aviso de copyright del propio feed (ver tabla).
- **Directorios y licencias**: licencias de apertura municipales y «declaraciones responsables» suelen estar en sedes electrónicas y portales de datos abiertos de cada ayuntamiento: **sin comprobar** (cada ciudad es distinta; candidatos: portales de datos abiertos de Madrid, Barcelona, Valencia).
- **Sirve para**: web, Google Business, identidad, TPV, seguros, mobiliario, reservas online.

### 2.5 Anunciantes activos (Meta y Google)

- **Meta Ad Library web**: `https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=ES&q=<texto>&media_type=all` (formato conocido, **sin comprobar** el resultado: la UI es JS y la ruta `/ads/library/api/` dio 403). Receta con navegador: buscar por nombre del negocio; ver «Activo desde», número de anuncios y a dónde enlazan.
- **Meta Ad Library API**: `GET https://graph.facebook.com/<vXX.0>/ads_archive?search_terms=...&ad_reached_countries=['ES']&ad_active_status=ALL&fields=page_name,ad_delivery_start_time,ad_creative_link_captions&access_token=...`. **Sin comprobar** (no tengo token). Según fuentes de terceros solo muestra comerciales si llegaron a la UE y sin gasto/impresiones.
- **Google Ads Transparency Center**: `https://adstransparency.google.com/?region=ES` devuelve una SPA (2,6 MB) sin datos; búsqueda por dominio solo con navegador. Alternativa gratis con cuenta GCP: BigQuery público `google_ads_transparency_center.creative_stats` (**sin comprobar**).
- **Interpretación**: lo valioso no es «anuncia» sino los **huecos**: anuncia pero la landing es lenta/sin móvil/sin píxel; o anunció y paró. Anunciante activo = hay presupuesto y mentalidad de captación.
- **Sirve para**: landing, tracking/píxel, CRO, gestión de campañas, auditoría de anuncios.

### 2.6 Marcas nuevas (OEPM, EUIPO)

- **OEPM**: la web del Localizador devolvió 403 a petición plana; por navegador es consultable. Descarga masiva de datos abiertos: **sin comprobar**.
- **EUIPO**: API gratuita con registro en `dev.euipo.europa.eu` (client id/secret; según fuentes de terceros). Sin comprobar.
- **Fiabilidad**: una solicitud de marca = alguien está construyendo una marca (señal fuerte de proyecto serio), pero la mayoría son grandes empresas o agentes de PI. Titular suele ser sociedad o persona física: tratar con cuidado.
- **Sirve para**: identidad visual, web, dominio, protección, packaging. Es una señal de nicho: **receta con navegador, no conector**.

### 2.7 Dominios recién registrados y Certificate Transparency

- **crt.sh por dominio**: `GET https://crt.sh/?q=%25.lavanguardia.com&output=json&exclude=expired` → JSON con `issuer_name`, `common_name`, `name_value` (lista de subdominios), `not_before`, `entry_timestamp`. Para un dominio inexistente devuelve `[]` con 200. Para dominios con muchos certificados la respuesta es enorme y lenta (hasta decenas de segundos).
- **Uso correcto**: dado un dominio de un lead, **el `min(not_before)`** del primer certificado = cuándo nació la web con HTTPS. Si es de las últimas 8 semanas → web nueva (lead caliente para quien vende marketing, no para quien vende web). Un lead con web sin ningún certificado → **sin HTTPS o inexistente**.
- **Lo que NO funciona**: listar «todos los .es registrados esta semana» con `q=%25.es` (volumen inabarcable). Los feeds de dominios nuevos son de pago o requieren websocket (CertStream): **sin comprobar**.
- **RDAP**: `.com` funciona (`rdap.org/domain/example.com` → registro en Verisign). `.es` no tiene RDAP público (404 «No RDAP service»). **WHOIS de .es no es consultable de forma abierta**: usar crt.sh y Wayback.
- **Wayback**: `https://web.archive.org/cdx/search/cdx?url=dominio.es&limit=1&output=json&fl=timestamp` devolvió `20000511094715` para un diario histórico (primera captura 2000). Sirve para la **antigüedad de la web**: web de 2012 sin cambios = obsoleta.

### 2.8 Reseñas malas, pocas o sin responder

- **Fuentes**: Google Places API (clave, crédito gratuito mensual; campos `rating`, `userRatingCount`, `reviews[]` con `publishTime` y a veces la respuesta del propietario) o la ficha de Maps con navegador. **Sin comprobar** (no hay clave). TripAdvisor/TheFork: **bloqueo probable, sin comprobar**.
- **Heurísticas**: ratio de reseñas sin respuesta del dueño; nota < 4,0 con ≥ 10 reseñas; < 10 reseñas totales con negocio de más de un año (poca visibilidad); última reseña > 90 días (¿cerrado o dormido?).
- **Fiabilidad**: media. Las reseñas se pueden comprar o borrar. Una queja concreta citable («tardaron 40 minutos») es oro para la apertura **pero no hay que citar a clientes por su nombre**.
- **Sirve para**: gestión de reputación, respuestas automáticas, campañas de reseñas (QR), atención al cliente.

### 2.9 Web inexistente, lenta, caída, sin móvil, sin HTTPS; tecnología; sin píxel; sin reservas

- **Sin web**: el negocio aparece en Maps/OSM sin campo `website`; confirmar con búsqueda web por «nombre + ciudad». Solo redes sociales o Linktree = **web inexistente**.
- **HTTPS**: `curl -s -o /dev/null -w "%{http_code} %{redirect_url}" http://dominio.es`. Si responde 200 sin redirigir a `https://` → sin HTTPS forzado. Si `https://` falla por certificado → web rota para el cliente. **Probado** (`http://example.com` devolvió 200 sin redirección).
- **Caída**: timeout, 5xx o fallo DNS.
- **Rendimiento**: PageSpeed Insights `GET https://www.googleapis.com/pagespeedonline/v5/runPagespeed?url=https%3A%2F%2Fdominio.es&strategy=mobile&category=performance&key=TU_CLAVE`. Sin clave hoy: **429 Quota exceeded** (cuota diaria compartida del proyecto anónimo). La clave es gratuita desde Google Cloud (habilitar «PageSpeed Insights API»). Campos a leer: `lighthouseResult.categories.performance.score` (0 a 1) y `lighthouseResult.audits['largest-contentful-paint'].displayValue`. Tarda 10 a 40 s por URL. **Cero dependencias por defecto**: alternativa propia = medir tiempo de la petición + tamaño de la home con `urllib` (probado: 0,05 s y 0,27 s para dos webs), como señal burda de lentitud.
- **Sin móvil**: ausencia de `<meta name="viewport"` en el HTML. **Probado**: `example.com` → viewport falso; el diario → viewport verdadero.
- **Tecnología (Wappalyzer casero)**, script probado con `urllib` y regex sobre cabeceras y los primeros 400 KB de HTML:
  - WordPress: `wp-content|wp-includes`. Shopify: `cdn.shopify.com`. Wix: `wixstatic`. Squarespace, Webflow, Prestashop: huellas análogas (**sin comprobar**).
  - `<meta name="generator" content="...">`.
  - Píxel de Meta: `fbq\(|connect.facebook.net/.*fbevents`. Google Tag Manager/GA: `googletagmanager.com|gtag\(`. En la prueba, el diario tenía GTM y no tenía píxel; `example.com` nada de lo anterior.
  - Reservas: `reserva|booking|thefork|covermanager|calendly`. WhatsApp: `wa.me|api.whatsapp`.
  - Año de copyright: `(?:©|&copy;|copyright)\D{0,20}(20\d\d)`. Un `© 2019` en 2026 = web abandonada.
- **Trampas de la prueba**: `urllib` devuelve cabeceras con mayúsculas (`Server`, `Strict-Transport-Security`); mi primera versión las buscó en minúsculas y marcó mal `HSTS=False` y `server=None` aunque `curl -I` mostraba `server: nginx`. Usar `h.get` sobre un diccionario con claves en minúsculas. Webs SPA (React) no contienen todo en el HTML inicial: «sin píxel» puede ser falso positivo si el píxel lo inyecta GTM (detectar GTM y avisar «no verificable»).
- **DNS**: `dig +short MX dominio.es` → `*.mail.protection.outlook.com` (Microsoft 365), `aspmx.l.google.com` (Google), o el hosting básico. Sin MX = sin correo propio. **Probado** (`dig` y TXT con registros de verificación).
- **Sirve para**: web, rediseño, velocidad, SEO local, píxel/tracking, motor de reservas, correo profesional.

### 2.10 Cambios de dueño, rondas, noticias locales, licitación ganada

- **Cambio de dueño**: BORME (cambio de administrador único o cese, «Cambio de domicilio», «Cambio de denominación social») + tag `old_name` en OSM + noticias («traspasa», «nuevo propietario»). Fiabilidad: media; un cambio de administrador no siempre es venta.
- **Rondas y noticias**: Google Noticias RSS con `q="ronda de financiación" OR "ha cerrado una ronda" Valencia when:30d`. Funciona (formato probado); la cobertura de pymes locales es baja, útil para startups.
- **Licitación ganada**: PLACSP (atom de sindicación) no respondió desde esta red (**sin comprobar**); alternativa: noticias/BDNS y buscador `site:contrataciondelestado.es`. Una adjudicación suele ser a empresas medianas con carga de trabajo nueva (subcontratación, software, seguros).
- **Sirve para**: ofertas B2B de más ticket; no para el comercio de barrio.

## 3. Tabla señal → peso sugerido → frase de apertura

Pesos de 0 a 10 para ordenar el pipeline (pensados, **no calibrados con datos**: revisar tras las primeras 50 conversaciones). Se suman con tope 10 y se resta por antigüedad. Las frases son una sola línea, sin invención: solo se usan si la señal se ha verificado.

| Señal | Peso | Decaimiento | Frase de apertura que habilita |
|---|---|---|---|
| Sociedad constituida en BORME hace < 30 días, con domicilio local | 9 | 60 días | «Vi que acabáis de constituir [razón social]; en estas semanas suele hacer falta [web/Google/identidad]. ¿Lo tenéis ya cubierto?» |
| Negocio recién abierto confirmado (noticia, OSM `version=1`, reseñas todas recientes) | 9 | 45 días | «Os he visto abrir hace poco en [calle]; he mirado vuestra ficha y [hueco concreto]. Puedo arreglarlo esta semana.» |
| Oferta de empleo de community manager/diseño/marketing publicada < 14 días | 8 | 30 días | «Vi que buscáis [puesto]. Antes de contratar, ¿os interesa ver cómo cubrir eso por proyecto?» |
| Oferta de comercial/captación < 14 días | 7 | 30 días | «Vi que buscáis [puesto comercial]; yo os dejo una lista de clientes potenciales ya filtrada mientras llega esa persona.» |
| Subvención concedida (BDNS) < 30 días, beneficiario autónomo/pyme | 8 | 90 días | «Os han concedido [ayuda] el [fecha]; muchas obligan a justificar inversión digital. ¿Os ayudo con la parte de [web/software]?» |
| Web inexistente (solo redes o ficha de Maps) | 8 | sin | «Os busqué en Google y no encontré web propia; tenéis [N] reseñas buenas que hoy no llevan a ningún sitio.» |
| Sin HTTPS forzado o certificado caducado | 7 | sin | «Al abrir vuestra web el navegador avisa de que no es segura; os lo corrijo hoy.» |
| Sin viewport/no adaptada a móvil | 7 | sin | «Desde el móvil, vuestra web se ve [reducida]; hoy la mayoría de búsquedas locales son desde móvil.» |
| Web lenta (PSI móvil < 50 o home > 3 s) | 6 | sin | «Vuestra web tarda [X] s en cargar en móvil; os adjunto la captura.» |
| Web caída o con error (5xx, DNS) | 9 | 7 días | «Ahora mismo vuestra web da error; no sé si lo sabéis.» (verificar 2 veces con horas distintas) |
| Reseñas sin responder (≥ 5 sin respuesta, nota < 4,2) | 6 | 30 días | «Hay [N] reseñas sin respuesta, entre ellas una de [mes]; responderlas sube la conversión.» (sin citar al cliente) |
| Pocas reseñas (< 10) con negocio de > 1 año | 4 | sin | «Con [N] reseñas, os cuesta aparecer en el mapa; hay una forma sencilla de pedirlas.» |
| Anunciante activo en Meta sin píxel o con landing mala | 6 | 30 días | «Vi que estáis anunciando [producto] y la página de destino [problema]; así se pierde parte del gasto.» |
| Sin píxel ni analítica | 4 | sin | «No detecto ninguna medición en vuestra web; no podéis saber qué visitas acaban en contacto.» |
| Sin sistema de reservas/citas (sector con citas) | 5 | sin | «Para pedir cita hay que llamar; muchos clientes se van si no pueden reservar online.» |
| Marca solicitada (OEPM/EUIPO) < 60 días | 5 | 90 días | «Vi que registrasteis la marca [marca]; ¿tenéis ya la identidad y la web a la altura?» |
| Cambio de administrador o `old_name` en OSM | 5 | 60 días | «Vi que [negocio] cambió de manos hace poco; en esa fase suele tocar renovar [web/rótulo/redes].» |
| Ronda o noticia de crecimiento | 5 | 60 días | «Enhorabuena por [noticia]. Cuando se crece suele saturarse [proceso]; ¿cómo lo lleváis?» |
| Licitación ganada | 5 | 60 días | «Vi la adjudicación de [objeto]; para ejecutarla suele hacer falta [algo del catálogo].» |
| Web antigua (copyright ≤ año-3 o primera captura > 8 años sin cambios) | 4 | sin | «Vuestra web parece de [año]; los clientes comparan antes de llamar.» |
| Correo con dominio gratuito o sin MX | 3 | sin | «Os escribo a un correo de Gmail; con correo propio inspiráis más confianza.» |

Reglas de combinación: dos señales fuertes en menos de 30 días (ej. constitución + sin web) ganan a cinco débiles. Las señales «de hueco» (web, reseñas, píxel) se verifican siempre antes de usarlas; las «de momento» (constitución, apertura, empleo) llevan fecha y caducan.

## 4. Recomendación para cazaleads

### Entran como conector en código (Python estándar, sin dependencias, sin clave)
1. **BORME**: sumario JSON + XML por provincia, filtrar `Constitución`; extraer razón social, domicilio, objeto, CNAE, fecha. Parámetros: provincias y rango de días. Guardar solo datos de empresa.
2. **BDNS**: concesiones y convocatorias con `bdnstrans`; validar `Content-Type` JSON.
3. **Auditoría de web propia** (`urllib` + `dig`/DNS): HTTPS, tiempo de carga, viewport, tecnología, píxel, WhatsApp, copyright, MX.
4. **Wayback + crt.sh** por dominio (edad de la web), con tiempo máximo y reintento, nunca por TLD completo.
5. **Overpass/OSM** como fuente de negocios con teléfono, solo con User-Agent propio, backoff exponencial y caché; usar `old_name` y `version=1` como señales, no `newer:` solo.
6. **Ofertas de empleo vía LinkedIn guest**: conector **opcional y desactivable**, con límite de ritmo (1 consulta por 5 s) y aviso de términos; si devuelve 429 o CAPTCHA, parar y pasar a receta.

### Entran como receta con navegador (la skill guía, el usuario valida)
- Meta Ad Library web (por nombre de negocio) y Google Ads Transparency.
- OEPM y EUIPO eSearch.
- Google Maps (reseñas sin responder, fotos recientes, «Nuevo»).
- InfoJobs e Indeed (consulta manual con filtros).
- PLACSP (licitaciones) hasta confirmar si el atom responde desde otra red.

### Extras con clave opcional
- **PageSpeed Insights** (clave gratuita de Google Cloud), Google Places (reseñas), Meta Ad Library API, EUIPO API, BigQuery Ads Transparency. Cada uno con aviso de dónde sacar la clave, sin guardarla en el repo.

### Se descartan
- Google Noticias RSS como **servicio alojado** (el feed prohíbe uso comercial); queda como receta que ejecuta el usuario para sus propias consultas.
- Directorios de pago de «nuevas empresas» (BORME cubre lo mismo gratis).
- Listar dominios nuevos de un TLD completo (inviable sin pago).
- RDAP/WHOIS para `.es` (no existe acceso abierto).
- Scrapers de terceros tipo Apify como dependencia (rompen «cero dependencias» y términos).

## 5. Trampas

- **Retraso del BORME**: ~7 días entre inscripción y publicación; y entre constitución notarial e inscripción pueden pasar semanas. No decir «acabáis de abrir», sino «vi que habéis constituido».
- **Razón social ≠ nombre comercial**: la unión BORME → web/teléfono necesita búsqueda web y confirmar domicilio; riesgo de falsos cruces. Marcar confianza del cruce.
- **Datos personales**: BORME, BDNS y OEPM incluyen nombres de personas físicas. RGPD y LOPDGDD: interés legítimo, información en el primer contacto, lista Robinson/opt-out, y no usar para email frío a personas físicas sin base. El contacto de empresa es más defendible que el de persona. Esto es aviso de diseño, no asesoría legal.
- **HTTP 200 con error**: BORME (`<error>` con 200) y BDNS antigua (HTML «Autorización requerida» con 200). Validar tipo de contenido y estructura, no solo el código.
- **Cuotas anónimas compartidas**: PSI sin clave da 429 porque la cuota anónima está agotada; el modo «sin clave» no es fiable.
- **Overpass**: 406 sin User-Agent, 502 saturado; no lanzar consultas grandes; recortar por bounding box pequeña y por etiqueta.
- **`newer:` en OSM no es fecha de apertura**.
- **Cabeceras en `urllib`**: usar comparación sin distinguir mayúsculas.
- **Falsos «sin píxel»**: si hay GTM, el píxel puede cargarse por dentro; marcar «no verificable».
- **Pesos sin calibrar**: la tabla de la sección 3 es hipótesis; medir respuesta por señal y ajustar.
- **Cadenas y franquicias**: en noticias y OSM muchas aperturas son de cadena (supermercados, bancos): excluir por nombre.
- **Términos de uso**: LinkedIn y Google Noticias prohíben el uso automatizado/comercial; por eso van como opcional o receta. La skill no envía nada sola y deja la decisión al usuario.
- **Verdad de la red**: PLACSP y EUIPO dieron timeout y rdap.nic.es no respondió desde esta red; puede ser un fallo puntual, no un bloqueo permanente. Reintentar antes de descartar.

## 6. Sin comprobar (resumen honesto)

Meta Ad Library API (token), Google Ads Transparency BigQuery, EUIPO API, OEPM descargas, PLACSP atom, InfoJobs API, Google Places, reseñas de Maps, TripAdvisor/TheFork, licencias de apertura municipales, CertStream, huellas de Squarespace/Webflow/Prestashop, filtros avanzados de BDNS, cifra exacta de cuota de PSI con clave.
