"""Pruebas de scripts/geo.py, sin red: las respuestas reales de CartoCiudad, Nominatim, Photon y FOSSGIS
(recortadas) están en tests/datos/geo/ y comun.http_get se sustituye por un enrutador de mentira.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_geo -v
"""
import contextlib
import datetime
import io
import itertools
import json
import os
import pathlib
import random
import sys
import tempfile
import types
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import geo  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "geo"


def dato(nombre):
    return (DATOS / nombre).read_text(encoding="utf-8")


def resp(texto, ok=True, status=200, muro=False, error=None):
    return comun.Respuesta(ok=ok, status=status, texto=texto, muro=muro, error=error)


class Red:
    """Sustituto de comun.http_get: contesta según la URL y apunta las peticiones."""

    def __init__(self, carto=None, nominatim=None, photon=None, fossgis=None):
        self.carto, self.nominatim, self.photon, self.fossgis = carto, nominatim, photon, fossgis
        self.llamadas = []

    def __call__(self, url, **kw):
        self.llamadas.append((url, kw.get("params")))
        for clave, cont in (("cartociudad", self.carto), ("nominatim", self.nominatim), ("photon", self.photon),
                            ("routing.openstreetmap.de", self.fossgis)):
            if clave in url:
                if callable(cont):
                    return cont(url, kw.get("params"))
                return cont if cont is not None else resp("", ok=False, status=0, error="sin simular")
        return resp("", ok=False, status=0, error="URL inesperada")

    def de(self, clave):
        return [c for c in self.llamadas if clave in c[0]]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.leads = pathlib.Path(self.tmp.name) / "leads"
        env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": str(self.leads)})
        env.start()
        self.addCleanup(env.stop)

    def con_red(self, red):
        p = mock.patch.object(comun, "http_get", red)
        p.start()
        self.addCleanup(p.stop)
        return red


# ---------------------------------------------------------------------------

class TestAnalizadores(unittest.TestCase):
    def test_cartociudad_portal(self):
        r = geo.parsear_cartociudad(dato("cartociudad_portal.txt"))
        self.assertEqual(r["precision"], "portal")
        self.assertAlmostEqual(r["lat"], 40.41646, places=4)
        self.assertAlmostEqual(r["lon"], -3.70466, places=4)
        self.assertGreaterEqual(r["confianza"], 0.9)

    def test_cartociudad_calle_vale_menos(self):
        r = geo.parsear_cartociudad(dato("cartociudad_calle.txt"))
        self.assertEqual(r["precision"], "calle")
        self.assertLess(r["confianza"], 0.6)

    def test_cartociudad_vacio_y_basura(self):
        self.assertIsNone(geo.parsear_cartociudad(dato("cartociudad_vacio.txt")))
        self.assertIsNone(geo.parsear_cartociudad("<html>caído</html>"))
        self.assertIsNone(geo.parsear_cartociudad(""))
        self.assertIsNone(geo.parsear_cartociudad(None))

    def test_cartociudad_municipio_se_descarta(self):
        t = 'callback({"type":"municipio","lat":40.4,"lng":-3.7,"muni":"Madrid"})'
        self.assertIsNone(geo.parsear_cartociudad(t))
        t0 = 'callback({"type":"portal","lat":0.0,"lng":0.0})'
        self.assertIsNone(geo.parsear_cartociudad(t0))

    def test_nominatim(self):
        r = geo.parsear_nominatim(json.loads(dato("nominatim_portal.json")), "ES")
        self.assertEqual(r["precision"], "portal")
        self.assertAlmostEqual(r["lat"], 40.41626, places=4)
        self.assertIsNone(geo.parsear_nominatim(json.loads(dato("nominatim_portal.json")), "FR"))
        self.assertIsNone(geo.parsear_nominatim([], "ES"))
        self.assertIsNone(geo.parsear_nominatim({"error": "x"}, "ES"))

    def test_nominatim_municipio_se_descarta(self):
        z = [{"lat": "40.4", "lon": "-3.7", "place_rank": 16, "address": {"country_code": "es"}}]
        self.assertIsNone(geo.parsear_nominatim(z, "ES"))

    def test_photon_orden_lon_lat(self):
        r = geo.parsear_photon(json.loads(dato("photon_portal.json")), "ES")
        self.assertEqual(r["precision"], "portal")
        self.assertAlmostEqual(r["lat"], 40.41646, places=4)   # no se confunde con la longitud
        self.assertAlmostEqual(r["lon"], -3.70458, places=4)
        self.assertIsNone(geo.parsear_photon(json.loads(dato("photon_portal.json")), "PT"))
        self.assertIsNone(geo.parsear_photon({"lang": [{"message": "no soportado"}]}, "ES"))

    def test_fossgis(self):
        km, minutos = geo.parsear_fossgis(json.loads(dato("fossgis_tramo.json")))
        self.assertAlmostEqual(km, 1.155, places=3)
        self.assertAlmostEqual(minutos, 931.7 / 60, places=2)
        self.assertIsNone(geo.parsear_fossgis({"code": "NoRoute"}))
        self.assertIsNone(geo.parsear_fossgis(None))

    def test_minutos_estimados(self):
        self.assertEqual(geo.min_andando_estimado(1.0), 17)   # 1 km × 1,3 / 4,5 km/h
        self.assertEqual(geo.min_andando_estimado(0), 0)


