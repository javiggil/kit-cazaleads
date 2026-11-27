---
titulo: Registros sectoriales españoles con contactos (el hueco de las fichas anteriores)
fecha: 2026-11-22
---

# Registros sectoriales españoles: qué da cada uno y cómo entra en cazaleads

## 0. Para qué sirve este documento y cómo se hizo

**Qué es cazaleads.** Skill de Claude Code, pensada como producto plug and play para cualquier negocio (sobre todo en España). Consigue contactos de negocios desde todas las fuentes posibles, los fusiona en una ficha unificada, decide el canal por cercanía (visita en la puerta, llamada, WhatsApp, email) y deja ruta, guiones y pipeline. Cero dependencias por defecto (Python estándar, búsqueda web y fetch); las claves de pago son solo un extra opcional. **No envía nada por sí sola.**

**Qué hueco cubre esta ficha.** `fuentes-registros-y-datos-abiertos.md` dejó «sin comprobar uno a uno» los registros sectoriales (REGCESS solo respondió 200; turismo por CCAA, instaladores, colegios, cámaras, ferias). Aquí se localiza, para cada sector sin directorio general, el registro oficial o abierto más útil y se prueba con GET si da listado con teléfono, web y dirección sin clave.

**Cómo se probó (para poder repetirlo).**

- Fecha de las pruebas: 2026-11-22. Solo `curl` con GET, User-Agent `cazaleads-research/0.1`, pausa de 1,5 a 2 s entre peticiones, pocas por portal.
- Descubrimiento: la API de catálogo de `datos.gob.es` (`/apidata/catalog/dataset/title/<texto>.json`), las APIs de catálogo de cada portal (CKAN `package_search`, Socrata `/api/catalog/v1`, Opendatasoft `/api/explore/v2.1/catalog/datasets`) y búsqueda web.
- Para cada fuente: una consulta real, ver columnas, contar filas y medir cuántas filas traen teléfono, email o web. Las descargas grandes (Andalucía 70 MB, RGSEAA 9 MB, RII gas 2,5 MB) se bajaron una sola vez a un directorio temporal y se leyeron con Python `-I`.
- Los ejemplos de respuesta van recortados; los nombres de personas, emails y teléfonos reales se han sustituido por `[...]` o por valores inventados que mantienen la forma.
- Lo que no se probó pone **«sin comprobar»**. Nada de esta ficha sale de memoria sin marcarlo.

Estados: `funciona-sin-clave` · `necesita-navegador` · `necesita-clave` · `bloqueada` · `sin-comprobar`. Se añade la etiqueta **sin datos de contacto** cuando la fuente responde pero no trae teléfono, email ni web.

## 1. Hallazgo principal

1. Casi todo lo útil está en **portales de datos abiertos autonómicos** con API sin clave, no en los registros estatales. Los tres con contactos de verdad: **Cataluña** (Socrata), **Castilla y León** (Opendatasoft) y **Comunidad de Madrid** (CKAN, solo centros educativos). Más el **Registro Integrado Industrial** estatal para instaladores de gas.
2. Los registros estatales que parecen la respuesta (REGA, REMA, ROLECE, REGCESS, Registro de centros docentes) **no dan listado descargable con contacto**: son formularios o no son públicos.
3. Muchos registros de turismo publican **sin teléfono ni email a propósito** (Andalucía, Canarias, Navarra, Madrid). Dan «quién existe y dónde», que sirve para visita en la puerta y como lista a cruzar con otra fuente (Google Maps, web).
4. Los registros mezclan **personas físicas** (autónomos, titulares de explotaciones, farmacéuticos titulares). Ver trampas: RGPD y la regla de cazaleads de no inventar ni retener datos personales sin necesidad.

