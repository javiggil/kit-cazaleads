"""Fuente genérica de portales de datos abiertos: Socrata, Opendatasoft, CKAN y ficheros directos.

Qué hace
    Un solo conector que lee cualquier conjunto de datos abiertos descrito en
    fuentes/catalogo_datos_abiertos.json (registros sectoriales de las comunidades, censos
    comerciales, registros mercantiles de fuera...) y entrega registros crudos (contratos §3).
    Cuatro tecnologías, todas con la biblioteca estándar y la red de comun.http_get:
      socrata       API SODA (Cataluña, Colombia, estados de EE. UU.)         /resource/<id>.json
      opendatasoft  API Explore v2.1 (Castilla y León)                        /catalog/datasets/<id>/records
      ckan          CKAN datastore_search (Madrid, Barcelona, Valencia, CRO)  /api/3/action/datastore_search
      ckan_descarga CSV grande de un paquete CKAN, leído por trozos (Range)   (censo de locales de Madrid)
      fichero       descarga directa csv / xlsx / json (RII instaladores de gas)
    Para añadir un portal basta una entrada en el JSON (ver «Cómo añadir un conjunto»).

Uso
    python3 scripts/cz.py categorias --fuente datos_abiertos "dentista"
    python3 scripts/cz.py buscar --fuente datos_abiertos --zona Girona --cat cat-instaladores-industriales/gas
    python3 scripts/cz.py buscar --fuente datos_abiertos --provincia Segovia --texto "restaurantes"
    python3 scripts/cz.py buscar --fuente datos_abiertos --extra conjunto=rii-instaladores-gas --provincia Valencia
    Opciones propias (cz las pasa en consulta.extra):
      --conjunto ID            un conjunto concreto del catálogo (también extra.conjunto=a,b)
      --q TEXTO                búsqueda de texto libre dentro del conjunto (registros mercantiles)
      --ccaa NOMBRE            fuerza la comunidad (si no, sale de --provincia o de la zona)
      --sin-personas           descarta autónomos / personas físicas (por defecto entran marcados)
      --fichero-local RUTA     lee un fichero descargado a mano (para conjuntos cuyo robots.txt veta la
                               descarga automática: Madrid censo de locales, Aragón instaladores)
      --max-paginas N          tope de páginas por conjunto (por defecto 30)
      --ignorar-robots-api     ver «Robots» (bajo tu responsabilidad)
    Suelta, sin cz: python3 fuentes/datos_abiertos.py --listar | --categorias TEXTO | --probar ID

Cómo elige conjuntos (buscar)
    1. consulta.extra.conjunto=<id>[,<id>]  (o categorias con claves «id» o «id/subsector»).
    2. Si no, los del catálogo que casen con país, comunidad y sector:
       - país: consulta.pais, el de la zona o ES.
       - comunidad: extra.ccaa, o la de --provincia (tabla de provincias), o la que contenga la zona.
       - sector: palabras de categorias/texto contra el sector, las palabras y los subsectores de cada
         conjunto (la misma lógica que categorias()). Sin sector pedido entran todos los del territorio.
       - los registros mercantiles (busca_texto) entran si pides texto y el país casa.
    El límite se reparte a partes iguales entre los conjuntos elegidos.

Filtros geográficos (se aplican en el servidor cuando el portal lo permite y SIEMPRE otra vez aquí)
    municipio y provincia se comparan sin tildes ni mayúsculas, exactos. cp. bbox / lat-lon-radio.
    Con --zona sin más: primero municipio = nombre de la zona, si no da nada provincia, si no la caja de
    la zona. Si el conjunto no sabe filtrar por lo que pides, se salta y se dice por qué.
    Los datos sin coordenadas (RII, instaladores...) ignoran la caja; úsalos con municipio o provincia.
    En CKAN y Socrata las tildes del municipio pueden importar en el servidor: Socrata se tolera con
    comodines; en CKAN se prueban «tal cual» y el nombre que da Nominatim para la zona.

Mapeo tolerante de columnas
    El JSON dice qué columna del portal va a qué campo crudo, con varios candidatos por campo. Los
    nombres se comparan sin tildes, mayúsculas, espacios ni signos (así «Teléfono\\t», «TELEFONO» y
    «telefono» son la misma). Admite rutas con puntos («localizacion.lat», «geo.coordinates.0»),
    uniones de columnas, una columna de «banderas» Sí/No para la especialidad y UTM -> lat/lon. Si el
    portal cambia de columnas y no se encuentra el nombre, se intenta adivinar y, si no, el conjunto se
    anota como error («mapeo roto») con las columnas vistas, sin romper a los demás.
    Los vacíos falsos («-», «0», «None», «No se consiente la publicación», «NO REPORTA») se tratan
    como vacío (fuentes-hueco-registros-sectoriales-es.md §7 «Falsos vacíos»).

Personas físicas (fuentes-hueco-registros-sectoriales-es.md §7 «RGPD y personas físicas»; contratos §8.3)
    Entran marcadas es_persona_fisica=true (por el documento: DNI/NIE; por una columna; o por el formato
    «Apellidos, Nombre») y SIN guardar su NIF/DNI/cédula. extra.contacto_publicado indica si el registro
    trae algún teléfono, email o web. Con --sin-personas se descartan.

Robots (desviación consciente, ver también las notas de cada conjunto)
    Muchos portales publican «Disallow: /api/» (CyL, CRO, Valencia), «Disallow: /data/api*» (Barcelona) o
    «Disallow: /» para los rastreadores sin nombre (Madrid). Es la regla por defecto de CKAN y
    Opendatasoft, pero aquí se respeta: por defecto NO se llama a una ruta que el robots.txt prohíbe, y el
    conjunto se salta anotando el motivo («robots»). Quien decide que esas APIs abiertas, que son la vía
    documentada para reutilizar los datos, se usen igualmente, lo activa con --ignorar-robots-api
    (extra.ignorar_robots_api=1): vale solo para las APIs Socrata, Opendatasoft y CKAN, con la pausa
    mínima de 1 s y el Crawl-delay que declare el portal (hasta 12 s). Las descargas de ficheros y las
    rutas propias (Aragón «preview», censo de locales de Madrid) respetan siempre el robots.txt.
    comun.robots_permite no entiende los comodines (*, $) de robots.txt: aquí hay un comprobador propio.

Cómo añadir un conjunto (una entrada en conjuntos[] de catalogo_datos_abiertos.json)
    Campos obligatorios: id (único, minúsculas y guiones), nombre, pais, tecnologia, mapeo.nombre.
    Por tecnología:
      socrata        base (https://host), dataset (id de 9 caracteres)
      opendatasoft   base, dataset (id de texto del portal)
      ckan           base (hasta /api/3/action sin él: https://host[/ruta]), recurso (resource_id del datastore)
      ckan_descarga  base, paquete (id del paquete), recurso_nombre (nombre del recurso CSV), sep, trozo_mb
      fichero        url, formato (csv|xlsx|json), sep, codificacion, json_ruta, params
    Opcionales: ccaa («*» si es nacional), sector (lista de claves), palabras (sinónimos para la
    búsqueda), subsectores {clave: {etiqueta, palabras, filtro:[{col, op: igual|contiene|empieza|si, valor}]}},
    columnas_filtro {municipio, provincia, cp (columna o lista)}, where_fijo (Socrata/ODS, texto SQL),
    filtros_fijos {col: valor} (CKAN), filtros_cliente [{col, valores | no_vacio}], col_geo (columna de
    punto para within_box/in_bbox), cp_sin_cero, cp_numerico, sin_coordenadas, municipio_fijo, id_campo,
    campo_fecha, fecha_dato, agrupar_por, persona_fisica {por: nif|columna|nombre_apellidos, ...},
    mezcla_personas_fisicas, contacto (lista de lo que trae), licencia, atribucion, confianza,
    bbox (cobertura aproximada [sur,oeste,norte,este]), pausa, estado, notas, prueba {fecha, ok, filas}.
    mapeo: {campo_crudo: columna | [candidatas] | {"unir": [cols], "sep": " "}}; campos admitidos:
    nombre, razon_social, nif, direccion, cp, municipio, provincia, ccaa, lat, lon, telefono_1,
    telefono_2, email, web, categoria, categoria_fuente, horario, fecha_dato; extra: {clave: columna};
    utm {x, y, huso}; banderas {etiqueta: columna} (suma «etiqueta» a categoria_fuente si vale Sí).
    Después: python3 fuentes/datos_abiertos.py --probar <id> comprueba el mapeo contra la red.

Ideas de
    fuentes-hueco-registros-sectoriales-es.md §1-§7 (portales, columnas reales, falsos vacíos, personas
    físicas, límites de paginación, conector esquemático socrata()/ods()); fuentes-registros-y-datos-
    abiertos.md §2.4-§2.6 (censo de locales de Madrid, censo comercial de Barcelona, CKAN genérico);
    fuentes-hueco-registros-europa-latam.md §2.7 y §2.16 (CRO Irlanda, Socrata de EE. UU.) y §6 (trampas
    generales: validar el tipo de contenido antes de parsear); fuentes-registros-y-datos-abiertos.md
    §2.20 (Colombia).
"""
import argparse
import io
import json
import math
import os
import re
import sys
import time
import zipfile
import csv
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep + "scripts")
import comun  # noqa: E402

FUENTE_ID = "datos_abiertos"

META = {
    "id": FUENTE_ID,
    "nombre": "Portales de datos abiertos (Socrata, Opendatasoft, CKAN, ficheros)",
    "familia": "registros",
    "paises": ["*"],
    "da": ["nombre", "razon_social", "nif", "direccion", "cp", "municipio", "provincia", "telefono",
           "email", "web", "categoria", "lat", "lon"],
    "coste": "gratis",
    "requiere": [],
    "por_defecto": True,
    "licencia": "según el conjunto (CC BY, CC BY-SA, «See Terms of Use»...); va en cada registro",
    "atribucion": "cita el portal de origen de cada registro (campo atribucion del registro)",
    "condiciones": "APIs y ficheros públicos de administraciones; pausa por host, Crawl-delay y robots.txt "
                   "respetados (ver cabecera). Las licencias con atribución obligan a citar el portal.",
    "estado_prueba": "funciona-sin-clave (2026-11-22; ver estado de cada conjunto en el catálogo)",
    "notas": "Catálogo en fuentes/catalogo_datos_abiertos.json: una entrada = un conjunto nuevo. "
             "Mezcla personas físicas en varios conjuntos: se marcan, no se guardan sus NIF.",
}

