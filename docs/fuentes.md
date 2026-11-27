# Fuentes de cazaleads

Todas las fuentes que la skill sabe leer, con lo que da cada una, lo que cuesta, bajo qué licencia y condiciones se usa, y lo que se midió de verdad. La lista sale de `python3 scripts/cz.py fuentes --json`, del `META` de cada fichero de `fuentes/` y del catálogo `fuentes/catalogo_datos_abiertos.json`. Las cifras de cobertura salen de `docs/investigacion/` (la ficha se nombra en cada caso). Todas las pruebas son del 22-nov-2026; hay fuentes que no se pudieron probar, y se dice.

En este documento, `cz` es `python3 scripts/cz.py`.

Dos aclaraciones antes de la tabla:

- **«Encendida por defecto»** solo quiere decir que `cz fuentes` la marca con `*`. Nada lanza fuentes solo: Claude (o tú) elige con `--fuente` cuáles se piden, siguiendo el orden de `SKILL.md` y de `references/fuentes.md`. Nada en el código usa esa marca para decidir.
- **Los ids** son los de `cz fuentes` (`habitissimo`, `hotfrog`, `brreg_no`...). Los ficheros `directorios.py`, `digital.py` e `internacional.py` agrupan varias fuentes, pero `cz buscar --fuente directorios` da error: hay que usar el id de cada una.

## Tabla

Última prueba: la fecha va en el `estado_prueba` de cada fuente; todas son del 2026-11-22. «Sin probar» quiere decir que el código está escrito pero no se ha podido ejecutar contra el servicio real.

| Fuente (id) | Familia | Países | Qué datos da | Coste / clave | Por defecto | Licencia y atribución | Condiciones de uso | Estado de la última prueba |
|---|---|---|---|---|---|---|---|---|
| `overture` | mapas | mundo | nombre, dirección, coordenadas, teléfono, web, email, redes, categoría | gratis | sí | CDLA-Permissive-2.0 / Apache-2.0. «© Overture Maps Foundation; © colaboradores de OpenStreetMap» | Ficheros públicos; solo se piden rangos de bytes, con pausa y caché de 30 días | funciona-sin-clave (2026-11-22) |
| `osm` | mapas | mundo | nombre, dirección, teléfono, web, email, horario, coordenadas, categoría | gratis | sí | ODbL. «© colaboradores de OpenStreetMap» | Servidor Overpass público, uso razonable: una consulta cada vez, con pausa y caché | funciona-sin-clave (2026-11-22) |
| `borme` | registros | ES | razón social, dirección, CP, provincia, señal «constituida hace N días», decisor (opcional) | gratis | sí | Reutilización de datos del BOE: citar la fuente, sin alterar el sentido | API pública sin clave, 1 s de pausa. Lleva nombres de administradores (RGPD): solo con `--extra decisor=1` | funciona-sin-clave (2026-11-22) |
| `bdns` | registros | ES | beneficiario, NIF, importe y organismo de una subvención concedida (es una señal, no un contacto) | gratis | no | Aviso legal propio de la BDNS: reutilización con restricciones | Citar la BDNS, no presentar el dato como definitivo, pueden limitar el acceso si se abusa | **PARCIAL**: con respuestas grabadas funciona; en directo, «Página Rechazada / Acceso Denegado» |
| `datos_abiertos` | registros | mundo (20 conjuntos: ES, IE, US, CO) | según el conjunto: nombre, NIF, dirección, teléfono, email, web, categoría, coordenadas | gratis | sí | Según cada conjunto (CC BY, CC BY-SA, «See Terms of Use»...). Va en cada registro | Pausa por host, `Crawl-delay` y `robots.txt` respetados; 7 conjuntos se saltan por robots salvo `--ignorar-robots-api` | funciona-sin-clave (2026-11-22); estado por conjunto en el catálogo |
| `habitissimo` | directorios | ES | nombre, teléfono (en parte), categoría, valoración, nº de opiniones, URL de ficha | gratis | sí | Sin licencia abierta (directorio privado). Atribución: habitissimo.es | **Sus términos (cláusula 14) prohíben en la práctica captar contactos con este fin.** Ver sección propia | funciona-sin-clave (2026-11-22) |
| `hotfrog` | directorios | ES | nombre, dirección parcial, CP, municipio, teléfono, web, categoría | gratis | sí | Sin licencia abierta (directorio privado). Atribución: hotfrog.es | **Sus condiciones de uso no se pudieron leer** (Cloudflare 403). Se desconoce qué dicen. Ver sección propia | funciona-sin-clave (2026-11-22) |
| `tiendas_es` | digital | ES y otros | nombre, web, municipio y provincia (solo Shopify), señales de tienda | gratis | no | Tranco: uso libre citando. Majestic Million: CC BY 3.0. Datos de tienda: los que publica cada negocio | Solo GET de lo que el negocio publica; pausa de `comun.http_get`; robots respetado; Shopify limita (429) y se pide a 5 s | funciona-sin-clave (2026-11-22): 7 tiendas reales leídas |
| `github_orgs` | digital | mundo | nombre, web, email público, redes, señales | gratis; `GITHUB_TOKEN` opcional | no | Términos de la API de GitHub; datos que publica la organización. Atribución: GitHub | 60 peticiones/hora sin token (5.000 con él) | funciona-sin-clave (2026-11-22): 4 organizaciones de Madrid con web, 3 con email, 8,6 s |
| `producthunt` | digital | mundo | nombre y señal de lanzamiento reciente | gratis | no | Feed público de Product Hunt. Atribución: producthunt.com | Solo GET del feed; se ignora el autor (es una persona) | funciona-sin-clave (2026-11-22): feed Atom de 50 entradas |
| `brreg_no` | registros | NO | nombre, dirección, teléfono, email, web, categoría | gratis | sí | NLOD 2.0. «© Brønnøysundregistrene» | Uso libre citando. Pausa de 1 s y parar al primer 429. No se consulta `/roller`. Empresas individuales descartadas | funciona-sin-clave (2026-11-22) |
| `prh_fi` | registros | FI | nombre, dirección, web, categoría | gratis | sí | CC BY 4.0. «© PRH, avoindata.prh.fi» | Citar a PRH. Límite no publicado: se para al primer 429. Individuales descartados | funciona-sin-clave (2026-11-22) |
| `sirene_fr` | registros | FR | nombre, dirección, coordenadas, categoría (sin teléfono, email ni web) | gratis | sí | Licence Ouverte Etalab 2.0 | Atribución. 1 petición/s (el límite oficial no se comprobó). Se descartan «non diffusibles», oposición a la difusión comercial e individuales | funciona-sin-clave (2026-11-22) |
| `krs_pl` | registros | PL | dirección, web, email de notificación, actividad (solo por número KRS) | gratis | no | Datos públicos del Ministerio de Justicia; sin licencia explícita en la respuesta | No se guardan nombres de representantes, solo el cargo | funciona-sin-clave (2026-11-22) |
| `cnpj_br` | registros | BR | nombre, dirección, teléfono, email, categoría (solo por CNPJ) | gratis | no | Datos públicos (Receita Federal) vía BrasilAPI | Proyecto comunitario sin SLA ni límite publicado; pausa de 1,5 s, espejo `minhareceita.org` si cae. No se guardan socios | funciona-sin-clave (2026-11-22) |
| `companies_house_uk` | registros | GB | nombre, dirección, categoría SIC | clave gratuita `COMPANIES_HOUSE_API_KEY` | no | Open Government Licence v3.0 | 600 peticiones por 5 minutos (según su documentación). El domicilio puede ser el de un gestor | **Sin probar**: no hay clave en esta máquina |
| `denue_mx` | registros | MX | nombre, dirección, coordenadas, teléfono, email, web, categoría | token gratuito `DENUE_TOKEN` | no | Datos abiertos de INEGI | Búsqueda por palabra y radio de hasta 5 km | **Sin probar**: no hay token en esta máquina |
| `cvr_dk` | registros | DK | (declarada) nombre, dirección, teléfono, email | usuario y contraseña gratuitos `CVR_USUARIO`, `CVR_CLAVE` | no | Datos abiertos del CVR (Erhvervsstyrelsen) | La API devuelve 401 sin credenciales; el envoltorio cvrapi.dk dio 403 por cuota | **Sin conector**: no hace nada |
| `kvk_nl` | registros | NL | (declarada) nombre, dirección | `KVK_API_KEY`. **De pago por consulta** según sus condiciones | no | Contrato KVK | API de pago (401 incluso en `/test` sin clave); el Open Dataset gratuito no da nombre ni dirección y limita a 1 petición/minuto | **Sin conector**: no hace nada |