## 2. Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba | Condiciones de uso |
|---|---|---|---|---|---|
| Cataluña · Empresas de instalación, mantenimiento y operación industrial (`qcrr-stew`) | ES | 19.019 empresas instaladoras (gas, PCI, térmicas, ascensores, BT/AT, frío), titular, NIF, dirección, teléfono fijo y móvil, web | Gratis | funciona-sin-clave | «See Terms of Use» (portal Socrata de la Generalitat); datos de autónomos: RGPD |
| Cataluña · Indústries agroalimentàries (`p28j-xe65`) | ES | 11.062 industrias alimentarias: nombre, dirección, teléfono, web, CNAE, coordenadas | Gratis | funciona-sin-clave | Igual |
| Cataluña · Clíniques dentals autoritzades (`67jd-4x4g`) | ES | 3.681 clínicas dentales: nombre, titular, teléfono, dirección, coordenadas | Gratis | funciona-sin-clave | Igual |
| Cataluña · Tallers de reparació de vehicles (`ebyt-8dme`) | ES | 12.234 talleres: titular, NIF, dirección; sin teléfono | Gratis | funciona-sin-clave (sin datos de contacto) | Igual |
| Cataluña · Equipaments de Catalunya (`8gmd-gz7i`) | ES | 26.697 equipamientos públicos y privados (centros educativos, sanitarios, etc.) con teléfono y email | Gratis | funciona-sin-clave | Igual |
| Cataluña · Registro de explotaciones ganaderas (`7bpt-5azk`) | ES | 27.121 explotaciones: código REGA, nombre, municipio, especie, capacidad; sin teléfono | Gratis | funciona-sin-clave (sin datos de contacto; nombres de personas) | Igual |
| Cataluña · Registre de Turisme (`t2h3-cgys`) | ES | 112.696 alojamientos (VUT, hoteles, campings…): nombre, dirección, CIF, titular; sin teléfono ni web | Gratis | funciona-sin-clave (sin datos de contacto) | Igual |
| Castilla y León · Registro de Turismo (`registro-de-turismo-de-castilla-y-leon`) | ES | 35.934 bares, restaurantes, alojamientos, agencias: nombre, dirección, hasta 3 teléfonos, email, web | Gratis | funciona-sin-clave | CC BY 4.0 ES |
| Castilla y León · Establecimientos comerciales (`establecimientos-comerciales`) | ES | 24.262 comercios (incluye farmacias y ópticas): titular, nombre comercial, dirección, teléfono, móvil, email, web, CNAE | Gratis | funciona-sin-clave | Sin comprobar la licencia exacta de este dataset |
| Castilla y León · Registro de centros sanitarios (`registro-de-centros-sanitarios-de-castilla-y-leon`) | ES | 10.490 centros: nombre, dirección, teléfono, tipo, titularidad | Gratis | funciona-sin-clave | Sin comprobar la licencia exacta |
| Madrid (Comunidad) · Centros educativos (`centros_educativos`) | ES | 7.757 centros: nombre, tipo, titularidad, teléfonos, web, email, estado ALTA/BAJA | Gratis | funciona-sin-clave | CC BY |
| Madrid (Comunidad) · Oficinas de farmacia (`oficinas_farmacia`) | ES | 2.958 farmacias: titulares (personas), dirección, coordenadas; sin teléfono | Gratis | funciona-sin-clave (sin datos de contacto) | CC BY |
| Madrid (Comunidad) · Centros sanitarios (`centros_servicios_establecimientos_sanitarios`) | ES | 46.199 filas: tipo, dirección, NIF; sin nombre ni teléfono | Gratis | funciona-sin-clave (sin datos de contacto) | CC BY |
| Madrid (Comunidad) · Alojamientos turísticos (`alojamientos_turisticos`) | ES | 8.300 alojamientos: tipo, nombre, dirección; sin contacto | Gratis | funciona-sin-clave (sin datos de contacto) | CC BY |
| Registro Integrado Industrial · Instaladores de gas (MINTUR) | ES | 26.466 empresas instaladoras de gas de toda España: razón social, NIF, categoría, teléfono, email, dirección | Gratis | funciona-sin-clave (xlsx fijo de 2023-08-31) | Datos abiertos del Ministerio de Industria; sin comprobar la licencia exacta |
| Registro Integrado Industrial · Divisiones A, B, C | ES | Registro industrial nacional (37 MB la A): denominación, empresa, número RII, CNAE, municipio; sin dirección ni teléfono | Gratis | funciona-sin-clave (sin datos de contacto; snapshot 2023-08-31) | Igual |
| Aragón · Empresas instaladoras y mantenedoras (`opendata.aragon.es`, resource 328) | ES | Instaladoras por especialidad (gas, BT, AT, frío, térmicas, elevadores…): CIF, razón social, domicilio, teléfono, web | Gratis | funciona-sin-clave | Sin comprobar la licencia; incluye personas físicas |
| Navarra · Registro de Turismo (CKAN, CC BY 4.0) | ES | Hoteles (371), restaurantes (551), casas rurales, etc. Email, web y teléfono casi siempre «No se consiente la publicación» (17 de 371 hoteles con email) | Gratis | funciona-sin-clave (casi sin datos de contacto) | CC-BY-4.0 |
| Navarra · Registro Industrial A/B/C | ES | División A 5.830, B 7.067, C 10 titulares: NIF, dirección, actividad CNAE, a veces URL | Gratis | funciona-sin-clave (contacto solo URL ocasional) | CC-BY-4.0 |
| Navarra · Farmacias abiertas al público | ES | 585 farmacias: nombre (persona), domicilio, zona; sin teléfono (solo el dataset de guardia lo trae) | Gratis | funciona-sin-clave | CC-BY-4.0 |
| Comunitat Valenciana · Registro de turismo (`dadesobertes.gva.es`, `tur-gestur-*`) | ES | Hoteles (2.476 filas con bajas), casas rurales (1.093: email y teléfono), VUT (89.987: sin contacto), campings, albergues, agencias | Gratis | funciona-sin-clave | CC BY |
| Andalucía · OpenRTA (Registro de Turismo, API/CSV) | ES | 178.808 registros (hoteles, VUT, agencias…): nombre, titular, dirección, ref. catastral | Gratis | funciona-sin-clave (sin datos de contacto útiles; CSV mal formado) | CC BY 4.0 |
| Andalucía · Directorio de centros docentes | ES | Centros públicos, privados y concertados (CSV con datastore) | Gratis | sin-comprobar (solo catálogo; columnas sin leer) | CC BY 4.0 |
| Canarias · ALOJATUR 2025 (ISTAC) | ES | Alojamientos colectivos: nombre, tipo, categoría, dirección, plazas, coordenadas; sin contacto | Gratis | funciona-sin-clave (sin datos de contacto) | Sin comprobar |
| Castilla-La Mancha · Hoteles.csv | ES | Alojamientos hoteleros | Gratis | bloqueada (la URL del catálogo devuelve la portada HTML: portal en rediseño) | Sin comprobar |
| Galicia · Rexistro de empresas e actividades turísticas | ES | Alojamientos y actividades | Gratis | sin-comprobar (el enlace CSV del catálogo devolvió HTML de 42 KB, no CSV) | Sin comprobar |
| AESAN · RGSEAA (industrias alimentarias) | ES | 142.427 filas: nº RGSEAA, razón social, domicilio industrial, provincia, CCAA, clave de actividad; sin teléfono | Gratis | funciona-sin-clave (xlsx; sin datos de contacto) | Aviso legal de AESAN, sin comprobar licencia |
| ROLECE (empresas clasificadas, Hacienda) | ES | Denominación, localidad y clasificación (grupo/subgrupo/categoría) de constructoras y consultoras | Gratis | necesita-navegador (formulario ASP.NET con VIEWSTATE; consulta sin probar) | Datos abiertos de Hacienda |
| REGCESS (centros sanitarios, MSCBS) | ES | Centros, servicios y establecimientos sanitarios | Gratis | necesita-navegador (200 en la portada; consulta sin probar) | Sin comprobar |
| Registro estatal de centros docentes (educacion.gob.es/centros) | ES | Buscador por CCAA, provincia, localidad | Gratis | necesita-navegador (formulario POST con JavaScript; consulta sin probar) | Sin comprobar |
| REGA / REMA (explotaciones, MAPA) | ES | Registro nacional de explotaciones ganaderas | n/a | bloqueada (no hay consulta pública: SITRAN restringido; una resolución del Consejo de Transparencia de 2021 lo confirma) | n/a |
| Aragón · REGA propio | ES | Explotaciones ganaderas y núcleos zoológicos | Gratis | sin-comprobar (solo localizado en `datos.gob.es`) | Sin comprobar |
| IFEMA · Catálogo de expositores (Fruit Attraction) | ES | Expositores de la feria | Gratis | necesita-navegador (la página carga, el listado no viene en el HTML) | Términos de IFEMA; sin comprobar |
| Fira Barcelona, ICEX exportadores, Cámaras de comercio | ES | Expositores / exportadores | n/a | sin-comprobar | Sin comprobar |
| Colegios de farmacéuticos, administradores de fincas (CGCAFE / AF Colegiados) | ES | Directorios de colegiados | n/a | sin-comprobar (la web de AF Colegiados responde 200 pero la página vista era comercial; el buscador no se localizó; `cofm.es/es/ciudadanos/farmacias/` dio 404) | Sin comprobar |
| Baleares (registro de turismo) | ES | Alojamientos y empresas turísticas | n/a | sin-comprobar (el portal `catalegdades.caib.cat` no responde a la API de catálogo probada) | Sin comprobar |
| Madrid ciudad · licencias de obra y actividad | ES | Licencias | Gratis | sin-comprobar en esta ficha (el censo de locales ya está en la ficha anterior) | CC BY 4.0 en lo visto |

