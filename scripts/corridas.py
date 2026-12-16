#!/usr/bin/env python3
"""cazaleads · corridas.py: corridas de búsqueda, historial y la única puerta para cambiar el estado de un lead.

Qué hace
    Una corrida es una tanda de búsqueda con nombre («dentistas Málaga centro»). Este módulo:
      - lleva leads/corridas.json (corridas, cuál está activa, qué búsquedas la formaron);
      - etiqueta cada ficha con las corridas en las que apareció (ficha["corridas"]);
      - guarda el historial en leads/eventos.jsonl (solo se añade);
      - resuelve «la de Gema Martínez», «la primera de la ruta» o un teléfono a una ficha concreta;
      - aplica cambios de estado (aplicar): TODO cambio de estado de un lead pasa por aquí. Reutiliza
        la lógica de pipeline.py (estados, toques, tres toques por ronda cambiando de canal, detección
        de bajas y negativas, bajas a exclusion.csv) y añade siempre el evento al historial;
      - calcula las cifras de seguimiento por corrida o de todas (resumen);
      - saca los seis números de una semana, listos para pegar en un formulario (resumen_semana, orden
        «semana»): contadores ofrecidos, contadores instalados, demos ofrecidas, demos hechas, reuniones
        del informe y clientes. Cuenta negocios distintos en el historial y dice de qué fechas son. Aparte
        da los contactados, las conversaciones con quien decide y las propuestas.
    No envía nada, no toca la red.

Uso
    python3 scripts/cz.py corrida nueva "dentistas Málaga centro"
    python3 scripts/cz.py corrida lista | usar ID | cerrar ID | resumen [ID] [--todas]
    python3 scripts/cz.py quien "gema martinez"
    python3 scripts/cz.py apuntar "gema martinez" --estado hable --nota "pide volver el jueves" --proxima jueves
    python3 scripts/cz.py apuntar --lote cambios.json      (o «-» por stdin)
    python3 scripts/cz.py deshacer "gema martinez"      (restaura la fila exacta de antes del último cambio)
    python3 scripts/cz.py historial [ID] [--corrida ID]
    python3 scripts/cz.py semana [--semana AAAA-MM-DD | --actual | --desde D --hasta H] [--corrida ID] [--sin-guardar]
    Todas aceptan --json.

    Un cambio (dict): {"id" | "buscar", "estado"?, "resultado"?, "nota"?, "proxima"?, "canal"?,
    "relacion_previa"?, "consentimiento"?, "baja"? (motivo), "decisor"? (true: hablaste con quien decide)}. «proxima» entiende AAAA-MM-DD y español
    llano (hoy, mañana, pasado mañana, el jueves, en 3 días, la semana que viene, el 3, el 3 de diciembre).
    «estado» entiende los de pipeline y frases llanas sin tildes: «no estaba», «hablé», «respondió»,
    «hablé con el dueño», «cita», «contador instalado», «informe entregado», «informe de centralita»,
    «propuesta», «ganado», «no interesa», «no contactar».

De qué ficha sale cada idea
    - contratos.md §9 (Seguimiento): ficheros, firmas y cifras; §8 decisión 8 (estados, 3 toques por ronda, EN_PAUSA, baja global).
    - pipeline.py: cambiar_estado, _marcar_no_contactar, _ejecutar_baja_ids, detectar_baja/negativa.
"""
import argparse
import datetime
import difflib
import html
import json
import pathlib
import re
import sys

_AQUI = pathlib.Path(__file__).resolve().parent
if str(_AQUI) not in sys.path:
    sys.path.insert(0, str(_AQUI))
import comun  # noqa: E402
import pipeline  # noqa: E402

# ---------------------------------------------------------------------------
# DATOS
# ---------------------------------------------------------------------------

TIPOS_EVENTO = ("alta", "estado", "toque", "nota", "cita", "baja", "deshecho")
ORIGENES = ("cli", "panel", "voz", "importado")

# Etapa del embudo que ha alcanzado un lead (el máximo de su historia). Todo lo posterior cuenta lo anterior.
ETAPA = {"PERDIDO": 1, "CONTACTADO": 1, "RESPONDIO": 2, "CITA": 3, "CONTADOR": 4, "INFORME": 5, "PROPUESTA": 6,
         "GANADO": 7}
# Resultado que marca una conversación con quien decide (el dueño, el gerente). Es uno de los seis números
# de la semana; también se marca con «decisor»: true en un cambio.
RESULTADO_DECISOR = "decisor"
# Los pasos del método que no son un estado: se apuntan como resultado de un toque y son tres de los seis
# números de la semana (contadores ofrecidos, demos ofrecidas y demos hechas).
RES_CONTADOR_OFRECIDO = "contador_ofrecido"
RES_DEMO_OFRECIDA = "demo_ofrecida"
RES_DEMO_HECHA = "demo_hecha"
# Resultados que se apuntan sin hacer retroceder al negocio si ya iba más avanzado.
RESULTADOS_DE_PASO = (RESULTADO_DECISOR, RES_CONTADOR_OFRECIDO, RES_DEMO_OFRECIDA, RES_DEMO_HECHA)
# Una demo es una reunión, no un intento de contacto: no gasta ninguno de los tres toques de la ronda.
RESULTADOS_SIN_TOQUE = (RES_DEMO_OFRECIDA, RES_DEMO_HECHA)
# Estados a los que no se llega sin haber hablado con quien decide (hay que firmar una hoja o cerrar algo).
ESTADOS_CON_DECISOR = ("CONTADOR", "INFORME", "PROPUESTA", "GANADO")
# Lo que cuenta como «negocio contactado» en una semana: un toque o un paso a cualquiera de estos estados.
ESTADOS_DE_CONTACTO = ("CONTACTADO", "RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA", "GANADO", "PERDIDO")

UMBRAL_SEGURO = 0.6          # por debajo, el mejor candidato no basta para tocar nada
MARGEN_DUDA = 0.08           # dos candidatos más cerca que esto entre sí: ambiguo

PARADAS_PALABRAS = {
    "primera": 1, "primero": 1, "segunda": 2, "segundo": 2, "tercera": 3, "tercero": 3, "cuarta": 4,
    "cuarto": 4, "quinta": 5, "quinto": 5, "sexta": 6, "sexto": 6, "septima": 7, "septimo": 7,
    "octava": 8, "octavo": 8, "novena": 9, "noveno": 9, "decima": 10, "decimo": 10,
}

# Estados dichos en llano (sin tildes, minúsculas) -> (estado, sin_cambio_de_estado, resultado_implicito)
ESTADOS_LLANOS = {
    "no estaba": ("CONTACTADO", True, "no_estaba"), "no estaban": ("CONTACTADO", True, "no_estaba"),
    "no_estaba": ("CONTACTADO", True, "no_estaba"), "estaba cerrado": ("CONTACTADO", True, "no_estaba"),
    "nuevo": ("NUEVO", False, ""),
    "contactado": ("CONTACTADO", False, ""), "hable": ("CONTACTADO", False, ""),
    "hablado": ("CONTACTADO", False, ""), "hable con": ("CONTACTADO", False, ""),
    "hable con el": ("CONTACTADO", False, ""), "hable con ella": ("CONTACTADO", False, ""),
    "contacte": ("CONTACTADO", False, ""), "visite": ("CONTACTADO", False, ""),
    "llame": ("CONTACTADO", False, ""), "toque": ("CONTACTADO", False, ""),
    "no contesto": ("CONTACTADO", False, "sin_respuesta"), "no cogio": ("CONTACTADO", False, "sin_respuesta"),
    "sin respuesta": ("CONTACTADO", False, "sin_respuesta"),
    "respondio": ("RESPONDIO", False, ""), "contesto": ("RESPONDIO", False, ""),
    "responde": ("RESPONDIO", False, ""), "interesado": ("RESPONDIO", False, "interesado"),
    "cita": ("CITA", False, ""), "quedamos": ("CITA", False, ""), "reunion": ("CITA", False, ""),
    # con quien decide: cuenta como conversación con el decisor; si el negocio ya iba más avanzado, no retrocede
    "hable con quien decide": ("RESPONDIO", False, "decisor"), "con quien decide": ("RESPONDIO", False, "decisor"),
    "hable con el dueno": ("RESPONDIO", False, "decisor"), "hable con la duena": ("RESPONDIO", False, "decisor"),
    "hable con el jefe": ("RESPONDIO", False, "decisor"), "hable con la jefa": ("RESPONDIO", False, "decisor"),
    "hable con el gerente": ("RESPONDIO", False, "decisor"), "hable con la gerente": ("RESPONDIO", False, "decisor"),
    "hable con el decisor": ("RESPONDIO", False, "decisor"), "decisor": ("RESPONDIO", False, "decisor"),
    "hable con recepcion": ("CONTACTADO", False, "filtro"), "hable con la recepcionista": ("CONTACTADO", False, "filtro"),
    "me atendio recepcion": ("CONTACTADO", False, "filtro"),
    # método del contador de llamadas perdidas
    "ofreci el contador": ("CONTACTADO", False, RES_CONTADOR_OFRECIDO),
    "le ofreci el contador": ("CONTACTADO", False, RES_CONTADOR_OFRECIDO),
    "he ofrecido el contador": ("CONTACTADO", False, RES_CONTADOR_OFRECIDO),
    "contador ofrecido": ("CONTACTADO", False, RES_CONTADOR_OFRECIDO),
    "ofreci la demo": ("RESPONDIO", False, RES_DEMO_OFRECIDA), "le ofreci la demo": ("RESPONDIO", False, RES_DEMO_OFRECIDA),
    "he ofrecido la demo": ("RESPONDIO", False, RES_DEMO_OFRECIDA), "demo ofrecida": ("RESPONDIO", False, RES_DEMO_OFRECIDA),
    "demo hecha": ("RESPONDIO", False, RES_DEMO_HECHA), "hice la demo": ("RESPONDIO", False, RES_DEMO_HECHA),
    "le hice la demo": ("RESPONDIO", False, RES_DEMO_HECHA), "he hecho la demo": ("RESPONDIO", False, RES_DEMO_HECHA),
    "le ensene la demo": ("RESPONDIO", False, RES_DEMO_HECHA),
    "contador": ("CONTADOR", False, "contador"), "contador instalado": ("CONTADOR", False, "contador"),
    "instale el contador": ("CONTADOR", False, "contador"), "he instalado el contador": ("CONTADOR", False, "contador"),
    "le puse el contador": ("CONTADOR", False, "contador"), "contador puesto": ("CONTADOR", False, "contador"),
    "informe": ("INFORME", False, "informe"), "informe entregado": ("INFORME", False, "informe"),
    "entregue el informe": ("INFORME", False, "informe"), "le lleve el informe": ("INFORME", False, "informe"),
    "reunion de informe": ("INFORME", False, "informe"), "informe de centralita": ("INFORME", False, "centralita"),
    "propuesta": ("PROPUESTA", False, ""), "presupuesto": ("PROPUESTA", False, ""),
    "ganado": ("GANADO", False, ""), "cliente": ("GANADO", False, ""), "vendido": ("GANADO", False, ""),
    "venta": ("GANADO", False, ""), "compro": ("GANADO", False, ""),
    "perdido": ("PERDIDO", False, ""), "no interesa": ("PERDIDO", False, "no_interesa"),
    "no le interesa": ("PERDIDO", False, "no_interesa"), "no interesado": ("PERDIDO", False, "no_interesa"),
    "no quiere": ("PERDIDO", False, "no_interesa"), "descartado": ("PERDIDO", False, ""),
    "ahora no": ("EN_PAUSA", False, "ahora_no"), "ahora no me interesa": ("EN_PAUSA", False, "ahora_no"),
    "mas adelante": ("EN_PAUSA", False, "ahora_no"), "vuelve mas adelante": ("EN_PAUSA", False, "ahora_no"),
    "en pausa": ("EN_PAUSA", False, ""), "pausa": ("EN_PAUSA", False, ""), "pausado": ("EN_PAUSA", False, ""),
    "no contactar": ("NO_CONTACTAR", False, ""), "baja": ("NO_CONTACTAR", False, ""),
    "no llamar": ("NO_CONTACTAR", False, ""), "no_contactar": ("NO_CONTACTAR", False, ""),
}

