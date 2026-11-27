"""Pruebas de fuentes/directorios.py (Habitissimo y Hotfrog), sin red: HTML real recortado y
anonimizado en tests/datos/directorios/ y comun.http_get simulado.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_directorios -v
"""
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "fuentes"))
import comun  # noqa: E402
import directorios as d  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "directorios"


def leer(n):
    return (DATOS / n).read_text(encoding="utf-8")


def resp(texto, status=200, url="https://x"):
    return comun.Respuesta(ok=200 <= status < 300, status=status, texto=texto, url=url,
                           muro=comun.es_muro(texto, status))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("CAZALEADS_DIR")
        os.environ["CAZALEADS_DIR"] = self.tmp.name

    def tearDown(self):
        if self.old is None:
            os.environ.pop("CAZALEADS_DIR", None)
        else:
            os.environ["CAZALEADS_DIR"] = self.old
        self.tmp.cleanup()

    def intentos(self):
        return comun.leer_jsonl(comun.ruta("intentos.jsonl"))


class TestHabitissimo(Base):
    def test_parseo(self):
        t = d.parsear_habitissimo(leer("habitissimo_listado.html"))
        self.assertEqual(len(t), 4)
        self.assertEqual(t[0]["nombre"], "We Work Solutions Madrid Sl")
        self.assertEqual(t[0]["opiniones"], 17)
        self.assertEqual(t[0]["anios"], 11)
        self.assertEqual(t[0]["telefono"], "912345678")
        self.assertEqual(t[3]["telefono"], "")   # tarjeta sin teléfono: no se inventa

    def test_buscar(self):
        llamadas = []

        def falso(url, **kw):
            llamadas.append((url, kw))
            return resp(leer("habitissimo_listado.html"))
        with mock.patch.object(comun, "http_get", falso):
            regs = list(d.FUENTES["habitissimo"]["buscar"](
                {"categorias": ["fontaneros"], "provincia": "Madrid", "extra": {"paginas": 2}}))
        # 4 tarjetas por página (<10): se para tras la primera
        self.assertEqual(len(llamadas), 1)
        self.assertEqual(llamadas[0][0], "https://www.habitissimo.es/empresas/fontaneros/madrid")
        self.assertGreaterEqual(llamadas[0][1]["pausa"], 3)
        self.assertTrue(llamadas[0][1]["robots"])
        self.assertEqual(len(regs), 4)
        self.assertEqual(regs[0]["fuente"], "habitissimo")
        self.assertEqual(regs[0]["id_fuente"], "we-work-solutions-madrid-sl")
        self.assertEqual(regs[0]["telefono_1"], "912345678")
        self.assertFalse(regs[3].get("telefono_1"))

    def test_oficio_invalido_y_sin_lugar(self):
        with mock.patch.object(comun, "http_get", side_effect=AssertionError("no debe pedir")):
            self.assertEqual(list(d.FUENTES["habitissimo"]["buscar"]({"categorias": ["dentistas"], "provincia": "Madrid"})), [])
            self.assertEqual(list(d.FUENTES["habitissimo"]["buscar"]({"categorias": ["fontaneros"]})), [])
        self.assertEqual([i["resultado"] for i in self.intentos()], ["no_aplica", "no_aplica"])

    def test_categorias(self):
        claves = [c["clave"] for c in d.FUENTES["habitissimo"]["categorias"]("fontanero")]
        self.assertIn("fontaneros", claves)
        self.assertEqual(d.FUENTES["habitissimo"]["categorias"](""), [])


