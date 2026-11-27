---
titulo: Marco legal por canal para prospección B2B (España y UE) y fuentes para comprobarlo
fecha: 2026-11-22
---

# Marco legal por canal: ficha para cazaleads

> **Esto no es asesoría legal.** Es una investigación técnica para que una herramienta informe bien al usuario. Cada afirmación lleva su fuente y su marca: **[verificado]** = leído hoy en el texto oficial (BOE, EUR-Lex, página del organismo); **[secundaria]** = sale de una fuente que no es la oficial (despacho, prensa, buscador); **[sin comprobar]** = no se ha podido leer hoy. Lo dudoso está marcado como **DUDOSO**. Ante una duda real que decida dinero o una sanción, abogado o consulta a la AEPD.

Fecha de las pruebas: 2026-11-22. Peticiones GET, pocas y con pausa, User-Agent `cazaleads-research/0.1`. No se ha instalado ni ejecutado código ajeno. Los ejemplos van recortados y sin datos personales.

Estados de prueba: `funciona-sin-clave` · `necesita-navegador` · `necesita-clave` · `bloqueada` · `sin-comprobar`.

---

## 0. Qué hace la skill cazaleads y por qué necesita esta ficha

**Qué es cazaleads.** Una skill de Claude Code, plug and play, para cualquier negocio (sobre todo en España). Hace cinco cosas:

1. **Consigue** contactos de negocios desde todas las fuentes posibles (registros públicos, datos abiertos, directorios, mapas, web del negocio, búsqueda web).
2. **Fusiona** los duplicados (mismo negocio visto en tres sitios = una ficha, con la procedencia de cada dato).
3. **Decide el canal por cercanía**: visita en la puerta si el negocio está cerca, llamada, WhatsApp o email, según lo que haya y lo que permita la ley.
4. **Deja ruta, guiones y pipeline** (qué visitar en qué orden, qué decir, en qué estado está cada contacto).
5. **No envía nada sola.** Ni emails, ni mensajes, ni llamadas. Prepara; el humano actúa.

Cero dependencias por defecto: Python estándar, búsqueda web y fetch. Las claves de pago son un extra opcional.

**Por qué importa este documento.** El paso 3 (elegir canal) y el paso 5 (no enviar) tienen que estar apoyados en un marco legal que el usuario entienda. Esta ficha es la base de ese marco: el texto en llano de la sección 9 es lo que la skill enseña, y la tabla de la sección 8 es la regla que usa para ordenar los canales (primero los que se pueden, luego los que tienen condiciones, y no propone nunca los que no se pueden).

**Cómo se ha hecho esta investigación** (para repetirla o actualizarla):

1. Se leyeron los **textos oficiales** (BOE consolidado, EUR-Lex), no resúmenes. Para el BOE funcionan tres vías (ver sección 2.1); la que mejor va es la **API de datos abiertos**, que devuelve el artículo exacto en XML y las fechas de cada versión.
2. Se contrastó cada norma con el **criterio de la autoridad** (AEPD, CNMC, ICO, CNIL, FTC) mediante búsqueda web y lectura de la página oficial.
3. Lo que solo apareció en blogs o despachos se marcó **[secundaria]**; lo que no se pudo abrir (403, PDF ilegible, texto truncado) se marcó **[sin comprobar]** o **bloqueada**.
4. Se probó **cada fuente con una consulta real** y se anotó qué funciona y qué no (sección 2 y 3).
5. Se escribió el marco por canal, la tabla y el texto en llano, dejando separado lo cierto de lo dudoso.

---

## 1. Resumen ejecutivo (lo que hay que saber en 12 líneas)

1. **Email en frío (LSSI art. 21): la regla estricta es «no» sin consentimiento previo o relación contractual previa**, y el texto no distingue entre persona física y empresa. La excepción B2B que mucha gente da por hecha **no está en el art. 21**. Ver sección 4.1.
2. **Dirección genérica (`info@`) vs de persona (`nombre.apellido@`)**: la genérica no es dato personal (criterio AEPD, antiguo), la nominal sí lo es. Pero el art. 21 LSSI habla de la comunicación publicitaria, no de si hay dato personal; por eso la genérica **no** queda libre de la LSSI. DUDOSO en la práctica B2B.
3. **Llamadas comerciales (Ley 11/2022 art. 66.1.b + Circular AEPD 1/2023)**: se pueden con consentimiento previo o con interés legítimo (con ponderación documentada). Hay que consultar los sistemas de exclusión (Lista Robinson). Llamar a números aleatorios o de guías sin consentimiento: no.
4. **Datos de contacto profesional (LOPDGDD art. 19)**: presunción de interés legítimo para personas físicas que trabajan en una empresa y para autónomos, solo para ofrecer algo relacionado con su actividad profesional y solo con datos necesarios para localizarlos.
5. **Novedad: prefijo 400 obligatorio para llamadas comerciales** desde el 17 de octubre de 2026 (Resolución de 14 de abril de 2026, BOE-A-2026-8409). Alcance subjetivo **DUDOSO** para pymes (ver 4.2).
6. **WhatsApp**: la AEPD lo trata como medio equivalente al email (art. 21 LSSI) **[secundaria]** y la política de WhatsApp Business exige opt-in previo **[verificado]**. En frío: no.
7. **Visita presencial a un negocio**: no hay una norma específica que la prohíba; lo que regula la ley es lo que haces con los datos (RGPD). Es el canal más sólido. **[sin comprobar]** en detalle por tipo de local.
8. **Scraping**: no está prohibido «en general», pero tiene tres capas: contrato (condiciones del sitio, p. ej. Google Maps 3.2.3 prohíbe copiar y guardar nombres y direcciones), propiedad intelectual (derecho sui generis, TRLPI art. 133) y protección de datos (si hay personas, RGPD completo aunque el dato sea público).
9. **Art. 14 RGPD**: si los datos no vienen del propio interesado hay que informarle en un mes como máximo, o en la primera comunicación si la hay (art. 14.3). Excepción de esfuerzo desproporcionado (14.5.b) es **restrictiva**.
10. **Oposición**: derecho absoluto en marketing directo (art. 21.2-3 RGPD): si se opone, se deja de tratar para eso. Hay que mantener una lista propia de exclusión.
11. **Fuera de España**: EE. UU. (CAN-SPAM) es opt-out y cubre B2B; Reino Unido distingue empresa (se puede) de autónomo (como particular); Alemania es muy estricta con el email; Francia cambió la llamada en frío al consumidor el 11-ago-2026.
12. **Producto**: la skill no envía; propone canales en orden de menor riesgo; enseña el aviso legal en llano (sección 9); y guarda la procedencia de cada dato (necesaria para el art. 14 y para atender oposiciones).

---

## 2. Tabla resumen de fuentes

