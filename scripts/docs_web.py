#!/usr/bin/env python3
"""cazaleads · docs_web.py: la documentación del panel (Markdown a HTML sin dependencias).

Qué hace
    Sirve de librería a panel.py: lee un conjunto FIJO de documentos del repo (lista blanca, nunca
    una ruta que venga de la URL), los convierte de Markdown a HTML con un conversor propio y los
    envuelve en una página de lectura con el mismo estilo que el panel (columna de ~68 caracteres,
    titulares serif, índice lateral con los apartados del documento, claro y oscuro).

Seguridad
    - Los docs citan contenido de terceros: TODO el texto se escapa con html.escape antes de
      envolverlo en etiquetas. No existe el HTML crudo: un <script> del Markdown sale como texto.
    - Los enlaces solo pueden ser http(s) o relativos a otro documento de la lista blanca
      (se reescriben a /docs/<slug>?t=<token>). Cualquier otro (javascript:, data:, ficheros) queda
      como texto.
    - Imágenes: solo `![alt](img/nombre.png)` cuando el fichero existe en docs/img/ y su nombre casa
      con un patrón estricto (minúsculas, cifras y guiones; png, svg o jpg). Se sirven desde
      /docs/img/<nombre>?t=<token>. Cualquier otra imagen (URL externa, otra carpeta, nombre raro,
      fichero que falta) queda como su texto alternativo. Las SVG solo se muestran dentro de <img>.
    - La página no lleva scripts.

Uso
    from docs_web import pagina_indice, pagina_doc, SLUGS
"""
import html
import pathlib
import posixpath
import re
import sys
import unicodedata
import urllib.parse

_AQUI = pathlib.Path(__file__).resolve().parent
if str(_AQUI) not in sys.path:
    sys.path.insert(0, str(_AQUI))
import comun  # noqa: E402

# (slug, ruta relativa a la raíz de la skill, título, descripción, grupo)
DOCUMENTOS = [
    ("guia", "docs/guia.md", "Guía rápida", "Para quien tiene un negocio y no sabe de programación: qué hace, cómo se usa y qué esperar.", "Empieza aquí"),
    ("que-es", "README.md", "Qué es y cómo se usa", "Para qué sirve, cómo se instala y la primera búsqueda.", "Para usarla"),
    ("que-hace", "docs/que-hace.md", "Qué hace por dentro", "El recorrido de un lead, de la búsqueda a la ruta y la llamada.", "Para usarla"),
    ("puntuacion", "docs/puntuacion.md", "La rúbrica de puntuación", "Cómo se decide el orden de la lista: bloques, pesos, tramos y topes.", "Para usarla"),
    ("fuentes", "docs/fuentes.md", "Las fuentes", "De dónde saca los contactos y qué se puede fiar de cada una.", "Para usarla"),
    ("llamadas", "references/llamadas-hormozi.md", "Llamadas", "Cómo plantear la llamada de 20 minutos.", "Para usarla"),
    ("legal", "references/legal.md", "Lo legal, en llano", "Qué se puede contactar, por qué canal y con qué cautelas.", "Para usarla"),
    ("de-donde-sale", "docs/de-donde-sale-cada-idea.md", "De dónde sale cada idea", "Las fichas de las que sale cada regla del sistema.", "Por dentro"),
    ("contratos", "docs/contratos.md", "Contratos técnicos", "Formatos de fichero, módulos, órdenes y endpoints.", "Por dentro"),
]
SLUGS = [d[0] for d in DOCUMENTOS]
_POR_SLUG = {d[0]: d for d in DOCUMENTOS}
_POR_RUTA = {d[1]: d[0] for d in DOCUMENTOS}
MAX_BYTES = 800 * 1024
RE_IMG = re.compile(r"[a-z0-9-]+\.(?:png|svg|jpg)")
DIR_IMG = "docs/img"
MAX_IMG = 2 * 1024 * 1024
MIME_IMG = {"png": "image/png", "svg": "image/svg+xml", "jpg": "image/jpeg"}
_TOKEN_OK = re.compile(r"^[A-Za-z0-9_-]{1,100}$")