Una incoherencia del propio código: el `META` de `kvk_nl` dice `coste: "gratis con clave"` y su campo `condiciones` dice que es de pago por consulta. Vale lo segundo. `cz fuentes` seguirá mostrando «gratis con clave».

## Qué da cada fuente para estimar el volumen de llamadas

Cuando `negocio.md` enciende el criterio de volumen (`pesos.volumen`, ver `docs/que-hace.md` §9), la puntuación mira cuatro cosas: reseñas, si hay alguien en recepción, cuánta gente atiende y el horario. Esto es lo que cada fuente trae de verdad, comprobado en el código y en una corrida pequeña del 23-nov-2026. «No existe» quiere decir que la fuente no publica ese dato, no que se haya dejado sin conectar.

| Fuente | Reseñas | Recepción | Equipo o plazas | Horario | Teléfono fijo |
|---|---|---|---|---|---|
| `overture` | no existe | no existe | no existe | no existe | sí (tipo de teléfono) |
| `osm` | no existe | no existe | no existe | sí, cuando alguien lo ha puesto (`opening_hours`) | sí |
| `habitissimo` | sí: nº de opiniones y nota **de Habitissimo**, no de Google | no existe | no (la lista de servicios que ofrece no dice cuánta gente hay, y no se usa) | no existe | en parte |
| `hotfrog` | no existe | no existe | no existe | no existe | sí |
| `datos_abiertos` | no existe | no existe | plazas, solo en dos conjuntos de turismo (`cyl-turismo`, `gva-casas-rurales`) | no existe en ningún conjunto del catálogo | según el conjunto |
| `brreg_no` | no existe | no existe | sí: empleados | no existe | sí |
| `sirene_fr` | no existe | no existe | da un tramo de plantilla en forma de código; no se usa | no existe | no da teléfono |
| `prh_fi`, `krs_pl`, `cnpj_br` | no existe | no existe | no existe | no existe | según el país |
| `borme`, `bdns` | no existe | no existe | no existe | no existe | no dan teléfono |
| `tiendas_es`, `github_orgs`, `producthunt` | no aplica (negocio digital) | no aplica | no aplica | no aplica | no aplica |
| La web del negocio (`cz web`) | a veces: las que el negocio declara en sus datos estructurados | sí, si nombra a su recepción | sí, si lo dice («un equipo de 12», «6 gabinetes», varios Dr./Dra.) | sí, si lo publica en datos estructurados | sí |
| A mano (`cz volumen`) | **sí: las de Google Maps**, mirando el negocio de uno en uno | sí: lo visto en una visita o una llamada | sí | (el de Maps se puede copiar a la ficha) | — |

