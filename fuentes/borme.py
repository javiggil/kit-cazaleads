"""cazaleads · fuentes/borme.py: sociedades recién constituidas (y otros actos) del BORME.

Qué hace
    Lee el Boletín Oficial del Registro Mercantil por la API de datos abiertos del BOE y entrega, para
    una provincia y un rango de fechas, las sociedades con acto de constitución (opcionalmente otros
    actos). Cada registro lleva razón social, objeto social, domicilio, capital, fecha y una señal
    «constituida_hace_N_dias» con peso y caducidad. No da teléfono, email ni web: la fuente no los
    tiene y aquí no se inventan. El enlace con el negocio real (web, teléfono) lo hacen después las
    demás etapas, con la confianza del cruce marcada (razón social != nombre comercial).

Cómo funciona (dos pasos por día)
    1. Sumario del día: GET https://www.boe.es/datosabiertos/api/borme/sumario/AAAAMMDD con
       «Accept: application/json» (sin la cabecera devuelve un 400 en XML). Se queda con el item de
       la provincia pedida. Sábados y domingos no hay boletín (404): se saltan sin pedirlos. Un día
       laborable sin item de esa provincia es un vacío normal, no un fallo.
    2. Texto de la provincia (url_html del sumario, txt.php; el xml.php lo desautoriza el robots.txt
       del BOE y no se pide): cada anuncio es <h5 class="articulo">NNNN - RAZÓN
       SOCIAL.</h5> (en el XML era <p>) seguido de <p class="parrafo"> con los actos («Constitución. Comienzo de
       operaciones: ... Objeto social: ... Domicilio: ... Capital: ...»). Se filtra por acto al
       inicio de la frase, no por la palabra suelta, porque el texto trae fe de erratas.

Uso (desde la CLI de cz)
    python3 scripts/cz.py buscar --fuente borme --provincia Zaragoza --desde 2026-11-16 --hasta 2026-11-20
    python3 scripts/cz.py buscar --fuente borme --provincia Madrid --texto "restaurante,bar" --desde ...
    python3 scripts/cz.py buscar --fuente borme --provincia Segovia --extra decisor=1
    python3 scripts/cz.py buscar --fuente borme --provincia Madrid --extra actos=constitucion,cambio_domicilio

    Claves de consulta que usa: provincia (nombre o código INE de dos cifras; si falta se intenta con
    el cp o con la zona), cp y municipio (filtran por el domicilio; el BORME solo trae código postal
    en parte de los domicilios, y con cp pedido se descartan los que no lo traen), desde y hasta (por defecto, los
    últimos 7 días hasta hoy; máximo 62 días por consulta), texto (palabras del objeto social; las
    alternativas se separan con coma o barra, y todas las palabras de una alternativa deben salir),
    limite (500 por defecto).
    extra.actos: lista o texto separado por comas con constitucion (por defecto), nombramientos,
    ceses, cambio_domicilio, cambio_objeto, cambio_denominacion, ampliacion_capital,
    reduccion_capital, unipersonalidad, disolucion, extincion, fusion, escision, transformacion,
    concurso, o «todos».
    extra.decisor=1: añade decisor {nombre, cargo, url} leyendo «Nombramientos» del propio anuncio.
    Sin esa opción no se extrae ningún nombre de persona.

Decisiones y límites
    - Decisión de producto 2 (contratos §8): el decisor sale al vuelo y solo si se pide; no hay índice
      masivo de personas ni se escribe nada en disco que no sea el crudo que guarda cz. Se guarda solo
      el administrador principal, nunca socios ni DNI.
    - es_persona_fisica = False: la fuente es el registro mercantil de sociedades.
    - El objeto social viene cortado por el propio BORME en muchos anuncios; se entrega tal cual.
    - El BORME publica unos 7 días después de la inscripción y la constitución notarial puede ser
      anterior en semanas: la frase correcta es «vi que habéis constituido», no «acabáis de abrir».
    - Licencia: reutilización de datos del BOE (cita de fuente, sin alterar el sentido):
      https://www.boe.es/informacion/aviso_legal/index.php

De qué ficha sale cada idea (docs/investigacion/)
    - fuentes-registros-y-datos-abiertos.md §2.1 y §4: los dos pasos, Accept: application/json, item
      lista en la sección A, sábados y domingos 404, fe de erratas, filtro por «Constitución.».
    - fuentes-senales-de-intencion.md §2.1, §3 y §5: la señal (peso 9, decaimiento 60 días; cambio
      de administrador peso 5, 60 días), el retraso del BORME, razón social != nombre comercial, el
      «HTTP 200 con error» (<error> dentro del XML).
    - fuentes-decisor-y-contacto.md §9: cargos de «Nombramientos» (Adm. Único, Adm. Solid., Apoderado,
      Consejero) y que la API no busca por nombre: se recorre por día y provincia.
    - fuentes-hueco-vigia-clientes-parecidos.md §2.1 y §6: clave estable item + número de anuncio,
      no guardar nombres de personas salvo el decisor pedido, CNAE dentro del texto libre.
"""
import datetime
import html
import pathlib
import re
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import comun  # noqa: E402

