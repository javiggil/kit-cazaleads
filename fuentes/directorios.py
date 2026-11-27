"""Directorios de empresas: Habitissimo y Hotfrog (dos fuentes en un fichero, FUENTES = {...}).

Qué hace
    Lee los listados públicos de cada directorio (HTML), uno por oficio y ciudad, y entrega
    registros crudos (contratos.md §3). Decisión de producto 4 (contratos.md §8): entran y vienen
    encendidos (por_defecto True), a ritmo lento y respetando robots.txt.

    - habitissimo: https://www.habitissimo.es/empresas/{oficio}/{provincia}[/{n}]
      Nombre, URL de ficha, valoración, nº de opiniones y años de experiencia salen del JSON-LD
      LocalBusiness de cada tarjeta; el teléfono, cuando la tarjeta lo trae, del botón
      <span data-href="tel:...">. Web y email no salen en el listado. Solo oficios del hogar.
    - hotfrog: https://www.hotfrog.es/search/{ciudad}/{categoria}[/{n}]
      Nombre, ficha, código postal, municipio, calle (a veces), teléfono (href="tel:") y web
      (botón «sitio web») de cada bloque.

Condiciones de uso (leídas el 2026-11-22; sin maquillar, también en META["condiciones"])
    - Habitissimo: robots.txt NO veta /empresas/ (sí /search?q=, /buscar, parámetros filter, order,
      city, location...). Sus Términos de uso (/terminos_de_uso, cláusula 14) no nombran el scraping,
      pero dicen: «Está prohibida la reproducción, explotación, alteración, distribución o
      comunicación pública de la Plataforma para usos diferentes de la legítima información o
      contratación por los Usuarios». Captar contactos para prospección es un uso distinto: en la
      práctica lo prohíben. Se deja encendida por decisión 4, pero con tope bajo y ritmo lento.
    - Hotfrog: robots.txt solo veta /search/ankh/. Sus condiciones (legal.hotfrog.com/terms-of-use/)
      NO se pudieron leer: la web responde con un desafío de Cloudflare (403) y no se salta. Se
      desconoce qué dicen sobre extracción automática.
    Quien use estas fuentes asume el riesgo; los datos son de empresas (pueden ser autónomos).

Garantías
    - Pausa mínima de 3,5 s por host (Hotfrog 5 s si su robots.txt pidiera más, lo gestiona comun),
      tope de páginas bajo (3 por defecto, 5 como máximo: extra={"paginas": N}).
    - Toda petición pasa por comun.http_get con robots=True. Si robots lo veta, no se pide.
    - Valida que la respuesta no sea un muro (comun.es_muro, título de desafío, página sin
      tarjetas); si lo es, se anota «muro» y se para, sin reintentar.
    - Filtra agregadores disfrazados de empresa (presupuestos online, comparadores, otros directorios).

Uso
    python3 scripts/cz.py categorias --fuente habitissimo fontaneros
    python3 scripts/cz.py buscar --fuente hotfrog --zona Madrid --cat fontaneros --limite 20
    python3 scripts/cz.py buscar --fuente habitissimo --zona Valencia --cat reformas-viviendas --extra paginas=2

Fichas de investigación de las que sale cada idea
    - docs/investigacion/fuentes-directorios.md: URLs, estructura del HTML, JSON-LD, robots,
      trampas (el código HTTP miente, agregadores, teléfonos tras clic, pausa).
    - docs/investigacion/fuentes-hueco-alternativas-bloqueadas-overture.md §4.5: Habitissimo
      responde 200 con el User-Agent propio pero 403 a otros rastreadores.
"""
import html as _html
import json
import os
import re
import sys
import urllib.parse

_AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_AQUI), "scripts"))
import comun  # noqa: E402

PAUSA = 3.5
PAGINAS_POR_DEFECTO = 3
PAGINAS_MAXIMO = 5

