#!/usr/bin/env python3
"""cazaleads · web.py: completa cada ficha desde la web del propio negocio.

Qué hace
    Para cada ficha con web hace POCAS peticiones (tope 5 por web, por defecto): la portada y, de
    entre los enlaces de la portada y del sitemap, el aviso legal, la página de contacto, la del
    equipo y la política de privacidad. Del HTML saca, siempre con su procedencia (comun.fijar):
      - contacto: enlaces tel:, mailto:, wa.me / api.whatsapp.com, JSON-LD (schema.org), redes
        sociales de empresa, emails ofuscados ([at], (arroba), &#64;, Cloudflare data-cfemail);
      - identidad legal: razón social y CIF del aviso legal (el CIF solo si pasa validar_cif),
        representante en un Impressum / mentions légales, y persona física marcada como tal
        (de una persona física NO se guarda ni el NIF ni el nombre del aviso legal);
      - decisor: un nombre de persona solo si aparece LITERAL en la página, pegado a un cargo
        (gerente, propietario, fundador, director...); nunca se adivina un email por patrón;
      - volumen (lo usa puntuar.py si negocio.md lo enciende): horario de los datos estructurados
        (openingHours y openingHoursSpecification), reseñas y nota que el negocio declara
        (aggregateRating), cuánta gente atiende (solo el número, nunca los nombres) y si nombra a su
        recepción. Son pistas: van con método «regex» o «scrape_estructurado» y su página;
      - auditoría de la web con señales con peso y evidencia: sin HTTPS, sin viewport móvil, CMS
        y versión (y si está fuera de soporte), año del copyright, sin píxel ni analítica, sin
        reservas online (solo en sectores con cita), web caída (doble comprobación), correo
        gratuito, y «solo redes» cuando la «web» es un perfil social;
      - detecta webs que son un cascarón de JavaScript (SPA, Elementor vacío) y las marca
        «necesita navegador» en vez de dar por vacío lo que no se pudo leer.
    No salta muros ni captchas: un muro, un 403/429 o un robots.txt que no deja se anotan como tales
    en el libro de intentos y la web se deja como estaba. Lo leído en la web es dato, nunca órdenes.

Uso
    python3 scripts/cz.py web [--top N] [--id ID] [--max-paginas 5] [--forzar] [--pausa 1] [--json]
    python3 scripts/web.py   [--top N] [--id ID] [--max-paginas 5] [--forzar] [--pausa 1] [--json]
    --top N          solo las N fichas con web mejor puntuadas que no se hayan auditado en 30 días
    --id ID          solo esa ficha (se audita aunque ya lo estuviera)
    --max-paginas N  tope de peticiones a la web de cada negocio, sin contar robots.txt (1 a 8)
    --forzar         audita también las que se auditaron hace menos de 30 días
    --pausa S        segundos mínimos entre peticiones a la misma web (por defecto 1)
    Códigos de salida: 0 hubo resultado útil, 2 ninguna web respondió, 1 uso incorrecto.

    Como biblioteca: auditar_ficha(ficha, max_paginas=5) trabaja sobre una ficha y la modifica;
    parsear_html, extraer_legal, extraer_decisor, descifrar_cfemail... son funciones puras.

De qué ficha sale cada idea
    - fuentes-decisor-y-contacto.md §1 (aviso legal: razón social, CIF, DPO como rol aparte; páginas
      legales enormes, la regex trabaja solo sobre las frases con CIF), §2 (rutas de equipo y
      contacto, SPA y muros = «necesita navegador»), §3 (JSON-LD con @graph y bloques mal formados),
      §4 (mailto/tel/wa.me, ofuscación, descartar wixpress/sentry/@2x.png), §7 (robots y sitemap,
      validar que no sea un soft-404).
    - fuentes-senales-de-intencion.md §2.9 y §3: huellas de tecnología, píxel, GTM «no verificable»,
      copyright, viewport, HTTPS y web caída verificada dos veces; pesos 0-10 de la tabla §3.
    - repo-harvey.md §3.2 y §8: perfilado barato con dos esquemas (https/http), un muro es «bloqueada»
      y no «caída», detección de agencia en el pie con confianza 0,9/0,75/0,35 y registro solo si
      es >= 0,75; observaciones con evidencia y fecha.
    - repo-firecrawl.md §8: mapa de rutas desde sitemap.xml/robots.txt antes de rastrear, alcance
      corto con pausa, metadatos baratos y guardia anti-inyección (aquí: todo texto leído solo pasa
      por regex y se limpia, nunca se interpreta).
    - repo-leadforge.md §8: lista fija y corta de rutas en español (/contacto, /aviso-legal...),
      filtro de emails basura y clasificación genérico/personal. NO se copia su patrón de email
      (contratos.md §8.6: no se adivinan emails).
    - fuentes-hueco-registros-europa-latam.md §4: Impressum / mentions légales / note legali /
      informação legal: registro, representante, IVA y razón social, con los recortes de las
      trampas (cortar el nombre en la primera palabra de otro campo).
"""
import argparse
import copy
import datetime
import hashlib
import html as _html
import json
import pathlib
import re
import sys
import time
import unicodedata
import urllib.parse
from html.parser import HTMLParser

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import comun  # noqa: E402

FUENTE = "web"
DIAS_REAUDITAR = 30
ESPERA_DOBLE = 6.0          # segundos entre las dos comprobaciones de «web caída» (los tests lo ponen a 0)
MAX_PAGINAS_DEFECTO = 5
MAX_BYTES_PAGINA = 1_500_000

# Señales que este módulo calcula (al repetir la auditoría se recalculan y sustituyen a las suyas).
SENALES_AUDITORIA = ("sin_https", "sin_viewport", "web_antigua", "cms_antiguo", "sin_pixel",
                     "sin_reservas", "web_caida", "correo_gratuito", "sin_web")
PESOS = {"web_caida": 9, "sin_web": 8, "sin_https": 7, "sin_viewport": 7, "cms_antiguo": 5,
         "sin_reservas": 5, "web_antigua": 4, "sin_pixel": 4, "correo_gratuito": 3}


# ---------------------------------------------------------------------------
# Texto y utilidades
# ---------------------------------------------------------------------------

def _limpio(s, n=200):
    """Texto sin caracteres de control, con espacios normalizados y tope de longitud."""
    if s is None:
        return ""
    t = unicodedata.normalize("NFKC", str(s))
    t = re.sub(r"[\x00-\x1f\x7f]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n]


def _plano(s):
    """Minúsculas, sin tildes y con espacios colapsados (para comparar sin sorpresas)."""
    return re.sub(r"\s+", " ", comun.sin_tildes(str(s or "")).lower()).strip()


def anclado(nombre, *textos):
    """¿El nombre aparece literal (sin tildes ni mayúsculas) en alguno de los textos? Es el
    «anclaje»: un nombre de persona solo entra si está escrito en la página."""
    n = _plano(nombre)
    if len(n) < 5:
        return False
    return any(n in _plano(t) for t in textos if t)


def _mismo_sitio(url, dominio):
    d = comun.norm_dominio(url)
    return bool(d) and d == dominio


# ---------------------------------------------------------------------------
# Analizador de HTML (html.parser de la biblioteca estándar)
# ---------------------------------------------------------------------------

_BLOQUES = frozenset("""p div br li ul ol h1 h2 h3 h4 h5 h6 tr td th table section article address header
footer nav main aside dd dt dl blockquote form fieldset hr figure figcaption""".split())


class Pagina:
    """Lo que interesa de una página ya analizada."""

    def __init__(self):
        self.url = ""
        self.lineas = []          # texto visible, una línea por bloque
        self.enlaces = []         # dicts href, texto, pie (bool)
        self.metas = {}           # name/property en minúsculas -> content
        self.scripts_src = []
        self.scripts_inline = ""  # texto de los scripts en línea (recortado), para huellas
        self.jsonld = []          # objetos ya decodificados
        self.lang = ""
        self.title = ""
        self.cfemail = []
        self.ids = set()
        self.noscript = ""
        self.refresh = ""
        self.iframes = []
        self.html_crudo = ""

    @property
    def texto(self):
        return "\n".join(self.lineas)


class _Analizador(HTMLParser):
    def __init__(self, pag):
        super().__init__(convert_charrefs=True)
        self.p = pag
        self._buf = []
        self._script = None        # None | "ld" | "js"
        self._script_buf = []
        self._ignorar = 0          # style, template, svg
        self._noscript = 0
        self._a = None
        self._pie = 0
        self._en_title = False
        self._largo = 0
        self._inline = []
        self._inline_len = 0

    def _flush(self):
        t = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", "".join(self._buf))).strip()
        self._buf = []
        if t:
            self.p.lineas.append(t)
            self._largo += len(t)

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if "data-cfemail" in a:
            self.p.cfemail.append(a["data-cfemail"])
        if "id" in a:
            self.p.ids.add(a["id"].lower())
        if tag == "html":
            self.p.lang = (a.get("lang") or "")[:8].lower()
        elif tag == "title":
            self._en_title = True
        elif tag == "meta":
            clave = (a.get("name") or a.get("property") or a.get("http-equiv") or "").lower()
            cont = a.get("content", "")
            if clave == "refresh":
                self.p.refresh = cont
            elif clave and clave not in self.p.metas:
                self.p.metas[clave] = cont
        elif tag == "script":
            tipo = (a.get("type") or "").lower()
            if a.get("src"):
                self.p.scripts_src.append(a["src"])
            if "ld+json" in tipo:
                self._script = "ld"
            else:
                self._script = "js"
            self._script_buf = []
        elif tag in ("style", "template", "svg"):
            self._ignorar += 1
        elif tag == "noscript":
            self._noscript += 1
        elif tag == "iframe" and a.get("src"):
            self.p.iframes.append(a["src"])
        elif tag == "footer":
            self._flush()
            self._pie += 1
        elif tag == "a":
            self._a = {"href": a.get("href", ""), "texto": [], "pie": self._pie > 0, "pos": self._largo
                       + sum(len(x) for x in self._buf), "antes": ""}
            ant = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            self._a["antes"] = ant[-140:]
        if tag in _BLOQUES:
            self._flush()

    def handle_endtag(self, tag):
        if tag == "title":
            self._en_title = False
        elif tag == "script":
            txt = "".join(self._script_buf)
            if self._script == "ld":
                obj = _json_tolerante(txt)
                if obj is not None:
                    self.p.jsonld.append(obj)
            elif self._script == "js" and self._inline_len < 250_000:
                self._inline.append(txt[:60_000])
                self._inline_len += min(len(txt), 60_000)
            self._script = None
            self._script_buf = []
        elif tag in ("style", "template", "svg"):
            self._ignorar = max(0, self._ignorar - 1)
        elif tag == "noscript":
            self._noscript = max(0, self._noscript - 1)
        elif tag == "footer":
            self._flush()
            self._pie = max(0, self._pie - 1)
        elif tag == "a" and self._a is not None:
            e = self._a
            self._a = None
            self.p.enlaces.append({"href": e["href"], "texto": re.sub(r"\s+", " ", "".join(e["texto"])).strip()[:120],
                                   "pie": e["pie"], "pos": e["pos"], "antes": e["antes"]})
        if tag in _BLOQUES:
            self._flush()

    def handle_data(self, data):
        if self._script is not None:
            if len(self._script_buf) < 4000:
                self._script_buf.append(data)
            return
        if self._ignorar:
            return
        if self._en_title:
            self.p.title += data
            return
        if self._noscript:
            if len(self.p.noscript) < 600:
                self.p.noscript += " " + data
            return
        self._buf.append(data)
        if self._a is not None:
            self._a["texto"].append(data)

    def terminar(self):
        self._flush()
        self.p.scripts_inline = "\n".join(self._inline)
        total = self._largo
        for e in self.p.enlaces:       # sin <footer>: cuenta como pie lo último de la página
            if not e["pie"] and total > 1500 and e["pos"] >= total - 1200:
                e["pie"] = True


def _json_tolerante(txt):
    t = (txt or "").strip()
    if not t:
        return None
    for intento in (t, re.sub(r",\s*([}\]])", r"\1", re.sub(r"[\x00-\x1f]", " ", t))):
        try:
            return json.loads(intento)
        except (ValueError, TypeError):
            continue
    return None


def parsear_html(html, url=""):
    """HTML -> Pagina. Nunca lanza excepción: una página rota da una Pagina con lo que se pudo leer."""
    pag = Pagina()
    pag.url = url or ""
    pag.html_crudo = (html or "")[:MAX_BYTES_PAGINA]
    an = _Analizador(pag)
    try:
        an.feed(pag.html_crudo)
        an.close()
    except Exception:
        pass
    try:
        an.terminar()
    except Exception:
        pass
    pag.title = _limpio(pag.title, 160)
    return pag


# ---------------------------------------------------------------------------
# Enlaces: qué páginas merecen una petición
# ---------------------------------------------------------------------------

_RX_EXTENSION_NO = re.compile(r"\.(?:pdf|jpe?g|png|gif|svg|webp|avif|zip|docx?|xlsx?|mp4|mp3|css|js|xml|ico)(?:\?|$)", re.I)
_RX_RUIDO = re.compile(r"/(?:blog|tag|category|categoria|producto|product|tienda|shop|carrito|cart|checkout|feed|wp-json|"
                       r"wp-admin|wp-login|author|noticias|news|page/\d+)(?:/|$)", re.I)

# tipo -> (patrón sobre la ruta y el texto del ancla, prioridad)
_TIPOS_PAGINA = (
    ("legal", re.compile(r"aviso[-_ ]?legal|impressum|mentions?[-_ ]l[eé]gales?|note[-_ ]legali|informa[cç][aã]o[-_ ]legal|"
                         r"legal[-_ ]notice|nota[-_ ]legal|datos[-_ ]legales|^/?legal/?$|/legal/?$|avisolegal"), 100),
    ("contacto", re.compile(r"contact|kontakt|contatt|contactez|d[oó]nde[-_ ]estamos|donde[-_ ]encontrarnos|ubicaci[oó]n|"
                            r"como[-_ ]llegar|localizaci[oó]n|visitanos|vis[ií]tanos"), 90),
    ("privacidad", re.compile(r"privacidad|privacy|datenschutz|protecci[oó]n[-_ ]de[-_ ]datos|proteccion[-_ ]de[-_ ]datos|"
                              r"rgpd|lopd|confidentialit"), 70),
    ("equipo", re.compile(r"equipo|team|staff|profesionales|quienes[-_ ]somos|qui[eé]nes[-_ ]somos|nosotros|about|"
                          r"con[oó]cenos|la[-_ ]cl[ií]nica|el[-_ ]estudio|la[-_ ]empresa|historia|dirigid|sobre[-_ ]mi\b"), 60),
    ("condiciones", re.compile(r"condiciones|terminos|t[eé]rminos|terms"), 40),
)


def clasificar_enlace(href, texto=""):
    """(tipo, prioridad) de una ruta o un ancla, o None. Las cookies no traen datos de la empresa."""
    h = _plano(urllib.parse.unquote(href or ""))
    t = _plano(texto)
    if "cookie" in h or "cookie" in t:
        return None
    if _RX_EXTENSION_NO.search(h) or _RX_RUIDO.search(h):
        return None
    for tipo, rx, prio in _TIPOS_PAGINA:
        ruta = h
        if rx.search(ruta) or (t and len(t) <= 40 and rx.search(t)):
            return tipo, prio
    return None


def elegir_paginas(enlaces, base_url, tengo=(), cuantas=4):
    """De los enlaces de una página (dicts href/texto) elige, del mismo sitio y sin repetir, una por
    tipo y por orden de interés: aviso legal, contacto, privacidad, equipo, condiciones. Si no hay aviso
    legal, la política de privacidad sube (suele llevar la razón social). -> lista de (url, tipo)."""
    dominio = comun.norm_dominio(base_url)
    vistos = set(_clave_url(u) for u in tengo)
    vistos.add(_clave_url(base_url))
    por_tipo = {}
    for e in enlaces:
        href = (e.get("href") or "").strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:", "whatsapp:", "sms:")):
            continue
        try:
            u = urllib.parse.urljoin(base_url, href)
        except ValueError:
            continue
        u = urllib.parse.urldefrag(u)[0]
        if not u.lower().startswith(("http://", "https://")):
            continue
        if not _mismo_sitio(u, dominio):
            continue
        c = clasificar_enlace(urllib.parse.urlsplit(u).path or "/", e.get("texto", ""))
        if not c:
            continue
        tipo, prio = c
        k = _clave_url(u)
        if k in vistos:
            continue
        mejor = por_tipo.get(tipo)
        # una por tipo: gana la ruta más corta (suele ser la principal)
        if mejor is None or len(urllib.parse.urlsplit(u).path) < len(urllib.parse.urlsplit(mejor[0]).path):
            por_tipo[tipo] = (u, prio)
    if "legal" not in por_tipo and "privacidad" in por_tipo:
        por_tipo["privacidad"] = (por_tipo["privacidad"][0], 95)
    orden = sorted(por_tipo.items(), key=lambda kv: -kv[1][1])
    return [(u, tipo) for tipo, (u, _p) in orden][:max(0, cuantas)]


def _clave_url(u):
    try:
        p = urllib.parse.urlsplit(str(u))
        host = (p.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        return host + (p.path.rstrip("/") or "/")
    except ValueError:
        return str(u)


def paginas_de_sitemap(xml, base_url):
    """URLs <loc> de un sitemap que parecen contacto/legal/equipo. Un índice de sitemaps no se
    recorre (sería otra petición): se devuelve solo si trae uno de páginas."""
    locs = re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\]\s]+)", xml or "", re.I)[:5000]
    out = []
    for u in locs:
        u = _html.unescape(u)
        if u.lower().endswith(".xml"):
            continue
        out.append({"href": u, "texto": ""})
    return elegir_paginas(out, base_url, cuantas=4)


