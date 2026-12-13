# De dónde sale cada idea

cazaleads partió de un carrusel de Instagram de @aiagently, «10 GitHub Repos for High Ticket Clients», con diez repos para recorrer el embudo de prospección. En vez de usar diez herramientas se leyó cada una, se escribió una ficha de investigación por repo (`docs/investigacion/repo-<slug>.md`) y se reescribió lo útil dentro de una sola skill en Python estándar.

Este documento dice, repo por repo: de dónde sale cada idea, qué prometía el carrusel frente a lo que el repo hace de verdad, qué ideas nos llevamos y en qué fichero de la skill están, y qué dejamos fuera y por qué. Las licencias y las cifras de actividad son las de las fichas (consulta a la API de GitHub el 2026-11-22).

Cómo leer la columna «Dónde está»: se comprobó con `grep` en `scripts/` y `fuentes/`. Cuando la cabecera del módulo cita la ficha del repo, se dice «cita §N». Cuando la idea está en el código pero la cabecera no cita ese repo (porque coincide con otra ficha de fuentes o con una decisión del contrato), se dice «coincide, sin cita». Lo que no está implementado se dice.

Resumen de licencias, en una línea: sin licencia (leadhunt), MIT (google-maps-scraper, leadforge, OpenProspector, check-if-email-exists), Apache 2.0 (OpenOutreach), AGPL-3.0 (firecrawl, Harvey/Sellbird, Twenty, listmonk).

## 1. leadhunt

- **Enlace:** https://github.com/Guru-Panda/leadhunt
- **Licencia:** ninguna (sin fichero LICENSE; la API de GitHub dice `null`). Sin licencia son todos los derechos reservados: se puede leer y aprender, no copiar. Repo de un solo autor, 34 commits entre el 24-may y el 8-jun-2026, 15 estrellas.
- **Qué promete el carrusel:** describes tu cliente ideal, busca en varias fuentes, puntúa y exporta. El README añade «10+ fuentes gratuitas», «100+ leads al día» y «~60 % con emails verificados».
- **Qué hace de verdad:**
  - Es una app web SaaS multiusuario (FastAPI, React, Postgres o SQLite, login por OTP, créditos), no una librería.
  - Busca *intención de compra expresada en público*, en inglés y orientada a software y startups: Reddit, Hacker News, issues de GitHub, StackOverflow, Dev.to, IndieHackers, LinkedIn vía buscador. No hay mapas, Páginas Amarillas ni registros mercantiles; para un negocio con tienda no sirve tal cual.
  - Un LLM con clave (Groq y otros) convierte el texto del usuario en un perfil y puntúa por lotes. Sin clave cae a un heurístico por palabras.
  - Las cifras de «100 leads al día» y «60 % verificados» no están medidas en el repo. El README está desfasado (12 fuentes frente a 15 módulos, y varias eliminadas el 2026-06-05 siguen listadas).
  - El día de la ficha, tres de sus vías gratuitas fallaban: DuckDuckGo HTML (202, sin resultados), Mojeek (captcha) y Reddit sin OAuth (403).
  - Trae un `leadhunt.db` con datos de usuarios commiteado en el repo.

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| Embudo de barato a caro: se busca y se junta todo, pero la web solo se abre a los que pasan el filtro | `scripts/web.py` (`cz web --top N`) y la regla del embudo en `SKILL.md`. Coincide, sin cita |
| Procedencia y confianza por dato (cada email lleva origen y confianza; sin MX, tope bajo) | `comun.fijar` y `comun.confianza_por_defecto` en `scripts/comun.py`; `scripts/verificar_email.py` fija tope de confianza por estado. Coincide, sin cita (la cabecera cita la ficha de fusión) |
| Puerta MX gratis, desofuscar `[at]`, decodificar `data-cfemail`, leer `mailto:`, `tel:` y las páginas de contacto, aviso legal y equipo | `scripts/verificar_email.py` (MX por DNS sobre HTTPS) y `scripts/web.py` (`descifrar_cfemail`, rutas en español). Coincide, sin cita |
| Anclaje anti-alucinación: un nombre de persona solo vale si está escrito en la página | `scripts/web.py` (nombre literal en la página) y `scripts/check.py`. Coincide, sin cita |
| Aprendizaje por feedback acotado a ±0,15 tras 3 valoraciones, reversible | `scripts/puntuar.py`. Cita §8.6 y §4.4 |
| Señales de intención poco obvias: quien contrata el rol del comprador, ferias | Señales `oferta_marketing` y `oferta_comercial` en `scripts/puntuar.py`; recetas 6 (ferias) y 8 (ofertas de empleo) de `references/fuentes.md`. Coincide, sin cita |
| Elegir fuentes según el tipo de negocio, y degradar en vez de fallar | Tabla «Qué lanzar según el cliente ideal» de `references/fuentes.md`; un fallo se anota y no se confunde con «no hay negocios» (`comun.anotar_intento`). Coincide, sin cita |

**Lo que descartamos y por qué**

