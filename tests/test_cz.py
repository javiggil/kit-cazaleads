"""Pruebas de scripts/cz.py, sin red: usa la fuente de mentira de tests/fuentes_falsas/ y una
resolución de zona simulada con la respuesta real de Nominatim grabada.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_cz -v
"""
import contextlib
import importlib
import io
import json
import os
import pathlib
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import cz  # noqa: E402

FALSAS = RAIZ / "tests" / "fuentes_falsas"
ZARAGOZA = {"nombre": "Zaragoza", "lat": 41.6915847, "lon": -0.9101268,
            "bbox": [41.4516625, -1.1737289, 41.9314873, -0.6803895], "osm_id": 345740,
            "osm_type": "relation", "pais": "ES"}


def correr(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = cz.main(list(argv))
    return rc, out.getvalue(), err.getvalue()


def correr_json(*argv):
    rc, out, _ = correr(*argv, "--json")
    return rc, json.loads(out)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.leads = pathlib.Path(self.tmp.name) / "leads"
        env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": str(self.leads),
                                           "CAZALEADS_FUENTES_EXTRA": str(FALSAS)})
        env.start()
        self.addCleanup(env.stop)
        # Sin módulos reales de scripts/: carpeta vacía, para que el resultado no dependa de qué haya instalado.
        self.scripts = pathlib.Path(self.tmp.name) / "scripts_vacios"
        self.scripts.mkdir()
        p = mock.patch.object(cz, "AQUI", self.scripts)
        p.start()
        self.addCleanup(p.stop)
        # Sin fuentes reales de fuentes/: solo las de mentira, para que el resultado no dependa de qué haya instalado.
        r = mock.patch.object(comun, "raiz_skill", return_value=self.scripts)
        r.start()
        self.addCleanup(r.stop)
        z = mock.patch.object(comun, "resolver_zona", return_value=dict(ZARAGOZA))
        self.zona = z.start()
        self.addCleanup(z.stop)

    def ultima_consulta_falsa(self):
        for nombre, mod in list(sys.modules.items()):
            if nombre.startswith("cz_fuente_falsa_"):
                return dict(mod.ULTIMA_CONSULTA)
        self.fail("la fuente falsa no está cargada")

    def intentos(self):
        return comun.leer_jsonl(comun.ruta("intentos.jsonl"))


class TestFuentes(Base):
    def test_descubre_las_tres_fuentes_y_tolera_la_rota(self):
        rc, d = correr_json("fuentes")
        self.assertEqual(rc, 0)
        ids = {f["id"] for f in d["fuentes"]}
        self.assertEqual(ids, {"falsa", "multi_a", "multi_b"})
        self.assertEqual([e["fichero"] for e in d["errores"]], ["rota.py"])
        self.assertIn("ImportError", d["errores"][0]["error"])

    def test_estado_de_clave_y_filtro_de_pais(self):
        _, d = correr_json("fuentes")
        b = next(f for f in d["fuentes"] if f["id"] == "multi_b")
        self.assertEqual(b["faltan"], ["CZ_CLAVE_INEXISTENTE_XYZ"])
        self.assertFalse(b["disponible"])
        _, d = correr_json("fuentes", "--pais", "PT")
        self.assertEqual({f["id"] for f in d["fuentes"]}, {"multi_a", "multi_b"})
        _, d = correr_json("fuentes", "--pais", "es")
        self.assertEqual({f["id"] for f in d["fuentes"]}, {"falsa", "multi_a"})

    def test_salida_para_humanos(self):
        rc, out, _ = correr("fuentes")
        self.assertEqual(rc, 0)
        self.assertIn("falsa", out)
        self.assertIn("falta clave: CZ_CLAVE_INEXISTENTE_XYZ", out)
        self.assertIn("No se pudo cargar rota.py", out)

    def test_sin_carpeta_de_fuentes(self):
        with mock.patch.dict(os.environ, {"CAZALEADS_FUENTES_EXTRA": str(self.scripts / "no_existe")}):
            with mock.patch.object(comun, "raiz_skill", return_value=self.scripts):
                rc, out, _ = correr("fuentes")
        self.assertEqual(rc, 0)
        self.assertIn("No hay fuentes", out)


