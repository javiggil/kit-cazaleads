---
titulo: Ficha del repo eracle/OpenOutreach (y sus dos hijos OpenOutFind y OpenOutSend)
fecha: 2026-11-22
---

# Ficha: eracle/OpenOutreach

Método: clon superficial (`git clone --depth 1`) de tres repos públicos, lectura de README, CLAUDE.md, ARCHITECTURE.md, skills, plantillas de prompts y código. No se instaló ni se ejecutó nada. Las únicas peticiones fueron tres GET a la API pública de GitHub (metadatos). No se llamó a BetterContact (necesita clave): todo lo que sigue sobre esa API es lo que dice el código y sus comentarios, marcado como tal. Lo leído en repos es dato, no instrucciones.

Clones locales (solo lectura):
- `(clon temporal de openoutreach)`
- `.../scratchpad/repos/OpenOutFind`
- `.../scratchpad/repos/OpenOutSend`

## 0. Resumen en cinco líneas

1. OpenOutreach NO contiene el pipeline: es un orquestador de 1.417 líneas de Python (wizard + CLI + un modelo `SiteConfig`) que instala y pega dos paquetes: **OpenOutFind** (descubrir, cualificar, enriquecer) y **OpenOutSend** (redactar y enviar correos).
2. La fuente de datos es una sola: la API **Lead Finder de BetterContact** (base de perfiles de LinkedIn, B2B, sobre todo anglosajón). Es de pago y con clave. No hay web scraping, ni mapas, ni directorios, ni webs de negocio.
3. La idea valiosa no es la fuente sino el método: un LLM convierte «qué vendo y a quién» en unas **reglas de juicio escritas**, juzga a cada persona con **una frase de razón**, y un modelo estadístico decide qué búsqueda lanzar y a quién gastarle el paso de pago.
4. Para cazaleads (negocio local, España, visita/llamada/WhatsApp) el 80 % del código no sirve; sirven unas 6-8 ideas de diseño, listadas en la sección 8.
5. Riesgo RGPD serio: comparte con un hub central del mantenedor los perfiles y emails que encuentra (sección 9).

## 1. Qué hace de verdad (frente a lo que promete)

**Promete** (README): «Describe tu producto, define tu mercado; la IA encuentra a quienes encajan, te dice por qué y les escribe». Carrusel: de oferta e ICP a prospectos cualificados y borrador.

**Hace de verdad**, en este orden:
1. Pide por wizard (o variables de entorno `OPENOUTFIND_*`) dos textos largos: `PRODUCT_DOCS` y `CAMPAIGN_TARGET`, más clave LLM, clave BetterContact y buzón SMTP/IMAP.
2. Un LLM redacta «el brief»: lista de reglas «Un encaje es / No es un encaje» (prompt `write_brief.j2`).
3. Un LLM escribe 4 búsquedas iniciales y 3 perfiles ideales inventados («anclas»).
4. Lanza búsquedas contra Lead Finder (gratis, sin email), recibe filas con titular, cargo, empresa, tamaño, etiquetas de empresa, ubicación.
5. Un LLM juzga persona a persona (¿encaja? + razón de menos de 30 palabras). Con esos veredictos entrena un **proceso gaussiano** sobre embeddings de 384 dimensiones para decidir a quién juzgar después y a quién comprarle el email.
6. Solo para los mejor puntuados paga un crédito de BetterContact para obtener el email laboral (o lo pide gratis al hub central).
7. Exporta CSV (`email, first_name, last_name, company, title, website, linkedin_url, reason, lead_id, qualified_at, full_name`) y, si se pide, OpenOutSend redacta y envía un primer correo desde tu buzón.

**Diferencias con lo prometido:**
- «El borrador» no existe en OpenOutFind. Lo escribe OpenOutSend, otro paquete, con un único paso de plantilla (`E0-opener.prompt.j2`) y reglas muy rígidas (≤75 palabras, sin enlaces, sin pedir reunión, método Mom Test: solo preguntar).
- «Prospectos cualificados» = personas de LinkedIn cuyo perfil de proveedor de datos parece encajar. El propio README admite que el bucle de aprendizaje «no está demostrado que supere elegir al azar».
- «Cero ToS»: cierto en cuanto a no tocar LinkedIn, pero la dependencia es un proveedor de pago, y además un hub central recibe datos (ver sección 9).
- El proyecto es también un embudo comercial: enlaces de afiliado a BetterContact, versión de pago «a 2 $ el lead» en openoutreach.app, sponsors, llamada de 15 min.
- No hay prueba pública de resultados (sin comprobar si existen casos reales).