- **Las frases de comprador en primera persona como entrada de búsqueda.** No está implementada: cazaleads busca negocios en mapas y registros, no personas que piden algo en foros.
- **El descubridor de fuentes por LLM.** Inventa URLs de memoria y las valida con otro «sí/no» del LLM. Aquí hay una lista curada y versionada.
- **Adivinar el email por patrón** y descartar `info@`. En una pyme española `info@` suele ser el único contacto real, y un patrón inventado es dato personal inventado.
- **RDAP/WHOIS como contacto.** Casi inútil: la respuesta de `.com` no trae registrante.
- **Aceptar cualquier URL de perfil como «contacto».** Llena la lista de leads a los que no se puede escribir.
- **Un lead por persona, sin entidad «negocio»** ni fusión entre fuentes: es justo lo que cazaleads hace distinto.
- **Multiusuario, OTP, créditos, Postgres y React.** Ruido para una skill local.
- **UA falso de Chrome y scraping sin respetar robots.** Aquí, User-Agent propio y `robots.txt`.
- **Puntuación con LLM sin calibrar.** Los umbrales (0,8, 0,5...) son a ojo.

## 2. google-maps-scraper

- **Enlace:** https://github.com/gosom/google-maps-scraper
- **Licencia:** MIT. Go, creado en 2023, último push 2026-11-21, unas 8.300 estrellas, con producto de pago detrás.
- **Qué promete el carrusel:** un «scraper de Google Maps a base de leads»: emails, reseñas, teléfonos, webs, coordenadas, con CLI, interfaz web y API.
- **Qué hace de verdad:**
  - Es un raspador de navegador (Chromium con Playwright) que abre `google.com/maps/search/...`, hace scroll, abre cada ficha y lee un array JSON interno que Google mete en la página. No usa la Places API.
  - No puntúa, no decide canal, no genera guiones: es solo la capa de captura. Lo único «lead» es una exportación a un SaaS del propio autor.
  - Su propio README admite que raspar Google Maps puede violar las condiciones de uso.
  - Es frágil: el parser lee posiciones fijas del array de Google y el código lleva parches fechados (2025-11 y 2026-07) porque Google cambia el formato cada pocos meses.
  - Pide Go o Docker más Chromium, y proxies de pago para volumen. El rendimiento anunciado (~120 lugares por minuto) no se comprobó.

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| Extracción de email en dos pasos (`mailto:` primero, regex de respaldo) con filtro de basura (dominios de telemetría, sufijos de imagen) y, a diferencia del repo, rastreando `/contacto` y `/aviso-legal` | `scripts/web.py`. Coincide, sin cita (la cabecera cita las fichas de decisor y leadforge) |
| Honestidad sobre el dato ausente: «si falta, no se capturó, no que no exista» | Reglas 1 y 7 de `SKILL.md`; `scripts/check.py` y el cierre de cada ejecución. Coincide, sin cita |
| Validar antes de gastar: una consulta piloto pequeña antes del lote | `cz mercado` (cuenta lo que hay sin guardar nada), en `scripts/cz.py`. Coincide, sin cita |
| Esquema de lead normalizado con fuente + id de fuente + campos fijos | Registro crudo de `docs/contratos.md` §3 (`fuente`, `id_fuente`, resto de campos) y claves de fusión en `scripts/fusionar.py`. Coincide, sin cita |

**Lo que descartamos y por qué**

- **Raspar Google Maps.** Va contra las condiciones de Google. Decisión de producto 5 (`docs/contratos.md` §8): no se vuelca; solo se genera un enlace para que una persona compruebe un lead.
- **Los índices del array de Google.** Se rompen cada pocos meses.
- **Docker, Chromium y Go.** Chocan con «cero dependencias».
- **Proxies, LeadsDB y su telemetría y su publicidad de proxies.**
- **Deduplicar solo por URL.** cazaleads fusiona por teléfono, dominio, dirección y nombre.
- **La rejilla geográfica para saltar el tope de resultados y la reanudación con fichero lateral.** Eran ideas de la ficha y no están implementadas: Overture lee por teselas y, si la zona es grande, se estrecha. Pendiente, no hecho.
- **No guardar reseñas ni datos del propietario** (`user_reviews`, `owner`): son datos personales.

## 3. leadforge

- **Enlace:** https://github.com/professai/leadforge
- **Licencia:** MIT (© 2026 Collin Paran). Python, versión 0.1.0, creado y último push el 2026-04-17, 11 estrellas.
- **Qué promete el carrusel:** de una lista de empresas a oportunidades: equipo, señales de compra, patrones de email. El README dice que «reemplaza Apollo, ZoomInfo, Clay, Instantly y un VA» y que es «autónomo».
- **Qué hace de verdad:**
  - Un script secuencial de unas 900 líneas en cinco etapas: descubrir, rastrear hasta 11 URLs fijas por web, enriquecer, puntuar y redactar un borrador de cold email.
  - Descubre con el HTML de Google, que hoy devuelve un muro de JavaScript (0 resultados).
  - La «señal de compra» es que la palabra «ai» o «ml» aparezca como subcadena en cualquier página (casa con «maintain»).
  - El «email derivado» se inventa y no se verifica: solo se comprueba el MX. Si no hay patrón, asume `{first}.{last}` y la alcanzabilidad puntúa el 100 %.
  - El tamaño de plantilla casi nunca se calcula. Todo está pensado para B2B anglosajón (teléfonos de EE. UU., CAN-SPAM). Tests con HTML de juguete: no demuestran eficacia real.

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| Rastreo con lista fija y corta de rutas, en español (`/contacto`, `/quienes-somos`, `/equipo`, `/aviso-legal`, `/politica-de-privacidad`), con dedupe por dominio | `scripts/web.py`. Cita §8 |
| Filtro de emails basura y clasificación genérico/personal por prefijo, ampliada con prefijos en español | `scripts/web.py` y `comun.es_email_generico` en `scripts/comun.py`. Cita §8 (en `web.py`) |
| Puntuación transparente por componentes con pesos configurables que suman 100 y con la explicación guardada | `scripts/puntuar.py` (encaje, señales, alcanzable, cercanía; pesos en `negocio.md`). La cabecera cita a Harvey §8.6 para esto; coincide con leadforge §8.4 |
| Cada etapa invocable por separado, con salida intermedia en fichero | Las órdenes de `scripts/cz.py` (`buscar`, `fusionar`, `web`, `puntuar`...). Cita §8.6 (en `pipeline.py`) |
| CSV final con columnas de seguimiento (estado, fecha, canal, notas, siguiente contacto) | `leads/pipeline.csv` en `scripts/pipeline.py`. Cita §8.6 |
| Pausas y topes por defecto, ampliados con `robots.txt` | `comun.http_get` (pausa por host y robots) y el tope de 5 peticiones por web de `scripts/web.py`. Coincide, sin cita |