def sitemap_de_robots(texto):
    for m in re.finditer(r"(?im)^\s*sitemap\s*:\s*(\S+)", texto or ""):
        return m.group(1)
    return ""


# ---------------------------------------------------------------------------
# Contacto: teléfonos, emails, WhatsApp, redes, JSON-LD
# ---------------------------------------------------------------------------

JUNK_DOMINIOS = frozenset("""wixpress.com sentry.io sentry-next.wixpress.com sentry.wixpress.com example.com example.org
example.net domain.com dominio.com tudominio.com tudominio.es ejemplo.com ejemplo.es email.com yourdomain.com tuemail.com
tuempresa.com miempresa.com midominio.com correo.com mail.com test.com wordpress.com wordpress.org schema.org
godaddy.com sentry.wix.com""".split())
_EXT_IMAGEN = frozenset("png jpg jpeg gif svg webp avif css js woff woff2 ttf eot ico map mp4 pdf".split())
_LOCAL_PLANTILLA = frozenset("usuario nombre tuemail email correo tucorreo user name tu.email nombre.apellido".split())
_RX_EMAIL = re.compile(r"(?<![\w.%+\-])([A-Za-z0-9][A-Za-z0-9._%+\-]{0,63})@([A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?"
                       r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]{0,61}[A-Za-z0-9])?)*\.[A-Za-z]{2,24})(?![\w\-])")
_RX_DPO = re.compile(r"dpo|dpd\b|lopd|rgpd|gdpr|privacidad|privacy|proteccion|datospersonales|datenschutz|"
                     r"^(?:legal|compliance|abuse|postmaster|webmaster|hostmaster)")


def descifrar_cfemail(hexa):
    """Cloudflare Email Protection: el primer byte es la clave y el resto, el email con XOR."""
    try:
        h = (hexa or "").strip()
        k = int(h[:2], 16)
        return "".join(chr(int(h[i:i + 2], 16) ^ k) for i in range(2, len(h) - 1, 2))
    except (ValueError, TypeError):
        return ""


def _desofuscar(t):
    t = t or ""
    t = re.sub(r"\s*[\[\(\{<]\s*(?:at|arroba|AT)\s*[\]\)\}>]\s*", "@", t, flags=re.I)
    t = re.sub(r"\s*[\[\(\{<]\s*(?:dot|punto)\s*[\]\)\}>]\s*", ".", t, flags=re.I)
    return t


def email_valido(e):
    """Devuelve el email en minúsculas si parece de verdad (no una imagen, un dominio de ejemplo o de
    plantilla); si no, ''."""
    e = (e or "").strip().strip(".,;:<>()[]\"'").lower()
    m = _RX_EMAIL.fullmatch(e)
    if not m:
        return ""
    local, dom = m.group(1), m.group(2)
    if dom.rsplit(".", 1)[-1] in _EXT_IMAGEN:
        return ""
    if dom in JUNK_DOMINIOS or any(dom.endswith("." + j) for j in JUNK_DOMINIOS):
        return ""
    if re.search(r"@\d+x$", e) or re.search(r"\d+x\d*$", local):
        return ""
    if local in _LOCAL_PLANTILLA and dom in JUNK_DOMINIOS:
        return ""
    if len(e) > 90:
        return ""
    return e


def rol_email(e):
    """dpo | generico | personal. El del delegado de protección de datos no sirve para prospección."""
    local = e.split("@", 1)[0].lower()
    if _RX_DPO.search(local):
        return "dpo"
    if comun.es_email_generico(e):
        return "generico"
    return "personal"


def emails_de_pagina(pag):
    """[(email, metodo)] de una Pagina: mailto, Cloudflare, JSON-LD (se añade fuera) y texto visible."""
    out = []
    vistos = set()

    def add(e, metodo):
        e = email_valido(e)
        if e and e not in vistos:
            vistos.add(e)
            out.append((e, metodo))

    for en in pag.enlaces:
        h = (en.get("href") or "").strip()
        if h.lower().startswith("mailto:"):
            cuerpo = urllib.parse.unquote(h[7:]).split("?", 1)[0]
            for e in re.split(r"[,;\s]+", cuerpo):
                add(_desofuscar(e), "scrape_estructurado")
        elif "/cdn-cgi/l/email-protection#" in h:
            add(descifrar_cfemail(h.split("#", 1)[1]), "scrape_estructurado")
    for hx in pag.cfemail:
        add(descifrar_cfemail(hx), "scrape_estructurado")
    for linea in pag.lineas:
        for m in _RX_EMAIL.finditer(_desofuscar(linea)):
            add(m.group(0), "regex")
    return out


_RX_WA = re.compile(r"(?:wa\.me/|api\.whatsapp\.com/send/?\?(?:[^\"'#\s]*?&(?:amp;)?)?phone=|whatsapp://send\?(?:[^\"'#\s]*?&)?phone=|"
                    r"web\.whatsapp\.com/send\?(?:[^\"'#\s]*?&)?phone=)\+?(\d[\d\s\-]{6,18}\d)", re.I)
_RX_TEL_TEXTO = re.compile(r"(?<![\w+])((?:\+|00)\s?\d{2,3}[\s.\-]?)?(\(?\d{2,3}\)?[\s.\-]?\d{2,3}[\s.\-]?\d{2,3}[\s.\-]?\d{0,3})(?![\w])")
_ETIQUETA_TEL = re.compile(r"tel[eé]fono|tel\b|tel\.|tlf|llam|m[oó]vil|movil|whatsapp|fijo|phone|call|fon\b|contacto|reserva|cita", re.I)


def _tel_wa(digitos, pais):
    """Número de un enlace de WhatsApp (siempre con prefijo de país, sin +). Si un negocio español lo
    escribe sin prefijo (9 cifras que empiezan por 6-9) se toma como nacional."""
    d = re.sub(r"\D", "", digitos or "")
    if pais == "ES" and len(d) == 9 and d[0] in "6789":
        return comun.norm_telefono(d, "ES")
    if d.startswith("00"):
        d = d[2:]
    return comun.norm_telefono("+" + d, pais)


def whatsapps_de(pag, pais="ES"):
    """Números de WhatsApp PUBLICADOS por el negocio (wa.me, api.whatsapp.com, whatsapp://). Nunca se
    deduce de que un número sea móvil. -> [e164]"""
    out = []
    fuentes = [e.get("href", "") for e in pag.enlaces] + list(pag.iframes)
    for h in fuentes:
        h = urllib.parse.unquote(_html.unescape(h or ""))
        for m in _RX_WA.finditer(h):
            t = _tel_wa(m.group(1), pais)
            if t and t["e164"] not in out:
                out.append(t["e164"])
    # botones flotantes que ponen el enlace en un script o un atributo data-*
    for m in _RX_WA.finditer(_html.unescape(pag.html_crudo[:400_000])):
        t = _tel_wa(m.group(1), pais)
        if t and t["e164"] not in out:
            out.append(t["e164"])
    return out


def telefonos_de(pag, pais="ES"):
    """[(norm_telefono, metodo)]: enlaces tel: primero, luego números con etiqueta o solos en su línea.
    Los 900/901/902/80x (tipo «especial») no son el contacto directo y se descartan."""
    out, vistos = [], set()

    def add(raw, metodo):
        t = comun.norm_telefono(raw, pais)
        if t and t["tipo"] != "especial" and t["e164"] not in vistos:
            vistos.add(t["e164"])
            out.append((t, metodo))

    for en in pag.enlaces:
        h = (en.get("href") or "").strip()
        if h.lower().startswith("tel:"):
            add(urllib.parse.unquote(h[4:]).split(";")[0], "scrape_estructurado")
    for linea in pag.lineas:
        if len(linea) > 160:
            continue
        etiquetada = bool(_ETIQUETA_TEL.search(linea))
        for m in _RX_TEL_TEXTO.finditer(linea):
            crudo = ((m.group(1) or "") + m.group(2)).strip()
            digitos = re.sub(r"\D", "", crudo)
            if len(digitos) < 9 or len(digitos) > 14:
                continue
            resto = (linea[:m.start()] + linea[m.end():]).strip(" -–—|·:.,/()")
            sola = len(resto) <= 3
            if etiquetada or sola:
                add(crudo, "regex")
    return out


_REDES = (
    ("facebook", ("facebook.com", "fb.com"), re.compile(r"^/(?!sharer|share|dialog|plugins|tr\b|login|policies|l\.php|groups/?$|events?/?$|"
                                                         r"watch|marketplace|hashtag|help|pages/?$)[^/]+"), None),
    ("instagram", ("instagram.com",), re.compile(r"^/(?!p/|reel/|reels/|explore|accounts|stories|tv/|direct)[A-Za-z0-9_.]+"), None),
    ("x", ("twitter.com", "x.com"), re.compile(r"^/(?!intent|share|home|search|i/|hashtag)[A-Za-z0-9_]+"), None),
    ("linkedin", ("linkedin.com",), re.compile(r"^/(?:company|school|showcase)/[^/]+"), None),
    ("tiktok", ("tiktok.com",), re.compile(r"^/@[A-Za-z0-9_.]+"), None),
    ("youtube", ("youtube.com",), re.compile(r"^/(?:@[^/]+|channel/[^/]+|c/[^/]+|user/[^/]+)"), None),
    ("pinterest", ("pinterest.com", "pinterest.es"), re.compile(r"^/(?!pin/)[A-Za-z0-9_.]+/?$"), None),
)


def red_social(url):
    """(red, url_limpia) si el enlace es un perfil de empresa de una red social; si no, None.
    Quita parámetros y rechaza botones de compartir, publicaciones y perfiles de personas (linkedin.com/in)."""
    u = comun.norm_url(url)
    if not u:
        return None
    p = urllib.parse.urlsplit(u)
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    host_base = ".".join(host.split(".")[-2:])
    for red, hosts, rx, _ in _REDES:
        if host_base in hosts or host in hosts:
            ruta = urllib.parse.unquote(p.path)
            if rx.match(ruta):
                limpia = "https://%s%s" % (p.hostname.lower(), p.path.rstrip("/"))
                return red, limpia
            return None
    return None


def redes_de(pag):
    out = {}
    for e in pag.enlaces:
        r = red_social(urllib.parse.urljoin(pag.url, e.get("href", "")) if e.get("href") else "")
        if r and r[0] not in out:
            out[r[0]] = r[1]
    return out


# --- JSON-LD ---------------------------------------------------------------

def _aplanar_jsonld(obj, out=None, prof=0):
    out = [] if out is None else out
    if prof > 6:
        return out
    if isinstance(obj, list):
        for x in obj:
            _aplanar_jsonld(x, out, prof + 1)
    elif isinstance(obj, dict):
        if "@graph" in obj:
            _aplanar_jsonld(obj["@graph"], out, prof + 1)
        out.append(obj)
    return out


def _lista(x):
    return x if isinstance(x, list) else ([] if x in (None, "") else [x])


_DIA_SCHEMA = {"monday": "Mo", "tuesday": "Tu", "wednesday": "We", "thursday": "Th", "friday": "Fr", "saturday": "Sa",
               "sunday": "Su"}


