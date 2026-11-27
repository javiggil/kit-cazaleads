---
titulo: Fuentes de registros de empresas y datos abiertos (España y fuera)
fecha: 2026-11-22
---

# Registros de empresas y datos abiertos: ficha para cazaleads

Pruebas hechas el 2026-11-22 con `curl` (GET, pocas, con pausa, User-Agent `cazaleads-research/0.1`). Todo lo que pone «probado» se ha visto responder hoy; lo que no, pone «sin comprobar». Los ejemplos de respuesta van recortados y sin datos personales (nombres de personas físicas y emails sustituidos por `[...]`).

Estados: `funciona-sin-clave` · `necesita-navegador` · `necesita-clave` · `bloqueada` · `sin-comprobar`.

## 1. Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba | Condiciones de uso |
|---|---|---|---|---|---|
| BORME, API datos abiertos del BOE | ES | Sociedades constituidas y todos los actos mercantiles por provincia y día: razón social, objeto, domicilio, capital, administradores | Gratis | funciona-sin-clave | Condiciones de reutilización del BOE (cita de fuente, sin desnaturalizar); contiene nombres de personas físicas (RGPD) |
| BORME, XML/HTML por provincia | ES | Texto completo de cada provincia y día | Gratis | funciona-sin-clave | Igual |
| BDNS / infosubvenciones (API REST) | ES | Convocatorias y concesiones con NIF y nombre del beneficiario, importe, organismo | Gratis | funciona-sin-clave | Aviso legal propio de la BDNS, reutilización con restricciones; datos dinámicos |
| Plataforma de Contratación del Sector Público (PLACSP) | ES | Licitaciones y adjudicatarios (NIF, importe, CPV, órgano) en feeds Atom y zips mensuales | Gratis | sin-comprobar a fondo (ver detalle: TLS y tamaño) | Datos abiertos de Hacienda; reutilización con atribución |
| Censo de locales de Madrid (datos.madrid.es) | ES | Local, rótulo, calle, CP, horario, abierto/cerrado, coordenadas | Gratis | funciona-sin-clave | CC BY 4.0 |
| Censo comercial de Barcelona (Open Data BCN) | ES | Actividad, nombre del local, dirección, barrio, coordenadas | Gratis | funciona-sin-clave | CC BY 4.0 |
| Valencia (opendata.vlci.valencia.es, CKAN) | ES | 267 datasets con la búsqueda «licencias»; no se localizó el censo de locales | Gratis | funciona-sin-clave (catálogo); dataset concreto sin comprobar | CC BY 4.0 en lo visto |
| Málaga (datosabiertos.malaga.eu, CKAN) | ES | 1.383 datasets, sobre todo cartografía; sin censo de actividades localizado | Gratis | funciona-sin-clave (catálogo) | Sin comprobar por dataset |
| Sevilla, Bilbao | ES | Portal propio; sin API CKAN localizada | Gratis | sin-comprobar (rutas probadas daban 404 o HTML) | Sin comprobar |
| datos.gob.es (API apidata) | ES | Catálogo federado de datasets abiertos del país | Gratis | funciona-sin-clave | Cada dataset trae su licencia |
| REGCESS (centros sanitarios) | ES | Centros, servicios y establecimientos sanitarios | Gratis | necesita-navegador (portal responde 200, buscador por formulario; sin probar consulta) | Sin comprobar |
| REPS Colombia (centros sanitarios, Socrata) | CO | Prestadores de salud con dirección, teléfono y email | Gratis | funciona-sin-clave | CC BY-SA 4.0 |
| Empresite (elEconomista) | ES | Directorio por actividad y provincia, con ficha, web, teléfono, email | Gratis la ficha básica | necesita-navegador (captcha tras 2 peticiones) | Términos del sitio; scraping con captcha: descartar como conector |
| Infocif | ES | Directorio y ficha mercantil | Mixto | bloqueada/sin-comprobar (infocif.es mostró «domain for sale» desde esta IP) | Sin comprobar |
| Librebor | ES | Mercantil abierto sobre BORME | Gratis | necesita-navegador (Cloudflare «Just a moment», 403) | Sin comprobar |
| eInforma, Axesor, Iberinform | ES | Informes mercantiles | De pago (ficha gratuita limitada) | sin-comprobar (home 200, sin consulta hecha) | Comerciales, scraping no recomendado |
| Kit Digital (acelerapyme.gob.es) | ES | Buscador de agentes digitalizadores y bases | Gratis | necesita-navegador (sin API/CSV localizado) | Sin comprobar |
| Cámaras de comercio España, colegios profesionales, IFEMA/Fira, registros de turismo, docentes, instaladores, administradores de fincas | ES | Buscadores públicos y catálogos de expositores | Gratis | sin-comprobar uno a uno (IFEMA: página de catálogo existe, no explorada) | Cada web tiene la suya |
| Companies House | UK | Empresas, administradores, búsqueda avanzada por fecha de constitución y SIC | Gratis con clave | necesita-clave (401 «Empty Authorization header») | Open Government Licence |
| recherche-entreprises.api.gouv.fr (SIRENE) | FR | Empresas y establecimientos: SIREN/SIRET, NAF, dirección, tamaño, directivos | Gratis | funciona-sin-clave | Licence Ouverte (Etalab) |
| OpenCorporates | Global | Agregador de registros | Clave de pago/solicitud | necesita-clave (401 «Invalid Api Token») | ODbL con share-alike; uso comercial con plan |
| VIES (validación IVA UE) | UE | Valida un NIF-IVA; para ES no devuelve nombre ni dirección | Gratis | funciona-sin-clave | Uso de consulta, no listado |
| GLEIF (LEI) | Global | Entidades con LEI: nombre, dirección, forma jurídica | Gratis | funciona-sin-clave | CC0 |
| SEC EDGAR | US | Cotizadas y filings | Gratis | funciona-sin-clave en `data.sec.gov` y `company_tickers.json`; la búsqueda full-text devolvió 403 con User-Agent genérico | Dominio público; exige User-Agent con contacto, máx. 10 req/s |
| DENUE (INEGI) | MX | Más de 5 M de establecimientos con teléfono, email y web cuando constan | Gratis con token | necesita-clave (el endpoint requiere token por correo; sin probar con token) | Términos de libre uso de INEGI |
| Registro Nacional de Sociedades (datos.jus.gob.ar) | AR | Sociedades, un zip por año/semestre | Gratis | funciona-sin-clave (catálogo; zips sin descargar) | CC BY 4.0 |
| Registro de Empresas y Sociedades (datos.gob.cl) | CL | Constituciones por año con RUT, fecha | Gratis | funciona-sin-clave (catálogo; CSV sin descargar) | CC BY |
| Cámaras de Comercio de Colombia en datos.gov.co | CO | Matriculados por cámara (razón social, NIT, CIIU, dirección, email) | Gratis | funciona-sin-clave | Licencia del dataset (ver detalle) |

