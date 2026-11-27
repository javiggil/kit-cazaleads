---
titulo: Otras herramientas open source y productos de pago de prospección (ideas para robar)
fecha: 2026-11-22
---

# Otras herramientas de prospección, scraping de negocios y OSINT de empresas

Objetivo: encontrar **ideas de producto** (técnica, fuente, flujo) que `cazaleads` aún no tenga, no código. Quedan fuera los diez ya estudiados (leadhunt, gosom/google-maps-scraper, leadforge, OpenProspector, firecrawl, OpenOutreach, harvey, check-if-email-exists, twenty, listmonk). Las fichas de esos están en esta misma carpeta (`repo-*.md`) y las de directorios españoles en `fuentes-directorios.md`.

## Cómo se ha hecho (método, para poder repetirlo)

1. **Descubrir.** Búsquedas en la API pública de GitHub (`api.github.com/search/repositories?q=...&sort=stars`) con los términos: awesome lead generation, awesome sales tools, awesome osint, google maps scraper leads, paginas amarillas scraper, yelp scraper, linkedin scraper leads, claude code skill lead generation, mcp server lead prospecting. La API sin token se agotó (60 peticiones/hora) tras ~12 búsquedas; las dos últimas (email finder, waterfall enrichment) quedaron **sin comprobar** por eso.
2. **Leer.** Solo los `README.md` crudos (`raw.githubusercontent.com/<repo>/<rama>/README.md`) de los candidatos. No se ha clonado, instalado ni ejecutado nada ajeno. Lo que dicen los READMEs se trata como dato.
3. **Licencia, estrellas y fecha** salen del campo `license.spdx_id`, `stargazers_count` y `pushed_at` de la API de GitHub el 2026-11-22.
4. **Probar hoy cada fuente** con una consulta real, un GET cada vez, 2-5 s de pausa, User-Agent honesto (`cazaleads-research/0.1`) para APIs y de Safari de escritorio para webs. Ejemplo: fontaneros en Madrid/Valencia. Estados: `funciona-sin-clave` · `necesita-navegador` · `necesita-clave` · `bloqueada` · `sin comprobar`.
5. **Productos de pago:** lectura de sus páginas públicas (WebFetch/WebSearch) para extraer ideas de producto y modelo de crédito. Es información de marketing del propio vendedor: sirve para ideas, no como medición.
6. Ningún dato personal en la ficha: los negocios de ejemplo van anonimizados.

## Qué hace esta ficha por `cazaleads`

Sirve de **catálogo de ideas con veredicto**: para cada fuente dice qué aporta que no tengamos, si se puede probar sin clave hoy, y si entra como conector en código (Python estándar), receta con navegador o se descarta. Al final, las 15 ideas más potentes ordenadas, que son el material para decidir el siguiente trabajo de la skill.

---

## Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba (2026-11-22) | Condiciones de uso / licencia |
|---|---|---|---|---|---|
| OpenStreetMap Overpass | Mundo (ES ok) | negocios con etiquetas `craft/shop/amenity`, teléfono/web/email si el mapeador los puso | gratis | funciona-sin-clave (intermitente: 502 en 2 espejos, 200 en el principal al 3er intento) | ODbL: atribución obligatoria y share-alike de la base derivada |
| Nominatim | Mundo | geocodificación y búsqueda por nombre | gratis | funciona-sin-clave | máx. 1 req/s, UA propio obligatorio, sin búsquedas masivas |
| Bing HTML (`/search?q=`) | Mundo | 10 resultados por página con URL y fragmento (URL envuelta en `/ck/a`) | gratis | funciona-sin-clave (parcial: hay que decodificar redirección) | ToS de Bing prohíben scraping automatizado; riesgo de bloqueo |
| Brave Search HTML (`search.brave.com/search`) | Mundo | ~20 resultados web por página con URL directa | gratis web; API de pago (≈5 USD/1000, créditos mensuales pequeños) | funciona-sin-clave (parcial) | ToS: usar la API para automatizar; la API pide `x-subscription-token` |
| DuckDuckGo HTML/lite | Mundo | nada | gratis | bloqueada (captcha «select all squares containing a duck») | ToS sin comprobar |
| Mojeek | Mundo | nada | gratis / API de pago | bloqueada (desafío JS) | ToS sin comprobar |
| Google Search | Mundo | nada | gratis / API CSE de pago | bloqueada (página con JS, 0 resultados en HTML) | ToS prohíben scraping |
| SearXNG público (searx.be) | Mundo | nada | gratis | bloqueada («Verifying your browser…») | cada instancia manda; muchas cierran JSON |
| Wikidata SPARQL | Mundo | empresas grandes con web oficial (`P856`) y país (`P17`) | gratis | funciona-sin-clave (la 1ª consulta dio timeout, la 2ª simple, OK) | CC0; límite 60 s por consulta, UA propio |
| crt.sh (Certificate Transparency) | Mundo | subdominios y nombres de organización de certificados de un dominio | gratis | funciona-sin-clave (intermitente 502/ok) | sin términos duros; no abusar |
| Wayback CDX | Mundo | URLs archivadas de un dominio (`/contacto`, `/equipo` viejos) | gratis | funciona-sin-clave | uso razonable |
| Common Crawl index | Mundo | URLs de un dominio en el crawl abierto | gratis | funciona-sin-clave? **no**: 504 dos veces | uso razonable; datos bajo términos de CC |
| Google DNS-over-HTTPS (`dns.google/resolve`) | Mundo | MX/TXT/NS de un dominio (proveedor de correo, SPF) | gratis | funciona-sin-clave | uso razonable |
| RDAP (`rdap.org`) | Mundo, no `.es` | titular de dominio genérico | gratis | funciona-sin-clave solo en TLD con RDAP; `.es` devuelve 404 | RGPD: titulares casi siempre redactados |
| urlscan.io search | Mundo | escaneos públicos de un dominio | gratis (cuota) | funciona-sin-clave (0 resultados para el dominio de prueba) | cuota diaria sin clave |
| OpenCorporates API | Mundo (ES) | registro mercantil agregado | clave obligatoria (gratis solo investigación/open) | necesita-clave (401 «Invalid Api Token») | datos con licencia ODbL; uso comercial de pago |
| Hunter.io API | Mundo | emails por dominio, patrón de email | clave (plan gratis pequeño) | necesita-clave (401) | ToS de Hunter |
| Páginas Amarillas ES | ES | nada (desafío) | gratis | bloqueada (200 de 957 bytes de JS, igual que en `fuentes-directorios.md`) | ToS sin comprobar |
| Yelp ES | ES | nada | gratis / Fusion API de pago | bloqueada (403) | ToS sin comprobar |
| LinkedIn empresa | Mundo | nada | gratis | bloqueada (403) | ToS prohíben scraping |
| Google Maps (HTML) | Mundo | 227 KB de shell JS sin fichas | gratis | necesita-navegador | ToS prohíben scraping |
| ficha web de un negocio (patrón Photon/Scrapling) | ES | JSON-LD, generator, redes, mailto/tel si están en HTML | gratis | funciona-sin-clave (parcial: en un WordPress+Elementor, el teléfono NO estaba en el HTML) | robots.txt de cada web |
| theHarvester | Mundo | enumera dominios/emails/hosts de un dominio con ~35 fuentes | gratis | sin comprobar (código ajeno, no se ejecuta) | **GPL-2.0** |
| SpiderFoot | Mundo | 200+ módulos OSINT con correlación | gratis | sin comprobar | **MIT** |
| Photon | Mundo | crawler OSINT (emails, redes, claves, ficheros) | gratis | sin comprobar | **GPL-3.0** |
| crawl4ai | Mundo | web a Markdown y extracción con esquema o LLM | gratis; hay nube de pago | sin comprobar | **Apache-2.0** |
| Scrapling | Mundo | fetch sigiloso, selectores adaptativos, spiders con pausa/reanudación, MCP | gratis | sin comprobar | **BSD-3-Clause** |
| Mahanaicoach/google-maps-scraper-kit | Mundo | maps + emails + 6 redes + tech + intent_score | gratis | sin comprobar | **AGPL-3.0** (no copiar código) |
| akash-decoder/prospectdesk-mcp | Mundo | MCP local: Overpass + CSV + SQLite + listas | gratis | sin comprobar | **MIT** |
| Atum246/keelead | Mundo | 62 fuentes, verificación de email de 10 capas, GDPR | gratis | sin comprobar | **MIT** |
| bosar-academy/cc-lead-generation | Mundo | 11 skills de Claude Code (scrape, enrich, classify, personalize) | gratis + claves | sin comprobar | **MIT** |
| gmapsscraper/google-maps-agent-skills | Mundo | 8 skills sobre una API de pago | 2 créditos/búsqueda | sin comprobar | **MIT** (código); la API es propietaria |
| LessieAI/lessie-skill | Mundo | skill de búsqueda de personas y enriquecimiento por CLI/MCP | cuenta con créditos | necesita-clave | sin licencia declarada en la API |
| fleixweb/superleads | Mundo | skill de investigación con trazabilidad de fuentes | gratis | sin comprobar | «NOASSERTION» (sin licencia clara) |
| Clay | Mundo | tabla que se rellena con cascada de proveedores | de pago | solo lectura de web | propietaria |
| Outscraper | Mundo | Maps + emails + tecnología | 500 gratis, luego 3 USD/1000 | solo lectura de web | propietaria |
| Apollo, Instantly, Smartlead, PhantomBuster, Kaspr | Mundo/UE | bases B2B, envío frío, flujos, créditos | de pago con capa gratis | solo lectura de web | propietarias |

