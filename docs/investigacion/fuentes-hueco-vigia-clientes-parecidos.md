---
titulo: Fuentes y diseño del hueco "modo vigía" y "encuéntrame más como este cliente"
fecha: 2026-11-22
---

# Modo vigía y lookalike: recetas, estado persistente y resultados medidos

Todo lo marcado «probado» se ha lanzado hoy (2026-11-22) con GET desde un Mac, con `User-Agent` identificado y pausas de 1-2 s. Lo no probado dice «sin comprobar». No hay datos personales: los ejemplos de empresas están anonimizados y los nombres de administradores del BORME no se guardan (ver trampas).

## 1. Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba (hoy) | Condiciones de uso |
|---|---|---|---|---|---|
| BORME sumario diario (API datos abiertos BOE) | ES | Constituciones, cambios, disoluciones, con CNAE, domicilio, capital, por provincia | 0 | funciona-sin-clave (200, 43 KB; sábado/domingo 404) | Reutilización libre con cita de fuente (aviso legal BOE) |
| BORME RSS `boe.es/rss/borme.php` | ES | Lo mismo como lista de items por provincia | 0 | funciona-sin-clave (ISO-8859-1) | Igual |
| BDNS concesiones (infosubvenciones) | ES | Quién ha recibido subvención, importe, convocatoria | 0 | funciona-sin-clave (pageSize 1000 en 0,4 s) | Aviso legal propio: restricciones de reutilización; datos pueden corregirse después; pueden limitar acceso a la API si hay abuso |
| BDNS convocatorias | ES | Ayudas abiertas (lead por oportunidad) | 0 | funciona-sin-clave | Igual |
| PLACSP feeds Atom (licitaciones / adjudicaciones) | ES | Licitaciones y adjudicatarios, 500 entradas por fichero, enlace `next` | 0 | necesita-navegador: `curl` falla por cadena TLS ("self signed certificate in certificate chain"); WebFetch sí llegó al feed pero respondió >10 MB. No se desactivó la verificación TLS | Datos abiertos (OpenPLACSP); especificación de sindicación 1.3 en hacienda.gob.es |
| Overpass `newer:` | Global | Elementos OSM modificados desde una fecha | 0 | funciona-sin-clave (40 s para una ciudad; hubo un momento de "at capacity") | ODbL; servidor público compartido, fair use |
| Overpass `adiff:` | Global | Diff antes/después (modify/create/delete) | 0 | funciona-sin-clave (61 s) | Igual |
| OSM API changesets por bbox | Global | Quién editó qué zona y cuándo (señal de actividad, no de negocio) | 0 | funciona-sin-clave | ODbL; contiene nombres de usuario: no guardarlos |
| crt.sh | Global | Certificados nuevos por dominio | 0 | parcial: `%.es` entero da timeout (60 s); `%25.dominio.es` funciona (0,2-0,3 s); `%` en medio da "Unsupported use of '%'"; un 502 puntual | Servicio gratuito sin SLA |
| BOCM RSS `bocm.es/boletines.rss` | ES (Madrid) | Un item por boletín diario con enlace al sumario | 0 | funciona-sin-clave (52 KB) | Sin comprobar condiciones |
| BOP Barcelona (diba.cat) / DOGC RSS | ES | Boletines provinciales/autonómicos | 0 | URLs RSS probadas dan 404 (hay que descubrir el feed real; sin comprobar) | Sin comprobar |
| BOP Valladolid y BOP Zaragoza | ES | Boletines provinciales | 0 | bloqueada en este equipo: fallo TLS como PLACSP | Sin comprobar |
| Google News RSS (`news.google.com/rss/search`) | ES | Titulares de prensa local por consulta (p. ej. "nueva apertura" + ciudad) | 0 | funciona-sin-clave (2 items en 7 días para Valladolid, enlaces redirigidos) | Uso personal de RSS; sin garantía; sin comprobar términos para uso comercial |
| RSS de prensa local (El Norte de Castilla) | ES | Portada | 0 | funciona-sin-clave (35 KB); Heraldo `/rss/portada.xml` 404 | Sin comprobar |
| Ofertas de empleo (InfoJobs `/ofertas-trabajo/rss`) | ES | Señal de contratación | 0 | bloqueada: devuelve HTML, no RSS | Sin comprobar |
| WebSearch (directorios tipo Doctoralia) | ES | Candidatos con señales (cita online, precios) | 0 | funciona-sin-clave (14 enlaces, sin paginar) | Términos de cada directorio |