# ---------------------------------------------------------------------------
# Markdown a HTML
# ---------------------------------------------------------------------------

def _esc(t):
    return html.escape(t, quote=True)


def slugificar(texto):
    t = unicodedata.normalize("NFD", texto)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return t or "apartado"


class _Ctx:
    """Estado de una conversión: documento actual, token y títulos encontrados."""

    def __init__(self, ruta_doc="", token=""):
        self.ruta_doc = ruta_doc
        self.token = token
        self.titulos = []          # (nivel, texto, id)
        self.ids = set()

    def id_unico(self, texto):
        base = slugificar(texto)
        i, n = base, 2
        while i in self.ids:
            i = "%s-%d" % (base, n)
            n += 1
        self.ids.add(i)
        return i


def resolver_enlace(url, ctx):
    """URL de un enlace de Markdown -> href seguro, o None si hay que dejarlo como texto."""
    u = html.unescape(url).strip()
    if not u or re.search(r"[\x00-\x1f\s<>\"'`\\]", u):
        return None
    if re.match(r"^https?://[^\s]+$", u, re.I):
        return u
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", u) or u.startswith("//"):
        return None                                   # javascript:, data:, mailto:, //host
    ruta, _, ancla = u.partition("#")
    if not ruta:
        return ("#" + slugificar(ancla)) if ancla else None
    base = posixpath.dirname(ctx.ruta_doc)
    destino = posixpath.normpath(posixpath.join(base, ruta))
    slug = _POR_RUTA.get(destino)
    if not slug:
        return None
    href = "/docs/" + slug
    if ctx.token and _TOKEN_OK.match(ctx.token):
        href += "?t=" + urllib.parse.quote(ctx.token, safe="")
    if ancla:
        href += "#" + slugificar(ancla)
    return href


def ruta_imagen(nombre):
    """Ruta del fichero docs/img/<nombre> si el nombre casa con la lista blanca y existe; si no, None."""
    if not isinstance(nombre, str) or not RE_IMG.fullmatch(nombre):
        return None
    base = (comun.raiz_skill() / "docs" / "img").resolve()
    f = base / nombre
    try:
        if f.is_symlink():
            return None
        f = f.resolve()
        if f.parent != base or not f.is_file() or f.stat().st_size > MAX_IMG:
            return None
    except OSError:
        return None
    return f


def leer_imagen(nombre):
    """(bytes, tipo MIME) de una imagen de la lista blanca, o None."""
    f = ruta_imagen(nombre)
    if f is None:
        return None
    try:
        return f.read_bytes(), MIME_IMG[f.suffix.lower().lstrip(".")]
    except (OSError, KeyError):
        return None


def _dimensiones(f):
    """(ancho, alto) de un PNG o una SVG con viewBox; None si no se sabe."""
    try:
        with open(f, "rb") as fh:
            cab = fh.read(4096)
    except OSError:
        return None
    if cab[:8] == b"\x89PNG\r\n\x1a\n" and len(cab) >= 24:
        w, h = int.from_bytes(cab[16:20], "big"), int.from_bytes(cab[20:24], "big")
        return (w, h) if 0 < w < 20000 and 0 < h < 20000 else None
    m = re.search(rb'viewBox="\s*[-\d.]+[ ,]+[-\d.]+[ ,]+([\d.]+)[ ,]+([\d.]+)\s*"', cab)
    if m:
        try:
            return int(float(m.group(1))), int(float(m.group(2)))
        except ValueError:
            return None
    return None


def _nombre_imagen(url, ruta_doc):
    """URL de una imagen de Markdown -> nombre en docs/img/ si es válida y existe; si no, None."""
    u = html.unescape(url).strip()
    if not u or re.search(r"[\x00-\x1f\s<>\"'`\\?#%:]", u) or u.startswith("/"):
        return None
    destino = posixpath.normpath(posixpath.join(posixpath.dirname(ruta_doc), u))
    base, nombre = posixpath.split(destino)
    if base != DIR_IMG or not RE_IMG.fullmatch(nombre) or ruta_imagen(nombre) is None:
        return None
    return nombre