| Fuente | País | Qué da | Coste | Estado de la prueba (2026-11-22) | Condiciones de uso |
|---|---|---|---|---|---|
| BOE, API de legislación consolidada (`datosabiertos/api/legislacion-consolidada`) | ES | Texto exacto por artículo en XML, metadatos y fechas de cada versión | Gratis | **funciona-sin-clave** (con cabecera `Accept: application/xml`) | Reutilización BOE: citar fuente, no desnaturalizar, no sugerir carácter oficial |
| BOE, texto consolidado HTML (`act.php?id=`) | ES | Ley completa en una página | Gratis | funciona-sin-clave, pero el fetch de la herramienta la **trunca** (~100.000 caracteres de 600.000) | Igual |
| BOE, PDF consolidado (`buscar/pdf/AAAA/BOE-A-...-consolidado.pdf`) | ES | Ley completa en PDF | Gratis | funciona-sin-clave con `curl`; extraer texto necesita `pdftotext` (no es Python estándar) | Igual |
| BOE, PDF del día (`boe/dias/AAAA/MM/DD/pdfs/BOE-A-...pdf`) | ES | Disposición tal como se publicó | Gratis | funciona-sin-clave | Igual |
| EUR-Lex, RGPD en HTML (`CELEX:32016R0679`, `TXT/HTML/`) | UE | Texto del RGPD, artículos y considerandos | Gratis | funciona-sin-clave con `curl` (833 KB); el fetch de la herramienta trunca | Reutilización UE |
| AEPD, páginas de criterios y preguntas frecuentes | ES | Criterio oficial de la autoridad | Gratis | funciona-sin-clave (HTML) | Reutilización con cita |
| AEPD, documentos PDF (`aepd.es/documento/....pdf`) | ES | Resoluciones, informes jurídicos, guías | Gratis | **necesita-navegador/herramienta de PDF**: el fetch de texto devuelve binario ilegible; con descarga + `pdftotext` sí | Igual |
| AEPD, buscador de resoluciones | ES | Sanciones y apercibimientos | Gratis | sin-comprobar (formulario) | Igual |
| CNMC y Ministerio (digital.gob.es), notas de prensa de numeración | ES | Estado del prefijo 400 | Gratis | funciona-sin-clave (la búsqueda los encuentra; el cuerpo de una nota no se leyó completo) | Reutilización con cita |
| Lista Robinson (listarobinson.es) | ES | Sistema de exclusión publicitaria, gestionado por Adigital; consulta para anunciantes | Gratis para inscribirse; consulta de pago con tramo gratuito para pymes **[secundaria]** | funciona-sin-clave (home); **la consulta de anunciante no se probó** | Solo personas físicas pueden inscribirse |
| Google Maps Platform, Términos (`cloud.google.com/maps-platform/terms`) | Global | Condiciones contractuales de uso del contenido de Maps | Gratis (lectura) | funciona-sin-clave con `curl` (2,3 MB); el fetch de la herramienta trunca | Es el contrato a cumplir |
| WhatsApp Business, política de mensajes (`whatsappbusiness.com/es-la/policy/`) | Global | Reglas de opt-in y prohibiciones | Gratis | funciona-sin-clave (redirección 301 desde `business.whatsapp.com/policy`) | Contrato de la API |
| LinkedIn, Acuerdo de usuario | Global | Prohibición de scraping y automatización | Gratis | funciona-sin-clave | Contrato |
| ICO, guía de PECR sobre email | UK | Reglas de marketing por email | Gratis | funciona-sin-clave | OGL |
| CNIL, fichas de prospección | FR | Reglas B2B de email y teléfono | Gratis | funciona-sin-clave (vía búsqueda); fetch directo **sin-comprobar** | Licence ouverte |
| DGCCRF (economie.gouv.fr) | FR | Reglas de demarchage téléphonique | Gratis | **bloqueada** (403 desde la herramienta de fetch) | — |
| FTC, guía CAN-SPAM | US | Cumplimiento de CAN-SPAM | Gratis | funciona-sin-clave | Dominio público |
| FCC, documentos TCPA | US | Orden de consentimiento TCPA | Gratis | funciona-sin-clave (solo por búsqueda; no se leyó el texto) | Dominio público |
| IHK (cámaras alemanas), fichas UWG | DE | Criterio práctico B2B | Gratis | funciona-sin-clave (vía búsqueda) | — |
| Función Pública Colombia (Gestor Normativo), Ley 2300 de 2023 | CO | Texto de la ley | Gratis | funciona-sin-clave (vía búsqueda) | — |
| Despachos y prensa jurídica (Fieldfisher, Cuatrecasas, KPMG, CMS) | ES/UE | Análisis | Gratis | Fieldfisher **bloqueada** (403); Cuatrecasas funciona | Solo orientativo: **[secundaria]** |

---

## 3. Qué fuente usar para qué (y cómo se consulta)

### 3.1 BOE, API de legislación consolidada (la mejor)

- **Base**: `https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/{ID}/...`
- **Cabecera necesaria**: `Accept: application/xml`. Sin ella a veces devuelve 400.
- **Endpoints que funcionaron hoy**:
  - `/metadatos` → título, rango, fecha de disposición, `fecha_actualizacion`.
  - `/texto/indice` → lista de bloques con su `id`. **Trampa**: los ids no siempre son `a{N}`. En la LSSI el art. 21 es `a21`, pero en la Ley 11/2022 el art. 66 es **`a6-8`** (los artículos se numeran por título). Hay que leer el índice primero.
  - `/texto/bloque/{id}` → el artículo con **todas sus versiones** y `fecha_vigencia` de cada una.
  - `/texto` → la ley entera.
- **Consulta exacta que funcionó** (art. 21 LSSI):
  ```
  curl -s -H "Accept: application/xml" \
    "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2002-13758/texto/bloque/a21"
  ```
- **Respuesta recortada**:
  ```xml
  <bloque id="a21" tipo="precepto" titulo="Artículo 21">
    <version id_norma="BOE-A-2002-13758" fecha_publicacion="20020712" fecha_vigencia="20021012">
      <p class="articulo">Artículo 21. Prohibición de comunicaciones comerciales no solicitadas ...</p>
      <p class="parrafo">Queda prohibido el envío de comunicaciones publicitarias o promocionales por correo
        electrónico u otro medio de comunicación electrónica equivalente que previamente no hubieran sido
        solicitadas o expresamente autorizadas por los destinatarios de las mismas.</p>
  ```
- **Art. 66 de la Ley 11/2022** (consulta que funcionó): `.../id/BOE-A-2022-10757/texto/bloque/a6-8`. Devuelve dos versiones (`20220630` y `20230629`); la segunda es la que ya incluye en vigor el 66.1.b.
- **Estado**: `funciona-sin-clave`. **Recomendación**: conector en código (stdlib `urllib` + `xml.etree`). Sirve para que la skill **compruebe en vivo la fecha de última modificación** de las leyes que cita y avise si cambió algo desde esta ficha.