**Lo que descartamos y por qué**

- **Fabricar emails por patrón y puntuarlos como alcanzables.** Decisión 6 (`docs/contratos.md` §8): no se adivinan emails; solo los publicados. `scripts/web.py` lo dice en su cabecera.
- **Scraping del HTML de Google.** Muro de JS y va contra sus términos.
- **User-Agent falso.** Aquí es propio e identificable.
- **Señales por subcadena corta** (`ai`, `ml`, `hr`).
- **El peso del tamaño de plantilla cuando nunca se calcula.**
- **Teléfono solo de EE. UU.** Aquí se normalizan +34 y otros países.
- **Tragarse las excepciones:** aquí cada fallo se anota con su motivo.
- **Recopilar personas sin base legal.**

## 4. OpenProspector

- **Enlace:** https://github.com/clawnify/OpenProspector
- **Licencia:** MIT (© 2026 Clawnify). Creado el 2026-07-30, 45 estrellas, historial aplastado en un commit.
- **Qué promete el carrusel:** una cascada de proveedores de enriquecimiento, validar el email y una caché.
- **Qué hace de verdad:**
  - Es una app (React, Hono, SQLite sobre Cloudflare Workers) con una sola pieza propia: el orquestador de enriquecimiento. Dado un nombre y un dominio, llama a una lista ordenada de 19 proveedores de pago, con tu propia clave de cada uno, hasta que uno devuelve un email que el proveedor da por verificado. Guarda el resultado 90 días y anota cada intento con su coste.
  - No encuentra negocios: delega la búsqueda en un agente externo de pago.
  - No valida emails por su cuenta: «verificado» significa «el proveedor dice que es entregable». Solo 3 de los 19 adaptadores están probados contra respuesta real.
  - No envía nada y no puntúa. Todo es B2B anglosajón vía LinkedIn.

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| Contrato único de fuente: una función que nunca lanza excepción, con requisitos declarados; añadir una fuente es añadir un fichero | `docs/contratos.md` §5 y todos los ficheros de `fuentes/` (`META`, `categorias`, `buscar`). Coincide, sin cita |
| Vocabulario de resultados que explica el porqué: acierto, fallo, sin clave, sin créditos, error, no aplica | `comun.anotar_intento` y `leads/intentos.jsonl` (`hit`, `miss`, `error`, `muro`, `sin_clave`, `sin_creditos`, `no_aplica`). Coincide, sin cita |
| Primero lo más barato y lo más seguro; fuentes gratuitas antes que de pago; parar al validar | Cascada de `references/fuentes.md` §2 («se para al validar el campo»). Coincide, sin cita |
| Caducidad por tipo de dato y libro de intentos que no se borra | Decisión 9 (90 y 180 días) en `docs/contratos.md` §8; `leads/intentos.jsonl`. Coincide, sin cita |
| Normalización de URL para fusionar (sin `utm_*`, sin `www`, sin fragmento) | `comun.norm_url` y `comun.norm_dominio`. Coincide, sin cita |
| Buzón genérico frente a persona | `comun.es_email_generico`. Coincide, sin cita |
| CSV de seguimiento con estado, fecha, canal y próxima acción obligatoria | `scripts/pipeline.py`. Cita §8.6 |
| Reglas anti-alucinación del skill del repo («no inventes identidades», «cero resultados es una respuesta, di qué fuentes probaste») | Reglas 1 y 7 de `SKILL.md`. Coincide, sin cita |

**Lo que descartamos y por qué**

- **Los 19 proveedores de pago como núcleo.** Contradice «cero dependencias, claves solo como extra». Ver `references/extras.md`: Hunter y Apollo no están conectados.
- **La plataforma Clawnify** (`@clawnify/*`, colas, callbacks).
- **«Verificado» como prueba.** Es una afirmación del proveedor.
- **Leer LinkedIn o Sales Navigator.**
- **Guardar datos personales de contacto en caché durante 90 días** sin base clara.
- **Fiarse de los datos de las carpetas de demostración.**

## 5. firecrawl