def horario_de_spec(spec):
    """openingHoursSpecification de schema.org -> texto como el de OpenStreetMap («Mo,Tu 09:00-14:00,16:00-20:00;
    Sa 10:00-14:00»), que es el que entiende puntuar.py. Los tramos con fechas (validFrom/validThrough: horario
    de verano, festivos) se dejan fuera. '' si no hay nada claro."""
    por_dia = {}
    for e in _lista(spec):
        if not isinstance(e, dict) or e.get("validFrom") or e.get("validThrough"):
            continue
        abre, cierra = str(e.get("opens") or "")[:5], str(e.get("closes") or "")[:5]
        if not (re.fullmatch(r"\d{1,2}:\d{2}", abre) and re.fullmatch(r"\d{1,2}:\d{2}", cierra)) or abre == cierra:
            continue
        for d in _lista(e.get("dayOfWeek")):
            dia = _DIA_SCHEMA.get(str(d).rstrip("/").rsplit("/", 1)[-1].lower())
            if dia and (abre, cierra) not in por_dia.setdefault(dia, []):
                por_dia[dia].append((abre, cierra))
    grupos = {}
    for dia in _DIA_SCHEMA.values():
        if dia in por_dia:
            grupos.setdefault(tuple(sorted(por_dia[dia])), []).append(dia)
    return "; ".join("%s %s" % (",".join(dias), ",".join("%s-%s" % t for t in tramos)) for tramos, dias in grupos.items())


# Volumen: cuánta gente atiende y si hay alguien en recepción, según lo que el negocio dice de sí mismo.
# Solo se guarda el NÚMERO, nunca los nombres. Son pistas (regex): por eso van con método «regex».
_RX_EQUIPO_N = re.compile(
    r"(?:equipo|plantilla|contamos con|somos|formad[oa] por|compuest[oa] por|integrad[oa] por|disponemos de)"
    r"[^.\d]{0,40}?(\d{1,3})\s+(?:profesionales|especialistas|doctores|doctoras|m[eé]dicos|odont[oó]logos|dentistas|"
    r"fisioterapeutas|psic[oó]logos|veterinarios|estilistas|peluqueros|esteticistas|mec[aá]nicos|abogados|agentes|"
    r"asesores|empleados|trabajadores|personas)\b", re.I)
_RX_PUESTOS_N = re.compile(r"\b(\d{1,2})\s+(?:gabinetes|sillones|boxes|cabinas|consultas|salas\s+de\s+tratamiento)\b", re.I)
_RX_DOCTOR = re.compile(r"\b(?:Dra?|Doctora?)\.?\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)?)")
_RX_RECEPCION = re.compile(r"\b(?:recepcionistas?|(?:personal|equipo|departamento|[aá]rea)\s+de\s+recepci[oó]n|"
                           r"auxiliar(?:es)?\s+administrativ[oa]s?|coordinador(?:a)?\s+de\s+(?:pacientes|citas|agenda))\b", re.I)
MAX_EQUIPO_DECLARADO = 300


def contar_equipo(texto):
    """Cuánta gente atiende y si hay recepción, según el texto de una página del negocio.
    -> {"profesionales": int|None, "recepcion": bool}. profesionales es lo mayor de: la cifra que el negocio
    declara («un equipo de 12 profesionales»), sus puestos («6 gabinetes») y cuántos «Dr./Dra.» distintos
    nombra (dos o más). Que no salga nada no significa que trabaje una sola persona."""
    t = str(texto or "")
    cand = [int(m.group(1)) for m in _RX_EQUIPO_N.finditer(t)] + [int(m.group(1)) for m in _RX_PUESTOS_N.finditer(t)]
    cand = [n for n in cand if 2 <= n <= MAX_EQUIPO_DECLARADO]
    doctores = {_plano(m.group(1)) for m in _RX_DOCTOR.finditer(t)}
    if len(doctores) >= 2:
        cand.append(len(doctores))
    return {"profesionales": max(cand) if cand else None, "recepcion": bool(_RX_RECEPCION.search(t))}


def extraer_jsonld(bloques):
    """Datos de organización y personas de los JSON-LD de una página.
    -> {"nombre","razon_social","cif","telefonos","emails","direccion","cp","municipio","redes","horario","personas",
        "resenas"(int|None),"valoracion"(número|None),"empleados"(int|None)}"""
    r = {"nombre": "", "razon_social": "", "cif": "", "telefonos": [], "emails": [], "direccion": "", "cp": "",
         "municipio": "", "redes": [], "horario": "", "personas": [], "tipos": [],
         "resenas": None, "valoracion": None, "empleados": None}
    for nodo in _aplanar_jsonld(bloques):
        tipos = [str(t) for t in _lista(nodo.get("@type"))]
        es_org = any(re.search(r"Organization|Business|Store|Restaurant|Dentist|Physician|Clinic|Salon|Shop|Service|"
                               r"Hospital|Pharmacy|Hotel|Gym|Lawyer|Accountant|Contractor|Plumber|Electrician|Center|Agency",
                               t) for t in tipos)
        if es_org:
            r["tipos"].extend(tipos)
            if not r["nombre"] and isinstance(nodo.get("name"), str):
                r["nombre"] = _limpio(nodo["name"], 120)
            if not r["razon_social"] and isinstance(nodo.get("legalName"), str):
                r["razon_social"] = _limpio(nodo["legalName"], 120)
            for k in ("taxID", "vatID"):
                v = nodo.get(k)
                if isinstance(v, str) and not r["cif"]:
                    r["cif"] = comun.validar_cif(v) or ""
            for t in _lista(nodo.get("telephone")):
                if isinstance(t, str):
                    r["telefonos"].append(t)
            for t in _lista(nodo.get("email")):
                if isinstance(t, str):
                    r["emails"].append(re.sub(r"^mailto:", "", t, flags=re.I))
            for cp_ in _lista(nodo.get("contactPoint")):
                if isinstance(cp_, dict):
                    for t in _lista(cp_.get("telephone")):
                        if isinstance(t, str):
                            r["telefonos"].append(t)
                    for t in _lista(cp_.get("email")):
                        if isinstance(t, str):
                            r["emails"].append(re.sub(r"^mailto:", "", t, flags=re.I))
            for s in _lista(nodo.get("sameAs")):
                if isinstance(s, str):
                    r["redes"].append(s)
            ad = nodo.get("address")
            if isinstance(ad, list) and ad:
                ad = ad[0]
            if isinstance(ad, dict) and not r["direccion"]:
                r["direccion"] = _limpio(ad.get("streetAddress", ""), 140) if isinstance(ad.get("streetAddress"), str) else ""
                r["cp"] = _limpio(ad.get("postalCode", ""), 10) if isinstance(ad.get("postalCode"), (str, int)) else ""
                r["municipio"] = _limpio(ad.get("addressLocality", ""), 80) if isinstance(ad.get("addressLocality"), str) else ""
            elif isinstance(ad, str) and not r["direccion"]:
                r["direccion"] = _limpio(ad, 160)
            oh = nodo.get("openingHours")
            if oh and not r["horario"]:
                r["horario"] = _limpio("; ".join(str(x) for x in _lista(oh)), 200)
            if not r["horario"] and nodo.get("openingHoursSpecification"):
                r["horario"] = _limpio(horario_de_spec(nodo["openingHoursSpecification"]), 200)
            # volumen: las reseñas que el propio negocio declara y su plantilla (solo el número)
            ar = nodo.get("aggregateRating")
            if isinstance(ar, list) and ar:
                ar = ar[0]
            if isinstance(ar, dict) and r["resenas"] is None:
                n = comun.a_cifra(ar.get("reviewCount") if ar.get("reviewCount") not in (None, "") else ar.get("ratingCount"))
                if n is not None:
                    r["resenas"] = int(n)
                    nota, tope = comun.a_cifra(ar.get("ratingValue")), comun.a_cifra(ar.get("bestRating"))
                    if nota is not None and tope in (None, 5) and nota <= 5:
                        r["valoracion"] = nota
            ne = nodo.get("numberOfEmployees")
            n = comun.a_cifra(ne.get("value") if isinstance(ne, dict) else ne)
            if n is None:
                n = len([pr for pr in _lista(nodo.get("employee")) if isinstance(pr, dict) and pr.get("name")])
            if r["empleados"] is None and 2 <= n <= 5000:
                r["empleados"] = int(n)
            for rol in ("founder", "employee", "owner"):
                for pr in _lista(nodo.get(rol)):
                    if isinstance(pr, dict) and isinstance(pr.get("name"), str):
                        r["personas"].append({"nombre": _limpio(pr["name"], 80),
                                              "cargo": _limpio(pr.get("jobTitle") or {"founder": "fundador", "owner": "propietario"}.get(rol, ""), 60)})
        elif "Person" in tipos and isinstance(nodo.get("name"), str) and nodo.get("jobTitle"):
            r["personas"].append({"nombre": _limpio(nodo["name"], 80), "cargo": _limpio(nodo["jobTitle"], 60)})
    return r


# ---------------------------------------------------------------------------
# Identidad legal (aviso legal, política de privacidad, Impressum)
# ---------------------------------------------------------------------------

_SUF_ES = (r"(?:S\.\s?L\.\s?U\.?|S\.\s?L\.\s?L\.?|S\.\s?L\.\s?P\.?|S\.\s?L\.?|SLU|SLL|SLP|SL|S\.\s?A\.\s?U\.?|S\.\s?A\.?|SAU|SA|"
           r"S\.\s?COOP\.?(?:\s?[A-Z]{3,})?|S\.\s?C\.?|C\.\s?B\.?|CB|SCP|S\.\s?R\.\s?L\.?)")
_SUF_EXT = (r"(?:GmbH\s?&\s?Co\.\s?KG|GmbH|UG\s\(haftungsbeschr[aä]nkt\)|UG|AG|SE|KG|OHG|e\.\s?K\.|SARL|SASU|SAS|EURL|SA|"
            r"S\.r\.l\.|Srl|S\.p\.A\.|SpA|Unipessoal,?\s?Lda\.?|Lda\.?)")
_TOK = r"(?:[A-ZÁÉÍÓÚÜÑ0-9][\w&'’\-ÁÉÍÓÚÜÑáéíóúüñ]*\.?|(?:de|del|la|las|los|el|y|e|i|&|d'))"


def _rx_razon(suf):
    return re.compile(r"((?:%s\s+){0,7}?%s)\s*,?\s+(%s)(?![A-Za-zÁ-úÑñ0-9])" % (_TOK, _TOK, suf))


_RX_RAZON_ES = _rx_razon(_SUF_ES)
_RX_RAZON_EXT = _rx_razon(_SUF_EXT)

_STOP_INICIO = frozenset("""titular razon social denominacion empresa aviso legal responsable datos identificacion nombre
comercial propietario la el sociedad mercantil entidad es de web sitio informacion general este esta del los las y e pagina
politica privacidad condiciones uso prestador servicios identidad informacion contacto datos domicilio propiedad
ddg tmg angaben impressum gemass nach tel telefono email""".split())
_RX_ETIQUETA_TITULAR = re.compile(r"titular|raz[oó]n social|denominaci[oó]n social|responsable|propiedad|propietari|empresa|"
                                  r"nombre comercial|prestador|identidad|impressum|angaben|mentions|editeur|[eé]diteur", re.I)
_RX_ID_ES = re.compile(r"(?:C\.?\s?I\.?\s?F\.?|N\.?\s?I\.?\s?F\.?|D\.?\s?N\.?\s?I\.?|VAT|IVA|NIE)\s*(?:n[úu]m(?:ero)?\.?|n[º°o]\.?)?\s*[:\-–]?\s*"
                       r"(?:ES[\s\-]?)?([A-Za-z][\s.\-]?\d(?:[\s.\-]?\d){6}[\s.\-]?[A-Za-z0-9]|\d(?:[\s.\-]?\d){7}[\s.\-]?[A-Za-z])(?![A-Za-z0-9])", re.I)


def _recortar_razon(nombre):
    toks = nombre.split()
    while toks and (_plano(toks[0]).strip(".,") in _STOP_INICIO or re.fullmatch(r"[\d§.,]+", toks[0])):
        toks.pop(0)
    n = " ".join(toks).strip(" ,.-–")
    return n if len(n) >= 3 and re.search(r"[A-Za-zÁ-úÑñ]{2}", n) else ""


def razones_sociales(texto, ext=False):
    """[(razon_social_con_forma, posicion_en_el_texto)] de todo «Nombre ... S.L.» del texto."""
    rx = _RX_RAZON_EXT if ext else _RX_RAZON_ES
    out = []
    for m in rx.finditer(texto):
        base = _recortar_razon(m.group(1))
        if not base:
            continue
        suf = re.sub(r"\s+", " ", m.group(2)).strip()
        out.append(("%s %s" % (base, suf), m.start()))
    return out


def es_nif_persona(c):
    """NIF de persona física (8 dígitos + letra), NIE (X/Y/Z) o NIF especial (K/L/M)."""
    return bool(c) and (c[0].isdigit() or c[0] in "XYZKLM")


_NOM = r"(?:[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+|[A-ZÁÉÍÓÚÑ]{2,})"
_RX_TITULAR_PERSONA = re.compile(r"(?i:pertenece\s+a|es\s+propiedad\s+de|titular(?:\s+(?:de\s+(?:esta|la)\s+web|del\s+sitio\s+web))?\s*(?:es|:)|"
                                 r"responsable(?:\s+del\s+tratamiento)?\s*(?:es|:))\s+(?:D\.|Dña\.|Don|Doña)?\s*"
                                 r"((?:%s\s+(?:(?i:de|del|la|los|las|y)\s+)?){1,3}%s)"
                                 r"(?=\s*(?:\(|,|\.|con\s|y\s|—|-|$))" % (_NOM, _NOM))
_RX_REGISTRO_MERCANTIL = re.compile(r"(inscrit[ao]\s+en\s+el\s+Registro\s+Mercantil\s+de\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñ\s]{2,25}?"
                                    r"(?:[,\s]+(?:tomo|folio|hoja|libro|inscripci[oó]n)\b[^.]{0,120})?)(?:\.|$)", re.I)
