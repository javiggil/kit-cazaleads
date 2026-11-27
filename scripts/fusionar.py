#!/usr/bin/env python3
"""cazaleads · fusionar.py: de leads/crudo/*.jsonl a leads/fichas.jsonl.

Qué hace
    Lee todo el crudo que dejaron las fuentes (contratos.md §3), reconoce qué registros son el mismo
    negocio y deja UNA ficha fusionada por negocio (contratos.md §4), con la procedencia y la
    confianza de cada dato. No hace red y no envía nada. Pasos:

      1. Normaliza: nombre (core y distintivo), teléfonos (E.164; las centralitas 90x/80x no sirven
         de clave), dominios (plataformas de webs con subdominio propio, redes como perfil), CIF/NIF/NIE
         con dígito de control, dirección (tipo de vía + calle + número), geohash de 7 y rubro grueso.
      2. Bloquea: claves baratas unidas con OR (teléfono, dominio, perfil, CIF, geohash y vecinos,
         CP+inicial, calle+número, municipio+nombre, nombre distintivo). Los bloques de más de 60
         registros se descartan (cadenas, centralitas).
      3. Puntúa cada par con pesos tipo Fellegi-Sunter fijados a mano y decide:
             >= 9  misma     (se une)
             5 a 9 probable  (se une; la ficha lleva enlace="probable")
             2 a 5 dudosa    (NUNCA se une sola: va a la cola humana leads/dudosas.jsonl)
             <= 2  distinta
         BORME (y BDNS) solo SUMAN: su dirección es el domicilio social, no el local, y nunca resta.
      4. Agrupa con union-find y comprueba todos los pares cruzados antes de unir dos grupos (evita
         A~B, B~C con A distinto de C). Mismo CIF en otro local = sede (no se une); mismo nombre lejos
         y sin teléfono común = cadena o franquicia (posible_hermana).
      5. Elige el valor de cada campo por confianza: prior(campo, fuente) × decaimiento por edad ×
         método × verificación; dentro de una familia de fuentes (maps y sus copias) se toma el
         máximo y entre familias se combina con noisy-OR; si hay valor rival, la del ganador baja.
         Confianza de ficha = existencia × identidad × datos.
      6. Ids estables entre ejecuciones: cada ficha hereda el id del cluster anterior con más claves
         fuertes en común (history match). Fusión incremental: se parte de leads/fichas.jsonl y se
         conservan los campos que escriben otros módulos (puntuación, canal, estado, geo, web...).
      7. Aplica leads/exclusion.csv (marca no_contactar, no borra) y tope_por_marca de negocio.md
         (marca sobre_tope_marca, no borra).
      8. Pasa a la ficha, con su procedencia, las cifras de volumen que algunas fuentes dejan en «extra»
         (opiniones y nota de Habitissimo, plazas de registros de turismo, empleados de registros de
         otros países). Las usa puntuar.py si negocio.md enciende el volumen de llamadas.

Uso
    python3 scripts/cz.py fusionar [--simular] [--crudo PATRON ...] [--json]
    python3 scripts/fusionar.py --help
    En código: fusionar.ejecutar(simular=False, patrones=None, hoy=None) -> informe (dict)
               fusionar.fusionar_registros(crudos, fichas_previas, ...) -> resultado sin tocar disco

    Cola humana: abre leads/dudosas.jsonl, escribe en «decision» la palabra misma o distinta y vuelve
    a lanzar cz fusionar: la decisión se respeta en todas las ejecuciones siguientes.
    Códigos de salida: 0 hubo resultado útil, 1 uso incorrecto o no hay crudo, 2 fallo al leer o escribir.
    Variable: CAZALEADS_DIR (carpeta de trabajo, por defecto ./leads).

Campos que añade a la ficha (contratos.md §4: cada módulo conserva lo que no conoce)
    ids_fuente (lista «fuente/id_fuente»), ids_anteriores (ids absorbidos por una fusión),
    sedes_misma_empresa (ids con el mismo CIF), marca y sobre_tope_marca (tope_por_marca),
    confianza.identidad / datos / contacto / ficha, cobertura de procedencia por campo.
    Edad del dato = fecha_captura (cuándo la fuente nos lo dio).

De qué ficha sale cada idea
    - fuentes-hueco-fusion-dedupe-confianza.md §4.1 normalización, §4.2 bloqueo, §4.3 similitud de
      nombre, §4.4 tabla de decisión, §4.5 agrupación con restricciones, §4.6 supervivencia por campo,
      §4.7 confianza por dato, §4.8 confianza por ficha, §4.9 procedencia, §4.10 cadenas, sedes,
      cerrados y ejecuciones repetidas, §11 (trampas 1-20). Código reutilizado y adaptado de
      docs/investigacion/fusion-prototipo/fusion_engine.py; banco de pares en tests/test_fusionar.py
      (de fusion_eval.py).
    - contratos.md §3 (crudo), §4 (ficha), §7 (tope_por_marca), §8 (decisiones 2, 3 y 9: decisor al
      vuelo y con caducidad de 365 días, autónomos, caducidad de 90/180 días) y exclusion.csv (§1).
    - 00-mapa.md §4.2: priores por fuente. El rubro grueso es criterio propio: la taxonomía de cada
      fuente es distinta, así que solo penaliza (-5) cuando los dos registros caen en sectores
      claramente distintos y no compatibles.
"""
import argparse
import copy
import datetime
import json
import math
import pathlib
import re
import sys
from difflib import SequenceMatcher
from itertools import combinations

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
import comun  # noqa: E402

# ---------------------------------------------------------------------------
# Tablas (ficha de fusión §4.4, §4.6, §4.7)
# ---------------------------------------------------------------------------

SOCIALES = {"borme", "bdns"}          # su dirección es el domicilio social, no el local
FAMILIA = {
    "osm": "osm", "overture": "overture", "foursquare": "overture", "maps": "maps", "google_places": "maps",
    "borme": "borme", "bdns": "bdns", "web": "web", "manual": "manual", "conocidos": "manual",
    "datos_abiertos": "datos_abiertos",
    "digital": "digital", "internacional": "internacional", "directorios": "directorio",
    "directorio": "directorio", "habitissimo": "directorio", "hotfrog": "directorio",
    "paginasamarillas": "directorio", "cylex": "directorio",
}
PRIOR = {
    "telefono": {"web": .85, "maps": .80, "osm": .65, "directorio": .55, "overture": .55, "borme": 0, "bdns": 0,
                 "datos_abiertos": .60, "digital": .70, "internacional": .60, "manual": .95},
    "web": {"web": .90, "maps": .80, "osm": .65, "directorio": .55, "overture": .55, "borme": 0, "bdns": 0,
            "datos_abiertos": .60, "digital": .85, "internacional": .60, "manual": .95},
    "email": {"web": .85, "directorio": .45, "osm": .60, "maps": .60, "overture": .50, "borme": 0, "bdns": 0,
              "datos_abiertos": .55, "digital": .70, "internacional": .50, "manual": .95},
    "direccion": {"maps": .85, "web": .80, "osm": .75, "directorio": .60, "overture": .60, "borme": 0, "bdns": 0,
                  "datos_abiertos": .80, "digital": .60, "internacional": .60, "manual": .95},
    "nombre": {"maps": .85, "web": .80, "osm": .75, "directorio": .60, "overture": .60, "borme": .50, "bdns": .70,
               "datos_abiertos": .80, "digital": .70, "internacional": .65, "manual": .95},
    "razon_social": {"borme": .95, "web": .70, "directorio": .50, "bdns": .90, "datos_abiertos": .85,
                     "internacional": .80, "manual": .95},
    "cif": {"borme": .95, "web": .80, "directorio": .50, "bdns": .95, "datos_abiertos": .90, "manual": .95},
    "decisor": {"borme": .75, "web": .70, "directorio": .40, "manual": .95},
}
ALIAS_PRIOR = {"categoria": "nombre", "horario": "nombre", "redes": "web", "whatsapp": "web",
               "direccion_social": "razon_social"}
VIDA_MEDIA = {"telefono": 540, "web": 720, "email": 365, "direccion": 1500, "nombre": 1500,
              "razon_social": 3000, "cif": 9999, "decisor": 365}
ALIAS_VIDA = {"categoria": "nombre", "horario": "nombre", "redes": "web", "whatsapp": "web",
              "direccion_social": "razon_social"}
METODO = {"api": 1.0, "volcado": 0.95, "scrape_estructurado": 0.9, "regex": 0.8, "llm": 0.7,
          "inferido": 0.5, "manual": 1.0}
PESO_CAMPO = {"nombre": .15, "telefono": .30, "web": .15, "direccion": .20, "email": .10, "cif": .05, "decisor": .05}
CAMPOS_EV = ("nombre", "razon_social", "categoria", "horario", "direccion", "direccion_social", "telefono",
             "email", "web", "cif", "whatsapp", "redes", "decisor")

PESOS = dict(cif_eq=12, cif_conf=-12, tel_eq=6, tel_conf=-1.5, dom_eq=5, dom_conf=-1.0, soc_eq=3,
             dist50=3, dist150=2, dist400=0.5, dist1000=-1.0, dist_lejos=-3.0,
             dir_eq=3, dir_num_conf=-3, calle_eq=1.0, cp_eq=0.5, cp_conf=-1.5, rubro_eq=0.5, rubro_conf=-5.0)
TABLA_NOMBRE = [(0.95, 4.0), (0.88, 3.0), (0.80, 1.5), (0.65, 0.0), (0.50, -2.0), (0.0, -4.0)]
T_MISMA, T_PROBABLE, T_DISTINTA = 9.0, 5.0, 2.0
MAX_BLOQUE = 60
MAX_ALIAS = 8
DIAS_CADUCADA = 180
DIAS_DECISOR = 365

# Más palabras que no distinguen un negocio de otro (la lista de comun se queda corta con datos reales:
# «Iglesia de San Martín» y «Iglesia de la Santísima Trinidad» no son el mismo sitio).
CATEGORIA_EXTRA = frozenset("""iglesia parroquia ermita catedral convento museo hamburgueseria
pizzeria cerveceria taberna meson asador marisqueria heladeria cafeterias restaurantes bares pharmacy dentista
dentistas instituto colegio escuela gimnasio supermercado autoescuela inmobiliaria abogados despacho consulta
bazar kebab churreria bodega vinoteca""".split())
SANTOS = frozenset(("san", "santa", "santo"))

ARTICULOS = {"de", "del", "la", "las", "el", "los", "y", "e", "en", "a"}
ABREV = {"s": "san", "sta": "santa", "sto": "santo", "hnos": "hermanos", "dr": "doctor", "dra": "doctora",
         "gral": "general", "avda": "avenida", "av": "avenida", "cl": "calle", "c": "calle", "pza": "plaza",
         "pl": "plaza", "plza": "plaza", "ctra": "carretera", "pso": "paseo", "po": "paseo",
         "ma": "maria", "urb": "urbanizacion", "pol": "poligono", "ind": "industrial"}
TIPOS_VIA = {"calle", "avenida", "plaza", "carretera", "paseo", "camino", "ronda", "travesia", "urbanizacion",
             "poligono", "callejon", "glorieta", "bulevar"}

