"""cazaleads · expediente.py: lo que se sabe de un negocio, contado para quien va a llamarle o a verle.

Qué hace
    Convierte una ficha en su expediente: las señales que importan a quien vende algo que vive del teléfono, cada
    una con de dónde sale (su web, su ficha pública, su aviso legal o nuestro análisis); cuántos del mismo tipo
    tiene a menos de 1 km; el dato más fuerte para entrar (un hecho, no una frase de venta); la franja; por qué va
    en su puesto; y si su web ya no existe, el aviso de que puede haber cerrado. También dice si un nombre o una
    web son de portal de avisos (revenden la llamada).

    Nació para los diez primeros leads (diez.py, 6-dic-2026) y lo usan también la hoja de llamadas, la ruta y
    el panel (salidas.py), para que todas las salidas cuenten lo mismo.

Reglas
    - Nada inventado: lo que no consta en la ficha no sale. Nunca nombres de personas (del aviso legal, solo la
      forma jurídica). Funciones puras: no leen disco ni red y nunca lanzan.
"""
import re
import sys
import pathlib

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import comun  # noqa: E402

RADIO_COMPETENCIA_KM = 1.0
CITA = ("dental", "dentist", "orthodont", "physical_therapy", "veterinar", "podiatr", "psycholog", "beauty_salon",
        "hair_salon", "barber", "medical", "clinic", "optometr", "chiropract")
DE_WEB, DE_FICHA, DE_LEGAL, DE_ANALISIS = "su web", "su ficha pública", "su aviso legal", "nuestro análisis"

SENALES_DE_WEB = {             # señal de web.py -> (título, detalle). El detalle no dice nada que la señal no diga.
    "web_caida": ("Su web no responde", "La hemos probado dos veces y no carga: quien le busque solo puede llamarle."),
    "sin_web": ("No tiene web propia", "Lo que le entra, le entra por teléfono o por redes."),
    "sin_reservas": ("No hemos visto reserva online", "En su portada no hay forma de pedir cita: las citas, por teléfono."),
    "web_antigua": ("Web antigua", None),
    "sin_viewport": ("Web no adaptada al móvil", "Su portada no está hecha para verse en un móvil."),
    "sin_https": ("Web sin candado", "Su web no usa HTTPS: el navegador la marca como no segura."),
    "cms_antiguo": ("Web sin actualizar", None),
    "correo_gratuito": ("Usa un correo gratuito", None),
    "sin_pixel": ("Su web no mide visitas", "En su portada no hay píxel ni analítica: si se anuncia, no sabe qué le funciona."),
}
SOLO_SIN_TELEFONO = {"sin_pixel"}   # a quien vende algo del teléfono no le dice nada
ETIQUETAS_DESGLOSE = (("volumen", "Teléfono"), ("encaje", "Encaje"), ("cercania", "Cercanía"),
                      ("alcanzable", "Le localizas"), ("senales", "Señales"))


EXTRA_PORTAL = ("averias", "averia", "aviso", "avisos", "online", "profesional", "profesionales", "ahora", "web",
                "madrid", "barcelona", "valencia", "sevilla", "zaragoza", "malaga", "bilbao", "espana")


ZONA_GENERICA = {"centro", "norte", "sur", "este", "oeste", "zona", "ciudad", "barrio", "capital", "provincia", "en",
                 "de", "del", "la", "el", "los", "las", "y"}


def es_nombre_portal(f):
    """Nombre de portal de avisos: el que ya marca puntuar.py o «Cerrajeros en Zaragoza Centro» (oficio + lugar)."""
    if any(str(r).startswith("Nombre genérico") for r in (f.get("razones") or [])):
        return True
    try:
        import puntuar as _p
        genericas = set(_p.PALABRAS_NOMBRE_GENERICO)
        oficio = {w for w in genericas if len(w) > 3}
    except Exception:
        return False
    toks = [w for w in re.split(r"[^a-z0-9]+", comun.sin_tildes(str(f.get("nombre") or "")).lower()) if w]
    lugar = set(EXTRA_PORTAL) | ZONA_GENERICA
    for k in ("municipio", "provincia"):
        lugar.update(w for w in re.split(r"[^a-z]+", comun.sin_tildes(str(f.get(k) or "")).lower()) if w)
    return bool(toks) and any(w in oficio for w in toks) and all(w in genericas or w in lugar for w in toks)