IDs BOE usados: LSSI `BOE-A-2002-13758` · LOPDGDD `BOE-A-2018-16673` · Ley General de Telecomunicaciones `BOE-A-2022-10757` · Circular AEPD 1/2023 `BOE-A-2023-15071` · Ley 10/2025 de atención a la clientela `BOE-A-2025-26698` · Resolución del prefijo 400 `BOE-A-2026-8409` · TRLPI `BOE-A-1996-8930`.

Fechas de «última modificación» leídas hoy: LSSI **23-01-2025** · LOPDGDD **27-12-2025** · Ley 11/2022 **27-12-2025** · Resolución 400 «sin modificaciones».

### 3.2 BOE en PDF y HTML (alternativa)

- PDF: `curl -sL https://boe.es/buscar/pdf/2002/BOE-A-2002-13758-consolidado.pdf` y luego `pdftotext -layout`. Funcionó con LSSI, LOPDGDD, TRLPI, Ley 10/2025 y la Resolución 400. **Trampa**: `pdftotext` es una herramienta del sistema (poppler), **no** es Python estándar; para el conector usar la API XML.
- HTML consolidado: funciona, pero un fetch con límite de caracteres no llega al artículo 66 de la Ley 11/2022 (la ley mide más de 600.000 caracteres). Usar la API.

### 3.3 EUR-Lex (RGPD)

- Consulta que funcionó: `curl -sL "https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:32016R0679"` (833 KB). Se localizó el art. 14, el art. 21 y el considerando 47.
- Texto del art. 14.3 leído hoy: «dentro de un plazo razonable [...] y a más tardar dentro de un mes»; «a más tardar en el momento de la primera comunicación a dicho interesado» si los datos se usan para comunicarse con él.
- **Estado**: `funciona-sin-clave`. **Recomendación**: **receta** (consulta manual o conector opcional); el RGPD no cambia a menudo y se puede dejar citado en la skill con fecha de lectura.

### 3.4 AEPD

- HTML (funciona): criterios jurídicos y preguntas frecuentes. Ejemplo que funcionó: `https://www.aepd.es/preguntas-frecuentes/5-publicidad-no-deseada/FAQ-0506-recepcion-de-llamadas-publicitarias-si-soy-un-empresario-individual-o-un-profesional-liberal`. Respuesta (resumida): el tratamiento de los datos de contacto profesional de empresarios individuales y profesionales liberales se presume lícito «salvo prueba en contrario» si se usan solo en su faceta profesional.
- PDF (no funciona como texto con el fetch): se descarga y se lee con `pdftotext`. Para la Circular 1/2023 es mejor el BOE-A-2023-15071.
- Buscador de resoluciones: **sin-comprobar** (formulario). **Recomendación**: receta con navegador, solo cuando el usuario quiere ver precedentes.

### 3.5 Lista Robinson

- `https://www.listarobinson.es/` responde. Dice que puede inscribirse «cualquier persona física». Canales: teléfono, correo postal, email y SMS/MMS. No menciona empresas.
- **La consulta de anunciante** (cruzar tu lista contra la Robinson) es un servicio con alta y tarifa; el tramo gratuito de **30.000 consultas al año para pymes y autónomos** viene de una fuente **[secundaria]** (Yotru) y **no se pudo verificar** hoy.
- **Estado**: home `funciona-sin-clave`; consulta `necesita-clave` (alta de anunciante). **Recomendación**: **receta**. La skill explica que hay que consultarla y cómo, pero **no la integra**.

### 3.6 Condiciones de las plataformas

- **Google Maps Platform** (`curl` sobre `cloud.google.com/maps-platform/terms`). Última versión listada: **26 de agosto de 2026**. Sección **3.2.3 (a) «No Scraping»**: el cliente no exportará, extraerá ni copiará contenido de Maps para usarlo fuera de los servicios; entre los ejemplos, «(iii) copy and save business names, addresses, or user reviews». Sección **3.2.3 (b)** «No Caching» salvo lo permitido en las condiciones específicas de cada servicio. No se encontró en el texto la expresión «lead generation». Las **condiciones específicas de Places** (qué se puede guardar, p. ej. `place_id`) **no se leyeron**: **[sin comprobar]**.
- **WhatsApp Business** (política actualizada el **23 de septiembre de 2026**): solo se puede contactar a quien (a) te dio su número y (b) te dio **opt-in** confirmando que quiere recibir mensajes o llamadas de ti. «Eres el único responsable de [...] garantizar que obtuviste el consentimiento explícito de una manera que cumpla con las leyes aplicables.»
- **LinkedIn** (vigente desde el 3 de noviembre de 2025): sección 8.2 prohíbe scripts y robots para copiar perfiles, bots para «add or download contacts» o «send or redirect messages», y copiar información «through third parties such as data aggregators».
- **Instagram/Meta**: **sin comprobar** hoy.

---

## 4. Marco legal por canal (España y UE)

### 4.1 Email comercial en frío

**Normas**: Ley 34/2002 (LSSI) art. 21 y art. 20; RGPD art. 6.1.f, art. 14, art. 21 y considerando 47; LOPDGDD art. 19 y art. 23.

**Qué dice el texto [verificado]**:

- LSSI art. 21.1: «Queda prohibido el envío de comunicaciones publicitarias o promocionales por correo electrónico u otro medio de comunicación electrónica equivalente que previamente no hubieran sido solicitadas o expresamente autorizadas por los destinatarios».
- LSSI art. 21.2: la prohibición **no se aplica** si hay **relación contractual previa**, los datos se obtuvieron **de forma lícita**, y se usan para productos o servicios **similares** de la propia empresa. En todo caso: procedimiento **sencillo y gratuito** de oposición al recoger los datos y **en cada comunicación**; si es por email, una dirección válida donde ejercerlo; **«quedando prohibido el envío de comunicaciones que no incluyan dicha dirección»**.
- LSSI Anexo (f): no son «comunicación comercial» los datos que permiten acceder directamente a la actividad de una persona o empresa, «tales como el nombre de dominio o la dirección de correo electrónico». Es decir, **tener** o **publicar** una dirección no es publicidad; **enviar publicidad** a esa dirección sí lo es.
- Sanción: envío sin cumplir el art. 21 = infracción **leve** (art. 38.4.d); multa **hasta 30.000 €** (art. 39.1.c). La graduación a **grave** por envío masivo (art. 38.3.c) la dicen los resultados de búsqueda, **no la leí en el texto**: **[secundaria]**.

**¿Empresa o persona?** El texto del art. 21 habla de «destinatarios», **sin distinguir**. **No hay en el art. 21 una excepción para direcciones de empresa.** En el RGPD, el considerando 47 dice que el marketing directo **puede** considerarse interés legítimo **[verificado]**, pero eso es base de **protección de datos**; el art. 21 LSSI es una norma **aparte** y sectorial. La AEPD aplica el art. 21 aunque la dirección sea de empresa **[secundaria]** (Fieldfisher, no pude abrirla: 403; y varias resoluciones antiguas).