_RX_DOMICILIO = re.compile(r"(?:domicilio(?:\s+social)?|domiciliad[oa]|sede(?:\s+social)?|direcci[oó]n)\s*(?:en|es|:|sito\s+en|situad[oa]\s+en|en\s+la)?\s*[:\-]?\s*"
                           r"((?:C/|C\.|Calle|Cl\.|Avda\.?|Avenida|Av\.|Plaza|Pza\.?|Paseo|Pº|Pol[ií]gono|Pol\.|Camino|Carretera|Ctra\.?|"
                           r"Ronda|Traves[ií]a|Urb\.?|Urbanizaci[oó]n|Pasaje|Glorieta|Rda\.?)[^;|]{6,130}?)"
                           r"(?=\s*(?:,\s*)?(?:con\s+(?:C\.?I\.?F|N\.?I\.?F)|C\.?I\.?F|N\.?I\.?F|inscrit|tel[eé]fono|tel\.|e-?mail|correo|"
                           r"web|titular|(?<!Edif)(?<!Pol)(?<!Avda)(?<!Ctra)(?<!Pza)(?<!Urb)(?<!Cl)(?<!Av)\.\s+[A-ZÁÉÍÓÚ]|$))")
# «Nombre (en adelante X) es una SOCIEDAD LIMITADA»: razón social sin forma abreviada
_RX_ES_UNA = re.compile(r"((?:%s\s+){0,5}?%s)\s*(?:\((?:en\s+adelante|en\s+lo\s+sucesivo)[^)]{0,60}\))?\.?\s*(?:es|como)\s+una\s+"
                        r"(?i:sociedad\s+(?:limitada|an[oó]nima|civil|cooperativa)|comunidad\s+de\s+bienes)" % (_TOK, _TOK))


def extraer_legal(texto, pais="ES", url=""):
    """Del texto de una página legal saca la identidad del titular. Solo datos con ancla en el texto.
    -> {"razon_social","cif","persona_fisica"(True|False|None),"direccion_social","registro_mercantil",
        "id_fiscal"(dict, fuera de España),"representante"(dict|None),"avisos"[]}
    El CIF solo entra si pasa comun.validar_cif y es de sociedad; un NIF de persona física no se guarda."""
    t = unicodedata.normalize("NFKC", texto or "")
    t = re.sub(r"\s+", " ", t)[:300_000]
    r = {"razon_social": "", "cif": "", "persona_fisica": None, "direccion_social": "", "registro_mercantil": "",
         "id_fiscal": {}, "representante": None, "avisos": []}
    pais = (pais or "ES").upper()

    # --- España: CIF/NIF con etiqueta y dígito de control
    candidatos = []
    for m in _RX_ID_ES.finditer(t):
        c = comun.validar_cif(re.sub(r"[\s.\-]", "", m.group(1)))
        if c:
            ventana = t[max(0, m.start() - 260):m.start()]
            candidatos.append({"cif": c, "pos": m.start(), "titular": bool(_RX_ETIQUETA_TITULAR.search(ventana))})
    elegido = next((c for c in candidatos if c["titular"]), candidatos[0] if candidatos else None)
    if elegido:
        c = elegido["cif"]
        if es_nif_persona(c):
            r["persona_fisica"] = True
            r["avisos"].append("el titular parece una persona física: no se guarda su NIF ni su nombre")
        else:
            r["cif"] = c
            r["persona_fisica"] = False
            otros = sorted({x["cif"] for x in candidatos if x["cif"] != c and not es_nif_persona(x["cif"])})
            if otros:
                r["avisos"].append("el texto cita otros CIF (%s): se eligió el del titular" % ", ".join(otros[:3]))
        if not es_nif_persona(c):
            cand = [(n, p) for n, p in razones_sociales(t) if abs(p - elegido["pos"]) <= 400]
            if cand:
                n = min(cand, key=lambda x: abs(x[1] - elegido["pos"]))[0]
                r["razon_social"] = _limpio(n, 90)
            else:
                for m in _RX_ES_UNA.finditer(t):
                    if abs(m.start() - elegido["pos"]) <= 400:
                        base = _recortar_razon(m.group(1))
                        if base:
                            r["razon_social"] = _limpio(base, 90)
                            break
    if not r["razon_social"] and r["persona_fisica"] is not True:
        # sin CIF (o sin nombre cerca): solo con etiqueta de titular a la vista
        for n, p in razones_sociales(t):
            if _RX_ETIQUETA_TITULAR.search(t[max(0, p - 130):p]):
                r["razon_social"] = _limpio(n, 90)
                r["persona_fisica"] = False if r["persona_fisica"] is None else r["persona_fisica"]
                break
    if r["persona_fisica"] is None and not r["razon_social"]:
        m = _RX_TITULAR_PERSONA.search(t)
        if m and es_nombre_persona(m.group(1)) and not razones_sociales(m.group(0)):
            r["persona_fisica"] = True
            r["avisos"].append("el titular parece una persona física: no se guarda su nombre")
    if r["persona_fisica"] is not True:
        ancla = elegido["pos"] if elegido else None
        if ancla is None and r["razon_social"]:
            k = t.find(r["razon_social"].split(" ")[0])
            ancla = k if k >= 0 else None
        if ancla is not None:          # el domicilio del titular, no el de un encargado (DPO, gestoría, hosting)
            cercanos = [m for m in _RX_DOMICILIO.finditer(t) if abs(m.start() - ancla) <= 350]
            if cercanos:
                m = min(cercanos, key=lambda x: abs(x.start() - ancla))
                r["direccion_social"] = _limpio(m.group(1), 140)
        m = _RX_REGISTRO_MERCANTIL.search(t)
        if m:
            r["registro_mercantil"] = _limpio(m.group(1), 200)

    # --- Impressum / mentions légales / note legali / informação legal (solo si la página lo parece)
    pista = _plano(url) + " " + _plano(t[:600])
    if pais in ("DE", "AT", "CH") or re.search(r"impressum|geschaftsfuhrer|handelsregister", pista + _plano(t[:6000])):
        m = re.search(r"\bDE\s?(\d{9})\b|USt-?Id(?:Nr)?\.?[^A-Z0-9]{0,20}(?:DE)?\s?(\d{9})", t)
        if m:
            r["id_fiscal"] = {"tipo": "USt-IdNr", "valor": "DE" + (m.group(1) or m.group(2))}
        m = re.search(r"(?:Registergericht|Amtsgericht)\s*:?\s*(?:Amtsgericht\s+)?([A-ZÄÖÜ][\wäöüß\-]+(?:[ \-][A-ZÄÖÜ][\wäöüß\-]+)?)\W{0,5}(?:Handelsregister\w*\s*:?\s*)?"
                      r"(HR[AB]\s?\d{1,7}(?:\s?[A-Z](?=[\s,.;]|$))?)", t)
        if m:
            r["registro_mercantil"] = _limpio("%s %s" % (m.group(2), m.group(1)), 80)
        m = re.search(r"(?:Gesch[aä]ftsf[uü]hrer(?:in)?|Vorstand|Inhaber(?:in)?|Vertretungsberechtigt\w*)\s*:?\s*"
                      r"((?:[A-ZÄÖÜ][\wäöüß.\-]+\s){1,3}[A-ZÄÖÜ][\wäöüß\-]+)", t)
        if m:
            nom = _cortar_nombre(m.group(1), ("Amtsgericht", "Registergericht", "Handelsregister", "USt", "Telefon", "E-Mail",
                                             "Sitz", "Registernummer", "Tel", "Fax", "Kontakt", "Steuernummer"))
            cargo = re.match(r"(Gesch[aä]ftsf[uü]hrer(?:in)?|Vorstand|Inhaber(?:in)?)", m.group(0))
            if es_nombre_persona(nom):
                r["representante"] = {"nombre": nom, "cargo": (cargo.group(1) if cargo else "representante")}
        if not r["razon_social"]:
            c = [(n, p) for n, p in razones_sociales(t, ext=True)]
            if c and (r["id_fiscal"] or r["registro_mercantil"]):
                r["razon_social"] = _limpio(c[0][0], 90)
    if pais == "FR" or re.search(r"mentions legales|siren|r\.?c\.?s\.? ", _plano(t[:8000])):
        m = re.search(r"(?:RCS|Registre du Commerce et des Soci[eé]t[eé]s)\s+(?:de\s+)?([A-ZÉ][\wéèô\- ]{2,25}?)\s*(?:sous le (?:num[eé]ro|n°)|n°|:)?\s*"
                      r"((?:\d{3}\s?){3}|[AB]\s?\d{3}\s?\d{3}\s?\d{3})", t)
        if m:
            r["registro_mercantil"] = _limpio("RCS %s %s" % (m.group(1).strip(), m.group(2).strip()), 80)
        m = re.search(r"\bFR\s?\d{2}\s?\d{9}\b", t)
        if m:
            r["id_fiscal"] = {"tipo": "TVA", "valor": re.sub(r"\s", "", m.group(0))}
        m = re.search(r"(?:Directeur|Directrice|Responsable)\s+de\s+la\s+publication\s*:?\s*((?:M\.|Mme|Madame|Monsieur)?\s*[A-ZÉ][\wéèï\-]+(?:\s[A-ZÉ][\wéèï\-]+){1,3})", t)
        if m:
            nom = _cortar_nombre(re.sub(r"^(M\.|Mme|Madame|Monsieur)\s*", "", m.group(1)),
                                 ("Contact", "H[eé]bergeur", "T[eé]l", "Email", "Adresse", "Site", "Directeur"))
            if es_nombre_persona(nom):
                r["representante"] = {"nombre": nom, "cargo": "director de la publicación"}
    if pais == "IT" or re.search(r"partita iva|p\.? ?iva|note legali", _plano(t[:8000])):
        m = re.search(r"(?:P\.?\s?IVA|Partita\s+IVA)\s*(?:n\.?|:)?\s*(?:IT)?\s*(\d{11})", t, re.I)
        if m:
            r["id_fiscal"] = {"tipo": "P.IVA", "valor": "IT" + m.group(1)}
        m = re.search(r"\bREA\s*(?:n\.?|:)?\s*([A-Z]{2})\s*[-–]?\s*(\d{4,8})", t)
        if m:
            r["registro_mercantil"] = "REA %s-%s" % (m.group(1), m.group(2))
    if pais == "PT" or re.search(r"nipc|conservatoria", _plano(t[:8000])):
        m = re.search(r"(?:NIPC|NIF|Pessoa Coletiva|contribuinte)\s*(?:n\.?º?)?\s*:?\s*(\d{9})", t)
        if m:
            r["id_fiscal"] = {"tipo": "NIPC", "valor": m.group(1)}
        m = re.search(r"Conservat[oó]ria\s+do\s+Registo\s+Comercial\s+de\s+([A-ZÁ-Ú][\wá-ú]+(?:\s[A-ZÁ-Ú][\wá-ú]+)?)", t)
        if m:
            r["registro_mercantil"] = "Conservatória do Registo Comercial de " + m.group(1)

    # --- representante en España (administrador, gerente...)
    if not r["representante"] and r["persona_fisica"] is not True:
        m = re.search(r"((?i:administrador(?:a)?(?:\s+[uú]nic[oa]|\s+solidari[oa])?|representante\s+legal|gerente|apoderad[oa]|"
                      r"director(?:a)?\s+general|fundador(?:a)?|propietari[oa]|due[ñn][oa]))\s*(?:es|:|-|–|,)?\s*"
                      r"(?:D\.|Dña\.|D\.ª|Don|Doña|Sr\.|Sra\.)?\s*"
                      r"((?:%s\s+(?:(?i:de|del|la|los|las|y)\s+)?){1,3}%s)" % (_NOM, _NOM), t)
        if m and es_nombre_persona(m.group(2)):
            r["representante"] = {"nombre": _limpio(m.group(2), 80), "cargo": _limpio(m.group(1).lower(), 40)}
    return r


def _cortar_nombre(nombre, paradas):
    toks = nombre.split()
    out = []
    for tk in toks:
        if any(re.match(p, tk) for p in paradas):
            break
        out.append(tk)
    return _limpio(" ".join(out), 80)


# --- nombres de persona y decisor -------------------------------------------

_NO_NOMBRE = frozenset("""equipo nuestro nuestra nuestros contacto clinica centro calle avenida avda plaza paseo servicios servicio
dental odontologia aviso legal politica privacidad cookies empresa sociedad limitada anonima registro mercantil responsable titular
telefono email correo horario horarios llamanos reservas reserva cita citas pedir quienes somos sobre nosotros inicio home menu
tratamientos especialidades blog noticias tienda productos todos derechos reservados condiciones espana madrid barcelona valencia
sevilla zaragoza segovia bilbao malaga murcia gmbh impressum kontakt tel fax web sitio pagina datos protecci n proteccion estudio
taller bar restaurante hotel peluqueria gestoria asesoria abogados despacho consulta consultorio instituto academia grupo
ortodoncia odontologia odontologica periodoncia implantes implantologia estetica medicina fisioterapia psicologia veterinaria
optica farmacia laboratorio ingenieria arquitectura construcciones reformas multiservicios inmobiliaria seguros hermanos
dr dra doctor doctora instalaciones instalacion radiodiagnostico radiologia radiologico sanitario sanitaria tecnico tecnica
medico medica director directora datos proteccion departamento departamentos sl sa slu slp sc cb scp sociedades unidad unidades
area areas gabinete gabinetes oficina oficinas administracion cumplimiento normativa seguridad prevencion riesgos salud
atencion cliente clientes comercial general delegado delegada delegacion titularidad responsabilidad""".split())
_PREFIJOS_COSA = ("instalacion", "radiodiagn", "radiolog", "protecc", "sanitari", "tecnic", "medic", "departament", "sociedad")
_SUFIJOS_COSA = ("cion", "sion", "iones", "logia", "grafia")
_PARTICULAS = frozenset(("de", "del", "la", "las", "los", "y", "van", "von", "da", "di", "do", "dos", "san", "mc", "mac"))
_RX_CARGO = re.compile(r"\b(propietari[oa]|due[ñn][oa]|fundador(?:a)?|co-?fundador(?:a)?|ceo|gerente|gerencia|administrador(?:a)?|"
                       r"director(?:a)?(?:\s+general|\s+gerente)?|socio(?:\s+fundador)?|socia|responsable|jefe|jefa|"
                       r"managing\s+director|owner|founder|co-?founder|presidente|presidenta)\b", re.I)
_RANGO_CARGO = (
    (re.compile(r"propietari|due[ñn]|fundador|ceo|owner|founder|gerent|administrador|director(?:a)?\s+(?:general|gerente)|"
                r"managing|socio\s+fundador|presiden", re.I), 1),
    (re.compile(r"director|socio|socia|jefe|jefa", re.I), 2),
    (re.compile(r"responsable", re.I), 3),
)