RUTA_CATALOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "catalogo_datos_abiertos.json")
ENV_CATALOGO_EXTRA = "CAZALEADS_CATALOGO_DATOS"     # ruta de un JSON con más conjuntos (mismo formato)
MAX_PAGINAS_DEFECTO = 30
PAUSA_MIN = 1.0
PAUSA_MAX = 12.0

TECNOLOGIAS = ("socrata", "opendatasoft", "ckan", "ckan_descarga", "fichero")
TECNOLOGIAS_API = ("socrata", "opendatasoft", "ckan", "ckan_descarga")

# Valores que equivalen a «sin dato» en los portales (comparados en minúsculas, sin tildes).
VACIOS = {"", "-", "--", "0", "00", "none", "null", "nan", "n/a", "na", "no aplica", "no reporta", "s/d",
          "no consta", "sin dato", "sin datos", "no se consiente la publicacion", "desconocido", "ninguno"}

_STOP = {"de", "la", "el", "los", "las", "del", "para", "y", "en", "con", "sin", "un", "una", "por", "al",
         "a", "que", "es", "mi", "mis", "cerca", "zona"}

# ---------------------------------------------------------------------------
# Utilidades pequeñas
# ---------------------------------------------------------------------------


def _norm(s):
    """Minúsculas, sin tildes, solo letras y números separados por un espacio."""
    t = comun.sin_tildes(str(s if s is not None else "")).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _limpiar(v):
    """Valor de portal -> texto limpio o ''. Los vacíos falsos quedan como ''."""
    if v is None or isinstance(v, (dict, list)):
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v == int(v) and abs(v) < 1e15:
        v = int(v)
    t = str(v).replace("\t", " ").replace("\xa0", " ").strip()
    t = re.sub(r"\s+", " ", t)
    if _norm(t) in VACIOS or t.lower() in VACIOS:
        return ""
    return t


def _a_float(v):
    t = _limpiar(v)
    if not t:
        return None
    try:
        f = float(t.replace(",", "."))
    except ValueError:
        return None
    if f != f or f in (float("inf"), float("-inf")):
        return None
    return f


def _lista(v):
    if v is None:
        return []
    return list(v) if isinstance(v, (list, tuple)) else [v]


def _sql_str(v):
    return str(v).replace("'", "''")


def _ods_str(v):
    return str(v).replace("\\", "\\\\").replace('"', '\\"')


def _json_compacto(o):
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def _fecha_iso(v):
    """Fecha de un portal -> AAAA-MM-DD o ''. Entiende ISO, dd/mm/aaaa y aaaammdd."""
    t = _limpiar(v)
    if not t:
        return ""
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", t)
    if m:
        return "%s-%s-%s" % m.groups()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m:
        return "%s-%02d-%02d" % (m.group(3), int(m.group(2)), int(m.group(1)))
    m = re.match(r"^(\d{4})(\d{2})(\d{2})$", t)
    if m:
        return "%s-%s-%s" % m.groups()
    return ""


# ---------------------------------------------------------------------------
# UTM -> lat/lon (ETRS89 ~ WGS84), para el censo de locales de Madrid
# ---------------------------------------------------------------------------

def utm_a_latlon(x, y, huso=30, norte=True):
    """Coordenadas UTM (m) -> (lat, lon) en grados. Fórmulas estándar de la proyección Transversa de Mercator."""
    a = 6378137.0
    f = 1 / 298.257223563
    k0 = 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    x = float(x) - 500000.0
    y = float(y) - (0.0 if norte else 10000000.0)
    m = y / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    phi1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu)
            + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu)
            + (151 * e1 ** 3 / 96) * math.sin(6 * mu)
            + (1097 * e1 ** 4 / 512) * math.sin(8 * mu))
    s, c = math.sin(phi1), math.cos(phi1)
    n1 = a / math.sqrt(1 - e2 * s * s)
    t1 = math.tan(phi1) ** 2
    c1 = ep2 * c * c
    r1 = a * (1 - e2) / (1 - e2 * s * s) ** 1.5
    d = x / (n1 * k0)
    lat = phi1 - (n1 * math.tan(phi1) / r1) * (
        d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * ep2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * ep2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = (d - (1 + 2 * t1 + c1) * d ** 3 / 6
           + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * ep2 + 24 * t1 ** 2) * d ** 5 / 120) / c
    return math.degrees(lat), (huso * 6 - 183) + math.degrees(lon)


# ---------------------------------------------------------------------------
# Comunidades y provincias
# ---------------------------------------------------------------------------

_PROVINCIAS = {
    "Andalucía": ["almeria", "cadiz", "cordoba", "granada", "huelva", "jaen", "malaga", "sevilla"],
    "Aragón": ["huesca", "teruel", "zaragoza"],
    "Asturias": ["asturias"],
    "Baleares": ["illes balears", "baleares", "islas baleares", "mallorca"],
    "Canarias": ["las palmas", "santa cruz de tenerife", "tenerife", "gran canaria"],
    "Cantabria": ["cantabria"],
    "Castilla-La Mancha": ["albacete", "ciudad real", "cuenca", "guadalajara", "toledo"],
    "Castilla y León": ["avila", "burgos", "leon", "palencia", "salamanca", "segovia", "soria", "valladolid",
                        "zamora"],
    "Cataluña": ["barcelona", "girona", "gerona", "lleida", "lerida", "tarragona"],
    "Comunitat Valenciana": ["alicante", "alacant", "castellon", "castello", "valencia"],
    "Extremadura": ["badajoz", "caceres"],
    "Galicia": ["a coruna", "la coruna", "coruna", "lugo", "ourense", "orense", "pontevedra"],
    "La Rioja": ["la rioja", "rioja"],
    "Madrid": ["madrid"],
    "Murcia": ["murcia"],
    "Navarra": ["navarra"],
    "País Vasco": ["alava", "araba", "gipuzkoa", "guipuzcoa", "bizkaia", "vizcaya"],
    "Ceuta": ["ceuta"],
    "Melilla": ["melilla"],
}
_CCAA_ALIAS = {
    "catalunya": "Cataluña", "cataluna": "Cataluña", "comunidad valenciana": "Comunitat Valenciana",
    "valencia": "Comunitat Valenciana", "comunitat valenciana": "Comunitat Valenciana",
    "comunidad de madrid": "Madrid", "madrid": "Madrid", "euskadi": "País Vasco", "pais vasco": "País Vasco",
    "castilla leon": "Castilla y León", "castilla y leon": "Castilla y León", "cyl": "Castilla y León",
    "castilla la mancha": "Castilla-La Mancha", "illes balears": "Baleares", "islas baleares": "Baleares",
    "principado de asturias": "Asturias", "region de murcia": "Murcia",
    "comunidad foral de navarra": "Navarra", "aragon": "Aragón", "andalucia": "Andalucía",
}
for _c in _PROVINCIAS:
    _CCAA_ALIAS.setdefault(_norm(_c), _c)
_PROV_A_CCAA = {}
for _c, _ps in _PROVINCIAS.items():
    for _p in _ps:
        _PROV_A_CCAA[_p] = _c
# «valencia» y «madrid» son provincia y comunidad a la vez: la provincia manda.
_PROV_A_CCAA["valencia"] = "Comunitat Valenciana"


def ccaa_canonica(texto):
    """Nombre libre de comunidad o provincia -> nombre canónico de comunidad, o ''."""
    t = _norm(texto)
    if not t:
        return ""
    if t in _CCAA_ALIAS:
        return _CCAA_ALIAS[t]
    return _PROV_A_CCAA.get(t, "")


def _ccaa_de_provincia(texto):
    t = _norm(texto)
    return _PROV_A_CCAA.get(t) or _CCAA_ALIAS.get(t) or ""


_PAISES = {"espana": "ES", "spain": "ES", "united states": "US", "estados unidos": "US", "colombia": "CO",
           "ireland": "IE", "irlanda": "IE", "portugal": "PT", "francia": "FR", "france": "FR"}


def _pais_iso(v):
    t = str(v or "").strip()
    if re.fullmatch(r"[A-Za-z]{2}", t):
        return t.upper()
    return _PAISES.get(_norm(t), "")


# ---------------------------------------------------------------------------
# Catálogo
# ---------------------------------------------------------------------------

_CATALOGO_CACHE = {}


def _leer_json_catalogo(ruta):
    with open(ruta, "r", encoding="utf-8") as f:
        d = json.load(f)
    if isinstance(d, list):
        return d
    return d.get("conjuntos") or []


def validar_entrada(e):
    """Lista de problemas de una entrada del catálogo ([] si está bien)."""
    p = []
    if not isinstance(e, dict):
        return ["la entrada no es un objeto"]
    for c in ("id", "nombre", "pais", "tecnologia", "mapeo"):
        if not e.get(c):
            p.append("falta «%s»" % c)
    if e.get("id") and not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", str(e["id"])):
        p.append("el id debe ser minúsculas, números, guiones")
    t = e.get("tecnologia")
    if t and t not in TECNOLOGIAS:
        p.append("tecnología desconocida «%s» (válidas: %s)" % (t, ", ".join(TECNOLOGIAS)))
    req = {"socrata": ("base", "dataset"), "opendatasoft": ("base", "dataset"), "ckan": ("base", "recurso"),
           "ckan_descarga": ("base", "paquete", "recurso_nombre"), "fichero": ("url", "formato")}
    for c in req.get(t, ()):
        if not e.get(c):
            p.append("la tecnología %s necesita «%s»" % (t, c))
    m = e.get("mapeo")
    if isinstance(m, dict) and not m.get("nombre"):
        p.append("mapeo sin «nombre»")
    return p


