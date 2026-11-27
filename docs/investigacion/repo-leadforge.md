---
titulo: Ficha del repo professai/leadforge
fecha: 2026-11-22
---

# Ficha: professai/leadforge

Repo: https://github.com/professai/leadforge (público, clonado superficial y leído entero, ~127 KB de los que ~45 KB son código fuente). No se ha instalado ni ejecutado nada. Se hicieron 2 peticiones GET de prueba (ver sección de fuentes).

## 1. Qué hace de verdad (frente a lo que promete)

**Promete** (README): "reemplaza Apollo + ZoomInfo + Clay + Instantly + un VA", "autónomo", "inteligencia de patrones de email", "puntuación ICP", "emails personalizados".

**Hace de verdad**: un script Python secuencial de unas 900 líneas, en 5 etapas, sobre una lista de dominios:

1. **Descubre**: usa semillas JSON y/o hace scraping de la página HTML de resultados de Google. Esta segunda parte es la más frágil (ver sección 3).
2. **Raspa** hasta 11 URLs fijas por web (`/`, `/contact`, `/about`, `/team`, `/careers`...) con `requests` + BeautifulSoup. Saca emails y teléfonos con regex, "miembros del equipo" con heurísticas de HTML, y palabras clave de "señal de compra" por simple substring.
3. **Enriquece**: comprueba que el dominio tenga registro MX, deduce el patrón de email a partir de los emails personales encontrados y fabrica emails para los directivos. Opcionalmente consulta el registro mercantil de Colorado (un solo estado de EE. UU.).
4. **Puntúa** de 0 a 100 con 6 componentes y pesos fijos.
5. **Redacta** un borrador de cold email por plantilla, o por LLM (LiteLLM) si se activa.

**Diferencias con la promesa**:
- No es "autónomo": hay que dar la configuración, las semillas y las consultas a mano.
- La "señal de compra" es contener la palabra "ai" o "ml" en el texto de cualquier página. Sin límites de palabra: `"ai"` casa con "maintain", "email"... (ver sección 4). No hay señales reales (financiación, ofertas con fecha, cambios de web, tecnología usada).
- El "email derivado" se **inventa y no se verifica**: solo se comprueba MX del dominio, nunca que el buzón exista (no hay SMTP RCPT ni servicio de verificación). Si no hay patrón detectado pero hay MX, **asume `{first}.{last}`** y lo marca igual como derivado, y entonces el componente de alcanzabilidad puntúa el 100 %.
- "Encaje ICP" solo mira tamaño de plantilla (que viene de la semilla, no se calcula: `est_employees` es 0 para todo lo descubierto) y palabras clave. No hay sector, geografía ni facturación.
- Todo está pensado para B2B anglosajón (teléfonos US, títulos en inglés, SOS de EE. UU., CAN-SPAM).
- Madurez en README: "Beta"; el propio README nombra un `TODO.md` que **no existe** en el repo.

## 2. Licencia, actividad y madurez

- **Licencia**: MIT (© 2026 Collin Paran). Se puede copiar y adaptar; basta mantener el aviso de copyright si se copia código literal. Las ideas y heurísticas no tienen restricción.
- **Actividad** (API de GitHub, comprobado): 11 estrellas, 3 forks, 0 issues abiertos. Creado y último push el 2026-04-17 (un solo día de trabajo, git clone superficial muestra 1 commit relevante: "feat: add Colab efficacy demo + tighten team-member extraction"). Versión 0.1.0.
- **Madurez**: prototipo con buena higiene (tests con `responses`, CI en GitHub Actions, ruff, mypy, pydantic). Los tests cubren con fixtures HTML minúsculos (menos de 1 KB cada uno), así que **no demuestran eficacia en webs reales**. Hay un `scripts/local_efficacy_test.py` y un notebook Colab que corren sobre 6 webs de herramientas para devs (PostHog, Supabase, Resend, Linear, Railway, Neon); sus resultados no están en el repo. Eficacia real: sin comprobar.
- **Dependencias**: requests, beautifulsoup4, lxml, pandas, dnspython, tqdm, pydantic (>=2), Python >=3.11; extra opcional `llm` = litellm. Es decir, muy lejos de "cero dependencias".

## 3. Fuentes de datos y cómo las consulta