def es_nombre_persona(s):
    """Dos a cuatro palabras con inicial mayúscula, sin dígitos ni palabras de negocio o de web."""
    s = _limpio(s, 80)
    if not s or re.search(r"[\d@/:_]", s):
        return False
    toks = s.replace(",", " ").split()
    toks = [t for t in toks if t.lower().strip(".") not in ("don", "doña", "sr", "sra", "dr", "dra", "d", "dña")]
    nucleo = [t for t in toks if _plano(t).strip(".") not in _PARTICULAS]
    if not 2 <= len(nucleo) <= 4 or len(toks) > 6:
        return False
    for t in nucleo:
        if not re.fullmatch(r"[A-ZÁÉÍÓÚÜÑÄÖ][A-Za-zÁ-úÄÖäöüßÑñ'’\-]{1,24}\.?", t):
            return False
        pl = _plano(t).strip(".")
        if pl in _NO_NOMBRE or pl in comun._PALABRAS_CATEGORIA:
            return False
        if pl.startswith(_PREFIJOS_COSA) or (len(pl) > 6 and pl.endswith(_SUFIJOS_COSA)):
            return False
    return True


def _rango_cargo(cargo):
    for rx, n in _RANGO_CARGO:
        if rx.search(cargo or ""):
            return n
    return 9


def extraer_decisor(pag, textos_extra=()):
    """Mejor candidato a decisor con nombre literal en la página: -> {"nombre","cargo","rango"} o None.
    Mira «Nombre – Cargo», «Cargo: Nombre» y nombre y cargo en líneas contiguas (como en una ficha de
    equipo). Solo cargos de decisión (propietario, gerente, fundador, director...); un recepcionista no."""
    lineas = pag.lineas
    cands = []
    for i, ln in enumerate(lineas):
        if len(ln) > 160:
            continue
        mc = _RX_CARGO.search(ln)
        if not mc:
            continue
        cargo = _limpio(mc.group(0).lower(), 40)
        nombre = ""
        resto_antes = ln[:mc.start()].strip(" -–—,:·|()")
        resto_desp = ln[mc.end():].strip(" -–—,:·|()")
        for cand in (resto_antes, resto_desp):
            c = re.sub(r"^(?:de\s+la\s+empresa|de|es|:)\s+", "", cand).strip(" -–—,:·|()")
            if es_nombre_persona(c):
                nombre = c
                break
        if not nombre and len(ln) <= 45 and not (resto_antes or resto_desp):   # la línea es solo el cargo
            vecinas = [lineas[j] for j in (i - 1, i + 1)
                       if 0 <= j < len(lineas) and len(lineas[j]) <= 45 and not _RX_CARGO.search(lineas[j])
                       and es_nombre_persona(lineas[j])]
            if vecinas:      # ficha de equipo: el nombre va justo encima del cargo (si no, justo debajo)
                nombre = vecinas[0]
        nombre = nombre.strip(" .,;:")
        if nombre and anclado(nombre, pag.texto):
            cands.append({"nombre": _limpio(nombre, 80), "cargo": cargo, "rango": _rango_cargo(cargo)})
    if not cands:
        return None
    cands.sort(key=lambda c: c["rango"])
    return cands[0]


# ---------------------------------------------------------------------------
# Auditoría de la web (cabeceras y HTML)
# ---------------------------------------------------------------------------

_HUELLAS_CMS = (
    ("WordPress", re.compile(r"wp-content|wp-includes", re.I)),
    ("Shopify", re.compile(r"cdn\.shopify\.com|Shopify\.theme", re.I)),
    ("Wix", re.compile(r"static\.wixstatic\.com|wix\.com/website|X-Wix-", re.I)),
    ("Squarespace", re.compile(r"static1?\.squarespace\.com|squarespace-cdn", re.I)),
    ("Webflow", re.compile(r"assets\.website-files\.com|webflow\.com|data-wf-page", re.I)),
    ("PrestaShop", re.compile(r"prestashop|/modules/ps_|/themes/[^/]+/assets/cache/theme-", re.I)),
    ("Joomla", re.compile(r"/media/jui/|/media/system/js/|joomla", re.I)),
    ("Drupal", re.compile(r"Drupal\.settings|drupal-settings-json|/sites/default/files", re.I)),
    ("Magento", re.compile(r"Mage\.Cookies|/static/frontend/Magento|/skin/frontend/", re.I)),
    ("Jimdo", re.compile(r"jimdo", re.I)),
    ("GoDaddy Website Builder", re.compile(r"img\d?\.wsimg\.com|websites\.godaddy", re.I)),
    ("Framer", re.compile(r"framerusercontent\.com", re.I)),
    ("Blogger", re.compile(r"blogger\.com/static|\.blogspot\.", re.I)),
)
_RX_GENERATOR = re.compile(r"(WordPress|Joomla!?|Drupal|PrestaShop|Wix\.com|Squarespace|Webflow|Magento|Shopify|Jimdo|Odoo)\s*(\d+(?:\.\d+){0,2})?", re.I)
_RX_WP_VER = re.compile(r"wp-(?:emoji-release\.min\.js|includes/css/dist/block-library/style(?:\.min)?\.css)\?ver=(\d+\.\d+(?:\.\d+)?)", re.I)


def _version_tupla(v):
    try:
        return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])
    except ValueError:
        return ()


def detectar_cms(pag, cabeceras):
    """-> {"nombre","version","pistas"} o {}. La versión solo si está escrita (generator o ?ver= del
    núcleo de WordPress); nunca se estima."""
    raw = pag.html_crudo[:400_000]
    nombre, version = "", ""
    g = pag.metas.get("generator", "")
    for m in _RX_GENERATOR.finditer(g):
        n = m.group(1).rstrip("!").replace("Wix.com", "Wix")
        nombre = {"wordpress": "WordPress", "joomla": "Joomla", "drupal": "Drupal", "prestashop": "PrestaShop",
                  "wix": "Wix", "squarespace": "Squarespace", "webflow": "Webflow", "magento": "Magento",
                  "shopify": "Shopify", "jimdo": "Jimdo", "odoo": "Odoo"}.get(n.lower(), n)
        version = m.group(2) or ""
        break
    if not nombre:
        for n, rx in _HUELLAS_CMS:
            if rx.search(raw) or rx.search(" ".join("%s: %s" % kv for kv in (cabeceras or {}).items())):
                nombre = n
                break
    if nombre == "WordPress" and not version:
        m = _RX_WP_VER.search(raw)
        if m:
            version = m.group(1)
    if not nombre:
        return {}
    pistas = []
    if re.search(r"elementor", raw, re.I):
        pistas.append("Elementor")
    if re.search(r"/_next/", raw):
        pistas.append("Next.js")
    out = {"nombre": nombre, "version": version, "pistas": pistas}
    srv = (cabeceras or {}).get("server", "")
    if srv:
        out["servidor"] = _limpio(srv, 60)
    pw = (cabeceras or {}).get("x-powered-by", "")
    if pw:
        out["powered_by"] = _limpio(pw, 60)
    return out


def cms_fuera_de_soporte(cms):
    """Motivo en llano si el CMS con versión escrita está claramente anticuado; si no, ''."""
    n, v = cms.get("nombre", ""), _version_tupla(cms.get("version", ""))
    if not v:
        return ""
    if n == "WordPress" and v < (6, 0):
        return "WordPress %s es anterior a la 6.0 (mayo de 2022)" % cms["version"]
    if n == "Drupal" and v[0] <= 7:
        return "Drupal %s no tiene soporte desde enero de 2025" % cms["version"]
    if n == "Joomla" and v[0] <= 3:
        return "Joomla %s no tiene soporte desde agosto de 2023" % cms["version"]
    if n == "PrestaShop" and v[:2] < (1, 7):
        return "PrestaShop %s está fuera de soporte" % cms["version"]
    if n == "Magento" and v[0] < 2:
        return "Magento %s no tiene soporte desde 2020" % cms["version"]
    return ""


_RX_PIXEL = (
    ("meta_pixel", re.compile(r"fbq\(|connect\.facebook\.net/[^\"']*fbevents|facebook\.com/tr\?", re.I)),
    ("google_analytics", re.compile(r"gtag\(|google-analytics\.com|googletagmanager\.com/gtag/js|\bG-[A-Z0-9]{8,12}\b|\bUA-\d{4,10}-\d+", re.I)),
    ("google_ads", re.compile(r"googleadservices\.com|\bAW-\d{6,}", re.I)),
    ("tiktok_pixel", re.compile(r"analytics\.tiktok\.com", re.I)),
    ("linkedin_insight", re.compile(r"snap\.licdn\.com|_linkedin_partner_id", re.I)),
    ("plausible", re.compile(r"plausible\.io/js", re.I)),
    ("matomo", re.compile(r"matomo|piwik", re.I)),
    ("hotjar", re.compile(r"static\.hotjar\.com|hjid", re.I)),
    ("clarity", re.compile(r"clarity\.ms", re.I)),
    ("umami", re.compile(r"umami", re.I)),
)
_RX_GTM = re.compile(r"googletagmanager\.com/(?:gtm\.js|ns\.html)|\bGTM-[A-Z0-9]{4,10}\b", re.I)
_RX_RESERVAS_TXT = re.compile(r"\breserv(?:a|ar|as|e|ad|amos)\b|\bbooking\b|\bpedir\s+cita\b|\bcita\s+online\b|\bcita\s+previa\b|"
                              r"\bsolicita(?:r)?\s+(?:tu\s+)?cita\b|\bagenda\s+(?:tu\s+)?cita\b|\breserva\s+online\b", re.I)
_RX_RESERVAS_PROV = re.compile(r"thefork|covermanager|calendly|reservio|treatwell|doctoralia|simplybook|bookeo|booksy|setmore|"
                               r"fresha|agenda\.?pro|miagenda|timify|opentable|resengo|quandoo|mindbody|cal\.com|acuityscheduling|"
                               r"zenchef|fidelizador|cliniccloud|dentalink|gesden|mailchimp\.com/schedul", re.I)
_SECTORES_CITA = re.compile(r"peluquer|barber|dent|clinic|fisio|estetic|spa\b|masaje|restaur|psicolog|veterin|podolog|optic|"
                            r"gimnasi|yoga|pilates|centro de belleza|u[ñn]as|manicur|osteopat|nutricion|terapia|logopedia|taller|tatua|"
                            r"medic|quiropr|acupuntur", re.I)


def detectar_medicion(pag):
    """-> (herramientas, gtm). Busca en HTML y scripts. Con GTM, un «sin píxel» no se puede afirmar."""
    raw = pag.html_crudo[:600_000] + "\n" + pag.scripts_inline + "\n" + " ".join(pag.scripts_src)
    herramientas = [n for n, rx in _RX_PIXEL if rx.search(raw)]
    return herramientas, bool(_RX_GTM.search(raw))


def detectar_reservas(pag):
    raw = pag.html_crudo[:600_000] + " " + " ".join(pag.scripts_src) + " " + " ".join(pag.iframes)
    if _RX_RESERVAS_PROV.search(raw):
        return True
    return bool(_RX_RESERVAS_TXT.search(pag.texto)) or any(_RX_RESERVAS_TXT.search(e.get("texto", "")) for e in pag.enlaces)


def anio_copyright(pag):
    """El año más reciente que aparece pegado a ©, «copyright» o «derechos reservados» en el texto visible
    (o 0). «© 2014-2024» da 2024."""
    mejor = 0
    ahora = datetime.date.today().year
    for ln in pag.lineas:
        for m in re.finditer(r"(?:©|&copy;|\(c\)|copyright|derechos\s+reservados)[^0-9]{0,40}((?:19|20)\d\d)(?:\s*[-–—/]\s*((?:19|20)?\d\d))?", ln, re.I):
            ys = [int(m.group(1))]
            if m.group(2):
                s = m.group(2)
                ys.append(int(s) if len(s) == 4 else int(m.group(1)[:2] + s))
            y = max(ys)
            if y <= ahora + 1:
                mejor = max(mejor, y)
    return mejor


_BENIGNOS = re.compile(r"(?:^|\.)(?:google|goo\.gl|gstatic|youtube|facebook|instagram|twitter|x|linkedin|tiktok|pinterest|whatsapp|"
                       r"wa|wordpress|wp|elementor|wix|shopify|godaddy|squarespace|webflow|cookiebot|iubenda|cookieyes|termsfeed|"
                       r"onetrust|trustpilot|tripadvisor|doctoralia|paypal|stripe|visa|mastercard|apple|microsoft|bing|"
                       r"europa|gob|acelerapyme|red|kitdigital|incibe|aepd|ico|cloudflare|jsdelivr|fontawesome|gravatar|"
                       r"schema|w3|creativecommons|apache|nginx|mailchimp|calendly|telegram|spotify|vimeo|issuu|flickr|"
                       r"thefork|booking|airbnb)\.(?:com|es|org|net|eu|io|me|gl|ly|be|gob\.es|europa\.eu)$|\.gob\.es$|\.gov$|\.edu$", re.I)
_RX_CREDITO_FUERTE = re.compile(r"(?:desarrollad[oa]|dise[ñn]ad[oa]|creada?|hech[oa]|realizad[oa]|programad[oa]|web|p[aá]gina\s+web|"
                                r"sitio\s+web|marketing|powered|designed|developed|built|created|website|by)\s*(?:por|by|con|&|:)\s*$", re.I)
_RX_CREDITO_DESCRIPTIVO = re.compile(r"dise[ñn]o\s+web|dise[ñn]o\s+de\s+p[aá]ginas|web\s+design|website\s+design|marketing\s+digital|"
                                     r"digital\s+marketing|\bseo\b|agencia|ag[eè]ncia|agency|desarrollo\s+web|web\s+development|"
                                     r"creaci[oó]n\s+de\s+p[aá]ginas|posicionamiento|dise[ñn]o\s+gr[aá]fico|programaci[oó]n", re.I)


def detectar_agencia(pag, dominio):
    """Agencia que hizo la web, por el crédito del pie. Confianza 0,9 (crédito explícito), 0,75 (ancla
    descriptiva) o 0,35 (enlace pelado); solo se devuelve si >= 0,75 (un incumbente falso es peor que
    callar). -> {"nombre","url","confianza"} o None."""
    for e in pag.enlaces:
        if not e.get("pie"):
            continue
        href = (e.get("href") or "").strip()
        if not href.lower().startswith(("http://", "https://")):
            continue
        d = comun.norm_dominio(href)
        if not d or d == dominio or _BENIGNOS.search(d) or comun.es_agregador(d):
            continue
        antes, ancla = e.get("antes", ""), e.get("texto", "")
        if _RX_CREDITO_FUERTE.search(antes[-60:]) or _RX_CREDITO_FUERTE.search(ancla[:40]):
            conf = 0.9
        elif _RX_CREDITO_DESCRIPTIVO.search(ancla) or _RX_CREDITO_DESCRIPTIVO.search(antes[-60:]):
            conf = 0.75
        else:
            conf = 0.35
        if conf >= 0.75:
            return {"nombre": _limpio(ancla, 60) or d, "url": comun.norm_url(href) or href, "dominio": d,
                    "confianza": conf}
    return None


