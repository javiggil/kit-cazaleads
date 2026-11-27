"""Pruebas de fuentes/borme.py, sin red.

Se usan respuestas reales del BOE recortadas y con los nombres de personas sustituidos
(tests/datos/borme/): sumarios JSON de 2026-11-18 y 2026-11-20 y el texto HTML de Segovia de esos días.
La red se sustituye por una función que sirve esos ficheros y cuenta las peticiones.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_borme -v
"""
import datetime
import importlib.util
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

_spec = importlib.util.spec_from_file_location("borme_fuente", str(RAIZ / "fuentes" / "borme.py"))
borme = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(borme)

DATOS = RAIZ / "tests" / "datos" / "borme"


def _leer(nombre):
    return (DATOS / nombre).read_text(encoding="utf-8")


class RedFalsa:
    """Sustituye comun.http_get: sirve los ficheros grabados y apunta cada URL pedida."""

    def __init__(self):
        self.urls = []
        self.cabeceras = []
        self.fallo_sumario = None     # p. ej. "muro" o "500"

    def __call__(self, url, **kw):
        self.urls.append(url)
        self.cabeceras.append(kw.get("cabeceras") or {})
        if "/sumario/" in url:
            dia = url.rsplit("/", 1)[1]
            if self.fallo_sumario == "muro":
                return comun.Respuesta(ok=False, status=403, texto="Just a moment...", muro=True, url=url,
                                       error="muro")
            if self.fallo_sumario == "500":
                return comun.Respuesta(ok=False, status=500, url=url, error="HTTP 500")
            f = DATOS / ("sumario-%s.json" % dia)
            if not f.exists():
                return comun.Respuesta(ok=False, status=404, url=url, error="HTTP 404")
            return comun.Respuesta(ok=True, status=200, texto=f.read_text(encoding="utf-8"), url=url)
        if "txt.php" in url:
            ident = url.rsplit("=", 1)[1]
            fichero = {"BORME-A-2026-223-40": "segovia-20261120.html",
                       "BORME-A-2026-221-40": "segovia-20261118.html"}.get(ident)
            if not fichero:
                return comun.Respuesta(ok=False, status=404, url=url, error="HTTP 404")
            return comun.Respuesta(ok=True, status=200, texto=_leer(fichero), url=url)
        return comun.Respuesta(ok=False, status=404, url=url)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)
        self.red = RedFalsa()
        p2 = mock.patch.object(comun, "http_get", self.red)
        p2.start()
        self.addCleanup(p2.stop)
        # «hoy» fijo: el sábado 2026-11-21 (los datos grabados son del 18 y del 20)
        class Fecha(datetime.date):
            @classmethod
            def today(cls):
                return cls(2026, 11, 21)
        p3 = mock.patch.object(borme.datetime, "date", Fecha)
        p3.start()
        self.addCleanup(p3.stop)

    def buscar(self, **c):
        c.setdefault("provincia", "Segovia")
        return list(borme.buscar(c))

    def intentos(self):
        return comun.leer_jsonl(comun.ruta("intentos.jsonl"))


class TestInterfaz(unittest.TestCase):
    def test_meta(self):
        for k in ("id", "nombre", "familia", "paises", "da", "coste", "requiere", "por_defecto", "licencia",
                  "atribucion", "condiciones", "estado_prueba", "notas"):
            self.assertIn(k, borme.META)
        self.assertEqual(borme.META["id"], "borme")
        self.assertEqual(borme.META["paises"], ["ES"])
        self.assertEqual(borme.META["requiere"], [])

    def test_categorias(self):
        self.assertEqual(borme.categorias(""), [])
        claves = [c["clave"] for c in borme.categorias("domicilio")]
        self.assertEqual(claves, ["cambio_domicilio"])


