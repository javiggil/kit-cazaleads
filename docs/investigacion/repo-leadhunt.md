---
titulo: Ficha del repo Guru-Panda/leadhunt
fecha: 2026-11-22
---

# Ficha: Guru-Panda/leadhunt

Repo: https://github.com/Guru-Panda/leadhunt (público, clonado superficial, solo leído; no se ha instalado ni ejecutado nada). Commit inspeccionado: un único commit visible en el clon superficial ("Fix: strategies vanish after migration"), 2026-06-08. Todo lo de abajo viene del código leído, salvo lo marcado «sin comprobar».

## 1. Qué hace de verdad (frente a lo que promete)

**Promesa (README):** «Multi-tenant outbound lead-generation tool… 10+ free data sources AND discovers new sources on its own… 100+ leads/day per user, fully free, ~60% with verified emails.» El carrusel lo resume como: describe tu ICP, busca en varias fuentes, puntúa y exporta.

**Realidad:**
- Es una **app web SaaS multiusuario** (FastAPI + React + Postgres/SQLite + login con OTP por correo + sistema de créditos), no una librería ni una skill. Tiene un cron horario (APScheduler) que recorre las «estrategias» activas de cada usuario.
- El flujo real: texto libre del usuario (`main_problem`, `ideal_customer`) -> un LLM lo convierte en un ICP estructurado (frases de comprador, subreddits, roles, fuentes recomendadas) -> cada fuente devuelve «borradores de lead» -> filtro barato por palabras -> puntuación por LLM en lotes de 8 -> solo a los que pasan el umbral (0.35 por defecto) se les busca email -> se guarda si hay **algún** modo de contacto -> el usuario marca aprobado/rechazado y eso reajusta la puntuación.
- **Lo que de verdad es: un buscador de «intención de compra expresada en público» en inglés y orientado a software/startups** (Reddit, HN, GitHub issues, StackOverflow, Dev.to, IndieHackers, LinkedIn vía buscador). No es una base de datos de negocios locales. Para negocios con tienda física, restauración, talleres, etc. no sirve tal cual: no hay Google Maps, Páginas Amarillas, registros mercantiles ni nada de España.
- **Brecha con la promesa:**
  - «12 free sources» y la arquitectura del README están desfasadas: el código real (`backend/sources/__init__.py`) tiene 15 módulos activos (github, hackernews, reddit, remoteok, google_cse, bing, linkedin, stackoverflow, devto, indiehackers, apollo, jobs, competitor, events, sites). Los comentarios del propio `__init__` dicen que producthunt, ycombinator, companies_house, indeed y wellfound se **eliminaron el 2026-06-05** («empty keys -> always [], Cloudflare bot-blocked -> always []»), pero el README aún los lista.
  - «100+ leads/day, ~60% verified emails»: no hay ninguna medición en el repo. Las propias comprobaciones que hice (sección 3) indican que varias vías gratuitas de búsqueda ya no funcionan desde una IP normal. Cifra: **sin comprobar / poco creíble**.
  - «Fully free»: el scoring y el ICP dependen de un LLM con clave (Groq y otros con capa gratis y límites diarios). Sin clave, todo cae al heurístico por palabras clave.
  - «Discovers new sources on its own»: existe (`discoverer.py`), pero es el LLM inventando 15 URLs que luego se validan con un GET y un «yes/no» del propio LLM. Calidad dudosa (ver sección 9).
- Tests: 11 ficheros en `backend/tests/` (créditos, scorer por lotes, learning, events, sites, competitor, OTP, purga). Sin CI visible (sin comprobar si hay GitHub Actions: no hay carpeta `.github` en el clon).

## 2. Licencia, actividad y madurez

- **Licencia: ninguna** (`license: null` en la API de GitHub; no hay fichero LICENSE). Sin licencia = todos los derechos reservados: **se puede leer y aprender de las ideas, pero no copiar código literal** a un producto que vendemos. Reescribir desde cero a partir de la descripción de la lógica es lo seguro.
- Actividad: repo creado 2026-05-24, último push 2026-06-08 (descripción: «Built in 9 days»). 34 commits en la API, todos entre esas dos fechas. Estrellas 15, forks 3, issues abiertos 0, no archivado. Datos de la API de GitHub consultada el 2026-11-22.
- Madurez: **prototipo rápido / MVP de un solo autor**, con muchas curas de parches visibles («audit fixes», fallbacks heurísticos, «removed after» en endpoints de diagnóstico). Sin mantenimiento desde junio. Un `leadhunt.db` SQLite está **commiteado en el repo** (110 KB) con filas reales (1 usuario, 3 OTP, 1 estrategia, 28 leads, 3 sync_runs; solo he contado filas, no he leído su contenido): mala práctica y fuga de datos de usuario, no copiar.
- Tamaño: ~16 K líneas (3,5 K del package-lock); backend ~5 K líneas Python.
- Dependencias backend (`requirements.txt`): fastapi, uvicorn, sqlalchemy, psycopg2, pydantic, python-jose, passlib, aiosmtplib, httpx, selectolax, apscheduler, groq, dnspython, email-validator. Opcional (import perezoso): `google_play_scraper`. **No** cumple nuestro «cero dependencias».