## 3. Matriz por sector

Para cada sector sin directorio general: el registro más útil, la URL exacta de la consulta y su estado.

| Sector | Mejor fuente hoy | URL / consulta exacta | Formato | Contacto | Estado |
|---|---|---|---|---|---|
| Industria y fabricantes | Registro Integrado Industrial (A/B/C) para el censo; Cataluña y Navarra para contacto | `https://www6.serviciosmin.gob.es/Aplicaciones/OpenDataModule_AC202101/UbicacionRIII/Consulta%20RII%20division%20A.csv` | CSV (Latin-1) | Ninguno (solo CNAE y municipio) | funciona-sin-clave, sin datos de contacto |
| Industria alimentaria | Cataluña `p28j-xe65` (con teléfono y web); RGSEAA para toda España | `https://analisi.transparenciacatalunya.cat/resource/p28j-xe65.json` | JSON/CSV | Teléfono y web en Cataluña; ninguno en RGSEAA | funciona-sin-clave |
| Construcción e instalaciones | Registro Integrado Industrial instaladores de gas (España); Cataluña `qcrr-stew`; Aragón resource 328 | ver detalle 4.1, 4.2, 4.3 | xlsx / JSON | Teléfono y email | funciona-sin-clave |
| Constructoras clasificadas (ROLECE) | Listado de empresas clasificadas | `https://serviciostelematicosext.hacienda.gob.es/DGPE/Contratistas/paginas/ListadoEmpresas.aspx` | HTML con formulario | Sin teléfono ni web según su propia ficha | necesita-navegador |
| Salud | Cataluña dentales `67jd-4x4g`; CyL centros sanitarios; CyL y Cataluña equipamientos | ver detalle | JSON | Teléfono | funciona-sin-clave; resto de CCAA y REGCESS sin comprobar o necesita-navegador |
| Farmacias | CyL `establecimientos-comerciales` (sector «FARMACIAS Y ÓPTICAS») | `.../establecimientos-comerciales/records?where=sector_comercial=...` | JSON | Teléfono | funciona-sin-clave en CyL; Madrid y Navarra sin teléfono |
| Hostelería y alojamiento | CyL Registro de Turismo (con contacto); Valencia casas rurales y hoteles (email/web); Andalucía, Cataluña, Madrid, Canarias solo censo | ver detalle | JSON/CSV | Mixto | funciona-sin-clave |
| Alimentación (comercio) | CyL `establecimientos-comerciales` | idem | JSON | Teléfono, email, web | funciona-sin-clave |
| Agro y ganadería | Cataluña `7bpt-5azk`; REGA nacional cerrado | ver detalle | JSON | Ninguno | sin datos de contacto |
| Transporte | Cataluña talleres `ebyt-8dme` y centros de tacógrafo `nwff-vvyw` (el segundo sin probar) | `https://analisi.transparenciacatalunya.cat/resource/ebyt-8dme.json` | JSON | Ninguno | sin datos de contacto |
| Educación | Madrid `centros_educativos` (contacto completo); Cataluña equipamientos; Andalucía directorio (sin leer) | ver detalle | JSON | Teléfono, email, web | funciona-sin-clave |
| Asesorías y administradores de fincas | Sin registro abierto localizado; colegios profesionales | `afcolegiados.es` | HTML | n/a | sin-comprobar |
| Licencias de actividad y de obra | Madrid, Barcelona (ficha anterior); licencias de obra sin comprobar | n/a | n/a | n/a | sin-comprobar |
| Exportadores, ferias | IFEMA, Fira, ICEX | `https://www.ifema.es/fruit-attraction/expositores/catalogo` | HTML dinámico | n/a | necesita-navegador / sin-comprobar |

## 4. Detalle por fuente

### 4.1 Cataluña: portal Socrata `analisi.transparenciacatalunya.cat` (el mejor del lote)