class TestParseo(unittest.TestCase):
    def test_anuncios_del_html(self):
        a = borme.parsear_xml(_leer("segovia-20261120.html"), "20261120")
        self.assertEqual(len(a), 11)
        self.assertEqual(a[0]["numero"], "525583")
        self.assertEqual(a[0]["fecha_publicacion"], "20261120")
        self.assertTrue(any(x["razon_social"] == "PROCILIO27 SL" for x in a))

    def test_anuncios_del_xml_tambien(self):
        xml = ('<documento><metadatos><fecha_publicacion>20261120</fecha_publicacion></metadatos><texto>'
               '<p class="articulo">1 - X SL.</p><p class="parrafo">Constitución. Capital: 3.000,00 Euros.</p>'
               '</texto></documento>')
        a = borme.parsear_xml(xml)
        self.assertEqual(a[0]["razon_social"], "X SL")
        self.assertEqual(a[0]["fecha_publicacion"], "20261120")

    def test_trocear_no_corta_por_palabra_suelta(self):
        t = ("Constitución. Comienzo de operaciones: 1.10.26. Objeto social: la constitución de fianzas y "
             "nombramientos de peritos. Domicilio: C/ A 1 40001 (SEGOVIA). Capital: 3.000,00 Euros. "
             "Nombramientos. Adm. Unico: ANA. Datos registrales. S 8 , H SG 1, I/A 1 (2.11.26).")
        tr = borme.trocear_actos(t)
        self.assertEqual(list(tr), ["Constitución", "Nombramientos", "Datos registrales"])
        self.assertIn("constitución de fianzas y nombramientos de peritos", tr["Constitución"])

    def test_capital_y_fecha(self):
        self.assertEqual(borme._capital("600.000,00 Euros")[0], 600000.0)
        self.assertEqual(borme._capital("3.000,50 Euros")[0], 3000.5)
        self.assertEqual(borme._fecha_ddmmaa("Comienzo: 3.08.26"), datetime.date(2026, 8, 3))
        self.assertIsNone(borme._fecha_ddmmaa("sin fecha"))

    def test_peso_decae(self):
        self.assertEqual(borme._peso_con_edad(9, 0, 60), 9)
        self.assertEqual(borme._peso_con_edad(9, 30, 60), 9)
        self.assertEqual(borme._peso_con_edad(9, 45, 60), 5)   # 9 * 15/30 = 4,5 -> 5
        self.assertEqual(borme._peso_con_edad(9, 60, 60), 0)
        self.assertEqual(borme._peso_con_edad(0, 5, 60), 0)

    def test_provincias(self):
        c = borme._coincide_provincia
        self.assertTrue(c("ALICANTE/ALACANT", "BORME-A-2026-223-03", "Alicante"))
        self.assertTrue(c("ALICANTE/ALACANT", "BORME-A-2026-223-03", "alacant"))
        self.assertTrue(c("ARABA/ÁLAVA", "BORME-A-2026-223-01", "alava"))
        self.assertTrue(c("A CORUÑA", "BORME-A-2026-223-15", "Coruña"))
        self.assertTrue(c("ILLES BALEARS", "BORME-A-2026-223-07", "Baleares"))
        self.assertTrue(c("SEGOVIA", "BORME-A-2026-223-40", "40"))
        self.assertFalse(c("SEGOVIA", "BORME-A-2026-223-40", "Soria"))
        self.assertFalse(c("SEGOVIA", "BORME-A-2026-223-40", ""))

    def test_domicilio(self):
        f = borme._domicilio_partes
        self.assertEqual(f("C/ SOL 7 (BUJARALOZ)"), ("", "Bujaraloz"))
        self.assertEqual(f("C/ MAYOR 65 (PUEBLA DE ALFINDEN (LA))"), ("", "La Puebla De Alfinden"))
        self.assertEqual(f("C/ BALTASAR GRACIAN, 7 primero 40006 (SEGOVIA)"), ("40006", "Segovia"))
        self.assertEqual(f("C/ X (BIS) 5 28001 (MADRID)"), ("28001", "Madrid"))
        self.assertEqual(f("sin parentesis"), ("", ""))
        self.assertEqual(f(""), ("", ""))

    def test_texto_objeto(self):
        f = borme._coincide_texto
        self.assertTrue(f("Explotación de caballos y ganado", "caballo"))
        self.assertTrue(f("Explotación de caballos", "restaurante,caballos"))
        self.assertTrue(f("Gestión de instalaciones deportivas", "instalaciones deportivas"))
        self.assertFalse(f("Gestión de instalaciones", "instalaciones deportivas"))
        self.assertTrue(f("lo que sea", ""))
        self.assertTrue(f("Explotación ganadería", "GANADERÍA"))

    def test_decisor_prioriza_administrador(self):
        d = borme._decisor_de("Apoderado: PEPE ZZ. Adm. Solid.: ANA EJEMPLO;LUIS EJEMPLO. Auditor: X SLP", "u")
        self.assertEqual(d["cargo"], "Adm. Solid.")
        self.assertEqual(d["nombre"], "Ana Ejemplo")
        self.assertIsNone(borme._decisor_de("Auditor: ECOVIS SLP", "u"))
        self.assertIsNone(borme._decisor_de("", "u"))


