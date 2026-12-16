# La skill por dentro

Este documento recorre cazaleads etapa a etapa: qué entra, qué sale, qué orden la lanza, qué reglas aplica con sus números y qué fichero lo hace. Todos los números salen del código (`scripts/`, `fuentes/`) y de `docs/contratos.md`; donde el código y los documentos no coinciden, se dice.

Convenciones:

- `cz` es `python3 <carpeta de la skill>/scripts/cz.py`. Todas las órdenes aceptan `--json` y `--help`.
- Los datos del usuario viven en `./leads/` de la carpeta donde se trabaja (o en `CAZALEADS_DIR`). Las rutas de abajo son relativas a esa carpeta.
- Casi todos los números son «sin calibrar»: están fijados con criterio razonable, no contrastados con resultados de ventas. Están al principio de cada módulo como datos editables.
- Ninguna etapa envía nada. Ninguna salvo las de búsqueda y verificación de web, DNS y geocodificación usa la red, y todas las peticiones pasan por `comun.http_get`: identificador propio, pausa por servidor (1 s por defecto), caché en disco (7 días por defecto), respeto de `robots.txt`, sin saltar muros ni captchas.

## Cómo fluyen los ficheros

```
 tú (entrevista)
      |
      v
 negocio.md ---------------------------------------------------------+
      |                                                               |
 cz buscar (una vez por fuente)                                       |
      |                                                               |
      v                                                               |
 crudo/<fuente>-<AAAAMMDD-HHMMSS>.jsonl                               |
      |                                                               |
 cz fusionar  <-- exclusion.csv                                       |
      |                                                               |
      +--> dudosas.jsonl  (pares que decide una persona)              |
      v                                                               |
 fichas.jsonl  <-- cz web --> cz verificar --> cz geo <---------------+
      |                    (cada orden reescribe fichas.jsonl        (base, zona,
      |                     y conserva lo que no conoce)              pesos, canales)
      |
      +--> cz puntuar  --> puntuacion, razones, apertura
      +--> cz canal    --> canal, canal_motivo, avisos_legales
      |
      +--> cz pipeline alta --> pipeline.csv  <--- cz pipeline estado / nota / baja
      |                                |                      |
      |                                |                      +--> exclusion.csv
      +--> cz ruta     --> salida/ruta-AAAAMMDD.json y .html
      +--> cz llamadas --> salida/llamadas-AAAA-MM-DD.md y .html
      +--> cz tablero  --> salida/tablero.html
      +--> (Claude)    --> salida/borradores/*.md
      +--> cz exportar --> salida/export-<formato>-<fecha>.csv
      |
      v
 cz check  (lee fichas, pipeline, exclusion, negocio y salida/) --> estado completo | parcial | no evaluado

 cz vigia: busquedas.json + vigia.db --> salida/novedades-<fecha>.md
 intentos.jsonl: lo anotan todas las etapas (qué se probó y con qué resultado)
```

Cada módulo que lee `fichas.jsonl` conserva los campos que no conoce, así que se pueden repetir las órdenes en cualquier orden sin perder lo que escribieron las demás.

## 0. Entrevista

| | |
|---|---|
| Entra | Tus respuestas en la conversación |
| Sale | `negocio.md`: texto para personas y un bloque `json` que lee el código |
| Orden | Ninguna. La hace Claude cuando no existe `negocio.md` (`references/entrevista.md`) |
| Fichero | `references/entrevista.md`, `scripts/comun.py` (`leer_negocio`) |

Reglas:

- Se pregunta una cosa cada vez, o dos o tres si son obvias juntas. Lo que se puede medir no se pregunta.
- `ticket`: hasta unos 300 € es `bajo`, de 300 a 3.000 € `medio`, más de 3.000 € o contrato recurrente grande `alto`.
- Cada «no» a visitar o a llamar quita ese canal de `canales`. `email` y `whatsapp` se dejan: saldrán como borrador marcado, nunca como canal recomendado.
- Valores por defecto del bloque: `pesos` 30/25/25/20 (siempre suman 100), `max_min_andando` 20, `tope_por_marca` 3, `senales_que_importan` `sin_web` y `web_antigua`, `zona.radio_km` 10.
- Se enseña una sola vez el aviso legal en llano de `references/legal.md`.

## 1. Elegir fuentes

| | |
|---|---|
| Entra | `negocio.md` (cliente ideal, país) |
| Sale | La lista de fuentes y las claves de categoría de cada una, que se guardan en `negocio.md` bajo `categorias` |
| Orden | `cz fuentes [--pais ES]` y `cz categorias --fuente F "texto"` |
| Fichero | `scripts/cz.py` y `fuentes/*.py` (cada una declara un `META` y una función `categorias`) |

`cz fuentes` lista el catálogo con su estado de prueba y marca con `*` las que vienen encendidas por defecto, y dice qué variable de entorno falta si una necesita clave. Hay 19 fuentes declaradas en 8 ficheros:

| Familia | Fuentes |
|---|---|
| Mapas | `overture` (principal), `osm` |
| Registros de España | `borme`, `bdns`, `datos_abiertos` (portales de comunidades y ayuntamientos) |
| Directorios | `habitissimo`, `hotfrog` |
| Negocio digital | `tiendas_es`, `github_orgs`, `producthunt` |
| Registros de otros países | `sirene_fr`, `brreg_no`, `prh_fi`, `krs_pl`, `cnpj_br`; con clave `companies_house_uk`, `denue_mx`; declaradas sin conector `cvr_dk`, `kvk_nl` |

Orden por defecto en España: `overture`, `osm`, las de `datos_abiertos` del sector, `borme` si interesan empresas recién creadas, `directorios` si son oficios del hogar o la zona sale floja. Para negocio digital, `digital`. Fuera de España, `internacional` y `datos_abiertos`. La tabla por tipo de cliente está en `references/fuentes.md`.

Quien traduce «clínicas dentales» a la clave de cada fuente es Claude, apoyándose en `categorias()`: toma dos o tres palabras, lee la lista, elige las claves que son el cliente ideal y no las vecinas, y si salen demasiadas mide antes con `cz mercado`.

## 2. Medir el mercado

| | |
|---|---|
| Entra | Una fuente, una zona y una categoría |
| Sale | Solo texto en pantalla: cuántos negocios hay, cobertura de teléfono, web y email, y las categorías más frecuentes. No guarda nada |
| Orden | `cz mercado --fuente F --zona Z --cat C [--radio KM] [--limite N]` |
| Fichero | `scripts/cz.py` |

Reglas:

- El límite por defecto de `mercado` es 2.000 registros; el de `buscar`, 500. Si el recuento llega al límite dice «al menos N» y avisa de que hay más.
- La zona se resuelve con Nominatim (1 petición por segundo, caché de 90 días) y se reutiliza para todas las fuentes.
- Si salen miles, se estrecha la zona o la categoría antes de buscar.

## 3. Buscar

| | |
|---|---|
| Entra | Una fuente, una zona (o `--lat/--lon/--radio`, o `--bbox`), categorías y opciones |
| Sale | `crudo/<fuente>-<AAAAMMDD-HHMMSS>.jsonl` (un registro por negocio, valores tal como los da la fuente) y una línea en `intentos.jsonl` |
| Orden | `cz buscar --fuente F --zona Z --cat C [--radio KM] [--limite N] [--texto T] [--desde D] [--hasta D] [--provincia P] [--extra k=v]` |
| Fichero | `scripts/cz.py` y `fuentes/<fuente>.py` |

Al terminar imprime cuántos negocios guardó, el porcentaje con teléfono, web y email, y la atribución obligatoria de la fuente. Código de salida: 0 con resultado, 2 si la fuente falló, 1 si el uso es incorrecto. Una fuente caída no es «no hay negocios»: queda anotada como `error`, `muro` o `sin_clave`.

Qué aplica cada fuente:

| Fuente | Fichero | Reglas concretas |
|---|---|---|
| `overture` | `fuentes/overture.py` | Lee el fichero público de teselas por rangos de bytes, sin instalar nada. Confianza de existencia mínima 0,7; descarta los marcados como cerrados para siempre; un registro por id. Una tesela mide unos 2 km de lado: tope de 60 teselas por ejecución (unos 8 km de radio); si la zona pide más, lee las 60 más cercanas al centro y avisa. Caché de 30 días. La versión de las teselas se descubre sola. Opciones: `--max-teselas`, `--confianza-min`, `--incluir-cerrados`, `--version-overture` |
| `osm` | `fuentes/osm.py` | Consulta Overpass con una lista de servidores que prueba uno tras otro. Lee `shop, amenity, office, craft, healthcare, tourism, leisure`. Descarta los de oficina pública y los sin nombre. Marca las cadenas (etiqueta `brand`); `--sin-cadenas` las deja fuera. Si todos los servidores fallan, anota el fallo y no devuelve «mercado vacío». Más de 100 tipos de negocio con sinónimos en español |
| `borme` | `fuentes/borme.py` | Sociedades con acto de constitución de una provincia. Por defecto, últimos 7 días; máximo 62 días por consulta; sábados y domingos no hay boletín y se saltan. Pausa de 1 s. No da teléfono, email ni web. Señal `constituida_hace_N_dias` (peso 9, caduca a los 60 días). Otros actos con `--actos` (nombramientos, ceses, cambios de domicilio, objeto o denominación, capital, disolución, extinción, fusión, escisión, transformación, concurso). Con `--decisor 1` añade el administrador principal, al vuelo |
| `bdns` | `fuentes/bdns.py` | Concesiones de subvenciones como señal (`subvencion_concedida`, peso 8, caduca a los 90 días), no como contacto. Descarta por defecto personas físicas y administraciones públicas. Hasta 6 páginas de 500 filas. Si el servidor responde con «Página Rechazada», lo trata como muro y no insiste. El 2026-11-22 respondió así en directo |
| `datos_abiertos` | `fuentes/datos_abiertos.py`, `fuentes/catalogo_datos_abiertos.json` | Un conector para Socrata, Opendatasoft, CKAN y descargas directas. Elige los conjuntos del catálogo que casan con país, comunidad y sector. Hasta 30 páginas por conjunto. Respeta `robots.txt` y el `Crawl-delay`; para los que vetan la descarga automática hay `--fichero-local` con un fichero bajado a mano. `--sin-personas` descarta autónomos |
| `habitissimo`, `hotfrog` | `fuentes/directorios.py` | Tope de 5 páginas y pausa de 3,5 s. Habitissimo solo oficios del hogar y teléfono en parte de las tarjetas; Hotfrog da 10 empresas por página y filtra agregadores. Condiciones leídas el 2026-11-22: ver `META` del fichero |
| `tiendas_es`, `github_orgs`, `producthunt` | `fuentes/digital.py` | Tiendas online a partir de una lista de dominios (Tranco o Majestic), con huella de plataforma y catálogo público; organizaciones de GitHub; lanzamientos de Product Hunt. Solo entra lo que el propio negocio publica. Teléfono, redes y aviso legal los completa `cz web` |
| Registros de otros países | `fuentes/internacional.py` | Noruega, Finlandia y Francia buscan por actividad y lugar; Polonia solo por número KRS y Brasil solo por CNPJ. Empresarios individuales descartados por defecto (`incluir_personas=1` para meterlos, marcados). No se guardan representantes ni socios |

## 4. Fusionar

| | |
|---|---|
| Entra | Todo `crudo/*.jsonl`, `fichas.jsonl` previo, `exclusion.csv`, `dudosas.jsonl` y `negocio.md` |
| Sale | `fichas.jsonl` (una ficha por negocio) y `dudosas.jsonl` (la cola humana) |
| Orden | `cz fusionar [--simular] [--crudo PATRON]` |
| Fichero | `scripts/fusionar.py` |

No usa red. Pasos y números:

1. **Normaliza.** Nombre (parte distintiva, sin formas jurídicas ni palabras de categoría), teléfono a E.164 (las centralitas 90x y 80x no sirven de clave), dominio (las plataformas con subdominio propio y las redes no cuentan como web propia), CIF/NIF/NIE solo si pasa el dígito de control, dirección (tipo de vía, calle y número), geohash de 7 caracteres y un «rubro grueso» (sector amplio).
2. **Bloquea.** Compara solo registros que comparten alguna clave barata: teléfono, dominio, perfil social, CIF, geohash y vecinos, código postal más inicial, calle y número, municipio y nombre, nombre distintivo. Los bloques de más de 60 registros se descartan (cadenas, centralitas).
3. **Puntúa cada par** sumando pesos fijados a mano:

| Señal del par | Suma |
|---|---|
| Mismo CIF / CIF distinto | +12 / −12 |
| Mismo teléfono / teléfonos distintos | +6 / −1,5 |
| Mismo dominio / dominios distintos | +5 / −1 |
| Misma red social | +3 |
| Nombre: parecido ≥ 0,95 / ≥ 0,88 / ≥ 0,80 / ≥ 0,65 / ≥ 0,50 / menos | +4 / +3 / +1,5 / 0 / −2 / −4 |
| Distancia ≤ 50 m / ≤ 150 m / ≤ 400 m / ≤ 1.000 m / más | +3 / +2 / +0,5 / −1 / −3 |
| Misma calle y mismo número / número distinto / misma calle sin número | +3 / −3 / +1 |
| Mismo sector / sectores incompatibles | +0,5 / −5 |
| Mismo código postal / distinto | +0,5 / −1,5 |

La distancia, el número distinto y el código postal distinto solo restan cuando ninguno de los dos registros es BORME o BDNS: su dirección es el domicilio social, no el local, así que solo suman si coinciden y nunca restan.

4. **Decide por umbrales:**

| Puntuación del par | Decisión |
|---|---|
| 9 o más | `misma`: se une |
| de 5 a 9 | `probable`: se une y la ficha lleva `enlace = "probable"` |
| más de 2 y menos de 5 | `dudosa`: nunca se une sola; va a `dudosas.jsonl` |
| 2 o menos | `distinta` |

5. **Cadenas y sedes.** Nombre muy parecido (≥ 0,88), a más de 400 m y sin teléfono común: `posible_hermana` (cadena o franquicia), que como mucho queda como dudosa. Mismo CIF, sin teléfono común y a más de 150 m, en otra calle o en otro código postal: sede de la misma empresa, no se une.
6. **Agrupa** con union-find y comprueba todos los pares cruzados antes de unir dos grupos, para que A~B y B~C no unan a A con un C distinto.
7. **Elige el valor de cada campo por confianza** (ver «Cómo sé que un dato es de fiar»).
8. **Conserva el id.** Cada ficha hereda el id del grupo anterior con más claves fuertes en común, así que repetir la fusión no cambia los ids. La fusión es incremental: parte de `fichas.jsonl` y conserva lo que escribieron otros módulos.
9. **Aplica la exclusión** (`exclusion.csv`: marca `no_contactar`, no borra) y el `tope_por_marca` de `negocio.md` (marca `sobre_tope_marca`, no borra).

Cola humana: se abre `dudosas.jsonl`, se escribe `misma` o `distinta` en el campo `decision` y se vuelve a lanzar `cz fusionar`. La decisión se respeta en todas las ejecuciones siguientes.

Estado de la ficha: `posible_cierre` si alguna fuente dice que cerró y no hay un dato más fresco (más de 30 días posterior) que lo desmienta; `caducada` si la última captura tiene más de 180 días; `activa` en el resto.

## 5. Completar desde la web

| | |
|---|---|
| Entra | Fichas con web |
| Sale | Los mismos campos de la ficha más completos, con su procedencia, y `auditoria_web` con las señales de la web |
| Orden | `cz web [--top N] [--id ID] [--max-paginas 5] [--forzar] [--pausa 1]` |
| Fichero | `scripts/web.py` |

Es la parte cara del embudo: se abre solo la web de los negocios que pasan el filtro (`--top N` coge las N mejor puntuadas que no se hayan auditado en los últimos 30 días; sin puntuación aún, entran en el orden en que estén).

Reglas:

- Hasta 5 peticiones por web (configurable de 1 a 8, sin contar `robots.txt`): la portada y, de entre los enlaces de la portada y del sitemap, el aviso legal, la página de contacto, la del equipo y la política de privacidad. Una web ya auditada hace menos de 30 días no se repite salvo con `--forzar`.
- **Contacto:** enlaces `tel:` y `mailto:`, `wa.me` y `api.whatsapp.com`, datos estructurados (JSON-LD de schema.org), redes de empresa y emails ofuscados (`[at]`, `(arroba)`, `&#64;`, Cloudflare).
- **Identidad legal:** razón social y CIF del aviso legal (el CIF solo si pasa el dígito de control). De una persona física no se guarda el NIF ni el nombre del aviso legal; se marca `es_persona_fisica`.
- **Decisor:** un nombre de persona solo si aparece literal en la página pegado a un cargo (propietario, gerente, fundador, director, administrador, CEO...). Nunca se adivina.
- **WhatsApp:** solo si la web publica el enlace. No se deduce de que el número sea móvil.
- **Volumen** (lo usa la puntuación si `pesos.volumen` está encendido): el horario de los datos estructurados (también el `openingHoursSpecification`, que se convierte al formato de OpenStreetMap); las reseñas y la nota que el propio negocio declara (`aggregateRating`), solo de la organización, no de un producto; cuánta gente atiende, como número y sin guardar nombres (`numberOfEmployees`, «un equipo de 12 profesionales», «6 gabinetes», o cuántos Dr./Dra. distintos nombra, de dos en adelante); y si nombra a su recepción. El equipo y la recepción se buscan solo en portada, equipo y contacto: en un aviso legal «más de 50 trabajadores» habla de otra cosa. Que no salga nada no significa que trabaje una sola persona.
- **Auditoría con señales** (peso en la tabla de puntuación, entre paréntesis):