## 3. Fuentes de datos y cómo las consulta

Todas son funciones `fetch(icp_params, limit)` que devuelven «borradores de lead» (dicts). Convención de campos: `external_id`, `person_name`, `person_title`, `source`, `source_url`, `source_profile_url`, `source_snippet`, `person_email`, `raw_data{bio,context,...}`, `intent_signals[]`.

Estado de lo que probé yo con GET de prueba (2026-11-22, pocas peticiones, con pausa):

| Fuente | Qué consulta | Prueba hoy |
|---|---|---|
| HN Algolia | `https://hn.algolia.com/api/v1/search` y `/search_by_date`, params `query`, `tags=(comment,ask_hn,story)`, `hitsPerPage` | 200, devuelve JSON sin clave |
| DuckDuckGo HTML | `https://html.duckduckgo.com/html/?q=` | 202 y 0 resultados parseables: **bloqueado / desafío** |
| Mojeek | `https://www.mojeek.com/search?q=` | 200 pero la página es un **Captcha**: bloqueado |
| Reddit | `https://www.reddit.com/search.json?q=...` | **403** con UA de navegador |
| RDAP | `https://rdap.verisign.com/com/v1/domain/example.com` | 200 pero **sin entidad registrant** (solo registrar); `rdap.iana.org/domain/example.io` -> **404** |

Detalle por fuente:

- **Reddit** (`sources/reddit.py`). Sin OAuth: `GET https://www.reddit.com/search.json` con `q`, `sort=new`, `t=month`, `limit=20`, UA de Chrome. Con OAuth (client credentials a `/api/v1/access_token`): `https://oauth.reddit.com/search`. Queries (máx. 8): `subreddit:{sub} {frase}` (3 subreddits x 3 frases), `subreddit:{sub} {keyword}`, `looking for {frase}` y `recommendations {frase}` (si la frase no empieza ya por un prefijo de búsqueda: looking for, recommendations, alternative, best tool, how to find, need a, suggest), keywords sueltas. Un lead por autor (excluye `[deleted]` y AutoModerator). Email: regex sobre título+selftext. Pausa 0,5 s; en 429 duerme 10 s. El lead es la persona que escribió el post; contacto = perfil `reddit.com/user/{autor}`.
- **HackerNews** (`hackernews.py`). Pase 1: busca el hilo «Ask HN: Who is hiring» (`search_by_date`, `tags=story`, título contiene "Who is hiring") y busca dentro con `tags=comment,story_{id}` usando industrias+roles+frases. Pase 2: búsqueda general con las frases. Nota buena: **no inventa** el GitHub desde el nick de HN.
- **GitHub** (`github.py`). `GET /search/issues?q={query} is:issue is:open&sort=created&order=desc` (intención muy alta: gente abriendo issues pidiendo algo), marca `explicit_seeking_signal` si el texto contiene «looking for / need a tool / alternative to / recommend / does anyone / how do i / can i use / feature request». Discussions por GraphQL (`search(type: DISCUSSION)`, requiere token). Búsqueda de usuarios por `github_user_queries`. Con token 5000 req/h; sin él, 403 pronto.
- **StackOverflow** (`stackoverflow.py`). `GET https://api.stackexchange.com/2.3/search/advanced` con `q`, `pagesize<=25`, `filter=withbody`; si 400, reintenta sin filtro. Queries: `looking for {kw}`, `recommend {kw}`, `best tool for {kw}`, `{kw}`, `{industria} tool recommendation`. Clave opcional sube de 300 a 10.000 req/día.
- **Dev.to** (`devto.py`). `GET https://dev.to/api/articles?tag={tag}&per_page<=30`, tags derivadas del ICP (slug de palabras >=4 letras, máx. 8). Débil: busca por etiqueta, no por intención.
- **IndieHackers** (`indiehackers.py`). RSS `https://www.indiehackers.com/feed.xml` y `/posts/feed.xml` (XML con ElementTree, namespaces atom/content/dc), filtra por keywords. Sin comprobar si los feeds siguen vivos.
- **Pool de búsqueda web** (`search_providers.py`). `web_search(query)` prueba en orden: Tavily (`POST https://api.tavily.com/search`, `search_depth=basic`), Brave (`GET https://api.search.brave.com/res/v1/web/search`, cabecera `X-Subscription-Token`), DuckDuckGo HTML (`a.result__a`, desenvuelve `uddg=`, descarta anuncios `y.js`/`ad_domain=`), Mojeek (`.results-standard li`, `a.title`, `.s`), Google CSE (`customsearch/v1`, `num<=10`). Devuelve el primer conjunto no vacío; cada proveedor entra en cooldown (10 min; 60 min Google) tras 429/403/202. Normaliza a `{title,url,snippet}`.
- **LinkedIn** (`linkedin.py`). **Nunca toca linkedin.com**: lanza consultas `site:linkedin.com/in "{rol}" "{industria}"` (3 roles x 2 industrias), `site:linkedin.com/in "{frase}"` (2 frases) y una por keyword, máx. 6 queries, y parsea títulos de resultado: `'Jane Smith - VP of Sales at Acme | LinkedIn'` -> nombre (2-4 palabras alfabéticas; si no, deriva del slug quitando sufijo id), rol y empresa (partiendo por ` - ` y ` at `). Solo URLs `/in/`.
- **Jobs** (`jobs.py`). La empresa que contrata el rol de tu comprador está en modo compra. Queries `site:{ats} "{rol}"` con `jobs.lever.co`, `boards.greenhouse.io`, `jobs.ashbyhq.com`, `apply.workable.com`; el slug de empresa = primer segmento de la ruta; un lead por empresa (`active_hiring_signal`, `company_growth_signal`).
- **RemoteOK** (`remoteok.py`). `GET https://remoteok.com/api` (JSON público).
- **Competitor / switch-intent** (`competitor.py`). Opt-in si hay competidores. Por competidor (máx. 3): queries `"{comp}" alternative`, `switching from "{comp}"`, `"{comp}" complaint OR cancel OR "switched from"`, `site:reddit.com "{comp}" alternative` + reseñas de 1-2 estrellas de Google Play (librería `google_play_scraper`, opcional). Un LLM extrae «quejas»; luego **comprobación de anclaje**: la cita debe aparecer en el texto recopilado (primeros 25 caracteres) o el nombre debe estar en el corpus.
- **Events** (`events.py`). Sin LLM. Webinars (globales): `"{t}" webinar 2026`, `"{t}" online masterclass`. Presenciales (por `target_locations`): `{t} conference {loc} 2026`, `{t} events {loc}`, `site:eventbrite.com {t} {loc}`. Detecta evento por dominio (eventbrite, meetup.com, lu.ma, ticketmaster, confs.tech, 10times, sessionize, dev.events, allevents.in…) o palabra en título (conference, summit, webinar, expo, meetup, workshop, festival, convention, trade show…). Ticketmaster Discovery opcional (`/discovery/v2/events.json`). El «lead» es la oportunidad (asistir/patrocinar/hablar), no una persona.
- **Sites** (`sites.py`). Si el usuario nombra webs: busca `site:{dominio} "{frase}"` y añade `/`, `/about`, `/team`, `/about-us`, `/company`, `/contact`, `/people`; extrae personas con el extractor universal (máx. 4 dominios x 5 páginas).
- **Apollo** (`apollo.py`, de pago): `POST https://api.apollo.io/v1/mixed_people/search` con `person_titles[]`, `q_organization_keyword_tags`, `person_locations[]`, `organization_num_employees_ranges[]` (tramos "1,10", "11,20"…), `contact_email_status[]=verified/likely to engage`; los emails vienen enmascarados (`email_not_unlocked@…`) y se revelan con `POST /v1/people/match` (gasta crédito; tope 25 por proceso).
- **Google CSE** (`google_cse.py`): `customsearch/v1`, 100 consultas/día gratis. Aviso: Google cerró el acceso a CSE a clientes nuevos y la API se descontinúa a 2027 (dato de memoria, **sin comprobar** hoy).
- **Extractor universal** (`universal_extractor.py`): GET de cualquier URL (UA `Mozilla/5.0 LeadHunt/1.0`, timeout 15), selectolax elimina `script, style, nav, footer, header`, texto visible hasta 20.000 caracteres y manda 18.000 al LLM para sacar personas.
- **Scrape del sitio de empresa** (`enrichment/extractors.py`, `scrape_company_contacts`): visita `/`, `/contact`, `/contact-us`, `/about`, `/about-us`, `/team`, `/people` (máx. 4 páginas, timeout 8 s). Extrae `a[href^='mailto:']`, `a[href^='tel:']`, `[data-cfemail]` (decodificación Cloudflare: XOR con el primer byte), y emails del texto visible (solo del mismo dominio). Desofusca «name [at] domain [dot] com».
- **RDAP/WHOIS** (`whois_rdap.py`): root por TLD (`rdap.verisign.com/{com,net}/v1/domain/`, resto `rdap.iana.org/domain/`) y lee la entidad `registrant`. **En la práctica casi inútil** (ver trampas).