## 2. Detalle por fuente

### 2.1 BORME (datos abiertos del BOE)

Qué es la mejor fuente de «empresa recién creada» en España: cada día el BORME publica constituciones, cambios de domicilio, nombramientos, ceses, ampliaciones de capital y disoluciones, una sección por provincia.

Dos pasos.

**Paso 1, sumario del día** (obligatorio mandar `Accept: application/json`; sin él devuelve un error 400 en XML):

```
curl -s -H "Accept: application/json" "https://boe.es/datosabiertos/api/borme/sumario/20261120"
```

Formato: `AAAAMMDD`. Respuesta recortada:

```json
{"status":{"code":"200","text":"ok"},
 "data":{"sumario":{"metadatos":{"publicacion":"BORME","fecha_publicacion":"20261120"},
  "diario":[{"numero":"223","seccion":[
    {"codigo":"A","nombre":"SECCIÓN PRIMERA. Empresarios. Actos inscritos","item":[
      {"identificador":"BORME-A-2026-223-03","titulo":"ALICANTE/ALACANT",
       "url_pdf":{"texto":"https://www.boe.es/borme/dias/2026/11/20/pdfs/BORME-A-2026-223-03.pdf"},
       "url_html":"https://www.boe.es/diario_borme/txt.php?id=BORME-A-2026-223-03",
       "url_xml":"https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-223-03"}, ...]},
    {"codigo":"B", ...},{"codigo":"C", ...}]}]}}}
```