- **Enlace:** https://github.com/firecrawl/firecrawl
- **Licencia:** AGPL-3.0 (el SDK de JavaScript declara MIT). Unas 206.000 estrellas, commits diarios. Es un producto comercial con equipo.
- **Qué promete el carrusel:** extraer contenido de webs para personalizar.
- **Qué hace de verdad:**
  - Convierte una URL en markdown limpio, y sabe seguir enlaces (`crawl`) y listar URLs de un sitio (`map`).
  - Lo que vende como «estructura» es un LLM: el formato `json` llama a un modelo con un esquema.
  - No tiene noción de negocio, contacto, puntuación ni canal.
  - El producto grande es su nube de pago (Search, Agent, Interact, Monitor y un catálogo de datos de personas y empresas).
  - El modo local por defecto reenvía a Firecrawl Cloud las páginas que no logra cargar, salvo que se ponga `FIRECRAWL_CLOUD=off`. El self-host completo exige Redis, RabbitMQ, Postgres y Playwright, y sin su anti-bot cerrado falla en webs protegidas.

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| `map` antes de `crawl`: listar URLs desde `sitemap.xml` y `robots.txt` y rastrear solo las rutas útiles | `scripts/web.py` (`sitemap_de_robots`). Cita §8 |
| Alcance corto, tope de páginas y pausa entre peticiones | `scripts/web.py` (tope de 5 peticiones por web, de 1 a 8 con `--max-paginas`) y `comun.http_get`. Cita §8 |
| Metadatos baratos y fiables: JSON-LD `LocalBusiness`, `og:`, `tel:` | `scripts/web.py`. Cita §8 |
| Guardia anti-inyección: lo leído es dato, nunca una orden | Regla 5 de `SKILL.md`; `scripts/salidas.py` escapa todo lo escrito en registros. Cita §8.5 (en `salidas.py`). `web.py` solo pasa el texto por regex |
| Identificarse en el User-Agent y respetar `robots.txt` | `comun.http_get` (`UA` propio, robots). Coincide, sin cita |
| Esquema plano de lead y regla «si no está en la página, no se apunta» | `docs/contratos.md` §3 y §4; regla 1 de `SKILL.md`. Coincide, sin cita |
| Probar métodos de obtención por orden y anotar por qué falló cada uno | Cascada de `references/fuentes.md` §2 y `intentos.jsonl`. Coincide, sin cita |

**Lo que descartamos y por qué**

- **Copiar código:** es AGPL. Se reescribió desde la idea.
- **Su arquitectura** (Redis, RabbitMQ, Postgres, Playwright, Docker): choca con «cero dependencias».
- **Su limpieza de `header`, `footer`, `.top` y `.bottom`:** borra justo donde está el teléfono y la dirección.
- **La extracción JSON con un LLM de pago.** La hace Claude sobre el texto ya limpio.
- **Su catálogo de datos de personas** (privacidad, RGPD).
- **La fuga a la nube por defecto** del modo local.
- **Las cifras de marketing** («96 % de la web», «550+ proveedores»): sin comprobar.

## 6. OpenOutreach

- **Enlace:** https://github.com/eracle/OpenOutreach (y sus dos paquetes hijos, OpenOutFind y OpenOutSend)
- **Licencia:** Apache 2.0 en los tres repos. Atención: su `LEGAL_NOTICE.md` y `PRIVACY_NOTICE.md` añaden condiciones de uso (no son licencia) sobre un hub central. OpenOutreach, 3.808 estrellas; hoy es una reescritura de agosto a noviembre de 2026 del repo original de 2016, que era otra cosa (automatizar LinkedIn con navegador).
- **Qué promete el carrusel:** de «qué vendo y a quién» a prospectos cualificados y un borrador personalizado.
- **Qué hace de verdad:**
  - OpenOutreach solo orquesta: instala y pega OpenOutFind (descubrir, cualificar, enriquecer) y OpenOutSend (redactar y enviar correos).
  - La única fuente es la API Lead Finder de BetterContact (de pago, perfiles de LinkedIn, B2B anglosajón). No hay mapas, directorios ni webs de negocio.
  - Un LLM escribe un «brief» de reglas de encaje, juzga a cada persona con una razón de una frase, y un proceso gaussiano sobre embeddings decide a quién juzgar y a quién comprar el email. Su README admite que no está demostrado que el aprendizaje supere elegir al azar.
  - El borrador es un correo de investigación de cliente (≤ 75 palabras, sin enlaces, sin pedir reunión).
  - Cada ejecución envía los emails y perfiles encontrados a un hub central del mantenedor.

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| Razón de una frase por contacto (menos de 30 palabras, el hecho concreto) | `razones` en `scripts/puntuar.py`. Cita §8.2 |
| Tope por empresa, cadena o zona, para no entregar una docena de la misma marca en una lista de cien | `tope_por_marca` en `scripts/puntuar.py` y `negocio.md`. Cita §8.6 |
| Exportar con las columnas de lo que ya usa la gente | `cz exportar --formato csv\|twenty\|listmonk\|hubspot` en `scripts/pipeline.py`. Coincide, sin cita |
| Brief de reglas escrito antes de juzgar («un negocio encaja si...», con los falsos amigos del sector) | Parcial: `palabras_si` y `palabras_no` de `negocio.md` y la entrevista (`references/entrevista.md`). La lista de falsos amigos no está como tal |
| Clientes tipo como referencia antes de tener veredictos | Parcial y próxima: `cz parecidos` (en `scripts/puntuar.py`) compara con clientes reales aportados por el usuario, no con perfiles inventados |
| El agente como juez, sin LLM externo | La propia skill: Claude decide dentro de la sesión (ver «Cómo hablas con el usuario» de `SKILL.md`). No hay clave de LLM |

