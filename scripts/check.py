#!/usr/bin/env python3
"""cazaleads · check.py: el gate. Nada sale si no tiene procedencia, si es ilegal o si es un invento.

Qué hace
    Lee leads/fichas.jsonl, leads/pipeline.csv, leads/exclusion.csv, leads/negocio.md y leads/salida/
    (ruta-*, llamadas-*, export-*.csv, borradores/*.md, tablero.html) y comprueba nueve cosas:
      1  Todo teléfono, email, web, whatsapp, CIF, razón social y decisor con valor tiene procedencia
         con fuente y fecha, y esa procedencia corresponde al valor que hay en la ficha. Lo mismo las
         cifras de volumen (reseñas, nota, profesionales, plazas, recepción) cuando existen.
      2  Teléfonos en E.164 válido y ninguno especial (80x, 90x, 400) como principal.
      3  Todo email con estado (email_estado).
      4  WhatsApp solo si hay procedencia de publicación propia (wa.me, api.whatsapp.com, etiqueta de
         OSM...), nunca deducido de que el número sea móvil.
      5  Ninguna ficha no_contactar, en exclusion.csv o NO_CONTACTAR del pipeline aparece en una ruta,
         una hoja de llamadas, el pipeline activo, un export o un borrador.
      6  En España ningún canal recomendado es email ni WhatsApp sin relación previa o consentimiento
         apuntados (ni en la ficha ni en la próxima acción del pipeline).
      7  Ninguna ficha caducada (estado «caducada» o más de 180 días) en una ruta.
      8  Borradores (salida/borradores/*.md): sin plantillas a medio rellenar ({{ }}, [NOMBRE], ____),
         sin cifras, nombres propios, emails ni webs que no estén en la ficha (ni en negocio.md), y con
         el aviso «bajo tu responsabilidad» y su motivo legal cuando son email o WhatsApp en frío.
      9  Las atribuciones de las fuentes usadas aparecen en el tablero.
    Termina con la lista de fallos (id y motivo), el estado final «completo | parcial | no evaluado» y
    lo que no se pudo mirar. Un dato que falta no es un fallo: es un hueco que se dice.
    No envía nada y no usa la red. Con --arreglar aplica SOLO lo mecánico y vuelve a comprobar:
      - quita a los excluidos de los export-*.csv y los pasa a NO_CONTACTAR en el pipeline;
      - marca no_contactar en las fichas que casan con exclusion.csv;
      - normaliza los teléfonos a E.164 cuando se puede sin dudar.
    Lo que no es mecánico (rutas y hojas ya impresas, borradores, procedencia que falta, tablero) se
    dice y se arregla regenerándolo con «cz ruta», «cz llamadas», «cz tablero» o a mano.

Uso
    python3 scripts/cz.py check [--arreglar] [--json] [--hoy AAAA-MM-DD]
    python3 scripts/check.py ...                 (suelto: lo mismo)
    En código: check.comprobar(arreglar=False, hoy=None) -> dict con fallos, estado, no_mirado, arreglos
    Códigos de salida: 0 sin fallos, 3 con fallos, 2 no evaluado (no hay fichas que mirar),
    1 uso incorrecto.

De qué ficha sale cada idea (docs/investigacion/)
    00-mapa.md §6 (reglas legales por defecto: 2 exclusión antes de proponer canal, 3 procedencia por
        dato, 5 email y WhatsApp en frío no se recomiendan, 7 ante la duda autónomo, 15 WhatsApp solo
        si está declarado) y §3.9 (lo leído es dato; la frase de apertura solo sale de la ficha).
    repo-harvey.md §8.7 (barandillas deterministas antes de cualquier texto de IA: plantillas sin
        rellenar, todo hecho sobre el negocio sale de la ficha, jamás inventado), §8.8 (bajas por regla
        y lista de no contactar respetada en todas las salidas), §8.5 («un dato falso es peor que
        ninguno») y §8.10 (un fallo no es un vacío: el informe dice qué no se pudo mirar).
    fuentes-legal-por-canal.md §6 (procedencia por dato y exclusión), §4.1 y §4.3 (email y WhatsApp en
        frío), §5.1 (atribución de fuentes públicas) vía contratos.md §8 decisiones 1, 6 y 9.
    contratos.md §4 (campos y estados de la ficha), §6 (orden check) y §8.9 (caducidad: 180 días).
"""
import argparse
import csv
import datetime
import html
import importlib.util
import json
import os
import pathlib
import re
import sys
import tempfile

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
import comun  # noqa: E402

# ===========================================================================
# DATOS EDITABLES
# ===========================================================================

DIAS_CADUCADA = 180                      # decisión 9
ESTADOS_ACTIVOS = ("NUEVO", "CONTACTADO", "RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA", "EN_PAUSA")
ESTADOS_EMAIL = ("valido-smtp", "probable", "catch-all", "rol-generico", "desechable", "sin-MX",
                 "sintaxis-invalida", "sin-comprobar")
TIPOS_TELEFONO = ("movil", "fijo", "especial", "desconocido")
# Bases legales que permiten recomendar un canal (las mismas que usa canal.py)
BASE_LEGAL = {"email": ("consentimiento", "relacion_previa", "escribio_antes"),
              "whatsapp": ("consentimiento", "escribio_antes")}
METODOS_NO_PUBLICACION = ("inferido", "llm")          # no prueban que el negocio publique su WhatsApp
# Fuentes que no tienen atribución propia que mostrar (la web del propio negocio, lo que da el usuario...)
FUENTES_SIN_ATRIBUCION = ("web", "manual", "usuario", "negocio.md", "inferido", "clientes", "importado", "conocidos")
# Servicios que no son una fuente de leads pero cuya atribución también debe verse si se usaron
ALIAS_ATRIBUCION = {"nominatim": "osm", "fossgis": "osm", "overpass": "osm"}

NOMBRES = {1: "procedencia", 2: "teléfono", 3: "email sin estado", 4: "whatsapp", 5: "excluidos",
           6: "canal ilegal", 7: "caducada en ruta", 8: "borrador", 9: "atribución"}

# Palabras con mayúscula que no son un hecho del negocio (saludos, días, meses, marcas y leyes)
PERMITIDAS = frozenset("""lunes martes miercoles jueves viernes sabado domingo enero febrero marzo abril mayo junio
julio agosto septiembre octubre noviembre diciembre hola buenos buenas dias tardes noches estimado estimada
saludos gracias atentamente espana whatsapp instagram facebook linkedin google maps robinson lista ley
organica reglamento union europea rgpd lssi lopdgdd aepd tiktok youtube""".split())