Todo con la misma API SODA, sin clave (el límite sin token de aplicación es más bajo; no se encontró límite en las pocas peticiones hechas). Catálogo: `GET https://analisi.transparenciacatalunya.cat/api/catalog/v1?only=datasets&limit=8&q=<texto>`. Cada dataset: `GET /resource/<id>.json?$limit=N&$offset=M`, filtros con `$where`, recuentos con `$select=count(*)`. Los metadatos (`/api/views/<id>.json`) declaran licencia `SEE_TERMS_OF_USE`, así que la reutilización se rige por las condiciones del portal; sin comprobar cuáles son literalmente.

**Instaladores industriales (`qcrr-stew`, 19.019 filas).** Consulta probada: `GET https://analisi.transparenciacatalunya.cat/resource/qcrr-stew.json?$limit=1`. Respuesta recortada y anonimizada:

```json
[{"n_mero_de_rasic":"RASIC-EMP-000300001","estat_registre":"Alta","document":"A00000000","titular":"EMPRESA EJEMPLO SA","adreca_agrupada":"Carrer [...], 26","codi_postal":"08029","municipi":"Barcelona","comarca":"Barcelonès","prov_ncia":"Barcelona","telefon_mobil":"6XXXXXXXX","gas":"Sí","gas_categoria":"Categoria B","ascensors":"No","bt_installacions":"No", "...":"muchas columnas Sí/No por especialidad"}]
```

Campos útiles: `titular`, `document` (NIF), `adreca_agrupada`, `codi_postal`, `municipi`, `telefon_fix`, `telefon_mobil`, `adreca_web` y una columna Sí/No por especialidad (`gas`, `ascensors`, `bt_installacions`, `ite_climatitzacio`, `pci_*`, etc.). Medido: 4.931 filas en estado «Alta» con móvil. Filtrar por especialidad: `$where=gas='Sí' AND estat_registre='Alta' AND municipi='Girona'`.

**Industrias agroalimentarias (`p28j-xe65`, 11.062).** `GET .../resource/p28j-xe65.json?$select=establiment,tel_fon,web,municipi_establiment,sector&$where=municipi_establiment='Girona' AND web IS NOT NULL&$limit=2` devolvió dos filas con teléfono y web. Medido: 5.505 con teléfono y web a la vez. Campos: `establiment`, `adre_a`, `codi_postal`, `municipi_establiment`, `tel_fon`, `web`, `sector`, `ccae`, `latitud`, `longitud`.

**Clínicas dentales (`67jd-4x4g`, 3.681).** Campos: `centre_nom`, `titular_nom`, `telefon`, `via_nom`, `numero_via`, `codi_postal`, `municipi_nom`, `latitud`, `longitud`.

**Talleres (`ebyt-8dme`, 12.234).** Campos: `nom_titular_actual`, `n_mero_d_identificaci_del_titular`, `adre_a`, `municipi`, `codi_postal` y especialidades Sí/No. Sin teléfono.

**Equipamientos (`8gmd-gz7i`, 26.697).** Campos: `nom`, `categoria` (texto jerárquico largo con «Educació. Formació|…»), `tipus_via`, `via`, `num`, `cpostal`, `poblacio`, `telefon1`, `telefon2`, `email`, `latitud`, `longitud`, `data_modificacio` (actualizado el 2026-11-21 en la prueba). Útil para colegios y centros públicos por categoría con `$where=categoria like '%Educació%'`. Probado: la búsqueda de farmacias en este dataset devolvió 0 filas.

**Explotaciones ganaderas (`7bpt-5azk`, 27.121).** Sin teléfono ni email; nombres de explotación que suelen ser nombres de persona. Úsalo solo como censo.

**Registro de Turisme (`t2h3-cgys`, 112.696).** Probado: `.../resource/t2h3-cgys.json?$limit=2`. Trae `cif`, `ra_social_del_titular`, `r_tol` (nombre comercial), dirección, plazas; **sin teléfono, email ni web**. Para contacto hay que cruzar por nombre y municipio con Google Maps o la web.

Trampa: en `qcrr-stew`, el móvil de un autónomo es dato personal.

### 4.2 Castilla y León: portal Opendatasoft `analisis.datosabiertos.jcyl.es`

API v2.1 sin clave. Catálogo: `GET https://analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets?limit=8&where=search(title,"comercio")`. Registros: `GET .../catalog/datasets/<id>/records?limit=100&offset=0&where=<ODSQL>`. Límite de la API: `limit` máximo 100 por página y `offset+limit` ≤ 10.000; para más hay que usar el endpoint `/exports/csv` (sin probar) o dividir con `where`.

**Registro de Turismo (`registro-de-turismo-de-castilla-y-leon`, 35.934, licencia CC BY 4.0 ES, modificado 2026-11-20).** Probado con `GET .../registro-de-turismo-de-castilla-y-leon/records?limit=2`. Respuesta recortada:

```json
{"establecimiento":"Bares","n_registro":"40/00XXXX","tipo":"Bar","categoria":"Categoría única","nombre":"[...]","direccion":"PLAZA MAYOR, 4","c_postal":"40430","provincia":"Segovia","municipio":"Bernardos","telefono_1":"9XXXXXXXX","telefono_2":"6XXXXXXXX","email":"[...]@[...]","web":null,"plazas":"50"}
```

Medido: 18.639 registros con email (`where=email is not null`). Es el único registro de turismo probado que incluye bares y restaurantes con teléfono y email. Campos: `establecimiento` (Bares, Restaurantes, Hoteles…), `tipo`, `categoria`, `nombre`, `direccion`, `c_postal`, `provincia`, `municipio`, `telefono_1..3`, `email`, `web`, `plazas`, `gps_latitud`, `gps_longitud`.

