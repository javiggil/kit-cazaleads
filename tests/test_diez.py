"""Pruebas de scripts/diez.py, sin red de Internet.

Fichas escritas a mano (teléfonos ficticios) para la elección, el porqué y los portales.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_diez -v
"""
import io
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
for _p in (RAIZ / "scripts", RAIZ / "fuentes"):
    sys.path.insert(0, str(_p))
import comun  # noqa: E402
import diez  # noqa: E402


def ficha(n, **campos):
    f = comun.ficha_nueva(campos.pop("nombre", "Negocio %d" % n))
    f.update({"id": "cz_%010d" % n, "telefono": "+3460000%04d" % n, "telefono_tipo": "movil",
              "categoria": "plumbing", "municipio": "Madrid", "puntuacion": 50, "distancia_km": 1.0,
              "min_andando": 17, "estado_ficha": "activa"})
    f.update(campos)
    return f


class Eleccion(unittest.TestCase):
    def test_quita_sin_telefono_excluidos_y_genericos(self):
        fs = [ficha(1, telefono=""), ficha(2, no_contactar=True),
              ficha(3, razones=["Nombre genérico («Fontaneros Madrid»): suele ser una web que capta avisos"]),
              ficha(4, web="https://cerrajeros-madrid.com"), ficha(5)]
        self.assertEqual([f["id"] for f in diez.elegir(fs)], ["cz_0000000005"])

    def test_orden_por_puntuacion_y_luego_cercania(self):
        fs = [ficha(1, puntuacion=40), ficha(2, puntuacion=70, distancia_km=3), ficha(3, puntuacion=70, distancia_km=1)]
        self.assertEqual([f["id"][-1] for f in diez.elegir(fs)], ["3", "2", "1"])

    def test_variedad_y_relleno(self):
        fs = [ficha(i, puntuacion=90 - i) for i in range(1, 8)] + [ficha(20, categoria="automotive_repair", puntuacion=10)]
        r = diez.elegir(fs, n=6)
        self.assertEqual(len(r), 6)
        self.assertIn("cz_0000000020", [f["id"] for f in r])       # el taller entra antes que el 5.º fontanero
        self.assertEqual(len(diez.elegir(fs[:7], n=6)), 6)           # sin otro tipo, se rellena

    def test_nombres_de_portal(self):
        for nombre, es in (("Cerrajeros en Zaragoza Centro", True), ("Fontaneros Madrid 24h", True),
                           ("Cerrajeros Hermanos Villa", False), ("Alf Motor", False)):
            self.assertEqual(diez._generico(ficha(1, nombre=nombre, municipio="Zaragoza")), es, nombre)

    def test_repetidos_por_telefono(self):
        self.assertEqual(len(diez.elegir([ficha(1), ficha(2, telefono="+34600000001")])), 1)


class Portales(unittest.TestCase):
    def test_dominios(self):
        casos = {"https://cerrajeros-madrid.com": True, "http://www.fontanero24h.online": True,
                 "https://www.madridaverias.es/fontaneros-chamberi": True, "http://www.talleresalfmotor.com": False,
                 "https://www.reformasfachadas.com": False, "http://cerrajeriasalinas.es": False, "": False}
        for web, esperado in casos.items():
            self.assertEqual(diez._portal(ficha(1, web=web)), esperado, web)


class Porque(unittest.TestCase):
    def test_frases_salen_de_la_ficha(self):
        p = diez.porque(ficha(1, profesionales=3, recepcion=True, resenas=420))
        self.assertTrue(p[0].startswith("420 reseñas"))
        self.assertLessEqual(len(p), 4)
        self.assertFalse(any("pierde" in x for x in p))

    def test_oficio_movil_y_distancia(self):
        p = diez.porque(ficha(1))
        self.assertIn("Oficio a domicilio: trabaja fuera y el teléfono le suena en plena faena.", p)
        self.assertIn("A 17 min andando de ti.", p)
        self.assertIn("A 3,2 km de ti.", diez.porque(ficha(1, min_andando=55, distancia_km=3.24, categoria="x")))

    def test_lead_no_lleva_datos_internos(self):
        l = diez.a_lead(ficha(1, web="https://ejemplo.es"), 1)
        self.assertEqual(l["telefono"], "+34600000001")
        self.assertNotIn("procedencia", l)
        self.assertNotIn("fuentes", l)
        self.assertTrue(l["mapa"].startswith("https://www.google.com/maps/search/?api=1&query="))


class Categorias(unittest.TestCase):
    def test_tipos(self):
        self.assertEqual(diez.categorias_de("fisioterapia"), (["physical_therapy"], True))
        self.assertEqual(diez.categorias_de("talleres"), (["automotive_repair"], True))
        self.assertEqual(diez.categorias_de(""), (diez.CATEGORIAS_DEFECTO, True))
        self.assertEqual(diez.categorias_de("qwzx")[1], False)


