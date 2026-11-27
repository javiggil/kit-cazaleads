---
titulo: Fuentes y técnicas para encontrar al decisor y su contacto directo (sin proveedores de pago)
fecha: 2026-11-22
---

# Fuentes de decisor y contacto directo para cazaleads

> Qué se puede sacar de una web y de registros públicos para llegar al dueño/decisor de un negocio (sobre todo España) sin pagar, cómo deducir y verificar un email sin enviar nada, cómo clasificar un teléfono y qué aportan Hunter, Apollo, Snov, Dropcontact, Prospeo y People Data Labs en plan gratis. Probado el 2026-11-22 desde un Mac en red doméstica española.

## Cómo leer esta ficha

Estados de la prueba (los cuatro del encargo, más uno):

- **funciona-sin-clave**: lo probé hoy con `curl`/Python estándar y devolvió datos útiles.
- **necesita-navegador**: la respuesta HTTP plana no sirve (JS, captcha, muro anti-bot) pero un navegador real sí podría.
- **necesita-clave**: respondió pidiendo clave/token (probé sin clave y vi el error literal).
- **bloqueada**: no se puede (403/Cloudflare/sin servicio/prohibida por condiciones).
- **sin comprobar**: no lo probé hoy; lo marco así y no lo afirmo.

Regla de la ficha: los ejemplos de respuesta están recortados y no llevan datos personales. Los únicos datos reales que aparecen son de una empresa grande (CIF y direcciones corporativas, que son públicos por ley) usada como caso de prueba. Los perfiles de LinkedIn que devolvió la búsqueda no se copian.

## Resumen en una pantalla

- Lo mejor sin pagar es la **web del propio negocio**: aviso legal / política de privacidad (razón social, CIF, domicilio, email), JSON-LD, `mailto:`, `tel:`, `wa.me`, enlaces sociales. LSSI art. 10 obliga a publicar esos datos a los prestadores de servicios de la sociedad de la información en España; cuando la web los publica, salen casi gratis.
- El **decisor con nombre** casi nunca está en la web de una pyme. Se saca de (1) BORME (administradores, gratis, API del BOE), (2) buscador `site:linkedin.com/in`, (3) página de equipo, (4) redes sociales de empresa.
- **Verificar email sin enviar**: sintaxis + MX (DNS) + lista de dominios desechables + marcar genéricos (`info@`) funciona al 100% con librería estándar y `dig`. La comprobación SMTP (`RCPT TO`) **hoy sí conectó desde esta red doméstica** (puerto 25 abierto a Gmail y respuesta 550 para un buzón inexistente), pero no es portable: en muchas redes domésticas y de operadora está bloqueado, y los servidores catch-all o con greylisting dan falsos positivos. Debe ser opcional y con degradación a «sin comprobar».
- **Teléfono**: móvil vs fijo se resuelve por prefijo, sin librería (reglas más abajo). Que un número tenga WhatsApp Business solo se detecta de forma legítima viendo un enlace `wa.me/…` o `api.whatsapp.com/send?phone=…` en la web/redes del negocio. No hay API pública gratuita y legítima para «¿tiene WhatsApp?».
- **Cascada con clave**: Hunter (50 créditos/mes gratis, API disponible), Snov (50/mes, sin API en gratis), Apollo (gratis con créditos limitados, API poco clara), Prospeo (~75-100/mes según fuente, sin confirmar en la página oficial), PDL (100/mes, pero con contactos ofuscados en gratis), Dropcontact (sin plan gratis, 50 créditos de prueba). Entran solo como extra opcional.

## Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba (2026-11-22) | Condiciones de uso |
|---|---|---|---|---|---|
| Aviso legal / privacidad de la web | ES (LSSI art. 10) | Razón social, CIF/NIF, domicilio, email, a veces teléfono, datos del Registro Mercantil, DPO | Gratis | funciona-sin-clave (CIF y emails de DPO extraídos de una política de privacidad real) | Datos que la empresa publica por ley; respetar robots.txt y ritmo educado |
| Página de equipo / contacto / «sobre nosotros» | Global | Nombres y cargos, formularios, emails directos | Gratis | funciona-sin-clave si la web es HTML; necesita-navegador si es SPA (Mercadona devolvió 2,6 KB de cascarón JS) | Datos personales de personas físicas: RGPD (interés legítimo B2B, ver trampas) |
| JSON-LD schema.org | Global | `Organization`/`LocalBusiness`: nombre, dirección, `sameAs` (redes), a veces `telephone`, `email`, `founder` | Gratis | funciona-sin-clave (1 bloque `Organization` con dirección y `sameAs` en casadellibro.com) | Datos publicados para buscadores |
| Enlaces `mailto:` / `tel:` / `wa.me` | Global | Email, teléfono, WhatsApp declarado | Gratis | funciona-sin-clave (extracción OK; en el sitio de prueba no había `wa.me`) | Publicados por el negocio |
| Perfiles sociales enlazados (Facebook/Instagram/LinkedIn/X) | Global | Nombre del perfil, bio con teléfono/email/WhatsApp, enlace a web | Gratis | funciona-sin-clave solo para localizar el enlace; el contenido necesita-navegador/login | Condiciones de cada red: no scrapear tras login |
| RDAP (`rdap.verisign.com`, `rdap.org`) | Global (.com/.net…) | Registrador, fechas, estado; contacto casi siempre redactado | Gratis | funciona-sin-clave para .com (JSON); **.es no está en el bootstrap IANA** y `rdap.org` devuelve 404 para `.es` | Uso razonable |
| WHOIS puerto 43 (`whois.nic.es`) | ES | Prácticamente nada (RGPD) | Gratis | bloqueada (timeout desde esta red) y sin valor útil | — |
| security.txt / humans.txt | Global | Contacto técnico (security.txt), créditos del equipo (humans.txt) | Gratis | funciona-sin-clave técnicamente, pero el sitio de prueba devolvió la home como 200 en ambos (soft-404); hay que validar el contenido | Publicados voluntariamente; casi nadie pyme los tiene |
| robots.txt + sitemap.xml | Global | Lista de URLs (`/contacto`, `/equipo`, `/aviso-legal`) sin adivinar rutas | Gratis | funciona-sin-clave (robots.txt apunta a `sitemap-index.xml`) | Respetar `Disallow` |
| PDFs de la web (condiciones, catálogos, facturas-modelo) | ES | CIF, emails, nombres en pie de página | Gratis | sin comprobar | Datos públicos de la web |
| BORME (API datos abiertos del BOE) | ES | Altas, ceses, nombramientos de administradores, apoderados, domicilio, objeto social por empresa | Gratis | funciona-sin-clave (`/datosabiertos/api/borme/sumario/{AAAAMMDD}` y XML por ítem) | Reutilización de información del sector público (BOE); datos personales de administradores: RGPD |
| LibreBORME | ES | BORME ya indexado por empresa/persona | Gratis | bloqueada (Cloudflare «Just a moment» a `curl`); necesita-navegador | Web de terceros, sin garantías |
| OpenCorporates API | Global | Empresas y cargos por jurisdicción | Clave obligatoria | necesita-clave (`401 Invalid Api Token`) | Plan abierto solo para proyectos open data |
| Registro Mercantil Central / Registradores, Axesor, Einforma, Infocif, Empresite | ES | Administradores, cuentas, CNAE | Pago por nota; webs con resumen gratis | sin comprobar (no se probó; muchos requieren captcha o pago) | Condiciones propias; suelen prohibir scraping |
| LinkedIn vía buscador `site:linkedin.com/in` | Global | Nombre, cargo, empresa, ciudad del decisor (snippet) | Gratis | funciona-sin-clave con `WebSearch` (20 resultados de `es.linkedin.com/in/…`); **curl directo a Bing/DDG/Google**: bloqueada o sin resultados | Condiciones de LinkedIn prohíben scrapear LinkedIn; usar solo el snippet del buscador |
| Instagram / Facebook de empresa | Global | Bio con teléfono, email, botón WhatsApp, dirección | Gratis | necesita-navegador (login/JS) | Condiciones de Meta |
| Ficha de Google Business (Maps) | Global | Teléfono, web, horario, categoría; rara vez el dueño | Places API: de pago con clave; Maps web: gratis | necesita-clave (Places API `REQUEST_DENIED`); web de Maps necesita-navegador | Condiciones de Google Maps Platform |
| Lista de dominios desechables | Global | ~10 455 dominios a filtrar | Gratis | funciona-sin-clave (descarga de 10 455 líneas) | Licencia del repo (`disposable-email-domains`) |
| DNS MX (`dig`, DoH Cloudflare) | Global | Servidor de correo del dominio | Gratis | funciona-sin-clave | — |
| SMTP `RCPT TO` (puerto 25) | Global | ¿Existe el buzón? | Gratis | funciona-sin-clave **solo en esta red**; en otras, bloqueada | Etiqueta; algunos proveedores lo penalizan; ver trampas |
| Hunter | Global | Emails por dominio, verificación | 50 créditos/mes gratis | necesita-clave (`401 authentication_failed`) | API con clave |
| Apollo | Global | Contactos B2B, enriquecimiento | Plan gratis con créditos limitados | necesita-clave (`422 Not allowed` sin clave) | Términos de Apollo |
| Snov | Global | Emails, verificación, secuencias | 50 créditos/mes | necesita-clave (API no incluida en gratis) | Términos de Snov |
| Dropcontact | UE | Enriquecimiento y email verificado, GDPR | Sin plan gratis (50 créditos de prueba) | sin comprobar | Términos de Dropcontact |
| Prospeo | Global | Email/móvil por LinkedIn o dominio | ~75-100 créditos/mes gratis (sin confirmar oficial) | necesita-clave (`401 INVALID_API_KEY`) | Términos de Prospeo |
| People Data Labs | Global | Enriquecimiento de personas y empresas | 100 créditos/mes gratis con contacto ofuscado | necesita-clave (`401 missing api key`) | Términos de PDL |

---

# Detalle por fuente

## 1. Aviso legal y política de privacidad (la mejor fuente para razón social y CIF)

**Base legal.** LSSI (Ley 34/2002) art. 10.1 obliga al prestador de servicios de la sociedad de la información a mostrar de forma permanente, fácil, directa y gratuita: denominación social, NIF, domicilio, **email y otro medio de contacto directo** (teléfono o formulario), datos de inscripción en el Registro Mercantil (si aplica), y colegiación/autorizaciones si procede. El RGPD art. 13 añade en la política de privacidad la identidad y contacto del responsable y, si existe, del DPO. En la práctica: casi toda web comercial española trae razón social + CIF + email en `/aviso-legal`, `/politica-de-privacidad`, `/privacidad` o al pie.

**Cómo localizarlo sin adivinar.** (1) Buscar en la home los `href` que contengan `aviso-legal|legal|privacidad|condiciones|contacto`. (2) Mirar el sitemap (`robots.txt` → `Sitemap:`). (3) Probar rutas típicas: `/aviso-legal`, `/aviso-legal/`, `/legal`, `/politica-de-privacidad`, `/privacidad`, `/contacto`, `/ayuda/politica_de_privacidad`.

**Consulta que funcionó (política de privacidad de una gran empresa de venta de libros):**

```
curl -sL -m 20 -A "Mozilla/5.0 (compatible; cazaleads-research/0.1)" \
  https://www.casadellibro.com/ayuda/politica_de_privacidad -o pp.html   # 200, 485 KB
```

Extracción con Python estándar (quitar `<script>/<style>`, quitar tags, `html.unescape`, colapsar espacios) y estas expresiones:

```python
import re
RX_CIF   = r'(?:CIF|NIF)[^.]{0,80}'                       # «CIF A-59913509 (en adelante …»
RX_MAIL  = r'[\w.%+-]+@[\w-]+(?:\.[\w-]+)+'
RX_REG   = r'Registro Mercantil[^.]{0,120}'
RX_DOM   = r'domicilio[^.]{0,100}'
# Formato de CIF/NIF español para validar candidatos:
RX_CIF_STRICT = r'\b[ABCDEFGHJNPQRSUVW][- ]?\d{7}[- ]?[0-9A-J]\b'
```

**Respuesta recortada:**

```
CIF A-59913509 (en adelante, "<Empresa>") será la responsable de los datos per…
dpo@<grupo>.es
protecciondedatos@<empresa>.com
atencionalcliente4@<empresa>.com
```

**Qué da:** razón social, CIF (la letra inicial indica forma jurídica: A = SA, B = SL, F = cooperativa, G = asociación/fundación, J = sociedad civil, etc.; las personas físicas usan NIF tipo `12345678Z`), emails de contacto/DPO/atención al cliente.

**Trampas.** Las páginas legales suelen ser enormes (485 KB aquí) por plantillas incrustadas: no pasarlas enteras a un LLM; extraer con regex y pasar solo las frases con CIF/email. A veces el aviso legal cita a otra sociedad del grupo (matriz o titular del dominio): quedarse con la que aparece junto a «titular de este sitio web». El email de DPO es de protección de datos, no de ventas; marcarlo como `rol=dpo` y no usarlo para prospección comercial. Si la web usa un gestor de cookies, el texto legal puede cargarse por JS (necesita-navegador).

**Veredicto:** conector en código (alto valor, coste ~0).

## 2. Páginas de equipo, contacto y «sobre nosotros»

**Dónde:** rutas `/equipo`, `/nosotros`, `/quienes-somos`, `/about`, `/team`, `/contacto`, `/contact`, `/staff`, `/el-equipo`. Se encuentran mejor por el sitemap o por el menú de la home.

**Qué da:** nombres y cargos, fotos con pie, emails directos con nombre (`nombre@dominio`), enlace a LinkedIn de cada persona (la mejor pista para el decisor).

**Extraer:** `href` de `mailto:`, bloques con `<h2|h3|h4>` seguidos de cargo (`gerente|director|CEO|fundador|propietario|dueño|responsable|jefe de …`) y enlaces `linkedin.com/in/…`.

**Prueba:** la home de Mercadona devolvió un cascarón de 2 613 bytes sin contenido (SPA): **necesita-navegador**. Decathlon y El Corte Inglés devolvieron **403** al user-agent de `curl` (muro anti-bot): **bloqueada** sin navegador real. Casa del Libro respondió 200 (911 KB) pero sin `mailto:` en la home. Conclusión: ~mitad de las webs grandes no son legibles con HTTP plano; las pymes con WordPress/Wix/Shopify casi siempre sí.

**Trampas:** páginas de equipo con nombre propio son datos personales (ver «Condiciones legales»). Si la web dice «equipo» pero solo son fotos sin texto, no hay dato.

**Veredicto:** conector en código (HTML plano) y receta con navegador para SPAs.

## 3. JSON-LD / schema.org

**Qué buscar:** `<script type="application/ld+json">` con `@type` = `Organization`, `LocalBusiness` (o subtipos `Restaurant`, `Dentist`, `Store`…), `Person`, `WebSite`. Campos útiles: `name`, `legalName`, `taxID`/`vatID`, `address`, `telephone`, `email`, `founder`, `employee`, `contactPoint` (`contactType`, `telephone`, `email`), `sameAs` (lista de redes), `openingHours`.

**Consulta (Python estándar):**

```python
import re, json
for m in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', html, re.S):
    data = json.loads(m)          # puede ser dict, lista o llevar @graph
```

**Respuesta real recortada (casadellibro.com):**

```json
[{"@context":"http://schema.org","@type":"Organization","name":"Casa del Libro",
  "url":"https://www.casadellibro.com",
  "address":{"@type":"PostalAddress","streetAddress":"Calle …, 17","addressLocality":"Madrid",
             "postalCode":"28027","addressCountry":"ES"},
  "sameAs":["https://www.facebook.com/casadellibro/","https://www.instagram.com/casadellibro/", "…"]}]
```

**Trampas:** muchos bloques están mal formados (comas finales, saltos de línea) y `json.loads` falla: envolver en `try` y reintentar limpiando. Hay que aplanar `@graph`. Los campos `telephone`/`email` están en una minoría de webs; en cambio `sameAs` es muy habitual y lleva directo a las redes. También existen microdatos (`itemprop`) y RDFa, no probados («sin comprobar»).

**Veredicto:** conector en código.

## 4. Enlaces `mailto:`, `tel:`, `wa.me`

**Consulta:**

```python
re.findall(r'href="mailto:([^"?]+)', html)
re.findall(r'href="tel:([^"]+)', html)
re.findall(r'(?:wa\.me/|api\.whatsapp\.com/send\?phone=|whatsapp://send\?phone=)(\+?\d+)', html)
re.findall(r'href="(https?://[^"]*(?:facebook|instagram|linkedin|twitter|x|tiktok|youtube)\.com/[^"]*)"', html)
```

**Prueba:** sobre casadellibro.com, `wa.me` y `tel:` no aparecieron en la home; sí los enlaces sociales (`facebook.com/casadellibro`, `instagram.com/casadellibro/?hl=es`, `twitter.com/casadellibro`). Eso es normal: los comercios locales sí suelen tener botón flotante de WhatsApp (plugins tipo «Click to Chat» que renderizan por JS: puede requerir navegador) y `tel:`.

**Trampas:** los emails en la web suelen ofuscarse (`nombre [arroba] dominio`, entidades HTML `&#64;`, Cloudflare Email Protection con `data-cfemail`, que se decodifica con un XOR simple, sin comprobar aquí). Descartar `wixpress.com`, `sentry.io`, `example.com`, imágenes `@2x.png` que casan con la regex de email.

