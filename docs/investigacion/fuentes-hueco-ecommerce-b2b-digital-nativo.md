---
titulo: Fuentes para el hueco ecommerce y B2B digital nativo (sin local físico)
fecha: 2026-11-22
---

# Fuentes para negocios digitales nativos: ecommerce, SaaS, agencias, freelancers, infoproductores

## 0. Qué es esto y para qué sirve en cazaleads

**cazaleads** es una skill de Claude Code (producto plug and play, sobre todo España) que consigue contactos de negocios desde todas las fuentes posibles, los fusiona, decide el canal por cercanía (visita en la puerta, llamada, WhatsApp, email) y deja ruta, guiones y pipeline. Cero dependencias por defecto (Python estándar + búsqueda web + fetch), claves de pago solo como extra opcional. **No envía nada sola.**

Las fichas anteriores (`fuentes-mapas-y-lugares.md`, `fuentes-directorios.md`, etc.) cubren negocios con **local físico** y señales de web. Esta ficha cubre el hueco: negocios **nativos digitales** (tienda online sin tienda a pie de calle, SaaS, agencias, freelancers, infoproductores, B2B online). Para ellos el canal por cercanía casi siempre será **email o DM**, no visita; por eso importan mucho el email, las redes y las señales de «por qué ahora».

La idea de fondo: un negocio digital **no tiene ficha en Maps**, pero **deja huellas técnicas públicas** (plataforma, nº de productos, píxeles, reseñas, redes) que se leen con un GET sin navegador. El flujo propuesto:

1. **Descubrir dominios** (listas de ranking, listados, búsqueda web).
2. **Detectar plataforma** por huellas (Shopify, WooCommerce, PrestaShop, Magento...).
3. **Extraer** contacto, redes, tamaño de catálogo, stack de marketing.
4. **Puntuar «por qué ahora»** (sin reseñas, sin píxel, catálogo creciente, tienda cerrada).
5. Fusionar con el resto de fuentes y decidir canal.

## 1. Cómo se ha hecho la investigación (metodología, para repetirla)

- Fecha de las pruebas: **2026-11-22**. Todo con **GET** de lectura, UA genérico `Mozilla/5.0 (compatible; cazaleads-research/0.1)`, pausa de 1 a 1,5 s entre peticiones, sin concurrencia, sin ejecutar código ajeno.
- Herramientas: `curl` y un script de Python estándar (`urllib`, `re`, `json`, ejecutado con `python3 -I`) y la herramienta de búsqueda web del agente para las consultas `site:`.
- Cada fuente se probó con **una consulta real** y se anotó el estado:
  - `funciona-sin-clave`: respuesta 200 con datos útiles por GET.
  - `necesita-navegador`: 200 pero el contenido lo pinta JavaScript o hay que interactuar.
  - `necesita-clave`: hace falta API key/token/cuenta de pago.
  - `bloqueada`: 403/429/captcha/Cloudflare «Just a moment...» ante GET sin navegador.
  - `sin comprobar`: no probada hoy.
- Muestra de descubrimiento real: se bajó la lista Tranco, se filtró `.es` (5.415 dominios) y se tomaron muestras a distintos rangos (30k-250k, >200k, y >100k filtrando por palabras «tienda/shop/store»). Sobre ~65 dominios se pasó una huella de plataforma. Resultado: la mayoría de `.es` del ranking son medios, universidades y administración; **el filtro por palabra clave en el dominio multiplica el rendimiento** (de 0 Shopify en 30 dominios aleatorios a 5 Shopify + 1 WooCommerce + 2 PrestaShop en 14 dominios con «tienda/shop»).
- Ejemplos de datos: las tiendas pequeñas aparecen **anonimizadas** (`tienda-A.es`); solo se nombra una marca grande (Mr Wonderful) como ejemplo de `/meta.json`. No hay datos personales en esta ficha.