## 2. Detalle por fuente y consulta exacta que funcionó

### 2.1 BORME sumario diario

```
GET https://www.boe.es/datosabiertos/api/borme/sumario/20261120
Accept: application/xml
```
- 20261120 (viernes): 200. 20261121 y 20261122 (sábado y domingo): 404 con cuerpo de 170 bytes. Regla: 404 en fin de semana/festivo = "no hay boletín", no error.
- El sumario trae 31 items de sección A, uno por provincia (`ARABA/ÁLAVA`, `ALICANTE/ALACANT`, `MADRID`, `VALLADOLID`...). El item da `identificador`, `titulo` (provincia), y `url_xml`.
- Recorte:
```xml
<item><identificador>BORME-A-2026-223-03</identificador><titulo>ALICANTE/ALACANT</titulo>
<url_xml>https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-223-03</url_xml></item>
```
- Detalle por provincia: `GET https://www.boe.es/diario_borme/xml.php?id=BORME-A-2026-223-03` (200, 38 KB). Cada acto es un `<p class="articulo">NNNN - RAZÓN SOCIAL SL.</p>` seguido de `<p class="parrafo">` con el texto. Recuento en ese fichero: 93 actos, 33 con "Constitución", 22 "Declaración de unipersonalidad", 8 "Cambio de domicilio social", 6 "Disolución", 4 "Cambio de objeto social".
- Recorte anonimizado de una constitución: `Constitución. Comienzo de operaciones: 1.12.26. Objeto social: Comercio al por menor de prendas de vestir -CNAE 4771-. ... Domicilio: AVDA X 20 ENTLO B (ALICANTE). Capital: 3.000,00 Euros. ... Datos registrales. S 8 , H A 209375, I/A 1 (13.11.26).`
- El CNAE sale en el texto entre guiones (`-CNAE 4771-`): regex `-CNAE (\d{4})-`.
- Cursor: fecha de publicación (YYYYMMDD) + id del item. Idempotente: se puede reprocesar el mismo día sin duplicar si la clave es `BORME-A-AAAA-NNN-PP` + número de acto.
- Vigía: 1 GET de sumario + N GET (solo provincias elegidas). Frecuencia: diaria laborable, a partir de las 8:00 (la ficha XML marcaba actualización 07:18).
- Valor para cazaleads: empresa recién constituida con CNAE y domicilio = lead con dolor claro (necesita web, gestoría, rotulación...). Aún no tiene contacto: hay que enriquecer por nombre + ciudad en búsqueda web.

### 2.2 BORME RSS
`GET https://www.boe.es/rss/borme.php` (200, 46 KB, ISO-8859-1: decodificar con `iso-8859-1`). Items: primero `Sumario`, luego uno por provincia con `pubDate`. Sirve como sondeo barato "¿ya hay boletín de hoy?".