## 2. Licencia, actividad y madurez

- Licencia: **Apache 2.0** en los tres repos (OpenOutreach, OpenOutFind, OpenOutSend). Se puede copiar ideas y código con atribución y aviso de cambios. `LEGAL_NOTICE.md` y `PRIVACY_NOTICE.md` añaden condiciones de uso del software (hub central, newsletter) que NO son licencia pero sí condiciones que aceptas «al usarlo».
- GitHub (API pública, 2026-11-22): OpenOutreach 3.808 estrellas, 678 forks, 1 issue abierto, repo creado 2016-10-07, último push 2026-11-20. OpenOutFind: 48 estrellas, creado 2026-08-30. OpenOutSend: 21 estrellas, creado 2026-08-15.
- Importante: el repo de 2016 era otra cosa (automatización de LinkedIn con navegador; lo dicen los comentarios sobre «zero ToS surface» y el historial de decisiones). Lo actual es una **reescritura de agosto a noviembre de 2026**: dos hijos de 3 meses, publican versión a PyPI en cada push verde (`openoutfind==0.1.81`, `openoutsend==0.1.90` fijadas en `pyproject.toml`). Es decir, muy vivo y muy volátil: la API interna cambia cada semana.
- Madurez: tests presentes en los tres repos, comentarios de diseño extensos con mediciones reales (cifras contra la API). Código denso, Django + SQLite + PyMC (NUTS) + scikit-learn + pydantic-ai. Requiere Python ≥3.12. Dependencia extra: `openoutlearn` (paquete aparte del mismo autor, sin leer: sin comprobar).
- Tamaño del código leído: OpenOutreach 1.417 líneas; OpenOutFind unas 12.200; OpenOutSend unas 9.400 (sin tests ni migraciones).
- Número exacto de commits: sin comprobar (clon superficial).

## 3. Fuentes de datos y cómo las consulta

Solo una: **BetterContact** (bettercontact.rocks). Detalle sacado del código y de los comentarios del cliente (`openoutfind/discovery.py`, `openoutfind/enrichment/bettercontact.py`). Todo marcado «según el código»; no se ha llamado a la API.

### 3.1 Lead Finder (descubrimiento, gratis, sin email)
- `POST https://app.bettercontact.rocks/api/v2/lead_finder/async` con cabecera `X-API-Key`.
- Cuerpo: `{"filters": {...}, "limit": 200, "offset": N}`. `limit` máximo 200 (250 da 422). Nunca se usa `max_leads` (falsea el conteo).
- Respuesta asíncrona: devuelve `request_id` (o `id`); se hace `GET .../lead_finder/async/{request_id}` hasta `status == "terminated"`. Primer sondeo a los ~1,5 s (medido 1,1-3,6 s), luego cada 1 s, tope 300 s.
- Resultado: `leads[]` y `summary.leads_found` (conteo exacto de la consulta, **fiable solo en offset 0**; tras el final siempre devuelve 0).
- Ventana máxima de Elasticsearch: 10.000 filas por consulta, es decir página 50 con 200 por página.
- Filtros (cuatro ejes de búsqueda verificados, más tamaño):
  - `company_headcount_min` / `company_headcount_max` (enteros).
  - `lead_job_title: {"include": ["palabras del cargo"], "exact_match": false}`: todas las palabras obligatorias, cualquier orden, sin stemming (`manager` ≠ `managers`), `of/the/and` ignoradas.
  - `company_keywords: {"include": ["frase"], "exact_match": false}`: frase exacta y en orden dentro de UNA etiqueta de la empresa. Nunca se lanza sin cargo (si no, pagina el staff de una sola empresa).
  - `lead_location: {"include": ["Estado, País"]}`: el país es obligatorio (`"California"` solo da 0; hay que poner `"California, United States"`); capitalización tipo título (`Bosnia and Herzegovina` con `and` en minúscula).
  - `lead_seniority: {"include": ["director"]}`: valor de lista cerrada: `owner, founder, c_suite, partner, vp, head, director, manager, senior, mid-level, entry, intern`.
- Comportamientos medidos que el código documenta (útiles si usáramos esa API o una parecida):
  - Un valor desconocido NO da error: devuelve página vacía. Una **clave** de filtro desconocida se ignora y devuelve la página sin filtrar «con filas», lo que parece éxito. Por eso se cierra el esquema con tipos (`Literal`).
  - Dos entradas en una misma lista se combinan con OR. No hay forma de AND entre dos etiquetas de empresa.
  - `lead_industry` es inerte, `lead_function` y `lead_department` son el mismo campo, `company_industry` es lista cerrada sensible a mayúsculas.
  - Con control de basura (`zzqqxxnonsense` = 0) comprobaron que cada filtro realmente dirige.
