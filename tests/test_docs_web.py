"""Pruebas de scripts/docs_web.py (Markdown a HTML sin dependencias), sin red.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_docs_web -v
"""
import pathlib
import re
import sys
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import docs_web  # noqa: E402


def conv(t, ruta="README.md", token="tok"):
    return docs_web.md_a_html(t, ruta, token)[0]


class TestConversor(unittest.TestCase):
    def test_titulos_con_id_estable_y_unico(self):
        h, tit = docs_web.md_a_html("# Hola mundo\n\n## Áreas y más\n\n## Áreas y más\n")
        self.assertIn('<h1 id="hola-mundo">Hola mundo</h1>', h)
        self.assertIn('<h2 id="areas-y-mas">', h)
        self.assertIn('<h2 id="areas-y-mas-2">', h)
        self.assertEqual([t[0] for t in tit], [1, 2, 2])

    def test_parrafo_negrita_cursiva_codigo(self):
        h = conv("Un **fuerte** y *suave* con `a<b` y ~~tachado~~.")
        self.assertIn("<strong>fuerte</strong>", h)
        self.assertIn("<em>suave</em>", h)
        self.assertIn("<code>a&lt;b</code>", h)
        self.assertIn("<del>tachado</del>", h)

    def test_tabla(self):
        h = conv("| a | b |\n|---|--:|\n| 1 | **2** |\n| 3 | `x|y` |\n")
        self.assertIn('<div class="tabla"><table>', h)
        self.assertIn("<th>a</th>", h)
        self.assertIn('<th class="a-right">b</th>', h)
        self.assertIn('<td class="a-right"><strong>2</strong></td>', h)
        self.assertIn("<code>x|y</code>", h)
        self.assertEqual(h.count("<tr>"), 3)

    def test_lista_anidada_y_ordenada(self):
        h = conv("- uno\n  - dos\n    - tres\n- cuatro\n\n1. a\n2. b\n")
        self.assertIn("<ul><li>uno<ul><li>dos<ul><li>tres</li></ul></li></ul></li><li>cuatro</li></ul>", h)
        self.assertIn("<ol><li>a</li><li>b</li></ol>", h)

    def test_bloque_de_codigo_escapa_y_no_interpreta(self):
        h = conv("```py\n<b>x</b> **no**\n```\n")
        self.assertIn('<pre><code class="lang-py">&lt;b&gt;x&lt;/b&gt; **no**</code></pre>', h)

    def test_cita_y_linea(self):
        h = conv("> dicho\n> otra\n\n---\n\ntexto")
        self.assertIn("<blockquote><p>dicho otra</p></blockquote>", h)
        self.assertIn("<hr>", h)

    def test_no_hay_html_crudo_script_sale_escapado(self):
        h = conv("Hola <script>alert(1)</script> y <img src=x onerror=alert(1)>\n\n<div onclick=x>hola</div>\n")
        self.assertNotIn("<script", h)
        self.assertNotIn("<img", h)
        self.assertNotIn("<div onclick", h)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", h)

    def test_script_en_titulo_tabla_y_lista_tambien_escapado(self):
        h = conv("# <script>x</script>\n\n| <b>a</b> | b |\n|--|--|\n| <i>1</i> | 2 |\n\n- <u>x</u>\n")
        for malo in ("<script", "<b>", "<i>", "<u>"):
            self.assertNotIn(malo, h)

    def test_enlace_javascript_neutralizado(self):
        for url in ("javascript:alert(1)", "JaVaScRiPt:alert(1)", "data:text/html,x", "vbscript:x", "//evil.example/x",
                    "file:///etc/passwd", " javascript:alert(1)", "java%0ascript:x"):
            h = conv("[clic](%s)" % url)
            self.assertNotIn("<a ", h, url)
            self.assertNotIn("href", h, url)
        self.assertIn("clic", conv("[clic](javascript:alert(1))"))

    def test_enlace_http_se_mantiene_con_rel(self):
        h = conv("[web](https://example.com/a?b=1&c=2)")
        self.assertIn('<a href="https://example.com/a?b=1&amp;c=2" rel="noopener noreferrer" target="_blank">web</a>', h)

    def test_enlace_comillas_no_rompe_el_atributo(self):
        h = conv('[x](https://a.b/"onmouseover="alert(1))')
        self.assertNotIn('onmouseover="', h)

    def test_enlace_a_otro_documento_de_la_lista_blanca_se_reescribe(self):
        h = conv("[leyes](legal.md#aviso) y [contratos](contratos.md)", ruta="docs/que-hace.md", token="tok")
        self.assertEqual(h.count("<a "), 1)                     # legal.md no está en docs/: texto
        self.assertIn('href="/docs/contratos?t=tok"', h)
        h = conv("[leyes](references/legal.md#Aviso Legal)", ruta="README.md")
        self.assertIn("leyes", h)
        h = conv("[leyes](references/legal.md#aviso)", ruta="README.md", token="tok")
        self.assertIn('href="/docs/legal?t=tok#aviso"', h)
        h = conv("[ley](../references/legal.md)", ruta="docs/fuentes.md", token="tok")
        self.assertIn('href="/docs/legal?t=tok"', h)

    def test_enlace_a_fichero_fuera_de_la_lista_es_texto(self):
        h = conv("[x](../../etc/passwd) [y](scripts/geo.py) [z](references/mensajes.md)", ruta="README.md")
        self.assertNotIn("<a ", h)

    def test_imagen_se_queda_en_texto_alternativo(self):
        h = conv("![un dibujo](https://example.com/x.png)")
        self.assertNotIn("<img", h)
        self.assertIn("un dibujo", h)

    def test_frontmatter_se_ignora(self):
        h = conv("---\ntitulo: x\n---\n# T\n")
        self.assertNotIn("titulo", h)
        self.assertIn("<h1", h)


