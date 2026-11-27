---
titulo: Registros mercantiles y APIs abiertas del hueco internacional (Europa, LatAm, EE. UU.) y truco del Impressum
fecha: 2026-11-22
---

# Hueco internacional: registros abiertos y Impressum/mentions légales para cazaleads

Pruebas hechas el 2026-11-22 con `curl` y `urllib` (solo GET, pocas, con pausa de 1 s, User-Agent `cazaleads-research/0.1`). «Probado» = respondió hoy a una consulta real. Lo no comprobado pone «sin comprobar». Los ejemplos van recortados y sin personas físicas (nombres, fechas de nacimiento y emails sustituidos por `[...]`). Complementa a `fuentes-registros-y-datos-abiertos.md` (que ya cubre ES, UK, FR-SIRENE, GLEIF, VIES, SEC, MX, CO, AR y CL en teoría).

Estados: `funciona-sin-clave` · `necesita-navegador` · `necesita-clave` · `bloqueada` · `sin-comprobar`.

## 0. Cómo se hizo (método, para repetirlo)

1. Para cada país, buscar el registro oficial y su doc de API; probar primero el endpoint «de búsqueda» y luego el «de ficha por identificador» con una empresa grande y pública (ejemplos: Equinor, Nokia, Bolt, Banco do Brasil, PKP, ING Bélgica, Siemens). Las empresas grandes evitan tocar datos de pequeños autónomos.
2. Mirar siempre tres cosas en la respuesta: cabeceras (`x-ratelimit-*`, `retry-after`), si trae web/teléfono/email, y si trae personas físicas (RGPD).
3. Registrar el estado con la regla: 200 con JSON útil sin credencial = `funciona-sin-clave`; 401/403 «key necessary» = `necesita-clave`; formulario JSF/ASP, Cloudflare o WAF «Request Rejected» = `necesita-navegador` o `bloqueada`.
4. Una prueba de WAF rechazada NO se esquiva (no se cambia el User-Agent para colarse): se anota `bloqueada` y se pasa a receta de navegador o se descarta.
5. Para el Impressum: bajar 4-5 páginas reales de empresas grandes, pasar el texto por `re` (stdlib), y quedarse solo con las regex que acertaron; las que no, van a «trampas».