**Genérica vs de persona**:

| Dirección | Dato personal | Qué pasa |
|---|---|---|
| `info@`, `contacto@`, `ventas@` de la empresa | Según criterio AEPD (resoluciones 2014-2019, **[secundaria]**) no es dato personal de una persona física | RGPD no aplica a ese dato; **el art. 21 LSSI sí aplica a la comunicación**. Es la zona más usada y **DUDOSA**. |
| `nombre.apellido@empresa` | Sí: identifica a una persona | RGPD completo + art. 21 LSSI. La presunción de LOPDGDD art. 19 ayuda al interés legítimo en protección de datos, pero **no levanta la prohibición del art. 21 LSSI**. |
| Autónomo con email personal o de su actividad | Sí | Se trata como particular a efectos del art. 21; art. 19 LOPDGDD para datos de contacto profesional. |

**Publicar el email en la web no autoriza el envío.** Resolución AEPD de 2017 citada por búsqueda: «la publicación de direcciones electrónicas de las empresas en la red no habilita» para el envío comercial salvo que se den los supuestos del art. 21 **[secundaria]**.

**Conclusión operativa**: el email **frío** a un contacto sin relación previa es **«no» en sentido estricto**, para empresa y para persona. Lo que sí se puede: email a quien **lo pidió** o **te contactó**, email a **clientes** (art. 21.2) y respuestas a una conversación iniciada por el otro. **DUDOSO**: cuánto riesgo real asume el B2B con `info@`; la práctica de mercado lo hace, la AEPD lo sanciona poco, pero la ley no lo ampara. La skill **no lo recomienda** y **no envía**.

### 4.2 Llamadas comerciales

**Normas**: Ley 11/2022 art. 66.1.b [verificado, API BOE]; Circular AEPD 1/2023 [verificado, BOE-A-2023-15071]; LOPDGDD art. 19 y art. 23; Ley 10/2025 y Resolución de 14-abr-2026 (prefijo 400).

**Art. 66.1.b**: los usuarios finales tienen derecho «a no recibir llamadas no deseadas con fines de comunicación comercial, salvo que exista consentimiento previo [...] o salvo que la comunicación pueda ampararse en otra base de legitimación de las previstas en el artículo 6.1» del RGPD. Entró en vigor el **29-jun-2023** (disposición final sexta).

**Circular 1/2023 [verificado]**:

- **Quién**: todo el que haga llamadas comerciales, sea cual sea su sector.
- **Bases**: consentimiento o **interés legítimo** (6.1.f). **No** el contrato (6.1.b).
- **Interés legítimo**: hay que hacer y documentar **antes** la ponderación. Hay presunción de licitud cuando hay **relación contractual previa** y se ofrecen productos **similares** (mismos requisitos que el art. 21.2 LSSI). **No se presume la expectativa razonable** si no hay relación o interacción **en el último año**.
- **Prohibido**: llamar a **números generados aleatoriamente** sin consentimiento (art. 2). Números de **guías de abonados**: solo si el abonado dio consentimiento específico para uso comercial.
- **Sistemas de exclusión**: **consulta previa obligatoria** (art. 4, que remite al art. 23 LOPDGDD).
- **Datos de contacto profesional** (art. 5): se presume lícito el tratamiento de personas físicas que presten servicios en una persona jurídica, de empresarios individuales y de profesionales liberales «en los casos y términos previstos en el artículo 19» LOPDGDD. Y en el preámbulo: solo para ofertas «relacionadas con la actividad profesional o empresarial» y «no [...] entablar relación en cuanto tales personas físicas».
- **Durante la llamada** (art. 6): identificarte tú y a quien representas, decir que es comercial, informar de cómo oponerse; **cualquier negativa clara = oposición, inmediata**; recomienda **grabar** para acreditar cumplimiento.
- **Fuera de la Circular** (art. 1.2): obtener datos de terceros, perfilar y enriquecer **no están cubiertos** y necesitan su propia base legal. Esto afecta de lleno a cazaleads.

**¿Se aplica a empresas y autónomos?**

- **Autónomos y personas físicas en empresas**: sí, con la presunción del art. 19 para su actividad profesional (AEPD, FAQ-0506 [verificado]).
- **Teléfono general de una persona jurídica**: la Circular no dice si una persona jurídica es «usuario final» a estos efectos. **DUDOSO**. El criterio prudente: tratar la llamada a una empresa como llamada comercial **con consulta de exclusiones y respeto inmediato al «no»**.
- **Lista Robinson**: la AEPD dice que si estás inscrito solo te pueden llamar con **consentimiento específico** (FAQ de publicidad no deseada [verificado por resumen]). Se inscriben **personas físicas**; una empresa **no** puede [secundaria + home].

**Prefijo 400 (novedad, verificada hoy)**:

- **Resolución de 14 de abril de 2026** (BOE 16-abr-2026, BOE-A-2026-8409): atribuye el segmento **400** (números de nueve dígitos) a llamadas comerciales. Solo **saliente**: no recibe llamadas, y **está prohibido llamar a un 400**.
- Plazo de 6 meses desde el día siguiente a la publicación; el Ministerio comunicó **«a partir de mañana, sábado 17 de octubre»** las llamadas comerciales solo desde 400 **[secundaria, nota de prensa digital.gob.es; coincide con el cálculo]**. A fecha de hoy **ya es exigible**.
- El apartado primero.2 limita la obligación a «las empresas comprendidas en el ámbito de aplicación» de la **Ley 10/2025** (art. 16.3). El art. 2 de esa ley cubre servicios básicos (agua, gas, electricidad, transporte, postales, comunicaciones, financieros) y **empresas que venden a consumidores y tienen al menos 250 trabajadores, o >50 M€ de facturación, o >43 M€ de balance** [verificado]. **Pero** el apartado sexto añade que, pasado el plazo, «las llamadas comerciales sólo podrán efectuarse a través del rango 400». **DUDOSO**: si una pyme o autónomo que llama a otros negocios está obligado. **Recomendación prudente**: usar un operador que dé numeración 400 y avisar al usuario.
- **Bloqueo**: la Ley 10/2025 art. 16.4 obliga a los operadores a bloquear llamadas de números con indicios de originar llamadas comerciales sin el código específico [verificado]. Riesgo real de que se corten las llamadas.
- La Ley 10/2025 declara además nulos los contratos cerrados por llamada sin consentimiento (nota de prensa de La Moncloa, **[secundaria]**): no se leyó en el BOE.

### 4.3 WhatsApp