La sección A trae 31 items (uno por provincia) ese día; B y C vienen como objeto único, no lista (cuidado al iterar).

**Paso 2, texto de una provincia** (el `url_xml` del item; no necesita cabecera):

```
curl -s "https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-223-28"
```

Respuesta recortada (Madrid, 247 KB ese día, 127 menciones de «Constitución»):

```xml
<documento fecha_actualizacion="20261120T071844Z"><metadatos><identificador>BORME-A-2026-223-28</identificador><titulo>MADRID</titulo>...
<texto>
 <p class="articulo">524607 - EJEMPLO PROPERTY SL.</p>
 <p class="parrafo">Constitución. Comienzo de operaciones: 22.10.26. Objeto social: compra, venta y arrendamiento de toda clase de bienes inmuebles. Domicilio: C/ [calle] 36 3 (MADRID). Capital: 3.000,00 Euros. Declaración de unipersonalidad. Socio único: [...]. Nombramientos. Adm. Unico: [...]. Datos registrales. S 8 , H M 902013, I/A 1 (13.11.26).</p>
```

Cómo extraer «sociedades constituidas por provincia y fecha»:

1. Para cada día laborable del rango (sábado y domingo devuelven 404; probado con domingo 20261122), pedir el sumario.
2. Quedarse con el item cuyo `titulo` es la provincia.
3. Descargar su XML y partir por `<p class="articulo">`: número de anuncio, guion, razón social. El siguiente `<p class="parrafo">` trae los actos.
4. Filtrar los párrafos que empiezan por `Constitución.`; campos por regex: `Comienzo de operaciones:`, `Objeto social:`, `Domicilio:`, `Capital:`, `Datos registrales.`.

Limitaciones: no hay teléfono, email ni web; el CNAE no viene, solo texto libre de objeto social. Hay «fe de erratas» mezcladas. Los administradores son personas físicas con nombre: para cazaleads conviene guardar solo la sociedad, objeto y domicilio, y tratar el administrador como dato B2B de contacto con base de interés legítimo, sin enriquecer con datos privados.

Límites: no documentados; basta con una pausa de 1 s. Licencia: condiciones de reutilización del BOE (`https://www.boe.es/informacion/aviso_legal/index.php`), que obligan a citar la fuente y no alterar el sentido de la información.

Estado: funciona-sin-clave. **Va como conector en código.**

### 2.2 BDNS (infosubvenciones, beneficiarios de subvenciones)

Dos endpoints probados, JSON sin clave, parámetros en la query (`vpd=GE` es el ámbito general; fechas `dd/mm/aaaa`).

Concesiones (beneficiario con NIF e importe):

```
https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?page=0&pageSize=500&vpd=GE&fechaDesde=19/11/2026
```

`pageSize=500` devolvió 500 filas de 1.458. Respuesta recortada:

```json
{"content":[{"id":159918914,"codConcesion":"SB159918914","fechaConcesion":"2026-11-20",
 "beneficiario":"P4317300D AJUNTAMENT DE [...]","instrumento":"SUBVENCIÓN y ENTREGA DINERARIA SIN CONTRAPRESTACIÓN",
 "importe":80000,"numeroConvocatoria":"942219","convocatoria":"Subvención excluida de concurrencia ...",
 "nivel1":"AUTONOMICA","nivel2":"CATALUÑA","nivel3":"INSTITUT CATALÀ DE LES EMPRESES CULTURALS (ICEC)"}],
 "totalElements":..., "totalPages":..., "advertencia":"La reutilización de los datos ... está sujeta a una serie de restricciones ..."}
```

Convocatorias (qué subvenciones hay abiertas, útil para ofrecer «te la gestiono»):