Nota de estado: la tabla distingue «lo probé hoy con un GET» de «solo lo leí». Donde pone «sin comprobar» no se ha hecho petición ni ejecución.

---

## Detalle por fuente

### 1. OpenStreetMap Overpass (ya conocida, pero hay un dato nuevo)

- **Consulta exacta que funcionó** (POST con `data=`):
  `[out:json][timeout:40];nwr["craft"="plumber"](around:5000,40.4168,-3.7038);out tags center 200;`
  contra `https://overpass-api.de/api/interpreter` con `-A "cazaleads-research/0.1 (...)"`.
- **Resultado:** 21 elementos en 5 km de Madrid centro. Cobertura de campos: `name` 18/21, `addr:street` 12, `addr:city` 8, `phone` **3**, `website` **0**, `email` 0. Ejemplo recortado: `{"craft":"plumber","name":"<anon>","addr:street":"<anon>","phone":"+34 91 xxx xx xx"}`.
- **Estado:** funciona-sin-clave, pero intermitente (los espejos `overpass.private.coffee` y `kumi.systems` devolvieron 502 «at capacity»).
- **Lección para el producto:** OSM sirve para **cartografía y cobertura de sectores con tienda física** (`shop=*`, `amenity=*`), no para oficios a domicilio: 3 de 21 con teléfono, ninguno con web. Hay que usarlo como «semilla de nombres + coordenadas» y completar por otra vía. ODbL obliga a atribuir.
- **Idea que roba prospectdesk-mcp:** buscar por **radio de 100 a 5000 m** sobre un punto y guardar el `id` del objeto OSM para **no duplicar en búsquedas siguientes** (dedupe por ID de mapa, además de por nombre+teléfono).
- **Recomendación:** conector en código (ya en la base); añadir el campo `osm_id` y reintento con espejo.

### 2. Nominatim

- Consulta: `https://nominatim.openstreetmap.org/search?q=fontaneros+Valencia&format=jsonv2&limit=2&extratags=1`.
- Respuesta recortada: `[{"osm_type":"way","category":"highway","type":"residential","name":"Calle Fontaneros","display_name":"Calle Fontaneros, ..., València, ... España","lat":"39.449","lon":"-0.644"}]`.
- **Trampa:** buscar un oficio no devuelve negocios, devuelve **calles con ese nombre**. Solo sirve para geocodificar la ciudad o la dirección. Límite 1 req/s.
- **Recomendación:** conector en código solo para geocodificar la zona del usuario.

### 3. Motores de búsqueda sin clave (la fuente de «descubrimiento web»)

- **Bing** — `https://www.bing.com/search?q=fontanero+Valencia+contacto&setlang=es` con cabecera `Accept-Language: es-ES` y UA de Safari. Devuelve 657 KB de HTML con **10** bloques `<li class="b_algo">`. La URL del enlace viene envuelta: `https://www.bing.com/ck/a?!&&p=...&u=a1aHR0cHM6Ly9mb250YW5lcm92YWxlbmNpYS5uZXQvY29udGFjdG8v...`. **Truco comprobado:** el parámetro `u` empieza por `a1` y el resto es base64 url-safe de la URL real (se decodificó a `https://fontanerovalencia.net/contacto/`). Con eso se obtiene la URL final sin hacer clic.
- **Brave HTML** — `https://search.brave.com/search?q=fontanero+Valencia+contacto`: 372 KB, 20 resultados `data-type="web"` con URL directa (`<a href="https://tufontanerovalencia.es/" ...>`).
- **Bloqueadas hoy:** DuckDuckGo (captcha de patos), Mojeek (JS), Google (JS), SearXNG público (verificación de navegador).
- **Veredicto:** el descubrimiento «dime los negocios que salen en Google» se puede hacer con **búsqueda web de la herramienta de Claude Code** (sin clave) y, como plan B de código, con Bing y Brave HTML. Es frágil: puede cambiar el HTML en cualquier momento y los ToS lo prohíben, por eso va **detrás** de un parámetro y nunca como camino único.
- **Recomendación:** conector en código opcional («buscador de respaldo») para Bing/Brave con decodificador `a1`; receta con navegador para Google. DDG/Mojeek/SearXNG se descartan.

### 4. Ficha web de un negocio (patrón de Photon, Scrapling y el scraper-kit)