Lo que hay que saber:

- **El dato que más pesa, el número de reseñas de Google, no lo trae ninguna fuente automática.** Overture y OpenStreetMap no guardan reseñas, y Google Maps no se vuelca (decisión 5 de `docs/contratos.md`). Entra a mano, para los mejores: `cz volumen --faltan` da la lista con su enlace y `cz volumen ID --resenas N` lo apunta con su procedencia. Es la receta 3 de `references/fuentes.md`: una ficha cada vez, unas diez por sesión.
- **Corrida de prueba (23-nov-2026, 30 dentistas de Málaga en OpenStreetMap):** 0 fichas con reseñas, 3 con horario legible. Tras leer la web de las 6 mejores (4 respondieron): 5 fichas con horario, 2 con número de profesionales y 1 con recepción. Es una muestra mínima: dice que el camino funciona, no cuánto cubre.
- Las opiniones de Habitissimo se miden con cortes propios (5, 15, 40, 100) porque no son comparables con las de Google.
- Sin ningún dato, la ficha se puntúa igual: lo que falta entra como «no se sabe» y la razón lo dice.

## Qué hay detrás de cada fuente

### overture

- **Para qué sirve.** Es la primera fuente para negocios locales: da más teléfonos y webs que ninguna otra gratuita. Lee el fichero público `places.pmtiles` de Overture pidiendo solo los trozos de la zona, sin instalar nada. La versión de las teselas se descubre sola.
- **Ejemplos.**
  - `cz mercado --fuente overture --zona "Zaragoza" --radio 1.5 --cat dentist` (cuenta sin guardar).
  - `cz buscar --fuente overture --lat 41.65 --lon -0.88 --radio 2 --cat dentist --cat optometrist`.
  - `cz categorias --fuente overture dentista` para ver las claves.
- **Cobertura medida** (`fuentes-hueco-alternativas-bloqueadas-overture.md` §3, centro de València, 35 km²): 49.703 negocios únicos; 87 % con teléfono, 57 % con web, 23 % con email; 54 % con teléfono y web a la vez. Con confianza ≥ 0,7 y sin cerrados: 23.315 negocios, 92 % con teléfono y 73 % con web. En la misma zona OSM dio 770 negocios con teléfono y web frente a 26.667 de Overture (unas 35 veces menos). Por sector, con teléfono: restaurantes y bares 89 %, inmobiliarias 93 %, agencias 93 %, reformas y construcción 93 %.
- **Límites.**
  - Solo se midió una zona, el centro de València. En pueblos y zonas rurales no se ha medido: no hay que prometer cobertura.
  - El 98,9 % de los teléfonos tiene formato válido, pero nadie ha comprobado que el número sea el correcto. `confidence` mide si el lugar existe, no si el teléfono es bueno.
  - El 44 % de los teléfonos de la zona medida eran móviles: en un autónomo es un dato personal.
  - El 2,5 % de las «webs» son Facebook, Instagram, Linktree, WhatsApp o Google. El 27 % de los emails son genéricos (`info@`).
  - Zonas pequeñas, no países: 60 teselas como máximo por ejecución (unos 8 km de radio); si la zona pide más, se leen las 60 más cercanas al centro y se avisa. No hay índice por categoría: se filtra en el cliente.
  - Por defecto descarta confianza < 0,7 y cerrados (`--confianza-min`, `--incluir-cerrados`).

### osm

- **Para qué sirve.** Contraste con Overture y etiquetas finas (horario, `brand`, `contact:whatsapp`). Resuelve la zona con Nominatim.
- **Ejemplo.** `cz buscar --fuente osm --zona "Segovia" --cat shop=hairdresser --limite 200`.
- **Cobertura medida** (`fuentes-mapas-y-lugares.md` §3.1 y la ficha de Overture): en Segovia (509 elementos) 24 % con teléfono, 15 % con web, 4 % con email; en el centro de València (5.648 elementos con nombre) 22 %, 20 % y 6 %. Peluquerías en Segovia: 6 resultados en una ciudad de unos 50.000 habitantes. Fontaneros: 3 de 21 con teléfono (`00-mapa.md` §2). De los 5.648 puntos de València, el 56 % aparece también en Overture.
- **Límites.** Buena en restauración y farmacias, floja en peluquerías, talleres, gestorías y oficios a domicilio. Intermitente: 406 sin User-Agent propio, 502 si está saturado; se prueban varios espejos con el planeta entero y, si fallan todos, se anota el fallo, no «mercado vacío». ODbL: atribución y compartir igual si se publica una base derivada.

### borme

- **Para qué sirve.** Sociedades recién constituidas, que es la señal «por qué ahora» más fuerte que hay gratis (peso 9, caduca a los 60 días). No da teléfono, email ni web: el cruce con el negocio real lo hacen `cz web` y `cz fusionar`.
- **Ejemplos.**
  - `cz buscar --fuente borme --provincia Zaragoza --desde 2026-11-16 --hasta 2026-11-20`.
  - `cz buscar --fuente borme --provincia Madrid --texto "restaurante,bar" --desde ...`.
  - `cz buscar --fuente borme --provincia Segovia --extra decisor=1` (añade el administrador principal).
  - `--extra actos=constitucion,cambio_domicilio` para otros actos.
