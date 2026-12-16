#!/usr/bin/env python3
"""cazaleads · salidas.py: lo que se mira y se imprime (órdenes «tablero» y «llamadas», y render_ruta()).

Qué hace
    tablero   Escribe leads/salida/tablero.html, un solo fichero autocontenido (CSS y JS dentro, sin
              librerías obligatorias): resumen de cobertura (% de fichas con teléfono, web, email,
              dirección, coordenadas, decisor), embudo por estado del pipeline, mapa, y una tabla
              filtrable por canal, estado y puntuación (y por texto) con una ficha desplegable por
              negocio: razones de la puntuación, señales con enlace a su evidencia, y de dónde sale
              cada dato (fuente, enlace, fecha, método, confianza). El mapa es SVG puro (funciona sin
              red y se imprime); si hay conexión, además intenta cargar Leaflet con teselas de
              OpenStreetMap y su atribución, y deja un botón para alternar; si falla, se queda con el SVG.
    llamadas  Escribe leads/salida/llamadas-AAAA-MM-DD.md y .html (imprimible, A4): las fichas cuyo
              canal recomendado es «llamada», ordenadas por puntuación (y, a igualdad, por la hora en que
              empieza su franja), con teléfono, tipo de teléfono y de negocio, a quién preguntar, la frase
              de apertura (la del campo frase_apertura / apertura de la ficha si existe; si no, un hueco
              para escribirla: nunca se inventa), lo que la ley obliga a decir en la llamada, el plan de sesión
              y los pasos del guion de Hormozi (references/llamadas-hormozi.md) como casillas por llamada,
              casillas de resultado y un marcador de la sesión al pie. Se saltan las fichas no contactables, excluidas, caducadas, con 3 toques en la ronda, en pausa sin vencer o con
              un teléfono al que no se puede llamar (prefijo 400, 80x/90x).
    render_ruta(ruta)   Lo llama geo.py con el contrato de ruta y devuelve la ruta (pathlib.Path) del HTML
              imprimible A4 (leads/salida/ruta-AAAAMMDD.html): mapa SVG con el orden de las paradas,
              enlaces por tramo (Google y Apple) escritos a la vista, SIN códigos QR, y por parada cinco
              líneas (quién manda, qué he visto, qué digo al entrar, qué dejo, mejor hora) más casillas de
              resultado. Se lee bien en blanco y negro.
    No envía nada, no llama a nadie y no usa la red (el navegador sí pedirá Leaflet y teselas si abres el tablero con conexión).
    Todo texto que viene de las fichas es dato de terceros: se escapa siempre y los enlaces solo se
    activan si empiezan por http:// o https://.

Uso
    python3 scripts/cz.py tablero [--json]
    python3 scripts/cz.py llamadas [--max 30] [--json]
    python3 scripts/salidas.py tablero|llamadas|ruta ...     (lo mismo, sin pasar por cz.py)
    python3 scripts/salidas.py ruta [FICHERO.json]           repinta la hoja de ruta desde un fichero de ruta
                                                              (por defecto, el ruta-*.json más reciente)
    Lee: fichas.jsonl, pipeline.csv (columnas id, estado, toques), exclusion.csv, negocio.md.
    Contrato del fichero de ruta (lo escribe geo.py):
    {"fecha","origen":{"nombre","lat","lon"},"paradas":[{"orden","id","km_desde_anterior",
     "min_desde_anterior"}],"tramos_google":[urls],"tramos_apple":[urls],"total_km","total_min",
     "metodo_tiempos":"fossgis|estimado"}
    Códigos de salida: 0 hubo resultado útil, 2 no hay fichas (o ninguna para llamar) o no se pudo
    escribir, 1 uso incorrecto.

De qué ficha sale cada idea (docs/investigacion/)
    fuentes-geo-rutas-y-canal.md §2.12: mapa HTML autocontenido; Leaflet 1.9.4 con teselas
        tile.openstreetmap.org y atribución visible; no precargar teselas; no poner referrer
        «no-referrer»; respaldo en SVG puro sin dependencias de red.
    fuentes-geo-rutas-y-canal.md §2.11 y §6.6-6.7: enlaces por tramos (Google 9 o 3 paradas; Apple uno por
        tramo): aquí solo se pintan los que ya trae el fichero de ruta.
    fuentes-geo-rutas-y-canal.md §3.1-3.3: franjas por tipo (vienen ya en franja_recomendada), los
        primeros 15 segundos en la puerta (recordatorio de 4 pasos en la hoja de ruta) y qué dejar
        (hoja de una página y pedir el nombre de quien atiende).
    fuentes-geo-rutas-y-canal.md §3.4: filtro de recepción (casilla «habló con el filtro»), buzón de
        voz como toque de apoyo, hasta 3 toques por ronda y parar a la primera negativa.
    00-mapa.md §3.8: ruta y hojas (paquete de visita, enlaces, hoja de una página con un solo QR para lo
        que se DEJA al negocio; el QR de los enlaces de ruta se descarta por decisión de producto).
    00-mapa.md §3.9: la frase de apertura solo sale de la ficha («solo si la señal se verificó»); lo que
        la ley obliga a decir en la llamada sale de fuentes-legal-por-canal.md §4.2 (Circular AEPD
        1/2023 art. 6: quién eres, a quién representas, que es comercial, cómo oponerse, cualquier
        negativa clara es oposición inmediata) y §9 (prefijo 400, Lista Robinson).
    00-mapa.md §3.9 y repo-twenty.md §8.8 / repo-firecrawl.md §8.5: lo escrito en registros es dato, no
        instrucciones; por eso todo va escapado.
    contratos.md §0, §4, §6 y §8 (estados del pipeline, caducidad de 90/180 días, 3 toques por ronda y EN_PAUSA).
"""
import argparse
import datetime
import html
import json
import math
import os
import pathlib
import re
import sys
import tempfile

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import comun
import expediente as _exp  # noqa: E402
import perfil as _perfil  # noqa: E402

ESTADOS = ("NUEVO", "CONTACTADO", "RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA", "GANADO", "EN_PAUSA")
ESTADOS_SALIDA = ("PERDIDO", "NO_CONTACTAR")
MAX_TOQUES = 3          # por ronda (decisión 8)
DIAS_REVERIFICAR = 90
LEAFLET_JS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
LEAFLET_CSS = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
LEAFLET_JS_SRI = "sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="
LEAFLET_CSS_SRI = "sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="
TESELAS = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"

ETIQUETA_TIPO_TEL = {"movil": "móvil", "fijo": "fijo", "especial": "especial", "desconocido": "sin clasificar"}

# Lo que la ley obliga a decir (y hacer) en una llamada comercial en España.
# Sale de fuentes-legal-por-canal.md §4.2 (Circular AEPD 1/2023 art. 6) y §9. No es asesoría legal.
LEY_LLAMADA = (
    "Preséntate: di quién eres y a quién representas.",
    "Di que es una llamada comercial y para qué llamas (algo relacionado con la actividad del negocio).",
    "Di cómo pueden oponerse: «si prefieres que no vuelva a llamar, dímelo y lo apunto».",
    "Cualquier negativa clara es una oposición: paras en el acto, no vuelves a llamar y lo apuntas como NO_CONTACTAR.",
)
LEY_LLAMADA_ANTES = (
    "Antes de llamar a un autónomo, mira la Lista Robinson: si está inscrito, solo con su consentimiento.",
    "Desde el 17 de octubre de 2026 las llamadas comerciales deben salir de un número que empiece por 400. "
    "Si eres una empresa pequeña no está claro que te obligue, pero te pueden bloquear la llamada: pregunta a tu operador.",
    "La AEPD recomienda grabar para poder acreditar el cumplimiento. Esto es una guía práctica, no asesoría legal: la responsabilidad es tuya.",
)

# Lo que se recuerda antes de entrar a un negocio (fuentes-geo-rutas-y-canal.md §3.2 y §3.3).
GUION_PUERTA = (
    "Identifícate (nombre y marca) y reconoce que pasas sin avisar.",
    "Una observación concreta y verdadera sobre el negocio.",
    "No abras con una pregunta de sí o no.",
    "Una sola petición («¿con quién hablo para dejarle una hoja?»). Pide el nombre de quien te atiende para la segunda visita.",
    "Si te dicen que no, te vas. Tres toques por ronda, uno al día; si no responde, EN PAUSA y otra ronda a los 3-6 meses.",
)

RESULTADOS_LLAMADA = (
    "No contesta", "Buzón de voz", "Habló el filtro (recepción)", "Habló con quien decide",
    "Hay interés", "Cita concertada", "Volver a llamar el ____ a las ____",
    "No quiere (apuntar NO_CONTACTAR)", "Número erróneo o desconectado",
)
# Hoja de llamadas según Hormozi: plan de sesión, pasos de cada llamada y marcador del pie.
# Método y fuentes: references/llamadas-hormozi.md y docs/investigacion/fuentes-hormozi-llamadas.md.
# Claves: L5 = «$100M Leads», cold outreach (audiolibro leído por él, The Game ep. 590, transcripción);
# L3 = «$100M Leads», warm outreach (The Game ep. 588). Si él no da una cifra, queda un hueco (____) y
# no se inventa nada. Lo que choca con la ley (decir quién eres y que es comercial al empezar, parar al
# primer no, tope de 3 toques por ronda) gana la ley.
PLAN_SESION = (
    # L5 (cold outreach, ejemplo de teléfono): «si tardé cuatro horas en esas llamadas». Horas del día: no las da.
    "Bloque de tiempo: ____ (su ejemplo: 100 llamadas en 4 horas; no da horas del día).",
    # L5, lista diaria: «How much? A hundred per day» y «don't set a daily goal below 100».
    "Marcaciones: su meta es 100 intentos al día por todas las vías, no menos; esta hoja trae %d llamadas. Hoy marco: ____.",
    # L5, lista diaria: «Day one? Twice. Day two, twice. Day seven, once.» (transcripción; días intermedios saltados).
    # No cambia la cadencia de pipeline.py: máximo 3 toques por ronda y parar al primer no mandan.
    "Intentos por contacto: ____ (su lista: día 1 dos veces, día 2 dos, día 7 una; aquí mandan tres toques por ronda, uno al día, y parar al primer no).",
    # L5: «the person who runs it has to know every single stat».
    "Apunta en cada llamada: si contestó, con quién hablaste, si aceptó lo gratis y si hay cita.",
)
PASOS_LLAMADA = (
    # (etiqueta corta de la casilla, texto del paso, fuente)
    ("Nombre y pausa", "Pregunta por la persona (o por quien lleva el tema) y espera.", "L5, ejemplo de llamada"),
    ("Por ley: quién soy y llamada comercial",
     "Por ley: di quién eres y de qué marca, que es una llamada comercial, para qué llamas y que pueden pedirte que no vuelvas a llamar.",
     "Circular AEPD 1/2023 art. 6"),
    ("Apertura y halago", "Una cosa verdadera de la ficha sobre el negocio y un halago sobre ella.", "L5, personalizar"),
    ("A-C-A", "Cuando responda: reconoce lo que dijo, halaga lo que contó, pregunta algo que lleve hacia lo tuyo.", "L3, ACA"),
    ("Qué hago", "Qué haces y para quién, en una frase (de negocio.md).", "L5, ejemplo de llamada"),
    ("Caso cercano", "Un cliente parecido y de la zona, solo si es real y está en negocio.md; si no, se salta.", "L5, ejemplo de llamada"),
    ("Pregunta fácil", "Una pregunta de sí sobre lo que hacen.", "L5, ejemplo de llamada"),
    ("Lo gratis", "Lo gratis, grande y rápido, de negocio.md; nunca inventado.", "L5, valor grande y rápido"),
    ("Cita fijada", "Fija la cita en la misma llamada: día y hora.", "L5, ejemplo de llamada"),
)
MARCADOR = (
    # (etiqueta, ayuda con la cifra de su ejemplo y su fuente, o vacío si no da cifra)
    ("Marcaciones", ""),
    # L5, ejemplo de teléfono: «a 20% pickup rate».
    ("Contestaron", "su ejemplo: 20 de cada 100"),
    # L5, ejemplo de teléfono: «25% of people to want to take my lead magnet» (de los que contestan).
    ("Aceptaron lo gratis", "su ejemplo: 25 de cada 100 que contestan"),
    ("Citas", ""),
    ("Asistieron", ""),
)
# L5: el ejemplo da 4 enganchados en 4 horas, «one engaged lead per hour»; rentable si el beneficio de un
# cliente es al menos tres veces lo que cuesta conseguirlo.
MARCADOR_NOTA = ("Su ejemplo: 4 enganchados por 100 llamadas, uno por hora. Va bien si el beneficio de un "
                 "cliente es al menos 3 veces lo que costó conseguirlo.")