| Señal | Cuándo se pone |
|---|---|
| `web_caida` (9) | No responde en dos comprobaciones separadas por 6 s; caduca a los 7 días |
| `sin_web` (8) | Cuando la «web» que consta es un perfil de red social, o cuando no consta web ni dominio en ninguna fuente (fuente «fusion», redactada como «no consta»; se quita si aparece una web) |
| `sin_https` (7) | La web no usa HTTPS |
| `sin_viewport` (7) | La web no está adaptada a móvil |
| `cms_antiguo` (5) | Gestor fuera de soporte: WordPress anterior a la 6.0 (mayo de 2022), Drupal, Joomla, PrestaShop o Magento antiguos |
| `sin_reservas` (5) | Sin reserva online, solo en sectores de cita (peluquería, clínica, restaurante...) |
| `web_antigua` (4) | El año del copyright es de hace tres años o más |
| `sin_pixel` (4) | Sin píxel ni analítica detectable (Google Tag Manager se marca «no verificable») |
| `correo_gratuito` (3) | El email es de un proveedor gratuito |

- Una web que es un cascarón de JavaScript (SPA, Elementor vacío) se marca «necesita navegador» en vez de darla por vacía.
- Un muro, un 403, un 429 o un `robots.txt` que no deja se anotan como tales y la web se queda como estaba.

### Las demás redes (`cz redes`)

Tras leer las webs, `cz redes` busca con Sherlock (programa aparte, opcional) en qué otras redes existen los usuarios de la ficha: los de los perfiles que enlaza el negocio, el que da el usuario con `--usuario` y hasta tres variantes del nombre del dueño. Va en dos pasadas con un usuario inventado de control: se queda solo lo que sale dos veces y no sale con el inventado. Deja `redes_encontradas` en la ficha, solo enlaces, separados por confianza («mismo usuario que un perfil del negocio», «el usuario que diste», «con el nombre del dueño, sin confirmar»). No puntúa, no decide canal y no se exporta. Diez fichas por vez como mucho; se vuelve a mirar pasados 90 días. Detalle: contratos §8 decisión 14.

## 6. Verificar el email

| | |
|---|---|
| Entra | Los emails de las fichas |
| Sale | `email_estado`, `confianza.email` y `email_verificacion` (capas, MX, proveedor, motivo, fecha) en cada ficha |
| Orden | `cz verificar [--smtp] [--email E] [--id ID] [--forzar]` |
| Fichero | `scripts/verificar_email.py` |

Pasa cada email por capas, de la barata a la cara, y para en cuanto una decide. No envía nada.

| Capa | Qué mira | Resultado |
|---|---|---|
| 1. Sintaxis | Parte local de hasta 64 caracteres, total de hasta 254, sin «..» | `sintaxis-invalida` |
| 2. Desechable | Lista `disposable-email-domains` descargada y cacheada; si no se puede bajar, una lista mínima empaquetada | `desechable` |
| 3. Rol | `info@`, `contacto@`, `hola@`, `administracion@`... | `rol-generico` |
| 4. MX | Consulta DNS sobre HTTPS (Cloudflare, con Google de respaldo). Un MX nulo (`0 .`, RFC 7505) no cuenta | `sin-MX`; si hay MX, `probable` |
| 5. SMTP | Opcional y apagada por defecto (`--smtp`): `RCPT TO` sin enviar el mensaje, sonda de dominio que acepta todo con un usuario aleatorio, tope de 20 sondeos por ejecución y 2 s de pausa | `valido-smtp` o `catch-all` |

Reglas:

- Un veredicto dura 90 días; después se reverifica.
- «valido-smtp» solo significa que el servidor de correo acepta esa dirección, nunca que la persona exista.
- Microsoft 365, iCloud y Yahoo se dejan fuera del SMTP porque aceptan casi todo y darían falsos válidos.
- Si el puerto 25 no abre, lo dice y sigue con las capas anteriores.
- Confianza máxima del email según su estado: `valido-smtp` 0,95; `probable` 0,70; `rol-generico` 0,65; `sin-comprobar` 0,50; `catch-all` 0,45; `desechable` 0,05; `sin-MX` y `sintaxis-invalida` 0.

## 7. Rematar a mano

| | |
|---|---|
| Entra | Los mejores leads que siguen sin teléfono o sin persona de contacto |
| Sale | Valores nuevos en `fichas.jsonl`, siempre con `fuente="manual"` y la URL o consulta que los dio |
| Orden | Ninguna: las ejecuta Claude con la búsqueda web o el navegador del usuario (`references/fuentes.md`, recetas 1 a 8) |

Reglas: una consulta cada vez con unos segundos de pausa; solo para decenas de leads, no miles; un resumen de buscador es una pista, no un hecho (método `llm`, confianza más baja); a la primera verificación o captcha se para. Cascada para el teléfono: lo que traen las fuentes, `cz web`, directorios, búsqueda por nombre, enlace de Google Maps para que lo mire una persona, y por último «no encontrado» con la lista de lo probado. Cascada para el decisor: aviso legal, BORME con `--decisor 1`, buscador, y en una pyme pequeña «el titular» y se pide el nombre en la puerta o en la llamada. Con el volumen de llamadas encendido, aquí se miran también las reseñas de los mejores (`cz volumen --faltan` da la lista y el enlace; `cz volumen ID --resenas N` lo apunta).

## 8. Geo

| | |
|---|---|
| Entra | `negocio.md` (base) y las fichas con dirección |
| Sale | En cada ficha `lat`, `lon` (con procedencia), `distancia_km` y `min_andando` |
| Orden | `cz geo [--base "dirección"] [--limite 200] [--sin-red]` |
| Fichero | `scripts/geo.py` |

Reglas:

- Cadena de geocodificadores sin clave: CartoCiudad (IGN, a nivel de portal), Nominatim y Photon. Pausa de 1,1 s. Tope por ejecución: 200 fichas; 30 consultas a Nominatim y 60 a Photon. Caché de 90 días para los aciertos y 7 para los fallos. A la primera 403, 429 o muro de un servicio, ese servicio se deja de usar en esa ejecución.
- Solo se geocodifican fichas con dirección. Nunca se inventa una coordenada a partir de un nombre, y un resultado que solo localiza el municipio se descarta. Las coordenadas que ya había no se pisan.
- `distancia_km` es la línea recta a la base. `min_andando` es una estimación: la línea recta por 1,3 (factor de rodeo) a 4,5 km/h.

## 9. Puntuar

| | |
|---|---|
| Entra | Fichas y `negocio.md` |
| Sale | En cada ficha `puntuacion` (0 a 100), `razones` (hasta 8 frases cortas; 10 con el volumen encendido), `puntuacion_desglose`, `apertura`, `apertura_senal`, `apertura_evidencia`, `fuera_por_tope` |
| Orden | `cz puntuar [--top 10] [--id ID] [--sin-guardar] [--reglas] [--aprender]` · `cz volumen [ID] [--faltan] [--resenas N …]` |
| Fichero | `scripts/puntuar.py` |

No usa red. Se calcula al leer: cambiar `negocio.md` o la tabla de señales y repetir da otro resultado. La rúbrica completa, en tablas, está en [`puntuacion.md`](puntuacion.md).

**Fórmula.** `puntuación = encaje × 30 + señales × 25 + alcanzable × 25 + cercanía × 20 + volumen × 0` (los pesos de `negocio.md > pesos`, repartidos sobre 100; cada bloque va de 0 a 1), más el ajuste de aprendizaje, y con estos topes:

| Tope | Máximo |
|---|---|
| `no_contactar` | 0 |
| Alerta (disolución, extinción o concurso) | 10 |
| Estado `caducada` (más de 180 días) | 15 |
| Estado `posible_cierre` | 30 |
| Sobre el `tope_por_marca` (más locales mejores de la misma marca) | 30 |

**Encaje.** `0,7 × categoría + palabras_si − palabras_no`, más `0,25 × parecido / 100` si la ficha tiene parecido. Categoría: 1,0 si coincide con la del negocio, 0,6 si no hay categorías configuradas, 0,2 si no coincide. Cada palabra de `palabras_si` encontrada en nombre, alias o dominio suma 0,15 (tope 0,3). Cada palabra de `palabras_no` resta 0,5, y un local marcado como vacío resta otro 0,5.

**Señales.** Cada señal tiene un peso de 0 a 10 (tabla de abajo). El peso efectivo es `peso × factor de edad`, la mitad si no está verificada (sin `evidencia_url` o sin fuente), y si `senales_que_importan` está definida, ×1,25 para las que importan y ×0,85 para las demás.

- Señales «de momento» (caducan): pleno hasta la mitad de su ventana (30 días como máximo) y baja en línea recta hasta cero a los días de caducidad. Una fecha de caducidad ya pasada vale 0.
- Señales «de hueco» (estado actual de la web o la ficha): no decaen por días, pero valen 1,0 con el dato de hasta 90 días, 0,6 hasta 180 y 0,3 después.
- Las señales de alerta no suman: bajan la ficha a 10.
- Combinación: la mejor pesa 1, la segunda 0,4, la tercera 0,2 y las demás 0,05. Si hay dos señales fuertes (peso efectivo de 6 o más) y recientes (30 días para las de momento, 90 para las de hueco), se suman 3 puntos. Se divide entre 10. Así dos fuertes ganan a cinco débiles.
- La frase de apertura solo sale de una señal verificada y vigente, y rellena sus huecos con datos reales de la ficha; si falta uno, esa señal no habilita frase.

**Volumen de llamadas probable** (apagado por defecto: solo cuenta si `pesos.volumen` es mayor que 0). Es el filtro de quien vende algo que vive del teléfono del cliente: de poco sirve un agente de llamadas en un negocio al que llaman cuatro veces. Como nadie publica cuántas llamadas recibe, se estima con lo que se ve desde fuera:

`volumen = 0,55 × reseñas + 0,15 × recepción + 0,15 × equipo + 0,15 × horario`

| Parte | Cómo se valora | De dónde sale el dato |
|---|---|---|
| Reseñas | Por tramos, no en línea recta: menos de 20 «pocas» (0,1), desde 20 «algunas» (0,35), desde 50 «bastantes» (0,6), desde 150 «muchas» (0,85), desde 400 «muchísimas» (1,0). En Habitissimo los cortes son 5, 15, 40 y 100, porque ahí 40 opiniones ya son muchas | Apuntado a mano tras mirar Google Maps (`cz volumen`), Habitissimo, o las que el negocio declara en su web |
| Recepción | Sí 1,0 · no 0,15. Si no consta, un teléfono fijo publicado cuenta 0,6 como pista floja | Su web (nombra a su recepción) o apuntado tras una visita o una llamada |
| Equipo | 1 persona 0,15 · 2 o 3, 0,5 · de 4 a 7, 0,8 · 8 o más, 1,0. Sin ese dato, las plazas del local: menos de 20, 0,3 · hasta 59, 0,6 · hasta 149, 0,85 · más, 1,0 | Su web («un equipo de 12 profesionales», «6 gabinetes», cuántos Dr./Dra. nombra), registros de turismo (plazas) o de otros países (empleados), o a mano |
| Horario | Horas abiertas en una semana normal: menos de 30, 0,2 · hasta 48, 0,5 · hasta 60, 0,8 · más de 60, 1,0 | El campo `horario` de la ficha (OpenStreetMap o la web del negocio) |

- **Lo que no consta entra con 0,4**, por debajo de «bastantes» y por encima de «pocas»: no saber no es tener poco. Una ficha sin ningún dato de volumen se puntúa igual y su razón lo dice («Sin datos de volumen… míralo antes de ir»).
- **Relativo a la categoría.** Si hay al menos 8 fichas de la misma categoría con reseñas contadas en el mismo sitio, quien dobla la mediana sube un tramo y quien no llega a la mitad baja uno, y la razón lo dice («más del doble de lo normal en su categoría aquí»). Así 160 reseñas no valen lo mismo en un restaurante que en un fisio. Con menos fichas, solo cuentan los tramos.
- **El porqué**, en llano y sin afirmar lo que no se sabe: «Muchas reseñas (412 en Google): suele tener mucho teléfono», «Tiene a alguien en recepción (según su web): ya hay una persona cogiendo el teléfono», «Varios profesionales (6, según su web): suele haber más citas que coger», «Horario muy amplio (65 h a la semana, abre sábados): muchas horas atendiendo». Ninguna frase dice cuántas llamadas recibe un negocio ni que pierda alguna.
- **El horario** se lee del formato de OpenStreetMap (`Mo-Fr 09:00-14:00,16:00-20:00; Sa 10:00-14:00`), del de schema.org y del castellano corriente («Lunes a viernes de 9 a 20»). Las reglas de una época (agosto, festivos) no cuentan. Si no se entiende, no hay dato: un horario ilegible no es un horario corto.
- **`cz volumen`** dice cuántas fichas traen cada dato; con `--faltan`, las mejores sin número de reseñas y su enlace de Google Maps; con un ID y un dato (`--resenas 412 --nota 4,6 --recepcion si --profesionales 5`), lo apunta con fuente `manual` y vuelve a puntuar.
- Los cortes y los pesos de este bloque son criterio, no están calibrados con ventas. Se ven con `cz puntuar --reglas` y se cambian al principio de `scripts/puntuar.py`.

**Siguiente proyecto** (nota aparte, campo `proyecto`, de 0 a 100; apagada salvo `"proyecto": true` en `negocio.md`). La nota principal dice a quién ir primero. Esta dice otra cosa: en cuáles de esos negocios cabe después un proyecto mayor, de unos 5.000 €, metiendo IA en otros procesos. Va aparte porque mezclarlas confunde las dos preguntas: el mejor primer cliente suele ser un negocio pequeño con mucho teléfono, que decide rápido, y donde más cabe después es uno con más gente y más procesos. Si se quiere que también mueva el orden, se le da peso con `pesos.proyecto` (0 por defecto).

Qué tiene que tener un negocio para que ese proyecto sea viable, y cómo se mira cada cosa:

`proyecto = 100 × (0,35 × tamaño + 0,30 × procesos + 0,20 × base digital + 0,15 × momento)`

| Parte | Por qué importa | Qué se mira |
|---|---|---|
| Tamaño (35 %) | Tiene que haber dinero para pagarlo y volumen para que compense: un proceso que se repite diez veces al mes no justifica 5.000 € | Personas que trabajan ahí: 1, 0,1 · de 2 a 4, 0,35 · de 5 a 9, 0,65 · de 10 a 50, 1,0 · más de 50, 0,9. Varios locales de la misma empresa suman 0,15. Sin el dato: un autónomo 0,2, una sociedad 0,5, un local de 60 plazas o más 0,6 a 0,8 |
| Procesos (30 %) | El proyecto se vende sobre algo que hoy se hace a mano y se repite. Sin eso no hay nada que automatizar | Cuántos se ven: lo apuntado desde dentro (cuenta más), citas que se piden llamando, mucho movimiento de clientes, reseñas sin contestar, venta online, y atender a la vez por teléfono, WhatsApp y correo. Ninguno 0,2 · uno 0,5 · dos 0,75 · tres o más 1,0 |
| Base digital (20 %) | Integrar exige que haya algo donde enchufarse: un programa de gestión, una agenda, una web. Si todo va en papel, antes hay que montar lo básico | Web propia 0,3 · correo propio 0,2 · herramientas detectadas en su web (gestor, reserva online, analítica) hasta 0,3 · programa apuntado desde dentro 0,3 |
| Momento (15 %) | Quien está invirtiendo o creciendo tiene presupuesto y ganas de cambiar cosas | Señales vigentes: subvención concedida, ampliación de capital, ofertas de empleo, crecimiento, licitación ganada, catálogo que crece |

- **Topes.** Un local de una cadena (tres o más locales con el mismo nombre y otra empresa detrás) no pasa de 45: esas decisiones suelen tomarse en la central. Un autónomo que trabaja solo no pasa de 35. Posible cierre, alerta y «no contactar», como en la nota principal.
- **Lo que no consta entra con 0,4 y se dice.** Cada ficha lleva `proyecto_falta`: lo que hay que preguntar dentro (cuánta gente trabaja, qué hacen a mano que se repita, con qué programa llevan la agenda o la facturación). Una ficha sin ningún dato queda en 40.
- **Desde fuera se ve poco; desde dentro, casi todo.** Las fuentes no dan plantilla ni el programa que usan. Por eso la nota de verdad sale después de entrar: instalado el contador o vendido el agente, se apunta lo visto con `cz proyecto ID --empleados 14 --sedes 2 --programa "Gesden" --proceso "presupuestos a mano"`. En la prueba, una clínica pasó de 61 a 91 al apuntar eso.
- **El porqué**, sin afirmar de más: «Trabajan 14 personas, apuntado a mano: hay tamaño para un proyecto mayor», «Visto desde dentro: presupuestos a mano», «Trabaja con Gesden: hay un programa sobre el que integrar», «Parece un local de una cadena: estas decisiones suelen tomarse en la central». Ninguna frase dice que el negocio lo necesite o lo vaya a comprar.
- **`cz proyecto`** ordena los negocios por esta nota; con un ID enseña el detalle y lo que falta por preguntar. En el panel sale en la ficha de cada negocio, debajo del «por qué él».
- Lo que la nota no mira, porque no se ve desde fuera ni se apunta: si el dueño confía en ti, cuánto factura y si el primer proyecto le ha funcionado. Eso decide la venta más que todo lo anterior.
- Pesos y cortes son criterio, sin calibrar con ninguna venta. El corte de 10 a 50 personas sale de cómo define el método dónde cabe el siguiente proyecto.

**Alcanzable** `= 0,45 × contacto + 0,25 × decisor + 0,30 × confianza`.

- Contacto: lo mejor de teléfono (móvil 1,0, fijo 0,85, sin clasificar 0,6, especial 0), email (0,8 por su valor: `valido-smtp` 1,0, `probable` 0,7, `catch-all` y `rol-generico` 0,5, `sin-comprobar` 0,4, el resto 0) o solo dirección (0,4). Si el negocio publica WhatsApp, suma 0,15.
- Decisor: 1,0 con nombre y cargo; 0,7 solo con nombre; 0,6 si es autónomo conocido; 0 en el resto.
- Confianza: la mitad de la confianza de existencia y la mitad de la mejor entre la del teléfono y la del email.

**Cercanía.** 0,5 si el usuario no se desplaza o la ficha no tiene distancia (y lo dice). Si no: `base = 1 − km / (2 × radio de la zona)`; si los minutos a pie están dentro de `max_min_andando`, hay un suelo de `1 − 0,3 × minutos / máximo` (de 1,0 a 0,7); vale el mayor de los dos.