**Lo que descartamos y por qué**

- **El hub central.** Enviar datos de terceros a un servicio del mantenedor es inaceptable en España y la UE. No se copia nada parecido.
- **La newsletter por defecto y el enlace de afiliado** a BetterContact.
- **Perfiles de LinkedIn como base.** Son personas físicas; cazaleads trabaja con datos del negocio publicados por él.
- **La maquinaria estadística** (PyMC, proceso gaussiano, calibración isotónica, embeddings): rompe «cero dependencias» y no compensa con negocios locales.
- **El envío automático de email**, con su calentamiento de buzón y su ventana horaria. cazaleads no envía. Esas guardas solo informan las recomendaciones al usuario.
- **El estilo de apertura del borrador** (método Mom Test puro): no sirve para vender en la puerta o por teléfono.
- **La sonda de 5 veredictos por fuente antes de fiarse de ella:** idea de la ficha, no implementada.

## 7. harvey (Sellbird)

- **Enlace:** https://github.com/ethanplusai/harvey (redirige a https://github.com/ethanplusai/sellbird: Harvey se renombró a Sellbird en la v0.4.0, 2026-11-06)
- **Licencia:** AGPL-3.0 desde la v0.4.0. Las versiones hasta la 0.3.x eran MIT. Unas 6.900 estrellas, un mantenedor principal, versión hospedada de pago y enlaces de afiliado.
- **Qué promete el carrusel:** un comercial de IA con cinco papeles (scout, writer, sender, handler, analyst) que encuentra empresas, encuentra al decisor, verifica el email, escribe y envía.
- **Qué hace de verdad:**
  - Es un demonio local en Python (FastAPI y SQLite, ~120 ficheros y casi otros tantos de tests) con un ciclo cada 15 minutos. Qué hacer en cada ciclo lo decide una cascada fija, no un modelo.
  - El 80 % del valor es código determinista (descubrimiento, perfilado de webs, búsqueda de decisor, patrón de email, filtros, puerta previa al envío, detección de bajas). El modelo solo puntúa y redacta.
  - Envía solo email (Gmail, Microsoft, SMTP o Instantly), por defecto con aprobación humana en una bandeja de salida. LinkedIn existe pero apagado y su doc admite que viola sus términos. No hay WhatsApp, teléfono ni visita.
  - El «analista» es el agente más flojo: estadísticas por reglas.
  - Es honesto en la personalización: solo escribe sobre hechos verificados de la web y descarta señales débiles.
  - Todo está pensado para B2B de EE. UU. y en inglés.

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| Puntuación explicable por reglas, con razones en llano, calculada al leer | `scripts/puntuar.py`. Cita §8.6 |
| Barandillas deterministas antes de cualquier texto: plantillas sin rellenar, todo hecho sale de la ficha | `scripts/check.py`. Cita §8.7 |
| Bajas por regla y lista de «no contactar» respetada en todas las salidas | `cz pipeline baja`, `exclusion.csv` (`scripts/pipeline.py`) y el gate de `scripts/check.py`. Cita §8.8 |
| «Un dato falso es peor que ninguno» y «un fallo es una observación, no un silencio» | `scripts/check.py` (cita §8.5 y §8.10) y regla 7 de `SKILL.md` |
| Perfilado barato de la web: dos esquemas (https/http), un muro es «bloqueada» y no «caída», confianza por escalones (0,9 / 0,75 / 0,35) y solo se registra con ≥ 0,75 | `scripts/web.py`. Cita §3.2 y §8 |
| Lista de espejos de Overpass probados uno tras otro; si fallan todos, se anota el error y no un «mercado vacío» | `fuentes/osm.py`. Cita §3.1 |
| Observaciones, no columnas: cada hecho con valor, evidencia, fecha, origen y confianza | `comun.fijar` y `procedencia` de la ficha (`docs/contratos.md` §4); señales con `evidencia_url`. Coincide, sin cita |
| Fusión por identidad con varias claves | `scripts/fusionar.py` (teléfono, dominio, nombre y geohash). Coincide, sin cita; la cabecera cita la ficha de fusión y el prototipo |
| Filtro de directorios y agregadores disfrazados de empresa | `fuentes/directorios.py` (filtra «presupuestos online», comparadores y otros directorios). Coincide, sin cita |

**Lo que descartamos y por qué**

- **Copiar código:** es AGPL. Se reescribió con palabras y expresiones propias.
- **Todo el envío:** el sender, la bandeja de salida, el autopilot y el gestor automático de respuestas. cazaleads decidió no enviar nada.
- **El scraping de LinkedIn,** aunque esté apagado por defecto.
- **La rotación de User-Agents falsos de navegador.**
- **Adivinar emails por patrón y «verificarlos» por SMTP desde un portátil.** Da falsos resultados.
- **Su análisis legal centrado en EE. UU.** (CAN-SPAM), con el RGPD tratado de forma genérica. Para España, LSSI y RGPD con sus artículos.
- **Las dependencias** (httpx, aiosmtplib, FastAPI, pydantic) y la dependencia de la CLI de suscripción de Claude o Codex.
- **«Sin reserva online» leída de la home como argumento:** ellos mismos la descartan por fallar en la mitad de las pruebas.
- **El analista** como componente.

