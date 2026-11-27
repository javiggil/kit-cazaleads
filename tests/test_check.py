"""Pruebas de scripts/check.py (el gate), sin red.
Las fichas de tests/datos/check/fichas_osm.json parten de negocios reales de OpenStreetMap (Madrid) con
teléfonos y personas anonimizados (las mismas de tests/datos/salidas). Los borradores de
tests/datos/check/borradores/ son textos escritos para cubrir cada fallo.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_check -v
"""
import contextlib
import copy
import datetime
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import check  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "check"
HOY = datetime.date(2026, 11, 22)
MAWEY, NAJERA, MEKA = "cz_54e25a6a69", "cz_9dc34f2318", "cz_c66f9b85e6"
NEGOCIO_MD = """# Estudio Sur
Ana vende diseño web.

```json
{"nombre": "Estudio Sur", "oferta": "diseño web", "pais": "ES"}
```
"""


def con_procedencia(f, campo, valor, **extra):
    e = {"valor": valor, "fuente": "osm", "url": "https://www.openstreetmap.org/node/1", "fecha": "2026-11-22",
         "metodo": "api", "confianza": 0.8}
    e.update(extra)
    f.setdefault("procedencia", {}).setdefault(campo, []).append(e)


def fichas_base(completa=True):
    """Fichas reales de OSM. Con completa=True se les añade la procedencia que la muestra grabada no traía
    (el decisor anonimizado y el teléfono de La Meka), para partir de un conjunto limpio."""
    fs = json.loads((DATOS / "fichas_osm.json").read_text(encoding="utf-8"))
    if completa:
        for f in fs:
            if f["id"] == NAJERA:
                con_procedencia(f, "decisor", {"nombre": "Persona Uno", "cargo": ""}, fuente="web", metodo="regex")
            if f["id"] == MEKA:
                con_procedencia(f, "telefono", "+34600000004")
    return fs


class ConDir(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)
        self.dir = pathlib.Path(self.tmp.name)
        (self.dir / "negocio.md").write_text(NEGOCIO_MD, encoding="utf-8")

    def guardar(self, fichas=None):
        comun.guardar_fichas(fichas if fichas is not None else fichas_base())

    def tablero_ok(self):
        self.salida("tablero.html", "<footer>Datos de: osm. © colaboradores de OpenStreetMap, ODbL</footer>")

    def correr(self, **kw):
        kw.setdefault("hoy", HOY)
        kw.setdefault("catalogo", {"osm": "© colaboradores de OpenStreetMap"})
        r = check.comprobar(**kw)
        self.assertFalse([x for x in r["no_mirado"] if "se rompió" in x], r["no_mirado"])
        return r

    def fallos(self, r, n):
        return [x for x in r["fallos"] if x["comprobacion"] == n]

    def pipeline(self, filas):
        cols = ["id", "nombre", "estado", "canal", "proxima_accion", "fecha_proxima", "toques", "ultimo_contacto",
                "resultado", "relacion_previa", "consentimiento", "notas"]
        comun.escribir_csv(self.dir / "pipeline.csv", [dict({c: "" for c in cols}, **f) for f in filas], cols)

    def exclusion(self, filas):
        comun.escribir_csv(self.dir / "exclusion.csv", filas, ["tipo", "valor", "motivo", "fecha"])

    def salida(self, nombre, texto):
        p = self.dir / "salida" / nombre
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(texto, encoding="utf-8")
        return p

    def borradores(self, *nombres):
        for n in nombres:
            self.salida("borradores/" + n, (DATOS / "borradores" / n).read_text(encoding="utf-8"))


