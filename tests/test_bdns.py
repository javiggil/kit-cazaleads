"""Pruebas de fuentes/bdns.py, sin red.

Datos: tests/datos/bdns/concesiones.json esta RECONSTRUIDO a partir del registro real que recoge la
ficha de investigacion (primera fila, con el ayuntamiento) mas filas inventadas con nombres y NIF de
ejemplo: el 22-nov-2026 la API real devolvia «Pagina Rechazada», asi que no se pudo grabar una
respuesta real. rechazada.html SI es la respuesta real de rechazo (HTTP 200, text/html).
Ejecutar: cd cazaleads && python3 -m unittest tests.test_bdns -v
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
sys.path.insert(0, str(RAIZ / "fuentes"))
import comun  # noqa: E402
import bdns  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "bdns"
JSON_OK = (DATOS / "concesiones.json").read_text(encoding="utf-8")
HTML_NO = (DATOS / "rechazada.html").read_bytes().decode("iso-8859-1")


def resp(texto, ok=True, status=200, tipo="application/json", muro=False):
    return comun.Respuesta(ok=ok, status=status, texto=texto, datos=texto.encode("utf-8"),
                           cabeceras={"content-type": tipo}, url="http://x", muro=muro)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)

    def buscar(self, consulta, respuestas):
        with mock.patch.object(comun, "http_get", side_effect=respuestas) as g:
            filas = list(bdns.buscar(consulta))
        self.llamadas = g.call_args_list
        return filas


class TestPiezas(unittest.TestCase):
    def test_separar(self):
        self.assertEqual(bdns.separar_beneficiario("P4317300D AJUNTAMENT DE X"), ("P4317300D", "AJUNTAMENT DE X"))
        self.assertEqual(bdns.separar_beneficiario("***1234** NOMBRE"), ("", "***1234** NOMBRE"))
        self.assertEqual(bdns.separar_beneficiario(""), ("", ""))

    def test_clasificar(self):
        for nif, t in [("B50123456", "sociedad"), ("G99999999", "sociedad"), ("P4317300D", "publico"),
                       ("12345678Z", "persona"), ("X1234567L", "persona"), ("K1234567A", "persona"),
                       ("", "desconocido")]:
            self.assertEqual(bdns.clasificar_beneficiario(nif), t, nif)

    def test_senal_caducidad_y_campos(self):
        s = bdns.construir_senal({"fechaConcesion": "2026-11-20", "importe": 80000, "nivel1": "AUTONOMICA",
                                  "nivel2": "CATALUÑA", "nivel3": "ICEC", "convocatoria": "c"})
        self.assertEqual(s["senal"], "subvencion_concedida")
        self.assertEqual(s["fecha"], "2026-11-20")
        self.assertEqual(s["caduca"], "2027-02-18")
        self.assertEqual(s["importe"], 80000.0)
        self.assertIn("ICEC", s["organismo"])
        self.assertIn("80000 EUR", s["valor"])
        self.assertEqual(s["fuente"], "bdns")

    def test_meta_condiciones_avisa(self):
        c = bdns.META["condiciones"].lower()
        self.assertIn("restricciones", c)
        self.assertIn("bdns", c)
        self.assertEqual(bdns.META["id"], "bdns")
        self.assertEqual(bdns.categorias("dentista"), [])


class TestBuscar(Base):
    def test_descarta_personas_y_publicos_por_defecto(self):
        filas = self.buscar({"desde": "2026-11-15", "hasta": "2026-11-21"}, [resp(JSON_OK)])
        self.assertEqual([f["id_fuente"] for f in filas], ["SB159918915", "SB159918916", "SB159918920"])
        for f in filas:
            self.assertFalse(f["es_persona_fisica"])
            self.assertEqual(f["senales"][0]["senal"], "subvencion_concedida")
            self.assertTrue(f["senales"][0]["caduca"])
            self.assertEqual(f["fuente"], "bdns")
        self.assertEqual(bdns.ULTIMO_ESTADO["descartadas_personas"], 3)
        self.assertEqual(bdns.ULTIMO_ESTADO["descartadas_publicos"], 1)
        # fechas en la peticion
        p = self.llamadas[0].kwargs["params"]
        self.assertEqual((p["fechaDesde"], p["fechaHasta"], p["vpd"]), ("15/11/2026", "21/11/2026", "GE"))

    def test_incluir_personas_sin_nif(self):
        filas = self.buscar({"extra": {"incluir_personas": "1"}}, [resp(JSON_OK)])
        personas = [f for f in filas if f["es_persona_fisica"]]
        self.assertEqual(len(personas), 3)
        for f in personas:
            self.assertEqual(f["nif"], "")
            self.assertTrue(f["extra"]["avisos_legales"])
        otros = [f for f in filas if not f["es_persona_fisica"]]
        self.assertEqual(otros[0]["nif"], "B50123456")
        self.assertFalse(any(f["id_fuente"] == "SB159918914" for f in filas))

    def test_incluir_publicos(self):
        filas = self.buscar({"extra": {"incluir_publicos": "1"}}, [resp(JSON_OK)])
        self.assertIn("SB159918914", [f["id_fuente"] for f in filas])

    def test_filtro_texto_y_provincia(self):
        filas = self.buscar({"texto": "kit digital"}, [resp(JSON_OK)])
        self.assertEqual([f["id_fuente"] for f in filas], ["SB159918915"])
        filas = self.buscar({"provincia": "Aragon"}, [resp(JSON_OK)])
        self.assertEqual([f["id_fuente"] for f in filas], ["SB159918916"])
        self.assertEqual(filas[0]["ccaa"], "ARAGÓN")
        self.assertFalse(filas[0].get("provincia"))   # no se inventa

    def test_limite_y_dedupe(self):
        filas = self.buscar({"limite": 2}, [resp(JSON_OK)])
        self.assertEqual(len(filas), 2)
        filas = self.buscar({}, [resp(JSON_OK)])
        self.assertEqual(len({f["id_fuente"] for f in filas}), len(filas))

    def test_aviso_legal_y_atribucion(self):
        f = self.buscar({}, [resp(JSON_OK)])[0]
        self.assertIn("BDNS", f["atribucion"])
        self.assertIn("restricciones", f["extra"]["aviso_legal"])
        self.assertIn("infosubvenciones", f["url_fuente"])

    def test_pagina_rechazada_es_muro_y_no_se_insiste(self):
        filas = self.buscar({}, [resp(HTML_NO, ok=True, tipo="text/html; charset=iso-8859-1")])
        self.assertEqual(filas, [])
        self.assertEqual(bdns.ULTIMO_ESTADO["resultado"], "muro")
        self.assertEqual(len(self.llamadas), 1)
        intentos = comun.leer_jsonl(comun.ruta("intentos.jsonl"))
        self.assertEqual(intentos[-1]["resultado"], "muro")

    def test_muro_marcado_por_comun(self):
        self.buscar({}, [resp(HTML_NO, ok=False, muro=True, tipo="text/html")])
        self.assertEqual(bdns.ULTIMO_ESTADO["resultado"], "muro")

    def test_error_de_red_no_lanza(self):
        r = comun.Respuesta(ok=False, status=0, error="sin conexion")
        self.assertEqual(self.buscar({}, [r]), [])
        self.assertEqual(bdns.ULTIMO_ESTADO["resultado"], "error")

    def test_fechas_malas_y_excepcion_interna(self):
        self.assertEqual(self.buscar({"desde": "ayer"}, []), [])
        self.assertEqual(bdns.ULTIMO_ESTADO["resultado"], "error")
        self.assertEqual(self.buscar({}, [RuntimeError("boom")]), [])
        self.assertEqual(bdns.ULTIMO_ESTADO["resultado"], "error")

    def test_pagina_llena_pide_la_siguiente(self):
        j = json.loads(JSON_OK)
        pagina = {"content": j["content"] * 80, "totalElements": 640}   # 8*80 = 640 filas > 500: simulamos tam
        with mock.patch.object(bdns, "TAM_PAGINA", 8):
            corta = {"content": j["content"][:3], "totalElements": 643}
            filas = self.buscar({}, [resp(json.dumps(pagina)), resp(json.dumps(corta))])
        self.assertEqual(len(self.llamadas), 2)
        self.assertEqual(self.llamadas[1].kwargs["params"]["page"], 1)


if __name__ == "__main__":
    unittest.main()