def _url_img(nombre, ctx):
    src = "/docs/img/" + nombre
    if ctx.token and _TOKEN_OK.match(ctx.token):
        src += "?t=" + urllib.parse.quote(ctx.token, safe="")
    return src


def _etiqueta_img(alt_escapado, nombre, ctx):
    src = _url_img(nombre, ctx)
    dim = _dimensiones(ruta_imagen(nombre))
    wh = ' width="%d" height="%d"' % dim if dim else ""
    return '<img src="%s" alt="%s" loading="lazy" decoding="async"%s>' % (_esc(src), alt_escapado, wh)


_RE_IMG_MD = re.compile(r"^!\[([^\]]*)\]\(([^)]*)\)$")
_RE_CURSIVA = re.compile(r"^(?:\*(?=[^\s*])(.+?)(?<=[^\s*])\*|_(?=[^\s_])(.+?)(?<=[^\s_])_)$")


def _figura(par, lineas, j, ctx):
    """Párrafo que es solo una imagen válida -> (<figure>, nuevo índice), o None."""
    m = _RE_IMG_MD.match(par[0])
    if not m:
        return None
    nombre = _nombre_imagen(m.group(2), ctx.ruta_doc)
    if nombre is None:
        return None
    pie = None
    if len(par) == 2:
        mc = _RE_CURSIVA.match(par[1])
        if not mc:
            return None
        pie = mc.group(1) or mc.group(2)
    elif len(par) == 1:
        k = j
        while k < len(lineas) and not lineas[k].strip():
            k += 1
        if k < len(lineas) and k - j <= 1:
            mc = _RE_CURSIVA.match(lineas[k].strip())
            if mc and (k + 1 >= len(lineas) or not lineas[k + 1].strip()):
                pie = mc.group(1) or mc.group(2)
                j = k + 1
    else:
        return None
    clase = "fig" + (" ancha" if not nombre.endswith(".svg") else "")
    img = _etiqueta_img(_esc(m.group(1)), nombre, ctx)
    if not nombre.endswith(".svg"):          # las capturas se pueden abrir a tamaño completo (útil en el móvil)
        img = '<a class="zoom" href="%s" target="_blank" rel="noopener noreferrer">%s</a>' % (_esc(_url_img(nombre, ctx)), img)
    h = '<figure class="%s">%s' % (clase, img)
    if pie:
        h += "<figcaption>%s</figcaption>" % _inline(pie, ctx)
    return h + "</figure>", j


def _inline(texto, ctx):
    texto = texto.replace("\x00", "")
    guardados = []

    def guardar(h):
        guardados.append(h)
        return "\x00%d\x00" % (len(guardados) - 1)

    # código en línea primero: nada de su interior se interpreta
    def _codigo(m):
        return guardar("<code>%s</code>" % _esc(m.group(2)))
    texto = re.sub(r"(`+)(.+?)\1", _codigo, texto)
    texto = _esc(texto)
    # imágenes: solo las de docs/img/ con nombre de la lista blanca; el resto, su texto alternativo
    def _imagen(m):
        nombre = _nombre_imagen(m.group(2), ctx.ruta_doc)
        return m.group(1) if nombre is None else guardar(_etiqueta_img(m.group(1), nombre, ctx))
    texto = re.sub(r"!\[([^\]]*)\]\(([^)]*)\)", _imagen, texto)

    def _enlace(m):
        href = resolver_enlace(m.group(2), ctx)
        interior = m.group(1)
        if href is None:
            return "%s" % interior
        ext = href.startswith("http")
        return guardar('<a href="%s"%s>' % (_esc(href), ' rel="noopener noreferrer" target="_blank"' if ext else "")) \
            + interior + guardar("</a>")
    texto = re.sub(r"\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)(?:\s+(?:&quot;|&#x27;).*?(?:&quot;|&#x27;))?\)", _enlace, texto)

    def _auto(m):
        href = resolver_enlace(m.group(1), ctx)
        if not href:
            return m.group(0)
        return guardar('<a href="%s" rel="noopener noreferrer" target="_blank">' % _esc(href)) + m.group(1) + guardar("</a>")
    texto = re.sub(r"&lt;(https?://[^\s&]+)&gt;", _auto, texto)
    texto = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<strong>\1</strong>", texto)
    texto = re.sub(r"(?<![\w])__(?=\S)(.+?)(?<=\S)__(?![\w])", r"<strong>\1</strong>", texto)
    texto = re.sub(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])", r"<em>\1</em>", texto)
    texto = re.sub(r"(?<![\w])_(?=[^\s_])(.+?)(?<=[^\s_])_(?![\w])", r"<em>\1</em>", texto)
    texto = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<del>\1</del>", texto)
    return re.sub(r"\x00(\d+)\x00", lambda m: guardados[int(m.group(1))], texto)


