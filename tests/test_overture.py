"""Pruebas de fuentes/overture.py, sin red.
Datos grabados en tests/datos/overture/: cabecera.bin y directorio_raiz.bin son bytes reales del fichero
places.pmtiles de Overture (versión 2026-11-18.0); lugares.json son propiedades reales de una tesela de
València con nombres, teléfonos, emails y direcciones sustituidos por datos inventados;
taxonomia_valencia.json es la lista real de categorías vistas en unos 80.000 lugares.
Para probar el lector entero se monta en memoria un PMTiles pequeño con esas propiedades.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_overture -v
"""
import contextlib
import gzip
import io
import json
import os
import pathlib
import struct
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "fuentes"))
import comun  # noqa: E402
import overture  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "overture"
FIX = json.loads((DATOS / "lugares.json").read_text(encoding="utf-8"))
Z, X, Y, EXT = FIX["z"], FIX["x"], FIX["y"], FIX["extent"]
BUCKET_XML = ("<?xml version='1.0'?><ListBucketResult><CommonPrefixes><Prefix>release/2026-09-23.0/</Prefix>"
              "</CommonPrefixes><CommonPrefixes><Prefix>release/2026-11-18.0/</Prefix></CommonPrefixes>"
              "<CommonPrefixes><Prefix>release/2026-12-16.0/</Prefix></CommonPrefixes></ListBucketResult>")


# --- constructores de datos de prueba (el inverso de lo que lee overture.py) ---------------------

def _v(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _campo(num, wire, valor):
    k = _v((num << 3) | wire)
    if wire == 0:
        return k + _v(valor)
    return k + _v(len(valor)) + valor


def _zz(n):
    return (n << 1) ^ (n >> 63)


def mvt_de(lugares, extra_props=None):
    """MVT con una capa «place» y un punto por lugar. extra_props: dict de tipos raros a añadir al primero."""
    claves, valores, feats = [], [], []

    def idx(lista, x):
        if x not in lista:
            lista.append(x)
        return lista.index(x)

    for n, lg in enumerate(lugares):
        props = dict(lg["props"])
        if n == 0 and extra_props:
            props.update(extra_props)
        tags = b""
        for k, val in props.items():
            ki = idx(claves, k)
            vi = idx(valores, val if not isinstance(val, float) else ("d", val))
            tags += _v(ki) + _v(vi)
        px, py = lg["xy"]
        geom = _v((1 << 3) | 1) + _v(_zz(px)) + _v(_zz(py))
        feats.append(_campo(2, 2, _campo(2, 2, tags) + _campo(3, 0, 1) + _campo(4, 2, geom)))
    capa = _campo(1, 2, b"place") + b"".join(feats)
    capa += b"".join(_campo(3, 2, k.encode()) for k in claves)
    for val in valores:
        if isinstance(val, tuple):
            pv = _campo(3, 1, struct.pack("<d", val[1])) if False else _v((3 << 3) | 1) + struct.pack("<d", val[1])
        elif isinstance(val, bool):
            pv = _campo(7, 0, int(val))
        elif isinstance(val, int):
            pv = _campo(6, 0, _zz(val))
        else:
            pv = _campo(1, 2, str(val).encode())
        capa += _campo(4, 2, pv)
    capa += _campo(5, 0, EXT)
    return _campo(3, 2, capa)


def pmtiles_de(tiles):
    """PMTiles v3 mínimo en bytes. tiles: {(z,x,y): mvt_bytes}."""
    datos, entradas, off = b"", [], 0
    for (z, x, y), mvt in sorted(tiles.items(), key=lambda kv: overture.zxy_a_id(*kv[0])):
        g = gzip.compress(mvt)
        entradas.append((overture.zxy_a_id(z, x, y), off, len(g)))
        datos += g
        off += len(g)
    d = _v(len(entradas))
    ultimo = 0
    for tid, _o, _l in entradas:
        d += _v(tid - ultimo)
        ultimo = tid
    d += b"".join(_v(1) for _ in entradas) + b"".join(_v(l) for _, _o, l in entradas)
    d += b"".join(_v(o + 1) for _, o, _l in entradas)
    d = gzip.compress(d)
    cab = bytearray(127)
    cab[0:7] = b"PMTiles"
    cab[7] = 3
    cab[8:72] = struct.pack("<8Q", 127, len(d), 0, 0, 0, 0, 127 + len(d), len(datos))
    cab[72:96] = struct.pack("<3Q", len(entradas), len(entradas), len(entradas))
    cab[96], cab[97], cab[98], cab[99], cab[100], cab[101] = 1, 2, 2, 1, 0, 14
    return bytes(cab) + d + datos


class RedFalsa:
    """Sustituye a comun.http_get: sirve el PMTiles de memoria con rangos y el listado del bucket."""

    def __init__(self, pm=None, version="2026-12-16.0", versiones_sin_fichero=(), caido=False, ignora_rango=False):
        self.pm = pm
        self.version = version
        self.sin_fichero = set(versiones_sin_fichero)
        self.caido = caido
        self.ignora_rango = ignora_rango
        self.llamadas = []

    def __call__(self, url, **kw):
        self.llamadas.append((url, kw.get("rango")))
        R = comun.Respuesta
        if self.caido:
            return R(url=url, error="no se pudo conectar: simulado")
        if "s3.us-west-2.amazonaws.com" in url:
            return R(ok=True, status=200, texto=BUCKET_XML, url=url)
        if "tiles.overturemaps.org" in url:
            if any("/%s/" % v in url for v in self.sin_fichero) or self.pm is None:
                return R(status=404, url=url, error="HTTP 404")
            rango = kw.get("rango")
            if rango is None or self.ignora_rango:
                return R(ok=True, status=200, datos=self.pm, url=url)
            return R(ok=True, status=206, datos=self.pm[rango[0]:rango[1] + 1], url=url)
        return R(url=url, error="url inesperada en el test: %s" % url)


def lugares(n=None):
    return FIX["lugares"][:n] if n else list(FIX["lugares"])


def ll_de(lg):
    return overture.tesela_a_ll(Z, X, Y, lg["xy"][0], lg["xy"][1], EXT)


def bbox_tesela():
    s, o, n, e = overture._limites_tesela(Z, X, Y)
    return [s - 1e-4, o - 1e-4, n + 1e-4, e + 1e-4]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)

    def buscar(self, consulta, red):
        err = io.StringIO()
        with mock.patch.object(comun, "http_get", red), contextlib.redirect_stderr(err):
            out = list(overture.buscar(consulta))
        self.err = err.getvalue()
        return out