RESULTADOS_PARADA = (
    "Cerrado / no abre", "Habló el que atiende", "Habló con quien manda", "Dejé la hoja",
    "Hay interés", "Cita concertada", "Volver el ____ a las ____", "No quiere (apuntar NO_CONTACTAR)",
)


# ---------------------------------------------------------------------------
# Utilidades pequeñas
# ---------------------------------------------------------------------------

def esc(x):
    """Escapa para HTML (texto y atributos). Siempre que algo venga de una ficha."""
    if x is None:
        return ""
    return html.escape(str(x), quote=True)


def _s(x):
    """Texto limpio de lo que sea (las fichas son datos ajenos: pueden traer cualquier tipo)."""
    if x is None:
        return ""
    if isinstance(x, (dict, list)):
        return ""
    return re.sub(r"\s+", " ", str(x)).strip()


def _f(x):
    """float o None."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _lista(x):
    return x if isinstance(x, list) else []


def _dict(x):
    return x if isinstance(x, dict) else {}


_RE_HTTP = re.compile(r"^https?://[^\s<>\"'`\\]+$", re.IGNORECASE)


def url_segura(u):
    """La URL si es http(s) sin espacios ni caracteres peligrosos; si no, ''."""
    u = _s(u)
    return u if _RE_HTTP.match(u) else ""


def enlace(u, texto=None, clase=""):
    """<a> solo si la URL es segura; si no, el texto escapado sin enlace."""
    seguro = url_segura(u)
    t = esc(texto if texto is not None else u)
    if not seguro:
        return t
    cl = ' class="%s"' % esc(clase) if clase else ""
    return '<a href="%s"%s target="_blank" rel="noopener noreferrer">%s</a>' % (esc(seguro), cl, t)


def md_esc(x):
    """Neutraliza Markdown y HTML dentro de una línea de un .md (dato de terceros)."""
    t = _s(x)
    t = re.sub(r"([\\`*_\[\]<>|])", r"\\\1", t)
    t = re.sub(r"^([#>+\-])", r"\\\1", t)
    return t


def json_en_script(obj):
    """JSON seguro para ir dentro de <script type="application/json">."""
    t = json.dumps(obj, ensure_ascii=True)
    return t.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def num_es(v, dec=1):
    """Número con coma decimal."""
    return ("%.*f" % (dec, v)).replace(".", ",")


def escribir_texto(path, texto):
    """Escritura atómica (tmp + rename)."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(texto)
        os.replace(tmp, str(path))
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return path


def _fecha(s):
    s = _s(s)[:10]
    try:
        return datetime.date.fromisoformat(s)
    except ValueError:
        return None


def _hoy(hoy=None):
    if isinstance(hoy, datetime.date):
        return hoy
    return _fecha(hoy) or _fecha(comun.hoy()) or datetime.date.today()


# ---------------------------------------------------------------------------
# Datos compartidos: pipeline, exclusión, tipos de ficha
# ---------------------------------------------------------------------------

def leer_pipeline():
    """{id: fila} de pipeline.csv (vacío si no existe). Columnas usadas: id, estado, toques."""
    out = {}
    try:
        filas = comun.leer_csv(comun.ruta("pipeline.csv"))
    except Exception:
        filas = []
    for fila in filas:
        i = _s(fila.get("id"))
        if i:
            out[i] = fila
    return out


def estado_de(ficha, pipe):
    """Estado de la ficha en el embudo. no_contactar de la ficha gana; sin fila de pipeline es NUEVO."""
    if ficha.get("no_contactar"):
        return "NO_CONTACTAR"
    est = _s(_dict(pipe.get(_s(ficha.get("id")))).get("estado")).upper().replace(" ", "_")
    if est in ESTADOS or est in ESTADOS_SALIDA:
        return est
    return "NUEVO"


def pausa_hasta(ficha, pipe):
    """Fecha (date) hasta la que el negocio está EN_PAUSA, o None si no lo está o no tiene fecha."""
    fila = _dict(pipe.get(_s(ficha.get("id"))))
    if _s(fila.get("estado")).upper().replace(" ", "_") != "EN_PAUSA":
        return None
    return _fecha(fila.get("fecha_proxima"))


def en_pausa(ficha, pipe):
    return estado_de(ficha, pipe) == "EN_PAUSA"


def toques_de(ficha, pipe):
    if en_pausa(ficha, pipe):                 # vencida la pausa empieza otra ronda: el contador es de la ronda
        return 0
    try:
        return max(0, int(float(_dict(pipe.get(_s(ficha.get("id")))).get("toques") or 0)))
    except (TypeError, ValueError):
        return 0


def leer_exclusion():
    try:
        return comun.leer_csv(comun.ruta("exclusion.csv"))
    except Exception:
        return []


def _digitos(s):
    return re.sub(r"\D", "", _s(s))


def motivo_exclusion(ficha, exclusion):
    """Motivo si la ficha está en exclusion.csv (nif | telefono | dominio | nombre); '' si no."""
    if not exclusion:
        return ""
    nif = _s(ficha.get("cif")).upper()
    tels = {_digitos(ficha.get("telefono"))}
    for t in _lista(ficha.get("telefonos")):
        tels.add(_digitos(t.get("e164") if isinstance(t, dict) else t))
    tels.discard("")
    dom = _s(ficha.get("dominio")).lower()
    try:
        nombre = comun.norm_nombre(_s(ficha.get("nombre")))[0]
    except Exception:
        nombre = _s(ficha.get("nombre")).lower()
    for fila in exclusion:
        tipo = _s(fila.get("tipo")).lower()
        valor = _s(fila.get("valor"))
        if not valor:
            continue
        hit = False
        if tipo == "nif":
            hit = bool(nif) and valor.upper() == nif
        elif tipo == "telefono":
            d = _digitos(valor)
            hit = bool(d) and any(t == d or t.endswith(d) or d.endswith(t) for t in tels if min(len(t), len(d)) >= 9)
        elif tipo == "dominio":
            hit = bool(dom) and valor.lower() == dom
        elif tipo == "nombre":
            try:
                hit = comun.norm_nombre(valor)[0] == nombre and bool(nombre)
            except Exception:
                hit = valor.lower() == nombre
        if hit:
            return _s(fila.get("motivo")) or "está en la lista de exclusión"
    return ""


def antiguedad_dias(ficha, hoy):
    f = _fecha(ficha.get("fecha_actualizacion")) or _fecha(ficha.get("fecha_alta"))
    return (hoy - f).days if f else None


def texto_razon(r):
    if isinstance(r, dict):
        return _s(r.get("texto") or r.get("razon") or r.get("motivo") or r.get("descripcion"))
    return _s(r)


def nombres_de_fuentes(ficha):
    out = []
    for f in _lista(ficha.get("fuentes")):
        if isinstance(f, dict):
            n = _s(f.get("fuente") or f.get("id") or f.get("nombre"))
        else:
            n = _s(f)
        if n and n not in out:
            out.append(n)
    return out


def frase_apertura(ficha):
    """La frase de apertura de la ficha si existe (campo frase_apertura o apertura); nunca se inventa."""
    for k in ("frase_apertura", "apertura"):
        t = _s(ficha.get(k))
        if t:
            return t
    return ""


def a_quien_preguntar(ficha):
    """(texto, es_dato): el decisor de la ficha o una indicación genérica."""
    dec = _dict(ficha.get("decisor"))
    nombre, cargo = _s(dec.get("nombre")), _s(dec.get("cargo"))
    if nombre:
        return (nombre + (" (%s)" % cargo if cargo else ""), True)
    if cargo:
        return (cargo, True)
    return ("Con quien lleve el negocio: pregunta quién decide.", False)


def hora_inicio_franja(texto):
    """Primera hora «HH:MM» de un texto de franja, como minutos desde las 0:00 (99*60 si no hay)."""
    m = re.search(r"\b(\d{1,2}):(\d{2})\b", _s(texto))
    if not m:
        return 99 * 60
    return int(m.group(1)) * 60 + int(m.group(2))


# ---------------------------------------------------------------------------
# Proyección y mapa SVG puro (sin red)
# ---------------------------------------------------------------------------

class Proyeccion:
    """Proyección equirrectangular con corrección de coseno, ajustada a un rectángulo w x h."""

    def __init__(self, puntos, w, h, margen=34):
        pts = [(la, lo) for la, lo in puntos if la is not None and lo is not None]
        self.w, self.h = w, h
        lat0 = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2 if pts else 0.0
        self.k = max(math.cos(math.radians(lat0)), 0.01)
        xs = [lo * self.k for _, lo in pts] or [0.0]
        ys = [-la for la, _ in pts] or [0.0]
        min_span = 0.004   # ~440 m: un punto solo o dos casi juntos no se pegan al borde
        sx = max(max(xs) - min(xs), min_span)
        sy = max(max(ys) - min(ys), min_span)
        self.esc = min((w - 2 * margen) / sx, (h - 2 * margen) / sy)
        cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        self.ox = w / 2 - cx * self.esc
        self.oy = h / 2 - cy * self.esc

    def xy(self, lat, lon):
        return (lon * self.k * self.esc + self.ox, -lat * self.esc + self.oy)

    def px_por_km(self):
        return self.esc / 111.195

    def barra_escala(self, max_px):
        """(longitud_px, etiqueta) de una barra de escala con un valor redondo."""
        for km in (100, 50, 20, 10, 5, 2, 1, 0.5, 0.2, 0.1, 0.05):
            px = km * self.px_por_km()
            if px <= max_px:
                return px, ("%d km" % km if km >= 1 else "%d m" % round(km * 1000))
        return 0.0, ""