_RE_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+-]*)")
_RE_HEAD = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
_RE_HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
_RE_ITEM = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")
_RE_SEP_TABLA = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _celdas(linea):
    t = linea.strip()
    if t.startswith("|"):
        t = t[1:]
    if t.endswith("|") and not t.endswith("\\|"):
        t = t[:-1]
    partes, actual, i = [], "", 0
    en_codigo = False
    while i < len(t):
        c = t[i]
        if c == "`":
            en_codigo = not en_codigo
        if c == "\\" and i + 1 < len(t) and t[i + 1] == "|":
            actual += "|"
            i += 2
            continue
        if c == "|" and not en_codigo:
            partes.append(actual.strip())
            actual = ""
        else:
            actual += c
        i += 1
    partes.append(actual.strip())
    return partes


def _es_inicio_bloque(linea):
    return bool(_RE_FENCE.match(linea) or _RE_HEAD.match(linea) or _RE_HR.match(linea)
                or linea.lstrip().startswith(">") or _RE_ITEM.match(linea))


def _tabla(lineas, ctx):
    cab = _celdas(lineas[0])
    alin = []
    for c in _celdas(lineas[1]):
        c = c.strip()
        alin.append("right" if c.endswith(":") and not c.startswith(":") else "center" if c.startswith(":") and c.endswith(":") else "")
    def td(tag, i, txt):
        a = alin[i] if i < len(alin) and alin[i] else ""
        return "<%s%s>%s</%s>" % (tag, ' class="a-%s"' % a if a else "", _inline(txt, ctx), tag)
    out = ['<div class="tabla"><table><thead><tr>%s</tr></thead><tbody>' % "".join(td("th", i, c) for i, c in enumerate(cab))]
    for l in lineas[2:]:
        cs = _celdas(l)
        cs = (cs + [""] * len(cab))[:len(cab)]
        out.append("<tr>%s</tr>" % "".join(td("td", i, c) for i, c in enumerate(cs)))
    out.append("</tbody></table></div>")
    return "".join(out)


def _lista(lineas, ctx):
    """Lista (posiblemente anidada). `lineas` empieza en un elemento de lista."""
    m0 = _RE_ITEM.match(lineas[0])
    base = len(m0.group(1).expandtabs(4))
    ordenada = m0.group(2)[0].isdigit()
    items, actual = [], None
    for l in lineas:
        l = l.expandtabs(4)
        m = _RE_ITEM.match(l)
        if m and len(m.group(1)) <= base + 1:
            ancho = len(m.group(1)) + len(m.group(2)) + 1
            actual = {"cab": m.group(3), "cuerpo": [], "ancho": ancho}
            items.append(actual)
            continue
        if actual is None:
            continue
        if not l.strip():
            actual["cuerpo"].append("")
        else:
            sangria = len(l) - len(l.lstrip())
            quitar = min(sangria, actual["ancho"])
            actual["cuerpo"].append(l[quitar:])
    out = ["<%s>" % ("ol" if ordenada else "ul")]
    for it in items:
        cuerpo = it["cuerpo"]
        while cuerpo and not cuerpo[-1].strip():
            cuerpo.pop()
        interior = _bloques([it["cab"]] + cuerpo, ctx, compacto=True)
        out.append("<li>%s</li>" % interior)
    out.append("</%s>" % ("ol" if ordenada else "ul"))
    return "".join(out)


