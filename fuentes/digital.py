"""Negocios digitales nativos (tienda online, SaaS, startups): tres fuentes en un fichero, FUENTES = {...}.

Que hace
    Un negocio digital no tiene ficha en un mapa, pero deja huellas tecnicas publicas que se leen con un
    GET sin navegador. Este fichero declara tres fuentes (se piden con --fuente):

    tiendas_es       Semilla de dominios (Tranco o Majestic) filtrada por TLD, sin ruido (administracion,
                     universidades, medios...) y opcionalmente por palabras del dominio. Cada dominio pasa
                     por una huella de plataforma (Shopify, WooCommerce, PrestaShop, Magento, Wix,
                     Squarespace) y, si es tienda, se leen sus datos publicos: Shopify /meta.json y
                     /products.json, WooCommerce /wp-json (Store API y namespaces de plugins). Los dominios
                     sin plataforma de tienda no se entregan (salvo extra.incluir_sin_plataforma=1).
    github_orgs      Organizaciones de GitHub por ubicacion (API REST de busqueda + /orgs/<login>): da el
                     email publico, la web, la ubicacion y la antiguedad que la propia organizacion publica.
    producthunt      Lanzamientos recientes del feed Atom de Product Hunt (nombre, lema, fecha, enlace).

    Cada registro lleva SEÑALES de negocio digital (plataforma, nº de productos, catalogo creciente o
    parado, tienda nueva, sin resenas, sin pixel, sin email marketing, org nueva, lanzamiento reciente).
    NO se inventa ningun contacto: solo entran los datos que la propia fuente publica (el email de una
    organizacion de GitHub si lo publica). Telefono, emails de contacto, redes y aviso legal los completa
    despues `cz web` desde la web del negocio.

Uso
    (cz buscar exige --zona, --provincia, --texto...: para no filtrar usa --texto "*")
    python3 scripts/cz.py buscar --fuente tiendas_es --texto "*" --limite 20
    python3 scripts/cz.py buscar --fuente tiendas_es --cat shopify woocommerce --texto moda --limite 30
    python3 scripts/cz.py buscar --fuente tiendas_es --provincia Sevilla --extra lista=majestic
    python3 scripts/cz.py buscar --fuente github_orgs --zona Madrid --limite 25
    python3 scripts/cz.py buscar --fuente producthunt --texto "*" --extra categoria=e-commerce --desde 2026-11-01
    Claves de --extra, tiendas_es:
      lista=tranco|majestic     (por defecto tranco)
      tld=es                    TLD a filtrar (por defecto el del pais; ES -> es)
      palabras=a,b,c            solo dominios que contengan alguna (por defecto: tienda, shop, store...;
                                palabras= vacio las desactiva). --texto o --cat sustituyen a las de por defecto
      rango_min=N rango_max=N   tramo del ranking (por defecto 20000 a 1000000: las pymes no estan arriba)
      max_sondeo=N              dominios que se miran como maximo (por defecto 4 x limite, tope 200)
      catalogo=0                no pide /products.json de Shopify (es lo que mas se limita)
      incluir_sin_plataforma=1  entrega tambien dominios sin plataforma de tienda reconocida
      pausa=S                   segundos entre dominios (por defecto 1.5)
    github_orgs: max_detalle=N (por defecto 25 sin token), pagina=N, minimo_repos=N (por defecto 3).
      Variable de entorno opcional GITHUB_TOKEN (sube el limite de 60 a 5000 peticiones/hora; nunca se
      escribe en ningun fichero).
    producthunt: categoria=<slug de Product Hunt>.

Ideas de: fuentes-hueco-ecommerce-b2b-digital-nativo.md
    §3.1 listas de dominios (Tranco, descarga por list_id, quitar \\r, Majestic con TldRank, CC BY 3.0,
         ruido en .es); §3.2 huellas de plataforma y trampas (Magento «mage/» falso, WooCommerce exige
         wp-content + confirmar con la Store API, redirecciones de Shopify, 429 local_rate_limited en
         /products.json, meta.json primero, x-shopid no fiable); §3.4 Product Hunt y GitHub orgs (60 req/h);
         §5 matriz «por qué ahora» (catalogo creciente/parado, tienda nueva, sin resenas/pixel/email
         marketing); §6 trampas 1-8 y 12-14. Descartado por la ficha y aqui tambien: Trustpilot, Amazon,
         Etsy, Beacons, Magento REST, PrestaShop /api, scraping de Instagram.
    Las fuentes de la receta con navegador (Confianza Online, Dealroom, Malt...) no entran: son
    «necesita-navegador» o «bloqueada» y no se salta ningun muro.
"""
import datetime
import html as _html
import json
import os
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep + "scripts")
import comun  # noqa: E402

DIAS_CADUCIDAD = 90          # contratos §8.9
DIAS_CADUCIDAD_LANZAMIENTO = 60
URL_TRANCO_API = "https://tranco-list.eu/api/lists/date/latest"
URL_TRANCO_DESCARGA = "https://tranco-list.eu/download/%s/1000000"
URL_MAJESTIC = "https://downloads.majestic.com/majestic_million.csv"
URL_GITHUB = "https://api.github.com"
URL_PH = "https://www.producthunt.com/feed"
MAX_BYTES_LISTA = 90_000_000
PAUSA_DOMINIOS = 1.5
PAUSA_CATALOGO = 5.0         # la ficha: /products.json se limita con 429 si se pide seguido (§3.2, §6.7)
RANGO_MIN = 20_000

PESOS = {"plataforma_ecommerce": 3, "catalogo_tamano": 4, "catalogo_creciente": 8, "catalogo_parado": 8,
         "tienda_nueva": 5, "sin_resenas": 6, "sin_pixel_meta": 5, "sin_email_marketing": 4,
         "tienda_con_contrasena": 3, "org_nueva": 5, "org_tecnica": 3, "lanzamiento_reciente": 7}

PLATAFORMAS = ("shopify", "woocommerce", "prestashop", "magento", "wix", "squarespace")
PLATAFORMAS_TIENDA = frozenset(("shopify", "woocommerce", "prestashop", "magento"))  # wix/squarespace: sin contrastar

PALABRAS_DEFECTO = ("tienda", "shop", "store", "boutique", "outlet", "moda", "ropa", "regalo", "comprar",
                    "joyeria", "deco", "online")
# Ruido que la ficha cita en .es (administracion, universidades, medios, adultos, juego). §3.1, §6.3
FRAGMENTOS_RUIDO = ("ayto", "ayuntamiento", "gobierno", "universidad", "diario", "periodico", "noticias",
                    "porn", "xxx", "sexo", "casino", "apuestas", "bet365", "gencat", "juntadeandalucia")