| Fuente | Cómo | Estado comprobado |
|---|---|---|
| Semillas | JSON: lista de `{company\|name, website\|url, location, est_employees, description}`; clave de dedupe = dominio sin `www.` | funciona sin clave (es entrada del usuario) |
| Google HTML | `GET https://www.google.com/search?q=<query>&num=<max_google_results_per_query, def. 15>` con cabecera `User-Agent` de Chrome 120 en macOS, `Accept-Language: en-US,en;q=0.9`, timeout 15 s. Parsea **todos los `<a>`**, acepta `href` que empiece por `/url?` (saca `q=`) o por `http` que no contenga `google.com` | **bloqueada/rota**: mi GET de prueba devolvió 200 con 93 KB pero **0 enlaces `/url?q=`** y la marca `enablejs` (muro de JavaScript). Con el parser del repo saldrían 0 resultados |
| Webs de la empresa | `GET base + sufijo`, timeout 10 s, `allow_redirects`, solo se procesa el 200. Sufijos fijos: `""`, `/contact`, `/contact-us`, `/about`, `/about-us`, `/team`, `/our-team`, `/leadership`, `/people`, `/careers`, `/jobs` | funciona sin clave (sin comprobar en webs españolas) |
| DNS MX | `dns.resolver.resolve(dominio, "MX", lifetime=5)` (dnspython) | funciona sin clave |
| Registro mercantil Colorado | `GET https://www.sos.state.co.us/biz/BusinessEntityCriteriaExt.do?searchOption=ENTITY_NAME&searchName=<empresa>`; recorre `<tr>`, si la fila contiene "officer" o "registered agent" guarda las celdas unidas con ` \| `, si contiene "formation date"/"formed" busca una celda con `/` y longitud >=8 | **bloqueada**: mi GET devolvió 403 (5,6 KB). Sin comprobar con otro cliente |
| LLM | LiteLLM `litellm.completion(model=llm_model, temperature=0.7)`; modelo por defecto `ollama/qwen3-coder:32b` | necesita backend (local gratis o de pago) |

Límites y cortesía del repo: pausa 3,0 s entre consultas Google, 0,8 s entre páginas de la misma web, 2,0 s (configurable) entre empresas. No respeta `robots.txt`, no reintenta, no cachea, no hay concurrencia. Se hace pasar por un Chrome real (User-Agent falso), práctica que **no copiaremos**.

Filtros de limpieza de la descubierta: `skip_domains` por **substring** en el dominio (por defecto LinkedIn, Glassdoor, Crunchbase, Indeed, Yelp, Wikipedia, Forbes, ZoomInfo, Apollo, etc.), lista `exclude_companies` por substring en `dominio + título`.

## 4. Lógica central (suficiente para reescribirla)

### 4.1 Extracción de emails y teléfonos
- Regex email: `\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b` sobre `soup.get_text(" ")`. **Solo texto visible**: no mira `href="mailto:"`, ni emails ofuscados, ni JSON-LD, así que pierde muchos emails reales.
- Normaliza a minúsculas y `.strip(".")`, dedupe.
- Basura descartada: sufijos de fichero (`.png .jpg .jpeg .gif .svg .webp .css .js .woff .woff2 .ttf`) y dominios sentry.io, wixpress.com, wix.com, squarespace.com, cloudfront.net, amazonaws.com, googleapis.com, google-analytics.com, googletagmanager.com, facebook.com, fbcdn.net, twitter.com, linkedin.com, instagram.com, youtube.com, vimeo.com, gstatic.com, example.com, domain.com, yoursite.com, email.com. (Defecto: el filtro es `junk in domain`, substring.)
- Clasificación: `generic` si el prefijo (sin dígitos finales) está en `{info, hello, contact, support, sales, admin, office, inquiries, inquiry, help, team, hi, marketing, press, media, careers, jobs, hr, webmaster, noreply, no-reply, postmaster, mail, general, main, enquiries, enquiry}`; si no, `personal`. **No comprueba que el email sea del dominio de la empresa**: un email de un tercero en la web cuenta como personal.
- Regex teléfono: `(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}` (formato EE. UU./10 dígitos; descarta <10 dígitos). **No sirve para España** (9 dígitos, prefijos 6/7/8/9, +34).