```
.../api/convocatorias/busqueda?page=0&pageSize=2&vpd=GE&fechaDesde=01/11/2026
.../api/convocatorias?numConv=943839      (detalle)
```

El detalle trae `tiposBeneficiarios` (pyme, persona física...), `sectores` (CNAE), `regiones`, `fechaInicioSolicitud`, `fechaFinSolicitud`, `presupuestoTotal`. 4.498 convocatorias recibidas desde el 1 nov.

Uso en cazaleads: beneficiario que ya recibió ayuda = negocio con dinero y proyecto reciente; el nombre con NIF se cruza con otras fuentes. Muchos beneficiarios son personas físicas (autónomos): tratarlos con cuidado.

Trampa: la respuesta lleva la advertencia de que la reutilización está sujeta a restricciones legales y de que el dato cambia. Leer el aviso legal antes de redistribuir. No se localizó el swagger (`/v3/api-docs` no devolvió JSON).

Estado: funciona-sin-clave. **Conector en código** (solo lectura, uso interno de prospección).

### 2.3 PLACSP (adjudicatarios) y contratación pública

Los feeds viven ahora en `contrataciondelsectorpublico.gob.es` (la antigua `contrataciondelestado.es` falla con curl: «self signed certificate in certificate chain»; no se desactivó la verificación TLS). La página de Hacienda con los enlaces (`https://www.hacienda.gob.es/es-ES/GobiernoAbierto/Datos%20Abiertos/Paginas/LicitacionesContratante.aspx`) lista:

```
https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom
https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3_202611.zip   (uno por mes)
```

Estado: **sin-comprobar el contenido**. La conexión con curl a ese dominio falló y WebFetch rechazó el feed por superar 10 MB. Lo único comprobado es la existencia de los enlaces en la página oficial. Antes de convertirlo en conector hay que descargar un zip mensual y ver los campos reales (adjudicatario, NIF, importe, CPV).

Recomendación: conector futuro basado en zips mensuales, filtrando por CPV y adjudicatarios pyme. Hasta probarlo, no entra.

### 2.4 Censo de locales de Madrid

Portal CKAN (2.9.11). API:

```
https://datos.madrid.es/api/3/action/package_search?q=censo+locales&rows=3
https://datos.madrid.es/api/3/action/package_show?id=200085-0-censo-locales
```

Dataset `200085-0-censo-locales`: «Censo de locales, sus actividades y terrazas de hostelería y restauración», licencia `cc-by`, se regenera a diario (los ficheros llevan fecha `20261121`). Recursos CSV, JSON y XML por fichero (locales, actividades, terrazas, licencias); PDF con la estructura. Ejemplo CSV (separador `;`, BOM al inicio):

```
"id_local";...;"desc_barrio_local";...;"desc_situacion_local";...;"desc_vial_edificio";...;"rotulo";"cod_postal";"hora_apertura1";...;"fx_carga"
10000003;1;"CENTRO";104;"JUSTICIA";...;"Abierto";...;"VITACA";28004;"";"";"";"";"20/11/2026"
```

Campos útiles: `rotulo` (nombre comercial), `desc_situacion_local` (Abierto/Cerrado), dirección por vial y número, `cod_postal`, horarios, coordenadas UTM. No hay teléfono ni email: es la fuente para la visita en la puerta y para saber que el local existe y está abierto. Otros datasets de Madrid vistos: licencias urbanísticas (`640505-0-licencias-urbanisticas-otorgadas`), viviendas de uso turístico con licencia (`300694-0-viviendas-turisticas-geoportal`), epígrafes IAE.

Estado: funciona-sin-clave. **Conector en código** (descarga CSV, filtra por CP y epígrafe).

### 2.5 Censo comercial de Barcelona

CKAN en `https://opendata-ajuntament.barcelona.cat/data/api/3/action/`.

```
package_search?q=censo+locales&rows=2
package_show?id=cens-locals-planta-baixa-act-economica          (CC-BY-4.0)
datastore_search?resource_id=38babeec-5c47-43d3-84e7-b13a4b89004f&limit=1&q=Restaurants
```