DIAS_SEMANA = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre")
NUMEROS = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
           "ocho": 8, "nueve": 9, "diez": 10, "quince": 15, "veinte": 20}
STOP = frozenset("de del la las el los lo y e en a al un una que con por mi su esa ese aquella es".split())

# ---------------------------------------------------------------------------
# Ficheros
# ---------------------------------------------------------------------------


def _hoy():
    return comun.hoy()


def _ruta_corridas():
    return comun.ruta("corridas.json")


def _ruta_eventos():
    return comun.ruta("eventos.jsonl")


def _plano(s):
    return re.sub(r"\s+", " ", comun.sin_tildes(str(s or "")).lower()).strip()


def _leer_corridas():
    """(datos, existia). Si el fichero está roto se trata como existente y vacío (no se pisa con una migración)."""
    p = _ruta_corridas()
    if not p.exists():
        return {"activa": "", "corridas": []}, False
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(d, dict):
            raise ValueError("no es un objeto")
    except (OSError, ValueError):
        return {"activa": "", "corridas": []}, True
    d.setdefault("activa", "")
    if not isinstance(d.get("corridas"), list):
        d["corridas"] = []
    return d, True


def _guardar_corridas(d):
    p = _ruta_corridas()
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _leer_eventos():
    return [e for e in comun.leer_jsonl(_ruta_eventos()) if isinstance(e, dict)]


def _evento(fila_pl, ficha, tipo, de, a, origen, canal="", resultado="", nota="", proxima="", corrida=None,
            antes_fila=None, decisor=False):
    e = {"ts": comun.ahora(), "id": (fila_pl or {}).get("id") or (ficha or {}).get("id", ""),
         "nombre": (fila_pl or {}).get("nombre") or (ficha or {}).get("nombre", ""),
         "corrida": corrida if corrida is not None else (fila_pl or {}).get("corrida", ""),
         "tipo": tipo, "de": de or "", "a": a or "", "canal": canal or "", "resultado": resultado or "",
         "nota": nota or "", "proxima": proxima or "", "origen": origen if origen in ORIGENES else "cli"}
    if decisor:                                               # se habló con quien decide
        e["decisor"] = True
    if antes_fila is not None:                                # foto exacta de la fila anterior, para deshacer
        e["antes_fila"] = antes_fila
    comun.anadir_jsonl(_ruta_eventos(), e)
    return e


def _id_corrida(nombre, existentes):
    palabras = re.findall(r"[a-z0-9]+", _plano(nombre))
    slug = "-".join(palabras)[:32].strip("-") or "corrida"
    base = "c-%s-%s" % (_hoy().replace("-", ""), slug)
    i, nuevo = 2, base
    while nuevo in existentes:
        nuevo = "%s-%d" % (base, i)
        i += 1
    return nuevo


def _corrida_nueva(datos, nombre, nota=""):
    c = {"id": _id_corrida(nombre, {x.get("id") for x in datos["corridas"]}), "nombre": str(nombre).strip(),
         "fecha": _hoy(), "nota": nota or "", "estado": "abierta", "busquedas": []}
    datos["corridas"].append(c)
    datos["activa"] = c["id"]
    return c


def asegurar():
    """Migración suave y idempotente. Devuelve lo que ha hecho: {"corrida_creada", "altas_importadas", "filas_etiquetadas"}.
    - Sin corridas.json y con fichas: crea «Primera corrida» con todas.
    - Filas de pipeline sin columna corrida: la rellena con la primera corrida de su ficha.
    - Filas de pipeline sin ningún evento: genera un evento «alta» con origen «importado»."""
    hecho = {"corrida_creada": "", "altas_importadas": 0, "filas_etiquetadas": 0}
    datos, existia = _leer_corridas()
    fichas = comun.cargar_fichas()
    if not existia and fichas:
        c = _corrida_nueva(datos, "Primera corrida", "Creada sola al activar el seguimiento: reúne las fichas que ya había.")
        _guardar_corridas(datos)
        for f in fichas:
            f["corridas"] = [c["id"]]
        comun.guardar_fichas(fichas)
        hecho["corrida_creada"] = c["id"]
    filas = pipeline._leer_pipeline()
    if not filas:
        return hecho
    idx = {f.get("id"): f for f in fichas if f.get("id")}
    cambiado = False
    for fila in filas:
        if not fila.get("corrida"):
            f = idx.get(fila.get("id")) or {}
            cs = f.get("corridas") or []
            fila["corrida"] = cs[0] if cs else (datos.get("activa") or "")
            if fila["corrida"]:
                cambiado = True
                hecho["filas_etiquetadas"] += 1
    if cambiado:
        pipeline._guardar_pipeline(filas)
    con_eventos = {e.get("id") for e in _leer_eventos()}
    for fila in filas:
        if fila.get("id") and fila["id"] not in con_eventos:
            _evento(fila, idx.get(fila["id"]), "alta", "", fila.get("estado") or "NUEVO", "importado",
                    canal=fila.get("canal", ""), nota="fila que ya estaba en el pipeline")
            con_eventos.add(fila["id"])
            hecho["altas_importadas"] += 1
    return hecho


# ---------------------------------------------------------------------------
# Corridas
# ---------------------------------------------------------------------------

def activa():
    """La corrida activa o None."""
    asegurar()
    datos, _ = _leer_corridas()
    return next((c for c in datos["corridas"] if c.get("id") == datos.get("activa") and c.get("estado") != "cerrada"), None)


def nueva(nombre, nota=""):
    """Crea una corrida y la deja activa."""
    asegurar()
    datos, _ = _leer_corridas()
    c = _corrida_nueva(datos, nombre, nota)
    _guardar_corridas(datos)
    return c


def lista():
    asegurar()
    datos, _ = _leer_corridas()
    return list(datos["corridas"])


def _buscar_corrida(datos, texto):
    t = _plano(texto)
    if not t:
        return None
    cs = datos["corridas"]
    for c in cs:
        if c.get("id") == str(texto).strip() or _plano(c.get("nombre")) == t:
            return c
    cand = [c for c in cs if t in _plano(c.get("id")) or t in _plano(c.get("nombre"))]
    return cand[0] if len(cand) == 1 else None


def usar(id_):
    """Deja activa una corrida (por id, nombre o trozo único). Si estaba cerrada, la reabre."""
    asegurar()
    datos, _ = _leer_corridas()
    c = _buscar_corrida(datos, id_)
    if not c:
        return None
    c["estado"] = "abierta"
    datos["activa"] = c["id"]
    _guardar_corridas(datos)
    return c


def cerrar(id_):
    asegurar()
    datos, _ = _leer_corridas()
    c = _buscar_corrida(datos, id_)
    if not c:
        return None
    c["estado"] = "cerrada"
    if datos.get("activa") == c["id"]:
        otras = [x for x in datos["corridas"] if x.get("estado") != "cerrada"]
        datos["activa"] = otras[-1]["id"] if otras else ""
    _guardar_corridas(datos)
    return c


def apuntar_busqueda(fuente, resumen, n):
    """Anota una búsqueda en la corrida activa (si no hay, crea una con el resumen como nombre)."""
    asegurar()
    datos, _ = _leer_corridas()
    c = next((x for x in datos["corridas"] if x.get("id") == datos.get("activa") and x.get("estado") != "cerrada"), None)
    if not c:
        c = _corrida_nueva(datos, str(resumen or fuente or "Corrida"))
    c.setdefault("busquedas", []).append({"fuente": str(fuente), "resumen": str(resumen or ""), "n": int(n or 0),
                                          "fecha": _hoy()})
    _guardar_corridas(datos)


def etiquetar_fichas(fichas, ids_fuente_nuevos=None):
    """Marca con la corrida activa las fichas de la lista (en el sitio): las que no tenían corrida y las que
    traen algún id_fuente de `ids_fuente_nuevos` («fuente/id»). Devuelve cuántas quedaron etiquetadas ahora.
    Sin corridas.json crea «Primera corrida». No guarda las fichas: lo hace quien llama (fusionar)."""
    datos, existia = _leer_corridas()
    c = next((x for x in datos["corridas"] if x.get("id") == datos.get("activa") and x.get("estado") != "cerrada"), None)
    if not c:
        c = _corrida_nueva(datos, "Primera corrida" if not datos["corridas"] else "Corrida " + _hoy(),
                           "Creada sola al fusionar." if not datos["corridas"] else "")
        _guardar_corridas(datos)
    nuevos = set(ids_fuente_nuevos or ())
    n = 0
    for f in fichas:
        if not isinstance(f, dict):
            continue
        cs = list(f.get("corridas") or [])
        ids = set(f.get("ids_fuente") or ())
        # con ids_fuente_nuevos (fusionar), una ficha sin registros de crudo (importada a mano) se deja tal cual
        toca = bool(nuevos & ids) or (not cs and (ids or ids_fuente_nuevos is None))
        if toca and c["id"] not in cs:
            cs.append(c["id"])
            f["corridas"] = cs
            n += 1
    return n


# ---------------------------------------------------------------------------
# Fechas en español
# ---------------------------------------------------------------------------