### 4.2 Equipo (personas con cargo)
Solo en `/team`, `/our-team`, `/leadership`, `/people`. Dos estrategias:
1. Tarjetas: `div|article|li|section` con clase que case `(team|member|person|staff|bio|employee|leader)` (insensible a mayúsculas). Dentro, busca el primer `h2|h3|h4|h5|strong|b` cuyo texto "parezca nombre"; el cargo es la primera de las 3 líneas siguientes que "parezca cargo".
2. Si salen menos de 3: encabezados `h2|h3|h4` con aspecto de nombre y cargo en el hermano siguiente.
- `_looks_like_name`: 2 o 3 palabras, <=50 caracteres, sin "copyright/privacy/policy/terms/©", **sin stopwords inglesas** (and, or, the, a, an, of, to, be, is, are, for, with, in, on, at, by, from, as, our, your, their, we, they, it, that, us, me, you, him, her, them), última palabra fuera de una lista de sustantivos de negocio (features, solutions, services, products, platform, pricing, team, company, story...), cada palabra empieza en mayúscula y el resto son letras (se permiten `-` y `'`). Rechaza "JANE DOE" y nombres con acentos o partículas ("de la", "del", "van") por la lista de stopwords y `isalpha` (aunque `isalpha` en Python sí acepta tildes; el problema son las partículas "de", "la" y los apellidos compuestos). Para España habría que reescribirlo.
- `_looks_like_title`: <=120 caracteres y contiene alguna de: ceo, cto, coo, cio, cpo, founder, president, owner, director, manager, engineer, designer, lead, head, officer, vp, vice president, chief, principal, analyst, developer, architect, consultant, marketing, sales, product, operations, finance, hr (substring: "hr" casa con "three", "lead" con "leader"...).
- Tope: 50 personas por página.

### 4.3 Señales
- **Señal de compra**: por cada keyword de la lista (por defecto: ai, artificial intelligence, machine learning, ml, computer vision, deep learning, neural network, automation, automated, llm, generative ai, gen ai, data science, analytics, predictive, nlp, natural language, chatbot, rag, agent, robotics, digital transformation), `if keyword in texto.lower()` sobre el texto de todas las páginas. Lista **configurable**, que es el único punto realmente reutilizable: la idea de "keywords por campaña". Falsos positivos masivos garantizados por substring corto (`ai`, `ml`, `rag`, `agent`).
- **Contratación**: si `/careers` o `/jobs` devuelven 200, `has_careers_page = True` aunque sea una página vacía o una redirección a la home; los cargos se sacan de `h1-h4, a` con texto que "parezca cargo" (hasta 20). Los títulos de ofertas **no se usan en la puntuación ni el email**.
- **Nombre de empresa**: si la fuente fue Google, toma el `<title>` de la home y corta por el primer separador de la lista `| – — " - " :`.

### 4.4 Patrón de email y derivación
`_infer_pattern_from_email(local)`:
- contiene `.` con 2 partes alfabéticas: `{f}.{last}` si la primera es 1 letra y la segunda >1; `{first}.{l}` si es al revés; si no `{first}.{last}`.
- contiene `_` con 2 partes: `{first}_{last}`; con `-`: `{first}-{last}`.
- solo letras: `{first}` si longitud <=6, si no `{first}{last}`. (Heurística de longitud arbitraria: "fcastillo" y "jgarcia" quedan como `{first}{last}`, no `{f}{last}`; **el patrón `{f}{last}` que anuncia el README no se infiere nunca**.)
`detect_email_pattern(emails, domain)`: solo cuenta emails del propio dominio, vota; devuelve el más votado si tiene >=2 votos **o** si hay un único patrón distinto (un solo email basta). Si no hay votos, devuelve vacío.
`run_email_derivation` por lead:
1. `has_mx_record = check_mx(dominio)`.
2. patrón = detectado; **si vacío y hay MX, patrón por defecto `{first}.{last}`**.
3. candidatos = `team_members` + `sos_officers` (cada officer es un string `"Nombre | Cargo | ..."`), ordenados por `rank_dm` (índice de la primera coincidencia en `target_titles`; 999 si no hay).
4. para los 5 primeros: `derive_email` limpia el nombre con `re.sub(r"[^A-Za-z\-\s]","",name)` (**borra acentos y ñ**: "José" pasa a "Jos"), toma primera y última palabra en minúsculas, aplica `pattern.format(first=, last=, f=first[0], l=last[0])`; descarta duplicados y los que ya están en `personal_emails`.
- `is_decision_maker`: substring de cualquiera de `target_titles` en el cargo (por defecto 28 títulos: ceo, cto, coo, cio, cpo, founder, co-founder, president, owner, vp ..., head of ..., director of engineering/technology/operations).