def _bloques(lineas, ctx, compacto=False):
    out = []
    i, n = 0, len(lineas)
    while i < n:
        l = lineas[i]
        if not l.strip():
            i += 1
            continue
        mf = _RE_FENCE.match(l)
        if mf:
            marca, lang = mf.group(1), mf.group(2)
            j = i + 1
            cod = []
            while j < n and not re.match(r"^\s{0,3}%s{%d,}\s*$" % (re.escape(marca[0]), len(marca)), lineas[j]):
                cod.append(lineas[j])
                j += 1
            out.append('<pre><code%s>%s</code></pre>' % (' class="lang-%s"' % _esc(lang) if lang else "", _esc("\n".join(cod))))
            i = j + 1
            continue
        mh = _RE_HEAD.match(l)
        if mh:
            nivel = len(mh.group(1))
            texto = mh.group(2)
            plano = re.sub(r"[`*_]|\[([^\]]*)\]\([^)]*\)", lambda m: m.group(1) or "", texto)
            hid = ctx.id_unico(plano)
            ctx.titulos.append((nivel, plano, hid))
            out.append('<h%d id="%s">%s</h%d>' % (nivel, hid, _inline(texto, ctx), nivel))
            i += 1
            continue
        if _RE_HR.match(l):
            out.append("<hr>")
            i += 1
            continue
        if l.lstrip().startswith(">"):
            j = i
            cita = []
            while j < n and (lineas[j].lstrip().startswith(">") or (lineas[j].strip() and cita and not _es_inicio_bloque(lineas[j]))):
                cita.append(re.sub(r"^\s{0,3}>\s?", "", lineas[j]))
                j += 1
            out.append("<blockquote>%s</blockquote>" % _bloques(cita, ctx))
            i = j
            continue
        if i + 1 < n and "|" in l and _RE_SEP_TABLA.match(lineas[i + 1]) and "-" in lineas[i + 1]:
            j = i + 2
            while j < n and lineas[j].strip() and "|" in lineas[j]:
                j += 1
            out.append(_tabla(lineas[i:j], ctx))
            i = j
            continue
        if _RE_ITEM.match(l):
            j = i + 1
            m0 = _RE_ITEM.match(l.expandtabs(4))
            ord0, ind0 = m0.group(2)[0].isdigit(), len(m0.group(1))
            while j < n:
                lj = lineas[j].expandtabs(4)
                mj = _RE_ITEM.match(lj)
                if mj and len(mj.group(1)) <= ind0 + 1 and mj.group(2)[0].isdigit() != ord0:
                    break
                if not lj.strip():
                    k = j
                    while k < n and not lineas[k].strip():
                        k += 1
                    if k < n and (lineas[k].startswith((" ", "\t")) or _RE_ITEM.match(lineas[k])):
                        j = k
                        continue
                    break
                if lj.startswith(" ") or _RE_ITEM.match(lj) or not _es_inicio_bloque(lj):
                    if not lj.startswith(" ") and not _RE_ITEM.match(lj) and _es_inicio_bloque(lj):
                        break
                    j += 1
                    continue
                break
            out.append(_lista(lineas[i:j], ctx))
            i = j
            continue
        # párrafo
        j = i
        par = []
        while j < n and lineas[j].strip() and (j == i or not _es_inicio_bloque(lineas[j])):
            if j + 1 < n and "|" in lineas[j] and _RE_SEP_TABLA.match(lineas[j + 1]) and j != i:
                break
            par.append(lineas[j].strip())
            j += 1
        fig = _figura(par, lineas, j, ctx)
        if fig:
            out.append(fig[0])
            i = fig[1]
            continue
        txt = " ".join(par)
        out.append(_inline(txt, ctx) if compacto and len(out) == 0 else "<p>%s</p>" % _inline(txt, ctx))
        i = j
    return "".join(out)


def md_a_html(texto, ruta_doc="", token=""):
    """Markdown -> (html, titulos). Todo el texto va escapado; no hay HTML crudo."""
    ctx = _Ctx(ruta_doc, token)
    texto = texto.replace("\r\n", "\n").replace("\r", "\n")
    if texto.startswith("---\n"):                       # frontmatter
        fin = texto.find("\n---", 4)
        if fin > 0:
            texto = texto[fin + 4:]
    return _bloques(texto.split("\n"), ctx), ctx.titulos