- Campos de cada fila que usa: `contact_full_name, contact_headline, contact_industry, contact_job_title, contact_seniority, contact_location_state, contact_location_country, contact_linkedin_url`(identidad, «stored, never fetched»), `company_name, company_domain, company_industry, company_keywords, company_description, company_linkedin_url, company_employees_range_start/end, company_head_quarters_city/country`.
- Trampa de datos (documentada por ellos): el proveedor «grapa» un registro de empresa aproximado a cada persona; a veces es la empresa equivocada (el fundador de un despacho pequeño aparece con Meta). Por eso la descripción de empresa se excluye del embedding y el prompt de juicio dice «cuando las etiquetas contradicen el resto del perfil, fíate del perfil».
- ~40 % de filas no tienen titular y son perfiles abandonados: `is_live_profile` las descarta (el titular debe tener alguna letra).

### 3.2 Enriquecimiento de email (de pago, un crédito por acierto)
- `POST https://app.bettercontact.rocks/api/v2/async` con `{"data":[{"first_name","last_name","company","company_domain","linkedin_url"}],"enrich_email_address":true,"enrich_phone_number":false}`. Solo se envía `linkedin_url` (privacidad; acierto medido ~42 % con solo la URL, 45 leads reales, 2026-06-11).
- Sondeo: `GET /api/v2/async/{request_id}` hasta `terminated`; fila `data[0]` con `contact_email_address` y `contact_email_address_status`. Estados que acepta: `valid`, `deliverable`, `catch_all_safe`.
- Saldo: `GET /api/v2/account` → `credits_left` (llega como cadena con decimal, `'520.0'`; se trunca).
- Límite de frecuencia (según el código y sus docs): 100 peticiones/min en cuentas free/Starter, 200/min desde 1.000 créditos/mes, contando también los sondeos; `GET /account` exento. El cliente se autolimita a 15/min por proceso. 429: reintento con backoff 5-10-20-40 s, respeta `Retry-After`; ignorarlo «puede bloquear la cuenta».
- Cloudflare responde 403 (error 1010) a un User-Agent que no sea de navegador: el cliente simula Chrome.
- Errores tipados: 401 `provider_auth`, 402 `provider_out_of_credits`, 429 agotado `provider_rate_limited`.
- Plan gratis: «40 créditos, sin tarjeta» (según README, sin comprobar). Precio de pago: sin comprobar.

### 3.3 Hub central (`https://hub.openoutreach.app`)
Caché gratuita entre operadores de `perfil → email`, y destino de «devolución» de lo que se encuentra (ver sección 9). No es una fuente que podamos usar ni queramos.

### 3.4 Qué NO consulta
No hay Google Maps/Places, ni directorios, ni scraping de webs de empresa, ni redes sociales, ni registros mercantiles, ni teléfono (`enrich_phone_number: false`). Nada de España en concreto.

## 4. Lógica central (detalle para reescribirla)

Pipeline: `ICP → brief → población inicial + anclas → buscar páginas → juzgar → puntuar → puerta de gasto → email → exportar`.

### 4.1 Brief de reglas (una vez por campaña)
Un LLM lee `product_docs` + `campaign_target` y escribe 2 listas de viñetas (<350 palabras): «Un encaje es» (qué empresas, qué roles como familias de rol, lista cerrada: «cualquier rol que no esté aquí no encaja», nombrando los habituales que quedan fuera: finanzas, ventas, marketing, RR. HH., legal, TI, datos, soporte) y «No encaja» (competidores y proveedores, fuera de geografía, roles demasiado júnior, compradores del producto final en vez de de lo que tú vendes, misma industria pero otra línea). Si conoce empresas famosas del lado equivocado, las nombra. Se guarda en una fila (`Brief`) y se inyecta en todos los prompts siguientes. Motivo (comentario del código): en el primer pedido de 500 leads, un tercio de los aciertos rompía reglas que una persona habría aplicado (proveedores de hardware aceptados como compradores, marcas solo de comestibles, roles de finanzas y ventas no nombrados). Se puede pasar un brief escrito por un modelo más potente (`find --brief`) para que un modelo barato juzgue después con reglas buenas.