def cargar_catalogo(recargar=False):
    """Lista de entradas del catálogo (el del skill + el de CAZALEADS_CATALOGO_DATOS). Las entradas
    inválidas se omiten (anotadas en ERRORES_CATALOGO). Nunca lanza."""
    clave = (os.environ.get(ENV_CATALOGO_EXTRA) or "", RUTA_CATALOGO)
    if not recargar and clave in _CATALOGO_CACHE:
        return _CATALOGO_CACHE[clave]
    del ERRORES_CATALOGO[:]
    salida, vistos = [], set()
    rutas = [RUTA_CATALOGO]
    if clave[0]:
        rutas.append(os.path.expanduser(clave[0]))
    for ruta in rutas:
        try:
            entradas = _leer_json_catalogo(ruta)
        except (OSError, ValueError) as ex:
            ERRORES_CATALOGO.append("no pude leer el catálogo %s: %s" % (ruta, ex))
            continue
        for e in entradas:
            prob = validar_entrada(e)
            if prob:
                ERRORES_CATALOGO.append("entrada %s omitida: %s" % ((e or {}).get("id", "?") if isinstance(e, dict)
                                                                    else "?", "; ".join(prob)))
                continue
            if e["id"] in vistos:
                ERRORES_CATALOGO.append("id repetido «%s» (se queda el primero)" % e["id"])
                continue
            vistos.add(e["id"])
            salida.append(e)
    _CATALOGO_CACHE[clave] = salida
    return salida


ERRORES_CATALOGO = []


def _por_id(cat, cid):
    for e in cat:
        if e["id"] == cid:
            return e
    return None


# ---------------------------------------------------------------------------
# categorias(): búsqueda de sector en el catálogo
# ---------------------------------------------------------------------------

def _tokens(texto):
    return [t for t in _norm(texto).split() if t not in _STOP and len(t) >= 3]


def _raiz(t):
    t = t.rstrip("s") if len(t) > 4 else t
    return t[:5]


def _coincide(tok, palabra):
    pn = _norm(palabra)
    if not pn:
        return False
    for w in pn.split():
        if tok == w:
            return True
        if len(tok) >= 4 and len(w) >= 4 and _raiz(tok) == _raiz(w):
            return True
    return False


def _bolsa(e, sub=None):
    if sub is None:
        base = list(_lista(e.get("sector"))) + list(_lista(e.get("palabras"))) + [e.get("nombre", "")]
        return base
    return list(_lista(sub.get("palabras"))) + [sub.get("etiqueta", "")]


def _tokens_que_casan(tokens, palabras):
    return {t for t in tokens if any(_coincide(t, p) for p in palabras)}


def _buscar_en_catalogo(texto, cat=None):
    """-> [(puntos, entrada, clave_subsector|None, etiqueta)] de mayor a menor.
    Lo más concreto manda: un subsector entra si casa con alguna palabra que el conjunto entero no casa; el
    conjunto entero entra si casa con palabras que ningún subsector elegido cubre."""
    cat = cargar_catalogo() if cat is None else cat
    toks = _tokens(texto)
    if not toks:
        return []
    res = []
    for e in cat:
        tw = _tokens_que_casan(toks, _bolsa(e))
        cands = []
        for sk, sub in (e.get("subsectores") or {}).items():
            ts = _tokens_que_casan(toks, _bolsa(e, sub))
            if ts - tw:
                cands.append((len(ts), sk, sub, ts))
        mejor = max([c[0] for c in cands] or [0])
        elegidos = [c for c in cands if c[0] == mejor]
        cubierto = set()
        for n, sk, sub, ts in elegidos:
            cubierto |= ts
            res.append((n * 2 + 1, e, sk, "%s · %s" % (e["nombre"], sub.get("etiqueta") or sk)))
        if tw - cubierto or (tw and not elegidos):
            res.append((len(tw) * 2, e, None, e["nombre"]))
    res.sort(key=lambda x: (-x[0], x[1]["id"], x[2] or ""))
    return res


def categorias(texto):
    """Conjuntos (y subsectores) del catálogo que casan con un texto libre ('dentista', 'instalador gas').
    -> [{"clave": "id" o "id/subsector", "etiqueta": str, "n": int|None}]. [] si nada casa."""
    try:
        salida, vistos = [], set()
        for _p, e, sk, etiqueta in _buscar_en_catalogo(texto):
            clave = e["id"] + ("/" + sk if sk else "")
            if clave in vistos:
                continue
            vistos.add(clave)
            n = (e.get("prueba") or {}).get("filas") if not sk else None
            donde = e.get("ccaa") if e.get("pais") == "ES" and e.get("ccaa") not in (None, "*") else e.get("pais")
            salida.append({"clave": clave, "etiqueta": "%s [%s]" % (etiqueta, donde or "*"),
                           "n": n if isinstance(n, int) else None})
            if len(salida) >= 25:
                break
        return salida
    except Exception as ex:   # un fallo de la taxonomía no debe tumbar la CLI
        comun.anotar_intento("categorias", FUENTE_ID, "error", "%s: %s" % (type(ex).__name__, ex))
        return []


# ---------------------------------------------------------------------------
# Contexto de una búsqueda
# ---------------------------------------------------------------------------

class _Ctx:
    """Lo que necesitan todas las tecnologías: opciones, anotaciones y avisos de la búsqueda."""

    def __init__(self, consulta):
        extra = consulta.get("extra") or {}
        self.consulta = consulta
        self.extra = extra
        self.ignorar_robots_api = _verdad(extra.get("ignorar_robots_api"))
        self.sin_personas = _verdad(extra.get("sin_personas"))
        try:
            self.max_paginas = max(1, int(extra.get("max_paginas") or MAX_PAGINAS_DEFECTO))
        except (TypeError, ValueError):
            self.max_paginas = MAX_PAGINAS_DEFECTO
        self.avisos = []
        self.q = str(extra.get("q") or "").strip()
        self.t0 = time.time()

    def aviso(self, e, texto):
        self.avisos.append("%s: %s" % (e["id"], texto))


def _verdad(v):
    return str(v or "").strip().lower() in ("1", "true", "si", "sí", "yes", "y", "s")


class _Fallo(Exception):
    """Fallo de un conjunto: se anota y se pasa al siguiente. tipo ∈ error|muro|no_aplica."""

    def __init__(self, msg, tipo="error"):
        Exception.__init__(self, msg)
        self.tipo = tipo


# ---------------------------------------------------------------------------
# robots.txt con comodines
# ---------------------------------------------------------------------------

_ROBOTS = {}


def _regla_a_regex(patron):
    fin = patron.endswith("$")
    if fin:
        patron = patron[:-1]
    r = "".join(".*" if ch == "*" else re.escape(ch) for ch in patron)
    return re.compile("^" + r + ("$" if fin else ""))


def _parsear_robots(texto):
    """-> {agente: [(permite, regex, largo)]} y {agente: crawl_delay}."""
    grupos, delays = {}, {}
    agentes, en_reglas = [], False
    for linea in (texto or "").splitlines():
        linea = linea.split("#", 1)[0].strip()
        if ":" not in linea:
            continue
        k, v = linea.split(":", 1)
        k, v = k.strip().lower(), v.strip()
        if k == "user-agent":
            if en_reglas:
                agentes, en_reglas = [], False
            agentes.append(v.lower())
            for a in agentes:
                grupos.setdefault(a, [])
        elif k in ("allow", "disallow"):
            en_reglas = True
            if v == "" and k == "disallow":
                continue
            for a in agentes:
                grupos.setdefault(a, []).append((k == "allow", _regla_a_regex(v), len(v)))
        elif k == "crawl-delay":
            en_reglas = True
            try:
                for a in agentes:
                    delays[a] = float(v)
            except ValueError:
                pass
    return grupos, delays


def _origen(url):
    m = re.match(r"^(https?://[^/]+)", url)
    return m.group(1).lower() if m else ""


def _robots_info(url):
    """-> (permitido: bool|None, crawl_delay: float|None). None = no se pudo leer (se trata como no permitido)."""
    origen = _origen(url)
    if not origen:
        return False, None
    if origen not in _ROBOTS:
        r = comun.http_get(origen + "/robots.txt", robots=False, cache_dias=1, pausa=PAUSA_MIN, timeout=15,
                           max_bytes=500_000)
        if r.muro or r.status == 429 or r.status == 0 or r.status >= 500:
            _ROBOTS[origen] = None
        elif 200 <= r.status < 300:
            _ROBOTS[origen] = _parsear_robots(r.texto)
        else:
            _ROBOTS[origen] = ({}, {})      # no existe: todo permitido
    datos = _ROBOTS[origen]
    if datos is None:
        return None, None
    grupos, delays = datos
    agente = "cazaleads" if "cazaleads" in grupos else "*"
    reglas = grupos.get(agente, [])
    delay = delays.get(agente)
    ruta = url[len(origen):] or "/"
    mejor = None
    for permite, rx, largo in reglas:
        if rx.match(ruta):
            if mejor is None or largo > mejor[1] or (largo == mejor[1] and permite):
                mejor = (permite, largo)
    return (True if mejor is None else mejor[0]), delay


def _pedir(ctx, e, url, params=None, api=True, binario=False, rango=None, cache_dias=2, max_bytes=15_000_000,
           timeout=40):
    """GET con robots, pausa y errores claros. Devuelve la Respuesta o lanza _Fallo."""
    permitido, delay = _robots_info(url)
    omitido = False
    if permitido is not True:
        if permitido is None:
            raise _Fallo("no pude leer el robots.txt de %s y no se pide a ciegas" % _origen(url), "no_aplica")
        if api and e.get("tecnologia") in TECNOLOGIAS_API and ctx.ignorar_robots_api:
            omitido = True
        else:
            ruta_corta = re.sub(r"\?.*$", "", url[len(_origen(url)):])
            if e.get("tecnologia") in ("fichero", "ckan_descarga"):
                sug = ("descarga el fichero a mano desde la página del conjunto (%s) y pásalo con fichero_local=RUTA "
                       "y conjunto=%s" % (e.get("url", ""), e["id"]))
            else:
                sug = ("si quieres usar igualmente la API abierta del portal, pásalo bajo tu responsabilidad con "
                       "ignorar_robots_api=1")
            raise _Fallo("el robots.txt de %s no permite %s; %s" % (_origen(url), ruta_corta, sug), "no_aplica")
    pausa = max(PAUSA_MIN, float(e.get("pausa") or 0), min(delay or 0, PAUSA_MAX))
    r = comun.http_get(url, params=params, robots=False, cache_dias=cache_dias, pausa=pausa,
                       binario=binario, rango=rango, max_bytes=max_bytes, timeout=timeout)
    if omitido:
        ctx.aviso(e, "se usó la API pese al robots.txt (ignorar_robots_api=1)")
    if r.muro:
        raise _Fallo("el portal devolvió un muro o captcha (%s); no se insiste" % (r.error or r.status), "muro")
    if not r.ok:
        if r.status == 429:
            raise _Fallo("el portal pide ir más despacio (429); no se insiste", "muro")
        det = (r.texto or "")[:160].replace("\n", " ")
        raise _Fallo("el portal respondió %s %s %s" % (r.status or "sin respuesta", r.error or "", det), "error")
    return r