La búsqueda `q=Restaurants` devolvió 7.735 filas. Campos: `Nom_Principal_Activitat` (Actiu), `Nom_Sector_Activitat`, `Nom_Grup_Activitat`, `Nom_Activitat`, `Nom_Local`, `Direccio_Unica`, `Nom_Via`, `Nom_Barri`, `Nom_Districte`, `Latitud`, `Longitud`, `Referencia_Cadastral`, `Data_Revisio`. Los CSV son por año (último fichero visto `2024_CensComercial_BCN.csv`, actualizado 2025-02-14): el censo no es diario como el de Madrid. Pega: en el registro de ejemplo `Direccio_Unica` venía como código de calle y número, hay que unir con `Nom_Via`.

Estado: funciona-sin-clave. **Conector en código** (mismo patrón CKAN que Madrid).

### 2.6 Valencia, Málaga, Sevilla, Bilbao

- Valencia: el CKAN que responde es `https://opendata.vlci.valencia.es/api/3/action/package_search?q=licencias&rows=2` (267 resultados, `cc-by`). La antigua `valencia.opendatasoft.com` ya no existe («domain could not be found»). No se identificó un censo de locales.
- Málaga: `https://datosabiertos.malaga.eu/api/3/action/package_search?rows=40` (1.383 datasets, mayoría cartografía). Búsquedas por «licencias/comercio» no dieron un censo de actividades.
- Sevilla y Bilbao: las rutas CKAN y Opendatasoft probadas dieron 404 o HTML; sin comprobar.

Recomendación: un conector CKAN genérico que recibe la URL base y una lista de consultas; así Madrid, Barcelona y Valencia entran con configuración.

### 2.7 datos.gob.es (catálogo federado)

```
https://datos.gob.es/apidata/catalog/dataset/title/centros%20sanitarios?_pageSize=2
```

Devuelve JSON «linked-data-api» con `items[]._about`, `description`, etc. Sirve para descubrir datasets (por ejemplo del sector sanitario o de turismo) de cualquier administración, cada uno con su licencia. Estado: funciona-sin-clave. Entra como **descubrimiento** (receta), no como fuente de leads en sí.

### 2.8 REGCESS, registros sectoriales, cámaras, colegios, ferias

- REGCESS (`https://regcess.mscbs.es/regcessWeb/inicio.do`): responde 200 con el buscador por formulario y por localización geográfica; no se probó una consulta. Receta con navegador.
- Registros de turismo de CCAA, centros docentes, instaladores, administradores de fincas, cámaras de comercio, colegios profesionales con buscador, expositores IFEMA/Fira: **sin comprobar uno a uno**. Patrón general: son buscadores web con formulario, a veces con exportación; la receta es navegador con paginación y pausa. IFEMA: la página de expositores de Fruit Attraction carga (`https://www.ifema.es/fruit-attraction/expositores`) con enlace a «Catálogo de expositores»; no se exploró.
- Mejor vía en estos casos: buscar el dataset en datos.gob.es o en el portal de datos de la CCAA antes de recurrir a navegador (muchas CCAA publican el registro de turismo o de centros en CSV).

### 2.9 Kit Digital

`https://www.acelerapyme.gob.es/kit-digital` carga y tiene «Encuentra un digitalizador», un buscador web sin API ni CSV localizado. No hay lista pública de beneficiarios (solo de agentes digitalizadores, y por buscador). Estado: necesita-navegador. Útil solo para atacar a los propios agentes digitalizadores como canal, no como lista de leads.

### 2.10 Directorios comerciales: Empresite, Infocif, Librebor, eInforma, Axesor