ETIQUETAS_RUIDO = frozenset(("gob", "edu", "ayto", "org", "com", "nom", "cat"))
APPS_RESENAS = ("judge.me", "okendo", "yotpo", "stamped", "loox", "trustpilot", "trustedshops",
                "trusted-shops", "opiniones-verificadas", "ekomi", "reviews.io", "feefo")
APPS_EMAIL = ("klaviyo", "omnisend", "mailchimp", "brevo", "sendinblue", "mailerlite", "activecampaign")
CONDICIONES_COMUNES = ("Solo lecturas GET de datos que cada negocio publica, con la pausa de comun.http_get y "
                       "respetando robots.txt. Sin contacto: lo completa `cz web`. En autonomos y negocios "
                       "unipersonales el email o telefono que aparezcan pueden ser personales: aplicar "
                       "RGPD/LSSI antes de cualquier contacto (cazaleads no envia nada).")

ULTIMO_ESTADO = {"fuente": "", "resultado": "", "motivo": "", "sondeados": 0, "entregados": 0,
                 "descartados": {}, "avisos": []}


def _reset_estado(fuente):
    ULTIMO_ESTADO.update(fuente=fuente, resultado="", motivo="", sondeados=0, entregados=0,
                         descartados={}, avisos=[])


def _desc(motivo):
    d = ULTIMO_ESTADO["descartados"]
    d[motivo] = d.get(motivo, 0) + 1


# ---------------------------------------------------------------------------
# Utilidades puras
# ---------------------------------------------------------------------------