- **Consulta:** `GET https://fontanerovalencia.net/contacto` (pyme pública de fontanería, 158 KB, 200) y análisis del HTML.
- **Qué se encontró:** `application/ld+json` 1 (solo `WebPage`, **no** `LocalBusiness`); `<meta name="generator">` = «WordPress 7.1.5», «Elementor 4.2.2»; **0** `mailto:`, **0** `tel:`, **0** `wa.me`, **0** `data-cfemail`. El teléfono lo pinta JavaScript.
- **Lecciones:**
  1. Un GET plano **no basta** en WordPress+Elementor modernos: hay que caer a **navegador** para leer el teléfono, o a la búsqueda web («fontanero X teléfono»).
  2. El **generator** es una señal barata de calidad de web (WordPress/Wix/Squarespace → vendible «web nueva»), útil para `intent_score`.
  3. Orden de extracción de contacto copiado del scraper-kit: home → página de contacto → «sobre nosotros», parando al primer email; detectar a la vez `mailto:`, `tel:`, `wa.me`, Cloudflare `data-cfemail`, JSON-LD `LocalBusiness`/`Organization` y enlaces a Instagram/Facebook/LinkedIn/TikTok/YouTube/X.
  4. `robots.txt` y `sitemap_index.xml` (Yoast) dan el listado de páginas sin rastrear a ciegas.
- **Recomendación:** conector en código (urllib + regex) con caída a navegador cuando no hay `tel:`.

### 5. Wikidata SPARQL

- Consulta que funcionó (GET `https://query.wikidata.org/sparql?format=json&query=...`):
  `SELECT ?c ?cLabel ?web WHERE { ?c wdt:P31 wd:Q4830453; wdt:P17 wd:Q29; wdt:P856 ?web. SERVICE wikibase:label { bd:serviceParam wikibase:language "es". } } LIMIT 2`
  (`Q4830453` = empresa, `Q29` = España, `P856` = web oficial).
- Respuesta recortada: `{"cLabel":{"value":"International Airlines Group"},"web":{"value":"https://www.iairgroup.com"}}`.
- La primera consulta con `wdt:P31/wdt:P279*` dio timeout (HTTP 000): usar `P31` directo.
- **Qué aporta:** solo grandes empresas y cadenas. **No sirve para pymes**, pero sí para el modo «vendo a empresas medianas» o para enriquecer una cadena con su web oficial.
- **Recomendación:** conector en código opcional; prioridad baja.

### 6. Certificados y archivos de la web (OSINT de dominio)

- **crt.sh:** `https://crt.sh/?q=example.org&output=json` → 200 con `[{"common_name":"example.org","name_value":"*.example.org\nexample.org","not_before":"2026-09-26..."}]` a la 2ª petición (502 en la 1ª). Para pymes sirve para descubrir **subdominios** (`tienda.`, `reservas.`, `citas.`) que delatan que usan un sistema de reservas o tienda.
- **Wayback CDX:** `https://web.archive.org/cdx/search/cdx?url=example.com&output=json&limit=2` → lista `[urlkey,timestamp,original,mimetype,statuscode,...]`. Idea: **recuperar el teléfono o el email de una web antigua** cuando la actual lo esconde.
- **Common Crawl:** `collinfo.json` responde (último índice `CC-MAIN-2026-43`), pero la consulta de URLs dio **504** dos veces → intermitente, no fiable.
- **Google DoH:** `https://dns.google/resolve?name=gmail.com&type=MX` → `Answer: [{"data":"10 alt1.gmail-smtp-in.l.google.com."}]`. Detecta si el negocio usa Google Workspace o Microsoft 365 (dato de venta) y valida que el dominio acepta correo **sin enviar nada**.
- **urlscan.io:** `.../api/v1/search/?q=domain:example.es&size=1` → `{"results":[],"total":0}` sin clave (cuota baja).
- **Recomendación:** DoH y crt.sh → conector en código (baratos, estables en lo importante). Wayback → receta («si la web actual no da contacto»). Common Crawl → descartado por inestable.

### 7. RDAP y registros

- `https://rdap.org/domain/nic.es` → `{"errorCode":404,"title":"No RDAP service is available for this resource"}`: **`.es` no está** en el bootstrap de RDAP. Para `.es` habría que ir al buscador de Red.es (con captcha). Descartado como fuente automática; los titulares además llevan datos redactados por RGPD.
- **OpenCorporates:** `https://api.opencorporates.com/v0.4/companies/search?q=panaderia&jurisdiction_code=es` → 401 `Invalid Api Token`. Necesita clave. Para España ya tenemos otras vías oficiales en otras fichas.

### 8. theHarvester (licencia GPL-2.0, 18,4 k estrellas, activo hoy)