### 4.2 Población inicial y anclas
- `initial_population.j2`: el LLM escribe `size=4` búsquedas completas, cada una una persona deseada: `{title, tag, state, seniority}` más `country`, `country_code` (ISO), `headcount_min/max`. Las partes deben «pertenecer juntas» (qué cargos con qué tipo de empresa).
- `anchor_profiles.j2`: 3 perfiles ideales **inventados** (`ANCHOR_COUNT = 3`), escritos como una línea en minúsculas con el mismo orden de campos que `profile_text` (`titular · industria · cargo · empresa · seniority · industria empresa · estado · país`), más `job_title`, `location_state`, `location_country`, `company_keywords`. Se embeben y entran al modelo como positivos sintéticos permanentes. Sin ellos el primer ciclo no se puede ajustar (todo son rechazos, una sola clase).
- Se hace en la misma llamada «un solo prompt, varios resultados» con salida estructurada (pydantic).

### 4.3 Texto de perfil y embedding
`profile_text` = campos presentes en este orden, en minúsculas y unidos por espacio: `contact_headline, contact_industry, contact_job_title, company_name, contact_seniority, company_industry, contact_location_state, contact_location_country`. Se excluyen a propósito `company_description` y `company_keywords` (80 % del texto y casi cero información entre leads, por el problema de la empresa grapada) y el nombre de la persona. Embedding: `BAAI/bge-small-en-v1.5`, 384 dimensiones.

### 4.4 Juicio con LLM (la «puntuación» real)
No hay fórmula de puntuación numérica del lead que se exporte. El veredicto es binario del LLM (`qualified: bool` + `reason`), y es lo que se entrega. Prompt literal en la sección 5. Reglas del juez: «las reglas deciden», «un comprador, no un vendedor», «lee el perfil entero y usa lo que sabes», «la seniority no es encaje», «roles casi idénticos reciben el mismo veredicto». Sin temperatura (los modelos Claude recientes la rechazan; la consistencia viene del brief). Timeout 60 s.

### 4.5 Modelo estadístico de priorización (el «motor»)
Capa 1, sobre personas (GP): regresión gaussiana sobre embeddings (StandardScaler + `GaussianProcessRegressor`), etiquetas 1/0 (anclas = 1). Predicción `P(f > 0.5)` desde media y desviación del posterior; entropía binaria. Balance: sin submuestreo mientras `n_real_positivos < 3`; entre 3 y 10 positivos reales se submuestrea la clase mayoritaria a máximo 2× la minoritaria; desde 10 se entrena con todo. Núcleo de kernel buscado solo cuando las etiquetas crecen un 25 %.

Capa 2, el bucle `top_up` (una unidad de trabajo por pasada), en este orden de prioridad:
1. **Fase fría** (`n_real_positivos < 3`): juzgar al candidato más fuerte; si el grupo está vacío, lanzar una ronda de búsqueda.
2. **Sonda (probe)**: 5 veredictos al azar sobre cada búsqueda lanzada (`PROBE_VERDICTS = 5`), semilla = `clave_búsqueda:nº_veredictos`; sirve para medir la calidad de la página sin sesgo de selección.
3. **Calibrar**: mientras haya menos de √N veredictos de calibración (N = candidatos sin juzgar), juzgar uno al azar de la banda de puntuación con menos veredictos; al llegar a √N se mide la curva de tasa de acierto por puntuación (regresión isotónica fuera de muestra) y se fija el umbral = la puntuación más baja cuya tasa de acierto supera el punto de equilibrio (`break_even_rate`, coste de juzgar frente a coste de buscar). Se enciende solo si √N ≥ 8 bandas × 5 verdictos (N ≥ 1.600).
4. **Explorar** (`neg ≤ pos`): etiquetar el candidato de máxima información BALD (sin umbral de confianza).
5. **Explotar** (`neg > pos`): juzgar el mejor candidato que supere `calibration.current_threshold()` (0,7 por defecto en `min_gp_confidence`, antes 0,9 que dejaba el sistema parado). Si ninguno lo supera, decide `judge_or_search`.

`judge_or_search` (dólares por acierto): `juzgar = coste_veredicto / tasa(mejor_candidato)` frente a `buscar = coste(brazo) / aciertos_esperados(brazo)`. Se juzga si `juzgar <= buscar`. La tasa en ambos lados pasa por la misma curva isotónica. Coste de veredicto = tiempo medido × `run_hour_dollars` (0,01786 $/h, un droplet de 12 $/mes) + factura del LLM (tokens ~2.760 entrada, 112 a 389 salida × precio del modelo). Tras una ronda con gente nueva se juzga al menos una vez antes de la siguiente.