def es_web_portal(f):
    """¿La web es de portal de avisos («cerrajeros-madrid.com», «fontanero24h.online», «madridaverias.es»)? Se
    quitan del dominio las palabras de oficio, de lugar y de urgencia; si no queda nada, lo es. Como el nombre
    genérico de puntuar.py, pero mirando el dominio: esos portales revenden la llamada y quien la contrata la perdería."""
    dom = comun.norm_dominio(f.get("web") or "") or ""
    if not dom:
        return False
    s = re.sub(r"[^a-z]", "", comun.sin_tildes(dom.split(".")[0]).lower())
    try:
        import puntuar as _p
        oficio = {w for w in _p.PALABRAS_NOMBRE_GENERICO if len(w) > 3}
    except Exception:
        oficio = set()
    oficio |= {"averias", "averia"}
    lugar = set(EXTRA_PORTAL)
    for k in ("municipio", "provincia"):
        lugar.update(w for w in re.split(r"[^a-z]+", comun.sin_tildes(str(f.get(k) or "")).lower()) if len(w) > 2)
    hubo_oficio = False
    for w in sorted(oficio | lugar | {"urgente", "barato", "rapido"}, key=len, reverse=True):
        if len(w) > 2 and w in s:
            hubo_oficio = hubo_oficio or w in oficio
            s = s.replace(w, "")
    return hubo_oficio and len(s) <= 2


def es_cita(cat):
    """Negocio que vive de la agenda (clínicas, peluquerías, veterinarios): las citas se piden llamando."""
    c = (cat or "").lower()
    return any(k in c for k in CITA)


def dominio_muerto(f):
    """Su web ya no existe (el dominio no resuelve): para quien vende un agente de llamadas es más bien señal de
    negocio cerrado que de oportunidad, así que va detrás de los demás."""
    return any(isinstance(s, dict) and s.get("senal") == "web_caida" and "ya no existe" in str(s.get("valor") or "")
               for s in f.get("senales") or [])


def de_donde(f, campo):
    """De dónde sale un dato, en llano: su web, su aviso legal o su ficha pública (mapas abiertos)."""
    proc = (f.get("procedencia") or {}).get(campo) or []
    fuentes = {str(p.get("fuente") or "") for p in proc if isinstance(p, dict)}
    if any(x.startswith("web") for x in fuentes):
        return DE_LEGAL if campo in ("razon_social", "es_persona_fisica") else DE_WEB
    return DE_FICHA


def por_categoria(fichas):
    """Índice {categoría: [fichas]} para contar competencia sin recorrer todas las fichas por cada una."""
    out = {}
    for o in fichas or []:
        if isinstance(o, dict):
            out.setdefault(o.get("categoria"), []).append(o)
    return out


def competencia(f, todas, radio=RADIO_COMPETENCIA_KM):
    """Cuántos negocios de su mismo tipo hay a menos de `radio` km (sin contarle a él). `todas` es la lista de
    fichas o el índice de por_categoria()."""
    try:
        la, lo = float(f["lat"]), float(f["lon"])
    except (KeyError, TypeError, ValueError):
        return 0
    cat = f.get("categoria")
    if isinstance(todas, dict):
        todas = todas.get(cat) or []
    n = 0
    for o in todas or []:
        if o is f or o.get("id") == f.get("id") or o.get("categoria") != cat:
            continue
        try:
            if comun.haversine_km(la, lo, float(o["lat"]), float(o["lon"])) <= radio:
                n += 1
        except (KeyError, TypeError, ValueError):
            continue
    return n