**Aprendizaje** (`--aprender`, `aprendizaje.json`). Lee `pipeline.csv`: RESPONDIO, CITA, PROPUESTA y GANADO suman; PERDIDO resta. Con al menos 3 valoraciones ajusta por fuente (+0,03 o −0,05) y por señal (+0,04 o −0,05). El total por ficha queda en ±0,15 (±15 puntos), es reversible (`--revertir-aprendizaje`, `--reiniciar-aprendizaje`) y lo que apuntes en el campo `manual` no se pisa.

**Tabla de señales.** Peso, caducidad en días (— = no caduca por días) y quién la genera. Se pueden cambiar pesos en `pesos_senales.json` o ver la tabla con `cz puntuar --reglas`.

| Señal | Peso | Días | Origen |
|---|---|---|---|
| `constitucion_reciente`, `negocio_nuevo`, `web_caida` | 9 | 60, 45, 7 | `borme`; sin productor automático; `cz web` |
| `oferta_marketing`, `subvencion_concedida`, `sin_web`, `catalogo_creciente`, `catalogo_parado` | 8 | 30, 90, —, 60, 60 | receta a mano; `bdns`; `cz web`; `digital`; `digital` |
| `oferta_comercial`, `sin_https`, `sin_viewport`, `lanzamiento_reciente` | 7 | 30, —, —, 45 | receta a mano; `cz web`; `cz web`; `producthunt` |
| `web_lenta`, `resenas_sin_responder`, `anunciante_sin_pixel`, `sin_resenas` | 6 | —, 30, 30, — | sin productor automático; sin productor; receta a mano; `digital` |
| `sin_reservas`, `cms_antiguo`, `marca_solicitada`, `cambio_administrador`, `crecimiento`, `licitacion_ganada`, `cambio_domicilio`, `ampliacion_capital`, `tienda_nueva`, `sin_pixel_meta`, `org_nueva` | 5 | —, —, 90, 60, 60, 60, 60, 60, 90, —, 90 | `cz web`; `cz web`; sin productor; `borme`; sin productor; sin productor; `borme`; `borme`; `digital`; `digital`; `digital` |
| `pocas_resenas`, `sin_pixel`, `web_antigua`, `cambio_objeto`, `cambio_denominacion`, `fusion`, `escision`, `catalogo_tamano`, `sin_email_marketing` | 4 | —, —, —, 60, 60, 60, 60, —, — | sin productor; `cz web`; `cz web`; `borme`; `borme`; `borme`; `borme`; `digital`; `digital` |
| `correo_gratuito`, `unipersonalidad`, `transformacion`, `plataforma_ecommerce`, `tienda_con_contrasena`, `org_tecnica` | 3 | —, 60, 60, —, —, — | `cz web`; `borme`; `borme`; `digital`; `digital`; `digital` |
| `reduccion_capital` | 2 | 60 | `borme` |
| `disolucion`, `extincion`, `concurso` | 0 (alerta) | 60 | `borme` |

«Sin productor automático» quiere decir que ningún script ni receta de `references/fuentes.md` la genera hoy: solo puntúa si alguien la apunta a mano en la ficha.

## 10. Canal

| | |
|---|---|
| Entra | Fichas (distancia, teléfono, dirección, redes, tipo de persona), `pipeline.csv` (estado, toques, consentimiento) y `negocio.md` (canales aceptados) |
| Sale | En cada ficha `canal`, `canal_motivo`, `canales_alternativos`, `avisos_legales` y `franja_recomendada` |
| Orden | `cz canal [--id ID] [--sin-guardar] [--reglas]` |
| Fichero | `scripts/canal.py` |

No usa red ni llama a nadie. Pasos:

1. Sin canal (`""`) si la ficha tiene `no_contactar`, está en la lista de exclusión, su estado en el pipeline es NO_CONTACTAR o PERDIDO, o ya lleva 3 toques en la ronda, o está EN_PAUSA con la fecha sin vencer (vencida, empieza otra ronda con los toques a cero).
2. **Perfil de la ficha.** El primero que se cumple fija el orden de canales:

| Perfil | Condición | Orden |
|---|---|---|
| `visita_en_paquete` | A 20 min a pie o menos, 3 o más negocios a menos de 2 km, y negocio «de calle» | visita, llamada, carta, dm, email, whatsapp |
| `cerca_pocos_vecinos` | A 20 min o menos y negocio «de calle» | llamada, visita, carta, dm, email, whatsapp |
| `cerca_sin_calle` | A 20 min o menos | llamada, visita, carta, dm, email, whatsapp |
| `distancia_media` | De 20 a 90 min | llamada, carta, dm, visita, email, whatsapp |
| `lejos_o_sin_ruta` | El resto | llamada, carta, dm, email, whatsapp |

Los 20 minutos son `max_min_andando` de `negocio.md` si existe. Son «de calle» hostelería, comercio, taller y clínica; despachos, oficios a domicilio y tiendas online no lo son. Oficios y tiendas online no tienen local al que ir (no admiten visita).

3. **Disponibilidad real.** Visita si el usuario se desplaza y hay ruta posible; llamada si hay teléfono que no sea 80x, 90x ni 400 y no conste en Lista Robinson sin consentimiento; carta si hay dirección; mensaje manual si hay Instagram, LinkedIn o Facebook; email si hay uno que no sea desechable, sin MX o inválido; WhatsApp solo si el negocio lo publica. Solo se consideran los canales que el usuario acepta en `negocio.md`. Ficha caducada o con posible cierre: no se recomienda visita.
4. **Nivel legal por país y tipo de persona** (`si`, `cond`, `duda`, `no`). Se recomienda el primer canal del orden que esté disponible y sea `si` o `cond`; el resto pasan a alternativos con su aviso. Para España:

| Canal | Empresa | Autónomo (o se ignora) |
|---|---|---|
| visita | si | si |
| llamada | cond | cond |
| carta | si | cond |
| dm | cond | cond |
| email | no | no |
| whatsapp | no | no |

«Autónomo» incluye `es_persona_fisica` verdadero o desconocido (decisión 3: ante la duda, se trata como autónomo). `no` en frío significa que solo sale como borrador con «bajo tu responsabilidad» y su motivo legal. Con consentimiento o relación previa apuntados en el pipeline (para WhatsApp solo consentimiento o que escribiera él primero), email y WhatsApp suben a `cond` y se colocan justo antes de la llamada. Hay tablas para Reino Unido, Francia, Alemania, Estados Unidos, Chile, Colombia y un perfil prudente para el resto de Latinoamérica; `cz canal --reglas` las imprime con su fecha de revisión (2026-11-22; avisa de revisarlas cada 180 días).

5. **Avisos legales por ficha:** Lista Robinson, identificarse, prefijo 400 y el deber de informar del artículo 14 del RGPD con su fecha límite: un mes desde que se obtuvo el dato, o el primer mensaje si llega antes.
6. **Franja recomendada.** Por tipo de negocio, con su horario si lo hay (por ejemplo, despachos: martes o miércoles de 11:00 a 13:00, evitando los días 1 a 20 de abril, julio, octubre y enero). Es práctica citada, casi toda sin comprobar.

## 11. Pipeline

| | |
|---|---|
| Entra | Fichas puntuadas con canal |
| Sale | `pipeline.csv`, `exclusion.csv` |
| Órdenes | `cz pipeline alta [--min-puntos N] [--top N] [--por-dia 10] [--desde F]`, `cz pipeline estado ID ESTADO [--nota T] [--resultado R]`, `cz pipeline hoy`, `cz pipeline nota ID TEXTO`, `cz pipeline baja ID\|TELÉFONO\|DOMINIO [--motivo T]` |
| Fichero | `scripts/pipeline.py` |

Columnas de `pipeline.csv`: `id, nombre, estado, canal, proxima_accion, fecha_proxima, toques, ultimo_contacto, resultado, relacion_previa, consentimiento, notas`. El canal es el de la próxima acción.

Reglas:

- Estados: NUEVO, CONTACTADO, RESPONDIO, CITA, CONTADOR, INFORME, PROPUESTA, GANADO; salidas PERDIDO y NO_CONTACTAR; y EN_PAUSA (ni activo ni cerrado, con fecha). CONTADOR («contador instalado») e INFORME («informe entregado») son los dos pasos de quien vende con el contador de llamadas perdidas: se instala una semana y se vuelve con el informe antes de la propuesta. Quien no vende así no los usa y el panel no se los enseña.
- `alta` reparte las primeras acciones en días laborables, 10 por día por defecto, para que no caigan 80 a la vez. No entran los excluidos.
- Tres toques por ronda, cambiando de canal en cada uno. Espera entre toques: un día laborable (uno al día durante tres días). Sin respuesta al tercero pasa solo a **EN_PAUSA** con `fecha_proxima` a 90 días y la acción «Otra ronda de tres toques». «Ahora no» también va a EN_PAUSA, con la fecha que des (`cz pipeline estado ID EN_PAUSA --fecha AAAA-MM-DD`, alias `--hasta`, o `--resultado ahora_no`; en el panel, el botón «Ahora no» con la «próxima vez»). Un toque nuevo a un EN_PAUSA lo devuelve a CONTACTADO con el contador a cero; las notas se conservan y los toques de la ronda 2 en adelante llevan `rN` en su sello. Los EN_PAUSA vencidos salen en `pipeline hoy` y en el panel («hoy toca») en su propio grupo.
- Una negativa (resultado `negativa`, `no_interesa`, `rechazo`, `no`...) cierra en PERDIDO. Se para a la primera.
- Una petición de baja («no me llames», «dame de baja», «no quiero recibir publicidad»...), escrita en una nota o resultado, o `cz pipeline baja`, apunta al negocio en `exclusion.csv` (columnas `tipo, valor, motivo, fecha`; tipo `nif`, `telefono`, `dominio` o `nombre`) y lo marca NO_CONTACTAR. Sobrevive a reimportaciones y a volver a buscar, y es global.
- Al pasar a RESPONDIO, CITA o PROPUESTA propone una acción con fecha (1, 2 y 5 días). Al pasar a CONTADOR deja la reunión de informe a 7 días; al pasar a INFORME, la propuesta a 2.
- **Con quien decide.** Un contacto se puede marcar como conversación con quien decide (el dueño, el gerente): hablando («hablé con la dueña»), con `--decisor` o con el botón del panel. Queda en el historial y `cz semana` lo cuenta aparte de los seis números. Si el negocio ya iba más avanzado, se apunta la conversación sin hacerle retroceder. Hablar con recepción se apunta como contacto normal.
- **Ofertas y demos.** Tres pasos del método no son un estado: se apuntan como resultado, hablando o con su botón del panel (que sale con `"contador": true` en `negocio.md`), y son tres de los seis números de la semana.
  - «Ofrecí el contador» (resultado `contador_ofrecido`): es un toque, y si el negocio estaba en NUEVO pasa a CONTACTADO.
  - «Ofrecí la demo» (`demo_ofrecida`) y «demo hecha» (`demo_hecha`): una demo es una reunión, no un intento de contacto, así que no gasta ninguno de los tres toques de la ronda. Si el negocio iba por NUEVO o CONTACTADO, pasa a RESPONDIO.
  - Ninguno de los tres hace retroceder a un negocio que ya iba más avanzado: se apunta el paso y el estado se queda como estaba.

### La lista de cercanía (`cz conocidos`)

| | |
|---|---|
| Entra | Gente que conoces, dicha a mano o hablando: quién es, qué relación tiene con el negocio y, si lo sabes, qué negocio es |
| Sale | Un registro en `crudo/conocidos-<fecha>.jsonl`, su ficha (con `conocido`), la corrida «Lista de cercanía» y su fila en `pipeline.csv` |
| Órdenes | `cz conocidos` (la lista), `cz conocidos --contacto "Ana, mi prima" [--negocio N] [--grado 1\|2\|3] [--dueno D] [--telefono T] [--municipio M] [--nota T]`, `cz conocidos --lote F.json\|-`, `cz conocidos ID --negocio N` (concretar) |
| Fichero | `scripts/conocidos.py` |

- Tres grados: 1 es quien decide, 2 conoce a quien decide, 3 conoce a alguien que lo conoce. Se dicen con número o en llano («conoce al dueño»).
- **No pasa por fuentes ni por la puntuación.** Entra como un registro dado a mano, igual que `cz importar --como leads`, y se fusiona. Si ese negocio ya había salido de un mapa o un registro, queda una sola ficha, con su teléfono y dirección y con tu contacto apuntado: así no acabas llamando en frío a un negocio al que podías entrar presentado. Si se parecen pero no es seguro, no se unen solos: se te pregunta.
- Va directo al seguimiento, 10 por día laborable, con la primera acción escrita en llano: «Hablar con Ana (le conoces) sobre Peluquería Ana», «Pedir a Luis que te presente a Marta (Taller Ruiz)».
- Si aún no sabes qué negocio es, la entrada se llama «Por concretar (vía Pepe)». Cuando lo sepas, `cz conocidos ID --negocio "Nombre"` le pone nombre sin perder su historial.
- Todos quedan en la corrida «Lista de cercanía», así que `cz corrida resumen --todas` compara cómo van tus conocidos frente a los negocios en frío. La corrida que tuvieras activa no cambia.
- Con dos contactos para el mismo negocio manda el más directo; el otro queda apuntado.
- **Datos de personas.** Aquí sí se guardan nombres de gente: los que tú das, como tú la llamas, y solo en tu ordenador. Conocer a alguien no se apunta como «relación previa» (eso es haber sido cliente), así que no abre el email ni el WhatsApp como canal. Al exportar, los nombres de tus conocidos no salen. Quien pidió no ser contactado no entra, venga de donde venga.

### El resumen de la semana (`cz semana`)

| | |
|---|---|
| Entra | El historial (`eventos.jsonl`) |
| Sale | Seis números con sus fechas, en pantalla y en `salida/semana-<lunes>.txt` |
| Orden | `cz semana [--semana AAAA-MM-DD] [--actual] [--desde D --hasta H] [--corrida ID] [--sin-guardar]` |
| Fichero | `scripts/corridas.py` |

Sin argumentos es la última semana completa, de lunes a domingo, que es la que se cuenta el lunes. Las seis líneas están pensadas para copiar y pegar en un formulario; no se envían a ningún sitio.

| Número | Qué cuenta, en negocios distintos |
|---|---|
| Contadores ofrecidos | Los que apuntaste con «ofrecí el contador», más los contadores instalados esa semana (y los informes de centralita) sin oferta apuntada antes. Si la oferta se apuntó una semana anterior, la semana en que se instala no se repite como ofrecido |
| Contadores instalados | Los que pasaron a «contador instalado», más los informes de centralita (un informe sin contador previo) |
| Demos ofrecidas | Los que apuntaste con «ofrecí la demo», más las demos hechas esa semana sin oferta apuntada antes |
| Demos hechas | Los que apuntaste con «demo hecha» |
| Reuniones del informe | Los que pasaron a «informe entregado» |
| Clientes | Los que pasaron a ganado |

Son los seis del método, en su orden. Así ningún paso sale mayor que el anterior solo porque no se apuntó la oferta.

Debajo va una línea «Aparte, esa semana» con tres números que se siguen contando y no van al formulario:

| Aparte | Qué cuenta, en negocios distintos |
|---|---|
| Negocios contactados | Los que tuvieron un toque esa semana (también un «no estaba») o avanzaron de estado |
| Conversaciones con quien decide | Los que apuntaste así, más los que esa semana llegaron a contador, informe, propuesta o cliente (a eso no se llega sin hablar con quien decide) |
| Propuestas | Los que pasaron a propuesta |

Con ella van el acumulado de los seis hasta esa fecha, los contadores que siguen a la espera de informe y cómo se ha contado. El fichero `salida/semana-<lunes>.txt` lleva solo las seis líneas. Lo que se deshizo no cuenta, ni las notas, las altas o las bajas. Son los números que salen de lo que se apuntó: si un contacto no se apuntó, no está. El panel enseña las mismas seis líneas, de la semana pasada y de la que está en curso, con un botón para copiarlas.

## 12. Ruta

| | |
|---|---|
| Entra | Fichas con canal «visita», con coordenadas, no excluidas ni caducadas |
| Sale | `salida/ruta-AAAAMMDD.json` y la hoja imprimible `salida/ruta-AAAAMMDD.html` |
| Orden | `cz ruta [--max 12] [--radio 2] [--desde "dirección"] [--movil] [--sin-red]` |
| Fichero | `scripts/geo.py` (ruta) y `scripts/salidas.py` (`render_ruta`) |

Reglas:

- Elige las fichas dentro de `--radio` km del origen (2 por defecto) y se queda con las de mejor puntuación hasta `--max` paradas (12 por defecto). Un dato de más de 180 días no entra.
- Ordena con vecino más cercano y mejora con 2-opt para ruta abierta: el origen es fijo y el final es libre.
- Afina los tiempos de cada tramo con el servicio de rutas a pie de FOSSGIS; si no responde, usa la estimación de `geo`.
- Enlaces de Google Maps por tramos de 9 paradas intermedias más el destino (3 con `--movil`, porque en el móvil Google solo admite 3) y de Apple Maps (uno por tramo). Google solo se usa como enlace para que una persona siga la ruta: no se vuelca nada.
- La hoja (A4, legible en blanco y negro): mapa con el orden de las paradas, enlaces escritos a la vista (sin códigos QR) y, por parada, cinco líneas (quién manda, qué he visto, qué digo al entrar, qué dejo, mejor hora) y casillas de resultado.

## 13. Llamadas

| | |
|---|---|
| Entra | Fichas cuyo canal recomendado es «llamada» |
| Sale | `salida/llamadas-AAAA-MM-DD.md` y `.html` (A4) |
| Orden | `cz llamadas [--max 30]` |
| Fichero | `scripts/salidas.py` |