### 4.5 Fórmula de puntuación (0-100, redondeada y limitada a 100)
Pesos por defecto: alcanzabilidad 30, tamaño 25, decisor 15, compra 15, crecimiento 10, teléfono 5.

| Componente | Reglas (fracción del peso) |
|---|---|
| Alcanzabilidad de email | hay emails derivados 1,00; hay personales 0,83; solo genéricos y MX 0,33; solo genéricos sin MX 0,17; nada 0 |
| Tamaño | `est_employees<=0` 0,40; dentro de `ideal_min..ideal_max` (20-150) 1,00; dentro de `min..max` (10-500) 0,60; fuera 0,20 |
| Decisor | algún miembro con cargo decisor 1,00; hay equipo sin decisor 0,53; solo officers del registro 0,33; nada 0 |
| Señales de compra | >=3 keywords 1,00; 1-2 0,67; 0 0,20 (nunca 0) |
| Crecimiento | `has_careers_page` +0,70; sociedad constituida hace entre 1 y 8 años (según `sos_formed_date` en `%m/%d/%Y`) +0,30 |
| Teléfono | cualquier teléfono encontrado: peso completo |

Ordena por puntuación descendente; el desempate es el orden de inserción (sin regla). Las fracciones son arbitrarias y no están calibradas con datos.

### 4.6 Salida (CSV)
`_pick_best_email`: derived > personal > generic (primer elemento). Decisor: primer miembro cuyo cargo case con `target_titles`, si no el primer officer. Ver columnas en sección 6. Persiste checkpoint JSON (`save_state`/`load_state`) por dominio.

## 5. Prompts literales que usa

Solo hay **uno** (sistema, LLM opcional). Literal:

```
You are an expert B2B cold-email copywriter. Produce a
concise, personalized outreach email (max 120 words) that references specific
signals from the recipient's company. Avoid superlatives, avoid "I hope this
email finds you well", avoid emojis. Use plain English. Output only the email
body — no subject line, no signature block.
```

Mensaje de usuario (plantilla literal, recortada): 
```
Recipient: {name} ({dm_title or 'decision maker'}) at {lead.company}
Company context:
- Description: {lead.description or 'n/a'}
- Team size (est.): {lead.est_employees or 'unknown'}
- Location: {lead.location or 'n/a'}
- AI/tech signals: {', '.join(lead.ai_keywords_found) or 'none detected'}
- Actively hiring: {lead.has_careers_page}
Your pitch:
- One-liner / Credibility / Relevant wins / Call to action / Sender
```

Plantilla sin LLM (cero dependencias): saludo `Hi {nombre},` + gancho + `reaching out because {one_liner en minúsculas}` + credibilidad + una "win" + CTA + firma. El gancho se elige por cascada: `has_careers_page` -> "I noticed {empresa} is actively hiring"; si no, primera keyword -> "I see you're working with {keyword}"; si no, plantilla <=30 empleados -> "As a growing team of ~N"; si no -> "I've been following what {empresa} is building". La "win" es la primera, o la última si hay términos de visión (`computer vision, quality, inspection, defect, image`). Asunto fijo: `AI for {empresa} — quick question` (**no sirve genérico**: está atado a IA). Fallback: si falla el LLM, plantilla.

Observación: el prompt no incluye pruebas de que la información sea real; el modelo puede inventar un "dato" del destinatario. No hay comprobación posterior.

## 6. Modelo de datos