META = {
    "id": "borme",
    "nombre": "BORME (datos abiertos del BOE)",
    "familia": "registros",
    "paises": ["ES"],
    "da": ["nombre", "razon_social", "direccion", "cp", "provincia", "senales", "decisor"],
    "coste": "gratis",
    "requiere": [],
    "por_defecto": True,
    "licencia": "Reutilización de datos del BOE (cita de fuente, sin alterar el sentido)",
    "atribucion": "Fuente: Boletín Oficial del Registro Mercantil (BORME), Agencia Estatal Boletín Oficial del Estado",
    "condiciones": "API pública sin clave; pausa de 1 s por petición; sin boletín sábados y domingos; "
                   "contiene nombres de administradores (RGPD): solo con extra.decisor=1",
    "estado_prueba": "funciona-sin-clave (2026-11-22)",
    "notas": "Sin teléfono, email ni web. Señal constituida_hace_N_dias (peso 9, caduca a los 60 días).",
}

URL_SUMARIO = "https://www.boe.es/datosabiertos/api/borme/sumario/%s"
URL_XML = "https://www.boe.es/diario_borme/xml.php?id=%s"   # robots.txt del BOE lo desaconseja: no se usa
URL_TXT = "https://www.boe.es/diario_borme/txt.php?id=%s"
DIAS_MAX = 62
DIAS_POR_DEFECTO = 7
CADUCA_DIAS = 60

# clave -> (encabezado en el BORME, nombre de la señal, peso, caducidad en días)
ACTOS = {
    "constitucion": ("Constitución", "constituida_hace_%d_dias", 9, 60),
    "nombramientos": ("Nombramientos", "cambio_administrador_hace_%d_dias", 5, 60),
    "ceses": ("Ceses/Dimisiones", "cambio_administrador_hace_%d_dias", 5, 60),
    "cambio_domicilio": ("Cambio de domicilio social", "cambio_domicilio_hace_%d_dias", 5, 60),
    "cambio_objeto": ("Cambio de objeto social", "cambio_objeto_hace_%d_dias", 4, 60),
    "cambio_denominacion": ("Cambio de denominación social", "cambio_denominacion_hace_%d_dias", 4, 60),
    "ampliacion_capital": ("Ampliación de capital", "ampliacion_capital_hace_%d_dias", 5, 60),
    "reduccion_capital": ("Reducción de capital", "reduccion_capital_hace_%d_dias", 2, 60),
    "unipersonalidad": ("Declaración de unipersonalidad", "unipersonalidad_hace_%d_dias", 3, 60),
    "disolucion": ("Disolución", "disolucion_hace_%d_dias", 0, 60),
    "extincion": ("Extinción", "extincion_hace_%d_dias", 0, 60),
    "fusion": ("Fusión", "fusion_hace_%d_dias", 4, 60),
    "escision": ("Escisión", "escision_hace_%d_dias", 4, 60),
    "transformacion": ("Transformación", "transformacion_hace_%d_dias", 3, 60),
    "concurso": ("Situación concursal", "situacion_concursal_hace_%d_dias", 0, 60),
}
# Encabezados que cierran un acto aunque no se pidan (para cortar el texto en trozos).
OTROS_ENCABEZADOS = [
    "Reelecciones", "Revocaciones", "Modificaciones estatutarias", "Otros conceptos",
    "Pérdida del caracter de unipersonalidad", "Pérdida del carácter de unipersonalidad",
    "Cierre provisional hoja registral", "Cierre provisional", "Cancelaciones de oficio nombramientos",
    "Declaración de unipersonalidad", "Fe de erratas", "Datos registrales", "Escisión parcial",
    "Fusión por absorción", "Sucursal", "Apertura de sucursal", "Articulo de los Estatutos",
    "Artículo de los Estatutos", "Reapertura hoja registral", "Resoluciones", "Revocaciones",
    "Adaptación Ley 2/95", "Adaptación de la sociedad", "Primera sucursal", "Acuerdo de ampliación",
    "Cambio de domicilio", "Ampliación del capital", "Reducción del capital",
]