**Veredicto:** conector en código; WhatsApp: ver sección de teléfono.

## 5. Perfiles sociales enlazados e Instagram/Facebook de empresa

**Cómo:** partir de los `sameAs`/enlaces del pie. De Instagram/Facebook interesan la **bio** (teléfono, email, botón «WhatsApp», web) y la sección «Información» de Facebook (teléfono, dirección, horario).

**Estado:** **necesita-navegador** (login o muro de consentimiento desde HTTP plano; sin comprobar el HTML anónimo de cada red hoy). Receta: abrir la URL con el navegador de la persona usuaria con su sesión, leer texto visible, no automatizar acciones de escritura.

**Trampas:** las condiciones de Meta y LinkedIn prohíben scraping automatizado; la receta debe ser lectura asistida y a baja velocidad, nunca bucles masivos. Que haya un botón de WhatsApp en Instagram es la mejor señal legítima de WhatsApp Business.

**Veredicto:** receta con navegador (no conector).

## 6. RDAP / WHOIS

**RDAP:** funciona para gTLD. Consulta:

```
curl -sL https://rdap.verisign.com/com/v1/domain/google.com
```

Respuesta recortada: `{"objectClassName":"domain","handle":"2138514_DOMAIN_COM-VRSN","ldhName":"GOOGLE.COM","links":[…],"status":["client delete prohibited", …]}`. El campo `entities` trae registrador y, casi siempre, contacto **redactado**.

**.es:** el bootstrap IANA (`https://data.iana.org/rdap/dns.json`) **no contiene `.es`**; `https://rdap.org/domain/mercadona.es` devolvió 404 y `rdap.nic.es` no respondió. WHOIS por puerto 43 (`whois.nic.es`): timeout. Desde mayo de 2018 (RGPD) el WHOIS de `.es` oculta el titular de personas físicas, y en la práctica el dato es inútil para prospección.

**Qué sí sirve:** edad del dominio y registrador como señal (no como contacto), y NS/MX para saber si usan Google Workspace/Microsoft 365 (ver verificación de email).

**Veredicto:** descartar como fuente de contacto; mantener RDAP solo si hace falta la fecha de creación (conector opcional trivial).

## 7. security.txt, humans.txt, robots.txt, sitemap

- `/.well-known/security.txt` (RFC 9116) y `/security.txt`: campo `Contact:` con email o URL; casi exclusivo de empresas tech.
- `/humans.txt`: créditos del equipo; muy raro en pymes.
- `/robots.txt`: da `Sitemap:` y rutas prohibidas; **leerlo siempre** y respetarlo.
- `/sitemap.xml` o el indicado en robots: URLs de `/contacto`, `/equipo`, `/aviso-legal`.

**Prueba:** en casadellibro.com `/security.txt`-equivalentes y `/humans.txt` devolvieron la **home con 200** (soft-404, el servidor no devuelve 404 real); `robots.txt` sí era real y daba `Sitemap: https://www.casadellibro.com/sitemap-index.xml`.

**Trampa clave:** validar que el contenido empieza por `Contact:` o similar y que el `Content-Type` es `text/plain`, no tragarse un HTML 200.

**Veredicto:** robots+sitemap, conector en código (para encontrar páginas); security/humans.txt, comprobación barata opcional.

## 8. PDFs

Condiciones de venta, catálogos y ofertas en PDF traen CIF y emails en pie de página. Localizar con `site:dominio.com filetype:pdf contacto` en el buscador. Extraer texto con `pdftotext` si existe en el sistema; sin librería externa no hay extractor estándar en Python, así que es **sin comprobar** y mejor tratarlo como receta opcional.

## 9. Administradores en registros mercantiles gratuitos (BORME)

**El BORME es la única fuente gratuita y oficial con nombre de administradores.** El BOE ofrece API de datos abiertos.

**Consultas que funcionaron:**

```
# Sumario de un día (JSON)
curl -s -H "Accept: application/json" \
  "https://www.boe.es/datosabiertos/api/borme/sumario/20261120"

# Texto de una provincia/día (XML)
curl -s "https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-223-01"
```

**Respuesta recortada del sumario:**

```json
{"status":{"code":"200","text":"ok"},
 "data":{"sumario":{"metadatos":{"publicacion":"BORME","fecha_publicacion":"20261120"},
  "diario":[{"numero":"223","seccion":[{"codigo":"A","nombre":"SECCIÓN PRIMERA. Empresarios. Actos inscritos",
   "item":[{"identificador":"BORME-A-2026-223-01","titulo":"ARABA/ÁLAVA",
            "url_xml":"https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-223-01"}]}]}]}}}
```

**Respuesta recortada del XML (una provincia):**

```xml
<p class="articulo">523471 - <RAZON SOCIAL>, SOCIEDAD LIMITADA.</p>
<p class="parrafo">Constitución. Comienzo de operaciones: 29.10.26. Objeto social: … Código C.N.A.E 70.20 …
  Domicilio: C/ … Capital: … Nombramientos. Adm. Unico: <NOMBRE> … Datos registrales. S 8 , H VI …</p>
```

Los párrafos incluyen «Constitución», «Nombramientos» (Adm. Único, Adm. Solid., Apoderado, Consejero), «Ceses/Dimisiones», «Datos registrales», «Domicilio», «Objeto social», «CNAE».

**Límites importantes.**
- La API **no tiene búsqueda por nombre de empresa**: solo sumario por día y documento por identificador. Para localizar una empresa concreta hay que recorrer días/provincias o usar un índice propio. Estrategia viable: **descargar el BORME diario (un solo GET por día, ~50 provincias), indexar razón social → administradores en un SQLite local** (cero dependencias) y consultarlo por razón social (sacada del aviso legal). Es una receta de construcción incremental: empieza vacía y se llena hacia delante; el histórico se puede cargar días atrás con pausa.
- Solo informa de **actos nuevos** (nombramientos al constituir o cambiar), no de la foto actual completa; para una empresa antigua puede no haber un acto reciente.
- Cubre sociedades mercantiles; el **autónomo (persona física) no sale** en el BORME de empresarios societarios (no inscrito, o sale solo si es empresario individual inscrito).
- Datos personales de administradores: ver condiciones legales.