- Fuentes sin clave (según README): `baidu`, `certspotter`, `commoncrawl`, `crtsh`, `duckduckgo`, `hackertarget` (opcional), `otx`, `rapiddns`, `subdomaincenter`, `thc`, `urlscan`, `waybackarchive`, `yahoo`. Con clave: `hunter`, `intelx`, `netlas`, `dnsdumpster`, `leaklookup`.
- **Ideas robables:**
  - **Interfaz común «dominio → {subdominios, emails, hosts}»** con cada fuente marcada P0 y «clave: sí/no/opcional». Nosotros ya queremos un contrato de conector; este es un modelo de **tabla de capacidades por fuente**.
  - **Modo `-r` (resolver DNS)** para quedarse solo con subdominios vivos.
  - Reutiliza **crt.sh + Wayback + urlscan** como trío de «huellas del dominio».
- **Aviso:** es GPL-2.0 → no copiar código a un producto distribuido bajo licencia permisiva. Solo la idea.
- Estado: sin comprobar.

### 9. SpiderFoot (MIT, 24,8 k estrellas, último push abril 2026)

- 200+ módulos en modelo **publicar/suscribir**: cada módulo declara qué tipos de dato consume y produce (por ejemplo `DOMAIN_NAME → EMAILADDR`), y el motor encadena sin que nadie programe el orden. Más un **motor de correlación en YAML con 37 reglas** (`correlations/*.yaml`) que marcan hallazgos que merecen atención.
- **Ideas robables:**
  1. **Orquestación por tipos de dato**: la cascada de `cazaleads` puede definirse como «tengo `nombre+ciudad` → busco `web`; tengo `web` → busco `email/tel/redes`», sin lista fija de pasos.
  2. **Reglas declarativas de puntuación** en fichero (YAML/JSON) que cualquiera edite: «si el negocio no tiene web y tiene >50 reseñas → lead caliente».
- Estado: sin comprobar. Licencia MIT: se podría incluso inspirarse en su estructura sin restricción.

### 10. Photon (GPL-3.0, 13,4 k estrellas)

- Crawler rápido de OSINT con extracción por patrón de: URLs, parámetros, emails, redes sociales, claves, ficheros, subdominios. Idea útil: **un único pase de crawl con N extractores por regex**, y un modo **«ultimate»** que aprovecha varios hilos y la API de Wayback para sembrar URLs.
- Estado: sin comprobar. GPL-3.0: no copiar código.

### 11. crawl4ai (Apache-2.0, 87,6 k estrellas)

- Ideas de producto: **Markdown «ajustado» (fit markdown)** que filtra menús y pies de página con `PruningContentFilter` o `BM25ContentFilter(query)`; **extracción por esquema CSS/XPath sin LLM** y un **generador de esquema** («descríbeme una vez y te escribo el extractor reusable»); extracción con LLM a un JSON tipado.
- **Idea para cazaleads:** para cada tipo de web (directorio X) guardar un **esquema de extracción cacheado** que Claude genera una vez y luego se ejecuta con Python estándar sin gastar tokens. Es la manera de pasar de «receta con navegador» a «conector barato».
- Estado: sin comprobar. Apache-2.0: reutilizable con atribución.

### 12. Scrapling (BSD-3-Clause, 104,8 k estrellas)

- Ideas: **selectores adaptativos** (si la web cambia de diseño, relocaliza el elemento por similitud), **`find_similar`**, spiders con **pausa/reanudación**, AutoThrottle y rotación de proxy, bypass de Cloudflare Turnstile, **servidor MCP + Agent Skill** para que el agente navegue y extraiga.
- **Para nosotros:** la idea de **reanudar un barrido interrumpido** (checkpoint en disco) y de **autolimitación de velocidad por dominio** encaja con «cero dependencias»: se puede copiar el concepto en Python estándar (`json` de estado + `time.sleep` adaptativo).
- Aviso: las funciones de sigilo anti-bot son justo lo que **no** queremos vender como producto «educado»; se descarta esa parte.

### 13. Scrapers de directorios (Páginas Amarillas, Yelp, LinkedIn)

- Repos encontrados: `Eloy-Fernandez-Torres/PAGINAS_AMARILLAS_SCRAPER` (MIT, 0 estrellas, abril 2026), `miguelfiguera/paginas-amarillas-scraper` (sin licencia), `jjportero/contact-scraper`; de Yelp ninguno con actividad reciente (último push 2024-2025, el mejor con 97 estrellas y 2019); LinkedIn: `TufayelLUS/LinkedIn-Scraper` (GPL-3.0, 300 estrellas), `linkdAPI/linkedin-leads-discover` (MIT).
- **Prueba hoy:** PA 200 de 957 bytes (desafío), Yelp 403, LinkedIn 403. Coincide con `fuentes-directorios.md`.
- **Veredicto:** los scrapers de PA existen pero con 0 estrellas y contra un muro anti-bot; **no son una vía**. LinkedIn queda descartada: ToS y 403. **Solo receta con navegador** para consultar a mano lo que el usuario decida.