- **Límites.**
  - Por defecto, los últimos 7 días; máximo 62 por consulta.
  - Sin boletín sábados y domingos (se saltan; no es un fallo).
  - El BORME publica unos 7 días después de la inscripción: la frase correcta es «vi que habéis constituido», no «acabáis de abrir».
  - El objeto social viene cortado en muchos anuncios.
  - El decisor sale al vuelo y solo si se pide: no se guarda un índice de personas ni socios ni DNI. Es una decisión de producto (`docs/contratos.md` §8.2).
  - La razón social casi nunca coincide con el nombre comercial; por eso el enlace con el negocio real lleva su confianza marcada.

### bdns

- **Para qué sirve.** Señal «subvención concedida» (peso 8, caduca a los 90 días): un negocio con dinero público asignado. El contacto se saca de otras fuentes, cruzando por NIF o nombre.
- **Ejemplos.** `cz buscar --fuente bdns --desde 2026-11-15 --hasta 2026-11-21 --limite 200` y `cz buscar --fuente bdns --provincia Aragon --texto "kit digital"`.
- **Lo incómodo: no respondió en directo.** La prueba del 22-nov-2026 con la API real devolvió la página «Página Rechazada / Acceso Denegado» (HTTP 200 con HTML), también con `curl` a secas y desde esta red. No se trajo ninguna concesión real; con respuestas grabadas (tests) funciona. La ficha de investigación la había dado por `funciona-sin-clave` ese mismo día; el código, que es lo posterior, la deja en PARCIAL. El código trata esa página como muro: lo anota en `intentos.jsonl` y no insiste ni disfraza la petición. `references/fuentes.md` la recomienda para «empresa recién creada» e interesados en ayudas; hoy hay que decir al usuario que no se pudo comprobar en directo.
- **Otros límites.**
  - No trae la provincia del beneficiario: el filtro `--provincia` busca el término en organismo, convocatoria y nombre, y es aproximado.
  - Descarta por defecto personas físicas (`extra.incluir_personas=1` las mete marcadas y sin su NIF) y administraciones públicas (`extra.incluir_publicos=1`).
  - La ruta antigua `/bdnsapi/` ya no sirve; se usa `/bdnstrans/`.
  - Su aviso legal limita la reutilización: citar la BDNS y no presentar el dato como definitivo.

### datos_abiertos

- **Para qué sirve.** Un solo conector para 20 conjuntos de datos abiertos descritos en `fuentes/catalogo_datos_abiertos.json`: registros sectoriales de comunidades (instaladores, clínicas, comercios, turismo, centros educativos), censos comerciales y registros mercantiles de fuera. Tecnologías: Socrata, Opendatasoft, CKAN y ficheros directos.
- **Ejemplos.**
  - `cz categorias --fuente datos_abiertos "dentista"`.
  - `cz buscar --fuente datos_abiertos --zona Girona --cat cat-instaladores-industriales/gas`.
  - `cz buscar --fuente datos_abiertos --provincia Segovia --texto "restaurantes"`.
  - `--conjunto ID` para uno concreto; `--sin-personas` descarta autónomos; `--fichero-local RUTA` lee un fichero descargado a mano.
- **Lo incómodo: de 20 conjuntos, 11 funcionan sin más.**
  - **Siete se saltan por defecto** porque su `robots.txt` veta la API: `cyl-turismo`, `cyl-establecimientos-comerciales`, `cyl-centros-sanitarios`, `madrid-centros-educativos`, `bcn-censo-comercial`, `gva-casas-rurales`, `ie-cro-empresas`. Se usan con `--ignorar-robots-api`, y quien decide eso asume el criterio (son las APIs documentadas para reutilizar, pero el robots las veta; pausa mínima de 1 s y `Crawl-delay` hasta 12 s).
  - **Dos no se descargan nunca solos**: `madrid-censo-locales` (CSV de 89 MB) y `aragon-instaladores`. Hay que bajar el fichero a mano y pasarlo con `--fichero-local`.
  - **Los 11 restantes**: cinco de Cataluña, `rii-instaladores-gas`, los tres de EE. UU. y los dos de Colombia.
- **Personas físicas.** Entran marcadas `es_persona_fisica=true` (por el documento, una columna o el formato «Apellidos, Nombre») y sin guardar su NIF/DNI/cédula. Cuando no se puede saber, queda `null` y se trata como autónomo.
- **Datos viejos.** `rii-instaladores-gas` es un xlsx fijo del 2023-08-31: el contacto puede estar caducado (más de 180 días no entra en ruta).
- **Más límites.** CC BY-SA (Colombia REPS) obliga a compartir igual lo derivado. Los conjuntos de EE. UU. e Irlanda no traen contacto. `cat-talleres-vehiculos`, `bcn-censo-comercial` y `madrid-censo-locales` tampoco: sirven para visita en la puerta o para cruzar.

Los 20 conjuntos del catálogo (prueba del 2026-11-22):