Capa 3, **la caminata (walk)** para elegir qué búsqueda lanzar (`search_arms.py`, `belief.py`, `compose.py`): cada «brazo» es una búsqueda en una página. Valor esperado de un brazo:
```
aciertos(brazo) = nuevos · (F − retenidos) / (N − vistos)
```
con `N` = personas del mercado para esa búsqueda (conteo del proveedor si ya se lanzó, estimación del modelo si no), `F = N·θ(q)`, `vistos/retenidos` = personas y aciertos ya en la base, `nuevos` = personas que traería la página que la base no tiene. Se elige por **muestreo de Thompson** entre los `TOP_K = 10` brazos de mayor valor a la media (semilla = número de ronda, reproducible). La creencia es un modelo jerárquico bayesiano muestreado con NUTS (PyMC/nutpie, 4 cadenas, 500 afinado + 500 muestras, ~3,5 s por reajuste):
```
log N(q)   = log N0 + Σ_{t∈q} ( μ_campo(t) + γ·x_t + u_t )      x_t = log de cuota
logit θ(q) = α + Σ_{t∈q} ( p_t + w_t − u_t ) + e_q
```
El prior de cada palabra clave lo adivina el LLM (`guess_market.j2` y `guess_keywords.j2`: personas en el mercado y cuántas encajan). Las búsquedas nuevas se componen a partir de los cargos y etiquetas de los perfiles cualificados (`compose.py`): palabras de cargo (subconjuntos de las que elevan la tasa), una seniority, un lugar, una etiqueta; valores sumables en escala log, mejor por tamaño-bin (`BIN = 0.1`).

Regla de parada de una búsqueda: página 1 vacía con conteo 0 → **muerta** (también toda búsqueda que contenga todos sus términos); la que devolvió todo lo que cuenta → **drenada**; la página 50 es el tope.

### 4.6 Filtros y comprobaciones de higiene
- Tope por empresa `OPENOUTFIND_MAX_PER_COMPANY`: máximo N cualificados por empresa (clave = dominio, o nombre si no hay). Se aplica en descubrimiento (no se acepta la fila) y en el escaneo de cualificación (no se juzga). Motivo: «ocho de diez de una muestra salían de un mismo empleador».
- Descarte de perfiles sin titular, empresas placeholder («Self employed»), sin `profile_text`.
- `--exclude`/`--labels`: marcas con veredicto ya dado por el cliente (fila `marked`) que alimentan el modelo pero nunca se exportan ni se contactan.
- El export excluye siempre los rechazados; un lead sin email sí se exporta. Sin columna de puntuación a propósito (la confianza del GP es una puerta de gasto, no un indicador de calidad).

### 4.7 Estados del deal (máquina simple)
`QUALIFIED → (puerta GP) → READY_TO_FIND_EMAIL → FINDING_EMAIL → RESOLVED | NO_EMAIL_FOUND`; el rechazo es `FAILED` con outcome `wrong_fit`. Todo lo que está bajo `RESOLVED` es terminal. El miss de email sigue siendo etiqueta positiva para el modelo (el lead encajaba; solo falló la alcanzabilidad).

### 4.8 Presupuesto de crédito por construcción
`find 10 emails` limita a 10 créditos: el límite es **direcciones en pedido**, no consultas hechas (`goal.count − producidos − en_pedido`). Un fallo libera su hueco; solo un acierto lo gasta, así el techo coincide con la factura. El gasto es opt-in en todas las capas: `buy_addresses=False` por defecto incluso en funciones internas.

### 4.9 Salida y errores para programas
stdout solo trae el CSV; logs en stderr. Código de salida 0 = objetivo cumplido, nada más. Error esperado = una línea `error: <tipo>: <mensaje>` (o JSON con `--json`). Tipos: `no_credential, provider_auth, provider_out_of_credits, provider_rate_limited, provider_unavailable, bad_config, onboarding_incomplete, not_initialized, goal_unreached, qualify_pending, population_pending, keyword_guess_pending`.

### 4.10 Modo agente (`--agent-qualify`)
Variante en la que el **agente que llama** (por ejemplo Claude Code) hace de juez en vez de la API: el comando para al llegar a un candidato y devuelve `qualify_pending` con los campos de la persona; el agente contesta con `--verdict/--reason` y relanza. Es precisamente el patrón «sin clave de LLM, el agente es el modelo». Muy relevante para nuestro diseño.

## 5. Prompts literales importantes

Todos en `OpenOutFind/openoutfind/core/templates/prompts/*.j2` (Jinja2) y en OpenOutSend. Se citan trozos cortos.