### 2.3 BDNS concesiones y convocatorias
```
GET https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?fechaDesde=20/11/2026&fechaHasta=21/11/2026&pageSize=1000&page=0&vpd=GE
```
- Fechas `dd/mm/aaaa`. 200 en 0,37 s, 370 KB, 485 concesiones (`totalElements` 485, `numberOfElements` 485). Hay `page` para paginar.
- Campos: `id`, `codConcesion`, `fechaConcesion`, `beneficiario` ("NIF NOMBRE"), `importe`, `instrumento`, `convocatoria`, `nivel1/2/3` (administración), `fechaAlta`.
- Recorte: `{"id":159918914,"codConcesion":"SB159918914","fechaConcesion":"2026-11-20","beneficiario":"P0000000X AJUNTAMENT DE EJEMPLO","importe":80000,"nivel1":"AUTONOMICA","nivel2":"CATALUÑA","fechaAlta":"2026-11-21"}`
- Cursor: `id` (creciente) o `fechaAlta`. Mejor `fechaAlta`: los datos llegan con retraso (concesión del 20, alta del 21) y se corrigen después.
- Convocatorias: `/bdnstrans/api/convocatorias/busqueda?fechaDesde=...&fechaHasta=...&pageSize=1&page=0` → 322 el 20-21/11. Campos `numeroConvocatoria`, `descripcion`, `nivel1..3`, `fechaRecepcion`.
- Filtrar a empresas: en la muestra de 485, 280 beneficiarios no empiezan por letra (sin comprobar el formato exacto, probable NIF de persona física enmascarado o numérico) y el resto sí (Q, B, P, G, A, S, R). Quedarse solo con NIF que empiece por A/B (sociedades) y descartar el resto de entrada: evita datos de personas físicas.
- Frecuencia: diaria. Aviso legal: citar BDNS y no presentar los datos como definitivos.

### 2.3b PLACSP Atom
- Feed documentado: `https://contrataciondelestado.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom` (la URL aparece en el catálogo datos.gob.es; adjudicaciones y plataformas agregadas tienen sus propios números de sindicación: sin comprobar).
- Hoy: `curl` → fallo de verificación de certificado, 000, sin bytes. No se evitó (no se usó `-k`). WebFetch conectó pero abortó por superar 10 MB. Estado: necesita-navegador o un bundle de CA con el intermedio de la FNMT/ACCV.
- Según la página de Hacienda: se actualiza a diario, ≤500 entradas por fichero y enlace `next` hacia el siguiente. La especificación 1.3 es la autoridad (sin comprobar `rel="next"` vs `ref="next"`).
- Diseño vigía: guardar `updated` del feed y el `id` de cada `entry`; parar de seguir `next` cuando todas las entradas de una página sean `updated` ≤ cursor.
- Hubo incidencias reportadas de ficheros incompletos (según datos.gob.es): validar recuento.

### 2.4 Overpass: `newer:`, `adiff:` y trampas
```
[out:json][timeout:60];area["name"="Valladolid"]["admin_level"="8"]->.a;
nwr(area.a)["shop"="bakery"](newer:"2026-11-01T00:00:00Z");out center tags 5;
```
- 200 en 39,6 s; 2 elementos (uno con `check_date`, otro con dirección). `newer` incluye cualquier edición, no solo "negocio nuevo": hay que comparar con el estado propio para saber si es nuevo (ver 3).
- `adiff` (con `[out:xml]`, `out meta`):
```
[out:xml][timeout:90][adiff:"2026-11-01T00:00:00Z"];
area["name"="Valladolid"]["admin_level"="8"]["wikidata"="Q8356"]->.a;
nwr(area.a)["shop"="bakery"];out meta 4;
```
- 61 s, devuelve `<action type="modify"><old>...</old><new>...</new></action>`; `create` y `delete` también. Ejemplo recortado: un `modify` donde el nodo antiguo y el nuevo difieren solo en `wheelchair` y `check_date`.
- Con el mismo adiff pero fecha 15/11 la respuesta salió vacía: normal si no hubo cambios.
- Los atributos `user`/`uid` aparecen en `out meta`: descartarlos al guardar.
- Límites: servidor público; `/api/status` respondió "This Overpass API server is currently at capacity" en un momento. Política: pocas consultas, `timeout` explícito, reintentar con espera creciente.
- Trampa fuerte (medida): `area["name"="Valladolid"]["admin_level"="8"]` sin `wikidata` coge también el Valladolid de México; en la prueba de lookalike aparecían candidatos a 7.971 km de la semilla. Fijar siempre `wikidata=` o `ISO3166-2`/`is_in`.

