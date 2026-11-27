"""Pruebas de fuentes/datos_abiertos.py, sin red.

Las respuestas de los portales están grabadas (recortadas y anonimizadas) en tests/datos/datos_abiertos/: las de
Socrata (Cataluña, Colombia, EE. UU.) son reales; las de los portales cuyo robots.txt veta la API o la descarga
(Castilla y León, Madrid, Barcelona, Irlanda, Valencia, Aragón, RII) tienen la estructura real con valores inventados.
La red se sustituye por un enrutador falso de comun.http_get que apunta las peticiones.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_datos_abiertos -v
"""
import contextlib
import copy
import importlib.util
import io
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

_spec = importlib.util.spec_from_file_location("datos_abiertos_mod", str(RAIZ / "fuentes" / "datos_abiertos.py"))
da = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(da)

DATOS = RAIZ / "tests" / "datos" / "datos_abiertos"


def cargar(nombre):
    with open(DATOS / nombre, "r", encoding="utf-8") as f:
        return json.load(f)


def leer(nombre):
    return (DATOS / nombre).read_bytes()


def respuesta(url, cuerpo, status=200, cabeceras=None, **kw):
    if isinstance(cuerpo, (dict, list)):
        cuerpo = json.dumps(cuerpo, ensure_ascii=False)
    datos = cuerpo if isinstance(cuerpo, bytes) else cuerpo.encode("utf-8")
    texto = "" if isinstance(cuerpo, bytes) else cuerpo
    return comun.Respuesta(ok=200 <= status < 300, status=status, texto=texto, datos=datos,
                           cabeceras=cabeceras or {}, url=url, **kw)


class Red:
    """Enrutador falso de comun.http_get: reglas (función(url, params) -> bool, función(url, params, kw) -> Respuesta)."""

    def __init__(self):
        self.reglas = []
        self.llamadas = []
        self.robots = {}          # host -> texto de robots.txt (por defecto 404: todo permitido)
        self.robots_caido = False

    def regla(self, cuando, responde):
        self.reglas.insert(0, (cuando, responde))        # la última regla añadida manda

    def sirve(self, fragmento, cuerpo, **kw):
        """Responde con un cuerpo fijo a cualquier URL que contenga el fragmento."""
        self.regla(lambda u, p: fragmento in u, lambda u, p, k: respuesta(u, cuerpo, **kw))

    def __call__(self, url, **kw):
        params = kw.get("params")
        self.llamadas.append({"url": url, "params": dict(params or {}), "kw": kw})
        if url.endswith("/robots.txt"):
            host = url.split("/")[2]
            if self.robots_caido:
                return respuesta(url, "caído", status=503)
            if host in self.robots:
                return respuesta(url, self.robots[host])
            return respuesta(url, "no encontrado", status=404)
        for cuando, responde in self.reglas:
            if cuando(url, params or {}):
                return responde(url, params or {}, kw)
        return respuesta(url, "sin regla en la prueba", status=404)

    def datos(self, fragmento=None):
        return [c for c in self.llamadas if not c["url"].endswith("/robots.txt")
                and (fragmento is None or fragmento in c["url"])]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": str(pathlib.Path(self.tmp.name) / "leads")})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop(da.ENV_CATALOGO_EXTRA, None)
        self.red = Red()
        p = mock.patch.object(comun, "http_get", self.red)
        p.start()
        self.addCleanup(p.stop)
        da._ROBOTS.clear()
        da._CATALOGO_CACHE.clear()
        self.addCleanup(da._ROBOTS.clear)
        self.intentos = []
        q = mock.patch.object(comun, "anotar_intento", lambda *a, **k: self.intentos.append(a))
        q.start()
        self.addCleanup(q.stop)

    def buscar(self, **consulta):
        return list(da.buscar(consulta))

    def conjunto(self, cid, **consulta):
        extra = dict(consulta.pop("extra", {}))
        extra["conjunto"] = cid
        return self.buscar(extra=extra, **consulta)

    def motivos(self, resultado=None):
        return [i[3] for i in self.intentos if resultado is None or i[2] == resultado]

    def resultados(self):
        return [i[2] for i in self.intentos]


# ---------------------------------------------------------------------------
class TestUtilidades(unittest.TestCase):
    def test_utm_plaza_mayor(self):
        lat, lon = da.utm_a_latlon(440044.59, 4474063.53, 30)
        self.assertAlmostEqual(lat, 40.4155, delta=0.002)     # Plaza Mayor de Madrid
        self.assertAlmostEqual(lon, -3.7074, delta=0.002)

    def test_utm_otro_huso_y_hemisferio(self):
        lat, lon = da.utm_a_latlon(500000, 0, 30)
        self.assertAlmostEqual(lat, 0, places=4)
        self.assertAlmostEqual(lon, -3.0, places=4)

    def test_limpiar_vacios_falsos(self):
        for v in (None, "", " ", "-", "0", "None", "none", "No se consiente la publicación", "NO REPORTA", "N/A", [], {}):
            self.assertEqual(da._limpiar(v), "", repr(v))
        self.assertEqual(da._limpiar(655960860), "655960860")
        self.assertEqual(da._limpiar(655960860.0), "655960860")
        self.assertEqual(da._limpiar("  CALLE   MAYOR\t4 "), "CALLE MAYOR 4")
        self.assertEqual(da._limpiar("Teléfono 0"), "Teléfono 0")

    def test_clasificar_documento(self):
        self.assertEqual(da.clasificar_documento("NIF:B31936859"), ("sociedad", "B31936859"))
        self.assertEqual(da.clasificar_documento("A00000000"), ("sociedad", "A00000000"))
        self.assertEqual(da.clasificar_documento("12345678Z")[0], "persona")
        self.assertEqual(da.clasificar_documento("X1234567L")[0], "persona")
        self.assertEqual(da.clasificar_documento("K1234567L")[0], "persona")
        self.assertEqual(da.clasificar_documento("OTRO:PT504463667"), ("", ""))
        self.assertEqual(da.clasificar_documento(""), ("", ""))
        self.assertEqual(da.clasificar_documento("NIF:B1233501"), ("", ""))

    def test_fecha_iso(self):
        self.assertEqual(da._fecha_iso("2026-11-22T02:12:11.000Z"), "2026-11-22")
        self.assertEqual(da._fecha_iso("21/11/2026"), "2026-11-21")
        self.assertEqual(da._fecha_iso("20250328"), "2025-03-28")
        self.assertEqual(da._fecha_iso("NO APLICA"), "")

    def test_like_tolerante_cubre_tildes_y_enye(self):
        self.assertEqual(da._like_tolerante("Medellin"), "M_D_LL__")
        self.assertEqual(da._like_tolerante("Medellín"), "M_D_LL__")
        self.assertEqual(da._like_tolerante("Peñafiel"), "P___F__L")
        self.assertEqual(da._like_tolerante("Penafiel"), "P___F__L")

    def test_ccaa(self):
        self.assertEqual(da.ccaa_canonica("Girona"), "Cataluña")
        self.assertEqual(da.ccaa_canonica("Segovia"), "Castilla y León")
        self.assertEqual(da.ccaa_canonica("Comunidad de Madrid"), "Madrid")
        self.assertEqual(da.ccaa_canonica("Catalunya"), "Cataluña")
        self.assertEqual(da.ccaa_canonica("Valencia"), "Comunitat Valenciana")
        self.assertEqual(da.ccaa_canonica("Narnia"), "")

    def test_radio_a_bbox(self):
        s, o, n, e = da._radio_a_bbox(41.98, 2.82, 1.0)
        self.assertLess(s, 41.98 < n and 41.98)
        self.assertAlmostEqual(n - 41.98, 1 / 110.574, places=4)
        self.assertGreater(e - 2.82, 1 / 111.32)      # un grado de longitud mide menos que uno de latitud

    def test_persona_apellidos_no_confunde_sociedades(self):
        f = da._parece_nombre_apellidos
        self.assertTrue(f("ABELLÓ AIXALÀ, JORDI"))
        self.assertFalse(f("ARTEMISA GRUP 1997, S.L."))
        self.assertFalse(f("DENTAL MURTRA, SL"))
        self.assertFalse(f("ACEITES ESCODA, CB"))
        self.assertIsNone(f("SIN COMA"))