- Empresite: `https://empresite.eleconomista.es/Actividad/PANADERIAS/provincia/MADRID/` listó 79 empresas con contadores de web (33), teléfono (44) y email (31). La segunda petición (ficha de empresa) devolvió «Demasiadas peticiones detectadas. Por favor resuelva el Captcha». Su `robots.txt` bloquea `/servlet/` y varios bots. Queda como **receta con navegador**, humana y lenta, o descartada para automatizar.
- Infocif: `infocif.es` mostró una página «This domain is for sale» (de un tercero) desde esta IP; no es fiable hoy. Sin comprobar el servicio real.
- Librebor (`https://librebor.me/`): Cloudflare con «Just a moment», 403 para curl. Necesita navegador.
- eInforma, Axesor, Iberinform: la home responde 200; son servicios de pago y no se hizo consulta. Lo gratuito suele ser razón social, domicilio y CNAE; contacto y finanzas, de pago. No se recomienda automatizar.

### 2.11 Companies House (UK)

Necesita clave gratuita (registrarse en el portal de desarrolladores). Sin clave:

```
GET https://api.company-information.service.gov.uk/search/companies?q=bakery  ->  401 {"error":"Empty Authorization header"}
```

La autenticación es HTTP Basic con la clave como usuario y contraseña vacía. Según la documentación oficial (sin probar con clave): 600 peticiones por 5 minutos, 429 al pasarse; la búsqueda avanzada (`/advanced-search/companies`) filtra por `incorporated_from`, `incorporated_to`, `sic_codes`, `location`, `company_status`. Licencia Open Government Licence. Estado: necesita-clave. **Conector opcional** con la clave del usuario.

### 2.12 SIRENE / recherche-entreprises (Francia)

```
https://recherche-entreprises.api.gouv.fr/search?q=boulangerie&code_postal=33000&per_page=1
https://recherche-entreprises.api.gouv.fr/search?activite_principale=56.10A&departement=33&per_page=1&include=siege,dirigeants
```

Sin clave. Respuesta recortada:

```json
{"results":[{"siren":"403052111","nom_complet":"BOULANGERIES [...]","nombre_etablissements":315,
 "siege":{"siret":"40305211102616","activite_principale":"70.10Z","adresse":"[...] 59700 MARCQ-EN-BARŒUL",
  "date_creation":"2005-03-11","latitude":"50.678","longitude":"3.116","etat_administratif":"A"},
 "activite_principale":"10.71A","categorie_entreprise":"ETI","date_creation":"1995-12-07",
 "etat_administratif":"A"}],"total_results":..., "page":1,"per_page":1,"total_pages":...}
```

Filtros que funcionaron: `q`, `code_postal`, `departement`, `activite_principale`. Un parámetro `date_creation_min` que probé se ignoró (el primer resultado era de 1993): para «recién creadas» hay que filtrar por `date_creation` en cliente. No da teléfono ni email. Licencia Etalab (Licence Ouverte). Estado: funciona-sin-clave. **Conector en código** para Francia.

### 2.13 OpenCorporates

`https://api.opencorporates.com/v0.4/companies/search?q=bakery&jurisdiction_code=gb` devolvió `401 {"error":{"message":"Invalid Api Token..."}}`. Necesita token y el uso comercial es de pago. **Se descarta como conector por defecto**; opcional si el usuario aporta token.

### 2.14 VIES

```
GET https://ec.europa.eu/taxation_customs/vies/rest-api/ms/ES/vat/A15075062
-> {"isValid":true,"userError":"VALID","name":"---","address":"---","vatNumber":"A15075062", ...}
```

Valida que un NIF-IVA existe pero para España devuelve `---` en nombre y dirección. Sirve solo para confirmar que una empresa con NIF sigue activa a efectos de IVA. **Receta de validación**, no de captación.

### 2.15 GLEIF

```
https://api.gleif.org/api/v1/lei-records?filter[entity.legalAddress.country]=ES&filter[entity.legalName]=INDITEX&page[size]=1
```

Respuesta: `data[].attributes.entity.legalName.name`, `legalAddress` (calle, ciudad, CP), `registeredAs` (datos registrales), `legalForm.id`. Con país `ES` solo, el total fue 196.507 registros. El filtro por ciudad que probé dio 400. Solo cubre empresas con LEI (grandes y financieras), poco útil para pyme. Licencia CC0. Estado: funciona-sin-clave. **Opcional, bajo valor.**

