"""cazaleads · perfil.py: las respuestas de la entrevista corta, traducidas a la ficha de negocio.

Qué hace
    Es la parte de «De las respuestas al bloque json» de references/entrevista.md, en código, para quien no habla
    con Claude (la orden «diez» con --oferta, 8-dic-2026). Recibe lo que contesta la persona, con sus
    palabras, y devuelve lo que cambia en su negocio.md: si lo que vende vive del teléfono del cliente (entonces se
    enciende el volumen de llamadas), qué señales le importan, el ticket, los canales y hasta dónde se mueve.

    Las respuestas (todas opcionales, texto libre):
        oferta    qué vende                          «agentes de llamadas con IA», «webs», «gestión de redes»
        precio    a qué precio, más o menos          «50 € al mes», «1.500», «menos de 300 €»
        cliente   a quién                            «talleres», «clínicas dentales»; vacío = que elija la herramienta
        como      cómo entra                         «llamar», «visitar» o «las dos»
        alcance   hasta dónde se mueve               «barrio», «ciudad» o «remoto»
        evitar    a quién no                         «gestorías, franquicias»

    Sin oferta se entiende el agente de llamadas (lo que enseña el directo): así se portaba diez antes.

Reglas
    - Nada se inventa: lo que no dice se queda con el valor por defecto de la entrevista.
    - Función pura: no lee disco ni red y nunca lanza.
"""
import re
import sys
import pathlib

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import comun  # noqa: E402

# Lo que vive del teléfono del cliente (entrevista, pregunta 1): se enciende el volumen de llamadas.
RAICES_TELEFONO = ("agente", "llamad", "telefon", "recepcion", "centralita", "voz", "cita", "reserva", "secretari",
                   "contestador", "atencion al cliente", "callcenter", "call center")

# Familias de oferta -> señales que le importan (entrevista, `senales_que_importan`). La primera que casa gana.
FAMILIAS = (
    ("web", ("web", "pagina", "diseno", "seo", "wordpress", "landing", "posicionamiento"),
     ["sin_web", "web_caida", "web_antigua", "sin_https", "sin_viewport", "cms_antiguo"]),
    ("publicidad", ("publicidad", "anuncio", "ads", "marketing", "redes", "instagram", "tiktok", "community",
                    "social media", "contenido", "captacion"),
     ["sin_pixel", "sin_web", "web_antigua", "sin_viewport"]),
    ("tienda", ("ecommerce", "e-commerce", "tienda online", "shopify", "venta online"),
     ["sin_web", "web_antigua", "sin_https"]),
    ("automatizacion", ("automatiz", "software", "crm", "chatbot", "programa", " app", "inteligencia artificial", " ia",
                        "digitaliz", "gestion"),
     ["sin_reservas", "correo_gratuito", "web_antigua", "sin_web"]),
)
SENALES_DEFECTO = ["sin_web", "web_antigua"]

PESOS_TELEFONO = {"encaje": 25, "volumen": 25, "senales": 10, "alcanzable": 20, "cercania": 20}
PESOS_GENERAL = {"encaje": 30, "volumen": 0, "senales": 30, "alcanzable": 20, "cercania": 20}

ALCANCE = {   # hasta dónde se mueve -> (radio inicial km, minutos andando para visitar, se desplaza)
    "barrio": (2.5, 20, True),
    "ciudad": (4.0, 45, True),
    "remoto": (4.0, 0, False),
}


def _llano(x, maximo=200):
    return re.sub(r"\s+", " ", comun.sin_tildes(str(x or "")).lower()).strip()[:maximo]


def vive_del_telefono(oferta):
    """¿Lo que vende vive del teléfono del cliente? Sin oferta, sí (el directo enseña el agente de llamadas)."""
    o = _llano(oferta)
    return not o or any(r in o for r in RAICES_TELEFONO)


def familia(oferta):
    """(nombre, señales que le importan) de lo que vende. El teléfono va primero; si no casa nada, las de siempre."""
    o = " " + _llano(oferta)
    if vive_del_telefono(oferta):
        return "telefono", ["sin_reservas"]
    for nombre, raices, senales in FAMILIAS:
        if any(r in o for r in raices):
            return nombre, list(senales)
    return "otro", list(SENALES_DEFECTO)


def ticket(precio):
    """«bajo» (hasta unos 300 €), «medio» (300 a 3.000) o «alto». Sin número claro, «medio»."""
    p = _llano(precio)
    if not p:
        return "medio"
    if "menos de 300" in p:
        return "bajo"
    if "mas de 3" in p:
        return "alto"
    m = re.search(r"(\d[\d.\s]*)(?:[,]\d+)?\s*(k|mil)?", p)
    if not m:
        return "medio"
    try:
        n = float(re.sub(r"[.\s]", "", m.group(1)))
    except ValueError:
        return "medio"
    if m.group(2):
        n *= 1000
    if any(w in p for w in ("mes", "mensual", "/m")):
        n *= 12                              # una cuota al mes vale lo que un año
    return "bajo" if n < 300 else "medio" if n <= 3000 else "alto"


def canales(como, alcance=""):
    """Canales que usará y si se desplaza. «llamar» quita la visita; «visitar» quita la llamada."""
    c, a = _llano(como), _llano(alcance)
    out = ["visita", "llamada", "carta"]
    if c.startswith("llam") or "solo llam" in c or "telefono" in c:
        out = ["llamada", "carta"]
    elif c.startswith("visit") or "en persona" in c or "puerta" in c:
        out = ["visita", "carta"]
    if a.startswith("remoto") and "visita" in out:
        out.remove("visita")
        if "llamada" not in out:
            out.insert(0, "llamada")
    return out


def perfil(respuestas=None):
    """Las respuestas -> {"telefono", "familia", "oferta", "cliente", "ticket", "senales_que_importan", "canales",
    "se_desplaza", "radio_km", "max_min_andando", "palabras_no", "pesos"}. Nunca lanza."""
    r = respuestas if isinstance(respuestas, dict) else {}
    oferta = re.sub(r"\s+", " ", str(r.get("oferta") or "")).strip()[:120]
    cliente = re.sub(r"\s+", " ", str(r.get("cliente") or "")).strip()[:60]
    fam, senales = familia(oferta)
    tel = fam == "telefono"
    alc = _llano(r.get("alcance"))
    alc = next((k for k in ALCANCE if alc.startswith(k)), "ciudad")
    radio, minutos, se_desplaza = ALCANCE[alc]
    chans = canales(r.get("como"), alc)
    if "visita" not in chans:
        se_desplaza = False
    evitar = [w.strip() for w in re.split(r"[,;/]+| y ", str(r.get("evitar") or "")) if len(w.strip()) > 2][:10]
    if _llano(r.get("evitar")) in ("nadie", "ninguno", "no", "nada"):
        evitar = []
    return {
        "telefono": tel, "familia": fam,
        "oferta": oferta or "agente de llamadas con IA para negocios",
        "cliente": cliente, "ticket": ticket(r.get("precio")),
        "senales_que_importan": senales, "canales": chans, "se_desplaza": se_desplaza,
        "radio_km": radio, "max_min_andando": minutos or 20, "palabras_no": evitar,
        "pesos": dict(PESOS_TELEFONO if tel else PESOS_GENERAL),
    }


def es_telefono(negocio):
    """Para las salidas de la herramienta: ¿este negocio.md vende algo que vive del teléfono? Lo dice el volumen."""
    try:
        import puntuar as _p
        return (_p._pesos(negocio or {}).get("volumen") or 0) > 0
    except Exception:
        return False