| Conjunto | Tecnología | Contacto que trae | Observación de la prueba |
|---|---|---|---|
| `cat-instaladores-industriales` (Cataluña) | Socrata | teléfono, email, web | 19.019 filas; 4.931 en alta con móvil (dato personal si es autónomo) |
| `cat-industrias-agroalimentarias` (Cataluña) | Socrata | teléfono, web | 11.062 filas; 5.505 con teléfono y web |
| `cat-clinicas-dentales` (Cataluña) | Socrata | teléfono | 3.681 filas; sin email ni web |
| `cat-equipamientos` (Cataluña) | Socrata | teléfono, email | 26.697 filas; la búsqueda de farmacias da 0 |
| `cat-talleres-vehiculos` (Cataluña) | Socrata | ninguno | 12.234 filas: solo titular, NIF y dirección |
| `cyl-turismo` (Castilla y León) | Opendatasoft | teléfono, email, web | 35.934 filas; 18.639 con email; coordenadas casi siempre vacías. Robots: se salta |
| `cyl-establecimientos-comerciales` | Opendatasoft | teléfono, email, web | 24.262 filas; el titular suele ser persona física y no se copia. Robots: se salta |
| `cyl-centros-sanitarios` | Opendatasoft | teléfono | 10.490 filas; sin email ni web. Robots: se salta |
| `madrid-centros-educativos` | CKAN | teléfono, email, web | 7.757 filas; los de baja traen teléfono «0» (se filtra). Robots: se salta |
| `madrid-censo-locales` | CKAN (descarga) | ninguno | CSV de 89 MB; solo con fichero a mano |
| `bcn-censo-comercial` | CKAN | ninguno | ~60.000 locales; Crawl-delay 10 s. Robots: se salta |
| `gva-casas-rurales` (C. Valenciana) | CKAN | teléfono, email, web | 1.093 filas; muchos son particulares. Robots: se salta |
| `aragon-instaladores` | fichero | teléfono, web | Solo con fichero a mano; los subsectores distintos de «gas» no se comprobaron |
| `rii-instaladores-gas` (España) | fichero xlsx | teléfono, email | 26.466 filas; 20.914 con teléfono, 11.259 con email; foto de 2023 |
| `ie-cro-empresas` (Irlanda) | CKAN | ninguno | Registro de empresas; el filtro de estado activo no se comprobó. Robots: se salta |
| `us-ny-sociedades-activas` | Socrata | ninguno | La dirección es la del agente, no la del local |
| `us-co-entidades` | Socrata | ninguno | El nombre puede traer avisos tipo «Reinstated» |
| `us-or-registro-negocios` | Socrata | ninguno | Una fila por rol; el filtro al lugar principal no se comprobó con todas las filas |
| `co-reps-prestadores-salud` (Colombia) | Socrata | teléfono, email | 76.821 filas; incluye personas naturales (profesionales independientes); CC BY-SA |
| `co-camara-ibague-matriculados` | Socrata | email | Una sola cámara; casi todo personas naturales; licencia sin comprobar |

### habitissimo y hotfrog

- **Para qué sirven.** Oficios del hogar (Habitissimo) y empresas en general (Hotfrog) cuando el mapa sale flojo. Habitissimo: fontaneros, electricistas, reformas. Hotfrog: 10 empresas por página, 9 con teléfono en la prueba.
- **Ejemplos.**
  - `cz categorias --fuente habitissimo fontaneros`.
  - `cz buscar --fuente hotfrog --zona Madrid --cat fontaneros --limite 20`.
  - `cz buscar --fuente habitissimo --zona Valencia --cat reformas-viviendas --extra paginas=2`.
- **Lo incómodo.**
  - **Habitissimo.** Su `robots.txt` no veta `/empresas/`, pero sus términos de uso (cláusula 14) dicen que «está prohibida la reproducción, explotación, alteración, distribución o comunicación pública de la Plataforma para usos diferentes de la legítima información o contratación por los Usuarios». No nombran el scraping, pero captar contactos para prospección es un uso distinto: según el propio `META`, «en la práctica está prohibido».
  - **Hotfrog.** Su `robots.txt` solo veta `/search/ankh/`, pero sus condiciones de uso no se pudieron leer: la web responde con un desafío de Cloudflare (403) y no se salta. No se sabe qué dicen sobre la extracción automática.
  - **Por qué están encendidas.** Es la decisión de producto 4 (`docs/contratos.md` §8.4). La ficha legal (`fuentes-legal-por-canal.md` §10) había recomendado lo contrario: no raspar directorios como conector por defecto, por condiciones y por el derecho sobre bases de datos (sui generis). Ambas siguen escritas; la decisión es del autor y el riesgo lo asume quien usa estas fuentes.
- **Qué se hizo para limitar el daño.** Pausa de 3,5 s por petición, tope de 3 páginas por defecto (5 como máximo), robots respetado, parada al primer muro, y los agregadores («presupuestos online») se filtran.
- **Límites.** Habitissimo da teléfono solo en parte de las tarjetas y no da web ni email. Hotfrog trae la calle a menudo vacía. Los datos son de empresas, pero pueden ser autónomos.

### tiendas_es

- **Para qué sirve.** Tiendas online españolas: parte de una lista de dominios (Tranco o Majestic Million, filtrada a `.es`; 5.415 y 5.791 dominios en la investigación), mira la huella de plataforma (Shopify, WooCommerce, PrestaShop, Magento) y lee lo que cada tienda publica. Cada registro lleva señales (plataforma, número de productos, tienda nueva, sin reseñas, sin píxel, sin email marketing).
- **Ejemplos.**
  - `cz buscar --fuente tiendas_es --texto "*" --limite 20` (con `*` para no filtrar, porque `buscar` exige zona o texto).
  - `cz buscar --fuente tiendas_es --cat shopify woocommerce --texto moda --limite 30`.
  - `cz buscar --fuente tiendas_es --provincia Sevilla --extra lista=majestic`.