**LibreBORME** (`libreborme.net`, índice por empresa/persona) devolvió la página «Just a moment» de Cloudflare a `curl` → **bloqueada** sin navegador. **OpenCorporates**: `401 Invalid Api Token` → **necesita-clave**. Registradores (nota simple, pago), Einforma/Axesor/Infocif/Empresite: **sin comprobar** hoy y con condiciones que en general prohíben scraping.

**Veredicto:** conector en código «BORME → SQLite → administradores por razón social». Es la pieza diferencial para España.

## 10. LinkedIn vía buscador (`site:linkedin.com/in`)

**Consulta exacta que funcionó** (con la herramienta de búsqueda web del agente):

```
site:linkedin.com/in gerente librería Madrid
```

Devolvió 20 URLs de perfiles `https://es.linkedin.com/in/<slug>` mezcladas con 3 páginas de directorios de librerías de la Comunidad de Madrid. Ningún snippet mostraba claramente «gerente de librería»: **la precisión de la búsqueda genérica es baja**; mejora mucho cuando se incluye la **razón social o el nombre comercial exacto** y el cargo:

```
site:linkedin.com/in "<Nombre comercial>" (gerente OR propietario OR fundador OR director OR CEO OR "administrador")
site:linkedin.com/in "<Razón social S.L.>"
```

**Peticiones directas con `curl`** (todas probadas hoy):

| Motor | Resultado |
|---|---|
| `html.duckduckgo.com/html/?q=…` | 403 («Error getting results») |
| `lite.duckduckgo.com/lite/` (POST) | 202 con página de verificación anti-bot (`anomaly`) |
| `bing.com/search?q=…` (user-agent de Chrome) | 200 pero sin resultados reales; devuelve google.com/ipv4.google.com como falsos resultados |
| `google.com/search?q=…` | 200 con `enablejs` (requiere JS) |

→ **Los buscadores no se pueden usar con HTTP plano**. Se usa la herramienta de búsqueda web del propio agente (en Claude Code: `WebSearch`) o un navegador. En un producto «cero dependencias» esto es una receta del agente, no un conector Python.

**Trampas:** los snippets traen nombre + titular + ciudad y no email; hay muchos homónimos; el perfil puede estar desactualizado. LinkedIn prohíbe scrapear sus páginas: usar solo el snippet y un enlace que revisa la persona humana.

**Veredicto:** receta del agente con búsqueda web; no conector.

## 11. Ficha de Google Business (Maps)

- **Places API** (`maps.googleapis.com/maps/api/place/textsearch/json?query=…`): respondió `REQUEST_DENIED` («You must use an API key…») → **necesita-clave** (de pago por uso, con crédito mensual gratuito según plan, sin comprobar cifras hoy).
- **Web de Maps**: devuelve teléfono, web, horario y categoría, pero el dueño casi nunca. **Necesita navegador**; las condiciones de Google prohíben scraping masivo.
- La relación con otros repos ya investigados está en `repo-google-maps-scraper.md`.

**Trampa:** el teléfono de Maps suele ser el del negocio (fijo o móvil indistinto), no el del decisor.

**Veredicto:** receta con navegador; Places API como conector opcional con clave propia.

---

# Patrones de email corporativo y verificación sin enviar

## Qué probar, en qué orden

Cuando solo hay nombre + dominio. Orden por frecuencia en pymes y empresas españolas (frecuencia estimada por experiencia general del sector, **sin comprobar con datos hoy**):

1. `nombre@dominio` (pymes: muy habitual)
2. `nombre.apellido@dominio`
3. `inicialapellido@dominio` (ej. `jperez@`)
4. `nombreapellido@dominio`
5. `n.apellido@dominio`
6. `apellido@dominio`
7. `nombre_apellido@dominio`, `nombre-apellido@dominio`
8. `apellido.nombre@dominio`, `apellidonombre@dominio`

Para el nombre: sin tildes ni eñes (`ñ→n`), minúsculas, solo el primer apellido (en España hay dos); probar con el primero y, si hay `-`, ambos. Si en la propia web aparece **un** email con nombre real (`maria.garcia@…`), **inferir el patrón de la empresa de ese ejemplo y no probar los demás** (es la señal más fuerte y gratuita).

Genéricos a buscar siempre antes de deducir: `info@`, `contacto@`, `hola@`, `administracion@`, `ventas@`, `comercial@`, `reservas@`, `hello@`, `office@`, `gerencia@`, `direccion@`. Las pymes pequeñas casi nunca tienen emails con nombre; en ellas el genérico + WhatsApp/teléfono es el canal real.

## Verificación sin enviar (todo con Python estándar o `dig`)

Capas, de barata a cara; cada una devuelve un veredicto con su nivel de confianza.

1. **Sintaxis** (regex pragmática, no la RFC completa): `^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$`, parte local ≤ 64, total ≤ 254, sin `..`.
2. **Dominio desechable:** descargar una vez `disposable_email_blocklist.conf` (probado hoy: 200, 10 455 líneas, un dominio por línea) y comparar el dominio, incluidos subdominios.
3. **Genérico / de rol:** lista corta (`info, contacto, admin, ventas, soporte, hola, noreply, no-reply, postmaster, abuse, dpo, privacidad`…). No es «inválido»: es de **baja probabilidad de decisor** y de **alta de entrega**.
4. **MX por DNS:**
   - Con `dig`: `dig +short MX casadellibro.com` → `10 poster1i.iberlayer.com.` … (probado).
   - Sin `dig` (portable): DNS sobre HTTPS con `urllib`:

```
curl -s -H "accept: application/dns-json" "https://cloudflare-dns.com/dns-query?name=casadellibro.com&type=MX"
→ {"Status":0,…,"Answer":[{"name":"casadellibro.com","type":15,"TTL":100,"data":"10 poster1i.iberlayer.com."}, …]}
```

   `Status:3` = NXDOMAIN (dominio no existe). Sin `Answer` pero `Status:0`: usar el registro A como MX implícito (RFC 5321); muchos validadores lo descartan.
   - Con la librería estándar pura no hay resolvedor de MX: o se invoca `nslookup -type=MX` / `dig` por `subprocess` o se usa DoH (recomendado: funciona en Windows, Mac y Linux).
   - Útil: el MX delata proveedor (`aspmx.l.google.com` = Google Workspace; `*.mail.protection.outlook.com` = Microsoft 365; `mx.*.ovh`/`iberlayer`…) y los `TXT` SPF dan pista de si el dominio envía correo.
5. **Comprobación SMTP (`RCPT TO`) sin enviar el mensaje:** conectar al MX, `HELO`, `MAIL FROM`, `RCPT TO:<buzon>`, y cerrar sin `DATA`. **Probado hoy** (con un buzón inexistente que inventé en Gmail):

```python
import smtplib
s = smtplib.SMTP(timeout=10); s.connect("gmail-smtp-in.l.google.com", 25)
s.helo("example.org"); s.mail("probe@example.org")
print(s.rcpt("zz-no-existe-9f8e7d6c@gmail.com"))   # (550, b"5.1.1 The email account … does not exist …")
s.quit()
```

   El banner `220 mx.google.com ESMTP` también llegó, así que **el puerto 25 saliente está abierto en esta red**.

## La realidad del puerto 25 y de los falsos resultados

- **Puerto 25 saliente bloqueado:** es habitual en redes domésticas y de operadora (precisamente para frenar spam), en la mayoría de nubes (AWS, GCP, Azure, DigitalOcean lo restringen por defecto) y en muchos Wi-Fi públicos. Hoy no lo estaba aquí, pero **el producto no puede asumirlo**: hacer una prueba de conexión de 3-5 s al MX y, si hay timeout, degradar a «MX válido, buzón sin comprobar».
- **Catch-all (aceptar todo):** muchos dominios responden `250 OK` a cualquier destinatario y luego rebotan o descartan. Detección: probar además un buzón evidentemente aleatorio (`zz-<hex>@dominio`); si también da 250, el dominio es **catch-all** y el resultado para la dirección real pasa a «desconocido», no «válido».
- **Falsos positivos/negativos:** Microsoft 365 y otros devuelven 250 a todo o bloquean; Gmail da 550 reales (como se vio) pero puede bloquear tu IP si abusas; greylisting devuelve 4xx temporal; Yahoo/iCloud no permiten verificar.
- **Reputación de IP:** sondas masivas desde una IP doméstica acaban en listas de bloqueo (afecta también al correo normal de la persona usuaria). Hacerlo con límite muy bajo (decenas, no miles), con pausa y **solo si la persona lo activa**.
- **Dar la etiqueta, no el booleano:** `valido-smtp | probable (MX ok, patrón de la web) | catch-all | rol-generico | desechable | sin-MX | sintaxis-invalida | sin-comprobar`.

**Veredicto:** sintaxis + desechables + rol + MX por DoH/`dig` = conector en código por defecto; SMTP `RCPT` = módulo opcional apagado por defecto, con prueba de puerto y límites.

---

# Teléfono: móvil vs fijo y WhatsApp

## España (+34): clasificar por prefijo (conocimiento de la normativa, sin comprobar hoy con consulta externa)

Números de 9 cifras tras quitar `+34`/`0034`/espacios:

| Empieza por | Tipo | Nota |
|---|---|---|
| `6` | Móvil | Casi cualquier `6xx` |
| `7` + `1`, `2`, `3`, `4` (`71x`–`74x`) | Móvil | Nueva numeración móvil |
| `7` + `0`, `5`–`9` | No geográfico (p. ej. `70x` personal, `75x`–`79x` reservado) | No tratar como móvil |
| `8` (no `80x`) | Fijo (geográfico, p. ej. `81x`, `82x`, `83x`, `84x`…) | Según provincia |
| `9` (no `90x`) | Fijo geográfico (`91` Madrid, `93` Barcelona, `96` Valencia, `95` Andalucía…) | Dato de provincia por el prefijo |
| `800`, `900` | Gratuito para quien llama | Atención al cliente; no es un decisor |
| `901`, `902`, `803`, `806`, `807` | Coste compartido / tarificación especial | **Descartar como contacto** |

Con ese mapa: móvil → WhatsApp es posible; fijo → llamada o visita; `800/900/90x/80x` → no usar. Para una pyme local, fijo + web con `wa.me` suele indicar que hay móvil de WhatsApp aparte.

## Otros países (prefijo internacional; reglas básicas, sin comprobar con consulta externa)

- **Portugal +351:** móviles `91`, `92`, `93`, `96`; fijos `2x`.
- **Francia +33:** móviles `6`, `7` (tras quitar el 0); fijos `1`–`5`.
- **Italia +39:** móviles empiezan por `3`; fijos por `0`.
- **Alemania +49:** móviles `15x`, `16x`, `17x`; fijos con código de área.
- **Reino Unido +44:** móviles `7xxx` (tras quitar el 0); fijos `1`/`2`.
- **México +52:** desde 2019 se marca igual móvil y fijo; no hay distinción fiable por número.
- **EE. UU./Canadá +1:** el código de área no distingue móvil de fijo.

Para producto plug and play: implementar **ES, PT, FR, IT, DE, UK** y para el resto devolver `desconocido` en lugar de inventar. La librería `phonenumbers` (puerto de libphonenumber de Google) lo hace bien pero es dependencia externa: queda como extra opcional, **sin comprobar aquí**.

## WhatsApp Business de forma legítima