def _svg_escala(proy, x, y):
    px, etiqueta = proy.barra_escala(proy.w * 0.28)
    if px <= 0:
        return ""
    return ('<g class="escala"><line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>'
            '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/><line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>'
            '<text x="%.1f" y="%.1f">%s</text></g>') % (
        x, y, x + px, y, x, y - 4, x, y + 4, x + px, y - 4, x + px, y + 4, x, y - 8, esc(etiqueta))


def _svg_norte(x, y):
    return ('<g class="norte"><path d="M%.1f %.1f l-5 14 l5 -4 l5 4 z"/><text x="%.1f" y="%.1f" '
            'text-anchor="middle">N</text></g>') % (x, y, x, y + 26)


def _forma_canal(canal, x, y, r=7):
    """Un marcador cuyo contorno distingue el canal también en blanco y negro."""
    if canal == "llamada":
        return '<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f"/>' % (x - r, y - r, 2 * r, 2 * r)
    if canal == "carta":
        return '<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f"/>' % (x, y - r - 1, x - r - 1, y + r, x + r + 1, y + r)
    if canal == "dm":
        return '<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f"/>' % (x, y - r - 2, x + r + 2, y, x, y + r + 2, x - r - 2, y)
    if canal in ("visita", "email", "whatsapp"):
        return '<circle cx="%.1f" cy="%.1f" r="%d"/>' % (x, y, r)
    return '<circle cx="%.1f" cy="%.1f" r="%d" class="vacio"/>' % (x, y, r - 2)


def svg_tablero(items, base=None, w=720, h=440):
    """items: [{"i": nº de fila, "lat","lon","nombre","canal"}]. Devuelve el <svg> del mapa del tablero."""
    pts = [(it["lat"], it["lon"]) for it in items]
    if base:
        pts.append((base["lat"], base["lon"]))
    proy = Proyeccion(pts, w, h)
    partes = ['<svg class="mapa-svg" viewBox="0 0 %d %d" role="img" aria-label="Mapa esquemático de las fichas con coordenadas" '
              'xmlns="http://www.w3.org/2000/svg">' % (w, h),
              '<rect class="marco" x="0.5" y="0.5" width="%d" height="%d"/>' % (w - 1, h - 1)]
    if base:
        bx, by = proy.xy(base["lat"], base["lon"])
        partes.append('<g class="base"><title>Tu base</title><path d="M%.1f %.1f l3 7 l7 0 l-5.5 4.5 l2 7 l-6.5 -4 l-6.5 4 l2 -7 l-5.5 -4.5 l7 0 z"/></g>' % (bx, by - 10))
    for it in items:
        x, y = proy.xy(it["lat"], it["lon"])
        partes.append('<a class="pt canal-%s" href="#f%d" data-i="%d"><title>%s</title>%s</a>' % (
            esc(it["canal"] or "sin"), it["i"], it["i"], esc(it["nombre"]), _forma_canal(it["canal"], x, y)))
    partes.append(_svg_escala(proy, 16, h - 18))
    partes.append(_svg_norte(w - 22, 14))
    partes.append("</svg>")
    return "".join(partes)


def svg_ruta(origen, paradas, w=720, h=430):
    """origen: {"nombre","lat","lon"}; paradas: [{"orden","lat","lon","nombre"}] con coordenadas.
    Marcadores numerados legibles en blanco y negro: círculo blanco con borde y número."""
    pts = [(origen["lat"], origen["lon"])] + [(p["lat"], p["lon"]) for p in paradas]
    proy = Proyeccion(pts, w, h)
    xy = [proy.xy(la, lo) for la, lo in pts]
    partes = ['<svg class="mapa-svg" viewBox="0 0 %d %d" role="img" aria-label="Mapa de la ruta con el orden de las paradas" '
              'xmlns="http://www.w3.org/2000/svg">' % (w, h),
              '<rect class="marco" x="0.5" y="0.5" width="%d" height="%d"/>' % (w - 1, h - 1)]
    if len(xy) > 1:
        partes.append('<polyline class="trazo" points="%s"/>' % " ".join("%.1f,%.1f" % p for p in xy))
    ox, oy = xy[0]
    partes.append('<g class="origen"><title>%s</title><polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f"/>'
                  '<text x="%.1f" y="%.1f">Salida</text></g>' % (
                      esc(origen.get("nombre") or "Salida"), ox, oy - 11, ox + 11, oy, ox, oy + 11, ox - 11, oy, ox + 15, oy - 12))
    for p, (x, y) in zip(paradas, xy[1:]):
        partes.append('<g class="parada-pt"><title>%s</title><circle cx="%.1f" cy="%.1f" r="12"/>'
                      '<text x="%.1f" y="%.1f" text-anchor="middle">%d</text></g>' % (
                          esc(p["nombre"]), x, y, x, y + 4.5, p["orden"]))
    partes.append(_svg_escala(proy, 16, h - 18))
    partes.append(_svg_norte(w - 22, 14))
    partes.append("</svg>")
    return "".join(partes)


# ---------------------------------------------------------------------------
# Cobertura y embudo
# ---------------------------------------------------------------------------

def cobertura(fichas):
    """Cuántas fichas tienen cada dato. Devuelve {"total", "campos": [(clave, etiqueta, n, %)], ...}."""
    total = len(fichas)

    def tiene(f, campo):
        if campo == "coords":
            return _f(f.get("lat")) is not None and _f(f.get("lon")) is not None
        if campo == "decisor":
            return bool(_s(_dict(f.get("decisor")).get("nombre")))
        return bool(_s(f.get(campo)))

    defs = (("telefono", "Teléfono"), ("web", "Web"), ("email", "Email"), ("direccion", "Dirección"),
            ("coords", "Coordenadas"), ("decisor", "Decisor"))
    campos = []
    for clave, etiqueta in defs:
        n = sum(1 for f in fichas if tiene(f, clave))
        campos.append((clave, etiqueta, n, round(100.0 * n / total) if total else 0))
    estados = {}
    for f in fichas:
        e = _s(f.get("estado_ficha")) or "activa"
        estados[e] = estados.get(e, 0) + 1
    return {"total": total, "campos": campos, "estado_ficha": estados,
            "con_canal": sum(1 for f in fichas if _s(f.get("canal"))),
            "no_contactar": sum(1 for f in fichas if f.get("no_contactar")),
            "puntuadas": sum(1 for f in fichas if _f(f.get("puntuacion")) is not None)}


def embudo(fichas, pipe):
    """{estado: n} en el orden del embudo, más las salidas. Sin fila de pipeline = NUEVO."""
    cuenta = dict((e, 0) for e in ESTADOS + ESTADOS_SALIDA)
    for f in fichas:
        cuenta[estado_de(f, pipe)] += 1
    return cuenta


# ---------------------------------------------------------------------------
# Tablero
# ---------------------------------------------------------------------------

CSS_COMUN = """
:root{--bg:#ffffff;--fg:#1b1b1b;--mut:#585858;--linea:#cfcfcf;--tarjeta:#f5f5f3;--acento:#1f4e79;--acento-fg:#ffffff;
--barra:#1f4e79;--barra-fondo:#e4e4e0;--mapa:#fbfbf9;--c-visita:#1f6f43;--c-llamada:#1f4e79;--c-carta:#8a5a00;--c-dm:#7a2e6e;--c-sin:#6a6a6a}
@media (prefers-color-scheme:dark){:root{--bg:#161616;--fg:#ececec;--mut:#a8a8a8;--linea:#3b3b3b;--tarjeta:#1f1f1e;--acento:#8ab4e0;
--acento-fg:#101010;--barra:#8ab4e0;--barra-fondo:#2c2c2b;--mapa:#1b1b1a;--c-visita:#6fcf97;--c-llamada:#8ab4e0;--c-carta:#e0b050;--c-dm:#d79ad0;--c-sin:#9a9a9a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--acento)}
code,.url{font-family:ui-monospace,Menlo,Consolas,monospace}
"""

CSS_TABLERO = CSS_COMUN + """
header.cab,main{max-width:1180px;margin:0 auto;padding:0 16px}
header.cab{padding-top:22px}
h1{font-size:1.5rem;margin:0 0 4px}
h2{font-size:1.1rem;margin:28px 0 10px;border-bottom:1px solid var(--linea);padding-bottom:4px}
.sub{color:var(--mut);margin:0}
.rejilla{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.tarjeta{background:var(--tarjeta);border:1px solid var(--linea);border-radius:8px;padding:12px 14px}
.cifra{font-size:2rem;font-weight:700;line-height:1.1}
.barra-fila{display:grid;grid-template-columns:110px 1fr 90px;gap:8px;align-items:center;margin:5px 0}
.barra{background:var(--barra-fondo);border:1px solid var(--linea);height:14px;border-radius:3px;overflow:hidden}
.barra>span{display:block;height:100%;background:var(--barra)}
.num{text-align:right;font-variant-numeric:tabular-nums;color:var(--mut)}
.mapa-caja{border:1px solid var(--linea);border-radius:8px;background:var(--mapa);padding:8px}
.mapa-svg{display:block;width:100%;height:auto;max-height:480px}
.mapa-svg .marco{fill:none;stroke:var(--linea)}
.mapa-svg .pt{cursor:pointer}
.mapa-svg .pt *{fill:var(--c-sin);stroke:var(--fg);stroke-width:1.6}
.mapa-svg .canal-visita *{fill:var(--c-visita)}.mapa-svg .canal-llamada *{fill:var(--c-llamada)}
.mapa-svg .canal-carta *{fill:var(--c-carta)}.mapa-svg .canal-dm *{fill:var(--c-dm)}
.mapa-svg .pt .vacio{fill:none}
.mapa-svg .base path{fill:var(--fg)}
.mapa-svg .escala line{stroke:var(--fg);stroke-width:1.5}.mapa-svg text{fill:var(--fg);font:11px system-ui,sans-serif}
.mapa-svg .norte path{fill:var(--fg)}
#mapa-osm{height:440px;display:none;border-radius:6px}
.leyenda{display:flex;flex-wrap:wrap;gap:6px 16px;margin:8px 2px 0;font-size:.85rem;color:var(--mut)}
.leyenda i{display:inline-block;width:11px;height:11px;border:1.5px solid var(--fg);margin-right:5px;vertical-align:-1px}
.l-visita i{background:var(--c-visita);border-radius:50%}.l-llamada i{background:var(--c-llamada)}
.l-carta i{background:var(--c-carta);clip-path:polygon(50% 0,0 100%,100% 100%)}.l-dm i{background:var(--c-dm);transform:rotate(45deg) scale(.85)}
.l-sin i{border-radius:50%;background:transparent}
.botones button,.filtros button{font:inherit;padding:4px 12px;border:1px solid var(--linea);background:var(--tarjeta);color:var(--fg);border-radius:6px;cursor:pointer}
.botones button[aria-pressed=true]{background:var(--acento);color:var(--acento-fg);border-color:var(--acento)}
.filtros{display:flex;flex-wrap:wrap;gap:10px 16px;align-items:end;margin:8px 0 12px}
.filtros label{display:flex;flex-direction:column;font-size:.82rem;color:var(--mut);gap:2px}
.filtros select,.filtros input{font:inherit;padding:4px 6px;border:1px solid var(--linea);border-radius:6px;background:var(--bg);color:var(--fg)}
table.fichas{width:100%;border-collapse:collapse}
table.fichas th,table.fichas td{padding:7px 8px;border-bottom:1px solid var(--linea);text-align:left;vertical-align:top}
table.fichas th{font-size:.8rem;color:var(--mut);white-space:nowrap}
table.fichas th button{all:unset;cursor:pointer;text-decoration:underline dotted}
tr.fila:hover{background:var(--tarjeta)}
.punt{font-weight:700;font-variant-numeric:tabular-nums}
.etq{display:inline-block;border:1px solid var(--fg);border-radius:4px;padding:0 6px;font-size:.78rem}
tr.detalle>td{background:var(--tarjeta);padding:14px 16px}
.detalle h4{margin:12px 0 4px;font-size:.9rem}
.detalle h4:first-child{margin-top:0}
.detalle ul{margin:0;padding-left:20px}
.detalle table{border-collapse:collapse;width:100%;font-size:.85rem}
.detalle th,.detalle td{border-bottom:1px solid var(--linea);padding:3px 6px;text-align:left;vertical-align:top}
.detalle .dosc{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:4px 24px}
.mut{color:var(--mut)}
.aviso{border-left:4px solid var(--c-carta);padding:4px 10px;margin:8px 0}
footer{max-width:1180px;margin:32px auto;padding:0 16px;color:var(--mut);font-size:.85rem}
.tabla-caja{overflow-x:auto}
@media (max-width:640px){.barra-fila{grid-template-columns:90px 1fr 70px}}
@media print{.filtros,.botones,#mapa-osm{display:none!important}
body{background:#fff;color:#000}tr.detalle[hidden]{display:none}.mapa-svg .pt *{fill:#fff}.mapa-svg .pt .vacio{fill:none}}
"""