# --- bytes reales ---------------------------------------------------------------------------------

class TestFormatoReal(unittest.TestCase):
    def test_ids_hilbert(self):
        # valores de la especificación de PMTiles: z0 = 0, z1 recorre (0,0) (0,1) (1,1) (1,0)
        self.assertEqual([overture.zxy_a_id(0, 0, 0)] + [overture.zxy_a_id(1, x, y) for x, y in ((0, 0), (0, 1), (1, 1), (1, 0))],
                         [0, 1, 2, 3, 4])
        self.assertEqual(overture.zxy_a_id(2, 0, 0), 5)
        self.assertEqual(overture.zxy_a_id(14, 8175, 6233), 132824209)   # valor de la prueba real

    def test_cabecera_real(self):
        class L(overture.Lector):
            def _rango(self, ini, n):
                return (DATOS / "cabecera.bin").read_bytes()
        lec = L("x")
        h = lec.cabecera()
        self.assertEqual(h["tiles"], 3216596)
        self.assertEqual((h["minz"], h["maxz"], h["ic"], h["tc"], h["tt"]), (0, 14, 2, 2, 1))
        self.assertEqual(h["root"], (127, 3425))
        self.assertEqual(h["data"][0], 16384)

    def test_directorio_raiz_real_apunta_a_hojas(self):
        raiz = overture.leer_directorio(gzip.decompress((DATOS / "directorio_raiz.bin").read_bytes()))
        self.assertGreater(len(raiz), 100)
        e, hoja = overture.buscar_entrada(raiz, overture.zxy_a_id(14, 8175, 6233))
        self.assertIsNotNone(e)
        self.assertTrue(hoja, "la tesela de València debe estar en un directorio hoja")
        self.assertEqual([x[0] for x in raiz], sorted(x[0] for x in raiz))

    def test_cabecera_que_no_es_pmtiles(self):
        class L(overture.Lector):
            def _rango(self, ini, n):
                return b"<html>" + b"x" * 121
        lec = L("x")
        self.assertIsNone(lec.cabecera())
        self.assertIn("PMTiles", lec.error)