# ---------------------------------------------------------------------------

class TestGeocodificador(Base):
    def test_cartociudad_acierta_y_no_lleva_cp(self):
        red = self.con_red(Red(carto=resp(dato("cartociudad_portal.txt"))))
        g = geo.Geocodificador()
        r = g.geocodificar("Calle Mayor 1", municipio="Madrid", cp="28013")
        self.assertEqual(r["fuente"], "cartociudad")
        q = red.de("cartociudad")[0][1]["q"]
        self.assertNotIn("28013", q)          # el CP rompe CartoCiudad (comprobado en la prueba real)
        self.assertIn("Madrid", q)
        self.assertEqual(red.de("nominatim"), [])

    def test_cadena_cartociudad_nominatim_photon(self):
        red = self.con_red(Red(carto=resp(dato("cartociudad_vacio.txt")), nominatim=resp("[]"),
                               photon=resp(dato("photon_portal.json"))))
        r = geo.Geocodificador().geocodificar("Calle Mayor 1", municipio="Madrid", cp="28013")
        self.assertEqual(r["fuente"], "photon")
        self.assertEqual(len(red.de("cartociudad")), 1)
        self.assertEqual(len(red.de("nominatim")), 1)
        self.assertEqual(red.de("photon")[0][1]["lang"], "default")
        self.assertEqual(red.de("nominatim")[0][1]["countrycodes"], "es")

    def test_cache_en_disco_incluye_los_fallos(self):
        red = self.con_red(Red(carto=resp(dato("cartociudad_portal.txt"))))
        g = geo.Geocodificador()
        g.geocodificar("Calle Mayor 1", municipio="Madrid")
        g.guardar()
        g2 = geo.Geocodificador()
        r = g2.geocodificar("Calle Mayor 1", municipio="Madrid")
        self.assertEqual(r["fuente"], "cartociudad")
        self.assertEqual(len(red.de("cartociudad")), 1)     # la segunda vez, sin red
        self.assertEqual(g2.de_cache, 1)
        # un «no existe» de verdad también se recuerda
        red2 = self.con_red(Red(carto=resp(dato("cartociudad_vacio.txt")), nominatim=resp("[]"),
                                photon=resp('{"features":[]}')))
        g3 = geo.Geocodificador()
        self.assertIsNone(g3.geocodificar("Calle Inventada 9", municipio="Madrid"))
        g3.guardar()
        n = len(red2.llamadas)
        self.assertIsNone(geo.Geocodificador().geocodificar("Calle Inventada 9", municipio="Madrid"))
        self.assertEqual(len(red2.llamadas), n)

    def test_un_error_de_red_no_se_guarda_como_no_existe(self):
        self.con_red(Red(carto=resp("", ok=False, status=0, error="sin conexión"),
                         nominatim=resp("", ok=False, status=0, error="sin conexión"),
                         photon=resp("", ok=False, status=0, error="sin conexión")))
        g = geo.Geocodificador()
        self.assertIsNone(g.geocodificar("Calle Mayor 1", municipio="Madrid"))
        g.guardar()
        red = self.con_red(Red(carto=resp(dato("cartociudad_portal.txt"))))
        self.assertIsNotNone(geo.Geocodificador().geocodificar("Calle Mayor 1", municipio="Madrid"))
        self.assertEqual(len(red.de("cartociudad")), 1)

    def test_403_apaga_el_servicio_en_esa_ejecucion(self):
        red = self.con_red(Red(carto=resp("", ok=False, status=403, muro=True, error="403"),
                               nominatim=resp("[]"), photon=resp('{"features":[]}')))
        g = geo.Geocodificador()
        g.geocodificar("Calle Mayor 1", municipio="Madrid")
        g.geocodificar("Calle Alcalá 2", municipio="Madrid")
        self.assertEqual(len(red.de("cartociudad")), 1)    # a la primera negativa, no se insiste
        self.assertIn("cartociudad", g.apagados)

    def test_tope_de_nominatim_por_ejecucion(self):
        red = self.con_red(Red(carto=resp(dato("cartociudad_vacio.txt")), nominatim=resp("[]"),
                               photon=resp('{"features":[]}')))
        g = geo.Geocodificador()
        g.topes["nominatim"] = 2
        for i in range(5):
            g.geocodificar("Calle Prueba %d" % i, municipio="Madrid")
        self.assertEqual(len(red.de("nominatim")), 2)

    def test_resultado_fuera_de_espana_se_ignora(self):
        carto = 'callback({"type":"portal","lat":48.85,"lng":2.35,"address":"X"})'
        self.con_red(Red(carto=resp(carto), nominatim=resp("[]"), photon=resp('{"features":[]}')))
        self.assertIsNone(geo.Geocodificador().geocodificar("Calle Mayor 1", municipio="Madrid"))

    def test_sin_red_solo_cache(self):
        red = self.con_red(Red())
        self.assertIsNone(geo.Geocodificador(red=False).geocodificar("Calle Mayor 1", municipio="Madrid"))
        self.assertEqual(red.llamadas, [])

    def test_descarta_otro_municipio_y_otra_calle(self):
        # Respuestas reales de la prueba del 2026-11-22: «Gran Vía 30, Madrid» -> portal de Mula (Murcia)
        # y «Calle Inventadazz 999, Madrid» -> otra calle de Madrid. Ninguna es la dirección pedida.
        self.con_red(Red(carto=resp(dato("cartociudad_otro_municipio.txt")), nominatim=resp("[]"),
                         photon=resp('{"features":[]}')))
        self.assertIsNone(geo.Geocodificador().geocodificar("Gran Vía 30", municipio="Madrid", cp="28013"))
        self.con_red(Red(carto=resp(dato("cartociudad_otra_calle.txt")), nominatim=resp("[]"),
                         photon=resp('{"features":[]}')))
        self.assertIsNone(geo.Geocodificador().geocodificar("Calle Inventadazz 999", municipio="Madrid"))

    def test_portal_vecino_se_acepta_con_menos_confianza(self):
        r = {"lat": 40.4, "lon": -3.7, "precision": "portal", "confianza": 0.9, "municipio": "Madrid",
             "calle": "GRAN VIA", "numero": 31}
        v = geo.validar_resultado(r, "Gran Vía 30", "Madrid")
        self.assertEqual(v["precision"], "portal")
        self.assertLessEqual(v["confianza"], 0.75)
        lejos = geo.validar_resultado(dict(r, numero=99), "Gran Vía 30", "Madrid")
        self.assertEqual(lejos["precision"], "calle")
        self.assertIsNone(geo.validar_resultado(r, "Calle Mayor 1", "Madrid"))     # otra calle

    def test_municipio_se_deduce_del_texto_de_la_base(self):
        self.assertEqual(geo._municipio_esperado("Calle de Alcalá 1, Madrid", ""), "Madrid")
        self.assertEqual(geo._municipio_esperado("Calle de Alcalá 1, 28014 Madrid", ""), "Madrid")
        self.assertEqual(geo._municipio_esperado("Calle de Alcalá 1", ""), "")
        self.assertTrue(geo.municipio_coincide("Zaragoza", "ZARAGOZA"))
        self.assertTrue(geo.municipio_coincide("", "Mula"))

    def test_fuera_de_espana_no_usa_cartociudad(self):
        red = self.con_red(Red(nominatim=resp(dato("nominatim_portal.json"))))
        geo.Geocodificador().geocodificar("Rua Augusta 1", municipio="Lisboa", pais="PT")
        self.assertEqual(red.de("cartociudad"), [])