### 14. Skills de Claude Code y MCP de prospección ya publicados

| Repo | Licencia | Estrellas | Idea concreta |
|---|---|---|---|
| `bosar-academy/cc-lead-generation` | MIT | 3 | 11 skills encadenables: `scrape-leads`, `gmaps-leads`, `enrich-emails`, `classify-leads`, `personalize-leads`, `casualize-names` (nombre formal → informal), `smartlead-autoreply`. |
| `gmapsscraper/google-maps-agent-skills` | MIT | 134 | Skills **independientes por caso de uso** (`local-business-finder`, `business-email-extractor`, `google-maps-export`, `cold-email-local-business`, `competitor-analysis-local`, `google-maps-reviews-scraper`), con CSV como contrato entre ellas. Exporta a HubSpot/Pipedrive. |
| `LessieAI/lessie-skill` | sin licencia | 34 | Skill que instala un CLI y se autentica por MCP; flujo conversacional «¿qué quieres buscar?». |
| `fleixweb/superleads` | NOASSERTION | 63 | Disciplina de evidencias: cada dato queda como **verificado / candidato / por confirmar / fuente limitada / no ejecutado**; «el resumen del buscador no se promueve a hecho»; «no inventa correos». |
| `akash-decoder/prospectdesk-mcp` | MIT | 0 | MCP local con SQLite + web local 127.0.0.1; filtros «con email y sin web»; **siguiente seguimiento** y **listas con nombre**; CSV con protección contra inyección de fórmulas en Excel. |
| `Atum246/keelead` | MIT | 58 | 62 fuentes (35 sin clave), **verificación de correo de 10 capas con puntuación 0-100**, lista de no contactar, auditoría y consentimiento. |
| `Kaiohz/prospectio-api-mcp` | sin licencia | 21 | MCP que unifica varias apps de leads detrás de una sola interfaz. |
| `toofast1/awesome-ai-lead-generation` (MIT), `hculap/awesome-ai-gtm` (CC0), `adops-tool/awesome-lead-generation` (CC0) | — | — | Listas curadas de herramientas. Útiles solo para descubrir; las categorías que aportan algo nuevo son «escucha social», «identificación de visitantes web» y «agentes de voz». |

- Estado: leídos solo los README; ningún repo ejecutado.
- **Ideas robables:** (a) estados de evidencia de `superleads` → los copiamos tal cual en el campo `confianza` de cada contacto; (b) CSV como contrato entre skills de `gmapsscraper`; (c) lista de no contactar y consentimiento de `keelead` (encaja con el «NO envía nada sola»); (d) filtros por ausencia («sin web», «sin email») de `prospectdesk` = **el filtro más vendible a una agencia de webs**.

### 15. Mahanaicoach/google-maps-scraper-kit (AGPL-3.0, 2,6 k estrellas, actualizado hace 3 días)

- Solo se lee el README. **AGPL: ni copiar ni enlazar código**; solo ideas.
- **Ideas robables:**
  - **Teselado del mapa (`--grid 3`) y `--deep-scan`**: dividir la ciudad en 3x3 cuadrículas porque Google corta a ~120 resultados por consulta; cada tesela que llega al tope se subdivide en 4. Dedupe por `place_id`.
  - **Rastreo de emails «parar al primer hallazgo»**: home → contacto/sobre nosotros, 16 webs en paralelo, **cero tokens de IA**.
  - **Campos de redes y `intent_score`**: `--tech` detecta tecnología, `mobile_friendly`, y **ordena los leads más calientes primero**.
  - `--no-website` para quedarse con negocios **sin web** (público objetivo de una agencia).
- **Trampa de producto:** el README incluye patrocinios pagados de proxies residenciales y SerpApi (aviso de «paid placements»); no tomar sus afirmaciones de rendimiento («100 leads en 44 s») como medición propia.

---

## Productos de pago: ideas de producto (no código)

Información leída en las páginas públicas el 2026-11-22; es marketing del vendedor.

### Clay (cascada «waterfall»)

- Mecánica: una **secuencia ordenada de proveedores** por dato (email, teléfono, empresa); se prueba el 1º, **si devuelve el campo se para**, si no pasa al siguiente; **solo se cobra el que acierta** y se devuelven créditos si nadie encuentra nada. El orden es configurable; la guía de Clay recomienda **lo más barato y fiable primero, lo más amplio al final**. Ojo: acertar en un proveedor que no trae ese campo concreto **no detiene** la cascada.
- **Idea para cazaleads (la más importante):** no es una cascada de proveedores de pago, sino de **fuentes gratuitas por orden de coste y fiabilidad**: 1) web oficial del negocio (JSON-LD/`tel:`/`mailto:`), 2) OSM/Wikidata, 3) directorio sectorial, 4) búsqueda web «nombre + ciudad + teléfono», 5) Wayback, 6) navegador. Cada paso se **detiene cuando el campo ya está validado**. Con registro por campo de «de qué paso salió» y su confianza.