## 4. Lógica central (suficiente para reescribirla)

### 4.1 Traducción del ICP (`icp_translator.py`)
Un único prompt (LLM «hq», 1600 tokens) devuelve JSON con: `industries[3-5]`, `target_roles[3-5]`, `buyer_intent_keywords`, **`buyer_phrases` (10-15 frases en primera persona, lenguaje de foro; «el campo más importante»)**, `target_subreddits[3-6]`, `company_size_min/max`, `tech_keywords`, `github_topics`, `github_user_queries`, `google_search_patterns`, `twitter_bio_keywords`, `indeed_job_queries`, `exclude_keywords`, `recommended_sources[3-6]` (de una lista cerrada). Fusiona las frases del usuario (primero) con las del LLM sin duplicados. Si falla el LLM, guarda un ICP de reserva determinista (sección 4.2).

### 4.2 Selección de fuentes por «vertical» (`source_selector.py`)
1. Clasifica el negocio en un vertical por **conteo de palabras clave** en el texto (consumer_local, dev_tools, indie_saas, b2b_saas, agency, professional; empate -> el de más aciertos; ninguno -> professional). Ej. consumer_local: dj, wedding, photographer, restaurant, cafe, salon, gym, plumber, real estate, retail, boutique, local, venue…
2. Orden preferido por vertical, p. ej. `consumer_local = [reddit, bing, google_cse]`, `dev_tools = [github, stackoverflow, devto, hackernews, reddit, indiehackers, apollo, linkedin, jobs, remoteok]`.
3. Usa `recommended_sources` del LLM si existen; si no, la lista del vertical.
4. Añade siempre `hackernews, stackoverflow, devto, github` (porque funcionan desde IP de datacenter sin clave) y **luego quita las fuentes de desarrolladores para consumer_local y professional**. Añade `competitor` si hay competidores, `sites` si hay webs objetivo, `events` si webinars/events activos.
5. Reordena según preferencias aprendidas (liked primero, disliked al final; nunca elimina).

### 4.3 Bucle de sincronización (`cron.py::sync_strategy`)
Por cada fuente, un `SyncRun`:
1. `fetch(icp, limit)` (30 manual / 50 horario).
2. **Dedupe** por `(user_id, source, external_id)` (consulta + restricción única en BD).
3. **`cheap_relevance`** (gratis): construye un texto con nombre, título, empresa, snippet, bio, context y comprueba si contiene **al menos una palabra (>=3 letras)** de `buyer_intent_keywords`, industrias, roles o tech_keywords. Si no hay términos o no hay texto, pasa.
4. **Puntuación por lotes**: trozos de 8 leads por llamada de LLM; presupuesto `LLM_SCORE_BUDGET = 60` llamadas por ejecución (=480 leads). Pasado el presupuesto o con el pool de LLM caído, usa el heurístico y marca `degraded`.
5. Solo si `intent_score >= strategy.intent_threshold` (0.35): `enrich_lead(allow_premium=False)`.
6. **`has_contact`**: guarda si hay email, linkedin, github, twitter **o `source_profile_url`** (basta con el perfil de la plataforma). Esto rebaja mucho el listón de «contactable».
7. `save_lead`; `IntegrityError` = duplicado silencioso.
8. Después ejecuta las **fuentes descubiertas** activas (top 15-20 por `success_rate`), y si no hay, lanza el descubridor. Descubrimiento semanal: lunes antes de las 02:00 UTC.
9. Limpieza diaria a las 03:00 UTC: borra leads con más de `LEAD_RETENTION_DAYS` (90).

### 4.4 Puntuación
Dos caminos según la fuente (`score_lead_smart`):
- **Basadas en post** (reddit, stackoverflow, devto, indiehackers, bing, hackernews): se lee lo que la persona escribió y se juzga si busca comprar ahora (`score_post_for_intent`).
- **Basadas en perfil** (apollo, linkedin, google_cse) y el resto: ajuste de ICP por rol/industria (`score_lead`).
- En ambos hay una versión por lotes (`score_leads_batch`) que es la que usa el cron.

**Etiquetas de señal** (`_signal_label`): >=0.85 «Strong buying signal — highly likely to purchase»; >=0.7 «Strong buying signal»; >=0.5 «Moderate»; >=0.3 «Weak signal — may be worth a soft outreach»; <0.3 «Minimal signal».

**Anclaje anti-alucinación**: `matched_phrases` solo se conserva si cada cita es subcadena literal del contenido (máx. 3).