Ordena por puntuación y, a igualdad, por la hora en que empieza su franja. Por ficha: teléfono y su tipo, tipo de negocio, a quién preguntar, la frase de apertura (si la ficha no tiene, deja un hueco: no se inventa), lo que la ley obliga a decir y casillas de resultado (no contesta, buzón, habló el filtro, habló con quien decide, hay interés, cita, volver a llamar, no quiere, número erróneo). Se saltan las fichas no contactables, excluidas, caducadas, con 3 toques por ronda o con un teléfono al que no se puede llamar. Lo que se dice al llamar: presentarte y decir a quién representas, decir que es una llamada comercial y para qué, decir cómo oponerse, y parar en el acto ante un no. Antes de llamar a un autónomo, mirar la Lista Robinson. Las fechas y obligaciones legales se leen en `references/legal.md` y caducan.

## 14. Tablero

| | |
|---|---|
| Entra | Fichas y pipeline |
| Sale | `salida/tablero.html`: un solo fichero con su CSS y su JavaScript, sin librerías obligatorias |
| Orden | `cz tablero` |
| Fichero | `scripts/salidas.py` |

Contiene: cobertura (porcentaje de fichas con teléfono, web, email, dirección, coordenadas y decisor), embudo por estado del pipeline, un mapa y una tabla filtrable por canal, estado, puntuación y texto. Cada negocio se despliega con las razones de su puntuación, sus señales con enlace a la evidencia y de dónde sale cada dato (fuente, enlace, fecha, método, confianza). Muestra las atribuciones de las fuentes usadas. El mapa es SVG puro y funciona sin red; con conexión intenta cargar Leaflet con teselas de OpenStreetMap y deja un botón para alternar. Todo texto que viene de las fichas se escapa y los enlaces solo se activan si empiezan por `http://` o `https://`.

## 15. Mensajes

| | |
|---|---|
| Entra | Una ficha con su señal verificada y `negocio.md` |
| Sale | Guion de puerta, guion de llamada y borradores en `salida/borradores/*.md` |
| Orden | Ninguna: los escribe Claude siguiendo `references/mensajes.md` |

Barandillas que pasan después por `cz check`: todo hecho sobre el negocio sale de la ficha, y sin `evidencia_url` no se afirma. Topes de longitud: puerta 45 palabras, llamada 60 (la apertura), DM 50, WhatsApp 50, email 70, carta 120, hoja de una página 90. Una sola petición por pieza. Sin muletillas, sin plantillas a medio rellenar (`[nombre]`, `{x}`, `XXX`), sin precios, resultados ni clientes inventados, y nada si la ficha tiene `no_contactar`. Los borradores de email y WhatsApp llevan primero el bloque «bajo tu responsabilidad» con su motivo legal.

## 16. Check (el gate)

| | |
|---|---|
| Entra | `fichas.jsonl`, `pipeline.csv`, `exclusion.csv`, `negocio.md` y `salida/` |
| Sale | Lista de fallos (id y motivo), estado final `completo`, `parcial` o `no evaluado`, y lo que no se pudo mirar |
| Orden | `cz check [--arreglar] [--hoy AAAA-MM-DD]` |
| Fichero | `scripts/check.py` |

Código de salida: 0 sin fallos, 3 con fallos, 2 no evaluado (no hay fichas), 1 uso incorrecto. No usa red. Un dato que falta no es un fallo: es un hueco que se dice. Las comprobaciones están en la sección «Qué comprueba el gate». Con `--arreglar` aplica solo lo mecánico (quitar excluidos de los `export-*.csv` y pasarlos a NO_CONTACTAR, marcar `no_contactar` en las fichas que casan con la exclusión, normalizar teléfonos a E.164) y vuelve a comprobar. Lo demás se arregla regenerando con `cz ruta`, `cz llamadas`, `cz tablero` o a mano.

## 17. Vigía

| | |
|---|---|
| Entra | `busquedas.json` (lista de consultas con su fuente) y `vigia.db` (lo ya visto) |
| Sale | `salida/novedades-<fecha>.md` con tres listas: NUEVO, CAMBIADO y DESAPARECIDO; se actualiza `vigia.db` |
| Orden | `cz vigia [--fuentes borme,bdns,osm,overture] [--desde F] [--busquedas FICHERO] [--limite 1000]` |
| Fichero | `scripts/vigia.py` |

No envía avisos: solo escribe el fichero. Se puede lanzar a mano o desde una tarea programada que lea el markdown. Reglas:

- Fuentes con ventana de fechas (`borme`, `bdns`): el cursor es la fecha del último sondeo bueno y el siguiente empieza ese día menos uno, porque los datos llegan con retraso. Solo dan «nuevo» o «cambiado», nunca «desaparecido».
- Fuentes de foto completa (`osm`, `overture`, directorios): si el sondeo fue completo (sin fallo y sin cortar por el límite), cada ficha no vista suma uno, y a la segunda vez seguida pasa a «desaparecido». Un sondeo fallido o cortado no mueve nada.
- Si una fuente falla, el cursor no avanza y se anota «reintentar más tarde» con espera creciente de 1, 2, 4... hasta 30 días (solo informativa).
- El hash ignora lo trivial (fechas de captura, `check_date`, versión, usuario), así que una edición menor en OpenStreetMap no cuenta como cambio.
- No se guarda ningún nombre de persona, y la BDNS tampoco trae personas físicas por defecto.

## 18. Parecidos

| | |
|---|---|
| Entra | Un CSV con tus mejores clientes (o los GANADO del pipeline) |
| Sale | `perfil_clientes.json` y, en cada ficha, `parecido` (0 a 100), `parecido_razones` y `parecido_desglose` |
| Orden | `cz parecidos [--clientes F.csv] [--top 10]` |
| Fichero | `scripts/puntuar.py` |

Puntos máximos de cada componente (suman 100): categoría 30, tecnología 15, zona 15 (en un radio de 10 km), web 10, marca 7,5, horario 3,75, tamaño 3,75, WhatsApp 5, reservas 5, carrito 5. Si una ficha tiene parecido, `cz puntuar` lo suma al encaje (0,25 × parecido / 100).

## 19. Importar y exportar

| | |
|---|---|
| Entra | Un CSV tuyo (importar) o las fichas (exportar) |
| Sale | Importar: `crudo/` (leads), `clientes.csv` (clientes) o `exclusion.csv`, y `salida/importar-errores-*.csv` con las filas malas. Exportar: `salida/export-<formato>-<fecha>.csv` |
| Órdenes | `cz importar F.csv --como leads\|clientes\|exclusion [--columnas "Mi col=nombre"] [--umbral 0.75] [--sin-guardar]`, `cz exportar --formato csv\|twenty\|listmonk\|hubspot [--solo-con-email] [--min-puntos N] [--solo-pipeline] [--solo-con-base-legal]` |
| Fichero | `scripts/pipeline.py` |

Reglas: las columnas de tu CSV se reconocen por parecido de nombre (mínimo 0,75), rechazando empates; una fila mala se salta y queda registrada sin abortar el lote; con `--sin-guardar` solo cuenta y enseña el emparejado. Importar como `leads` deja un crudo que luego se fusiona con `cz fusionar`. Exportar nunca incluye a quien está en NO_CONTACTAR ni en la lista de exclusión, ni el nombre de tus conocidos (las entradas de la lista de cercanía sin negocio concreto se quedan fuera y la primera acción se cambia por una frase neutra), escribe las cabeceras que esperan Twenty (las exactas, con empresas, personas y oportunidades por separado) y HubSpot, y las celdas que empiezan por `=`, `+`, `-` o `@` se protegen contra fórmulas. `--solo-con-base-legal` (Listmonk) deja solo los correos con consentimiento o relación previa apuntados.

## El esquema de la ficha, campo a campo

Cada línea de `fichas.jsonl` es una ficha. Los campos del contrato (`docs/contratos.md` §4):