## 1. Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba | Condiciones de uso |
|---|---|---|---|---|---|
| Brønnøysund Enhetsregisteret `data.brreg.no` | NO | Razón social, CNAE (`naeringskode`), dirección, web, teléfono, móvil, email (cuando existe), nº empleados, administradores (`/roller`), filtro por municipio y actividad | Gratis | **funciona-sin-clave** (probado: búsqueda, ficha, roles, filtro CNAE+municipio) | NLOD 2.0 (licencia abierta noruega, atribución); `/roller` trae personas con fecha de nacimiento: no guardar |
| PRH/YTJ `avoindata.prh.fi/opendata-ytj-api/v3` | FI | Razón social, formas jurídicas, actividad TOL, dirección, web (`website`), situación; búsqueda por nombre, municipio, CP, actividad | Gratis | **funciona-sin-clave** (probado) | Abierto, CC BY 4.0 según la página del PRH (sin comprobar en la ficha); sin teléfono ni email en lo probado |
| Estonia e-Business Register: autocompletado `ariregister.rik.ee/est/api/autocomplete` | EE | Nombre, código de registro, estado, dirección legal, forma jurídica | Gratis | **funciona-sin-clave** (probado) | Uso interactivo; sin licencia explícita en la respuesta |
| Estonia datos abiertos (zip CSV/JSON/XML) `avaandmed.ariregister.rik.ee` | EE | Volcado completo diario: `lihtandmed` (simple), `yldandmed` (general), personas, accionistas | Gratis | **funciona-sin-clave** (HEAD 200, zip de 18,7 MB; contenido no abierto) | Datos abiertos del RIK; el zip no se bajó |
| Estonia XML-RPC/SOAP `ariregxmlv6.rik.ee` | EE | Servicio completo (WSDL 200) | Contrato con el RIK | **necesita-clave** (WSDL abierto, uso con usuario) | Sin comprobar |
| CVR Dinamarca `distribution.virk.dk` | DK | Elasticsearch del CVR | Gratis con registro | **necesita-clave** (401 Authorization Required) | Hay que pedir usuario a Erhvervsstyrelsen |
| `cvrapi.dk` (envoltorio no oficial) | DK | Nombre, dirección, CNAE, teléfono, email | Cuota gratis muy corta | **bloqueada** hoy (403 `QUOTA_EXCEEDED` para mi IP) | Tercero; requiere User-Agent con contacto real; sin comprobar el resto |
| KVK Open Dataset `opendata.kvk.nl/api/v1/hvds/basisbedrijfsgegevens/kvknummer/{n}` | NL | Solo BV y NV: fecha de inicio, activo S/N, insolvencia, forma, región de CP (2 dígitos), SBI | Gratis | **bloqueada** hoy (429 y 500 en mis pruebas; la doc dice 1 petición/min por IP) | CC BY 4.0; prohibido enriquecer para identificar personas. No da nombre ni dirección: sirve para validar, no para captar |
| KVK API (zoeken, basisprofiel) `api.kvk.nl/api/v2` | NL | Nombre, dirección, SBI, vestigingen | Pago por consulta (suscripción) | **necesita-clave** (401 incluso en `/test`) | Contrato KVK |
| KBO/BCE Public Search `kbopub.economie.fgov.be` | BE | Ficha HTML: nombre, dirección de sede, teléfono/email/web (si constan), forma jurídica, administradores, establecimientos | Gratis | **funciona-sin-clave** por GET a la ficha (probado con nº de empresa); búsqueda por nombre/CP no resuelta con mis parámetros | Web de consulta; automatizar masivo choca con los términos del servicio (sin comprobar) |
| KBO Open Data (CSV) | BE | Datos limitados de todas las entidades activas, actualización diaria | Gratis | **necesita-clave** (alta gratuita en el portal; descarga sin comprobar) | Reutilización gratis no comercial; el fichero completo cuesta 30.000 EUR/año para uso comercial |
| `cbeapi.be` (envoltorio) | BE | JSON de KBO | Con clave | **necesita-clave** (401) | Tercero |
| CRO Open Data `opendata.cro.ie` (CKAN con datastore) | IE | Nº de compañía, nombre, estado, tipo, fecha de alta, dirección (4 líneas), Eircode, NACE v2, fecha de últimas cuentas | Gratis | **funciona-sin-clave** (probado `datastore_search`) | CC BY 4.0; alta calidad para direcciones; sin web ni teléfono ni administradores |
| CRO API `api.cro.ie` | IE | Ficha completa con directores | Clave (portal CRO) | **bloqueada** sin clave (Cloudflare «Attention Required») | Sin comprobar |
| KRS Polonia `api-krs.ms.gov.pl/api/krs/OdpisAktualny/{krs}` | PL | Extracto oficial: nombre, NIP, REGON, dirección, web, domicilio de notificación electrónica, órganos de representación con nombres, objeto (PKD) | Gratis | **funciona-sin-clave** (probado, solo `rejestr=P` empresas) | Datos públicos del Ministerio de Justicia; trae nombres de administradores. Solo por nº KRS (no hay búsqueda por nombre: 404) |
| Lista blanca de IVA `wl-api.mf.gov.pl` | PL | Por NIP/REGON/cuenta: nombre, estado de IVA, dirección, representantes, cuentas bancarias | Gratis | **funciona-sin-clave** (probado por NIP; por KRS falló) | Ministerio de Finanzas; 100 consultas/día por IP según la doc (sin comprobar) |
| CEIDG v3 `dane.biznes.gov.pl/api/ceidg/v3/firmy` | PL | Autónomos (JDG): nombre, dirección, PKD, web, teléfono, email | Gratis con token | **necesita-clave** (401) | Token por alta en el portal |
| REGON/BIR1 `api.stat.gov.pl` | PL | Datos de GUS por NIP/REGON | Clave gratis | **necesita-clave** (portal web 200, API por SOAP con clave) | Sin comprobar más |
| BrasilAPI `brasilapi.com.br/api/cnpj/v1/{cnpj}` | BR | Razón social, fantasía, CNAE principal y secundarios, dirección, teléfonos, socios (QSA, CPF enmascarado), capital, situación | Gratis | **funciona-sin-clave** (probado) | Proyecto comunitario sobre dados abertos de la Receita; sin SLA; sin límite publicado (lo vi sin cabeceras de límite) |
| minhareceita.org | BR | Mismo esquema que BrasilAPI | Gratis | **funciona-sin-clave** (probado) | Comunitario |
| OpenCNPJ `api.opencnpj.org/{cnpj}` | BR | Ficha con email y teléfonos (campo `lgpd_anonimizado`) | Gratis | **funciona-sin-clave** (probado) | Comunitario; su doc se carga con JS |
| ReceitaWS `receitaws.com.br/v1/cnpj/{cnpj}` | BR | Ficha con email, teléfono, QSA | Gratis limitado | **funciona-sin-clave** (probado; `x-ratelimit-limit: 3` por minuto) | Plan gratuito: 3/min; plan de pago para volumen |
| CNPJ.ws `publica.cnpj.ws/cnpj/{cnpj}` | BR | Ficha con socios | Gratis limitado | **funciona-sin-clave** (probado; 3 por minuto) | Idem |
| Dados abertos CNPJ (Receita, zips mensuales) | BR | Todo el censo (empresas, establecimientos, socios, CNAE) | Gratis | **bloqueada/sin comprobar**: `dadosabertos.rfb.gov.br` dio timeout; la nueva ruta es `arquivos.receitafederal.gov.br` (Nextcloud) | Dados públicos; el volumen son decenas de GB |
| Búsqueda por CNAE+municipio en Brasil | BR | **No existe** como API pública sin clave | — | sin comprobar (solo vía volcado o proveedores de pago) | — |
| SUNAT Padrón Reducido RUC | PE | Volcado diario: RUC, razón social, estado, condición, ubigeo y dirección fiscal | Gratis | **funciona-sin-clave** (HEAD 200: zip de 395 MB, actualizado 21/11/2026; no bajado) | Datos abiertos de SUNAT; sin actividad CIIU ni teléfono en el padrón reducido (sin comprobar el layout) |
| IGJ / Registro Nacional de Sociedades `datos.jus.gob.ar` (CKAN) | AR | CUIT, razón social, tipo societario, domicilios fiscal y legal, actividad AFIP; muestra CSV + zip anuales | Gratis | **funciona-sin-clave** (probada la muestra CSV y el catálogo) | CC BY 4.0 |
| AFIP/ARCA padrón `soa.afip.gob.ar` | AR | Ficha por CUIT | Certificado digital | **necesita-clave** (la ruta antigua dio 404) | Sin comprobar |
| SII Chile (nómina de empresas, inicio de actividades) | CL | Estadísticas y nóminas | — | **necesita-navegador**: las rutas probadas devolvieron una página 404 del SII | Sin comprobar |
| Registro de Empresas y Sociedades (datos.gob.cl, CKAN) | CL | CSV anuales de constituciones 2013-2020+: RUT, razón social, fecha, tipo | Gratis | **funciona-sin-clave** (catálogo y URLs de recurso vistas; CSV no bajado) | CC BY |
| Portal da Justiça / Publicações MJ `publicacoes.mj.pt` | PT | Publicaciones de actos societarios (constitución, nombramientos) | Gratis | **necesita-navegador** (ASP.NET con estado; página 200 pero consulta por formulario) | Términos del portal; consulta pública |
| dados.gov.pt «Atos do registo comercial» (CKAN-like API) | PT | Dataset de actos del registo comercial de la DGPJ | Gratis | **funciona-sin-clave** (catálogo `api/1/datasets`; recurso no abierto) | cc-by |
| NIF.pt `nif.pt/?json=1&q=` | PT | Nombre, dirección, contacto por NIF | Clave | **necesita-clave** («Key necessary») | De pago por volumen |
| Racius | PT | Ficha de empresa con actos, cuentas y marcas (960 mil empresas) | Web gratis, API de pago | **necesita-navegador** (HTML 200; sin API pública) | Términos propios; sin comprobar scraping |
| Registro Imprese / Infocamere | IT | Visura camerale, administradores, REA, PEC | Visura de pago | **necesita-clave** (web 200; los datos están detrás de cuenta y pago) | Sin comprobar |
| ANAC open data `dati.anticorruzione.it` | IT | Adjudicatarios de contratos públicos (CIG, importe, empresa) | Gratis | **bloqueada**: el WAF respondió «Request Rejected» a las dos peticiones de API/catalogo con mi cliente. No se insistió | Datos abiertos IODL/CC; solo recipe de navegador o descarga manual |
| dati.gov.it (CKAN) | IT | Catálogo con datasets de empresas: «Numero imprese per comune» (CC0), registros sectoriales (funerarias, imprese storiche) | Gratis | **funciona-sin-clave** (probado `package_search`) | CC0/CC BY por dataset |
| IndicePA `indicepa.gov.it/ipa-dati` (CKAN) | IT | Administraciones públicas (no empresas) | Gratis | **funciona-sin-clave** (probado) | CC BY 4.0; útil solo si el cliente vende B2G |
| Handelsregister.de | DE | Datos oficiales | Pago por documento | **necesita-navegador** (JSF/PrimeFaces con sesión; sus términos prohíben automatizar y reutilizar) | **Descartar como conector**; términos restrictivos (lo dice también OffeneRegister) |
| OffeneRegister.de | DE | Volcado jsonl.bz2 y SQLite del Handelsregister (hasta ~2019): nombre, dirección registrada, cargos | Gratis | **funciona-sin-clave** (descarga enlazada; no bajada); la API Datasette `db.offeneregister.de` dio **502** hoy | Licencia abierta (OpenCorporates/OKF); datos viejos, para semilla no para frescura |
| Unternehmensregister / Bundesanzeiger | DE | Publicaciones y cuentas | Pago/limitado | **necesita-navegador** (SPA / redirección 302) | Términos propios |
| OpenCorporates API | global | Búsqueda de empresas | Clave (de pago salvo open data) | **necesita-clave** (401 «Invalid Api Token») | Ya visto: no entra en el producto sin clave |
| Registros estatales EE. UU. por Socrata: NY `data.ny.gov/resource/n9v6-gdp6.json` | US-NY | Nombre, fecha de alta, condado, tipo de entidad, agente de proceso (nombre y dirección) | Gratis | **funciona-sin-clave** (probado) | Datos abiertos del estado de NY |
| CO `data.colorado.gov/resource/4ykn-tg5h.json` | US-CO | Nombre, dirección principal, estado, tipo, agente | Gratis | **funciona-sin-clave** (probado con `$q` y `$where`) | Open data de Colorado |
| OR `data.oregon.gov/resource/tckn-sxa6.json` | US-OR | Nombre, tipo, dirección, ciudad, CP, agente | Gratis | **funciona-sin-clave** (probado) | Open data de Oregón |
| CT `data.ct.gov/resource/n7gp-d28j.json` | US-CT | Nombre, estado, nº de cuenta, dirección postal | Gratis | **funciona-sin-clave** (probado, campos muy pobres) | Open data de Connecticut |
| IA `data.iowa.gov` / WA `data.wa.gov` | US | — | — | IA devolvió página de la web, no JSON; WA dio 404 con el id probado: **sin comprobar** | — |
| Florida Sunbiz | US-FL | Búsqueda de entidades | — | **bloqueada** (Cloudflare «Just a moment…») | — |
| SEC `data.sec.gov/submissions/CIK….json` | US | Cotizadas: nombre, SIC, dirección, web | Gratis | **funciona-sin-clave** (probado; exige User-Agent identificado) | Ya visto en la ficha anterior |
| Impressum / mentions légales / aviso legal | DE/AT/CH/FR/IT/PT | Razón social, forma jurídica, sede, registro y número, representante, IVA, a veces capital | Gratis | **funciona-sin-clave** donde la web responde; varias grandes dan 403 | Es dato legal publicado por el propio negocio; ver sección 4 |