# ---------------------------------------------------------------------------

def ficha(id_, lat=None, lon=None, **kw):
    f = comun.ficha_nueva("Negocio " + id_)
    f.update({"id": id_, "lat": lat, "lon": lon, "canal": "visita", "puntuacion": 50})
    f.update(kw)
    return f


BASE = {"nombre": "Mi base", "lat": 40.4168, "lon": -3.7038}


class TestFichas(Base):
    def test_geocodifica_sin_pisar_y_con_procedencia(self):
        self.con_red(Red(carto=resp(dato("cartociudad_portal.txt"))))
        a = ficha("a", direccion="Calle Mayor 1", municipio="Madrid", cp="28013")
        b = ficha("b", 40.5, -3.6, direccion="Calle Mayor 1")           # ya tiene coordenadas: no se toca
        c = ficha("c")                                                   # sin dirección: no se inventa
        res = geo.geocodificar_fichas([a, b, c], geo.Geocodificador())
        self.assertEqual(res["geocodificadas"], 1)
        self.assertEqual(res["sin_direccion"], 1)
        self.assertAlmostEqual(a["lat"], 40.41646, places=4)
        self.assertEqual((b["lat"], b["lon"]), (40.5, -3.6))
        self.assertIsNone(c["lat"])
        prov = a["procedencia"]["lat"][0]
        self.assertEqual(prov["fuente"], "cartociudad")
        self.assertEqual(prov["metodo"], "api")
        self.assertIn("lon", a["procedencia"])

    def test_limite_por_ejecucion(self):
        self.con_red(Red(carto=resp(dato("cartociudad_portal.txt"))))
        fs = [ficha(str(i), direccion="Calle Mayor %d" % i, municipio="Madrid") for i in range(5)]
        res = geo.geocodificar_fichas(fs, geo.Geocodificador(), limite=2)
        self.assertEqual(res["intentadas"], 2)
        self.assertEqual(res["pendientes_por_limite"], 3)

    def test_distancia_y_minutos(self):
        f = ficha("d", 40.4168 + 0.009, -3.7038)    # ~1 km al norte
        self.assertTrue(geo.calcular_distancia(f, BASE))
        self.assertAlmostEqual(f["distancia_km"], 1.0, delta=0.02)
        self.assertEqual(f["min_andando"], 17)
        self.assertFalse(geo.calcular_distancia(ficha("e"), BASE))
        self.assertIsNone(ficha("e")["distancia_km"])

    def test_resolver_punto_usa_negocio_o_geocodifica(self):
        g = geo.Geocodificador(red=False)
        p = geo.resolver_punto(g, negocio={"base": {"direccion": "Calle X", "lat": 41.0, "lon": -1.0}})
        self.assertEqual((p["lat"], p["lon"]), (41.0, -1.0))
        self.assertIsNone(geo.resolver_punto(g, negocio={}))
        self.con_red(Red(carto=resp(dato("cartociudad_portal.txt"))))
        p = geo.resolver_punto(geo.Geocodificador(), texto="Calle Mayor 1, Madrid")
        self.assertEqual(p["fuente"], "cartociudad")