**Establecimientos comerciales (`establecimientos-comerciales`, 24.262).** Campos: `titular`, `nombre_comercial`, `direccion`, `c_p`, `municipio`, `provincia`, `c_n_a_e`, `sector_comercial` (por ejemplo «FARMACIAS Y ÓPTICAS»), `telefono`, `movil`, `email`, `web`, `localizacion` (lon/lat), `fecha_ultima_modificacion`, `dato_revisado`. Filtrar farmacias: `where=sector_comercial="FARMACIAS Y ÓPTICAS"`. Medido: no se contó cuántas filas traen cada campo de contacto; sin comprobar el porcentaje. `titular` es persona física en muchos casos.

**Registro de centros sanitarios (`registro-de-centros-sanitarios-de-castilla-y-leon`, 10.490).** Campos: `nombre_del_centro`, `no_de_registro`, `direccion`, `codigo_postal`, `localidad`, `provincia`, `telefono`, `tipo_de_centro`, `finalidad_asistencial`, `titularidad` (a menudo persona física), `dependencia_funcional` (PRIVADOS/PÚBLICOS), `posicion`.

Otros datasets de CyL vistos en el catálogo pero **sin probar**: `empresas-acogidas-a-la-marca-tierra-de-sabor` (658), `registro-de-centros-infantiles` (36), `directorio-de-industrias-culturales` (433), `relacion-de-ferias-comerciales` (415), `gestores-de-residuos-registrados-en-castilla-y-leon-canal-industrial` (67.850). Las instaladoras de CyL están en XML en `https://datosabiertos.jcyl.es/web/jcyl/risp/es/industria/instalad_mantened/1284208617621.xml` (sin probar).

### 4.3 Madrid (Comunidad): CKAN `datos.comunidad.madrid`

CKAN estándar. Catálogo: `GET https://datos.comunidad.madrid/api/3/action/package_search?q=<texto>&rows=8`. Datos: `datastore_search?resource_id=<id>&limit=N&filters={...}&fields=...`.

**Centros educativos (`centros_educativos`, 7.757, CC BY, recurso `28d60557-1d73-4281-ab08-6cfd3b2f5f83`).** Consulta que funcionó:

```
GET https://datos.comunidad.madrid/api/3/action/datastore_search?resource_id=28d60557-1d73-4281-ab08-6cfd3b2f5f83&filters={"SITUACIÓN":"ALTA","TITULARIDAD":"PRIVADO"}&limit=1&fields=CENTRO,TIPO_ABRV,MUNICIPIO,TELEFONO,WEB,E_MAIL
```

Resultado: `total = 1253` centros privados en alta. Respuesta recortada y anonimizada: `{"CENTRO":"LICEO EJEMPLO","TIPO_ABRV":"CPR PRI-SEC","MUNICIPIO":"Alcobendas","TELEFONO":"91XXXXXXX","WEB":"http://www.[...]","E_MAIL":"[...]@[...]"}`. Trampa: los centros en BAJA traen `TELEFONO` = «0»; filtrar siempre `SITUACIÓN=ALTA`. Algún email es nominal (nombre.apellido): tratar como dato personal. `datastore_search_sql` devolvió Internal Server Error con una consulta con agregados; usar `filters`.

**Sin contacto:** `oficinas_farmacia` (2.958; titulares son personas), `centros_servicios_establecimientos_sanitarios` (46.199; solo tipo, dirección y NIF), `alojamientos_turisticos` (8.300), `declaraciones_actividad_viviendas_uso_turistico` (1.141).

### 4.4 Registro Integrado Industrial (MINTUR): instaladores de gas y registro industrial

URL de descarga (sin clave, GET directo):

- Instaladores de gas: `https://www6.serviciosmin.gob.es/Aplicaciones/OpenDataModule_AC202101/UbicacionRIII/Consulta%20RII%20Instaladores%20Gas.xlsx` (2,5 MB, última modificación 2023-08-31). Existe también el `.csv` con el mismo nombre.
- Divisiones A, B y C: mismo directorio, `Consulta%20RII%20division%20A.csv` (37 MB), `...B.csv`, `...C.csv`.

**Instaladores de gas:** 26.466 filas. Cabecera real: `Titular/Razón social`, `Documento` (formato `NIF:B00000000`), `Categoría`, `Teléfono`, `Correo electrónico`, `CCAA`, `Código postal`, `Dirección`, `Municipio`, `Provincia`, `País`. Medido: unas 11.259 filas con email y 20.914 con teléfono de 9 cifras. Reparto por CCAA: Cataluña 8.652, C. Valenciana 2.833, Madrid 2.583, Andalucía 2.437, País Vasco 1.733. Trampa de formato: el xlsx no lleva `sharedStrings.xml` (celdas `t="str"` en línea) y algunos lectores de hojas de cálculo fallan; con Python estándar se lee con `zipfile` + regex sobre `xl/worksheets/sheet1.xml`. Las cabeceras traen tabuladores finales («Razón social\t»), hay que limpiarlas. Las razones sociales traen espacios a la izquierda.

**División A (CSV):** cabecera `Fecha Registro,Estado,Denominación,Empresa,Número Identificación,Comunidad Autónoma,CNAE_ZZZ,Info. Actividad,Identificación,Municipio - Localidad,Provincia`. Codificación mal declarada: se ve como UTF-8 con BOM pero los caracteres vienen corruptos (`ESPAÂ¿A`). Sin dirección, teléfono ni web. Sirve como censo de industria por CNAE y municipio para decidir dónde buscar; contiene personas físicas.

### 4.5 Aragón: `opendata.aragon.es`

Empresas instaladoras y mantenedoras (dataset `a02002834-datos-del-registro-de-empresas-instaladoras-y-o-mantenedoras`, actualizado 2026-03). Consulta que funcionó:

```
GET https://opendata.aragon.es/GA_OD_Core/preview?resource_id=328&filters={"denominacion":"Instalaciones de gas"}&like={}&formato=json
```

Respuesta recortada (valores inventados): `{"empresa_cif":"B00000000","empresa_razon_social":"[...]","provincia":"ZARAGOZA","municipio":"ZARAGOZA","domicilio_social":"[...]","cp":"50003","telefono":"976XXXXXX","web":null,"denominacion":"Instalaciones de gas","denom_categoria":"Categoría C"}`. La ruta `/download?...&formato=csv|json|xlsx` entrega el fichero completo (tamaño sin medir). Los valores de `denominacion` publicados: Instalaciones de gas, eléctricas de baja y alta tensión, líneas AT, frigoríficas, térmicas en edificios, suministro de agua, equipos a presión, productos petrolíferos líquidos, aparatos elevadores, incendios. **Incluye autónomos con su DNI en `empresa_cif`**: descartar o enmascarar las filas cuyo documento no empiece por letra.

### 4.6 Navarra: CKAN `datosabiertos.navarra.es` (CC-BY-4.0)

`GET https://datosabiertos.navarra.es/api/3/action/datastore_search?resource_id=<id>&limit=2`. Ejemplos con id: hoteles `623f1d34-6ef3-4591-bbc0-6a71ff867ad1` (371), restaurantes `0a197290-2e3b-4b0c-b383-4f1ec46d9468` (551), alojamientos `5527debf-7e72-4f9e-8e12-b562f3027fc2`, registro industrial A `d83e2397-13db-495c-8e35-6fc296f534e6` (5.830), B `286e73d0-13f8-4f67-9d34-9bb169175a78` (7.067), farmacias abiertas `d9eaca22-ac1e-457f-9157-e48169b2eac0` (585).

Trampa de datos: en turismo, `EMAIL`, `WEB` y `TELEFONO_RESERVAS_1` valen casi siempre `No se consiente la publicación` (solo 17 de 371 hoteles con email, medido con `datastore_search_sql`). Hay que tratarlo como vacío, no como dato. El registro industrial A/B trae `URL` en ocasiones; sin teléfono. Las farmacias abiertas traen titular persona y domicilio, sin teléfono (el dataset «de guardia» sí trae teléfono pero es de turnos).

### 4.7 Comunitat Valenciana: CKAN `dadesobertes.gva.es`

`GET https://dadesobertes.gva.es/api/3/action/package_search?q=tur-gestur` lista siete datasets (`tur-gestur-vt, -alb, -agv, -ap, -cr, -afp, -ca`) y `dades-turisme-hotels-comunitat-valenciana` aparte. Datos: `datastore_search?resource_id=<id>`.

- Casas rurales (`6b31800d-f2e8-4e99-ad4d-913aa71ad1dc`, 1.093): `nombre`, `direccion`, `municipio`, `telefono`, `email`, `web`, `plazas_totales`, `signatura`, `estado`. Datos de contacto completos (muchos son particulares).
- Hoteles (`04795475-2072-404f-8f1d-d75bd963ab2f`, 2.476 filas incluidas bajas): `Nombre`, `Direccion`, `Email`, `Web`, `Plazas`, `Estado`; sin teléfono. Probé el filtro `Estado=ACTIVO` y devolvió 0: el valor real no se determinó (una consulta SQL de agregados falló con reset de conexión). Marcado como sin comprobar el recuento de activos y de filas con email.
- VUT (`b1bdc28e-9813-422a-ab7a-63c21290493d`, 89.987): sin nombre ni contacto; `ref_catastral`, `signatura`, plazas.
- Los valores ausentes llegan a veces como la cadena `"None"`.

### 4.8 Andalucía: OpenRTA

Portal CKAN `https://www.juntadeandalucia.es/datosabiertos/portal` (`/api/3/action/package_search?q=...`) → dataset `openrta` (CC BY 4.0). API: `https://datos.juntadeandalucia.es/api/v0/openrta/` con `/count` (probado: `{"count":{"result":178808}}`), `/option-values/<campo>`, `/search` (exige todos los parámetros `id, object_type, category, group, modality, province, municipality, order_by, mode`, y `province` es un enum con acentos; sin llegar a una búsqueda válida) y `/all?format=csv|json` que redirige (302) al fichero completo `https://www.juntadeandalucia.es/ssdigitales/festa/download-pro/dataset-openrta.csv` (69.774.401 bytes, separador `|`).

Resultado de la lectura del CSV completo: es **un CSV mezclado**: la cabecera tiene 72 columnas y 138.808 filas (VUT) traen 92 campos, así que las columnas se desplazan; las 40.000 filas con 72 campos (hoteles, agencias) traen `email`, `phone` y `mobile` iguales a `-` y `url` casi vacía (402 valores distintos). Conclusión: **Andalucía publica el censo sin contacto**; sirve para visita en la puerta o para cruzar nombre y dirección con otra fuente. Campos útiles: `name`, `holder` (titular), `establishment_address`, `locality`, `postal_code`, `registration_code`, `group` y coordenadas (UTM 25830).

### 4.9 Canarias: ALOJATUR 2025 (ISTAC)

`https://datos.canarias.es/catalogos/estadisticas/dataset/36d81f9f-6487-4e96-ba35-5167970181a1/resource/b7dc39fa-29ef-425b-92d9-5c461f72ab76/download/alojatur_2025.csv` funciona con `Range` (CSV UTF-8). Cabecera: `fid, etiqueta, granularidad, cod_tipocat, cod_tipo, nom_tipo, cod_categor, nom_categor, gcd_isla, nom_isla, ..., nom_municipio, direccion, num_habitaciones, num_plazas, longitud, latitud, ...`. Sin teléfono ni web. Hay ediciones anuales en el catálogo de `datos.gob.es` (2015, 2019 a 2025).