# ---------------------------------------------------------------------------
# Filtros
# ---------------------------------------------------------------------------

class _Filtros:
    def __init__(self):
        self.municipio = []        # variantes de escritura
        self.provincia = []
        self.cp = ""
        self.bbox = None
        self.centro = None         # (lat, lon, radio_km)
        self.texto = ""
        self.desde = ""
        self.hasta = ""
        self.cond = None           # subsector elegido (dict) o None
        self.sub_clave = ""

    def hay_geo(self):
        return bool(self.municipio or self.provincia or self.cp or self.bbox)


def _radio_a_bbox(lat, lon, km):
    dlat = km / 110.574
    dlon = km / (111.320 * max(0.05, math.cos(math.radians(lat))))
    return [lat - dlat, lon - dlon, lat + dlat, lon + dlon]


def _variantes_municipio(nombre, zona):
    """Escrituras posibles del municipio: la tecleada, el nombre de la zona de Nominatim y sus primeras partes."""
    candidatas = [nombre, (zona or {}).get("nombre")]
    out = []
    for v in candidatas:
        for t in (str(v or "").strip(), str(v or "").split(",")[0].strip()):
            if t and t not in out:          # exactas: en CKAN la tilde importa
                out.append(t)
    return out


def _tiene_col(e, campo):
    """¿Hay columna de filtro en el servidor para este campo?"""
    return bool(_lista((e.get("columnas_filtro") or {}).get(campo)))


def _puede(e, campo):
    """¿Se puede filtrar por este campo (en el servidor o, al menos, aquí sobre lo mapeado)?"""
    if _tiene_col(e, campo):
        return True
    if campo == "municipio" and e.get("municipio_fijo"):
        return True
    return bool((e.get("mapeo") or {}).get(campo))


def _tiene_coords(e):
    return not e.get("sin_coordenadas")


def _intentos_geo(e, consulta, ctx):
    """Lista de _Filtros (sin subsector) a probar por orden. [] si hay petición geográfica que este
    conjunto no sabe atender. [_Filtros()] si no se pidió geografía."""
    c = consulta
    zona = c.get("zona") if isinstance(c.get("zona"), dict) else None
    base = _Filtros()
    base.texto = ctx.q or ""
    base.desde = str(c.get("desde") or "")
    base.hasta = str(c.get("hasta") or "")
    explicito = False
    f = _copiar(base)
    if c.get("municipio"):
        f.municipio = _variantes_municipio(c["municipio"], zona if _norm(c["municipio"]) == _norm(
            (zona or {}).get("nombre", "")) else None)
        explicito = True
    if c.get("provincia"):
        f.provincia = [str(c["provincia"]).strip()]
        explicito = True
    if c.get("cp"):
        f.cp = str(c["cp"]).strip()
        explicito = True
    caja, centro = None, None
    if c.get("bbox"):
        try:
            caja = [float(x) for x in c["bbox"]]
        except (TypeError, ValueError):
            caja = None
    elif c.get("lat") is not None and c.get("lon") is not None and c.get("radio_km"):
        try:
            centro = (float(c["lat"]), float(c["lon"]), float(c["radio_km"]))
            caja = _radio_a_bbox(*centro)
        except (TypeError, ValueError):
            caja = None
    if caja:
        f.bbox, f.centro = caja, centro
        explicito = True
    if explicito:
        # Lo explícito debe poder atenderse; lo que no se pueda, se ignora si queda algo con que filtrar.
        if f.municipio and not _puede(e, "municipio"):
            return []
        if f.cp and not _puede(e, "cp"):
            return []
        if f.provincia and not _puede(e, "provincia"):
            if f.municipio or f.cp or f.bbox:
                f.provincia = []
            else:
                return []
        if f.bbox and not _tiene_coords(e):
            if f.municipio or f.provincia or f.cp:
                f.bbox, f.centro = None, None
            else:
                return []
        return [f]
    if zona:
        intentos = []
        nombre = zona.get("nombre")
        if nombre and _puede(e, "municipio"):
            g = _copiar(base)
            g.municipio = _variantes_municipio(nombre, zona)
            intentos.append(g)
        if nombre and _puede(e, "provincia"):
            g = _copiar(base)
            g.provincia = [nombre]
            intentos.append(g)
        if zona.get("bbox") and _tiene_coords(e):
            g = _copiar(base)
            g.bbox = [float(x) for x in zona["bbox"]]
            intentos.append(g)
        return intentos
    return [base]


def _copiar(f):
    g = _Filtros()
    g.__dict__.update(f.__dict__)
    return g


# ---------------------------------------------------------------------------
# Condiciones de subsector -> consulta por tecnología
# ---------------------------------------------------------------------------

def _cond_socrata(c):
    col, op, v = c["col"], c.get("op", "igual"), _sql_str(c.get("valor", ""))
    if op == "si":
        return "%s = 'Sí'" % col
    if op == "empieza":
        return "upper(%s) like upper('%s%%')" % (col, v)
    if op == "contiene":
        return "upper(%s) like upper('%%%s%%')" % (col, v)
    return "%s = '%s'" % (col, v)


def _cond_ods(c):
    col, op, v = c["col"], c.get("op", "igual"), _ods_str(c.get("valor", ""))
    if op == "si":
        return '%s = "Sí"' % col
    if op == "empieza":
        return '%s like "%s%%"' % (col, v)
    if op == "contiene":
        return '%s like "%%%s%%"' % (col, v)
    return '%s = "%s"' % (col, v)


def _cumple_cond(c, valor):
    """Comprobación en cliente de una condición de subsector sobre el valor crudo de la columna."""
    t = _norm(valor)
    op = c.get("op", "igual")
    v = _norm(c.get("valor", ""))
    if op == "si":
        return t in ("si", "s", "1", "true", "yes")
    if op == "empieza":
        return t.startswith(v)
    if op == "contiene":
        return v in t
    return t == v


def _like_tolerante(texto):
    """'Medellin' -> 'M_D_LL_N': los comodines cubren tildes y ñ; la comprobación exacta se hace luego."""
    return re.sub(r"[AEIOUÁÉÍÓÚÜÑN]", "_", str(texto).upper())


# ---------------------------------------------------------------------------
# Tecnología: Socrata
# ---------------------------------------------------------------------------

def _where_socrata(e, f):
    cols = e.get("columnas_filtro") or {}
    partes = []
    if e.get("where_fijo"):
        partes.append("(%s)" % e["where_fijo"])
    for col in _lista(cols.get("municipio"))[:1]:
        if f.municipio:
            pre = "%" if e.get("municipio_like_contiene") else ""
            partes.append("(%s)" % " OR ".join("upper(%s) like upper('%s%s%s')" % (
                col, pre, _sql_str(_like_tolerante(v)), pre) for v in f.municipio[:3]))
    for col in _lista(cols.get("provincia"))[:1]:
        if f.provincia:
            partes.append("upper(%s) like upper('%s')" % (col, _sql_str(_like_tolerante(f.provincia[0]))))
    for col in _lista(cols.get("cp"))[:1]:
        if f.cp:
            cp = f.cp.lstrip("0") if e.get("cp_sin_cero") else f.cp
            partes.append("%s = '%s'" % (col, _sql_str(cp)))
    if f.bbox and e.get("col_geo"):
        s, o, n, este = f.bbox
        partes.append("within_box(%s, %.6f, %.6f, %.6f, %.6f)" % (e["col_geo"], n, o, s, este))
    if f.cond:
        partes.append("(%s)" % " AND ".join(_cond_socrata(c) for c in f.cond.get("filtro") or []))
    return " AND ".join(p for p in partes if p and p != "()")


def _filas_socrata(e, f, ctx, limite):
    url = "%s/resource/%s.json" % (e["base"].rstrip("/"), e["dataset"])
    donde = _where_socrata(e, f)
    tam = max(1, min(1000, limite))
    off, paginas, dados = 0, 0, 0
    while paginas < ctx.max_paginas and dados < limite:
        p = {"$limit": tam, "$offset": off, "$order": ":id"}
        if donde:
            p["$where"] = donde
        if f.texto:
            p["$q"] = f.texto
        r = _pedir(ctx, e, url, p)
        filas = r.json()
        if not isinstance(filas, list):
            raise _Fallo("la respuesta de Socrata no es una lista (¿ha cambiado el conjunto?)")
        for fila in filas:
            if isinstance(fila, dict):
                dados += 1
                yield fila
        paginas += 1
        if len(filas) < tam:
            return
        off += tam
    if paginas >= ctx.max_paginas:
        ctx.aviso(e, "paré en %d páginas (--max-paginas)" % ctx.max_paginas)


# ---------------------------------------------------------------------------
# Tecnología: Opendatasoft
# ---------------------------------------------------------------------------

def _where_ods(e, f):
    cols = e.get("columnas_filtro") or {}
    partes = []
    if e.get("where_fijo"):
        partes.append("(%s)" % e["where_fijo"])
    for col in _lista(cols.get("municipio"))[:1]:
        if f.municipio:
            partes.append("(%s)" % " OR ".join('search(%s, "%s")' % (col, _ods_str(v)) for v in f.municipio[:3]))
    for col in _lista(cols.get("provincia"))[:1]:
        if f.provincia:
            partes.append('search(%s, "%s")' % (col, _ods_str(f.provincia[0])))
    for col in _lista(cols.get("cp"))[:1]:
        if f.cp:
            partes.append('%s = %s' % (col, f.cp) if e.get("cp_numerico") else '%s = "%s"' % (col, _ods_str(f.cp)))
    if f.bbox and e.get("col_geo"):
        s, o, n, este = f.bbox
        partes.append("in_bbox(%s, %.6f, %.6f, %.6f, %.6f)" % (e["col_geo"], s, o, n, este))
    if f.cond:
        partes.append("(%s)" % " AND ".join(_cond_ods(c) for c in f.cond.get("filtro") or []))
    return " AND ".join(partes)