Pydantic `Lead` (clave en el diccionario = dominio sin `www.`):
- Identidad: `company`, `website`, `location`, `est_employees` (int, 0 = desconocido), `description`, `source` (`"seed"` | `"google_discovery"`).
- Contactos: `generic_emails[]`, `personal_emails[]`, `derived_emails[]`, `phones[]`.
- Inteligencia: `email_domain`, `email_pattern` (plantilla tipo `{first}.{last}`), `has_mx_record`.
- Personas: `team_members[] {name, title}`, `sos_officers[]` (strings `"Nombre | Cargo | ..."`), `sos_formed_date`.
- Señales: `ai_keywords_found[]`, `has_careers_page`, `career_titles[]`, `pages_scraped`.
- Derivados: `lead_score` (0-100), `email_draft`.

`Config`: `campaign_name`, `discovery_queries[]`, `value_prop {your_name, your_title, your_company, one_liner, credibility, relevant_wins[], cta}`, `min/max_employees` (10/500), `ideal_min/ideal_max` (20/150), `exclude_companies[]`, `skip_domains[]`, `sos_state`, `buying_signal_keywords[]`, `target_titles[]`, `request_delay_seconds` (2.0), `max_google_results_per_query` (15), `scoring` (pesos), `llm_enabled`, `llm_model`.

CSV de salida (`CSV_COLUMNS`): `lead_score, company, website, location, est_employees, best_email, email_type, best_phone, decision_maker_name, decision_maker_title, derived_emails, personal_emails, generic_emails, all_phones, email_pattern, has_mx_record, ai_keywords, has_careers_page, team_members_found, sos_officers, sos_formed_date, email_draft, source, outreach_status, outreach_date, outreach_channel, outreach_notes, follow_up_date`.

**Estados**: no hay máquina de estados. `outreach_status/date/channel/notes` y `follow_up_date` son **columnas vacías** que el usuario rellena a mano; el repo no las lee ni las valida. No hay deduplicación entre ejecuciones, ni ID estable más allá del dominio, ni historial.

## 7. Qué necesita de pago y alternativa gratis

El repo **no exige ninguna clave de pago**. Todo es scraping + DNS:
- Dinero: solo el LLM opcional (LiteLLM con Claude/OpenAI) o gratis con Ollama local. En nuestro caso el LLM ya es Claude Code: **no hace falta LiteLLM**, la redacción la hace la propia skill.
- El "pago oculto" es otro: descubrir por Google HTML ya no funciona sin navegador o sin API (SerpAPI, Google Programmable Search; sin comprobar precios). **Alternativas gratis para España**: búsqueda web nativa de Claude Code, OpenStreetMap/Overpass (negocios con teléfono y web), páginas de Google Maps vía navegador (sin comprobar), Páginas Amarillas, directorios sectoriales y colegios profesionales; registros públicos (BORME/Registro Mercantil, sin comprobar acceso programático) en lugar de la SOS de Colorado.
- Verificación real de buzón (que el repo no hace): servicios de pago (ZeroBounce, NeverBounce, Hunter...); gratis: solo MX + detección de catch-all con SMTP RCPT, que es poco fiable desde IPs residenciales (sin comprobar) y está limitado.

## 8. Las 5-8 ideas que merece la pena llevarnos