# ---------------------------------------------------------------------------
class TestCatalogo(Base):
    def test_todas_las_entradas_son_validas(self):
        cat = da.cargar_catalogo()
        self.assertGreaterEqual(len(cat), 18)
        self.assertEqual(da.ERRORES_CATALOGO, [])
        ids = [e["id"] for e in cat]
        self.assertEqual(len(ids), len(set(ids)))
        for e in cat:
            self.assertEqual(da.validar_entrada(e), [], e["id"])
            self.assertTrue(e.get("licencia"), e["id"])
            self.assertTrue(e.get("atribucion"), e["id"])
            self.assertEqual((e.get("prueba") or {}).get("fecha"), "2026-11-22", e["id"])
            self.assertIn("mezcla_personas_fisicas", e, e["id"])
            self.assertTrue(e.get("robots"), e["id"])
            self.assertTrue(e.get("url"), e["id"])

    def test_cubre_lo_pedido(self):
        ids = {e["id"] for e in da.cargar_catalogo()}
        for esperado in ("cat-instaladores-industriales", "cyl-turismo", "cyl-establecimientos-comerciales",
                         "madrid-centros-educativos", "madrid-censo-locales", "bcn-censo-comercial",
                         "aragon-instaladores", "rii-instaladores-gas", "us-ny-sociedades-activas",
                         "us-co-entidades", "us-or-registro-negocios", "co-reps-prestadores-salud",
                         "ie-cro-empresas"):
            self.assertIn(esperado, ids)
        tecnologias = {e["tecnologia"] for e in da.cargar_catalogo()}
        self.assertEqual(tecnologias, set(da.TECNOLOGIAS))

    def test_subsectores_bien_formados(self):
        for e in da.cargar_catalogo():
            for k, sub in (e.get("subsectores") or {}).items():
                self.assertTrue(sub.get("filtro"), (e["id"], k))
                for c in sub["filtro"]:
                    self.assertIn(c.get("op", "igual"), ("igual", "contiene", "empieza", "si"))
                    self.assertTrue(c.get("col"))

    def test_entrada_invalida_se_omite_y_se_avisa(self):
        extra = pathlib.Path(self.tmp.name) / "mio.json"
        extra.write_text(json.dumps({"conjuntos": [
            {"id": "Malo Con Mayusculas", "nombre": "x", "pais": "ES", "tecnologia": "socrata", "mapeo": {"nombre": "a"}},
            {"id": "sin-mapeo", "nombre": "x", "pais": "ES", "tecnologia": "socrata", "base": "https://x", "dataset": "abcd-1234"},
            {"id": "nuevo-ok", "nombre": "Nuevo", "pais": "ES", "ccaa": "Aragón", "tecnologia": "socrata", "base": "https://datos.ejemplo.test",
             "dataset": "abcd-1234", "mapeo": {"nombre": "nom"}, "sector": ["panaderia"]},
            {"id": "cyl-turismo", "nombre": "repetido", "pais": "ES", "tecnologia": "socrata", "base": "https://x",
             "dataset": "abcd-1234", "mapeo": {"nombre": "n"}}]}), encoding="utf-8")
        with mock.patch.dict(os.environ, {da.ENV_CATALOGO_EXTRA: str(extra)}):
            da._CATALOGO_CACHE.clear()
            cat = da.cargar_catalogo(recargar=True)
            ids = [e["id"] for e in cat]
            self.assertIn("nuevo-ok", ids)
            self.assertNotIn("sin-mapeo", ids)
            self.assertEqual(ids.count("cyl-turismo"), 1)
            self.assertEqual(len(da.ERRORES_CATALOGO), 3)
            self.assertTrue(any("id repetido" in m for m in da.ERRORES_CATALOGO))
            self.assertTrue(any(c["clave"] == "nuevo-ok" for c in da.categorias("panaderia")))

    def test_catalogo_ilegible_no_rompe(self):
        with mock.patch.object(da, "RUTA_CATALOGO", str(pathlib.Path(self.tmp.name) / "no-existe.json")):
            da._CATALOGO_CACHE.clear()
            self.assertEqual(da.cargar_catalogo(recargar=True), [])
            self.assertTrue(da.ERRORES_CATALOGO)
            self.assertEqual(self.buscar(extra={"conjunto": "x"}, limite=3), [])

    def test_catalogo_json_corrupto(self):
        malo = pathlib.Path(self.tmp.name) / "malo.json"
        malo.write_text("{esto no es json", encoding="utf-8")
        with mock.patch.object(da, "RUTA_CATALOGO", str(malo)):
            da._CATALOGO_CACHE.clear()
            self.assertEqual(da.cargar_catalogo(recargar=True), [])
            self.assertIn("no pude leer", da.ERRORES_CATALOGO[0])


class TestCategorias(Base):
    def claves(self, texto):
        return [c["clave"] for c in da.categorias(texto)]

    def test_dentista(self):
        c = self.claves("dentista")
        self.assertIn("cat-clinicas-dentales", c)
        self.assertIn("cyl-centros-sanitarios/dentales", c)
        self.assertIn("co-reps-prestadores-salud", c)

    def test_plurales_y_frases(self):
        self.assertIn("cat-clinicas-dentales", self.claves("clínicas dentales"))
        self.assertIn("cat-instaladores-industriales/gas", self.claves("instalador de gas"))
        self.assertIn("rii-instaladores-gas", self.claves("instaladores de gas"))
        self.assertIn("cyl-turismo/restaurantes", self.claves("restaurantes"))
        self.assertIn("cyl-establecimientos-comerciales/farmacias-opticas", self.claves("farmacia"))

    def test_sin_coincidencias(self):
        self.assertEqual(da.categorias("zzzz qqqq"), [])
        self.assertEqual(da.categorias(""), [])
        self.assertEqual(da.categorias("de la el"), [])

    def test_forma_de_la_respuesta(self):
        for c in da.categorias("dentista"):
            self.assertEqual(set(c), {"clave", "etiqueta", "n"})
        con_n = [c for c in da.categorias("dentista") if c["clave"] == "cat-clinicas-dentales"][0]
        self.assertEqual(con_n["n"], 3681)
        self.assertLessEqual(len(da.categorias("tienda comercio")), 25)

    def test_no_lanza_con_catalogo_roto(self):
        with mock.patch.object(da, "cargar_catalogo", side_effect=RuntimeError("roto")):
            self.assertEqual(da.categorias("dentista"), [])