# ---------------------------------------------------------------------------
# Lectura y páginas
# ---------------------------------------------------------------------------

def leer_doc(slug):
    """Texto del documento de la lista blanca, o None. El slug solo elige dentro de DOCUMENTOS."""
    d = _POR_SLUG.get(slug)
    if not d:
        return None
    ruta = comun.raiz_skill() / d[1]
    try:
        if ruta.stat().st_size > MAX_BYTES:
            return None
        return ruta.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _href(slug, token):
    base = "/docs" + ("/" + slug if slug else "")
    return base + ("?t=" + urllib.parse.quote(token, safe="") if token and _TOKEN_OK.match(token) else "")


TOKENS_CSS = """
:root{
  --bg:#faf9f6;--surf:#ffffff;--surf2:#f3f1ec;--ink:rgb(15,14,13);--mut:rgb(112,109,102);--line:#e3e0d8;--line2:#c9c5bb;
  --acc:#2c6a4f;--acc-soft:#e6efe9;--warn:#98392c;--warn-soft:#f4e6e2;--foco:rgb(15,14,13);
  --serif:"Iowan Old Style","Palatino Linotype",Palatino,"Book Antiqua",Georgia,serif;
  --sans:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
}
@media (prefers-color-scheme:dark){:root:not([data-tema=claro]){
  --bg:rgb(15,14,13);--surf:#171614;--surf2:#1d1c19;--ink:#f0eee7;--mut:#a29e94;--line:#2c2a26;--line2:#45423b;
  --acc:#86c3a2;--acc-soft:#1a2a22;--warn:#e08f80;--warn-soft:#2d1b17;--foco:#f0eee7;
}}
"""