class TestMVT(unittest.TestCase):
    def test_ida_y_vuelta_y_tipos(self):
        mvt = mvt_de(lugares(2), extra_props={"confidence": 0.8125, "version": -7, "flag": True})
        capas = overture.decodificar_mvt(mvt)
        ext, feats = capas["place"]
        self.assertEqual((ext, len(feats)), (EXT, 2))
        props, xy = feats[0]
        self.assertEqual(xy, tuple(lugares()[0]["xy"]))
        self.assertAlmostEqual(props["confidence"], 0.8125)      # double
        self.assertEqual(props["version"], -7)                   # sint
        self.assertIs(props["flag"], True)                       # bool
        self.assertEqual(props["@name"], lugares()[0]["props"]["@name"])

    def test_coordenadas_de_tesela(self):
        lat, lon = overture.tesela_a_ll(14, 8175, 6233, 0, 0, 4096)
        self.assertTrue(39.46 < lat < 39.49 and -0.40 < lon < -0.35, (lat, lon))
        self.assertEqual(overture.ll_a_tesela(lat - 1e-6, lon + 1e-6, 14), (8175, 6233))


# --- registro crudo ------------------------------------------------------------------------------

class TestRegistro(unittest.TestCase):
    def reg(self, i, **cambios):
        lg = lugares()[i]
        props = dict(lg["props"])
        props.update(cambios)
        lat, lon = ll_de(lg)
        return overture.a_registro(props, lat, lon, "2026-11-18.0")

    def test_campos_basicos(self):
        r = self.reg(0)
        self.assertEqual((r["fuente"], r["metodo"], r["categoria"]), ("overture", "volcado", "dental_clinic"))
        self.assertEqual(r["nombre"], "Negocio de Ejemplo 1")
        self.assertEqual(r["telefono_1"], "+34905550110")
        self.assertEqual(r["email"], "contacto1@ejemplo1.example")
        self.assertEqual(r["web"], "https://www.ejemplo1.example/")
        self.assertEqual(r["redes"]["facebook"], "https://www.facebook.com/ejemplo1")
        self.assertEqual((r["municipio"], r["cp"], r["pais"]), ("Valencia", "46021", "ES"))
        self.assertAlmostEqual(r["confianza_fuente"], 0.983, places=3)
        self.assertEqual(r["fecha_dato"], "2026-11-11")
        self.assertIn("Overture Maps Foundation", r["atribucion"])
        self.assertIn("OpenStreetMap", r["atribucion"])
        self.assertIsNone(r["es_persona_fisica"])
        self.assertEqual(r["extra"]["origen"], ["Overture", "meta"])
        self.assertEqual(r["extra"]["estado"], "")                 # sin estado no es «abierto»
        self.assertEqual(r["extra"]["jerarquia"][0], "health_care")

    def test_web_que_es_red_va_a_redes(self):
        r = self.reg(0, websites=json.dumps(["https://www.instagram.com/negocio", "https://linktr.ee/negocio",
                                             "https://wa.me/34600000000", "https://www.propia.example/"]))
        self.assertEqual(r["web"], "https://www.propia.example/")
        self.assertEqual(set(r["redes"]), {"instagram", "linktree", "whatsapp", "facebook"})

    def test_solo_redes_no_deja_web(self):
        r = self.reg(0, websites=json.dumps(["https://m.facebook.com/negocio"]))
        self.assertNotIn("web", r)
        self.assertIn("facebook", r["redes"])

    def test_tipo_de_telefono_y_segundo_telefono(self):
        r = self.reg(0, phones=json.dumps(["+34600000001", "+34960000002", "+34900000003"]))
        self.assertEqual((r["telefono_1"], r["telefono_2"]), ("+34600000001", "+34960000002"))
        self.assertEqual(r["extra"]["tipo_telefono"], "movil")
        self.assertEqual([t["tipo"] for t in r["extra"]["telefonos"]], ["movil", "fijo", "especial"])

    def test_sin_telefono_ni_email(self):
        r = self.reg(5)
        self.assertNotIn("telefono_1", r)
        self.assertEqual(r["extra"]["tipo_telefono"], "")

    def test_campos_de_lista_rotos_no_tumban(self):
        r = self.reg(0, phones="{no es json", emails="", websites=None, addresses="[]")
        self.assertEqual(r["direccion"], "")
        self.assertNotIn("telefono_1", r)

    def test_sin_nombre_o_sin_id(self):
        lat, lon = ll_de(lugares()[0])
        p = dict(lugares()[0]["props"])
        p["@name"], p["names"] = "", "{}"
        self.assertIsNone(overture.a_registro(p, lat, lon, "v"))
        p = dict(lugares()[0]["props"])
        p["id"] = ""
        self.assertIsNone(overture.a_registro(p, lat, lon, "v"))