def _filas_ods(e, f, ctx, limite):
    url = "%s/api/explore/v2.1/catalog/datasets/%s/records" % (e["base"].rstrip("/"), e["dataset"])
    donde = _where_ods(e, f)
    off, paginas, dados = 0, 0, 0
    while paginas < ctx.max_paginas and dados < limite and off < 10000:
        tam = max(1, min(100, 10000 - off, limite - dados))
        p = {"limit": tam, "offset": off}
        if donde:
            p["where"] = donde
        if f.texto:
            p["q"] = f.texto
        r = _pedir(ctx, e, url, p)
        d = r.json()
        if not isinstance(d, dict) or not isinstance(d.get("results"), list):
            raise _Fallo("la respuesta de Opendatasoft no trae «results» (¿ha cambiado el conjunto?)")
        filas = d["results"]
        for fila in filas:
            if isinstance(fila, dict):
                dados += 1
                yield fila
        paginas += 1
        if len(filas) < tam:
            return
        off += tam
    if off >= 10000:
        ctx.aviso(e, "Opendatasoft solo da 10.000 filas por consulta: afina con municipio o subsector")


# ---------------------------------------------------------------------------
# Tecnología: CKAN datastore
# ---------------------------------------------------------------------------

def _ckan_base(e):
    b = e["base"].rstrip("/")
    return b if b.endswith("/api/3/action") else b + "/api/3/action"


def _ckan_params(e, f, municipio_variante):
    cols = e.get("columnas_filtro") or {}
    filtros = dict(e.get("filtros_fijos") or {})
    q = {}
    texto_q = ""
    for col in _lista(cols.get("municipio"))[:1]:
        if municipio_variante:
            if e.get("municipio_modo") == "contiene":
                texto_q = municipio_variante
            else:
                q[col] = municipio_variante
    for col in _lista(cols.get("provincia"))[:1]:
        if f.provincia:
            q[col] = f.provincia[0]
    for col in _lista(cols.get("cp"))[:1]:
        if f.cp:
            cp = f.cp
            filtros[col] = int(cp) if e.get("cp_numerico") and cp.isdigit() else cp
    for c in (f.cond or {}).get("filtro") or []:
        if c.get("op", "igual") == "igual":
            filtros[c["col"]] = c.get("valor")
        else:
            q[c["col"]] = c.get("valor")
    if texto_q:
        q = texto_q if not q else q
    return filtros, q


def _filas_ckan(e, f, ctx, limite):
    url = _ckan_base(e) + "/datastore_search"
    variantes = f.municipio[:4] if (f.municipio and _tiene_col(e, "municipio")) else [None]
    vistos = set()
    for var in variantes:
        filtros, q = _ckan_params(e, f, var)
        off, paginas = 0, 0
        tam = 1000 if limite > 100 else max(1, limite)
        while paginas < ctx.max_paginas:
            p = {"resource_id": e["recurso"], "limit": tam, "offset": off}
            if filtros:
                p["filters"] = _json_compacto(filtros)
            if q:
                p["q"] = q if isinstance(q, str) and not f.texto else (
                    _json_compacto(q) if isinstance(q, dict) else "%s %s" % (q, f.texto))
            elif f.texto:
                p["q"] = f.texto
            r = _pedir(ctx, e, url, p)
            d = r.json()
            if not isinstance(d, dict) or not d.get("success"):
                msg = ((d or {}).get("error") or {}).get("message") if isinstance(d, dict) else ""
                raise _Fallo("CKAN rechazó la consulta %s" % (msg or ""))
            filas = (d.get("result") or {}).get("records") or []
            for fila in filas:
                if not isinstance(fila, dict):
                    continue
                k = fila.get("_id")
                if k is not None:
                    if (var, k) in vistos or ("*", k) in vistos:
                        continue
                    vistos.add(("*", k))
                yield fila
            paginas += 1
            if len(filas) < tam:
                break
            off += tam
        else:
            ctx.aviso(e, "paré en %d páginas (--max-paginas)" % ctx.max_paginas)


# ---------------------------------------------------------------------------
# Lectura de ficheros: csv, xlsx, json
# ---------------------------------------------------------------------------

def _decodificar(datos, codificacion=None):
    for cod in ([codificacion] if codificacion else []) + ["utf-8-sig", "cp1252", "latin-1"]:
        try:
            return datos.decode(cod)
        except (UnicodeDecodeError, LookupError):
            continue
    return datos.decode("utf-8", "replace")


def _filas_csv_texto(texto, sep=None):
    texto = texto.lstrip("﻿")
    if not sep:
        muestra = texto[:4000].split("\n", 1)[0]
        sep = max((";", ",", "\t", "|"), key=muestra.count)
    lector = csv.reader(io.StringIO(texto, newline=""), delimiter=sep)
    cab = None
    for fila in lector:
        if cab is None:
            cab = [c.strip() for c in fila]
            continue
        if not any(c.strip() for c in fila):
            continue
        yield {cab[i]: (fila[i] if i < len(fila) else "") for i in range(len(cab)) if cab[i]}


def _letras_a_indice(ref):
    letras = re.match(r"[A-Za-z]+", ref or "")
    n = 0
    for ch in (letras.group(0).upper() if letras else ""):
        n = n * 26 + (ord(ch) - 64)
    return n


def _limpiar_cabecera(h):
    return re.sub(r"[\s\-–]+$", "", re.sub(r"\s+", " ", str(h).replace("\t", " ")).strip())


def leer_xlsx(datos, hoja=1):
    """Generador de dicts {cabecera: valor} de una hoja de un .xlsx (bytes). Sin openpyxl: zipfile + ElementTree.
    Entiende cadenas en línea (t="str"/"inlineStr", como el RII que no lleva sharedStrings.xml) y compartidas."""
    z = zipfile.ZipFile(io.BytesIO(datos))
    nombres = z.namelist()
    compartidas = []
    if "xl/sharedStrings.xml" in nombres:
        raiz = ET.fromstring(z.read("xl/sharedStrings.xml"))
        for si in raiz:
            compartidas.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"))
    miembro = "xl/worksheets/sheet%d.xml" % hoja
    if miembro not in nombres:
        hojas = sorted(n for n in nombres if n.startswith("xl/worksheets/sheet") and n.endswith(".xml"))
        if not hojas:
            raise ValueError("el xlsx no trae hojas")
        miembro = hojas[0]
    cab = None
    with z.open(miembro) as f:
        for _ev, elem in ET.iterparse(f, events=("end",)):
            if not (elem.tag.endswith("}row") or elem.tag == "row"):
                continue
            celdas = {}
            for c in elem:
                if not (c.tag.endswith("}c") or c.tag == "c"):
                    continue
                idx = _letras_a_indice(c.get("r"))
                tipo = c.get("t")
                txt = ""
                if tipo == "inlineStr":
                    txt = "".join(t.text or "" for t in c.iter() if t.tag.endswith("t"))
                else:
                    v = None
                    for h in c:
                        if h.tag.endswith("}v") or h.tag == "v":
                            v = h.text
                    if v is not None:
                        txt = compartidas[int(v)] if tipo == "s" and v.isdigit() and int(v) < len(compartidas) else v
                celdas[idx] = txt
            elem.clear()
            if cab is None:
                cab = {i: _limpiar_cabecera(t) for i, t in celdas.items() if _limpiar_cabecera(t)}
                continue
            if not any((t or "").strip() for t in celdas.values()):
                continue
            yield {cab[i]: celdas.get(i, "") for i in cab}


def _ruta_json(d, ruta):
    for paso in _lista(ruta):
        if isinstance(d, dict):
            d = d.get(paso)
        elif isinstance(d, list) and str(paso).isdigit() and int(paso) < len(d):
            d = d[int(paso)]
        else:
            return None
    return d


