"""Fuente BDNS (subvenciones concedidas) como SENAL, no como contacto.

Que hace
    Lee las concesiones recientes de la Base de Datos Nacional de Subvenciones (infosubvenciones)
    y entrega un registro crudo (contratos §3) por concesion. La BDNS no da telefono, email ni web:
    da quien ha recibido dinero publico, cuanto, de que organismo y cuando. Eso se usa como señal
    «subvencion_concedida» (negocio con dinero asignado y proyecto reciente) para puntuar y para
    abrir la conversacion; el contacto se saca de otras fuentes y se cruza por NIF o nombre.

Uso
    python3 scripts/cz.py buscar --fuente bdns --desde 2026-11-15 --hasta 2026-11-21 --limite 200
    python3 scripts/cz.py buscar --fuente bdns --provincia Aragon --texto "kit digital"
    python3 scripts/cz.py buscar --fuente bdns --extra incluir_personas=1     (autonomos, ver abajo)
    --extra incluir_publicos=1   tambien administraciones y organismos publicos (NIF P, Q, S)
    --extra max_paginas=N        tope de paginas de 500 filas (por defecto 6)
    Sin --desde/--hasta: los ultimos 7 dias. Filtros provincia/municipio/texto: se aplican aqui,
    sobre el texto de la concesion (ver «Limites»).

Reglas de privacidad (fuentes-registros-y-datos-abiertos.md §4 «RGPD y personas fisicas»;
fuentes-hueco-vigia-clientes-parecidos.md §2.3 y §6)
    - Por defecto se DESCARTAN beneficiarios que parezcan personas fisicas: NIF/NIE/K-L-M, o un
      beneficiario sin NIF legible (enmascarado o numerico). Con extra.incluir_personas=1 entran
      marcados es_persona_fisica=true, SIN guardar su NIF/DNI (solo el nombre que publica la BDNS)
      y con aviso: contactar solo sobre su actividad profesional.
    - Por defecto tambien se descartan administraciones y organismos publicos (NIF P, Q, S):
      no son clientes. Se pueden pedir con extra.incluir_publicos=1.
    - Aviso legal de la BDNS: la reutilizacion esta sujeta a restricciones, el dato se corrige
      despues de publicarse y pueden limitar el acceso si se abusa. Se cita la BDNS como origen
      (atribucion y extra.aviso_legal), no se presenta el dato como definitivo y se piden pocas
      paginas con pausa. Esta fuente trae la advertencia oficial literal en extra.aviso_legal.

Señal que lleva cada registro (senales, contratos §4)
    senal «subvencion_concedida», valor «<importe> EUR · <organismo>», peso 8 (fuentes-senales-de-
    intencion.md §2.2 y tabla de señales: < 30 dias), fecha = fecha de concesion, caduca = +90
    dias (decision 9 de contratos §8), mas importe, organismo y convocatoria.

Limites conocidos
    - La BDNS no trae la provincia del beneficiario: solo el organismo que concede (nivel1 =
      ESTADO/AUTONOMICA/LOCAL, nivel2 = comunidad o ente, nivel3 = organo). El filtro por provincia
      busca el termino en esos campos, en la convocatoria y en el nombre del beneficiario: es
      aproximado y puede dejar fuera concesiones validas. No se inventa provincia en el registro.
    - Sin comprobar: filtros del lado del servidor (por beneficiario, CNAE, region).
    - Si el servidor responde con la pagina «Pagina Rechazada / Acceso Denegado» (HTTP 200 con
      HTML) se trata como muro: se anota en intentos.jsonl y NO se insiste ni se disfraza la
      peticion. Esto paso en la prueba del 22-nov-2026 (ver estado_prueba).

Ideas de: fuentes-registros-y-datos-abiertos.md §2.2 (endpoint, campos, advertencia),
fuentes-hueco-vigia-clientes-parecidos.md §2.3 (paginado, fechaAlta, filtrar NIF), 
fuentes-senales-de-intencion.md §2.2 (ruta bdnstrans, trampa HTML con HTTP 200, peso y caducidad).
"""
import datetime
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep + "scripts")
import comun  # noqa: E402

URL_API = "https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda"
URL_WEB = "https://www.infosubvenciones.gob.es/bdnstrans/GE/es"
ATRIBUCION = ("Fuente: Base de Datos Nacional de Subvenciones (BDNS), Intervencion General de la "
              "Administracion del Estado, www.infosubvenciones.es. Dato publicado por el organismo "
              "concedente y sujeto a correccion.")