- **Marco legal**: art. 21 LSSI («medio de comunicación electrónica equivalente»). Una resolución de la AEPD sancionó con **5.000 €** a una consultora por publicidad por WhatsApp sin consentimiento (art. 21.1) **[secundaria: Economist & Jurist]**. La equiparación de SMS y apps de mensajería al email es interpretación asentada pero **no leí el texto de la resolución**.
- **Marco contractual [verificado]**: política de WhatsApp Business (23-sep-2026): solo contactar a quien dio su número **y** el opt-in. El usuario es el único responsable de que ese consentimiento cumpla la ley local. Pide consentimiento por categoría de mensaje y respetar el rechazo.
- **Conclusión**: mensaje frío por WhatsApp = **no**. Sí: responder a quien escribió, o escribir a quien dio opt-in (formulario con casilla, enlace `wa.me` que el cliente inicia). Usar la app personal para envíos masivos: **[sin comprobar]** si viola las condiciones del WhatsApp normal; el riesgo es de bloqueo de cuenta.

### 4.4 Visita presencial a un negocio

- No he encontrado **ninguna norma** que prohíba que un comercial entre en un negocio abierto al público a presentarse. **[sin comprobar]** (no se buscó norma municipal ni de comercio ambulante).
- Lo que sí regula el derecho: (a) **datos**: si apuntas el nombre y cargo de una persona en tu CRM, es tratamiento (RGPD) y entra el art. 14 si el dato no te lo dio ella; (b) **venta fuera de establecimiento a consumidores** (TRLGDCU): aplica a particulares, **[sin comprobar]**; (c) **propiedad privada**: respetar «no pasar» y la negativa a atenderte.
- **Matiz**: el domicilio de un autónomo que trabaja en casa es zona gris **DUDOSO**.
- **Conclusión**: es el canal más sólido y el que la skill pone primero cuando el negocio está cerca. Condición: respeto al «no» y no guardar más de lo necesario.

### 4.5 Correo postal

- No cubierto por la LSSI (no es medio electrónico). Aplica RGPD: base de **interés legítimo** (considerando 47: el marketing directo «puede considerarse realizado por interés legítimo» [verificado]), con información del art. 14 en el envío y derecho de oposición.
- **Lista Robinson cubre correo postal** de personas físicas; para marketing directo hay que consultarla (art. 23.4 LOPDGDD [verificado]). A una **persona jurídica** (carta a «Panadería X S.L.») no hay dato personal en la dirección postal del negocio.
- **Conclusión**: **se puede** a empresas; **con condiciones** a autónomos y personas físicas.

### 4.6 Mensajes por LinkedIn e Instagram

- **Ley**: mensajes directos en redes son «medio equivalente» **según interpretación habitual; sin comprobar** que la AEPD lo haya afirmado para DMs de redes.
- **Contrato**: LinkedIn prohíbe bots y automatización [verificado]; Instagram **sin comprobar**.
- **Conclusión**: un mensaje **manual, individual, relevante, con cómo decir no**: **con condiciones**. Automatizar envíos o raspar perfiles para ello: **no**.

---

## 5. Extracción de datos

### 5.1 Datos públicos y registros

- **«Público» no es «libre de usar»**. Que un dato esté publicado no equivale a consentimiento (RGPD). Las Directrices 03/2026 del CEPD sobre web scraping (consulta pública el 7-jul-2026) lo dicen expresamente y añaden que `robots.txt`, `ai.txt` y los CAPTCHA son señal de que el sitio no quiere ser rastreado **[secundaria: Cuatrecasas; no leí el texto del CEPD]**.
- **Reutilización de información del sector público** (Ley 37/2007): **sin comprobar** hoy el texto. Lo que sí está verificado: el **aviso legal del BOE** permite la reutilización comercial citando la fuente («Fuente de los datos: Agencia Estatal Boletín Oficial del Estado» / «Basado en datos de...»), sin desnaturalizar el sentido, sin dar apariencia oficial, y **cumpliendo RGPD y LOPDGDD si hay datos personales** (BORME incluye nombres de administradores).
- **Registro Mercantil (nota simple y publicidad formal)**: **sin comprobar** si hay restricción de uso publicitario; no se localizó el artículo.
- Datos abiertos municipales y estatales: cada conjunto trae su licencia (muchos CC BY 4.0; ver `fuentes-registros-y-datos-abiertos.md`).

### 5.2 Bases de datos: derecho sui generis

- **TRLPI art. 133 [verificado]**: protege la **inversión sustancial** del fabricante; este puede prohibir la **extracción y/o reutilización de la totalidad o de una parte sustancial** del contenido, y **no se autoriza** la extracción o reutilización **repetida o sistemática** de partes no sustanciales que sea contraria a la explotación normal o cause perjuicio injustificado (133.2).
- **Duración [verificado, art. 136]**: 15 años desde el 1 de enero siguiente a la fecha de terminación (o de puesta a disposición).
- **Excepciones (art. 135)**: usuario legítimo para fines privados de bases no electrónicas, enseñanza o investigación **no comercial** con cita de fuente, seguridad pública y procedimientos. **Ninguna** ampara la prospección comercial.
- **Consecuencia para cazaleads**: raspar de forma sistemática un directorio (páginas amarillas, Google Maps, un directorio sectorial) para volcarlo en tu propia base es el supuesto típico de riesgo. **DUDOSO** el umbral de «parte sustancial».

### 5.3 Google Maps y directorios

- **Google Maps**: la API es un contrato. **3.2.3(a) prohíbe copiar y guardar nombres y direcciones** y **(b) prohíbe el caching** salvo lo permitido por servicio [verificado]. Es decir, **incluso usando la API oficial, volcar resultados a tu CRM puede infringir las condiciones**. Raspar la web de Maps (sin API) es peor.
- **Directorios** (Empresite, Infocif, Páginas Amarillas…): cada uno tiene condiciones propias que normalmente prohíben extracción automatizada; varios ponen CAPTCHA (ver la otra ficha). **[sin comprobar]** texto de cada uno.

### 5.4 Criterio de la AEPD sobre scraping

- La AEPD tiene una página de **criterio jurídico** (resolución de archivo `ai-00059-2024`, resumen publicado el **25-nov-2025**). Principio: el scraping que recoge datos personales **sí implica tratamiento** sujeto a la normativa; en ese caso archivó porque no se probó que hubiera datos personales (solo un gráfico agregado). Aviso: **quien use la herramienta con datos personales debe cumplir** la normativa **[verificado en la página; no leí la resolución completa]**.
- **No he encontrado** una guía de la AEPD específica sobre scraping **para prospección comercial**. Lo más cercano: la Circular 1/2023, art. 1.2, que dice que **obtener datos de contacto de terceros, perfilar y enriquecer** requieren **su propia base legal** y cumplir todos los principios [verificado].

---

## 6. Deber de información, oposición y lista de exclusión

### 6.1 Art. 14 RGPD (datos que no vienen del interesado) [verificado en EUR-Lex]