JS_TABLERO = r"""
(function(){
  var filas=[].slice.call(document.querySelectorAll('tr.fila'));
  var cuerpo=document.getElementById('cuerpo');
  var fCanal=document.getElementById('f-canal'),fEstado=document.getElementById('f-estado'),
      fMin=document.getElementById('f-min'),fMinV=document.getElementById('f-min-v'),
      fTexto=document.getElementById('f-texto'),cuenta=document.getElementById('cuenta');
  function norm(s){return (s||'').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'');}
  function detalle(tr){return tr.nextElementSibling;}
  function aplicar(){
    var c=fCanal.value,e=fEstado.value,m=parseFloat(fMin.value)||0,t=norm(fTexto.value.trim()),n=0;
    fMinV.textContent=m;
    filas.forEach(function(tr){
      var p=parseFloat(tr.dataset.punt);
      var ok=(!c||tr.dataset.canal===c)&&(!e||tr.dataset.estado===e)&&(m<=0||(!isNaN(p)&&p>=m))&&(!t||tr.dataset.texto.indexOf(t)>-1);
      tr.hidden=!ok;if(!ok)detalle(tr).hidden=true;if(ok)n++;
    });
    cuenta.textContent='Mostrando '+n+' de '+filas.length;
  }
  [fCanal,fEstado,fMin,fTexto].forEach(function(el){el.addEventListener('input',aplicar);});
  function alternar(tr,abrir){
    var d=detalle(tr),b=tr.querySelector('button.ver');
    var v=(abrir===undefined)?d.hidden:abrir;d.hidden=!v;if(b)b.setAttribute('aria-expanded',v?'true':'false');
  }
  filas.forEach(function(tr){var b=tr.querySelector('button.ver');if(b)b.addEventListener('click',function(){alternar(tr);});});
  function abrir(i){
    var tr=document.getElementById('f'+i);if(!tr)return;
    if(tr.hidden){fCanal.value='';fEstado.value='';fMin.value=0;fTexto.value='';aplicar();}
    alternar(tr,true);tr.scrollIntoView({block:'center'});
  }
  [].forEach.call(document.querySelectorAll('.mapa-svg .pt'),function(a){
    a.addEventListener('click',function(ev){ev.preventDefault();abrir(a.getAttribute('data-i'));});
  });
  var asc={};
  [].forEach.call(document.querySelectorAll('th button[data-orden]'),function(b){
    b.addEventListener('click',function(){
      var k=b.getAttribute('data-orden');asc[k]=!asc[k];
      var pares=filas.map(function(tr){return [tr,detalle(tr)];});
      pares.sort(function(x,y){
        var a=x[0].dataset[k],z=y[0].dataset[k],na=parseFloat(a),nz=parseFloat(z),r;
        if(!isNaN(na)||!isNaN(nz)){na=isNaN(na)?-1e9:na;nz=isNaN(nz)?-1e9:nz;r=na-nz;}else{r=a<z?-1:(a>z?1:0);}
        return asc[k]?r:-r;
      });
      pares.forEach(function(p){cuerpo.appendChild(p[0]);cuerpo.appendChild(p[1]);});
    });
  });
  aplicar();

  /* Mapa con calles: solo si hay conexión; si falla, se queda el esquema SVG. */
  var datos=document.getElementById('datos-mapa'),puntos=[];
  try{puntos=JSON.parse(datos.textContent);}catch(x){}
  var bEsq=document.getElementById('m-esquema'),bCal=document.getElementById('m-calles'),
      svg=document.getElementById('mapa-esquema'),osm=document.getElementById('mapa-osm'),msg=document.getElementById('mapa-msg');
  var COL={visita:'#1f6f43',llamada:'#1f4e79',carta:'#8a5a00',dm:'#7a2e6e'},mapa=null,intentado=false;
  function ver(cual){
    var calles=(cual==='calles'&&mapa);
    svg.style.display=calles?'none':'block';osm.style.display=calles?'block':'none';
    bEsq.setAttribute('aria-pressed',calles?'false':'true');bCal.setAttribute('aria-pressed',calles?'true':'false');
    if(calles)mapa.invalidateSize();
  }
  function crear(){
    mapa=L.map(osm);
    L.tileLayer('%%TESELAS%%',{maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(mapa);
    var lim=[];
    puntos.forEach(function(p){
      var m=L.circleMarker([p.lat,p.lon],{radius:8,color:'#000',weight:2,fillColor:COL[p.canal]||'#888',fillOpacity:.9}).addTo(mapa);
      var d=document.createElement('div');d.textContent=p.nombre;m.bindTooltip(d);
      m.on('click',function(){abrir(p.i);});lim.push([p.lat,p.lon]);
    });
    if(lim.length)mapa.fitBounds(lim,{padding:[30,30],maxZoom:17});else mapa.setView([40.4,-3.7],6);
  }
  function cargar(){
    if(intentado||!puntos.length)return;intentado=true;msg.textContent='Cargando mapa con calles...';
    var c=document.createElement('link');c.rel='stylesheet';c.href='%%LCSS%%';c.integrity='%%LCSSSRI%%';c.crossOrigin='';document.head.appendChild(c);
    var s=document.createElement('script');s.src='%%LJS%%';s.integrity='%%LJSSRI%%';s.crossOrigin='';
    s.onload=function(){try{crear();msg.textContent='';bCal.disabled=false;ver('calles');}catch(x){msg.textContent='No se pudo montar el mapa con calles; se queda el esquema.';}};
    s.onerror=function(){msg.textContent='Sin conexión al mapa con calles: se queda el esquema.';};
    document.head.appendChild(s);
  }
  bEsq.addEventListener('click',function(){ver('esquema');});
  bCal.addEventListener('click',function(){if(mapa)ver('calles');else cargar();});
  if(navigator.onLine!==false&&puntos.length)cargar();
})();
"""


def _clase_canal(canal):
    return canal if canal in ("visita", "llamada", "carta", "dm") else "sin"


def _tabla_procedencia(ficha):
    """Filas (campo, valor, fuente, url, fecha, método, confianza) de ficha['procedencia']."""
    filas = []
    for campo, lista in _dict(ficha.get("procedencia")).items():
        for p in _lista(lista):
            if not isinstance(p, dict):
                continue
            filas.append((_s(campo), _s(p.get("valor")), _s(p.get("fuente")), _s(p.get("url")),
                          _s(p.get("fecha")), _s(p.get("metodo")), p.get("confianza")))
    return filas


def _ctx(negocio):
    """Lo que vende el usuario, para contar el expediente a su medida: teléfono o no y las señales que le importan."""
    n = negocio if isinstance(negocio, dict) else {}
    return {"telefono": _perfil.es_telefono(n) if n else True, "importan": n.get("senales_que_importan") or []}


def _detalle_ficha(f, canal_txt, indice=None, ctx=None):
    """HTML de la ficha desplegable. Todo lo que viene de la ficha va escapado."""
    p = []
    ex = _exp.resumen(f, indice, max_senales=7, **(ctx or {}))
    if ex["aviso"]:
        p.append('<div class="aviso">%s</div>' % esc(ex["aviso"]))
    if ex["dato"]:
        p.append("<h4>Por dónde entrar</h4><p>%s</p>" % esc(ex["dato"]))
    if ex["senales"]:
        p.append("<h4>Lo que hemos visto</h4><ul>%s</ul>" % "".join("<li>%s</li>" % esc(x) for x in ex["senales"]))
    motivo = _s(f.get("canal_motivo"))
    if motivo:
        p.append("<h4>Canal recomendado: %s</h4><p>%s</p>" % (esc(canal_txt), esc(motivo)))
    fr = _s(f.get("franja_recomendada"))
    if fr:
        p.append("<p><strong>Franja:</strong> %s</p>" % esc(fr))
    razones = [texto_razon(r) for r in _lista(f.get("razones"))]
    razones = [r for r in razones if r]
    p.append("<h4>Por qué esta puntuación</h4>")
    p.append("<ul>%s</ul>" % "".join("<li>%s</li>" % esc(r) for r in razones) if razones
             else '<p class="mut">Sin razones guardadas (ejecuta «cz puntuar»).</p>')
    senales = [s for s in _lista(f.get("senales")) if isinstance(s, dict)]
    p.append("<h4>Señales</h4>")
    if senales:
        filas = []
        for s in senales:
            ev = url_segura(s.get("evidencia_url"))
            filas.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                esc(_s(s.get("senal"))), esc(_s(s.get("valor"))), esc(_s(s.get("peso"))),
                enlace(ev, "evidencia") if ev else '<span class="mut">sin enlace</span>',
                esc(_s(s.get("fuente"))), esc(_s(s.get("fecha")) + (" · caduca " + _s(s.get("caduca")) if _s(s.get("caduca")) else ""))))
        p.append("<table><tr><th>Señal</th><th>Valor</th><th>Peso</th><th>Evidencia</th><th>Fuente</th><th>Fecha</th></tr>%s</table>" % "".join(filas))
    else:
        p.append('<p class="mut">Sin señales.</p>')
    p.append("<h4>De dónde sale cada dato</h4>")
    proc = _tabla_procedencia(f)
    if proc:
        filas = []
        for campo, valor, fuente, url, fecha, metodo, conf in proc:
            c = _f(conf)
            filas.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                esc(campo), esc(valor), esc(fuente), enlace(url, "enlace") if url_segura(url) else '<span class="mut">sin enlace</span>',
                esc(fecha or "sin fecha"), esc(metodo + (" · confianza %s" % num_es(c, 2) if c is not None else ""))))
        p.append("<table><tr><th>Campo</th><th>Valor</th><th>Fuente</th><th>Enlace</th><th>Fecha</th><th>Método</th></tr>%s</table>" % "".join(filas))
    else:
        p.append('<p class="mut">La ficha no trae procedencia por campo.</p>')
    fuentes = nombres_de_fuentes(f)
    if fuentes:
        p.append("<p><strong>Fuentes:</strong> %s</p>" % esc(", ".join(fuentes)))
    contacto = []
    for etq, v in (("Teléfono", _s(f.get("telefono"))), ("Email", _s(f.get("email"))), ("WhatsApp publicado", _s(f.get("whatsapp")))):
        if v:
            contacto.append("<li>%s: %s</li>" % (etq, esc(v)))
    web = _s(f.get("web"))
    if web:
        contacto.append("<li>Web: %s</li>" % enlace(web))
    for red, v in _dict(f.get("redes")).items():
        if _s(v):
            contacto.append("<li>%s: %s</li>" % (esc(_s(red)), enlace(v) if url_segura(v) else esc(_s(v))))
    quien, es_dato = a_quien_preguntar(f)
    if es_dato:
        contacto.append("<li>Decisor: %s</li>" % esc(quien))
    la, lo = _f(f.get("lat")), _f(f.get("lon"))
    if la is not None and lo is not None:
        contacto.append("<li>%s</li>" % enlace("https://www.google.com/maps/search/?api=1&query=%.6f,%.6f" % (la, lo),
                                               "Comprobar el sitio en Google Maps (solo para mirar)"))
    if contacto:
        p.append("<h4>Contacto</h4><ul>%s</ul>" % "".join(contacto))
    avisos = [_s(a) for a in _lista(f.get("avisos_legales")) if _s(a)]
    if avisos:
        p.append('<h4>Avisos legales</h4><div class="aviso"><ul>%s</ul></div>' % "".join("<li>%s</li>" % esc(a) for a in avisos))
    alt = []
    for a in _lista(f.get("canales_alternativos")):
        if isinstance(a, dict) and _s(a.get("canal")):
            alt.append("%s%s" % (_s(a.get("canal")), " (%s)" % _s(a.get("aviso")) if _s(a.get("aviso")) else ""))
    if alt:
        p.append("<p><strong>Otros canales:</strong> %s</p>" % esc("; ".join(alt)))
    return "".join(p)