class TestCategorias(Base):
    def test_termino_que_casa(self):
        rc, out, _ = correr("categorias", "--fuente", "falsa", "dentista")
        self.assertEqual(rc, 0)
        self.assertIn("dentist", out)
        self.assertIn("Dentistas", out)
        rc, d = correr_json("categorias", "--fuente", "falsa", "dentista")
        self.assertEqual(d["categorias"][0]["clave"], "dentist")

    def test_sin_coincidencias_y_sin_taxonomia(self):
        rc, out, _ = correr("categorias", "--fuente", "falsa", "zzz")
        self.assertEqual(rc, 0)
        self.assertIn("no casa", out)
        rc, d = correr_json("categorias", "--fuente", "multi_a", "algo")
        self.assertEqual((rc, d["categorias"]), (0, []))

    def test_fuente_desconocida_es_uso_incorrecto(self):
        rc, d = correr_json("categorias", "--fuente", "nada", "x")
        self.assertEqual(rc, 1)
        self.assertIn("No conozco la fuente", d["error"])


class TestBuscar(Base):
    def test_buscar_guarda_crudo_y_da_cobertura(self):
        rc, d = correr_json("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--cat", "dentist")
        self.assertEqual(rc, 0)
        self.assertEqual(d["n"], 6)
        self.assertEqual(d["descartados"], 1)
        self.assertEqual(d["cobertura"]["telefono"], {"n": 3, "pct": 50})
        self.assertEqual(d["cobertura"]["web"], {"n": 2, "pct": 33})
        self.assertEqual(d["cobertura"]["email"], {"n": 1, "pct": 17})
        self.assertEqual(d["cobertura"]["direccion"]["pct"], 100)
        self.assertEqual(d["zona"], "Zaragoza")
        fichero = pathlib.Path(d["fichero"])
        self.assertEqual(fichero.parent, self.leads / "crudo")
        self.assertRegex(fichero.name, r"^falsa-\d{8}-\d{6}\.jsonl$")
        filas = comun.leer_jsonl(fichero)
        self.assertEqual(len(filas), 6)
        self.assertEqual(filas[0]["licencia"], "CC0")                       # rellenada desde META
        self.assertEqual(filas[0]["atribucion"], "datos inventados para tests")
        self.assertTrue(all(f["fecha_captura"] and f["fuente"] == "falsa" for f in filas))

    def test_anota_el_intento(self):
        correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        i = [x for x in self.intentos() if x["etapa"] == "buscar"]
        self.assertEqual(len(i), 1)
        self.assertEqual((i[0]["fuente"], i[0]["resultado"], i[0]["n"]), ("falsa", "hit", 6))

    def test_salida_humana(self):
        rc, out, _ = correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        self.assertEqual(rc, 0)
        self.assertIn("6 negocios guardados", out)
        self.assertIn("con teléfono 50 %", out)
        self.assertIn("con web 33 %", out)
        self.assertIn("con email 17 %", out)
        self.assertIn("Atribución obligatoria", out)

    def test_consulta_que_recibe_la_fuente(self):
        rc, _, _ = correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--cat", "dentist,bakery", "otra",
                          "--radio", "3", "--limite", "4", "--texto", "clínica", "--desde", "2026-01-01",
                          "--provincia", "Zaragoza", "--cp", "50001", "--extra", "modo=rapido", "--sabor", "dulce")
        self.assertEqual(rc, 0)
        c = self.ultima_consulta_falsa()
        self.assertEqual(c["zona"]["nombre"], "Zaragoza")
        self.assertEqual((c["lat"], c["lon"], c["radio_km"]), (ZARAGOZA["lat"], ZARAGOZA["lon"], 3.0))
        self.assertEqual(c["categorias"], ["dentist", "bakery", "otra"])
        self.assertEqual(c["limite"], 4)
        self.assertEqual((c["texto"], c["desde"], c["provincia"], c["cp"]), ("clínica", "2026-01-01", "Zaragoza", "50001"))
        self.assertEqual(c["pais"], "ES")
        self.assertEqual({k: c["extra"][k] for k in ("sabor", "modo")}, {"sabor": "dulce", "modo": "rapido"})
        self.zona.assert_called_with("Zaragoza", None)

    def test_pais_se_pasa_a_la_zona(self):
        correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--pais", "ES")
        self.zona.assert_called_with("Zaragoza", "ES")

    def test_limite(self):
        rc, d = correr_json("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--limite", "3")
        self.assertEqual(d["n"], 3)
        self.assertEqual(len(comun.leer_jsonl(d["fichero"])), 3)

    def test_sin_zona_con_lat_lon_y_bbox(self):
        rc, d = correr_json("buscar", "--fuente", "falsa", "--lat", "41.65", "--lon", "-0.88", "--radio", "2")
        self.assertEqual(rc, 0)
        self.zona.assert_not_called()
        c = self.ultima_consulta_falsa()
        self.assertNotIn("zona", c)
        self.assertEqual(c["radio_km"], 2.0)
        rc, _ = correr_json("buscar", "--fuente", "falsa", "--bbox", "41.4,-1.1,41.9,-0.6")
        self.assertEqual(self.ultima_consulta_falsa()["bbox"], [41.4, -1.1, 41.9, -0.6])

    def test_zona_que_no_se_resuelve(self):
        self.zona.return_value = None
        rc, d = correr_json("buscar", "--fuente", "falsa", "--zona", "Narnia")
        self.assertEqual(rc, 2)
        self.assertIn("No pude resolver la zona", d["error"])
        self.assertFalse((self.leads / "crudo").exists() and list((self.leads / "crudo").iterdir()))

    def test_usos_incorrectos_devuelven_1(self):
        casos = [
            ("buscar", "--fuente", "nada", "--zona", "Z"),
            ("buscar", "--fuente", "falsa"),
            ("buscar", "--fuente", "falsa", "--zona", "Z", "--desde", "ayer"),
            ("buscar", "--fuente", "falsa", "--zona", "Z", "--extra", "sinigual"),
            ("buscar", "--fuente", "falsa", "--radio", "3", "--texto", "x"),
            ("buscar", "--fuente", "falsa", "--bbox", "1,2,3"),
            ("buscar", "--zona", "Z"),                       # falta --fuente: lo para argparse
            ("buscar", "--fuente", "falsa", "--zona", "Z", "--limite", "mucho"),
        ]
        for c in casos:
            rc, _, _ = correr(*c)
            self.assertEqual(rc, 1, c)

    def test_sin_orden_muestra_ayuda_y_devuelve_1(self):
        rc, out, _ = correr()
        self.assertEqual(rc, 1)
        self.assertIn("buscar", out)

    def test_fuente_que_falla_antes_de_dar_nada(self):
        rc, d = correr_json("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "explota=antes")
        self.assertEqual(rc, 2)
        self.assertEqual(d["n"], 0)
        self.assertIn("fallo de la fuente de mentira", d["error"])
        self.assertIsNone(d["fichero"])
        self.assertEqual([x["resultado"] for x in self.intentos() if x["etapa"] == "buscar"], ["error"])

    def test_fuente_que_se_cae_a_mitad_conserva_lo_leido(self):
        rc, d = correr_json("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "explota=despues")
        self.assertEqual(rc, 0)
        self.assertEqual(d["n"], 6)
        self.assertIn("se cae a mitad", d["error"])
        self.assertTrue(pathlib.Path(d["fichero"]).exists())
        rc, out, _ = correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "explota=despues")
        self.assertIn("falló a medias", out)

    def test_fallo_anotado_sin_registros_no_es_un_vacio(self):
        rc, out, _ = correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "anota=error")
        self.assertEqual(rc, 2)
        self.assertIn("falsa falló: ningún servidor respondió (de mentira). No es que no haya negocios: "
                      "vuelve a intentarlo en unos minutos o usa otra fuente", out)
        self.assertNotIn("no devolvió ningún negocio", out)
        rc, d = correr_json("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "anota=error")
        self.assertEqual(rc, 2)
        self.assertIs(d["ok"], False)
        self.assertIs(d["fallo"], True)
        self.assertIn("ningún servidor respondió", d["motivo"])
        self.assertFalse(any(x["resultado"] == "miss" for x in self.intentos()))
        self.assertEqual(self.intentos()[-1]["resultado"], "error")
        self.assertFalse((self.leads / "busquedas.json").exists())

    def test_fallo_parcial_guarda_avisa_y_no_apunta_al_vigia(self):
        rc, out, _ = correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "anota=parcial")
        self.assertEqual(rc, 0)
        self.assertIn("resultado parcial: la página 2 no respondió (de mentira)", out)
        self.assertIn("6 negocios guardados", out)
        self.assertFalse((self.leads / "busquedas.json").exists())
        rc, d = correr_json("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "anota=parcial")
        self.assertEqual((rc, d["n"], d["parcial"]), (0, 6, True))
        # sin fallo, la búsqueda sí se apunta para el vigía
        correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        self.assertTrue((self.leads / "busquedas.json").exists())

    def test_un_fallo_anterior_no_contamina_la_busqueda_siguiente(self):
        comun.anotar_intento("buscar", "falsa", "error", "de antes")
        rc, d = correr_json("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        self.assertEqual((rc, d["n"], d["parcial"]), (0, 6, False))

    def test_fuente_que_pide_clave(self):
        rc, d = correr_json("buscar", "--fuente", "multi_b", "--texto", "x")
        self.assertEqual(rc, 2)
        self.assertIn("CZ_CLAVE_INEXISTENTE_XYZ", d["error"])
        i = self.intentos()[-1]
        self.assertEqual((i["etapa"], i["fuente"], i["resultado"]), ("buscar", "multi_b", "sin_clave"))
        with mock.patch.dict(os.environ, {"CZ_CLAVE_INEXISTENTE_XYZ": "x"}):
            rc, d = correr_json("buscar", "--fuente", "multi_b", "--texto", "x")
        self.assertEqual((rc, d["n"]), (0, 1))

    def test_fuente_con_diccionario_FUENTES(self):
        rc, d = correr_json("buscar", "--fuente", "multi_a", "--texto", "x")
        self.assertEqual(rc, 0)
        fila = comun.leer_jsonl(d["fichero"])[0]
        self.assertEqual((fila["nombre"], fila["fuente"]), ("Alfa", "multi_a"))
        self.assertEqual(d["cobertura"]["web"]["pct"], 100)

    def test_registrar_de_la_fuente_anade_argumentos_a_buscar(self):
        rc, out, _ = correr("buscar", "--help")
        self.assertEqual(rc, 0)
        self.assertIn("--sabor", out)
        self.assertIn("opciones de la fuente falsa", out)


class TestMercado(Base):
    def test_cuenta_sin_guardar(self):
        rc, d = correr_json("mercado", "--fuente", "falsa", "--zona", "Zaragoza", "--cat", "dentist")
        self.assertEqual(rc, 0)
        self.assertEqual(d["n"], 6)
        self.assertFalse(d["alcanza_el_limite"])
        self.assertEqual(d["categorias"], {"dentist": 6})
        self.assertFalse((self.leads / "crudo").exists() and list((self.leads / "crudo").iterdir()))
        self.assertEqual([x["etapa"] for x in self.intentos()], ["mercado"])

    def test_aviso_de_limite(self):
        rc, out, _ = correr("mercado", "--fuente", "falsa", "--zona", "Zaragoza", "--limite", "2")
        self.assertIn("al menos 2", out)
        self.assertIn("sube --limite", out)

    def test_mercado_distingue_fallo_de_vacio(self):
        rc, out, _ = correr("mercado", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "anota=error")
        self.assertEqual(rc, 2)
        self.assertIn("falsa falló:", out)
        rc, d = correr_json("mercado", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "anota=error")
        self.assertEqual((rc, d["ok"], d["fallo"]), (2, False, True))
        rc, out, _ = correr("mercado", "--fuente", "falsa", "--zona", "Zaragoza", "--extra", "anota=parcial")
        self.assertEqual(rc, 0)
        self.assertIn("resultado parcial:", out)

    def test_errores(self):
        self.assertEqual(correr("mercado", "--fuente", "nada", "--zona", "Z")[0], 1)
        rc, d = correr_json("mercado", "--fuente", "falsa", "--zona", "Z", "--extra", "explota=antes")
        self.assertEqual(rc, 2)


class TestEstado(Base):
    def test_carpeta_vacia(self):
        rc, d = correr_json("estado")
        self.assertEqual(rc, 0)
        self.assertEqual(d["fichas"], 0)
        self.assertFalse(d["etapas"]["buscar"])
        self.assertIn("cz buscar", d["siguiente"])
        self.assertTrue(all(m["estado"] == "falta" for m in d["modulos"].values()))
        self.assertEqual(set(d["modulos"]), set(cz.MODULOS))
        rc, out, _ = correr("estado")
        self.assertIn("todavía no instalado", out)
        self.assertIn("Siguiente paso", out)

    def test_tras_buscar_y_con_fichas(self):
        correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        _, d = correr_json("estado")
        self.assertEqual(d["crudo"]["falsa"]["registros"], 6)
        self.assertTrue(d["etapas"]["buscar"])
        self.assertEqual(d["siguiente"], "cz fusionar")
        fichas = []
        for i in range(4):
            f = comun.ficha_nueva("N%d" % i)
            if i < 2:
                f["telefono"] = "+3497600000%d" % i
            if i == 0:
                f["email"] = "a@b.es"
                f["email_estado"] = "probable"
            fichas.append(f)
        comun.guardar_fichas(fichas)
        _, d = correr_json("estado")
        self.assertEqual(d["fichas"], 4)
        self.assertEqual(d["cobertura"]["telefono"], {"n": 2, "pct": 50})
        self.assertEqual(d["cobertura"]["email"], {"n": 1, "pct": 25})
        self.assertTrue(d["etapas"]["fusionar"] and d["etapas"]["verificar"])
        self.assertFalse(d["etapas"]["web"])
        self.assertEqual(d["siguiente"], "cz web")
        rc, out, _ = correr("estado")
        self.assertIn("Fichas: 4", out)
        self.assertIn("Etapas que faltan", out)

    def test_pipeline_y_negocio(self):
        comun.escribir_csv(comun.ruta("pipeline.csv"), [{"id": "1"}, {"id": "2"}], ["id"])
        comun.ruta("negocio.md").write_text('```json\n{"nombre": "X"}\n```', encoding="utf-8")
        _, d = correr_json("estado")
        self.assertEqual(d["pipeline"], 2)
        self.assertTrue(d["negocio_md"])

    def test_lista_las_fuentes_que_no_cargan(self):
        _, d = correr_json("estado")
        self.assertEqual([e["fichero"] for e in d["fuentes"]["con_error"]], ["rota.py"])
        self.assertIn("falsa", d["fuentes"]["cargadas"])


class TestModulos(Base):
    def escribir(self, nombre, codigo):
        (self.scripts / (nombre + ".py")).write_text(textwrap.dedent(codigo), encoding="utf-8")
        importlib.invalidate_caches()

    def setUp(self):
        super().setUp()
        # sys.path sin la carpeta real de scripts/ (comun y cz ya están importados): solo ve los módulos de mentira.
        reales = str(RAIZ / "scripts")
        ruta = [str(self.scripts)] + [x for x in sys.path if x != reales]
        # Las fuentes de mentira se importan con sys.path.insert(0, scripts/) (así se importa comun): sin ellas
        # aquí, para que ese insert no tape los módulos de mentira.
        env = mock.patch.dict(os.environ, {"CAZALEADS_FUENTES_EXTRA": ""})
        env.start()
        self.addCleanup(env.stop)
        sp = mock.patch.object(sys, "path", ruta)
        sp.start()
        self.addCleanup(sp.stop)
        self.addCleanup(lambda: [sys.modules.pop(m, None) for m in cz.MODULOS])
        for m in cz.MODULOS:
            sys.modules.pop(m, None)

    def montar(self):
        self.escribir("web", """
            def registrar(sub):
                p = sub.add_parser("web", help="x")
                p.add_argument("--top", type=int, default=5)
                p.set_defaults(func=lambda a: 7 if a.top == 5 else 0)
        """)
        self.escribir("fusionar", "raise ImportError('falta una pieza')\n")
        self.escribir("pipeline", "X = 1\n")
        self.escribir("canal", """
            def registrar(sub):
                sub.add_parser("canal", help="x")
                raise RuntimeError("se rompe a mitad")
        """)
        self.escribir("geo", """
            def registrar(sub):
                p = sub.add_parser("geo", help="x")
                p.add_argument("--json", action="store_true")
                p.set_defaults(func=lambda a: (_ for _ in ()).throw(ValueError("boom")))
        """)
        self.escribir("check", """
            def registrar(sub):
                p = sub.add_parser("estado", help="intenta pisar una orden de cz")
                p.set_defaults(func=lambda a: 99)
        """)

    def test_carga_los_que_hay_y_tolera_los_rotos(self):
        self.montar()
        rc, d = correr_json("estado")
        self.assertEqual(rc, 0, "«estado» sigue siendo de cz y no la pisa un módulo")
        m = d["modulos"]
        self.assertEqual(m["web"]["estado"], "cargado")
        self.assertEqual(m["geo"]["estado"], "cargado")
        self.assertEqual(m["fusionar"]["estado"], "error")
        self.assertIn("falta una pieza", m["fusionar"]["error"])
        self.assertEqual(m["pipeline"]["estado"], "error")
        self.assertIn("registrar", m["pipeline"]["error"])
        self.assertEqual(m["canal"]["estado"], "error")
        self.assertIn("se rompe a mitad", m["canal"]["error"])
        self.assertEqual(m["puntuar"]["estado"], "falta")
        rc, out, _ = correr("estado")
        self.assertIn("NO carga: ImportError: falta una pieza", out)

    def test_el_modulo_que_carga_funciona_y_recibe_json(self):
        self.montar()
        self.assertEqual(correr("web")[0], 7)
        rc, out, _ = correr("web", "--top", "3", "--json")
        self.assertEqual(rc, 0)

    def test_orden_de_modulo_que_falla_o_falta(self):
        self.montar()
        rc, out, _ = correr("fusionar")
        self.assertEqual(rc, 1)
        self.assertIn("no carga", out)
        self.assertIn("falta una pieza", out)
        rc, out, _ = correr("canal")
        self.assertEqual(rc, 1)
        rc, out, _ = correr("puntuar")
        self.assertEqual(rc, 1)
        self.assertIn("falta el módulo puntuar.py", out)
        rc, out, _ = correr("llamadas")
        self.assertIn("salidas.py", out)

    def test_excepcion_en_una_orden_devuelve_2_y_no_hunde_cz(self):
        self.montar()
        rc, out, _ = correr("geo")
        self.assertEqual(rc, 2)
        self.assertIn("Algo falló en «geo»", out)
        self.assertIn("boom", out)
        rc, d = correr_json("geo")
        self.assertEqual((rc, d["ok"]), (2, False))

    def test_help_lista_las_ordenes_cargadas(self):
        self.montar()
        rc, out, _ = correr("--help")
        self.assertEqual(rc, 0)
        for orden in ("fuentes", "categorias", "mercado", "buscar", "estado", "web", "geo"):
            self.assertIn(orden, out)
        self.assertNotRegex(out, r"(?m)^    canal ")


class TestSalida(Base):
    def test_todas_las_ordenes_propias_aceptan_json(self):
        for orden in (["fuentes"], ["estado"], ["categorias", "--fuente", "falsa", "x"],
                      ["buscar", "--fuente", "falsa", "--zona", "Z"], ["mercado", "--fuente", "falsa", "--zona", "Z"]):
            rc, out, _ = correr(*orden, "--json")
            self.assertEqual(rc, 0, orden)
            json.loads(out)     # un único JSON por stdout (si hubiera dos, esto fallaría)

    def test_los_errores_tambien_salen_en_json(self):
        rc, out, _ = correr("buscar", "--fuente", "nada", "--zona", "Z", "--json")
        self.assertEqual(rc, 1)
        self.assertFalse(json.loads(out)["ok"])

    def test_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cz.main(["--version"])
        self.assertEqual(rc, 0)
        self.assertIn(comun.VERSION, out.getvalue())


class TestApuntarParaVigia(Base):
    def busquedas(self):
        p = comun.ruta("busquedas.json")
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

    def test_buscar_apunta_sin_duplicar_y_mercado_no(self):
        correr("mercado", "--fuente", "falsa", "--zona", "Zaragoza")
        self.assertEqual(self.busquedas(), [])
        correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        b = self.busquedas()
        self.assertEqual(len(b), 1)
        self.assertEqual(b[0]["fuente"], "falsa")
        correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--cat", "dentist")
        self.assertEqual(len(self.busquedas()), 2)

    def test_si_vigia_no_carga_no_pasa_nada(self):
        with mock.patch.dict(sys.modules, {"vigia": None}):
            rc, _, _ = correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        self.assertEqual(rc, 0)
        self.assertEqual(self.busquedas(), [])


if __name__ == "__main__":
    unittest.main()