### 2.5 OSM changesets por bbox
```
GET https://api.openstreetmap.org/api/0.6/changesets?bbox=-4.80,41.58,-4.65,41.70&time=2026-11-15&closed=true&limit=3
```
200, XML. Da `created_at`, `changes_count`, `created_count`, `min_lat..max_lon` y un `comment` ("Updated a restaurant"). Útil solo como termómetro de zonas activas; mejor `adiff` para saber qué cambió. Incluye `user`: no guardar.

### 2.6 crt.sh
- `GET https://crt.sh/?q=%25.bocm.es&output=json&exclude=expired&deduplicate=Y` → 200, JSON con `common_name`, `name_value`, `not_before`, `not_after`, `id`.
- `?q=%25.es&output=json&exclude=expired` → timeout a 60 s (HTTP 000). `?q=%25fontaneria%25.es` → "Unsupported use of '%'". `?q=%25.madrid` → 502 una vez.
- No hay filtro de fecha en la API JSON: cursor = mayor `id` visto o `not_before`, filtrado en local. Conclusión: crt.sh no sirve como vigía masivo por TLD. Sí sirve por dominio concreto (¿ha renovado/cambiado su web?). Para un flujo global haría falta CertStream (websocket, demonio): descartado, rompe la regla "sin demonio".

### 2.7 Boletines provinciales y prensa
- BOCM: `https://www.bocm.es/boletines.rss` 200, un `<item>` por boletín: `BOCM - Nº 280`, enlace `https://www.bocm.es/boletin/bocm-20261121-280`. Solo avisa de que hay boletín; los anuncios hay que abrirlos (sin comprobar).
- `diba.cat/en/web/bop/rss` 404, `dogc.gencat.cat/es/pdogc_canals_interns/pdogc_rss/` 404. Sin comprobar dónde está el feed real: receta con navegador.
- BOP Valladolid y BOP Zaragoza: fallo TLS en este equipo (000).
- Prensa: `https://www.elnortedecastilla.es/rss/2.0/portada` 200. `https://news.google.com/rss/search?q=%22nueva+apertura%22+Valladolid+when:7d&hl=es&gl=ES&ceid=ES:es` 200 con 2 items; el `link` es una redirección de Google, no la noticia.
- Empleo: InfoJobs `/ofertas-trabajo/rss` devuelve HTML. Sin comprobar alternativas (SEPE `/HomeSepe/rss.html` 404).

## 3. Diseño del vigía (sin demonio, sin enviar nada)

### Estado persistente: SQLite local `vigia.db` (Python estándar `sqlite3`)

```
cursor(fuente TEXT PK, valor TEXT, actualizado TEXT)      -- p. ej. borme -> 20261120
ficha(id TEXT PK, fuente TEXT, hash TEXT, estado TEXT,
      primera_vez TEXT, ultima_vez TEXT, no_visto INT, reintentar_tras TEXT, json TEXT)
evento(id INTEGER PK, ficha_id TEXT, tipo TEXT, fecha TEXT, detalle TEXT)   -- nuevo/cambiado/desaparecido
```
- `id` = clave estable por fuente (`borme:BORME-A-2026-223-03:523344`, `bdns:SB159918914`, `osm:n12345`).
- `hash` = sha1 de los campos relevantes normalizados (nombre, dirección, teléfono, web, tags OSM filtrados), sin `timestamp`, `version`, `user`.
- Estados: `nuevo`, `igual`, `cambiado`, `desaparecido`, `reintentar_mas_tarde`.
- Regla de desaparición: no se marca `desaparecido` al primer fallo; `no_visto += 1` y a 2 sondeos consecutivos completos sin verse → `desaparecido`. En fuentes con ventana (BDNS por fecha) no aplica desaparición: solo `nuevo`.

### Frecuencia recomendada
| Fuente | Frecuencia | Cursor |
|---|---|---|
| BORME | diaria laborable | fecha |
| BDNS concesiones | diaria (por `fechaAlta`) | fecha |
| PLACSP | diaria | `updated` del feed |
| Overpass newer/adiff | semanal por ciudad y categoría | fecha ISO |
| crt.sh | solo bajo demanda por dominio | `id` |
| BOCM/otros boletines | diaria | nº boletín |
| Prensa RSS | semanal | `guid` |