### 4.10 AESAN: RGSEAA

Página: `https://www.aesan.gob.es/registro-sanitario/empresas-alimentarias` (enlace «Listado completo»). Descarga probada: `https://www.aesan.gob.es/dam/jcr:0e74247c-5a4e-4c79-863b-b5dae6e79ada/260901_Industrias_RGSEAA.xlsx` (9,4 MB; el servidor lo sirve como `application/pdf` pero es un xlsx). Hoja única de 142.427 filas; columnas: `N_RGSEAA`, `Razon_Social`, `Domicilio_industrial`, `Provincia`, `CCAA`, `Clave`, `Clave_Descripcion` (por ejemplo «05. Conservación de alimentos»). Sin teléfono, web ni email. El enlace del `dam/jcr:` cambia al actualizarse el listado: hay que sacarlo de la página, no fijarlo. Otros listados de la sección de datos abiertos (`https://www.aesan.gob.es/datos-abiertos/alimentos-y-bebidas`): `BasedatosWeb.xlsx` (sin probar).

### 4.11 Registros que NO dan listado con contacto

- **ROLECE / empresas clasificadas.** `GET https://serviciostelematicosext.hacienda.gob.es/DGPE/Contratistas/paginas/ListadoEmpresas.aspx` devuelve 200 (22 KB) con un formulario ASP.NET (campos `txtNif`, `txtNombreEmpresa`, más `__VIEWSTATE` y `__EVENTVALIDATION`). Una consulta real exigiría un POST con esos tokens: **sin comprobar**. Según la ficha de `datos.gob.es`, solo trae denominación, localidad y clasificación. `registrodelicitadores.gob.es` falló en TLS con el almacén de certificados de esta máquina (`unable to get local issuer certificate`): no se insistió.
- **REGCESS.** Mismo estado que en la ficha anterior: 200, buscador por formulario, consulta sin probar.
- **Centros docentes (registro estatal).** `https://www.educacion.gob.es/centros/` responde 200; el buscador es un `<form method="post">` con enlaces `javascript:irBuscador(...)`. Necesita navegador; consulta sin probar.
- **REGA / REMA.** El propio MAPA restringe SITRAN; una resolución del Consejo de Transparencia de 2021 afirma que no hay acceso público al REGA. No hay conector posible; solo las CCAA que publican su parte (Cataluña probada; Aragón localizada).
- **IFEMA.** `https://www.ifema.es/fruit-attraction/expositores/catalogo` carga (200, 88 KB) pero el listado no está en el HTML inicial: se carga con JavaScript. Necesita navegador.
- **Castilla-La Mancha, Galicia.** Las URL CSV del catálogo no entregaron CSV (portada HTML y HTML de 42 KB respectivamente). Bloqueada y sin comprobar.

## 5. Cómo llevarlo a la ficha unificada de cazaleads

Ficha unificada mínima (campos de salida del conector, todos opcionales salvo `nombre`, `fuente` y `id_fuente`):

```
nombre, razon_social, nif, direccion, cp, municipio, provincia, ccaa, lat, lon,
telefono_1, telefono_2, email, web, sector_cnae_o_clave, subtipo,
fuente, id_fuente, url_fuente, licencia, fecha_dato, fecha_captura,
es_persona_fisica (bool), contacto_publicado (bool), notas
```

Mapeo (el nombre de columna origen va a la derecha):

| Origen | nombre | nif | dirección | teléfono | email | web | sector / subtipo |
|---|---|---|---|---|---|---|---|
| Cataluña `qcrr-stew` | `titular` | `document` | `adreca_agrupada` | `telefon_fix`, `telefon_mobil` | n/a | `adreca_web` | columnas Sí/No (`gas`, `ascensors`…) |
| Cataluña `p28j-xe65` | `establiment` | n/a | `adre_a` | `tel_fon` | n/a | `web` | `sector`, `ccae` |
| CyL turismo | `nombre` | n/a | `direccion` | `telefono_1..3` | `email` | `web` | `establecimiento`, `tipo` |
| CyL comercial | `nombre_comercial` | n/a | `direccion` | `telefono`, `movil` | `email` | `web` | `sector_comercial`, `c_n_a_e` |
| Madrid educativos | `CENTRO` | `NIF_CENTRO` | `DOMICILIO` | `TELEFONO` (descartar «0») | `E_MAIL` | `WEB` | `TIPO_ABRV` |
| RII gas | `Titular/Razón social` | `Documento` sin prefijo `NIF:` | `Dirección` | `Teléfono` | `Correo electrónico` | n/a | «instalador gas» + `Categoría` |
| Aragón 328 | `empresa_razon_social` | `empresa_cif` | `domicilio_social` | `telefono` | n/a | `web` | `denominacion` |

Reglas de fusión:

1. **Clave de cruce:** NIF si existe (normalizado a mayúsculas, sin prefijo ni guiones); si no, `nombre normalizado + cp`. Los registros sin teléfono (Andalucía, Canarias, Valencia VUT) se emparejan por `nombre + municipio` con los resultados de Google Maps o de directorios.
2. **Prioridad de campos:** el teléfono y el email del registro oficial pesan más que el de un directorio, pero la web comprobada manda sobre cualquier otro.
3. **Marcar `contacto_publicado = false`** cuando el valor sea `-`, `0`, `None`, `No se consiente la publicación` o vacío. No los copies como dato.
4. **Canal por cercanía** (lo decide la skill, no esta ficha): sin teléfono y con dirección y coordenadas, visita en la puerta; móvil, WhatsApp o llamada; email solo si es corporativo y de persona jurídica.
5. **Persona física:** `es_persona_fisica = true` si el documento no empieza por letra de sociedad, o el titular tiene formato «Apellidos, Nombre». Por defecto no se importan.

Conector esquemático con la biblioteca estándar (la skill no instala nada):