## 2. Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba (22-nov-2026) | Condiciones de uso |
|---|---|---|---|---|---|
| Tranco (lista de dominios) | Global | Ranking de 1M dominios, filtrable por `.es` | Gratis | **funciona-sin-clave** (5.415 `.es`) | Uso libre, citar; solo dominios, sin contacto |
| Majestic Million | Global | 1M dominios con TLD, rango, subredes de enlaces | Gratis | **funciona-sin-clave** (5.791 `.es`) | CC BY 3.0, citar a Majestic |
| Cisco Umbrella Top 1M | Global | Dominios por tráfico DNS | Gratis | **funciona-sin-clave** (2.018 `.es`) | Uso libre; incluye subdominios/ruido (`www.`, CDN) |
| Shopify `/meta.json` | Global (ES) | Nombre, ciudad, provincia, país, moneda, `myshopify_domain`, **nº de productos y colecciones** | Gratis | **funciona-sin-clave** (3 tiendas) | Dato público de la tienda; ritmo educado |
| Shopify `/products.json` y `/collections.json` | Global (ES) | Catálogo: título, vendor, tipo, `created_at`, `updated_at`, disponibilidad, precios, imágenes | Gratis | **funciona-sin-clave**, con **429 `local_rate_limited`** si se repite | Ritmo muy bajo; es la API de escaparate |
| Shopify sitemaps (`/sitemap.xml`) | Global (ES) | URLs de productos con `lastmod`, subsitemaps | Gratis | **funciona-sin-clave** | Estándar; lo declara el robots.txt |
| WooCommerce `/wp-json/wc/store/products` | Global (ES) | Productos, precios, cabecera `X-WP-Total` = nº de productos | Gratis | **funciona-sin-clave** (cuando no está cerrada) | Store API pública del plugin |
| WordPress `/wp-json/` | Global (ES) | Nombre, descripción, URL, namespaces (revelan plugins: píxeles, MailPoet...) | Gratis | **funciona-sin-clave** | API pública de WP |
| PrestaShop (huella HTML) | Global (ES) | Solo detección: `var prestashop` | Gratis | **funciona-sin-clave** (detección); API `/api/` requiere clave | Solo la web pública |
| Magento (huella HTML) | Global (ES) | Detección: módulos `Magento_*`; REST da 401 | Gratis | **funciona-sin-clave** (detección); REST **necesita-clave** | Solo la web pública |
| Wix / Squarespace (huella) | Global | Detección por `static.wixstatic.com` y cabeceras; catálogo no expuesto | Gratis | **sin comprobar** en una tienda real (la huella está en el script, no contrastada) | — |
| Web de la tienda (contacto, redes, píxeles) | ES | Email, teléfono, Instagram, TikTok, GTM, píxel Meta, app de reseñas | Gratis | **funciona-sin-clave** (páginas `/pages/contacto`, home) | Datos que la propia empresa publica; RGPD/LSSI en el envío |
| Instagram (perfil público) | Global | `og:description` con **seguidores, siguiendo y nº de posts** | Gratis | **funciona-sin-clave** para el perfil; **no** distingue perfil inexistente (200 siempre) | Condiciones de Meta; no automatizar a escala |
| Búsqueda web `site:instagram.com` / `site:linktr.ee` | Global | Perfiles de IG y Linktree con ciudad, bio, a veces email en el snippet | Gratis (herramienta del agente) | **funciona-sin-clave** vía herramienta de búsqueda web; **bloqueada** por `curl` (DuckDuckGo captcha, Google pide JS, Bing ignora `site:`) | Condiciones del buscador |
| Linktree (perfil) | Global | Enlaces y redes del perfil en el HTML (`socialLinks`) | Gratis | **funciona-sin-clave** (perfil concreto, 200) | Público |
| Beacons | Global | — | — | **bloqueada** (403) | — |
| Product Hunt (feed Atom) | Global | 50 lanzamientos recientes: nombre, tagline, fecha, enlace; `?category=` | Gratis | **funciona-sin-clave** (200) | Feed público; sin email ni país |
| GitHub orgs (API REST) | Global | `email`, `blog`, `location`, `public_repos`, `created_at` de organizaciones | Gratis (60 req/h sin token) | **funciona-sin-clave** | Términos de la API; datos que la org publica |
| Dealroom | Global | Perfiles de startups con financiación | Demo/pago | Listado público **necesita-navegador** («Loading…»); app **bloqueada** (403) | Pago |
| startups.es | ES | Directorio de startups | — | **sin comprobar** (timeout/sin respuesta a GET) | — |
| ENISA (web) | ES | Préstamos participativos a startups | — | Web 200, **sin comprobar** que haya listado de beneficiarios | — |
| Aceleradoras (Wayra, Lanzadera) | ES | Carteras de startups | — | Wayra 200 sin explorar; Lanzadera: la URL probada da 404 → **sin comprobar** | — |
| Confianza Online (sello) | ES | Lista de empresas adheridas | Gratis | Página 200 pero la lista **no está en el HTML** (0 enlaces externos): **necesita-navegador** | Público |
| Trusted Shops España | ES | Perfiles de tienda con reseñas | Gratis lectura | Home 200; perfil/lista **sin comprobar** (la URL de prueba dio 404) | — |
| Trustpilot | Global | Puntuación y nº de reseñas por dominio | Gratis web / pago API | **bloqueada** para GET (403 «Verifying Connection») | Prohíbe scraping en sus condiciones |
| Wallapop | ES | Anuncios y vendedores profesionales | Gratis | HTML 200 pero **sin anuncios** (JS): **necesita-navegador**; API interna → 404 sin sesión | Condiciones prohíben scraping |
| Milanuncios | ES | Anuncios profesionales | Gratis | Home 200 (1,3 MB); búsqueda por URL probada 404: **necesita-navegador / sin comprobar** | Prohíbe scraping |
| Etsy | Global | Tiendas y vendedores | Gratis / API con clave | **bloqueada** (403) | API requiere app registrada |
| Amazon vendedores | ES | Perfil de vendedor | — | **bloqueada** (503) | Prohíbe scraping |
| Malt, Workana, Sortlist, Clutch | ES/Global | Freelancers y agencias | — | **bloqueada** (403 Cloudflare «Just a moment...») | — |
| InfoJobs, einforma, axesor | ES | Empleo / datos mercantiles | — | Home 200, **sin comprobar** el contenido útil (probablemente de pago) | — |