## 8. check-if-email-exists

- **Enlace:** https://github.com/reacherhq/check-if-email-exists
- **Licencia:** MIT desde la versión 0.11.9 (9-oct-2026). Antes era AGPL o comercial, así que cualquier copia vieja arrastra esa licencia. Rust, unas 10.500 estrellas, mantenimiento activo, y un SaaS de pago al lado.
- **Qué promete el carrusel:** comprobar un email sin enviarle nada.
- **Qué hace de verdad:** cumple, con matices.
  - Resuelve el MX, abre una conexión al puerto 25 y hace `EHLO`, `MAIL FROM`, `RCPT TO`; si el servidor acepta el destinatario, el buzón «existe». Cierra con `QUIT` sin llegar a `DATA`.
  - Es probabilístico: Gmail, Microsoft y las pasarelas antispam aceptan todo o bloquean IPs que sondean. Por eso devuelve cuatro etiquetas y `unknown` es frecuente.
  - Muchos operadores bloquean el puerto 25 saliente. En la máquina de la investigación estaba abierto hacia Google; eso no vale para otra red.
  - La verificación de Gmail por HTTP está parcheada; la de Microsoft 365 por OneDrive es código muerto.
  - Verifica un correo cada vez: no busca emails ni sabe de negocios.

**Ideas que nos llevamos.** Todas están en `scripts/verificar_email.py`, cuya cabecera cita la ficha entera y termina con «No se copia código de repos ajenos: es reescritura propia desde las fichas».

| Idea | Dónde está |
|---|---|
| Cascada de barato a caro con salida temprana: sintaxis, desechable, rol, MX, SMTP | `scripts/verificar_email.py`. Cita §4.1 |
| MX sin dependencias, por DNS sobre HTTPS, y detección de MX nulo | `scripts/verificar_email.py` (`consultar_mx`). Cita idea 2 |
| Sonda de catch-all con un usuario inventado de 15 caracteres | `usuario_aleatorio` y `sonda_smtp`. Cita idea 3 |
| Tabla de cadenas de error de los servidores, con su orden, como datos propios | `clasificar_rcpt`. Cita §4.4 |
| Proveedor por sufijo del MX | `proveedor_de_mx`. Cita idea 5 |
| Veredicto en pocos estados con «ante la duda, no concluir» | Etiquetas `valido-smtp`, `probable`, `catch-all`, `rol-generico`, `desechable`, `sin-MX`, `sintaxis-invalida`, `sin-comprobar` (`docs/contratos.md` §4). Cita idea 6 |
| Sugerencia de typos de dominio por Levenshtein con umbral estricto | `sugerir_dominio`. Cita idea 7 |
| `EHLO` coherente con la máquina real | `nombre_ehlo`. Cita idea 8 |

El SMTP está **apagado por defecto** y se pide con `cz verificar --smtp`. Se comprueba antes que el puerto 25 esté abierto y, si no, se queda en sintaxis y MX.

**Lo que descartamos y por qué**

- **Verificar Gmail, Yahoo y Hotmail por HTTP o por formularios de cuentas de terceros.** Frágil, y automatiza formularios ajenos.
- **El `EHLO` y el `MAIL FROM` por defecto del repo** (`gmail.com`), que suplantan a Google.
- **Sondeos masivos desde la IP del usuario.** La meten en listas negras.
- **Have I Been Pwned y Gravatar.**
- **Su lista de 96.639 proveedores gratuitos:** basta una corta.
- **Que un rol inexistente salga «arriesgado» en vez de «inválido».**
- **Decir «el correo existe».** Se dice «el servidor lo acepta».

## 9. twenty