**Heurístico sin LLM** (`_heuristic_score`), la fórmula reescribible:
```
base = 0.55 si hay señal de perfil (linkedin_icp_match, profile_role_industry_match,
                linkedin_profile_match, apollo_icp_match, verified_contact)
     = 0.50 si hay señal de intención (buyer_intent_post, active_github_issue,
                active_so_question, active_hiring_thread, active_hiring_signal,
                company_growth_signal, intent_match, intent_in_one_liner, email_in_post,
                switch_intent, competitor_complaint, event_opportunity)
     = 0.30 en otro caso
+0.20 si alguna keyword de intención aparece (subcadena, sin mayúsculas)
+0.10 si alguna palabra (>=3 letras) de industria aparece
+0.08 si alguna palabra de rol aparece
score = min(1, base + bonos)
```
Variante post sin LLM: `0.4 + 0.2 si hay keyword de intención`.

**Ajuste por aprendizaje** (`learning.py`), acotado a ±0.15, tras >=3 leads valorados: `+0.05` por cada término «gustado` presente, `-0.06` por cada «no gustado»; fuente gustada `+0.03`, rechazada `-0.05`; señal gustada `+0.04`, rechazada `-0.05`. Los perfiles se calculan así: aprobado = `feedback==1` o estado en {qualified, contacted, liked, won}; rechazado = `feedback==-1` o estado en {rejected, ignored}. Un término es «gustado» si `tasa_aprobados - tasa_rechazados >= 0.34` (tasas normalizadas por el número de leads de cada grupo) y aparece en >=2 leads; igual en negativo. Fuente gustada si `(a-r)/(a+r) >= 0.4` con >=2 muestras; rechazada si `<= -0.4`. Señal: diferencia absoluta >=2. Además se inyecta un párrafo al prompt: `LEARNED USER PREFERENCES (weigh these — the user has APPROVED leads mentioning: …; the user has REJECTED leads mentioning: …). Nudge scores toward approved-style leads and away from rejected-style ones.`

### 4.5 Cadena de enriquecimiento de email (`enrichment/email.py`)
Orden con cortocircuito:
1. Email ya presente en la fuente (si no es genérico `noreply/no-reply/notifications/support/info/hello/team`; ojo, **descarta info@ y hello@**, que para pymes españolas suelen ser el único contacto real).
1b. Apollo unlock (solo premium).
2. Scrape del sitio de la empresa (sección 3) y se elige el email «personal» (el que contiene nombre o apellido en la parte local); teléfonos desde `tel:`.
2b. RDAP registrante.
3. Emails de commits públicos de GitHub (`/users/{u}/events/public` -> `payload.commits[].author.email`, descartando `noreply` y `users.noreply.github.com`). No se usa para fuentes «especulativas» (hackernews, reddit).
4. Hunter email-finder (premium, con guarda de cuota: consulta `/v2/account`, deja 3 de reserva; 25 búsquedas y 50 verificaciones/mes gratis). `verified` si score>=80 o `verification.status == "valid"`.
5. **Adivinar patrón** (última opción) solo si el dominio tiene MX: `nombre.apellido@`, `nombre@`, `inicialapellido@`, `nombreapellido@`, `nombre_apellido@`, `apellido.nombre@`, `apellidoinicial@`. Se guarda **solo el primero** como no verificado; con Hunter verifier se prueba y, si es inválido, se intentan los 2 siguientes.
6. URL de LinkedIn: búsqueda `site:linkedin.com/in "{nombre}" "{empresa}"` en Mojeek; **solo acepta** si el slug contiene nombre **y** apellido.

**Confianza de email (0-1)** por origen: source_text 0.92, company_site 0.85, github_commit 0.85, apollo 0.90, hunter 0.80, hunter_verified 0.90, whois 0.65, pattern_guess 0.35, desconocido 0.5; `verified` fuerza >=0.90; **sin MX o A -> tope 0.20**.

**Comprobación MX gratis** (`domain_has_mx`): resuelve MX; si no hay, cae al registro A (RFC 5321); si el DNS falla por error transitorio devuelve True (no penaliza). Caché por proceso. `smtp_verify` (RCPT TO al puerto 25) existe pero no se usa en la ruta principal porque el puerto 25 saliente suele estar bloqueado.

### 4.6 Descubridor de fuentes (`discoverer.py`)
1 llamada al LLM para listar 15 fuentes nuevas con una lista de «NO sugerir» (muertas, SPA con JS, bloqueadas, de pago) y de «preferir» (directorios abiertos, ponentes de conferencias, show notes de podcast, meetup). Cada URL se resuelve (sustituyendo `{role}`, `{location}`, `{keyword}`), se hace GET (timeout 6, debe dar 200 y >500 caracteres) y se pregunta al LLM «yes/no» sobre un extracto de 2000 caracteres. Las aceptadas se guardan en `DiscoveredSource` y se reejecutan con el extractor universal. Auto-limpieza: `status=broken` si `runs>3` y 0 leads; borrado si `runs>=5`, 0 leads y broken; no penaliza si el LLM estaba caído.

### 4.7 Extractor universal anti-alucinación
Tras pedir al LLM las personas de una página, **descarta** las que no tengan su nombre o email literalmente en el texto de la página. Es la comprobación más reutilizable del repo.

### 4.8 Créditos (`credits.py`)
Libro mayor append-only (`CreditTransaction`: amount, action, lead_id, balance_after, note). Con `BILLING_ENABLED=False` registra 0 y la nota «would cost N» (modo prueba). Costes: desbloquear contacto 2, exportar 1; 100 créditos de bienvenida. No nos hace falta.

### 4.9 Pool de LLM (`llm_providers.py`)
Todos los proveedores hablan el formato OpenAI `/chat/completions` con httpx: Groq (`llama-3.1-8b-instant` rápido / `llama-3.3-70b-versatile` calidad), Gemini (`gemini-2.0-flash-lite` / `gemini-2.0-flash` vía `generativelanguage.googleapis.com/v1beta/openai`), Cerebras, OpenRouter (`:free`), Together. En 429, cooldown de 5 min y salta al siguiente; en 401/403, 1 h. `temperature=0.3`. `llm_json` quita fences ```, extrae el `[...]`/`{...}` más externo y **repara arrays truncados** cortando en la última `},`. (Los nombres de modelos son de junio de 2026; sin comprobar que sigan vigentes.)