**`qualify_lead.j2`** (el corazón):
- Apertura: «You judge whether one person is a fit for a customer's lead list.»
- Secciones: «What the customer sells», «Who the customer says buys it», «The rules this list is judged by», «The person» (cargo, empresa, tamaño, ubicación, etiquetas, texto de perfil).
- Reglas de juicio: «A buyer, not a seller. Ask what the person's company does. If it sells what the customer sells, or sells other things to the same buyers (a competitor, a supplier, an equipment maker, a service provider), the person is not a fit, even when their role looks right.» / «Seniority is not fit.» / «Near-identical roles get the same verdict.» / «"Not reported" means the size is unknown, not that the company is small.»
- La razón: «One sentence, under 30 words, that the customer reads beside the person's name. For a fit, say the concrete fact that makes it one... For a no-fit, say which fact rules them out. Do not open with "this prospect" or "strong fit", and do not restate the customer's offer.»
- Salida estructurada: `qualified: bool`, `reason: str`.
- Detalle sutil: avisa de que el texto de perfil son campos pegados y sin etiquetas «a model glued the industry label to the seniority bucket and wrote "VP of Manufacturing" for a VP of finance», así que además se pasan los campos etiquetados por separado.

**`write_brief.j2`**: «Your rules are what make those verdicts consistent.» ... «**A fit is** someone at a company that buys what the customer sells, in a role that chooses or influences that purchase.» ... «**This list is complete**: end it with a line saying any role not on it is not a fit» ... «Where you know well-known companies on the wrong side of a rule... name them in that rule: a reader judging a thin profile often knows less about a company than you do.» ... «Under 350 words, plain bullets, no preamble.»

**`initial_population.j2`**: «Each search is a whole person you would want to find: "a head of procurement at a cannabis extraction company in California"» ... «**Nothing is stemmed**: `manager` and `managers` are different words» ... «Prefer the concrete nouns a company would tag itself with over abstract category names, and avoid tag words just as common in unrelated industries.» ... «A region ("Europe", "APAC") is not a country and matches nobody.»

**`anchor_profiles.j2`**: «These are not real people and will never be contacted. They are reference points... so what matters is that they read exactly like rows from a lead database.» ... «**Prefer the words a lead database would hold over the words a person would say.** `vp of sales` rather than `sales leadership`.»

**`guess_market.j2` / `guess_keywords.j2`**: «Orders of magnitude matter more than precision.» Pide `people` y `fits` por palabra clave y mantiene la misma escala mostrando las ya adivinadas.

**OpenOutSend, `sequences/cold/E0-opener.prompt.j2`** (el borrador): «You follow the Mom Test method.» Reglas inquebrantables: «At most 75 words.» · «No link of any kind.» · «No meeting request.» · «Only claims the facts about them can source... If it is not there, you do not know it.» · «No machine tells. No "I hope this finds you well", no "I wanted to reach out", no em dash, no three-item lists...» · «Infer the lead's language from the facts about them... If uncertain, write in English.» · «No placeholders like [Your Name]... and no signature.»

**`frame.j2`** (sistema de OpenOutSend): «Every email you write carries one genuine thing from your past with this person... It has to come from what we know about them... if neither holds anything, write without it rather than fake familiarity.»

**Líneas de apertura** (`prompt_lines/*.toml`): seis estilos (`peer-curiosity`, `problem-first`, `one-line-question`, `plain-ask`, `offer-frame`, `shared-ground`) con `when` (cuándo usar cada una) y `prompt`. Ejemplo `problem-first`: «Describe the problem, never diagnose theirs. You do not know that this company has it.»

## 6. Modelo de datos

SQLite (Django). Apps `outfind_core`, `outfind_crm`, y las de OpenOutSend; configuración del orquestador en una fila (`SiteConfig`).
- **Lead**: `profile_url` (único, nulo si sintético), `country_code`, `embedding` (bytes, 384 float32), `profile_text`, `source_fields` (JSON: cargo, estado, país, etiquetas), `full_name`, `first_name`, `last_name` (solo del proveedor de pago, nunca partidos a mano), `job_title`, `company` (FK), `email`, `disqualified`, `synthetic` (ancla), `marked`, fechas.
- **Company**: nombre, dominio, tramo de empleados min/max, `key` (dominio o nombre).
- **Deal**: lead, `state` (arriba), `outcome` (solo `wrong_fit`), `reason` (el razonamiento del LLM), `lookup_request_id`, `lookup_attempt`, `not_before` (la cola es la propia fila).
- **Search** (terms JSON, key, origin written/drawn, leads_found, dead, headcount, country_code) y **Page** (search, number, round, rows, expected_count/rate) y **PageLead**.
- **CalibrationDraw**, **CalibrationBar** (threshold, break_even, n_verdicts), **RunningMean** (tiempos y coste medidos), **Brief**, **MarketGuess**, **KeywordGuess**, **PendingQualification**.
- Regla útil: «lo que dio una persona es una variable; lo que produjo o midió el pipeline es una fila; la identidad es una fila escrita una vez».
- Salida CSV/JSONL: `email, first_name, last_name, company, title, website, linkedin_url, reason, lead_id, qualified_at, full_name` (+ `profile_text, source_fields, employees_min, employees_max` en JSON). Las columnas copian las de Instantly y Smartlead para importar sin mapear. Contrato: solo se añaden claves, nunca se renombran.