### Pseudocódigo (Python estándar; no ejecutado en su totalidad, la lógica de diff es la parte no probada)

```python
import sqlite3, hashlib, json, time, datetime as dt, urllib.request, urllib.error

UA = "cazaleads/0.1 (vigia local; GET)"
def get(url, data=None, t=60):
    r = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    return urllib.request.urlopen(r, timeout=t).read()

def h(d): return hashlib.sha1(json.dumps(d, sort_keys=True).encode()).hexdigest()

def sync(db, fuente, items, completo):          # items: {id: dict}
    hoy = dt.date.today().isoformat(); vistos = set()
    for id_, d in items.items():
        vistos.add(id_); nh = h(d)
        fila = db.execute("select hash from ficha where id=?", (id_,)).fetchone()
        if not fila:
            db.execute("insert into ficha values(?,?,?,?,?,?,0,null,?)", (id_, fuente, nh, "nuevo", hoy, hoy, json.dumps(d)))
            db.execute("insert into evento(ficha_id,tipo,fecha) values(?,?,?)", (id_, "nuevo", hoy))
        elif fila[0] != nh:
            db.execute("update ficha set hash=?,estado='cambiado',ultima_vez=?,no_visto=0,json=? where id=?", (nh, hoy, json.dumps(d), id_))
            db.execute("insert into evento(ficha_id,tipo,fecha) values(?,?,?)", (id_, "cambiado", hoy))
        else:
            db.execute("update ficha set estado='igual',ultima_vez=?,no_visto=0 where id=?", (hoy, id_))
    if completo:                                # solo si el sondeo cubrió todo el universo
        for (id_,) in db.execute("select id from ficha where fuente=? and estado!='desaparecido'", (fuente,)).fetchall():
            if id_ not in vistos:
                db.execute("update ficha set no_visto=no_visto+1 where id=?", (id_,))
                db.execute("update ficha set estado='desaparecido' where id=? and no_visto>=2", (id_,))
    db.commit()

def borme_dia(db, fecha):                       # fecha 'YYYYMMDD'
    try: xml = get(f"https://www.boe.es/datosabiertos/api/borme/sumario/{fecha}")
    except urllib.error.HTTPError as e:
        if e.code == 404: return None           # fin de semana o festivo
        raise
    # parsear con xml.etree: items de seccion A -> url_xml -> actos por <p class="articulo">
    # emitir {id: {razon, cnae, domicilio, capital, tipo_acto}}  (sin nombres de personas)
    ...

def bdns_dia(db, desde, hasta):
    p = 0; items = {}
    while True:
        j = json.loads(get(f"https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda?fechaDesde={desde}&fechaHasta={hasta}&pageSize=1000&page={p}&vpd=GE"))
        for c in j["content"]:
            if c["beneficiario"][:1] in "AB":    # solo sociedades
                items["bdns:" + c["codConcesion"]] = {k: c[k] for k in ("beneficiario","importe","convocatoria","nivel2","fechaAlta")}
        if j["last"]: break
        p += 1; time.sleep(1)
    sync(db, "bdns", items, completo=False)
```

### Cómo lo lanza el usuario (la skill nunca envía nada)
1. Manual: `python3 cazaleads.py vigia --fuentes borme,bdns --desde ultimo` imprime el informe "nuevos / cambiados / desaparecidos" y escribe el JSON de salida.
2. Cron local o launchd: la misma línea a las 09:00; el informe se guarda en una carpeta, no se manda.
3. Rutina de Claude Code programada: el prompt abre el informe y propone fichas para revisión. Salvaguarda: la rutina solo lee `vigia.db` y escribe un markdown; no tiene canal de salida.
- Si una fuente falla se guarda `reintentar_mas_tarde` con `reintentar_tras` (fecha) y el cursor NO avanza.

## 4. Lookalike