## 5. Prompts literales que usa (extractos)

Los prompts están en inglés y piden «ONLY valid JSON». Extractos cortos (el resto, parafraseado):

- **Traductor de ICP:** «`buyer_phrases`: THE MOST IMPORTANT FIELD. 10-15 realistic phrases a prospect would actually TYPE/POST online when they need what we offer. These are FIRST-PERSON expressions of an active need — not industry jargon. Write as natural forum/social language.» Incluye ejemplos (carga de servidores, DJ de bodas: «can anyone recommend a good wedding DJ», «how much does a wedding DJ cost»). También: «`recommended_sources`: CRITICAL — pick 3-6 source names from this exact list…».
- **Puntuación de post (intención):** «Score this post/question for BUYER INTENT — how likely is the author to be actively seeking our solution? … HIGH score (0.8-1.0): actively looking for this type of product/service, asking for recommendations, describing a problem we solve, ready to spend. LOW score (0.0-0.3): general discussion, off-topic, author is NOT a potential buyer.» Salida: `{intent_score, summary, matched_keywords, signals}`.
- **Puntuación de perfil:** «Score this person 0.0-1.0 as a potential customer AND extract proof… Be RIGOROUS — never make up phrases not in the content… `matched_phrases` MUST be verbatim substrings of the content above. Up to 3. Empty list if nothing matches. Score 0.8-1.0 if you can quote phrases showing CLEAR buyer intent. 0.5-0.7 solid industry/role match, even without explicit intent. 0.3-0.5 sparse. 0.0-0.2 clearly off-topic.»
- **Lote:** «Score EACH entry 0.0-1.0 as a potential customer for our ICP… Return ONLY a JSON list — exactly one object per entry index: `[{"i": 0, "intent_score": 0.0, "summary": "one sentence referencing what they said", "signals": ["tag"]}]`… Be rigorous.» (contenido cortado a 400 caracteres por entrada).
- **Búsqueda web -> leads (`bing.py`):** «You are a lead researcher. From the web-search results below, extract PEOPLE or COMPANIES that match this customer profile… ONLY include results that genuinely match — skip generic articles, listicles, "how to" guides, and directories with no specific named entity.»
- **Competidor:** «find PEOPLE or COMPANIES who are unhappy with {comp} or looking to switch away… `complaint` MUST be a quote that appears in the mentions above.»
- **Extractor universal:** «Extract people who could be leads for this business from the page below… ONLY include people who plausibly match the ICP. Skip irrelevant ones. Max 30 people per page. Empty list if no fits.»
- **Validación de fuente descubierta:** «Does this page contain real people/companies that could be sales leads? Reply ONLY 'yes' or 'no'.»
- **Email en frío (`outreach.py`):** «Opening line: reference something CONCRETE from the snippet above… NEVER use "I came across your profile" or "I noticed you" or any generic opener… max 110 words… Low-pressure CTA ("worth a 15-min chat?")… Sound HUMAN, not templated.» Formato: `SUBJECT: <subject>` + cuerpo. (En cazaleads no enviamos nada: reutilizar la idea para guion, no para envío.)

## 6. Modelo de datos