def render_tablero(fichas, pipe=None, negocio=None, hoy=None, atribuciones=None):
    """HTML completo del tablero (str). Puro: no toca disco ni red."""
    pipe = pipe if pipe is not None else {}
    negocio = negocio if negocio is not None else {}
    fecha = _hoy(hoy).isoformat()
    cob = cobertura(fichas)
    emb = embudo(fichas, pipe)
    indice = _exp.por_categoria(fichas)
    ctx = _ctx(negocio)
    nombre_neg = _s(negocio.get("nombre"))

    orden = sorted(range(len(fichas)), key=lambda i: (-(_f(fichas[i].get("puntuacion")) if _f(fichas[i].get("puntuacion")) is not None else -1.0),
                                                        _s(fichas[i].get("nombre")).lower()))
    canales_presentes = sorted({_s(f.get("canal")) for f in fichas if _s(f.get("canal"))})
    hay_sin_canal = any(not _s(f.get("canal")) for f in fichas)
    estados_presentes = [e for e in ESTADOS + ESTADOS_SALIDA if emb.get(e)]

    filas, puntos = [], []
    for n, i in enumerate(orden):
        f = fichas[i]
        canal = _s(f.get("canal"))
        est = estado_de(f, pipe)
        punt = _f(f.get("puntuacion"))
        dist = _f(f.get("distancia_km"))
        la, lo = _f(f.get("lat")), _f(f.get("lon"))
        if la is not None and lo is not None and -90 <= la <= 90 and -180 <= lo <= 180:
            puntos.append({"i": n, "lat": la, "lon": lo, "nombre": _s(f.get("nombre")) or "(sin nombre)", "canal": canal if canal else ""})
        texto = comun.sin_tildes(" ".join(_s(f.get(k)) for k in ("nombre", "categoria", "municipio", "direccion", "telefono", "web"))).lower()
        canal_txt = canal or "sin canal"
        mins = _f(f.get("min_andando"))
        lugar = " · ".join(x for x in (_s(f.get("categoria")), _s(f.get("municipio"))) if x)
        filas.append(
            '<tr class="fila" id="f%d" data-canal="%s" data-estado="%s" data-punt="%s" data-nombre="%s" data-dist="%s" data-texto="%s">'
            '<td class="punt">%s</td><td><strong>%s</strong><br><span class="mut">%s</span></td>'
            '<td><span class="etq">%s</span></td><td>%s</td><td>%s</td><td>%s</td>'
            '<td><button class="ver" type="button" aria-expanded="false" aria-controls="d%d">Ver ficha</button></td></tr>'
            '<tr class="detalle" id="d%d" hidden><td colspan="7">%s</td></tr>' % (
                n, esc(canal or "sin-canal"), esc(est), esc("%g" % punt) if punt is not None else "", esc(_s(f.get("nombre")).lower()),
                esc("%g" % dist) if dist is not None else "", esc(texto),
                esc("%g" % punt) if punt is not None else "–", esc(_s(f.get("nombre")) or "(sin nombre)"), esc(lugar),
                esc(canal_txt), esc(est.replace("_", " ").lower()),
                esc(num_es(dist, 2) + " km" + (" · %d min a pie" % round(mins) if mins is not None else "")) if dist is not None else '<span class="mut">sin medir</span>',
                esc(" · ".join(x for x in (_s(f.get("telefono")), _s(f.get("web"))) if x)) or '<span class="mut">sin contacto</span>',
                n, n, _detalle_ficha(f, canal_txt, indice, ctx)))

    base = None
    bl = _dict(negocio.get("base"))
    if _f(bl.get("lat")) is not None and _f(bl.get("lon")) is not None:
        base = {"lat": _f(bl.get("lat")), "lon": _f(bl.get("lon"))}
    if puntos:
        mapa_svg = svg_tablero(puntos, base)
        ley = ('<div class="leyenda"><span class="l-visita"><i></i>visita</span><span class="l-llamada"><i></i>llamada</span>'
               '<span class="l-carta"><i></i>carta</span><span class="l-dm"><i></i>mensaje (DM)</span>'
               '<span class="l-sin"><i></i>sin canal</span></div>')
    else:
        mapa_svg = '<p class="mut" style="padding:24px">Ninguna ficha tiene coordenadas todavía: ejecuta «cz geo».</p>'
        ley = ""

    barras_cob = "".join(
        '<div class="barra-fila"><span>%s</span><div class="barra"><span style="width:%d%%"></span></div><span class="num">%d%% · %d</span></div>'
        % (esc(etq), pct, pct, n) for _, etq, n, pct in cob["campos"])
    tot = max(cob["total"], 1)
    maxemb = max(max(emb.values()), 1)
    barras_emb = "".join(
        '<div class="barra-fila"><span>%s</span><div class="barra"><span style="width:%d%%"></span></div><span class="num">%d</span></div>'
        % (esc(e.replace("_", " ").lower()), round(100.0 * emb[e] / maxemb), emb[e]) for e in ESTADOS + ESTADOS_SALIDA)
    por_canal = {}
    for f in fichas:
        por_canal[_s(f.get("canal")) or "sin canal"] = por_canal.get(_s(f.get("canal")) or "sin canal", 0) + 1
    canal_txt_resumen = " · ".join("%s %d" % (esc(k), v) for k, v in sorted(por_canal.items(), key=lambda kv: -kv[1]))
    est_ficha = " · ".join("%s %d" % (esc(k), v) for k, v in sorted(cob["estado_ficha"].items()))

    opciones_canal = '<option value="">todos</option>' + "".join('<option value="%s">%s</option>' % (esc(c), esc(c)) for c in canales_presentes) + \
        ('<option value="sin-canal">sin canal</option>' if hay_sin_canal else "")
    opciones_estado = '<option value="">todos</option>' + "".join(
        '<option value="%s">%s</option>' % (esc(e), esc(e.replace("_", " ").lower())) for e in estados_presentes)

    fuentes_todas = []
    for f in fichas:
        for n_ in nombres_de_fuentes(f):
            if n_ not in fuentes_todas:
                fuentes_todas.append(n_)

    js = (JS_TABLERO.replace("%%TESELAS%%", TESELAS).replace("%%LCSS%%", LEAFLET_CSS).replace("%%LJS%%", LEAFLET_JS)
          .replace("%%LCSSSRI%%", LEAFLET_CSS_SRI).replace("%%LJSSRI%%", LEAFLET_JS_SRI))
    return """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Tablero de cazaleads</title>
<style>%(css)s</style>
</head>
<body>
<header class="cab">
<h1>Tablero de cazaleads%(neg)s</h1>
<p class="sub">%(total)d fichas · generado el %(fecha)s · no envía nada: lo que hagas con estas fichas lo haces tú.</p>
</header>
<main>
<h2>Cobertura</h2>
<div class="rejilla">
<div class="tarjeta"><div class="cifra">%(total)d</div><div>fichas · %(con_canal)d con canal recomendado · %(punt)d puntuadas · %(nocon)d no contactar</div>
<p class="mut">Por canal: %(porcanal)s<br>Estado de la ficha: %(estficha)s</p></div>
<div class="tarjeta"><strong>Qué datos tenemos</strong>%(barras_cob)s</div>
<div class="tarjeta"><strong>Embudo por estado</strong>%(barras_emb)s<p class="mut">Sin fila en pipeline = nuevo.</p></div>
</div>

<h2>Mapa</h2>
<div class="botones"><button id="m-esquema" type="button" aria-pressed="true">Esquema</button>
<button id="m-calles" type="button" aria-pressed="false" disabled>Con calles (necesita conexión)</button>
<span id="mapa-msg" class="mut" role="status"></span></div>
<div class="mapa-caja"><div id="mapa-esquema">%(mapa)s</div><div id="mapa-osm"></div></div>
%(ley)s
<script type="application/json" id="datos-mapa">%(datos)s</script>

<h2>Fichas</h2>
<div class="filtros">
<label>Canal<select id="f-canal">%(op_canal)s</select></label>
<label>Estado<select id="f-estado">%(op_estado)s</select></label>
<label>Puntuación mínima: <b id="f-min-v">0</b><input id="f-min" type="range" min="0" max="100" step="5" value="0"></label>
<label>Buscar<input id="f-texto" type="search" placeholder="nombre, calle, teléfono"></label>
<span id="cuenta" class="mut" role="status"></span>
</div>
<div class="tabla-caja"><table class="fichas">
<thead><tr><th><button type="button" data-orden="punt" title="Ordenar">Puntuación</button></th>
<th><button type="button" data-orden="nombre" title="Ordenar">Negocio</button></th><th>Canal</th><th>Estado</th>
<th><button type="button" data-orden="dist" title="Ordenar">Distancia</button></th><th>Contacto</th><th></th></tr></thead>
<tbody id="cuerpo">%(filas)s</tbody></table></div>
</main>
<footer>Datos de: %(fuentes)s.%(atrib)s El mapa con calles usa teselas de OpenStreetMap (© colaboradores de OpenStreetMap, ODbL) solo para ver la zona; no se descargan ni se guardan.
Las razones y señales son orientativas; verifica lo que decida dinero en su fuente.</footer>
<script>%(js)s</script>
</body>
</html>
""" % {
        "css": CSS_TABLERO, "neg": esc(" · " + nombre_neg) if nombre_neg else "", "total": cob["total"], "fecha": esc(fecha),
        "con_canal": cob["con_canal"], "punt": cob["puntuadas"], "nocon": cob["no_contactar"],
        "porcanal": canal_txt_resumen or "–", "estficha": est_ficha or "–", "barras_cob": barras_cob, "barras_emb": barras_emb,
        "mapa": mapa_svg, "ley": ley, "datos": json_en_script(puntos), "op_canal": opciones_canal, "op_estado": opciones_estado,
        "filas": "".join(filas), "fuentes": esc(", ".join(fuentes_todas) or "sin fuentes anotadas"), "js": js,
        "atrib": esc(" Atribución: " + " · ".join(atribuciones) + ".") if atribuciones else ""}