- **Señal válida:** enlace `https://wa.me/34XXXXXXXXX` o `https://api.whatsapp.com/send?phone=34XXXXXXXXX` en la web, en el botón flotante, en la bio de Instagram/Facebook o en la ficha de Google. Que el negocio lo publique equivale a invitar al contacto por ese canal.
- **No hay API pública y gratuita** para «¿este número tiene WhatsApp?». Comprobarlo por métodos no oficiales (abrir `wa.me/<número>` y ver la reacción, o herramientas de verificación masiva) rompe las condiciones de WhatsApp y puede dar de baja el número de la persona usuaria: **descartado**.
- **Prueba hoy:** en la home del sitio de prueba no apareció ningún `wa.me` (esperable en una gran cadena). La regex de la sección 4 es la receta.
- **Trampa:** muchos botones de WhatsApp se inyectan por JS desde plugins; en WordPress suelen verse en el HTML (`href="https://wa.me/…"`), en otras plataformas solo con navegador.
- **Decisión de canal:** `wa.me` presente → WhatsApp primero; móvil sin `wa.me` → WhatsApp posible pero sin confirmar (mensaje corto, sin spam); solo fijo → llamada o visita.

---

# Cascada opcional con clave (qué da cada plan gratis hoy)

Datos leídos el 2026-11-22 en las páginas oficiales con `WebFetch` y, donde la oficial no daba la cifra, en reseñas de terceros (marcado como tal). Los precios cambian a menudo: **revisar antes de prometer nada al usuario**.

| Proveedor | Plan gratis | API en gratis | Planes de pago (orientativo) | Prueba sin clave hoy |
|---|---|---|---|---|
| **Hunter** | 50 créditos/mes (búsqueda de email = 1 crédito; verificación = 0,5), 1 cuenta de correo conectada | Sí, endpoint `api.hunter.io/v2/…` con `api_key` (sin comprobar si el gratis incluye todos los endpoints) | Starter 49 €/mes (34 € anual) 2 000 créditos; Growth 149 €/104 €, 10 000; Scale 299 €/209 €, 25 000 | `GET https://api.hunter.io/v2/domain-search?domain=example.com` → `401 {"errors":[{"id":"authentication_failed", …}]}` |
| **Apollo** | Plan gratis con créditos; las reseñas de terceros dicen ~75 créditos/mes (900/año), el teléfono cuesta ~8 créditos; la página oficial no da cifras | **Poco claro**: la FAQ oficial dice que la API es de planes Custom; otras fuentes citan acceso limitado en gratis. Sin confirmar | Basic ~49 $, Professional ~79 $, Organization ~119 $ por usuario/mes anual (terceros, sin confirmar) | `POST https://api.apollo.io/api/v1/mixed_people/api_search` → `422 {"error":"Not allowed"}` |
| **Snov.io** | 50 créditos/mes (renueva cada 30 días) | **No** (API y webhooks no incluidos en el gratis) | Starter 39 $/mes, Pro S 99 $, Pro M 189 $, Pro L 369 $, Ultra 738 $ (−25 % anual) | Sin comprobar (no hay API en gratis) |
| **Dropcontact** | **Sin plan gratis**; 50 créditos de prueba en Starter y Growth | API y MCP en Starter y Growth | Starter 79 €/mes, Growth 120 €/mes (−20 % anual). Declara procesado 100 % RGPD en servidores UE (afirmación del proveedor, no verificada) | Sin comprobar |
| **Prospeo** | Reseñas de terceros: 75 créditos de email/mes (+100 de extensión) o 100 en total; la página oficial no mostró las cifras al fetch | Contradictorio entre fuentes; sin confirmar | Starter 49 $, Growth 99 $, Pro 249 $ por usuario/mes (terceros, 25 % anual); email verificado 1 crédito, móvil 10 | `GET https://api.prospeo.io/account-information` → `400 {"error":true,"error_code":"INVALID_API_KEY"}` |
| **People Data Labs** | Hasta 100 créditos/mes; **los datos de contacto (email, teléfono, dirección) vienen ofuscados** en gratis | Sí, API de personas | Pro desde 98 $/mes por 350 créditos (−20 % anual); Enterprise a medida | `GET https://api.peopledatalabs.com/v5/person/enrich?company=example.com` → `401 "Your request is missing an api key."` |

**Cómo encajan en cazaleads:** una cascada con **parada en cuanto una fuente da un email verificado**, en este orden de coste/riesgo: (1) lo gratis de la web y BORME → (2) deducción de patrón + verificación → (3) Hunter (por dominio, 1 crédito) → (4) Snov/Prospeo/Apollo/Dropcontact según la clave que tenga la persona → (5) PDL solo para enriquecer empresa (sin contacto en gratis). El producto debe leer las claves de variables de entorno (`HUNTER_API_KEY`, etc.), no pedirlas en el chat, y **mostrar el gasto de créditos antes de ejecutar**. Los créditos gratis no justifican cobertura: 50 al mes alcanzan para ~50 negocios, no para una campaña.

**Trampas de la cascada:** los créditos se consumen aunque el resultado sea «no encontrado» en algunos proveedores (Dropcontact recredita los no encontrados); los planes gratis cambian cada pocos meses; varios proveedores prohíben en sus condiciones el uso de sus datos para volcarlos a otras bases; la exactitud declarada de los «emails verificados» es de marketing.

---

# Condiciones legales y de uso (resumen no vinculante)

Esto no es asesoramiento jurídico, solo los puntos que cazaleads debe respetar o avisar.