### 4.1 Perfil de semilla (1-5 clientes: dominio y ciudad)
Campos: categoría OSM (`shop`/`healthcare`...), CNAE (si hay en BORME), tecnología web (WordPress, Wix, Shopify...), señales (WhatsApp `wa.me`, reserva/cita previa, carrito, redes), tamaño proxy (nº de tags OSM, `opening_hours`, `phone`, `brand/operator`), zona (lat/lon, distancia). Con varias semillas: la categoría y CNAE más frecuentes, mediana de tags y distancia al centroide.

### 4.2 Puntuación transparente (0-100)
| Componente | Puntos | Regla |
|---|---|---|
| Categoría | 30 | igual a la semilla |
| Tecnología web | 15 | mismo CMS (solo si hay web accesible en ambas) |
| Zona | 15 | `15 * max(0, 1 - km/10)` |
| Tamaño | 15 | 7,5 mismo `brand` + 3,75 mismo horario + 3,75 si diferencia de tags ≤3 |
| Señales | 15 | proporción de coincidencia en WhatsApp/reserva/carrito |
| Web | 10 | tiene o no tiene web igual que la semilla |
Cada candidato guarda el desglose de puntos: se puede explicar al usuario por qué entra.

### 4.3 Búsqueda de candidatos
1. Overpass por categoría y ciudad (con `wikidata` fijado): `nwr(area.a)["shop"="bakery"]["name"];out center tags 120;`
2. Directorios y web: WebSearch, p. ej. «clínica de fisioterapia Zaragoza centro con cita online Doctoralia» devolvió 14 enlaces de Doctoralia/Topdoctors y un resumen con 6 clínicas con precio y teléfono visibles en el directorio. No se paginó ni se extrajo con código.
3. Enriquecimiento: GET a la home de cada candidato con web (pausa 0,5 s).

### 4.4 Prueba con 3 semillas de sectores distintos
Script en Python estándar con el score anterior, ejecutado hoy. Semillas elegidas como el primer negocio con web+horario+teléfono (si no, el primero con web). Anonimizadas como A, B, C.

| Semilla | Sector, ciudad | Negocios en OSM con nombre | Con web en OSM | Candidatos con web comprobada | Semilla con web accesible |
|---|---|---|---|---|---|
| A | pastelería/panadería, Valladolid | 83 | 3 (3,6 %) | 2 | sí |
| B | fisioterapia, Zaragoza | 32 | 6 (19 %) | 4 | sí |
| C | taller mecánico, Sevilla | 54 | 11 (20 %) | 7 | no (fallo al abrir la home) |

Revisión manual de los 10 primeros por semilla (criterio: mismo tipo de negocio, independiente, tamaño comparable; juzgado con las etiquetas OSM, sin visitar las webs):
| Semilla | Parecidos reales en el top 10 | Fallos |
|---|---|---|
| A | 7/10 | 2 eran del otro Valladolid (México, ~7.971 km) y 1 era un expendio de pan de marca (no parecido) |
| B | 9/10 | 1 dudoso (centro "holístico", sin confirmar que sea fisioterapia) |
| C | 7/10 | 1 franquicia con marca, 1 especialista en lunas, 1 cadena (Aurgi) |
Total: 23/30 (77 %). Si se arregla el filtro de ciudad (wikidata), A sube a 8/8 válidos en el top (los 2 erróneos desaparecen).
- Cadenas (Midas, Bosch Car Service, Santagloria, Granier) quedaron al final del ranking, como se pretende (marca/operador resta puntos de tamaño).
- Honestidad sobre el valor añadido: la categoría ya filtra mucho, así que la línea base de "parecido" es alta. Lo que aporta el score es bajar cadenas y entradas fantasma y subir las que tienen teléfono, horario y web (más contactables). No se midió contra una línea base aleatoria.
- Limitación principal medida: solo 3,6 % a 20 % de los negocios OSM tienen web. La parte de tecnología y señales casi no se puede usar sin enriquecer por búsqueda web. Con tan pocos datos, el 30 % de peso de la categoría y el 15 % de zona dominan el ranking.
- Muestra pequeña (3 semillas, 10 candidatos cada una): no sacar conclusiones estadísticas.