| Campo | Qué es |
|---|---|
| `id` | Identificador estable (`cz_` y 10 caracteres). No cambia entre ejecuciones |
| `nombre`, `alias` | Nombre comercial elegido y otros nombres con que aparece (hasta 8) |
| `categoria`, `horario` | Tipo de negocio según la fuente ganadora y su horario si lo hay |
| `direccion`, `cp`, `municipio`, `provincia`, `pais` | Dónde está el local. País por defecto `ES` |
| `lat`, `lon` | Coordenadas del local |
| `telefono`, `telefono_tipo`, `telefonos` | Teléfono principal en formato internacional (E.164), su tipo (`movil`, `fijo`, `especial`, `desconocido`) y todos los que se vieron |
| `email`, `email_estado`, `emails` | Email principal, su estado (`valido-smtp`, `probable`, `catch-all`, `rol-generico`, `desechable`, `sin-MX`, `sintaxis-invalida`, `sin-comprobar`) y todos los vistos |
| `web`, `dominio`, `whatsapp`, `redes` | Web propia, su dominio, enlace de WhatsApp (solo si el negocio lo publica) y perfiles sociales |
| `razon_social`, `cif`, `direccion_social`, `es_persona_fisica` | Datos legales. `es_persona_fisica` vacío significa «no se sabe» y se trata como autónomo |
| `decisor` | `{nombre, cargo, url, fuente}` de quien decide, solo si se encontró literal en una fuente |
| `senales` | Lista de «por qué ahora»: señal, valor, peso, `evidencia_url`, fuente, fecha y caducidad |
| `auditoria_web` | Lo que `cz web` vio en la web: CMS, año del copyright, píxel, reservas, estado |
| `fuentes` | De qué fuentes salió la ficha |
| `procedencia` | Por cada campo, la lista de dónde salió cada valor (ver abajo) |
| `confianza` | Confianza de `existencia`, `telefono`, `email` y `web` (de 0 a 1) |
| `enlace` | `misma` o `probable` si la ficha junta varios registros; vacío si es de una sola fuente |
| `posible_hermana` | Ids de otros locales de la misma marca (cadena o franquicia) |
| `distancia_km`, `min_andando` | Distancia en línea recta a la base y minutos andando estimados |
| `puntuacion`, `razones` | Nota de 0 a 100 y las frases que la explican |
| `proyecto`, `proyecto_razones`, `proyecto_desglose`, `proyecto_falta` | Nota de siguiente proyecto (0 a 100), sus frases, los puntos de cada parte y lo que falta por preguntar. Solo si `negocio.md` lo enciende |
| `empleados`, `sedes`, `programas`, `procesos` | Lo apuntado desde dentro con `cz proyecto`: cuánta gente trabaja, cuántos locales, con qué programas y qué hacen a mano. Con su procedencia |
| `conocido` | Solo en negocios de tu lista de cercanía: `{contacto, grado, relacion, presenta, dueno, nota, concretado}`. Lo escribe `cz conocidos` |
| `resenas`, `valoracion`, `profesionales`, `plazas`, `recepcion` | Cifras de volumen, opcionales: número de reseñas, nota media, personas que atienden, aforo y si hay alguien en recepción. Solo existen si una fuente las dio o se apuntaron a mano, y llevan su procedencia |
| `canal`, `canal_motivo`, `canales_alternativos`, `avisos_legales` | Canal recomendado, su motivo, los demás con su nivel legal y los avisos listos para enseñar |
| `no_contactar`, `no_contactar_motivo` | Si está en la lista de exclusión y por qué |
| `fecha_alta`, `fecha_actualizacion`, `estado_ficha` | Cuándo entró, cuándo se tocó por última vez y si está `activa`, `posible_cierre` o `caducada` |

Campos que añaden los módulos (el contrato permite añadir; cada módulo conserva los que no conoce):

| Campo | Lo añade | Qué es |
|---|---|---|
| `confianza.identidad`, `.datos`, `.contacto`, `.ficha` | `fusionar` | Confianza de que los registros unidos son el mismo negocio, media ponderada de los datos, de la mejor vía de contacto, y la total |
| `ids_fuente`, `ids_anteriores`, `sedes_misma_empresa` | `fusionar` | Registros de origen, ids absorbidos por una fusión y otros locales con el mismo CIF |
| `marca`, `sobre_tope_marca` | `fusionar` | Marca a la que pertenece y si pasa del `tope_por_marca` |
| `email_verificacion` | `verificar` | Detalle de las capas, MX, proveedor, motivo y fecha |
| `puntuacion_desglose`, `apertura`, `apertura_senal`, `apertura_evidencia`, `fuera_por_tope` | `puntuar` | Puntos de cada bloque, frase de apertura, la señal que la habilita y su enlace |
| `parecido`, `parecido_razones`, `parecido_desglose` | `parecidos` | Parecido a tus mejores clientes |
| `franja_recomendada` | `canal` | Mejor franja según el tipo de negocio |

## Cómo sé que un dato es de fiar

Cuatro cosas lo dicen: la procedencia, la confianza, el estado y la edad.

**Procedencia.** Todo teléfono, email, web, WhatsApp, CIF, razón social y decisor entra con una anotación en `procedencia[campo]`: valor, fuente, URL, fecha, método y confianza. La función que escribe los campos (`comun.fijar`) anota siempre la procedencia, aunque el valor no gane, y nunca borra la anterior. El valor principal solo se sustituye si la confianza nueva es mayor que la del actual. El método dice cómo se obtuvo: `api`, `volcado`, `scrape_estructurado`, `regex`, `llm`, `inferido` o `manual`. Un dato sin fuente y sin fecha no pasa el gate.

**Confianza de cada dato** `= prior de la fuente × decaimiento por edad × factor del método × verificación`, con máximo 0,99.

- Prior por fuente (por ejemplo, para el teléfono): web del propio negocio 0,85; Google Maps 0,80; datos digitales 0,70; OpenStreetMap 0,65; datos abiertos e internacional 0,60; Overture y directorios 0,55; BORME y BDNS 0 (no dan teléfono). Dato escrito a mano: 0,95.
- Decaimiento: `0,5 ^ (edad / vida media)`, con un mínimo de 0,2. La edad es la de la captura. Vida media en días: teléfono 540, web 720, email 365, decisor 365, dirección y nombre 1.500, razón social 3.000, CIF 9.999. Sin fecha, se toman 730 días de edad.
- Método: `api` 1,0; `manual` 1,0; `volcado` 0,95; `scrape_estructurado` 0,9; `regex` 0,8; `llm` 0,7; `inferido` 0,5.
- Verificación: un email con MX vale ×1,0, sin MX ×0,3, sin comprobar ×0,8; un teléfono especial ×0,5. Al verificar, un email `sin-MX` o `desechable` multiplica su confianza por 0,3 y uno de sintaxis inválida por 0.
- Dentro de una familia de fuentes (por ejemplo, un mapa y sus copias) se toma el máximo; entre familias se combina con «ruido o» (varias fuentes independientes que coinciden suben la confianza); si hay un valor rival, la del ganador baja.

**Confianza de la ficha** `= existencia × identidad × datos`.

- Existencia: 0,60 + 0,10 por cada familia de fuentes distinta que vio al negocio, con tope de 0,95 (una familia: 0,70; dos: 0,80; tres: 0,90). Se multiplica por 0,3 si alguna fuente dice que cerró y no hay un dato más fresco que lo desmienta.
- Identidad: la probabilidad del peor enlace entre los registros unidos (una curva a ojo, sin calibrar: puntuación de par 9 es 0,86, 5 es 0,50, 2 es 0,20). Un negocio de un solo registro tiene 1,0.
- Datos: media ponderada de la confianza de nombre (0,15), teléfono (0,30), web (0,15), dirección (0,20), email (0,10), CIF (0,05) y decisor (0,05).

**Estados.** `email_estado` dice qué se pudo comprobar del email. `estado_ficha` dice si el negocio está activo, puede haber cerrado o tiene datos de más de 180 días. `enlace` dice si se unieron registros con seguridad o con duda. `telefono_tipo` distingue móvil, fijo y tarifa especial. `es_persona_fisica` vacío se trata como autónomo. Una señal sin enlace de evidencia o sin fuente cuenta la mitad y no habilita frase de apertura.

**Edad.** Un dato con más de 90 días se reverifica (email) y con más de 180 no entra en ruta ni se recomienda visitar. Un decisor de más de 365 días se descarta y se vuelve a pedir. Los datos que dependen de la fecha de la fuente (señales) caducan según su ventana.

**Dos reglas de fondo.** Un dato falso es peor que ninguno: si no se encontró, la ficha lo dice. Y la autoridad es siempre la fuente original: si un número decide dinero, se verifica en ella.

## Qué comprueba el gate

`cz check` hace nueve comprobaciones (`scripts/check.py`). Ninguna usa red.

| # | Nombre | Qué comprueba |
|---|---|---|
| 1 | procedencia | Todo teléfono, email, web, WhatsApp, CIF, razón social y decisor con valor tiene procedencia con fuente y fecha, y esa procedencia corresponde al valor que hay en la ficha |
| 2 | teléfono | Los teléfonos están en E.164 válido y ninguno especial (80x, 90x, 400) es el principal |
| 3 | email sin estado | Todo email tiene `email_estado` |
| 4 | whatsapp | Solo hay WhatsApp si hay procedencia de publicación propia (`wa.me`, `api.whatsapp.com`, etiqueta de OpenStreetMap...), nunca deducido de que el número sea móvil. Los métodos `inferido` y `llm` no lo prueban |
| 5 | excluidos | Ninguna ficha con `no_contactar`, ni en `exclusion.csv`, ni NO_CONTACTAR en el pipeline aparece en una ruta, una hoja de llamadas, el pipeline activo, un export o un borrador |
| 6 | canal ilegal | En España ningún canal recomendado es email ni WhatsApp sin relación previa o consentimiento apuntados, ni en la ficha ni en la próxima acción del pipeline |
| 7 | caducada en ruta | Ninguna ficha caducada (estado `caducada` o más de 180 días) en una ruta |
| 8 | borrador | Los borradores (`salida/borradores/*.md`) no tienen plantillas a medio rellenar (`{{ }}`, `{% %}`, `${...}`, `{nombre}`, `<NOMBRE>`, `[NOMBRE]`, `XXX`, `TODO`, `____`), no traen cifras, nombres propios, emails ni webs que no estén en la ficha o en `negocio.md`, y llevan «bajo tu responsabilidad» y su motivo legal cuando son email o WhatsApp en frío |
| 9 | atribución | Las atribuciones de las fuentes usadas aparecen en el tablero |

El estado final es `completo` si pudo mirar todo, `parcial` si algo no se pudo mirar (por ejemplo, no hay tablero o hoja que revisar) y `no evaluado` si no hay fichas o si la propia comprobación se rompe (un fallo del gate nunca pasa por «todo bien»).