1. **Detección de patrón de email por votación** a partir de los emails personales hallados en la propia web, y derivación para el decisor. La idea es buena, la ejecución mejorable: añadir `{f}{last}`, `{first}`, quitar acentos con `unicodedata.normalize("NFKD")` (no borrar) y **marcar la confianza** (detectado con >=2 votos / un voto / por defecto). En cazaleads el email es solo uno de cuatro canales.
2. **Rastreo de páginas con lista fija y corta de rutas** + dedupe por dominio. Adaptar a España: `/contacto`, `/contactanos`, `/quienes-somos`, `/sobre-nosotros`, `/equipo`, `/nuestro-equipo`, `/aviso-legal` (en España la razón social, el CIF y a veces el titular están en el aviso legal por ley, es una fuente valiosa y gratuita), `/trabaja-con-nosotros`, `/empleo`, `/politica-de-privacidad` (suele traer el responsable del tratamiento y un email).
3. **Regex y listas de basura de emails** (dominios de analítica y CDN, sufijos de imágenes) y la **clasificación genérico/personal** por prefijo. Ampliar con prefijos en español (`info, contacto, hola, administracion, reservas, pedidos, ventas, comercial, recepcion, atencionalcliente`).
4. **Puntuación transparente por componentes con pesos configurables** que suman 100. Cambiar los componentes por los nuestros: cercanía (distancia en km), canal disponible (dirección, teléfono, WhatsApp, email), señales reales (reseñas, horario, web activa, contratación), encaje con el negocio del usuario. Guardar la explicación por componente en el lead para que el usuario vea el porqué.
5. **Cascada de selección del canal y del gancho por lo disponible** (`_hook`: primero contratación, luego tecnología, luego tamaño, luego genérico) y plantilla sin LLM como fallback. Nosotros: el gancho sale de datos reales del negocio (reseña reciente, falta de web, horario, obra cercana) y se escribe solo con datos comprobados.
6. **Checkpoint por etapa** (JSON por dominio, retomar) y **una CSV final con columnas de seguimiento** (`status, fecha, canal, notas, siguiente contacto`). Nosotros lo hacemos mejor: estados reales (`nuevo, contactado, respondió, cita, ganado, perdido, no contactar`) y fecha de próxima acción obligatoria.
7. **Cada etapa invocable por separado** (`discover`, `scrape`, `score`) con salida intermedia en fichero: encaja con una skill que se puede reanudar.
8. **Pausas y topes por defecto** (0,8 s por página, 2 s por empresa, tope de personas por página, timeouts de 10 s): buena base de cortesía; añadir `robots.txt`.

## 9. Trampas y lo que NO copiar

- **Scraping del HTML de Google**: ya devuelve un muro de JavaScript (probado hoy: 0 resultados) y va contra sus términos. No usar. Búsqueda web nativa y fuentes abiertas en su lugar.
- **User-Agent falso de Chrome** y ausencia de `robots.txt`: identificarse con un UA honesto y respetar `robots.txt`.
- **Emails inventados sin verificar tratados como alcanzables** (puntúan el 100 %), y patrón por defecto `{first}.{last}` si hay MX. Genera rebotes, daña la reputación del dominio y, en la UE, es tratar datos de personas sin base clara. Marcar siempre como "supuesto" y no ofrecerlos como canal principal.
- **Substrings cortos para señales y cargos** (`ai`, `ml`, `hr`, `rag`, `lead`): ruido seguro. Usar límites de palabra (`\b`) y listas por campaña.
- **`est_employees` nunca se calcula** salvo que lo dé la semilla; el 25 % del peso se queda en el 0,40 neutro. No copiar: o se estima con datos reales o no puntúa.
- **Solo `get_text()`**: ignora `mailto:`, JSON-LD (`schema.org` con `telephone`, `email`, `address`, `openingHours`) y enlaces `tel:`/`wa.me`. Aquí hay datos buenos y baratos; leerlos primero.
- **Teléfono solo formato EE. UU.** y nombres con stopwords inglesas: inservibles para España. Reescribir con +34, 9 dígitos que empiecen por 6, 7, 8 o 9 y detección de móvil (6/7) frente a fijo (8/9) para decidir WhatsApp o llamada.
- **`has_careers_page` = 200**: falso positivo con redirecciones; exigir contenido de ofertas.
- **Datos personales**: el repo recopila nombres, cargos y emails de personas sin base legal ni aviso; en España/UE aplica RGPD y LSSI (art. 21, comunicaciones comerciales por email) y, para llamadas, la Lista Robinson y la LGT. Nuestra skill debe preferir datos de **negocio** (teléfono y email de la empresa, dirección) y no enviar nada sola; que el usuario revise y firme los envíos.
- **Registro mercantil**: el módulo `state/colorado.py` es un parser "muy permisivo" de una web que cambia (el propio comentario lo admite) y hoy responde 403. No copiar el parser; la idea de enriquecer con registro oficial vale solo si hay fuente accesible.
- **Sin deduplicación fuzzy** (solo por dominio) y sin fusión de fuentes: nuestro punto fuerte debe ser fusionar por teléfono, dominio, dirección y nombre normalizado.
- **No hay manejo de errores informativo**: cualquier excepción se traga (`except Exception`), la empresa queda con 0 datos y el usuario no sabe por qué. Registrar la razón por lead.
- **El README promete cosas que el código no hace** (patrón `{f}{last}`, `TODO.md`, "autónomo"). Verificar siempre contra el código, no contra el texto de venta.
