"""Pruebas de scripts/linkedin.py, sin red y sin Chrome: lo que se lee de una página, cuándo se para, a qué
resultado de búsqueda se entra, las tramas WebSocket y el recorrido entero con una pestaña de mentira.
Datos inventados (empresas ficticias). Ejecutar: cd cazaleads && python3 -m unittest tests.test_linkedin -v
"""
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import linkedin as L  # noqa: E402

ACERCA = "Empresa Prueba\nSector: Servicios\nTamaño de la empresa\n%s\nSede\nMadrid"


class PestanaFalsa:
    """Devuelve por URL lo que diría LinkedIn. paginas: {trozo de url: (url final, texto, resultados)}."""

    def __init__(self, paginas):
        self.paginas, self.visitadas, self.ahora = paginas, [], ("", "", [])

    def ir(self, url, espera=0, reposo=0):
        self.visitadas.append(url)
        self.ahora = next((v for k, v in self.paginas.items() if k in url), (url, "", []))
        return self.ahora[0] or url, self.ahora[1]

    def evaluar(self, expresion):
        return json.dumps(self.ahora[2])

    def cerrar(self):
        pass


def ficha(nombre, **campos):
    f = comun.ficha_nueva(nombre)
    f.update({"id": comun.id_estable(nombre), "municipio": "Madrid", "puntuacion": 50})
    f.update(campos)
    return f


class TestLeerPagina(unittest.TestCase):
    def test_tramos_en_castellano_e_ingles(self):
        self.assertEqual(L.extraer_tramo(ACERCA % "11-50 empleados"), (11, 50))
        self.assertEqual(L.extraer_tramo(ACERCA % "De 51 a 200 empleados"), (51, 200))
        self.assertEqual(L.extraer_tramo("Company size\n201-500 employees"), (201, 500))
        self.assertEqual(L.extraer_tramo("1.001-5.000 empleados"), (1001, 5000))
        self.assertEqual(L.extraer_tramo("1,001-5,000 employees"), (1001, 5000))
        self.assertEqual(L.extraer_tramo("Más de 10.001 empleados"), L.TRAMO_MAXIMO)
        self.assertEqual(L.extraer_tramo("10,001+ employees"), L.TRAMO_MAXIMO)

    def test_una_cifra_que_no_es_un_tramo_de_linkedin_no_vale(self):
        for texto in ("", "Contratamos 10-12 empleados este año", "37 empleados en LinkedIn", "Fundada en 1998", "2.340 seguidores"):
            self.assertIsNone(L.extraer_tramo(texto), texto)

    def test_muros(self):
        self.assertIn("iniciar sesión", L.es_muro("https://www.linkedin.com/login?x=1", ""))
        self.assertIn("iniciar sesión", L.es_muro("https://www.linkedin.com/authwall?trk=x", ""))
        self.assertIn("verificación", L.es_muro("https://www.linkedin.com/checkpoint/challenge/abc", ""))
        self.assertIn("verificación", L.es_muro("https://www.linkedin.com/company/x/", "Hagamos una comprobación de seguridad"))
        self.assertIn("límite", L.es_muro("https://www.linkedin.com/search/", "Has alcanzado el límite de búsquedas mensual"))
        self.assertEqual(L.es_muro("https://www.linkedin.com/company/x/about/", ACERCA % "11-50 empleados"), "")

    def test_url_de_empresa_nunca_un_perfil_de_persona(self):
        self.assertEqual(L.url_de_empresa("https://es.linkedin.com/company/empresa-prueba/about/?x=1"), "https://www.linkedin.com/company/empresa-prueba/")
        self.assertEqual(L.url_de_empresa("https://www.linkedin.com/in/alguien"), "")
        self.assertEqual(L.url_de_empresa("https://ejemplo.example/company/x"), "")

    def test_mejor_resultado(self):
        res = [{"href": "https://www.linkedin.com/company/empresa-prueba/?a=1", "texto": "Empresa Prueba\nServicios · Madrid"},
               {"href": "https://www.linkedin.com/company/otra-cosa/", "texto": "Talleres Lejanos"},
               {"href": "https://www.linkedin.com/in/persona", "texto": "Empresa Prueba"}]
        self.assertEqual(L.mejor_resultado(res, "Empresa Prueba S.L.")[0], "https://www.linkedin.com/company/empresa-prueba/")
        self.assertEqual(L.mejor_resultado(res, "Carpintería Inexistente")[0], "")
        dos = [{"href": "https://www.linkedin.com/company/a/", "texto": "Clínica Sol"}, {"href": "https://www.linkedin.com/company/b/", "texto": "Clínica Sol"}]
        self.assertEqual(L.mejor_resultado(dos, "Clínica Sol")[0], "")           # dos iguales: no se entra en ninguna
        self.assertEqual(L.mejor_resultado([], "X"), ("", 0.0))


class TestTramas(unittest.TestCase):
    def ida_y_vuelta(self, texto):
        datos = L.trama(texto, b"\x01\x02\x03\x04")
        pos = [0]

        def leer(n):
            out = datos[pos[0]:pos[0] + n]
            pos[0] += n
            return out
        return L.leer_trama(leer)

    def test_corta_media_y_larga(self):
        for texto in ("hola", "ñ" * 300, "x" * 70000):
            op, fin, datos = self.ida_y_vuelta(texto)
            self.assertEqual((op, fin, datos.decode("utf-8")), (1, True, texto))

    def test_el_cliente_enmascara(self):
        self.assertTrue(L.trama("hola")[1] & 0x80)