### Outscraper

- Salida de Maps + «Emails & Contacts»: hasta **3 emails** y **3 teléfonos** de la web, redes (Facebook, Instagram, X, LinkedIn, YouTube), título/descripción/palabras clave de la web, **generator** (WordPress…) y señales técnicas (**píxel de Facebook**, **Google Tag Manager**). Primeros 500 registros gratis y luego 3 USD/1000.
- **Ideas:** señales de **madurez digital** (¿tiene píxel? ¿GTM? ¿generator?) como criterio de venta; **hasta 3 contactos por negocio** con orden de preferencia.

### Apollo

- Moneda única **créditos** (email, móvil, calentamiento, dominios, IA), compartida por equipo, **caducan cada ciclo**; capa gratis sin límite de tiempo. **Idea:** un contador de «presupuesto de peticiones» por fuente en el pipeline para no reventar cuotas.

### Instantly (Lead Finder)

- Filtros por cargo, tamaño, sector, ubicación, **intención de compra**, tecnologías, ingresos y **«lookalike» desde el dominio de un cliente**. 450 M de contactos, «verificado antes de contactar». **Idea:** «**encuéntrame más como este cliente**»: dado un dominio bueno, buscar negocios del mismo sector, ciudad y tecnología.

### Smartlead

- Buzones ilimitados con rotación, calentamiento, **SmartDelivery** (prueba de colocación en bandeja antes de enviar), buzón unificado con **categorización de respuestas por IA** (interesado, no interesado, fuera de oficina, derivación, pregunta, reunión). Sin verificación independiente de su precisión. **Idea:** clasificar **las respuestas de WhatsApp/email del usuario** en esas categorías al pegarlas, para alimentar el pipeline (sin enviar nada).

### PhantomBuster

- **Phantoms** sueltos y **Flows** encadenados; cobra por **tiempo de ejecución** (no por lead) con plazas; el Phantom de Maps básico **no trae emails** y exige un segundo Phantom «Search to Contact Data». **Idea:** separar de forma explícita **«descubrir negocio»** y **«conseguir contacto»** como dos fases con coste distinto, y mostrar al usuario el tiempo/peticiones gastadas.

### Kaspr

- Capa gratis 15 créditos de email B2B + 5 de teléfono al mes; teléfono ≈ 0,20-0,35 € y email directo ≈ 0,11-0,16 € por crédito extra; «GDPR & CCPA aligned»; **lista de espera que avisa si el dato no se encontró al principio**. **Idea:** «**reintentar más tarde**» como estado del contacto (`no_encontrado_aún`, con fecha de reintento) en vez de descartar.

---

## Recomendación: qué entra y cómo

**Conector en código (Python estándar):**
1. Cascada «waterfall» por campo con parada, orden por coste y trazabilidad de fuente.
2. Rastreador de ficha web (home → contacto → sobre nosotros): `mailto`, `tel`, `wa.me`, `data-cfemail`, JSON-LD `LocalBusiness`, redes, `generator`, píxel/GTM.
3. Overpass con dedupe por `osm_id`, espejos de respaldo y atribución ODbL.
4. DNS-over-HTTPS (MX/TXT) para detectar proveedor de correo y validar dominio sin enviar.
5. crt.sh para subdominios (reservas, tienda, citas).
6. Teselado de zona y puntuación `intent_score` por reglas declarativas (YAML/JSON).
7. Estado de evidencia por dato y pausa/reanudación de barridos con `json` de estado.
8. Wikidata (prioridad baja, solo cadenas y empresas grandes).

**Receta con navegador (la skill la guía, no hay código):**
- Google Maps para lo que quede sin teléfono; Páginas Amarillas y directorios bloqueados (a mano, páginas sueltas); Wayback para webs que ya no muestran contacto; WordPress+Elementor donde el teléfono se pinta con JS; Bing/Brave como búsqueda de respaldo.

**Opcional con clave (extra, nunca por defecto):**
- Hunter, OpenCorporates, Brave Search API, Outscraper. Dejar el hueco en la cascada («si hay clave, úsala en el paso N»).

**Se descartan:**
- DuckDuckGo, Mojeek, SearXNG público, Google Search (bloqueadas); Common Crawl index (504); RDAP para `.es` (404); LinkedIn/Yelp/PA como scraping automático; módulos de sigilo anti-bot de Scrapling; cualquier código GPL/AGPL (theHarvester, Photon, scraper-kit) como base de código.