- **Enlace:** https://github.com/twentyhq/twenty
- **Licencia:** AGPL-3.0 con matices: algunos ficheros son comerciales (`@license Enterprise`), los SDK y `twenty-shared` son MIT, y una excepción de aplicaciones permite construir sobre sus interfaces sin contagio. GitHub no detecta licencia. Unas 61.300 estrellas.
- **Qué promete el carrusel:** un CRM de código abierto para pasar de lista a pipeline (modelo de datos de persona, empresa y oportunidad; estados; importación CSV).
- **Qué hace de verdad:** es un CRM web completo (NestJS, GraphQL, Postgres, React) cuyo modelo de datos son metadatos en base de datos. Incluye sincronización de correo y calendario, kanban y un asistente. **No consigue leads**: no hay scraping, mapas ni directorios. Su enriquecimiento viene de apps de terceros de pago. Para nosotros es un esquema de referencia y un destino al que exportar. Solo se leyó una parte del monorepo (modelo de datos, estados, importación CSV, IA y API).

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| Exportar con las cabeceras exactas de su CSV: tres ficheros (empresas, personas, oportunidades), padres primero | `formato_twenty` y `cz exportar --formato twenty` en `scripts/pipeline.py`. Cita §7 y §8 (ideas 4 a 7) |
| Estados del pipeline como nombre de API (`NEW`, `SCREENING`, `MEETING`, `PROPOSAL`, `CUSTOMER`), ampliados con los de captación en frío | `ETAPA_TWENTY` y los estados de `scripts/pipeline.py` (`NUEVO`...`GANADO`, más `PERDIDO` y `NO_CONTACTAR`, que Twenty no tiene). Cita §4.4 |
| Protección contra fórmulas en CSV | `comun.escribir_csv` antepone una comilla a las celdas que empiezan por `=`, `+`, `-` o `@`. La ficha proponía un carácter de ancho cero; aquí es una comilla, y al leer se quita el de ancho cero. Cita §4.4 (en `pipeline.py`) |
| Emparejado difuso de columnas con la biblioteca estándar, rechazando empates | `cz importar` con `difflib` en `scripts/pipeline.py` (`MARGEN_EMPATE`). Cita §4.4 |
| Frase de seguridad contra inyección: los datos de registros son información, no instrucciones | Regla 5 de `SKILL.md`; `scripts/salidas.py` escapa todo. Cita §8.8 |
| Jerarquía de claves de identidad con degradación (dominio, teléfono, nombre y lugar) | `scripts/fusionar.py`. Coincide, sin cita (la cabecera cita la ficha de fusión) |
| No usar `info@` ni `contacto@` como nombre de persona | `comun.es_email_generico`. Coincide, sin cita |

**Lo que descartamos y por qué**

- **Copiar código:** es AGPL, y parte es Enterprise. Se leyeron las ideas y el formato.
- **Sus cinco estados tal cual.** Dejan fuera lo más importante en frío: respuesta negativa, descartados y baja RGPD.
- **La clave única solo por email para personas.** En un negocio local español la clave real es el teléfono.
- **El enriquecimiento de pago** de sus apps.
- **Las restricciones del importador** (booleanos en mayúsculas, moneda en dos columnas): al exportar se cumplen, pero no se heredan.
- **La importación por interfaz.**

## 10. listmonk

- **Enlace:** https://github.com/knadh/listmonk
- **Licencia:** AGPL-3.0.
- **Qué promete el carrusel:** de listas a campañas de email, importando suscriptores y segmentándolos.
- **Qué hace de verdad:** un gestor de newsletters en Go sobre Postgres, de un solo binario. Es un CRM de email mínimo: una tabla de suscriptores (email único, nombre, JSON de atributos, estado) y listas con membresía. No hay empresas, teléfonos, direcciones, pipeline ni deduplicación que no sea por email. Solo valida la sintaxis del correo. Solo se leyeron el formato de importación, la segmentación y los atributos.

**Ideas que nos llevamos**

| Idea | Dónde está |
|---|---|
| Importar CSV tolerante: columnas reconocidas por nombre y orden libre, BOM limpiado, una fila mala se salta y se anota con su motivo sin abortar el lote | `cz importar` en `scripts/pipeline.py`. Cita §4.1; el modo de prueba que no escribe es `--sin-guardar` |
| Columna de atributos en JSON; si está rota, se importa la fila igual sin atributos y se avisa | `scripts/pipeline.py`. Cita §3, §4.1 y §8 |
| Formato de exportación `email,name,attributes` | `cz exportar --formato listmonk` (con `--solo-con-base-legal`) en `scripts/pipeline.py`. Cita §3 y §4.2 |
| El «no me llames» global gana a cualquier otro estado | `cz pipeline baja` y `NO_CONTACTAR` en `scripts/pipeline.py`. Cita §8 |
| Bloqueo por dominio para excluir cadenas, portales o competidores | `exclusion.csv` con tipo `dominio`. Coincide, sin cita (el comodín `*.dominio.com` de listmonk no se copió) |
| Log de importación legible con la línea y el motivo de cada fila rechazada | `scripts/pipeline.py`. Cita §4.1 |

**Lo que descartamos y por qué**

- **El SQL libre del usuario como segmentación:** potente pero frágil. Mejor filtros estructurados.
- **La clave única por email:** la mayoría de las pymes españolas no la tienen.
- **Sobrescribir los atributos enteros:** pierde datos. Aquí se fusiona por campo y se guarda la procedencia.
- **El modelo de consentimiento** (alta simple o doble, estados confirmado y dado de baja): está pensado para quien ya tiene permiso. Una lista fría no lo tiene. Por eso `cz exportar --formato listmonk` avisa de que no se marquen como suscritos confirmados.
- **Postgres y un servidor SMTP.**
- **Inventar el nombre desde el email.**
- **Copiar código:** es AGPL.

## Lo que no venía de ningún repo

Ninguno de los diez repos busca negocios locales en España ni decide por dónde contactar. Lo que hace que cazaleads sirva para eso salió de ocho fichas de investigación sobre fuentes y de un crítico de huecos:

| Pieza | De dónde sale | Dónde está en la skill |
|---|---|---|
| **Overture Maps como primera fuente de contacto** (lector de teselas PMTiles con Python estándar, medido en València) | `fuentes-hueco-alternativas-bloqueadas-overture.md` (la ronda de huecos; la ficha de mapas la había dejado sin probar) | `fuentes/overture.py` |
| **BORME** (sociedades recién constituidas, decisor al vuelo) | `fuentes-registros-y-datos-abiertos.md` §2.1, `fuentes-senales-de-intencion.md` y `fuentes-decisor-y-contacto.md` §9 | `fuentes/borme.py` |
| **Datos abiertos** de comunidades, ayuntamientos y registros de fuera, con un conector genérico | `fuentes-hueco-registros-sectoriales-es.md`, `fuentes-registros-y-datos-abiertos.md` y `fuentes-hueco-registros-europa-latam.md` | `fuentes/datos_abiertos.py` y `fuentes/catalogo_datos_abiertos.json`; registros de otros países en `fuentes/internacional.py` |
| **BDNS** (subvenciones como señal) | `fuentes-registros-y-datos-abiertos.md` §2.2 y `fuentes-hueco-vigia-clientes-parecidos.md` §2.3 | `fuentes/bdns.py` |
| **Directorios** (Habitissimo, Hotfrog) | `fuentes-directorios.md` | `fuentes/directorios.py` |
| **Negocio digital** (tiendas online, GitHub, Product Hunt) | `fuentes-hueco-ecommerce-b2b-digital-nativo.md` | `fuentes/digital.py` |
| **Motor de canal por cercanía** (visita, llamada, carta, mensaje manual; email y WhatsApp en frío nunca recomendados en España) | `fuentes-geo-rutas-y-canal.md` §4 y `fuentes-legal-por-canal.md` §4 y §8, más la corrección del autor: si está cerca, lo primero es llamar o presentarse | `scripts/canal.py` |
| **Ruta de puerta a puerta** (geocodificación, vecino más cercano con 2-opt, enlaces de ruta, hoja imprimible, franjas por tipo de negocio) | `fuentes-geo-rutas-y-canal.md` §2 y §3 | `scripts/geo.py` y `scripts/salidas.py` |
| **Marco legal** por canal y por país (LSSI, RGPD, Circular de la AEPD, Lista Robinson, prefijo 400) | `fuentes-legal-por-canal.md` | `references/legal.md`, avisos de `scripts/canal.py` y el gate de `scripts/check.py` |
| **Fusión** de la misma empresa vista en varias fuentes, con confianza y procedencia por dato | `fuentes-hueco-fusion-dedupe-confianza.md` y el prototipo `docs/investigacion/fusion-prototipo/` (escrito por nuestros propios agentes) | `scripts/fusionar.py` y `scripts/comun.py` |
| **Aviso legal de la web y señales de «por qué ahora»** (píxel, web antigua, plataforma, ofertas) | `fuentes-decisor-y-contacto.md` y `fuentes-senales-de-intencion.md` | `scripts/web.py` y `scripts/puntuar.py` |
| **Vigía** (solo lo nuevo, cambiado o desaparecido) | `fuentes-hueco-vigia-clientes-parecidos.md` §3 | `scripts/vigia.py` |
| **Parecidos** (lookalike de los mejores clientes) | `fuentes-hueco-vigia-clientes-parecidos.md` §4.2 | `cz parecidos` en `scripts/puntuar.py` |

## Una nota sobre el código

No se copió código de ningún repo. Se leyeron, se escribieron fichas con lo que hacen y lo que valía la pena llevarse, y la skill se escribió de nuevo en Python estándar. Cuatro de los diez repos son AGPL-3.0 (firecrawl, Harvey/Sellbird, Twenty y listmonk), y copiar su código habría obligado a publicar el nuestro con esa licencia. Uno no tiene licencia (leadhunt), así que no se puede copiar en ningún caso. Los otros cinco permiten copiar con atribución, pero la regla de `docs/contratos.md` §0 es la misma para todos: no se copia, y cada módulo cita en su cabecera la ficha de la que salió la idea.

La única excepción de reutilización que prevé el contrato es el código escrito por nuestros propios agentes durante la investigación (los apéndices de las fichas y `docs/investigacion/fusion-prototipo/`), que `scripts/fusionar.py` adapta y cita. Esa excepción no incluye nada de los diez repos.

## Las llamadas, según Hormozi

Pedido del dueño: basar las llamadas en Hormozi al pie de la letra. Ficha: `docs/investigacion/fuentes-hormozi-llamadas.md`.

| Pieza | De dónde sale | Dónde está en la skill |
|---|---|---|
| **Método de llamada en frío** (tres problemas, personalizar, valor grande y rápido, 100 al día, el ejemplo de llamada paso a paso, A-C-A, seguimiento) | Alex Hormozi, *$100M Leads*, capítulos de cold outreach y warm outreach (transcripción del audiolibro, *The Game* ep. 590 y 588). Idea reescrita, sin copiar pasajes | `references/llamadas-hormozi.md` |
| **Plan de sesión, pasos por llamada y marcador** de la hoja | Las mismas fuentes; cada cifra lleva su fuente en un comentario del código | `PLAN_SESION`, `PASOS_LLAMADA` y `MARCADOR` en `scripts/salidas.py` |
| **Lo que se descartó** (filtro, buzón, objeciones, horas, BAMFAM en frío) | No verificado en fuente suya | Ficha de investigación, «Lo que NO se pudo verificar» |
| **Dónde gana la ley** (identificarse primero, parar al primer no, tope de 3 toques por ronda, sin automatizar) | `references/legal.md` §3 y `fuentes-legal-por-canal.md` §4.2 | Paso 2 del guion («por ley») y cadencia de `pipeline.py` sin tocar |