Tablas (`models.py`, prefijo `leadhunt_`):
- **users**: id, email, hashed_password, is_verified, full_name, role, location, bio, company_name, company_website, employee_count, credits (def. 100), created_at.
- **email_otps**: código de 6 dígitos, used, created_at.
- **strategies**: id, user_id, title, main_problem, ideal_customer, keywords[], buyer_phrases[], target_locations[], target_company_size[], target_roles[], target_industries[], competitors[], target_websites[], event_keywords[], webinars_enabled, events_enabled, learning_profile{}, raw_icp_params{} (todo el JSON del traductor), intent_threshold (0.35), is_active.
- **discovered_sources**: strategy_id, name, type (directory|forum|community|search|jobboard|listing|blog|conference|awards), url_pattern, access_method (scrape_html|api|rss|sitemap), status (pending|active|broken), leads_found_total, runs, success_rate, last_run_at, last_error.
- **leads**: UNIQUE(user_id, source, external_id). Campos: person_name/title/location, person_linkedin_url/github_url/twitter_url, **person_email, email_verified, email_source (source_text|company_site|github_commit|whois|pattern_guess|hunter|hunter_verified|apollo), email_confidence (0-1)**, person_phone + phone_source (apollo|company_site), **proveniencia** source_url (el post), source_profile_url (el perfil), source_snippet (el texto que disparó el match), company_name/domain/size/industry, is_unlocked, **intent_score, intent_signals[]**, raw_data{} (más matched_phrases, matched_keywords, ai_summary, signal_label), outreach_template, **status** (def. «new»; usados: new, qualified, contacted, liked, won, rejected, ignored), feedback (1/-1/null).
- **sync_runs**: strategy_id, source, status (running|ok|error), leads_found, started_at, finished_at, error.
- **credit_transactions**: ver 4.8.

Observación: el modelo es de **personas** con email como clave de utilidad. No tiene dirección postal, coordenadas, horario, categoría de negocio, rating, ni «canal recomendado». Para cazaleads hace falta un modelo de **negocio/lugar** con fusión entre fuentes.

## 7. Qué necesita de pago y alternativa gratis

| Pieza | Qué hace en leadhunt | Pago / clave | Alternativa gratis para cazaleads |
|---|---|---|---|
| LLM (Groq, Gemini, Cerebras…) | ICP, scoring, discoverer, extractor | Claves con límite diario | **El propio Claude Code que ejecuta la skill** hace el rol del LLM: cero claves. Los pasos «LLM» pasan a ser instrucciones en la skill |
| Apollo | Base de contactos B2B | De pago (50 exports/mes gratis) | Scrape de la web del negocio (mailto/tel/JSON-LD), directorios públicos |
| Hunter | Finder/verificador de email | 25+50/mes gratis | Comprobación MX + scrape + patrón marcado como «no verificado» |
| Google CSE | Búsqueda `site:` | 100/día gratis, API en retirada (sin comprobar) | `WebSearch` nativo del agente + `fetch` |
| Tavily / Brave Search | Búsqueda web | ~1.000 y ~2.000 consultas/mes gratis | Igual: la búsqueda web integrada |
| Reddit OAuth | Evitar el 403 | Clave gratuita pero de app | Solo si Reddit importa al negocio; en España poco útil |
| GitHub token | Subir el límite | Gratis (PAT) | Irrelevante para negocios locales |
| Ticketmaster | Eventos | Clave gratis | Búsqueda web de eventos locales |
| SMTP/Brevo/Resend | OTP de login | Claves | No hay login en nuestra skill |
| Postgres Railway + Vercel | Hosting | Pago | Ficheros locales (CSV/JSON/SQLite del estándar de Python) |

## 8. Las 5-8 ideas que merece la pena llevarnos