class Expediente(unittest.TestCase):
    def test_dominio_muerto_va_detras_y_se_dice(self):
        muerta = [{"senal": "web_caida", "valor": "no responde en dos comprobaciones: la dirección de la web ya no existe"}]
        fs = [ficha(1, puntuacion=90, categoria="plumbing", senales=muerta),
              ficha(2, puntuacion=60, categoria="electrician"),
              ficha(3, puntuacion=55, categoria="hvac_service", senales=[{"senal": "web_caida", "valor": "HTTP 503"}])]
        self.assertEqual([f["id"][-1] for f in diez.elegir(fs)], ["2", "3", "1"])
        s = diez.senales_de(fs[0])
        self.assertIn("dominio_muerto", [x["clave"] for x in s])
        self.assertNotIn("web_caida", [x["clave"] for x in s])
        self.assertNotIn("Su web no carga", diez.dato_para_entrar(fs[0], s))
        self.assertIn("web_caida", [x["clave"] for x in diez.senales_de(fs[2])])

    def test_senales_con_fuente_y_orden(self):
        f = ficha(1, recepcion=True, profesionales=4, resenas=210, valoracion=4.6,
                  procedencia={"recepcion": [{"fuente": "web", "valor": True}], "profesionales": [{"fuente": "web"}],
                               "resenas": [{"fuente": "web"}], "telefono": [{"fuente": "overture"}]},
                  senales=[{"senal": "web_caida", "valor": "no responde"}, {"senal": "sin_pixel", "valor": "x"}])
        s = diez.senales_de(f)
        claves = [x["clave"] for x in s]
        self.assertIn("recepcion", claves)
        self.assertNotIn("sin_pixel", claves)                      # lo que no importa a quien vende teléfono, fuera
        self.assertEqual({x["de"] for x in s if x["clave"] in ("recepcion", "profesionales", "resenas")}, {"su web"})
        self.assertEqual(next(x for x in s if x["clave"] == "movil")["de"], "su ficha pública")
        self.assertEqual([x["fuerza"] for x in s], sorted([x["fuerza"] for x in s], reverse=True))
        self.assertIn("mira en el mapa", diez.dato_para_entrar(f, s))

    def test_competencia(self):
        a = ficha(1, lat=40.0, lon=-3.0)
        cerca = [ficha(i, lat=40.0 + i * 0.001, lon=-3.0) for i in range(2, 6)]      # a ~100-400 m
        lejos = ficha(9, lat=40.1, lon=-3.0)
        otro = ficha(10, lat=40.0, lon=-3.0, categoria="dental_clinic")
        self.assertEqual(diez.competencia(a, [a] + cerca + [lejos, otro]), 4)
        s = diez.senales_de(a, [a] + cerca)
        self.assertEqual(next(x for x in s if x["clave"] == "competencia")["titulo"], "Al menos 4 del mismo tipo a menos de 1 km")

    def test_sin_nombres_de_personas(self):
        f = ficha(1, razon_social="Juan Pérez García", es_persona_fisica=True,
                  decisor={"nombre": "Juan Pérez", "cargo": "gerente", "url": "", "fuente": "web"})
        e = diez._exp.expediente(f, [f], diez.PESOS)
        self.assertNotIn("Juan", json.dumps(e, ensure_ascii=False))
        self.assertEqual(e["empresa"], "")
        g = ficha(2, razon_social="Talleres Pérez S.L.", es_persona_fisica=False)
        self.assertEqual(diez._exp.expediente(g)["empresa"], "Sociedad limitada")

    def test_lead_lleva_expediente_y_lo_de_antes(self):
        l = diez.a_lead(ficha(1, puntuacion_desglose={"volumen": 12.5, "encaje": 25}, franja_recomendada="Llama a primera hora (sin comprobar)"), 1)
        for k in ("nombre", "tipo", "telefono", "movil", "web", "canal", "min_andando", "porque", "mapa"):
            self.assertIn(k, l)                                     # lo que leen los mensajes y el agente 1 no cambia
        e = l["expediente"]
        self.assertEqual(e["franja"], "Llama a primera hora")
        self.assertEqual({d["clave"]: d["pct"] for d in e["desglose"]}["volumen"], 50)

    def test_leer_webs_respeta_el_tope(self):
        import time as _t
        lenta, rapida = ficha(1, web="https://lenta.es"), ficha(2, web="https://rapida.es")
        fichas = [lenta, rapida]

        def auditar(f, *a):
            if "lenta" in f["web"]:
                _t.sleep(1.5)
            f["recepcion"] = True
            return {"estado": "ok"}
        with mock.patch.dict(sys.modules, {"web": mock.Mock(auditar_ficha=auditar)}):
            n = diez._leer_webs(fichas, fichas, presupuesto=0.5)
        self.assertEqual(n, 1)
        self.assertTrue(fichas[1].get("recepcion"))
        self.assertIsNone(fichas[0].get("recepcion"))               # la que no llegó a tiempo no cambia


if __name__ == "__main__":
    unittest.main()