PLANTILLAS = (
    (r"\{\{.*?\}\}", "llaves dobles"),
    (r"\{%.*?%\}", "etiqueta de plantilla"),
    (r"\$\{[^}\n]*\}", "variable ${...}"),
    (r"%\([a-z_]+\)s", "variable %(...)s"),
    (r"(?<![\w{])\{[A-Za-z_][\w ]{0,30}\}(?![\w}])", "campo {nombre}"),
    (r"<(?:NOMBRE|EMPRESA|NEGOCIO|TU[ _A-Z]*|FECHA|HORA|CIUDAD|NAME)[A-Z _]*>", "campo <NOMBRE>"),
    (r"\b(?:XXX+|TODO|FIXME|LOREM IPSUM|lorem ipsum)\b", "marca de borrador"),
    (r"_{4,}", "hueco de guiones bajos"),
    (r"\.{3,}\s*(?:aqu[ií]|nombre|empresa)\b", "puntos suspensivos de relleno"),
)
CORCHETES = r"\[([^\]\n]{2,80})\](?!\()"          # [NOMBRE], [tu nombre y tu marca]; no enlaces ni casillas
LINEA_LEGAL = re.compile(r"(?i)aviso legal|bajo tu responsabilidad|\blssi\b|\brgpd\b|\blopdgdd\b|lista robinson|"
                         r"\bart(?:\.|[ií]culo)\s*\d|ley\s+(?:org[aá]nica\s+)?\d+/\d+|darte de baja|pedir la baja|"
                         r"oponerte|oponerse|base legal|art\.? 14")
MOTIVO_LEGAL_ES = re.compile(r"(?i)lssi|art\.?\s*21|ley\s+34/2002|consentimiento|comunicaci[oó]n(?:es)?\s+comercial")
AVISO_FUERA = re.compile(r"(?i)bajo tu responsabilidad|aviso legal|consulta antes|gdpr|rgpd|pecr|can-spam|lssi")


# ===========================================================================
# Utilidades
# ===========================================================================

def _s(x):
    return "" if x is None else str(x).strip()


def _lista(x):
    return x if isinstance(x, list) else ([] if x in (None, "") else [x])


def _dict(x):
    return x if isinstance(x, dict) else {}


def _fecha(s):
    try:
        return datetime.date.fromisoformat(_s(s)[:10])
    except ValueError:
        return None


def _hoy(hoy=None):
    if isinstance(hoy, datetime.date):
        return hoy
    return _fecha(hoy) or _fecha(comun.hoy()) or datetime.date.today()


def _si(v):
    return _s(v).lower() not in ("", "0", "no", "false", "n", "none", "-", "nan")


def _plano(texto):
    """Minúsculas, sin tildes y con los espacios colapsados."""
    return re.sub(r"\s+", " ", comun.sin_tildes(_s(texto)).lower()).strip()


def _digitos(s):
    return re.sub(r"\D", "", _s(s))