CONDICIONES_HABITISSIMO = (
    "Leído 2026-11-22. robots.txt no veta /empresas/ (veta /search?q=, /buscar, ?filter, ?order, "
    "?city, ?location). Términos de uso (cláusula 14): «Está prohibida la reproducción, explotación, "
    "alteración, distribución o comunicación pública de la Plataforma para usos diferentes de la "
    "legítima información o contratación por los Usuarios». No nombra el scraping, pero captar "
    "contactos para prospección es un uso distinto: en la práctica está prohibido. Encendida por "
    "decisión de producto 4; tope bajo de páginas y pausa ≥ 3 s. Riesgo asumido por quien la usa."
)
CONDICIONES_HOTFROG = (
    "robots.txt (2026-11-22): solo veta /search/ankh/; /search/{ciudad}/{categoria} está permitido. "
    "Condiciones de uso (legal.hotfrog.com/terms-of-use/): NO se pudieron leer, la web responde con "
    "un desafío de Cloudflare (403) y no se salta. Se desconoce qué dicen sobre extracción "
    "automática. Encendida por decisión de producto 4; tope bajo de páginas y pausa ≥ 3 s."
)

# --- taxonomías ---------------------------------------------------------------------------------

# Oficios con listado en Habitissimo: salen del sitemap público /empresas/sm/scat/sitemap.xml
# (2026-11-22) y de /empresas/sm/cat/sitemap.xml (grupos).
OFICIOS_HABITISSIMO = (
    "aerotermia aire-acondicionado aislamiento alarmas albaniles alta-de-suministros antenas armarios "
    "arquitectos arquitectos-tecnicos ascensores calefaccion cambiar-compania-suministros "
    "carpinteria-aluminio carpinteria-metalica carpinteria-pvc carpinteros cerrajeros "
    "certificaciones-energeticas chimeneas construccion-casas construccion-casas-prefabricadas "
    "construccion-muros construccion-naves-industriales construccion-piscinas contra-incendios "
    "control-plagas cristaleros decoradores delineantes derribos domotica electricistas excavaciones "
    "fontaneros fosas-septicas gas geologos guardamuebles hormigon-impreso humedades "
    "impermeabilizaciones ingenieros insonorizacion inspeccion-tecnica-edificios-ite jardineros "
    "licencias limpieza manitas mantenimiento-ascensores mantenimiento-comunidades "
    "mantenimiento-piscinas marmolistas microcemento mudanzas-oficinas mudanzas-viviendas muebles "
    "paisajistas parquetistas pavimentos-continuos peritos pintores placas-solares poceros "
    "porteros-automaticos puertas-garaje pulir-suelos reformas-banos reformas-cocinas "
    "reformas-comunidades reformas-locales-comerciales reformas-naves-industriales reformas-oficinas "
    "reformas-piscinas reformas-viviendas rehabilitacion-edificios rehabilitacion-fachadas rotulos "
    "tapiceros tejados toldos topografos trabajos-verticales yeseros "
    "yeso-laminado-pladur-y-otras-marcas "
    "comercializadoras construccion instaladores mantenimiento mudanzas obras-menores reformas "
    "tecnicos tiendas"
).split()

# Hotfrog no publica taxonomía cerrada: la categoría es texto libre en la URL. Estas son
# las que dieron listado con sentido (fontaneros, 2026-11-22) o son oficios/comercios habituales;
# cualquier otra palabra también se acepta («libre»).
CATEGORIAS_HOTFROG = (
    "fontaneros electricistas cerrajeros reformas pintores carpinteros albaniles jardineros "
    "limpieza mudanzas aire-acondicionado calefaccion peluquerias esteticas dentistas abogados "
    "gestorias asesorias inmobiliarias talleres restaurantes fotografos disenadores "
    "agencias-de-marketing academias psicologos fisioterapeutas veterinarios"
).split()

# --- utilidades ---------------------------------------------------------------------------------


def _slug(texto):
    s = comun.sin_tildes(str(texto or "")).lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def _limpio(s):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _ciudad(consulta):
    """Ciudad o provincia de la consulta (texto) o None. No se inventa nada."""
    for clave in ("municipio", "provincia"):
        v = consulta.get(clave)
        if v:
            return str(v)
    z = consulta.get("zona")
    if isinstance(z, dict) and z.get("nombre"):
        return str(z["nombre"]).split(",")[0].strip()
    return None


def _provincia(consulta):
    v = consulta.get("provincia")
    if v:
        return str(v)
    return _ciudad(consulta)


def _claves_categorias(consulta, validas=None):
    cats = consulta.get("categorias") or []
    if isinstance(cats, str):
        cats = [cats]
    cats = [_slug(c) for c in cats if c]
    if not cats and consulta.get("texto"):
        cats = [_slug(consulta["texto"])]
    if validas is not None:
        cats = [c for c in cats if c in validas]
    return [c for c in dict.fromkeys(cats) if c]