# ---------------------------------------------------------------------------

class TestPaquete(unittest.TestCase):
    HOY = datetime.date(2026, 11, 22)

    def test_filtros(self):
        hoy = self.HOY.isoformat()
        fs = [
            ficha("ok1", 40.418, -3.704, puntuacion=80, fecha_actualizacion=hoy),
            ficha("ok2", 40.419, -3.705, puntuacion=90, fecha_actualizacion=hoy),
            ficha("llamada", 40.418, -3.704, canal="llamada", fecha_actualizacion=hoy),
            ficha("nocontactar", 40.418, -3.704, no_contactar=True, fecha_actualizacion=hoy),
            ficha("caducada", 40.418, -3.704, estado_ficha="caducada", fecha_actualizacion=hoy),
            ficha("vieja", 40.418, -3.704, fecha_actualizacion="2026-03-01"),    # 266 días
            ficha("lejos", 40.60, -3.70, fecha_actualizacion=hoy),               # ~20 km
            ficha("sincoord", None, None, fecha_actualizacion=hoy),
            ficha("excluida", 40.418, -3.704, telefono="+34911234567", fecha_actualizacion=hoy),
        ]
        excl = [{"tipo": "telefono", "valor": "911 23 45 67", "motivo": "pidió no ser llamado", "fecha": hoy}]
        el, d = geo.seleccionar_paquete(fs, BASE, radio_km=2, max_paradas=12, exclusion=excl, hoy=self.HOY)
        self.assertEqual([f["id"] for f in el], ["ok2", "ok1"])       # mejor puntuación primero
        self.assertEqual(d["otro_canal"], 1)
        self.assertEqual(d["no_contactar"], 1)
        self.assertEqual(d["caducada"], 2)
        self.assertEqual(d["fuera_de_radio"], 1)
        self.assertEqual(d["sin_coordenadas"], 1)
        self.assertEqual(d["excluida"], 1)

    def test_max_paradas_se_queda_con_las_mejores(self):
        fs = [ficha("f%d" % i, 40.417 + i * 0.0005, -3.704, puntuacion=i, fecha_actualizacion=self.HOY.isoformat())
              for i in range(10)]
        el, d = geo.seleccionar_paquete(fs, BASE, 2, 4, hoy=self.HOY)
        self.assertEqual([f["id"] for f in el], ["f9", "f8", "f7", "f6"])
        self.assertEqual(d["recortadas_por_max"], 6)

    def test_exclusion_por_dominio_nif_y_nombre(self):
        f = ficha("x", 40.4, -3.7, web="https://www.panaderia-sol.es/", dominio="panaderia-sol.es",
                  cif="B86123456", nombre="Panadería Sol S.L.")
        self.assertTrue(geo.esta_excluida(f, [{"tipo": "dominio", "valor": "panaderia-sol.es"}]))
        self.assertTrue(geo.esta_excluida(f, [{"tipo": "nombre", "valor": "Panadería Sol"}]))
        self.assertFalse(geo.esta_excluida(f, [{"tipo": "dominio", "valor": "otra.es"}]))
        self.assertFalse(geo.esta_excluida(f, []))