# --- filtros -------------------------------------------------------------------------------------

class TestFiltros(unittest.TestCase):
    def opc(self, **extra):
        return overture._opciones(extra)

    def test_valores_por_defecto(self):
        o = self.opc()
        self.assertEqual((o["max_teselas"], o["pausa"], o["confianza_min"], o["incluir_cerrados"]), (60, 0.15, 0.7, False))

    def test_opciones_desde_extra_con_coma_decimal(self):
        o = self.opc(max_teselas="12", pausa="0,5", confianza_min="0,5", incluir_cerrados="1", version_overture="2026-10-21.0")
        self.assertEqual((o["max_teselas"], o["pausa"], o["confianza_min"], o["incluir_cerrados"], o["version"]),
                         (12, 0.5, 0.5, True, "2026-10-21.0"))

    def test_confianza_y_cerrados(self):
        ok = lugares()[0]["props"]
        self.assertTrue(overture.pasa_filtros(ok, self.opc(), set(), ""))
        cerrado = lugares()[1]["props"]                                   # permanently_closed, confianza 0,5
        self.assertFalse(overture.pasa_filtros(cerrado, self.opc(), set(), ""))
        cerrado = dict(cerrado, confidence=0.95)
        self.assertFalse(overture.pasa_filtros(cerrado, self.opc(), set(), ""))
        self.assertTrue(overture.pasa_filtros(cerrado, self.opc(incluir_cerrados=1), set(), ""))
        baja = dict(ok, confidence=0.4)
        self.assertFalse(overture.pasa_filtros(baja, self.opc(), set(), ""))
        self.assertTrue(overture.pasa_filtros(baja, self.opc(confianza_min=0.3), set(), ""))
        sin = dict(ok)
        del sin["confidence"]
        self.assertFalse(overture.pasa_filtros(sin, self.opc(), set(), ""))

    def test_categoria_por_primaria_y_por_jerarquia(self):
        p = lugares()[0]["props"]                                         # dental_clinic dentro de health_care
        self.assertTrue(overture.pasa_filtros(p, self.opc(), {"dental_clinic"}, ""))
        self.assertTrue(overture.pasa_filtros(p, self.opc(), {"health_care"}, ""))
        self.assertFalse(overture.pasa_filtros(p, self.opc(), {"restaurant"}, ""))

    def test_texto_sin_categoria_busca_en_el_nombre(self):
        p = lugares()[0]["props"]
        self.assertTrue(overture.pasa_filtros(p, self.opc(), set(), "ejemplo 1"))
        self.assertFalse(overture.pasa_filtros(p, self.opc(), set(), "zapatos"))

    def test_pais(self):
        p = lugares()[0]["props"]
        self.assertTrue(overture.pasa_filtros(p, self.opc(), set(), "", pais="es"))
        self.assertFalse(overture.pasa_filtros(p, self.opc(), set(), "", pais="PT"))


# --- zona y teselas ------------------------------------------------------------------------------