# Cargos de «Nombramientos», del que más decide al que menos.
CARGOS_DECISOR = [
    "Adm. Unico", "Adm. Único", "Administrador único", "Adm. Solid.", "Adm. Mancom.",
    "Consejero Delegado", "Cons.Del.Sol", "Cons.Del.Man", "Presidente", "Administrador",
    "Adm.Conc", "Admin. Concursal", "Consejero", "Liquidador", "Liquid.Unico", "Apoderado", "Apo.Sol.", "Apo.Man.",
]
CARGOS_NO_DECISOR = ("auditor", "secretario", "vicesecretario", "vicepresidente", "aud.", "soc.prof")
FORMAS_JURIDICAS = re.compile(r"\b(S\.?L\.?U?\.?|S\.?A\.?U?\.?|SLP|SLL|SAL|S\.?COOP|SOCIEDAD|S\.?C\.?)\b\.?\s*$", re.I)


# ---------------------------------------------------------------------------
# Taxonomía propia: la fuente no tiene categorías de negocio
# ---------------------------------------------------------------------------

def categorias(texto):
    """El BORME no tiene taxonomía de negocio: se filtra por palabras del objeto social (consulta.texto).
    Para los actos devuelve las claves de extra.actos que casan con el texto."""
    t = comun.sin_tildes(texto or "").lower().strip()
    if not t:
        return []
    out = []
    for clave, (enc, _s, _p, _c) in ACTOS.items():
        etiqueta = "Acto: " + enc
        if t in clave or t in comun.sin_tildes(enc).lower():
            out.append({"clave": clave, "etiqueta": etiqueta, "n": None})
    return out


def registrar(sub):
    """Opciones propias en la CLI (si cz las pasa a la fuente)."""
    try:
        sub.add_argument("--actos", help="borme: actos a recoger, separados por comas (por defecto constitucion)")
        sub.add_argument("--decisor", help="borme: 1 para añadir el administrador principal (al vuelo)")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _fecha(s):
    try:
        return datetime.datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def _es_si(v):
    return str(v).strip().lower() in ("1", "true", "si", "sí", "yes", "s", "y")


def _lista_actos(extra):
    crudo = (extra or {}).get("actos")
    if crudo is None or crudo == "":
        return ["constitucion"]
    if isinstance(crudo, str):
        partes = [p.strip().lower() for p in re.split(r"[,;|]", crudo) if p.strip()]
    else:
        partes = [str(p).strip().lower() for p in crudo]
    if any(p in ("todos", "todo", "all") for p in partes):
        return list(ACTOS)
    return [comun.sin_tildes(p).replace(" ", "_") for p in partes if comun.sin_tildes(p).replace(" ", "_") in ACTOS] \
        or ["constitucion"]


def _dias_laborables(desde, hasta):
    d = desde
    while d <= hasta:
        if d.weekday() < 5:
            yield d
        d += datetime.timedelta(days=1)


def _norm_prov(s):
    return comun.sin_tildes(str(s or "")).lower().strip()