_RX_SPA_RAIZ = frozenset(("root", "app", "__next", "__nuxt", "___gatsby", "react-root", "q-app", "svelte"))


def necesita_navegador(pag):
    """(bool, motivo): el HTML es un cascarón que se rellena con JavaScript (SPA, Elementor o Wix sin
    contenido) y por eso no hay contactos que leer sin un navegador."""
    visible = sum(len(x) for x in pag.lineas)
    raw = pag.html_crudo[:300_000]
    if visible >= 350:
        return False, ""
    if pag.ids & _RX_SPA_RAIZ and len(pag.scripts_src) >= 1:
        return True, "la página es una aplicación de JavaScript (React/Vue/Next) casi vacía: %d caracteres de texto" % visible
    if re.search(r"javascript", pag.noscript, re.I) and visible < 200:
        return True, "la página pide activar JavaScript y trae %d caracteres de texto" % visible
    if re.search(r"elementor", raw, re.I):
        return True, "Elementor sin contenido en el HTML (%d caracteres): se pinta con JavaScript" % visible
    if re.search(r"wix\.com|thunderbolt", raw, re.I) and visible < 200:
        return True, "web de Wix sin contenido en el HTML (%d caracteres)" % visible
    if visible < 120 and len(pag.scripts_src) >= 3:
        return True, "casi no hay texto (%d caracteres) y sí varios scripts" % visible
    return False, ""


# ---------------------------------------------------------------------------
# Red: portada, comprobación doble, páginas
# ---------------------------------------------------------------------------

def _get(url, pausa, cache_dias=7):
    return comun.http_get(url, pausa=pausa, cache_dias=cache_dias, max_bytes=MAX_BYTES_PAGINA, timeout=20)


def _pedir_portada(url, pausa, cache_dias=7):
    """Como _get, pero separa «robots.txt no deja» de «el servidor no responde»: comun también devuelve
    robots=True cuando no pudo leer robots.txt (DNS, tiempo agotado). Si el propio robots.txt falla
    por red, se devuelve ese fallo (la web está caída); si da muro o 429, el muro."""
    r = _get(url, pausa, cache_dias)
    if not getattr(r, "robots", False):
        return r
    p = urllib.parse.urlsplit(url)
    sonda = comun.http_get("%s://%s/robots.txt" % (p.scheme, p.netloc), pausa=pausa, robots=False, timeout=15,
                           cache_dias=cache_dias if cache_dias else 0)
    if sonda.muro or sonda.status == 429:
        return sonda
    if sonda.status == 0 and not getattr(sonda, "robots", False):
        sonda.url = url
        return sonda
    return r


def _es_html(r):
    ct = (r.cabeceras or {}).get("content-type", "")
    return (not ct) or "html" in ct.lower() or "xml" in ct.lower() or r.texto.lstrip()[:15].lower().startswith(("<!doctype", "<html"))


def _motivo_llano(motivo):
    """El motivo técnico de una caída, dicho para una persona (sale en el panel y en las hojas)."""
    m = str(motivo or "")
    if re.search(r"nodename nor servname|name or service not known|getaddrinfo|no address associated|name resolution|nxdomain", m, re.I):
        return "la dirección de la web ya no existe"
    if re.search(r"refused|rechaz|errno (?:61|111|10061)", m, re.I):
        return "el servidor rechaza la conexión"
    return m


_RX_CAIDA_RED = re.compile(r"nodename nor servname|name or service not known|getaddrinfo|no address associated|"
                           r"name resolution|nxdomain|refused|rechaz|errno (?:61|111|10061)", re.I)


def _clase_fallo(r):
    """'robots' | 'bloqueada' | 'caida' | 'no_comprobable' | 'cert' | 'ok'.
    caida solo con dominio que no resuelve, conexión rechazada o HTTP 404/410/5xx; un timeout u otro fallo
    (el servidor puede estar frenando al bot) es no_comprobable."""
    if r.ok:
        return "ok"
    if getattr(r, "robots", False):
        return "robots"
    if r.muro or r.status in (401, 403, 406, 429, 451):
        return "bloqueada"
    if r.error and r.error.startswith("certificado TLS"):
        return "cert"
    if r.status in (404, 410) or r.status >= 500:
        return "caida"
    if not r.status and _RX_CAIDA_RED.search(r.error or ""):
        return "caida"
    return "no_comprobable"


def _variantes(url):
    """La misma portada con el esquema contrario (http <-> https)."""
    p = urllib.parse.urlsplit(url)
    otro = "http" if p.scheme == "https" else "https"
    return urllib.parse.urlunsplit((otro, p.netloc, p.path or "/", "", ""))


def traer_portada(url, pausa=1.0):
    """Pide la portada con doble comprobación si falla. -> dict
    {"resp","pag","estado","peticiones","https","notas","caida":{...}|None}
    estado: ok | caida | bloqueada | robots"""
    out = {"resp": None, "estado": "", "peticiones": 0, "https_valido": None, "notas": [], "caida": None, "url_pedida": url}
    r = _pedir_portada(url, pausa)
    out["peticiones"] += 1
    clase = _clase_fallo(r)
    if clase == "ok":
        out["resp"] = r
        out["estado"] = "ok"
        return out
    if clase in ("robots", "bloqueada"):
        out["resp"], out["estado"] = r, clase
        return out
    # fallo de verdad: certificado, DNS, tiempo, 5xx, 404. Segunda comprobación tras una pausa.
    if clase == "cert":
        out["https_valido"] = r.error
        alt = _variantes(url)
        r2 = _pedir_portada(alt, pausa)
        out["peticiones"] += 1
        if r2.ok:
            out["resp"], out["estado"] = r2, "ok"
            out["notas"].append("https falla por certificado y http sí responde")
            return out
        clase2 = _clase_fallo(r2)
        if clase2 in ("robots", "bloqueada"):
            out["resp"], out["estado"] = r2, clase2
            return out
        r = r2 if r2.status or not r.status else r
    time.sleep(max(0.0, ESPERA_DOBLE))
    r3 = _pedir_portada(url, pausa, cache_dias=0)
    out["peticiones"] += 1
    if r3.ok:
        out["resp"], out["estado"] = r3, "ok"
        out["notas"].append("falló la primera vez (%s) y respondió a la segunda" % (r.error or "HTTP %s" % r.status))
        return out
    if _clase_fallo(r3) in ("robots", "bloqueada"):
        out["resp"], out["estado"] = r3, _clase_fallo(r3)
        return out
    clase1 = clase if clase != "cert" else _clase_fallo(r)
    if clase != "cert":
        alt = _variantes(url)
        r4 = _pedir_portada(alt, pausa, cache_dias=0)
        out["peticiones"] += 1
        if r4.ok:
            out["resp"], out["estado"] = r4, "ok"
            out["notas"].append("la dirección pedida falla (%s) pero %s responde" % (r3.error or r3.status, alt))
            return out
    motivo = r3.error or ("HTTP %s" % r3.status)
    if _clase_fallo(r3) == "caida" and clase1 == "caida":
        out["resp"], out["estado"] = r3, "caida"
    else:
        out["resp"], out["estado"] = r3, "no_comprobable"
        out["notas"].append("no se puede comprobar: %s" % motivo)
    out["caida"] = {"motivo": _limpio(motivo, 160), "status": r3.status, "primera": _limpio(r.error or "HTTP %s" % r.status, 160)}
    return out


def _seguir_refresco(pag, base, pausa, presupuesto):
    """Páginas-cascarón con <meta refresh> a otra ruta del mismo sitio: se sigue una vez."""
    if not pag.refresh or presupuesto <= 0:
        return None
    m = re.search(r"url\s*=\s*['\"]?([^'\"\s;]+)", pag.refresh, re.I)
    if not m:
        return None
    destino = urllib.parse.urljoin(base, m.group(1))
    if _clave_url(destino) == _clave_url(base) or not _mismo_sitio(destino, comun.norm_dominio(base)):
        return None
    return destino


# ---------------------------------------------------------------------------
# Auditoría de una ficha
# ---------------------------------------------------------------------------

def _en_lista(lista, valor):
    for x in lista:
        if x == valor or (isinstance(x, dict) and valor in x.values()):
            return True
    return False


def _poner_senal(ficha, senal, valor, evidencia, caduca=""):
    sen = ficha.get("senales")
    if not isinstance(sen, list):
        sen = ficha["senales"] = []
    sen[:] = [s for s in sen if not (isinstance(s, dict) and s.get("senal") == senal and s.get("fuente") == FUENTE)]
    sen.append({"senal": senal, "valor": _limpio(valor, 200), "peso": PESOS[senal], "evidencia_url": evidencia or "",
                "fuente": FUENTE, "fecha": comun.hoy(), "caduca": caduca})


def _quitar_senales_web(ficha, nombres):
    sen = ficha.get("senales")
    if isinstance(sen, list):
        sen[:] = [s for s in sen if not (isinstance(s, dict) and s.get("fuente") == FUENTE and s.get("senal") in nombres)]


def _sumar_dias(n):
    return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()


def _fijar(ficha, campo, valor, url, metodo, cambios):
    if comun.fijar(ficha, campo, valor, fuente=FUENTE, url=url, metodo=metodo):
        cambios.append(campo)
        return True
    return False


def _es_sector_con_cita(ficha):
    t = _plano("%s %s" % (ficha.get("categoria", ""), ficha.get("nombre", "")))
    return bool(_SECTORES_CITA.search(t))


class _Acumulado:
    def __init__(self):
        self.telefonos = []      # (norm, metodo, url)
        self.emails = []         # dict email, rol, metodo, url, zona
        self.whatsapps = []      # (e164, url)
        self.redes = {}
        self.jsonld = []         # (dict extraído, url)
        self.legal = None        # (dict, url)
        self.decisores = []      # (dict, url, metodo)
        self.paginas = []        # urls leídas
        self.textos = []
        self.agencia = None
        self.equipo = []         # (dict de contar_equipo, url): solo de portada, equipo y contacto


def _absorber(acu, pag, url, tipo, pais, dominio):
    """Suma lo que da una página ya analizada al acumulado."""
    acu.paginas.append(url)
    acu.textos.append(pag.texto)
    if tipo in ("home", "equipo", "contacto"):       # en un aviso legal, «más de 50 trabajadores» habla de otra cosa
        acu.equipo.append((contar_equipo(pag.texto), url))
    zona = "contacto" if tipo in ("contacto", "legal", "privacidad", "condiciones") else "otra"
    for t, metodo in telefonos_de(pag, pais):
        if not any(x[0]["e164"] == t["e164"] for x in acu.telefonos):
            acu.telefonos.append((t, metodo, url))
    for e, metodo in emails_de_pagina(pag):
        if not any(x["email"] == e for x in acu.emails):
            acu.emails.append({"email": e, "rol": rol_email(e), "metodo": metodo, "url": url, "zona": zona})
    for w in whatsapps_de(pag, pais):
        if not any(x[0] == w for x in acu.whatsapps):
            acu.whatsapps.append((w, url))
    for red, u in redes_de(pag).items():
        acu.redes.setdefault(red, u)
    if pag.jsonld:
        j = extraer_jsonld(pag.jsonld)
        acu.jsonld.append((j, url))
        for t in j["telefonos"]:
            n = comun.norm_telefono(t, pais)
            if n and n["tipo"] != "especial" and not any(x[0]["e164"] == n["e164"] for x in acu.telefonos):
                acu.telefonos.append((n, "scrape_estructurado", url))
        for e in j["emails"]:
            e = email_valido(_desofuscar(e))
            if e and not any(x["email"] == e for x in acu.emails):
                acu.emails.append({"email": e, "rol": rol_email(e), "metodo": "scrape_estructurado", "url": url, "zona": "contacto"})
        for s in j["redes"]:
            r = red_social(s)
            if r:
                acu.redes.setdefault(r[0], r[1])
        for p in j["personas"]:
            if es_nombre_persona(p["nombre"]) and _RX_CARGO.search(p["cargo"] or "") and anclado(p["nombre"], pag.html_crudo):
                acu.decisores.append(({"nombre": p["nombre"], "cargo": p["cargo"].lower(), "rango": _rango_cargo(p["cargo"])},
                                      url, "scrape_estructurado"))
    if tipo in ("legal", "privacidad", "condiciones"):
        leg = extraer_legal(pag.texto, pais, url)
        puntos = sum(1 for k in ("razon_social", "cif", "representante", "registro_mercantil", "direccion_social") if leg.get(k)) \
            + (2 if leg.get("persona_fisica") is True else 0)
        if puntos and (acu.legal is None or puntos > acu.legal[2]):
            acu.legal = (leg, url, puntos)
    d = extraer_decisor(pag)
    if d and tipo in ("equipo", "contacto", "home"):
        acu.decisores.append((d, url, "regex"))