# ---------------------------------------------------------------------------
class TestSocrata(Base):
    def setUp(self):
        super().setUp()
        self.red.sirve("analisi.transparenciacatalunya.cat/resource/qcrr-stew.json", cargar("socrata_qcrr_stew.json"))
        self.red.sirve("analisi.transparenciacatalunya.cat/resource/p28j-xe65.json", cargar("socrata_p28j_xe65.json"))
        self.red.sirve("analisi.transparenciacatalunya.cat/resource/8gmd-gz7i.json", cargar("socrata_8gmd_gz7i.json"))
        self.red.robots["analisi.transparenciacatalunya.cat"] = (DATOS / "robots_socrata_cat.txt").read_text("utf-8")

    def test_mapeo_instaladores(self):
        rs = self.conjunto("cat-instaladores-industriales", limite=10)
        self.assertEqual(len(rs), 4)
        r = rs[0]
        self.assertEqual(r["fuente"], "datos_abiertos")
        self.assertTrue(r["id_fuente"].startswith("cat-instaladores-industriales:RASIC-"))
        self.assertEqual(r["es_persona_fisica"], False)
        self.assertRegex(r["nif"], r"^[A-Z]\d{7}")
        self.assertEqual(r["ccaa"], "Cataluña")
        self.assertEqual(r["pais"], "ES")
        self.assertIn("gas", r["categoria_fuente"])
        self.assertEqual(r["metodo"], "api")
        self.assertIn("Terms of Use", r["licencia"])
        self.assertIn("Generalitat", r["atribucion"])
        self.assertTrue(r["url_fuente"].startswith("https://analisi.transparenciacatalunya.cat"))
        self.assertTrue(r["extra"]["contacto_publicado"])
        self.assertEqual(r["extra"]["conjunto"], "cat-instaladores-industriales")
        self.assertGreater(r["confianza_fuente"], 0)

    def test_telefono_se_junta_fijo_y_movil(self):
        rs = self.conjunto("cat-instaladores-industriales", limite=10)
        persona = [r for r in rs if r["nombre"] == "PERSONA EJEMPLO UNO"][0]
        fixture = [f for f in cargar("socrata_qcrr_stew.json") if f["titular"] == "PERSONA EJEMPLO UNO"][0]
        self.assertIn(fixture["telefon_mobil"], (persona["telefono_1"], persona.get("telefono_2")))
        con_dos = [r for r in rs if r.get("telefono_2")]
        for r in con_dos:
            self.assertNotEqual(r["telefono_1"], r["telefono_2"])

    def test_persona_fisica_marcada_sin_guardar_documento(self):
        rs = self.conjunto("cat-instaladores-industriales", limite=10)
        persona = [r for r in rs if r["nombre"] == "PERSONA EJEMPLO UNO"][0]
        self.assertTrue(persona["es_persona_fisica"])
        self.assertNotIn("nif", persona)
        self.assertNotIn("razon_social", persona)
        self.assertIn("aviso_persona_fisica", persona["extra"])
        self.assertNotIn("12345678Z", json.dumps(persona))

    def test_sin_personas_las_descarta(self):
        rs = self.conjunto("cat-instaladores-industriales", limite=10, extra={"sin_personas": "1"})
        self.assertEqual(len(rs), 3)
        self.assertFalse(any(r.get("es_persona_fisica") for r in rs))

    def test_vacio_falso_no_cuenta_como_contacto(self):
        rs = self.conjunto("cat-instaladores-industriales", limite=10)
        sin = [r for r in rs if r["nombre"] == "SIN CONTACTO EJEMPLO SA"][0]
        self.assertNotIn("telefono_1", sin)
        self.assertFalse(sin["extra"]["contacto_publicado"])

    def test_banderas_a_categoria(self):
        rs = self.conjunto("cat-instaladores-industriales", limite=10)
        r = [x for x in rs if x["nombre"].startswith("INSTELGA")][0]
        self.assertEqual(r["categoria_fuente"], "gas, baja tensión")
        self.assertEqual(r["extra"]["especialidades"], ["gas", "baja tensión"])

    def test_consulta_enviada_municipio_y_subsector(self):
        self.conjunto("cat-instaladores-industriales/gas", municipio="Girona", limite=10)
        p = self.red.datos("qcrr-stew")[0]["params"]
        self.assertEqual(p["$limit"], 10)
        self.assertEqual(p["$order"], ":id")
        w = p["$where"]
        self.assertIn("(estat_registre='Alta')", w)
        self.assertIn("upper(municipi) like upper('G_R___')", w)
        self.assertIn("gas = 'Sí'", w)
        self.assertNotIn("$q", p)

    def test_municipio_con_apostrofo_se_escapa(self):
        self.conjunto("cat-instaladores-industriales", municipio="L'Hospitalet", limite=5)
        w = self.red.datos("qcrr-stew")[0]["params"]["$where"]
        self.assertIn("L''H_SP_T_L_T", w)

    def test_filtro_cliente_municipio_exacto(self):
        # el servidor (simulado) devuelve filas de Girona y de otro sitio; el filtro del cliente deja solo Girona
        filas = cargar("socrata_qcrr_stew.json")
        filas[0]["municipi"] = "Gironella"
        self.red.sirve("qcrr-stew", filas)
        rs = self.conjunto("cat-instaladores-industriales", municipio="Girona", limite=10)
        self.assertEqual({r["municipio"] for r in rs}, {"Girona"})
        self.assertEqual(len(rs), 3)

    def test_cp_con_cero_inicial_y_sin_el(self):
        self.conjunto("cat-equipamientos", cp="08630", limite=5)
        self.assertIn("cpostal = '8630'", self.red.datos("8gmd")[0]["params"]["$where"])
        rs = self.conjunto("cat-equipamientos", limite=5)
        self.assertEqual(rs[0]["cp"], "08630")        # el portal da «8630»
        self.assertEqual(rs[0]["telefono_1"], "900000011")
        self.assertEqual(rs[0]["telefono_2"], "900000012")
        self.assertEqual(rs[0]["fecha_dato"], "2026-11-22")
        self.assertEqual(rs[0]["lat"], 41.515082)

    def test_cp_filtra_en_cliente_aunque_el_portal_no_lo_haga(self):
        rs = self.conjunto("cat-equipamientos", cp="08630", limite=5)
        self.assertEqual([r["municipio"] for r in rs], ["Abrera"])

    def test_bbox_usa_within_box_y_filtra_coordenadas(self):
        rs = self.conjunto("cat-industrias-agroalimentarias", bbox=[41.9, 2.7, 42.0, 2.9], limite=10)
        w = self.red.datos("p28j")[0]["params"]["$where"]
        self.assertIn("within_box(geocoded_column, 42.000000, 2.700000, 41.900000, 2.900000)", w)
        for r in rs:
            self.assertTrue(41.9 <= r["lat"] <= 42.0 and 2.7 <= r["lon"] <= 2.9)

    def test_radio_filtra_por_distancia(self):
        fila = [f for f in cargar("socrata_p28j_xe65.json") if f.get("latitud")][0]
        lat, lon = float(fila["latitud"]), float(fila["longitud"])
        rs = self.conjunto("cat-industrias-agroalimentarias", lat=lat, lon=lon, radio_km=0.3, limite=10)
        self.assertTrue(rs)
        for r in rs:
            self.assertLessEqual(comun.haversine_km(lat, lon, r["lat"], r["lon"]), 0.31)
        lejos = self.conjunto("cat-industrias-agroalimentarias", lat=lat + 1, lon=lon, radio_km=0.3, limite=10)
        self.assertEqual(lejos, [])

    def test_deduplica_misma_industria_con_varias_actividades(self):
        rs = self.conjunto("cat-industrias-agroalimentarias", limite=20)
        ids = [r["id_fuente"] for r in rs]
        self.assertEqual(len(ids), len(set(ids)))
        unicos = {f.get("n_m_riaac") for f in cargar("socrata_p28j_xe65.json")}
        self.assertEqual(len(rs), len(unicos))
        self.assertLess(len(rs), len(cargar("socrata_p28j_xe65.json")))

    def test_persona_por_apellidos_coma(self):
        rs = self.conjunto("cat-industrias-agroalimentarias", limite=20)
        p = [r for r in rs if r["nombre"].startswith("EJEMPLO APELLIDO")][0]
        self.assertTrue(p["es_persona_fisica"])
        otros = [r for r in rs if r["nombre"] != p["nombre"]]
        self.assertTrue(all(r.get("es_persona_fisica") is not True for r in otros))

    def test_q_va_como_dollar_q(self):
        self.red.sirve("data.ny.gov/resource/n9v6-gdp6.json", cargar("socrata_ny.json"))
        rs = self.conjunto("us-ny-sociedades-activas", pais="US", limite=5, extra={"q": "bakery"})
        self.assertEqual(self.red.datos("n9v6")[0]["params"]["$q"], "bakery")
        r = rs[0]
        self.assertNotIn("direccion", r)             # es la dirección del agente de proceso, no del local
        self.assertEqual(r["pais"], "US")
        self.assertIn("entity_type", json.dumps(cargar("socrata_ny.json")))
        self.assertTrue(r["categoria_fuente"])

    def test_colorado_y_oregon(self):
        self.red.sirve("data.colorado.gov/resource/4ykn-tg5h.json", cargar("socrata_co.json"))
        self.red.sirve("data.oregon.gov/resource/tckn-sxa6.json", cargar("socrata_or.json"))
        co = self.conjunto("us-co-entidades", pais="US", municipio="Denver", limite=5)
        self.assertEqual({r["municipio"] for r in co}, {"Denver"})
        self.assertIn("entitystatus='Good Standing'", self.red.datos("4ykn")[0]["params"]["$where"])
        self.assertTrue(co[0]["direccion"])
        orr = self.conjunto("us-or-registro-negocios", pais="US", limite=5)
        self.assertEqual(len(orr), 2)
        self.assertTrue(orr[0]["extra"]["ficha"].startswith("http"))

    def test_colombia_reps_municipio_sin_tilde_y_personas(self):
        self.red.sirve("datos.gov.co/resource/c36g-9fc2.json", cargar("socrata_reps.json"))
        rs = self.conjunto("co-reps-prestadores-salud", pais="CO", municipio="Medellin", limite=10)
        self.assertEqual(len(rs), 2)                              # LETICIA queda fuera en el cliente
        self.assertTrue(all(r["municipio"] == "MEDELLÍN" for r in rs))
        self.assertIn("upper(municipiosededesc) like upper('M_D_LL__')", self.red.datos("c36g")[0]["params"]["$where"])
        self.assertFalse(rs[0]["es_persona_fisica"])
        self.assertEqual(rs[0]["telefono_1"], "3207242")
        todos = self.conjunto("co-reps-prestadores-salud", pais="CO", limite=10)
        persona = [r for r in todos if r["nombre"] == "PERSONA EJEMPLO DOS"][0]
        self.assertTrue(persona["es_persona_fisica"])
        self.assertNotIn("razon_social", persona)
        self.assertNotIn("nif", persona)
        self.assertEqual(persona["licencia"], "CC BY-SA 4.0")

    def test_camara_ibague_quita_codigo_del_municipio(self):
        self.red.sirve("datos.gov.co/resource/e27n-di57.json", cargar("socrata_ibague.json"))
        rs = self.conjunto("co-camara-ibague-matriculados", pais="CO", municipio="Ibague", limite=5)
        self.assertEqual([r["municipio"] for r in rs], ["IBAGUE", "IBAGUE"])
        self.assertIn("upper(municipio_comercial) like upper('%_B_G__%')", self.red.datos("e27n")[0]["params"]["$where"])
        self.assertTrue(rs[0]["es_persona_fisica"])
        self.assertFalse(rs[1]["es_persona_fisica"])
        self.assertEqual(rs[0]["fecha_dato"], "2025-03-28")

    def test_paginacion_por_offset(self):
        base = cargar("socrata_qcrr_stew.json")[0]

        def pagina(u, p, k):
            off, tam = p["$offset"], p["$limit"]
            filas = []
            for i in range(off, off + tam):
                f = dict(base)
                f["n_mero_de_rasic"] = "RASIC-%06d" % i
                f["titular"] = "EMPRESA %d SL" % i
                filas.append(f)
            return respuesta(u, filas)
        self.red.regla(lambda u, p: "qcrr-stew" in u, pagina)
        rs = self.conjunto("cat-instaladores-industriales", limite=2500)
        self.assertEqual(len(rs), 2500)
        offs = [c["params"]["$offset"] for c in self.red.datos("qcrr")]
        self.assertEqual(offs, [0, 1000, 2000])

    def test_max_paginas_para_y_avisa(self):
        base = cargar("socrata_qcrr_stew.json")[0]

        def pagina(u, p, k):
            filas = []
            for i in range(p["$offset"], p["$offset"] + p["$limit"]):
                f = dict(base)
                f["n_mero_de_rasic"] = "R%d" % i
                filas.append(f)
            return respuesta(u, filas)
        self.red.regla(lambda u, p: "qcrr-stew" in u, pagina)
        rs = self.conjunto("cat-instaladores-industriales", limite=5000, extra={"max_paginas": "2"})
        self.assertEqual(len(rs), 2000)
        self.assertTrue(any("2 páginas" in m for m in self.motivos("no_aplica")))

    def test_pausa_y_robots_se_respetan(self):
        self.conjunto("cat-clinicas-dentales", limite=1)
        # La API se pide sin el robots de comun (lo comprueba la fuente con comodines) y con la pausa del portal
        for c in self.red.datos():
            self.assertFalse(c["kw"]["robots"])
            self.assertGreaterEqual(c["kw"]["pausa"], 1.0)