## 3. Detalle por fuente

### 3.1 Listas de dominios (descubrimiento barato)

**Tranco** (https://tranco-list.eu)
- Consulta que funcionó:
  - `GET https://tranco-list.eu/api/lists/date/latest` → `{"list_id":"46YLX","available":true,"download":"https://tranco-list.eu/download/46YLX/1000000",...}`
  - `GET https://tranco-list.eu/download/46YLX/1000000` → CSV plano (22,7 MB) `rango,dominio`.
  - Filtro: `grep -E '\.es$'` tras quitar `\r`. Resultado: **5.415 dominios `.es`**.
- Ejemplo (recortado): `718,amazon.es` · `299045,rayovallecano.es` · `806600,www.diariodeteruel.es`.
- Campos: solo rango y dominio. Cero contacto.
- Límites: la lista mezcla medios, universidades y Administración; el ruido es mayoritario. La combinación de proveedores (CrUX, Farsight, Majestic, Radar, Umbrella) favorece sitios grandes: las pymes digitales aparecen en rangos 100k-1M.
- «Por qué ahora»: ninguno por sí sola. Sirve de **semilla**.

**Majestic Million** (https://majestic.com/reports/majestic-million)
- Consulta: `GET https://downloads.majestic.com/majestic_million.csv` (80 MB). Cabecera: `GlobalRank,TldRank,Domain,TLD,RefSubNets,RefIPs,IDN_Domain,IDN_TLD,PrevGlobalRank,...`.
- Filtro en streaming: `curl -s URL | awk -F, '$4=="es"'` → **5.791 `.es`**.
- Ventaja: columna TLD ya separada y `TldRank` (rango dentro de España). `PrevGlobalRank` permite ver si un dominio **sube** (señal de crecimiento).
- Límite: 80 MB por descarga; hacerlo **una vez** y cachear.

**Cisco Umbrella** (http://s3-us-west-1.amazonaws.com/umbrella-static/top-1m.csv.zip)
- Consulta: GET del zip (12,7 MB) → `top-1m.csv` con `rango,dominio`. **2.018 `.es`**.
- Límite: tráfico DNS, incluye subdominios y dominios técnicos (`www.google.es`, CDN). Hay que normalizar al dominio registrable. Calidad inferior para prospección.

**Recomendación**: conector en código = **Tranco + Majestic**, deduplicando y quitando `gob.es`, `edu`, `ayto`, `.org.es`, `.com.es` y medios. Umbrella solo como refuerzo.

### 3.2 Detección de plataforma y extracción (sin navegador)

Todas se hacen con un GET a la home más 1-3 GET a rutas conocidas. Script de referencia (esqueleto, Python estándar):

```python
def get(u, n=200000):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "es"}), timeout=12)
    return r.status, dict(r.headers), r.read(n).decode("utf8", "ignore")
# huellas sobre (cabeceras, html):
#  shopify     : cabecera "powered-by: Shopify"  o  "cdn.shopify.com" en HTML  (x-shopid NO apareció en la prueba)
#  woocommerce : "wp-content" y "woocommerce" en HTML
#  prestashop  : "var prestashop" o "/modules/ps_"
#  magento     : "Magento_" o "/static/version"   (NO usar "mage/": coincide con "image/")
#  wix         : "static.wixstatic.com"           (sin contrastar)
#  squarespace : "squarespace" en HTML            (sin contrastar)
```

**Shopify**
- Huellas comprobadas: cabecera `powered-by: Shopify` y `cdn.shopify.com` en el HTML. La cabecera `x-shopid` **no** salió en las tiendas probadas: no fiarse de ella.
- `/meta.json` (la mejor fuente del lote, 1 GET ligero):
  - `GET https://<dominio>/meta.json`
  - Respuesta real recortada de una tienda mediana:
    `{"id":…,"name":"Tienda A","city":"Puerto del Rosario","province":…,"country":"ES","currency":"EUR","domain":"tienda-a.es","myshopify_domain":"tienda-a.myshopify.com","published_collections_count":63,"published_products_count":246}`
  - Campos: nombre comercial, **ciudad/provincia/país**, moneda, dominio `myshopify`, **nº de productos y colecciones publicados**. Sin fecha de alta ni email.
  - Probada en 3 tiendas: 246 productos, 4.795 productos, 1.571 productos (marca grande).
- `/products.json`:
  - `GET https://<dominio>/products.json?limit=250&page=1` (máximo 250 por página).
  - Campos por producto: `id, title, handle, vendor, product_type, tags, created_at, updated_at, published_at, variants[].price/available/sku, images`.
  - Con esto se calcula: **fecha del producto más antiguo** (antigüedad aproximada de la tienda), **fecha del más nuevo** (catálogo creciente o parado), % de variantes disponibles (stock agotado = tienda moribunda).
  - Funcionó en 5 tiendas `.es` (250 productos/pág) y en una marca de EEUU.
  - **Trampa grave**: tras pocas peticiones seguidas devuelve **`429` con cuerpo `local_rate_limited`** (18 bytes). Pasó en `/products.json` de dos tiendas distintas y en el dominio de la marca grande. Mitigación: 1 petición cada 5 s o más, una sola página por tienda, y priorizar `/meta.json` (no se limitó).
- `/collections.json?limit=2` → `{"collections":[{"id":…,"title":"ABEJAS","handle":"abejas",...}]}`. Funciona; da estructura del catálogo, poco más.
- `/sitemap.xml` → índice con `sitemap_products_N.xml?from=…&to=…`; dentro, cada URL de producto con `<lastmod>`. Sirve cuando `/products.json` está limitado: `lastmod` más reciente = actividad. Probado, 200. Ojo: la tienda con varios idiomas repite subsitemaps (`/en-eu/…`).
- **Tienda cerrada o inexistente**: `GET https://<nombre>.myshopify.com/` de un nombre inexistente → **404**. Una tienda pausada o congelada devuelve otros códigos (402/423 documentados por la comunidad): **sin comprobar**. Una tienda con contraseña redirige a `/password`: **sin comprobar** en vivo.
- Contacto: `GET /pages/contacto`, `/pages/contact`, `/policies/contact-information` → regex de email, teléfono `+34…`, `instagram.com/<usuario>`. Probado en 2 tiendas: 1 dio email, otra teléfono y (en otra ruta) email. Probar las tres rutas.
- Stack de marketing en la home: buscar `judge.me|okendo|yotpo|stamped|loox|trustpilot` (reseñas), `fbq(|connect.facebook.net` (píxel Meta), `googletagmanager`, `klaviyo|omnisend|mailchimp` (email marketing), `analytics.tiktok` (píxel TikTok). Probado: una tienda con Judge.me, otra sin ninguno.
- «Por qué ahora»: **ecommerce sin app de reseñas**, **sin píxel Meta**, **sin email marketing**, **catálogo creciente** (`created_at` reciente), **catálogo parado** (`updated_at` viejo), **stock agotado**, tienda nueva (productos más antiguos recientes).

**WooCommerce / WordPress**
- Huella: `wp-content` y `woocommerce` en el HTML; confirmar con `GET /wp-json/wc/store/products?per_page=1`.
- Consulta que funcionó: `GET https://<dominio>/wp-json/wc/store/products?per_page=1` → 200 con JSON de producto; cabeceras `x-wp-total: 437` y `x-wp-totalpages: 437` → **nº de productos sin paginar**.
- `GET /wp-json/` → `{"name":"…","description":"…","url":"…","namespaces":["oembed/1.0","jetpack/v4","mailin/v1","pys/v1","wc/v3",…]}`. **Los namespaces delatan plugins**: `pys/v1` = PixelYourSite (píxel Meta/TikTok), `mailin/v1` = Brevo, `jetpack`, `wc/v3`, etc. Muy útil para «tiene píxel / tiene email marketing».
- Sitemap: Yoast (`/product-sitemap.xml`, `/wp-sitemap.xml`) con `lastmod`.
- Límite: tiendas con la Store API desactivada o bloqueada por WAF devuelven 404/401/403 (en una de las dos pruebas dio 404 y en otra 0).
- Trampa de la huella: «woocommerce» aparece en HTML de WordPress que no vende; exigir también `wp-content` y confirmar con la Store API.

**PrestaShop**: detección por `var prestashop` (objeto JS global). Sin API pública (`/api/` pide clave). Solo da plataforma + lo que se lea en HTML. Falsos positivos posibles si una web menciona la palabra: exigir `var prestashop` o `/modules/ps_`.

**Magento**: detección por `Magento_Catalog`, `Magento_Checkout`, etc. en el HTML. `GET /rest/V1/store/storeConfigs` → **401** («El consumidor no está autorizado»): no hay API pública. **Trampa**: la heurística `mage/` marcaba casi todo como Magento (coincide con `image/`); se corrigió.

**Wix / Squarespace**: `static.wixstatic.com` y menciones a Squarespace en HTML; no exponen catálogo por una ruta pública conocida y probada. **Sin comprobar** en una tienda real.

### 3.3 Redes sociales y «link in bio»

**Instagram (perfil público)**
- `GET https://www.instagram.com/<usuario>/` → 200 (700 KB). La etiqueta `<meta property="og:description" content="2M Followers, 2,724 Following, 14K Posts - See Instagram photos and videos from …">` da **seguidores, siguiendo y posts**: sirve de tamaño y actividad sin login.
- Trampa: un usuario **inexistente también devuelve 200**; hay que comprobar el contenido. Formato del número abreviado («2M», «14K»).
- El email del botón de contacto no está en el HTML sin login. **Sin comprobar** si aparece en la bio del `og:description` cuando el negocio lo escribe.
- Uso: limitado y de bajo volumen; Meta prohíbe scraping a escala.

**Búsqueda web (`site:`)**
- Con la herramienta de búsqueda web del agente funcionó:
  - `site:instagram.com tienda online ropa Sevilla "email" "envíos"` → 9 perfiles de pequeñas tiendas con nombre, @usuario, ciudad y, en un caso, correo visible en el snippet.
  - `site:linktr.ee tienda online Valencia` → 9 perfiles de Linktree.
- Con `curl` directo **no funciona**: DuckDuckGo HTML devuelve 202 con captcha («anomaly»), Google exige JS (`enablejs`), Bing devuelve 200 pero **ignora `site:`** y trae resultados irrelevantes.
- **Trampa de homónimos**: «Valencia» devuelve Venezuela; añadir «España» o la provincia. Los snippets pueden estar desactualizados: verificar en el perfil.
- Campos: @usuario, ciudad, bio, a veces email/teléfono, enlace a tienda.
- Receta: consulta `site:instagram.com "<oficio>" "<ciudad>" "email"`; guardar @usuario → abrir perfil → leer web de la bio → pasar la web por la huella de §3.2.

**Linktree**: el perfil público es 200 y trae en el HTML un JSON con `links` y `socialLinks` (en el perfil probado, los enlaces se leen pero `socialLinks` estaba vacío). Útil para sacar la **web de la tienda** y el contacto del negocio. **Beacons**: 403, **bloqueada**.

### 3.4 Startups, producto y desarrollo

**Product Hunt**
- `GET https://www.producthunt.com/feed` → Atom con 50 entradas: `id`, `published`, `updated`, enlace al producto, `title`, `content` (tagline). `?category=e-commerce` también responde 200.
- Campos: nombre, tagline, fecha, URL de PH. **No** trae email, país ni web: hay que abrir la ficha del producto (sin comprobar si es accesible por GET) para sacar la web.
- «Por qué ahora»: lanzamiento reciente (fecha), producto nuevo sin base de clientes.
- Límite: sesgo anglosajón; pocos españoles.

**GitHub organizaciones (API REST)**
- Búsqueda: `GET https://api.github.com/search/users?q=type:org+location:Madrid` → `total_count: 1357` (Madrid), `517` con `repos:>5` en Barcelona, `3723` con `location:Spain repos:>3`.
- Detalle: `GET https://api.github.com/orgs/<login>` → `{"name":…,"blog":"https://…","email":"info@…","location":"Madrid, …","created_at":"2016-01-08","public_repos":…}`. **Da email público, web y antigüedad.**
- Límite: **60 peticiones/hora sin token** (cabecera `x-ratelimit-limit: 60`; con token personal gratuito, 5.000). La búsqueda no filtra por actividad; `public_repos` está inflado en cuentas formativas.
- «Por qué ahora»: org nueva (`created_at`), SaaS/empresas técnicas.

**Dealroom**: el listado `https://dealroom.co/companies?locations=Spain` responde 200 pero la tabla se pinta por JS («Loading…», 0 enlaces de empresa en el HTML): **necesita-navegador**. `app.dealroom.co` devuelve 403 de Cloudflare: **bloqueada**. API de pago.

**startups.es, ENISA, aceleradoras (Wayra, Lanzadera, Seed Rocket)**: startups.es no respondió a `curl` en dos intentos (timeout); ENISA y Wayra dan 200 en la home pero **no se comprobó** que haya un listado extraíble; la URL probada de Lanzadera da 404. Todas **sin comprobar** como listado. Camino alternativo: búsqueda web `site:<aceleradora> startups`.

### 3.5 Sellos y reseñas

- **Confianza Online**: `https://www.confianzaonline.es/quienes-somos/empresas-adheridas/` → 200 (233 KB), pero **sin ninguna empresa en el HTML** (0 enlaces externos) y la API de WordPress devuelve el contenido de la página vacío (`wp-json/wp/v2/pages/379` → `content.rendered` vacío): lista cargada por JavaScript. **necesita-navegador** (receta). Señal fuerte: un sello es un **ecommerce español real** y comprometido con la normativa.
- **Trusted Shops**: `https://www.trustedshops.es/` → 200. La URL de perfil probada dio 404 y la búsqueda web no devolvió perfiles de tienda: **sin comprobar** el formato real de perfil.
- **Trustpilot**: `https://es.trustpilot.com/review/<dominio>` y categorías → **403** («Verifying Connection»). **bloqueada** por GET. El `robots.txt` sí responde. Sus condiciones prohíben scraping. Alternativa: la herramienta de búsqueda web devuelve a veces la puntuación y el nº de reseñas en el snippet (ej. `"ratingValue":"3.2","reviewCount":"981"`), sin garantía.
- «Por qué ahora»: **dominio sin ficha en Trustpilot/Trusted Shops** a la vez que tiene catálogo grande = ecommerce sin reseñas.

### 3.6 Marketplaces

| Marketplace | Prueba | Resultado |
|---|---|---|
| Wallapop | `GET https://es.wallapop.com/search?keywords=iphone` | 200 pero **sin anuncios** en el HTML (solo cadenas de UI); `.../api/v3/general/search` → 404 sin sesión → **necesita-navegador** |
| Milanuncios | home 200 (1,3 MB); `.../venta-de-articulos-de-segunda-mano/?s=iphone` → 404 | **necesita-navegador / sin comprobar** |
| Etsy | `GET https://www.etsy.com/es/shop/Etsy` | **403** → **bloqueada** (API oficial con clave) |
| Amazon vendedores | `GET https://www.amazon.es/sp?seller=…` | **503** → **bloqueada** |

### 3.7 Directorios de freelancers y agencias

Malt (`malt.es`), Workana, Sortlist, Clutch: todos devuelven **403 de Cloudflare («Just a moment...»)** a GET sin navegador: **bloqueadas**. Con navegador real y a ritmo humano podría leerse el listado público, **sin comprobar**. Camino sin muro: búsqueda web `site:instagram.com "diseñadora freelance" "Madrid"` o `site:linktr.ee "agencia" "Valencia España"` y de ahí a la web propia.

## 4. Recomendación

**Entran como conector en código (Python estándar, cero claves)**
1. **Semilla de dominios**: Tranco (+ Majestic) filtrado `.es`, con limpieza (`gob`, `edu`, `ayto`, `.org.es`, medios) y filtro opcional por palabras del dominio.
2. **Detector de plataforma** (huellas §3.2) con las correcciones de trampas.
3. **Shopify**: `/meta.json` siempre; `/products.json` una página por tienda con pausa larga; sitemap como plan B.
4. **WooCommerce/WordPress**: `/wp-json/` (namespaces) + `/wc/store/products?per_page=1` (cabecera `X-WP-Total`).
5. **Extractor de contacto y stack** desde home + `/pages/contacto` (email, teléfono, redes, píxeles, app de reseñas).
6. **GitHub orgs** como fuente para SaaS y empresas técnicas (con token opcional).
7. **Product Hunt feed** como señal de lanzamiento reciente.
8. **Instagram `og:description`** solo como enriquecimiento puntual (tamaño de cuenta).

**Entran como receta con navegador o con la búsqueda web del agente**
- Búsquedas `site:instagram.com` y `site:linktr.ee` (con la herramienta de búsqueda web, no con `curl`).
- Confianza Online (lista de empresas adheridas), Dealroom (listado público), Wallapop/Milanuncios (vendedores profesionales), Trusted Shops (perfiles, tras comprobar el formato).
- Malt/Sortlist/Clutch/Workana solo si el usuario acepta navegador y ritmo humano.

**Se descartan**
- Trustpilot y Amazon (bloqueo + condiciones), Etsy y Beacons (bloqueo), Umbrella como fuente principal (ruido), cualquier scraping a escala de Instagram.
- Magento REST y PrestaShop `/api` (necesitan clave del propio comercio).

**Sin comprobar (no entran hasta probarlas)**: startups.es, ENISA, Wayra/Lanzadera (listados), Trusted Shops (perfiles), Wix/Squarespace (huellas en tienda real), estado de tienda pausada o con contraseña en Shopify.

## 5. Matriz «por qué ahora» (señal → cómo se obtiene)

| Señal | Cómo se detecta | Fuente |
|---|---|---|
| Ecommerce sin reseñas | Sin `judge.me/okendo/yotpo/loox/stamped` ni sello en la home; sin ficha Trustpilot | Home + búsqueda web |
| Sin píxel | Sin `fbq(` / `connect.facebook.net` / namespace `pys` | Home + `/wp-json/` |
| Catálogo creciente | `created_at` recientes en `products.json`; `lastmod` reciente en sitemap | Shopify / sitemap |
| Catálogo parado | `updated_at` más reciente con >6 meses; mucho stock `available:false` | `products.json` |
| Tienda nueva | Producto más antiguo reciente; org de GitHub con `created_at` reciente | `products.json`, GitHub |
| Tienda cerrada | `myshopify.com` 404 o `/password`; dominio que no responde (`home: 0`) | GET a la home |
| Tamaño | `published_products_count`, `X-WP-Total`, seguidores de IG | `meta.json`, WC, Instagram |
| Sin email marketing | Sin `klaviyo/omnisend/mailchimp`; sin `mailin` en WP | Home + `/wp-json/` |

## 6. Trampas (todas vividas hoy)

1. **Tranco: finales de línea CRLF.** Cada dominio acaba en `\r`; sin quitarlo, `grep '\.es$'` falla y los GET salen con `home: 0` (dominio inválido). Hacer `strip()`.
2. **Tranco `/top-1m.csv.zip`** devolvió 23 bytes que no eran un zip; el enlace bueno es `/download/<list_id>/1000000` (CSV plano) con el `list_id` de la API `/api/lists/date/latest`.
3. **Mucho ruido en `.es`**: Administración, universidades, medios y porno (`xnxx.es`) entre los primeros rangos. Filtrar listas negras y exigir señal de tienda.
4. **Huella Magento falsa**: `mage/` coincide con `image/`. Usar `Magento_` y `/static/version`.
5. **Huellas WooCommerce/PrestaShop por palabra** dan falsos positivos; confirmar con endpoint (`/wc/store/products`) o con objeto JS.
6. **Shopify redirige dominios** (`marca-shop.com` → `marca.com`): seguir redirecciones (`-L`) y usar el dominio final; si no, `products.json` falla con JSON vacío.
7. **429 `local_rate_limited`** en `products.json` de Shopify tras pocas peticiones. Espaciar, una página por tienda, `meta.json` primero.
8. **`x-shopid` no aparece** en las tiendas probadas; la huella fiable es `powered-by: Shopify` y `cdn.shopify.com`.
9. **Instagram devuelve 200 aunque el perfil no exista**: validar con el contenido del `og:description`.
10. **Buscadores con `curl`**: DuckDuckGo (captcha), Google (JS), Bing (ignora `site:`). Usar la herramienta de búsqueda web del agente.
11. **Homónimos**: «Valencia» ↔ Venezuela; «Córdoba» ↔ Argentina. Añadir «España».
12. **GitHub sin token: 60 peticiones/hora**; cachear y degradar con aviso.
13. **Cloudflare «Just a moment...»** en Malt, Workana, Sortlist, Clutch, Dealroom app y Beacons: no insistir ni intentar saltarlo (es un control anti-bots; no se evade).
14. **Datos personales**: en negocios unipersonales y autónomos, el email y el teléfono pueden ser personales. Aplicar RGPD/LSSI (interés legítimo, identificación, baja) antes de cualquier contacto; cazaleads **no envía nada sola**.
15. **Resultados de búsqueda desactualizados**: los snippets pueden llevar meses de retraso; verificar el dato en la fuente antes de usarlo.

## 7. Qué queda por hacer (sin comprobar)

- Formato real de perfil de Trusted Shops y búsqueda por categoría.
- Listados de aceleradoras y startups.es con navegador.
- Huella contrastada de Wix y Squarespace en tienda real.
- Comportamiento de Shopify para tienda pausada (402/423) y con contraseña (`/password`).
- Lectura de la web de un producto de Product Hunt por GET para sacar la web de la empresa.
- Tasa real de acierto de la huella sobre una muestra mayor (hoy ~65 dominios).