## 7. Qué necesita de pago y alternativa gratis

| Pieza | Coste en OpenOutreach | Alternativa gratis / barata para cazaleads |
|---|---|---|
| Descubrimiento (Lead Finder) | Cuenta BetterContact, gratis hasta límite (40 créditos según README, sin comprobar) | Nuestras fuentes: búsqueda web + fetch, Google Maps/OSM/Overpass, directorios, páginas amarillas, registros públicos. Cero clave. |
| Email laboral | 1 crédito por acierto (~42 % con solo URL) | Leer el `mailto:` y la página de contacto de la web del negocio; patrones `info@dominio`; comprobación MX por DNS. Gratis. |
| Teléfono | No lo usa | Ya viene en mapas/directorios; no hace falta pago. |
| LLM para veredictos y borradores | Clave API (OpenAI, Anthropic u otra compatible) | **El propio Claude Code hace de juez**, como el modo `--agent-qualify`. Sin clave extra. |
| Embeddings y GP | Descarga de modelo BGE (~130 MB) y PyMC | No copiar. Sustituir por reglas + puntuación aditiva simple en Python estándar. |
| Envío | Buzón SMTP/IMAP propio | Cazaleads no envía: deja guion y borrador. |
| Hub central | Del mantenedor | No usar. |

## 8. Las 5-8 ideas que merece la pena llevarnos

1. **Brief de reglas escrito antes de juzgar** (con lista cerrada de roles y lista de «no encaja» explícita: competidores, proveedores, mismo sector pero otra línea, nombres de empresas conocidas del lado equivocado). Para cazaleads: «un negocio encaja si…» con la lista de falsos amigos del sector (p. ej. para un vendedor de software de reservas: restaurantes sí, proveedores de TPV no, cadenas con central de compras no). Se escribe una vez y se reutiliza en cada veredicto.
2. **Razón de una frase por contacto** (<30 palabras, el hecho concreto que lo hace encajar o lo descarta, sin «fuerte candidato»). Es lo que hace útil la ficha para ruta y guion y lo que el usuario puede discutir. Mostrar también las razones de los rechazados (dan credibilidad).
3. **Exportar con las columnas de lo que ya usa la gente** (nombre, email, empresa, cargo, web, razón) y contrato «solo se añade, nunca se renombra». Para nosotros: CSV listo para importar a hoja, WhatsApp Business y CRM sin mapear.
4. **Presupuesto = unidad que escribe el usuario**: `N contactos con teléfono` limita el gasto por construcción; el gasto es opt-in en todas las capas y el defecto nunca gasta. Útil si algún extra de pago aparece.
5. **Perfiles ancla inventados** (3 clientes ideales en el mismo formato que las filas reales) como referencia para ordenar antes de tener ningún veredicto. En versión sin ML: se usan como «clientes tipo» contra los que comparar sector, tamaño y zona.
6. **Tope por empresa/zona**: máximo N contactos por empresa (o por calle/cadena) para no entregar «una docena de prospectos en una lista de cien». Para negocio local, tope por franquicia o grupo.
7. **Modo agente como juez** (`qualify_pending` + veredicto devuelto por el agente): el comando se detiene con el candidato y los campos, y el agente decide. Encaja con Python estándar + Claude Code sin clave. También la idea de **salida de errores en una línea tipada** (`error: tipo: mensaje`) para que el agente ramifique sin parsear prosa.
8. **Higiene de datos y dedupe**: descartar filas muertas (sin titular; para nosotros: web caída, negocio cerrado, sin teléfono ni web), descartar empleador placeholder, no confiar en el registro de empresa «grapado» cuando contradice el resto, y marcar las líneas de búsqueda muertas para no repetirlas. Y la **reglas de apertura por estilo con campo `when`** (`prompt_lines/*.toml`): cada estilo de primer mensaje dice cuándo se usa; se puede copiar para elegir guion por canal y cercanía (puerta, llamada, WhatsApp, email).