# ---------------------------------------------------------------------------
class TestOpendatasoftYRobots(Base):
    def setUp(self):
        super().setUp()
        base = "analisis.datosabiertos.jcyl.es/api/explore/v2.1/catalog/datasets/"
        self.red.sirve(base + "registro-de-turismo-de-castilla-y-leon/records", cargar("ods_cyl_turismo.json"))
        self.red.sirve(base + "establecimientos-comerciales/records", cargar("ods_cyl_comercial.json"))
        self.red.sirve(base + "registro-de-centros-sanitarios-de-castilla-y-leon/records", cargar("ods_cyl_sanitarios.json"))
        self.red.robots["analisis.datosabiertos.jcyl.es"] = (DATOS / "robots_jcyl.txt").read_text("utf-8")

    def test_por_defecto_se_respeta_el_robots_y_se_dice(self):
        rs = self.conjunto("cyl-turismo", provincia="Segovia", limite=5)
        self.assertEqual(rs, [])
        self.assertEqual(self.red.datos(), [])           # ni una petición a la API vetada
        m = self.motivos("no_aplica")
        self.assertTrue(any("robots.txt" in x and "ignorar_robots_api=1" in x for x in m), m)

    def test_con_la_opcion_expresa_se_usa_la_api(self):
        rs = self.conjunto("cyl-turismo", municipio="Segovia", limite=5, extra={"ignorar_robots_api": "1"})
        self.assertEqual(len(rs), 2)                      # San Cristóbal de Segovia queda fuera
        self.assertTrue(any("pese al robots.txt" in x for x in self.motivos("no_aplica")))
        self.assertFalse(self.red.datos()[0]["kw"]["robots"])

    def test_flag_booleana_de_la_cli(self):
        rs = self.conjunto("cyl-turismo", municipio="Segovia", limite=5, extra={"ignorar_robots_api": True})
        self.assertEqual(len(rs), 0 if not da._verdad(True) else 2)

    def test_mapeo_turismo(self):
        rs = self.conjunto("cyl-turismo", municipio="Segovia", limite=5, extra={"ignorar_robots_api": "1"})
        bar, rest = rs
        self.assertEqual(bar["nombre"], "BAR EJEMPLO UNO")
        self.assertEqual(bar["telefono_1"], "900000101")
        self.assertNotIn("telefono_2", bar)
        self.assertEqual(bar["email"], "contacto21@ejemplo.test")
        self.assertNotIn("web", bar)
        self.assertEqual(bar["categoria_fuente"], "Bares · Bar")
        self.assertEqual(bar["extra"]["plazas"], "25")
        self.assertEqual(rest["web"], "www.ejemplo-dos.test")
        self.assertEqual((rest["lat"], rest["lon"]), (40.95, -4.12))
        self.assertIsNone(bar["lat"])
        self.assertEqual(bar["licencia"], "CC BY 4.0 ES")

    def test_where_municipio_y_subsector(self):
        self.conjunto("cyl-turismo/restaurantes", municipio="Segovia", cp="40001", limite=5,
                      extra={"ignorar_robots_api": "1"})
        p = self.red.datos("turismo")[0]["params"]
        self.assertEqual(p["limit"], 5)
        self.assertEqual(p["offset"], 0)
        self.assertIn('search(municipio, "Segovia")', p["where"])
        self.assertIn('c_postal = "40001"', p["where"])
        self.assertIn('(establecimiento = "Restaurantes")', p["where"])

    def test_comerciales_telefono_o_movil_y_coordenadas_anidadas(self):
        rs = self.conjunto("cyl-establecimientos-comerciales/farmacias-opticas", municipio="Segovia", limite=5,
                           extra={"ignorar_robots_api": "1"})
        self.assertEqual(len(rs), 2)
        self.assertEqual(rs[0]["telefono_1"], "921000001")
        self.assertEqual(rs[1]["telefono_1"], "600000003")       # solo móvil
        self.assertEqual(rs[0]["lat"], 40.9503)
        self.assertEqual(rs[0]["lon"], -4.1205)
        self.assertNotIn("razon_social", rs[0])                  # «titular» (persona) no se copia
        self.assertNotIn("PERSONA EJEMPLO", json.dumps(rs))
        self.assertIn('sector_comercial like "FARMACIAS%"', self.red.datos("establecimientos")[0]["params"]["where"])
        self.assertEqual(rs[0]["fecha_dato"], "2025-10-16")

    def test_sanitarios_telefono_numerico_y_subsector_dental(self):
        rs = self.conjunto("cyl-centros-sanitarios/dentales", provincia="Segovia", limite=5,
                           extra={"ignorar_robots_api": "1"})
        self.assertEqual(rs[0]["telefono_1"], "900000201")
        self.assertEqual(rs[0]["lat"], 40.9410478)
        self.assertEqual(len(rs), 1)             # el centro de salud no es clínica dental: filtro del cliente
        self.assertNotIn("EJEMPLO, PERSONA", json.dumps(rs))
        self.assertIn('tipo_de_centro like "%CLINICAS DENTALES%"', self.red.datos("sanitarios")[0]["params"]["where"])

    def test_bbox_in_bbox(self):
        self.conjunto("cyl-centros-sanitarios", bbox=[40.9, -4.2, 41.0, -4.0], limite=5, extra={"ignorar_robots_api": "1"})
        self.assertIn("in_bbox(posicion, 40.900000, -4.200000, 41.000000, -4.000000)",
                      self.red.datos("sanitarios")[0]["params"]["where"])

    def test_paginacion_100_y_tope_de_10000(self):
        base = cargar("ods_cyl_turismo.json")["results"][0]

        def pagina(u, p, k):
            res = []
            for i in range(p["offset"], p["offset"] + p["limit"]):
                f = dict(base)
                f["n_registro"] = "40/%06d" % i
                res.append(f)
            return respuesta(u, {"total_count": 99999, "results": res})
        self.red.regla(lambda u, p: "registro-de-turismo" in u, pagina)
        rs = self.conjunto("cyl-turismo", limite=250, extra={"ignorar_robots_api": "1", "max_paginas": 100})
        self.assertEqual(len(rs), 250)
        self.assertEqual([c["params"]["offset"] for c in self.red.datos("turismo")], [0, 100, 200])
        self.assertEqual([c["params"]["limit"] for c in self.red.datos("turismo")], [100, 100, 50])
        # y nunca pasa de offset+limit = 10000
        self.red.llamadas.clear()
        self.conjunto("cyl-turismo", limite=20000, extra={"ignorar_robots_api": "1", "max_paginas": 500})
        ult = self.red.datos("turismo")[-1]["params"]
        self.assertLessEqual(ult["offset"] + ult["limit"], 10000)
        self.assertTrue(any("10.000" in m for m in self.motivos("no_aplica")))

    def test_robots_ilegible_no_se_pide_a_ciegas(self):
        self.red.robots_caido = True
        da._ROBOTS.clear()
        rs = self.conjunto("cyl-turismo", limite=5, extra={"ignorar_robots_api": "1"})
        self.assertEqual(rs, [])
        self.assertTrue(any("no pude leer el robots.txt" in m for m in self.motivos("no_aplica")))


class TestRobotsConComodines(unittest.TestCase):
    def permitido(self, robots, url):
        da._ROBOTS.clear()
        origen = da._origen(url)
        da._ROBOTS[origen] = da._parsear_robots(robots)
        return da._robots_info(url)

    def tearDown(self):
        da._ROBOTS.clear()

    def test_aragon_wildcard_final(self):
        txt = (DATOS / "robots_aragon.txt").read_text("utf-8")
        self.assertFalse(self.permitido(txt, "https://opendata.aragon.es/GA_OD_Core/preview?resource_id=328")[0])
        self.assertFalse(self.permitido(txt, "https://opendata.aragon.es/GA_OD_Core/download?x=1")[0])
        self.assertTrue(self.permitido(txt, "https://opendata.aragon.es/datos/catalogo/dataset/x")[0])
        self.assertEqual(self.permitido(txt, "https://opendata.aragon.es/x")[1], 10.0)

    def test_barcelona(self):
        txt = (DATOS / "robots_barcelona.txt").read_text("utf-8")
        self.assertFalse(self.permitido(txt, "https://opendata-ajuntament.barcelona.cat/data/api/3/action/package_search")[0])
        self.assertTrue(self.permitido(txt, "https://opendata-ajuntament.barcelona.cat/data/es/dataset/x")[0])

    def test_madrid_comunidad_disallow_todo(self):
        txt = (DATOS / "robots_madrid_comunidad.txt").read_text("utf-8")
        self.assertFalse(self.permitido(txt, "https://datos.comunidad.madrid/api/3/action/datastore_search?x=1")[0])

    def test_socrata_solo_veta_browse(self):
        txt = (DATOS / "robots_socrata_cat.txt").read_text("utf-8")
        self.assertTrue(self.permitido(txt, "https://analisi.transparenciacatalunya.cat/resource/qcrr-stew.json?$limit=1")[0])
        self.assertFalse(self.permitido(txt, "https://analisi.transparenciacatalunya.cat/browse?x=1&q=abc")[0])

    def test_allow_mas_especifico_gana_y_dolar(self):
        txt = "User-agent: *\nDisallow: /datos/\nAllow: /datos/abierto/\nDisallow: /*.pdf$\n"
        self.assertFalse(self.permitido(txt, "https://x.test/datos/cerrado")[0])
        self.assertTrue(self.permitido(txt, "https://x.test/datos/abierto/a")[0])
        self.assertFalse(self.permitido(txt, "https://x.test/a/b.pdf")[0])
        self.assertTrue(self.permitido(txt, "https://x.test/a/b.pdf?x=1")[0])

    def test_grupo_propio_manda_sobre_asterisco(self):
        txt = "User-agent: *\nDisallow: /\n\nUser-agent: cazaleads\nDisallow: /privado\n"
        self.assertTrue(self.permitido(txt, "https://x.test/publico")[0])
        self.assertFalse(self.permitido(txt, "https://x.test/privado/a")[0])

    def test_disallow_vacio_permite_todo_y_sin_reglas(self):
        self.assertTrue(self.permitido("User-agent: *\nDisallow:\n", "https://x.test/a")[0])
        self.assertTrue(self.permitido("", "https://x.test/a")[0])

    def test_comentarios_y_basura(self):
        txt = "# hola\nUser-agent: * # todos\nDisallow: /x # no\nlo que sea sin dos puntos\nCrawl-delay: abc\n"
        self.assertFalse(self.permitido(txt, "https://x.test/x/y")[0])
        self.assertTrue(self.permitido(txt, "https://x.test/z")[0])