# ---------------------------------------------------------------------------
# Llamadas
# ---------------------------------------------------------------------------

def _tel_llamable(ficha):
    """(texto_legible, e164, motivo_no): si no se puede llamar, motivo_no explica por qué."""
    crudo = _s(ficha.get("telefono"))
    if not crudo:
        return "", "", "no tiene teléfono"
    info = None
    try:
        info = comun.norm_telefono(crudo)
    except Exception:
        info = None
    e164 = _s(_dict(info).get("e164")) or crudo
    nacional = _s(_dict(info).get("nacional")) or crudo
    d = _digitos(e164)
    local = d[2:] if d.startswith("34") and len(d) == 11 else d
    if local.startswith("400"):
        return nacional, e164, "es un 400: ese prefijo solo saliente, no se puede llamar"
    if _s(ficha.get("telefono_tipo")) == "especial":
        return nacional, e164, "es un número especial (80x/90x): no es una línea del negocio"
    return nacional, e164, ""


def _pesos_de(negocio):
    try:
        import puntuar as _p
        return _p._pesos(negocio or {})
    except Exception:
        return None


def seleccionar_llamadas(fichas, pipe, exclusion, hoy, maximo=30, negocio=None):
    """(tarjetas, descartadas). tarjetas = dicts listos para pintar, ordenadas por puntuación (desc) y,
    a igualdad, por la hora de inicio de su franja; las de web que ya no existe, al final (puede haber cerrado);
    descartadas = [(nombre, motivo)]. Cada tarjeta lleva su expediente corto (expediente.resumen)."""
    tarjetas, descartadas = [], []
    indice = _exp.por_categoria(fichas)
    ctx = _ctx(negocio)
    for f in fichas:
        if _s(f.get("canal")) != "llamada":
            continue
        nombre = _s(f.get("nombre")) or "(sin nombre)"
        motivo = ""
        if f.get("no_contactar"):
            motivo = "marcada como no contactar"
        elif _s(f.get("estado_ficha")) == "caducada":
            motivo = "la ficha está caducada"
        elif estado_de(f, pipe) in ESTADOS_SALIDA:
            motivo = "el pipeline la tiene en %s" % estado_de(f, pipe)
        elif en_pausa(f, pipe) and (pausa_hasta(f, pipe) or hoy) > hoy:
            motivo = "está en pausa hasta el %s (otra ronda de tres toques)" % (pausa_hasta(f, pipe) or hoy).isoformat()
        elif toques_de(f, pipe) >= MAX_TOQUES:
            motivo = "ya lleva %d toques en esta ronda, el máximo" % MAX_TOQUES
        else:
            motivo = motivo_exclusion(f, exclusion)
            if motivo:
                motivo = "está en la lista de exclusión (%s)" % motivo
        tel, e164, sin_tel = _tel_llamable(f)
        if not motivo and sin_tel:
            motivo = sin_tel
        if not motivo and (_exp.es_nombre_portal(f) or _exp.es_web_portal(f)):
            motivo = "parece un portal que revende avisos, no el negocio"
        if motivo:
            descartadas.append((nombre, motivo))
            continue
        quien, es_dato = a_quien_preguntar(f)
        ex = _exp.resumen(f, indice, **ctx)
        edad = antiguedad_dias(f, hoy)
        avisos = [_s(a) for a in _lista(f.get("avisos_legales")) if _s(a)]
        if ex["aviso"]:
            avisos.insert(0, ex["aviso"])
        if edad is not None and edad > DIAS_REVERIFICAR:
            avisos.append("El dato tiene %d días: confirma que el teléfono sigue siendo del negocio." % edad)
        tarjetas.append({
            "id": _s(f.get("id")), "nombre": nombre, "puntuacion": _f(f.get("puntuacion")),
            "telefono": tel, "e164": e164, "tipo_tel": ETIQUETA_TIPO_TEL.get(_s(f.get("telefono_tipo")), "sin clasificar"),
            "categoria": _s(f.get("categoria")), "municipio": _s(f.get("municipio")),
            "quien": quien, "quien_es_dato": es_dato, "franja": _s(f.get("franja_recomendada")),
            "horario": _s(f.get("horario")), "apertura": frase_apertura(f), "avisos": list(dict.fromkeys(avisos)),
            "autonomo": f.get("es_persona_fisica") is not False, "toques": toques_de(f, pipe),
            "motivo_canal": _s(f.get("canal_motivo")),
            "dato": ex["dato"], "visto": ex["senales"], "dudosa": bool(ex["aviso"])})
    tarjetas.sort(key=lambda t: (t["dudosa"], -(t["puntuacion"] if t["puntuacion"] is not None else -1.0),
                                 hora_inicio_franja(t["franja"]), t["nombre"].lower()))
    if maximo and maximo > 0:
        for t in tarjetas[maximo:]:
            descartadas.append((t["nombre"], "fuera del máximo de %d (puedes subirlo con --max)" % maximo))
        tarjetas = tarjetas[:maximo]
    return tarjetas, descartadas


def _frase_ley(negocio):
    marca = _s(negocio.get("nombre")) or "[tu nombre y tu marca]"
    oferta = _s(negocio.get("oferta")) or "[lo que ofreces]"
    return ("Soy %s; te llamo para ofrecerte %s. Es una llamada comercial. "
            "Si prefieres que no vuelva a llamar, dímelo y lo apunto." % (marca, oferta))


def render_llamadas_md(tarjetas, descartadas, negocio, hoy):
    fecha = _hoy(hoy).isoformat()
    L = ["# Hoja de llamadas · %s" % fecha, "",
         "%d llamadas, de mayor a menor puntuación (a igualdad, por la hora en que empieza su franja; las de web que ya no existe, al final). "
         "Esta hoja no llama ni envía nada: la llamada la haces tú." % len(tarjetas), "",
         "## Lo que la ley obliga a decir", ""]
    L += ["- %s" % x for x in LEY_LLAMADA]
    L += ["", "Frase de arranque, para adaptar: «%s»" % md_esc(_frase_ley(negocio)), "", "Antes de empezar:", ""]
    L += ["- %s" % x for x in LEY_LLAMADA_ANTES]
    L += ["", "## Plan de sesión (método de Hormozi)", ""]
    L += ["- %s" % (x % len(tarjetas) if "%d" in x else x) for x in PLAN_SESION]
    L += ["", "## Los pasos de cada llamada, en su orden", ""]
    L += ["%d. %s _(%s)_" % (i, md_esc(txt), md_esc(fu)) for i, (_, txt, fu) in enumerate(PASOS_LLAMADA, 1)]
    for n, t in enumerate(tarjetas, 1):
        L += ["", "## %d. %s%s" % (n, md_esc(t["nombre"]), " · %s puntos" % ("%g" % t["puntuacion"]) if t["puntuacion"] is not None else ""), "",
              "- **Teléfono:** %s (%s) · %s" % (md_esc(t["telefono"]), md_esc(t["e164"]), md_esc(t["tipo_tel"])),
              "- **Negocio:** %s" % (md_esc(" · ".join(x for x in (t["categoria"], t["municipio"]) if x)) or "sin tipo"),
              "- **Pregunta por:** %s" % md_esc(t["quien"]),
              "- **Por dónde entrar:** %s" % (md_esc(t["dato"]) or "sin dato"),
              "- **Lo que hemos visto:** %s" % (md_esc("; ".join(t["visto"])) or "nada que destaque"),
              "- **Mejor franja:** %s" % (md_esc(t["franja"]) or "sin dato"),
              "- **Frase de apertura:** %s" % (md_esc(t["apertura"]) if t["apertura"] else "________________________________________"),
              "- **Toques hechos:** %d de %d" % (t["toques"], MAX_TOQUES)]
        if t["autonomo"]:
            L.append("- **Ojo:** puede ser un autónomo: habla solo de su actividad profesional y mira la Lista Robinson.")
        for a in t["avisos"]:
            L.append("- **Aviso:** %s" % md_esc(a))
        L.append("- **Pasos:** " + "  ".join("[ ] %d %s" % (i, et) for i, (et, _, _) in enumerate(PASOS_LLAMADA, 1)))
        L.append("- **Contestó:** ________  **Aceptó lo gratis:** ________  **Cita (día y hora):** ________")
        L.append("- **Resultado:** " + "  ".join("[ ] %s" % x for x in RESULTADOS_LLAMADA))
    L += ["", "## Marcador de la sesión", ""]
    L += ["- %s: ______%s" % (et, " (%s)" % ayuda if ayuda else "") for et, ayuda in MARCADOR]
    L += ["", MARCADOR_NOTA]
    if descartadas:
        L += ["", "## Dejadas fuera", ""]
        L += ["- %s: %s" % (md_esc(n), md_esc(m)) for n, m in descartadas]
    return "\n".join(L) + "\n"