class TestSinFichas(ConDir):
    def test_sin_fichas_es_no_evaluado(self):
        r = self.correr()
        self.assertEqual(r["estado"], "no evaluado")
        self.assertEqual(r["fallos"], [])
        self.assertTrue(r["no_mirado"])

    def test_cli_codigo_de_salida(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(check.main([]), 2)
            self.guardar()
            self.tablero_ok()
            self.assertEqual(check.main(["--hoy", "2026-11-22"]), 0)
            self.guardar([dict(fichas_base()[1], canal="email")])
            self.assertEqual(check.main(["--hoy", "2026-11-22"]), 3)


class TestFichasLimpias(ConDir):
    def test_fichas_osm_sin_fallos(self):
        self.guardar()
        self.tablero_ok()
        r = self.correr()
        self.assertEqual(r["fallos"], [], r["fallos"])
        self.assertEqual(r["estado"], "completo")

    def test_json_y_texto(self):
        self.guardar()
        self.tablero_ok()
        r = self.correr()
        json.dumps(r)
        self.assertIn("Sin fallos", check.texto_informe(r))


class TestProcedencia(ConDir):
    def test_telefono_sin_procedencia(self):
        fs = fichas_base(completa=False)
        n = next(f for f in fs if f["id"] == MEKA)       # tiene teléfono y ninguna procedencia
        self.guardar(fs)
        r = self.correr()
        self.assertTrue(any(x["id"] == MEKA and "sin procedencia" in x["motivo"] for x in self.fallos(r, 1)))
        self.assertTrue(any(x["id"] == NAJERA and "decisor" in x["motivo"] for x in self.fallos(r, 1)))
        self.assertEqual(n["telefono"], "+34600000004")

    def test_procedencia_sin_fecha_o_sin_fuente(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["procedencia"]["telefono"][0]["fecha"] = ""
        self.guardar(fs)
        self.assertTrue(any("no trae fecha" in x["motivo"] for x in self.fallos(self.correr(), 1)))
        n["procedencia"]["telefono"][0].update(fecha="2026-11-22", fuente="")
        self.guardar(fs)
        self.assertTrue(any("no trae fuente" in x["motivo"] for x in self.fallos(self.correr(), 1)))

    def test_procedencia_de_otro_valor(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["procedencia"]["telefono"][0]["valor"] = "+34910000099"
        self.guardar(fs)
        self.assertTrue(any("otro valor" in x["motivo"] for x in self.fallos(self.correr(), 1)))

    def test_valor_equivalente_tras_normalizar(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["procedencia"]["telefono"][0]["valor"] = "910 000 003"
        self.guardar(fs)
        self.assertEqual(self.fallos(self.correr(), 1), [])

    def test_cada_campo_exige_la_suya(self):
        f = comun.ficha_nueva("Ferretería Prueba")
        f.update(id="cz_aaaaaaaaaa", fecha_alta="2026-11-22", web="https://ejemplo.es", cif="B12345674",
                 razon_social="Ferretería Prueba SL", decisor={"nombre": "Persona Uno", "cargo": "", "url": "", "fuente": ""})
        self.guardar([f])
        campos = {x["motivo"].split(" ")[0] for x in self.fallos(self.correr(), 1)}
        self.assertEqual(campos, {"web", "cif", "razon_social", "decisor"})

    def test_con_fijar_de_comun_pasa(self):
        f = comun.ficha_nueva("Ferretería Prueba")
        f.update(id="cz_aaaaaaaaaa", fecha_alta="2026-11-22")
        comun.fijar(f, "telefono", "+34976000001", fuente="osm", url="https://www.openstreetmap.org/node/1", fecha="2026-11-22")
        comun.fijar(f, "web", "https://ejemplo.es", fuente="web", url="https://ejemplo.es", fecha="2026-11-22", metodo="scrape_estructurado")
        self.guardar([f])
        self.assertEqual(self.fallos(self.correr(), 1), [])


class TestTelefonoEmailWhatsapp(ConDir):
    def test_telefono_mal_formado(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["telefono"] = "910 000 003"
        self.guardar(fs)
        r = self.correr()
        self.assertTrue(any("E.164" in x["motivo"] for x in self.fallos(r, 2)))

    def test_especial_no_puede_ser_principal(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["telefono"] = "+34901123456"
        n["telefono_tipo"] = "especial"
        con_procedencia(n, "telefono", "+34901123456")
        self.guardar(fs)
        self.assertTrue(any("especial" in x["motivo"] for x in self.fallos(self.correr(), 2)))

    def test_prefijo_400_no_es_un_telefono_valido(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["telefono"] = "+34400123456"
        con_procedencia(n, "telefono", "+34400123456")
        self.guardar(fs)
        self.assertTrue(self.fallos(self.correr(), 2))

    def test_email_sin_estado(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["email"] = "hola@ejemplo.es"
        con_procedencia(n, "email", "hola@ejemplo.es")
        self.guardar(fs)
        self.assertTrue(any("sin estado" in x["motivo"] for x in self.fallos(self.correr(), 3)))
        n["email_estado"] = "rol-generico"
        self.guardar(fs)
        self.assertEqual(self.fallos(self.correr(), 3), [])
        n["email_estado"] = "bueno"
        self.guardar(fs)
        self.assertTrue(any("no existe" in x["motivo"] for x in self.fallos(self.correr(), 3)))

    def test_whatsapp_deducido_del_movil(self):
        fs = fichas_base()
        m = next(f for f in fs if f["id"] == MEKA)
        m["whatsapp"] = m["telefono"]
        self.guardar(fs)
        r = self.correr()
        self.assertTrue(any("no se deduce" in x["motivo"] for x in self.fallos(r, 4)))

    def test_whatsapp_inferido_o_publicado(self):
        fs = fichas_base()
        m = next(f for f in fs if f["id"] == MEKA)
        m["whatsapp"] = "https://wa.me/34600000004"
        con_procedencia(m, "telefono", "+34600000004")
        con_procedencia(m, "whatsapp", "https://wa.me/34600000004", metodo="inferido")
        self.guardar(fs)
        self.assertTrue(self.fallos(self.correr(), 4))
        m["procedencia"]["whatsapp"][0].update(metodo="scrape_estructurado", fuente="web", url="https://lameka.example/")
        self.guardar(fs)
        r = self.correr()
        self.assertEqual(self.fallos(r, 4), [])
        self.assertEqual(self.fallos(r, 1), [])


class TestExcluidos(ConDir):
    def montar(self):
        self.guardar()
        self.exclusion([{"tipo": "telefono", "valor": "+34910000003", "motivo": "lo pidió por teléfono", "fecha": "2026-11-20"}])
        self.pipeline([{"id": NAJERA, "nombre": "Nájera", "estado": "NUEVO", "canal": "llamada"},
                       {"id": MAWEY, "nombre": "Mawey", "estado": "NUEVO", "canal": "visita"}])
        self.salida("ruta-20261122.json", json.dumps({"paradas": [{"orden": 1, "id": MAWEY}, {"orden": 2, "id": NAJERA}]}))
        self.salida("llamadas-2026-11-22.md", "# Hoja de llamadas\n\n## 1. Nájera · 70 puntos\n\n- x\n\n## Dejadas fuera\n\n- Mawey: sin teléfono\n")
        self.salida("export-csv-20261122.csv", "id,nombre,telefono\n%s,Mawey,\n%s,Nájera,+34910000003\n" % (MAWEY, NAJERA))

    def test_excluido_aparece_en_todo(self):
        self.montar()
        r = self.correr()
        donde = " ".join(x["motivo"] for x in self.fallos(r, 5))
        for esperado in ("pipeline.csv", "ruta-20261122.json", "llamadas-2026-11-22.md", "export-csv-20261122.csv"):
            self.assertIn(esperado, donde)
        self.assertTrue(all(x["id"] == NAJERA for x in self.fallos(r, 5)))
        self.assertIn("lo pidió por teléfono", donde)

    def test_dejadas_fuera_no_cuenta(self):
        self.montar()
        self.exclusion([{"tipo": "nombre", "valor": "Mawey", "motivo": "x", "fecha": "2026-11-20"}])
        self.salida("llamadas-2026-11-22.md", "# Hoja\n\n## 1. Nájera\n\n## Dejadas fuera\n\n- Mawey: sin teléfono\n")
        r = self.correr()
        self.assertFalse(any("llamadas-2026-11-22.md" in x["motivo"] and x["id"] == MAWEY for x in self.fallos(r, 5)))

    def test_no_contactar_de_la_ficha_y_del_pipeline(self):
        fs = fichas_base()
        next(f for f in fs if f["id"] == MAWEY)["no_contactar"] = True
        self.guardar(fs)
        self.pipeline([{"id": MEKA, "nombre": "Meka", "estado": "NO_CONTACTAR"}])
        self.salida("ruta-20261122.json", json.dumps({"paradas": [{"id": MAWEY}, {"id": MEKA}]}))
        ids = {x["id"] for x in self.fallos(self.correr(), 5)}
        self.assertEqual(ids, {MAWEY, MEKA})

    def test_export_sin_id_se_reconoce_por_email_o_telefono(self):
        self.montar()
        self.salida("export-listmonk.csv", "email,name,attributes\nx@y.es,Nájera,{}\n")
        self.salida("export-hubspot.csv", "Company name,Phone Number\nNájera SL,+34 910 000 003\n")
        r = self.correr()
        donde = " ".join(x["motivo"] for x in self.fallos(r, 5))
        self.assertIn("export-listmonk.csv", donde)
        self.assertIn("export-hubspot.csv", donde)

    def test_nombre_ambiguo_no_es_fallo_pero_se_dice(self):
        fs = fichas_base()
        doble = copy.deepcopy(fs[0])
        doble["id"] = "cz_0000000001"
        fs.append(doble)
        fs[0]["no_contactar"] = True
        self.guardar(fs)
        self.salida("llamadas-2026-11-22.md", "# H\n\n## 1. Mawey\n")
        r = self.correr()
        self.assertEqual(self.fallos(r, 5), [])
        self.assertEqual(r["estado"], "parcial")
        self.assertTrue(any("varias fichas" in x for x in r["no_mirado"]))

    def test_arreglar_quita_excluidos_de_salidas(self):
        self.montar()
        self.correr()
        r = self.correr(arreglar_todo=True)
        donde = " ".join(x["motivo"] for x in self.fallos(r, 5))
        self.assertNotIn("pipeline.csv", donde)
        self.assertNotIn("export-csv", donde)
        self.assertTrue(r["arreglos"])
        csv_ = (self.dir / "salida" / "export-csv-20261122.csv").read_text(encoding="utf-8-sig")
        self.assertNotIn(NAJERA, csv_)
        self.assertIn(MAWEY, csv_)
        fila = [x for x in comun.leer_csv(self.dir / "pipeline.csv") if x["id"] == NAJERA][0]
        self.assertEqual(fila["estado"], "NO_CONTACTAR")
        nuevo = [f for f in comun.cargar_fichas() if f["id"] == NAJERA][0]
        self.assertTrue(nuevo["no_contactar"])
        # lo que no es mecánico sigue ahí y se dice: la ruta ya escrita
        r2 = self.correr()
        self.assertTrue(any("ruta-20261122.json" in x["motivo"] for x in self.fallos(r2, 5)))


class TestCanalYCaducidad(ConDir):
    def test_email_en_frio_en_espana(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["canal"] = "email"
        self.guardar(fs)
        self.assertEqual([x["id"] for x in self.fallos(self.correr(), 6)], [NAJERA])

    def test_whatsapp_con_consentimiento_vale_y_email_con_relacion_previa(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["canal"] = "whatsapp"
        self.guardar(fs)
        self.pipeline([{"id": NAJERA, "estado": "NUEVO", "consentimiento": "si", "relacion_previa": "si"}])
        self.assertEqual(self.fallos(self.correr(), 6), [])
        self.pipeline([{"id": NAJERA, "estado": "NUEVO", "relacion_previa": "si"}])
        self.assertEqual(len(self.fallos(self.correr(), 6)), 1)       # la relación previa no basta para WhatsApp
        n["canal"] = "email"
        self.guardar(fs)
        self.assertEqual(self.fallos(self.correr(), 6), [])

    def test_proxima_accion_del_pipeline(self):
        self.guardar()
        self.pipeline([{"id": NAJERA, "estado": "CONTACTADO", "canal": "email"}])
        self.assertTrue(any("pipeline.csv" in x["motivo"] for x in self.fallos(self.correr(), 6)))

    def test_fuera_de_espana_no_aplica(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n.update(canal="email", pais="PT")
        self.guardar(fs)
        self.assertEqual(self.fallos(self.correr(), 6), [])

    def test_caducada_en_ruta(self):
        fs = fichas_base()
        next(f for f in fs if f["id"] == MAWEY)["fecha_actualizacion"] = "2026-03-01"
        next(f for f in fs if f["id"] == NAJERA)["estado_ficha"] = "caducada"
        self.guardar(fs)
        self.salida("ruta-20261122.json", json.dumps({"paradas": [{"id": MAWEY}, {"id": NAJERA}, {"id": MEKA}]}))
        r = self.correr()
        self.assertEqual({x["id"] for x in self.fallos(r, 7)}, {MAWEY, NAJERA})
        self.assertIn("266 días", [x for x in self.fallos(r, 7) if x["id"] == MAWEY][0]["motivo"])

    def test_ficha_sin_fecha_se_dice(self):
        fs = fichas_base()
        fs[0]["fecha_actualizacion"] = fs[0]["fecha_alta"] = ""
        self.guardar(fs)
        r = self.correr()
        self.assertEqual(r["estado"], "parcial")
        self.assertTrue(any("sin fecha" in x for x in r["no_mirado"]))


class TestBorradores(ConDir):
    def setUp(self):
        super().setUp()
        self.guardar()

    def motivos(self, nombre):
        self.borradores(nombre)
        return [x["motivo"] for x in self.fallos(self.correr(), 8)]

    def test_borradores_buenos_pasan(self):
        for n in ("cz_9dc34f2318-visita.md", "cz_9dc34f2318-email-bueno.md"):
            self.assertEqual(self.motivos(n), [], n)

    def test_plantilla_a_medio_rellenar(self):
        m = " | ".join(self.motivos("cz_9dc34f2318-plantilla.md"))
        for esperado in ("llaves dobles", "[TU NOMBRE]", "guiones bajos"):
            self.assertIn(esperado, m)

    def test_hechos_inventados(self):
        m = " | ".join(self.motivos("cz_9dc34f2318-inventado.md"))
        for esperado in ("«15»", "«230»", "«Carmen»", "«Ruiz»", "«Chamberí»"):
            self.assertIn(esperado, m)

    def test_email_en_frio_sin_aviso(self):
        m = " | ".join(self.motivos("cz_9dc34f2318-email-sin-aviso.md"))
        self.assertIn("sin el aviso legal", m)

    def test_con_relacion_previa_no_exige_aviso(self):
        self.pipeline([{"id": NAJERA, "estado": "NUEVO", "relacion_previa": "si"}])
        self.assertEqual(self.motivos("cz_9dc34f2318-email-sin-aviso.md"), [])

    def test_borrador_sin_ficha_se_dice(self):
        self.salida("borradores/suelto.md", "Canal: email\n\nHola, soy Ana.\n\nbajo tu responsabilidad LSSI art. 21\n")
        r = self.correr()
        self.assertTrue(any("no se pudo saber de qué ficha" in x for x in r["no_mirado"]))
        self.assertEqual(r["estado"], "parcial")

    def test_email_y_telefono_ajenos(self):
        self.salida("borradores/cz_9dc34f2318-x.md",
                    "Canal: llamada\n\nLlama a Nájera al 976 123 456 o escribe a otro@ejemplo.es o mira https://otra-web.es\n")
        m = " | ".join(x["motivo"] for x in self.fallos(self.correr(), 8))
        for esperado in ("976 123 456", "otro@ejemplo.es", "otra-web.es"):
            self.assertIn(esperado, m)

    def test_sin_canal_conocido_se_dice(self):
        self.salida("borradores/cz_9dc34f2318-y.md", "Hola, soy Ana, de Estudio Sur.\n")
        r = self.correr()
        self.assertTrue(any("no se sabe si es email o WhatsApp" in x for x in r["no_mirado"]))


class TestAtribuciones(ConDir):
    def test_tablero_con_y_sin_atribucion(self):
        self.guardar()
        r = self.correr()
        self.assertTrue(any("no hay salida/tablero.html" in x for x in r["no_mirado"]))
        self.salida("tablero.html", "<html><body><footer>Datos de: osm.</footer><script>var x='© colaboradores de OpenStreetMap'</script></body></html>")
        r = self.correr()
        self.assertEqual(len(self.fallos(r, 9)), 1)
        self.assertIn("OpenStreetMap", self.fallos(r, 9)[0]["motivo"])
        self.salida("tablero.html", "<html><body><footer>Datos de: osm. © colaboradores de OpenStreetMap, ODbL</footer></body></html>")
        r = self.correr()
        self.assertEqual(self.fallos(r, 9), [])
        self.assertEqual(r["estado"], "completo")

    def test_atribucion_compuesta_y_desde_crudo(self):
        fs = fichas_base()
        fs[0]["fuentes"] = ["osm", "overture"]
        self.guardar(fs)
        crudo = self.dir / "crudo"
        crudo.mkdir()
        comun.escribir_jsonl(crudo / "overture-20261122-100000.jsonl",
                             [{"nombre": "x", "fuente": "overture", "id_fuente": "1",
                               "atribucion": "© Overture Maps Foundation; © colaboradores de OpenStreetMap"}])
        self.salida("tablero.html", "<footer>© colaboradores de OpenStreetMap</footer>")
        r = self.correr()
        self.assertTrue(any("Overture" in x["motivo"] or "overture" in x["motivo"] for x in self.fallos(r, 9)))
        self.salida("tablero.html", "<footer>© colaboradores de OpenStreetMap · Overture Maps Foundation</footer>")
        self.assertEqual(self.fallos(self.correr(), 9), [])

    def test_fuente_sin_atribucion_conocida(self):
        fs = fichas_base()
        fs[0]["fuentes"] = ["osm", "fuente_rara"]
        self.guardar(fs)
        self.salida("tablero.html", "<footer>© colaboradores de OpenStreetMap</footer>")
        r = self.correr()
        self.assertTrue(any("fuente_rara" in x for x in r["no_mirado"]))

    def test_catalogo_real_del_repo(self):
        cat = check._catalogo_atribuciones()
        self.assertIn("osm", cat)
        self.assertIn("OpenStreetMap", cat["osm"])


class TestArreglarTelefonos(ConDir):
    def test_normaliza_telefono(self):
        fs = fichas_base()
        n = next(f for f in fs if f["id"] == NAJERA)
        n["telefono"] = "910 000 003"
        n["telefonos"] = ["910 000 003"]
        self.guardar(fs)
        self.assertTrue(self.fallos(self.correr(), 2))
        r = self.correr(arreglar_todo=True)
        self.assertEqual(self.fallos(r, 2), [])
        nuevo = [f for f in comun.cargar_fichas() if f["id"] == NAJERA][0]
        self.assertEqual(nuevo["telefono"], "+34910000003")
        self.assertEqual(nuevo["telefonos"], ["+34910000003"])
        self.assertEqual(nuevo["telefono_tipo"], "fijo")
        self.assertEqual(nuevo["procedencia"]["telefono"][0]["valor"], "+34910000003")      # conserva lo que no toca


class TestUtilidades(unittest.TestCase):
    def test_nombres_de_hoja_html(self):
        h = "<h3>1. Bar &amp; Co <span class='mut'>· 82 puntos</span></h3><h2>Dejadas fuera</h2><h3>2. Otro</h3>"
        self.assertEqual(check._nombres_de_hoja(h, True), ["Bar & Co"])

    def test_nombres_de_hoja_md_escapado(self):
        t = "## 1. Caf\\_e \\* Bar · 70 puntos\n\n## Dejadas fuera\n\n- X: y\n"
        self.assertEqual(check._nombres_de_hoja(t, False), ["Caf_e * Bar"])

    def test_problema_telefono(self):
        self.assertEqual(check.problema_telefono("+34910000003"), "")
        self.assertTrue(check.problema_telefono("910000003"))
        self.assertTrue(check.problema_telefono("+34100000003"))
        self.assertEqual(check.problema_telefono("+14155550123"), "")


if __name__ == "__main__":
    unittest.main()