# ---------------------------------------------------------------------------
class TestCKAN(Base):
    def setUp(self):
        super().setUp()
        self.red.sirve("datos.comunidad.madrid/api/3/action/datastore_search", cargar("ckan_madrid_educativos.json"))
        self.red.sirve("opendata-ajuntament.barcelona.cat/data/api/3/action/datastore_search", cargar("ckan_bcn.json"))
        self.red.sirve("opendata.cro.ie/api/3/action/datastore_search", cargar("ckan_cro.json"))
        self.red.sirve("dadesobertes.gva.es/api/3/action/datastore_search", cargar("ckan_gva_casas_rurales.json"))
        self.red.robots["datos.comunidad.madrid"] = (DATOS / "robots_madrid_comunidad.txt").read_text("utf-8")
        self.red.robots["opendata-ajuntament.barcelona.cat"] = (DATOS / "robots_barcelona.txt").read_text("utf-8")
        self.libre = {"ignorar_robots_api": "1"}

    def test_madrid_educativos_bloqueado_por_robots_por_defecto(self):
        self.assertEqual(self.conjunto("madrid-centros-educativos", limite=5), [])
        self.assertEqual(self.red.datos(), [])

    def test_madrid_educativos_mapeo(self):
        rs = self.conjunto("madrid-centros-educativos", municipio="Alcobendas", limite=10, extra=self.libre)
        self.assertEqual(len(rs), 2)                       # el de «Madrid» no pasa el filtro del cliente
        r = rs[0]
        self.assertEqual(r["nombre"], "LICEO EJEMPLO UNO")
        self.assertEqual(r["razon_social"], "TITULAR EJEMPLO, S.L.")
        self.assertEqual(r["nif"], "B00000001")
        self.assertEqual(r["direccion"], "CALLE del Camino Sur 10-12")
        self.assertEqual(r["cp"], "28109")
        self.assertEqual(r["telefono_1"], "910000001")
        self.assertNotIn("telefono_2", r)                  # los cuatro teléfonos son el mismo; el «0» es vacío
        self.assertEqual(r["email"], "contacto40@ejemplo.test")
        self.assertEqual(r["web"], "http://www.ejemplo1.test")
        self.assertFalse(r["es_persona_fisica"])
        self.assertEqual(r["ccaa"], "Madrid")
        self.assertIsNotNone(r["lat"])
        self.assertAlmostEqual(r["lat"], 40.54, delta=0.1)
        self.assertAlmostEqual(r["lon"], -3.64, delta=0.1)

    def test_madrid_educativos_consulta(self):
        self.conjunto("madrid-centros-educativos/privados", municipio="Alcobendas", cp="28109", limite=10, extra=self.libre)
        p = self.red.datos("datastore_search")[0]["params"]
        self.assertEqual(p["resource_id"], "28d60557-1d73-4281-ab08-6cfd3b2f5f83")
        self.assertEqual(json.loads(p["filters"]), {"SITUACIÓN": "ALTA", "CDPOSTAL": 28109, "TITULARIDAD": "PRIVADO"})
        self.assertEqual(json.loads(p["q"]), {"MUNICIPIO": "Alcobendas"})
        self.assertEqual(p["limit"], 10)
        self.assertEqual(self.red.datos()[0]["url"], "https://datos.comunidad.madrid/api/3/action/datastore_search")

    def test_madrid_educativos_persona_por_nif_de_titular(self):
        rs = self.conjunto("madrid-centros-educativos", limite=10, extra=self.libre)
        p = [r for r in rs if r["nombre"] == "ACADEMIA EJEMPLO TRES"][0]
        self.assertTrue(p["es_persona_fisica"])
        self.assertNotIn("nif", p)
        self.assertNotIn("razon_social", p)
        self.assertNotIn("PERSONA EJEMPLO CINCO", json.dumps(p))
        self.assertNotIn("12345678Z", json.dumps(p))

    def test_municipio_con_tilde_prueba_las_dos_escrituras(self):
        zona = {"nombre": "Alcalá de Henares", "lat": 40.48, "lon": -3.36, "bbox": [40.4, -3.5, 40.55, -3.3], "pais": "ES"}
        self.conjunto("madrid-centros-educativos", municipio="Alcala de Henares", zona=zona, limite=10, extra=self.libre)
        qs = [json.loads(c["params"]["q"])["MUNICIPIO"] for c in self.red.datos("datastore_search")]
        self.assertEqual(qs, ["Alcala de Henares", "Alcalá de Henares"])

    def test_zona_sin_nombre_de_municipio_cae_a_la_caja(self):
        zona = {"nombre": "Distrito Ejemplo", "lat": 41.397, "lon": 2.18, "bbox": [41.396, 2.18, 41.398, 2.185], "pais": "ES"}
        self.red.robots.pop("opendata-ajuntament.barcelona.cat")
        rs = self.conjunto("bcn-censo-comercial", zona=zona, limite=10, extra=self.libre)
        # primer intento: municipio=«Distrito Ejemplo» no cuadra con «Barcelona»; segundo: la caja de la zona
        self.assertEqual([r["nombre"] for r in rs], ["CLÍNICA EJEMPLO UNO"])

    def test_barcelona_filtros_fijos_subsector_y_municipio_fijo(self):
        self.red.robots.pop("opendata-ajuntament.barcelona.cat")
        rs = self.conjunto("bcn-censo-comercial/sanidad", municipio="Barcelona", limite=10)
        p = self.red.datos("datastore_search")[0]["params"]
        self.assertEqual(json.loads(p["filters"]), {"Nom_Principal_Activitat": "Actiu",
                                                    "Nom_Grup_Activitat": "Sanitat i assistència"})
        self.assertNotIn("q", p)
        self.assertEqual(len(rs), 3)
        r = rs[0]
        self.assertEqual(r["municipio"], "Barcelona")
        self.assertEqual(r["provincia"], "Barcelona")
        self.assertEqual(r["ccaa"], "Cataluña")
        self.assertEqual(r["direccion"], "AUSIÀS MARC 151")
        self.assertEqual(r["lat"], 41.397206821)
        self.assertEqual(r["categoria"], "Sanitat i assistència")
        self.assertEqual(r["fecha_dato"], "2021-10-18")
        self.assertFalse(r["extra"]["contacto_publicado"])
        self.assertEqual(r["extra"]["distrito"], "Eixample")

    def test_barcelona_otro_municipio_no_devuelve_nada(self):
        self.red.robots.pop("opendata-ajuntament.barcelona.cat")
        self.assertEqual(self.conjunto("bcn-censo-comercial", municipio="Girona", limite=10), [])

    def test_barcelona_caja_filtra_en_cliente(self):
        self.red.robots.pop("opendata-ajuntament.barcelona.cat")
        rs = self.conjunto("bcn-censo-comercial", bbox=[41.39, 2.16, 41.40, 2.19], limite=10)
        self.assertEqual({r["nombre"] for r in rs}, {"CLÍNICA EJEMPLO UNO", "CONSULTA EJEMPLO DOS"})

    def test_barcelona_robots_con_pausa_de_10_segundos(self):
        self.conjunto("bcn-censo-comercial", municipio="Barcelona", limite=3, extra=self.libre)
        self.assertEqual(self.red.datos()[0]["kw"]["pausa"], 10.0)

    def test_cro_texto_condado_y_estado(self):
        rs = self.conjunto("ie-cro-empresas", pais="IE", municipio="Carlow", limite=10, extra={"q": "bakery", "ignorar_robots_api": "1"})
        p = self.red.datos("datastore_search")[0]["params"]
        self.assertEqual(json.loads(p["filters"]), {"company_status_code": 1151})
        self.assertEqual(p["q"], "Carlow bakery")
        self.assertEqual([r["nombre"] for r in rs], ["EJEMPLO BAKERY LIMITED"])
        r = rs[0]
        self.assertEqual(r["cp"], "R93X000")
        self.assertEqual(r["direccion"], "UNIT 9, MAIN STREET, SANDHILLS SHOPPING CENTRE HACKETSTOWN ROAD CARLOW, CO. CARLOW,CARLOW")
        self.assertEqual(r["fecha_dato"], "2009-04-27")
        self.assertEqual(r["extra"]["numero_compania"], "470210")
        self.assertEqual(r["pais"], "IE")
        self.assertFalse(r["extra"]["contacto_publicado"])

    def test_cro_solo_con_texto_sin_municipio(self):
        rs = self.conjunto("ie-cro-empresas", pais="IE", limite=10, extra={"q": "bakery", "ignorar_robots_api": "1"})
        self.assertEqual(len(rs), 3)
        self.assertEqual(self.red.datos("datastore_search")[0]["params"]["q"], "bakery")

    def test_gva_provincia_con_barra_y_vacios_falsos(self):
        rs = self.conjunto("gva-casas-rurales", provincia="Alicante", limite=10, extra=self.libre)
        self.assertEqual([r["nombre"] for r in rs], ["CASA EJEMPLO DOS"])
        self.assertNotIn("telefono_1", rs[0])                 # «-»
        self.assertNotIn("web", rs[0])
        todos = self.conjunto("gva-casas-rurales", limite=10, extra=self.libre)
        self.assertNotIn("web", todos[0])                     # la cadena «None»
        self.assertEqual(todos[0]["telefono_1"], "900000301")
        self.assertEqual(json.loads(self.red.datos("datastore_search")[0]["params"]["filters"]), {"estado": "ACTIVO"})

    def test_ckan_error_de_la_api_se_anota(self):
        self.red.sirve("datastore_search", {"success": False, "error": {"message": "Not found"}})
        rs = self.conjunto("madrid-centros-educativos", limite=5, extra=self.libre)
        self.assertEqual(rs, [])
        self.assertTrue(any("Not found" in m for m in self.motivos("error")))

    def test_ckan_paginacion(self):
        base = cargar("ckan_madrid_educativos.json")["result"]["records"][0]

        def pagina(u, p, k):
            res = []
            for i in range(p["offset"], p["offset"] + p["limit"]):
                f = dict(base)
                f["_id"] = i + 1
                f["CODIGO"] = 28000000 + i
                res.append(f)
            return respuesta(u, ckan_resp(res))

        def ckan_resp(res):
            return {"success": True, "result": {"records": res, "total": 5000}}
        self.red.regla(lambda u, p: "datastore_search" in u, pagina)
        rs = self.conjunto("madrid-centros-educativos", limite=1500, extra=self.libre)
        self.assertEqual(len(rs), 1500)
        self.assertEqual([c["params"]["offset"] for c in self.red.datos()], [0, 1000])