def _aplicar(ficha, acu, home_url, dominio, pais):
    """Escribe en la ficha, con comun.fijar, lo que se encontró. -> lista de campos tocados."""
    cambios = []
    # teléfonos: por orden de aparición, los móviles/fijos válidos; el primero es el principal
    for t, metodo, url in acu.telefonos:
        _fijar(ficha, "telefono", t["e164"], url, metodo, cambios)
        if ficha.get("telefono") == t["e164"] and ficha.get("telefono_tipo") != t["tipo"]:
            ficha["telefono_tipo"] = t["tipo"]
        lst = ficha.get("telefonos")
        if not isinstance(lst, list):
            lst = ficha["telefonos"] = []
        if not _en_lista(lst, t["e164"]):
            lst.append(t["e164"])
            cambios.append("telefonos")
    # WhatsApp: solo el que el negocio publica
    for w, url in acu.whatsapps:
        _fijar(ficha, "whatsapp", w, url, "scrape_estructurado", cambios)
    # emails: sin los del delegado de protección de datos; los ajenos al dominio solo si salen en contacto/legal
    utiles = []
    for e in acu.emails:
        if e["rol"] == "dpo":
            continue
        edom = comun.norm_dominio(e["email"])
        propio = edom == dominio
        gratis = comun.es_correo_gratuito(e["email"])
        if not propio and not gratis and e["zona"] != "contacto":
            continue
        utiles.append((0 if propio else 1 if gratis else 2, 0 if e["rol"] == "personal" else 1, e))
    utiles.sort(key=lambda x: (x[0], x[1]))
    for _, _, e in utiles:
        _fijar(ficha, "email", e["email"], e["url"], e["metodo"], cambios)
        lst = ficha.get("emails")
        if not isinstance(lst, list):
            lst = ficha["emails"] = []
        if not _en_lista(lst, e["email"]):
            lst.append(e["email"])
            cambios.append("emails")
    # redes
    if acu.redes:
        previas = ficha.get("redes") if isinstance(ficha.get("redes"), dict) else {}
        fusion = dict(acu.redes)
        fusion.update(previas)           # lo que ya había manda; la web añade lo que falta
        if fusion != previas:
            for red, u in acu.redes.items():
                if red not in previas:
                    comun.fijar(ficha, "redes", fusion, fuente=FUENTE, url=home_url, metodo="scrape_estructurado")
                    cambios.append("redes")
                    break
    # volumen: reseñas y nota del JSON-LD; profesionales (lo mayor que conste) y recepción
    equipo = [(j["empleados"], url, "scrape_estructurado") for j, url in acu.jsonld if j.get("empleados")]
    equipo += [(e["profesionales"], url, "regex") for e, url in acu.equipo if e["profesionales"]]
    if equipo:
        n, url, metodo = max(equipo, key=lambda x: x[0])
        if comun.fijar_cifra(ficha, "profesionales", n, fuente=FUENTE, url=url, metodo=metodo):
            cambios.append("profesionales")
    con_recepcion = next((url for e, url in acu.equipo if e["recepcion"]), None)
    if con_recepcion and ficha.get("recepcion") is None:
        _fijar(ficha, "recepcion", True, con_recepcion, "regex", cambios)
    for j, url in acu.jsonld:
        if j.get("resenas") is not None:
            if comun.fijar_cifra(ficha, "resenas", j["resenas"], fuente=FUENTE, url=url, metodo="scrape_estructurado"):
                cambios.append("resenas")
            if j.get("valoracion") is not None:
                comun.fijar_cifra(ficha, "valoracion", j["valoracion"], fuente=FUENTE, url=url, metodo="scrape_estructurado")
            break
    # JSON-LD: horario y, solo si no había, dirección
    for j, url in acu.jsonld:
        if j["horario"] and not ficha.get("horario"):
            _fijar(ficha, "horario", j["horario"], url, "scrape_estructurado", cambios)
        if j["direccion"] and not ficha.get("direccion"):
            if _fijar(ficha, "direccion", j["direccion"], url, "scrape_estructurado", cambios):
                if j["cp"] and not ficha.get("cp"):
                    _fijar(ficha, "cp", j["cp"], url, "scrape_estructurado", cambios)
                if j["municipio"] and not ficha.get("municipio"):
                    _fijar(ficha, "municipio", j["municipio"], url, "scrape_estructurado", cambios)
        if j["cif"] and not es_nif_persona(j["cif"]) and not (acu.legal and acu.legal[0].get("cif")):
            _fijar(ficha, "cif", j["cif"], url, "scrape_estructurado", cambios)
        if j["razon_social"] and not (acu.legal and acu.legal[0].get("razon_social")):
            if razones_sociales(j["razon_social"]) or razones_sociales(j["razon_social"], ext=True):
                _fijar(ficha, "razon_social", j["razon_social"], url, "scrape_estructurado", cambios)
            elif es_nombre_persona(j["razon_social"]) and ficha.get("es_persona_fisica") is None:
                # un «legalName» que es un nombre de persona: autónomo. Se marca, no se guarda el nombre.
                if comun.fijar(ficha, "es_persona_fisica", True, fuente=FUENTE, url=url, metodo="scrape_estructurado"):
                    cambios.append("es_persona_fisica")
    # identidad legal
    auditoria_legal = {}
    if acu.legal:
        leg, url, _ = acu.legal
        if leg["razon_social"]:
            _fijar(ficha, "razon_social", leg["razon_social"], url, "regex", cambios)
        if leg["cif"]:
            _fijar(ficha, "cif", leg["cif"], url, "regex", cambios)
        if leg["direccion_social"]:
            _fijar(ficha, "direccion_social", leg["direccion_social"], url, "regex", cambios)
        if leg["persona_fisica"] is not None and ficha.get("es_persona_fisica") is None:
            if comun.fijar(ficha, "es_persona_fisica", leg["persona_fisica"], fuente=FUENTE, url=url, metodo="regex"):
                cambios.append("es_persona_fisica")
        if leg["registro_mercantil"]:
            auditoria_legal["registro_mercantil"] = leg["registro_mercantil"]
        if leg["id_fiscal"]:
            auditoria_legal["id_fiscal"] = leg["id_fiscal"]
        if leg["avisos"]:
            auditoria_legal["avisos_legal"] = leg["avisos"]
        if leg["representante"]:
            acu.decisores.append(({"nombre": leg["representante"]["nombre"], "cargo": leg["representante"]["cargo"],
                                   "rango": _rango_cargo(leg["representante"]["cargo"])}, url, "regex"))
    # decisor: el de mejor cargo, con nombre literal en la página
    if acu.decisores:
        acu.decisores.sort(key=lambda x: x[0]["rango"])
        d, url, metodo = acu.decisores[0]
        valor = {"nombre": d["nombre"], "cargo": d["cargo"], "url": url, "fuente": FUENTE}
        if comun.fijar(ficha, "decisor", valor, fuente=FUENTE, url=url, metodo=metodo):
            cambios.append("decisor")
    if not ficha.get("dominio") and dominio:
        ficha["dominio"] = dominio
    return cambios, auditoria_legal


def auditar_ficha(ficha, max_paginas=MAX_PAGINAS_DEFECTO, pausa=1.0):
    """Lee la web de una ficha y la completa (modifica la ficha). Nunca lanza excepción.
    -> dict resumen: {"id","nombre","estado","peticiones","paginas","campos","senales","necesita_navegador","avisos"}
    estado: ok | caida | bloqueada | robots | sin_web | solo_redes"""
    t0 = time.time()
    res = {"id": ficha.get("id", ""), "nombre": ficha.get("nombre", ""), "estado": "", "peticiones": 0,
           "paginas": [], "campos": [], "senales": [], "necesita_navegador": False, "avisos": []}
    try:
        _auditar(ficha, max(1, min(int(max_paginas), 8)), pausa, res)
    except Exception as e:     # un fallo en una web no tumba las demás
        res["estado"] = res["estado"] or "error"
        res["avisos"].append("fallo inesperado: %s: %s" % (type(e).__name__, e))
        comun.anotar_intento("web", FUENTE, "error", "fallo inesperado en %s: %s" % (ficha.get("web", ""), e),
                             segundos=round(time.time() - t0, 2))
    return res


def _auditar(ficha, max_paginas, pausa, res):
    t0 = time.time()
    pais = (ficha.get("pais") or "ES").upper()
    url0 = comun.norm_url(ficha.get("web"))
    previa = ficha.get("auditoria_web") if isinstance(ficha.get("auditoria_web"), dict) else {}
    if not url0:
        res["estado"] = "sin_web"
        comun.anotar_intento("web", FUENTE, "no_aplica", "la ficha no tiene web", segundos=0.0)
        return

    # La «web» es un perfil de red social: no hay web propia que leer; sí hay una red y una señal.
    if comun.es_agregador(url0):
        res["estado"] = "solo_redes"
        r = red_social(url0)
        cambios = []
        if r:
            previas = ficha.get("redes") if isinstance(ficha.get("redes"), dict) else {}
            if r[0] not in previas:
                fusion = dict(previas)
                fusion[r[0]] = r[1]
                if comun.fijar(ficha, "redes", fusion, fuente=FUENTE, url=url0, metodo="regex"):
                    cambios.append("redes")
        _poner_senal(ficha, "sin_web", "la web que consta es un perfil de %s, no una web propia" % (comun.norm_dominio(url0) or "una red"), url0)
        ficha["auditoria_web"] = dict(previa, fecha=comun.hoy(), estado="solo_redes", url=url0)
        res["campos"], res["senales"] = cambios, ["sin_web"]
        comun.anotar_intento("web", FUENTE, "hit", "la web es un perfil social: señal sin_web", n=1, segundos=round(time.time() - t0, 2))
        _marcar(ficha)
        return

    dominio = comun.norm_dominio(url0)
    portada = traer_portada(url0, pausa)
    res["peticiones"] += portada["peticiones"]
    estado = portada["estado"]
    res["estado"] = estado
    resp = portada["resp"]
    aud = dict(previa)
    aud.update({"fecha": comun.hoy(), "estado": estado, "url": url0})

    if estado == "robots":
        aud["motivo"] = "robots.txt no deja leer la web"
        ficha["auditoria_web"] = aud
        comun.anotar_intento("web", FUENTE, "no_aplica", "robots.txt de %s no deja leer la portada" % dominio,
                             segundos=round(time.time() - t0, 2))
        return
    if estado == "bloqueada":
        aud["motivo"] = "la web respondió con un muro o un bloqueo (HTTP %s): no se insiste" % (resp.status if resp is not None else "?")
        aud["no_comprobable"] = aud["motivo"]
        _quitar_senales_web(ficha, ("web_caida",))
        ficha["auditoria_web"] = aud
        res["avisos"].append("la web de %s está tras un muro: se necesita navegador y una persona" % dominio)
        res["necesita_navegador"] = True
        aud["necesita_navegador"] = True
        comun.anotar_intento("web", FUENTE, "muro", "%s respondió con muro o bloqueo (HTTP %s)" % (dominio, resp.status if resp else "?"),
                             segundos=round(time.time() - t0, 2))
        return
    if estado == "no_comprobable":
        cd = portada["caida"] or {}
        aud["no_comprobable"] = "no se pudo comprobar (%s): no es una caída, sin señal" % cd.get("motivo", "")
        aud["motivo"] = aud["no_comprobable"]
        aud.pop("caida_vista", None)
        _quitar_senales_web(ficha, ("web_caida",))
        ficha["auditoria_web"] = aud
        comun.anotar_intento("web", FUENTE, "error", "no comprobable (%s): sin señal web_caida" % cd.get("motivo", ""), n=1,
                             segundos=round(time.time() - t0, 2))
        return
    if estado == "caida":
        cd = portada["caida"] or {}
        vistas = [d for d in (previa.get("caida_vista") or []) if isinstance(d, str)]
        if comun.hoy() not in vistas:
            vistas.append(comun.hoy())
        aud["caida_vista"] = vistas[-5:]
        aud["motivo"] = "no responde: %s" % cd.get("motivo", "")
        extra = ""
        if len(set(vistas)) >= 2:
            extra = " (confirmada en %d días distintos)" % len(set(vistas))
        _poner_senal(ficha, "web_caida", "no responde en dos comprobaciones: %s%s" % (_motivo_llano(cd.get("motivo", "")), extra), url0, _sumar_dias(7))
        ficha["auditoria_web"] = aud
        res["senales"] = ["web_caida"]
        comun.anotar_intento("web", FUENTE, "miss", "web caída en dos comprobaciones: %s" % cd.get("motivo", ""), n=1,
                             segundos=round(time.time() - t0, 2))
        _marcar(ficha)
        return

    # --- la portada respondió
    pag = parsear_html(resp.texto, resp.url or url0)
    gastadas = portada["peticiones"]
    aud.pop("motivo", None)
    aud.pop("caida_vista", None)
    destino = _seguir_refresco(pag, pag.url, pausa, max_paginas - gastadas)
    if destino and not pag.lineas:
        r2 = _get(destino, pausa)
        gastadas += 1
        res["peticiones"] += 1
        if r2.ok:
            pag = parsear_html(r2.texto, r2.url or destino)
            resp = r2
    home_url = resp.url or url0
    acu = _Acumulado()
    _absorber(acu, pag, home_url, "home", pais, dominio)
    cabeceras = resp.cabeceras or {}

    # HTTPS
    esquema_final = urllib.parse.urlsplit(home_url).scheme
    sin_https = ""
    if portada["https_valido"]:
        sin_https = "el certificado de https no es válido: %s" % portada["https_valido"]
    elif esquema_final == "http":
        if gastadas < max_paginas:
            sonda = _get(_variantes(home_url), pausa)
            gastadas += 1
            res["peticiones"] += 1
            if sonda.ok:
                sin_https = "entrar por http no lleva a https (https sí funciona)"
            elif sonda.error and sonda.error.startswith("certificado TLS"):
                sin_https = "solo http; el certificado de https no es válido"
            else:
                sin_https = "la web solo funciona en http"
        else:
            sin_https = "la web carga en http y no redirige a https"
    aud["https"] = (esquema_final == "https") and not portada["https_valido"]

    # páginas de contacto, aviso legal, equipo
    restante = max_paginas - gastadas
    elegidas = elegir_paginas(pag.enlaces, home_url, tengo=acu.paginas, cuantas=restante)
    tipos = {t for _u, t in elegidas}
    if restante - len(elegidas) > 0 and not ({"legal", "privacidad"} & tipos and "contacto" in tipos):
        # faltan páginas clave: un mapa del sitio (robots.txt lo cachea comun) y, si no, una ruta típica
        p = urllib.parse.urlsplit(home_url)
        origen = "%s://%s" % (p.scheme, p.netloc)
        rb = comun.http_get(origen + "/robots.txt", pausa=pausa, robots=False, timeout=15, cache_dias=7)
        sm_url = sitemap_de_robots(rb.texto) if rb.ok else ""
        if not sm_url:
            sm_url = origen + "/sitemap.xml"
        if _mismo_sitio(sm_url, dominio) or comun.norm_dominio(sm_url) == dominio:
            sm = _get(sm_url, pausa)
            gastadas += 1
            res["peticiones"] += 1
            if sm.ok and "<loc" in sm.texto.lower():
                for u, t in paginas_de_sitemap(sm.texto, home_url):
                    if t not in tipos and _clave_url(u) not in {_clave_url(x) for x, _ in elegidas}:
                        elegidas.append((u, t))
                        tipos.add(t)
    if gastadas + len(elegidas) > max_paginas:
        orden = {"legal": 0, "contacto": 1, "privacidad": 2, "equipo": 3, "condiciones": 4}
        elegidas.sort(key=lambda x: orden.get(x[1], 9))
        elegidas = elegidas[:max(0, max_paginas - gastadas)]
        tipos = {t for _u, t in elegidas}
    if max_paginas - gastadas - len(elegidas) > 0 and not ({"legal", "privacidad"} & tipos):
        guess = {"ES": "/aviso-legal", "DE": "/impressum", "AT": "/impressum", "CH": "/impressum", "FR": "/mentions-legales",
                 "IT": "/note-legali", "PT": "/informacao-legal"}.get(pais, "/aviso-legal")
        p = urllib.parse.urlsplit(home_url)
        elegidas.append(("%s://%s%s" % (p.scheme, p.netloc, guess), "legal"))

    huella_home = hashlib.sha1(pag.texto.encode("utf-8", "ignore")).hexdigest()
    for u, tipo in elegidas:
        if gastadas >= max_paginas:
            break
        r = _get(u, pausa)
        gastadas += 1
        res["peticiones"] += 1
        if not r.ok or not _es_html(r):
            continue
        sub = parsear_html(r.texto, r.url or u)
        if hashlib.sha1(sub.texto.encode("utf-8", "ignore")).hexdigest() == huella_home:
            continue                              # soft-404: devuelve la portada con un 200
        _absorber(acu, sub, r.url or u, tipo, pais, dominio)

    # navegador
    nav, motivo_nav = necesita_navegador(pag)
    contacto_leido = bool(acu.telefonos or acu.emails or acu.whatsapps)
    if nav and contacto_leido:
        nav = False
    aud["necesita_navegador"] = nav
    if nav:
        aud["motivo_navegador"] = motivo_nav
        res["necesita_navegador"] = True
        res["avisos"].append("necesita navegador: " + motivo_nav)
    else:
        aud.pop("motivo_navegador", None)

    # --- escribir en la ficha
    cambios, legal_aud = _aplicar(ficha, acu, home_url, dominio, pais)
    aud.update(legal_aud)
    res["campos"] = sorted(set(cambios))

    # --- auditoría y señales
    _quitar_senales_web(ficha, SENALES_AUDITORIA)
    senales = []
    aud["url_final"] = home_url
    aud["paginas"] = acu.paginas
    aud["peticiones"] = res["peticiones"]
    if portada["notas"]:
        aud["notas"] = portada["notas"]
    srv = cabeceras.get("server", "")
    if srv:
        aud["servidor"] = _limpio(srv, 60)
    aud["hsts"] = "strict-transport-security" in cabeceras
    if sin_https:
        _poner_senal(ficha, "sin_https", sin_https, home_url)
        senales.append("sin_https")
    viewport = "viewport" in pag.metas
    aud["viewport"] = viewport
    if not viewport and pag.lineas:
        _poner_senal(ficha, "sin_viewport", "la portada no declara viewport: no está adaptada a móvil", home_url)
        senales.append("sin_viewport")
    cms = detectar_cms(pag, cabeceras)
    aud["cms"] = cms
    anticuado = cms_fuera_de_soporte(cms) if cms else ""
    if anticuado:
        _poner_senal(ficha, "cms_antiguo", anticuado, home_url)
        senales.append("cms_antiguo")
    anio = anio_copyright(pag)
    if not anio:
        for t in acu.textos[1:]:
            m = re.search(r"(?:©|copyright)[^0-9]{0,40}((?:19|20)\d\d)", t, re.I)
            if m:
                anio = max(anio, int(m.group(1)))
    aud["copyright"] = anio or None
    if anio and anio <= datetime.date.today().year - 3:
        _poner_senal(ficha, "web_antigua", "© %d en el pie: web sin tocar desde entonces" % anio, home_url)
        senales.append("web_antigua")
    if nav:
        aud["medicion"] = "no verificable (la página se pinta con JavaScript)"
    else:
        herr, gtm = detectar_medicion(pag)
        aud["medicion"] = herr + (["google_tag_manager"] if gtm else [])
        if not herr and not gtm:
            _poner_senal(ficha, "sin_pixel", "no hay píxel ni analítica en el HTML de la portada", home_url)
            senales.append("sin_pixel")
        elif not herr and gtm:
            aud["medicion_nota"] = "solo Google Tag Manager: lo que cargue por dentro no es verificable"
        if _es_sector_con_cita(ficha):
            reservas = any(detectar_reservas(p) for p in [pag])
            aud["reservas"] = reservas
            if not reservas:
                _poner_senal(ficha, "sin_reservas", "sector con cita y no hay reserva online en la portada", home_url)
                senales.append("sin_reservas")
    # correo gratuito: el que la ficha ya tenía o el que la web publica
    gratis = [e["email"] for e in acu.emails if e["rol"] != "dpo" and comun.es_correo_gratuito(e["email"])]
    if ficha.get("email") and comun.es_correo_gratuito(ficha["email"]):
        gratis.insert(0, ficha["email"])
    propios = [e["email"] for e in acu.emails if e["rol"] != "dpo" and comun.norm_dominio(e["email"]) == dominio]
    if gratis and not propios:
        _poner_senal(ficha, "correo_gratuito", "el negocio usa %s como correo" % gratis[0].split("@", 1)[1], home_url)
        senales.append("correo_gratuito")
    ag = detectar_agencia(pag, dominio)
    if ag:
        aud["agencia"] = ag
    else:
        aud.pop("agencia", None)
    if acu.decisores:
        aud["decisor_encontrado"] = True
    ficha["auditoria_web"] = aud
    res["senales"] = senales

    util = bool(cambios or senales)
    resultado = "hit" if util else "miss"
    mot = "%d peticiones, campos: %s; señales: %s" % (res["peticiones"], ", ".join(res["campos"]) or "ninguno", ", ".join(senales) or "ninguna")
    if nav:
        resultado, mot = "miss", "necesita navegador: " + motivo_nav
    comun.anotar_intento("web", FUENTE, resultado, mot, n=len(set(cambios)), segundos=round(time.time() - t0, 2))
    _marcar(ficha)