CSS_DOCS = """
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:400 16px/1.6 var(--sans);-webkit-font-smoothing:antialiased}
a{color:var(--ink);text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:3px;text-decoration-color:var(--mut)}
a:hover{text-decoration-color:var(--ink)}
:focus-visible{outline:2px solid var(--foco);outline-offset:3px}
.saltar{position:absolute;left:16px;top:-80px;background:var(--ink);color:var(--bg);padding:12px 16px;z-index:50;text-decoration:none}
.saltar:focus{top:8px}
.cab{border-bottom:1px solid var(--line);padding:14px 20px}
.cab-in{max-width:1240px;margin:0 auto;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.cab .marca{font:400 1.2rem/1 var(--serif);letter-spacing:-.01em}
.cab .marca small{font:500 .72rem/1 var(--sans);letter-spacing:.1em;text-transform:uppercase;color:var(--mut);margin-left:12px}
.btn{display:inline-flex;align-items:center;min-height:44px;padding:8px 16px;border:1px solid var(--ink);color:var(--ink);text-decoration:none;font-weight:500;font-size:.95rem;border-radius:0}
.btn:hover{background:var(--ink);color:var(--bg)}
.lay{max-width:1240px;margin:0 auto;padding:0 20px 96px;display:block}
@media (min-width:1000px){.lay{display:grid;grid-template-columns:260px minmax(0,1fr);gap:0 72px}}
.nav-w{padding:24px 0}
@media (min-width:1000px){.nav-w{position:sticky;top:0;align-self:start;max-height:100vh;overflow:auto;padding:40px 0}}
.nav-w h2{font:500 .72rem/1 var(--sans);letter-spacing:.1em;text-transform:uppercase;color:var(--mut);margin:24px 0 8px}
.nav-w h2:first-child{margin-top:0}
.nav-w ul{list-style:none;margin:0;padding:0}
.nav-w li a{display:block;padding:7px 0;min-height:36px;text-decoration:none;font-size:.95rem;color:var(--mut)}
.nav-w li a:hover,.nav-w li a[aria-current=page]{color:var(--ink)}
.nav-w li a[aria-current=page]{font-weight:600}
.nav-w ul ul{margin:0 0 8px 14px;border-left:1px solid var(--line);padding-left:12px}
.nav-w ul ul a{font-size:.88rem;padding:5px 0;min-height:32px}
.movil{display:none}
@media (max-width:999px){.escr{display:none}.movil{display:block;border-bottom:1px solid var(--line);margin:0 -20px;padding:0 20px}
  .movil summary{min-height:48px;display:flex;align-items:center;cursor:pointer;font-weight:500;list-style:none}
  .movil summary::after{content:"+";margin-left:auto;font-size:1.3rem;color:var(--mut)}
  .movil[open] summary::after{content:"\\2212"}
  .movil .nav-w{padding:0 0 16px}}
article{min-width:0;max-width:68ch;padding-top:32px}
@media (min-width:1000px){article{padding-top:56px}}
article h1{font:400 clamp(2.2rem,6vw,3.6rem)/1.05 var(--serif);letter-spacing:-.02em;margin:0 0 .6em}
article h2{font:400 clamp(1.6rem,3.6vw,2.15rem)/1.1 var(--serif);letter-spacing:-.015em;margin:2.2em 0 .6em;padding-top:1.2em;border-top:1px solid var(--line);scroll-margin-top:16px}
article h3{font:400 1.35rem/1.2 var(--serif);letter-spacing:-.01em;margin:1.8em 0 .5em;scroll-margin-top:16px}
article h4,article h5,article h6{font:600 .8rem/1.3 var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--mut);margin:1.8em 0 .5em;scroll-margin-top:16px}
article p{margin:0 0 1.1em}
article ul,article ol{margin:0 0 1.1em;padding-left:1.4em}
article li{margin:.3em 0}
article li>ul,article li>ol{margin:.3em 0}
article hr{border:0;border-top:1px solid var(--line);margin:2.4em 0}
article blockquote{margin:1.4em 0;padding:0 0 0 1.2em;border-left:1px solid var(--ink);font-family:var(--serif);font-size:1.12rem;line-height:1.5;color:var(--ink)}
article blockquote p{margin:0 0 .6em}
code{font:.88em/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--surf2);padding:.1em .35em}
pre{margin:1.4em 0;padding:16px;background:var(--surf2);border:1px solid var(--line);overflow:auto;font-size:.86rem;line-height:1.5}
pre code{background:none;padding:0;font-size:inherit}
.tabla{margin:1.4em 0;overflow-x:auto;-webkit-overflow-scrolling:touch;border-top:1px solid var(--ink);border-bottom:1px solid var(--line2)}
table{border-collapse:collapse;width:100%;font-size:.92rem;min-width:max-content}
th{font:600 .74rem/1.2 var(--sans);letter-spacing:.06em;text-transform:uppercase;color:var(--mut);text-align:left;padding:10px 14px 10px 0;border-bottom:1px solid var(--line2);white-space:nowrap}
td{padding:10px 14px 10px 0;border-bottom:1px solid var(--line);vertical-align:top;min-width:8ch}
.a-right{text-align:right}.a-center{text-align:center}
.indice-lista{list-style:none;margin:32px 0 0;padding:0;max-width:68ch}
.indice-lista li{border-top:1px solid var(--line)}
.indice-lista li:last-child{border-bottom:1px solid var(--line)}
.indice-lista a{display:block;padding:18px 0;text-decoration:none}
.indice-lista b{display:block;font:400 1.6rem/1.15 var(--serif);letter-spacing:-.01em}
.indice-lista span{display:block;color:var(--mut);font-size:.95rem;margin-top:4px}
.indice-lista a:hover b{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:4px}
.grupo-t{font:500 .72rem/1 var(--sans);letter-spacing:.1em;text-transform:uppercase;color:var(--mut);margin:40px 0 0}
figure.fig{margin:1.8em 0}
figure.fig img{display:block;max-width:100%;height:auto;border:1px solid var(--line);background:#fff}
figure.fig:not(.ancha) img{border:0;background:none}
figure.fig a.zoom{display:block;text-decoration:none}
figure.fig figcaption{margin-top:.6em;color:var(--mut);font-size:.88rem;line-height:1.45}
@media (min-width:1280px){figure.fig.ancha{width:max-content;max-width:calc(100% + 200px)}}
article img{max-width:100%;height:auto}
.pie{margin-top:3em;color:var(--mut);font-size:.88rem}
@media print{.cab,.nav-w,.movil,.saltar{display:none}.lay{display:block}article{max-width:none}figure.fig{break-inside:avoid}}
"""