# Rubros gruesos: (prefijos de 4+ letras, palabras exactas). Solo para comparar dos registros.
RUBROS = {
    "hosteleria": (("restaur", "cervecer", "meson", "taberna", "pizzer", "hamburg", "bocadill", "cafeter", "asador",
                    "marisquer", "vinoteca", "gastro", "tapas", "churrer", "kebab", "burger", "sushi", "taquer", "steak",
                    "coffee"), ("bar", "cafe", "pub", "food")),
    "panaderia": (("panader", "pasteler", "bakery", "confiter", "reposter"), ("horno",)),
    "alimentacion": (("carnicer", "pescader", "fruter", "supermerc", "ultramar", "alimenta", "charcuter",
                      "supermarket", "butcher", "greengrocer", "convenien", "fishmonger", "herbolar"), ("deli",)),
    "salud": (("dent", "clinic", "medic", "doctor", "fisioter", "psicolog", "podolog", "hospital", "healthcare",
               "physio", "logoped", "enfermer", "salud", "quiropr", "osteop", "nutric", "ginecol"), ()),
    "farmacia": (("farmac", "pharmac", "parafarmac"), ()),
    "optica": (("optic", "optom"), ()),
    "veterinaria": (("veterin", "mascota", "canina", "animal"), ("pet",)),
    "belleza": (("peluquer", "hairdress", "barber", "estetic", "beauty", "manicur", "masaje", "depilac", "tatuaj",
                 "cosmet"), ("hair", "spa", "unas")),
    "gestoria": (("gestor", "asesor", "abogad", "fiscal", "contab", "notari", "laboral", "lawyer", "accountant",
                  "notary", "consult", "tributar"), ("tax", "law")),
    "inmobiliaria": (("inmobil", "estate"), ()),
    "finanzas": (("seguro", "financ", "insuran", "bank", "banco", "prestam"), ()),
    "construccion": (("reform", "constru", "fontaner", "electric", "carpinter", "pintor", "albanil", "cerrajer",
                      "climatiz", "instalac", "plumber", "carpenter", "builder", "handyman", "aislam", "cristaler"), ()),
    "automocion": (("mecanic", "automov", "neumatic", "vehic", "concesion", "gasolin"), ("car", "auto")),
    "educacion": (("academ", "escuela", "colegi", "formac", "idioma", "school", "educat", "autoescuel", "guarder",
                   "univers"), ()),
    "alojamiento": (("hostal", "hotel", "alojam", "pension", "apartam", "lodging", "hostel", "camping", "guest"), ()),
    "moda": (("ropa", "moda", "zapater", "boutique", "clothes", "shoe", "calzad", "joyer", "complement", "jewel",
              "textil"), ("fashion",)),
    "hogar": (("mueble", "decorac", "ferreter", "bricola", "hardware", "furnit", "electrodom", "ilumin", "colchon",
               "cortin"), ()),
    "libreria": (("libreri", "papeler", "book", "kiosk", "estanc"), ()),
    "floristeria": (("florist", "flower", "garden", "jardin", "vivero"), ()),
    "informatica": (("informat", "tecnolog", "ordenad", "comput", "electron", "telecom"), ()),
    "lugar": (("iglesia", "parroquia", "catedral", "ermita", "convento", "museo", "monument", "church", "worship",
               "monaster", "catholic", "cemente", "ayuntam", "bibliotec", "castillo", "landmark", "historical",
               "tourist", "attraction"), ()),
    "deporte": (("gimnas", "deport", "sport", "fitness", "yoga", "pilates"), ("gym",)),
}
RUBROS_COMPATIBLES = {frozenset(p) for p in (
    ("hosteleria", "panaderia"), ("panaderia", "alimentacion"), ("salud", "farmacia"), ("gestoria", "finanzas"),
    ("gestoria", "inmobiliaria"), ("hogar", "construccion"),
)}


# ---------------------------------------------------------------------------
# 1. Normalización
# ---------------------------------------------------------------------------

def _norm_texto(s):
    s = comun.sin_tildes((s or "").lower().replace("º", "o").replace("ª", "a")).replace("&", " y ")
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s./]", " ", s)).strip()


def _norm_direccion(raw):
    """-> (tipo, calle, numero). Tolera «C/», «Avda.», «nº», «s/n», coma y piso."""
    if not raw:
        return None, None, None
    s = _norm_texto(raw)
    s = re.sub(r"\bc ?/", "calle ", s)
    s = re.sub(r"\bs ?/ ?n\b", " sn ", s)
    s = re.sub(r"\b(numero|num|nro|no)\b\.?", " ", s)
    s = s.replace("/", " ").replace(".", " ")
    toks = [ABREV.get(t, t) for t in s.split()]
    num = None
    for i, t in enumerate(toks):
        if re.fullmatch(r"\d+[a-z]?|sn", t) and i > 0:
            num = t
            toks = toks[:i]
            break
    tipo = toks[0] if toks and toks[0] in TIPOS_VIA else None
    if tipo:
        toks = toks[1:]
    toks = [t for t in toks if t not in ARTICULOS]
    return tipo, " ".join(toks), num


def _fecha10(v):
    s = str(v or "")[:10]
    try:
        datetime.date.fromisoformat(s)
        return s
    except ValueError:
        return ""


def _lista(v):
    if v is None or v == "":
        return []
    if isinstance(v, (list, tuple, set)):
        out = []
        for x in v:
            out.extend(_lista(x))
        return out
    if isinstance(v, dict):
        return []
    return [str(v).strip()] if str(v).strip() else []


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _red_de(url):
    """Nombre corto de la red o agregador de una URL (facebook, instagram, whatsapp...)."""
    h = comun._host_de(url) if hasattr(comun, "_host_de") else None
    if not h:
        return ""
    if h in ("wa.me", "api.whatsapp.com", "web.whatsapp.com") or h.endswith("whatsapp.com"):
        return "whatsapp"
    reg = ".".join(h.split(".")[-2:])
    return reg.split(".")[0]


def _perfil(url, red=None):
    """Clave «red/perfil» de una URL de red social; None si no hay perfil."""
    u = str(url or "").strip()
    if not u:
        return None
    if "://" not in u and "/" not in u and "." not in u:       # un usuario suelto
        return "%s/%s" % (red, u.lower().strip("@/")) if red else None
    nu = comun.norm_url(u)
    if not nu:
        return None
    r = red or _red_de(nu)
    seg = [s for s in re.sub(r"^https?://[^/]+/?", "", nu.split("?")[0]).split("/") if s]
    if not r or not seg:
        return None
    return "%s/%s" % (r, seg[0].lower().strip("@"))


def _rubro(texto):
    """Rubro grueso de un texto de categoría, o None si no hay o es ambiguo."""
    toks = re.findall(r"[a-z]+", comun.sin_tildes(str(texto or "").lower()))
    hits = set()
    for g, (pref, exact) in RUBROS.items():
        for t in toks:
            if t in exact or any(t.startswith(p) for p in pref):
                hits.add(g)
                break
    return next(iter(hits)) if len(hits) == 1 else None


def _es_cierre(c):
    ex = c.get("extra") or {}
    est = str(ex.get("estado") or ex.get("status") or c.get("estado") or "").lower()
    if re.search(r"permanent|definitiv", est):
        return True
    tags = ex.get("tags_osm") or {}
    if any(str(k).startswith(("disused", "abandoned", "removed")) for k in tags):
        return True
    for s in c.get("senales") or []:
        if isinstance(s, dict) and re.match(r"(disolucion|extincion)", comun.sin_tildes(str(s.get("senal") or "")).lower()):
            return True
    return False


def construir_rec(c):
    """Registro crudo -> registro interno normalizado. Los valores originales se conservan."""
    fuente = str(c.get("fuente") or "").strip().lower()
    ex = c.get("extra") if isinstance(c.get("extra"), dict) else {}
    pais = (str(c.get("pais") or "ES").strip().upper() or "ES")[:2]
    r = {
        "fuente": fuente, "id": str(c.get("id_fuente") or "").strip(), "familia": FAMILIA.get(fuente, fuente),
        "nombre": str(c.get("nombre") or "").strip(), "razon_social": str(c.get("razon_social") or "").strip(),
        "nif": str(c.get("nif") or "").strip(), "direccion": str(c.get("direccion") or "").strip(),
        "cp": re.sub(r"\s+", "", str(c.get("cp") or "")), "municipio": str(c.get("municipio") or "").strip(),
        "provincia": str(c.get("provincia") or "").strip(), "pais": pais,
        "categoria": str(c.get("categoria") or "").strip(), "categoria_fuente": str(c.get("categoria_fuente") or "").strip(),
        "horario": str(c.get("horario") or "").strip(), "url": str(c.get("url_fuente") or "").strip(),
        "fecha": _fecha10(c.get("fecha_captura")) or "", "metodo": str(c.get("metodo") or "scrape_estructurado"),
        "social": fuente in SOCIALES, "pf": c.get("es_persona_fisica"), "senales": [], "extra": ex,
        "cierre": _es_cierre(c), "conf_fuente": _num(c.get("confianza_fuente")),
        "marca": str(ex.get("marca") or "").strip(), "cadena": bool(ex.get("cadena")),
    }
    r["clave"] = "%s/%s" % (fuente, r["id"])
    lat, lon = _num(c.get("lat")), _num(c.get("lon"))
    r["pos"] = (lat, lon) if lat is not None and lon is not None and abs(lat) <= 90 and abs(lon) <= 180 \
        and not (lat == 0 and lon == 0) else None
    # teléfonos
    crudos = _lista([c.get("telefono_1"), c.get("telefono_2")])
    for t in ex.get("telefonos") or []:
        crudos.extend(_lista(t.get("telefono") if isinstance(t, dict) else t))
    tels, vistos = [], set()
    for raw in crudos:
        d = comun.norm_telefono(raw, pais)
        if d and d["e164"] not in vistos:
            vistos.add(d["e164"])
            tels.append({"e164": d["e164"], "tipo": d["tipo"], "raw": raw})
    r["tels"] = tels
    # emails
    emails, vistos = [], set()
    for raw in _lista([c.get("email"), ex.get("emails"), ex.get("emails_adicionales")]):
        for e in re.split(r"[;,\s]+", raw):
            e = e.strip().strip("<>").lower()
            if "@" in e and "." in e.rsplit("@", 1)[1] and e not in vistos:
                vistos.add(e)
                emails.append(e)
    r["emails"] = emails
    # webs y redes
    redes = {}
    if isinstance(c.get("redes"), dict):
        for k, v in c["redes"].items():
            v = str(v or "").strip()
            if v:
                redes[str(k).lower()] = v
    webs, vistos = [], set()
    for raw in _lista([c.get("web"), ex.get("webs")]):
        u = comun.norm_url(raw)
        if not u:
            continue
        dom = comun.norm_dominio(u)
        if comun.es_agregador(u):
            red = _red_de(u)
            redes.setdefault(red or "otra", u)
            continue
        if dom and dom not in vistos:
            vistos.add(dom)
            webs.append({"url": u, "dom": dom})
    r["webs"] = webs
    wa = str(ex.get("whatsapp") or redes.get("whatsapp") or "").strip()
    if wa and not wa.lower().startswith("http"):
        d = re.sub(r"\D", "", wa)
        wa = ("https://wa.me/" + d) if len(d) >= 9 else ""
    r["whatsapp"] = wa
    if wa:
        redes["whatsapp"] = wa
    r["redes"] = redes
    # señales y decisor
    for s in c.get("senales") or []:
        if isinstance(s, dict) and s.get("senal"):
            r["senales"].append({"senal": str(s.get("senal")), "valor": str(s.get("valor", "")),
                                 "peso": s.get("peso", 0), "evidencia_url": str(s.get("evidencia_url", "")),
                                 "fuente": str(s.get("fuente") or fuente), "fecha": str(s.get("fecha", "")),
                                 "caduca": str(s.get("caduca", ""))})
    d = c.get("decisor")
    r["decisor"] = d if isinstance(d, dict) and str(d.get("nombre") or "").strip() else None
    r["n"] = _normalizar(r)
    return r