AVISO_LEGAL = ("La reutilizacion de los datos de la BDNS esta sujeta a las restricciones del aviso "
               "legal de InfoSubvenciones: citar la BDNS como origen, no presentar el dato como "
               "definitivo (se corrige tras publicarse) y no abusar de la API (pueden limitar el acceso).")
PESO_SENAL = 8
DIAS_CADUCIDAD = 90
TAM_PAGINA = 500
MAX_PAGINAS = 6

META = {
    "id": "bdns", "nombre": "BDNS · subvenciones concedidas (señal)", "familia": "registros",
    "paises": ["ES"],
    "da": ["nombre", "nif", "senales"],
    "coste": "gratis", "requiere": [],
    "por_defecto": False,
    "licencia": "Aviso legal propio de la BDNS (reutilizacion con restricciones)",
    "atribucion": ATRIBUCION,
    "condiciones": ("Aviso legal de la BDNS: la reutilizacion de los datos esta sujeta a restricciones; "
                    "citar la BDNS como origen, no presentar el dato como definitivo (se corrige despues "
                    "de publicarse) y pueden limitar el acceso a la API si se abusa. Es una señal, no un "
                    "contacto: no trae telefono, email ni web. Personas fisicas descartadas por defecto "
                    "(extra.incluir_personas=1 para incluirlas, sin su NIF)."),
    "estado_prueba": ("PARCIAL (2026-11-22): con las respuestas grabadas funciona; en directo el servidor "
                      "devolvio «Pagina Rechazada / Acceso Denegado» (HTTP 200, HTML) a la API desde esta red, "
                      "tambien con curl a secas, asi que no se pudo traer ninguna concesion real. La ficha de "
                      "investigacion la dio por funciona-sin-clave el mismo dia."),
    "notas": ("Parametros: fechaDesde/fechaHasta dd/mm/aaaa, page, pageSize (500 probado), vpd=GE. "
              "La ruta antigua /bdnsapi/ ya no sirve. No devuelve la provincia del beneficiario."),
}

# Primera letra del NIF/CIF: sociedades y entes con letra de persona juridica.
_LETRAS_JURIDICAS = frozenset("ABCDEFGHJNPQRSUVW")
_LETRAS_PUBLICAS = frozenset("PQS")      # administraciones, organismos publicos, entes con Q/S
_RE_NIF_TOKEN = re.compile(r"^[A-Za-z0-9]{8,9}$")

ULTIMO_ESTADO = {"resultado": "", "motivo": "", "paginas": 0, "leidas": 0, "descartadas_personas": 0,
                 "descartadas_publicos": 0, "total_servidor": None}


def categorias(texto):
    """La BDNS no tiene taxonomia de actividades que sirva para esto."""
    return []


# ---------------------------------------------------------------------------
# Piezas puras (se prueban sin red)
# ---------------------------------------------------------------------------