def _sociedad(f):
    """«Sociedad limitada» o «Sociedad anónima» si el aviso legal lo dice y no es una persona física; si no, ''."""
    if f.get("es_persona_fisica") is not False:
        return ""
    rs = comun.sin_tildes(str(f.get("razon_social") or "")).lower()
    if re.search(r"\bs\.?\s?l\.?(u\.?)?\b|limitada", rs):
        return "Sociedad limitada"
    if re.search(r"\bs\.?\s?a\.?\b|anonima", rs):
        return "Sociedad anónima"
    return "Sociedad" if rs else ""


def senales_de(f, todas=None, telefono=True, importan=None):
    """Las señales del expediente: [{"clave","titulo","detalle","de","fuerza": 3|2|1}], de la más fuerte a la más floja.
    `telefono`: quien busca vende algo que vive del teléfono del cliente (perfil.py); si no, las señales de llamadas
    se quitan o se cuentan como lo que son para él, y las de `importan` (senales_que_importan) pasan a fuertes."""
    out = []
    importan = set(importan or [])

    def poner(clave, titulo, detalle, de, fuerza):
        out.append({"clave": clave, "titulo": titulo, "detalle": detalle, "de": de, "fuerza": fuerza})

    tipo_canal = ""
    try:
        import canal as _canal
        tipo_canal = _canal.tipo_de_negocio(f).get("id", "")
    except Exception:
        pass
    res = f.get("resenas")
    if isinstance(res, (int, float)) and res > 0:
        nota = f.get("valoracion")
        poner("resenas", "%d reseñas" % res, ("Nota media de %s sobre 5. " % str(nota).replace(".", ",") if nota else "")
              + "Es lo que declara su propia web.", de_donde(f, "resenas"), 3 if res >= 150 else 2)
    if f.get("recepcion") is True:
        if telefono:
            poner("recepcion", "Tiene recepción", "Hay alguien para coger el teléfono: le hace falta.", de_donde(f, "recepcion"), 3)
        else:
            poner("recepcion", "Tiene recepción", "Hay alguien en el local para atenderte.", de_donde(f, "recepcion"), 1)
    prof = f.get("profesionales")
    if isinstance(prof, (int, float)) and prof >= 2:
        poner("profesionales", "%d profesionales" % prof,
              "Varias agendas que se llenan por teléfono." if telefono else "Un equipo, no un autónomo solo.",
              de_donde(f, "profesionales"), 3 if telefono else 1)
    for s in f.get("senales") or []:
        clave = s.get("senal")
        if clave in SENALES_DE_WEB and not (telefono and clave in SOLO_SIN_TELEFONO):
            titulo, detalle = SENALES_DE_WEB[clave]
            valor = re.sub(r"\s+", " ", str(s.get("valor") or "")).strip()
            detalle = detalle or (valor[:1].upper() + valor[1:] if valor else titulo)
            fuerza = 3 if clave in ("web_caida", "sin_web") else 2 if clave == "sin_reservas" else 1
            if clave == "web_caida" and "ya no existe" in valor:
                clave, titulo, fuerza = "dominio_muerto", "Su web ya no existe", 1
                detalle = "Su dominio ya no está activo: puede que haya cambiado de web o que haya cerrado. Míralo en el mapa antes."
            if not telefono and clave in importan:
                fuerza = 3
            poner(clave, titulo, detalle, DE_WEB if clave != "sin_web" else DE_FICHA, fuerza)
    if not f.get("web") and not any(x["clave"] == "sin_web" for x in out):
        poner("sin_web", "Su ficha no trae web", "Quien le encuentra en el mapa solo tiene su teléfono.", DE_FICHA,
              3 if (not telefono and "sin_web" in importan) else 2)
    if tipo_canal == "oficio":
        if telefono:
            poner("oficio", "Oficio a domicilio", "Trabaja fuera: el teléfono le suena en plena faena.", DE_ANALISIS, 2)
        else:
            poner("oficio", "Oficio a domicilio", "Trabaja en casa de sus clientes: mejor a primera hora.", DE_ANALISIS, 1)
    if f.get("telefono_tipo") == "movil":
        poner("movil", "Móvil publicado",
              "Lo suele coger el dueño, con las manos en el trabajo." if telefono else "Lo coge el dueño: hablas con quien decide.",
              de_donde(f, "telefono"), 2)
    tels = [t for t in (f.get("telefonos") or []) if t]
    if telefono and len(set(tels)) >= 2:
        poner("telefonos", "Publica %d teléfonos" % len(set(tels)), "Más de una línea abierta para que le llamen.", de_donde(f, "telefono"), 1)
    if telefono and es_cita(f.get("categoria")):
        poner("cita", "Las citas se piden llamando", "Es un negocio que vive de la agenda.", DE_ANALISIS, 2)
    if f.get("whatsapp"):
        poner("whatsapp", "WhatsApp publicado", "Lo pone él mismo para que le escriban.", de_donde(f, "whatsapp"), 1)
    try:
        import puntuar as _p
        h = _p.horas_semana(f.get("horario"))
        if telefono and h and h.get("horas", 0) >= 45:
            poner("horario", "Abre %d h a la semana" % h["horas"], "Muchas horas en las que puede entrar una llamada.", de_donde(f, "horario"), 2)
    except Exception:
        pass
    if todas is not None:
        n = competencia(f, todas)
        if n >= 3:
            poner("competencia", "Al menos %d del mismo tipo a menos de 1 km" % n,
                  "Si no lo coge, quien llama tiene dónde elegir." if telefono
                  else "Se juega los mismos clientes con ellos: lo que le haga destacar le importa.",
                  DE_ANALISIS, 3 if n >= 10 else 2)
    soc = _sociedad(f)
    if soc:
        poner("sociedad", soc, "Según su aviso legal: no es un autónomo solo.", DE_LEGAL, 1)
    out.sort(key=lambda s: -s["fuerza"])
    return out