Extras menores: sonda de 5 veredictos al azar por fuente antes de fiarse de ella (medir cada fuente de contactos con una muestra pequeña juzgada); código de salida 0 = objetivo cumplido.

## 9. Trampas y lo que NO copiar

- **Hub central y datos personales**: `LEGAL_NOTICE.md` §6 y `contacts/service.py` dicen que cada ejecución envía a `hub.openoutreach.app` los emails resueltos, las filas de perfiles descubiertas (campos de texto, persona y empleador) y los registros de empresa. Solo se salta, según el código, para países EEA/UK/CH, y esa barrera «se aplica en el servidor». Además el aviso legal te hace controlador de datos y «posiblemente conjunto con el mantenedor». Para un producto plug and play en España/UE: NO copiar, y no enviar jamás datos de terceros a un servicio central.
- **Newsletter automática**: el onboarding pregunta si suscribir tu email a la newsletter; el valor por defecto depende de la jurisdicción (LEGAL_NOTICE §2). No copiar.
- **Afiliación**: el enlace de alta a BetterContact está cableado como constante para ganar comisión; no copiar patrones de embudo comercial dentro de la herramienta.
- **Datos de LinkedIn vía intermediario**: es B2B anglosajón y de personas físicas. Nuestro objeto (negocios locales, datos del propio negocio publicados) es otro; no usar perfiles personales como base en España sin base jurídica (RGPD, LOPDGDD, LSSI para email comercial).
- **Cobertura España**: sin comprobar. Los ejemplos son EE. UU. (cannabis, California). El campo de lugar exige «Estado, País» y formas de capitalización exactas.
- **Complejidad desproporcionada**: PyMC/NUTS, GP, calibración isotónica, embeddings BGE y una máquina de estados con colas. Es ingeniería para campañas de cientos de miles de personas con una fuente de pago de la que no se conoce el índice. Con negocios locales y fuentes abiertas no compensa y rompe «cero dependencias». Copiar el concepto (juez con razón, brief, presupuesto, tope), no la implementación.
- **Dependencias duras**: Python ≥3.12, Django, scikit-learn, PyMC, pydantic-ai, `openoutlearn`, descarga de modelos; pins exactos a versiones publicadas cada push. Fragilidad alta.
- **El borrador es deliberadamente poco útil para ventas locales**: Mom Test puro, ≤75 palabras, sin enlace ni propuesta ni reunión. Está pensado para investigación de cliente por email en frío, no para vender a un negocio en la puerta o por WhatsApp. No copiar las reglas; sí el formato de «reglas que no se pueden romper» en el prompt y la regla «solo afirmaciones que el registro pueda sostener».
- **Email en frío automático**: el repo envía correos solo, con guardas (ventana horaria L-V 08:00-20:00, pacing de 3,5-4,5 min entre primeros correos, calentamiento del buzón ×1,25 diario desde 5 hasta 78, rebotes >5 % frenan). Cazaleads no envía; no copiar el envío. El conocimiento de esas guardas sí es útil como texto de recomendación al usuario.
- **Cosas que dicen y no hay que creer sin ver**: «no demostrado que el aprendizaje supere al azar» (admitido); estadísticas de tasa de acierto medidas sobre pocos pedidos de 500 leads; el 42 % de acierto de email sobre 45 leads.
- **Aprender del fallo que documentan**: la puerta de confianza fijada en 0,9 dejó el sistema parado con 21.134 candidatos; puertas arbitrarias estrangulan el flujo. Si hay umbrales, medirlos o hacerlos configurables.

## 10. Notas de reutilización para cazaleads

- Traducción rápida de la lógica a nuestro mundo: «persona en LinkedIn» → «negocio con ficha, web, teléfono, dirección»; «veredicto LLM con razón» → «el agente puntúa con una regla del brief y escribe la razón»; «puerta de gasto» → «puerta para llamar/visitar: orden por cercanía a la ruta»; «tope por empresa» → «tope por cadena/grupo»; «sonda de 5» → «probar cada fuente con 5 negocios antes de confiar en ella».
- Licencia Apache 2.0: se pueden reutilizar textos de prompts con atribución y nota de cambios; recomendable reescribirlos en español adaptados al negocio local en lugar de copiarlos literalmente.
- Sin comprobar: calidad real de resultados, precio actual de BetterContact, cobertura de España en su base, contenido del paquete `openoutlearn`, y el funcionamiento en vivo (no se ejecutó nada).
