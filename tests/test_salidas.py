"""Pruebas de scripts/salidas.py (tablero, llamadas, render_ruta), sin red.
Las fichas de tests/datos/salidas/fichas.json parten de negocios reales de OpenStreetMap (Madrid) con
teléfonos y personas anonimizados, más un caso hostil (HTML y Markdown dentro de los datos).
Ejecutar: cd cazaleads && python3 -m unittest tests.test_salidas -v
"""
import contextlib
import copy
import datetime
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import salidas  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "salidas"
HOY = datetime.date(2026, 11, 22)


def fichas():
    return json.loads((DATOS / "fichas.json").read_text(encoding="utf-8"))


def ruta_contrato():
    return json.loads((DATOS / "ruta.json").read_text(encoding="utf-8"))


class ConDir(unittest.TestCase):
    """Cada prueba trabaja en una carpeta temporal (CAZALEADS_DIR)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)
        self.dir = pathlib.Path(self.tmp.name)

    def guardar(self, lista=None):
        comun.guardar_fichas(lista if lista is not None else fichas())


class TestUtilidades(unittest.TestCase):
    def test_esc_y_url_segura(self):
        self.assertEqual(salidas.esc('<a href="x">&\''), "&lt;a href=&quot;x&quot;&gt;&amp;&#x27;")
        self.assertEqual(salidas.url_segura("https://a.es/x?y=1"), "https://a.es/x?y=1")
        self.assertEqual(salidas.url_segura("javascript:alert(1)"), "")
        self.assertEqual(salidas.url_segura("https://a.es/\"onmouseover=x"), "")
        self.assertEqual(salidas.url_segura("https://a.es/ b"), "")
        self.assertNotIn("<a ", salidas.enlace("javascript:alert(1)", "clic"))

    def test_json_en_script_no_cierra_script(self):
        t = salidas.json_en_script([{"n": "</script><script>alert(1)</script>"}])
        self.assertNotIn("<", t)
        self.assertEqual(json.loads(t)[0]["n"], "</script><script>alert(1)</script>")

    def test_md_esc(self):
        t = salidas.md_esc("# Hola *x* [a](b)\n<b>")
        self.assertNotIn("\n", t)
        for c in "*[]<>":
            self.assertNotIn(" " + c, t)
        self.assertTrue(t.startswith("\\#"))

    def test_hora_inicio_franja(self):
        self.assertEqual(salidas.hora_inicio_franja("Visita entre las 11:00 y las 12:30"), 660)
        self.assertEqual(salidas.hora_inicio_franja("sin horas"), 99 * 60)

    def test_cobertura_y_embudo(self):
        fs = fichas()
        cob = salidas.cobertura(fs)
        self.assertEqual(cob["total"], 11)
        d = {c: n for c, _, n, _ in cob["campos"]}
        self.assertEqual(d["telefono"], 7)
        self.assertEqual(d["coords"], 10)
        self.assertEqual(cob["no_contactar"], 1)
        self.assertEqual(cob["estado_ficha"]["caducada"], 1)
        pipe = {fs[0]["id"]: {"id": fs[0]["id"], "estado": "cita"}, fs[1]["id"]: {"id": fs[1]["id"], "estado": "raro"}}
        emb = salidas.embudo(fs, pipe)
        self.assertEqual(emb["CITA"], 1)
        self.assertEqual(emb["NO_CONTACTAR"], 1)      # la ficha no_contactar gana
        self.assertEqual(emb["NUEVO"], 9)             # estado desconocido o sin fila = NUEVO
        self.assertEqual(sum(emb.values()), 11)


class TestTablero(unittest.TestCase):
    def setUp(self):
        self.html = salidas.render_tablero(fichas(), {}, {"nombre": "Mi estudio", "base": {"lat": 40.43, "lon": -3.70}}, hoy=HOY)

    def test_atribuciones_de_las_fuentes_en_el_pie(self):
        h = salidas.render_tablero(fichas(), {}, {}, hoy=HOY, atribuciones=["© Overture Maps Foundation"])
        self.assertIn("Atribución: © Overture Maps Foundation", h)

    def test_estructura(self):
        h = self.html
        self.assertTrue(h.startswith("<!doctype html>"))
        self.assertIn("Cobertura", h)
        self.assertIn("Embudo por estado", h)
        self.assertEqual(h.count('class="fila"'), 11)
        self.assertEqual(h.count('class="detalle"'), 11)
        self.assertIn('id="f-canal"', h)
        self.assertIn('id="f-estado"', h)
        self.assertIn('id="f-min"', h)
        self.assertIn('data-canal="llamada"', h)
        self.assertIn('data-canal="sin-canal"', h)

    def test_autocontenido_sin_recursos_externos_obligatorios(self):
        h = self.html
        self.assertIsNone(re.search(r"<script[^>]+src=", h))
        self.assertIsNone(re.search(r"<link[^>]+href=", h))
        self.assertNotIn("<img", h)
        # Leaflet solo se pide desde JS, con atribución de OSM y sin no-referrer.
        self.assertIn("leaflet@1.9.4", h)
        self.assertIn("tile.openstreetmap.org", h)
        self.assertIn("openstreetmap.org/copyright", h)
        self.assertNotIn("no-referrer", h)

    def test_mapa_svg_con_puntos_y_escala(self):
        h = self.html
        self.assertIn("<svg", h)
        self.assertEqual(len(re.findall(r'class="pt canal-', h)), 10)   # 10 fichas con coordenadas
        self.assertIn('class="escala"', h)
        self.assertIn('class="base"', h)

    def test_orden_por_puntuacion(self):
        pun = [float(x) for x in re.findall(r'<tr class="fila"[^>]*data-punt="([\d.]*)"', self.html) if x]
        self.assertEqual(pun, sorted(pun, reverse=True))
        self.assertEqual(pun[0], 90.0)

    def test_escapa_datos_de_terceros(self):
        h = self.html
        self.assertNotIn("<script>alert(1)", h)
        self.assertNotIn("<img src=x", h)
        self.assertNotIn("<b>x</b>", h)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", h)
        self.assertNotIn('href="javascript:', h)
        # los datos del mapa dentro del script JSON tampoco cierran la etiqueta
        datos = re.search(r'<script type="application/json" id="datos-mapa">(.*?)</script>', h, re.S).group(1)
        self.assertNotIn("<", datos)
        self.assertIn("alert(1)", datos)

    def test_ficha_trae_razones_senales_y_procedencia(self):
        h = self.html
        self.assertIn("Sin web propia", h)
        self.assertIn('href="https://www.openstreetmap.org/node/1000"', h)       # evidencia de la señal
        self.assertIn("Por qué esta puntuación", h)
        self.assertIn("De dónde sale cada dato", h)
        self.assertIn("2026-11-22", h)
        self.assertIn("scrape_estructurado", h)
        self.assertIn("Avisos legales", h)

    def test_estado_desde_el_pipeline(self):
        fs = fichas()
        pipe = {fs[0]["id"]: {"id": fs[0]["id"], "estado": "CITA", "toques": "2"}}
        h = salidas.render_tablero(fs, pipe, {}, hoy=HOY)
        self.assertIn('data-estado="CITA"', h)
        self.assertIn('data-estado="NO_CONTACTAR"', h)

    def test_sin_coordenadas(self):
        fs = fichas()
        for f in fs:
            f["lat"] = f["lon"] = None
        h = salidas.render_tablero(fs, {}, {}, hoy=HOY)
        self.assertIn("Ninguna ficha tiene coordenadas", h)
        self.assertNotIn('class="pt', h)

    def test_ficha_con_tipos_raros_no_rompe(self):
        raras = [{"id": "cz_x", "nombre": None, "senales": "no es lista", "procedencia": [1], "razones": {"a": 1},
                  "lat": "40.4", "lon": "abc", "puntuacion": "alta", "decisor": "tampoco"}]
        h = salidas.render_tablero(raras, {}, {}, hoy=HOY)
        self.assertIn("(sin nombre)", h)


class TestLlamadas(ConDir):
    def test_seleccion_y_orden(self):
        excl = [{"tipo": "telefono", "valor": "910000008", "motivo": "pidió baja", "fecha": "2026-11-01"}]
        tar, desc = salidas.seleccionar_llamadas(fichas(), {}, excl, HOY)
        nombres = [t["nombre"] for t in tar]
        self.assertEqual(len(tar), 3)
        # 71 puntos con franja 9:00 antes que 71 con franja 10:00; luego 40
        self.assertEqual([t["puntuacion"] for t in tar], [71.0, 71.0, 40.0])
        self.assertEqual(nombres[0], "La Meka de la Baguette")
        self.assertEqual(nombres[1], "Nájera")
        self.assertEqual(dict(desc)["Almagro"], "marcada como no contactar")
        texto = " | ".join(m for _, m in desc)
        self.assertIn("no contactar", texto)
        self.assertIn("400", texto)
        self.assertIn("exclusión", texto)
        self.assertIn("caducada", texto)

    def test_expediente_en_la_hoja(self):
        # El mismo expediente que la orden diez: por dónde entrar, lo visto con su fuente, portales fuera
        # y la web que ya no existe al final con su aviso.
        fs = fichas()
        tar, _ = salidas.seleccionar_llamadas(fs, {}, [], HOY)
        self.assertTrue(all("dato" in t and "visto" in t for t in tar))
        self.assertTrue(any(t["dato"] for t in tar))
        primera = tar[0]["nombre"]
        muerta = next(f for f in fs if f["nombre"] == primera)
        muerta["senales"] = list(muerta.get("senales") or []) + [
            {"senal": "web_caida", "valor": "no responde en dos comprobaciones: la dirección de la web ya no existe"}]
        portal = dict(fs[0], id="cz_portal0001", nombre="Cerrajeros Madrid Centro", telefono="+34600111222",
                      no_contactar=False, estado_ficha="activa", canal="llamada", municipio="Madrid")
        tar2, desc2 = salidas.seleccionar_llamadas(fs + [portal], {}, [], HOY)
        self.assertEqual(tar2[-1]["nombre"], primera)
        self.assertIn("puede que haya cerrado", tar2[-1]["avisos"][0])
        self.assertIn("portal", dict(desc2)["Cerrajeros Madrid Centro"])
        md = salidas.render_llamadas_md(tar2, desc2, {}, HOY)
        self.assertIn("Por dónde entrar", md)
        self.assertIn("Lo que hemos visto", md)
        self.assertIn("Por dónde entrar", salidas.render_llamadas_html(tar2, desc2, {}, HOY))

    def test_pipeline_cinco_toques_y_estado(self):
        fs = fichas()
        pipe = {fs[2]["id"]: {"id": fs[2]["id"], "estado": "CONTACTADO", "toques": "5"},
                fs[3]["id"]: {"id": fs[3]["id"], "estado": "PERDIDO"}}
        tar, desc = salidas.seleccionar_llamadas(fs, pipe, [], HOY)
        self.assertNotIn("Nájera", [t["nombre"] for t in tar])
        self.assertNotIn("La Meka de la Baguette", [t["nombre"] for t in tar])
        self.assertTrue(any("toques" in m for _, m in desc))
        self.assertTrue(any("PERDIDO" in m for _, m in desc))

    def test_apertura_solo_de_la_ficha_y_hueco_si_no(self):
        tar, _ = salidas.seleccionar_llamadas(fichas(), {}, [], HOY)
        por = {t["nombre"]: t for t in tar}
        self.assertEqual(por["La Meka de la Baguette"]["apertura"], "Vi que acabáis de abrir en la calle.")
        self.assertEqual(por["Nájera"]["apertura"], "")
        md = salidas.render_llamadas_md(tar, [], {}, HOY)
        self.assertIn("________________", md)
        ht = salidas.render_llamadas_html(tar, [], {}, HOY)
        self.assertIn("(escríbela tú)", ht)

    def test_contenido_md(self):
        tar, desc = salidas.seleccionar_llamadas(fichas(), {}, [], HOY)
        md = salidas.render_llamadas_md(tar, desc, {"nombre": "Mi estudio", "oferta": "webs"}, HOY)
        self.assertIn("# Hoja de llamadas · 2026-11-22", md)
        self.assertIn("Lo que la ley obliga a decir", md)
        self.assertIn("Lista Robinson", md)
        self.assertIn("400", md)
        self.assertIn("Soy Mi estudio; te llamo para ofrecerte webs", md)
        self.assertIn("Pregunta por:** Persona Uno (Gerencia)", md)
        self.assertIn("[ ] Habló con quien decide", md)
        self.assertIn("+34910000003", md)
        self.assertNotIn("<script>", md)
        self.assertNotIn("[x](javascript", md)
        self.assertIn("\\[x\\](javascript", md)

    def test_en_pausa_sin_vencer_no_entra_en_la_hoja_y_vencida_si(self):
        fs = fichas()
        i = next(f["id"] for f in fs if f.get("canal") == "llamada" and not f.get("no_contactar")
                 and f.get("estado_ficha") != "caducada")
        pipe = {i: {"id": i, "estado": "EN_PAUSA", "toques": "3", "fecha_proxima": "2027-03-01"}}
        tar, desc = salidas.seleccionar_llamadas(fs, pipe, [], HOY)
        self.assertNotIn(i, [t["id"] for t in tar])
        self.assertTrue(any("en pausa hasta el 2027-03-01" in m for _, m in desc))
        pipe[i]["fecha_proxima"] = "2026-11-01"                    # vencida: otra ronda, toques a cero
        tar, _ = salidas.seleccionar_llamadas(fs, pipe, [], HOY)
        self.assertEqual([t["toques"] for t in tar if t["id"] == i], [0])

    def test_hoja_sigue_el_metodo_de_hormozi(self):
        tar, desc = salidas.seleccionar_llamadas(fichas(), {}, [], HOY)
        md = salidas.render_llamadas_md(tar, desc, {"nombre": "Mi estudio", "oferta": "webs"}, HOY)
        ht = salidas.render_llamadas_html(tar, desc, {"nombre": "Mi estudio", "oferta": "webs"}, HOY)
        # plan de sesión con el número de llamadas de la hoja y huecos donde él no da cifra
        self.assertIn("## Plan de sesión", md)
        self.assertIn("esta hoja trae %d llamadas" % len(tar), md)
        self.assertIn("Bloque de tiempo: ____", md)
        self.assertIn("tres toques por ronda, uno al día, y parar al primer no", md)
        # los pasos, en su orden, y la frase legal marcada como «por ley» y antes del halago
        pos = [md.index("%d. " % i) for i in range(1, len(salidas.PASOS_LLAMADA) + 1)]
        self.assertEqual(pos, sorted(pos))
        self.assertIn("Por ley:", md)
        self.assertIn("ley", salidas.PASOS_LLAMADA[1][0].lower())
        self.assertLess(md.index("2. Por ley"), md.index("3. Una cosa verdadera"))
        self.assertEqual(salidas.PASOS_LLAMADA[1][2], "Circular AEPD 1/2023 art. 6")
        # casillas por llamada: una por paso, en cada tarjeta
        self.assertEqual(md.count("**Pasos:**"), len(tar))
        self.assertEqual(md.count("[ ] 9 Cita fijada"), len(tar))
        self.assertEqual(ht.count('class="res pasos"'), len(tar))
        # marcador al pie con huecos y solo sus cifras (20 y 25 de su ejemplo)
        self.assertIn("## Marcador de la sesión", md)
        self.assertIn("Contestaron: ______ (su ejemplo: 20 de cada 100)", md)
        self.assertIn("Citas: ______", md)
        self.assertNotIn("Citas: ______ (", md)
        self.assertIn("Marcador de la sesión", ht)
        self.assertIn("Plan de sesión", ht)
        self.assertIn("Vi que acabáis de abrir en la calle.", md)
        # la hoja usa el mismo tope que pipeline.py: tres toques por ronda
        self.assertEqual(salidas.MAX_TOQUES, 3)

    def test_contenido_html_imprimible_y_escapado(self):
        excl = [{"tipo": "telefono", "valor": "910000008", "motivo": "x", "fecha": "2026-11-01"}]
        tar, desc = salidas.seleccionar_llamadas(fichas(), {}, excl, HOY)
        h = salidas.render_llamadas_html(tar, desc, {}, HOY)
        self.assertIn("@page{size:A4", h)
        self.assertEqual(h.count('class="tarj"'), 3)
        self.assertIn("Cualquier negativa clara", h)
        self.assertNotIn("<script>alert(1)", h)
        self.assertNotIn("<img src=x", h)
        self.assertIn("&lt;script&gt;", h)
        self.assertIsNone(re.search(r"<script", h))
        self.assertEqual(h.count("Habló con quien decide"), 3)

    def test_max(self):
        tar, desc = salidas.seleccionar_llamadas(fichas(), {}, [], HOY, maximo=1)
        self.assertEqual(len(tar), 1)
        self.assertTrue(any("máximo" in m for _, m in desc))

    def test_cli_escribe_los_dos_ficheros(self):
        self.guardar()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = salidas.main(["llamadas", "--json"])
        self.assertEqual(cod, 0)
        res = json.loads(buf.getvalue())
        self.assertTrue(pathlib.Path(res["md"]).exists())
        self.assertTrue(pathlib.Path(res["html"]).exists())
        self.assertRegex(res["md"], r"llamadas-\d{4}-\d{2}-\d{2}\.md$")
        self.assertEqual(res["llamadas"], 4)   # Nájera, Meka, hostil y Delina's (sin exclusion.csv)

    def test_cli_sin_fichas_o_sin_llamadas(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(salidas.main(["llamadas"]), 2)
        sin = [f for f in fichas() if f.get("canal") != "llamada"]
        self.guardar(sin)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(salidas.main(["llamadas"]), 2)


class TestTableroCLI(ConDir):
    def test_sin_fichas(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(salidas.main(["tablero"]), 2)

    def test_escribe_tablero(self):
        self.guardar()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = salidas.main(["tablero", "--json"])
        self.assertEqual(cod, 0)
        res = json.loads(buf.getvalue())
        p = pathlib.Path(res["ruta"])
        self.assertTrue(p.exists())
        self.assertEqual(p.name, "tablero.html")
        self.assertEqual(res["fichas"], 11)
        self.assertIn("Cobertura", p.read_text(encoding="utf-8"))

    def test_lee_pipeline_csv(self):
        fs = fichas()
        self.guardar(fs)
        comun.escribir_csv(comun.ruta("pipeline.csv"), [{"id": fs[0]["id"], "estado": "PROPUESTA", "toques": 1}], ["id", "estado", "toques"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(salidas.main(["tablero"]), 0)
        h = (comun.ruta("salida", "tablero.html")).read_text(encoding="utf-8")
        self.assertIn('data-estado="PROPUESTA"', h)

    def test_registrar_no_choca(self):
        import argparse
        ap = argparse.ArgumentParser()
        sub = ap.add_subparsers()
        sub.add_parser("tablero")          # otro módulo ya la tenía
        salidas.registrar(sub)
        args = ap.parse_args(["llamadas", "--max", "5"])
        self.assertEqual(args.max, 5)
        self.assertIs(args.func, salidas.cmd_llamadas)


class TestRuta(ConDir):
    def test_render_ruta_escribe_html(self):
        self.guardar()
        destino = salidas.render_ruta(ruta_contrato())
        self.assertIsInstance(destino, pathlib.Path)
        self.assertEqual(destino.name, "ruta-20261122.html")
        self.assertEqual(destino.parent.name, "salida")
        self.assertTrue(destino.exists())

    def test_contenido(self):
        h = salidas.render_ruta_html(ruta_contrato(), fichas())
        self.assertIn("@page{size:A4", h)
        self.assertEqual(h.count('class="tarj"'), 4)
        self.assertEqual(h.count('class="parada-pt"'), 3)            # 3 con coordenadas; la 4ª no existe en fichas
        self.assertIn("ficha no encontrada: cz_noexiste00", h)
        self.assertIn("tiempos estimados", h)
        self.assertIn("1,8 km", h)
        for etiqueta in ("Quién manda", "Qué he visto", "Qué digo al entrar", "Qué dejo", "Mejor hora"):
            self.assertEqual(h.count(">%s<" % etiqueta), 4)
        self.assertEqual(h.count("Habló con quien manda"), 4)
        self.assertIn("Os busqué en Google y no encontré web propia.", h)      # frase de la ficha
        self.assertIn("No tiene web propia (su ficha pública)", h)
        self.assertIn("Por dónde entrar", h)
        self.assertIn("Visita entre las 11:00 y las 12:30", h)

    def test_sin_qr_ni_imagenes_ni_scripts(self):
        h = salidas.render_ruta_html(ruta_contrato(), fichas())
        self.assertNotIn("<img", h)
        self.assertNotIn("data:image", h)
        self.assertIsNone(re.search(r"<script", h))
        self.assertIsNone(re.search(r"<canvas", h))
        self.assertIsNone(re.search(r"\bqr\b(?!\s*:)", h.replace("códigos QR", "")), "no debe haber QR")

    def test_enlaces_visibles_y_validados(self):
        r = ruta_contrato()
        h = salidas.render_ruta_html(r, fichas())
        self.assertIn(r["tramos_google"][0].replace("&", "&amp;"), h)          # URL visible, escapada
        self.assertIn('href="https://www.google.com/maps/dir/', h)
        self.assertNotIn('href="javascript:', h)
        self.assertNotIn('href="https://evil.example', h)                       # un enlace de Apple de otro host no se activa
        self.assertIn("enlace no válido", h)
        self.assertEqual(h.count("Apple Maps, a esta parada"), 4)

    def test_escapa_ficha_hostil(self):
        h = salidas.render_ruta_html(ruta_contrato(), fichas())
        self.assertNotIn("<script>alert(1)", h)
        self.assertNotIn("<img src=x", h)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", h)
        self.assertIn("&lt;img src=x onerror=alert(2)&gt;", h)

    def test_metodo_fossgis(self):
        r = ruta_contrato()
        r["metodo_tiempos"] = "fossgis"
        h = salidas.render_ruta_html(r, fichas())
        self.assertIn("FOSSGIS", h)
        self.assertNotIn("tiempos estimados", h)

    def test_ruta_vacia_o_sin_origen(self):
        h = salidas.render_ruta_html({"fecha": "2026-11-22", "paradas": []}, [])
        self.assertIn("sin mapa", h)
        h2 = salidas.render_ruta_html({}, [])
        self.assertIn("Ruta de visitas", h2)

    def test_render_ruta_no_dict(self):
        with self.assertRaises(ValueError):
            salidas.render_ruta("nada")

    def test_geo_puede_pintar_la_hoja(self):
        import geo
        self.guardar()
        destino, aviso = geo.pintar_hoja(ruta_contrato())
        self.assertEqual(aviso, "")
        self.assertTrue(pathlib.Path(destino).exists())

    def test_cli_ruta_desde_fichero(self):
        self.guardar()
        p = comun.ruta("salida", "ruta-20261122.json")
        p.write_text(json.dumps(ruta_contrato()), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = salidas.main(["ruta", "--json"])
        self.assertEqual(cod, 0)
        self.assertTrue(pathlib.Path(json.loads(buf.getvalue())["ruta"]).exists())

    def test_proyeccion_un_solo_punto(self):
        svg = salidas.svg_ruta({"nombre": "o", "lat": 40.0, "lon": -3.0},
                               [{"orden": 1, "lat": 40.0, "lon": -3.0, "nombre": "a"}])
        self.assertIn("<circle", svg)
        self.assertNotIn("nan", svg.lower())


if __name__ == "__main__":
    unittest.main()