DATO_POR_SENAL = (
    ("web_caida", "Su web no carga: quien le busque solo puede llamarle. Antes, mira en el mapa que sigue abierto."),
    ("sin_web", "Sin web: quien le encuentra en el mapa solo puede llamarle."),
    ("recepcion", "Tiene recepción: el teléfono ya ocupa a una persona."),
    ("sin_reservas", "No hemos visto reserva online: sus citas entran por teléfono."),
)


def _competidores(titulo):
    """«Al menos 33 del mismo tipo a menos de 1 km» -> «al menos 33 competidores a menos de 1 km»."""
    return titulo.replace(" del mismo tipo", " competidores").replace("Al menos", "al menos")


DATO_GENERAL = {   # quien no vende algo del teléfono: el dato sale de lo que le importa (senales_que_importan)
    "web_caida": "Su web no carga: quien le busca no la ve. Antes, mira en el mapa que sigue abierto.",
    "sin_web": "No tiene web: quien le busca en internet solo encuentra su ficha del mapa.",
}


def dato_para_entrar(f, senales, telefono=True, importan=None):
    """El hecho más fuerte de su ficha para abrir la conversación. Un dato, no una frase de venta: las palabras las
    pone «Tus 10 primeros mensajes»."""
    claves = {s["clave"]: s for s in senales}
    comp = claves.get("competencia")
    if not telefono:
        imp = set(importan or [])
        for s in senales:                       # ya vienen de la más fuerte a la más floja
            if s["clave"] in imp:
                d = s["detalle"]
                return DATO_GENERAL.get(s["clave"]) or (d if d.startswith(("Su ", "En su ")) else "%s: %s" % (s["titulo"], d))
        if comp:
            return "Tiene %s: lo que le haga destacar le importa." % _competidores(comp["titulo"])
        if "movil" in claves:
            return "Publica un móvil: hablas con quien decide."
        m = f.get("min_andando")
        return "A %d min de ti." % round(m) if isinstance(m, (int, float)) else ""
    if "web_caida" in claves or "sin_web" in claves:
        return dict(DATO_POR_SENAL)["web_caida" if "web_caida" in claves else "sin_web"]
    if comp and comp["fuerza"] >= 3:
        return "Tiene %s: si no lo coge, quien llama tiene dónde elegir." % _competidores(comp["titulo"])
    for clave, frase in DATO_POR_SENAL[2:]:
        if clave in claves:
            return frase
    if "profesionales" in claves and len(set(f.get("telefonos") or [f.get("telefono")])) <= 1:
        return "%s y un solo teléfono." % claves["profesionales"]["titulo"]
    if "oficio" in claves and "movil" in claves:
        return "Oficio a domicilio con el móvil del dueño: si no lo coge, apúntalo; eso mismo les pasa a sus clientes."
    if comp:
        return "Tiene %s." % _competidores(comp["titulo"])
    if "movil" in claves:
        return "Publica un móvil: lo coge el dueño."
    m = f.get("min_andando")
    return "A %d min de ti." % round(m) if isinstance(m, (int, float)) else ""