def _paginas(consulta):
    extra = consulta.get("extra") or {}
    try:
        n = int(extra.get("paginas", PAGINAS_POR_DEFECTO))
    except (TypeError, ValueError):
        n = PAGINAS_POR_DEFECTO
    return max(1, min(n, PAGINAS_MAXIMO))


def _limite(consulta):
    try:
        return max(1, int(consulta.get("limite") or 500))
    except (TypeError, ValueError):
        return 500


_AGREGADOR_NOMBRE = re.compile(
    r"presupuestos?[\s-]*(online|gratis|gratuitos?|sin compromiso|ya|web)|comparador|comparativa de|"
    r"directorio|portal de|gu[ií]a de (empresas|profesionales)|encuentra tu|busca(dor)? de|"
    r"p[aá]ginas? amarillas|habitissimo|cronoshare|top ?reformas|checkatrade|"
    r"\bpresupuestos?\b.*\b(online|web)\b", re.I)
_AGREGADOR_DOMINIO = (
    "habitissimo", "cronoshare", "paginasamarillas", "yelp.", "cylex", "infoisinfo", "tuugo",
    "milanuncios", "wallapop", "idealista", "fotocasa", "presupuestos", "comparador", "buscador",
    "directorio", "pymes.", "empresite", "einforma", "axesor", "expertos.", "doctoralia",
    "tripadvisor", "hotfrog", "qdq.", "facebook.", "instagram.", "linkedin.",
)


def es_agregador(nombre, web=None):
    """True si parece un agregador, comparador o directorio y no un negocio real (fuentes-directorios,
    trampas: "agregadores disfrazados de empresa"). Conservador: ante la duda, deja pasar."""
    if _AGREGADOR_NOMBRE.search(nombre or ""):
        return True
    dom = comun.norm_dominio(web) if web else None
    if dom and any(m in dom for m in _AGREGADOR_DOMINIO):
        return True
    return False


_MARCAS_DESAFIO = ("just a moment", "attention required", "client challenge", "incapsula",
                   "access denied", "are you a robot", "verifica que eres", "captcha-delivery")


def _es_muro(r):
    """El código HTTP miente (fuentes-directorios, trampas): se mira también título y tamaño."""
    if getattr(r, "muro", False) or comun.es_muro(r.texto, r.status):
        return True
    cabeza = (r.texto or "")[:6000].lower()
    m = re.search(r"<title>(.*?)</title>", cabeza, re.S)
    titulo = m.group(1) if m else ""
    if any(x in titulo for x in _MARCAS_DESAFIO):
        return True
    if len(r.texto or "") < 3000 and any(x in cabeza for x in _MARCAS_DESAFIO):
        return True
    return False


def _telefono_valido(t):
    """9 dígitos con prefijo 6/7/8/9, o +34 delante. Devuelve el texto tal cual lo da la fuente o ''."""
    solo = re.sub(r"\D", "", t or "")
    if solo.startswith("34") and len(solo) == 11:
        solo = solo[2:]
    if len(solo) == 9 and solo[0] in "6789":
        return (t or "").strip()
    return ""


def _pedir(url, fuente, resumen):
    """Una página. Devuelve texto o None, anotando el motivo en `resumen['fallo']`."""
    r = comun.http_get(url, pausa=PAUSA, cache_dias=7, robots=True)
    if _es_muro(r):
        resumen["fallo"] = "muro"
        comun.anotar_intento("buscar", fuente, "muro", "desafío o límite en %s (HTTP %s)" % (url, r.status))
        return None
    if not r.ok:
        resumen["fallo"] = r.error or ("HTTP %s" % r.status)
        res = "error"
        comun.anotar_intento("buscar", fuente, res, "%s: %s" % (url, resumen["fallo"]))
        return None
    return r.texto


# --- Habitissimo --------------------------------------------------------------------------------