def _fecha(s):
    """'2023-05-01T10:00:00+02:00' o '2023-05-01' -> date, o None."""
    try:
        return datetime.datetime.strptime(str(s or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _mas_dias(fecha, dias):
    d = _fecha(fecha)
    return (d + datetime.timedelta(days=dias)).isoformat() if d else ""


def _entero(v, defecto, minimo=0, maximo=None):
    try:
        n = int(str(v).strip())
    except (TypeError, ValueError):
        return defecto
    n = max(minimo, n)
    return min(n, maximo) if maximo else n


def _verdadero(v):
    return str(v).strip().lower() in ("1", "true", "si", "sí", "yes", "s")


def _falso(v):
    return str(v).strip().lower() in ("0", "false", "no", "n")


def _tld_de_pais(pais):
    p = (pais or "ES").strip().lower()
    return {"gb": "uk"}.get(p, p)


def _palabras(v):
    if str(v or "").strip() in ("*", ".", "-"):
        return []
    return [comun.sin_tildes(x).lower().strip() for x in re.split(r"[,\s]+", str(v or "")) if x.strip()]


def _hay_texto_si(*cadenas):
    return comun.sin_tildes(" ".join(str(c or "") for c in cadenas)).lower()


def senal(nombre, valor, url, hoy, fuente, caduca_dias=DIAS_CADUCIDAD, **extra):
    s = {"senal": nombre, "valor": str(valor), "peso": PESOS[nombre], "evidencia_url": url,
         "fuente": fuente, "fecha": hoy, "caduca": _mas_dias(hoy, caduca_dias)}
    s.update(extra)
    return s


# ---------------------------------------------------------------------------
# Lista de dominios (§3.1)
# ---------------------------------------------------------------------------

def parsear_tranco(texto, tld="es"):
    """CSV 'rango,dominio' (con \\r) -> [(rango, dominio)] de ese TLD, sin subdominios ni sub-TLD."""
    out = []
    sufijo = "." + tld
    for linea in (texto or "").splitlines():
        linea = linea.strip().strip("\r")
        if "," not in linea:
            continue
        r, _, d = linea.partition(",")
        d = d.strip().lower()
        if not r.isdigit() or not d.endswith(sufijo):
            continue
        out.append((int(r), d))
    return out


def parsear_majestic(texto, tld="es"):
    """CSV de Majestic Million -> [(rango_global, dominio, {tld_rank, prev_rank})] de ese TLD."""
    out = []
    cab = None
    for linea in (texto or "").splitlines():
        campos = linea.rstrip("\r").split(",")
        if cab is None:
            cab = {n.strip(): i for i, n in enumerate(campos)}
            if "Domain" not in cab or "TLD" not in cab or "GlobalRank" not in cab:
                return []
            continue
        try:
            if campos[cab["TLD"]].lower() != tld:
                continue
            extra = {}
            for k, n in (("TldRank", "tld_rank"), ("PrevGlobalRank", "rango_previo")):
                if k in cab and campos[cab[k]].isdigit():
                    extra[n] = int(campos[cab[k]])
            out.append((int(campos[cab["GlobalRank"]]), campos[cab["Domain"]].strip().lower(), extra))
        except (IndexError, ValueError):
            continue
    return out


def dominio_candidato(dominio, tld, palabras=None):
    """-> dominio registrable limpio, o None si es ruido. Sin subdominios (www.x.es -> x.es), sin
    sub-TLD (com.es, gob.es), sin administracion/universidad/medios/adultos (§3.1, §6.3)."""
    d = comun.norm_dominio(dominio)
    if not d or not d.endswith("." + tld):
        return None
    etiquetas = d.split(".")
    if len(etiquetas) != 2:
        return None
    nombre = etiquetas[0]
    if nombre in ETIQUETAS_RUIDO or len(nombre) < 3:
        return None
    base = comun.sin_tildes(nombre).lower()
    if any(f in base for f in FRAGMENTOS_RUIDO):
        return None
    if palabras and not any(p in base for p in palabras):
        return None
    return d


# ---------------------------------------------------------------------------
# Huellas y lecturas de tienda (§3.2)
# ---------------------------------------------------------------------------

def detectar_plataforma(cabeceras, html):
    """-> (plataforma, [evidencias]). plataforma '' si ninguna. Reglas de la ficha §3.2 con sus
    correcciones: Shopify por cabecera powered-by o cdn.shopify.com (x-shopid NO se usa); WooCommerce
    exige wp-content Y woocommerce; PrestaShop exige «var prestashop» o /modules/ps_; Magento exige
    «Magento_» o /static/version (NUNCA «mage/», coincide con «image/»)."""
    cab = {str(k).lower(): str(v) for k, v in (cabeceras or {}).items()}
    h = html or ""
    bajo = h.lower()
    if "shopify" in cab.get("powered-by", "").lower():
        return "shopify", ["cabecera powered-by: Shopify"]
    if "cdn.shopify.com" in bajo:
        return "shopify", ["cdn.shopify.com en el HTML"]
    if "wp-content" in bajo and "woocommerce" in bajo:
        return "woocommerce", ["wp-content + woocommerce en el HTML"]
    if "var prestashop" in bajo or "/modules/ps_" in bajo:
        return "prestashop", ["objeto JS prestashop o /modules/ps_"]
    if "Magento_" in h or "/static/version" in bajo:
        return "magento", ["modulos Magento_* o /static/version"]
    if "static.wixstatic.com" in bajo:
        return "wix", ["static.wixstatic.com (huella sin contrastar en tienda real)"]
    if "static1.squarespace.com" in bajo or 'content="squarespace' in bajo:
        return "squarespace", ["huella de Squarespace (sin contrastar en tienda real)"]
    return "", []


def senales_home(html):
    """Stack de marketing visible en la home: app de resenas, pixel de Meta, email marketing (§3.2, §5).
    Es lo que se ve en el HTML inicial: algo cargado despues por JavaScript no se ve."""
    bajo = (html or "").lower()
    resenas = next((a for a in APPS_RESENAS if a in bajo), "")
    email = next((a for a in APPS_EMAIL if a in bajo), "")
    pixel = "fbq(" in bajo or "connect.facebook.net" in bajo
    return {"resenas": resenas, "pixel_meta": pixel, "email_marketing": email,
            "gtm": "googletagmanager" in bajo, "pixel_tiktok": "analytics.tiktok" in bajo}


def titulo_home(html):
    """og:site_name o <title> de la home, recortado. '' si no hay."""
    h = html or ""
    m = re.search(r'<meta[^>]+property=["\']og:site_name["\'][^>]+content=["\']([^"\']{2,120})["\']', h, re.I)
    if not m:
        m = re.search(r"<title[^>]*>\s*([^<]{2,200}?)\s*</title>", h, re.I | re.S)
    if not m:
        return ""
    t = _html.unescape(" ".join(m.group(1).split()))
    t = re.split(r"\s[|\-–—·]\s", t)[0].strip()
    return t[:80]


def parsear_meta_shopify(j):
    """/meta.json -> dict o None si no tiene la forma de Shopify."""
    if not isinstance(j, dict) or ("published_products_count" not in j and "myshopify_domain" not in j):
        return None
    def n(k):
        v = j.get(k)
        return v if isinstance(v, int) else None
    return {"nombre": str(j.get("name") or "").strip(), "ciudad": str(j.get("city") or "").strip(),
            "provincia": str(j.get("province") or "").strip(), "pais": str(j.get("country") or "").strip().upper(),
            "moneda": str(j.get("currency") or "").strip(), "myshopify": str(j.get("myshopify_domain") or ""),
            "productos": n("published_products_count"), "colecciones": n("published_collections_count")}


def resumen_catalogo(j):
    """/products.json -> {n_muestra, creado_min, creado_max, actualizado_max, pct_disponible} o None."""
    prods = j.get("products") if isinstance(j, dict) else None
    if not isinstance(prods, list) or not prods:
        return None
    creados = [d for d in (_fecha(p.get("created_at")) for p in prods if isinstance(p, dict)) if d]
    actualizados = [d for d in (_fecha(p.get("updated_at")) for p in prods if isinstance(p, dict)) if d]
    variantes = [v for p in prods if isinstance(p, dict) for v in (p.get("variants") or []) if isinstance(v, dict)]
    disp = [v for v in variantes if v.get("available") is True]
    return {"n_muestra": len(prods),
            "creado_min": min(creados).isoformat() if creados else "",
            "creado_max": max(creados).isoformat() if creados else "",
            "actualizado_max": max(actualizados).isoformat() if actualizados else "",
            "pct_disponible": round(100.0 * len(disp) / len(variantes)) if variantes else None}


def _wp_de_texto(texto):
    """El /wp-json/ de un WordPress con muchas rutas pesa mas de 1 MB y se corta: nombre y namespaces
    van al principio, asi que se sacan con una expresion regular del JSON cortado."""
    m = re.search(r'"namespaces"\s*:\s*\[([^\]]*)\]', texto or "")
    if not m:
        return None
    nom = re.search(r'^\s*\{\s*"name"\s*:\s*"((?:[^"\\]|\\.)*)"', texto or "")
    try:
        nombre = json.loads('"%s"' % nom.group(1)) if nom else ""
    except ValueError:
        nombre = nom.group(1) if nom else ""
    return {"name": nombre, "namespaces": re.findall(r'"([^"]+)"', m.group(1)) and
            [x.replace("\\/", "/") for x in re.findall(r'"([^"]+)"', m.group(1))]}


def interpretar_wp(j):
    """/wp-json/ (dict, o su texto si el JSON vino cortado) -> {nombre, namespaces, pixel_meta,
    email_marketing, tiene_wc} o None."""
    if isinstance(j, str):
        j = _wp_de_texto(j)
    if not isinstance(j, dict) or not isinstance(j.get("namespaces"), list):
        return None
    ns = [str(x) for x in j["namespaces"]]
    unidos = " ".join(ns).lower()
    pixel = "pys/" in unidos or "pixelyoursite" in unidos or "facebook" in unidos
    email = next((a for a, clave in (("brevo", "mailin"), ("mailpoet", "mailpoet"), ("mailchimp", "mc4wp"),
                                     ("klaviyo", "klaviyo"), ("omnisend", "omnisend")) if clave in unidos), "")
    return {"nombre": str(j.get("name") or "").strip(), "namespaces": ns[:40], "pixel_meta": pixel,
            "email_marketing": email, "tiene_wc": any(x.startswith("wc/") for x in ns)}


def construir_senales(info, url, hoy):
    """Señales de negocio digital de una tienda (§5). info: plataforma, productos, catalogo (resumen),
    home (senales_home), ecommerce_visible (bool: la home se leyo completa), contrasena."""
    s = []
    plat = info.get("plataforma") or ""
    if plat:
        s.append(senal("plataforma_ecommerce", plat, url, hoy, "tiendas_es"))
    n = info.get("productos")
    if isinstance(n, int):
        s.append(senal("catalogo_tamano", "%d productos" % n, url, hoy, "tiendas_es", productos=n))
    cat = info.get("catalogo")
    ref = _fecha(hoy)
    if cat and ref:
        muestra = " (en una muestra de %d productos)" % cat["n_muestra"] if (
            isinstance(n, int) and cat["n_muestra"] < n) else ""
        cmax, amax, cmin = _fecha(cat.get("creado_max")), _fecha(cat.get("actualizado_max")), _fecha(cat.get("creado_min"))
        if cmax and (ref - cmax).days <= 60:
            s.append(senal("catalogo_creciente", "producto nuevo el %s%s" % (cmax.isoformat(), muestra),
                           url, hoy, "tiendas_es", producto_mas_reciente=cmax.isoformat()))
        elif amax and (ref - amax).days > 180:
            s.append(senal("catalogo_parado", "ultimo cambio de catalogo el %s%s" % (amax.isoformat(), muestra),
                           url, hoy, "tiendas_es", ultima_actualizacion=amax.isoformat()))
        if cmin and (ref - cmin).days <= 365 and not muestra:
            s.append(senal("tienda_nueva", "primer producto el %s" % cmin.isoformat(), url, hoy,
                           "tiendas_es", primer_producto=cmin.isoformat()))
    if info.get("contrasena"):
        s.append(senal("tienda_con_contrasena", "la tienda redirige a /password", url, hoy, "tiendas_es"))
    home = info.get("home")
    if home and info.get("ecommerce_visible") and plat in PLATAFORMAS_TIENDA:
        if not home["resenas"] and not info.get("resenas_wp"):
            s.append(senal("sin_resenas", "sin app de resenas en la home", url, hoy, "tiendas_es"))
        if not home["pixel_meta"] and not info.get("pixel_wp"):
            s.append(senal("sin_pixel_meta", "sin pixel de Meta en la home", url, hoy, "tiendas_es"))
        if not home["email_marketing"] and not info.get("email_wp"):
            s.append(senal("sin_email_marketing", "sin herramienta de email marketing en la home", url, hoy,
                           "tiendas_es"))
    return s


# ---------------------------------------------------------------------------
# Peticiones (todo por comun.http_get)
# ---------------------------------------------------------------------------

def _origen(url):
    p = urllib.parse.urlsplit(url)
    return "%s://%s" % (p.scheme or "https", p.netloc)


def _leer_home(dominio):
    """-> (Respuesta, motivo_error). Prueba https://dominio/ y luego https://www.dominio/."""
    motivo = ""
    for host in (dominio, "www." + dominio):
        r = comun.http_get("https://%s/" % host, cache_dias=7, pausa=1.0, robots=True, timeout=15,
                           max_bytes=1_500_000)
        if r.ok and r.texto:
            return r, ""
        if r.robots:
            return r, "robots.txt no permite leer la web"
        if r.muro:
            return r, "muro (%s)" % (r.status or "bloqueo")
        motivo = r.error or ("HTTP %s" % r.status)
    return r, "sin respuesta (%s)" % motivo


def _sondear_dominio(dominio, hoy, catalogo=True):
    """Huella + datos de tienda de un dominio. -> (info, motivo_descarte). info None si no se pudo leer."""
    r, motivo = _leer_home(dominio)
    if motivo:
        return None, motivo
    origen = _origen(r.url) if r.url else "https://" + dominio
    dom_final = comun.norm_dominio(r.url) or dominio
    plat, evid = detectar_plataforma(r.cabeceras, r.texto)
    info = {"dominio": dominio, "dominio_final": dom_final, "origen": origen, "plataforma": plat,
            "evidencias": evid, "home": senales_home(r.texto), "titulo": titulo_home(r.texto),
            "ecommerce_visible": not r.truncada, "productos": None, "colecciones": None, "catalogo": None,
            "meta": None, "wp": None, "avisos": [], "contrasena": "/password" in (r.url or ""),
            "confirmada": plat == "shopify"}
    if plat == "shopify":
        m = comun.http_get(origen + "/meta.json", cache_dias=7, pausa=1.0, robots=True, timeout=15)
        meta = parsear_meta_shopify(m.json()) if m.ok else None
        if meta:
            info["meta"] = meta
            info["productos"] = meta["productos"]
            info["colecciones"] = meta["colecciones"]
        else:
            info["avisos"].append("meta.json no disponible (%s)" % (m.error or "HTTP %s" % m.status))
        if catalogo:
            p = comun.http_get(origen + "/products.json", params={"limit": 250, "page": 1}, cache_dias=7,
                               pausa=PAUSA_CATALOGO, robots=True, timeout=25, max_bytes=8_000_000)
            if p.ok and p.json() is not None:
                info["catalogo"] = resumen_catalogo(p.json())
            elif p.status == 429 or "rate_limited" in (p.texto or ""):
                info["avisos"].append("Shopify limito /products.json (429): sin dato de catalogo parado/creciente")
            else:
                info["avisos"].append("products.json no disponible (%s)" % (p.error or "HTTP %s" % p.status))
    elif plat == "woocommerce":
        for ruta in ("/wp-json/wc/store/products", "/wp-json/wc/store/v1/products"):
            w = comun.http_get(origen + ruta, params={"per_page": 1}, cache_dias=7, pausa=1.0, robots=True, timeout=15)
            if w.ok and isinstance(w.json(), list):
                info["confirmada"] = True
                total = w.cabeceras.get("x-wp-total", "")
                if total.isdigit():
                    info["productos"] = int(total)
                break
        wp = comun.http_get(origen + "/wp-json/", cache_dias=7, pausa=1.0, robots=True, timeout=15,
                            max_bytes=1_500_000)
        ij = (interpretar_wp(wp.json()) or interpretar_wp(wp.texto)) if wp.ok else None
        if ij:
            info["wp"] = ij
            info["pixel_wp"] = ij["pixel_meta"]
            info["email_wp"] = ij["email_marketing"]
            if not info["confirmada"] and not ij["tiene_wc"]:
                # Trampa §6.5: «woocommerce» en el HTML de un WordPress que no vende.
                info["plataforma"] = "wordpress"
                info["avisos"].append("palabra woocommerce en el HTML pero sin Store API ni namespace wc/: no es tienda")
        elif not info["confirmada"]:
            info["avisos"].append("WooCommerce sin confirmar (Store API cerrada o bloqueada)")
    return info, ""


# ---------------------------------------------------------------------------
# Registro de tienda
# ---------------------------------------------------------------------------

def info_a_registro(info, lista, rango, hoy, atribucion, licencia, url_lista, extra_lista=None):
    """info de _sondear_dominio -> registro crudo (§3). Sin telefono ni email: lo completa `cz web`."""
    dominio = info["dominio"]
    meta = info.get("meta") or {}
    wp = info.get("wp") or {}
    web = "https://" + (info.get("dominio_final") or dominio)
    nombre = meta.get("nombre") or wp.get("nombre") or info.get("titulo") or dominio
    plat = info["plataforma"]
    url_ev = info["origen"] + ("/meta.json" if meta else "/")
    senales = construir_senales(info, url_ev, hoy)
    campos = dict(
        nombre=nombre, fuente="tiendas_es", id_fuente=dominio, url_fuente=url_lista, web=web, pais=None,
        categoria="tienda online (%s)" % plat if plat in PLATAFORMAS else "tienda online",
        categoria_fuente=plat, metodo="scrape_estructurado", fecha_dato=hoy, licencia=licencia,
        atribucion=atribucion, es_persona_fisica=None,
        confianza_fuente=0.7 if (plat == "shopify" and meta) else (0.6 if info.get("confirmada") else 0.4),
        senales=senales,
        extra={"plataforma": plat, "plataforma_confirmada": bool(info.get("confirmada")),
               "evidencias_huella": info.get("evidencias"), "lista": lista, "rango_lista": rango,
               "productos": info.get("productos"), "colecciones": info.get("colecciones"),
               "moneda": meta.get("moneda") or None, "myshopify": meta.get("myshopify") or None,
               "catalogo": info.get("catalogo"), "namespaces_wp": wp.get("namespaces"),
               "stack": {k: v for k, v in (info.get("home") or {}).items()}, "avisos": info.get("avisos"),
               "nota": "sin contacto: completar con `cz web`", **(extra_lista or {})})
    if meta.get("pais"):
        campos["pais"] = meta["pais"]
    if meta.get("ciudad"):
        campos["municipio"] = meta["ciudad"]
    if meta.get("provincia"):
        campos["provincia"] = meta["provincia"]
    campos = {k: v for k, v in campos.items() if v is not None}
    return comun.registro_crudo(**campos)


def _casa_zona(reg, consulta):
    """Filtra por provincia/municipio con lo que la tienda publica. Sin dato de lugar: se deja pasar."""
    prov = _hay_texto_si(consulta.get("provincia"))
    mun = _hay_texto_si(consulta.get("municipio"))
    if not prov and not mun:
        return True
    lugar = _hay_texto_si(reg.get("municipio"), reg.get("provincia"))
    if not lugar.strip():
        return True
    return all(x in lugar for x in (prov, mun) if x)


# ---------------------------------------------------------------------------
# Fuente: tiendas_es
# ---------------------------------------------------------------------------

def _cargar_lista(lista):
    """-> (filas [(rango, dominio, extra)], url_lista, atribucion, licencia, error)."""
    if lista == "majestic":
        r = comun.http_get(URL_MAJESTIC, cache_dias=30, pausa=1.0, robots=False, timeout=240,
                           max_bytes=MAX_BYTES_LISTA)
        if not r.ok or not r.texto:
            return [], URL_MAJESTIC, "", "", r.error or "HTTP %s" % r.status
        texto = r.texto
        if r.truncada and "\n" in texto:
            texto = texto[:texto.rfind("\n")]
        return (texto, URL_MAJESTIC, "Majestic Million (majestic.com), CC BY 3.0", "CC BY 3.0", "")
    api = comun.http_get(URL_TRANCO_API, cache_dias=1, pausa=1.0, robots=False)
    j = api.json() if api.ok else None
    if not isinstance(j, dict) or not j.get("list_id") or j.get("available") is False:
        return [], URL_TRANCO_API, "", "", (api.error or "Tranco no dio el identificador de la lista")
    lid = str(j["list_id"])
    if not re.match(r"^[A-Za-z0-9]{3,12}$", lid):
        return [], URL_TRANCO_API, "", "", "identificador de lista Tranco no valido"
    url = URL_TRANCO_DESCARGA % lid
    r = comun.http_get(url, cache_dias=30, pausa=1.0, robots=False, timeout=180, max_bytes=40_000_000)
    if not r.ok or not r.texto:
        return [], url, "", "", r.error or "HTTP %s" % r.status
    texto = r.texto
    if r.truncada and "\n" in texto:
        texto = texto[:texto.rfind("\n")]
    return (texto, url, "Tranco list (tranco-list.eu), lista %s" % lid, "uso libre citando Tranco", "")


def _candidatos(texto, lista, tld, palabras, rmin, rmax):
    """texto CSV -> [(rango, dominio, extra)] unicos, ordenados por rango, ya filtrados."""
    if lista == "majestic":
        filas = parsear_majestic(texto, tld)
    else:
        filas = [(r, d, {}) for r, d in parsear_tranco(texto, tld)]
    vistos, out = set(), []
    for rango, d, extra in sorted(filas, key=lambda x: x[0]):
        if rango < rmin or rango > rmax:
            continue
        dom = dominio_candidato(d, tld, palabras)
        if not dom or dom in vistos:
            continue
        vistos.add(dom)
        out.append((rango, dom, extra))
    return out


def _buscar_tiendas(consulta):
    t0 = time.time()
    _reset_estado("tiendas_es")
    entregados = 0
    try:
        consulta = consulta or {}
        extra = consulta.get("extra") or {}
        limite = _entero(consulta.get("limite"), 500, 1)
        lista = "majestic" if str(extra.get("lista") or "").lower() == "majestic" else "tranco"
        tld = (str(extra.get("tld") or "").strip(". ").lower()) or _tld_de_pais(consulta.get("pais"))
        pal_cat = [comun.sin_tildes(c).lower() for c in (consulta.get("categorias") or [])
                   if str(c).lower() not in PLATAFORMAS]
        if "palabras" in extra:
            palabras = _palabras(extra.get("palabras"))
        else:
            palabras = pal_cat or _palabras(consulta.get("texto")) or list(PALABRAS_DEFECTO)
        palabras = list(dict.fromkeys(palabras + _palabras(consulta.get("texto"))))
        rmin = _entero(extra.get("rango_min"), RANGO_MIN, 1)
        rmax = _entero(extra.get("rango_max"), 1_000_000, 1)
        max_sondeo = _entero(extra.get("max_sondeo"), min(limite * 4, 200), 1, 500)
        pausa = float(extra.get("pausa")) if str(extra.get("pausa") or "").replace(".", "", 1).isdigit() else PAUSA_DOMINIOS
        catalogo = not _falso(extra.get("catalogo", "1"))
        con_sin_plataforma = _verdadero(extra.get("incluir_sin_plataforma"))
        plataformas = [c.lower() for c in (consulta.get("categorias") or []) if str(c).lower() in PLATAFORMAS]
        hoy = comun.hoy()

        texto, url_lista, atrib, lic, error = _cargar_lista(lista)
        if error:
            ULTIMO_ESTADO.update(resultado="error", motivo="no se pudo bajar la lista %s: %s" % (lista, error))
            comun.anotar_intento("fuente", "tiendas_es", "error", ULTIMO_ESTADO["motivo"],
                                 segundos=time.time() - t0)
            return
        cands = _candidatos(texto, lista, tld, palabras, rmin, rmax)
        if not cands:
            ULTIMO_ESTADO.update(resultado="miss", motivo="ningun dominio .%s entre los rangos %d-%d con esas palabras"
                                 % (tld, rmin, rmax))
            comun.anotar_intento("fuente", "tiendas_es", "miss", ULTIMO_ESTADO["motivo"], segundos=time.time() - t0)
            return
        for rango, dom, extra_l in cands[:max_sondeo]:
            if entregados >= limite:
                break
            if ULTIMO_ESTADO["sondeados"]:
                time.sleep(pausa)
            ULTIMO_ESTADO["sondeados"] += 1
            info, motivo = _sondear_dominio(dom, hoy, catalogo)
            if info is None:
                _desc("no se pudo leer: " + motivo.split(" (")[0])
                if motivo.startswith("muro"):
                    comun.anotar_intento("sonda", "tiendas_es", "muro", "%s: %s" % (dom, motivo))
                continue
            if plataformas and info["plataforma"] not in plataformas:
                _desc("plataforma distinta de la pedida")
                continue
            if not plataformas and not con_sin_plataforma and info["plataforma"] not in PLATAFORMAS_TIENDA:
                _desc("sin plataforma de tienda reconocida")
                continue
            reg = info_a_registro(info, lista, rango, hoy, atrib, lic, url_lista, extra_l)
            pais_pedido = str(consulta.get("pais") or "").strip().upper()
            if pais_pedido and reg.get("pais") and reg["pais"].upper() != pais_pedido:
                _desc("pais de la tienda distinto del pedido")
                continue
            if not _casa_zona(reg, consulta):
                _desc("fuera de la provincia o municipio pedidos")
                continue
            yield reg
            entregados += 1
        ULTIMO_ESTADO["entregados"] = entregados
        res = "hit" if entregados else "miss"
        ULTIMO_ESTADO.update(resultado=res, motivo="" if entregados else "ninguno de los dominios sondeados era tienda")
        comun.anotar_intento("fuente", "tiendas_es", res,
                             "%s: %d candidatos, %d sondeados, descartes: %s" % (
                                 lista, len(cands), ULTIMO_ESTADO["sondeados"], ULTIMO_ESTADO["descartados"] or "ninguno"),
                             n=entregados, segundos=time.time() - t0)
    except Exception as ex:  # nunca hacia fuera
        ULTIMO_ESTADO.update(resultado="error", motivo="fallo inesperado: %s" % ex)
        try:
            comun.anotar_intento("fuente", "tiendas_es", "error", "fallo inesperado: %s" % ex, n=entregados)
        except Exception:
            pass


def _categorias_tiendas(texto):
    """Plataformas que casan con el texto; cualquier otra palabra sirve de filtro sobre el dominio."""
    q = comun.sin_tildes(texto or "").lower().strip()
    out = [{"clave": p, "etiqueta": "tiendas en %s" % p, "n": None}
           for p in PLATAFORMAS if q and (q in p or p in q)]
    if q:
        out.append({"clave": re.sub(r"\s+", "", q), "etiqueta": "dominios que contienen «%s» (texto libre)" % texto.strip(),
                    "n": None})
    return out


# ---------------------------------------------------------------------------
# Fuente: github_orgs (§3.4)
# ---------------------------------------------------------------------------

def _web_valida(blog):
    b = str(blog or "").strip()
    if not b or " " in b:
        return ""
    if not re.match(r"^https?://", b, re.I):
        b = "https://" + b
    u = comun.norm_url(b)
    d = comun.norm_dominio(u) if u else None
    if not d or d.endswith("github.com") or "." not in d:
        return ""
    return u


def org_a_registro(o, hoy, minimo_repos=3):
    """/orgs/<login> -> registro crudo, o None si no trae ninguna via de contacto (ni web ni email)."""
    if not isinstance(o, dict) or not o.get("login"):
        return None
    web = _web_valida(o.get("blog"))
    email = str(o.get("email") or "").strip().lower()
    if "@" not in email:
        email = ""
    if not web and not email:
        return None
    repos = o.get("public_repos") if isinstance(o.get("public_repos"), int) else None
    creada = str(o.get("created_at") or "")[:10]
    url = o.get("html_url") or "https://github.com/%s" % o["login"]
    senales = []
    if repos is not None:
        senales.append(senal("org_tecnica", "%d repositorios publicos" % repos, url, hoy, "github_orgs", repos=repos))
    d, ref = _fecha(creada), _fecha(hoy)
    if d and ref and (ref - d).days <= 365:
        senales.append(senal("org_nueva", "organizacion creada el %s" % creada, url, hoy, "github_orgs", creada=creada))
    redes = {"github": url}
    if o.get("twitter_username"):
        redes["twitter"] = "https://twitter.com/%s" % o["twitter_username"]
    campos = dict(
        nombre=str(o.get("name") or o["login"]).strip(), fuente="github_orgs", id_fuente=str(o["login"]),
        url_fuente=url, web=web or None, email=email or None, redes=redes,
        categoria="empresa tecnica / software", categoria_fuente="github organization",
        metodo="api", fecha_dato=creada or hoy, licencia="Terminos de la API de GitHub; dato que la organizacion publica",
        atribucion="GitHub (api.github.com)", es_persona_fisica=None, senales=senales, confianza_fuente=0.6,
        extra={"ubicacion": o.get("location"), "descripcion": (o.get("description") or "")[:200] or None,
               "public_repos": repos, "seguidores": o.get("followers"), "creada": creada or None,
               "email_publicado_por_la_organizacion": bool(email)})
    return comun.registro_crudo(**{k: v for k, v in campos.items() if v is not None})


def construir_consulta_github(consulta, hoy=None):
    """consulta -> cadena q de /search/users."""
    consulta = consulta or {}
    extra = consulta.get("extra") or {}
    zona = consulta.get("zona") or {}
    lugar = (consulta.get("municipio") or consulta.get("provincia")
             or (str(zona.get("nombre") or "").split(",")[0].strip()) or "")
    if not lugar:
        lugar = {"ES": "Spain"}.get((consulta.get("pais") or "ES").upper(), consulta.get("pais") or "Spain")
    partes = ["type:org", 'location:"%s"' % lugar if " " in lugar else "location:%s" % lugar,
              "repos:>%d" % _entero(extra.get("minimo_repos"), 3, 0)]
    d = _fecha(consulta.get("desde"))
    if d:
        partes.append("created:>=%s" % d.isoformat())
    if _palabras(consulta.get("texto")):
        partes.append(str(consulta["texto"]).strip())
    return " ".join(partes)


def _cabeceras_github():
    cab = {"Accept": "application/vnd.github+json"}
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        cab["Authorization"] = "Bearer " + tok
    return cab


def _limite_github(r):
    rem = r.cabeceras.get("x-ratelimit-remaining", "")
    return r.status in (403, 429) or (rem.isdigit() and int(rem) <= 1)


def _buscar_github(consulta):
    t0 = time.time()
    _reset_estado("github_orgs")
    entregados = 0
    try:
        consulta = consulta or {}
        extra = consulta.get("extra") or {}
        limite = _entero(consulta.get("limite"), 500, 1)
        con_token = bool(os.environ.get("GITHUB_TOKEN"))
        max_det = _entero(extra.get("max_detalle"), 100 if con_token else 25, 1, 300)
        hoy = comun.hoy()
        q = construir_consulta_github(consulta)
        cab = _cabeceras_github()
        r = comun.http_get(URL_GITHUB + "/search/users", params={"q": q, "per_page": min(100, max_det),
                           "page": _entero(extra.get("pagina"), 1, 1)}, cabeceras=cab, cache_dias=1,
                           pausa=2.0, robots=False)
        j = r.json() if r.ok else None
        if not isinstance(j, dict) or not isinstance(j.get("items"), list):
            motivo = ("limite de la API de GitHub (60 peticiones/hora sin token; usa GITHUB_TOKEN)"
                      if (r.status in (403, 429) or r.muro) else (r.error or "respuesta inesperada de GitHub"))
            ULTIMO_ESTADO.update(resultado="muro" if r.muro or r.status in (403, 429) else "error", motivo=motivo)
            comun.anotar_intento("fuente", "github_orgs", ULTIMO_ESTADO["resultado"], motivo, segundos=time.time() - t0)
            return
        items = [i for i in j["items"] if isinstance(i, dict) and i.get("login") and i.get("type") == "Organization"]
        ULTIMO_ESTADO["avisos"].append("%s organizaciones en total para «%s»" % (j.get("total_count"), q))
        for it in items[:max_det]:
            if entregados >= limite:
                break
            ULTIMO_ESTADO["sondeados"] += 1
            d = comun.http_get("%s/orgs/%s" % (URL_GITHUB, urllib.parse.quote(str(it["login"]), safe="")),
                               cabeceras=cab, cache_dias=7, pausa=2.0, robots=False)
            if _limite_github(d) and not d.ok:
                motivo = "limite de la API de GitHub alcanzado (sin token son 60 peticiones/hora)"
                ULTIMO_ESTADO["avisos"].append(motivo)
                comun.anotar_intento("sonda", "github_orgs", "muro", motivo, n=entregados)
                break
            if not d.ok:
                _desc("organizacion sin respuesta")
                continue
            reg = org_a_registro(d.json(), hoy)
            if reg is None:
                _desc("sin web ni email publicos")
                continue
            yield reg
            entregados += 1
            if _limite_github(d):
                ULTIMO_ESTADO["avisos"].append("quedan 0 o 1 peticiones de GitHub: se para aqui")
                break
        ULTIMO_ESTADO["entregados"] = entregados
        res = "hit" if entregados else "miss"
        ULTIMO_ESTADO.update(resultado=res, motivo="" if entregados else "ninguna organizacion con web o email publico")
        comun.anotar_intento("fuente", "github_orgs", res, "%d organizaciones leidas, descartes: %s" % (
            ULTIMO_ESTADO["sondeados"], ULTIMO_ESTADO["descartados"] or "ninguno"), n=entregados,
            segundos=time.time() - t0)
    except Exception as ex:
        ULTIMO_ESTADO.update(resultado="error", motivo="fallo inesperado: %s" % ex)
        try:
            comun.anotar_intento("fuente", "github_orgs", "error", "fallo inesperado: %s" % ex, n=entregados)
        except Exception:
            pass


def _categorias_github(texto):
    return []


# ---------------------------------------------------------------------------
# Fuente: producthunt (§3.4)
# ---------------------------------------------------------------------------

_NS_ATOM = "{http://www.w3.org/2005/Atom}"


def parsear_feed_ph(texto):
    """Atom de Product Hunt -> [{id, titulo, lema, url, publicado}]. El autor (una persona) NO se lee."""
    try:
        raiz = ET.fromstring((texto or "").encode("utf-8"))
    except ET.ParseError:
        return []
    out = []
    for e in raiz.findall(_NS_ATOM + "entry"):
        ident = (e.findtext(_NS_ATOM + "id") or "").strip()
        titulo = " ".join((e.findtext(_NS_ATOM + "title") or "").split())
        link = e.find(_NS_ATOM + "link")
        url = (link.get("href") if link is not None else "") or ""
        cont = _html.unescape(e.findtext(_NS_ATOM + "content") or "")
        m = re.search(r"<p>\s*(.*?)\s*</p>", cont, re.S | re.I)
        lema = " ".join(re.sub(r"<[^>]+>", "", m.group(1)).split()) if m else ""
        if not ident or not titulo:
            continue
        out.append({"id": ident.rsplit("/", 1)[-1] if "Post/" in ident else ident, "titulo": titulo,
                    "lema": lema[:300], "url": url.split("?")[0], "publicado": (e.findtext(_NS_ATOM + "published") or "")[:10]})
    return out


def entrada_ph_a_registro(e, hoy, categoria=""):
    url = e["url"] or "https://www.producthunt.com"
    sen = [senal("lanzamiento_reciente", "lanzado el %s en Product Hunt" % e["publicado"], url,
                 e["publicado"] or hoy, "producthunt", caduca_dias=DIAS_CADUCIDAD_LANZAMIENTO, lema=e["lema"])]
    return comun.registro_crudo(
        nombre=e["titulo"], fuente="producthunt", id_fuente="Post/" + e["id"], url_fuente=url,
        categoria=categoria or "producto digital / startup", categoria_fuente=categoria or "feed general",
        metodo="scrape_estructurado", fecha_dato=e["publicado"] or hoy,
        licencia="Feed publico de Product Hunt", atribucion="Product Hunt (producthunt.com)",
        es_persona_fisica=None, senales=sen, confianza_fuente=0.5,
        extra={"lema": e["lema"], "nota": "el feed no trae web, email ni pais: completar con `cz web` buscando la web del producto"})


def _buscar_ph(consulta):
    t0 = time.time()
    _reset_estado("producthunt")
    n = 0
    try:
        consulta = consulta or {}
        extra = consulta.get("extra") or {}
        limite = _entero(consulta.get("limite"), 500, 1)
        cat = re.sub(r"[^a-z0-9\-]", "", str(extra.get("categoria") or (consulta.get("categorias") or [""])[0] or "").lower())
        params = {"category": cat} if cat else None
        r = comun.http_get(URL_PH, params=params, cache_dias=1, pausa=2.0, robots=True, timeout=25)
        if not r.ok:
            res = "muro" if r.muro else "error"
            motivo = "robots.txt no permite el feed" if r.robots else (r.error or "HTTP %s" % r.status)
            ULTIMO_ESTADO.update(resultado=res, motivo=motivo)
            comun.anotar_intento("fuente", "producthunt", res, motivo, segundos=time.time() - t0)
            return
        entradas = parsear_feed_ph(r.texto)
        if not entradas:
            ULTIMO_ESTADO.update(resultado="error", motivo="el feed no tiene la forma esperada")
            comun.anotar_intento("fuente", "producthunt", "error", ULTIMO_ESTADO["motivo"], segundos=time.time() - t0)
            return
        desde, hasta = consulta.get("desde") or "", consulta.get("hasta") or ""
        q = "" if str(consulta.get("texto") or "").strip() in ("*", ".", "-") else _hay_texto_si(consulta.get("texto")).strip()
        hoy = comun.hoy()
        for e in entradas:
            ULTIMO_ESTADO["sondeados"] += 1
            if (desde and e["publicado"] < desde) or (hasta and e["publicado"] > hasta):
                _desc("fuera del rango de fechas")
                continue
            if q and q not in _hay_texto_si(e["titulo"], e["lema"]):
                _desc("no contiene el texto pedido")
                continue
            yield entrada_ph_a_registro(e, hoy, cat)
            n += 1
            if n >= limite:
                break
        ULTIMO_ESTADO["entregados"] = n
        res = "hit" if n else "miss"
        ULTIMO_ESTADO.update(resultado=res, motivo="" if n else "ningun lanzamiento cumple el filtro")
        comun.anotar_intento("fuente", "producthunt", res, "%d entradas en el feed" % len(entradas), n=n,
                             segundos=time.time() - t0)
    except Exception as ex:
        ULTIMO_ESTADO.update(resultado="error", motivo="fallo inesperado: %s" % ex)
        try:
            comun.anotar_intento("fuente", "producthunt", "error", "fallo inesperado: %s" % ex, n=n)
        except Exception:
            pass


CATEGORIAS_PH = ("e-commerce", "saas", "developer-tools", "artificial-intelligence", "marketing", "productivity",
                 "design-tools", "fintech", "no-code", "analytics")


def _categorias_ph(texto):
    q = comun.sin_tildes(texto or "").lower().strip().replace(" ", "-")
    return [{"clave": c, "etiqueta": "Product Hunt: %s" % c, "n": None} for c in CATEGORIAS_PH if q and (q in c or c in q)]


# ---------------------------------------------------------------------------
# Declaracion de las fuentes
# ---------------------------------------------------------------------------

FUENTES = {
    "tiendas_es": {
        "META": {
            "id": "tiendas_es", "nombre": "Tiendas online (semilla Tranco/Majestic + huella de plataforma)",
            "familia": "digital", "paises": ["ES", "*"],
            "da": ["nombre", "web", "municipio", "provincia", "senales"],
            "coste": "gratis", "requiere": [], "por_defecto": False,
            "licencia": "Tranco: uso libre citando; Majestic Million: CC BY 3.0; datos de tienda: los que cada negocio publica",
            "atribucion": "Tranco list (tranco-list.eu) o Majestic Million (majestic.com)",
            "condiciones": CONDICIONES_COMUNES + " Shopify limita /products.json (429): una pagina por tienda y 5 s de pausa.",
            "estado_prueba": "funciona-sin-clave (2026-11-22): Tranco y Majestic bajan; 7 tiendas reales leidas (Shopify, WooCommerce, PrestaShop). Muchas homes de Shopify pesan >1,5 MB y se cortan: entonces no se afirma «sin resenas/pixel/email».",
            "notas": "Ciudad y provincia solo en tiendas Shopify (meta.json). Instagram, Trustpilot, Amazon, Etsy "
                     "quedan fuera. Las huellas de Wix y Squarespace no estan contrastadas: no se entregan salvo "
                     "extra.incluir_sin_plataforma=1. «Sin resenas/pixel/email marketing» solo mira el HTML inicial.",
        },
        "buscar": _buscar_tiendas, "categorias": _categorias_tiendas,
    },
    "github_orgs": {
        "META": {
            "id": "github_orgs", "nombre": "Organizaciones de GitHub (SaaS y empresas tecnicas)",
            "familia": "digital", "paises": ["*"],
            "da": ["nombre", "web", "email", "redes", "senales"],
            "coste": "gratis", "requiere": [], "por_defecto": False,
            "licencia": "Terminos de la API de GitHub; datos que la organizacion publica",
            "atribucion": "GitHub (api.github.com)",
            "condiciones": CONDICIONES_COMUNES + " 60 peticiones/hora sin token; GITHUB_TOKEN opcional (5000).",
            "estado_prueba": "funciona-sin-clave (2026-11-22): 4 organizaciones de Madrid con web (3 con email) en 8,6 s; sin token son 60 peticiones/hora.",
            "notas": "Busca type:org por ubicacion. Las organizaciones sin web ni email publicos se descartan. "
                     "public_repos esta inflado en cuentas formativas.",
        },
        "buscar": _buscar_github, "categorias": _categorias_github,
    },
    "producthunt": {
        "META": {
            "id": "producthunt", "nombre": "Product Hunt (lanzamientos recientes)",
            "familia": "digital", "paises": ["*"],
            "da": ["nombre", "senales"],
            "coste": "gratis", "requiere": [], "por_defecto": False,
            "licencia": "Feed publico de Product Hunt", "atribucion": "Product Hunt (producthunt.com)",
            "condiciones": CONDICIONES_COMUNES + " Se ignora el autor del feed (es una persona).",
            "estado_prueba": "funciona-sin-clave (2026-11-22): feed Atom de 50 entradas; el parametro category parece ignorarse en parte.",
            "notas": "50 entradas como mucho. Sin email, web ni pais; sesgo anglosajon.",
        },
        "buscar": _buscar_ph, "categorias": _categorias_ph,
    },
}