def _coincide_provincia(titulo, ident, pedida):
    """titulo del item ('ALICANTE/ALACANT'), identificador (...-03) y lo que pidió el usuario."""
    p = _norm_prov(pedida)
    if not p:
        return False
    codigo = ident.rsplit("-", 1)[-1]
    if p.isdigit():
        return p.zfill(2) == codigo
    partes = [_norm_prov(x) for x in str(titulo).split("/")]
    partes.append(_norm_prov(titulo))
    if p in partes:
        return True
    # «a coruna» / «coruna», «las palmas» / «palmas», «illes balears» / «baleares»
    sin_art = [re.sub(r"^(a|o|la|el|las|los|illes|islas)\s+", "", x) for x in partes]
    p2 = re.sub(r"^(a|o|la|el|las|los|illes|islas)\s+", "", p)
    return p2 in sin_art or (p2 == "baleares" and "balears" in partes[0])


def _provincia_pedida(consulta):
    """provincia -> código del cp -> nombre de la zona. Devuelve texto o None."""
    if consulta.get("provincia"):
        return str(consulta["provincia"])
    cp = re.sub(r"\D", "", str(consulta.get("cp") or ""))
    if len(cp) >= 2:
        return cp[:2]
    zona = consulta.get("zona") or {}
    if zona.get("nombre"):
        return [x.strip() for x in str(zona["nombre"]).split(",") if x.strip()]  # lista de candidatos
    return None


def _anotar(resultado, motivo, n=0, seg=0.0):
    comun.anotar_intento("buscar", "borme", resultado, motivo, n, seg)


# ---------------------------------------------------------------------------
# Red
# ---------------------------------------------------------------------------

def _pedir_sumario(dia, hoy):
    """-> (items_seccion_A | None, motivo_fallo | None). None sin motivo = no hay boletín ese día."""
    cache = 0 if dia >= hoy - datetime.timedelta(days=1) else 30
    r = comun.http_get(URL_SUMARIO % dia.strftime("%Y%m%d"), cabeceras={"Accept": "application/json"},
                       cache_dias=cache, pausa=1.0)
    if r.status == 404:
        return None, None
    if r.muro:
        return None, "muro en el sumario del %s" % dia
    if not r.ok:
        return None, "sumario del %s: %s" % (dia, r.error or "HTTP %s" % r.status)
    datos = r.json()
    try:
        secciones = datos["data"]["sumario"]["diario"]
        if isinstance(secciones, dict):
            secciones = [secciones]
        items = []
        for diario in secciones:
            sec = diario.get("seccion") or []
            if isinstance(sec, dict):
                sec = [sec]
            for s in sec:
                if s.get("codigo") != "A":
                    continue
                it = s.get("item") or []
                if isinstance(it, dict):      # en B y C viene como objeto único
                    it = [it]
                items.extend(it)
        return items, None
    except (KeyError, TypeError, AttributeError):
        return None, "sumario del %s con estructura inesperada" % dia


def _pedir_texto(ident, dia, hoy):
    """Texto de la provincia por txt.php (HTML). xml.php existe pero robots.txt del BOE lo
    desautoriza («Disallow: /diario_borme/xml.php?»), así que se lee la versión HTML, que trae lo mismo."""
    cache = 0 if dia >= hoy - datetime.timedelta(days=1) else 30
    r = comun.http_get(URL_TXT % ident, cache_dias=cache, pausa=1.0)
    if r.muro:
        return None, "muro en el texto %s" % ident
    if not r.ok:
        return None, "texto %s: %s" % (ident, r.error or "HTTP %s" % r.status)
    if "<error>" in r.texto[:600].lower() or "no se encontr" in r.texto[:3000].lower() and "articulo" not in r.texto:
        return None, "texto %s: el BOE dice que no existe" % ident     # HTTP 200 con error dentro
    return r.texto, None


# ---------------------------------------------------------------------------
# Lectura del texto del BORME
# ---------------------------------------------------------------------------

_RE_ANUNCIO = re.compile(r'<(?:p|h5) class="articulo">\s*(\d+)\s*-\s*(.*?)</(?:p|h5)>\s*<p class="parrafo">(.*?)</p>', re.S)