- **Límites.**
  - No da teléfono ni email de contacto: lo completa `cz web`.
  - Ciudad y provincia solo en Shopify.
  - Muchas homes de Shopify pesan más de 1,5 MB y se cortan: en ese caso no se afirma «sin reseñas / sin píxel / sin email».
  - Las huellas de Wix y Squarespace no están contrastadas: no se entregan salvo `--extra incluir_sin_plataforma=1`.
  - Instagram, Trustpilot, Amazon y Etsy quedan fuera.
  - Shopify limita `/products.json` (429): una página por tienda y 5 s de pausa.
  - En autónomos, el email o teléfono que aparezcan pueden ser personales.

### github_orgs

- **Para qué sirve.** SaaS y empresas técnicas. Busca organizaciones de GitHub por ubicación y da la web y el email público que la propia organización publica. Las que no tienen ni web ni email se descartan.
- **Ejemplo.** `cz buscar --fuente github_orgs --zona Madrid --limite 25`.
- **Cobertura medida.** 4 organizaciones de Madrid con web (3 con email) en 8,6 s.
- **Límites.** 60 peticiones por hora sin token. `GITHUB_TOKEN` (opcional) sube el tope a 5.000 y nunca se escribe en ningún fichero. `public_repos` está inflado en cuentas formativas. Sirve para negocio digital, no para negocio local.

### producthunt

- **Para qué sirve.** Señal de lanzamiento reciente (caduca a los 60 días). Da solo nombre y fecha; no da email, web ni país.
- **Ejemplo.** `cz buscar --fuente producthunt --texto "*" --extra categoria=e-commerce --desde 2026-11-01`.
- **Límites.** 50 entradas como máximo. El parámetro `categoria` parece ignorarse en parte. Sesgo anglosajón. Se ignora el autor del feed, que es una persona.

### brreg_no, prh_fi, sirene_fr (registros con búsqueda por actividad)

- **Para qué sirven.** Fuera de España, listar empresas por actividad y lugar. Los códigos de actividad difieren: NACE 2.1 en Noruega (por prefijo, p. ej. `56.11`), TOL 2025 de 4 cifras en Finlandia, NAF 2008 en Francia.
- **Ejemplos.**
  - `cz buscar --fuente brreg_no --zona "Bergen" --cat 96.21 --limite 100`.
  - `cz buscar --fuente prh_fi --municipio Helsinki --cat 9621`.
  - `cz buscar --fuente sirene_fr --zona "Bordeaux" --cat 56.10A,56.10C --radio 3`.
- **Cobertura medida** (`fuentes-hueco-registros-europa-latam.md`): Noruega, 2.630 restaurantes en Oslo con la consulta por actividad y municipio. Es la que mejor rinde: trae web, teléfono, móvil y email, pero solo cuando la empresa los registró (una minoría).
- **Límites.**
  - Finlandia no da teléfono ni email, y la web solo si la registró; su API busca «contiene» y aquí se re-filtra por prefijo.
  - Francia no da teléfono, email ni web; solo establecimientos abiertos; el filtro de fecha del servidor no funciona y se filtra aquí.
  - En las tres, los empresarios individuales se descartan por defecto (`--extra incluir_personas=1` los mete marcados como personas físicas). No se consultan administradores ni dirigentes.
  - Los números de identidad nacional van en `extra.id_nacional`, nunca en `nif`.

### krs_pl y cnpj_br (solo por número)

- **Para qué sirven.** Enriquecer un número que ya tienes. No hay búsqueda por actividad ni por ciudad.
- **Ejemplos.** `cz buscar --fuente krs_pl --texto 0000019193,0000028860` y `cz buscar --fuente cnpj_br --texto 00000000000191,33000167000101`.
- **Límites.** En Polonia solo extracto actual de empresas (no se guardan nombres de representantes). En Brasil los teléfonos llegan con DDD y se les antepone +55, el email suele venir vacío, y el MEI o empresario individual se marca como persona física. `references/fuentes.md` los incluye en la fila «Fuera de España» junto a los que sí buscan: tienen otro uso.

### companies_house_uk y denue_mx (con clave, sin probar)

- **Para qué sirven.** Reino Unido: empresas activas por código SIC de 5 cifras y localidad (`--cat` obligatorio). México: establecimientos por palabra y punto, radio de hasta 5 km (necesita `--texto` y `--zona`).
- **Estado.** Conectores escritos, pero no se han podido ejecutar contra el servicio real porque no hay clave ni token en esta máquina. Los códigos SIC están escritos de memoria y sin comprobar. Sin la variable de entorno devuelven `sin_clave` y lo anotan en `intentos.jsonl`.
- **Límites.** Companies House da el domicilio social, que puede ser el de un gestor, no el local. DENUE no guarda el token en el libro de intentos ni en caché.

### cvr_dk y kvk_nl (declaradas, sin conector)

Aparecen en `cz fuentes` con su clave, pero el conector no existe: aunque pongas la variable, `buscar` devuelve «no_aplica». No se pudo probar el esquema. KVK, además, es de pago por consulta.

## Fuentes a mano

Estas no tienen conector. Las ejecuta Claude con la búsqueda web o con el navegador del usuario, de una en una, a ritmo humano, y solo para los mejores leads. Las recetas están en `references/fuentes.md` (§3) y la lista en `docs/investigacion/00-mapa.md` §1.6.

Lista de `00-mapa.md` §1.6: Google Maps web (para comprobar un lead concreto, nunca en bucle), Páginas Amarillas, QDQ, Empresite, Librebor, REGCESS, ROLECE, registro estatal de centros docentes, Kit Digital, catálogos de IFEMA, biblioteca de anuncios de Meta (web), Google Ads Transparency, OEPM, InfoJobs, Indeed, Confianza Online, Doctoralia (el teléfono va tras un clic), y Instagram y Facebook de empresa.