Hay que informar de: identidad del responsable, finalidad y base jurídica, categorías de datos, destinatarios, plazo, derechos y **de qué fuente proceden los datos** (14.2.f).

Cuándo:

- «dentro de un plazo razonable [...] y a más tardar dentro de **un mes**» (14.3.a);
- si los datos se usan para comunicarse con el interesado, «a más tardar en el momento de la **primera comunicación**» (14.3.b).

Excepciones (14.5): el interesado ya tiene la información, o **comunicarla es imposible o supone un esfuerzo desproporcionado**. La excepción es **restrictiva**; el CEPD la admite solo tras una ponderación y exige además información **pública** en la web del responsable **[secundaria]**.

**Para cazaleads**: la skill debe (a) guardar la **fuente de cada dato** (esta es la razón de la procedencia por campo en la fusión); (b) preparar el aviso de privacidad y la frase de primer contacto (identidad, de dónde sale el dato, cómo oponerse); (c) avisar de que el plazo de un mes empieza al obtener el dato, no al contactar.

### 6.2 Oposición y lista de exclusión

- **Art. 21 RGPD [verificado]**: en marketing directo, el interesado puede oponerse **en todo momento**; al oponerse «los datos personales dejarán de ser tratados para dichos fines»; el derecho debe mencionarse **explícitamente a más tardar en la primera comunicación**.
- **LOPDGDD art. 23 [verificado]**: es lícito tratar datos para **evitar** enviar comunicaciones a quien se negó (lista de exclusión propia); quien haga marketing directo **debe consultar los sistemas de exclusión** que le afecten y excluir a los inscritos (23.4); no hace falta consultar si el afectado **consintió**; si alguien dice que no quiere publicidad, hay que **informarle de los sistemas de exclusión existentes** (23.3).
- **Para cazaleads**: lista propia de «no contactar» por NIF/teléfono/dominio, que **se aplica antes** de proponer cualquier canal y **sobrevive** a los reimports.

---

## 7. Resumen breve fuera de España

| País | Email | Llamada / teléfono | Notas | Estado de la comprobación |
|---|---|---|---|---|
| **Reino Unido** | PECR: a **empresas** (sociedades, LLP, organismos) se puede; a **autónomos y algunas sociedades de personas** = como particulares (consentimiento o *soft opt-in* de clientes). Buena práctica: lista propia de «no». Direcciones con nombre en empresas pueden plantear protección de datos | TPS y CTPS (registro de empresas): **sin comprobar** en esta prueba | *Soft opt-in* no cubre prospectos ni listas compradas | ICO **[verificado]** para email; teléfono **[sin comprobar]** |
| **Francia** | CNIL: a profesionales basta **información previa + oposición** (opt-in solo para particulares). Direcciones nominativas: ponderación documentada y oposición; adivinar una dirección por patrón exige informar a la persona y permitir oposición | Desde el **11-ago-2026** (Ley 2025-594): al **consumidor** solo con consentimiento previo; Bloctel desaparece. Para profesionales, **derecho de oposición**. Textos de aplicación aún pendientes | La DGCCRF no se pudo abrir (403) | CNIL por búsqueda **[secundaria]**; Légifrance **[sin comprobar]** |
| **Alemania** | UWG §7: el email, SMS y fax exigen **consentimiento expreso**, **también a empresas** (la presunta no basta) | A empresas basta **consentimiento presunto**, pero con **relación concreta con su actividad**; el teléfono publicado en membrete, directorio o Impressum **no** lo da; negativa expresa lo excluye | Doble opt-in habitual | IHK por búsqueda **[secundaria]**; sin leer §7 |
| **EE. UU.** | **CAN-SPAM**: opt-out, **sin excepción B2B**; cabecera veraz, asunto no engañoso, identificar como anuncio, **dirección postal física**, vía clara de baja atendida en **10 días hábiles**; hasta **53.088 $** por email [verificado, FTC] | **TCPA**: llamadas automáticas o pregrabadas a móviles exigen **consentimiento expreso por escrito**. La regla «one-to-one» fue anulada por el Tribunal del 11.º Circuito (ene-2025) y la FCC la eliminó; sigue el estándar anterior. Reglas de revocación aún en movimiento **[secundaria]**. Aplicación de DNC a números de empresa: **[sin comprobar]** | Leyes estatales más estrictas (p. ej. horarios y registros propios) **[sin comprobar]** | FTC **[verificado]**; TCPA **[secundaria]** |
| **Latinoamérica** | **Colombia**: Ley 2300 de 2023 («Dejen de fregar») regula canales, horarios y frecuencia de contacto al consumidor, también comunicaciones comerciales; vigila la SIC. **Chile**: Ley 21.719 de datos personales, vigencia prevista 1-dic-2026 con proyecto para aplazarla (fecha final **DUDOSA**). **México, Argentina, Brasil**: **sin comprobar** | Colombia: ver izquierda; resto **sin comprobar** | Cada país distinto; no asumir | Colombia y Chile por búsqueda **[secundaria]** |

---

## 8. Tabla canal → se puede / con condiciones / no

Lectura: **Sí** = se puede sin más requisito que el sentido común y el art. 14. **Condiciones** = se puede si se cumple lo indicado. **No** = no sin consentimiento previo o relación previa. **DUDOSO** = la ley o la práctica no están claras. Siempre sujeto a «esto no es asesoría legal».

Para contactos **de primer contacto en frío** (sin relación previa ni consentimiento):

| Canal | Empresa (persona jurídica) | Autónomo / empresario individual | Particular |
|---|---|---|---|
| **Visita presencial al negocio** | **Sí.** Respeto al «no». Datos que apuntes: art. 14 | **Sí** en su local profesional. Domicilio: **DUDOSO** | **Condiciones** (consumidor: normas de venta fuera de establecimiento, sin comprobar) |
| **Llamada** | **Condiciones / DUDOSO**: consultar exclusiones, identificarte, parar ante un «no», prefijo 400 si te corresponde. La Circular no aclara si una persona jurídica es «usuario final» | **Condiciones**: solo ofertas ligadas a su actividad profesional (art. 19 LOPDGDD, Circular art. 5); consulta de exclusiones; ponderación documentada; 400 | **No** salvo consentimiento o interés legítimo con relación en el último año; nunca números aleatorios ni de guía sin consentimiento |
| **WhatsApp** | **No** en frío (art. 21 LSSI por equivalencia + política de WhatsApp). **Sí** a quien te escribió o dio opt-in | **No** en frío; **sí** con opt-in | **No** en frío |
| **Email** | **No** en sentido estricto (art. 21 LSSI). `info@`: **DUDOSO** (práctica B2B extendida, sin amparo expreso) | **No** en frío; sí si es cliente (art. 21.2) | **No** en frío; sí si es cliente |
| **Correo postal** | **Sí** | **Condiciones**: interés legítimo, consulta Robinson, art. 14 en el envío | **Condiciones**: igual, y **consultar Lista Robinson** |
| **DM en LinkedIn / Instagram** | **Condiciones**: manual, individual, relevante, con forma de decir no; **no** automatizar | **Condiciones**: igual | **Condiciones / No recomendado**: más riesgo; consumidor |
| **Formulario de contacto de su web** | **DUDOSO**: se escribe a un canal público de la empresa; se suele tolerar si es relevante y puntual; **sin comprobar** criterio | **DUDOSO** | **No recomendado** |