def _filas_fichero(e, f, ctx, limite):
    fmt = (e.get("formato") or "").lower()
    params = dict(e.get("params") or {})
    if f.cond and e.get("param_filtros_json"):
        flt = {}
        for c in f.cond.get("filtro") or []:
            if c.get("op", "igual") == "igual":
                flt[c["col"]] = c.get("valor")
        if flt:
            params[e["param_filtros_json"]] = _json_compacto(flt)
    binario = fmt == "xlsx"
    r = _pedir(ctx, e, e["url"], params or None, api=False, binario=binario, cache_dias=int(e.get("cache_dias", 3)),
               max_bytes=int(e.get("max_mb", 120)) * 1_000_000, timeout=90)
    if getattr(r, "truncada", False):
        raise _Fallo("el fichero supera el tope de %d MB (max_mb en el catálogo)" % int(e.get("max_mb", 120)))
    if fmt == "xlsx":
        cuerpo = r.datos
        if cuerpo[:2] != b"PK":
            raise _Fallo("lo descargado no es un xlsx (¿enlace cambiado?: empieza por %r)" % cuerpo[:20])
        try:
            yield from leer_xlsx(cuerpo, int(e.get("hoja", 1)))
        except (zipfile.BadZipFile, ET.ParseError, ValueError, KeyError) as ex:
            raise _Fallo("no pude leer el xlsx: %s" % ex)
    elif fmt == "json":
        d = r.json()
        d = _ruta_json(d, e.get("json_ruta")) if e.get("json_ruta") else d
        if not isinstance(d, list):
            raise _Fallo("el JSON no trae una lista de registros (json_ruta=%s)" % e.get("json_ruta"))
        for fila in d:
            if isinstance(fila, dict):
                yield fila
    elif fmt == "csv":
        cuerpo = r.datos if r.datos else r.texto.encode("utf-8")
        if cuerpo[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
            raise _Fallo("lo descargado es una página web, no un CSV (¿enlace cambiado?)")
        yield from _filas_csv_texto(_decodificar(cuerpo, e.get("codificacion")), e.get("sep"))
    else:
        raise _Fallo("formato de fichero no soportado: %s" % fmt)


# ---------------------------------------------------------------------------
# Tecnología: CSV grande de CKAN, por trozos
# ---------------------------------------------------------------------------

def _resolver_recurso_ckan(e, ctx):
    url = _ckan_base(e) + "/package_show"
    r = _pedir(ctx, e, url, {"id": e["paquete"]}, cache_dias=1)
    d = r.json()
    recursos = ((d or {}).get("result") or {}).get("resources") if isinstance(d, dict) else None
    if not recursos:
        raise _Fallo("CKAN no devolvió los recursos del paquete %s" % e["paquete"])
    nombre = _norm(e["recurso_nombre"])
    for rec in recursos:
        if _norm(rec.get("name")) == nombre and (rec.get("url") or "").startswith("http"):
            return rec["url"]
    for rec in recursos:
        if nombre in _norm(rec.get("name")) and (rec.get("format") or "").lower() == "csv":
            return rec["url"]
    raise _Fallo("no encontré el recurso «%s» en el paquete %s" % (e["recurso_nombre"], e["paquete"]))


def _filas_ckan_descarga(e, f, ctx, limite):
    url = _resolver_recurso_ckan(e, ctx)
    trozo = int(float(e.get("trozo_mb", 4)) * 1_000_000)
    sep = e.get("sep") or ";"
    pendiente, cab, pos, paginas = b"", None, 0, 0
    tam_total = None
    while paginas < ctx.max_paginas * 4:
        r = _pedir(ctx, e, url, None, api=False, binario=True, rango=(pos, pos + trozo - 1), cache_dias=1,
                   max_bytes=trozo + 2_000_000, timeout=90)
        datos = r.datos
        cr = r.cabeceras.get("content-range", "")
        m = re.search(r"/(\d+)$", cr)
        if m:
            tam_total = int(m.group(1))
        if r.status == 200 and pos == 0 and not cr:
            if getattr(r, "truncada", False):
                raise _Fallo("el servidor no admite descarga por trozos y el fichero es demasiado grande")
            tam_total = len(datos)
        if datos[:200].lstrip().lower().startswith((b"<!doctype", b"<html")):
            raise _Fallo("lo descargado es una página web, no un CSV (¿enlace cambiado?)")
        bloque = pendiente + datos
        fin = (tam_total is not None and pos + len(datos) >= tam_total) or not datos
        if not fin:
            corte = bloque.rfind(b"\n")
            if corte < 0:
                raise _Fallo("no encontré saltos de línea en un trozo de %d bytes" % len(bloque))
            pendiente, bloque = bloque[corte + 1:], bloque[:corte + 1]
        else:
            pendiente = b""
        texto = _decodificar(bloque, e.get("codificacion"))
        if cab is None:
            texto = texto.lstrip("﻿")
            primera, _, resto = texto.partition("\n")
            cab = [c.strip().strip('"') for c in next(csv.reader([primera], delimiter=sep))]
            texto = resto
        for fila in csv.reader(io.StringIO(texto, newline=""), delimiter=sep):
            if len(fila) < 2:
                continue
            yield {cab[i]: fila[i] for i in range(min(len(cab), len(fila)))}
        pos += len(datos)
        paginas += 1
        if fin:
            return
    ctx.aviso(e, "paré tras %d trozos de %.0f MB (--max-paginas); hay más fichero" % (paginas, trozo / 1e6))


def _filas_local(e, ruta):
    """Fichero que la persona descargó a mano (cuando el robots.txt del portal veta la descarga automática)."""
    ruta = os.path.expanduser(str(ruta))
    if not os.path.isfile(ruta):
        raise _Fallo("no existe el fichero local «%s» (extra.fichero_local)" % ruta)
    fmt = (e.get("formato") or "csv").lower()
    ext = ruta.lower().rsplit(".", 1)[-1]
    if ext in ("csv", "xlsx", "json"):
        fmt = ext
    try:
        if fmt == "xlsx":
            with open(ruta, "rb") as f:
                yield from leer_xlsx(f.read(), int(e.get("hoja", 1)))
        elif fmt == "json":
            with open(ruta, "rb") as f:
                d = json.loads(_decodificar(f.read(), e.get("codificacion")))
            d = _ruta_json(d, e.get("json_ruta")) if e.get("json_ruta") else d
            if not isinstance(d, list):
                raise _Fallo("el JSON local no trae una lista de registros")
            for fila in d:
                if isinstance(fila, dict):
                    yield fila
        else:
            with open(ruta, "rb") as f:
                cab_bytes = f.read(65536)
            cod = None
            for c in ([e.get("codificacion")] if e.get("codificacion") else []) + ["utf-8-sig", "cp1252"]:
                try:
                    cab_bytes.decode(c)
                    cod = c
                    break
                except (UnicodeDecodeError, LookupError):
                    continue
            with open(ruta, "r", encoding=cod or "latin-1", newline="") as f:
                primera = f.readline()
                f.seek(0)
                sep = e.get("sep") or max((";", ",", "\t", "|"), key=primera.count)
                cab = None
                for fila in csv.reader(f, delimiter=sep):
                    if cab is None:
                        cab = [c.strip().lstrip("\ufeff").strip('"') for c in fila]
                        continue
                    if len(fila) < 2:
                        continue
                    yield {cab[i]: fila[i] for i in range(min(len(cab), len(fila))) if cab[i]}
    except (OSError, zipfile.BadZipFile, ET.ParseError, ValueError, csv.Error) as ex:
        raise _Fallo("no pude leer el fichero local: %s" % ex)


_FILAS = {"socrata": _filas_socrata, "opendatasoft": _filas_ods, "ckan": _filas_ckan,
          "ckan_descarga": _filas_ckan_descarga, "fichero": _filas_fichero}

# ---------------------------------------------------------------------------
# Mapeo de columnas -> registro crudo
# ---------------------------------------------------------------------------


class _Fila:
    """Fila de portal con acceso tolerante a columnas (sin tildes, mayúsculas ni signos; rutas con puntos)."""

    def __init__(self, d):
        self.d = d
        self.norm = {}
        for k in d:
            self.norm.setdefault(_norm(k), k)

    def crudo(self, ref):
        ref = str(ref)
        if ref in self.d:
            return self.d[ref]
        n = _norm(ref)
        if n in self.norm:
            return self.d[self.norm[n]]
        if "." in ref:
            partes = ref.split(".")
            raiz = partes[0]
            clave = raiz if raiz in self.d else self.norm.get(_norm(raiz))
            if clave is not None:
                return _ruta_json(self.d[clave], partes[1:])
        return None

    def valor(self, refs):
        """Primer valor no vacío entre las columnas candidatas."""
        for ref in _lista(refs):
            v = self.crudo(ref)
            if isinstance(v, (dict, list)):
                continue
            t = _limpiar(v)
            if t:
                return t
        return ""

    def tiene(self, ref):
        return self.crudo(ref) is not None or _norm(ref) in self.norm


_CAMPOS_TEXTO = ("nombre", "razon_social", "nif", "direccion", "cp", "municipio", "provincia", "ccaa",
                 "email", "web", "categoria", "categoria_fuente", "horario", "pais")


def _valor_mapeo(fila, spec):
    """spec: columna | [candidatas] | {"unir": [cols], "sep": " ", "sin_ceros": bool} | {"col": c, "regex": r}."""
    if isinstance(spec, dict):
        if spec.get("unir"):
            partes = [fila.valor(c) for c in _lista(spec.get("unir"))]
            if spec.get("sin_ceros"):
                partes = [re.sub(r"^0+(?=\d)", "", p) if p.isdigit() else p for p in partes]
            partes = [p for p in partes if p]
            return (spec.get("sep") or " ").join(partes)
        v = fila.valor(spec.get("col"))
        if v and spec.get("regex"):
            try:
                m = re.search(spec["regex"], v)
            except re.error:
                m = None
            return (m.group(1) if m and m.groups() else (m.group(0) if m else "")).strip()
        return v
    return fila.valor(spec)


def _adivinar_nombre(fila):
    for patron in ("nombre", "nom", "name", "denominacion", "razon", "titular", "business", "entityname",
                   "company", "establiment", "centro", "rotulo"):
        for n, k in fila.norm.items():
            if patron in n.split() or n.startswith(patron):
                t = _limpiar(fila.d[k])
                if t:
                    return t, k
    return "", ""


# NIF/NIE: persona física o sociedad
_RE_DNI = re.compile(r"^[0-9]{8}[A-Z]$")
_RE_NIE = re.compile(r"^[XYZ][0-9]{7}[A-Z]$")
_RE_KLM = re.compile(r"^[KLM][0-9]{7}[A-Z0-9]$")
_RE_CIF = re.compile(r"^[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]$")
_SUFIJOS_SOCIEDAD = {"sl", "sa", "slu", "sc", "scp", "sal", "sll", "slp", "cb", "sau", "scoop", "coop", "sccl",
                     "sociedad", "limitada", "anonima", "ltd", "llc", "inc", "corp", "gmbh", "ab", "as"}


def clasificar_documento(doc):
    """Documento de identidad fiscal -> (tipo, limpio): tipo 'persona' (DNI/NIE/K-L-M), 'sociedad' (CIF) o ''."""
    t = _limpiar(doc).upper()
    if ":" in t:
        t = t.split(":", 1)[1]
    t = re.sub(r"[^0-9A-Z]", "", t)
    if _RE_DNI.match(t) or _RE_NIE.match(t) or _RE_KLM.match(t):
        return "persona", t
    if _RE_CIF.match(t):
        return "sociedad", t
    return "", ""


def _tiene_forma_societaria(nombre):
    n = _norm(nombre).split()
    return any(w in _SUFIJOS_SOCIEDAD for w in n) or "".join(n[-2:]) in _SUFIJOS_SOCIEDAD or \
        "".join(n[-3:]) in _SUFIJOS_SOCIEDAD


def _parece_nombre_apellidos(nombre):
    n = _limpiar(nombre)
    if "," not in n:
        return None
    ult = _norm(n.split(",")[-1]).split()
    if not ult:
        return None
    if any(w in _SUFIJOS_SOCIEDAD for w in _norm(n).split()) or "".join(ult) in _SUFIJOS_SOCIEDAD \
            or "".join(_norm(n).split()[-2:]) in _SUFIJOS_SOCIEDAD:
        return False
    return len(ult) <= 3


def _persona_fisica(e, fila, crudo_nif_bruto, nombre):
    """-> (es_persona True/False/None, nif_limpio_o_vacio)."""
    regla = e.get("persona_fisica") or {}
    por = regla.get("por")
    nif = ""
    es = None
    if crudo_nif_bruto:
        tipo, limpio = clasificar_documento(crudo_nif_bruto)
        if tipo == "persona":
            es = True
        elif tipo == "sociedad":
            es, nif = False, limpio
        elif por == "nif":
            es = None
    if por == "columna" and es is None:
        v = _norm(fila.valor(regla.get("col")))
        if v:
            if v in [_norm(x) for x in _lista(regla.get("valores_persona"))]:
                es = True
            elif regla.get("valores_empresa") and v in [_norm(x) for x in _lista(regla.get("valores_empresa"))]:
                es = False
            elif regla.get("valores_empresa"):
                es = True
            elif regla.get("valores_persona"):
                es = False
    if por == "nif" and es is None and regla.get("sin_documento_persona") and not _limpiar(crudo_nif_bruto):
        # El portal deja el documento en blanco cuando es una persona física (RII): sin forma societaria,
        # se marca como persona física probable (es una inferencia, no un dato del registro).
        es = None if _tiene_forma_societaria(nombre) else True
    if por == "nombre_apellidos" and es is None:
        es = _parece_nombre_apellidos(fila.valor(regla.get("col")) if regla.get("col") else nombre)
        if es is False:
            es = None
    return es, nif


def mapear_fila(e, d, ctx=None):
    """Fila de portal (dict) -> registro crudo (contratos §3) o None si no tiene nombre. No lanza."""
    fila = _Fila(d)
    m = e.get("mapeo") or {}
    r = {}
    for campo in _CAMPOS_TEXTO:
        if m.get(campo):
            r[campo] = _valor_mapeo(fila, m[campo])
    if not r.get("nombre") and m.get("razon_social"):
        r["nombre"] = _valor_mapeo(fila, m["razon_social"])
    if not r.get("nombre"):
        adiv, _k = _adivinar_nombre(fila)
        r["nombre"] = adiv
    nombre = r.get("nombre", "")
    if not nombre:
        return None
    # teléfonos: se juntan las columnas de teléfono_1 y teléfono_2, sin repetir
    tels = []
    for campo in ("telefono_1", "telefono_2"):
        for ref in _lista(m.get(campo)):
            v = fila.valor(ref)
            if v and v not in tels:
                tels.append(v)
    r["telefono_1"] = tels[0] if tels else ""
    r["telefono_2"] = tels[1] if len(tels) > 1 else ""
    # coordenadas
    lat, lon = _a_float(fila.valor(m.get("lat"))) if m.get("lat") else None, \
        _a_float(fila.valor(m.get("lon"))) if m.get("lon") else None
    utm = m.get("utm")
    if (lat is None or lon is None) and isinstance(utm, dict):
        x, y = _a_float(fila.valor(utm.get("x"))), _a_float(fila.valor(utm.get("y")))
        if x and y:
            try:
                lat, lon = utm_a_latlon(x, y, int(utm.get("huso", 30)))
            except (ValueError, ZeroDivisionError):
                lat = lon = None
    if lat is not None and lon is not None and (abs(lat) > 90 or abs(lon) > 180 or (lat == 0 and lon == 0)):
        lat = lon = None
    r["lat"], r["lon"] = lat, lon
    # fecha del dato
    r["fecha_dato"] = _fecha_iso(fila.valor(m.get("fecha_dato"))) if m.get("fecha_dato") else ""
    if not r["fecha_dato"]:
        r["fecha_dato"] = e.get("fecha_dato") or ""
    # especialidades marcadas Sí/No
    banderas = []
    for etiqueta, col in (m.get("banderas") or {}).items():
        if _norm(fila.valor(col)) in ("si", "s", "1", "true", "yes"):
            banderas.append(etiqueta)
    if banderas:
        cf = r.get("categoria_fuente") or ""
        r["categoria_fuente"] = ", ".join([x for x in [cf] if x] + banderas)
    # ccaa / país / municipio fijos si el conjunto no los trae
    if not r.get("pais"):
        r["pais"] = e.get("pais") or ""
    if not r.get("ccaa") and e.get("ccaa") and e["ccaa"] != "*":
        r["ccaa"] = e["ccaa"]
    if not r.get("municipio") and e.get("municipio_fijo"):
        r["municipio"] = e["municipio_fijo"]
    for k, v in (e.get("fijos") or {}).items():
        if not r.get(k):
            r[k] = v
    if not r.get("categoria") and e.get("categoria"):
        r["categoria"] = e["categoria"]
    # CP español: rellena el cero inicial
    if r.get("cp") and e.get("pais") == "ES" and re.fullmatch(r"\d{4}", r["cp"]):
        r["cp"] = "0" + r["cp"]
    # personas físicas: se marcan y no se guarda su documento
    es, nif = _persona_fisica(e, fila, r.get("nif", ""), nombre)
    r["es_persona_fisica"] = es
    r["nif"] = nif
    if es is True:
        r["razon_social"] = ""
    # id
    idv = fila.valor(e.get("id_campo")) if e.get("id_campo") else ""
    if not idv:
        idv = comun.id_estable(e["id"], nombre, r.get("direccion", ""), r.get("cp", ""), r.get("municipio", ""))
    # extra
    extra = {"conjunto": e["id"], "contacto_publicado": bool(r["telefono_1"] or r.get("email") or r.get("web"))}
    for clave, col in (m.get("extra") or {}).items():
        v = _valor_mapeo(fila, col)
        if v:
            extra[clave] = v
    if banderas:
        extra["especialidades"] = banderas
    if es is True:
        extra["aviso_persona_fisica"] = ("posible autónomo o persona física: contactar solo sobre su "
                                         "actividad profesional y sin guardar su documento")
    r["extra"] = extra
    r["id_fuente"] = "%s:%s" % (e["id"], idv)
    r["fuente"] = FUENTE_ID
    r["url_fuente"] = e.get("url") or ""
    r["licencia"] = e.get("licencia") or ""
    r["atribucion"] = e.get("atribucion") or ""
    r["metodo"] = "volcado" if e["tecnologia"] in ("fichero", "ckan_descarga") else "api"
    r["confianza_fuente"] = e.get("confianza", 0.8)
    r["categoria_fuente"] = r.get("categoria_fuente", "")
    return {k: v for k, v in r.items() if v not in ("", None) or k in ("es_persona_fisica", "lat", "lon")}


# ---------------------------------------------------------------------------
# Filtros en cliente
# ---------------------------------------------------------------------------

def _pasa_cliente(e, d, r, f):
    fila = None
    for c in e.get("filtros_cliente") or []:
        fila = fila or _Fila(d)
        v = _limpiar(fila.crudo(c["col"]))
        if c.get("no_vacio") and not v:
            return False
        if c.get("valores") and _norm(v) not in [_norm(x) for x in c["valores"]]:
            return False
        if c.get("excluir") and _norm(v) in [_norm(x) for x in c["excluir"]]:
            return False
    if f.cond:
        fila = fila or _Fila(d)
        for c in f.cond.get("filtro") or []:
            if not _cumple_cond(c, fila.crudo(c["col"])):
                return False
    if f.municipio:
        mun = _norm(r.get("municipio", ""))
        modo = e.get("municipio_modo", "exacto")
        objetivos = [_norm(v) for v in f.municipio]
        if modo == "contiene":
            fila = fila or _Fila(d)
            cols = _lista((e.get("columnas_filtro") or {}).get("municipio"))
            texto = " ".join(_norm(fila.valor(c)) for c in cols) + " " + mun
            if not any(o and o in texto for o in objetivos):
                return False
        elif mun not in objetivos:
            return False
    if f.provincia:
        segs = [_norm(x) for x in re.split(r"[/]", r.get("provincia", "")) if x.strip()] + [_norm(r.get("provincia", ""))]
        if not any(sg in [_norm(v) for v in f.provincia] for sg in segs):
            return False
    if f.cp:
        cp = (r.get("cp") or "").lstrip("0")
        if cp != f.cp.lstrip("0"):
            return False
    if f.bbox and _tiene_coords(e):
        lat, lon = r.get("lat"), r.get("lon")
        if lat is None or lon is None:
            return False
        s, o, n, este = f.bbox
        if not (s <= lat <= n and o <= lon <= este):
            return False
        if f.centro and comun.haversine_km(f.centro[0], f.centro[1], lat, lon) > f.centro[2] + 1e-6:
            return False
    fd = r.get("fecha_dato")
    if fd and (f.desde or f.hasta) and re.match(r"\d{4}-\d{2}-\d{2}$", fd):
        if f.desde and fd < f.desde:
            return False
        if f.hasta and fd > f.hasta:
            return False
    return True


# ---------------------------------------------------------------------------
# Selección de conjuntos
# ---------------------------------------------------------------------------

def _centro_consulta(c):
    zona = c.get("zona") if isinstance(c.get("zona"), dict) else None
    if c.get("lat") is not None and c.get("lon") is not None:
        try:
            return float(c["lat"]), float(c["lon"])
        except (TypeError, ValueError):
            return None
    if zona and zona.get("lat") is not None:
        return float(zona["lat"]), float(zona["lon"])
    if c.get("bbox"):
        try:
            b = [float(x) for x in c["bbox"]]
            return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        except (TypeError, ValueError):
            return None
    return None


def _contiene(bbox, punto):
    return bbox[0] <= punto[0] <= bbox[2] and bbox[1] <= punto[1] <= bbox[3]


def _pais_consulta(c):
    zona = c.get("zona") if isinstance(c.get("zona"), dict) else None
    return _pais_iso(c.get("pais")) or _pais_iso((zona or {}).get("pais")) or "ES"


def _ccaa_consulta(c):
    extra = c.get("extra") or {}
    if extra.get("ccaa"):
        return ccaa_canonica(extra["ccaa"]) or _norm(extra["ccaa"])
    if c.get("provincia"):
        return _ccaa_de_provincia(c["provincia"])
    return ""


def _territorio_ok(e, c, pais, ccaa, punto):
    if (e.get("pais") or "").upper() != pais:
        return False
    ec = e.get("ccaa") or "*"
    if ec != "*":
        if ccaa:
            return _norm(ec) == _norm(ccaa)
        if punto and e.get("bbox"):
            return _contiene(e["bbox"], punto)
    return True


def seleccionar(consulta, cat=None):
    """-> (lista de (entrada, subsector|None), avisos). Aplica las reglas de la cabecera."""
    cat = cargar_catalogo() if cat is None else cat
    avisos = []
    extra = consulta.get("extra") or {}
    pedidos = []
    for v in _lista(extra.get("conjunto")):
        pedidos.extend(x.strip() for x in str(v).split(",") if x.strip())
    cats = []
    for v in _lista(consulta.get("categorias")):
        cats.extend(x.strip() for x in str(v).split(",") if x.strip())
    elegidos, vistos = [], set()

    def alta(e, sk):
        k = (e["id"], sk or "")
        if k not in vistos:
            vistos.add(k)
            elegidos.append((e, sk))

    def por_clave(clave):
        cid, _, sk = clave.partition("/")
        e = _por_id(cat, cid)
        if not e:
            return False
        if sk and sk not in (e.get("subsectores") or {}):
            avisos.append("el conjunto %s no tiene el subsector «%s» (los hay: %s)" % (
                cid, sk, ", ".join(sorted(e.get("subsectores") or {})) or "ninguno"))
            return True
        alta(e, sk or None)
        return True

    for clave in pedidos:
        if not por_clave(clave):
            avisos.append("no conozco el conjunto «%s». Mira «categorias» o el catálogo." % clave)
    if elegidos or pedidos:
        return _expandir(elegidos), avisos
    pais = _pais_consulta(consulta)
    ccaa = _ccaa_consulta(consulta)
    punto = _centro_consulta(consulta)
    terr = [e for e in cat if _territorio_ok(e, consulta, pais, ccaa, punto)]
    sector_pedido = False
    for c in cats:
        if por_clave(c):
            sector_pedido = True
            continue
        sector_pedido = True
        for _p, e, sk, _et in _buscar_en_catalogo(c, terr):
            alta(e, sk)
    if not cats and consulta.get("texto"):
        coinc = _buscar_en_catalogo(consulta["texto"], terr)
        if coinc:
            sector_pedido = True
            for _p, e, sk, _et in coinc:
                alta(e, sk)
    if not sector_pedido:
        for e in terr:
            if not e.get("busca_texto") or consulta.get("texto") or extra.get("q"):
                alta(e, None)
    else:
        if consulta.get("texto") or extra.get("q"):
            for e in terr:
                if e.get("busca_texto"):
                    alta(e, None)
    if sector_pedido and not elegidos:
        avisos.append("ningún conjunto del catálogo casa con ese sector en este territorio")
    return _expandir(elegidos), avisos


def _expandir(elegidos):
    """Si de un conjunto se pidió el conjunto entero y un subsector, se queda el conjunto entero."""
    enteros = {e["id"] for e, sk in elegidos if not sk}
    return [(e, sk) for e, sk in elegidos if not sk or e["id"] not in enteros]


# ---------------------------------------------------------------------------
# Un conjunto, de principio a fin
# ---------------------------------------------------------------------------

def _recorrer(e, sk, consulta, ctx, limite):
    """Generador de registros crudos de un conjunto (con subsector opcional). Lanza _Fallo."""
    sub = (e.get("subsectores") or {}).get(sk) if sk else None
    intentos = _intentos_geo(e, consulta, ctx)
    if not intentos:
        raise _Fallo("este conjunto no sabe filtrar por lo que pides (zona/municipio/provincia/cp/caja)",
                     "no_aplica")
    visto = set()
    agrupa = e.get("agrupar_por")
    grupos = {}
    for f in intentos:
        if sub:
            f.cond = sub
            f.sub_clave = sk
        n_antes = len(visto)
        ya = 0
        solo_cliente = bool(e.get("filtros_cliente")) or bool(
            f.bbox and not e.get("col_geo") and e["tecnologia"] in TECNOLOGIAS_API)
        local = ctx.extra.get("fichero_local")
        if local and e["tecnologia"] in ("fichero", "ckan_descarga") and e["id"] in [
                x.strip().split("/")[0] for x in str(ctx.extra.get("conjunto") or "").split(",")]:
            origen = _filas_local(e, local)
        else:
            origen = _FILAS[e["tecnologia"]](e, f, ctx, 10 ** 9 if solo_cliente else limite)
        for d in origen:
            r = mapear_fila(e, d, ctx)
            if r is None:
                continue
            if not _pasa_cliente(e, d, r, f):
                continue
            if ctx.sin_personas and r.get("es_persona_fisica") is True:
                continue
            if sk:
                r["extra"]["subsector"] = sk
                if sub.get("etiqueta") and not r.get("categoria"):
                    r["categoria"] = sub["etiqueta"]
            if agrupa:
                clave = tuple(r.get(k, "") for k in agrupa)
                g = grupos.get(clave)
                if g is None:
                    grupos[clave] = r
                    visto.add(r["id_fuente"])
                else:
                    a, b = g.get("categoria_fuente", ""), r.get("categoria_fuente", "")
                    if b and b not in a.split(", "):
                        g["categoria_fuente"] = ", ".join(x for x in (a, b) if x)
                continue
            if r.get("id_fuente") in visto:
                continue
            visto.add(r["id_fuente"])
            ya += 1
            yield r
            if ya >= limite:
                return
        if len(visto) > n_antes and not agrupa:
            return          # este intento dio resultados: no se prueban los siguientes
        if grupos:
            break
    if agrupa:
        for i, r in enumerate(grupos.values()):
            if i >= limite:
                return
            yield r


def buscar(consulta):
    """Generador de registros crudos. Nunca lanza excepción: los fallos se anotan en intentos.jsonl."""
    try:
        consulta = dict(consulta or {})
        ctx = _Ctx(consulta)
        try:
            limite = max(1, int(consulta.get("limite") or 500))
        except (TypeError, ValueError):
            limite = 500
        cat = cargar_catalogo()
        for msg in ERRORES_CATALOGO:
            comun.anotar_intento("buscar", FUENTE_ID, "error", msg)
        elegidos, avisos = seleccionar(consulta, cat)
        for a in avisos:
            comun.anotar_intento("buscar", FUENTE_ID, "no_aplica", a)
        if not elegidos:
            return
        por = max(1, int(math.ceil(limite / float(len(elegidos)))))
        total, vistos = 0, set()
        for e, sk in elegidos:
            if total >= limite:
                break
            t0 = time.time()
            n = 0
            nombre = e["id"] + ("/" + sk if sk else "")
            try:
                for r in _recorrer(e, sk, consulta, ctx, min(por, limite - total)):
                    if r["id_fuente"] in vistos:
                        continue
                    vistos.add(r["id_fuente"])
                    n += 1
                    total += 1
                    yield r
                    if total >= limite:
                        break
                comun.anotar_intento("buscar", "%s:%s" % (FUENTE_ID, nombre), "hit" if n else "miss",
                                     "" if n else "el conjunto no devolvió nada para esta consulta", n,
                                     time.time() - t0)
            except _Fallo as ex:
                comun.anotar_intento("buscar", "%s:%s" % (FUENTE_ID, nombre), ex.tipo, str(ex), n,
                                     time.time() - t0)
            except Exception as ex:      # un conjunto roto no tumba a los demás
                comun.anotar_intento("buscar", "%s:%s" % (FUENTE_ID, nombre), "error",
                                     "%s: %s" % (type(ex).__name__, ex), n, time.time() - t0)
        for a in ctx.avisos:
            comun.anotar_intento("buscar", FUENTE_ID, "no_aplica", a)
    except Exception as ex:
        comun.anotar_intento("buscar", FUENTE_ID, "error", "%s: %s" % (type(ex).__name__, ex))
        return


# ---------------------------------------------------------------------------
# CLI de la fuente
# ---------------------------------------------------------------------------

def registrar(sub):
    """Argumentos propios para «cz buscar» (sub es el grupo de argumentos que da cz)."""
    sub.add_argument("--conjunto", help="id de un conjunto del catálogo de datos abiertos (varios, con comas)")
    sub.add_argument("--q", help="texto libre dentro del conjunto (registros mercantiles, p. ej. 'bakery')")
    sub.add_argument("--ccaa", help="comunidad autónoma (si no se deduce de --provincia o de la zona)")
    sub.add_argument("--sin-personas", dest="sin_personas", action="store_true",
                     help="descarta autónomos y personas físicas")
    sub.add_argument("--fichero-local", dest="fichero_local", help="fichero descargado a mano (csv, xlsx o json) "
                     "para un conjunto de tipo fichero/ckan_descarga elegido con --conjunto")
    sub.add_argument("--max-paginas", dest="max_paginas", type=int, help="tope de páginas por conjunto")
    sub.add_argument("--ignorar-robots-api", dest="ignorar_robots_api", action="store_true",
                     help="usa las APIs abiertas aunque su robots.txt las desaconseje (bajo tu responsabilidad)")


def _resumen(e):
    prueba = e.get("prueba") or {}
    return "%-34s %-12s %-7s %-22s %s" % (e["id"], e.get("tecnologia"), e.get("pais"), e.get("ccaa") or "-",
                                           e.get("estado", prueba.get("ok") and "probado" or "sin probar"))


def _comando_probar(cid, limite, ignorar):
    cat = cargar_catalogo()
    e = _por_id(cat, cid)
    if not e:
        print("No existe el conjunto «%s». Usa --listar." % cid)
        return 1
    consulta = {"limite": limite, "pais": e.get("pais"), "extra": {"conjunto": cid}}
    if ignorar:
        consulta["extra"]["ignorar_robots_api"] = "1"
    t0 = time.time()
    n, con_tel, con_mail, con_web, personas = 0, 0, 0, 0, 0
    muestra = None
    for r in buscar(consulta):
        n += 1
        con_tel += 1 if r.get("telefono_1") else 0
        con_mail += 1 if r.get("email") else 0
        con_web += 1 if r.get("web") else 0
        personas += 1 if r.get("es_persona_fisica") else 0
        muestra = muestra or r
    print("%s: %d registros en %.1f s (teléfono %d, email %d, web %d, personas físicas %d)"
          % (cid, n, time.time() - t0, con_tel, con_mail, con_web, personas))
    if muestra:
        print("  ejemplo: %s | %s | %s %s" % (muestra.get("nombre"), muestra.get("direccion", ""),
                                             muestra.get("cp", ""), muestra.get("municipio", "")))
    return 0 if n else 2


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Conector de portales de datos abiertos (catálogo en fuentes/catalogo_datos_abiertos.json).")
    ap.add_argument("--listar", action="store_true", help="lista los conjuntos del catálogo")
    ap.add_argument("--categorias", metavar="TEXTO", help="busca conjuntos por sector")
    ap.add_argument("--probar", metavar="ID", help="consulta unos pocos registros de un conjunto contra la red")
    ap.add_argument("--limite", type=int, default=5)
    ap.add_argument("--ignorar-robots-api", action="store_true")
    a = ap.parse_args(argv)
    cat = cargar_catalogo()
    for m in ERRORES_CATALOGO:
        print("AVISO catálogo: " + m)
    if a.listar:
        for e in cat:
            print(_resumen(e))
        return 0
    if a.categorias:
        for c in categorias(a.categorias):
            print("%-45s %s" % (c["clave"], c["etiqueta"]))
        return 0
    if a.probar:
        return _comando_probar(a.probar, a.limite, a.ignorar_robots_api)
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