class TestOrden(unittest.TestCase):
    def test_en_linea_recta_va_de_cerca_a_lejos(self):
        origen = (40.0, -3.0)
        pts = [(40.0, -3.0 + 0.01 * k) for k in (5, 1, 4, 2, 3)]
        orden = geo.ordenar_ruta(origen, pts)
        lons = [pts[i][1] for i in orden]
        self.assertEqual(lons, sorted(lons))

    def test_es_permutacion_y_no_empeora_al_vecino_mas_cercano(self):
        rnd = random.Random(1)
        origen = (40.4168, -3.7038)
        pts = [(40.40 + rnd.random() * 0.05, -3.72 + rnd.random() * 0.06) for _ in range(25)]
        orden = geo.ordenar_ruta(origen, pts)
        self.assertEqual(sorted(orden), list(range(25)))
        m = geo._matriz([origen] + pts)
        largo = geo.longitud_ruta([0] + [i + 1 for i in orden], m)
        # vecino más cercano a secas
        resto, ruta = set(range(1, 26)), [0]
        while resto:
            sig = min(resto, key=lambda j: (m[ruta[-1]][j], j))
            ruta.append(sig)
            resto.discard(sig)
        self.assertLessEqual(largo, geo.longitud_ruta(ruta, m) + 1e-9)

    def test_cerca_del_optimo_con_pocas_paradas(self):
        rnd = random.Random(7)
        origen = (40.4168, -3.7038)
        pts = [(40.40 + rnd.random() * 0.03, -3.72 + rnd.random() * 0.04) for _ in range(7)]
        m = geo._matriz([origen] + pts)
        mejor = min(geo.longitud_ruta([0] + list(p), m) for p in itertools.permutations(range(1, 8)))
        orden = geo.ordenar_ruta(origen, pts)
        largo = geo.longitud_ruta([0] + [i + 1 for i in orden], m)
        self.assertLessEqual(largo, mejor * 1.10)

    def test_casos_pequenos(self):
        self.assertEqual(geo.ordenar_ruta((0, 0), []), [])
        self.assertEqual(geo.ordenar_ruta((0, 0), [(1, 1)]), [0])