- **LSSI art. 21:** prohíbe comunicaciones comerciales por email/SMS no solicitadas ni autorizadas, también a empresas, salvo relación previa. Importante: cazaleads **no envía nada** y debe avisar de esto antes de que la persona usuaria escriba por email en frío; el canal «visita en la puerta» y «llamada» tienen otro régimen (la llamada comercial a empresas depende de listas de exclusión y consentimientos; en España existe la Lista Robinson, no comprobada aquí).
- **RGPD / LOPDGDD:** el email o nombre de una persona física es dato personal aunque sea de trabajo. La LOPDGDD art. 19 presume lícito (interés legítimo) tratar datos de contacto de personas físicas que presten servicios en una persona jurídica, y de empresarios individuales, si es solo para localizarlos profesionalmente. Hay que informar y permitir oposición: guardar la fuente y fecha de cada dato en la ficha del lead.
- **Web scraping:** respetar `robots.txt`, límite de ritmo, user-agent honesto; no usar contenido tras login; las condiciones de LinkedIn, Meta y Google prohíben el scraping automatizado.
- **BORME / BOE:** información pública reutilizable, pero con datos personales de administradores: tratarlos como cualquier dato de contacto profesional.

---

# Recomendación de integración

## Entran como conector en código (Python estándar, cero dependencias)

1. **Extractor de web del negocio:** home + rutas legales/contacto/equipo (descubiertas por enlaces y sitemap) → razón social, CIF/NIF (con validación de formato), emails (`mailto` + regex sobre texto, decodificando ofuscaciones comunes), teléfonos (`tel:` + regex), `wa.me`, enlaces sociales.
2. **JSON-LD** (con tolerancia a JSON roto y `@graph`).
3. **robots.txt + sitemap.xml** (respeto y descubrimiento).
4. **BORME → SQLite:** ingesta diaria del sumario y XML de la API del BOE; consulta por razón social → administradores, apoderados, domicilio, CNAE, fecha. Es la fuente propia más valiosa para España.
5. **Verificador de email por capas:** sintaxis, desechables (lista descargada y cacheada), rol/genérico, MX por DoH (Cloudflare) con `dig`/`nslookup` como alternativa local.
6. **Clasificador de teléfono:** ES, PT, FR, IT, DE, UK; resto `desconocido`; detección de `wa.me`.
7. **Generador de patrones de email** (ordenados) que **parte del patrón observado en la web** si existe.

## Entran como receta con navegador o búsqueda web del agente (no como código)

1. **Decisor por buscador:** consultas `site:linkedin.com/in "<nombre comercial>" (gerente OR propietario OR fundador…)` con la búsqueda web del agente; devolver nombre, cargo, enlace, para que una persona valide.
2. **Instagram/Facebook de empresa y ficha de Google:** leer bio/teléfono/botón WhatsApp con el navegador de la persona usuaria; sin login automatizado.
3. **SPAs y webs con muro anti-bot** (Mercadona, Decathlon, El Corte Inglés en la prueba).
4. **LibreBORME** como apoyo manual cuando el índice local no tenga la empresa.
5. **PDFs** y **Registro Mercantil / Einforma / Infocif** como consulta puntual asistida.

## Opcionales con clave (módulo apagado por defecto)

- Cascada Hunter → Snov/Prospeo/Apollo/Dropcontact → PDL, con gasto de créditos mostrado antes.
- Places API de Google.
- SMTP `RCPT TO` (sin clave, pero con límite y permiso explícito).
- `phonenumbers` si la persona ya lo tiene instalado.

## Se descartan

- **WHOIS/RDAP como fuente de contacto** (redactado; `.es` sin RDAP útil).
- **Scraping masivo de LinkedIn/Instagram/Facebook** y verificación masiva de WhatsApp por métodos no oficiales.
- **Peticiones `curl` a buscadores** (Google/Bing/DDG): bloqueadas o sin resultados reales.
- **Números `80x/90x/800/900`** como canal de contacto.
- **Adivinar el email enviando correos de prueba.**

---

# Trampas (lista corta para no olvidarlas)

1. 200 no significa que exista: soft-404 en `humans.txt`/`security.txt`. Validar contenido.
2. SPA con 2-3 KB de HTML: no hay datos, hay que usar navegador; no reintentar a ciegas.
3. 403 en grandes cadenas (Decathlon, El Corte Inglés): anti-bot por user-agent/TLS; no insistir.
4. El aviso legal puede nombrar a la **matriz** o a la sociedad titular del dominio, no al establecimiento local.
5. Los emails de DPO, atención al cliente y soporte no son emails de decisor.
6. Un MX válido no prueba que el buzón exista; un 250 en `RCPT` no prueba nada si el dominio es catch-all.
7. Puerto 25: hoy abierto, mañana bloqueado en otra red. Probar y degradar.
8. La API de BORME no busca por nombre y solo da actos recientes: se construye un índice propio hacia delante.
9. Los buscadores desde HTTP plano devuelven basura o captcha; la búsqueda web del agente sí funciona.
10. Los planes gratis de Hunter/Snov/Apollo/Prospeo/PDL cambian y se contradicen entre fuentes; no prometer cifras sin leer la página oficial el día de uso.
11. En el RGPD, el dato de contacto de una persona es dato personal: guardar fuente, fecha y base legítima; nunca enviar sin cumplir LSSI art. 21.
12. No se ha comprobado hoy: Registro Mercantil/Einforma/Axesor, Dropcontact, microdatos y RDFa, decodificación `data-cfemail`, extracción de texto de PDFs y la plantilla de `phonenumbers`.

# Cómo se probó (para reproducir)

Todas las peticiones fueron `GET` o, en dos casos, `POST` sin datos de nadie, con user-agent honesto (`cazaleads-research/0.1`) y pausas de segundos; la sonda SMTP se hizo con un buzón inexistente inventado y sin enviar mensaje. Comandos clave: `curl -sL -A … URL`, `dig +short MX dominio`, DoH de Cloudflare, `smtplib` en Python 3.11, y la búsqueda web del agente para `site:linkedin.com/in`. Los precios se leyeron con `WebFetch` en `hunter.io/pricing`, `snov.io/pricing`, `dropcontact.com/pricing`, `peopledatalabs.com/pricing/person` y `apollo.io/pricing` (sin cifras), y con búsqueda web de terceros para Apollo y Prospeo.