class TestZona(unittest.TestCase):
    def test_bbox_gana(self):
        z = overture.zona_de({"bbox": [39.4, -0.4, 39.5, -0.3], "lat": 1, "lon": 1})
        self.assertEqual(z["bbox"], [39.4, -0.4, 39.5, -0.3])
        self.assertIsNone(z["radio_km"])

    def test_lat_lon_radio(self):
        z = overture.zona_de({"lat": 39.47, "lon": -0.37, "radio_km": 3})
        self.assertEqual(z["radio_km"], 3)
        s, o, n, e = z["bbox"]
        self.assertAlmostEqual(n - s, 2 * 3 / 111.32, places=4)
        self.assertGreater(e - o, n - s)                                  # a 39° un grado de longitud mide menos

    def test_lat_lon_sin_radio_usa_2_km(self):
        self.assertEqual(overture.zona_de({"lat": 39.47, "lon": -0.37})["radio_km"], 2.0)

    def test_zona_de_nominatim(self):
        zona = {"nombre": "X", "lat": 41.69, "lon": -0.91, "bbox": [41.45, -1.17, 41.93, -0.68]}
        z = overture.zona_de({"zona": zona})
        self.assertEqual(z["bbox"], zona["bbox"])
        z = overture.zona_de({"zona": zona, "radio_km": 1, "lat": 41.69, "lon": -0.91})
        self.assertEqual(z["radio_km"], 1)

    def test_sin_zona(self):
        self.assertIsNone(overture.zona_de({"texto": "dentistas"}))

    def test_teselas_cercanas_primero_y_circulo(self):
        z = overture.zona_de({"lat": 39.4699, "lon": -0.3763, "radio_km": 4})
        t = overture.teselas_de(z)
        self.assertGreater(len(t), 4)
        d = [comun.haversine_km(39.4699, -0.3763, *overture.tesela_a_ll(14, x, y, 2048, 2048, 4096)) for x, y in t]
        self.assertLess(d[0], 1.5)
        self.assertEqual(overture.ll_a_tesela(39.4699, -0.3763, 14), t[0])
        pequena = overture.teselas_de(overture.zona_de({"lat": 39.4699, "lon": -0.3763, "radio_km": 0.2}))
        self.assertLessEqual(len(pequena), 4)


# --- categorías ----------------------------------------------------------------------------------

class TestCategorias(unittest.TestCase):
    def test_dentista(self):
        claves = [c["clave"] for c in overture.categorias("dentista")]
        self.assertEqual(claves[0], "dental_clinic")
        self.assertIn("general_dentistry", claves)

    def test_sectores_pedidos(self):
        casos = {"restaurantes": "restaurant", "fontanero": "plumbing", "inmobiliaria": "real_estate_agent",
                 "peluquería": "hair_salon", "gestoría": "tax_service", "abogados": "attorney_or_law_firm",
                 "taller": "automotive_repair", "autoescuela": "driving_school", "farmacia": "pharmacy",
                 "hotel": "hotel", "gimnasio": "gym", "marketing": "marketing_agency", "cerrajero": "key_and_locksmith"}
        for texto, clave in casos.items():
            self.assertIn(clave, [c["clave"] for c in overture.categorias(texto)], texto)

    def test_formato_del_contrato(self):
        for c in overture.categorias("salud"):
            self.assertEqual(set(c), {"clave", "etiqueta", "n"})
            self.assertIsNone(c["n"])
        self.assertEqual(overture.categorias("health_care")[0]["clave"], "health_care")

    def test_clave_de_overture_sin_etiqueta_se_acepta(self):
        r = overture.categorias("funeral_service")
        self.assertEqual(r[0]["clave"], "funeral_service")

    def test_basura_y_vacio(self):
        self.assertEqual(overture.categorias(""), [])
        self.assertEqual(overture.categorias(None), [])
        self.assertEqual(overture.categorias("qwerty"), [])

    def test_todas_las_claves_empaquetadas_existen_en_overture(self):
        real = set(json.loads((DATOS / "taxonomia_valencia.json").read_text()))
        faltan = [c[0] for c in overture.CATEGORIAS if c[0] not in real]
        self.assertEqual(faltan, [])
        grupos = {c[2] for c in overture.CATEGORIAS}
        for g in ("Salud", "Hostelería", "Comercio", "Oficios", "Despachos", "Belleza", "Motor", "Educación"):
            self.assertIn(g, grupos)
        claves = [c[0] for c in overture.CATEGORIAS]
        self.assertEqual(len(claves), len(set(claves)))


# --- versión -------------------------------------------------------------------------------------