class TestHotfrog(Base):
    def test_parseo(self):
        b = d.parsear_hotfrog(leer("hotfrog_listado.html"))
        self.assertEqual([x["nombre"] for x in b],
                         ["Tecnomadrid", "Alicante Presupuestos Online", "Reformas Profesionales", "Fontanero Madrid Centro"])
        self.assertEqual(b[0]["cp"], "28001")
        self.assertEqual(b[0]["web"], "http://www.tecnomadrid.com/")
        self.assertEqual(b[2]["telefono"], "")
        self.assertEqual(b[2]["calle"], "")          # «Madrid» repetido no es calle
        self.assertEqual(b[3]["calle"], "Colegiata 5")

    def test_buscar_filtra_agregador(self):
        urls = []

        def falso(url, **kw):
            urls.append(url)
            return resp(leer("hotfrog_listado.html"))
        with mock.patch.object(comun, "http_get", falso):
            regs = list(d.FUENTES["hotfrog"]["buscar"]({"categorias": ["fontaneros"], "zona": {"nombre": "Madrid, Comunidad de Madrid, España"}}))
        self.assertEqual(urls, ["https://www.hotfrog.es/search/madrid/fontaneros"])
        nombres = [r["nombre"] for r in regs]
        self.assertEqual(len(regs), 3)
        self.assertNotIn("Alicante Presupuestos Online", nombres)
        self.assertEqual(regs[0]["provincia"], "Madrid")
        self.assertEqual(regs[0]["telefono_1"], "+34912345678")
        self.assertIn("descartados", [i for i in self.intentos()][-1]["motivo"])

    def test_limite(self):
        with mock.patch.object(comun, "http_get", lambda url, **kw: resp(leer("hotfrog_listado.html"))):
            regs = list(d.FUENTES["hotfrog"]["buscar"]({"categorias": ["fontaneros"], "municipio": "Madrid", "limite": 2}))
        self.assertEqual(len(regs), 2)

    def test_muro_se_anota_y_se_para(self):
        cf = "<html><head><title>Just a moment...</title></head><body>Cloudflare</body></html>"
        n = []

        def falso(url, **kw):
            n.append(url)
            return resp(cf, 403)
        with mock.patch.object(comun, "http_get", falso):
            regs = list(d.FUENTES["hotfrog"]["buscar"]({"categorias": ["fontaneros"], "municipio": "Madrid"}))
        self.assertEqual(regs, [])
        self.assertEqual(len(n), 1)
        self.assertEqual(self.intentos()[-1]["resultado"], "muro")

    def test_pagina_200_sin_contenido_no_es_exito(self):
        with mock.patch.object(comun, "http_get", lambda url, **kw: resp("<html><title>Pagina</title></html>")):
            regs = list(d.FUENTES["hotfrog"]["buscar"]({"categorias": ["xx"], "municipio": "Madrid"}))
        self.assertEqual(regs, [])
        self.assertEqual(self.intentos()[-1]["resultado"], "miss")

    def test_tope_de_paginas(self):
        pag = leer("hotfrog_listado.html")
        # 10 bloques falsos para forzar paginación
        bloque = pag.split('<div class="surface entity lm_item">')[1].split('<nav')[0]
        grande = "<html><title>x</title>" + "".join(
            '<div class="surface entity lm_item">' + bloque.replace("AJ4w_3M9cOyEmSJ-m1fdyQ", "ID%d" % i).replace("Tecnomadrid", "Empresa %d" % i)
            for i in range(10)) + '<a rel="next" href="x">n</a></html>'
        urls = []

        def falso(url, **kw):
            urls.append(url)
            return resp(grande.replace("ID", "P%d_ID" % len(urls)))
        with mock.patch.object(comun, "http_get", falso):
            list(d.FUENTES["hotfrog"]["buscar"]({"categorias": ["fontaneros"], "municipio": "Madrid", "extra": {"paginas": 99}}))
        self.assertEqual(len(urls), d.PAGINAS_MAXIMO)
        self.assertTrue(urls[1].endswith("/fontaneros/2"))

    def test_categorias_libre(self):
        cs = d.FUENTES["hotfrog"]["categorias"]("zapateros")
        self.assertEqual(cs[-1]["clave"], "zapateros")


class TestComun(unittest.TestCase):
    def test_agregadores(self):
        self.assertTrue(d.es_agregador("Alicante Presupuestos Online"))
        self.assertTrue(d.es_agregador("Reformas Pepe", "https://www.habitissimo.es/pro/x"))
        self.assertFalse(d.es_agregador("Fontaneros Express", "http://fontanerosexpress.com/"))

    def test_muro(self):
        self.assertTrue(d._es_muro(resp("<html><title>Client Challenge</title></html>")))
        self.assertTrue(d._es_muro(resp("x", 429)))
        self.assertFalse(d._es_muro(resp(leer("hotfrog_listado.html"))))

    def test_meta(self):
        for fid, f in d.FUENTES.items():
            m = f["META"]
            self.assertEqual(m["id"], fid)
            self.assertTrue(m["por_defecto"])
            self.assertTrue(m["condiciones"])
        self.assertIn("NO se pudieron leer", d.FUENTES["hotfrog"]["META"]["condiciones"])
        self.assertIn("prohibida", d.FUENTES["habitissimo"]["META"]["condiciones"])

    def test_telefono(self):
        self.assertEqual(d._telefono_valido("+34915210003"), "+34915210003")
        self.assertEqual(d._telefono_valido("123"), "")
        self.assertEqual(d._telefono_valido("512345678"), "")


if __name__ == "__main__":
    unittest.main()