def _limpiar(t):
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def parsear_xml(xml, fecha_publicacion=""):
    """Texto de una provincia (HTML de txt.php o XML de xml.php, misma estructura de anuncios)
    -> [{numero, razon_social, texto, fecha_publicacion}]. Sin red. La fecha (AAAAMMDD) se pasa de
    fuera si el texto no la trae (el HTML no la trae)."""
    fecha = re.search(r"<fecha_publicacion>(\d{8})</fecha_publicacion>", xml or "")
    out = []
    for m in _RE_ANUNCIO.finditer(xml or ""):
        razon = _limpiar(m.group(2)).rstrip(".").strip()
        out.append({"numero": m.group(1), "razon_social": razon, "texto": _limpiar(m.group(3)),
                    "fecha_publicacion": fecha.group(1) if fecha else str(fecha_publicacion or "")})
    return out


def _encabezados_regex():
    todos = [v[0] for v in ACTOS.values()] + OTROS_ENCABEZADOS
    todos = sorted(set(todos), key=len, reverse=True)
    return re.compile(r"(?:(?<=^)|(?<=[.\s]))(" + "|".join(re.escape(x) for x in todos) + r")\.(?=\s|$)")


_RE_ENC = _encabezados_regex()


def trocear_actos(texto):
    """'Constitución. ... Nombramientos. ...' -> {'Constitución': '...', 'Nombramientos': '...'}.
    Solo corta en encabezados conocidos seguidos de punto y al inicio de frase."""
    marcas = []
    for m in _RE_ENC.finditer(texto):
        ini = m.start(1)
        if ini == 0 or texto[ini - 1] in " .":
            previo = texto[:ini].rstrip()
            if ini == 0 or previo.endswith("."):
                marcas.append((ini, m.end(), m.group(1)))
    trozos = {}
    for i, (ini, fin, nombre) in enumerate(marcas):
        fin_trozo = marcas[i + 1][0] if i + 1 < len(marcas) else len(texto)
        trozos.setdefault(nombre, texto[fin:fin_trozo].strip())
    return trozos


def _fecha_ddmmaa(s):
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})", s or "")
    if not m:
        return None
    d, mo, a = int(m.group(1)), int(m.group(2)), int(m.group(3))
    a = a + 2000 if a < 100 else a
    try:
        return datetime.date(a, mo, d)
    except ValueError:
        return None


def _entre(texto, etiqueta, siguientes):
    """Texto tras 'Etiqueta:' hasta la siguiente etiqueta conocida."""
    m = re.search(re.escape(etiqueta) + r":\s*", texto)
    if not m:
        return ""
    resto = texto[m.end():]
    corte = len(resto)
    for sig in siguientes:
        n = re.search(r"(?:\.|\s)" + re.escape(sig) + r"(?::|\.)", resto)
        if n and n.start() < corte:
            corte = n.start()
    return resto[:corte].strip().rstrip(".").strip()


_ETIQ_CONSTITUCION = ["Comienzo de operaciones", "Objeto social", "Domicilio", "Capital", "Nombramientos",
                      "Declaración de unipersonalidad", "Socio único", "Datos registrales", "Ceses/Dimisiones",
                      "Código C.N.A.E", "C.N.A.E", "Cierre provisional", "Fe de erratas"]


def _capital(txt):
    """'3.000,00 Euros' -> (3000.0, '3.000,00 Euros')."""
    m = re.search(r"([\d.]+(?:,\d+)?)\s*Euros?", txt or "", re.I)
    if not m:
        return None, txt or ""
    try:
        return float(m.group(1).replace(".", "").replace(",", ".")), m.group(0)
    except ValueError:
        return None, m.group(0)