def _normalizar(r):
    n = {}
    n["core"], n["dist"] = comun.norm_nombre(r["nombre"])
    toks = [t for t in n["dist"].split() if t not in CATEGORIA_EXTRA and t not in SANTOS]
    if toks:
        n["dist"] = " ".join(toks)
    n["tels_todos"] = {t["e164"] for t in r["tels"]}
    n["tels"] = {t["e164"] for t in r["tels"] if t["tipo"] != "especial"}
    n["doms"] = {w["dom"] for w in r["webs"]}
    for e in r["emails"]:
        if not comun.es_correo_gratuito(e):
            dm = comun.norm_dominio(e)
            if dm:
                n["doms"].add(dm)
    socs = set()
    for red, url in r["redes"].items():
        p = _perfil(url, red if not str(url).lower().startswith("http") else None)
        if p and not p.startswith("whatsapp/"):
            socs.add(p)
    n["socs"] = socs
    ok = comun.validar_cif(r["nif"]) if r["nif"] else None
    n["cif"] = ok
    r["nif_invalido"] = bool(r["nif"]) and not ok
    n["tipo"], n["calle"], n["num"] = _norm_direccion(r["direccion"])
    n["cp"] = r["cp"]
    n["mun"] = _norm_texto(r["municipio"])
    n["pos"] = r["pos"]
    n["geo7"] = comun.geohash(r["pos"][0], r["pos"][1], 7) if r["pos"] else None
    n["rubro"] = _rubro(r["categoria"] + " " + r["categoria_fuente"]) if not r["social"] else None
    return n


# ---------------------------------------------------------------------------
# 2. Similitud y bloqueo
# ---------------------------------------------------------------------------