Nota sobre la columna «autónomo» frente a «empresa»: **en la práctica el autónomo se trata como persona física** (más protección). Cuando la skill no sabe si es sociedad o autónomo, debe asumir **autónomo**.

---

## 9. Texto en llano que la skill debe enseñar al usuario

> Pensado para pegar tal cual en la salida de la skill. Español de calle, sin latín.

**Aviso, léelo una vez**

cazaleads te ayuda a encontrar y ordenar negocios a los que ofrecer lo tuyo. **No envía nada por ti.** Lo que mandes, llames o escribas lo haces tú y **la responsabilidad es tuya**. Esto es una guía práctica, **no es asesoría legal**; si vas a hacer algo grande o dudas, pregunta a un abogado o a la Agencia de Protección de Datos (AEPD).

**Lo que se puede hacer sin dudar**

- **Pasarte por el negocio.** Es el canal más limpio. Preséntate, enseña lo tuyo y si te dicen que no, te vas.
- **Mandar una carta** a una empresa. Si es a una persona concreta (un autónomo), mira antes la Lista Robinson.
- **Contestar** a quien te escribió o te llamó.

**Lo que se puede con cuidado**

- **Llamar por teléfono.** Preséntate al empezar («Soy X, de Y, te llamo para ofrecerte Z»), di que es una llamada comercial, y si dicen que no quieren, **paras y no vuelves a llamar**. Llama por algo relacionado con **su negocio**. Mira antes si el número está en la Lista Robinson. Desde el 17 de octubre de 2026 las llamadas comerciales deben hacerse desde un número que empiece por **400**; pregunta a tu operador (si eres una empresa pequeña no está claro si te obliga, pero te pueden bloquear la llamada).
- **Escribir un mensaje a mano por LinkedIn o Instagram**, uno a uno, sobre algo que le sirva y con una forma fácil de decir que no. **Nada de automatizar.**

**Lo que no debes hacer**

- **Mandar emails en frío** a gente con la que no tienes relación. La ley española prohíbe la publicidad por email que no se ha pedido, y **no hace excepción por ser empresa**. Que la dirección esté publicada en su web **no** te da permiso.
- **Escribir por WhatsApp en frío.** Ni la ley ni WhatsApp lo permiten sin que la otra persona haya dicho antes que sí.
- **Llamar a números al azar** o sacados de una guía sin permiso.

**Si guardas datos de personas** (un nombre, un cargo, un teléfono personal)

1. Guarda **de dónde** sacaste cada dato. Si alguien te lo pregunta, tienes que poder decírselo.
2. Si no te lo dio la propia persona, **avísala como tarde en un mes** o en tu primer mensaje (lo que ocurra antes): quién eres, de dónde sacaste el dato, para qué lo usas y cómo pedir que lo borres.
3. **Si alguien te dice que no quiere más contacto, apúntalo y no vuelvas a escribirle.** Esa lista de «no» es tuya, mantenla.
4. Guarda **solo lo necesario** para contactar con su negocio.

**De dónde sacas los datos también importa**

- **Google Maps** no te deja copiar y guardar nombres y direcciones en tu propia base. Úsalo para **mirar** y para **planear la ruta**, no para volcarlo.
- Webs y directorios: muchos prohíben copiarlos de forma automática. Los registros públicos (BORME, datos abiertos municipales) sí se pueden reutilizar **citando la fuente**; pero si salen nombres de personas, valen las reglas de arriba.
- Sacar de golpe un directorio entero puede chocar con el **derecho de quien lo creó** sobre esa base de datos.

**Si estás fuera de España**

Cada país es distinto. En **Estados Unidos** el email comercial se permite si incluyes tu dirección postal y una baja que funcione (y hay más reglas para llamadas automáticas). En el **Reino Unido** a las empresas puedes escribirles, a los autónomos no. En **Alemania** el email en frío está muy restringido. En **Francia**, desde agosto de 2026 las llamadas en frío a particulares necesitan su permiso. En el resto de países, **consulta antes**.

---

## 10. Recomendación: conector, receta o descarte

### Entran como conector en código (stdlib Python, sin clave)

| Qué | Para qué en la skill | Notas |
|---|---|---|
| **BOE API de legislación consolidada** | Al arrancar o al pedirlo: comprobar `fecha_actualizacion` de LSSI, LOPDGDD, Ley 11/2022, Ley 10/2025, Resolución 400 y avisar si cambió algo desde la ficha | `urllib.request` con `Accept: application/xml`; leer el índice para sacar el id del bloque (no asumir `a{N}`) |
| **Lista interna de exclusión** (no es una fuente, es un módulo) | Aplicarla antes de proponer cualquier canal; guardar fecha, motivo y fuente de la baja | Es lo que sostiene el art. 21 RGPD y el art. 23 LOPDGDD |
| **Procedencia por campo** (en la fusión) | Cumplir el art. 14.2.f y responder «¿de dónde sacaste mis datos?» | Guardar fuente + fecha de obtención de cada dato |

### Entran como receta con navegador (la skill guía, el humano abre)

- **Lista Robinson, consulta de anunciante**: alta del usuario y consulta de sus listas. Pide cuenta; no se automatiza.
- **Buscador de resoluciones de la AEPD**, cuando el usuario quiera ver un precedente.
- **Condiciones específicas de Google Places** y de cada directorio antes de usarlo, **si** el usuario decide usarlo.
- **Textos oficiales de otros países** (Légifrance, ICO, FTC) si el usuario opera fuera: la receta es enlazar al texto y recordar que se lee con el abogado.

### Se descartan

- **Cualquier envío automático** (email, WhatsApp, LinkedIn, llamadas): fuera del producto por diseño.
- **Raspar Google Maps o directorios** como conector por defecto: choca con las condiciones y con el sui generis.
- **Comprar o importar listas** de emails y teléfonos de terceros: sin base legal clara y sin procedencia.
- **Resúmenes de despachos y blogs como fuente de la skill**: solo orientativo; la skill cita el texto oficial.
- **Adivinar emails por patrón** (`nombre.apellido@dominio`): la CNIL francesa exige informar a la persona; en España es dato personal sin fuente.

---

## 11. Trampas