def _decisor_de(texto_nombramientos, url):
    """Administrador principal de un bloque 'Nombramientos'. -> dict o None. Un solo nombre."""
    if not texto_nombramientos:
        return None
    # «Adm. Unico: NOMBRE;NOMBRE2. Apoderado: X.»  Se parte por «Cargo:».
    patron = re.compile(r"(?:^|(?<=\.)\s+)([A-Za-zÁÉÍÓÚáéíóúñÑ][A-Za-zÁÉÍÓÚáéíóúñÑ. ]{1,28}?):\s*")
    piezas = []
    pos = [(m.start(), m.end(), m.group(1).strip()) for m in patron.finditer(texto_nombramientos)]
    for i, (_a, fin, cargo) in enumerate(pos):
        fin_t = pos[i + 1][0] if i + 1 < len(pos) else len(texto_nombramientos)
        nombres = [n.strip(" .") for n in texto_nombramientos[fin:fin_t].split(";") if n.strip(" .")]
        piezas.append((cargo, nombres))
    mejor = None
    for cargo, nombres in piezas:
        if not nombres or cargo.lower().startswith(CARGOS_NO_DECISOR):
            continue
        try:
            rango = [c.lower() for c in CARGOS_DECISOR].index(cargo.lower())
        except ValueError:
            rango = len(CARGOS_DECISOR)
        if mejor is None or rango < mejor[0]:
            mejor = (rango, cargo, nombres[0])
    if mejor is None:
        return None
    return {"nombre": mejor[2].title() if mejor[2].isupper() else mejor[2], "cargo": mejor[1], "url": url}


def _domicilio_partes(dom):
    """'C/ SOL 7 40006 (SEGOVIA)' -> (cp, municipio). El paréntesis final del BORME es el municipio (puede
    llevar otro dentro: 'PUEBLA DE ALFINDEN (LA)' se devuelve como 'La Puebla De Alfinden'). El código postal
    solo sale en algunos domicilios: si no está, queda vacío (no se deduce)."""
    dom = (dom or "").strip()
    muni = ""
    if dom.endswith(")"):
        nivel = 0
        for i in range(len(dom) - 1, -1, -1):
            if dom[i] == ")":
                nivel += 1
            elif dom[i] == "(":
                nivel -= 1
                if nivel == 0:
                    muni = dom[i + 1:-1].strip()
                    break
    m = re.search(r"(.*?)\s*\((LA|EL|LAS|LOS|L'|ELS|LES|O|A)\)$", muni, re.I)
    if m:
        art = m.group(2)
        muni = (art + ("" if art.endswith("'") else " ") + m.group(1)).strip()
    if muni.isupper():
        muni = muni.title()
    m = re.search(r"\b(\d{5})\b", dom.rsplit("(", 1)[0] if muni else dom)
    return (m.group(1) if m else ""), muni


def _peso_con_edad(peso_base, dias, caduca):
    """Peso entero: pleno hasta 30 días y baja en línea recta hasta 0 al caducar. Futuro = pleno."""
    if peso_base <= 0 or dias <= 30:
        return peso_base
    if dias >= caduca:
        return 0
    return max(0, int(peso_base * (caduca - dias) / float(caduca - 30) + 0.5))


def _coincide_texto(objeto, consulta_texto):
    """Alternativas separadas por coma o barra; en cada una, todas las palabras. Sin tildes ni mayúsculas."""
    if not consulta_texto:
        return True
    o = comun.sin_tildes(objeto or "").lower()
    for alt in re.split(r"[,|]", str(consulta_texto)):
        palabras = [p for p in comun.sin_tildes(alt).lower().split() if p]
        if palabras and all(p in o for p in palabras):
            return True
    return False