---

## Las 15 ideas más potentes (ordenadas)

1. **Cascada «waterfall» de fuentes gratuitas por campo** (Clay): ordenada por coste y fiabilidad, para al primer valor validado, guarda de qué paso salió.
2. **Filtro por ausencia** («negocios con teléfono y sin web», «con web antigua») (prospectdesk, scraper-kit): el filtro más vendible a agencias de webs.
3. **Orquestación por tipos de dato** (SpiderFoot): cada fuente declara qué consume y qué produce; el motor encadena solo.
4. **Estados de evidencia por dato** (superleads): verificado / candidato / por confirmar / fuente limitada / no ejecutado; el resumen de un buscador nunca vale como hecho.
5. **Puntuación de lead con reglas declarativas** (SpiderFoot + `intent_score` del kit): fichero editable, ordena primero los calientes.
6. **«Encuéntrame más como este cliente»** (Instantly lookalike): a partir de un dominio, mismo sector, ciudad y tecnología.
7. **Señales de madurez digital** (Outscraper): generator, píxel de Facebook, GTM, móvil-amigable, año de la web.
8. **Teselado de zona con subdivisión** (scraper-kit): superar el tope de ~120 resultados y dedupe por ID de lugar/`osm_id`.
9. **Extractor por esquema cacheado** (crawl4ai): Claude genera el extractor de un directorio una vez y Python lo repite sin tokens.
10. **Recorrido de ficha web «parar al primer hallazgo»** (kit): home → contacto → sobre nosotros; en WordPress/Elementor caer a navegador.
11. **Pausa/reanudación y autolimitación por dominio** (Scrapling): barridos largos sin perder trabajo ni insistir.
12. **Fases separadas «descubrir» y «conseguir contacto»** con presupuesto de peticiones visible (PhantomBuster, Apollo).
13. **Estado «reintentar más tarde»** (Kaspr): no descartar lo no encontrado, volver con fecha.
14. **Clasificación de respuestas pegadas por el usuario** (Smartlead): interesado / no / fuera de oficina / derivación / pregunta / reunión, para el pipeline.
15. **Lista de no contactar + registro de consentimiento** (keelead) y **CSV con protección de fórmulas** (prospectdesk): compliance básica que encaja con el «no envía nada sola».

---

## Trampas

- **Overpass es inestable:** 502 «at capacity» en 2 de 3 servidores; reintentar con espera y espejo.
- **OSM no cubre oficios a domicilio:** 3 de 21 fontaneros con teléfono y ninguno con web. No prometer cobertura.
- **Nominatim por oficio devuelve calles**, no negocios.
- **Bing y Brave por HTML son frágiles** y sus ToS limitan el scraping automatizado; usar solo como respaldo y con pausas. Bing envuelve la URL: decodificar `u=a1...` (base64 url-safe).
- **Un GET no ve el teléfono** en webs con Elementor/JS (comprobado hoy): hace falta navegador.
- **Licencias:** theHarvester GPL-2.0, Photon GPL-3.0, scraper-kit AGPL-3.0, LinkedIn-Scraper GPL-3.0 → **solo ideas, nunca código** en un producto distribuido. `superleads`, `lessie-skill` y `prospectio` no declaran licencia clara: no reutilizar.
- **ODbL (OSM) y CC0 (Wikidata):** OSM exige atribución y share-alike sobre la base derivada.
- **README patrocinados:** el scraper-kit lleva anuncios de proxies y SerpApi; sus cifras de rendimiento son suyas.
- **Datos de vendedores de pago** (precios, precisión de categorización, «450 M contactos») son marketing; el precio de Brave Search API se contradice entre fuentes (≈5 USD/1000, ¿hay capa gratis?). Verificar en su panel antes de decidir.
- **RDAP no cubre `.es`**; los titulares de dominio van redactados por RGPD.
- **Datos personales / RGPD:** emails personales, móviles de autónomos y perfiles de LinkedIn son dato personal; para España conviene fuente pública del negocio (web, ficha), finalidad legítima, lista de no contactar (idea 15) y no enviar nada sin el usuario.
- **GitHub API sin token:** 60 peticiones/hora por IP; quedaron sin hacer las búsquedas de «email finder open source» y «waterfall enrichment». **Sin comprobar.**
- **Páginas Amarillas, Yelp, LinkedIn:** 957 bytes de desafío, 403 y 403 hoy; no hay scraper con actividad que lo resuelva legítimamente.
- **Lo no probado:** theHarvester, SpiderFoot, Photon, crawl4ai y Scrapling no se han ejecutado (regla de solo lectura). Todo lo que se dice de ellos viene de sus README.