# ---------------------------------------------------------------------------
class TestFicheros(Base):
    def setUp(self):
        super().setUp()
        self.url_rii = [e for e in da.cargar_catalogo() if e["id"] == "rii-instaladores-gas"][0]["url"]
        self.xlsx = leer("rii_gas_muestra.xlsx")
        self.red.regla(lambda u, p: u == self.url_rii, lambda u, p, k: respuesta(u, self.xlsx))

    def test_leer_xlsx_cadenas_en_linea_y_cabeceras_con_tabuladores(self):
        filas = list(da.leer_xlsx(self.xlsx))
        self.assertEqual(len(filas), 6)
        self.assertEqual(set(filas[0]), {"Titular/Razón social", "Documento", "Categoría", "Teléfono", "Correo electrónico",
                                         "CCAA", "Código postal", "Dirección", "Municipio", "Provincia", "País"})
        self.assertEqual(filas[2]["Documento"], "")          # celda ausente

    def test_leer_xlsx_con_sharedstrings(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       '<si><t>nombre</t></si><si><t>ciudad</t></si><si><t>ACME SL</t></si><si><r><t>Gi</t></r><r><t>rona</t></r></si></sst>')
            z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
                       '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1"><v>x</v></c></row>'
                       '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2" t="s"><v>3</v></c><c r="D2"><v>7</v></c></row>'
                       '<row r="3"><c r="A3" t="inlineStr"><is><t>otra</t></is></c></row></sheetData></worksheet>')
        filas = list(da.leer_xlsx(buf.getvalue()))
        self.assertEqual(filas[0]["nombre"], "ACME SL")
        self.assertEqual(filas[0]["ciudad"], "Girona")
        self.assertEqual(filas[1]["nombre"], "otra")

    def test_leer_xlsx_roto_se_anota_sin_lanzar(self):
        self.red.regla(lambda u, p: u == self.url_rii, lambda u, p, k: respuesta(u, b"PK\x03\x04esto no es un zip"))
        rs = self.conjunto("rii-instaladores-gas", limite=5)
        self.assertEqual(rs, [])
        self.assertIn("error", self.resultados())

    def test_xlsx_que_es_una_pagina_web(self):
        self.red.regla(lambda u, p: u == self.url_rii, lambda u, p, k: respuesta(u, b"<!DOCTYPE html><html>portada</html>"))
        self.assertEqual(self.conjunto("rii-instaladores-gas", limite=5), [])
        self.assertTrue(any("no es un xlsx" in m for m in self.motivos("error")))

    def test_rii_agrupa_categorias_y_marca_personas(self):
        rs = self.conjunto("rii-instaladores-gas", limite=50)
        self.assertEqual(len(rs), 5)                          # 6 filas, una empresa repetida por categoría
        emp = [r for r in rs if r["nombre"] == "INSTALACIONES EJEMPLO SL"][0]
        self.assertEqual(emp["categoria_fuente"], "Categoría A, Categoría B")
        self.assertEqual(emp["nif"], "B00000001")
        self.assertEqual(emp["razon_social"], "INSTALACIONES EJEMPLO SL")
        self.assertEqual(emp["municipio"], "Madrid")
        self.assertEqual(emp["ccaa"], "MADRID")
        self.assertEqual(emp["telefono_1"], "910000001")
        self.assertEqual(emp["email"], "contacto71@ejemplo.test")
        self.assertEqual(emp["fecha_dato"], "2023-08-31")
        self.assertEqual(emp["categoria"], "instalador de gas")
        self.assertEqual(emp["metodo"], "volcado")
        self.assertLess(emp["confianza_fuente"], 0.6)
        self.assertEqual(emp["extra"]["pais_origen"], "ESPAÑA")
        per = [r for r in rs if r["nombre"] == "PERSONA EJEMPLO CUATRO"][0]
        self.assertTrue(per["es_persona_fisica"])             # documento en blanco y sin forma societaria
        self.assertNotIn("nif", per)
        portugues = [r for r in rs if r["nombre"] == "INSTALADORA PORTUGUESA LDA"][0]
        self.assertIsNot(portugues["es_persona_fisica"], True)

    def test_rii_filtros_provincia_municipio_cp(self):
        self.assertEqual([r["municipio"] for r in self.conjunto("rii-instaladores-gas", provincia="Valencia", limite=50)], ["Valencia"])
        self.assertEqual(len(self.conjunto("rii-instaladores-gas", municipio="sevilla", limite=50)), 1)
        self.assertEqual(len(self.conjunto("rii-instaladores-gas", cp="28001", limite=50)), 1)
        self.assertEqual(self.conjunto("rii-instaladores-gas", provincia="Teruel", limite=50), [])

    def test_rii_limite_y_cache_larga(self):
        rs = self.conjunto("rii-instaladores-gas", limite=2)
        self.assertEqual(len(rs), 2)
        llamada = self.red.datos("serviciosmin")[0]
        self.assertEqual(llamada["kw"]["cache_dias"], 30)
        self.assertTrue(llamada["kw"]["binario"])

    def test_rii_se_elige_por_sector_y_territorio(self):
        rs = self.buscar(provincia="Girona", categorias=["instalador de gas"], limite=10)
        # Cataluña (Girona) -> los instaladores de Cataluña por subsector gas + el RII nacional; nada de Aragón ni CyL
        usados = {r["extra"]["conjunto"] for r in rs}
        self.assertIn("rii-instaladores-gas", usados)
        self.assertFalse(usados & {"aragon-instaladores", "cyl-turismo"})

    def test_fichero_local_xlsx(self):
        ruta = pathlib.Path(self.tmp.name) / "mi.xlsx"
        ruta.write_bytes(self.xlsx)
        self.red.reglas.clear()
        rs = self.conjunto("rii-instaladores-gas", limite=50, extra={"fichero_local": str(ruta)})
        self.assertEqual(len(rs), 5)
        self.assertEqual(self.red.datos(), [])

    def test_fichero_local_inexistente(self):
        rs = self.conjunto("rii-instaladores-gas", limite=5, extra={"fichero_local": "/no/existe.xlsx"})
        self.assertEqual(rs, [])
        self.assertTrue(any("no existe el fichero local" in m for m in self.motivos("error")))

    # --- Aragón: el robots.txt veta la ruta; se usa un fichero descargado a mano
    def test_aragon_bloqueado_por_robots_y_se_sugiere_el_fichero_local(self):
        self.red.robots["opendata.aragon.es"] = (DATOS / "robots_aragon.txt").read_text("utf-8")
        rs = self.conjunto("aragon-instaladores", limite=5, extra={"ignorar_robots_api": "1"})     # ni con la opción
        self.assertEqual(rs, [])
        self.assertEqual(self.red.datos(), [])
        m = " ".join(self.motivos("no_aplica"))
        self.assertIn("fichero_local", m)
        self.assertNotIn("ignorar_robots_api=1", m)

    def test_aragon_fichero_local_json(self):
        ruta = pathlib.Path(self.tmp.name) / "instaladoras.json"
        ruta.write_bytes(leer("aragon_instaladores.json"))
        rs = self.conjunto("aragon-instaladores", limite=10, extra={"fichero_local": str(ruta)})
        self.assertEqual(len(rs), 3)
        s = rs[0]
        self.assertEqual(s["nombre"], "INSTALACIONES EJEMPLO, S.L.")
        self.assertEqual(s["nif"], "B00000001")
        self.assertEqual(s["web"], "www.ejemplo-instalaciones.test")
        self.assertEqual(s["categoria_fuente"], "Instalaciones de gas · Categoría C")
        persona = rs[1]
        self.assertTrue(persona["es_persona_fisica"])
        self.assertNotIn("nif", persona)
        self.assertEqual(persona["telefono_1"], "974 00 00 02")
        gas = self.conjunto("aragon-instaladores/gas", limite=10, extra={"fichero_local": str(ruta)})
        self.assertEqual(len(gas), 2)
        frio = self.conjunto("aragon-instaladores/frio", limite=10, extra={"fichero_local": str(ruta)})
        self.assertEqual([r["nombre"] for r in frio], ["FRIO EJEMPLO, S.A."])
        self.assertEqual([r["municipio"] for r in self.conjunto("aragon-instaladores", provincia="Huesca", limite=10,
                                                                 extra={"fichero_local": str(ruta)})], ["HUESCA"])

    def test_aragon_si_el_robots_lo_permitiera_va_con_el_filtro_json(self):
        self.red.sirve("opendata.aragon.es/GA_OD_Core/preview", cargar("aragon_instaladores.json")[:2])
        rs = self.conjunto("aragon-instaladores/gas", limite=10)
        p = self.red.datos("preview")[0]["params"]
        self.assertEqual(json.loads(p["filters"]), {"denominacion": "Instalaciones de gas"})
        self.assertEqual(p["resource_id"], 328)
        self.assertEqual(p["formato"], "json")
        self.assertEqual(len(rs), 2)

    # --- Madrid censo de locales: CSV de 89 MB leído por trozos
    def madrid(self, robots=None):
        self.red.reglas.clear()
        csv_bytes = leer("madrid_locales.csv")
        url_csv = cargar("ckan_package_show_madrid.json")["result"]["resources"][1]["url"]
        self.red.sirve("datos.madrid.es/api/3/action/package_show", cargar("ckan_package_show_madrid.json"))

        def trozo(u, p, k):
            ini, fin = k["rango"]
            fin = min(fin, len(csv_bytes) - 1)
            return respuesta(u, csv_bytes[ini:fin + 1], status=206,
                             cabeceras={"content-range": "bytes %d-%d/%d" % (ini, fin, len(csv_bytes))})
        self.red.regla(lambda u, p: u == url_csv, trozo)
        if robots is not None:
            self.red.robots["datos.madrid.es"] = robots

    def entrada_madrid(self, trozo=0.0012):
        e = copy.deepcopy([x for x in da.cargar_catalogo() if x["id"] == "madrid-censo-locales"][0])
        e["trozo_mb"] = trozo
        return e

    def test_madrid_locales_bloqueado_por_robots_de_descarga(self):
        self.madrid("User-agent: *\nDisallow: /dataset/*/resource/*/download/*\n")
        rs = self.conjunto("madrid-censo-locales", limite=10)
        self.assertEqual(rs, [])
        self.assertEqual([c["url"] for c in self.red.datos() if "download" in c["url"]], [])
        self.assertTrue(any("fichero_local" in m for m in self.motivos("no_aplica")))

    def test_madrid_locales_por_trozos(self):
        self.madrid()
        e = self.entrada_madrid()
        cat = [x for x in da.cargar_catalogo() if x["id"] != e["id"]] + [e]
        with mock.patch.object(da, "cargar_catalogo", return_value=cat):
            rs = self.conjunto("madrid-censo-locales", limite=50)
        trozos = [c for c in self.red.datos("download")]
        self.assertGreaterEqual(len(trozos), 3)                     # varios trozos con corte en mitad de línea
        self.assertEqual(trozos[0]["kw"]["rango"][0], 0)
        self.assertEqual(trozos[1]["kw"]["rango"][0], trozos[0]["kw"]["rango"][1] + 1)
        self.assertEqual([r["nombre"] for r in rs], ["NEGOCIO EJEMPLO UNO", "CAFE EJEMPLO DOS", "PUESTO EJEMPLO TRES",
                                                      "TIENDA EJEMPLO CINCO", "TIENDA EJEMPLO SEIS"])      # el «Cerrado» fuera
        r = rs[0]
        self.assertEqual(r["direccion"], "CALLE AUGUSTO FIGUEROA 37")
        self.assertEqual(r["cp"], "28004")
        self.assertEqual(r["municipio"], "Madrid")
        self.assertEqual(r["provincia"], "Madrid")
        self.assertAlmostEqual(r["lat"], 40.4208, delta=0.01)
        self.assertEqual(r["fecha_dato"], "2026-11-21")
        self.assertEqual(r["extra"]["barrio"], "JUSTICIA")
        self.assertIsNone(rs[2]["lat"])                              # coordenadas 0,0 del censo = sin dato
        self.assertEqual(r["id_fuente"], "madrid-censo-locales:10000097")

    def test_madrid_locales_filtra_por_cp_y_para_pronto(self):
        self.madrid()
        e = self.entrada_madrid()
        cat = [x for x in da.cargar_catalogo() if x["id"] != e["id"]] + [e]
        with mock.patch.object(da, "cargar_catalogo", return_value=cat):
            rs = self.conjunto("madrid-censo-locales", cp="28013", limite=50)
            self.assertEqual([r["nombre"] for r in rs], ["TIENDA EJEMPLO CINCO", "TIENDA EJEMPLO SEIS"])
            self.red.llamadas.clear()
            uno = self.conjunto("madrid-censo-locales", limite=1)
        self.assertEqual(len(uno), 1)
        self.assertLessEqual(len(self.red.datos("download")), 2)       # no baja el fichero entero para uno

    def test_madrid_locales_caja(self):
        self.madrid()
        e = self.entrada_madrid()
        cat = [x for x in da.cargar_catalogo() if x["id"] != e["id"]] + [e]
        with mock.patch.object(da, "cargar_catalogo", return_value=cat):
            rs = self.conjunto("madrid-censo-locales", bbox=[40.41, -3.71, 40.42, -3.69], limite=50)
        self.assertEqual([r["nombre"] for r in rs], ["CAFE EJEMPLO DOS"])      # Plaza Mayor; las demás caen fuera
        for r in rs:
            self.assertTrue(40.41 <= r["lat"] <= 40.42)

    def test_madrid_locales_servidor_sin_rangos_y_fichero_enorme(self):
        self.madrid()
        url_csv = cargar("ckan_package_show_madrid.json")["result"]["resources"][1]["url"]
        self.red.regla(lambda u, p: u == url_csv, lambda u, p, k: respuesta(u, b"x" * 10, status=200, truncada=True))
        rs = self.conjunto("madrid-censo-locales", limite=5)
        self.assertEqual(rs, [])
        self.assertTrue(any("no admite descarga por trozos" in m for m in self.motivos("error")))

    def test_madrid_locales_fichero_local(self):
        ruta = pathlib.Path(self.tmp.name) / "locales.csv"
        ruta.write_bytes(leer("madrid_locales.csv"))
        self.red.reglas.clear()
        rs = self.conjunto("madrid-censo-locales", limite=50, extra={"fichero_local": str(ruta)})
        self.assertEqual(len(rs), 5)
        self.assertEqual(rs[0]["nombre"], "NEGOCIO EJEMPLO UNO")
        self.assertEqual(self.red.datos(), [])

    def test_madrid_locales_recurso_no_encontrado(self):
        self.madrid()
        self.red.sirve("package_show", {"success": True, "result": {"resources": [{"name": "otro", "format": "PDF", "url": "https://x/y.pdf"}]}})
        self.assertEqual(self.conjunto("madrid-censo-locales", limite=5), [])
        self.assertTrue(any("no encontré el recurso" in m for m in self.motivos("error")))

    def test_csv_directo_con_codificacion_latin1_y_html(self):
        e = {"id": "csv-prueba", "nombre": "CSV", "pais": "ES", "tecnologia": "fichero", "formato": "csv", "url": "https://x.test/a.csv",
             "mapeo": {"nombre": "Nombre", "telefono_1": "Teléfono"}, "licencia": "x", "atribucion": "y"}
        cuerpo = "Nombre;Teléfono\nPanadería Ñandú;910000009\n".encode("latin-1")
        self.red.reglas.clear()
        self.red.sirve("x.test/a.csv", cuerpo)
        with mock.patch.object(da, "cargar_catalogo", return_value=[e]):
            rs = self.conjunto("csv-prueba", limite=5)
        self.assertEqual(rs[0]["nombre"], "Panadería Ñandú")
        self.red.reglas.clear()
        self.red.sirve("x.test/a.csv", b"<!DOCTYPE html><html>no es csv</html>")
        with mock.patch.object(da, "cargar_catalogo", return_value=[e]):
            self.assertEqual(self.conjunto("csv-prueba", limite=5), [])
        self.assertTrue(any("página web" in m for m in self.motivos("error")))