def construir_registro(anuncio, provincia_titulo, ident_item, actos, hoy, decisor=False, url_fuente=""):
    """Anuncio parseado -> registro crudo o None si no tiene ninguno de los actos pedidos."""
    trozos = trocear_actos(anuncio["texto"])
    presentes = [k for k in actos if ACTOS[k][0] in trozos]
    if not presentes:
        return None
    base = trozos.get("Constitución") if "Constitución" in trozos else None
    fuente_texto = base if base is not None else trozos[ACTOS[presentes[0]][0]]
    # campos del propio anuncio (constitución los trae; en otros actos se busca en todo el texto)
    texto = base if base is not None else anuncio["texto"]
    objeto = _entre(texto, "Objeto social", _ETIQ_CONSTITUCION)
    dom = _entre(texto, "Domicilio", _ETIQ_CONSTITUCION)
    if not dom and "Cambio de domicilio social" in trozos:
        dom = trozos["Cambio de domicilio social"].split("Datos registrales")[0].strip().rstrip(".").strip()
    cap_txt = _entre(texto, "Capital", _ETIQ_CONSTITUCION)
    capital, capital_txt = _capital(cap_txt)
    comienzo = _fecha_ddmmaa(_entre(texto, "Comienzo de operaciones", _ETIQ_CONSTITUCION))
    ins = None
    m_ins = re.search(r"Datos registrales\..*?\((\d{1,2}\.\d{1,2}\.\d{2,4})\)", anuncio["texto"])
    if m_ins:
        ins = _fecha_ddmmaa(m_ins.group(1))
    publ = None
    if anuncio.get("fecha_publicacion"):
        try:
            publ = datetime.datetime.strptime(anuncio["fecha_publicacion"], "%Y%m%d").date()
        except ValueError:
            publ = None
    cnae = re.findall(r"C\.?N\.?A\.?E\.?\s*:?\s*(\d{2,4}(?:\.\d{1,2})?)", anuncio["texto"])
    cp, municipio = _domicilio_partes(dom)

    senales = []
    for k in presentes:
        enc, nombre_senal, peso, caduca = ACTOS[k]
        if k == "constitucion":
            f_base = comienzo or ins or publ
        else:
            f_base = publ or ins
        if not f_base:
            continue
        dias = max(0, (hoy - f_base).days)
        senales.append({
            "senal": nombre_senal % dias, "valor": str(dias), "peso": _peso_con_edad(peso, dias, caduca),
            "evidencia_url": url_fuente, "fuente": "borme", "fecha": f_base.isoformat(),
            "caduca": (f_base + datetime.timedelta(days=caduca)).isoformat(),
        })

    campos = dict(
        nombre=anuncio["razon_social"], razon_social=anuncio["razon_social"],
        direccion=dom, cp=cp, municipio=municipio, provincia=_provincia_bonita(provincia_titulo), pais="ES",
        categoria="sociedad_recien_constituida" if "constitucion" in presentes else "sociedad_con_cambios",
        categoria_fuente=("CNAE " + ", ".join(cnae)) if cnae else "",
        fuente="borme", id_fuente="%s:%s" % (ident_item, anuncio["numero"]), url_fuente=url_fuente,
        licencia=META["licencia"], atribucion=META["atribucion"],
        fecha_dato=(publ.isoformat() if publ else ""), metodo="api", es_persona_fisica=False,
        senales=senales, confianza_fuente=0.9,
    )
    extra = {"actos": [ACTOS[k][0] for k in presentes], "objeto_social": objeto,
             "capital": capital, "capital_texto": capital_txt,
             "fecha_constitucion": comienzo.isoformat() if comienzo else "",
             "fecha_inscripcion": ins.isoformat() if ins else "",
             "numero_anuncio": anuncio["numero"]}
    if cnae:
        extra["cnae"] = cnae
    campos["extra"] = extra
    if decisor:
        d = _decisor_de(trozos.get("Nombramientos", ""), url_fuente)
        if d:
            campos["decisor"] = d
    campos["_objeto"] = objeto
    return campos


def _provincia_bonita(titulo):
    t = str(titulo or "").strip()
    return t.split("/")[0].title() if t.isupper() else t


# ---------------------------------------------------------------------------
# buscar()
# ---------------------------------------------------------------------------

def buscar(consulta):
    """Generador de registros crudos del BORME. Nunca lanza excepción: los fallos se anotan."""
    try:
        yield from _buscar(consulta or {})
    except Exception as ex:   # red de seguridad: un fallo no es un vacío, pero tampoco tumba la CLI
        _anotar("error", "%s: %s" % (type(ex).__name__, ex))