class TestEnlaces(unittest.TestCase):
    def pts(self, n):
        return [(40.40 + i * 0.001, -3.70 - i * 0.001) for i in range(n)]

    def test_google_25_paradas_en_tramos_de_9_mas_destino(self):
        urls = geo.enlaces_google((40.4168, -3.7038), self.pts(25))
        self.assertEqual(len(urls), 3)
        for u in urls:
            self.assertTrue(u.startswith("https://www.google.com/maps/dir/?api=1&origin="))
            self.assertIn("&travelmode=walking", u)
            self.assertLessEqual(len(u), 2048)
            self.assertLessEqual(u.count("%7C") + 1 if "waypoints=" in u else 0, 9)
        self.assertIn("%7C", urls[0])
        self.assertNotIn("|", urls[0])
        # el destino del primer tramo es el origen del segundo
        dest1 = urls[0].split("destination=")[1].split("&")[0]
        orig2 = urls[1].split("origin=")[1].split("&")[0]
        self.assertEqual(dest1, orig2)
        self.assertEqual(dest1, "%.6f,%.6f" % self.pts(25)[9])

    def test_google_movil_tramos_de_3(self):
        urls = geo.enlaces_google((40.4168, -3.7038), self.pts(8), max_intermedias=3)
        self.assertEqual(len(urls), 2)
        self.assertEqual(urls[0].count("%7C") + 1, 3)

    def test_google_una_parada_sin_waypoints(self):
        urls = geo.enlaces_google((40.4168, -3.7038), self.pts(1))
        self.assertEqual(len(urls), 1)
        self.assertNotIn("waypoints", urls[0])
        self.assertEqual(geo.enlaces_google((40, -3), []), [])

    def test_apple_un_enlace_por_tramo(self):
        urls = geo.enlaces_apple((40.4168, -3.7038), self.pts(3))
        self.assertEqual(len(urls), 3)
        self.assertIn("saddr=40.416800,-3.703800", urls[0])
        self.assertIn("daddr=40.400000,-3.700000", urls[0])
        self.assertIn("dirflg=w", urls[0])
        self.assertIn("saddr=40.400000,-3.700000", urls[1])


# ---------------------------------------------------------------------------