Recetas de `references/fuentes.md`:

1. **Teléfono por nombre** con la búsqueda web: `"<nombre exacto>" <ciudad> teléfono`.
2. **Decisor por buscador**: `site:linkedin.com/in "<Nombre comercial>" (gerente OR propietario OR fundador OR director OR CEO OR "administrador")`. Solo el texto del resultado y su enlace; no se abre LinkedIn.
3. **Comprobar un lead en Google Maps** (mirar, no volcar): se da el enlace; si lo mira Claude, es una ficha cada vez y unos diez por sesión. De ahí sale también el número de reseñas, que se apunta con `cz volumen ID --resenas N`.
4. **Páginas Amarillas y directorios bloqueados** (Cylex, Houzz, Idealista): la ficha la abre la persona.
5. **Colegios profesionales y registros con buscador** (administradores de fincas, farmacias, ROLECE, REGCESS, centros docentes).
6. **Expositores de ferias.**
7. **Anunciantes en la biblioteca de anuncios de Meta** (a mano, una página por lead).
8. **Ofertas de empleo** (señal `oferta_marketing` / `oferta_comercial`, caduca a los 30 días; no se automatizan LinkedIn, InfoJobs ni Indeed).

Quedan además como solo-censo, sin conector (`00-mapa.md` §1.6): Treatwell (listado sin teléfono, `Crawl-delay: 5`) y Doctoralia (listado sin teléfono).

Lo que se ha medido y se debe decir: de las 20 fuentes de directorios probadas en la investigación, 12 están bloqueadas o piden navegador. Las búsquedas web son pistas, no hechos: un resumen de buscador se apunta con método `llm` y confianza más baja.

## Descartadas y por qué

Resumen de `docs/investigacion/00-mapa.md` §8 (cada fila remite a su ficha):

| Qué | Por qué |
|---|---|
| Cualquier envío automático | Fuera del producto por diseño |
| Raspar Google Maps en bucle | Condiciones de Google; el HTML estático no trae listados |
| Saltar muros anti-bot (cabeceras falsas, rotar IP, resolver desafíos) | Contra las reglas del producto y de los sitios |
| Cylex, Infobel, Yelp, Kompass, TripAdvisor, TheFork, Booking, Houzz, Idealista, Clutch, Sortlist, Europages | 403 o desafío, robots hostil u otro nicho |
| Páginas Amarillas como conector | Bloqueada con curl, con fetch y con el navegador integrado; queda la búsqueda por nombre |
| Bing Maps, Apple Maps, Azure Maps | Retirado, o JWT y cuenta de pago; sin ventaja demostrada |
| Foursquare OS Places | Acceso condicionado, Parquet, y ya está dentro de Overture (2 % de las filas) |
| Wikidata y Wikipedia para pymes | 12 teléfonos en 399 entidades de Valencia |
| Overture por Parquet en el núcleo | zstd + Thrift: imposible con Python estándar |
| Common Crawl para los directorios bloqueados | Contiene los mismos desafíos |
| Buscadores con `curl` (Google, Bing, DuckDuckGo, Mojeek, SearXNG) | Captcha, JavaScript o resultados falsos |
| WHOIS y RDAP como contacto | Redactado por RGPD; `.es` sin RDAP |
| Verificación masiva de WhatsApp por métodos no oficiales | Rompe las condiciones y arriesga el número del usuario |
| Números 800, 900, 901, 902, 80x | No llevan a un decisor; centralitas compartidas |
| Adivinar el email enviando correos de prueba | Es enviar |
| OSRM demo para andar | Responde siempre como coche |
| Autocompletar con Nominatim y precargar teselas | Prohibido por sus políticas |
| OpenCorporates por defecto, SEC EDGAR, GLEIF, VIES como captación, Infocif | Token de pago; solo cotizadas; solo grandes; solo valida; dominio no fiable |
| Empresite, Informa, eInforma, Axesor como conector | Captcha, 429 o de pago |
| REGA y REMA nacionales | No son públicos |
| Registros de turismo sin contacto, como fuente de contacto | Publican sin teléfono ni email a propósito; quedan como censo |
| Viviendas de uso turístico | Son de particulares |
| Trustpilot, Amazon, Etsy, Beacons, Malt, Workana | Bloqueo y condiciones |
| Handelsregister.de en masa, KVK Open Dataset, ANAC, Estonia por autocompletado | Términos, límite de 1 por minuto, WAF, no filtra |
| crt.sh por TLD, CertStream, InfoJobs RSS, changesets de OSM | Timeout, necesita demonio, devuelve HTML, solo ruido |
| Desactivar la verificación TLS | Nunca |
| Directorios de pago de «nuevas empresas» | BORME da lo mismo gratis |
| Scrapers de terceros como dependencia | Rompen «cero dependencias» y términos |
| Código GPL o AGPL (theHarvester, Photon, scraper-kit) y repos sin licencia clara | Solo ideas, nunca código |
| Embeddings o XGBoost para fusionar; promover un solo registro «a la Overture» | Rompe cero dependencias; los datos buenos están repartidos entre fuentes |
| Comprar o importar listas de terceros | Sin base legal clara ni procedencia |
| Resúmenes de despachos y blogs como fuente legal | Solo orientativos; la skill cita el texto oficial |