class TestPaginas(unittest.TestCase):
    def test_lista_blanca_fija_y_ordenada(self):
        self.assertEqual(docs_web.SLUGS, ["guia", "que-es", "que-hace", "puntuacion", "fuentes", "llamadas", "legal",
                                          "de-donde-sale", "contratos"])
        self.assertEqual([d[1] for d in docs_web.DOCUMENTOS][:3], ["docs/guia.md", "README.md", "docs/que-hace.md"])

    def test_slug_fuera_de_la_lista_no_lee_nada(self):
        for s in ("../README.md", "README.md", "nope", "", "contratos/../x"):
            self.assertIsNone(docs_web.leer_doc(s))
            self.assertIsNone(docs_web.pagina_doc(s, "t"))

    def test_pagina_de_documento(self):
        h = docs_web.pagina_doc("contratos", "tok")
        self.assertIn("<title>Contratos técnicos", h)
        self.assertIn('id="contenido"', h)
        self.assertIn("Saltar al contenido", h)
        self.assertIn("/?t=tok", h)
        self.assertIn('aria-current="page"', h)
        self.assertNotIn("<script", h)
        self.assertIn("prefers-color-scheme:dark", h)

    def test_el_token_raro_no_entra_en_los_enlaces(self):
        h = docs_web.pagina_indice('"><script>x</script>')
        self.assertNotIn("<script", h)

    def test_todos_los_documentos_convierten(self):
        for s in docs_web.SLUGS:
            h = docs_web.pagina_doc(s, "tok")
            self.assertIsNotNone(h, s)
            self.assertNotIn("<script", h)


GUIA = "docs/guia.md"