class TestRuta(Base):
    ORIGEN = {"nombre": "Mi base", "lat": 40.4168, "lon": -3.7038}

    def fichas(self):
        hoy = comun.hoy()
        return [ficha("v%d" % i, 40.4168 + 0.002 * (i + 1), -3.7038 + 0.001 * i, puntuacion=90 - i,
                      fecha_actualizacion=hoy, direccion="Calle %d" % i) for i in range(4)]

    def test_con_fossgis(self):
        red = self.con_red(Red(fossgis=resp(dato("fossgis_tramo.json"))))
        r = geo.construir_ruta(self.ORIGEN, self.fichas())
        self.assertEqual(r["metodo_tiempos"], "fossgis")
        self.assertEqual(len(red.de("routed-foot")), 4)
        self.assertTrue(all("%2C" not in u and "overview" not in u for u, _ in red.de("routed-foot")))
        p = r["paradas"][0]
        self.assertEqual(p["km_desde_anterior"], 1.16)    # 1155 m
        self.assertEqual(p["min_desde_anterior"], 16)     # 931,7 s
        self.assertEqual(r["total_min"], 64)
        self.assertEqual(sorted(r), sorted(["fecha", "origen", "paradas", "tramos_google", "tramos_apple",
                                            "total_km", "total_min", "metodo_tiempos"]))
        self.assertEqual(sorted(r["paradas"][0]), sorted(["orden", "id", "km_desde_anterior", "min_desde_anterior"]))
        self.assertEqual([p["orden"] for p in r["paradas"]], [1, 2, 3, 4])

    def test_si_fossgis_cae_se_estima_y_se_para(self):
        red = self.con_red(Red(fossgis=resp("", ok=False, status=429, muro=True, error="429")))
        r = geo.construir_ruta(self.ORIGEN, self.fichas())
        self.assertEqual(r["metodo_tiempos"], "estimado")
        self.assertEqual(len(red.de("routed-foot")), 1)     # no se insiste
        self.assertGreater(r["total_min"], 0)
        self.assertGreater(r["paradas"][0]["km_desde_anterior"], 0)

    def test_sin_red_no_pide_nada(self):
        red = self.con_red(Red())
        r = geo.construir_ruta(self.ORIGEN, self.fichas(), red=False)
        self.assertEqual(r["metodo_tiempos"], "estimado")
        self.assertEqual(red.llamadas, [])

    def preparar_leads(self):
        self.leads.mkdir(parents=True, exist_ok=True)
        (self.leads / "negocio.md").write_text(
            "# Negocio\n```json\n" + json.dumps({"nombre": "Yo", "pais": "ES", "base": BASE}) + "\n```\n", encoding="utf-8")
        comun.guardar_fichas(self.fichas() + [ficha("llamada", 40.418, -3.704, canal="llamada")])

    def correr(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = geo.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_orden_ruta_de_extremo_a_extremo(self):
        self.preparar_leads()
        self.con_red(Red(fossgis=resp(dato("fossgis_tramo.json"))))
        with mock.patch.dict(sys.modules, {"salidas": None}):      # sin salidas.py
            rc, out, _ = self.correr("ruta", "--max", "3", "--json")
        self.assertEqual(rc, 0)
        d = json.loads(out)
        self.assertEqual(len(d["ruta"]["paradas"]), 3)
        self.assertEqual(d["descartes"]["otro_canal"], 1)
        self.assertTrue(any("salidas" in a.lower() for a in d["avisos"]))
        fichero = pathlib.Path(d["fichero"])
        self.assertTrue(fichero.exists())
        self.assertEqual(fichero.name, "ruta-%s.json" % comun.hoy().replace("-", ""))
        self.assertEqual(json.loads(fichero.read_text(encoding="utf-8"))["origen"]["nombre"], "Yo")

    def test_llama_a_render_ruta_si_existe_salidas(self):
        self.preparar_leads()
        self.con_red(Red(fossgis=resp(dato("fossgis_tramo.json"))))
        falso = types.ModuleType("salidas")
        recibido = {}

        def render_ruta(ruta):
            recibido.update(ruta)
            return pathlib.Path("/tmp/ruta-falsa.html")
        falso.render_ruta = render_ruta
        with mock.patch.dict(sys.modules, {"salidas": falso}):
            rc, out, _ = self.correr("ruta")
        self.assertEqual(rc, 0)
        self.assertIn("/tmp/ruta-falsa.html", out)
        self.assertEqual(len(recibido["paradas"]), 4)

    def test_si_render_ruta_falla_la_ruta_se_guarda(self):
        self.preparar_leads()
        self.con_red(Red(fossgis=resp(dato("fossgis_tramo.json"))))
        falso = types.ModuleType("salidas")
        falso.render_ruta = mock.Mock(side_effect=RuntimeError("roto"))
        with mock.patch.dict(sys.modules, {"salidas": falso}):
            rc, out, _ = self.correr("ruta")
        self.assertEqual(rc, 0)
        self.assertIn("falló", out)
        self.assertTrue(list((self.leads / "salida").glob("ruta-*.json")))

    def test_sin_origen_es_fallo_2_y_sin_candidatas_avisa(self):
        self.leads.mkdir(parents=True, exist_ok=True)
        rc, out, _ = self.correr("ruta", "--sin-red")
        self.assertEqual(rc, 2)
        self.assertIn("base", out)
        self.preparar_leads()
        rc, out, _ = self.correr("ruta", "--sin-red", "--radio", "0.01")
        self.assertEqual(rc, 0)
        self.assertIn("No hay fichas", out)
        self.assertFalse(list((self.leads / "salida").glob("ruta-*.json")))

    def test_uso_incorrecto(self):
        rc, _, err = self.correr("ruta", "--max", "0")
        self.assertEqual(rc, 1)
        rc, _, _ = self.correr()
        self.assertEqual(rc, 1)

    def test_aviso_de_movil_con_mas_de_3(self):
        self.leads.mkdir(parents=True, exist_ok=True)
        (self.leads / "negocio.md").write_text("```json\n" + json.dumps({"base": BASE}) + "\n```", encoding="utf-8")
        hoy = comun.hoy()
        comun.guardar_fichas([ficha("m%d" % i, 40.4168 + 0.001 * (i + 1), -3.7038, fecha_actualizacion=hoy)
                              for i in range(6)])
        with mock.patch.dict(sys.modules, {"salidas": None}):
            rc, out, _ = self.correr("ruta", "--sin-red")
        self.assertIn("solo admite 3", out)
        with mock.patch.dict(sys.modules, {"salidas": None}):
            rc, out, _ = self.correr("ruta", "--sin-red", "--movil")
        self.assertNotIn("solo admite 3", out)


class TestComandoGeo(Base):
    def correr(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = geo.main(list(argv))
        return rc, out.getvalue()

    def test_geo_completo(self):
        self.leads.mkdir(parents=True, exist_ok=True)
        (self.leads / "negocio.md").write_text("```json\n" + json.dumps({"base": BASE}) + "\n```", encoding="utf-8")
        comun.guardar_fichas([
            ficha("a", direccion="Calle Mayor 1", municipio="Madrid", cp="28013"),
            ficha("b", 40.4268, -3.7038),
            ficha("c"),
        ])
        self.con_red(Red(carto=resp(dato("cartociudad_portal.txt"))))
        rc, out = self.correr("geo", "--json")
        self.assertEqual(rc, 0)
        d = json.loads(out)
        self.assertEqual(d["geocodificacion"]["geocodificadas"], 1)
        self.assertEqual(d["con_distancia"], 2)
        fs = {f["id"]: f for f in comun.cargar_fichas()}
        self.assertAlmostEqual(fs["a"]["distancia_km"], 0.08, delta=0.02)
        self.assertEqual(fs["b"]["distancia_km"], 1.11)
        self.assertEqual(fs["b"]["min_andando"], 19)
        self.assertIsNone(fs["c"]["distancia_km"])
        self.assertIn("procedencia", fs["a"])

    def test_sin_base_avisa(self):
        self.leads.mkdir(parents=True, exist_ok=True)
        comun.guardar_fichas([ficha("c")])
        rc, out = self.correr("geo", "--sin-red")
        self.assertEqual(rc, 2)
        self.assertIn("No sé dónde está tu base", out)

    def test_registrar_no_choca_si_ya_existe(self):
        import argparse
        ap = argparse.ArgumentParser()
        sub = ap.add_subparsers()
        sub.add_parser("ruta")
        geo.registrar(sub)       # no debe lanzar aunque «ruta» ya exista
        self.assertIsNotNone(ap.parse_args(["geo", "--sin-red"]).func)


if __name__ == "__main__":
    unittest.main()