class TestVersion(Base):
    def pm(self):
        return pmtiles_de({(Z, X, Y): mvt_de(lugares())})

    def test_descubre_la_mas_nueva(self):
        red = RedFalsa(self.pm())
        with mock.patch.object(comun, "http_get", red):
            v, lec = overture.version_vigente()
        self.assertEqual(v, "2026-12-16.0")
        self.assertIn("/2026-12-16.0/places.pmtiles", lec.url)

    def test_si_la_nueva_aun_no_tiene_fichero_baja_a_la_anterior(self):
        red = RedFalsa(self.pm(), versiones_sin_fichero=["2026-12-16.0"])
        with mock.patch.object(comun, "http_get", red):
            v, _ = overture.version_vigente()
        self.assertEqual(v, "2026-11-18.0")

    def test_version_forzada(self):
        red = RedFalsa(self.pm())
        with mock.patch.object(comun, "http_get", red):
            v, _ = overture.version_vigente("2026-09-23.0")
        self.assertEqual(v, "2026-09-23.0")
        self.assertFalse(any("amazonaws" in u for u, _r in red.llamadas))

    def test_listado_caido_usa_la_ultima_conocida(self):
        pm = self.pm()

        def red(url, **kw):
            if "amazonaws" in url or "stac." in url:
                return comun.Respuesta(url=url, error="HTTP 503", status=503)
            return RedFalsa(pm)(url, **kw)
        with mock.patch.object(comun, "http_get", red):
            v, _ = overture.version_vigente()
        self.assertEqual(v, overture.VERSION_RESPALDO)

    def test_orden_de_versiones(self):
        k = overture._clave_version
        self.assertGreater(k("2026-09-23.1"), k("2026-09-23.0"))
        self.assertGreater(k("2026-11-18.0"), k("2026-10-21.0"))


# --- buscar de punta a punta -----------------------------------------------------------------------