class TestBuscar(Base):
    def test_constituciones_de_segovia(self):
        regs = self.buscar(desde="2026-11-18", hasta="2026-11-20")
        self.assertEqual(len(regs), 4)            # 3 del día 18 + 1 del día 20
        nombres = sorted(r["nombre"] for r in regs)
        self.assertIn("PROCILIO27 SL", nombres)
        for r in regs:
            self.assertEqual(r["fuente"], "borme")
            self.assertIs(r["es_persona_fisica"], False)
            self.assertEqual(r["provincia"], "Segovia")
            self.assertEqual(r["pais"], "ES")
            self.assertTrue(r["id_fuente"].startswith("BORME-A-2026-22"))
            self.assertTrue(r["url_fuente"].startswith("https://www.boe.es/"))
            self.assertTrue(r["fecha_dato"] in ("2026-11-18", "2026-11-20"))
            for campo in ("telefono_1", "telefono_2", "email", "web"):
                self.assertNotIn(campo, r)        # nada inventado
            self.assertNotIn("decisor", r)        # sin extra.decisor no hay personas
            self.assertNotIn("_objeto", r)
            self.assertEqual(len(r["senales"]), 1)

    def test_campos_de_una_constitucion(self):
        r = [x for x in self.buscar(desde="2026-11-20", hasta="2026-11-20")][0]
        self.assertEqual(r["razon_social"], "PROCILIO27 SL")
        self.assertEqual(r["id_fuente"], "BORME-A-2026-223-40:525592")
        self.assertEqual(r["cp"], "40006")
        self.assertEqual(r["municipio"], "Segovia")
        self.assertIn("BALTASAR GRACIAN", r["direccion"])
        self.assertEqual(r["extra"]["capital"], 600000.0)
        self.assertTrue(r["extra"]["objeto_social"].startswith("El arrendamiento"))
        self.assertEqual(r["extra"]["fecha_constitucion"], "2026-10-23")
        self.assertEqual(r["extra"]["fecha_inscripcion"], "2026-11-16")
        s = r["senales"][0]
        self.assertEqual(s["senal"], "constituida_hace_29_dias")     # 21-nov menos 23-oct
        self.assertEqual(s["valor"], "29")
        self.assertEqual(s["peso"], 9)
        self.assertEqual(s["fecha"], "2026-10-23")
        self.assertEqual(s["caduca"], "2026-12-22")
        self.assertEqual(s["fuente"], "borme")

    def test_senal_antigua_pierde_peso(self):
        regs = {r["nombre"]: r for r in self.buscar(desde="2026-11-18", hasta="2026-11-18")}
        vieja = regs["GANADERIA MARUGAN GUTIERREZ SOCIEDAD LIMITADA"]   # empezó el 3 de agosto
        self.assertEqual(vieja["senales"][0]["peso"], 0)
        self.assertEqual(vieja["senales"][0]["senal"], "constituida_hace_110_dias")

    def test_fines_de_semana_no_se_piden(self):
        regs = self.buscar(desde="2026-11-20", hasta="2026-11-22")      # viernes a domingo
        self.assertEqual(len(regs), 1)
        sumarios = [u for u in self.red.urls if "/sumario/" in u]
        self.assertEqual(len(sumarios), 1)
        self.assertTrue(sumarios[0].endswith("20261120"))

    def test_festivo_404_es_vacio_y_no_error(self):
        regs = self.buscar(desde="2026-11-19", hasta="2026-11-19")      # jueves sin fichero grabado
        self.assertEqual(regs, [])
        self.assertEqual(self.intentos()[-1]["resultado"], "miss")

    def test_pide_json_y_usa_html_no_xml(self):
        self.buscar(desde="2026-11-20", hasta="2026-11-20")
        self.assertTrue(any(c.get("Accept") == "application/json" for c, u in zip(self.red.cabeceras, self.red.urls)
                            if "/sumario/" in u))
        self.assertFalse(any("xml.php" in u for u in self.red.urls))    # robots.txt del BOE lo desautoriza

    def test_provincia_sin_item_ese_dia(self):
        regs = self.buscar(provincia="Zaragoza", desde="2026-11-20", hasta="2026-11-20")
        self.assertEqual(regs, [])
        r = self.intentos()[-1]
        self.assertEqual(r["resultado"], "miss")
        self.assertIn("provincia", r["motivo"])

    def test_provincia_por_cp_y_por_zona(self):
        self.assertEqual(len(self.buscar(provincia=None, cp="40006", desde="2026-11-20", hasta="2026-11-20")), 1)
        regs = self.buscar(provincia=None, zona={"nombre": "Segovia, Castilla y León, España"},
                           desde="2026-11-20", hasta="2026-11-20")
        self.assertEqual(len(regs), 1)

    def test_sin_provincia_no_aplica(self):
        self.assertEqual(self.buscar(provincia=None, desde="2026-11-20", hasta="2026-11-20"), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "no_aplica")
        self.assertEqual(self.red.urls, [])

    def test_filtro_texto_del_objeto(self):
        regs = self.buscar(desde="2026-11-18", hasta="2026-11-20", texto="caballos,submarinos")
        self.assertEqual([r["nombre"] for r in regs], ["VH JUMPING HORSES SOCIEDAD LIMITADA"])
        self.assertEqual(self.buscar(desde="2026-11-18", hasta="2026-11-20", texto="submarinos"), [])

    def test_filtro_cp_y_municipio(self):
        regs = self.buscar(desde="2026-11-18", hasta="2026-11-18", municipio="Villacastin")
        self.assertEqual(len(regs), 1)
        self.assertEqual(regs[0]["cp"], "40150")
        regs = self.buscar(desde="2026-11-18", hasta="2026-11-18", cp="40003")
        self.assertEqual(len(regs), 1)

    def test_limite(self):
        self.assertEqual(len(self.buscar(desde="2026-11-18", hasta="2026-11-20", limite=2)), 2)

    def test_decisor_solo_si_se_pide(self):
        sin = self.buscar(desde="2026-11-18", hasta="2026-11-20")
        self.assertTrue(all("decisor" not in r for r in sin))
        con = {r["nombre"]: r for r in self.buscar(desde="2026-11-18", hasta="2026-11-20", extra={"decisor": "1"})}
        d = con["GARGRAN SPORT SOCIEDAD LIMITADA"]["decisor"]
        self.assertEqual(d["cargo"], "Adm. Unico")
        self.assertTrue(d["nombre"].startswith("Persona Ejemplo"))
        self.assertIn("boe.es", d["url"])
        # PROCILIO27 nombra tres administradores mancomunados: sale uno solo
        self.assertEqual(con["PROCILIO27 SL"]["decisor"]["cargo"], "Adm. Mancom.")
        self.assertEqual(set(d), {"nombre", "cargo", "url"})

    def test_otros_actos(self):
        regs = self.buscar(desde="2026-11-20", hasta="2026-11-20",
                           extra={"actos": "cambio_domicilio,ampliacion_capital"})
        self.assertEqual([r["nombre"] for r in regs], ["LEIDRA SL"])
        self.assertEqual(regs[0]["senales"][0]["senal"], "cambio_domicilio_hace_1_dias")
        self.assertIn("EZEQUIEL", regs[0]["direccion"])
        self.assertEqual(regs[0]["categoria"], "sociedad_con_cambios")

    def test_todos_los_actos_y_lista(self):
        regs = self.buscar(desde="2026-11-20", hasta="2026-11-20", extra={"actos": ["constitucion", "nombramientos"]})
        self.assertGreater(len(regs), 5)
        regs2 = self.buscar(desde="2026-11-20", hasta="2026-11-20", extra={"actos": "todos"})
        self.assertGreaterEqual(len(regs2), len(regs))

    def test_acto_desconocido_cae_en_constitucion(self):
        self.assertEqual(borme._lista_actos({"actos": "inventado"}), ["constitucion"])
        self.assertEqual(borme._lista_actos(None), ["constitucion"])

    def test_registros_validos_para_cz(self):
        for r in self.buscar(desde="2026-11-18", hasta="2026-11-20"):
            self.assertTrue(r["nombre"] and r["fuente"] and r["id_fuente"] and r["fecha_captura"])
            json.dumps(r)                          # serializable

    def test_muro_se_anota_y_no_lanza(self):
        self.red.fallo_sumario = "muro"
        self.assertEqual(self.buscar(desde="2026-11-20", hasta="2026-11-20"), [])
        r = self.intentos()
        self.assertEqual(r[-1]["resultado"], "error")
        self.assertTrue(any(x["resultado"] == "muro" for x in r))

    def test_error_500_se_anota_no_es_vacio(self):
        self.red.fallo_sumario = "500"
        self.assertEqual(self.buscar(desde="2026-11-20", hasta="2026-11-20"), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "error")

    def test_estructura_inesperada(self):
        with mock.patch.object(comun, "http_get", return_value=comun.Respuesta(ok=True, status=200, texto="[1,2]")):
            self.assertEqual(self.buscar(desde="2026-11-20", hasta="2026-11-20"), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "error")

    def test_error_200_dentro_del_texto(self):
        base = self.red

        def con_error(url, **kw):
            if "txt.php" in url:
                return comun.Respuesta(ok=True, status=200, texto="<error>No se encontró el documento original</error>")
            return base(url, **kw)
        with mock.patch.object(comun, "http_get", con_error):
            self.assertEqual(self.buscar(desde="2026-11-20", hasta="2026-11-20"), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "error")

    def test_rango_largo_se_recorta(self):
        self.buscar(desde="2026-01-01", hasta="2026-11-20")
        sumarios = [u for u in self.red.urls if "/sumario/" in u]
        self.assertLessEqual(len(sumarios), borme.DIAS_MAX)
        self.assertTrue(any("recortado" in i["motivo"] for i in self.intentos()))

    def test_sin_fechas_usa_la_ultima_semana(self):
        self.buscar()
        sumarios = [u for u in self.red.urls if "/sumario/" in u]
        self.assertEqual(sumarios[0][-8:], "20261116")          # lunes de la semana hasta el sábado 21
        self.assertEqual(sumarios[-1][-8:], "20261120")

    def test_nunca_lanza(self):
        def explota(url, **kw):
            raise RuntimeError("fallo inesperado")
        with mock.patch.object(comun, "http_get", explota):
            self.assertEqual(self.buscar(desde="2026-11-20", hasta="2026-11-20"), [])
        self.assertEqual(self.intentos()[-1]["resultado"], "error")


if __name__ == "__main__":
    unittest.main()
