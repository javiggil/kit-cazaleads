"""perfil.py y diez con lo que vende quien busca (8-dic-2026): sin red."""
import pathlib
import sys
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
for p in (str(RAIZ / "scripts"), str(RAIZ / "fuentes")):
    if p not in sys.path:
        sys.path.insert(0, p)

import comun  # noqa: E402
import diez  # noqa: E402
import expediente  # noqa: E402
import perfil  # noqa: E402


def ficha(n, **campos):
    f = comun.ficha_nueva(campos.pop("nombre", "Negocio %d" % n))
    f.update({"id": "cz_%010d" % n, "telefono": "+3460000%04d" % n, "telefono_tipo": "movil", "categoria": "plumbing",
              "municipio": "Madrid", "puntuacion": 50, "distancia_km": 1.0, "min_andando": 17, "estado_ficha": "activa",
              "lat": 40.43, "lon": -3.70})
    f.update(campos)
    return f


class Perfil(unittest.TestCase):
    def test_sin_oferta_es_el_agente_de_llamadas(self):
        p = perfil.perfil()
        self.assertTrue(p["telefono"])
        self.assertEqual(p["pesos"], diez.PESOS)

    def test_familias(self):
        self.assertEqual(perfil.familia("Agentes de voz con IA")[0], "telefono")
        self.assertEqual(perfil.familia("recepcionista virtual")[0], "telefono")
        self.assertEqual(perfil.familia("diseño de páginas web")[0], "web")
        self.assertEqual(perfil.familia("gestión de redes sociales")[0], "publicidad")
        self.assertEqual(perfil.familia("automatizaciones con IA")[0], "automatizacion")
        self.assertEqual(perfil.familia("seguros de hogar")[0], "otro")
        self.assertFalse(perfil.perfil({"oferta": "webs"})["telefono"])
        self.assertEqual(perfil.perfil({"oferta": "webs"})["pesos"]["volumen"], 0)

    def test_ticket(self):
        self.assertEqual(perfil.ticket("Menos de 300 €"), "bajo")
        self.assertEqual(perfil.ticket("1.500 €"), "medio")
        self.assertEqual(perfil.ticket("50 € al mes"), "medio")
        self.assertEqual(perfil.ticket("5k"), "alto")
        self.assertEqual(perfil.ticket(""), "medio")

    def test_canales_y_alcance(self):
        p = perfil.perfil({"oferta": "webs", "como": "llamar"})
        self.assertNotIn("visita", p["canales"])
        self.assertFalse(p["se_desplaza"])
        p = perfil.perfil({"oferta": "webs", "como": "las dos", "alcance": "remoto"})
        self.assertNotIn("visita", p["canales"])
        self.assertEqual(perfil.perfil({"alcance": "barrio"})["radio_km"], 2.5)
        self.assertEqual(perfil.perfil({"evitar": "gestorías, franquicias"})["palabras_no"], ["gestorías", "franquicias"])
        self.assertEqual(perfil.perfil({"evitar": "nadie"})["palabras_no"], [])

    def test_nunca_lanza(self):
        for raro in (None, "x", 3, {"oferta": None, "precio": {"a": 1}, "evitar": 7}):
            self.assertIn("telefono", perfil.perfil(raro))


class ExpedienteSegunOferta(unittest.TestCase):
    def test_quien_vende_webs_no_ve_frases_de_llamadas(self):
        f = ficha(1, web="https://x.es", horario="Mo-Su 08:00-22:00", telefonos=["+34600000001", "+34910000000"],
                  categoria="dental_clinic",
                  senales=[{"senal": "sin_https", "valor": "sin https"}, {"senal": "sin_reservas", "valor": "x"}])
        imp = perfil.perfil({"oferta": "webs"})["senales_que_importan"]
        s = expediente.senales_de(f, [f], telefono=False, importan=imp)
        claves = [x["clave"] for x in s]
        for fuera in ("cita", "horario", "telefonos"):
            self.assertNotIn(fuera, claves)
        self.assertEqual(s[0]["clave"], "sin_https")
        self.assertEqual(s[0]["fuerza"], 3)
        dato = expediente.dato_para_entrar(f, s, telefono=False, importan=imp)
        self.assertIn("HTTPS", dato)
        self.assertNotIn("coge", dato)
        # El mismo negocio para quien vende el agente de llamadas sigue como antes
        s2 = expediente.senales_de(f, [f])
        self.assertIn("cita", [x["clave"] for x in s2])

    def test_porque_sin_telefono(self):
        f = ficha(2)
        texto = " ".join(diez.porque(f, telefono=False))
        self.assertNotIn("con las manos en el trabajo", texto)
        self.assertIn("hablas con quien decide", texto)

    def test_negocio_md_segun_oferta(self):
        zona = {"nombre": "Ruzafa", "lat": 39.46, "lon": -0.37, "pais": "es"}
        pf = perfil.perfil({"oferta": "webs", "como": "llamar", "evitar": "franquicias"})
        n = diez._negocio(zona, ["beauty_salon"], "", pf)
        self.assertEqual(n["pesos"]["volumen"], 0)
        self.assertEqual(n["canales"], ["llamada", "carta"])
        self.assertIn("franquicias", n["palabras_no"])
        self.assertIn("sin_web", n["senales_que_importan"])
        self.assertEqual(diez.categorias_de("", telefono=False)[0], diez.CATEGORIAS_GENERALES)
        self.assertEqual(diez._negocio(zona, [], "")["pesos"], diez.PESOS)


if __name__ == "__main__":
    unittest.main()