class TestBuscar(Base):
    def red(self, **kw):
        return RedFalsa(pmtiles_de({(Z, X, Y): mvt_de(lugares())}), **kw)

    def consulta(self, **kw):
        c = {"bbox": bbox_tesela(), "limite": 100}
        c.update(kw)
        return c

    def test_filtros_por_defecto(self):
        out = self.buscar(self.consulta(), self.red())
        nombres = {r["nombre"] for r in out}
        # 7 lugares: el cerrado (2) y los de confianza 0,5 (3 y 4) quedan fuera
        self.assertEqual(len(out), 4, nombres)
        self.assertNotIn("Negocio de Ejemplo 2", nombres)
        self.assertNotIn("Negocio de Ejemplo 3", nombres)
        self.assertTrue(all(r["fuente"] == "overture" and r["id_fuente"] for r in out))
        self.assertTrue(all(r["extra"]["version_teselas"] == "2026-12-16.0" for r in out))

    def test_sin_filtros_salen_todos(self):
        out = self.buscar(self.consulta(extra={"confianza_min": 0, "incluir_cerrados": "1"}), self.red())
        self.assertEqual(len(out), 7)

    def test_dedupe_por_id(self):
        lg = lugares()
        dup = {"props": dict(lg[0]["props"]), "xy": lg[0]["xy"]}
        pm = pmtiles_de({(Z, X, Y): mvt_de(lg + [dup, dup]), (Z, X + 1, Y): mvt_de([dup])})
        out = self.buscar(self.consulta(bbox=[bbox_tesela()[0], bbox_tesela()[1], bbox_tesela()[2],
                                              bbox_tesela()[3] + 0.03]), RedFalsa(pm))
        ids = [r["id_fuente"] for r in out]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(out), 4)

    def test_categoria_por_clave_y_por_grupo(self):
        out = self.buscar(self.consulta(categorias=["dental_clinic"]), self.red())
        # una clave incluye a sus subtipos (general_dentistry cuelga de dental_clinic en la jerarquía)
        self.assertEqual(sorted(r["categoria"] for r in out), ["dental_clinic", "general_dentistry"])
        out = self.buscar(self.consulta(categorias=["general_dentistry"]), self.red())
        self.assertEqual([r["categoria"] for r in out], ["general_dentistry"])
        out = self.buscar(self.consulta(categorias=["health_care"]), self.red())
        self.assertEqual(sorted(r["categoria"] for r in out), ["dental_clinic", "general_dentistry"])

    def test_texto_libre_pasa_por_categorias(self):
        out = self.buscar(self.consulta(texto="dentista"), self.red())
        self.assertEqual(sorted(r["categoria"] for r in out), ["dental_clinic", "general_dentistry"])

    def test_limite(self):
        out = self.buscar(self.consulta(limite=2), self.red())
        self.assertEqual(len(out), 2)

    def test_radio_recorta_por_distancia(self):
        lat, lon = ll_de(lugares()[0])
        cerca = self.buscar({"lat": lat, "lon": lon, "radio_km": 0.05, "limite": 100,
                             "extra": {"confianza_min": 0, "incluir_cerrados": 1}}, self.red())
        todos = self.buscar({"bbox": bbox_tesela(), "limite": 100,
                             "extra": {"confianza_min": 0, "incluir_cerrados": 1}}, self.red())
        self.assertTrue(1 <= len(cerca) < len(todos))
        for r in cerca:
            self.assertLessEqual(comun.haversine_km(lat, lon, r["lat"], r["lon"]), 0.05 + 1e-6)

    def test_sin_zona_avisa_y_no_lanza(self):
        red = self.red()
        out = self.buscar({"texto": "dentistas"}, red)
        self.assertEqual(out, [])
        self.assertIn("zona", self.err)
        self.assertEqual(red.llamadas, [])
        self.assertEqual(comun.leer_jsonl(comun.ruta("intentos.jsonl"))[-1]["resultado"], "no_aplica")

    def test_tope_de_teselas_recorta_y_avisa(self):
        red = self.red()
        grande = [39.40, -0.45, 39.55, -0.25]                              # decenas de teselas
        out = self.buscar({"bbox": grande, "limite": 100, "extra": {"max_teselas": 3}}, red)
        pedidas = [r for u, r in red.llamadas if "tiles" in u and r and r[0] > 127 + 0]
        self.assertIn("tope es 3", self.err)
        self.assertEqual(overture.ULTIMO_INFORME["teselas_previstas"], 3)
        self.assertGreater(overture.ULTIMO_INFORME["teselas_zona"], 3)
        self.assertLessEqual(len(pedidas), 3 * 2)                          # directorio ya en memoria + datos
        self.assertLessEqual(len(out), 4)

    def test_pausa_y_cache_se_piden_a_comun(self):
        visto = []
        red = self.red()

        def espia(url, **kw):
            if "tiles." in url:
                visto.append(kw)
            return red(url, **kw)
        self.buscar(self.consulta(extra={"pausa": "0.4"}), espia)
        self.assertTrue(visto)
        self.assertTrue(all(kw["pausa"] == 0.4 and kw["cache_dias"] == overture.CACHE_DIAS and kw["binario"]
                            for kw in visto))
        self.assertTrue(all(kw["rango"] is not None for kw in visto))

    def test_red_caida_no_lanza_y_se_anota(self):
        out = self.buscar(self.consulta(), self.red(caido=True))
        self.assertEqual(out, [])
        self.assertIn("no responde", self.err)
        last = comun.leer_jsonl(comun.ruta("intentos.jsonl"))[-1]
        self.assertEqual((last["fuente"], last["resultado"]), ("overture", "error"))

    def test_servidor_que_ignora_rangos_se_detecta(self):
        out = self.buscar(self.consulta(), self.red(ignora_rango=True))
        self.assertEqual(out, [])
        self.assertIn("rango", overture.ULTIMO_INFORME["motivo"])

    def test_tesela_inexistente_no_es_error(self):
        pm = pmtiles_de({(Z, X + 5, Y): mvt_de(lugares())})
        out = self.buscar(self.consulta(), RedFalsa(pm))
        self.assertEqual(out, [])
        self.assertNotIn("falla", self.err)

    def test_anota_el_detalle_de_teselas(self):
        self.buscar(self.consulta(), self.red())
        f = [x for x in comun.leer_jsonl(comun.ruta("intentos.jsonl")) if x["etapa"] == "teselas"]
        self.assertEqual(len(f), 1)
        self.assertIn("2026-12-16.0", f[0]["motivo"])
        self.assertEqual(f[0]["n"], 4)


class TestInterfaz(unittest.TestCase):
    def test_meta_del_contrato(self):
        m = overture.META
        for k in ("id", "nombre", "familia", "paises", "da", "coste", "requiere", "por_defecto", "licencia",
                  "atribucion", "condiciones", "estado_prueba", "notas"):
            self.assertIn(k, m)
        self.assertEqual((m["id"], m["requiere"], m["por_defecto"]), ("overture", [], True))

    def test_registrar_anade_opciones_propias(self):
        import argparse
        ap = argparse.ArgumentParser()
        overture.registrar(ap)
        a = ap.parse_args(["--max-teselas", "9", "--incluir-cerrados", "--confianza-min", "0.5"])
        self.assertEqual((a.max_teselas, a.incluir_cerrados, a.confianza_min), (9, True, 0.5))
        self.assertIsNone(ap.parse_args([]).incluir_cerrados)

    def test_cz_la_descubre(self):
        import cz
        cz.descubrir_fuentes()
        self.assertIn("overture", cz.CATALOGO)


if __name__ == "__main__":
    unittest.main()