def _a_fecha(v):
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    try:
        return datetime.date.fromisoformat(str(v).strip()[:10])
    except (ValueError, TypeError):
        return None


def _fecha_valida(a, m, d):
    try:
        return datetime.date(a, m, d)
    except ValueError:
        return None


def _siguiente_dia_del_mes(ref, dia):
    a, m = ref.year, ref.month
    for _ in range(14):
        f = _fecha_valida(a, m, dia)
        if f and f >= ref:
            return f
        m += 1
        if m > 12:
            m, a = 1, a + 1
    return None


def parsear_fecha(texto, hoy=None):
    """AAAA-MM-DD a partir de una fecha o de español llano; None si no la entiende.
    `hoy` (fecha o AAAA-MM-DD) permite fijar el día de referencia."""
    ref = _a_fecha(hoy) or _a_fecha(_hoy()) or datetime.date.today()
    t = _plano(texto)
    if not t:
        return None
    t = re.sub(r"\b(por|de|en|esta|a) la (manana|tarde|noche)\b", " ", t)
    t = re.sub(r"\b(a|sobre) las \d{1,2}([:.]\d{2})?( ?h| horas)?\b", " ", t)
    t = re.sub(r"\ba primera hora\b", " ", t).strip()
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t)
    if m:
        f = _fecha_valida(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return f.isoformat() if f else None
    m = re.search(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", t)
    if m:
        a = int(m.group(3)) if m.group(3) else ref.year
        a = a + 2000 if a < 100 else a
        f = _fecha_valida(a, int(m.group(2)), int(m.group(1)))
        if f and not m.group(3) and f < ref:
            f = _fecha_valida(a + 1, int(m.group(2)), int(m.group(1)))
        return f.isoformat() if f else None
    if re.search(r"\bpasado manana\b", t):
        return (ref + datetime.timedelta(days=2)).isoformat()
    en_semana_que_viene = bool(re.search(r"\b(semana (que viene|proxima|siguiente)|proxima semana|siguiente semana)\b", t))
    dia = next((i for i, d in enumerate(DIAS_SEMANA) if re.search(r"\b%s\b" % d, t)), None)
    if dia is not None:
        if en_semana_que_viene:
            lunes = ref + datetime.timedelta(days=7 - ref.weekday())
            return (lunes + datetime.timedelta(days=dia)).isoformat()
        delta = (dia - ref.weekday()) % 7 or 7
        return (ref + datetime.timedelta(days=delta)).isoformat()
    if en_semana_que_viene:
        return (ref + datetime.timedelta(days=7 - ref.weekday())).isoformat()
    if re.search(r"\bmanana\b", t):
        return (ref + datetime.timedelta(days=1)).isoformat()
    if re.search(r"\bhoy\b", t):
        return ref.isoformat()
    m = re.search(r"\b(?:en|dentro de) (\d{1,3}|%s) (dia|dias|semana|semanas|mes|meses)\b" % "|".join(NUMEROS), t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUMEROS[m.group(1)]
        u = m.group(2)
        dias = n if u.startswith("dia") else (7 * n if u.startswith("semana") else 30 * n)
        return (ref + datetime.timedelta(days=dias)).isoformat()
    m = re.search(r"\b(\d{1,2}) (?:de )?(%s|setiembre)(?: (?:de )?(\d{4}))?\b" % "|".join(MESES), t)
    if m:
        mes = 9 if m.group(2) == "setiembre" else MESES.index(m.group(2)) + 1
        d = int(m.group(1))
        if m.group(3):
            f = _fecha_valida(int(m.group(3)), mes, d)
        else:
            f = _fecha_valida(ref.year, mes, d)
            if f and f < ref:
                f = _fecha_valida(ref.year + 1, mes, d)
        return f.isoformat() if f else None
    m = re.search(r"\b(?:el|dia) (\d{1,2})\b", t)
    if m:
        f = _siguiente_dia_del_mes(ref, int(m.group(1)))
        return f.isoformat() if f else None
    return None


# ---------------------------------------------------------------------------
# Resolver: de «la de Gema Martínez» a una ficha
# ---------------------------------------------------------------------------

def _tokens(s):
    return [t for t in re.findall(r"[a-z0-9]+", _plano(s)) if t not in STOP]


def _tokens_parecen(a, b):
    if a == b:
        return True
    if len(a) < 4 or len(b) < 4:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.84


def _cubre(token, conjunto):
    return token in conjunto or any(_tokens_parecen(token, x) for x in conjunto)


def _ultima_ruta():
    """Lista de ids de las paradas de la ruta más reciente (leads/salida/ruta-*.json), en orden. [] si no hay."""
    carpeta = comun.ruta("salida", "_").parent
    try:
        ficheros = sorted(carpeta.glob("ruta-*.json"), key=lambda p: (p.stat().st_mtime, p.name))
    except OSError:
        return []
    for p in reversed(ficheros):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        paradas = d.get("paradas") if isinstance(d, dict) else None
        if isinstance(paradas, list) and paradas:
            ordenadas = sorted(((int(x.get("orden") or i + 1), x.get("id")) for i, x in enumerate(paradas)
                                if isinstance(x, dict) and x.get("id")))
            return [i for _, i in ordenadas]
    return []


def _posicion_ruta(texto):
    """«la primera», «la 3», «parada 3», «la última de la ruta» -> 1, 3, 3, -1; None si no es una posición."""
    t = _plano(texto)
    t = re.sub(r"\b(de|en) (la|esta|mi|esa) (ruta|lista|tanda)\b|\bde hoy\b", " ", t)
    t = re.sub(r"^(la|el|lo|esa|ese|aquella)\s+", "", t).strip()
    t = re.sub(r"\bparada\b|\bnumero\b|\bnum\b|\bn\b|#|º", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if re.fullmatch(r"\d{1,3}", t):
        return int(t)
    if t in ("ultima", "ultimo"):
        return -1
    return PARADAS_PALABRAS.get(t)


def _datos_ficha(f):
    nombres = [f.get("nombre")] + list(f.get("alias") or []) + [f.get("razon_social")]
    nombres = [n for n in nombres if n]
    ntok = set()
    for n in nombres:
        ntok |= set(_tokens(n))
    atok = set(_tokens(" ".join(str(x) for x in (f.get("direccion"), f.get("municipio")) if x)))
    return nombres, ntok, atok


def _parecido(consulta, f):
    q = _tokens(consulta)
    if not q:
        return 0.0
    nombres, ntok, atok = _datos_ficha(f)
    cubierto = 0.0
    for tk in q:
        if _cubre(tk, ntok):
            cubierto += 1.0
        elif _cubre(tk, atok):
            cubierto += 0.9
    cover = cubierto / len(q)
    qs = " ".join(q)
    direccion = " ".join(sorted(atok))
    seq = max([difflib.SequenceMatcher(None, qs, c).ratio()
               for n in nombres for c in (" ".join(_tokens(n)), (" ".join(_tokens(n)) + " " + direccion).strip())] or [0.0])
    return round(0.7 * cover + 0.3 * seq, 3)


def _candidato(f, fila, parecido, posicion=None):
    c = {"id": f.get("id", ""), "nombre": f.get("nombre", ""),
         "direccion": ", ".join(x for x in (f.get("direccion"), f.get("municipio")) if x),
         "estado": (fila or {}).get("estado", ""), "parecido": round(float(parecido), 3),
         "telefono": f.get("telefono", "")}
    if posicion:
        c["posicion"] = posicion
    return c


def resolver(texto, corrida=None, limite=5):
    """Candidatos a ser el lead de `texto`, del más al menos parecido: [{"id","nombre","direccion","estado","parecido"}].
    Por id exacto, teléfono, posición de la última ruta («la primera», «parada 3») o parecido de nombre y
    dirección (sin tildes, difflib, tokens). Con parecido por nombre, prefiere las fichas de la última ruta y
    luego las de la corrida (la activa por defecto) cuando su mejor candidato no es peor que el global."""
    asegurar()
    t = str(texto or "").strip()
    if not t:
        return []
    fichas = comun.cargar_fichas()
    idx = {f.get("id"): f for f in fichas if f.get("id")}
    filas = {f.get("id"): f for f in pipeline._leer_pipeline() if f.get("id")}
    for i, fila in filas.items():                      # filas de pipeline sin ficha: solo se conoce el nombre
        idx.setdefault(i, {"id": i, "nombre": fila.get("nombre", "")})
    # 1. id exacto (o prefijo único de un id largo)
    if t in idx:
        return [_candidato(idx[t], filas.get(t), 1.0)]
    if t.lower().startswith("cz_") and len(t) >= 7:
        pref = [i for i in idx if i.startswith(t.lower())]
        if len(pref) == 1:
            return [_candidato(idx[pref[0]], filas.get(pref[0]), 1.0)]
    # 2. teléfono
    if re.fullmatch(r"[+\d][\d\s().\-]{7,}", t):
        tel = comun.norm_telefono(t)
        if tel:
            hit = [f for f in fichas if tel["e164"] == f.get("telefono") or tel["e164"] in (f.get("telefonos") or [])]
            if hit:
                return [_candidato(f, filas.get(f.get("id")), 1.0) for f in hit][:limite]
    # 3. posición en la última ruta
    pos = _posicion_ruta(t)
    ruta = _ultima_ruta()
    if pos is not None and ruta:
        k = len(ruta) if pos == -1 else pos
        if 1 <= k <= len(ruta) and ruta[k - 1] in idx:
            i = ruta[k - 1]
            return [_candidato(idx[i], filas.get(i), 1.0, posicion=k)]
        return []
    # 4. parecido de nombre y dirección
    puntuadas = [(_parecido(t, f), f) for f in idx.values()]
    puntuadas = [(p, f) for p, f in puntuadas if p >= 0.3]
    if not puntuadas:
        return []
    mejor_global = max(p for p, _ in puntuadas)
    c_id = corrida or (activa() or {}).get("id")
    en_corrida = {f.get("id") for f in fichas if c_id and c_id in (f.get("corridas") or [])}
    for ambito in (set(ruta), en_corrida):
        sub = [(p, f) for p, f in puntuadas if f.get("id") in ambito]
        if sub and max(p for p, _ in sub) >= UMBRAL_SEGURO and max(p for p, _ in sub) >= mejor_global - 0.05:
            puntuadas = sub
            break
    pos_ruta = {i: k + 1 for k, i in enumerate(ruta)}
    puntuadas.sort(key=lambda x: (-x[0], 0 if x[1].get("id") in pos_ruta else 1, x[1].get("nombre", "")))
    return [_candidato(f, filas.get(f.get("id")), p, pos_ruta.get(f.get("id"))) for p, f in puntuadas[:max(1, int(limite))]]


def _es_ambiguo(cands):
    """Sin candidatos, el mejor por debajo de 0,6 o dos a menos de 0,08 entre sí."""
    if not cands:
        return True
    if cands[0]["parecido"] < UMBRAL_SEGURO:
        return True
    return len(cands) > 1 and cands[0]["parecido"] - cands[1]["parecido"] < MARGEN_DUDA


# ---------------------------------------------------------------------------
# aplicar: la única puerta
# ---------------------------------------------------------------------------

def normalizar_estado(texto):
    """(ESTADO, sin_cambio_de_estado, resultado_implicito) o None. Acepta los estados de pipeline y frases llanas."""
    t = _plano(texto)
    if not t:
        return None
    t = t.strip(" .,;:!¡?¿«»\"'")
    if t in ESTADOS_LLANOS:
        return ESTADOS_LLANOS[t]
    e = pipeline._norm_estado(texto)
    return (e, False, "") if e else None


def _foto(fila):
    if not fila:
        return {"estado": "", "canal": "", "proxima_accion": "", "fecha_proxima": "", "toques": 0, "resultado": "",
                "en_pipeline": False}
    try:
        toques = int(fila.get("toques") or 0)
    except (TypeError, ValueError):
        toques = 0
    return {"estado": fila.get("estado", ""), "canal": fila.get("canal", ""),
            "proxima_accion": fila.get("proxima_accion", ""), "fecha_proxima": fila.get("fecha_proxima", ""),
            "toques": toques, "resultado": fila.get("resultado", ""), "en_pipeline": True}


def _fallo(motivo, antes=None, nombre="", id_="", candidatos=None):
    a = antes if antes is not None else _foto(None)
    return {"ok": False, "id": id_, "nombre": nombre, "antes": a, "despues": dict(a), "motivo": motivo,
            "candidatos": candidatos or []}


def _alta_fila(ficha, hoy, datos_corridas):
    fila = {c: "" for c in pipeline.COLUMNAS}
    canal = pipeline._norm_canal(ficha.get("canal")) or ""
    cs = ficha.get("corridas") or []
    fila.update({"corrida": cs[0] if cs else (datos_corridas.get("activa") or ""), "id": ficha.get("id", ""),
                 "nombre": ficha.get("nombre", ""), "estado": "NUEVO", "canal": canal, "toques": "0",
                 "proxima_accion": pipeline.texto_accion(canal, ficha) if canal else "",
                 "notas": "[%s] Alta al apuntar un cambio" % hoy})
    return fila


def aplicar(cambio, origen="cli"):
    """Aplica un cambio a un lead. Devuelve {"ok","id","nombre","antes","despues","motivo","candidatos", ...}.
    Con «buscar» ambiguo no toca nada y devuelve los candidatos. Nunca lanza excepciones."""
    try:
        return _aplicar(dict(cambio or {}), origen)
    except Exception as e:                                    # un cambio malo no tumba un lote
        return _fallo("No he podido aplicar el cambio: %s: %s" % (type(e).__name__, e))


def _aplicar(cambio, origen):
    asegurar()
    hoy = _hoy()
    fichas = comun.cargar_fichas()
    idx_f = {f.get("id"): f for f in fichas if f.get("id")}
    filas = pipeline._leer_pipeline()
    idx_p = {f.get("id"): f for f in filas if f.get("id")}
    # --- quién es
    if cambio.get("id"):
        i, motivo = pipeline._resolver_id(cambio["id"], filas, fichas)
        if not i:
            return _fallo(motivo)
    elif cambio.get("buscar"):
        cands = resolver(cambio["buscar"], cambio.get("corrida"))
        if _es_ambiguo(cands):
            if not cands:
                return _fallo("No encuentro ningún negocio que se parezca a «%s». No he tocado nada." % cambio["buscar"])
            nombres = "; ".join("%s (%s, %d %%)" % (c["nombre"], c["id"], round(100 * c["parecido"])) for c in cands[:3])
            return _fallo("No sé cuál es «%s» y no he tocado nada. Candidatos: %s. Dame el id o el teléfono."
                          % (cambio["buscar"], nombres), candidatos=cands)
        i = cands[0]["id"]
    else:
        return _fallo("Falta saber a quién: pon «id» o «buscar».")
    ficha = idx_f.get(i)
    fila = idx_p.get(i)
    if not fila and not ficha:
        return _fallo("No encuentro el id «%s» ni en el pipeline ni en las fichas." % i)
    nombre = (fila or ficha or {}).get("nombre", "")
    antes = _foto(fila)
    datos_c, _ = _leer_corridas()
    # --- qué se pide (se valida todo antes de tocar nada)
    nota = str(cambio.get("nota") or "").strip()
    resultado = str(cambio.get("resultado") or "").strip()
    canal = cambio.get("canal") or None
    baja = cambio.get("baja")
    pide_estado = cambio.get("estado")
    est, sin_cambio, res_implicito = None, False, ""
    if pide_estado:
        ne = normalizar_estado(pide_estado)
        if not ne:
            return _fallo("Estado desconocido «%s». Estados: %s." % (pide_estado, ", ".join(pipeline.ESTADOS)),
                          antes, nombre, i)
        est, sin_cambio, res_implicito = ne
    frase_baja_nota = pipeline.detectar_baja("%s. %s" % (nota, resultado))
    if baja and est != "NO_CONTACTAR":
        est = "NO_CONTACTAR"
    elif not est and frase_baja_nota:
        est = "NO_CONTACTAR"
    if est and est != "NO_CONTACTAR" and not resultado:
        resultado = res_implicito
    con_decisor = bool(cambio.get("decisor")) or _plano(resultado) == RESULTADO_DECISOR
    if res_implicito in RESULTADOS_DE_PASO and _etapa_de((fila or {}).get("estado")) >= ETAPA.get(est, 99):
        sin_cambio = True                                     # ya iba más avanzado: se apunta el paso, no retrocede
    sin_toque = bool(cambio.get("sin_toque")) or resultado in RESULTADOS_SIN_TOQUE
    if con_decisor and not est and (fila or {}).get("estado") in (None, "", "NUEVO", "CONTACTADO"):
        est, sin_cambio = "RESPONDIO", False                  # hablar con quien decide ya es una respuesta
    proxima_txt = str(cambio.get("proxima") or "").strip()
    proxima = parsear_fecha(proxima_txt, hoy) if proxima_txt else None
    if proxima_txt and not proxima and not est:
        if not nota:
            return _fallo("No entiendo la fecha «%s»." % proxima_txt, antes, nombre, i)
    if not est and not nota and not proxima and not cambio.get("relacion_previa") and not cambio.get("consentimiento") \
            and not con_decisor:
        return _fallo("No hay nada que cambiar: falta «estado», «nota» o «proxima».", antes, nombre, i)
    # --- bloqueos: lo de la lista de exclusión no se reabre
    ex = pipeline._indice_exclusion(pipeline._leer_exclusion())
    bloqueado = (fila or {}).get("estado") == "NO_CONTACTAR" or (ficha or {}).get("no_contactar") \
        or (ficha is not None and pipeline._ficha_excluida(ficha, ex))
    if bloqueado and est and est != "NO_CONTACTAR":
        return _fallo("%s está en NO_CONTACTAR (no se le contacta, decisión 8) y no lo reabro por aquí. "
                      "Si de verdad hay que reabrirlo, quita su entrada de exclusion.csv a mano." % nombre,
                      antes, nombre, i)
    if sin_cambio and (fila or {}).get("estado") in pipeline.ESTADOS_CERRADOS:
        return _fallo("%s ya está cerrado (%s): no apunto otro toque." % (nombre, fila["estado"]), antes, nombre, i)
    # --- alta si faltaba
    eventos = []
    if not fila:
        fila = _alta_fila(ficha, hoy, datos_c)
        filas.append(fila)
        idx_p[i] = fila
        eventos.append(_evento(fila, ficha, "alta", "", "NUEVO", origen, canal=fila["canal"],
                               nota="alta al apuntar un cambio"))
    antes_fila = dict(fila)                                   # foto exacta antes de este cambio (para deshacer)
    rp = cambio.get("relacion_previa")
    if rp not in (None, ""):
        fila["relacion_previa"] = "si" if (rp is True or pipeline._verdad(rp)) else ""
    if cambio.get("consentimiento") not in (None, "", False):
        c = cambio["consentimiento"]
        fila["consentimiento"] = ",".join(str(x) for x in c) if isinstance(c, (list, tuple, set)) else str(c)
    de = fila.get("estado") or "NUEVO"
    r = {"estado": de, "toque": False, "toques": int(fila.get("toques") or 0), "propuesta": None, "avisos": [],
         "baja": ""}
    lineas_baja, n_ex, tipo = [], 0, "nota"
    fecha_para_estado = proxima or (proxima_txt or None)
    if est:
        if sin_cambio:                                        # «no estaba»: toque sin cambio de estado
            if de in ("NUEVO", "CONTACTADO", "EN_PAUSA"):
                r = pipeline.cambiar_estado(fila, "CONTACTADO", ficha, hoy, nota, resultado or "no_estaba", canal,
                                            cambio.get("accion"), fecha_para_estado, sin_toque)
                if r["estado"] != "EN_PAUSA":          # el tercer toque sin respuesta sí pausa; si no, se queda como estaba
                    fila["estado"] = de if de != "EN_PAUSA" else "CONTACTADO"
                    r["estado"] = fila["estado"]
            else:                                             # ya avanzado: suma el toque y deja el estado
                toques = int(fila.get("toques") or 0)
                if toques < pipeline.MAX_TOQUES and not sin_toque:
                    toques += 1
                    fila["toques"] = str(toques)
                    r["toque"] = True
                    pipeline._anadir_nota(fila, nota, hoy, pipeline._norm_canal(canal) or pipeline._norm_canal(fila.get("canal")) or "contacto", toques,
                                          pipeline._ronda_de(fila.get("notas")))
                else:
                    pipeline._anadir_nota(fila, nota, hoy)
                fila["ultimo_contacto"] = hoy
                fila["resultado"] = resultado or "no_estaba"
                if proxima:
                    fila["fecha_proxima"] = proxima
                r.update({"estado": de, "toques": toques})
            tipo = "toque" if r["toque"] else "nota"
        else:
            r = pipeline.cambiar_estado(fila, est, ficha, hoy, nota, resultado, canal, cambio.get("accion"),
                                        fecha_para_estado, sin_toque)
            if r["toque"]:
                tipo = "toque"
            elif r["estado"] == "NO_CONTACTAR":
                tipo = "baja"
            elif r["estado"] == "CITA":
                tipo = "cita"
            else:
                tipo = "estado"
        if r["baja"] or r["estado"] == "NO_CONTACTAR":
            if isinstance(baja, str) and baja.strip():
                motivo_baja = baja.strip()
            elif r["baja"]:
                motivo_baja = ("frase de baja: «%s»" % r["baja"]) if pide_estado else \
                    ("frase de baja en una nota: «%s»" % r["baja"])
            else:
                motivo_baja = "marcado a mano como NO_CONTACTAR"
            lineas_baja = pipeline._ejecutar_baja_ids([i], motivo_baja, hoy, filas, fichas)
            tipo = "baja"
    else:                                                     # solo nota y/o fecha
        if nota:
            pipeline._anadir_nota(fila, nota, hoy)
        if proxima:
            fila["fecha_proxima"] = proxima
        if proxima_txt and not proxima:
            r["avisos"].append("No entiendo la fecha «%s»; no la apunto." % proxima_txt)
        if nota and pipeline.detectar_negativa(nota):
            r["avisos"].append("Parece una negativa («%s»). Si lo es: apúntalo como «no interesa»."
                               % pipeline.detectar_negativa(nota))
    pipeline._guardar_pipeline(filas)
    despues = _foto(fila)
    ev = _evento(fila, ficha, tipo, de, fila.get("estado", ""), origen, canal=pipeline._norm_canal(canal) or fila.get("canal", ""),
                 resultado=fila.get("resultado", "") if (resultado or est) else "", nota=nota,
                 proxima=proxima or fila.get("fecha_proxima", ""), antes_fila=antes_fila,
                 decisor=con_decisor and tipo != "baja")
    eventos.append(ev)
    sale_en = []
    if tipo == "baja":
        sale_en = _salidas_con(i, fila.get("nombre", nombre))
        if sale_en:
            r["avisos"].append(_linea_sale_en(sale_en))
    return {"ok": True, "id": i, "nombre": fila.get("nombre", nombre), "antes": antes, "despues": despues,
            "motivo": "", "candidatos": [], "tipo": tipo, "estado": r["estado"], "toque": r["toque"],
            "toques": r["toques"], "propuesta": r["propuesta"], "avisos": r["avisos"], "baja": r["baja"],
            "lineas_baja": lineas_baja, "fila": fila, "eventos": eventos, "sale_en": sale_en}


def _salidas_con(id_, nombre):
    """Ficheros de leads/salida (y borradores/) que contienen ese id o nombre. Solo lee."""
    d = comun.ruta("salida")
    if not d.is_dir():
        return []
    claves = [x for x in (str(id_ or ""), str(nombre or "").strip()) if x]
    claves += [html.escape(c) for c in claves if html.escape(c) != c]
    claves = [c.lower() for c in claves]
    out = []
    for p in sorted(list(d.glob("*")) + list((d / "borradores").glob("*.md"))):
        if not p.is_file() or p.suffix.lower() not in (".json", ".html", ".md", ".csv"):
            continue
        try:
            t = p.read_text(encoding="utf-8", errors="replace").lower()
        except OSError:
            continue
        if any(c in t for c in claves):
            out.append(p.name)
    return out


def _linea_sale_en(nombres):
    """«Sale aún en: ruta-20261122, 3 exports. Vuelve a generarlos o ejecuta cz check --arreglar»."""
    grupos = {}
    for n in nombres:
        grupos.setdefault(n.split("-")[0].split(".")[0], set()).add(n.rsplit(".", 1)[0])
    plural = {"ruta": "rutas", "export": "exports", "borrador": "borradores"}
    partes = []
    for k, stems in grupos.items():
        if len(stems) == 1:
            partes.append(next(iter(stems)))
        else:
            partes.append("%d %s" % (len(stems), plural.get(k, k)))
    return "Sale aún en: %s. Vuelve a generarlos o ejecuta cz check --arreglar" % ", ".join(partes)


def _pila_cambios(eventos):
    """Por lead, los cambios no deshechos en orden. Un «deshecho» quita el último. Devuelve (pilas, deshechos)
    donde deshechos es el conjunto de id(evento) que ya no valen."""
    pilas, fuera = {}, set()
    for e in eventos:
        t, i = e.get("tipo"), e.get("id")
        if t == "alta":
            continue
        if t == "deshecho":
            fuera.add(id(e))
            if pilas.get(i):
                fuera.add(id(pilas[i].pop()))
        else:
            pilas.setdefault(i, []).append(e)
    return pilas, fuera


def deshacer(id_, origen="cli"):
    """Deshace de verdad el último cambio no deshecho de un lead: restaura la fila de pipeline exacta de antes
    (estado, toques, canal, próxima acción...) y añade un evento «deshecho» (el historial no se borra).
    Una baja no se deshace. Devuelve {"ok","id","nombre","antes","despues","motivo", ...}. Nunca lanza."""
    try:
        return _deshacer(str(id_ or "").strip(), origen)
    except Exception as e:
        return _fallo("No he podido deshacerlo: %s: %s" % (type(e).__name__, e))


def _deshacer(i, origen):
    asegurar()
    filas = pipeline._leer_pipeline()
    fila = next((f for f in filas if f.get("id") == i), None)
    if not fila:
        return _fallo("No encuentro ese negocio en el seguimiento, así que no hay nada que deshacer.", id_=i)
    nombre, antes = fila.get("nombre", ""), _foto(fila)
    pilas, _ = _pila_cambios(_leer_eventos())
    pila = pilas.get(i) or []
    if fila.get("estado") == "NO_CONTACTAR" or (pila and pila[-1].get("tipo") == "baja"):
        return _fallo("%s está dado de baja (no contactar): una baja no se deshace desde aquí. Si fue un error, "
                      "quita su entrada de exclusion.csv a mano." % nombre, antes, nombre, i)
    if not pila:
        return _fallo("No hay ningún cambio de %s que deshacer." % nombre, antes, nombre, i)
    ev = pila[-1]
    foto = ev.get("antes_fila")
    if not isinstance(foto, dict):
        return _fallo("El último cambio de %s es anterior a esta función y no guardó cómo estaba; no puedo "
                      "restaurarlo exacto." % nombre, antes, nombre, i)
    nueva = {c: str(foto.get(c, "") if foto.get(c) is not None else "") for c in pipeline.COLUMNAS}
    de = fila.get("estado", "")
    filas[filas.index(fila)] = nueva
    pipeline._guardar_pipeline(filas)
    _evento(nueva, None, "deshecho", de, nueva.get("estado", ""), origen, canal=nueva.get("canal", ""),
            nota="deshace el %s del %s" % (ev.get("tipo"), str(ev.get("ts", "")).replace("T", " ")[:16]))
    return {"ok": True, "id": i, "nombre": nombre, "antes": antes, "despues": _foto(nueva), "motivo": "",
            "candidatos": [], "tipo": "deshecho", "estado": nueva.get("estado", ""), "toque": False,
            "toques": int(nueva.get("toques") or 0), "propuesta": None, "avisos": [], "baja": "",
            "lineas_baja": [], "fila": nueva, "eventos": []}


def registrar_altas(filas_nuevas, fichas, origen="cli"):
    """Para «pipeline alta»: rellena la columna corrida de las filas nuevas (en el sitio) y apunta su evento «alta»."""
    asegurar()
    datos, _ = _leer_corridas()
    idx = {f.get("id"): f for f in fichas if f.get("id")}
    for fila in filas_nuevas:
        f = idx.get(fila.get("id")) or {}
        cs = f.get("corridas") or []
        fila["corrida"] = cs[0] if cs else (datos.get("activa") or "")
        _evento(fila, f, "alta", "", fila.get("estado") or "NUEVO", origen, canal=fila.get("canal", ""),
                nota="alta con puntuación" if f.get("puntuacion") is not None else "alta")
    return len(filas_nuevas)


# ---------------------------------------------------------------------------
# resumen e historial
# ---------------------------------------------------------------------------

def _etapa_de(estado):
    return ETAPA.get(estado, 0)


def _tasa(a, b):
    return round(a / b, 4) if b else 0


def resumen(corrida=None):
    """Cifras de una corrida (id) o de todas (None). Tasas como fracción 0-1: contacto = contactados/en_pipeline,
    respuesta = respondieron/contactados, cita = citas/contactados, ganado = ganados/contactados."""
    asegurar()
    datos, _ = _leer_corridas()
    c = _buscar_corrida(datos, corrida) if corrida else None
    cid = c["id"] if c else None
    fichas = comun.cargar_fichas()
    filas = pipeline._leer_pipeline()
    eventos = _leer_eventos()
    _, fuera = _pila_cambios(eventos)
    eventos_v = [e for e in eventos if id(e) not in fuera]   # sin lo deshecho
    if cid:
        f_ids = {f.get("id") for f in fichas if cid in (f.get("corridas") or [])}
        ids = f_ids | {r.get("id") for r in filas if r.get("corrida") == cid}
    else:
        f_ids = {f.get("id") for f in fichas}
        ids = f_ids | {r.get("id") for r in filas}
    ids.discard(None)
    ids.discard("")
    idx_f = {f.get("id"): f for f in fichas if f.get("id")}
    rows = [r for r in filas if r.get("id") in ids]
    por_estado = {}
    for r in rows:
        por_estado[r["estado"]] = por_estado.get(r["estado"], 0) + 1
    # etapa máxima alcanzada y canal del primer toque, por lead
    etapa, canal_de = {}, {}
    for e in sorted(eventos_v, key=lambda x: str(x.get("ts"))):
        i = e.get("id")
        if i not in ids:
            continue
        etapa[i] = max(etapa.get(i, 0), _etapa_de(e.get("a")))
        if e.get("tipo") == "toque" and e.get("canal") and i not in canal_de:
            canal_de[i] = e["canal"]
    contactados = respondieron = citas = propuestas = ganados = 0
    con_contador = {e.get("id") for e in eventos_v if e.get("a") == "CONTADOR"} | {r["id"] for r in rows if r.get("estado") == "CONTADOR"}
    con_informe = {e.get("id") for e in eventos_v if e.get("a") == "INFORME"} | {r["id"] for r in rows if r.get("estado") == "INFORME"}
    con_decisor = {e.get("id") for e in eventos_v if e.get("decisor") or e.get("a") in ESTADOS_CON_DECISOR}
    por_canal, por_fuente = {}, {}
    toques = 0
    for r in rows:
        i = r["id"]
        t = int(r.get("toques") or 0)
        toques += t
        e = max(etapa.get(i, 0), _etapa_de(r.get("estado")))
        cont = t >= 1 or e >= 1
        contactados += cont
        respondieron += e >= 2
        citas += e >= 3
        propuestas += e >= ETAPA["PROPUESTA"]
        ganados += e >= ETAPA["GANADO"]
        if cont:
            cn = canal_de.get(i) or r.get("canal") or "sin canal"
            d = por_canal.setdefault(cn, {"contactados": 0, "citas": 0, "ganados": 0})
            d["contactados"] += 1
            d["citas"] += e >= 3
            d["ganados"] += e >= ETAPA["GANADO"]
        for fu in ((idx_f.get(i) or {}).get("fuentes") or []):
            d = por_fuente.setdefault(fu, {"leads": 0, "citas": 0, "ganados": 0})
            d["citas"] += e >= 3
            d["ganados"] += e >= ETAPA["GANADO"]
    for i in ids:
        for fu in ((idx_f.get(i) or {}).get("fuentes") or []):
            por_fuente.setdefault(fu, {"leads": 0, "citas": 0, "ganados": 0})["leads"] += 1
    h = pipeline._fecha(_hoy())
    n_hoy = n_atr = 0
    for r in rows:
        d = pipeline._fecha(r.get("fecha_proxima"))
        if r.get("estado") in pipeline.ESTADOS_ACTIVOS + (pipeline.ESTADO_PAUSA,) and d:
            n_hoy += d == h
            n_atr += d < h
    ult = max([str(e.get("ts")) for e in eventos if e.get("id") in ids] or [""])
    return {
        "corrida": cid or "todas", "nombre": c["nombre"] if c else "Todas las corridas",
        "leads": len(ids), "con_telefono": sum(1 for i in ids if (idx_f.get(i) or {}).get("telefono")),
        "en_pipeline": len(rows), "por_estado": por_estado, "contactados": contactados,
        "respondieron": respondieron, "citas": citas, "propuestas": propuestas, "ganados": ganados,
        "con_decisor": len(con_decisor & ids), "contadores": len(con_contador & ids), "informes": len(con_informe & ids),
        "perdidos": por_estado.get("PERDIDO", 0), "no_contactar": por_estado.get("NO_CONTACTAR", 0),
        "toques": toques, "toques_medios": round(toques / contactados, 2) if contactados else 0,
        "tasa_contacto": _tasa(contactados, len(rows)), "tasa_respuesta": _tasa(respondieron, contactados),
        "tasa_cita": _tasa(citas, contactados), "tasa_ganado": _tasa(ganados, contactados),
        "por_canal": por_canal, "por_fuente": por_fuente, "hoy": n_hoy, "atrasadas": n_atr, "ultimo_evento": ult,
    }


def historial(id_=None, corrida=None, limite=200):
    """Eventos, de lo último a lo primero. Filtra por id de lead y/o por corrida."""
    asegurar()
    datos, _ = _leer_corridas()
    c = _buscar_corrida(datos, corrida) if corrida else None
    ev = _leer_eventos()
    if id_:
        ev = [e for e in ev if e.get("id") == id_]
    if corrida:
        cid = c["id"] if c else str(corrida)
        ev = [e for e in ev if e.get("corrida") == cid]
    ev.reverse()
    return ev[:max(0, int(limite))]


# ---------------------------------------------------------------------------
# resumen de la semana: los seis números del resumen semanal
# ---------------------------------------------------------------------------

# Los seis del método, en su orden: son los que se pegan donde lleves el seguimiento.
NUMEROS_SEMANA = (("ofrecidos", "Contadores ofrecidos"), ("contadores", "Contadores instalados"),
                  ("demos_ofrecidas", "Demos ofrecidas"), ("demos_hechas", "Demos hechas"),
                  ("informes", "Reuniones del informe"), ("clientes", "Clientes"))
# Lo que se sigue contando aparte, para quien quiera mirarlo: no va al formulario.
OTROS_SEMANA = (("contactados", "Negocios contactados"), ("decisor", "Conversaciones con quien decide"),
                ("propuestas", "Propuestas"))


def semana_de(fecha=None, actual=False, hoy=None):
    """(lunes, domingo) como fechas. Sin fecha: la última semana COMPLETA (la que se cuenta el lunes);
    con actual=True, la semana en curso; con fecha (AAAA-MM-DD o date), la semana que la contiene."""
    h = pipeline._fecha(hoy or _hoy()) or datetime.date.today()
    if fecha:
        d = fecha if isinstance(fecha, datetime.date) else pipeline._fecha(fecha)
        if not d:
            return None
    else:
        d = h if actual else h - datetime.timedelta(days=7)
    lunes = d - datetime.timedelta(days=d.weekday())
    return lunes, lunes + datetime.timedelta(days=6)


def _contar_semana(eventos, ids, desde, hasta, antes_con_contador):
    """Los seis números (y los tres de aparte) de los eventos (ya sin lo deshecho) de [desde, hasta] para los
    leads de `ids`. -> {clave: conjunto de ids}, más «centralita» (informes sin contador previo).
    Un contador instalado cuenta como ofrecido si no se había apuntado la oferta antes, y una demo hecha como
    ofrecida: así ningún paso sale mayor que el anterior solo porque no se apuntó."""
    c = {k: set() for k, _ in NUMEROS_SEMANA + OTROS_SEMANA}
    c["centralita"] = set()
    con_contador = set(antes_con_contador)
    ofrecido, con_demo = set(antes_con_contador), set()
    for e in sorted(eventos, key=lambda x: str(x.get("ts"))):
        i, d = e.get("id"), str(e.get("ts") or "")[:10]
        if i not in ids or not d or d > hasta:
            continue
        a, de, tipo = e.get("a"), e.get("de"), e.get("tipo")
        res = str(e.get("resultado") or "")
        dentro = d >= desde
        entra = a != de
        if dentro and tipo != "baja":
            if res == RES_CONTADOR_OFRECIDO or (entra and a == "CONTADOR" and i not in ofrecido):
                c["ofrecidos"].add(i)
            if res == RES_DEMO_OFRECIDA or (res == RES_DEMO_HECHA and i not in con_demo):
                c["demos_ofrecidas"].add(i)
            if res == RES_DEMO_HECHA:
                c["demos_hechas"].add(i)
        if dentro:
            if tipo == "toque" or (tipo in ("estado", "cita") and entra and a in ESTADOS_DE_CONTACTO):
                c["contactados"].add(i)
            if tipo != "baja" and (e.get("decisor") or (entra and a in ESTADOS_CON_DECISOR)):
                c["decisor"].add(i)
            if entra and a == "CONTADOR":
                c["contadores"].add(i)
            if entra and a == "INFORME":
                c["informes"].add(i)
                if i not in con_contador:                     # informe sin contador: salió de su centralita
                    c["contadores"].add(i)
                    c["centralita"].add(i)
                    if i not in ofrecido:
                        c["ofrecidos"].add(i)
            if entra and a == "PROPUESTA":
                c["propuestas"].add(i)
            if entra and a == "GANADO":
                c["clientes"].add(i)
        if a == "CONTADOR":
            con_contador.add(i)
        if tipo != "baja":
            if res == RES_CONTADOR_OFRECIDO or a in ("CONTADOR", "INFORME"):
                ofrecido.add(i)
            if res in (RES_DEMO_OFRECIDA, RES_DEMO_HECHA):
                con_demo.add(i)
    return c


def resumen_semana(desde=None, hasta=None, corrida=None, hoy=None):
    """Los seis números de una semana (o de cualquier tramo de fechas), contados en el historial.
    desde/hasta: AAAA-MM-DD; sin ellos, la última semana completa (de lunes a domingo). corrida=None => todas.
    Cuenta negocios distintos, no eventos, y deja fuera lo que se deshizo. Devuelve también el acumulado
    hasta `hasta` y los contadores que siguen a la espera de informe."""
    asegurar()
    if not desde or not hasta:
        lunes, domingo = semana_de(hoy=hoy)
        desde, hasta = desde or lunes.isoformat(), hasta or domingo.isoformat()
    datos, _ = _leer_corridas()
    c = _buscar_corrida(datos, corrida) if corrida else None
    cid = c["id"] if c else None
    fichas = comun.cargar_fichas()
    filas = pipeline._leer_pipeline()
    eventos = _leer_eventos()
    _, fuera = _pila_cambios(eventos)
    eventos_v = [e for e in eventos if id(e) not in fuera and e.get("tipo") not in ("deshecho", "alta")]
    if cid:
        ids = {f.get("id") for f in fichas if cid in (f.get("corridas") or [])} | {r.get("id") for r in filas if r.get("corrida") == cid}
    else:
        ids = {f.get("id") for f in fichas} | {r.get("id") for r in filas} | {e.get("id") for e in eventos_v}
    ids.discard(None)
    ids.discard("")
    antes = {e.get("id") for e in eventos_v if e.get("a") == "CONTADOR" and str(e.get("ts") or "")[:10] < desde}
    sem = _contar_semana(eventos_v, ids, desde, hasta, antes)
    acu = _contar_semana(eventos_v, ids, "0000-00-00", hasta, set())
    nombres = {r.get("id"): r.get("nombre", "") for r in filas}
    pendientes = [{"id": r.get("id"), "nombre": r.get("nombre", ""), "informe_el": r.get("fecha_proxima", "")}
                  for r in filas if r.get("id") in ids and r.get("estado") == "CONTADOR"]
    pendientes.sort(key=lambda x: (x["informe_el"] or "9999", x["nombre"]))
    return {
        "desde": desde, "hasta": hasta, "corrida": cid or "todas", "nombre": c["nombre"] if c else "Todas las corridas",
        "numeros": {k: len(sem[k]) for k, _ in NUMEROS_SEMANA},
        "otros": {k: len(sem[k]) for k, _ in OTROS_SEMANA},
        "de_centralita": len(sem["centralita"]),
        "acumulado": {k: len(acu[k]) for k, _ in NUMEROS_SEMANA},
        "acumulado_otros": {k: len(acu[k]) for k, _ in OTROS_SEMANA},
        "negocios": {k: sorted(nombres.get(i) or i for i in sem[k]) for k, _ in NUMEROS_SEMANA + OTROS_SEMANA},
        "pendientes_de_informe": pendientes,
        "movimientos": sum(1 for e in eventos_v if e.get("id") in ids and desde <= str(e.get("ts") or "")[:10] <= hasta),
    }


def _fecha_larga(iso, con_anio=True):
    d = pipeline._fecha(iso)
    if not d:
        return str(iso)
    return "%s %d de %s%s" % (DIAS_SEMANA[d.weekday()].replace("miercoles", "miércoles").replace("sabado", "sábado"),
                              d.day, MESES[d.month - 1], " de %d" % d.year if con_anio else "")


def texto_semana(s, detalle=True):
    """El resumen de la semana en texto llano. Las seis líneas del principio son las que se copian al formulario."""
    d1, d2 = pipeline._fecha(s["desde"]), pipeline._fecha(s["hasta"])
    if d1 and d2 and d1.weekday() == 0 and (d2 - d1).days == 6:
        cab = "Semana del %s al %s" % (_fecha_larga(s["desde"], con_anio=d1.year != d2.year), _fecha_larga(s["hasta"]))
    else:
        cab = "Del %s al %s" % (_fecha_larga(s["desde"], con_anio=bool(d1 and d2 and d1.year != d2.year)), _fecha_larga(s["hasta"]))
    L = [cab + (" · %s" % s["nombre"] if s["corrida"] != "todas" else ""), ""]
    for k, etiqueta in NUMEROS_SEMANA:
        L.append("%s: %d" % (etiqueta, s["numeros"][k]))
    if not detalle:
        return "\n".join(L)
    L.append("")
    if s["de_centralita"]:
        L.append("De los contadores, %d %s de centralita (informe sin contador)." % (
            s["de_centralita"], "es un informe" if s["de_centralita"] == 1 else "son informes"))
    a, o = s["acumulado"], s["otros"]
    L.append("Acumulado hasta el %s: contadores ofrecidos %d · instalados %d · demos ofrecidas %d · demos hechas %d · "
             "reuniones del informe %d · clientes %d." % (
                 _fecha_larga(s["hasta"], con_anio=False), a["ofrecidos"], a["contadores"], a["demos_ofrecidas"],
                 a["demos_hechas"], a["informes"], a["clientes"]))
    L.append("Aparte, esa semana: negocios contactados %d · conversaciones con quien decide %d · propuestas %d." % (
        o["contactados"], o["decisor"], o["propuestas"]))
    if s["pendientes_de_informe"]:
        L.append("Contadores a la espera de informe: " + "; ".join(
            "%s%s" % (x["nombre"], " (informe el %s)" % x["informe_el"] if x["informe_el"] else "") for x in s["pendientes_de_informe"]) + ".")
    if not s["movimientos"]:
        L.append("No hay nada apuntado en esas fechas. Si hiciste contactos, apúntalos y vuelve a sacar el resumen.")
    L.append("Cómo se cuenta: negocios distintos, según lo que apuntaste en esas fechas. Un contador instalado cuenta "
             "también como ofrecido si no habías apuntado la oferta, y una demo hecha como ofrecida. Un informe de "
             "centralita cuenta también como contador. Las ofertas y las demos se apuntan con «ofrecí el contador», "
             "«ofrecí la demo» y «demo hecha».")
    return "\n".join(L)


def cmd_semana(args):
    if args.desde or args.hasta:
        d1, d2 = pipeline._fecha(args.desde or args.hasta), pipeline._fecha(args.hasta or args.desde)
        if not d1 or not d2 or d2 < d1:
            m = "Las fechas van como AAAA-MM-DD y «desde» no puede ser posterior a «hasta»."
            return _out(args, {"ok": False, "error": m}, m) or 1
    else:
        tramo = semana_de(args.semana, actual=args.actual)
        if not tramo:
            m = "No entiendo la fecha «%s» (va como AAAA-MM-DD)." % args.semana
            return _out(args, {"ok": False, "error": m}, m) or 1
        d1, d2 = tramo
    s = resumen_semana(d1.isoformat(), d2.isoformat(), args.corrida)
    fichero = ""
    if not args.sin_guardar:
        try:
            p = comun.ruta("salida", "semana-%s.txt" % s["desde"])
            p.write_text(texto_semana(s, detalle=False) + "\n", encoding="utf-8")
            fichero = str(p)
        except OSError:
            fichero = ""
    s["fichero"] = fichero
    texto = texto_semana(s)
    if fichero:
        texto += "\nLas seis líneas están también en %s." % fichero
    _out(args, s, texto)
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _out(args, obj, texto):
    if getattr(args, "json", False):
        print(json.dumps(obj, ensure_ascii=False, indent=1, default=str))
    else:
        print(texto)


def _pc(x):
    return "%d %%" % round(100 * x)


def _linea_aplicado(r):
    a, d = r["antes"], r["despues"]
    ant = a["estado"] if a.get("en_pipeline") else "sin seguimiento"
    t = "%s (%s): %s → %s" % (r["nombre"], r["id"], ant, d["estado"])
    if r.get("toque"):
        t += ", toque %d de %d" % (d["toques"], pipeline.MAX_TOQUES)
    if d.get("fecha_proxima") and d["estado"] in pipeline.ESTADOS_ACTIVOS + (pipeline.ESTADO_PAUSA,):
        t += ". Siguiente: %s%s, el %s" % ("[%s] " % pipeline.NOMBRE_CANAL.get(d["canal"], d["canal"]) if d.get("canal") else "",
                                           d["proxima_accion"], d["fecha_proxima"])
    return t


def _texto_resultado(r):
    if not r["ok"]:
        return r["motivo"]
    out = [_linea_aplicado(r)] + list(r.get("avisos") or []) + list(r.get("lineas_baja") or [])
    return "\n".join(out)


def _texto_candidatos(cands):
    if not cands:
        return "No encuentro nada que se parezca."
    return "\n".join("- %s (%s)%s · %s · %s · parecido %s" % (
        c["nombre"], c["id"], " [parada %d]" % c["posicion"] if c.get("posicion") else "",
        c["estado"] or "sin seguimiento", c["direccion"] or "sin dirección", _pc(c["parecido"])) for c in cands)


def _texto_resumen(s):
    L = ["%s: %d leads, %d con teléfono, %d en seguimiento." % (s["nombre"], s["leads"], s["con_telefono"], s["en_pipeline"])]
    if s["por_estado"]:
        L.append("Estados: " + ", ".join("%s %d" % kv for kv in sorted(s["por_estado"].items())))
    L.append("Contactados %d (%s de los que están en seguimiento) · respondieron %d (%s) · citas %d (%s) · "
             "propuestas %d · ganados %d (%s)." % (s["contactados"], _pc(s["tasa_contacto"]), s["respondieron"],
                                                   _pc(s["tasa_respuesta"]), s["citas"], _pc(s["tasa_cita"]),
                                                   s["propuestas"], s["ganados"], _pc(s["tasa_ganado"])))
    if s.get("contadores") or s.get("informes"):
        L.append("Con quien decide %d · contadores instalados %d · informes entregados %d." % (
            s.get("con_decisor", 0), s["contadores"], s["informes"]))
    L.append("Toques: %d (%s por contactado) · perdidos %d · no contactar %d." % (
        s["toques"], str(s["toques_medios"]).replace(".", ","), s["perdidos"], s["no_contactar"]))
    L.append("Hoy toca %d, atrasadas %d. Último movimiento: %s." % (s["hoy"], s["atrasadas"], s["ultimo_evento"] or "ninguno"))
    if s["por_canal"]:
        L.append("Por canal: " + "; ".join("%s: %d contactados, %d citas, %d ganados" % (
            k, v["contactados"], v["citas"], v["ganados"]) for k, v in sorted(s["por_canal"].items())))
    if s["por_fuente"]:
        L.append("Por fuente: " + "; ".join("%s: %d leads, %d citas, %d ganados" % (
            k, v["leads"], v["citas"], v["ganados"]) for k, v in sorted(s["por_fuente"].items())))
    return "\n".join(L)


def _texto_comparativa(resumenes, total):
    cab = "%-30s %5s %8s %6s %6s %5s %7s  %5s %5s %5s %5s" % (
        "corrida", "leads", "pipeline", "contac", "resp", "citas", "ganados", "t.con", "t.res", "t.cit", "t.gan")
    L = ["Comparativa de %d corridas (tasas: contacto sobre el pipeline; respuesta, cita y ganado sobre los contactados)"
         % len(resumenes), cab]
    for s in list(resumenes) + [total]:
        nombre = ("TOTAL" if s is total else s["nombre"])[:30]
        L.append("%-30s %5d %8d %6d %6d %5d %7d  %5s %5s %5s %5s" % (
            nombre, s["leads"], s["en_pipeline"], s["contactados"], s["respondieron"], s["citas"], s["ganados"],
            _pc(s["tasa_contacto"]), _pc(s["tasa_respuesta"]), _pc(s["tasa_cita"]), _pc(s["tasa_ganado"])))
    return "\n".join(L)


def _linea_corrida(c, activa_id, datos_n):
    return "%s %s · %s · %s · %s · %d búsquedas · %d leads" % (
        "*" if c["id"] == activa_id else " ", c["id"], c["nombre"], c["fecha"], c["estado"], len(c.get("busquedas") or []),
        datos_n.get(c["id"], 0))


def cmd_corrida(args):
    acc = args.accion
    if acc == "nueva":
        c = nueva(" ".join(args.nombre), args.nota or "")
        return _out(args, {"ok": True, "corrida": c}, "Corrida «%s» creada y activa (%s)." % (c["nombre"], c["id"])) or 0
    if acc == "lista":
        cs = lista()
        datos, _ = _leer_corridas()
        n = {}
        for f in comun.cargar_fichas():
            for k in f.get("corridas") or []:
                n[k] = n.get(k, 0) + 1
        texto = "\n".join(_linea_corrida(c, datos.get("activa"), n) for c in cs) if cs else \
            "Todavía no hay corridas. Crea una con: corrida nueva \"dentistas Málaga centro\"."
        return _out(args, {"ok": True, "activa": datos.get("activa", ""), "corridas": cs, "leads": n}, texto) or 0
    if acc in ("usar", "cerrar"):
        c = (usar if acc == "usar" else cerrar)(args.id)
        if not c:
            m = "No encuentro la corrida «%s». Mira: corrida lista." % args.id
            return _out(args, {"ok": False, "error": m}, m) or 1
        m = "Corrida «%s» (%s): %s." % (c["nombre"], c["id"], "activa" if acc == "usar" else "cerrada")
        return _out(args, {"ok": True, "corrida": c}, m) or 0
    if acc == "resumen":
        if args.todas or (not args.id and not activa()):
            cs = lista()
            rs = [resumen(c["id"]) for c in cs]
            total = resumen(None)
            return _out(args, {"ok": True, "corridas": rs, "todas": total}, _texto_comparativa(rs, total)) or 0
        s = resumen(args.id or activa()["id"])
        if args.id and s["corrida"] == "todas":
            m = "No encuentro la corrida «%s». Mira: corrida lista." % args.id
            return _out(args, {"ok": False, "error": m}, m) or 1
        return _out(args, {"ok": True, **s}, _texto_resumen(s)) or 0
    return 1


def cmd_quien(args):
    texto = " ".join(args.texto)
    cands = resolver(texto, limite=args.limite)
    amb = _es_ambiguo(cands)
    if not cands:
        cab = "No encuentro nada que se parezca a «%s»." % texto
    elif amb:
        cab = "No está claro cuál es «%s»; no tocaría nada hasta saberlo:" % texto
    else:
        cab = "«%s» es:" % texto
    return _out(args, {"ok": bool(cands) and not amb, "texto": texto, "ambiguo": amb, "candidatos": cands},
                cab + ("\n" + _texto_candidatos(cands) if cands else "")) or (0 if cands else 1)


def _cambio_de_args(args):
    c = {"buscar": " ".join(args.texto)}
    for k in ("estado", "resultado", "nota", "proxima", "canal"):
        v = getattr(args, k, None)
        if v:
            c[k] = v
    if getattr(args, "baja", None):
        c["baja"] = args.baja
    if getattr(args, "decisor", False):
        c["decisor"] = True
    return c


def cmd_apuntar(args):
    origen = args.origen or "voz"
    if args.lote:
        try:
            crudo = sys.stdin.read() if args.lote == "-" else pathlib.Path(args.lote).read_text(encoding="utf-8")
            lote = json.loads(crudo)
        except (OSError, ValueError) as e:
            m = "No puedo leer el lote: %s" % e
            return _out(args, {"ok": False, "error": m}, m) or 1
        if isinstance(lote, dict):
            lote = lote.get("cambios") or []
        if not isinstance(lote, list):
            m = "El lote tiene que ser una lista de cambios (o {\"cambios\": [...]})."
            return _out(args, {"ok": False, "error": m}, m) or 1
        resultados = [aplicar(c if isinstance(c, dict) else {}, origen=origen) for c in lote]
        ok = [r for r in resultados if r["ok"]]
        dudosos = [(c, r) for c, r in zip(lote, resultados) if not r["ok"]]
        L = ["Apliqué %d de %d." % (len(ok), len(resultados))]
        for r in ok:
            L.append("  OK  " + _texto_resultado(r).replace("\n", "\n      "))
        if dudosos:
            L.append("Quedaron %d sin aplicar (no he tocado nada de ellos):" % len(dudosos))
            for c, r in dudosos:
                L.append("  ??  «%s»: %s" % (c.get("buscar") or c.get("id") or "?", r["motivo"]))
        _out(args, {"ok": bool(ok) or not resultados, "aplicados": len(ok), "dudosos": len(dudosos),
                    "resultados": resultados}, "\n".join(L))
        return 0 if ok or not resultados else 1
    if not args.texto:
        m = "Dime a quién: apuntar TEXTO --estado E, o apuntar --lote FICHERO."
        return _out(args, {"ok": False, "error": m}, m) or 1
    r = aplicar(_cambio_de_args(args), origen=origen)
    _out(args, r, _texto_resultado(r))
    return 0 if r["ok"] else 1


def cmd_deshacer(args):
    texto = " ".join(args.texto)
    cands = resolver(texto)
    if not cands or _es_ambiguo(cands):
        m = ("No encuentro nada que se parezca a «%s»." % texto) if not cands else \
            "No sé de qué negocio hablas con «%s»:\n%s" % (texto, _texto_candidatos(cands))
        return _out(args, {"ok": False, "motivo": m, "candidatos": cands}, m) or 1
    r = deshacer(cands[0]["id"], origen=args.origen or "voz")
    if r["ok"]:
        a, d = r["antes"], r["despues"]
        t = "Deshecho: %s (%s) vuelve a %s, toques %d, canal %s." % (r["nombre"], r["id"], d["estado"], d["toques"],
                                                                    d["canal"] or "sin canal")
    else:
        t = r["motivo"]
    _out(args, r, t)
    return 0 if r["ok"] else 1


def cmd_historial(args):
    id_ = None
    if args.id:
        cands = resolver(args.id)
        if _es_ambiguo(cands):
            m = "No sé de qué negocio hablas con «%s»:\n%s" % (args.id, _texto_candidatos(cands))
            return _out(args, {"ok": False, "error": m, "candidatos": cands}, m) or 1
        id_ = cands[0]["id"]
    ev = historial(id_, args.corrida, args.limite)
    L = []
    for e in ev:
        t = "%s · %s" % (str(e.get("ts", "")).replace("T", " ")[:16], e.get("nombre") or e.get("id"))
        t += " · %s" % e.get("tipo")
        if e.get("de") or e.get("a"):
            t += " %s → %s" % (e.get("de") or "—", e.get("a") or "—")
        for k in ("canal", "resultado"):
            if e.get(k):
                t += " · %s" % e[k]
        if e.get("proxima"):
            t += " · próxima %s" % e["proxima"]
        if e.get("nota"):
            t += " · «%s»" % e["nota"]
        t += " (%s)" % e.get("origen")
        L.append(t)
    return _out(args, {"ok": True, "n": len(ev), "eventos": ev}, "\n".join(L) if L else "Todavía no hay nada apuntado.") or 0


def _json(p):
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                       help="salida en JSON (un único objeto por stdout)")


def registrar(sub):
    raw = argparse.RawDescriptionHelpFormatter
    p = sub.add_parser("corrida", help="corridas de búsqueda: nueva, lista, usar, cerrar, resumen",
                       description="Una corrida es una tanda de búsqueda con nombre. Todo lo que pasa después "
                                   "(visitas, llamadas, citas, ventas) queda apuntado y se compara entre corridas.",
                       formatter_class=raw)
    _json(p)
    ps = p.add_subparsers(dest="accion", metavar="nueva|lista|usar|cerrar|resumen")
    ps.required = True
    a = ps.add_parser("nueva", help="crea una corrida y la deja activa")
    a.add_argument("nombre", nargs="+")
    a.add_argument("--nota", help="para qué es")
    _json(a)
    a.set_defaults(func=cmd_corrida)
    a = ps.add_parser("lista", help="las corridas, con la activa marcada")
    _json(a)
    a.set_defaults(func=cmd_corrida)
    for n, h in (("usar", "deja activa una corrida"), ("cerrar", "cierra una corrida")):
        a = ps.add_parser(n, help=h)
        a.add_argument("id", help="id, nombre o un trozo único")
        _json(a)
        a.set_defaults(func=cmd_corrida)
    a = ps.add_parser("resumen", help="cifras de una corrida o comparativa de todas")
    a.add_argument("id", nargs="?", help="por defecto la activa")
    a.add_argument("--todas", action="store_true", help="comparativa de todas las corridas")
    _json(a)
    a.set_defaults(func=cmd_corrida)

    q = sub.add_parser("quien", help="qué negocio es «la de Gema Martínez», «la primera», un teléfono...",
                       description="Candidatos para un nombre dicho de palabra, por id, teléfono, posición en la última "
                                   "ruta o parecido de nombre y dirección.", formatter_class=raw)
    q.add_argument("texto", nargs="+")
    q.add_argument("--limite", type=int, default=5)
    _json(q)
    q.set_defaults(func=cmd_quien)

    ap = sub.add_parser("apuntar", help="apunta lo que ha pasado con un lead (uno o un lote)",
                        description="Cambia el estado de un lead hablando en llano. Con dos candidatos parecidos no "
                                    "aplica nada y los enseña.", formatter_class=raw)
    ap.add_argument("texto", nargs="*", help="a quién: nombre, teléfono, id o «la primera»")
    ap.add_argument("--estado", help="/".join(pipeline.ESTADOS) + " o en llano: «no estaba», «hablé», «hablé con el dueño», "
                    "«cita», «contador instalado», «informe entregado», «no interesa»...")
    ap.add_argument("--resultado", help="sin_respuesta, interesado, no_interesa...")
    ap.add_argument("--nota", help="qué pasó")
    ap.add_argument("--proxima", help="AAAA-MM-DD o «mañana», «el jueves», «en 3 días», «el 3 de diciembre»")
    ap.add_argument("--canal", help="visita, llamada, carta, dm...")
    ap.add_argument("--baja", help="motivo: no contactar nunca más")
    ap.add_argument("--decisor", action="store_true", help="hablaste con quien decide (el dueño, el gerente)")
    ap.add_argument("--lote", metavar="FICHERO", help="lista JSON de cambios; «-» para leerla por stdin")
    ap.add_argument("--origen", choices=["cli", "voz", "panel"], help="de dónde viene (por defecto voz)")
    _json(ap)
    ap.set_defaults(func=cmd_apuntar)

    de = sub.add_parser("deshacer", help="deshace de verdad el último cambio de un negocio",
                        description="Restaura la fila de seguimiento tal como estaba antes del último cambio "
                                    "(estado, toques, canal, próxima acción) y lo apunta en el historial. "
                                    "Una baja (NO_CONTACTAR) no se deshace.", formatter_class=raw)
    de.add_argument("texto", nargs="+", help="a quién: nombre, teléfono, id o «la primera»")
    de.add_argument("--origen", choices=["cli", "voz", "panel"], help="de dónde viene (por defecto voz)")
    _json(de)
    de.set_defaults(func=cmd_deshacer)

    se = sub.add_parser("semana", help="los seis números de la semana, listos para pegar donde lleves el seguimiento",
                        description="Cuenta en el historial de una semana: negocios contactados, conversaciones con quien "
                                    "decide, contadores instalados, reuniones de informe, propuestas y clientes. Sin "
                                    "argumentos es la última semana completa (de lunes a domingo). No envía nada: lo "
                                    "copias tú.", formatter_class=raw)
    se.add_argument("--semana", metavar="AAAA-MM-DD", help="la semana que contiene ese día")
    se.add_argument("--actual", action="store_true", help="la semana en curso, hasta hoy")
    se.add_argument("--desde", metavar="AAAA-MM-DD", help="tramo propio: primer día")
    se.add_argument("--hasta", metavar="AAAA-MM-DD", help="tramo propio: último día")
    se.add_argument("--corrida", help="solo esta corrida (por defecto, todas)")
    se.add_argument("--sin-guardar", action="store_true", help="no escribe leads/salida/semana-AAAA-MM-DD.txt")
    _json(se)
    se.set_defaults(func=cmd_semana)

    h = sub.add_parser("historial", help="lo que ha pasado, de lo último a lo primero")
    h.add_argument("id", nargs="?", help="un negocio (id, nombre...)")
    h.add_argument("--corrida", help="solo esta corrida")
    h.add_argument("--limite", type=int, default=50)
    _json(h)
    h.set_defaults(func=cmd_historial)
    return p


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Uso incorrecto: %s\n" % message)
        self.print_usage(sys.stderr)
        raise SystemExit(1)


def main(argv=None):
    parser = _Parser(prog="corridas.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="orden", metavar="corrida|quien|apuntar|deshacer|historial")
    sub.required = True
    registrar(sub)
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