1. **Frases de comprador en primera persona como entrada de búsqueda** (el «buyer_phrases»). Adaptado a España: «busco fontanero urgente», «alguien que recomiende…», «presupuesto para…», no jerga sectorial. Sirve para foros, Reddit, Google y grupos públicos.
2. **Embudo barato -> caro**: dedupe -> filtro por palabras (gratis) -> puntuar -> **enriquecer solo a los ganadores**. Ahorra peticiones y tokens. En cazaleads: no scrapear la web de 500 negocios, solo la de los 40 mejores.
3. **Proveniencia y confianza por dato**: cada email lleva `email_source` y `email_confidence` (tabla de la sección 4.5; MX ausente -> tope 0.2). Extender a teléfono, dirección y web: cada campo con su origen, fecha y confianza. Es lo que permite decidir el canal por cercanía sin mentir.
4. **Puerta MX gratis** para no guardar emails imposibles + desofuscación `[at]/[dot]` + decodificar `data-cfemail` + `mailto:`/`tel:` + páginas `/contacto /about /equipo` (en español: `/contacto`, `/quienes-somos`, `/equipo`, `/aviso-legal`, que en España **obliga a publicar datos del titular**, LSSI).
5. **Anclaje anti-alucinación**: aceptar solo personas/citas cuyo texto aparece literalmente en la página o en la fuente. Aplicable a cualquier extracción hecha por el agente.
6. **Aprendizaje por feedback acotado** (±0.15): tras 3 valoraciones, términos y fuentes que gustan/no gustan reajustan el orden. En cazaleads sería: «he descartado 3 peluquerías de cadena» -> baja las cadenas. Persistir en un JSON local, reversible.
7. **Señales de intención no obvias**: empresa que **contrata** el rol del comprador (ATS), cliente **descontento con un competidor** (alternativas, reseñas de 1-2 estrellas), **eventos/ferias** donde estará el comprador. En España: ofertas en InfoJobs/LinkedIn, reseñas negativas en Google Maps del competidor, ferias sectoriales.
8. **Selección de fuentes según el negocio** (clasificar vertical por palabras clave + un guardarraíl duro «nunca fuentes de desarrolladores para un negocio local») y **degradación elegante** (si no hay LLM/búsqueda, heurístico en vez de fallar; cooldown por proveedor tras 429). Aplicable a nuestro «por defecto Python estándar; extras opcionales».

## 9. Trampas y lo que NO copiar

- **Sin licencia**: no copiar código; reescribir desde la lógica.
- **Muy centrado en inglés y en tecnología**: casi todas las fuentes (HN, SO, Dev.to, IH, GitHub, RemoteOK, ATS Lever/Greenhouse) no tienen nada de negocios locales españoles. Cero Google Maps, Páginas Amarillas, Registro Mercantil/BORME, directorios (Cylex, Infoempleo…), OpenStreetMap/Overpass. Aquí cazaleads tiene el hueco.
- **Fuentes gratuitas frágiles**: hoy DuckDuckGo HTML (202), Mojeek (captcha) y Reddit sin OAuth (403) fallan desde una IP normal; el propio código lo admite («web-search engines block server IPs»). No construir sobre scrapear buscadores.
- **RDAP/WHOIS casi inútil**: verificado hoy, la respuesta de `.com` no trae registrante (RGPD) y `rdap.iana.org/domain/…` da 404 para dominios de segundo nivel; ya anunciado como confianza 0.65, que está inflada. No copiar.
- **Adivinar emails por patrón**: confianza 0.35, no verificable sin SMTP; **descarta `info@`/`hello@`** cuando en pymes son justo el contacto real. En España además la LOPDGDD/LSSI exigen cautela: un patrón adivinado hacia una persona física es dato personal inventado. No guardar como si fuese un dato; en cazaleads, mejor teléfono/visita.
- **`has_contact` acepta cualquier URL de perfil**: genera listas llenas de «leads» a los que no se puede escribir fuera de la plataforma. No copiar ese listón.
- **Un lead por autor/persona**: no hay entidad «negocio» ni fusión entre fuentes (la unicidad es `(user, source, external_id)`, así que la misma empresa aparece varias veces). Es justo lo que cazaleads debe hacer distinto: fusionar por teléfono, dominio, dirección y nombre normalizado.
- **Nada de decisión de canal, ruta, horario ni guion de visita/llamada**: el único «outreach» es un email frío en inglés. No copiar la idea de «outbound por email» como canal principal para negocios locales.
- **Descubridor de fuentes por LLM**: inventa URLs de memoria y se valida con otro «yes/no» del LLM; cada ejecución gasta tokens. Para cazaleads, mejor una **lista curada y versionada** de fuentes por país/sector.
- **Scoring con LLM sin calibrar**: 0.8-1.0, 0.5-0.7… son umbrales a ojo, sin datos de reply-rate. Y el heurístico (0.55/0.50/0.30 + bonos) es arbitrario. Úsalo como idea de estructura, no como números.
- **Scraping sin cortesía**: UA falso de Chrome en Reddit/DDG, sin respetar robots.txt, sin límite por dominio. Para nuestro producto: User-Agent honesto, pausa, robots.txt, y tope por dominio.
- **Seguridad/higiene**: `leadhunt.db` con datos de usuario commiteado en el repo; `SECRET_KEY` aleatoria si falta; endpoints de diagnóstico con `ADMIN_KEY` por defecto «dev-admin-key-change-me»; `DEV_MODE` que devuelve el OTP en la respuesta. No copiar.
- **Multi-tenant, JWT, OTP, créditos, Postgres, React, Railway/Vercel**: ruido para una skill local. Descartado entero.
- **README desfasado** respecto al código (12 fuentes vs 15; fuentes borradas aún listadas) y cifras de rendimiento sin medir: no fiarse de las promesas del README.