### 2.16 SEC EDGAR

`https://data.sec.gov/submissions/CIK0000320193.json` y `https://www.sec.gov/files/company_tickers.json` funcionaron con User-Agent que identifica al cliente. La búsqueda full-text `efts.sec.gov` devolvió 403 con un User-Agent genérico. SEC exige User-Agent con nombre y contacto y limita a 10 peticiones por segundo. Solo cotizadas: **fuera de alcance** para cazaleads de pyme; se descarta.

### 2.17 México: DENUE (INEGI)

`https://www.inegi.org.mx/app/api/denue/v1/consulta/Buscar/{palabra}/{lat,lon}/{radio_m}/{token}`. El token es gratuito y llega por correo (página `inegi.org.mx/app/api/denue/tokenVerify/tokenverify.html`). Sin token la petición no respondió. Más de 5 M de establecimientos con identificación, ubicación, actividad y tamaño, y teléfono/email/web cuando constan. Estado: necesita-clave. **Conector opcional con token del usuario**; es la mejor fuente para México.

### 2.18 Argentina: Registro Nacional de Sociedades

Catálogo `https://datos.gob.ar/api/3/action/package_show?id=justicia-registro-nacional-sociedades` (CC-BY-4.0). Recursos ZIP por año (`registro-nacional-sociedades-2023.zip`, y `2026-semestre-1`) en `datos.jus.gob.ar`. No se descargó ningún zip: columnas sin comprobar. El padrón de AFIP/ARCA por CUIT requiere autenticación: fuera. Estado: funciona-sin-clave (catálogo).

### 2.19 Chile: Registro de Empresas y Sociedades

`https://datos.gob.cl/api/3/action/package_show?id=registro-de-empresas-y-sociedades` (cc-by, modificado 2026-11-05): CSV «Constituciones del año 20XX» con nombre `AAAA-sociedades-por-fecha-rut-constitucion.csv`. El de 2013 tiene `datastore_active`; el resto solo descarga. Columnas sin comprobar. Estado: funciona-sin-clave (catálogo).

### 2.20 Colombia: Socrata (datos.gov.co)

Dos fuentes con datos de contacto y sin clave.

REPS, prestadores de salud (`c36g-9fc2`, CC BY-SA 4.0, 76.821 filas):

```
https://www.datos.gov.co/resource/c36g-9fc2.json?$limit=1
https://www.datos.gov.co/resource/c36g-9fc2.json?$select=count(*)    -> [{"count":"76821"}]
```

Campos: `nombreprestador`, `direccionprestador`, `telefonoprestador`, `email_prestador`, `municipioprestadordesc`, `departamentoprestadordesc`, `naturalezajuridica`. Incluye personas naturales con cédula (`numeroidentificacion`): descartar o no guardar.

Cámaras de Comercio (ejemplo `e27n-di57`, peluquerías de la Cámara de Ibagué, descubierto con `https://api.us.socrata.com/api/catalog/v1?domains=www.datos.gov.co&q=registro%20mercantil%20matriculados`):

```json
{"matricula":"100838","organizacion":"PERSONA NATURAL","estado_de_la_matricula":"MATRICULA ACTIVA",
 "razon_social":"[...]","nit":"[...]","direccion_comercial":"[...]","municipio_comercial":"73001 - IBAGUE",
 "email_comercial":"[...]","ciiu_1":"S9602 ** Peluqueria y otros tratamientos de belleza","tama_o_empresa":"MICRO EMPRESA"}
```

Cada cámara publica su propio dataset con distinto esquema. Filtros SoQL: `?$where=`, `$select`, `$limit`, `$offset`. Sin token hay un límite de peticiones por IP (sin medir). Estado: funciona-sin-clave. **Conector en código** (Socrata genérico); es la fuente con email directo más rica de todas las probadas, pero casi siempre persona natural: ver trampas.

## 3. Recomendación

**Entran como conector en código (Python estándar, sin dependencias):**