def franja(f):
    t = re.sub(r"\s*\([^)]*\)", "", str(f.get("franja_recomendada") or "")).strip()
    return t[:1].upper() + t[1:] if t else ""


def desglose(f, pesos):
    """Por qué está en ese puesto: cada bloque de la puntuación sobre lo que vale (0-100), con los pesos de su negocio.md."""
    d = f.get("puntuacion_desglose") or {}
    out = []
    for clave, etiqueta in ETIQUETAS_DESGLOSE:
        peso = (pesos or {}).get(clave) or 0
        if peso and isinstance(d.get(clave), (int, float)):
            out.append({"clave": clave, "etiqueta": etiqueta, "pct": max(0, min(100, round(100 * d[clave] / peso)))})
    return out


def _redes(f):
    r = f.get("redes") if isinstance(f.get("redes"), dict) else {}
    return {k: v for k, v in r.items() if k in ("instagram", "facebook", "tiktok") and re.match(r"^https?://", str(v or ""))}


def expediente(f, todas=None, pesos=None, telefono=True, importan=None):
    """Todo lo de un negocio en un sitio: señales con su fuente, el dato para entrar, la franja, por qué va en su
    puesto, la forma jurídica si es sociedad, el estado de su web, WhatsApp y redes. Solo hechos de la ficha."""
    s = senales_de(f, todas, telefono, importan)
    aud = f.get("auditoria_web") if isinstance(f.get("auditoria_web"), dict) else {}
    wa = str(f.get("whatsapp") or "")
    return {
        "senales": [{k: x[k] for k in ("titulo", "detalle", "de", "fuerza")} for x in s][:7],
        "dato": dato_para_entrar(f, s, telefono, importan),
        "franja": franja(f),
        "desglose": desglose(f, pesos),
        "empresa": _sociedad(f),
        "web_estado": aud.get("estado") or ("sin_web" if not f.get("web") else ""),
        "whatsapp": wa if re.match(r"^https://(wa\.me|api\.whatsapp\.com)/", wa) else "",
        "redes": _redes(f),
    }


def resumen(f, todas=None, pesos=None, max_senales=4, telefono=True, importan=None):
    """Lo del expediente que cabe en una hoja: {"dato", "senales": ["Título (fuente)"], "aviso", "franja"}.
    «aviso» solo si su web ya no existe (puede haber cerrado)."""
    try:
        s = senales_de(f, todas, telefono, importan)
        return {
            "dato": dato_para_entrar(f, s, telefono, importan),
            "senales": ["%s (%s)" % (x["titulo"], x["de"]) for x in s[:max_senales]],
            "aviso": ("Su web ya no existe: puede que haya cerrado. Míralo en el mapa antes." if dominio_muerto(f) else ""),
            "franja": franja(f),
        }
    except Exception:
        return {"dato": "", "senales": [], "aviso": "", "franja": ""}