def _hojas(obj, saltar=()):
    """Todos los textos y números sueltos de un objeto anidado (para saber qué hay en una ficha)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in saltar:
                continue
            yield from _hojas(v, saltar)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _hojas(v, saltar)
    elif isinstance(obj, bool) or obj is None:
        return
    elif isinstance(obj, (int, float)):
        yield repr(obj) if isinstance(obj, float) else str(obj)
    elif isinstance(obj, str):
        yield obj


def _csv_crudo(path):
    """(columnas, filas) de un CSV tal cual; ([], []) si no se puede leer."""
    try:
        bruto = pathlib.Path(path).read_bytes()
    except OSError:
        return [], []
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252", errors="replace")
    if not texto.strip():
        return [], []
    try:
        delim = csv.Sniffer().sniff(texto[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        delim = ","
    lector = csv.reader(texto.splitlines(), delimiter=delim)
    try:
        cols = [c.strip() for c in next(lector)]
    except StopIteration:
        return [], []
    filas = []
    for r in lector:
        if not any(c.strip() for c in r):
            continue
        filas.append({cols[i]: (r[i] if i < len(r) else "") for i in range(len(cols))})
    return cols, filas


def _escribir_csv_crudo(path, cols, filas):
    """Reescribe un CSV con las mismas columnas y los valores tal cual (atómico, UTF-8 con BOM)."""
    path = pathlib.Path(path)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(cols)
            for fila in filas:
                w.writerow([fila.get(c, "") for c in cols])
        os.replace(tmp, str(path))
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


# ===========================================================================
# Exclusión (misma lógica que pipeline.py, reescrita aquí para no depender de otro módulo)
# ===========================================================================

def _dominio_excluible(dominio):
    if not dominio:
        return False
    if comun.es_agregador(dominio):
        return False
    return not comun.es_correo_gratuito("x@" + dominio)


def claves_ficha(f):
    """Claves de identidad de una ficha, normalizadas: teléfonos, dominios, cif, nombres, emails."""
    tels = set()
    for t in [f.get("telefono")] + _lista(f.get("telefonos")):
        v = t.get("e164") if isinstance(t, dict) else t
        n = comun.norm_telefono(_s(v)) if _s(v) else None
        if n:
            tels.add(n["e164"])
    emails = {_s(e).lower() for e in [f.get("email")] + _lista(f.get("emails")) if _s(e)}
    doms = set()
    if _s(f.get("dominio")) and _dominio_excluible(_s(f.get("dominio"))):
        doms.add(_s(f.get("dominio")).lower())
    for e in emails:
        if not comun.es_correo_gratuito(e):
            d = comun.norm_dominio(e)
            if d and _dominio_excluible(d):
                doms.add(d)
    cif = comun.validar_cif(_s(f.get("cif"))) or ""
    nombres = {comun.norm_nombre(_s(f.get("nombre")))[0], comun.norm_nombre(_s(f.get("razon_social")))[0]}
    nombres |= {comun.norm_nombre(_s(a))[0] for a in _lista(f.get("alias"))}
    return {"telefono": tels, "dominio": doms, "nif": {cif} - {""}, "nombre": nombres - {""}, "email": emails}


def indice_exclusion(filas):
    ex = {"nif": {}, "telefono": {}, "dominio": {}, "nombre": {}}
    for fila in filas:
        tipo = comun.sin_tildes(_s(fila.get("tipo"))).lower()
        tipo = {"cif": "nif", "tel": "telefono", "web": "dominio"}.get(tipo, tipo)
        if tipo not in ex:
            continue
        valor = _s(fila.get("valor"))
        if tipo == "nif":
            k = comun.validar_cif(valor) or re.sub(r"[\s.\-]", "", valor.upper())
        elif tipo == "telefono":
            n = comun.norm_telefono(valor)
            k = n["e164"] if n else ""
        elif tipo == "dominio":
            k = comun.norm_dominio(valor) or ""
        else:
            k = comun.norm_nombre(valor)[0]
        if k:
            ex[tipo][k] = _s(fila.get("motivo")) or "está en exclusion.csv"
    return ex


def motivo_exclusion(f, ex):
    """Motivo si la ficha casa con exclusion.csv; '' si no."""
    c = claves_ficha(f)
    for tipo in ("nif", "telefono", "dominio", "nombre"):
        for k in c[tipo]:
            if k in ex[tipo]:
                return "exclusion.csv (%s): %s" % (tipo, ex[tipo][k])
    return ""


# ===========================================================================
# Procedencia y teléfonos
# ===========================================================================

def _mismo_valor(campo, a, b):
    """¿Son el mismo dato (tras normalizar)? Si no se puede normalizar, compara el texto."""
    if isinstance(a, dict):
        a = a.get("nombre") or ""
    if isinstance(b, dict):
        b = b.get("nombre") or ""
    a, b = _s(a), _s(b)
    if not a or not b:
        return False
    if campo in ("telefono", "whatsapp"):
        da, db = _digitos(a), _digitos(b)
        if da and db and (da == db or (min(len(da), len(db)) >= 9 and (da.endswith(db) or db.endswith(da)))):
            return True
    elif campo == "email":
        return a.lower() == b.lower()
    elif campo == "web":
        if comun.norm_url(a) and comun.norm_url(a) == comun.norm_url(b):
            return True
        return bool(comun.norm_dominio(a)) and comun.norm_dominio(a) == comun.norm_dominio(b)
    elif campo == "cif":
        ca, cb = comun.validar_cif(a), comun.validar_cif(b)
        return (ca == cb and ca is not None) or re.sub(r"\W", "", a.upper()) == re.sub(r"\W", "", b.upper())
    elif campo in ("razon_social", "decisor"):
        na, nb = comun.norm_nombre(a)[0], comun.norm_nombre(b)[0]
        if na and na == nb:
            return True
    return _plano(a) == _plano(b)


ALIAS_PROC = {"telefono": ("telefono", "telefonos"), "email": ("email", "emails"), "web": ("web", "dominio")}


def _entradas(f, campo):
    out = []
    proc = _dict(f.get("procedencia"))
    for k in ALIAS_PROC.get(campo, (campo,)):
        out += [e for e in _lista(proc.get(k)) if isinstance(e, dict)]
    return out


def valores_con_dato(f):
    """[(campo, valor)] de lo que la ficha dice tener de teléfono, email, web, whatsapp, cif, razón social y decisor."""
    v = []
    tels = []
    for t in [f.get("telefono")] + _lista(f.get("telefonos")):
        x = _s(t.get("e164") if isinstance(t, dict) else t)
        if x and x not in tels:
            tels.append(x)
    v += [("telefono", t) for t in tels]
    mails = []
    for e in [f.get("email")] + _lista(f.get("emails")):
        x = _s(e)
        if x and x.lower() not in [m.lower() for m in mails]:
            mails.append(x)
    v += [("email", m) for m in mails]
    for campo in ("web", "whatsapp", "cif", "razon_social"):
        if _s(f.get(campo)):
            v.append((campo, _s(f.get(campo))))
    dec = _dict(f.get("decisor"))
    if _s(dec.get("nombre")):
        v.append(("decisor", _s(dec.get("nombre"))))
    # cifras de volumen (reseñas, nota, profesionales, plazas, recepción): también son hechos del negocio
    for campo in tuple(getattr(comun, "CAMPOS_VOLUMEN", ())) + tuple(getattr(comun, "CAMPOS_PROYECTO", ())):
        if f.get(campo) is not None and _s(f.get(campo)):
            v.append((campo, _s(f.get(campo))))
    return v


def problema_procedencia(f, campo, valor):
    """Motivo en llano si el valor no tiene procedencia buena; '' si la tiene."""
    ent = _entradas(f, campo)
    if not ent:
        return "%s «%s» sin procedencia" % (campo, valor)
    validas = [e for e in ent if _s(e.get("fuente")) and _fecha(e.get("fecha"))]
    if not validas:
        falta = "fuente" if not any(_s(e.get("fuente")) for e in ent) else "fecha"
        return "%s «%s»: la procedencia no trae %s" % (campo, valor, falta)
    if not any(_mismo_valor(campo, e.get("valor"), valor) for e in validas):
        return "%s «%s»: la procedencia apunta a otro valor, no a este" % (campo, valor)
    return ""


def problema_telefono(valor):
    """Motivo si no es un E.164 válido; '' si lo es."""
    if not re.fullmatch(r"\+[1-9]\d{7,14}", valor):
        return "no está en formato E.164 (+prefijo y cifras)"
    if valor.startswith("+34"):
        n = comun.norm_telefono(valor)
        if not n or n["e164"] != valor:
            return "no es un teléfono español válido"
    return ""


def es_telefono_especial(valor, tipo=""):
    if _s(tipo) == "especial":
        return True
    if valor.startswith("+34"):
        if valor.startswith("+34400"):
            return True
        n = comun.norm_telefono(valor)
        return bool(n and n["tipo"] == "especial")
    return False


def whatsapp_publicado(f):
    """(ok, motivo): ¿hay procedencia que pruebe que el negocio publica ese WhatsApp?"""
    ent = [e for e in _entradas(f, "whatsapp") if _mismo_valor("whatsapp", e.get("valor"), f.get("whatsapp"))]
    if not ent:
        return False, "el WhatsApp «%s» no tiene procedencia: no se deduce de que el número sea móvil" % _s(f.get("whatsapp"))
    for e in ent:
        metodo = _s(e.get("metodo")).lower()
        if metodo in METODOS_NO_PUBLICACION or not _s(e.get("fuente")) or not _fecha(e.get("fecha")):
            continue
        if _s(e.get("url")) or _s(e.get("fuente")).lower() in ("osm", "openstreetmap", "overture") or metodo == "manual":
            return True, ""
    return False, "el WhatsApp «%s» no viene de una publicación del negocio (sin enlace de evidencia o método inferido)" % _s(f.get("whatsapp"))


# ===========================================================================
# Leer lo que hay en salida/
# ===========================================================================

RE_TEL = r"(?<!\d)(?:\+?\d{2,3}[ .-]?)?\d{3}[ .-]?\d{3}[ .-]?\d{3}(?!\d)"
RE_ID = re.compile(r"\bcz_[0-9a-f]{10}\b")


def _quitar_md(t):
    return re.sub(r"\\(.)", r"\1", t)


def _nombres_de_hoja(texto, es_html):
    """Nombres de los negocios de una hoja de llamadas o de ruta (sin la sección «Dejadas fuera»)."""
    nombres = []
    if es_html:
        corte = re.search(r"(?i)<h2>\s*Dejadas fuera", texto)
        cuerpo = texto[:corte.start()] if corte else texto
        for m in re.finditer(r"(?is)<h3>\s*\d+\.\s*(.*?)</h3>", cuerpo):
            n = html.unescape(re.sub(r"<[^>]+>", "", m.group(1)))
            n = re.sub(r"\s*·\s*[\d.,]+\s*puntos\s*$", "", n).strip()
            if n:
                nombres.append(n)
    else:
        corte = re.search(r"(?im)^##\s+Dejadas fuera", texto)
        cuerpo = texto[:corte.start()] if corte else texto
        for m in re.finditer(r"(?m)^##\s+\d+\.\s+(.+?)\s*$", cuerpo):
            n = re.sub(r"\s*·\s*[\d.,]+\s*puntos\s*$", "", m.group(1)).strip()
            n = _quitar_md(n)
            if n:
                nombres.append(n)
    return nombres


class Contexto:
    """Todo lo leído una vez: fichas, pipeline, exclusión, salidas."""

    def __init__(self, hoy=None):
        self.hoy = _hoy(hoy)
        self.no_mirado = []
        self.notas = []
        self.carpeta = comun.ruta("salida")
        self.fichas = comun.cargar_fichas()
        self.por_id = {_s(f.get("id")): f for f in self.fichas if _s(f.get("id"))}
        self.por_nombre = {}
        for f in self.fichas:
            self.por_nombre.setdefault(_plano(f.get("nombre")), []).append(_s(f.get("id")))
        self.pipeline_cols, self.pipeline = self._csv("pipeline.csv")
        self.exclusion_filas = comun.leer_csv(comun.ruta("exclusion.csv"))
        self.ex = indice_exclusion(self.exclusion_filas)
        self.negocio = comun.leer_negocio()
        try:
            self.negocio_texto = comun.ruta("negocio.md").read_text(encoding="utf-8")
        except OSError:
            self.negocio_texto = ""
        self.pipe_por_id = {_s(r.get("id")): r for r in self.pipeline if _s(r.get("id"))}
        self.excluidos = {}          # id -> motivo
        for f in self.fichas:
            fid = _s(f.get("id"))
            m = ""
            nc = f.get("no_contactar")
            if nc is True or (isinstance(nc, str) and _si(nc)):
                m = "marcada no_contactar" + (": " + _s(f.get("no_contactar_motivo")) if _s(f.get("no_contactar_motivo")) else "")
            if not m:
                m = motivo_exclusion(f, self.ex)
            if not m and _s(_dict(self.pipe_por_id.get(fid)).get("estado")).upper() == "NO_CONTACTAR":
                m = "estado NO_CONTACTAR en el pipeline"
            if m:
                self.excluidos[fid] = m
        self.pais_negocio = (_s(self.negocio.get("pais")) or "ES").upper()
        self.sin_fecha = 0
        self.caducadas = {}
        self.apariciones = []        # {"tipo","fichero","candidatos":[ids],"ref"}
        self._leer_salidas()

    def _csv(self, nombre):
        p = comun.ruta(nombre)
        if not p.exists():
            return [], []
        cols, filas = _csv_crudo(p)
        if not cols:
            self.no_mirado.append("%s existe pero no se pudo leer (vacío o dañado)" % nombre)
        return cols, filas

    # -- salidas ----------------------------------------------------------

    def _candidatos_por_nombre(self, nombre):
        return list(self.por_nombre.get(_plano(nombre), []))

    def _ap(self, tipo, fichero, candidatos, ref=""):
        c = [i for i in candidatos if i in self.por_id]
        if c:
            self.apariciones.append({"tipo": tipo, "fichero": fichero, "candidatos": c, "ref": ref})

    def _leer_salidas(self):
        d = self.carpeta
        for p in sorted(d.glob("ruta-*.json")):
            try:
                datos = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.no_mirado.append("%s: no se pudo leer" % p.name)
                continue
            for par in _lista(_dict(datos).get("paradas")):
                if isinstance(par, dict) and _s(par.get("id")):
                    self._ap("ruta", p.name, [_s(par.get("id"))], _s(par.get("id")))
        for patron, tipo in (("ruta-*.html", "ruta"), ("llamadas-*.md", "llamadas"), ("llamadas-*.html", "llamadas")):
            for p in sorted(d.glob(patron)):
                try:
                    texto = p.read_text(encoding="utf-8")
                except OSError:
                    self.no_mirado.append("%s: no se pudo leer" % p.name)
                    continue
                ids = set(RE_ID.findall(texto))
                for i in sorted(ids):
                    self._ap(tipo, p.name, [i], i)
                for n in _nombres_de_hoja(texto, p.suffix == ".html"):
                    self._ap(tipo, p.name, self._candidatos_por_nombre(n), n)
        for p in sorted(d.glob("export-*.csv")):
            cols, filas = _csv_crudo(p)
            if not cols:
                self.no_mirado.append("%s: no se pudo leer" % p.name)
                continue
            for k, fila in enumerate(filas, 1):
                ids = self._ids_de_fila(fila)
                if ids:
                    self._ap("export", p.name, ids, "fila %d" % k)
        bd = d / "borradores"
        self.borradores = []
        if bd.is_dir():
            for p in sorted(bd.glob("*.md")):
                try:
                    texto = p.read_text(encoding="utf-8")
                except OSError:
                    self.no_mirado.append("borradores/%s: no se pudo leer" % p.name)
                    continue
                ids = [i for i in dict.fromkeys(RE_ID.findall(p.name) + RE_ID.findall(texto)) if i in self.por_id]
                vinculo = ids
                if not vinculo:
                    vinculo = self._ficha_por_nombre_en_texto(texto)
                self.borradores.append({"fichero": p.name, "texto": texto, "ids": vinculo})
                if vinculo:
                    self._ap("borrador", "borradores/" + p.name, vinculo, p.name)

    def _ids_de_fila(self, fila):
        """Fichas a las que corresponde una fila de un CSV de salida: por id, o por email, teléfono, dominio o nombre."""
        if _s(fila.get("id")) in self.por_id:
            return [_s(fila.get("id"))]
        out = []
        valores = {k.lower(): _s(v) for k, v in fila.items()}
        for fid, f in self.por_id.items():
            c = claves_ficha(f)
            hit = False
            for k, v in valores.items():
                if not v:
                    continue
                if "@" in v and v.lower() in c["email"]:
                    hit = True
                elif re.search(r"tel|phone|movil|m[oó]vil", k):
                    n = comun.norm_telefono(v)
                    hit = hit or bool(n and n["e164"] in c["telefono"])
                elif re.search(r"web|domin|url|site", k):
                    d = comun.norm_dominio(v)
                    hit = hit or bool(d and d in c["dominio"])
                elif re.fullmatch(r"nombre|name|empresa|company|company name|negocio", k):
                    hit = hit or (comun.norm_nombre(v)[0] in c["nombre"] and bool(comun.norm_nombre(v)[0]))
            if hit:
                out.append(fid)
        return out

    def _ficha_por_nombre_en_texto(self, texto):
        """La ficha cuyo nombre aparece en el texto (la de nombre más largo), si es una sola."""
        t = " " + _plano(texto) + " "
        mejores, largo = [], 0
        for nombre, ids in self.por_nombre.items():
            if len(nombre) < 4 or (" " + nombre + " ") not in t:
                continue
            if len(nombre) > largo:
                mejores, largo = list(ids), len(nombre)
            elif len(nombre) == largo:
                mejores += ids
        return mejores if len(mejores) == 1 else []


# ===========================================================================
# Las comprobaciones
# ===========================================================================

def _fallo(res, n, f, motivo, donde=""):
    res.append({"id": _s(f.get("id")) if isinstance(f, dict) else _s(f), "nombre": _s(f.get("nombre")) if isinstance(f, dict) else "",
                "comprobacion": n, "motivo": motivo + (" [%s]" % donde if donde else "")})


def comprobar_fichas(ctx, fallos):
    """Comprobaciones 1 a 4, ficha a ficha."""
    for f in ctx.fichas:
        # 1 procedencia
        for campo, valor in valores_con_dato(f):
            m = problema_procedencia(f, campo, valor)
            if m and not (campo == "whatsapp" and "sin procedencia" in m):
                _fallo(fallos, 1, f, m)
        # 2 teléfonos
        tels = []
        for t in [f.get("telefono")] + _lista(f.get("telefonos")):
            x = _s(t.get("e164") if isinstance(t, dict) else t)
            if x and x not in tels:
                tels.append(x)
        for t in tels:
            m = problema_telefono(t)
            if m:
                _fallo(fallos, 2, f, "teléfono «%s» %s" % (t, m))
        principal = _s(f.get("telefono"))
        if principal and not problema_telefono(principal) and es_telefono_especial(principal, f.get("telefono_tipo")):
            _fallo(fallos, 2, f, "el teléfono principal «%s» es un número especial (80x, 90x o 400), no un negocio atendiendo" % principal)
        if _s(f.get("telefono_tipo")) and _s(f.get("telefono_tipo")) not in TIPOS_TELEFONO:
            _fallo(fallos, 2, f, "telefono_tipo «%s» no es de la lista %s" % (_s(f.get("telefono_tipo")), "|".join(TIPOS_TELEFONO)))
        # 3 email con estado
        if _s(f.get("email")):
            est = _s(f.get("email_estado"))
            if not est:
                _fallo(fallos, 3, f, "email «%s» sin estado (corre «cz verificar»)" % _s(f.get("email")))
            elif est not in ESTADOS_EMAIL:
                _fallo(fallos, 3, f, "email «%s» con un estado que no existe: «%s»" % (_s(f.get("email")), est))
        # 4 whatsapp
        if _s(f.get("whatsapp")):
            ok, m = whatsapp_publicado(f)
            if not ok:
                _fallo(fallos, 4, f, m)


def _tiene_base(f, fila, canal):
    for b in BASE_LEGAL[canal]:
        if _si(f.get(b)) or _si(_dict(fila).get(b)):
            return True
    if canal == "email" and _s(_dict(fila).get("estado")).upper() == "GANADO":
        return True
    return False


def comprobar_canales(ctx, fallos):
    """Comprobación 6: en España, ni email ni WhatsApp recomendados sin base legal."""
    for f in ctx.fichas:
        pais = (_s(f.get("pais")) or ctx.pais_negocio).upper()
        if pais != "ES":
            continue
        fila = ctx.pipe_por_id.get(_s(f.get("id")))
        canal = _s(f.get("canal")).lower()
        if canal in BASE_LEGAL and not _tiene_base(f, fila, canal):
            _fallo(fallos, 6, f, "el canal recomendado es %s en frío en España sin consentimiento ni relación previa apuntados" % canal)
        if fila and _s(fila.get("estado")).upper() in ESTADOS_ACTIVOS:
            c2 = _s(fila.get("canal")).lower()
            if c2 in BASE_LEGAL and not _tiene_base(f, fila, c2):
                _fallo(fallos, 6, f, "la próxima acción del pipeline es %s en frío en España sin consentimiento ni relación previa" % c2, "pipeline.csv")


def _veredicto(candidatos, conjunto):
    dentro = [c for c in candidatos if c in conjunto]
    if not dentro:
        return "no"
    return "todos" if len(dentro) == len(candidatos) else "algunos"


def comprobar_exclusion_y_caducidad(ctx, fallos):
    """Comprobaciones 5 y 7."""
    caducadas = {}
    for f in ctx.fichas:
        fid = _s(f.get("id"))
        if _s(f.get("estado_ficha")) == "caducada":
            caducadas[fid] = "estado_ficha «caducada»"
            continue
        fecha = _fecha(f.get("fecha_actualizacion")) or _fecha(f.get("fecha_alta"))
        if fecha is None:
            ctx.sin_fecha += 1
            continue
        dias = (ctx.hoy - fecha).days
        if dias > DIAS_CADUCADA:
            caducadas[fid] = "datos de hace %d días (más de %d)" % (dias, DIAS_CADUCADA)
    ctx.caducadas = caducadas
    # pipeline activo
    for fila in ctx.pipeline:
        fid = _s(fila.get("id"))
        if fid in ctx.excluidos and _s(fila.get("estado")).upper() in ESTADOS_ACTIVOS:
            _fallo(fallos, 5, ctx.por_id.get(fid) or {"id": fid, "nombre": _s(fila.get("nombre"))},
                   "%s y sigue en el pipeline activo (%s)" % (ctx.excluidos[fid], _s(fila.get("estado"))), "pipeline.csv")
    vistos = set()
    for a in ctx.apariciones:
        v = _veredicto(a["candidatos"], ctx.excluidos)
        if a["tipo"] in ("ruta", "llamadas", "export", "borrador") and v != "no":
            if v == "todos":
                for c in a["candidatos"]:
                    k = (5, c, a["fichero"])
                    if k not in vistos:
                        vistos.add(k)
                        _fallo(fallos, 5, ctx.por_id[c], "%s y aparece en %s %s" % (ctx.excluidos[c], {"ruta": "la ruta", "llamadas": "las llamadas",
                               "export": "un export", "borrador": "un borrador"}[a["tipo"]], a["fichero"]))
            else:
                ctx.no_mirado.append("%s: «%s» coincide con varias fichas y alguna está excluida; no se sabe cuál es (revisa a mano)" % (a["fichero"], a["ref"]))
        if a["tipo"] == "ruta":
            vc = _veredicto(a["candidatos"], caducadas)
            if vc == "todos":
                for c in a["candidatos"]:
                    k = (7, c, a["fichero"])
                    if k not in vistos:
                        vistos.add(k)
                        _fallo(fallos, 7, ctx.por_id[c], "ficha caducada (%s) dentro de la ruta %s" % (caducadas[c], a["fichero"]))
            elif vc == "algunos":
                ctx.no_mirado.append("%s: «%s» coincide con varias fichas y alguna está caducada; no se sabe cuál es" % (a["fichero"], a["ref"]))


# -- 8 borradores -----------------------------------------------------------

def _palabras(texto):
    return set(re.findall(r"[a-z0-9ñ]+", _plano(texto)))


def _canon(tok):
    """Formas equivalentes de una cifra: 0,26 y 0.26 son lo mismo; 1.500 también es 1500; 1.5 no es 15."""
    t = tok.replace(",", ".")
    formas = {t}
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):
        formas.add(t.replace(".", ""))
    if re.fullmatch(r"\d+\.0+", t):
        formas.add(t.split(".")[0])
    return formas


def _numeros(texto):
    """Cifras de un texto, ya en sus formas canónicas."""
    out = set()
    for m in re.findall(r"\d+(?:[.,]\d+)*", texto):
        out |= _canon(m)
    return out


def corpus_ficha(f):
    """Todo lo que la ficha da por cierto del negocio (sin el texto que nosotros mismos generamos)."""
    saltar = ("frase_apertura", "apertura", "canal_motivo", "avisos_legales", "canales_alternativos", "franja_recomendada")
    hojas = list(_hojas(f, saltar))
    texto = " \n ".join(hojas)
    return {"texto": texto, "palabras": _palabras(texto), "numeros": _numeros(texto),
            "digitos": [_digitos(h) for h in hojas if len(_digitos(h)) >= 6],
            "emails": {e.lower() for e in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", texto)},
            "dominios": {comun.norm_dominio(h) for h in hojas if re.search(r"\.\w{2,}", h) and comun.norm_dominio(h)}}


def hechos_sin_respaldo(texto, ficha, ctx):
    """Cifras, nombres propios, emails, webs y teléfonos del borrador que no están en la ficha."""
    c = corpus_ficha(ficha) if ficha else None
    propio_txt = ctx.negocio_texto + " " + json.dumps(ctx.negocio, ensure_ascii=False)
    propio = {"palabras": _palabras(propio_txt), "numeros": _numeros(propio_txt),
              "digitos": {_digitos(m.group(0)) for m in re.finditer(RE_TEL, propio_txt)},
              "emails": {e.lower() for e in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", propio_txt)},
              "dominios": {comun.norm_dominio(u) for u in re.findall(r"(?:https?://)?(?:www\.)?[\w-]+(?:\.[\w-]+)+", propio_txt) if comun.norm_dominio(u)}}
    sin = []
    lineas = [l for l in texto.splitlines() if not LINEA_LEGAL.search(l)]
    cuerpo = "\n".join(lineas)
    cuerpo = re.sub(r"\[([^\]]*)\]\(([^)]*)\)", r"\1 \2", cuerpo)
    # emails y webs
    for e in dict.fromkeys(re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", cuerpo)):
        if not (c and e.lower() in c["emails"]) and e.lower() not in propio["emails"]:
            sin.append("el email «%s» no está en la ficha" % e)
    cuerpo = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", " ", cuerpo)
    for u in dict.fromkeys(re.findall(r"https?://[^\s)>\]]+|www\.[^\s)>\]]+", cuerpo)):
        d = comun.norm_dominio(u)
        if d and not (c and d in c["dominios"]) and d not in propio["dominios"] and not comun.es_agregador(d):
            sin.append("la web «%s» no está en la ficha" % u)
    cuerpo = re.sub(r"https?://[^\s)>\]]+|www\.[^\s)>\]]+", " ", cuerpo)
    cuerpo = RE_ID.sub(" ", cuerpo)
    # teléfonos
    for m in re.finditer(RE_TEL, cuerpo):
        d = _digitos(m.group(0))
        ok = c and any(d in h or h.endswith(d) for h in c["digitos"])
        if not ok and not any(d in h or h.endswith(d) for h in propio["digitos"]):
            sin.append("el teléfono «%s» no está en la ficha" % m.group(0).strip())
    cuerpo = re.sub(RE_TEL, " ", cuerpo)
    # fechas, horas y numeración de listas no son hechos del negocio
    cuerpo = re.sub(r"(?m)^\s*\d+[.)]\s+", " ", cuerpo)
    cuerpo = re.sub(r"\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{2,4}|\d{1,2}:\d{2}", " ", cuerpo)
    cuerpo = re.sub(r"(?i)\b\d{1,2}\s+de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)\b", " ", cuerpo)
    # cifras
    for m in dict.fromkeys(re.findall(r"\d+(?:[.,]\d+)*", cuerpo)):
        formas = _canon(m)
        if str(ctx.hoy.year) in formas or formas & propio["numeros"] or (c and formas & c["numeros"]):
            continue
        sin.append("la cifra «%s» no está en la ficha" % m)
    # nombres propios (a mitad de frase, o secuencias de dos o más palabras con mayúscula)
    vistos = set()
    for m in re.finditer(r"[A-ZÁÉÍÓÚÑ][A-Za-zÁÉÍÓÚÑáéíóúñü]+", cuerpo):
        w = m.group(0)
        if w.isupper() and len(w) <= 6:
            continue          # siglas
        previo = cuerpo[:m.start()].rstrip(" \t")
        inicio = (not previo) or previo[-1] in ".!?¡¿:\n>*-#\"«“" or previo.endswith("\n")
        if inicio:
            continue          # primera palabra de una frase: puede ser una palabra corriente; se miran las siguientes
        n = comun.sin_tildes(w).lower()
        if n in PERMITIDAS or n in propio["palabras"] or (c and n in c["palabras"]) or n in vistos:
            continue
        vistos.add(n)
        sin.append("el nombre «%s» no está en la ficha" % w)
    return sin


def canal_borrador(nombre, texto):
    cab = "\n".join(texto.splitlines()[:12])
    m = re.search(r"(?im)^\W*(?:canal|v[ií]a)\s*[:=]\s*\**\s*(\w+)", cab)
    if m:
        c = comun.sin_tildes(m.group(1)).lower()
        if c in ("email", "correo", "mail"):
            return "email"
        if c in ("whatsapp", "wasap", "wa"):
            return "whatsapp"
        return c
    if re.search(r"(?im)^\W*asunto\s*:", texto):
        return "email"
    n = comun.sin_tildes(nombre).lower()
    if re.search(r"email|correo|mail", n):
        return "email"
    if re.search(r"whatsapp|wasap", n):
        return "whatsapp"
    return ""


def comprobar_borradores(ctx, fallos):
    """Comprobación 8."""
    for b in ctx.borradores:
        texto, nombre = b["texto"], b["fichero"]
        ficha = ctx.por_id.get(b["ids"][0]) if len(b["ids"]) == 1 else None
        quien = ficha or {"id": "", "nombre": "(borrador sin ficha)"}
        donde = "borradores/" + nombre
        if not _s(texto):
            _fallo(fallos, 8, quien, "borrador vacío", donde)
            continue
        for patron, que in PLANTILLAS:
            m = re.search(patron, texto)
            if m:
                _fallo(fallos, 8, quien, "plantilla a medio rellenar (%s): «%s»" % (que, m.group(0)[:40]), donde)
        for m in re.finditer(CORCHETES, texto):
            dentro = m.group(1).strip()
            if dentro.lower() in ("x", "ok") or re.fullmatch(r"\d+", dentro) or dentro.startswith(("http", "^")):
                continue
            _fallo(fallos, 8, quien, "plantilla a medio rellenar: «[%s]»" % dentro, donde)
        if ficha is None:
            ctx.no_mirado.append("%s: no se pudo saber de qué ficha es (pon su id cz_… en el nombre o en el texto); no se comprobaron sus hechos ni su base legal" % donde)
        else:
            for m in hechos_sin_respaldo(texto, ficha, ctx):
                _fallo(fallos, 8, quien, "hecho que no sale de la ficha: " + m, donde)
        canal = canal_borrador(nombre, texto)
        if canal in ("email", "whatsapp"):
            fila = ctx.pipe_por_id.get(_s(quien.get("id")))
            pais = (_s(_dict(ficha).get("pais")) or ctx.pais_negocio).upper()
            con_base = bool(ficha) and _tiene_base(ficha, fila, canal)
            if not con_base:
                bajo = "bajo tu responsabilidad" in _plano(texto)
                if pais == "ES":
                    if not (bajo and MOTIVO_LEGAL_ES.search(texto)):
                        _fallo(fallos, 8, quien, "%s en frío sin el aviso legal (falta «bajo tu responsabilidad» y su motivo: LSSI art. 21)" % canal, donde)
                elif not AVISO_FUERA.search(texto):
                    _fallo(fallos, 8, quien, "%s en frío sin aviso legal (país %s: consulta antes de enviarlo)" % (canal, pais), donde)
        elif not canal:
            ctx.no_mirado.append("%s: no se sabe si es email o WhatsApp (pon «Canal: email» arriba); no se comprobó su aviso legal" % donde)


# -- 9 atribuciones -----------------------------------------------------------

def _catalogo_atribuciones():
    """{id de fuente: atribución} leído de META de fuentes/*.py (sin tocar la red)."""
    out = {}
    carpeta = comun.raiz_skill() / "fuentes"
    for p in sorted(carpeta.glob("*.py")):
        try:
            spec = importlib.util.spec_from_file_location("_cz_fuente_" + p.stem, str(p))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception:
            continue
        metas = []
        if isinstance(getattr(mod, "META", None), dict):
            metas.append(mod.META)
        for e in _dict(getattr(mod, "FUENTES", None)).values():
            if isinstance(e, dict) and isinstance(e.get("META"), dict):
                metas.append(e["META"])
        for m in metas:
            if _s(m.get("id")) and _s(m.get("atribucion")):
                out[_s(m.get("id"))] = _s(m.get("atribucion"))
    return out


def _atribuciones_de_crudo():
    out = {}
    for p in sorted(comun.ruta("crudo").glob("*.jsonl")):
        try:
            filas = comun.leer_jsonl(p)
        except Exception:
            continue
        for r in filas:
            if isinstance(r, dict) and _s(r.get("fuente")) and _s(r.get("atribucion")):
                out.setdefault(_s(r["fuente"]), [])
                if _s(r["atribucion"]) not in out[_s(r["fuente"])]:
                    out[_s(r["fuente"])].append(_s(r["atribucion"]))
    return out


def _texto_visible(html_texto):
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html_texto)
    t = re.sub(r"<[^>]+>", " ", t)
    return _plano(html.unescape(t).replace("©", " ").replace("&copy;", " "))


def comprobar_atribuciones(ctx, fallos, catalogo=None):
    """Comprobación 9."""
    usadas = {}
    for f in ctx.fichas:
        for n in _lista(f.get("fuentes")):
            n = _s(n.get("fuente") if isinstance(n, dict) else n)
            if n:
                usadas.setdefault(n, True)
        for lista in _dict(f.get("procedencia")).values():
            for e in _lista(lista):
                if isinstance(e, dict) and _s(e.get("fuente")):
                    usadas.setdefault(_s(e["fuente"]), False)
    usadas = {k: v for k, v in usadas.items() if k not in FUENTES_SIN_ATRIBUCION}
    if not usadas:
        return
    crudo = _atribuciones_de_crudo()
    cat = catalogo if catalogo is not None else _catalogo_atribuciones()
    pedidas = {}
    for fuente, es_de_fichas in usadas.items():
        base = ALIAS_ATRIBUCION.get(fuente, fuente)
        textos = list(crudo.get(base, []))
        if not textos and cat.get(base):
            textos = [cat[base]]
        if not textos and cat.get(fuente):
            textos = [cat[fuente]]
        if textos:
            pedidas[fuente] = textos
        elif es_de_fichas:
            ctx.no_mirado.append("atribución de la fuente «%s»: no consta cuál es (ni en el catálogo ni en lo guardado en crudo/)" % fuente)
    if not pedidas:
        return
    tablero = ctx.carpeta / "tablero.html"
    if not tablero.exists():
        ctx.no_mirado.append("no hay salida/tablero.html (corre «cz tablero»): no se pudieron comprobar las atribuciones de %s" % ", ".join(sorted(pedidas)))
        return
    try:
        visible = _texto_visible(tablero.read_text(encoding="utf-8"))
    except OSError:
        ctx.no_mirado.append("salida/tablero.html no se pudo leer: no se comprobaron las atribuciones")
        return
    for fuente, textos in sorted(pedidas.items()):
        for texto in textos:
            partes = [_plano(re.sub(r"^(?:fuente|source)\s*:\s*", "", p.strip(), flags=re.I).replace("©", " ")) for p in re.split(r"[;|]", texto)]
            partes = [p for p in partes if p]
            if partes and not all(p in visible for p in partes):
                faltan = [p for p in partes if p not in visible]
                _fallo(fallos, 9, {"id": "", "nombre": "fuente " + fuente},
                       "el tablero no muestra la atribución de «%s»: «%s»" % (fuente, texto), "tablero.html (falta: %s)" % "; ".join(faltan))
                break


# ===========================================================================
# Arreglos mecánicos
# ===========================================================================

def arreglar(ctx):
    """Aplica solo lo mecánico. Devuelve la lista de lo que hizo."""
    hecho = []
    cambiadas = False
    for f in ctx.fichas:
        fid = _s(f.get("id"))
        # marcar no_contactar lo que casa con exclusion.csv
        m = motivo_exclusion(f, ctx.ex)
        if m and not f.get("no_contactar"):
            f["no_contactar"] = True
            f["no_contactar_motivo"] = m
            f["canal"] = ""
            cambiadas = True
            hecho.append("%s: marcada no_contactar (%s)" % (fid, m))
        # teléfonos a E.164
        pais = (_s(f.get("pais")) or ctx.pais_negocio).upper()
        p = _s(f.get("telefono"))
        if p and problema_telefono(p):
            n = comun.norm_telefono(p, pais)
            if n:
                f["telefono"] = n["e164"]
                f["telefono_tipo"] = n["tipo"]
                cambiadas = True
                hecho.append("%s: teléfono «%s» pasado a %s" % (fid, p, n["e164"]))
        nuevos, cambio = [], False
        for t in _lista(f.get("telefonos")):
            x = _s(t.get("e164") if isinstance(t, dict) else t)
            if x and problema_telefono(x):
                n = comun.norm_telefono(x, pais)
                if n:
                    cambio = True
                    hecho.append("%s: teléfono «%s» pasado a %s" % (fid, x, n["e164"]))
                    nuevos.append(dict(t, e164=n["e164"]) if isinstance(t, dict) else n["e164"])
                    continue
            nuevos.append(t)
        if cambio:
            f["telefonos"] = nuevos
            cambiadas = True
    if cambiadas:
        comun.guardar_fichas(ctx.fichas)
    excluidos = set(ctx.excluidos) | {_s(f.get("id")) for f in ctx.fichas if f.get("no_contactar") is True}
    # pipeline: los excluidos activos pasan a NO_CONTACTAR
    if ctx.pipeline_cols:
        tocadas = 0
        for fila in ctx.pipeline:
            if _s(fila.get("id")) in excluidos and _s(fila.get("estado")).upper() in ESTADOS_ACTIVOS:
                fila["estado"] = "NO_CONTACTAR"
                fila["proxima_accion"] = ""
                fila["fecha_proxima"] = ""
                tocadas += 1
                hecho.append("%s: pasada a NO_CONTACTAR en el pipeline" % _s(fila.get("id")))
        if tocadas:
            comun.escribir_csv(comun.ruta("pipeline.csv"), ctx.pipeline, ctx.pipeline_cols)
    # exports: se quitan las filas de los excluidos
    for p in sorted(ctx.carpeta.glob("export-*.csv")):
        cols, filas = _csv_crudo(p)
        if not cols:
            continue
        quedan = []
        for fila in filas:
            ids = ctx._ids_de_fila(fila)
            if ids and all(i in excluidos for i in ids):
                hecho.append("%s: quitada una fila de un excluido (%s)" % (p.name, ", ".join(ids)))
            else:
                quedan.append(fila)
        if len(quedan) != len(filas):
            _escribir_csv_crudo(p, cols, quedan)
    return hecho


# ===========================================================================
# Orquestación
# ===========================================================================

def _evaluar(hoy=None, catalogo=None):
    ctx = Contexto(hoy)
    fallos = []
    if not ctx.fichas:
        return ctx, fallos
    comprobar_fichas(ctx, fallos)
    comprobar_exclusion_y_caducidad(ctx, fallos)
    comprobar_canales(ctx, fallos)
    comprobar_borradores(ctx, fallos)
    comprobar_atribuciones(ctx, fallos, catalogo)
    if ctx.sin_fecha:
        ctx.no_mirado.append("%d fichas sin fecha de alta ni de actualización: no se pudo saber si están caducadas" % ctx.sin_fecha)
    fallos.sort(key=lambda x: (x["comprobacion"], x["id"], x["motivo"]))
    return ctx, fallos


def comprobar(arreglar_todo=False, hoy=None, catalogo=None):
    """Corre las nueve comprobaciones. Devuelve {"estado","fallos","no_mirado","arreglos","resumen","notas"}.
    Nunca lanza: si algo se rompe, lo dice en no_mirado."""
    arreglos = []
    try:
        ctx, fallos = _evaluar(hoy, catalogo)
        if arreglar_todo and ctx.fichas:
            arreglos = arreglar(ctx)
            if arreglos:
                ctx, fallos = _evaluar(hoy, catalogo)
    except Exception as ex:                       # un fallo del gate no puede pasar por un «todo bien»
        if os.environ.get("CAZALEADS_DEBUG"):
            raise
        return {"estado": "no evaluado", "fallos": [], "arreglos": arreglos, "notas": [],
                "no_mirado": ["la comprobación se rompió: %s: %s" % (type(ex).__name__, ex)],
                "resumen": {"fichas": 0, "fallos": 0, "por_comprobacion": {}}}
    if not ctx.fichas:
        estado = "no evaluado"
        ctx.no_mirado.insert(0, "no hay fichas (leads/fichas.jsonl vacío o sin crear): no había nada que comprobar")
    else:
        estado = "parcial" if ctx.no_mirado else "completo"
    por = {}
    for x in fallos:
        por[x["comprobacion"]] = por.get(x["comprobacion"], 0) + 1
    return {"estado": estado, "fallos": fallos, "no_mirado": list(dict.fromkeys(ctx.no_mirado)), "arreglos": arreglos,
            "notas": ctx.notas, "resumen": {"fichas": len(ctx.fichas), "fallos": len(fallos), "por_comprobacion": por,
                                           "excluidos": len(ctx.excluidos), "borradores": len(ctx.borradores),
                                           "apariciones_en_salidas": len(ctx.apariciones)}}


def texto_informe(r):
    L = []
    res = r["resumen"]
    if r["arreglos"]:
        L.append("Arreglado (solo lo mecánico):")
        L += ["  - %s" % a for a in r["arreglos"]]
        L.append("")
    if r["fallos"]:
        L.append("Fallos: %d (en %d fichas)" % (len(r["fallos"]), len({x["id"] for x in r["fallos"] if x["id"]})))
        actual = None
        for x in r["fallos"]:
            if x["comprobacion"] != actual:
                actual = x["comprobacion"]
                L.append("")
                L.append("%d · %s (%d)" % (actual, NOMBRES.get(actual, ""), res["por_comprobacion"].get(actual, 0)))
            L.append("  %s · %s · %s" % (x["id"] or "-", x["nombre"] or "-", x["motivo"]))
    else:
        L.append("Sin fallos en %d fichas." % res["fichas"])
    L.append("")
    L.append("Estado: %s" % r["estado"])
    if r["no_mirado"]:
        L.append("No se pudo mirar:")
        L += ["  - %s" % x for x in r["no_mirado"]]
    if r["fallos"]:
        L.append("")
        L.append("Antes de enseñar nada: arregla estos fallos (o «cz check --arreglar» para lo mecánico).")
    return "\n".join(L)


def cmd_check(args):
    r = comprobar(arreglar_todo=bool(getattr(args, "arreglar", False)), hoy=getattr(args, "hoy", None))
    if getattr(args, "json", False):
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(texto_informe(r))
    comun.anotar_intento("check", "gate", "hit" if not r["fallos"] else "miss",
                         motivo="%s; %d fallos" % (r["estado"], len(r["fallos"])), n=len(r["fallos"]))
    if r["estado"] == "no evaluado":
        return 2
    return 3 if r["fallos"] else 0


def _args(p):
    p.add_argument("--arreglar", action="store_true",
                   help="aplica solo lo mecánico (quitar excluidos de salidas, normalizar teléfonos) y vuelve a comprobar")
    p.add_argument("--hoy", help="fecha de hoy AAAA-MM-DD (para pruebas)")
    p.add_argument("--json", action="store_true", help="un único JSON por stdout")


def registrar(sub):
    p = sub.add_parser("check", help="gate: nada sin procedencia, sin canal ilegal recomendado, sin excluidos, sin hechos inventados",
                       description="Comprueba fichas, pipeline y salidas. Código de salida 0 sin fallos, 3 con fallos, "
                                   "2 no evaluado (no hay fichas). No envía nada y no usa la red.")
    _args(p)
    p.set_defaults(func=cmd_check)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="check.py", description="cazaleads · gate de calidad y de legalidad")
    _args(ap)
    args = ap.parse_args(argv)
    return cmd_check(args)


if __name__ == "__main__":
    sys.exit(main())
