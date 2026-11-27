"""Pruebas de fuentes/osm.py sin red.

Datos: tests/datos/osm/segovia_dentistas_peluquerias.json es una respuesta real de Overpass (2026-11-22)
recortada y anonimizada (nombres de personas, teléfono, email, web y calle sustituidos).
tests/datos/osm/casos_limite.json está hecho a mano con la forma de Overpass para los casos raros.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_osm -v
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
import osm  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "osm"


def _cargar(nombre):
    return json.loads((DATOS / nombre).read_text(encoding="utf-8"))


def _resp(ok=True, status=200, js=None, muro=False, error=None):
    r = comun.Respuesta(ok=ok, status=status, error=error, muro=muro,
                        texto=json.dumps(js) if js is not None else "")
    return r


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


class TestCategorias(unittest.TestCase):
    def test_mas_de_80_tipos(self):
        claves = {c["clave"] for c in osm.categorias("")}
        self.assertGreaterEqual(len(claves), 80)

    def test_dentista(self):
        self.assertEqual(osm.categorias("dentista")[0]["clave"], "amenity=dentist")
        self.assertEqual(osm.categorias("clínicas dentales")[0]["clave"], "amenity=dentist")

    def test_tildes_y_plurales(self):
        self.assertEqual(osm.categorias("Peluquería")[0]["clave"], "shop=hairdresser")
        self.assertEqual(osm.categorias("peluquerias")[0]["clave"], "shop=hairdresser")
        self.assertEqual(osm.categorias("gestorías")[0]["clave"], "office=accountant")
        self.assertEqual(osm.categorias("farmacias")[0]["clave"], "amenity=pharmacy")

    def test_oficios(self):
        self.assertEqual(osm.categorias("fontanero")[0]["clave"], "craft=plumber")
        self.assertEqual(osm.categorias("taller mecánico")[0]["clave"], "shop=car_repair")

    def test_sin_mapa_no_hay_comodin(self):
        self.assertEqual(osm.categorias("xyzzy inexistente"), [])

    def test_clave_osm_literal(self):
        self.assertEqual(osm.categorias("shop=bakery")[0]["clave"], "shop=bakery")

    def test_forma(self):
        for c in osm.categorias("hotel"):
            self.assertEqual(set(c), {"clave", "etiqueta", "n"})


class TestConsulta(unittest.TestCase):
    def test_area_por_id_de_relacion(self):
        alc, _ = osm._alcance({"zona": {"osm_id": 346134, "osm_type": "relation", "bbox": [1, 2, 3, 4]}})
        self.assertEqual(alc, "(area:3600346134)")

    def test_area_de_via(self):
        alc, _ = osm._alcance({"zona": {"osm_id": 5, "osm_type": "way"}})
        self.assertEqual(alc, "(area:2400000005)")

    def test_around_y_bbox(self):
        alc, _ = osm._alcance({"lat": 41.65, "lon": -0.88, "radio_km": 2})
        self.assertEqual(alc, "(around:2000,41.650000,-0.880000)")
        alc, _ = osm._alcance({"bbox": [40.0, -4.0, 41.0, -3.0]})
        self.assertEqual(alc, "(40.000000,-4.000000,41.000000,-3.000000)")
        alc, _ = osm._alcance({"zona": {"osm_id": 9, "osm_type": "node", "bbox": [1, 2, 3, 4]}})
        self.assertTrue(alc.startswith("(1.0"))

    def test_sin_zona(self):
        self.assertIsNone(osm._alcance({})[0])

    def test_nunca_por_nombre(self):
        q = osm.construir_consulta("(area:3600346134)", osm._filtros(["amenity=dentist", "shop=hairdresser"]), 100)
        self.assertNotIn('area["name"', q)
        self.assertIn("out tags center 100;", q)
        self.assertIn('nwr["amenity"~"^(dentist)$"]["name"](area:3600346134);', q)

    def test_filtros_agrupan_y_comodin(self):
        f = osm._filtros(["shop=bakery", "shop=hairdresser", "craft=*"])
        self.assertIn('["shop"~"^(bakery|hairdresser)$"]', f)
        self.assertIn('["craft"]', f)

    def test_filtros_rechazan_inyeccion(self):
        self.assertEqual(osm._filtros(['shop=a"];out;']), [])


class TestElementos(unittest.TestCase):
    def test_real_anonimizado(self):
        regs = [osm.elemento_a_registro(e) for e in _cargar("segovia_dentistas_peluquerias.json")["elements"]]
        regs = [r for r in regs if r]
        self.assertEqual(len(regs), 7)
        asenjo = [r for r in regs if r["nombre"].startswith("Clínica Dental Ejemplo")][0]
        self.assertEqual(asenjo["id_fuente"], "node/14352126301")
        self.assertEqual(asenjo["direccion"], "Calle Ejemplo 54")
        self.assertEqual(asenjo["cp"], "40002")
        self.assertEqual(asenjo["municipio"], "Segovia")
        self.assertEqual(asenjo["telefono_1"], "+34 921 00 00 00")
        self.assertEqual(asenjo["web"], "https://clinicaejemplo.example/")
        self.assertEqual(asenjo["email"], "info@clinicaejemplo.example")
        self.assertEqual(asenjo["horario"], "Lu-Vi 09:30-19:00")
        self.assertEqual(asenjo["categoria"], "Dentistas")
        self.assertEqual(asenjo["categoria_fuente"], "amenity=dentist")
        self.assertEqual(asenjo["url_fuente"], "https://www.openstreetmap.org/node/14352126301")
        self.assertEqual(asenjo["licencia"], "ODbL")
        self.assertIsNone(asenjo["es_persona_fisica"])
        peluq = [r for r in regs if r["categoria_fuente"] == "shop=hairdresser"]
        self.assertEqual(len(peluq), 2)
        self.assertEqual(peluq[0]["telefono_1"], "")

    def test_casos_limite(self):
        els = {(e["type"], e["id"]): osm.elemento_a_registro(e) for e in _cargar("casos_limite.json")["elements"]}
        pan = els[("way", 111)]
        self.assertEqual((pan["lat"], pan["lon"]), (41.6501, -0.8801))       # center de una vía
        self.assertEqual(pan["telefono_1"], "976 00 00 01")                  # contact:phone y varios números
        self.assertEqual(pan["telefono_2"], "+34 976 00 00 02")
        self.assertEqual(pan["web"], "https://panaderia.example")
        self.assertEqual(pan["email"], "hola@panaderia.example")
        self.assertEqual(pan["redes"]["whatsapp"], "+34 600 00 00 03")
        self.assertEqual(pan["extra"]["whatsapp"], "+34 600 00 00 03")
        self.assertEqual(pan["id_fuente"], "way/111")
        self.assertIsNone(els[("relation", 222)])                            # oficina pública
        self.assertIsNone(els[("node", 333)])                                # sin nombre
        self.assertTrue(els[("node", 401)]["extra"]["cadena"])               # brand
        self.assertEqual(els[("node", 401)]["extra"]["marca"], "Cafe Cadena")
        self.assertNotIn("cadena", els[("node", 501)]["extra"])

    def test_elemento_roto(self):
        self.assertIsNone(osm.elemento_a_registro({}))
        self.assertIsNone(osm.elemento_a_registro({"type": "node", "tags": {"name": "x"}}))


class TestBuscar(Base):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(osm, "PAUSA_REINTENTO", 0)
        p.start()
        self.addCleanup(p.stop)

    def _buscar(self, resp, consulta=None, extra=None):
        c = {"zona": {"osm_id": 346134, "osm_type": "relation"}, "categorias": ["shop=bakery"]}
        c.update(consulta or {})
        c["extra"] = dict({"servidores": ["https://a.example/i", "https://b.example/i"]}, **(extra or {}))
        with mock.patch.object(comun, "http_post", side_effect=resp if isinstance(resp, list) else None,
                               return_value=None if isinstance(resp, list) else resp) as m:
            regs = list(osm.buscar(c))
        return regs, m

    def test_exito_y_cadenas(self):
        regs, m = self._buscar(_resp(js=_cargar("casos_limite.json")))
        self.assertEqual(m.call_count, 1)
        data = m.call_args.kwargs["datos"]["data"]
        self.assertIn("(area:3600346134)", data)
        ids = [r["id_fuente"] for r in regs]
        self.assertNotIn("relation/222", ids)
        pr = [r for r in regs if r["nombre"] == "Pan Repetido"]
        self.assertEqual(len(pr), 3)
        self.assertTrue(all(r["extra"]["cadena"] and r["extra"]["cadena_inferida"] for r in pr))
        self.assertEqual(self.intentos()[-1]["resultado"], "hit")

    def test_sin_cadenas(self):
        regs, _ = self._buscar(_resp(js=_cargar("casos_limite.json")), extra={"sin_cadenas": True})
        self.assertFalse(any(r["extra"].get("cadena") for r in regs))
        self.assertTrue(any(r["nombre"] == "Panadería Ejemplo" for r in regs))

    def test_limite(self):
        regs, _ = self._buscar(_resp(js=_cargar("casos_limite.json")), {"limite": 2})
        self.assertEqual(len(regs), 2)

    def test_respaldo_tras_502_y_429(self):
        js = _cargar("segovia_dentistas_peluquerias.json")
        regs, m = self._buscar([_resp(False, 502, error="HTTP 502"), _resp(False, 502, error="HTTP 502"),
                                _resp(False, 429, muro=True, error="429"), _resp(js=js)],
                               extra={"servidores": ["https://a.example/i", "https://b.example/i", "https://c.example/i"]})
        self.assertEqual(m.call_count, 4)          # a: 502 + repetición 502; b: 429 (sin repetir); c: bien
        self.assertEqual(len(regs), 7)
        res = [i["resultado"] for i in self.intentos()]
        self.assertEqual(res, ["error", "error", "muro", "hit"])
        self.assertIn("502", self.intentos()[0]["motivo"])

    def test_todos_fallan_no_es_mercado_vacio(self):
        regs, m = self._buscar([_resp(False, 504, error="HTTP 504"), _resp(False, 504, error="HTTP 504"),
                                _resp(False, 406, error="HTTP 406")])
        self.assertEqual(regs, [])
        ult = self.intentos()[-1]
        self.assertEqual(ult["resultado"], "error")
        self.assertIn("ningún servidor", ult["motivo"])

    def test_timeout_remark_es_fallo(self):
        malo = {"elements": [], "remark": "runtime error: Query timed out in \"query\" at line 3"}
        regs, m = self._buscar([_resp(js=malo), _resp(js=_cargar("segovia_dentistas_peluquerias.json"))])
        self.assertEqual(m.call_count, 2)
        self.assertEqual(len(regs), 7)

    def test_miss_real_es_vacio_anotado_como_miss(self):
        regs, _ = self._buscar(_resp(js={"elements": []}))
        self.assertEqual(regs, [])
        self.assertEqual(self.intentos()[-1]["resultado"], "miss")

    def test_texto_sin_mapa_no_consulta(self):
        c = {"zona": {"osm_id": 1, "osm_type": "relation"}, "texto": "xyzzy inexistente"}
        with mock.patch.object(comun, "http_post") as m:
            self.assertEqual(list(osm.buscar(c)), [])
        m.assert_not_called()
        self.assertEqual(self.intentos()[-1]["resultado"], "no_aplica")

    def test_texto_se_traduce(self):
        _, m = self._buscar(_resp(js={"elements": []}), {"categorias": None, "texto": "dentista"})
        self.assertIn('"amenity"~"^(dentist)$"', m.call_args.kwargs["datos"]["data"])

    def test_sin_zona(self):
        with mock.patch.object(comun, "http_post") as m:
            self.assertEqual(list(osm.buscar({"categorias": ["shop=bakery"]})), [])
        m.assert_not_called()

    def test_no_lanza(self):
        with mock.patch.object(comun, "http_post", side_effect=RuntimeError("boom")):
            self.assertEqual(list(osm.buscar({"zona": {"osm_id": 1, "osm_type": "relation"}, "categorias": ["shop=bakery"]})), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "error")
        self.assertEqual(list(osm.buscar(None)), [])


class TestMeta(unittest.TestCase):
    def test_meta_completa(self):
        for k in ("id", "nombre", "familia", "paises", "da", "coste", "requiere", "por_defecto", "licencia",
                  "atribucion", "condiciones", "estado_prueba", "notas"):
            self.assertIn(k, osm.META)
        self.assertEqual(osm.META["id"], "osm")

    def test_servidores_de_respaldo(self):
        self.assertGreaterEqual(len(osm.SERVIDORES), 2)


if __name__ == "__main__":
    unittest.main()