def _a_fecha(s):
    """AAAA-MM-DD (o dd/mm/aaaa) -> date, o None."""
    s = str(s or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.datetime.strptime(s[:10], fmt).date()
        except ValueError:
            continue
    return None


def _dmy(d):
    return d.strftime("%d/%m/%Y")


def separar_beneficiario(texto):
    """'P4317300D AJUNTAMENT DE X' -> ('P4317300D', 'AJUNTAMENT DE X'). Si la primera palabra no
    tiene forma de NIF (8-9 caracteres alfanumericos con algun digito), nif = '' y todo es nombre."""
    t = " ".join(str(texto or "").split())
    if not t:
        return "", ""
    primero, _, resto = t.partition(" ")
    if _RE_NIF_TOKEN.match(primero) and any(c.isdigit() for c in primero) and resto:
        return primero.upper(), resto.strip()
    return "", t


def clasificar_beneficiario(nif):
    """-> 'sociedad' | 'publico' | 'persona' | 'desconocido'.
    Sociedad: letra A,B,C,D,E,F,G,H,J,N,U,V,W,R (cooperativas, asociaciones, comunidades...);
    publico: P, Q, S; persona: DNI (8 digitos+letra), NIE (X/Y/Z) o K/L/M; sin NIF legible:
    'desconocido' (se trata como persona: puede ser un NIF enmascarado)."""
    n = (nif or "").upper()
    if not n:
        return "desconocido"
    if n[0] in _LETRAS_PUBLICAS:
        return "publico"
    if n[0] in _LETRAS_JURIDICAS or n[0] == "R":
        return "sociedad"
    if n[0] in "XYZKLM" or n[0].isdigit():
        return "persona"
    return "desconocido"


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _fmt_importe(v):
    n = _num(v)
    if n is None:
        return ""
    return str(int(n)) if n == int(n) else ("%.2f" % n)


def _organismo(c):
    partes = [str(c.get(k) or "").strip() for k in ("nivel3", "nivel2", "nivel1")]
    return " · ".join(p for p in partes if p)


def construir_senal(c, url_evidencia=""):
    """La señal «subvencion_concedida» de una concesion de la BDNS."""
    fecha = str(c.get("fechaConcesion") or c.get("fechaAlta") or "")[:10]
    d = _a_fecha(fecha)
    caduca = (d + datetime.timedelta(days=DIAS_CADUCIDAD)).isoformat() if d else ""
    imp = _fmt_importe(c.get("importe"))
    org = _organismo(c)
    valor = ("%s EUR · %s" % (imp, org)) if imp else org
    return {"senal": "subvencion_concedida", "valor": valor.strip(" ·"), "peso": PESO_SENAL,
            "evidencia_url": url_evidencia or URL_WEB, "fuente": "bdns", "fecha": fecha,
            "caduca": caduca, "importe": _num(c.get("importe")), "organismo": org,
            "convocatoria": str(c.get("convocatoria") or "").strip()[:300]}


def _texto_busqueda(c):
    return comun.sin_tildes(" ".join(str(c.get(k) or "") for k in
                                     ("beneficiario", "convocatoria", "nivel1", "nivel2", "nivel3",
                                      "instrumento"))).lower()


def _casa(c, terminos):
    t = _texto_busqueda(c)
    return all(x in t for x in terminos)


def _terminos(*cadenas):
    out = []
    for s in cadenas:
        s = comun.sin_tildes(str(s or "")).lower().strip()
        if s:
            out.extend(p for p in re.split(r"\s+", s) if p)
    return out


def _verdadero(v):
    return str(v).strip().lower() in ("1", "true", "si", "sí", "yes", "s")


def concesion_a_registro(c, incluir_personas=False, incluir_publicos=False):
    """Una concesion de la BDNS -> registro crudo, o None si se descarta (persona fisica, ente
    publico, sin identificador)."""
    codigo = str(c.get("codConcesion") or c.get("id") or "").strip()
    nif, nombre = separar_beneficiario(c.get("beneficiario"))
    if not codigo or not nombre:
        return None
    tipo = clasificar_beneficiario(nif)
    if tipo == "publico" and not incluir_publicos:
        return None
    es_persona = tipo in ("persona", "desconocido")
    if es_persona and not incluir_personas:
        return None
    conv = str(c.get("numeroConvocatoria") or "").strip()
    url = "%s/convocatoria/%s" % (URL_WEB, conv) if conv else URL_WEB + "/concesiones"
    avisos = []
    if es_persona:
        avisos.append("Beneficiario que parece persona fisica: no se guarda su NIF; contactar solo "
                      "sobre su actividad profesional y con el guion legal.")
    campos = dict(
        nombre=nombre, nif="" if es_persona else nif, fuente="bdns", id_fuente=codigo,
        url_fuente=url, licencia=META["licencia"], atribucion=ATRIBUCION,
        fecha_dato=str(c.get("fechaConcesion") or "")[:10], metodo="api",
        es_persona_fisica=True if es_persona else False,
        categoria="", pais="ES",
        senales=[construir_senal(c, url)], confianza_fuente=0.9,
        extra={"tipo_beneficiario": tipo, "cod_concesion": codigo, "num_convocatoria": conv,
               "importe": _num(c.get("importe")), "instrumento": str(c.get("instrumento") or ""),
               "nivel1": str(c.get("nivel1") or ""), "nivel2": str(c.get("nivel2") or ""),
               "nivel3": str(c.get("nivel3") or ""), "fecha_alta": str(c.get("fechaAlta") or "")[:10],
               "avisos_legales": avisos, "aviso_legal": AVISO_LEGAL})
    if str(c.get("nivel1") or "").upper() == "AUTONOMICA" and c.get("nivel2"):
        campos["ccaa"] = str(c["nivel2"]).strip()
    return comun.registro_crudo(**campos)


def _validar_respuesta(r):
    """-> (contenido_lista, total, error_o_None, es_muro). Un HTML con HTTP 200 NO es un JSON."""
    if r.muro or (not r.ok and ("rechazada" in (r.texto or "").lower()[:2000])):
        return None, None, "el servidor de la BDNS rechazo la peticion (pagina «Acceso Denegado»)", True
    if not r.ok:
        return None, None, r.error or ("HTTP %s" % r.status), False
    j = r.json()
    if not isinstance(j, dict) or not isinstance(j.get("content"), list):
        tipo = (r.cabeceras.get("content-type") or "").split(";")[0]
        if "html" in tipo or "rechazada" in (r.texto or "").lower()[:2000]:
            return None, None, "la BDNS devolvio una pagina HTML en vez de datos (%s)" % tipo, True
        return None, None, "respuesta de la BDNS con forma inesperada", False
    return j["content"], j.get("totalElements"), None, False


# ---------------------------------------------------------------------------
# Fuente
# ---------------------------------------------------------------------------

def buscar(consulta):
    """Generador de registros crudos (una concesion = un registro). Nunca lanza excepcion.
    Un fallo se anota en intentos.jsonl y en ULTIMO_ESTADO (resultado/motivo) y el generador
    termina con lo que tenga."""
    t0 = time.time()
    ULTIMO_ESTADO.update(resultado="", motivo="", paginas=0, leidas=0, descartadas_personas=0,
                         descartadas_publicos=0, total_servidor=None)
    entregados = 0
    try:
        consulta = consulta or {}
        extra = consulta.get("extra") or {}
        incluir_personas = _verdadero(extra.get("incluir_personas"))
        incluir_publicos = _verdadero(extra.get("incluir_publicos"))
        try:
            limite = int(consulta.get("limite") or 500)
        except (TypeError, ValueError):
            limite = 500
        try:
            max_pag = max(1, int(extra.get("max_paginas") or MAX_PAGINAS))
        except (TypeError, ValueError):
            max_pag = MAX_PAGINAS
        hoy = datetime.date.today()
        hasta = _a_fecha(consulta.get("hasta")) if consulta.get("hasta") else hoy
        desde = _a_fecha(consulta.get("desde")) if consulta.get("desde") else (hasta or hoy) - datetime.timedelta(days=7)
        if not desde or not hasta:
            ULTIMO_ESTADO.update(resultado="error", motivo="fechas no validas: usa AAAA-MM-DD")
            comun.anotar_intento("fuente", "bdns", "error", "fechas no validas")
            return
        if desde > hasta:
            desde, hasta = hasta, desde
        terminos = _terminos(consulta.get("provincia"), consulta.get("municipio"), consulta.get("texto"))
        # CP y pais no los entiende esta fuente.
        vistos = set()
        tam = TAM_PAGINA
        for pagina in range(max_pag):
            r = comun.http_get(URL_API, params={"page": pagina, "pageSize": tam, "vpd": "GE",
                                                "fechaDesde": _dmy(desde), "fechaHasta": _dmy(hasta)},
                               cache_dias=1, pausa=1.5, robots=False, timeout=40)
            contenido, total, error, muro = _validar_respuesta(r)
            if error:
                res = "muro" if muro else "error"
                ULTIMO_ESTADO.update(resultado=res, motivo=error)
                comun.anotar_intento("fuente", "bdns", res, error, n=entregados, segundos=time.time() - t0)
                return
            ULTIMO_ESTADO["paginas"] += 1
            ULTIMO_ESTADO["total_servidor"] = total
            for c in contenido:
                ULTIMO_ESTADO["leidas"] += 1
                if not isinstance(c, dict):
                    continue
                if terminos and not _casa(c, terminos):
                    continue
                reg = concesion_a_registro(c, incluir_personas, incluir_publicos)
                if reg is None:
                    nif, _n = separar_beneficiario(c.get("beneficiario"))
                    if clasificar_beneficiario(nif) == "publico":
                        ULTIMO_ESTADO["descartadas_publicos"] += 1
                    else:
                        ULTIMO_ESTADO["descartadas_personas"] += 1
                    continue
                if reg["id_fuente"] in vistos:
                    continue
                vistos.add(reg["id_fuente"])
                yield reg
                entregados += 1
                if entregados >= limite:
                    break
            if entregados >= limite or len(contenido) < tam:
                break
        ULTIMO_ESTADO["resultado"] = "hit" if entregados else "miss"
        comun.anotar_intento("fuente", "bdns", "hit" if entregados else "miss",
                             "%d paginas, %d leidas, %d personas y %d entes publicos descartados" % (
                                 ULTIMO_ESTADO["paginas"], ULTIMO_ESTADO["leidas"],
                                 ULTIMO_ESTADO["descartadas_personas"], ULTIMO_ESTADO["descartadas_publicos"]),
                             n=entregados, segundos=time.time() - t0)
    except Exception as ex:  # nunca hacia fuera
        ULTIMO_ESTADO.update(resultado="error", motivo="fallo inesperado: %s" % ex)
        try:
            comun.anotar_intento("fuente", "bdns", "error", "fallo inesperado: %s" % ex, n=entregados)
        except Exception:
            pass