## 2. Detalle por fuente (lo que funcionó)

### 2.1 Noruega: Enhetsregisteret (el mejor de la lista)

- Búsqueda: `GET https://data.brreg.no/enhetsregisteret/api/enheter?navn=equinor&size=1`
- Ficha: `GET https://data.brreg.no/enhetsregisteret/api/enheter/923609016`
- Por actividad y municipio (la consulta de captación): `GET https://data.brreg.no/enhetsregisteret/api/enheter?naeringskode=56.110&kommunenummer=0301&size=2`. Probada: 2.630 restaurantes en Oslo, paginados con `page` y `size`.
- Roles: `GET .../enheter/{orgnr}/roller` (traen personas con fecha de nacimiento: el conector solo debe guardar el cargo y, si se guarda el nombre, tratarlo como dato personal).
- Sin clave, sin límite publicado en cabeceras (cabecera `cache-control: no-cache`). Otros filtros que se ven en la ficha: `forretningsadresse.postnummer`, `organisasjonsform`, `fraAntallAnsatte`. Hay descarga masiva en `.../enheter/lastned/csv` (HEAD 200, sin descargar).

Ejemplo recortado (ficha, empresa grande, sin personas):
```json
{"organisasjonsnummer":"923609016","navn":"EQUINOR ASA",
 "organisasjonsform":{"kode":"ASA","beskrivelse":"Allmennaksjeselskap"},
 "naeringskode1":{"kode":"06.100","beskrivelse":"Utvinning av råolje"},
 "hjemmeside":"www.equinor.com","telefon":"51 99 00 00","antallAnsatte":21182,
 "forretningsadresse":{"adresse":["Forusbeen 50"],"postnummer":"4035","poststed":"STAVANGER","landkode":"NO"}}
```
Ejemplo de búsqueda por actividad (pequeño negocio, email y móvil anonimizados): `{"organisasjonsnummer":"9XXXXXXXX","navn":"[...] AS","epostadresse":"[...]","mobil":"[...]","naeringskode1":{"kode":"56.110","beskrivelse":"Drift av restauranter"}}`.