# ---------------------------------------------------------------------------
class TestSeleccion(Base):
    GIRONA = {"nombre": "Girona", "lat": 41.9831, "lon": 2.8249, "bbox": [41.93, 2.76, 42.02, 2.87], "osm_id": 1,
              "osm_type": "relation", "pais": "ES"}
    SEGOVIA = {"nombre": "Segovia", "lat": 40.9429, "lon": -4.1088, "bbox": [40.9, -4.2, 41.0, -4.0], "osm_id": 2,
               "osm_type": "relation", "pais": "ES"}

    def ids(self, **consulta):
        el, av = da.seleccionar(consulta)
        return [e["id"] + ("/" + sk if sk else "") for e, sk in el], av

    def test_conjunto_explicito_y_varios(self):
        ids, av = self.ids(extra={"conjunto": "cyl-turismo,rii-instaladores-gas"})
        self.assertEqual(ids, ["cyl-turismo", "rii-instaladores-gas"])
        self.assertEqual(av, [])

    def test_conjunto_desconocido_avisa(self):
        ids, av = self.ids(extra={"conjunto": "no-existe"})
        self.assertEqual(ids, [])
        self.assertIn("no conozco el conjunto", av[0])

    def test_subsector_desconocido_avisa(self):
        ids, av = self.ids(extra={"conjunto": "cyl-turismo/zzz"})
        self.assertEqual(ids, [])
        self.assertIn("no tiene el subsector", av[0])

    def test_zona_de_girona_elige_cataluna_y_nacionales(self):
        ids, _ = self.ids(zona=self.GIRONA, categorias=["dentista"])
        self.assertIn("cat-clinicas-dentales", ids)
        self.assertNotIn("cyl-centros-sanitarios/dentales", ids)
        self.assertFalse([i for i in ids if i.startswith("co-")])

    def test_zona_de_segovia_elige_castilla_y_leon(self):
        ids, _ = self.ids(zona=self.SEGOVIA, texto="restaurantes")
        self.assertIn("cyl-turismo/restaurantes", ids)
        self.assertFalse([i for i in ids if i.startswith("cat-")])

    def test_provincia_manda_sobre_la_zona(self):
        ids, _ = self.ids(provincia="Zaragoza", categorias=["instalador"])
        self.assertIn("aragon-instaladores", ids)
        self.assertIn("rii-instaladores-gas", ids)
        self.assertNotIn("cat-instaladores-industriales", ids)

    def test_extra_ccaa(self):
        ids, _ = self.ids(extra={"ccaa": "Cataluña"}, categorias=["gas"])
        self.assertIn("cat-instaladores-industriales/gas", ids)
        self.assertNotIn("aragon-instaladores/gas", ids)

    def test_pais_colombia_y_us(self):
        ids, _ = self.ids(pais="CO", categorias=["clinica"])
        self.assertEqual(ids[0], "co-reps-prestadores-salud")
        ids, _ = self.ids(pais="US", texto="bakery")
        self.assertEqual(set(ids), {"us-ny-sociedades-activas", "us-co-entidades", "us-or-registro-negocios"})
        self.assertNotIn("ie-cro-empresas", ids)

    def test_zona_de_otro_pais(self):
        dublin = {"nombre": "Dublin", "lat": 53.35, "lon": -6.26, "bbox": [53.2, -6.4, 53.45, -6.1], "pais": "IE"}
        ids, _ = self.ids(zona=dublin, texto="bakery")
        self.assertEqual(ids, ["ie-cro-empresas"])

    def test_sin_sector_entran_todos_los_del_territorio_menos_los_de_texto(self):
        ids, _ = self.ids(provincia="Segovia")
        self.assertEqual(set(ids), {"cyl-turismo", "cyl-establecimientos-comerciales", "cyl-centros-sanitarios",
                                    "rii-instaladores-gas"})

    def test_sector_sin_coincidencias_avisa(self):
        ids, av = self.ids(provincia="Segovia", categorias=["astronautas"])
        self.assertEqual(ids, [])
        self.assertTrue(any("ningún conjunto" in a for a in av))

    def test_conjunto_entero_absorbe_sus_subsectores(self):
        ids, _ = self.ids(extra={"conjunto": "cyl-turismo,cyl-turismo/bares"})
        self.assertEqual(ids, ["cyl-turismo"])

    def test_categorias_con_claves_y_comas(self):
        ids, _ = self.ids(categorias=["cyl-turismo/bares,cyl-turismo/hoteles"])
        self.assertEqual(ids, ["cyl-turismo/bares", "cyl-turismo/hoteles"])

    def test_pais_por_defecto_es_espana(self):
        ids, _ = self.ids(categorias=["restaurantes"])
        self.assertTrue(all(not i.startswith(("us-", "co-", "ie-")) for i in ids))

    def test_buscar_reparte_el_limite(self):
        self.red.sirve("qcrr-stew", cargar("socrata_qcrr_stew.json"))
        self.red.sirve("67jd-4x4g", [{"centre_codi": "E%d" % i, "centre_nom": "CLÍNICA %d" % i, "telefon": "9%08d" % i,
                                      "municipi_nom": "GIRONA", "provincia_nom": "GIRONA", "codi_postal": "17001"} for i in range(8)])
        rs = self.buscar(provincia="Girona", categorias=["cat-instaladores-industriales", "cat-clinicas-dentales"], limite=6)
        self.assertEqual(len(rs), 6)
        self.assertEqual({r["extra"]["conjunto"] for r in rs}, {"cat-instaladores-industriales", "cat-clinicas-dentales"})
        self.assertEqual(len([r for r in rs if r["extra"]["conjunto"] == "cat-clinicas-dentales"]), 3)

    def test_zona_primero_municipio_luego_caja(self):
        # El municipio no da nada (la zona es un barrio): se prueba la caja con within_box
        def donde(u, p, k):
            w = p.get("$where", "")
            if "within_box" in w:
                return respuesta(u, [{"centre_codi": "E1", "centre_nom": "CLÍNICA 1", "telefon": "900000001",
                                      "municipi_nom": "GIRONA", "latitud": "41.98", "longitud": "2.82"}])
            return respuesta(u, [])
        self.red.regla(lambda u, p: "67jd-4x4g" in u, donde)
        rs = self.conjunto("cat-clinicas-dentales", zona=self.GIRONA, limite=5)
        self.assertEqual(len(rs), 1)
        wheres = [c["params"].get("$where", "") for c in self.red.datos("67jd")]
        self.assertEqual(len(wheres), 3)            # municipio, provincia y caja de la zona
        self.assertIn("municipi_nom", wheres[0])
        self.assertIn("provincia_nom", wheres[1])
        self.assertIn("within_box", wheres[2])

    def test_peticion_geografica_que_el_conjunto_no_puede_atender(self):
        # La industria agroalimentaria de Cataluña no tiene columna de provincia
        rs = self.conjunto("cat-industrias-agroalimentarias", provincia="Girona", limite=5)
        self.assertEqual(rs, [])
        self.assertTrue(any("no sabe filtrar" in m for m in self.motivos("no_aplica")))
        self.assertEqual(self.red.datos(), [])

    def test_caja_en_conjunto_sin_coordenadas_se_ignora_si_hay_municipio(self):
        self.red.sirve("qcrr-stew", cargar("socrata_qcrr_stew.json"))
        rs = self.conjunto("cat-instaladores-industriales", municipio="Girona", bbox=[41.9, 2.7, 42.0, 2.9], limite=10)
        self.assertTrue(rs)
        self.assertNotIn("within_box", self.red.datos()[0]["params"]["$where"])
        self.assertEqual(self.conjunto("cat-instaladores-industriales", bbox=[41.9, 2.7, 42.0, 2.9], limite=10), [])

    def test_desde_hasta_con_fecha_del_dato(self):
        self.red.sirve("8gmd-gz7i", cargar("socrata_8gmd_gz7i.json"))
        self.assertEqual(len(self.conjunto("cat-equipamientos", desde="2026-11-23", limite=5)), 0)
        self.assertEqual(len(self.conjunto("cat-equipamientos", desde="2026-11-01", hasta="2026-11-30", limite=5)), 2)