### 4.5 Decaimiento de fichas y "reintentar más tarde"
```python
EDAD_REVERIFICAR = (90, 180)   # días

def estado_ficha(f, hoy):
    edad = (hoy - f["ultima_verificacion"]).days
    if f["estado"] == "reintentar_mas_tarde" and hoy >= f["reintentar_tras"]: return "reverificar"
    if edad >= 180: return "caducada"        # no usar para canal sin reverificar
    if edad >= 90:  return "reverificar"     # volver a comprobar teléfono/web
    return "vigente"

def al_fallar(f, motivo, hoy):               # timeout, 5xx, Overpass lleno
    f["estado"] = "reintentar_mas_tarde"
    f["reintentar_tras"] = hoy + dt.timedelta(days=min(2 ** f["fallos"], 30))
    f["fallos"] += 1                         # backoff 1,2,4... hasta 30 días
```
A 90 días: re-verificar web/teléfono (barato). A 180: la ficha se marca `caducada` y no entra en una ruta hasta reverificar. Estos umbrales son propuesta, no medidos.

## 5. Recomendación

**Entran como conector en código (Python estándar, sin clave):**
- BORME (sumario + XML por provincia): valor alto para negocios recién creados, estructurado.
- BDNS concesiones/convocatorias: JSON limpio, paginable, rápido.
- Overpass `newer`/`adiff` + lookalike por categoría: funciona, con el filtro de ciudad por `wikidata`.
- RSS genérico (BORME RSS, BOCM, prensa local, Google News RSS) con un lector Atom/RSS mínimo.

**Receta con navegador (o con bundle de certificados del usuario):**
- PLACSP Atom (fallo TLS con `curl`; ficheros >10 MB).
- BOP provinciales (Valladolid, Zaragoza con fallo TLS; Barcelona/DOGC sin feed localizado).
- Directorios (Doctoralia, etc.) para enriquecer candidatos lookalike.
- crt.sh solo por dominio concreto.

**Se descartan:** crt.sh como vigía por TLD (timeout), CertStream (demonio), InfoJobs RSS (devuelve HTML), changesets OSM como fuente de leads (solo ruido), cualquier forma de desactivar la verificación TLS.

## 6. Trampas
- BORME: no hay boletín fines de semana (404). Los actos incluyen nombres de administradores y socios: **no guardarlos** (RGPD); guardar razón social, CNAE, domicilio, capital, tipo de acto.
- BORME: el CNAE va dentro del texto libre; una empresa puede tener varios.
- BDNS: los beneficiarios con letra distinta de A/B pueden ser asociaciones, administraciones o personas físicas; los datos cambian después de publicarse; el aviso legal restringe reutilización y pueden limitar la API.
- PLACSP: error de cadena TLS en cliente estándar; no desactivar verificación; fichero grande.
- Overpass: lento (40-60 s por ciudad), a veces "at capacity"; `newer` incluye ediciones triviales (`check_date`, `wheelchair`); sin `wikidata` el área puede ser otra ciudad homónima (medido: 7.971 km); `out meta` trae usuarios.
- OSM tiene pocas webs: no confiar en señales web sin enriquecer.
- crt.sh: `%` solo al principio; TLD entero = timeout; sin filtro por fecha; 502 puntuales.
- Google News RSS: enlaces de redirección y pocas noticias; no es exhaustivo.
- RSS de boletines: muchos solo avisan de que hay boletín, no listan anuncios.
- Todo ejemplo anonimizado; la ficha no contiene nombres de personas.

## 7. Qué hace esta skill con esto, en una frase
Cazaleads vigía vuelve a las mismas fuentes cada día o semana, guarda lo visto en `vigia.db` y devuelve solo lo nuevo, lo cambiado y lo desaparecido; cazaleads lookalike toma 1-5 clientes y devuelve negocios parecidos con una puntuación explicada. Ninguno envía nada: solo dejan un informe para que el usuario decida.