Valor para cazaleads: único registro probado que da CNAE + municipio + web/teléfono/email en una llamada. Campos de contacto vacíos en la mayoría de las pequeñas.

### 2.2 Finlandia: PRH/YTJ v3

- Nombre: `GET https://avoindata.prh.fi/opendata-ytj-api/v3/companies?name=nokia&maxResults=1`
- Por ID: `.../companies?businessId=0112038-9`
- Por actividad y municipio: `.../companies?mainBusinessLine=56101&location=Helsinki&maxResults=2` (7 resultados) y por CP `postCode=00100`. Otros: `companyForm=OY`.
- La versión v1 (`/bis/v1`) ya no existe (404). Doc: `https://avoindata.prh.fi/en/ytj/swagger-ui` (el JSON del esquema está en `/v3/schema?lang=en`; `api-docs` da 404).
- Caché de una hora (`cache-control: max-age=3600`).
- Importante: los códigos de actividad son TOL 2008 de 5 dígitos; con 4 dígitos (`5610`) también devolvió 16 resultados.

Ejemplo (Nokia, recortado): `{"businessId":{"value":"0112038-9"},"names":[{"name":"Nokia Oyj"}],"mainBusinessLine":{"type":"70100","descriptions":[{"languageCode":"3","description":"Activities of head offices"}]},"website":{"url":"www.nokia.com"},"addresses":[{"type":1,"street":"Karakaari","postCode":"02610","buildingNumber":"7"}]}`

Sin teléfono ni email en lo probado; la web aparece solo si la empresa la registró.

### 2.3 Estonia

- Autocompletado: `GET https://ariregister.rik.ee/est/api/autocomplete?q=bolt` devuelve `status`, y por empresa `reg_code`, `name`, `status` (R = registrada), `legal_address`, `zip_code`, `legal_form`, `url` de la ficha.
- Volcado diario: `https://avaandmed.ariregister.rik.ee/sites/default/files/avaandmed/ettevotja_rekvisiidid__lihtandmed.csv.zip` (18,7 MB) y `...__yldandmed.json.zip` (datos generales), `...__kaardile_kantud_isikud.json.zip` (personas), `...__osanikud...` (socios), `...__kasusaajad...` (beneficiarios). También parquet.
- Estimación: el volcado es la forma realista de captar en Estonia (el autocompletado no filtra por actividad). Los campos web/teléfono/email están en `yldandmed` (sin comprobar, no abrí el zip).

### 2.4 Dinamarca

- Oficial: `http://distribution.virk.dk/cvr-permanent/virksomhed/_search` da 401 (hay que solicitar credenciales gratuitas a Erhvervsstyrelsen).
- `cvrapi.dk` (tercero): hoy `403 QUOTA_EXCEEDED` para mi IP. Su doc pide un User-Agent identificando la app con contacto; no lo usé con datos reales. Conclusión: conector solo si el cliente aporta su usuario del CVR.

### 2.5 Países Bajos

- KVK Open Dataset (CC BY 4.0): `GET https://opendata.kvk.nl/api/v1/hvds/basisbedrijfsgegevens/kvknummer/90000749`. Respondió 429 y 500 en mis pruebas; la doc oficial dice 1 petición por minuto y IP, y solo BV/NV, sin nombre ni dirección. Doc: `https://developers.kvk.nl/documentation/open-dataset-basis-bedrijfsgegevens-api`; OpenAPI en `/cms/api/uploads/api_opendata_basis.yml`.
- `api.kvk.nl/api/v2/zoeken?naam=` y su `/test`: 401 (clave de pago). Sin clave NL no sirve para captar. Alternativa: receta de navegador sobre `zoeken.kvk.nl` (sin comprobar).

### 2.6 Bélgica: KBO Public Search

- Ficha por GET: `https://kbopub.economie.fgov.be/kbopub/toonondernemingps.html?ondernemingsnummer=0403200393` devuelve HTML con: nombre, sede, teléfono/fax/email/web (si constan), forma jurídica, nº de establecimientos y lista de funciones. Probado con una gran entidad: teléfono, email y web «Geen gegevens opgenomen in KBO».
- La búsqueda por nombre (`zoeknaamfonetischform.html`) no devolvió resultados con mis parámetros: sin comprobar. Hay formularios por actividad (`zoekactiviteitform.html`), también sin resolver.
- Datos abiertos oficiales: CSV de «Open Data» (entidades activas, datos limitados) gratis con registro; el fichero completo exige contrato y cuesta 30.000 EUR al año para uso comercial. Fuente: `economie.fgov.be/.../public-data-available-reuse`.
- Veredicto: ficha por nº de empresa sí (parse HTML); captación masiva no sin volcado oficial.

### 2.7 Irlanda: CRO open data

- `GET https://opendata.cro.ie/api/3/action/datastore_search?resource_id=3fef41bc-b8f4-4b10-8434-ce51c29b1bba&q=bakery&limit=2` (CKAN datastore; 653 coincidencias; campo `rank`).
- Campos reales: `company_num, company_name, company_status, company_type, company_reg_date, company_address_1..4, eircode, nace_v2_code, last_accounts_date, comp_dissolved_date`.
- Filtro exacto: `filters={"company_status":"Normal"}` (sin comprobar el valor exacto del estado). `datastore_search_sql` existe (devuelve el error SQL si el campo no existe: columnas anteriores).
- Licencia CC BY 4.0 (declarada en el paquete). Sin web, teléfono ni administradores. `api.cro.ie` requiere clave (Cloudflare bloquea el GET anónimo).