class TestRecorrido(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self._env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp})
        self._env.start()
        self.fs = [ficha("Asesoría Con Página", redes={"linkedin": "https://www.linkedin.com/company/asesoria-prueba/"}),
                   ficha("Empresa Prueba", puntuacion=40), ficha("Sin Rastro", puntuacion=30),
                   ficha("Autónoma", es_persona_fisica=True)]
        comun.guardar_fichas(self.fs)
        self.esperas = []

    def tearDown(self):
        self._env.stop()

    def paginas(self):
        return {"/company/asesoria-prueba/about/": ("https://www.linkedin.com/company/asesoria-prueba/about/", ACERCA % "11-50 empleados", []),
                "keywords=Empresa+Prueba": ("", "resultados", [{"href": "https://www.linkedin.com/company/empresa-prueba/", "texto": "Empresa Prueba"}]),
                "/company/empresa-prueba/about/": ("", "Empresa Prueba\nSin datos de tamaño", []),
                "keywords=Sin+Rastro": ("", "No se han encontrado resultados", [])}

    def test_lee_apunta_y_dice_lo_que_no_encontro(self):
        p = PestanaFalsa(self.paginas())
        res = L.leer(pestana=p, dormir=self.esperas.append)
        self.assertEqual([r["estado"] for r in res["resultados"]], ["leido", "sin_dato", "no_encontrada"])
        self.assertEqual((len(res["leidas"]), res["parado"], res["ok"]), (1, "", True))
        g = {f["nombre"]: f for f in comun.cargar_fichas()}
        a = g["Asesoría Con Página"]
        self.assertEqual((a["empleados"], a["empleados_rango"]), (30, "11-50"))
        e = a["procedencia"]["empleados"][-1]
        self.assertEqual((e["url"], e["metodo"]), ("https://www.linkedin.com/company/asesoria-prueba/", "scrape_estructurado"))
        self.assertIn("según LinkedIn", " ".join(a["proyecto_razones"]) if a.get("proyecto_razones") else
                      " ".join(__import__("puntuar").calcular_proyecto(a)["proyecto_razones"]))
        self.assertNotIn("empleados", g["Empresa Prueba"])
        self.assertEqual(self.esperas, [L.PAUSA_DEFECTO, L.PAUSA_DEFECTO])          # pausa entre una y otra, no antes de la primera

    def test_nunca_visita_perfiles_de_personas_ni_al_autonomo(self):
        p = PestanaFalsa(self.paginas())
        L.leer(pestana=p, dormir=lambda s: None)
        self.assertFalse([u for u in p.visitadas if "/in/" in u or "Aut" in u])
        self.assertTrue(all("linkedin.com/" in u for u in p.visitadas))

    def test_para_ante_un_muro_y_no_sigue(self):
        pag = self.paginas()
        pag["/company/asesoria-prueba/about/"] = ("https://www.linkedin.com/checkpoint/challenge/x", "Verificación de seguridad", [])
        p = PestanaFalsa(pag)
        res = L.leer(pestana=p, dormir=lambda s: None)
        self.assertEqual((len(res["resultados"]), res["leidas"], res["ok"]), (1, [], False))
        self.assertIn("He parado", res["parado"])
        self.assertEqual(len(p.visitadas), 1)

    def test_tope_por_vez_y_pausa_minima(self):
        comun.guardar_fichas([ficha("Empresa Numero %d" % i) for i in range(30)])
        p = PestanaFalsa({})
        res = L.leer(top=500, pausa=0.1, pestana=p, dormir=self.esperas.append)
        self.assertEqual(len(res["resultados"]), L.MAX_POR_VEZ)
        self.assertEqual(set(self.esperas), {L.PAUSA_MIN})
        self.assertEqual(res["pendientes"], 30)

    def test_sin_guardar_y_una_sola_ficha(self):
        p = PestanaFalsa(self.paginas())
        res = L.leer(solo_id=self.fs[0]["id"], guardar=False, pestana=p, dormir=lambda s: None)
        self.assertEqual(len(res["leidas"]), 1)
        self.assertNotIn("empleados", comun.cargar_fichas()[0])

    def test_sin_chrome_lo_dice(self):
        with mock.patch.object(L, "pestanas", lambda p=None: None):
            res = L.leer()
            self.assertFalse(res["ok"])
            self.assertIn("cz linkedin chrome", res["parado"])

    def test_la_orden_de_chrome_usa_su_puerto_y_su_perfil(self):
        with mock.patch.object(L, "ejecutable_chrome", lambda: "/ruta/chrome"):
            args = L.orden_chrome()
        self.assertIn("--remote-debugging-port=%d" % L.PUERTO_DEFECTO, args)
        self.assertNotEqual(L.PUERTO_DEFECTO, 9222)                              # el 9222 es el de Instagram
        self.assertTrue(any(a.startswith("--user-data-dir=") and "chrome-linkedin" in a for a in args))
        with mock.patch.object(L, "ejecutable_chrome", lambda: ""):
            self.assertEqual(L.orden_chrome(), [])

    def test_registrada_en_cz(self):
        import cz
        self.assertEqual(cz.ORDEN_MODULO.get("linkedin"), "linkedin")
        self.assertIn("linkedin", cz.MODULOS)


if __name__ == "__main__":
    unittest.main()