# ---------------------------------------------------------------------------
class TestRobustez(Base):
    def test_429_es_un_muro_y_no_se_reintenta(self):
        self.red.reglas.clear()
        self.red.sirve("qcrr-stew", "demasiadas", status=429)
        rs = self.conjunto("cat-instaladores-industriales", limite=5)
        self.assertEqual(rs, [])
        self.assertIn("muro", self.resultados())
        self.assertEqual(len(self.red.datos("qcrr")), 1)

    def test_muro_cloudflare(self):
        self.red.reglas.clear()
        self.red.regla(lambda u, p: "qcrr" in u, lambda u, p, k: respuesta(u, "<title>Just a moment</title>", muro=True))
        self.assertEqual(self.conjunto("cat-instaladores-industriales", limite=5), [])
        self.assertIn("muro", self.resultados())

    def test_500_y_sin_conexion(self):
        self.red.sirve("qcrr", "boom", status=500)
        self.assertEqual(self.conjunto("cat-instaladores-industriales", limite=5), [])
        self.assertIn("error", self.resultados())
        self.red.reglas.clear()
        self.red.regla(lambda u, p: "qcrr" in u, lambda u, p, k: comun.Respuesta(ok=False, status=0, error="sin conexión", url=u))
        self.assertEqual(self.conjunto("cat-instaladores-industriales", limite=5), [])

    def test_json_invalido_o_de_otro_tipo(self):
        self.red.sirve("qcrr", "esto no es json")
        self.assertEqual(self.conjunto("cat-instaladores-industriales", limite=5), [])
        self.red.reglas.clear()
        self.red.sirve("qcrr", {"error": True, "message": "query.soql.no-such-column"})
        self.assertEqual(self.conjunto("cat-instaladores-industriales", limite=5), [])
        self.assertTrue(any("no es una lista" in m for m in self.motivos("error")))

    def test_un_conjunto_roto_no_tumba_a_los_demas(self):
        self.red.sirve("qcrr", "boom", status=500)
        self.red.sirve("67jd-4x4g", [{"centre_codi": "E1", "centre_nom": "CLÍNICA", "telefon": "900000001", "municipi_nom": "GIRONA"}])
        rs = self.buscar(extra={"conjunto": "cat-instaladores-industriales,cat-clinicas-dentales"}, limite=10)
        self.assertEqual(len(rs), 1)
        self.assertEqual(self.resultados().count("error"), 1)
        self.assertIn("hit", self.resultados())

    def test_excepcion_inesperada_se_anota(self):
        with mock.patch.object(da, "mapear_fila", side_effect=RuntimeError("fallo raro")):
            self.red.sirve("qcrr", cargar("socrata_qcrr_stew.json"))
            self.assertEqual(self.conjunto("cat-instaladores-industriales", limite=5), [])
        self.assertTrue(any("RuntimeError" in m for m in self.motivos("error")))

    def test_consultas_raras_no_lanzan(self):
        for c in ({}, {"limite": "mucho"}, {"limite": None}, {"zona": "no es un dict", "texto": "x"},
                  {"bbox": ["a", "b"], "extra": {"conjunto": "cat-clinicas-dentales"}}, {"extra": None},
                  {"categorias": [None]}):
            list(da.buscar(c))
        self.assertEqual(list(da.buscar(None)), [])

    def test_mapeo_roto_adivina_el_nombre(self):
        filas = [{"Denominación comercial": "NEGOCIO NUEVO", "Telefono": "910000002"}]
        self.red.sirve("qcrr", [{"razon": "x"}])
        e = copy.deepcopy([x for x in da.cargar_catalogo() if x["id"] == "cat-instaladores-industriales"][0])
        r = da.mapear_fila(e, {"Denominación": "NEGOCIO NUEVO", "telefon_mobil": "600000009"})
        self.assertEqual(r["nombre"], "NEGOCIO NUEVO")
        self.assertEqual(r["telefono_1"], "600000009")
        self.assertIsNone(da.mapear_fila(e, {"columna_rara": "algo", "otra": "cosa"}))
        self.assertIsNone(da.mapear_fila(e, {}))
        self.assertIsNotNone(filas)

    def test_columnas_tolerantes_a_mayusculas_tildes_y_espacios(self):
        fila = da._Fila({"  TELÉFONO\t": "910000001", "Código postal": "28001", "geo": {"coordinates": [2.5, 41.5]}})
        self.assertEqual(fila.valor("telefono"), "910000001")
        self.assertEqual(fila.valor(["codigo_postal", "x"]), "28001")
        self.assertEqual(fila.valor("codigo postal"), "28001")
        self.assertEqual(fila.crudo("geo.coordinates.1"), 41.5)
        self.assertEqual(fila.crudo("GEO.coordinates.0"), 2.5)
        self.assertEqual(fila.valor("no_existe"), "")

    def test_registros_cumplen_el_contrato_de_registro_crudo(self):
        self.red.sirve("qcrr", cargar("socrata_qcrr_stew.json"))
        for r in self.conjunto("cat-instaladores-industriales", limite=10):
            for c in ("nombre", "fuente", "id_fuente"):
                self.assertTrue(r[c], c)
            comun.registro_crudo(**dict(r))          # lo valida el propio comun
            self.assertIsInstance(r["extra"], dict)
            self.assertIn(r["metodo"], ("api", "volcado"))
            self.assertIn(r["es_persona_fisica"], (True, False, None))
            json.dumps(r)                             # serializable

    def test_id_fuente_estable_sin_id_de_campo(self):
        e = copy.deepcopy([x for x in da.cargar_catalogo() if x["id"] == "cat-clinicas-dentales"][0])
        del e["id_campo"]
        fila = {"centre_nom": "CLÍNICA", "via_nom": "MAYOR", "codi_postal": "17001", "municipi_nom": "GIRONA"}
        a, b = da.mapear_fila(e, fila), da.mapear_fila(e, dict(fila))
        self.assertEqual(a["id_fuente"], b["id_fuente"])
        self.assertTrue(a["id_fuente"].startswith("cat-clinicas-dentales:cz_"))


# ---------------------------------------------------------------------------
class TestCLI(Base):
    def test_registrar_y_main(self):
        import argparse
        ap = argparse.ArgumentParser()
        da.registrar(ap)
        a = ap.parse_args(["--conjunto", "cyl-turismo", "--sin-personas", "--max-paginas", "3", "--ignorar-robots-api",
                           "--q", "bakery", "--ccaa", "Aragón", "--fichero-local", "/x.csv"])
        self.assertEqual((a.conjunto, a.sin_personas, a.max_paginas, a.ignorar_robots_api, a.q, a.ccaa, a.fichero_local),
                         ("cyl-turismo", True, 3, True, "bakery", "Aragón", "/x.csv"))

    def correr(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = da.main(list(argv))
        return rc, out.getvalue()

    def test_listar_categorias_y_probar(self):
        rc, out = self.correr("--listar")
        self.assertEqual(rc, 0)
        self.assertIn("cat-instaladores-industriales", out)
        rc, out = self.correr("--categorias", "dentista")
        self.assertEqual(rc, 0)
        self.assertIn("cat-clinicas-dentales", out)
        self.red.sirve("67jd-4x4g", [{"centre_codi": "E1", "centre_nom": "CLÍNICA", "telefon": "900000001", "municipi_nom": "GIRONA"}])
        rc, out = self.correr("--probar", "cat-clinicas-dentales", "--limite", "3")
        self.assertEqual(rc, 0)
        self.assertIn("1 registros", out)
        rc, out = self.correr("--probar", "no-existe")
        self.assertEqual(rc, 1)
        rc, out = self.correr()
        self.assertEqual(rc, 1)

    def test_meta_cumple_el_contrato(self):
        for k in ("id", "nombre", "familia", "paises", "da", "coste", "requiere", "por_defecto", "licencia", "atribucion",
                  "condiciones", "estado_prueba", "notas"):
            self.assertIn(k, da.META)
        self.assertEqual(da.META["id"], "datos_abiertos")
        self.assertTrue(callable(da.buscar) and callable(da.categorias) and callable(da.registrar))


class TestConCz(Base):
    """La fuente se descubre y se ejecuta desde cz.py (sin red)."""

    def setUp(self):
        super().setUp()
        import cz
        self.cz = cz
        vacios = pathlib.Path(self.tmp.name) / "scripts_vacios"
        vacios.mkdir()
        p = mock.patch.object(cz, "AQUI", vacios)
        p.start()
        self.addCleanup(p.stop)
        self.red.robots["analisi.transparenciacatalunya.cat"] = (DATOS / "robots_socrata_cat.txt").read_text("utf-8")
        self.red.sirve("analisi.transparenciacatalunya.cat/resource/67jd-4x4g.json",
                       [{"centre_codi": "E1", "centre_nom": "CLÍNICA UNO", "telefon": "900000001", "municipi_nom": "GIRONA", "provincia_nom": "GIRONA"},
                        {"centre_codi": "E2", "centre_nom": "CLÍNICA DOS", "telefon": "900000002", "municipi_nom": "GIRONA", "provincia_nom": "GIRONA"}])

    def correr(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = self.cz.main(list(argv))
        return rc, out.getvalue()

    def test_aparece_en_fuentes(self):
        rc, out = self.correr("fuentes", "--json")
        self.assertEqual(rc, 0)
        d = json.loads(out)
        self.assertIn("datos_abiertos", [f["id"] for f in d["fuentes"]])

    def test_categorias_por_cz(self):
        rc, out = self.correr("categorias", "--fuente", "datos_abiertos", "dentista", "--json")
        self.assertEqual(rc, 0)
        self.assertIn("cat-clinicas-dentales", out)

    def test_buscar_por_cz_con_opciones_propias(self):
        rc, out = self.correr("buscar", "--fuente", "datos_abiertos", "--provincia", "Girona", "--conjunto", "cat-clinicas-dentales",
                              "--limite", "5", "--json")
        self.assertEqual(rc, 0)
        d = json.loads(out)
        self.assertEqual(d["n"], 2)
        filas = comun.leer_jsonl(d["fichero"])
        self.assertEqual({f["nombre"] for f in filas}, {"CLÍNICA UNO", "CLÍNICA DOS"})
        self.assertEqual(filas[0]["fuente"], "datos_abiertos")
        self.assertEqual(filas[0]["extra"]["conjunto"], "cat-clinicas-dentales")


if __name__ == "__main__":
    unittest.main()