Ejemplo (recortado): `{"company_num":71779,"company_name":"THE CENTRAL BAKERY LIMITED","company_status":"Dissolved","company_type":"Private","company_address_3":"CAHIR,TIPPERARY","eircode":null,"nace_v2_code":null}`.

### 2.8 Polonia

- KRS: `GET https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/0000019193?rejestr=P&format=json` (también `OdpisPelny`). Solo `GET` (un `HEAD` da 405). Estructura: `odpis.dane.dzial1.danePodmiotu` (nombre, NIP, REGON), `dzial1.siedzibaIAdres` (dirección, `adresStronyInternetowej`), `dzial2.reprezentacja.sklad[]` (administradores con `funkcjaWOrganie`), `dzial3.przedmiotDzialalnosci` (PKD, principal y secundarias).
- No hay búsqueda por nombre (`/Wyszukaj` da 404): hay que llegar con el nº KRS, que sale de la Lista blanca o de GUS.
- Lista blanca de IVA: `GET https://wl-api.mf.gov.pl/api/search/nip/5260250274?date=2026-11-22` (probado) devuelve nombre, estado de IVA, REGON, KRS, dirección y cuentas bancarias; también `/api/search/nips/{n1,n2}` (hasta 30). `/krs/` falló en mi prueba (formato de respuesta distinto).
- CEIDG v3 (autónomos): 401, necesita token gratuito; REGON/BIR1: necesita clave.

Ejemplo KRS recortado (empresa pública, sin personas): `{"nazwa":"POLSKIE KOLEJE PAŃSTWOWE SPÓŁKA AKCYJNA","identyfikatory":{"nip":"5250000251","regon":"00012680100000"},"siedziba":{"miejscowosc":"WARSZAWA"},"adres":{"ulica":"ALEJE JEROZOLIMSKIE","nrDomu":"142A","kodPocztowy":"02-305"},"adresStronyInternetowej":"WWW.PKP.PL"}`.

### 2.9 Brasil

- `GET https://brasilapi.com.br/api/cnpj/v1/00000000000191` (14 dígitos, solo números; un CNPJ inválido da `400 BadRequestError`). Campos: `razao_social, nome_fantasia, cnae_fiscal, cnae_fiscal_descricao, cnaes_secundarios, logradouro, numero, bairro, municipio, uf, cep, ddd_telefone_1, ddd_telefone_2, email, capital_social, porte, situacao_cadastral, descricao_situacao_cadastral, data_inicio_atividade, qsa[]`. `email` venía `null` en la prueba; los teléfonos vienen con DDD pegado al número.
- Alternativas con el mismo esquema: `https://minhareceita.org/{cnpj}`. Otras con teléfono y email: `https://api.opencnpj.org/{cnpj}` (campos `telefones[]`, `email`) y `https://receitaws.com.br/v1/cnpj/{cnpj}` (`telefone`, `email`; 3 consultas por minuto, cabecera `x-ratelimit-limit: 3`). `https://publica.cnpj.ws/cnpj/{cnpj}` también limita a 3 por minuto (`x-ratelimit-remaining`).
- El sistema funciona **por CNPJ**, no por actividad: no hay búsqueda abierta por CNAE y ciudad. Para captar en bloque hace falta el volcado mensual de la Receita (dados abertos do CNPJ); `dadosabertos.rfb.gov.br` dio timeout y la ruta nueva es `arquivos.receitafederal.gov.br` (Nextcloud); no la pude bajar ni medir.
- Conector realista: enriquecer un CNPJ que ya tienes (de Google Maps, Instagram o la web del negocio) con los datos de BrasilAPI.

### 2.10 Perú: SUNAT

- Padrón reducido RUC: `https://www.sunat.gob.pe/descargaPRR/padron_reducido_ruc.zip` (395 MB, `Last-Modified` 21/11/2026) y de locales anexos `padron_reducido_Local_Anexo.zip`. Página de explicación: `.../mrc137_padron_reducido.html` (codificada en windows-1252).
- Solo probé cabeceras y el arranque (descarté los bytes). Layout de columnas sin comprobar. No hay consulta por RUC en JSON sin clave ni captcha.

### 2.11 Argentina

- Catálogo CKAN del Ministerio de Justicia: `GET https://datos.jus.gob.ar/api/3/action/package_search?q=sociedades&rows=3`. El dataset «Registro Nacional de Sociedades» (CC BY 4.0, actualizado 2026-11-20) tiene una muestra CSV y zips por año.
- Columnas de la muestra: `cuit, razon_social, fecha_hora_contrato_social, tipo_societario, dom_fiscal_provincia, dom_fiscal_localidad, dom_fiscal_calle, dom_fiscal_numero, dom_fiscal_cp, dom_legal_*, actividad_codigo, actividad_descripcion, actividad_orden`.
- El de IGJ (`datos.jus.gob.ar/dataset/da045e06-35cb-4bdd-9b5e-ddee6712c86c`) añade domicilios, autoridades y balances (con muestras `igj-*-muestreo.csv`).
- Sin web, teléfono ni email. La consulta por CUIT de AFIP/ARCA pide certificado (ruta antigua 404).

### 2.12 Chile

- `datos.gob.cl` CKAN: `GET https://datos.gob.cl/api/3/action/package_search?q=Registro%20de%20Empresas%20y%20Sociedades&rows=1` encuentra «Registro de Empresas y Sociedades» (Subsecretaría de Economía, CC BY) con CSV de constituciones anuales (`<año>-sociedades-por-fecha-rut-constitucion.csv`). Sirve para detectar empresas **nuevas** del año; no da teléfono ni web.
- Las páginas del SII que probé devolvieron 404. Para consulta de RUT hay que usar navegador (con captcha): descartar.

### 2.13 Portugal