1. **El art. 21 LSSI no tiene excepción B2B.** La confusión viene de mezclarlo con el interés legítimo del RGPD y con el art. 19 LOPDGDD, que son normas de **protección de datos**, no de **comunicaciones comerciales**. Las dos cosas hay que cumplirlas.
2. **El interés legítimo (RGPD) no levanta la prohibición de la LSSI.** Puedes tener base legal para **tratar** el dato y aun así no poder **enviar** el email.
3. **La API del BOE: el id del artículo no es `a{N}` en todas las leyes.** Leer `texto/indice` primero. Y sin `Accept: application/xml` puede dar 400 o 404.
4. **El HTML consolidado del BOE se corta con fetch**: la Ley 11/2022 mide más de 600.000 caracteres y el art. 66 queda fuera. Usar la API.
5. **Los PDF de la AEPD no se leen como texto** con el fetch normal (llegan como binario). Descargar y convertir, o ir al BOE.
6. **El prefijo 400**: el apartado primero.2 limita a las empresas de la Ley 10/2025, pero el apartado sexto dice «las llamadas comerciales sólo podrán efectuarse a través del rango 400». No asumir que una pyme queda libre; tampoco que está obligada.
7. **«Público» no significa «consentido»**: ni el email de la web, ni el teléfono del Impressum, ni el perfil público de LinkedIn (CEPD 03/2026; AEPD 2017).
8. **Google Maps API ≠ permiso para guardar.** 3.2.3(a)(iii) cita expresamente copiar y guardar nombres y direcciones.
9. **Una dirección `info@` no es dato personal, pero el mensaje sigue siendo publicidad.** No son la misma pregunta.
10. **La Circular 1/2023 deja fuera** obtener datos de terceros, perfilar y enriquecer (art. 1.2). Que una llamada sea lícita no legitima cómo conseguiste el número.
11. **Lista Robinson**: solo personas físicas; no protege a empresas; **consultar** es obligatorio para marketing directo (art. 23.4 LOPDGDD) salvo que haya consentimiento.
12. **Fechas que cambian**: UK (Ley de Uso y Acceso a Datos 2025 y multas de PECR), Francia (decretos de aplicación pendientes), Chile (aplazamiento), TCPA (reglas de revocación). Cualquier cifra de multa extranjera: **[sin comprobar]** salvo CAN-SPAM.
13. **Cifras de multas LSSI**: leve hasta 30.000 €, grave 30.001-150.000 €, muy grave 150.001-600.000 € (art. 39.1, leído hoy). La AEPD a veces **apercibe** en vez de multar (art. 39 bis, **[secundaria]**).
14. **Los datos de esta ficha caducan.** Última modificación leída hoy: LSSI 23-ene-2025, LOPDGDD y Ley 11/2022 27-dic-2025, Google Maps 26-ago-2026, WhatsApp 23-sep-2026, LinkedIn 3-nov-2025. La skill debería revisarlos al menos cada seis meses.

---

## 12. Fuentes consultadas hoy

**Oficiales (leídas)**

- LSSI, texto consolidado y API: `https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2002-13758` (arts. 21, 38, 39 y Anexo f).
- LOPDGDD: `https://boe.es/buscar/pdf/2018/BOE-A-2018-16673-consolidado.pdf` (arts. 19 y 23).
- Ley 11/2022, art. 66: `https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/BOE-A-2022-10757/texto/bloque/a6-8`.
- Circular AEPD 1/2023: `https://boe.es/boe/dias/2023/06/28/pdfs/BOE-A-2023-15071.pdf`.
- Ley 10/2025: `https://boe.es/boe/dias/2025/12/27/pdfs/BOE-A-2025-26698.pdf` (arts. 2, 16 y disposición transitoria única).
- Resolución de 14-abr-2026 (prefijo 400): `https://boe.es/buscar/pdf/2026/BOE-A-2026-8409-consolidado.pdf`.
- TRLPI: `https://boe.es/buscar/pdf/1996/BOE-A-1996-8930-consolidado.pdf` (arts. 133, 135, 136).
- RGPD: `https://eur-lex.europa.eu/legal-content/ES/TXT/HTML/?uri=CELEX:32016R0679` (arts. 14 y 21, considerando 47).
- Aviso legal del BOE: `https://www.boe.es/informacion/aviso_legal/index.php`.
- AEPD, FAQ llamadas a profesionales: `https://www.aepd.es/preguntas-frecuentes/5-publicidad-no-deseada/FAQ-0506-recepcion-de-llamadas-publicitarias-si-soy-un-empresario-individual-o-un-profesional-liberal`.
- AEPD, criterio sobre herramientas de data scraping: `https://www.aepd.es/informes-y-resoluciones/criterios-juridicos-aepd/herramientas-data-scraping-para-evaluacion-de-tendencias`.
- Google Maps Platform: `https://cloud.google.com/maps-platform/terms`.
- WhatsApp Business: `https://whatsappbusiness.com/es-la/policy/`.
- LinkedIn: `https://www.linkedin.com/legal/user-agreement`.
- ICO, email marketing: `https://ico.org.uk/for-organisations/direct-marketing-and-privacy-and-electronic-communications/guide-to-pecr/electronic-and-telephone-marketing/electronic-mail-marketing/`.
- FTC, CAN-SPAM: `https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business`.
- Lista Robinson: `https://www.listarobinson.es/`.

**Secundarias (orientativas, no sustituyen al texto oficial)**

- Nota de prensa del Ministerio sobre el prefijo 400: `https://digital.gob.es/comunicacion/notas-prensa/secretaria-estado-telecomunicaciones-e-infraestructuras-digitales/2026/10/a-partir-de-manana-las-llamadas-comerciales-solo-podran-realizar` (solo se leyó el titular).
- Cuatrecasas sobre las directrices CEPD 03/2026: `https://www.cuatrecasas.com/es/spain/propiedad-intelectual/art/web-scraping-ia-generativa-directrices-cepd`.
- Resoluciones AEPD antiguas sobre email corporativo (2014-2019), localizadas por búsqueda en `aepd.es/documento/`; no se leyeron una a una.
- Economist & Jurist, sanción de 5.000 € por WhatsApp.
- CNIL, fichas de prospección por email y por teléfono, por búsqueda: `https://www.cnil.fr/fr/communication-electronique-quelles-regles`.
- IHK (Stuttgart, Ulm, Fráncfort), por búsqueda.
- Función Pública de Colombia: `https://www.funcionpublica.gov.co/eva/gestornormativo/norma.php?i=213990`.
- Despachos y prensa sobre Chile 21.719, TCPA y Lista Robinson.

**No se pudieron leer**: Fieldfisher (403), DGCCRF (403), PDF de la AEPD (binario sin conversión), condiciones específicas de Google Places, Instagram, Légifrance, Ley 37/2007, Reglamento del Registro Mercantil, directrices CEPD 03/2026 en el original, regulación de México, Argentina y Brasil.