```python
import json, urllib.parse, urllib.request, time

def socrata(base, dataset, where=None, limit=1000, pausa=1.5):
    off = 0
    while True:
        q = {"$limit": limit, "$offset": off}
        if where: q["$where"] = where
        url = f"{base}/resource/{dataset}.json?" + urllib.parse.urlencode(q)
        req = urllib.request.Request(url, headers={"User-Agent": "cazaleads/0.1"})
        filas = json.load(urllib.request.urlopen(req, timeout=40))
        if not filas: return
        yield from filas
        off += limit; time.sleep(pausa)

def ods(base, dataset, where=None, pausa=1.5):  # Opendatasoft: máx 100 por página
    off = 0
    while off < 10000:
        q = {"limit": 100, "offset": off}
        if where: q["where"] = where
        url = f"{base}/catalog/datasets/{dataset}/records?" + urllib.parse.urlencode(q)
        d = json.load(urllib.request.urlopen(url, timeout=40))
        if not d["results"]: return
        yield from d["results"]
        off += 100; time.sleep(pausa)
```

## 6. Recomendación

**Entran como conector en código** (API estable, sin clave, contacto real):

1. **Socrata de Cataluña** (`qcrr-stew`, `p28j-xe65`, `67jd-4x4g`, `8gmd-gz7i`, más el catálogo para descubrir otros). Un solo conector genérico `socrata(base, dataset, where)` vale también para otros portales Socrata.
2. **Opendatasoft de Castilla y León** (turismo, establecimientos comerciales, centros sanitarios). El mismo conector `ods()` sirve para cualquier portal Opendatasoft.
3. **CKAN genérico** (`datastore_search` con `filters`): Madrid centros educativos, Navarra, Valencia, Andalucía (catálogo). Un conector CKAN cubre decenas de portales, entre ellos los de las fichas previas.
4. **Descarga de ficheros fijos** (RII instaladores de gas, Aragón resource 328, AESAN): conector de «descargar, leer y cachear» con `zipfile` y `csv`. Son listados completos, no consultas; se cachean por fecha.

**Entran como receta con navegador** (sin automatizar en masa, con paginación y pausa):

- ROLECE (formulario con VIEWSTATE), REGCESS, registro estatal de centros docentes, IFEMA y catálogos de ferias, buscadores de colegios profesionales una vez localizados.

**Se descartan** como fuente de contacto: REGA y REMA nacionales (no públicos); registros de turismo que publican sin contacto como única fuente (Andalucía, Canarias, Navarra, Cataluña, Madrid), que se conservan solo como **censo** para decidir visitas y cruzar; VUT en general por ser viviendas de particulares; Castilla-La Mancha y Galicia hasta que sus enlaces vuelvan a entregar CSV.

**Siguiente nivel de pruebas pendiente** (sin comprobar, en este orden): Euskadi (`opendata.euskadi.eus`), Extremadura, Murcia, Baleares, Galicia (descarga real), directorio de centros docentes de Andalucía (columnas), `nwff-vvyw` (centros de tacógrafo en Cataluña), `jkpt-i8eh` (operadores de vegetales), licencias de obra de Madrid y Barcelona, ICEX/Cámaras, Fira Barcelona, COF y colegios de administradores de fincas.

## 7. Trampas

- **RGPD y personas físicas.** Instaladores autónomos (RII, Aragón, Cataluña), titulares de farmacias, explotaciones ganaderas y centros sanitarios con nombre de persona. La reutilización de la información pública no quita la obligación de legitimar el uso del dato personal. Por defecto: filtrar a personas jurídicas para el contacto activo y no guardar datos de personas físicas que no hacen falta. Para email y llamadas en frío aplica además la ficha `fuentes-legal-por-canal.md`.
- **Falsos vacíos.** `-` (Andalucía), `0` (Madrid educativos en baja), `None` como cadena (Valencia), `No se consiente la publicación` (Navarra). Normalizar antes de contar «con teléfono».
- **Estado ALTA/BAJA.** Madrid educativos, Cataluña turismo y talleres, Valencia hoteles incluyen bajas. Filtrar siempre.
- **Cabeceras y codificación.** RII: cabeceras con tabuladores, CSV declarado UTF-8 con caracteres rotos, xlsx sin `sharedStrings.xml`. Andalucía: CSV con filas de 72 y de 92 campos mezcladas.
- **Límites de paginación.** Opendatasoft: 100 filas por página y 10.000 de profundidad. Socrata: `$limit` y `$offset` sin token, rendimiento menor. CKAN: `datastore_search_sql` falló con agregados en Madrid.
- **Enlaces que cambian.** AESAN (`dam/jcr:` con identificador), CLM y Galicia (devuelven HTML). El conector debe validar el `Content-Type` y el primer byte antes de parsear.
- **Datos viejos.** El RII (gas y divisiones) es una foto de 2023-08-31. Los datos de contacto de 2023 pueden estar caducados: avisarlo en la ficha con `fecha_dato`.
- **Licencias heterogéneas.** Cataluña declara «See Terms of Use» (se rige por las condiciones del portal); CyL turismo, Navarra, Madrid, Valencia y Andalucía, CC BY (atribución obligatoria; incluir `licencia` y `url_fuente` en cada ficha). El resto: sin comprobar.
- **Fusión engañosa.** Un mismo establecimiento puede estar en varios registros (turismo, comercial, sanitario). Sin NIF, fusionar por nombre y CP da falsos duplicados; mejor marcar «posible duplicado» que fusionar.
- **Entorno de pruebas.** TLS: `registrodelicitadores.gob.es` falló con el almacén de certificados local; no se desactivó la verificación.
- **Sin envío.** Nada de esta ficha envía mensajes: los conectores solo leen y la skill deja el contacto en la ficha para que decida la persona.