def _buscar(consulta):
    t0 = time.time()
    extra = consulta.get("extra") or {}
    actos = _lista_actos(extra)
    quiere_decisor = _es_si(extra.get("decisor"))
    limite = int(consulta.get("limite") or 500)
    hoy = datetime.date.today()

    hasta = _fecha(consulta.get("hasta")) or hoy
    desde = _fecha(consulta.get("desde")) or (hasta - datetime.timedelta(days=DIAS_POR_DEFECTO - 1))
    if desde > hasta:
        desde, hasta = hasta, desde
    if (hasta - desde).days + 1 > DIAS_MAX:
        desde = hasta - datetime.timedelta(days=DIAS_MAX - 1)
        _anotar("miss", "rango recortado a los últimos %d días (límite de la fuente por consulta)" % DIAS_MAX)

    pedida = _provincia_pedida(consulta)
    if pedida is None:
        _anotar("no_aplica", "el BORME se consulta por provincia: falta provincia, cp o zona")
        return
    candidatos = pedida if isinstance(pedida, list) else [pedida]

    n, fallos, dias_con_boletin, dias_sin_provincia = 0, [], 0, 0
    prov_resuelta = None
    cp_filtro = re.sub(r"\D", "", str(consulta.get("cp") or ""))
    mun_filtro = comun.sin_tildes(str(consulta.get("municipio") or "")).lower().strip()

    for dia in _dias_laborables(desde, hasta):
        items, motivo = _pedir_sumario(dia, hoy)
        if motivo:
            fallos.append(motivo)
            _anotar("muro" if motivo.startswith("muro") else "error", motivo)
            continue
        if items is None:
            continue                       # festivo o sin boletín: vacío normal
        dias_con_boletin += 1
        item = None
        for it in items:
            titulo = it.get("titulo", "")
            ident = it.get("identificador", "")
            if "INDICE" in comun.sin_tildes(titulo).upper():
                continue
            cand = [prov_resuelta] if prov_resuelta else candidatos
            if any(_coincide_provincia(titulo, ident, c) for c in cand):
                item = it
                prov_resuelta = ident.rsplit("-", 1)[-1]   # siguiente día: por código, sin ambigüedad
                break
        if item is None:
            dias_sin_provincia += 1
            continue
        ident = item["identificador"]
        xml, motivo = _pedir_texto(ident, dia, hoy)
        if motivo:
            fallos.append(motivo)
            _anotar("muro" if motivo.startswith("muro") else "error", motivo)
            continue
        url_fuente = item.get("url_html") or URL_TXT % ident
        for anuncio in parsear_xml(xml, dia.strftime("%Y%m%d")):
            reg = construir_registro(anuncio, item.get("titulo", ""), ident, actos, hoy,
                                     decisor=quiere_decisor, url_fuente=url_fuente)
            if reg is None:
                continue
            objeto = reg.pop("_objeto", "")
            if consulta.get("texto") and not _coincide_texto(objeto, consulta["texto"]):
                continue
            if cp_filtro and not reg.get("cp", "").startswith(cp_filtro):
                continue
            if mun_filtro and mun_filtro not in comun.sin_tildes(
                    (reg.get("municipio") or "") + " " + (reg.get("direccion") or "")).lower():
                continue
            try:
                yield comun.registro_crudo(**reg)
            except ValueError:
                continue
            n += 1
            if n >= limite:
                _anotar("hit", "límite alcanzado (%d)" % limite, n, time.time() - t0)
                return

    seg = time.time() - t0
    if fallos and n == 0:
        _anotar("error", "; ".join(fallos[:3]), 0, seg)
    elif fallos:
        _anotar("error", "%d días con fallo (resultado parcial): %s" % (len(fallos), fallos[0]), n, seg)
    elif n:
        _anotar("hit", "%d anuncios en %d días con boletín" % (n, dias_con_boletin), n, seg)
    elif dias_con_boletin and prov_resuelta is None:
        _anotar("miss", "no encuentro la provincia «%s» en los boletines de esas fechas" % candidatos[0], 0, seg)
    else:
        _anotar("miss", "sin sociedades con esos actos entre %s y %s" % (desde, hasta), 0, seg)