def _jaro(a, b):
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    w = max(max(len(a), len(b)) // 2 - 1, 0)
    ma, mb = [False] * len(a), [False] * len(b)
    m = 0
    for i, ca in enumerate(a):
        for j in range(max(0, i - w), min(len(b), i + w + 1)):
            if not mb[j] and b[j] == ca:
                ma[i] = mb[j] = True
                m += 1
                break
    if not m:
        return 0.0
    t = k = 0
    for i in range(len(a)):
        if ma[i]:
            while not mb[k]:
                k += 1
            if a[i] != b[k]:
                t += 1
            k += 1
    return (m / len(a) + m / len(b) + (m - t / 2) / m) / 3


def jaro_winkler(a, b, p=0.1):
    j = _jaro(a, b)
    if j <= 0.7:
        return j
    pref = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        pref += 1
    return j + pref * p * (1 - j)


def sim_cadena(a, b):
    """Mejor de: Jaro-Winkler, SequenceMatcher, JW con tokens ordenados e inclusión de tokens."""
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    solap = len(ta & tb) / min(len(ta), len(tb))
    contiene = 0.9 * solap if solap == 1 and min(len(ta), len(tb)) >= 2 else 0.0
    ordenados = lambda s: " ".join(sorted(s.split()))  # noqa: E731
    return max(jaro_winkler(a, b), SequenceMatcher(None, a, b).ratio(),
               jaro_winkler(ordenados(a), ordenados(b)), contiene)


def sim_nombre(na, nb):
    s_core = sim_cadena(na["core"], nb["core"])
    s_dist = sim_cadena(na["dist"], nb["dist"])
    if na["dist"] == na["core"] and nb["dist"] == nb["core"]:
        return s_core
    return 0.35 * s_core + 0.65 * s_dist        # «Peluquería Ana» vs «Peluquería Eva» no puntúan alto


def _celda_geohash(prec=7):
    b = 5 * prec
    return 180.0 / 2 ** (b // 2), 360.0 / 2 ** ((b + 1) // 2)


def _geohash_con_vecinos(lat, lon, prec=7):
    dla, dlo = _celda_geohash(prec)
    return {comun.geohash(lat + i * dla, lon + j * dlo, prec) for i in (-1, 0, 1) for j in (-1, 0, 1)}


def _dist_m(a, b):
    return comun.haversine_km(a[0], a[1], b[0], b[1]) * 1000.0


def claves_bloqueo(r):
    n, ks = r["n"], set()
    for t in n["tels"]:
        ks.add("tel:" + t)
    for d in n["doms"]:
        ks.add("dom:" + d)
    for s in n["socs"]:
        ks.add("soc:" + s)
    if n["cif"]:
        ks.add("cif:" + n["cif"])
    if n["pos"]:
        for g in _geohash_con_vecinos(n["pos"][0], n["pos"][1]):
            ks.add("geo:" + g)
    if n["cp"] and n["dist"]:
        ks.add("cpi:%s|%s" % (n["cp"], n["dist"][:1]))
    if n["calle"] and n["num"] and n["cp"]:
        ks.add("adr:%s|%s|%s" % (n["cp"], n["calle"][:12], n["num"]))
    if n["mun"] and n["dist"]:
        ks.add("mnd:%s|%s" % (n["mun"], n["dist"]))
    if n["dist"] and len(n["dist"]) >= 5 and not r["social"]:
        ks.add("nom:" + n["dist"])
    return ks


def pares_candidatos(recs, max_bloque=MAX_BLOQUE):
    idx, grandes = {}, set()
    for i, r in enumerate(recs):
        for k in claves_bloqueo(r):
            idx.setdefault(k, []).append(i)
    pares = set()
    for k, ids in idx.items():
        if len(ids) > max_bloque:
            grandes.add(k)
            continue
        for a, b in combinations(ids, 2):
            pares.add((a, b))
    return pares, grandes


# ---------------------------------------------------------------------------
# 3. Decisión
# ---------------------------------------------------------------------------

def puntuar_par(a, b, w=PESOS):
    """Suma de pesos fijados a mano. -> (puntuación, razones, flags, similitud de nombre)."""
    na, nb, s, why, fl = a["n"], b["n"], 0.0, [], set()

    def add(v, t):
        nonlocal s
        s += v
        why.append("%s%+.1f" % (t, v))
    social = a["social"] or b["social"]       # domicilio social != local: solo suma si coincide, nunca resta
    if na["cif"] and nb["cif"]:
        add(w["cif_eq"], "cif") if na["cif"] == nb["cif"] else add(w["cif_conf"], "cif!=")
    if na["tels"] and nb["tels"]:
        add(w["tel_eq"], "tel") if na["tels"] & nb["tels"] else add(w["tel_conf"], "tel!=")
    if na["doms"] and nb["doms"]:
        add(w["dom_eq"], "dom") if na["doms"] & nb["doms"] else add(w["dom_conf"], "dom!=")
    if na["socs"] & nb["socs"]:
        add(w["soc_eq"], "red")
    ns = sim_nombre(na, nb)
    add(next(v for th, v in TABLA_NOMBRE if ns >= th), "nom%.2f" % ns)
    d = None
    if na["pos"] and nb["pos"] and not social:
        d = _dist_m(na["pos"], nb["pos"])
        add(w["dist50"] if d <= 50 else w["dist150"] if d <= 150 else w["dist400"] if d <= 400
            else w["dist1000"] if d <= 1000 else w["dist_lejos"], "d%dm" % d)
    if na["calle"] and nb["calle"]:
        cs = sim_cadena(na["calle"], nb["calle"])
        if cs >= 0.85 and na["num"] and nb["num"]:
            if na["num"] == nb["num"]:
                add(w["dir_eq"], "dir")
            elif not social:
                add(w["dir_num_conf"], "dir#!=")
        elif cs >= 0.85:
            add(w["calle_eq"], "calle")
    if na["rubro"] and nb["rubro"]:
        if na["rubro"] == nb["rubro"]:
            add(w["rubro_eq"], "cat")
        elif frozenset((na["rubro"], nb["rubro"])) not in RUBROS_COMPATIBLES:
            add(w["rubro_conf"], "cat!=")
    if na["cp"] and nb["cp"]:
        if na["cp"] == nb["cp"]:
            add(w["cp_eq"], "cp")
        elif not social:
            add(w["cp_conf"], "cp!=")
    tel_comun = bool(na["tels"] & nb["tels"])
    if ns >= 0.88 and d is not None and d > 400 and not tel_comun:
        fl.add("posible_hermana")          # misma marca, otro local: cadena o franquicia
    if na["cif"] and na["cif"] == nb["cif"] and not tel_comun:
        otra_calle = (not social and na["calle"] and nb["calle"] and sim_cadena(na["calle"], nb["calle"]) < 0.6)
        otro_cp = not social and na["cp"] and nb["cp"] and na["cp"] != nb["cp"]
        if (d is not None and d > 150) or otra_calle or otro_cp:
            fl.add("hermana_mismo_cif")      # misma empresa (CIF), otro local: sede, no se fusiona
    return s, why, fl, ns


def decidir(score, flags=(), t=(T_MISMA, T_PROBABLE, T_DISTINTA)):
    if "hermana_mismo_cif" in flags:
        return "distinta"
    if "posible_hermana" in flags:
        return "dudosa" if score >= t[0] else "distinta"
    return "misma" if score >= t[0] else "probable" if score >= t[1] else "dudosa" if score > t[2] else "distinta"


def p_igual(score):
    """Logística a ojo, SIN calibrar (9 -> 0,86; 5 -> 0,50; 2 -> 0,20). Calibrar con la cola humana."""
    return 1 / (1 + math.exp(-(score - 5) / 2.2))


class Agrupador:
    """Union-find con comprobación de todos los pares cruzados (ficha §4.5)."""

    def __init__(self, recs, pares, forzadas=None, t=(T_MISMA, T_PROBABLE, T_DISTINTA)):
        self.recs, self.t = recs, t
        self.forzadas = forzadas or {}
        self._cache = {}
        self.puntuados = []           # (score, a, b, decision, flags, razones, forzada)
        for a, b in sorted(pares):
            sc, why, fl, ns = puntuar_par(recs[a], recs[b])
            dec = decidir(sc, fl, t)
            f = self.forzadas.get(self.clave_par(a, b))
            if f in ("misma", "distinta"):
                dec = f
            self._cache[(a, b)] = (sc, dec, fl)
            self.puntuados.append((sc, a, b, dec, fl, why, f in ("misma", "distinta")))
        self.rechazados = []
        self.union = self._unir()

    def clave_par(self, a, b):
        return "|".join(sorted((self.recs[a]["clave"], self.recs[b]["clave"])))

    def _par(self, x, y):
        k = (x, y) if x < y else (y, x)
        if k not in self._cache:
            sc, why, fl, ns = puntuar_par(self.recs[k[0]], self.recs[k[1]])
            self._cache[k] = (sc, decidir(sc, fl, self.t), fl)
        return self._cache[k]

    def _unir(self):
        recs = self.recs
        padre = list(range(len(recs)))
        miembros = {i: {i} for i in range(len(recs))}
        decs = {i: set() for i in range(len(recs))}

        def find(x):
            while padre[x] != x:
                padre[x] = padre[padre[x]]
                x = padre[x]
            return x
        orden = sorted(self.puntuados, key=lambda t: (-(t[0] + (1000 if t[6] and t[3] == "misma" else 0)), t[1], t[2]))
        for sc, a, b, dec, fl, why, forz in orden:
            if dec not in ("misma", "probable"):
                continue
            ra, rb = find(a), find(b)
            if ra == rb:
                continue
            malo = None
            if not forz:                  # una decisión humana pesa más que cualquier cruce
                for x in sorted(miembros[ra]):
                    for y in sorted(miembros[rb]):
                        s2, d2, f2 = self._par(x, y)
                        cx, cy = recs[x]["n"]["cif"], recs[y]["n"]["cif"]
                        if d2 == "distinta" or (cx and cy and cx != cy):
                            malo = (x, y)
                            break
                    if malo:
                        break
            if malo:
                self.rechazados.append((a, b, sc, malo))
                continue
            padre[rb] = ra
            miembros[ra] |= miembros.pop(rb)
            decs[ra] |= decs.pop(rb) | {"misma" if (dec == "misma" or forz) else "probable"}
        self.decisiones = decs
        return [sorted(m) for m in sorted(miembros.values(), key=lambda m: min(m))], \
               {min(m): decs[r] for r, m in miembros.items()}

    @property
    def clusters(self):
        return self.union[0]

    def decisiones_cluster(self, miembros):
        return self.union[1].get(min(miembros), set())

    def puntuacion(self, a, b):
        k = (a, b) if a < b else (b, a)
        return self._cache[k][0] if k in self._cache else None


# ---------------------------------------------------------------------------
# 4. Evidencias, supervivencia y confianza (ficha §4.6 a §4.9)
# ---------------------------------------------------------------------------

def _edad(fecha, hoy):
    if not fecha:
        return 730
    try:
        return max((hoy - datetime.date.fromisoformat(fecha[:10])).days, 0)
    except ValueError:
        return 730


def _prior(campo, familia):
    fila = PRIOR.get(ALIAS_PRIOR.get(campo, campo)) or PRIOR["nombre"]
    return fila.get(familia, 0.40)


def conf_evidencia(campo, ev, hoy):
    """prior × decaimiento × método × verificación, máximo 0,99 (ficha §4.7)."""
    vida = VIDA_MEDIA.get(ALIAS_VIDA.get(campo, campo), 730)
    decae = max(0.5 ** (_edad(ev["fecha"], hoy) / vida), 0.2)
    v = ev.get("verif") or {}
    vf = 1.0
    if campo == "email":
        vf = 1.0 if v.get("mx") else 0.3 if v.get("mx") is False else 0.8
    if campo == "telefono" and v.get("tipo") == "especial":
        vf = 0.5
    return round(min(_prior(campo, ev["familia"]) * decae * METODO.get(ev["metodo"], 0.8) * vf, 0.99), 4)


def _clave_valor(campo, valor):
    """Clave de comparación del valor; None si no vale."""
    if campo == "telefono":
        d = comun.norm_telefono(valor)
        return d["e164"] if d else None
    if campo == "email":
        v = str(valor or "").strip().lower()
        return v if "@" in v else None
    if campo == "web":
        return comun.norm_dominio(valor)
    if campo in ("nombre", "razon_social"):
        return comun.norm_nombre(valor)[0] or None
    if campo in ("direccion", "direccion_social"):
        t, c, n = _norm_direccion(valor)
        return ("%s|%s" % (c, n)) if c else None
    if campo == "cif":
        return comun.validar_cif(valor)
    if campo == "decisor":
        nombre = valor.get("nombre") if isinstance(valor, dict) else valor
        return _norm_texto(nombre) or None
    if campo == "redes":
        return _perfil(valor) or str(valor).strip().lower() or None
    return _norm_texto(str(valor)) or None


def _ev(campo, valor, fuente, url, fecha, metodo, hoy, rec=None, verif=None, bruto=None):
    clave = _clave_valor(campo, valor)
    if not clave:
        return None
    ev = {"campo": campo, "valor": valor, "bruto": bruto if bruto is not None else valor, "clave": clave,
          "fuente": fuente, "familia": FAMILIA.get(fuente, fuente), "url": url or "", "fecha": fecha or "",
          "metodo": metodo if metodo in METODO else "scrape_estructurado", "verif": verif or {}, "rec": rec}
    ev["conf"] = conf_evidencia(campo, ev, hoy)
    return ev if ev["conf"] > 0 else None


def evidencias_de_recs(recs, hoy):
    out = {c: [] for c in CAMPOS_EV}

    def poner(campo, valor, r, **kw):
        e = _ev(campo, valor, r["fuente"], r["url"], r["fecha"], r["metodo"], hoy, rec=r, **kw)
        if e:
            out[campo].append(e)
    for r in recs:
        if r["nombre"]:
            poner("nombre", r["nombre"], r)
        rs = r["razon_social"] or (r["nombre"] if r["social"] else "")
        if rs:
            poner("razon_social", rs, r)
        if r["categoria"]:
            poner("categoria", r["categoria"], r)
        if r["horario"]:
            poner("horario", r["horario"], r)
        if r["direccion"]:
            poner("direccion_social" if r["social"] else "direccion", r["direccion"], r)
        for t in r["tels"]:
            poner("telefono", t["e164"], r, verif={"tipo": t["tipo"]}, bruto=t["raw"])
        for e in r["emails"]:
            poner("email", e, r)
        for w in r["webs"]:
            poner("web", w["url"], r)
        for red, url in r["redes"].items():
            if red != "whatsapp":
                poner("redes", url, r, bruto=(red, url))
        if r["whatsapp"]:
            poner("whatsapp", r["whatsapp"], r)
        if r["nif"] and r["n"]["cif"]:
            poner("cif", r["n"]["cif"], r, bruto=r["nif"])
        if r["decisor"] and _edad(r["fecha"], hoy) <= DIAS_DECISOR:
            poner("decisor", r["decisor"], r)
    return out


def evidencias_previas(prev, fuentes_crudo, hoy):
    """Entradas de procedencia de una ficha anterior cuya fuente NO está en el crudo de esta ejecución
    (web, manual...): se conservan como evidencia. Las de fuentes del crudo se regeneran del crudo."""
    out = {c: [] for c in CAMPOS_EV}
    proc = prev.get("procedencia") if isinstance(prev, dict) else None
    if not isinstance(proc, dict):
        return out
    for campo in CAMPOS_EV:
        for e in proc.get(campo) or []:
            if not isinstance(e, dict) or str(e.get("fuente") or "").lower() in fuentes_crudo:
                continue
            fuente = str(e.get("fuente") or "").lower()
            if campo == "decisor" and _edad(_fecha10(e.get("fecha")), hoy) > DIAS_DECISOR:
                continue
            valores = [(e.get("valor"), None)]
            if campo == "redes" and isinstance(e.get("valor"), dict):
                # web.py anota «redes» como {red: url}: una evidencia por red
                valores = [(u, (str(r), u)) for r, u in e["valor"].items() if u]
            for valor, bruto in valores:
                ev = _ev(campo, valor, fuente, e.get("url"), _fecha10(e.get("fecha")), e.get("metodo"), hoy, bruto=bruto)
                if ev:
                    out[campo].append(ev)
    return out


def combinar_familias(items):
    """Dentro de una familia el máximo (no son independientes); entre familias, noisy-OR."""
    mejor = {}
    for fam, c in items:
        mejor[fam] = max(mejor.get(fam, 0), c)
    p = 1.0
    for c in mejor.values():
        p *= (1 - c)
    return 1 - p, sorted(mejor)


def superviviente(campo, evs):
    """El valor con más confianza acumulada gana; las variantes de escritura suman, no compiten."""
    grupos = {}
    for e in evs:
        grupos.setdefault(e["clave"], []).append(e)
    if not grupos:
        return None
    if campo in ("nombre", "razon_social", "direccion", "direccion_social"):
        claves = sorted(grupos, key=lambda k: (-len(grupos[k]), k))
        for i, k in enumerate(claves):
            if k in grupos:
                for k2 in claves[i + 1:]:
                    if k2 in grupos and sim_cadena(k, k2) >= 0.85:
                        grupos[k] += grupos.pop(k2)
    puntuados = []
    for k, g in grupos.items():
        c, fams = combinar_familias([(e["familia"], e["conf"]) for e in g])
        nuevo = max(e["fecha"] or "0000" for e in g)
        puntuados.append((c, nuevo, k, g, fams))
    puntuados.sort(key=lambda t: (-t[0], t[1] and "".join(chr(255 - ord(ch)) for ch in t[1]), t[2]))
    c, nuevo, k, g, fams = puntuados[0]
    rival = puntuados[1][0] if len(puntuados) > 1 else 0.0
    ganador = max(g, key=lambda e: (e["conf"], e["fecha"], e["fuente"]))
    return {"valor": ganador["valor"], "bruto": ganador["bruto"], "ev": ganador, "confianza": round(c * (1 - 0.5 * rival), 3),
            "familias": fams, "evs": g,
            "otros": [(p[3][0]["valor"], round(p[0], 3)) for p in puntuados[1:]]}


def _entrada_proc(e):
    return {"valor": e["valor"], "fuente": e["fuente"], "url": e["url"], "fecha": e["fecha"],
            "metodo": e["metodo"], "confianza": e["conf"]}


def _estado_cierre(recs):
    """¿Hay señal de cierre que no esté desmentida por un dato más fresco? (trampa 9)"""
    cerr = [r["fecha"] for r in recs if r["cierre"]]
    if not cerr:
        return False
    vivos = [r["fecha"] for r in recs if not r["cierre"] and r["fecha"]]
    if vivos and cerr and max(vivos) > (max(cerr) or "0000"):
        d1 = datetime.date.fromisoformat(max(vivos))
        d0 = datetime.date.fromisoformat(max(cerr)) if max(cerr) else d1
        if (d1 - d0).days > 30:
            return False
    return True


def confianza_existencia(recs, familias_extra, hoy):
    fams = {r["familia"] for r in recs} | set(familias_extra)
    p = min(0.60 + 0.10 * len(fams), 0.95)
    cerrado = _estado_cierre(recs)
    if cerrado:
        p *= 0.3
    return round(p, 3), cerrado


def confianza_identidad(n, enlaces):
    """Mínimo, sobre los miembros, del mejor enlace de cada uno (enlaces: {(i,j): puntuación})."""
    if n == 1:
        return 1.0
    mejor = [0.0] * n
    for (i, j), sc in enlaces.items():
        mejor[i] = max(mejor[i], p_igual(sc))
        mejor[j] = max(mejor[j], p_igual(sc))
    return round(min(mejor), 3)


# ---------------------------------------------------------------------------
# 5. Ids estables (ficha §4.10, history match)
# ---------------------------------------------------------------------------

PESO_CLAVE = {"src": 3.0, "cif+cp": 3.0, "tel": 2.0, "dom": 2.0, "geo+nom": 1.5, "nom+cp": 1.0}


def claves_fuertes(recs, ids_fuente=()):
    ks = set()
    for r in recs:
        n = r["n"]
        if n["cif"] and n["cp"]:
            ks.add("cif+cp:%s|%s" % (n["cif"], n["cp"]))
        for t in n["tels"]:
            ks.add("tel:" + t)
        for d in n["doms"]:
            ks.add("dom:" + d)
        if n["geo7"] and n["dist"]:
            ks.add("geo+nom:%s|%s" % (n["geo7"], n["dist"][:8]))
        if n["cp"] and n["dist"]:
            ks.add("nom+cp:%s|%s" % (n["dist"], n["cp"]))
        if r["id"] and r["fuente"] != "ficha":
            ks.add("src:" + r["clave"])
    for s in ids_fuente:
        ks.add("src:" + str(s))
    return ks


def _rec_de_ficha(f):
    """Ficha -> registro interno, solo para calcular sus claves fuertes."""
    tels = [t for t in (f.get("telefonos") or []) if t] or ([f["telefono"]] if f.get("telefono") else [])
    c = {"nombre": f.get("nombre") or "?", "fuente": "ficha", "id_fuente": f.get("id") or "?",
         "direccion": f.get("direccion"), "cp": f.get("cp"), "municipio": f.get("municipio"), "pais": f.get("pais"),
         "lat": f.get("lat"), "lon": f.get("lon"), "web": f.get("web"), "email": f.get("email"),
         "nif": f.get("cif"), "extra": {"telefonos": tels, "emails": f.get("emails") or []}}
    return construir_rec(c)


def asignar_ids(grupos, registro):
    """grupos: [(claves fuertes del cluster, clave mínima de fuente)]. registro: {id: {clave}}.
    Cada cluster hereda el id con más peso de claves compartidas; las claves que comparten varios ids
    (dominio de cadena, centralita) no votan; dos clusters nunca comparten id.
    -> (ids, absorbidos {indice_cluster: [ids]})"""
    dueno = {}
    for fid, ks in registro.items():
        for k in ks:
            dueno.setdefault(k, set()).add(fid)
    votos = []
    for gi, (ks, _) in enumerate(grupos):
        v = {}
        for k in ks:
            o = dueno.get(k, ())
            if len(o) == 1:
                fid = next(iter(o))
                v[fid] = v.get(fid, 0.0) + PESO_CLAVE.get(k.split(":", 1)[0], 1.0)
        votos.append(v)
    todos = sorted(((-p, fid, gi) for gi, v in enumerate(votos) for fid, p in v.items()),
                   key=lambda t: (t[0], t[1], grupos[t[2]][1]))
    ids, usados = {}, set()
    for p, fid, gi in todos:
        if gi in ids or fid in usados:
            continue
        ids[gi] = fid
        usados.add(fid)
    for gi, (ks, minimo) in sorted(enumerate(grupos), key=lambda t: t[1][1]):
        if gi in ids:
            continue
        sal = 0
        while True:
            fid = comun.id_estable(minimo, *([str(sal)] if sal else []))
            if fid not in usados and fid not in registro:
                break
            sal += 1
        ids[gi] = fid
        usados.add(fid)
    absorbidos = {}
    for fid in sorted(registro):
        if fid in usados:
            continue
        cand = [(p, gi) for gi, v in enumerate(votos) for f, p in v.items() if f == fid]
        if cand:
            p, gi = max(cand, key=lambda t: (t[0], -t[1]))
            absorbidos.setdefault(gi, []).append(fid)
    return [ids[i] for i in range(len(grupos))], absorbidos


# ---------------------------------------------------------------------------
# 6. Construcción de la ficha
# ---------------------------------------------------------------------------

PROPIOS = ("nombre", "alias", "categoria", "horario", "direccion", "cp", "municipio", "provincia", "pais", "lat", "lon",
           "telefono", "telefono_tipo", "telefonos", "email", "emails", "web", "dominio", "whatsapp", "redes",
           "razon_social", "cif", "direccion_social", "es_persona_fisica", "decisor", "fuentes", "ids_fuente",
           "enlace", "posible_hermana", "estado_ficha")
# Si la fusión no calcula nada para estos, se conserva lo que había (geo, web...).
CONSERVAR_SI_VACIO = ("lat", "lon", "cp", "municipio", "provincia", "horario", "categoria", "direccion_social")


def _vacio(v):
    return v is None or v == "" or v == [] or v == {}


def _firma_senal(s):
    return (s.get("senal"), s.get("fuente"), s.get("evidencia_url"), s.get("fecha"), str(s.get("valor")))


# Cifras de volumen que algunas fuentes dejan en «extra» -> campo de la ficha (las lee puntuar.py).
# opiniones y valoracion: Habitissimo. plazas: registros de turismo de datos_abiertos. empleados: registros
# de otros países (Noruega). Si la fuente no lo trae, no pasa nada: el campo no existe.
CIFRAS_EXTRA = (("opiniones", "resenas"), ("valoracion", "valoracion"), ("plazas", "plazas"), ("empleados", "profesionales"))


def cifras_de_recs(f, recs):
    """Pasa a la ficha, con su procedencia, las cifras de volumen de los registros crudos. Lo apuntado a
    mano o leído en la web del negocio se conserva (decide la confianza). -> campos tocados."""
    tocados = []
    for r in sorted(recs, key=lambda r: (r["fecha"], r["clave"])):
        for origen, campo in CIFRAS_EXTRA:
            v = r["extra"].get(origen)
            if v in (None, "") or comun.a_cifra(v) is None:
                continue
            if campo == "valoracion" and not 0 <= comun.a_cifra(v) <= 10:
                continue
            if comun.fijar_cifra(f, campo, v, fuente=r["fuente"], url=r["url"] or None, metodo=r["metodo"],
                                 fecha=r["fecha"] or None):
                tocados.append(campo)
    return tocados


def conocido_de_recs(f, recs):
    """Si alguno de los registros viene de la lista de cercanía (extra.conocido), deja en la ficha a quién
    conoces ahí. Con varios contactos para el mismo negocio manda el más directo (grado menor) y, a igualdad,
    el último apuntado. Sin registros de conocidos, la ficha conserva lo que tuviera."""
    cands = [r["extra"]["conocido"] for r in recs if isinstance(r["extra"].get("conocido"), dict)
             and r["extra"]["conocido"].get("contacto")]
    if not cands:
        return False
    cands.sort(key=lambda c: (int(c.get("grado") or 1), str(c.get("fecha") or "")), reverse=False)
    mejor_grado = int(cands[0].get("grado") or 1)
    mejor = [c for c in cands if int(c.get("grado") or 1) == mejor_grado][-1]
    f["conocido"] = dict(mejor)
    otros = [c.get("contacto") for c in cands if c.get("contacto") != mejor.get("contacto")]
    if otros:
        f["conocido"]["tambien"] = sorted(set(otros))
    return True


def _es_persona_fisica(recs, cif):
    votos = {True: 0.0, False: 0.0}
    for r in recs:
        if r["pf"] in (True, False):
            votos[bool(r["pf"])] += _prior("nombre", r["familia"])
    if votos[True] or votos[False]:
        return votos[True] > votos[False]
    if cif:
        return cif[0] in "0123456789KLMXYZ"
    return None


def construir_ficha(recs, enlaces, enlace, fid, prev, absorbidas, fuentes_crudo, negocio, hoy_s):
    hoy = datetime.date.fromisoformat(hoy_s)
    prev = prev or {}
    evs = evidencias_de_recs(recs, hoy)
    for p in [prev] + list(absorbidas):
        for campo, lista in evidencias_previas(p, fuentes_crudo, hoy).items():
            evs[campo].extend(lista)
    gan = {c: superviviente(c, evs[c]) for c in CAMPOS_EV}
    nombre = gan["nombre"]["valor"] if gan["nombre"] else (recs[0]["nombre"] if recs else prev.get("nombre", ""))
    f = comun.ficha_nueva(nombre)
    for k, v in prev.items():           # lo que no conozco (puntuación, canal, estado...) se conserva
        f[k] = copy.deepcopy(v)
    f["id"] = fid
    f["nombre"] = nombre

    def val(c, defecto=""):
        return gan[c]["valor"] if gan[c] else defecto
    # nombres alternativos: variantes distintas, sin repetir el nombre ganador
    vistos, alias = {gan["nombre"]["ev"]["clave"] if gan["nombre"] else ""}, []
    nombres = sorted(evs["nombre"] + evs["razon_social"], key=lambda e: (-e["conf"], e["valor"]))
    for e in nombres:
        if e["clave"] not in vistos:
            vistos.add(e["clave"])
            alias.append(e["valor"])
    f["alias"] = alias[:MAX_ALIAS]
    f["razon_social"] = val("razon_social")
    f["categoria"] = val("categoria") or prev.get("categoria", "")
    f["horario"] = val("horario") or prev.get("horario", "")
    f["direccion"] = val("direccion")
    f["direccion_social"] = val("direccion_social") or prev.get("direccion_social", "")
    # localización: del registro local más fiable; si no hay ninguno, el domicilio social solo como respaldo
    locales = [r for r in recs if not r["social"]]
    locales.sort(key=lambda r: (-conf_evidencia("direccion", {"familia": r["familia"], "fecha": r["fecha"],
                                                              "metodo": r["metodo"]}, hoy), r["clave"]))
    base = locales or sorted(recs, key=lambda r: r["clave"])

    def primero(campo):
        for r in base:
            if r[campo]:
                return r[campo]
        return ""
    f["cp"] = primero("cp") or prev.get("cp", "")
    f["municipio"] = primero("municipio") or prev.get("municipio", "")
    f["provincia"] = primero("provincia") or prev.get("provincia", "")
    pos = next((r["pos"] for r in base if r["pos"]), None)
    if pos:
        f["lat"], f["lon"] = round(pos[0], 6), round(pos[1], 6)
    pais = sorted({r["pais"] for r in recs})
    f["pais"] = (pais[0] if len(pais) == 1 else next((r["pais"] for r in base), "")) or prev.get("pais") \
        or str(negocio.get("pais") or "ES")
    # teléfono
    g = gan["telefono"]
    if g:
        f["telefono"] = g["valor"]
        f["telefono_tipo"] = next((e["verif"].get("tipo") for e in g["evs"] if e["verif"].get("tipo")), "") or "desconocido"
        porc = {}
        for e in evs["telefono"]:
            porc[e["clave"]] = max(porc.get(e["clave"], 0), e["conf"])
        f["telefonos"] = sorted(porc, key=lambda k: (-porc[k], k))
        if f["telefono_tipo"] == "especial":
            # Un 80x/90x no es una línea del negocio (check §2): no puede ser el principal. Si hay otro, ese;
            # si no, se queda solo en «telefonos» y el principal queda vacío.
            otro = next((e for e in sorted(evs["telefono"], key=lambda e: (-e["conf"], e["clave"]))
                         if (e["verif"] or {}).get("tipo") != "especial"), None)
            if otro:
                f["telefono"], f["telefono_tipo"] = otro["clave"], otro["verif"].get("tipo") or "desconocido"
            else:
                f["telefono"], f["telefono_tipo"] = "", ""
    else:
        f["telefono"], f["telefono_tipo"], f["telefonos"] = "", "", []
    # email
    g = gan["email"]
    if g:
        f["email"] = g["valor"]
        porc = {}
        for e in evs["email"]:
            porc[e["clave"]] = max(porc.get(e["clave"], 0), e["conf"])
        f["emails"] = sorted(porc, key=lambda k: (-porc[k], k))
        if prev.get("email") == g["valor"] and prev.get("email_estado"):
            f["email_estado"] = prev["email_estado"]
        else:
            f["email_estado"] = "sin-comprobar"
    else:
        f["email"], f["emails"], f["email_estado"] = "", [], ""
    # web, redes y whatsapp
    g = gan["web"]
    if g:
        f["web"] = comun.norm_url(g["valor"]) or g["valor"]
        f["dominio"] = comun.norm_dominio(f["web"]) or ""
    else:
        f["web"], f["dominio"] = "", ""
    redes = {}
    for e in sorted(evs["redes"], key=lambda e: (-e["conf"], e["valor"])):
        red = (e["bruto"][0] if isinstance(e["bruto"], tuple) else _red_de(e["valor"])) or "otra"
        redes.setdefault(red, e["valor"] if str(e["valor"]).lower().startswith("http") or not isinstance(e["bruto"], tuple) else e["bruto"][1])
    f["redes"] = redes
    f["whatsapp"] = val("whatsapp")
    # CIF y persona física
    f["cif"] = val("cif")
    f["es_persona_fisica"] = _es_persona_fisica(recs, f["cif"]) if (recs or f["cif"]) else prev.get("es_persona_fisica")
    # decisor
    g = gan["decisor"]
    if g:
        d = g["valor"]
        f["decisor"] = {"nombre": str(d.get("nombre") or "") if isinstance(d, dict) else str(d),
                        "cargo": str(d.get("cargo") or "") if isinstance(d, dict) else "",
                        "url": str(d.get("url") or "") if isinstance(d, dict) else "", "fuente": g["ev"]["fuente"]}
    elif not isinstance(f.get("decisor"), dict) or _edad(_fecha10(prev.get("fecha_actualizacion")), hoy) > DIAS_DECISOR:
        f["decisor"] = {"nombre": "", "cargo": "", "url": "", "fuente": ""}
    for c in CONSERVAR_SI_VACIO:
        if _vacio(f.get(c)) and not _vacio(prev.get(c)):
            f[c] = prev[c]
    # señales: las del crudo y las que ya tenía la ficha (las escribe también el módulo web)
    senales, firmas = [], set()
    for s in list(prev.get("senales") or []) + [s for r in recs for s in r["senales"]]:
        if isinstance(s, dict) and _firma_senal(s) not in firmas:
            firmas.add(_firma_senal(s))
            senales.append(s)
    f["senales"] = sorted(senales, key=lambda s: (str(s.get("fuente")), str(s.get("senal")), str(s.get("fecha"))))
    # fuentes e ids
    fuentes = {r["fuente"] for r in recs}
    for c in CAMPOS_EV:
        fuentes |= {e["fuente"] for e in evs[c]}
    f["fuentes"] = sorted(fuentes)
    f["ids_fuente"] = sorted({r["clave"] for r in recs})
    # procedencia: todas las evidencias, sin repetir (campo, valor, fuente)
    proc = dict(prev.get("procedencia") or {}) if isinstance(prev.get("procedencia"), dict) else {}
    for campo in CAMPOS_EV:
        porclave = {}
        for e in evs[campo]:
            k = (e["clave"], e["fuente"])
            if k not in porclave or (e["fecha"], e["conf"]) > (porclave[k]["fecha"], porclave[k]["conf"]):
                porclave[k] = e
        lista = []
        for e in sorted(porclave.values(), key=lambda e: (-e["conf"], e["fuente"], str(e["clave"]))):
            ent = _entrada_proc(e)
            if campo == "decisor" and isinstance(e["valor"], dict):
                ent["valor"] = str(e["valor"].get("nombre") or "")
            elif campo == "redes":
                ent["valor"] = e["valor"]
            lista.append(ent)
        if lista:
            proc[campo] = lista
        elif campo in proc and campo in ("nombre", "razon_social", "direccion", "direccion_social", "telefono",
                                         "email", "web", "cif", "redes", "whatsapp", "categoria", "horario"):
            proc.pop(campo)
    f["procedencia"] = proc
    cifras_de_recs(f, recs)
    conocido_de_recs(f, recs)
    # confianzas
    p_exist, cerrado = confianza_existencia(recs, [e["familia"] for c in CAMPOS_EV for e in evs[c]], hoy)
    campos_conf = {c: (gan[c]["confianza"] if gan[c] else 0.0) for c in PESO_CAMPO}
    if gan["email"]:
        estado = f.get("email_estado")
        vf = {"sin-MX": 0.3, "desechable": 0.3, "sintaxis-invalida": 0.0}.get(estado)
        if vf is not None:
            campos_conf["email"] = round(campos_conf["email"] * vf, 3)
    datos = sum(PESO_CAMPO[c] * campos_conf[c] for c in PESO_CAMPO) / sum(PESO_CAMPO.values())
    ident = confianza_identidad(len(recs), enlaces) if recs else 1.0
    conf = dict(prev.get("confianza") or {}) if isinstance(prev.get("confianza"), dict) else {}
    conf.update({"existencia": p_exist, "telefono": campos_conf["telefono"], "email": campos_conf["email"],
                 "web": campos_conf["web"], "identidad": ident, "datos": round(datos, 3),
                 "contacto": round(max(campos_conf["telefono"], campos_conf["email"], campos_conf["web"]), 3),
                 "ficha": round(p_exist * ident * datos, 3)})
    f["confianza"] = conf
    f["enlace"] = enlace if len(recs) > 1 else ""
    # estado: cierre > caducada > activa
    capturas = [r["fecha"] for r in recs if r["fecha"]]
    if cerrado:
        f["estado_ficha"] = "posible_cierre"
    elif capturas and _edad(max(capturas), hoy) > DIAS_CADUCADA:
        f["estado_ficha"] = "caducada"
    else:
        f["estado_ficha"] = "activa"
    if absorbidas:
        f["ids_anteriores"] = sorted(set(f.get("ids_anteriores") or []) | {a["id"] for a in absorbidas if a.get("id")})
    f["fecha_alta"] = prev.get("fecha_alta") or hoy_s
    # un no_contactar de una ficha absorbida no se pierde
    for a in absorbidas:
        if a.get("no_contactar") and not f.get("no_contactar"):
            f["no_contactar"] = True
            f["no_contactar_motivo"] = a.get("no_contactar_motivo") or ""
        for sg in a.get("senales") or []:
            if isinstance(sg, dict) and _firma_senal(sg) not in firmas:
                firmas.add(_firma_senal(sg))
                f["senales"].append(sg)
    return f


# ---------------------------------------------------------------------------
# 7. Exclusión y tope por marca
# ---------------------------------------------------------------------------

def cargar_exclusion(filas):
    """filas de exclusion.csv (tipo, valor, motivo, fecha) -> índices por tipo."""
    ex = {"nif": {}, "telefono": {}, "dominio": {}, "nombre": {}, "email": {}}
    n = 0
    for fila in filas or []:
        tipo = comun.sin_tildes(str(fila.get("tipo") or "").strip().lower())
        valor = str(fila.get("valor") or "").strip()
        if not valor:
            continue
        tipo = {"cif": "nif", "tel": "telefono", "web": "dominio", "correo": "email"}.get(tipo, tipo)
        if tipo == "nif":
            clave = comun.validar_cif(valor) or re.sub(r"[\s.-]", "", valor.upper())
        elif tipo == "telefono":
            d = comun.norm_telefono(valor)
            clave = d["e164"] if d else None
        elif tipo == "dominio":
            clave = comun.norm_dominio(valor)
        elif tipo == "nombre":
            clave = comun.norm_nombre(valor)[0]
        elif tipo == "email":
            clave = valor.lower() if "@" in valor else None
        else:
            continue
        if clave:
            ex[tipo].setdefault(clave, (str(fila.get("motivo") or "").strip(), str(fila.get("fecha") or "").strip()))
            n += 1
    return ex, n


def aplicar_exclusion(f, ex):
    """Devuelve (tipo, motivo) si la ficha está en la lista; None si no."""
    cifs = {re.sub(r"[\s.-]", "", str(f.get("cif") or "").upper())} - {""}
    if cifs & set(ex["nif"]):
        k = next(iter(cifs & set(ex["nif"])))
        return "nif", ex["nif"][k]
    tels = set(f.get("telefonos") or []) | ({f["telefono"]} if f.get("telefono") else set())
    for t in sorted(tels):
        if t in ex["telefono"]:
            return "telefono", ex["telefono"][t]
    for e in sorted({str(x).lower() for x in list(f.get("emails") or []) + [f.get("email") or ""] if x}):
        if e in ex["email"]:
            return "email", ex["email"][e]
    doms = set()
    if f.get("dominio"):
        doms.add(f["dominio"])
    for e in list(f.get("emails") or []) + ([f["email"]] if f.get("email") else []):
        if not comun.es_correo_gratuito(e):
            doms.add(comun.norm_dominio(e))
    for d in sorted(x for x in doms if x):
        if d in ex["dominio"]:
            return "dominio", ex["dominio"][d]
    nombres = {comun.norm_nombre(f.get("nombre"))[0], comun.norm_nombre(f.get("razon_social"))[0]}
    nombres |= {comun.norm_nombre(a)[0] for a in f.get("alias") or []}
    for nm in sorted(x for x in nombres if x):
        if nm in ex["nombre"]:
            return "nombre", ex["nombre"][nm]
    return None


def marcar_exclusion(fichas, filas):
    """Marca no_contactar (no borra). Un no_contactar puesto a mano o por el pipeline se respeta; el que
    puso una exclusión anterior se retira si esa entrada ya no está."""
    ex, _ = cargar_exclusion(filas)
    n = 0
    for f in fichas:
        r = aplicar_exclusion(f, ex)
        motivo_actual = str(f.get("no_contactar_motivo") or "")
        if r:
            tipo, (motivo, fecha) = r
            f["no_contactar"] = True
            f["no_contactar_motivo"] = ("lista de exclusión (%s)" % tipo) + (": " + motivo if motivo else "") \
                + (" [%s]" % fecha if fecha else "")
            n += 1
        elif f.get("no_contactar") and motivo_actual.startswith("lista de exclusión"):
            f["no_contactar"] = False
            f["no_contactar_motivo"] = ""
        elif f.get("no_contactar"):
            n += 1
    return n


def aplicar_tope_marca(fichas, tope, aristas):
    """Marca (no borra) las fichas por encima de tope_por_marca de la misma marca. Marca = unión de:
    extra.marca del crudo, mismo dominio propio, cadena (posible_hermana) y sedes del mismo CIF.
    Dentro de la marca se mantienen las de más confianza de ficha."""
    por_id = {f["id"]: f for f in fichas}
    padre = {i: i for i in por_id}

    def find(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    def unir(a, b):
        if a in padre and b in padre:
            ra, rb = find(a), find(b)
            if ra != rb:
                padre[max(ra, rb)] = min(ra, rb)
    for a, b in aristas:
        unir(a, b)
    for clave in ("dominio",):
        d = {}
        for f in fichas:
            if f.get(clave):
                d.setdefault(f[clave], []).append(f["id"])
        for ids in d.values():
            for x in ids[1:]:
                unir(ids[0], x)
    for f in fichas:
        for h in (f.get("posible_hermana") or []) + (f.get("sedes_misma_empresa") or []):
            unir(f["id"], h)
    grupos = {}
    for f in fichas:
        grupos.setdefault(find(f["id"]), []).append(f)
    marcadas = 0
    for g in grupos.values():
        for f in g:
            f.pop("marca", None)
            f["sobre_tope_marca"] = False
        if len(g) < 2:
            for f in g:
                f.pop("sobre_tope_marca", None)
            continue
        cuenta = {}
        for f in g:
            k = comun.norm_nombre(f.get("nombre"))[1] or f.get("nombre")
            cuenta[k] = cuenta.get(k, 0) + 1
        marca = sorted(cuenta, key=lambda k: (-cuenta[k], k))[0]
        g.sort(key=lambda f: (-(f.get("confianza") or {}).get("ficha", 0), f["id"]))
        for i, f in enumerate(g):
            f["marca"] = marca
            if tope and tope > 0 and i >= tope:
                f["sobre_tope_marca"] = True
                marcadas += 1
        if not (tope and tope > 0):
            for f in g:
                f["sobre_tope_marca"] = False
    return marcadas


# ---------------------------------------------------------------------------
# 8. Orquestación
# ---------------------------------------------------------------------------

def _resumen_rec(r):
    return {"fuente": r["fuente"], "id_fuente": r["id"], "nombre": r["nombre"], "direccion": r["direccion"],
            "cp": r["cp"], "telefono": r["tels"][0]["e164"] if r["tels"] else "",
            "web": r["webs"][0]["url"] if r["webs"] else "", "url_fuente": r["url"]}


def _cola_dudosas(agr, recs, cluster_de, ahora, previas):
    """Pares dudosos (y uniones rechazadas por conflicto) entre clusters distintos: el mejor de cada par de
    clusters. Las decisiones humanas ya escritas se conservan al final del fichero."""
    mejor = {}
    for sc, a, b, dec, fl, why, forz in agr.puntuados:
        if forz or cluster_de[a] == cluster_de[b]:
            continue
        motivo = None
        if dec == "dudosa":
            motivo = "posible_hermana_muy_parecida" if "posible_hermana" in fl else "dudosa"
        if motivo:
            k = tuple(sorted((cluster_de[a], cluster_de[b])))
            if k not in mejor or sc > mejor[k][0]:
                mejor[k] = (sc, a, b, why, motivo)
    for a, b, sc, malo in agr.rechazados:
        if cluster_de[a] == cluster_de[b]:
            continue
        k = tuple(sorted((cluster_de[a], cluster_de[b])))
        if k not in mejor:
            mejor[k] = (sc, a, b, ["unión rechazada: %s y %s son distintos" % (recs[malo[0]]["nombre"], recs[malo[1]]["nombre"])],
                        "conflicto_en_cluster")
    resueltas = {p["clave"]: p for p in previas if p.get("decision") in ("misma", "distinta") and p.get("clave")}
    fechas = {p["clave"]: p.get("fecha") for p in previas if p.get("clave") and p.get("fecha")}
    cola = []
    for k in sorted(mejor):
        sc, a, b, why, motivo = mejor[k]
        clave = agr.clave_par(a, b)
        if clave in resueltas:
            continue
        cola.append({"clave": clave, "estado": "pendiente", "motivo": motivo, "puntuacion": round(sc, 1),
                     "p_igual": round(p_igual(sc), 2), "razones": why, "a": _resumen_rec(recs[a]),
                     "b": _resumen_rec(recs[b]), "decision": "", "fecha": fechas.get(clave) or ahora})
    cola.sort(key=lambda d: (-d["puntuacion"], d["clave"]))
    hechas = [dict(p, estado="resuelta") for p in sorted(resueltas.values(), key=lambda p: p["clave"])]
    return cola, hechas


def _firma_datos(f):
    """La ficha sin fechas de actualización ni confianzas: estas últimas cambian solas con el paso de los días
    (decaimiento) y no cuentan como un cambio de datos."""
    g = {k: v for k, v in f.items() if k not in ("fecha_actualizacion", "confianza", "_cluster")}
    proc = g.get("procedencia")
    if isinstance(proc, dict):
        g["procedencia"] = {c: [{k: v for k, v in e.items() if k != "confianza"} if isinstance(e, dict) else e
                                for e in (lista or [])] for c, lista in proc.items()}
    return json.dumps(g, sort_keys=True, default=str)


def _cobertura(fichas, recs_por_fuente, fichas_por_fuente, exclusivas):
    n = len(fichas) or 1
    campos = {
        "telefono": lambda f: bool(f.get("telefono")), "email": lambda f: bool(f.get("email")),
        "web": lambda f: bool(f.get("web")), "direccion": lambda f: bool(f.get("direccion")),
        "coordenadas": lambda f: f.get("lat") is not None and f.get("lon") is not None,
        "cif": lambda f: bool(f.get("cif")), "redes": lambda f: bool(f.get("redes")),
        "whatsapp": lambda f: bool(f.get("whatsapp")),
        "decisor": lambda f: bool((f.get("decisor") or {}).get("nombre")),
        "senales": lambda f: bool(f.get("senales")),
    }
    por_campo = {}
    for c, fn in campos.items():
        k = sum(1 for f in fichas if fn(f))
        por_campo[c] = {"n": k, "pct": round(100.0 * k / n, 1)}
    por_fuente = {}
    for fu, rs in sorted(recs_por_fuente.items()):
        m = len(rs) or 1
        por_fuente[fu] = {
            "registros": len(rs), "fichas": fichas_por_fuente.get(fu, 0), "solo_esta_fuente": exclusivas.get(fu, 0),
            "pct_telefono": round(100.0 * sum(1 for r in rs if r["tels"]) / m, 1),
            "pct_web": round(100.0 * sum(1 for r in rs if r["webs"]) / m, 1),
            "pct_email": round(100.0 * sum(1 for r in rs if r["emails"]) / m, 1),
            "pct_direccion": round(100.0 * sum(1 for r in rs if r["direccion"]) / m, 1),
        }
    return por_campo, por_fuente


def fusionar_registros(crudos, fichas_previas=None, negocio=None, exclusion=None, dudosas_previas=None, hoy=None):
    """Núcleo sin disco. crudos: lista de registros crudos (contratos §3). Devuelve un dict con
    fichas, dudosas, informe y absorbidos. Los crudos con el mismo (fuente, id_fuente) se quedan con el último."""
    hoy_s = hoy or comun.hoy()
    ahora = comun.ahora() if hoy is None else hoy_s + "T00:00:00"
    negocio = negocio or {}
    todas_previas = [copy.deepcopy(f) for f in (fichas_previas or []) if isinstance(f, dict)]
    sin_id = [f for f in todas_previas if not f.get("id")]            # se dejan tal cual, nunca se borran
    fichas_previas = [f for f in todas_previas if f.get("id")]
    previas = {f["id"]: f for f in fichas_previas}
    # 1. registros únicos por (fuente, id_fuente), el de captura más reciente
    ultimo, descartados = {}, 0
    for c in crudos:
        if not isinstance(c, dict) or not str(c.get("nombre") or "").strip() or not c.get("fuente") \
                or str(c.get("id_fuente") or "").strip() == "":
            descartados += 1
            continue
        k = (str(c["fuente"]).lower(), str(c["id_fuente"]).strip())
        if k not in ultimo or str(c.get("fecha_captura") or "") >= str(ultimo[k].get("fecha_captura") or ""):
            ultimo[k] = c
    recs = [construir_rec(ultimo[k]) for k in sorted(ultimo)]
    fuentes_crudo = {r["fuente"] for r in recs}
    # 2. bloqueo, puntuación y agrupación
    forzadas = {p["clave"]: p["decision"] for p in (dudosas_previas or [])
                if p.get("decision") in ("misma", "distinta") and p.get("clave")}
    pares, grandes = pares_candidatos(recs)
    agr = Agrupador(recs, pares, forzadas)
    clusters = agr.clusters
    cluster_de = {}
    for ci, m in enumerate(clusters):
        for x in m:
            cluster_de[x] = ci
    # 3. ids estables
    registro = {}
    for fid, f in previas.items():
        registro[fid] = claves_fuertes([_rec_de_ficha(f)], f.get("ids_fuente") or ())
    grupos = [(claves_fuertes([recs[i] for i in m]), min(recs[i]["clave"] for i in m)) for m in clusters]
    ids, absorbidos = asignar_ids(grupos, registro)
    # 4. fichas
    nuevas, tocadas = [], {}
    for ci, m in enumerate(clusters):
        pos = {x: k for k, x in enumerate(m)}
        enlaces = {(pos[a], pos[b]): agr.puntuacion(a, b) for a, b in combinations(m, 2)
                   if agr.puntuacion(a, b) is not None}
        decs = agr.decisiones_cluster(m)
        enlace = "probable" if "probable" in decs else "misma"
        fid = ids[ci]
        abs_f = [previas[a] for a in absorbidos.get(ci, []) if a in previas]
        f = construir_ficha([recs[i] for i in m], enlaces, enlace, fid, previas.get(fid), abs_f, fuentes_crudo,
                            negocio, hoy_s)
        f["_cluster"] = ci
        nuevas.append(f)
        tocadas[fid] = f
    # 5. cadenas y sedes
    ficha_de = {ci: ids[ci] for ci in range(len(clusters))}
    hermanas, sedes = {}, {}
    aristas = []
    for sc, a, b, dec, fl, why, forz in agr.puntuados:
        ca, cb = cluster_de[a], cluster_de[b]
        if ca == cb:
            continue
        ia, ib = ficha_de[ca], ficha_de[cb]
        if "hermana_mismo_cif" in fl:
            sedes.setdefault(ia, set()).add(ib)
            sedes.setdefault(ib, set()).add(ia)
        elif "posible_hermana" in fl:
            hermanas.setdefault(ia, set()).add(ib)
            hermanas.setdefault(ib, set()).add(ia)
    marcas = {}
    for ci, m in enumerate(clusters):
        mk = {recs[i]["marca"] for i in m if recs[i]["marca"]}
        for x in mk:
            marcas.setdefault(comun.norm_nombre(x)[0], []).append(ficha_de[ci])
    for ids_m in marcas.values():
        for x in ids_m[1:]:
            aristas.append((ids_m[0], x))
    for f in nuevas:
        f["posible_hermana"] = sorted(hermanas.get(f["id"], ()))
        if sedes.get(f["id"]):
            f["sedes_misma_empresa"] = sorted(sedes[f["id"]])
        else:
            f.pop("sedes_misma_empresa", None)
    # 6. unir con las fichas que el crudo no toca (importadas, sin crudo) y con las absorbidas fuera
    absorbidas_ids = {a for lst in absorbidos.values() for a in lst}
    resultado, vistos = [], set()
    for f in fichas_previas:
        fid = f["id"]
        if fid in vistos:
            continue
        vistos.add(fid)
        if fid in absorbidas_ids:
            continue
        resultado.append(tocadas.pop(fid, f) if fid in tocadas else f)
    for f in sorted(tocadas.values(), key=lambda f: f["id"]):
        resultado.append(f)
    resultado.extend(sin_id)
    # 7. exclusión y tope
    excluidas = marcar_exclusion(resultado, exclusion)
    tope = negocio.get("tope_por_marca")
    try:
        tope = int(tope) if tope not in (None, "") else None
    except (TypeError, ValueError):
        tope = None
    sobre_tope = aplicar_tope_marca(resultado, tope, aristas)
    # 8. fechas: la de actualización solo cambia si la ficha cambió
    estado_prev = {f["id"]: f for f in fichas_previas}
    n_nuevas = n_cambiadas = n_igual = 0
    for f in resultado:
        c = f.pop("_cluster", None)
        antes = estado_prev.get(f["id"])
        if antes is None:
            n_nuevas += 1
            f["fecha_alta"] = f.get("fecha_alta") or hoy_s
            f["fecha_actualizacion"] = hoy_s
            continue
        if _firma_datos(antes) == _firma_datos(f):
            f["fecha_actualizacion"] = antes.get("fecha_actualizacion") or hoy_s
            n_igual += 1
        else:
            f["fecha_actualizacion"] = hoy_s
            n_cambiadas += 1
    # 9. cola humana e informe
    cola, resueltas = _cola_dudosas(agr, recs, cluster_de, ahora, dudosas_previas or [])
    recs_por_fuente, fichas_por_fuente, exclusivas = {}, {}, {}
    for r in recs:
        recs_por_fuente.setdefault(r["fuente"], []).append(r)
    de_crudo = [f for f in resultado if f.get("ids_fuente")]
    for f in de_crudo:
        fs = {i.split("/", 1)[0] for i in f["ids_fuente"]}
        for fu in fs:
            fichas_por_fuente[fu] = fichas_por_fuente.get(fu, 0) + 1
        if len(fs) == 1:
            exclusivas[next(iter(fs))] = exclusivas.get(next(iter(fs)), 0) + 1
    por_campo, por_fuente = _cobertura(resultado, recs_por_fuente, fichas_por_fuente, exclusivas)
    multi = [m for m in clusters if len(m) > 1]
    informe = {
        "registros_crudos": len(ultimo), "registros_descartados": descartados,
        "fichas": len(resultado), "fichas_nuevas": n_nuevas, "fichas_cambiadas": n_cambiadas, "fichas_sin_cambios": n_igual,
        "fichas_sin_crudo": len([f for f in resultado if not f.get("ids_fuente")]),
        "fusionadas": len(recs) - len(clusters), "fichas_con_varios_registros": len(multi),
        "enlace_misma": sum(1 for f in de_crudo if f.get("enlace") == "misma"),
        "enlace_probable": sum(1 for f in de_crudo if f.get("enlace") == "probable"),
        "dudosas": len(cola), "dudosas_resueltas_antes": len(resueltas),
        "uniones_rechazadas": len(agr.rechazados), "bloques_gigantes": len(grandes),
        "pares_candidatos": len(pares), "ids_absorbidos": sum(len(v) for v in absorbidos.values()),
        "no_contactar": sum(1 for f in resultado if f.get("no_contactar")), "excluidas_por_lista": excluidas,
        "sobre_tope_marca": sobre_tope, "tope_por_marca": tope,
        "posible_cierre": sum(1 for f in resultado if f.get("estado_ficha") == "posible_cierre"),
        "caducadas": sum(1 for f in resultado if f.get("estado_ficha") == "caducada"),
        "cif_invalidos_descartados": sum(1 for r in recs if r.get("nif_invalido")),
        "cobertura_por_campo": por_campo, "cobertura_por_fuente": por_fuente,
    }
    return {"fichas": resultado, "dudosas": cola, "resueltas": resueltas, "informe": informe,
            "absorbidos": {ids[ci]: v for ci, v in absorbidos.items()}, "clusters": clusters, "recs": recs,
            "agrupador": agr}


def leer_crudo(patrones=None):
    """Todo el crudo de leads/crudo/ (o solo los ficheros que casen con los patrones). -> (filas, ficheros)"""
    carpeta = comun.ruta("crudo", "_").parent
    if patrones:
        elegidos = set()
        for pat in patrones:
            if pathlib.Path(pat).is_absolute():
                if pathlib.Path(pat).is_file():
                    elegidos.add(pathlib.Path(pat))
                continue
            elegidos.update(carpeta.glob(pat))
        ficheros = sorted(elegidos)
    else:
        ficheros = sorted(carpeta.glob("*.jsonl"))
    filas = []
    for p in ficheros:
        for fila in comun.leer_jsonl(p):
            if isinstance(fila, dict):
                fila.setdefault("fecha_captura", "")
                filas.append(fila)
    return filas, ficheros


def _ids_fuente_recibidos(ficheros, ids_previos, desde):
    """Ids «fuente/id_fuente» que esta fusión recibe como novedad: los que no estaban en ninguna ficha y los de
    los crudos escritos después de la última fusión (`desde` = mtime de fichas.jsonl, 0 si no existía), para que
    un negocio ya conocido que sale en una búsqueda nueva también cuente en su corrida."""
    out = set()
    for p in ficheros:
        try:
            reciente = p.stat().st_mtime > desde
        except OSError:
            reciente = True
        for fila in comun.leer_jsonl(p):
            if isinstance(fila, dict) and fila.get("fuente") and str(fila.get("id_fuente") or "").strip() != "":
                clave = "%s/%s" % (str(fila["fuente"]).strip().lower(), str(fila["id_fuente"]).strip())
                if reciente or clave not in ids_previos:
                    out.add(clave)
    return out


def _etiquetar_corrida(fichas, ficheros, prev, desde):
    """Marca las fichas nuevas (o con registros nuevos) con la corrida activa. Tolerante: si corridas no
    carga, la fusión sigue igual."""
    try:
        import corridas
        previos = {i for f in prev for i in (f.get("ids_fuente") or [])}
        corridas.etiquetar_fichas(fichas, _ids_fuente_recibidos(ficheros, previos, desde))
    except Exception:
        pass


def ejecutar(simular=False, patrones=None, hoy=None):
    """Lee crudo, fichas, exclusión, dudosas y negocio de leads/; fusiona y (salvo simular) escribe
    fichas.jsonl y dudosas.jsonl. Devuelve el informe más «ficheros» y «escrito»."""
    t0 = datetime.datetime.now()
    filas, ficheros = leer_crudo(patrones)
    if not filas:
        return {"ok": False, "error": "no hay crudo en %s" % comun.ruta("crudo"), "ficheros": 0}
    prev = comun.cargar_fichas()
    try:
        desde = comun.ruta("fichas.jsonl").stat().st_mtime
    except OSError:
        desde = 0
    negocio = comun.leer_negocio()
    exclusion = comun.leer_csv(comun.ruta("exclusion.csv")) if comun.ruta("exclusion.csv").exists() else []
    dudosas_prev = comun.leer_jsonl(comun.ruta("dudosas.jsonl"))
    res = fusionar_registros(filas, prev, negocio, exclusion, dudosas_prev, hoy)
    inf = res["informe"]
    inf["ficheros_crudo"] = len(ficheros)
    inf["ok"] = True
    inf["escrito"] = False
    if not simular:
        _etiquetar_corrida(res["fichas"], ficheros, prev, desde)
        comun.guardar_fichas(res["fichas"])
        comun.escribir_jsonl(comun.ruta("dudosas.jsonl"), res["dudosas"] + res["resueltas"])
        inf["escrito"] = True
    seg = (datetime.datetime.now() - t0).total_seconds()
    comun.anotar_intento("fusionar", "fusionar", "hit" if inf["fichas"] else "miss",
                         "%d registros -> %d fichas, %d dudosas" % (inf["registros_crudos"], inf["fichas"], inf["dudosas"]),
                         inf["fichas"], seg)
    inf["segundos"] = round(seg, 2)
    return inf


def texto_informe(inf):
    L = []
    if inf.get("escrito") is False:
        L.append("SIMULACIÓN: no he escrito nada.")
    L.append("Registros leídos del crudo: %d (de %d ficheros)%s." % (
        inf["registros_crudos"], inf.get("ficheros_crudo", 0),
        ", %d descartados por faltarles nombre, fuente o id" % inf["registros_descartados"] if inf["registros_descartados"] else ""))
    L.append("Fichas: %d (%d nuevas, %d cambiadas, %d sin cambios, %d sin crudo que las toque)." % (
        inf["fichas"], inf["fichas_nuevas"], inf["fichas_cambiadas"], inf["fichas_sin_cambios"], inf["fichas_sin_crudo"]))
    L.append("Fusionadas: %d registros se unieron a otro (%d fichas con varios registros: %d seguras, %d probables)." % (
        inf["fusionadas"], inf["fichas_con_varios_registros"], inf["enlace_misma"], inf["enlace_probable"]))
    if inf["dudosas"]:
        L.append("Dudosas: %d pares a revisión humana en leads/dudosas.jsonl (escribe «misma» o «distinta» en «decision» "
                 "y vuelve a lanzar cz fusionar)." % inf["dudosas"])
    else:
        L.append("Dudosas: ninguna.")
    if inf["dudosas_resueltas_antes"]:
        L.append("Decisiones humanas aplicadas: %d." % inf["dudosas_resueltas_antes"])
    if inf["uniones_rechazadas"]:
        L.append("Uniones rechazadas por conflicto dentro del grupo: %d." % inf["uniones_rechazadas"])
    if inf["ids_absorbidos"]:
        L.append("Ids antiguos absorbidos por una fusión: %d (quedan en ids_anteriores)." % inf["ids_absorbidos"])
    extra = []
    if inf["no_contactar"]:
        extra.append("%d marcadas no_contactar (%d por exclusion.csv)" % (inf["no_contactar"], inf["excluidas_por_lista"]))
    if inf["sobre_tope_marca"]:
        extra.append("%d por encima de tope_por_marca (%s), marcadas no borradas" % (inf["sobre_tope_marca"], inf["tope_por_marca"]))
    if inf["posible_cierre"]:
        extra.append("%d con posible cierre" % inf["posible_cierre"])
    if inf["caducadas"]:
        extra.append("%d caducadas (captura de hace más de %d días)" % (inf["caducadas"], DIAS_CADUCADA))
    if inf["cif_invalidos_descartados"]:
        extra.append("%d NIF/CIF con dígito de control erróneo (no se usan de clave)" % inf["cif_invalidos_descartados"])
    if extra:
        L.append("Avisos: " + "; ".join(extra) + ".")
    L.append("Cobertura por campo (sobre %d fichas): " % inf["fichas"] + ", ".join(
        "%s %.0f%%" % (c, v["pct"]) for c, v in inf["cobertura_por_campo"].items()))
    L.append("Cobertura por fuente:")
    for fu, v in inf["cobertura_por_fuente"].items():
        L.append("  %-14s %5d registros · %5d fichas (%d solo de ella) · con teléfono %.0f%%, web %.0f%%, email %.0f%%, dirección %.0f%%" % (
            fu, v["registros"], v["fichas"], v["solo_esta_fuente"], v["pct_telefono"], v["pct_web"], v["pct_email"], v["pct_direccion"]))
    if inf.get("segundos") is not None:
        L.append("Tardó %.1f s." % inf["segundos"])
    return "\n".join(L)


def cmd_fusionar(args):
    try:
        inf = ejecutar(simular=bool(getattr(args, "simular", False)), patrones=getattr(args, "crudo", None))
    except OSError as e:
        msg = "No he podido leer o escribir en la carpeta de trabajo: %s" % e
        print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False) if getattr(args, "json", False) else msg)
        return 2
    if not inf.get("ok"):
        msg = "No hay crudo que fusionar (%s). Primero: cz buscar --fuente osm --zona \"...\" --cat ..." % inf.get("error", "")
        print(json.dumps(inf, ensure_ascii=False) if getattr(args, "json", False) else msg)
        return 1
    if getattr(args, "json", False):
        print(json.dumps(inf, ensure_ascii=False, indent=2, default=str))
    else:
        print(texto_informe(inf))
    return 0


def _argumentos(p):
    p.add_argument("--simular", action="store_true", help="calcula y cuenta, pero no escribe fichas.jsonl ni dudosas.jsonl")
    p.add_argument("--crudo", action="append", metavar="PATRON",
                   help="solo los ficheros de leads/crudo/ que casen (p. ej. 'osm-*.jsonl'); se puede repetir")
    p.set_defaults(func=cmd_fusionar)


def registrar(sub):
    p = sub.add_parser("fusionar", help="crudo -> fichas.jsonl: une duplicados, confianza por dato, exclusión y tope por marca",
                       description=__doc__.split("\n\nUso")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    _argumentos(p)
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    return p


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Uso incorrecto: %s\n" % message)
        self.print_usage(sys.stderr)
        raise SystemExit(1)


def main(argv=None):
    parser = _Parser(prog="fusionar.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    _argumentos(parser)
    parser.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