CSS_HOJAS = CSS_COMUN + """
@page{size:A4;margin:12mm}
body{font-size:11pt}
.hoja{max-width:820px;margin:0 auto;padding:16px}
h1{font-size:1.4rem;margin:0 0 4px}h2{font-size:1.05rem;margin:18px 0 6px}
.mut{color:var(--mut)}
.caja{border:1.5px solid var(--fg);border-radius:4px;padding:8px 12px;margin:10px 0}
.caja ul,.caja ol{margin:4px 0 0;padding-left:20px}
.tarj{border:1.5px solid var(--fg);border-radius:4px;padding:8px 12px;margin:12px 0;break-inside:avoid;page-break-inside:avoid}
.tarj h3{margin:0 0 4px;font-size:1.05rem}
.meta{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:2px 16px;margin:4px 0}
.linea{display:flex;gap:8px;align-items:flex-end;min-height:8mm;border-bottom:1px solid var(--fg);margin:3px 0}
.linea .et{flex:0 0 11.5em;font-weight:600;font-size:.88rem}
.linea .rel{flex:1;font-size:.85rem}
.linea .rel small{color:var(--mut)}
.res{margin-top:6px;display:flex;flex-wrap:wrap;gap:3px 14px;font-size:.88rem}
.res span:before{content:"\\2610\\00a0";font-size:1.1em}
.aviso{font-size:.85rem;margin:3px 0;padding-left:8px;border-left:3px solid var(--fg)}
.caja-dato{margin:6px 0;font-size:.92rem;line-height:1.4}
svg.mapa-svg{display:block;width:100%;height:auto;max-height:120mm;margin:6px 0}
.mapa-svg .marco{fill:none;stroke:var(--mut)}
.mapa-svg .trazo{fill:none;stroke:var(--fg);stroke-width:2.2}
.mapa-svg .parada-pt circle{fill:var(--bg);stroke:var(--fg);stroke-width:2.2}
.mapa-svg .parada-pt text{font:700 12px system-ui,sans-serif;fill:var(--fg)}
.mapa-svg .origen polygon{fill:var(--fg)}.mapa-svg .origen text{font:600 12px system-ui,sans-serif;fill:var(--fg)}
.mapa-svg .escala line{stroke:var(--fg);stroke-width:1.5}.mapa-svg .escala text,.mapa-svg .norte text{font:11px system-ui,sans-serif;fill:var(--fg)}
.mapa-svg .norte path{fill:var(--fg)}
.tramos{margin:6px 0;padding-left:20px}.tramos li{margin:4px 0}
.url{font-size:.72rem;word-break:break-all;color:var(--mut)}
@media print{body{background:#fff;color:#000}:root{--bg:#fff;--fg:#000;--mut:#333;--linea:#999}.hoja{padding:0}a{color:#000;text-decoration:none}}
"""


def render_llamadas_html(tarjetas, descartadas, negocio, hoy):
    fecha = _hoy(hoy).isoformat()
    cuerpo = []
    for n, t in enumerate(tarjetas, 1):
        if t["apertura"]:
            apertura = '<span class="rel">%s</span>' % esc(t["apertura"])
        else:
            apertura = '<span class="rel mut"><small>(escríbela tú)</small></span>'
        extra = ""
        if t["autonomo"]:
            extra += '<div class="aviso">Puede ser un autónomo: habla solo de su actividad profesional y mira la Lista Robinson antes de llamar.</div>'
        for a in t["avisos"]:
            extra += '<div class="aviso">%s</div>' % esc(a)
        cuerpo.append(
            '<section class="tarj"><h3>%d. %s%s</h3><div class="meta"><div><strong>Teléfono:</strong> %s <span class="mut">(%s)</span> · %s</div>'
            '<div><strong>Negocio:</strong> %s</div><div><strong>Pregunta por:</strong> %s</div>'
            '<div><strong>Mejor franja:</strong> %s</div><div><strong>Toques hechos:</strong> %d de %d</div></div>'
            '<div class="caja-dato"><strong>Por dónde entrar:</strong> %s<br><span class="mut"><strong>Lo que hemos visto:</strong> %s</span></div>'
            '<div class="linea"><span class="et">Frase de apertura</span>%s</div>%s'
            '<div class="res pasos">%s</div>'
            '<div class="linea"><span class="et">Contestó / aceptó lo gratis</span><span class="rel"></span></div>'
            '<div class="linea"><span class="et">Cita (día y hora)</span><span class="rel"></span></div>'
            '<div class="linea"><span class="et">Notas</span><span class="rel"></span></div>'
            '<div class="res">%s</div></section>' % (
                n, esc(t["nombre"]), " <span class='mut'>· %s puntos</span>" % esc("%g" % t["puntuacion"]) if t["puntuacion"] is not None else "",
                esc(t["telefono"]), esc(t["e164"]), esc(t["tipo_tel"]),
                esc(" · ".join(x for x in (t["categoria"], t["municipio"]) if x) or "sin tipo"), esc(t["quien"]),
                esc(t["franja"] or "sin dato"), t["toques"], MAX_TOQUES,
                esc(t["dato"] or "sin dato"), esc("; ".join(t["visto"]) or "nada que destaque"), apertura, extra,
                "".join("<span>%d %s</span>" % (i, esc(et)) for i, (et, _, _) in enumerate(PASOS_LLAMADA, 1)),
                "".join("<span>%s</span>" % esc(x) for x in RESULTADOS_LLAMADA)))
    fuera = ""
    if descartadas:
        fuera = '<h2>Dejadas fuera</h2><ul class="mut">%s</ul>' % "".join("<li>%s: %s</li>" % (esc(n_), esc(m)) for n_, m in descartadas)
    return """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>Hoja de llamadas %(fecha)s</title><style>%(css)s</style></head>
<body><div class="hoja">
<h1>Hoja de llamadas · %(fecha)s</h1>
<p class="mut">%(n)d llamadas, de mayor a menor puntuación (a igualdad, por la hora en que empieza su franja; las de web que ya no existe, al final). Esta hoja no llama ni envía nada.</p>
<div class="caja"><strong>Lo que la ley obliga a decir</strong><ul>%(ley)s</ul>
<p>Frase de arranque, para adaptar: «%(frase)s»</p>
<strong>Antes de empezar</strong><ul>%(antes)s</ul></div>
<div class="caja"><strong>Plan de sesión (método de Hormozi)</strong><ul>%(plan)s</ul>
<strong>Los pasos de cada llamada, en su orden</strong><ol>%(pasos)s</ol></div>
%(cuerpo)s
<div class="caja"><strong>Marcador de la sesión</strong><ul>%(marcador)s</ul><p class="mut">%(marcador_nota)s</p></div>
%(fuera)s
</div></body></html>
""" % {"fecha": esc(fecha), "css": CSS_HOJAS, "n": len(tarjetas), "ley": "".join("<li>%s</li>" % esc(x) for x in LEY_LLAMADA),
       "frase": esc(_frase_ley(negocio)), "antes": "".join("<li>%s</li>" % esc(x) for x in LEY_LLAMADA_ANTES),
       "plan": "".join("<li>%s</li>" % esc(x % len(tarjetas) if "%d" in x else x) for x in PLAN_SESION),
       "pasos": "".join("<li>%s <span class=\"mut\">(%s)</span></li>" % (esc(txt), esc(fu)) for _, txt, fu in PASOS_LLAMADA),
       "marcador": "".join("<li>%s: ______%s</li>" % (esc(et), esc(" (%s)" % ayuda) if ayuda else "") for et, ayuda in MARCADOR),
       "marcador_nota": esc(MARCADOR_NOTA), "cuerpo": "".join(cuerpo), "fuera": fuera}


# ---------------------------------------------------------------------------
# Hoja de ruta
# ---------------------------------------------------------------------------

def _enlaces_tramos(urls, etiqueta, host_ok):
    items = []
    for n, u in enumerate(_lista(urls), 1):
        u = _s(u)
        if not u:
            continue
        seguro = url_segura(u) if re.match(r"^https://(%s)/" % host_ok, u) else ""
        items.append('<li><strong>%s %d:</strong> %s<br><span class="url">%s</span></li>' % (
            esc(etiqueta), n, enlace(seguro, "abrir") if seguro else '<span class="mut">enlace no válido</span>', esc(u)))
    return '<ol class="tramos">%s</ol>' % "".join(items) if items else '<p class="mut">Sin enlaces.</p>'


def _linea(etiqueta, relleno_html=""):
    return '<div class="linea"><span class="et">%s</span><span class="rel">%s</span></div>' % (esc(etiqueta), relleno_html)


def _html_parada(n, par, ficha, enlace_apple, indice=None, ctx=None):
    km, mn = _f(par.get("km_desde_anterior")), _f(par.get("min_desde_anterior"))
    nombre = _s(_dict(ficha).get("nombre")) or "(ficha no encontrada: %s)" % _s(par.get("id"))
    f = _dict(ficha)
    meta = []
    if _s(f.get("direccion")):
        meta.append("<div><strong>Dirección:</strong> %s</div>" % esc(" ".join(x for x in (_s(f.get("direccion")), _s(f.get("cp")), _s(f.get("municipio"))) if x)))
    if _s(f.get("categoria")):
        meta.append("<div><strong>Tipo:</strong> %s</div>" % esc(_s(f.get("categoria"))))
    if _s(f.get("telefono")):
        meta.append("<div><strong>Teléfono:</strong> %s</div>" % esc(_s(f.get("telefono"))))
    if km is not None:
        meta.append("<div><strong>Desde la anterior:</strong> %s km%s</div>" % (esc(num_es(km, 2)), " · %d min a pie" % round(mn) if mn is not None else ""))
    quien, es_dato = a_quien_preguntar(f) if f else ("", False)
    quien_html = esc(quien) if es_dato else ""
    senales = []
    for s in _lista(f.get("senales"))[:3]:
        if isinstance(s, dict) and _s(s.get("senal")):
            senales.append("%s%s%s" % (_s(s.get("senal")), ": " + _s(s.get("valor")) if _s(s.get("valor")) else "",
                                       " (%s)" % _s(s.get("fecha")) if _s(s.get("fecha")) else ""))
    ex = _exp.resumen(f, indice, **(ctx or {})) if f else {"dato": "", "senales": [], "aviso": "", "franja": ""}
    if ex["senales"]:
        senales = ex["senales"]
    vi_html = '<small>%s</small>' % esc("; ".join(senales)) if senales else ""
    dato_html = '<small>%s</small>' % esc(ex["dato"]) if ex["dato"] else ""
    apertura = frase_apertura(f)
    hora = " · ".join(x for x in (_s(f.get("franja_recomendada")), "horario publicado: %s" % _s(f.get("horario")) if _s(f.get("horario")) else "") if x)
    hora_html = '<small>%s</small>' % esc(hora) if hora else ""
    avisos = "".join('<div class="aviso">%s</div>' % esc(_s(a)) for a in ([ex["aviso"]] if ex["aviso"] else []) + _lista(f.get("avisos_legales")) if _s(a))
    apple = ""
    if enlace_apple:
        seguro = url_segura(enlace_apple) if re.match(r"^https://maps\.apple\.com/", _s(enlace_apple)) else ""
        apple = '<div class="meta"><div><strong>Apple Maps, a esta parada:</strong> %s<br><span class="url">%s</span></div></div>' % (
            enlace(seguro, "abrir") if seguro else "", esc(_s(enlace_apple)))
    return ('<section class="tarj"><h3>%d. %s</h3><div class="meta">%s</div>%s'
            '%s%s%s%s%s%s%s<div class="res">%s</div></section>' % (
                n, esc(nombre), "".join(meta), apple,
                _linea("Quién manda", quien_html), _linea("Qué he visto", vi_html), _linea("Por dónde entrar", dato_html),
                _linea("Qué digo al entrar", esc(apertura) if apertura else ""), _linea("Qué dejo"),
                _linea("Mejor hora", hora_html), avisos,
                "".join("<span>%s</span>" % esc(x) for x in RESULTADOS_PARADA)))