def _nav(slug, titulos, token):
    out = ['<nav class="nav-w" aria-label="Documentación">']
    grupo = None
    for s, _, tit, _, g in DOCUMENTOS:
        if g != grupo:
            if grupo is not None:
                out.append("</ul>")
            out.append("<h2>%s</h2><ul>" % _esc(g))
            grupo = g
        actual = ' aria-current="page"' if s == slug else ""
        out.append('<li><a href="%s"%s>%s</a>' % (_esc(_href(s, token)), actual, _esc(tit)))
        if s == slug and titulos:
            sub = [t for t in titulos if t[0] in (2, 3)]
            if sub:
                out.append("<ul>")
                for nivel, txt, hid in sub:
                    out.append('<li><a href="#%s">%s</a></li>' % (_esc(hid), _esc(txt)))
                out.append("</ul>")
        out.append("</li>")
    out.append("</ul></nav>")
    return "".join(out)


def _envoltorio(titulo, cuerpo, slug, titulos, token):
    nav = _nav(slug, titulos, token)
    return ("<!doctype html><html lang=\"es\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1, viewport-fit=cover\">"
            "<meta name=\"color-scheme\" content=\"light dark\"><title>%s</title><style>%s%s</style></head><body>"
            "<a class=\"saltar\" href=\"#contenido\">Saltar al contenido</a>"
            "<header class=\"cab\"><div class=\"cab-in\"><div class=\"marca\">Cazaleads<small>Documentación</small></div>"
            "<a class=\"btn\" href=\"/?t=%s\">Volver al panel</a></div></header>"
            "<div class=\"lay\"><details class=\"movil\"><summary>Índice de la documentación</summary>%s</details>"
            "<div class=\"escr\">%s</div>"
            "<main id=\"contenido\"><article>%s</article></main></div></body></html>") % (
        _esc(titulo), TOKENS_CSS, CSS_DOCS,
        _esc(urllib.parse.quote(token, safe="")) if token and _TOKEN_OK.match(token) else "",
        nav, nav, cuerpo)


def pagina_indice(token=""):
    items = []
    grupo = None
    for s, _, tit, desc, g in DOCUMENTOS:
        if g != grupo:
            if grupo is not None:
                items.append("</ul>")
            items.append('<p class="grupo-t">%s</p><ul class="indice-lista">' % _esc(g))
            grupo = g
        items.append('<li><a href="%s"><b>%s</b><span>%s</span></a></li>' % (_esc(_href(s, token)), _esc(tit), _esc(desc)))
    items.append("</ul>")
    cuerpo = "<h1>Documentación</h1><p>Cómo se usa cazaleads, de dónde salen los datos y cómo está hecha por dentro. Primero lo de usarla; después lo técnico.</p>" + "".join(items)
    return _envoltorio("Documentación · cazaleads", cuerpo, None, [], token)


def pagina_portada(token=""):
    """Lo que ve /docs: la guía rápida; si no se puede leer, el índice."""
    return pagina_doc("guia", token) or pagina_indice(token)


def pagina_doc(slug, token=""):
    """HTML de un documento de la lista blanca, o None si no existe o no se puede leer."""
    d = _POR_SLUG.get(slug)
    texto = leer_doc(slug) if d else None
    if texto is None:
        return None
    cuerpo, titulos = md_a_html(texto, d[1], token)
    if not titulos or titulos[0][0] != 1:
        cuerpo = "<h1>%s</h1>" % _esc(d[2]) + cuerpo
    return _envoltorio("%s · cazaleads" % d[2], cuerpo, slug, titulos, token)


def pagina_no_encontrada(token=""):
    return _envoltorio("No existe · cazaleads", "<h1>No existe</h1><p>Ese documento no está en la lista. "
                       "<a href=\"%s\">Ver la documentación</a>.</p>" % _esc(_href("", token)), None, [], token)