_RE_ARTICULO = re.compile(r"<article\b")
_RE_LD = re.compile(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', re.S)
_RE_TEL_HAB = re.compile(r'data-href="tel:([^"]+)"')
_RE_ANIOS = re.compile(r"(\d+)\s+años? de experiencia", re.I)


def parsear_habitissimo(texto):
    """Tarjetas de un listado de Habitissimo -> lista de dicts (nombre, url, valoracion, ...).
    Pura, sin red."""
    out = []
    trozos = _RE_ARTICULO.split(texto or "")[1:]
    for trozo in trozos:
        negocio = None
        for m in _RE_LD.finditer(trozo):
            try:
                d = json.loads(m.group(1))
            except ValueError:
                continue
            tipo = d.get("@type") if isinstance(d, dict) else None
            tipos = tipo if isinstance(tipo, list) else [tipo]
            if "LocalBusiness" in tipos:
                negocio = d
                break
        if not negocio or not negocio.get("name"):
            continue
        url = negocio.get("url") or ""
        slug = url.rstrip("/").rsplit("/", 1)[-1] if "/pro/" in url else ""
        if not slug:
            continue
        tel = _RE_TEL_HAB.search(trozo)
        valor = negocio.get("aggregateRating") or {}
        desc = negocio.get("description") or ""
        anios = _RE_ANIOS.search(desc)
        zonas = [z.get("name") for z in (negocio.get("areaServed") or []) if isinstance(z, dict) and z.get("name")]
        servicios = []
        cat = (negocio.get("hasOfferCatalog") or {}).get("itemListElement") or []
        for it in cat:
            n = ((it or {}).get("itemOffered") or {}).get("name")
            if n:
                servicios.append(n)
        out.append({
            "nombre": _limpio(negocio["name"]), "url": url, "slug": slug,
            "telefono": _telefono_valido(tel.group(1)) if tel else "",
            "valoracion": valor.get("ratingValue"), "opiniones": valor.get("reviewCount"),
            "anios": int(anios.group(1)) if anios else None, "zonas": zonas, "servicios": servicios,
        })
    return out


def _buscar_habitissimo(consulta):
    try:
        yield from _buscar_habitissimo_i(consulta or {})
    except Exception as e:  # nunca lanza hacia fuera
        comun.anotar_intento("buscar", "habitissimo", "error", "%s: %s" % (type(e).__name__, e))


def _buscar_habitissimo_i(consulta):
    cats = _claves_categorias(consulta, set(OFICIOS_HABITISSIMO))
    if not cats:
        comun.anotar_intento("buscar", "habitissimo", "no_aplica",
                             "sin oficio válido: usa «cz categorias --fuente habitissimo texto»")
        return
    lugar = _slug(_provincia(consulta) or "")
    if not lugar:
        comun.anotar_intento("buscar", "habitissimo", "no_aplica", "falta la provincia (--zona o --provincia)")
        return
    limite, paginas = _limite(consulta), _paginas(consulta)
    visto, n = set(), 0
    for cat in cats:
        for pag in range(1, paginas + 1):
            url = "https://www.habitissimo.es/empresas/%s/%s" % (cat, lugar)
            if pag > 1:
                url += "/%d" % pag
            resumen = {}
            texto = _pedir(url, "habitissimo", resumen)
            if texto is None:
                break
            tarjetas = parsear_habitissimo(texto)
            if not tarjetas:
                comun.anotar_intento("buscar", "habitissimo", "miss", "sin tarjetas en %s" % url)
                break
            nuevas = 0
            descartadas = 0
            for t in tarjetas:
                if t["slug"] in visto:
                    continue
                visto.add(t["slug"])
                nuevas += 1
                if es_agregador(t["nombre"]):
                    descartadas += 1
                    continue
                reg = comun.registro_crudo(
                    nombre=t["nombre"], fuente="habitissimo", id_fuente=t["slug"], url_fuente=t["url"],
                    telefono_1=t["telefono"] or None, categoria=cat.replace("-", " "), categoria_fuente=cat,
                    provincia=(consulta.get("provincia") or None), municipio=(consulta.get("municipio") or None),
                    pais="ES", metodo="scrape_estructurado", fecha_dato=comun.hoy(),
                    licencia="sin licencia abierta: datos del directorio",
                    atribucion="habitissimo.es", es_persona_fisica=None, confianza_fuente=0.6,
                    extra={"valoracion": t["valoracion"], "opiniones": t["opiniones"],
                           "anios_experiencia": t["anios"], "zonas": t["zonas"],
                           "servicios": t["servicios"], "pagina_listado": url})
                yield reg
                n += 1
                if n >= limite:
                    comun.anotar_intento("buscar", "habitissimo", "hit", "limite alcanzado", n=n)
                    return
            comun.anotar_intento("buscar", "habitissimo", "hit" if nuevas else "miss",
                                 "%s: %d tarjetas, %d agregadores descartados" % (url, len(tarjetas), descartadas),
                                 n=nuevas)
            if len(tarjetas) < 10:
                break


def _categorias_habitissimo(texto):
    q = _slug(texto)
    if not q:
        return []
    palabras = [p for p in q.split("-") if len(p) > 2]
    out = []
    for c in OFICIOS_HABITISSIMO:
        if q in c or any(p in c or c in p for p in palabras):
            out.append({"clave": c, "etiqueta": c.replace("-", " "), "n": None})
    return out[:25]


# --- Hotfrog ------------------------------------------------------------------------------------

_RE_ENTIDAD = re.compile(r'class="surface entity[^"]*"')
_RE_TITULO = re.compile(r'entity-title[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_RE_DIR = re.compile(r'entity-address[^>]*>\s*<span>(.*?)</span>', re.S)
_RE_TEL_HF = re.compile(r'href="tel:([^"]+)"')
_RE_WEB_HF = re.compile(r'<a[^>]*has-icon--website[^>]*?href="([^"]+)"', re.S)
_RE_ETIQ = re.compile(r"<span>([^<]+)</span>")


def parsear_hotfrog(texto):
    """Bloques de empresa de un listado de Hotfrog -> lista de dicts. Pura, sin red."""
    out = []
    trozos = _RE_ENTIDAD.split(texto or "")[1:]
    for trozo in trozos:
        m = _RE_TITULO.search(trozo)
        if not m:
            continue
        href, nombre = m.group(1), _limpio(m.group(2))
        partes = href.strip("/").split("/")
        if len(partes) < 2 or partes[0] != "company" or not nombre:
            continue
        direccion = _limpio((_RE_DIR.search(trozo) or [None, ""])[1]) if _RE_DIR.search(trozo) else ""
        cp = municipio = provincia = calle = ""
        mm = re.search(r"^(.*?),?\s*(\d{5})\s+([^,]+?)(?:,\s*(.+))?$", direccion)
        if mm:
            calle, cp, municipio, provincia = (mm.group(1) or "").strip(" ,"), mm.group(2), mm.group(3).strip(), (mm.group(4) or "").strip()
        if calle and comun.sin_tildes(calle).lower() == comun.sin_tildes(municipio).lower():
            calle = ""
        tel = _RE_TEL_HF.search(trozo)
        web = _RE_WEB_HF.search(trozo)
        zona_etiquetas = trozo.split("entity-tags", 1)
        etiquetas = []
        if len(zona_etiquetas) > 1:
            fin = zona_etiquetas[1].find("</section>")
            etiquetas = [_limpio(x) for x in _RE_ETIQ.findall(zona_etiquetas[1][:fin if fin > 0 else 2000])]
        out.append({
            "nombre": nombre, "id": partes[1], "url": urllib.parse.urljoin("https://www.hotfrog.es/", href),
            "calle": calle, "cp": cp, "municipio": municipio, "provincia": provincia,
            "telefono": _telefono_valido(tel.group(1)) if tel else "",
            "web": _html.unescape(web.group(1)) if web else "", "etiquetas": etiquetas[:10],
        })
    return out


def _buscar_hotfrog(consulta):
    try:
        yield from _buscar_hotfrog_i(consulta or {})
    except Exception as e:
        comun.anotar_intento("buscar", "hotfrog", "error", "%s: %s" % (type(e).__name__, e))


def _buscar_hotfrog_i(consulta):
    cats = _claves_categorias(consulta)
    if not cats:
        comun.anotar_intento("buscar", "hotfrog", "no_aplica", "sin categoría (--cat o --texto)")
        return
    ciudad = _slug(_ciudad(consulta) or "")
    if not ciudad:
        comun.anotar_intento("buscar", "hotfrog", "no_aplica", "falta la ciudad (--zona, --provincia o municipio)")
        return
    limite, paginas = _limite(consulta), _paginas(consulta)
    visto, n = set(), 0
    for cat in cats:
        for pag in range(1, paginas + 1):
            url = "https://www.hotfrog.es/search/%s/%s" % (ciudad, cat)
            if pag > 1:
                url += "/%d" % pag
            resumen = {}
            texto = _pedir(url, "hotfrog", resumen)
            if texto is None:
                break
            bloques = parsear_hotfrog(texto)
            if not bloques:
                comun.anotar_intento("buscar", "hotfrog", "miss", "sin empresas en %s" % url)
                break
            nuevas = descartadas = 0
            for b in bloques:
                if b["id"] in visto:
                    continue
                visto.add(b["id"])
                nuevas += 1
                if es_agregador(b["nombre"], b["web"]):
                    descartadas += 1
                    continue
                reg = comun.registro_crudo(
                    nombre=b["nombre"], fuente="hotfrog", id_fuente=b["id"], url_fuente=b["url"],
                    direccion=b["calle"] or None, cp=b["cp"] or None, municipio=b["municipio"] or None,
                    provincia=(b["provincia"].title() if b["provincia"] else None), pais="ES",
                    telefono_1=b["telefono"] or None, web=b["web"] or None,
                    categoria=cat.replace("-", " "), categoria_fuente=cat,
                    metodo="scrape_estructurado", fecha_dato=comun.hoy(),
                    licencia="sin licencia abierta: datos del directorio", atribucion="hotfrog.es",
                    es_persona_fisica=None, confianza_fuente=0.5,
                    extra={"etiquetas": b["etiquetas"], "pagina_listado": url})
                yield reg
                n += 1
                if n >= limite:
                    comun.anotar_intento("buscar", "hotfrog", "hit", "limite alcanzado", n=n)
                    return
            comun.anotar_intento("buscar", "hotfrog", "hit" if nuevas else "miss",
                                 "%s: %d empresas, %d agregadores descartados" % (url, len(bloques), descartadas),
                                 n=nuevas)
            if len(bloques) < 10 or 'rel="next"' not in texto:
                break


def _categorias_hotfrog(texto):
    q = _slug(texto)
    if not q:
        return []
    palabras = [p for p in q.split("-") if len(p) > 2]
    out = [{"clave": c, "etiqueta": c.replace("-", " "), "n": None}
           for c in CATEGORIAS_HOTFROG if q in c or any(p in c or c in p for p in palabras)]
    if q not in [o["clave"] for o in out]:
        out.append({"clave": q, "etiqueta": "%s (texto libre: Hotfrog no tiene taxonomía cerrada)" % texto.strip(), "n": None})
    return out[:25]


# --- declaración de las dos fuentes -------------------------------------------------------------

FUENTES = {
    "habitissimo": {
        "META": {
            "id": "habitissimo", "nombre": "Habitissimo (directorio de profesionales del hogar)",
            "familia": "directorios", "paises": ["ES"],
            "da": ["nombre", "telefono", "categoria", "valoracion", "opiniones", "url_ficha"],
            "coste": "gratis", "requiere": [], "por_defecto": True,
            "licencia": "sin licencia abierta: datos de un directorio privado",
            "atribucion": "habitissimo.es",
            "condiciones": CONDICIONES_HABITISSIMO,
            "estado_prueba": "funciona-sin-clave (2026-11-22)",
            "notas": "Solo oficios del hogar. Teléfono solo en parte de las tarjetas; sin web ni email. "
                     "Tope de %d páginas, pausa %.1f s." % (PAGINAS_MAXIMO, PAUSA),
        },
        "buscar": _buscar_habitissimo, "categorias": _categorias_habitissimo,
    },
    "hotfrog": {
        "META": {
            "id": "hotfrog", "nombre": "Hotfrog España (directorio de empresas)",
            "familia": "directorios", "paises": ["ES"],
            "da": ["nombre", "direccion", "cp", "municipio", "telefono", "web", "categoria"],
            "coste": "gratis", "requiere": [], "por_defecto": True,
            "licencia": "sin licencia abierta: datos de un directorio privado",
            "atribucion": "hotfrog.es",
            "condiciones": CONDICIONES_HOTFROG,
            "estado_prueba": "funciona-sin-clave (2026-11-22)",
            "notas": "10 empresas por página; calle a menudo vacía; hay agregadores mezclados (se filtran). "
                     "Tope de %d páginas, pausa %.1f s." % (PAGINAS_MAXIMO, PAUSA),
        },
        "buscar": _buscar_hotfrog, "categorias": _categorias_hotfrog,
    },
}