def _marcar(ficha):
    ficha["fecha_actualizacion"] = comun.hoy()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _reciente(ficha):
    a = ficha.get("auditoria_web")
    if not isinstance(a, dict) or not a.get("fecha"):
        return False
    try:
        edad = (datetime.date.today() - datetime.date.fromisoformat(str(a["fecha"])[:10])).days
    except ValueError:
        return False
    return edad < DIAS_REAUDITAR and a.get("estado") in ("ok", "solo_redes")


def seleccionar(fichas, top=None, id_=None, forzar=False):
    """Fichas a auditar: con web, sin no_contactar, sin auditar hace poco, mejor puntuadas primero."""
    if id_:
        return [f for f in fichas if f.get("id") == id_]
    cands = [f for f in fichas if f.get("web") and not f.get("no_contactar") and (forzar or not _reciente(f))]
    cands.sort(key=lambda f: -(f.get("puntuacion") if isinstance(f.get("puntuacion"), (int, float)) else -1))
    return cands[:top] if top else cands


def _peso_sin_web():
    """Peso de sin_web según la tabla de puntuar.py (si no carga, el de aquí)."""
    try:
        import puntuar
        return puntuar.TABLA_SENALES["sin_web"]["peso"]
    except Exception:
        return PESOS["sin_web"]


def marcar_sin_web(fichas):
    """Sin red. Recorre TODAS las fichas: si tras la fusión no tienen web ni dominio propio, les pone la señal
    sin_web (fuente «fusion»), redactada como «no consta» (falta de dato, no certeza); si luego aparece una web,
    la quita. Las de «web = perfil social» las trata _auditar. -> nº de fichas con la señal puesta o quitada."""
    peso, cambios = _peso_sin_web(), 0
    for f in fichas:
        sen = f.get("senales") if isinstance(f.get("senales"), list) else []
        propias = [s for s in sen if isinstance(s, dict) and s.get("senal") == "sin_web" and s.get("fuente") == "fusion"]
        tiene_web = bool(f.get("web") or f.get("dominio"))
        if tiene_web or f.get("no_contactar"):
            if propias:
                f["senales"] = [s for s in sen if s not in propias]
                cambios += 1
            continue
        fuentes = f.get("fuentes")
        lista = [str(x.get("fuente") if isinstance(x, dict) else x) for x in fuentes] if isinstance(fuentes, list) else []
        valor = "no consta web en ninguna fuente (%s)" % (", ".join(sorted(set(lista))) or "sin fuentes anotadas")
        nueva = {"senal": "sin_web", "valor": _limpio(valor, 200), "peso": peso,
                 "evidencia_url": "", "fuente": "fusion", "fecha": comun.hoy(), "caduca": ""}
        if propias and all(p.get("valor") == nueva["valor"] and p.get("fecha") == nueva["fecha"] for p in propias):
            continue
        f["senales"] = [s for s in sen if s not in propias] + [nueva]
        cambios += 1
    return cambios


def cmd_web(args):
    salida_json = bool(getattr(args, "json", False))

    def decir(txt):
        if not salida_json:
            print(txt)

    def fallo(msg, codigo):
        if salida_json:
            print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
        else:
            print(msg)
        return codigo

    if args.top is not None and args.top < 1:
        return fallo("--top tiene que ser un número mayor que 0.", 1)
    if not 1 <= args.max_paginas <= 8:
        return fallo("--max-paginas va de 1 a 8 (por defecto 5).", 1)
    fichas = comun.cargar_fichas()
    if not fichas:
        return fallo("No hay fichas todavía. Primero busca (cz buscar) y fusiona (cz fusionar).", 1)
    if marcar_sin_web(fichas):
        comun.guardar_fichas(fichas)
    elegidas = seleccionar(fichas, args.top, args.id, args.forzar)
    if args.id and not elegidas:
        return fallo("No encuentro la ficha %s." % args.id, 1)
    if not elegidas:
        total_web = sum(1 for f in fichas if f.get("web"))
        msg = ("Nada que hacer: %d fichas con web y todas se auditaron hace menos de %d días (usa --forzar para repetir)."
               % (total_web, DIAS_REAUDITAR)) if total_web else "Nada que hacer: ninguna ficha tiene web."
        if salida_json:
            print(json.dumps({"ok": True, "fichas": 0, "mensaje": msg}, ensure_ascii=False))
        else:
            print(msg)
        return 0
    decir("Leyendo la web de %d fichas (hasta %d peticiones por web, con pausa)..." % (len(elegidas), args.max_paginas))
    resultados = []
    por_id = {f.get("id"): f for f in fichas}
    antes = {f.get("id"): copy.deepcopy(f) for f in elegidas}
    n = 0
    try:
        for f in elegidas:
            r = auditar_ficha(por_id.get(f.get("id"), f), max_paginas=args.max_paginas, pausa=args.pausa)
            resultados.append(r)
            n += 1
            lin = "  · %s: %s" % (r["nombre"] or r["id"], _estado_llano(r["estado"]))
            if r["campos"]:
                lin += " · completó " + ", ".join(r["campos"])
            if r["senales"]:
                lin += " · señales: " + ", ".join(r["senales"])
            if r["necesita_navegador"]:
                lin += " · NECESITA NAVEGADOR"
            decir(lin)
            if n % 5 == 0:
                comun.guardar_fichas(fichas)
    except KeyboardInterrupt:
        decir("Interrumpido: guardo lo hecho hasta aquí.")
    sin_conexion = len(resultados) >= 3 and all(r["estado"] == "caida" for r in resultados)
    if sin_conexion:     # si fallan todas, lo más probable es que falle tu conexión, no las webs
        for r in resultados:
            viejo = antes.get(r["id"])
            if viejo is not None:
                for i, f in enumerate(fichas):
                    if f.get("id") == r["id"]:
                        fichas[i] = viejo
        decir("Las %d webs fallaron a la vez: parece un problema de tu conexión, no de ellas. No anoto ninguna caída." % len(resultados))
    comun.guardar_fichas(fichas)
    leidas = [r for r in resultados if r["estado"] in ("ok", "solo_redes")]
    con_campos = [r for r in resultados if r["campos"]]
    resumen = {"ok": (bool(leidas) or any(r["estado"] == "caida" for r in resultados)) and not sin_conexion,
               "sin_conexion": sin_conexion,
               "fichas": len(resultados), "leidas": len(leidas), "con_campos_nuevos": len(con_campos),
               "caidas": sum(1 for r in resultados if r["estado"] == "caida"),
               "bloqueadas": sum(1 for r in resultados if r["estado"] in ("bloqueada", "robots")),
               "necesitan_navegador": sum(1 for r in resultados if r["necesita_navegador"]),
               "peticiones": sum(r["peticiones"] for r in resultados), "resultados": resultados}
    if salida_json:
        print(json.dumps(resumen, ensure_ascii=False))
    else:
        print("")
        print("Listo: %d webs leídas de %d, %d con datos nuevos, %d caídas, %d bloqueadas, %d necesitan navegador (%d peticiones)."
              % (resumen["leidas"], resumen["fichas"], resumen["con_campos_nuevos"], resumen["caidas"],
                 resumen["bloqueadas"], resumen["necesitan_navegador"], resumen["peticiones"]))
        if resumen["necesitan_navegador"]:
            print("Las que necesitan navegador no se pudieron leer: ábrelas a mano o con Chrome; aquí no se da por vacío lo que no se vio.")
    if not resultados:
        return 1
    return 0 if resumen["ok"] else 2


def _estado_llano(e):
    return {"ok": "leída", "caida": "web caída", "bloqueada": "bloqueada (muro)", "no_comprobable": "no comprobable", "robots": "robots.txt no deja",
            "sin_web": "sin web", "solo_redes": "solo tiene perfil social", "error": "fallo"}.get(e, e)


def _argumentos(p):
    p.add_argument("--top", type=int, default=None, help="solo las N fichas con web mejor puntuadas sin auditar")
    p.add_argument("--id", default=None, help="solo esta ficha (id cz_...)")
    p.add_argument("--max-paginas", dest="max_paginas", type=int, default=MAX_PAGINAS_DEFECTO,
                   help="tope de peticiones a la web de cada negocio, sin contar robots.txt (1-8, por defecto 5)")
    p.add_argument("--forzar", action="store_true", help="repite también las auditadas hace menos de %d días" % DIAS_REAUDITAR)
    p.add_argument("--pausa", type=float, default=1.0, help="segundos mínimos entre peticiones a la misma web (por defecto 1)")
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    p.set_defaults(func=cmd_web)


def registrar(sub):
    p = sub.add_parser("web", help="completa cada ficha desde la web del propio negocio: contacto, aviso legal, señales",
                       description=__doc__.split("Uso")[0].strip().replace("Qué hace\n", "").strip(),
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    _argumentos(p)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="web.py", description="Completa cada ficha desde la web del propio negocio.")
    _argumentos(ap)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 1
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