class TestImagenes(unittest.TestCase):
    def test_imagen_de_la_lista_blanca_sale_como_figura_con_alt_y_token(self):
        h = conv("![Un dibujo de prueba](img/cinco-pasos.svg)", ruta=GUIA, token="tok")
        self.assertIn('<img src="/docs/img/cinco-pasos.svg?t=tok" alt="Un dibujo de prueba" loading="lazy"', h)
        self.assertIn('<figure class="fig">', h)
        self.assertIn('width="560" height="640"', h)          # medidas leídas de la propia SVG

    def test_captura_png_puede_sobresalir_y_svg_no(self):
        self.assertIn('class="fig ancha"', conv("![c](img/ruta-mapa.png)", ruta=GUIA))
        self.assertNotIn("ancha", conv("![c](img/por-cercania.svg)", ruta=GUIA))

    def test_pie_de_foto_si_la_linea_siguiente_es_cursiva(self):
        for md in ("![c](img/cifras.png)\n*Datos de una prueba.*\n", "![c](img/cifras.png)\n\n*Datos de una prueba.*\n\nOtro."):
            h = conv(md, ruta=GUIA)
            self.assertIn("<figcaption>Datos de una prueba.</figcaption>", h, md)
        h = conv("![c](img/cifras.png)\n\nTexto normal.\n", ruta=GUIA)
        self.assertNotIn("figcaption", h)
        self.assertIn("<p>Texto normal.</p>", h)

    def test_imagen_fuera_de_lista_queda_en_texto_alternativo(self):
        malas = ["https://example.com/x.png", "//evil.example/x.png", "javascript:alert(1)", "data:image/png;base64,AAAA",
                 "img/../que-hace.md", "img/../../README.md", "../img/cifras.png", "/docs/img/cifras.png",
                 "img/CIFRAS.png", "img/cifras.gif", "img/cifras.png?x=1", "img/cifras.png#a", "img/no-existe.png",
                 "img/sub/cifras.png", "img/cifras_x.png", "img/%2e%2e/cifras.png", "img/cifras.png%00.svg",
                 "docs/img/cifras.png", "img/.png", "img/cifras.png x"]
        for url in malas:
            h = conv("![el texto](%s)" % url, ruta=GUIA)
            self.assertNotIn("<img", h, url)
            self.assertNotIn("<figure", h, url)
            self.assertIn("el texto", h, url)

    def test_imagen_en_linea_dentro_de_un_parrafo(self):
        h = conv("Mira ![icono](img/cinco-pasos.svg) aquí.", ruta=GUIA)
        self.assertIn("<p>Mira <img ", h)
        self.assertNotIn("<figure", h)

    def test_el_alt_no_rompe_el_atributo(self):
        h = conv('![a" onerror="x<script>](img/cifras.png)', ruta=GUIA)
        self.assertNotIn("<script", h)
        self.assertNotIn('onerror="', h)

    def test_nombres_de_imagen_y_lectura(self):
        for ok in ("cifras.png", "cinco-pasos.svg", "ruta-mapa.png"):
            datos = docs_web.leer_imagen(ok)
            self.assertIsNotNone(datos, ok)
        self.assertEqual(docs_web.leer_imagen("cinco-pasos.svg")[1], "image/svg+xml")
        self.assertEqual(docs_web.leer_imagen("cifras.png")[1], "image/png")
        self.assertTrue(docs_web.leer_imagen("cifras.png")[0].startswith(b"\x89PNG"))
        for mal in ("../README.md", "..", "", "a/b.png", "CIFRAS.png", "cifras.gif", "cifras.png/", "no-existe.png",
                    "cifras.png\x00", "..%2fREADME.md", None, "cifras_png"):
            self.assertIsNone(docs_web.leer_imagen(mal), repr(mal))

    def test_las_imagenes_de_la_guia_existen_y_llevan_alt(self):
        h = docs_web.pagina_doc("guia", "tok")
        import re
        etiquetas = re.findall(r"<img [^>]*>", h)
        self.assertGreaterEqual(len(etiquetas), 8)
        for e in etiquetas:
            self.assertRegex(e, r'alt="[^"]{20,}"')
            self.assertIn('loading="lazy"', e)
            nombre = re.search(r'src="/docs/img/([^"?]+)\?t=tok"', e).group(1)
            self.assertIsNotNone(docs_web.leer_imagen(nombre), nombre)

    def test_la_guia_es_la_portada(self):
        self.assertEqual(docs_web.SLUGS[0], "guia")
        h = docs_web.pagina_portada("tok")
        self.assertIn("<title>Guía rápida", h)
        self.assertIn("Cómo conseguir clientes con cazaleads", h)
        self.assertLess(h.index('/docs/guia?t=tok'), h.index('/docs/que-es?t=tok'))      # primera entrada del índice
        self.assertIn("Empieza aquí", h)

    def test_la_guia_no_usa_jerga(self):
        t = docs_web.leer_doc("guia").lower()
        for palabra in ("pipeline", "cli", "json", "fusionar", "gate", "script", "api ", "token"):
            self.assertNotRegex(t, r"(?<![a-zñ])%s(?![a-zñ])" % re.escape(palabra.strip()), palabra)