1. BORME, sumario JSON más XML por provincia (sociedades nuevas).
2. BDNS, concesiones y convocatorias (dinero público recibido, subvenciones abiertas).
3. Conector CKAN genérico: Madrid (censo de locales), Barcelona (censo comercial), Valencia y cualquier otro CKAN (patrón `package_search`/`package_show`/`datastore_search`).
4. Conector Socrata genérico para Colombia (REPS y cámaras de comercio).
5. SIRENE (Francia), por ser gratis, sin clave y muy completa.
6. datos.gob.es como descubridor de datasets abiertos por tema.

**Conectores opcionales con clave del usuario:** Companies House (UK), DENUE (México).

**Receta con navegador (sin automatizar en masa):** Empresite (captcha), Librebor (Cloudflare), REGCESS (formulario), Kit Digital (buscador de digitalizadores), registros sectoriales de CCAA, colegios profesionales, cámaras de comercio españolas, expositores de ferias (IFEMA/Fira), Axesor, eInforma, Iberinform (solo ficha gratuita, a mano).

**Pendiente de probar antes de decidir:** PLACSP (descargar un zip mensual y ver campos), Registro Nacional de Sociedades de Argentina y RES de Chile (descargar un CSV y ver columnas), Sevilla y Bilbao (localizar su portal).

**Se descartan:** OpenCorporates como defecto (token y uso comercial de pago), SEC EDGAR (solo cotizadas), GLEIF (solo grandes con LEI; se puede dejar como opcional), VIES como fuente de captación (solo valida), Infocif (dominio no fiable hoy).

## 4. Trampas

- **RGPD y personas físicas.** BORME, BDNS, REPS y las cámaras de Colombia mezclan sociedades con autónomos y administradores con nombre y apellidos. Regla propuesta: la unidad es la empresa; no guardar DNI/cédula; no enriquecer personas privadas; marcar `persona_fisica` y no enviar nada automático. NO envía nada sola.
- **BORME exige `Accept: application/json`.** Sin cabecera da 400 con `No soportado ningún mime type de la cabecera Accept`. Sábados y domingos son 404.
- **BORME B y C no son lista.** En el sumario, `item` es lista en la sección A y objeto único en B y C.
- **BORME trae fe de erratas** dentro del mismo texto; filtrar por `Constitución.` al inicio del párrafo, no por la palabra suelta.
- **PLACSP cambió de dominio** (`contrataciondelsectorpublico.gob.es`) y el feed Atom pesa más de 10 MB: leer en streaming o usar zips mensuales. Con la verificación TLS de curl, el dominio antiguo falla.
- **BDNS cambia a diario** y su aviso legal limita la reutilización. `pageSize` de 500 funcionó; más sin comprobar.
- **Madrid regenera el censo a diario** con nombre de fichero fechado: resolver la URL con `package_show` cada vez, no fijarla. CSV con BOM, separador `;` y campos rellenos con espacios (`"CENTRO              "`): hacer `strip()`.
- **Barcelona publica por años.** Mezclar ficheros de años distintos duplica locales.
- **Dominios que mueren**: `valencia.opendatasoft.com` ya no existe; `infocif.es` está a la venta desde esta IP. El conector debe tolerar 404/DNS y avisar, no romperse.
- **Captchas y Cloudflare** en Empresite y Librebor: no saltarlos. Receta con navegador y a mano.
- **SIRENE**: el filtro por fecha de creación que probé no funcionó; ordenar en cliente. No da contacto.
- **VIES para España devuelve `---`**: no usarlo para obtener nombre.
- **EDGAR** devuelve 403 si el User-Agent no identifica al cliente.
- **Licencias distintas**: CC BY (Madrid, Barcelona, Valencia, Argentina, Chile) obliga a atribuir; CC BY-SA (REPS Colombia) obliga a compartir igual lo derivado; ODbL (OpenCorporates) es share-alike. Guardar la licencia por fuente en el pipeline.
- **Rate limits sin medir**: la ficha documenta solo lo visto. Regla por defecto: 1 petición por segundo y parar al primer 429 o captcha.