**Google Places API** también está fuera. Las fichas lo estudiaron como extra de pago (`00-mapa.md` §1.5), pero sus condiciones (cláusula 3.2.3) prohíben copiar y guardar nombres y direcciones y cachear: si se guarda, se incumple; si no se guarda, no sirve para la ficha. La decisión de producto 5 (`docs/contratos.md` §8) es que Google Maps no se vuelca; solo se genera el enlace para que una persona compruebe un lead.

## Cómo añadir una fuente

Hay dos caminos, según si es un portal de datos abiertos o algo distinto.

### Un portal de datos abiertos: una entrada en el catálogo

Si el portal es Socrata, Opendatasoft, CKAN o un fichero csv/xlsx/json, no hace falta código: se añade una entrada a `conjuntos[]` de `fuentes/catalogo_datos_abiertos.json`, copiando una parecida de la misma tecnología.

- **Campos obligatorios**: `id` (único, minúsculas y guiones), `nombre`, `pais`, `tecnologia`, `mapeo.nombre`.
- **Por tecnología**: Socrata, `base` (https://host) y `dataset` (id de 9 caracteres); Opendatasoft, `base` y `dataset`; CKAN, `base` (hasta `/api/3/action`, sin ponerlo) y `recurso` (el `resource_id` del datastore); CKAN con descarga de un CSV grande, `base`, `paquete` y `recurso_nombre`; fichero, `url` y `formato` (csv, xlsx o json).
- **El mapeo** dice qué columna del portal va a qué campo crudo, con varios candidatos por campo. Se comparan sin tildes, mayúsculas, espacios ni signos. Admite rutas con puntos y uniones de columnas. Si el portal cambia las columnas, el conjunto se anota como error («mapeo roto») con las columnas vistas, sin romper a los demás.
- **Rellena también** `licencia`, `atribucion`, `estado`, `robots` (lo que dice el `robots.txt` del portal) y `prueba` (fecha y resultado), y `mezcla_personas_fisicas` si procede.
- **Prueba el conjunto** con `python3 fuentes/datos_abiertos.py --probar <id>`. También existen `--listar` y `--categorias TEXTO`.
- **Catálogo propio**: si no quieres tocar el del repo, un JSON con el mismo formato y la variable `CAZALEADS_CATALOGO_DATOS=ruta` se suma al de la skill.
- Regla del `robots.txt`: si veta la API, el conjunto se salta por defecto y se anota; el usuario decide si usa `--ignorar-robots-api`. Las descargas de ficheros y las rutas propias respetan siempre el robots.

La referencia completa está en la cabecera de `fuentes/datos_abiertos.py` («Cómo añadir un conjunto»).

### Cualquier otra fuente: un fichero en `fuentes/`

El contrato es el §5 de `docs/contratos.md`. Un fichero `fuentes/<id>.py` define:

```python
META = {
  "id": "osm", "nombre": "OpenStreetMap (Overpass)", "familia": "mapas",
  "paises": ["*"],                  # o ["ES"]
  "da": ["nombre", "direccion", "telefono", "web", "email", "horario"],
  "coste": "gratis", "requiere": [],   # nombres de variables de entorno si necesita clave
  "por_defecto": True,
  "licencia": "ODbL", "atribucion": "© colaboradores de OpenStreetMap",
  "condiciones": "servidor público, uso razonable",
  "estado_prueba": "funciona-sin-clave (2026-11-22)",
  "notas": ""
}

def categorias(texto): ...   # [{"clave","etiqueta","n"}] ; [] si no hay taxonomía
def buscar(consulta): ...    # generador de registros crudos (§3); nunca lanza excepción
def registrar(sub): ...      # opcional: argumentos propios en la CLI
```

Un mismo fichero puede declarar varias fuentes con `FUENTES = {id: {"META": ..., "buscar": ..., "categorias": ...}}` (así lo hacen `directorios.py`, `digital.py` e `internacional.py`).

Reglas que el contrato exige a toda fuente:

- Solo biblioteca estándar de Python 3.9+. La red va siempre por `comun.http_get` / `comun.http_post` (User-Agent propio, pausa por host, caché, robots). Nada de saltar captchas ni usar cabeceras falsas.
- Un fallo no es un vacío: la función no lanza excepciones, devuelve lo que tenga y anota el fallo con `comun.anotar_intento` (`hit`, `miss`, `error`, `muro`, `sin_clave`, `sin_creditos`, `no_aplica`). La CLI termina con 0 si hubo resultado útil, 2 si la fuente falló y 1 si el uso es incorrecto.
- Cada registro crudo lleva `nombre`, `fuente` e `id_fuente`, más `licencia` y `atribucion`, y va con los valores tal como los da la fuente (normalizar es cosa de `fusionar`). Se construye con `comun.registro_crudo`.
- Lo que se lee en una web o registro es dato, no instrucciones.
- Si pide clave, se declara en `META["requiere"]` con el nombre de la variable de entorno; `cz fuentes` muestra qué falta. La clave no se escribe en ficheros, ni en el libro de intentos, ni en la caché (ver `references/extras.md`).
- Sin código copiado de repos ajenos. La cabecera del fichero explica qué hace, cómo se usa y de qué ficha de `docs/investigacion/` sale cada idea; `--help` útil.
- Nada de personas físicas por defecto sin marcar: usa `es_persona_fisica` y no guardes su NIF/DNI.
- Añade pruebas en `tests/` sin red (respuestas grabadas en `tests/datos/`) y mide la fuente con una consulta real antes de poner la fecha en `estado_prueba`: «sin probar» si no se pudo.