- Publicaciones del Registo Comercial: `https://publicacoes.mj.pt/pesquisa.aspx` carga (200) pero la búsqueda va por formulario ASP.NET con estado: receta de navegador, sin conector.
- Dataset abierto «Atos do registo comercial» (DGPJ, cc-by) localizado con `GET https://dados.gov.pt/api/1/datasets/?q=registo%20comercial&page_size=5`; su contenido (qué campos) sin comprobar.
- `nif.pt/?json=1&q=<nif>` responde «Key necessary». Racius: web con ficha por empresa, sin API pública.
- Veredicto: sin API sin clave; PT se cubre bien con el Impressum y con VIES (ya visto).

### 2.14 Italia

- Registro Imprese/Infocamere: portal 200, pero visure con cuenta y pago.
- ANAC (`dati.anticorruzione.it/opendata/...`): el WAF respondió «Request Rejected» a mi cliente. No se insiste ni se disfraza el cliente; estado `bloqueada`.
- dati.gov.it: `GET https://www.dati.gov.it/opendata/api/3/action/package_search?q=registro%20imprese&rows=4` devuelve datasets sectoriales (p. ej. «Numero imprese per comune», CC0; «Registro delle imprese autorizzate a svolgere l'attività funebre»). Útil por sectores, no como registro general.
- IndicePA (administraciones): 20 datasets, CC BY 4.0.
- Veredicto: para IT, Impressum (que exige REA, P.IVA y capital en la web) + VIES son el camino sin pagar.

### 2.15 Alemania

- Handelsregister.de: portal JSF de sesión (`jsessionid`), con restricciones fuertes de uso: no conector.
- OffeneRegister.de: ofrece `https://daten.offeneregister.de/de_companies_ocdata.jsonl.bz2` y `https://daten.offeneregister.de/openregister.db.gz` y una API Datasette (`https://db.offeneregister.de/openregister/company.json?_search=siemens`) que hoy dio **502**. Datos hasta ~2019 (según su propia web), no frescos.
- GLEIF (ya visto) cubre las grandes: `filter[entity.legalAddress.country]=DE&filter[entity.legalName]=siemens` dio 125 coincidencias.
- OpenCorporates: 401 sin token.
- Veredicto: **Impressum primero**; OffeneRegister solo como semilla offline.

### 2.16 Estados Unidos (Socrata)

Patrón común, sin clave (con un token gratis sube el límite): `GET https://<host>/resource/<id>.json?$limit=…&$q=<texto>&$where=<SoQL>`. Para codificar bien usa `curl -G --data-urlencode`.
- NY (Active Corporations, `data.ny.gov/resource/n9v6-gdp6.json?$limit=1&$q=bakery`): `dos_id, current_entity_name, initial_dos_filing_date, county, entity_type, dos_process_name, dos_process_address_1…`. Dirección de proceso (agente), no la del local.
- CO (`data.colorado.gov/resource/4ykn-tg5h.json`): `entityname, principaladdress1, principalcity, principalzipcode, entitystatus, entitytype, agent*`; el nombre trae el aviso de «Dissolved» dentro del texto.
- OR (`data.oregon.gov/resource/tckn-sxa6.json`): `business_name, entity_type, registry_date, associated_name_type, address, city, zip`; una fila por rol asociado (agente, lugar principal, etc.).
- CT (`data.ct.gov/resource/n7gp-d28j.json`): muy pobre, sin dirección útil.
- Sin web ni teléfono. Para fusionar con Google Maps hay que casar por nombre y ciudad.
- Estados con portal propio con captcha o Cloudflare (Florida) no entran.

## 3. Recomendación

**Entran como conector Python (stdlib, sin clave), en este orden de implementación:**
1. `registro_no.py` (Noruega, Brønnøysund): CNAE+municipio, con web/teléfono/email. El mejor retorno.
2. `registro_fi.py` (PRH/YTJ v3): búsqueda por TOL+municipio y web.
3. `cnpj_br.py` (BrasilAPI con espejo en minhareceita y OpenCNPJ): enriquecimiento por CNPJ; reintentos y pausa de 20 s para ReceitaWS (3/min).
4. `krs_pl.py` + `whitelist_pl.py`: por NIP (lista blanca) y luego KRS para representantes y web.
5. `cro_ie.py` (CKAN datastore): empresas nuevas y activas con Eircode y NACE.
6. `socrata_us.py` genérico (NY, CO, OR) con hosts y ids como configuración.
7. `ckan_datos_abiertos.py` genérico: IGJ Argentina, datos.gob.cl, dados.gov.pt, dati.gov.it, CRO. Un solo conector que lee `package_search` + `datastore_search` si existe.
8. `impressum.py`: extractor de legales por país (sección 4); es el que cubre DE/AT/CH/FR/IT/PT.
9. `ee_volcado.py`: descarga y filtra el zip `lihtandmed` (opcional, con aviso de peso: 18 MB).

**Receta con navegador (documentada, no automatizada):** KBO búsqueda por actividad (BE), Publicações MJ (PT), Handelsregister.de (DE, solo consulta manual puntual), zoeken.kvk.nl (NL), SII (CL), ANAC (IT, descarga manual), Racius (PT), Sunbiz (US-FL).

**Con clave opcional (extra, off por defecto):** CVR Dinamarca, KVK API (NL), CEIDG token (PL), cbeapi.be, NIF.pt, OpenCorporates, CRO API, AFIP.

**Se descartan:** Handelsregister.de como fuente masiva (términos), OffeneRegister en vivo (502) como conector de producción, KVK Open Dataset (no da nombre ni dirección y limita a 1/min), SUNAT 395 MB como conector por defecto (sí como descarga opcional), ANAC mientras el WAF rechace clientes automatizados, Estonia por autocompletado (no filtra).

## 4. El truco Impressum / mentions légales / aviso legal

**Qué es:** la web de casi todo negocio con actividad económica lleva por ley una página con sus datos legales. Es información que el propio negocio publica: se puede leer con un GET normal. Tú sacas razón social, forma jurídica, registro, representante, IVA y contacto sin tocar ningún registro de pago.

**Obligación por país (lo confirmado hoy y lo que no):**
- DE: § 5 DDG (antes TMG). Confirmado en las guías de las IHK: nombre y forma jurídica, dirección, contacto electrónico rápido, **registro y número** (HRA/HRB/GnR/VR), **representante autorizado** (no obligatoriamente «Geschäftsführer»; depende de la forma: Vorstand, Inhaber en e.K.), capital si lo cita, USt-IdNr., autoridad de control cuando aplica. Austria (ECG/UGB) y Suiza (UWG) son parecidos: sin comprobar con fuente hoy.
- FR: mentions légales de la LCEN, hoy bajo la reforma SREN de 2024: nombre/denominación, sede, director de la publicación, datos del alojador, y para profesionales el RCS y el IVA intracomunitario. Las fuentes hoy discrepan sobre el artículo exacto (art. 6 III LCEN frente a art. 1-1 tras SREN): el conector no depende del artículo, solo del texto.
- IT: d.lgs. 70/2003 art. 7; en las páginas reales aparecen P.IVA, REA, capital social y PEC. Sin comprobar la fuente legal hoy.
- PT: DL 7/2004 art. 10 (identificación del prestador: NIPC, conservatória, capital). Sin comprobar la fuente legal hoy.
- ES: aviso legal (LSSI art. 10): razón social, NIF, domicilio, datos de inscripción registral. No se probó aquí (ya cubierto en otras fichas).

**Qué garantiza cada país (para el extractor):**

| País | Razón social y forma | Registro | Representante | IVA/NIF | Capital |
|---|---|---|---|---|---|
| DE | Siempre | Juzgado + HRA/HRB (si inscrita) | Sí (nombre y cargo) | USt-IdNr. si tiene | A veces |
| FR | Siempre | RCS ciudad + SIREN | Director de la publicación (≠ gerente) | FR + 11 | A menudo |
| IT | Siempre | REA + provincia | Casi nunca | P.IVA (11 dígitos) | Sí (spa, srl) |
| PT | Siempre | Conservatória + NIPC | A veces | NIPC (9 dígitos) | A menudo |

**Regex (re de la stdlib), validadas hoy sobre texto real o sintético (marcado):**

```python
import re
RX = {
 # DE: probada en Impressum real (Siemens AG): -> ('Berlin-Charlottenburg', 'HRB 12300 M')
 "de_registro": r'(?:Registergericht|Amtsgericht)\s*:?\s*([A-ZÄÖÜ][\wäöüß\-]+(?:[ \-][A-ZÄÖÜ][\wäöüß\-]+)?)\W{0,5}(?:Handelsregister\w*\s*:?\s*)?(HR[AB]\s?\d{1,7}(?:\s?[A-Z])?)',
 "de_vat": r'\bDE\s?\d{9}\b',            # probada: DE129274202
 "de_admin": r'(?:Geschäftsführer(?:in)?|Vorstand|Inhaber(?:in)?|Vertretungsberechtigt\w*)\s*:?\s*((?:[A-ZÄÖÜ][\wäöüß.\-]+\s){1,4}[A-ZÄÖÜ][\wäöüß\-]+)',
 "de_razon": r'((?:[A-ZÄÖÜ][\w&.\-]*\s){1,5}(?:GmbH\s?&\s?Co\.\s?KG|GmbH|UG\s\(haftungsbeschränkt\)|AG|SE|KG|OHG|e\.\s?K\.))',
 # FR: probada en texto real (Decathlon): -> ('Lille Métropole', '500 569 405')
 "fr_rcs": r'(?:RCS|Registre du Commerce et des Sociétés)\s+(?:de\s+)?([A-ZÉ][\wéèô\- ]{2,25}?)\s*(?:sous le (?:numéro|n°)|n°|:)?\s*((?:\d{3}\s?){3}|[AB]\s?\d{3}\s?\d{3}\s?\d{3})',
 "fr_rcs_inverso": r'(\d{3}\s?\d{3}\s?\d{3})\s*R\.?C\.?S\.?\s+([A-ZÉ][\wé\-]+)',   # sintética: '552 120 222 RCS Paris'
 "fr_capital": r'capital\s+(?:social\s+)?(?:variable\s+)?de\s+([\d\s.,]+)\s?(?:€|euros|EUR)',  # sintética
 "fr_dir": r'(?:Directeur|Directrice|Responsable)\s+de\s+la\s+publication\s*:?\s*((?:M\.|Mme|Madame|Monsieur)?\s*[A-ZÉ][\wéèï\-]+(?:\s[A-ZÉ][\wéèï\-]+){1,3})',
 "fr_vat": r'\bFR\s?\d{2}\s?\d{9}\b',     # probada: FR11500569405
 # IT y PT: validadas solo con texto sintético (no se lograron páginas italianas/portuguesas reales hoy)
 "it_piva": r'(?:P\.?\s?IVA|Partita\s+IVA|VAT)\s*(?:n\.?|:)?\s*(?:IT)?\s*(\d{11})',
 "it_rea": r'\bREA\s*(?:n\.?|:)?\s*([A-Z]{2})\s*[-–]?\s*(\d{4,8})',
 "it_capitale": r'[Cc]apitale\s+[Ss]ociale\s*(?:€|Euro|i\.v\.)?\s*:?\s*(?:€|Euro)?\s*([\d.]+(?:,\d{2})?)',
 "it_pec": r'[\w.\-]+@(?:pec|legalmail|postecert)\.[\w.\-]+',
 "pt_nipc": r'(?:NIPC|NIF|Pessoa Coletiva|contribuinte)\s*(?:n\.?º?)?\s*:?\s*(\d{9})',
 "pt_conserv": r'Conservat[oó]ria\s+do\s+Registo\s+Comercial\s+de\s+([A-ZÁ-Ú][\wá-ú]+(?:\s[A-ZÁ-Ú][\wá-ú]+)?)',
 "pt_capital": r'[Cc]apital\s+[Ss]ocial\s*(?:de)?\s*:?\s*(?:€|EUR)?\s*([\d.\s]+(?:,\d{2})?)\s*(?:€|euros|EUR)',
}
```

**Resultado de la prueba real (4 DE, 3 FR, 2 IT, 2 PT):** de 11 páginas intentadas solo respondieron con texto útil 4 (Siemens, Otto, dm vacía por JavaScript, Decathlon, Eataly sin datos en la parte estática); 5 dieron 403 o 404 (Zalando, Leboncoin, Fnac, IKEA IT, Worten, Continente). Las dos italianas y las dos portuguesas no dieron un solo campo real. Moral: la regex funciona donde hay texto; **el cuello de botella es que muchas webs grandes bloquean al cliente o pintan el Impressum con JavaScript**, y ahí entra la búsqueda web o el navegador.

**Cómo localizar la página legal:** buscar en el HTML de la home los enlaces con `href` o texto que contengan: `impressum`, `mentions-legales`, `mentions légales`, `aviso-legal`, `note-legali`, `informazioni-legali`, `informacao-legal`, `legal-notice`, `datenschutz` (solo como pista), y probar rutas típicas (`/impressum`, `/mentions-legales`, `/aviso-legal`, `/note-legali`, `/informacao-legal`). Una sola petición a la home y una a la página legal por dominio.

**Trampas de las regex:**
- `de_registro` se come la letra del municipio siguiente: «HRB 12300 M(ünchen)». Hay sufijos legítimos de una letra (p. ej. «HRB 1234 B»). Post-filtrar: aceptar la letra solo si va pegada al número o seguida de coma/punto/fin.
- `de_admin` sin tope arrastra «Amtsgericht Köln» hasta el siguiente campo. Cortar el grupo en la primera palabra de una lista (`Amtsgericht|Registergericht|Handelsregister|USt|Telefon|E-Mail|Sitz|Registernummer`).
- `fr_dir` capturó «Contact» como apellido. Cortar al llegar a mayúscula+minúscula conocida de la lista (`Contact|Hébergeur|Tél|Email|Adresse`).
- Las páginas sin espacios o con espacios finos y no separables (` `, ` `) rompen `\s`: normalizar con `unicodedata` antes.
- El Impressum puede describir a la plataforma (por ejemplo «betrieben von la Siemens AG») y no al negocio: confirmar con el dominio.

## 5. Contrato de conector para cazaleads (Python estándar)

Cada conector expone lo mismo, para poder fusionar sin pensar:

```python
# conectores/registro_no.py
def buscar(*, actividad=None, ubicacion=None, nombre=None, limite=50, pausa=1.0) -> list[dict]:
    """Devuelve dicts con: razon_social, id_registro, pais, actividad_codigo, actividad_texto,
    direccion, cp, ciudad, web, telefono, email, estado, fuente, url_fuente, fecha_consulta."""
def ficha(identificador: str) -> dict | None:
    """Ficha por NIF/CNPJ/CVR/orgnr; None si no existe."""
LIMITES = {"peticiones_por_minuto": 60, "necesita_clave": False, "licencia": "NLOD 2.0"}
```

Reglas comunes (se han probado hoy y sirven de checklist de código):
1. `urllib.request` con `User-Agent: cazaleads/<versión>` y timeout de 20-25 s. Nunca disfrazarse de navegador.
2. Pausa mínima de 1 s entre llamadas; 20 s si el límite es 3 por minuto (ReceitaWS, CNPJ.ws); 60 s para KVK Open Dataset.
3. Leer `x-ratelimit-remaining`, `retry-after` y el estado 429; reintento con espera, máximo 3.
4. Guardar `fuente`, `url_fuente` y `fecha_consulta` en cada registro (licencia y atribución: NLOD, CC BY).
5. No guardar personas físicas (administradores, socios) salvo cargo; si el cliente los pide, marcar el campo como dato personal y no pasarlo a la fusión por defecto.
6. Un `conectores/README` por fuente con la consulta exacta que funcionó (las de arriba) para que cualquiera la repita.

## 6. Trampas generales

- **Códigos de actividad distintos.** NO: NACE con punto (`56.110`); FI: TOL de 5 dígitos; BR: CNAE de 7 dígitos con máscara; PL: PKD. Hay que mapear a una tabla propia (cliente → CNAE de ES → código local) antes de buscar.
- **Fecha en el parámetro.** La lista blanca polaca exige `?date=AAAA-MM-DD` y falla con fechas futuras.
- **Datos personales.** Noruega (`/roller`), Polonia (KRS, representantes), Brasil (QSA con CPF enmascarado) y Bélgica (cargos con nombres) devuelven personas. El KVK prohíbe expresamente enriquecer para identificarlas. Anonimizar en la ficha y en logs.
- **«Probado» no es «estable».** Hoy fallaron: OffeneRegister (502), `dadosabertos.rfb.gov.br` (timeout), `cvrapi.dk` (cuota), KVK open (429/500), ANAC (WAF). Todo conector necesita estado «fuente caída» con mensaje claro, no excepción.
- **Cloudflare.** `api.cro.ie`, Sunbiz y `cvrapi.dk` se comportan distinto según la IP. No se insiste.
- **Descargas grandes.** SUNAT 395 MB, Estonia 18 MB, Brasil decenas de GB: pedir confirmación antes de bajar, y guardar fuera del repo.
- **Licencias.** CC BY 4.0 y NLOD exigen atribución; KBO completo cuesta 30.000 EUR para uso comercial; Handelsregister.de prohíbe la reutilización.
- **Cobertura frente a nombre.** Polonia KRS no busca por nombre; Brasil no busca por actividad; NL abierta no da nombre. Eso cambia qué hace cada conector (descubrir, enriquecer o validar).

## 7. Qué queda sin comprobar

Contenido real de los zips de Estonia, SUNAT y Receita; formato de «Atos do registo comercial» (PT); búsqueda por nombre y actividad en KBO por GET; límites reales de BrasilAPI; Austria y Suiza; Países Nórdicos más allá de NO/FI; Impressum en IT/PT con páginas reales; condiciones de uso exactas de KBO Public Search y de CEIDG.