def render_ruta_html(ruta, fichas, pipe=None, negocio=None):
    """HTML (str) de la hoja de ruta imprimible A4. Puro: recibe el contrato de ruta y las fichas."""
    ruta = _dict(ruta)
    fecha = _fecha(ruta.get("fecha")) or _fecha(comun.hoy()) or datetime.date.today()
    por_id = {}
    for f in fichas or []:
        if isinstance(f, dict) and _s(f.get("id")):
            por_id[_s(f.get("id"))] = f
    indice = _exp.por_categoria(fichas)
    ctx = _ctx(negocio)
    origen = _dict(ruta.get("origen"))
    paradas = [p for p in _lista(ruta.get("paradas")) if isinstance(p, dict)]
    puntos = []
    for k, par in enumerate(paradas, 1):
        f = por_id.get(_s(par.get("id")), {})
        la, lo = _f(f.get("lat")), _f(f.get("lon"))
        if la is not None and lo is not None:
            puntos.append({"orden": int(_f(par.get("orden")) or k), "lat": la, "lon": lo,
                           "nombre": _s(f.get("nombre")) or _s(par.get("id"))})
    olat, olon = _f(origen.get("lat")), _f(origen.get("lon"))
    if olat is not None and olon is not None:
        mapa = svg_ruta({"nombre": _s(origen.get("nombre")), "lat": olat, "lon": olon}, puntos)
    else:
        mapa = '<p class="mut">El fichero de ruta no trae el origen: sin mapa.</p>'
    metodo = _s(ruta.get("metodo_tiempos"))
    metodo_txt = ("tiempos a pie calculados con el router de FOSSGIS (datos de OpenStreetMap)" if metodo == "fossgis"
                  else "tiempos estimados: 4,5 km/h con un factor de rodeo de 1,3 sobre la línea recta")
    apple = _lista(ruta.get("tramos_apple"))
    tarjetas = []
    for k, par in enumerate(paradas):
        f = por_id.get(_s(par.get("id")))
        tarjetas.append(_html_parada(int(_f(par.get("orden")) or (k + 1)), par, f, _s(apple[k]) if k < len(apple) else "", indice, ctx))
    tk, tm = _f(ruta.get("total_km")), _f(ruta.get("total_min"))
    return """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>Ruta del %(fecha)s</title><style>%(css)s</style></head>
<body><div class="hoja">
<h1>Ruta de visitas · %(fecha)s</h1>
<p class="mut">Salida: %(origen)s · %(n)d paradas · %(km)s km · %(min)s min andando · %(metodo)s.</p>
%(mapa)s
<div class="caja"><strong>Al entrar (15 segundos)</strong><ul>%(guion)s</ul></div>
<h2>Enlaces por tramo</h2>
<p class="mut">Sin códigos QR: los enlaces van escritos tal cual para teclearlos o pulsarlos en pantalla. En el móvil, Google Maps solo admite 3 paradas intermedias por enlace.</p>
<strong>Google Maps (solo para seguir la ruta)</strong>%(google)s
<strong>Apple Maps (un enlace por parada)</strong>%(apple)s
<h2>Paradas</h2>
%(paradas)s
</div></body></html>
""" % {"fecha": esc(fecha.isoformat()), "css": CSS_HOJAS, "origen": esc(_s(origen.get("nombre")) or "sin nombre"), "n": len(paradas),
       "km": esc(num_es(tk, 1)) if tk is not None else "?", "min": esc(str(int(round(tm)))) if tm is not None else "?",
       "metodo": esc(metodo_txt), "mapa": mapa, "guion": "".join("<li>%s</li>" % esc(x) for x in GUION_PUERTA),
       "google": _enlaces_tramos(ruta.get("tramos_google"), "Tramo", r"www\.google\.com/maps"),
       "apple": _enlaces_tramos(apple, "Parada", r"maps\.apple\.com"), "paradas": "".join(tarjetas)}


def render_ruta(ruta):
    """Hoja de ruta imprimible A4 (HTML) a partir del contrato de ruta. Devuelve la ruta del fichero
    leads/salida/ruta-AAAAMMDD.html. La llama geo.py."""
    if not isinstance(ruta, dict):
        raise ValueError("render_ruta espera el diccionario del fichero de ruta")
    fecha = re.sub(r"\D", "", _s(ruta.get("fecha")))[:8]
    if len(fecha) != 8:
        fecha = re.sub(r"\D", "", comun.hoy())[:8]
    try:
        fichas = comun.cargar_fichas()
    except Exception:
        fichas = []
    texto = render_ruta_html(ruta, fichas, leer_pipeline(), comun.leer_negocio())
    destino = escribir_texto(comun.ruta("salida", "ruta-%s.html" % fecha), texto)
    comun.anotar_intento("salidas", "ruta", "hit", n=len(_lista(ruta.get("paradas"))))
    return destino


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _salida(args, datos, texto):
    if getattr(args, "json", False):
        print(json.dumps(datos, ensure_ascii=False))
    else:
        print(texto)


def atribuciones_de_crudo():
    """Atribuciones distintas que traen los registros de leads/crudo/ (obligatorias al usar esos datos)."""
    vistas = []
    carpeta = comun.ruta("crudo")
    try:
        ficheros = sorted(pathlib.Path(carpeta).glob("*.jsonl"))
    except OSError:
        return vistas
    for fich in ficheros:
        try:
            for r in comun.leer_jsonl(fich):
                a = str(r.get("atribucion") or "").strip() if isinstance(r, dict) else ""
                if a and a not in vistas:
                    vistas.append(a)
        except (OSError, ValueError):
            continue
    return vistas


def cmd_tablero(args):
    fichas = comun.cargar_fichas()
    if not fichas:
        _salida(args, {"ok": False, "error": "no hay fichas"},
                "Todavía no hay fichas (leads/fichas.jsonl): busca con «cz buscar» y fusiona con «cz fusionar» antes de pedir el tablero.")
        return 2
    texto = render_tablero(fichas, leer_pipeline(), comun.leer_negocio(), atribuciones=atribuciones_de_crudo())
    try:
        destino = escribir_texto(comun.ruta("salida", "tablero.html"), texto)
    except OSError as e:
        _salida(args, {"ok": False, "error": str(e)}, "No pude escribir el tablero: %s" % e)
        return 2
    cob = cobertura(fichas)
    comun.anotar_intento("salidas", "tablero", "hit", n=len(fichas))
    _salida(args, {"ok": True, "ruta": str(destino), "fichas": len(fichas), "cobertura": {c: p for c, _, _, p in cob["campos"]}},
            "Tablero escrito en %s (%d fichas; con teléfono %d%%, con web %d%%). Ábrelo en el navegador." % (
                destino, len(fichas), dict((c, p) for c, _, _, p in cob["campos"])["telefono"], dict((c, p) for c, _, _, p in cob["campos"])["web"]))
    return 0


def generar_llamadas(fichas, pipe, exclusion, negocio, hoy, maximo=30):
    """(md, html, n, descartadas) sin escribir a disco."""
    tarjetas, descartadas = seleccionar_llamadas(fichas, pipe, exclusion, hoy, maximo, negocio)
    return (render_llamadas_md(tarjetas, descartadas, negocio, hoy), render_llamadas_html(tarjetas, descartadas, negocio, hoy),
            len(tarjetas), descartadas)


def cmd_llamadas(args):
    fichas = comun.cargar_fichas()
    if not fichas:
        _salida(args, {"ok": False, "error": "no hay fichas"}, "Todavía no hay fichas: no hay a quién llamar.")
        return 2
    hoy = _hoy()
    md, ht, n, descartadas = generar_llamadas(fichas, leer_pipeline(), leer_exclusion(), comun.leer_negocio(), hoy,
                                             getattr(args, "max", 30) or 30)
    if n == 0:
        motivo = "Ninguna ficha tiene «llamada» como canal recomendado (¿has pasado «cz canal»?)."
        if descartadas:
            motivo = "Había %d fichas con canal llamada, pero ninguna se puede llamar hoy (ver motivos con --json)." % len(descartadas)
        _salida(args, {"ok": False, "error": motivo, "descartadas": descartadas}, motivo)
        return 2
    base = "llamadas-%s" % hoy.isoformat()
    try:
        p_md = escribir_texto(comun.ruta("salida", base + ".md"), md)
        p_ht = escribir_texto(comun.ruta("salida", base + ".html"), ht)
    except OSError as e:
        _salida(args, {"ok": False, "error": str(e)}, "No pude escribir la hoja de llamadas: %s" % e)
        return 2
    comun.anotar_intento("salidas", "llamadas", "hit", n=n)
    _salida(args, {"ok": True, "md": str(p_md), "html": str(p_ht), "llamadas": n, "descartadas": descartadas},
            "Hoja de llamadas: %d llamadas en %s (imprimible: %s). Dejadas fuera: %d." % (n, p_md, p_ht, len(descartadas)))
    return 0


def cmd_ruta(args):
    fich = getattr(args, "fichero", None)
    if fich:
        p = pathlib.Path(fich).expanduser()
    else:
        cand = sorted(comun.ruta("salida").glob("ruta-*.json"))
        if not cand:
            _salida(args, {"ok": False, "error": "no hay fichero de ruta"}, "No hay ningún ruta-*.json: pide antes «cz ruta».")
            return 2
        p = cand[-1]
    try:
        ruta = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        _salida(args, {"ok": False, "error": str(e)}, "No pude leer %s: %s" % (p, e))
        return 2
    try:
        destino = render_ruta(ruta)
    except Exception as e:
        _salida(args, {"ok": False, "error": str(e)}, "No pude pintar la hoja de ruta: %s" % e)
        return 2
    _salida(args, {"ok": True, "ruta": str(destino)}, "Hoja de ruta escrita en %s." % destino)
    return 0


def _args_tablero(p):
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    p.set_defaults(func=cmd_tablero)


def _args_llamadas(p):
    p.add_argument("--max", type=int, default=30, help="llamadas como máximo (30)")
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    p.set_defaults(func=cmd_llamadas)


def _args_ruta(p):
    p.add_argument("fichero", nargs="?", default=None, help="fichero ruta-AAAAMMDD.json (por defecto, el más reciente)")
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    p.set_defaults(func=cmd_ruta)


def registrar(sub):
    """Órdenes de cz.py: tablero y llamadas (la orden «ruta» es de geo.py, que llama a render_ruta)."""
    descr = __doc__.split("Uso")[0].strip().replace("Qué hace\n", "").strip()
    for nombre, ayuda, f in (
            ("tablero", "escribe salida/tablero.html: cobertura, embudo, mapa y tabla de fichas", _args_tablero),
            ("llamadas", "hoja de llamadas imprimible (.md y .html), por puntuación y franja", _args_llamadas)):
        try:
            p = sub.add_parser(nombre, help=ayuda, description=descr, formatter_class=argparse.RawDescriptionHelpFormatter)
        except Exception:
            continue
        f(p)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="salidas.py", description="Tablero, hoja de llamadas y hoja de ruta de cazaleads.")
    sub = ap.add_subparsers(dest="orden", metavar="{tablero,llamadas,ruta}")
    registrar(sub)
    try:
        p = sub.add_parser("ruta", help="repinta la hoja de ruta desde un fichero ruta-*.json")
        _args_ruta(p)
    except Exception:
        pass
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 1
    if not getattr(args, "func", None):
        ap.print_help()
        return 1
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
