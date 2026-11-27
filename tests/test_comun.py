"""Pruebas de scripts/comun.py, sin salir a internet.

La red se prueba contra un servidor local (127.0.0.1) levantado dentro del test; la zona se prueba con una
respuesta real de Nominatim grabada en tests/datos/comun/ (sin datos personales: es una ciudad).
Ejecutar: cd cazaleads && python3 -m unittest tests.test_comun -v
"""
import gzip
import http.server
import json
import os
import pathlib
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "comun"


class _Manejador(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _responder(self, status, cuerpo, tipo="text/plain; charset=utf-8", extra=None):
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        srv = self.server
        srv.contador[self.path] = srv.contador.get(self.path, 0) + 1
        srv.cabeceras_vistas = dict(self.headers)
        ruta = self.path.split("?")[0]
        if ruta == "/robots.txt":
            if srv.robots_modo == "500":
                return self._responder(500, b"error")
            if srv.robots_modo == "404":
                return self._responder(404, b"no")
            if srv.robots_modo == "retraso":
                return self._responder(200, b"User-agent: *\nCrawl-delay: 1\n")
            return self._responder(200, b"User-agent: *\nDisallow: /privado\n")
        if ruta == "/hola":
            return self._responder(200, "hola, qué tal".encode("utf-8"))
        if ruta == "/json":
            return self._responder(200, b'{"a": 1}', "application/json")
        if ruta == "/gz":
            return self._responder(200, gzip.compress(("x" * 5000).encode()), extra={"Content-Encoding": "gzip"})
        if ruta == "/grande":
            return self._responder(200, b"a" * 100_000)
        if ruta == "/rango":
            base = bytes(range(256)) * 4
            r = self.headers.get("Range")
            if r:
                ini, fin = r.replace("bytes=", "").split("-")
                parte = base[int(ini):int(fin) + 1]
                return self._responder(206, parte, "application/octet-stream")
            return self._responder(200, base, "application/octet-stream")
        if ruta == "/cf":
            return self._responder(403, b"<html><title>Just a moment...</title><body>Checking your browser</body></html>",
                                   "text/html")
        if ruta == "/captcha200":
            return self._responder(200, b"<html><body>Please complete the security check to continue</body></html>",
                                   "text/html")
        if ruta == "/429":
            return self._responder(429, b"slow down", extra={"Retry-After": "30"})
        if ruta == "/latin1":
            return self._responder(200, "camión".encode("latin-1"), "text/html; charset=iso-8859-1")
        if ruta == "/cabeceras":
            return self._responder(200, json.dumps(dict(self.headers)).encode(), "application/json")
        if ruta.startswith("/privado"):
            return self._responder(200, b"secreto")
        self._responder(404, b"no existe")

    def do_POST(self):
        srv = self.server
        n = int(self.headers.get("Content-Length") or 0)
        cuerpo = self.rfile.read(n)
        srv.contador["POST " + self.path] = srv.contador.get("POST " + self.path, 0) + 1
        self._responder(200, json.dumps({"tipo": self.headers.get("Content-Type"), "cuerpo": cuerpo.decode()}).encode(),
                        "application/json")


class _Servidor(http.server.ThreadingHTTPServer):
    daemon_threads = True


class BaseRed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _Servidor(("127.0.0.1", 0), _Manejador)
        cls.srv.contador = {}
        cls.srv.robots_modo = "ok"
        cls.hilo = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.hilo.start()
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name})
        self.env.start()
        self.addCleanup(self.env.stop)
        comun._reset_estado()
        self.srv.contador.clear()
        self.srv.robots_modo = "ok"


class TestRed(BaseRed):
    def test_get_basico_y_user_agent(self):
        r = comun.http_get(self.base + "/hola", robots=False)
        self.assertTrue(r.ok)
        self.assertEqual(r.status, 200)
        self.assertEqual(r.texto, "hola, qué tal")
        self.assertFalse(r.de_cache)
        self.assertEqual(self.srv.cabeceras_vistas.get("User-Agent"), comun.UA)

    def test_no_se_puede_falsear_el_user_agent(self):
        comun.http_get(self.base + "/hola", robots=False, cabeceras={"User-Agent": "Mozilla/5.0 Chrome"})
        self.assertEqual(self.srv.cabeceras_vistas.get("User-Agent"), comun.UA)

    def test_cabeceras_propias_se_envian(self):
        r = comun.http_get(self.base + "/cabeceras", robots=False, cabeceras={"Accept": "application/json"})
        self.assertEqual(r.json()["Accept"], "application/json")

    def test_cache_en_disco(self):
        r1 = comun.http_get(self.base + "/hola", robots=False)
        r2 = comun.http_get(self.base + "/hola", robots=False)
        self.assertFalse(r1.de_cache)
        self.assertTrue(r2.de_cache)
        self.assertEqual(r2.texto, r1.texto)
        self.assertEqual(self.srv.contador["/hola"], 1)
        self.assertTrue(list((pathlib.Path(self.tmp.name) / "cache").rglob("*.json")))

    def test_cache_cero_desactiva(self):
        comun.http_get(self.base + "/hola", robots=False, cache_dias=0)
        comun.http_get(self.base + "/hola", robots=False, cache_dias=0)
        self.assertEqual(self.srv.contador["/hola"], 2)

    def test_cache_caducada(self):
        comun.http_get(self.base + "/hola", robots=False)
        for f in (pathlib.Path(self.tmp.name) / "cache").rglob("*.json"):
            m = json.loads(f.read_text())
            m["ts"] = time.time() - 8 * 86400
            f.write_text(json.dumps(m))
        r = comun.http_get(self.base + "/hola", robots=False, cache_dias=7)
        self.assertFalse(r.de_cache)
        self.assertEqual(self.srv.contador["/hola"], 2)

    def test_params_distintos_no_comparten_cache(self):
        comun.http_get(self.base + "/hola", params={"a": 1}, robots=False)
        r = comun.http_get(self.base + "/hola", params={"a": 2}, robots=False)
        self.assertFalse(r.de_cache)
        self.assertEqual(self.srv.contador["/hola?a=2"], 1)

    def test_404_ok_false_y_se_cachea(self):
        r = comun.http_get(self.base + "/nada", robots=False)
        self.assertFalse(r.ok)
        self.assertEqual(r.status, 404)
        self.assertEqual(r.error, "HTTP 404")
        r2 = comun.http_get(self.base + "/nada", robots=False)
        self.assertTrue(r2.de_cache)
        self.assertFalse(r2.ok)

    def test_json(self):
        self.assertEqual(comun.http_get(self.base + "/json", robots=False).json(), {"a": 1})
        self.assertIsNone(comun.http_get(self.base + "/hola", robots=False).json())

    def test_gzip(self):
        r = comun.http_get(self.base + "/gz", robots=False)
        self.assertTrue(r.ok)
        self.assertEqual(r.texto, "x" * 5000)

    def test_rango(self):
        r = comun.http_get(self.base + "/rango", robots=False, rango=(10, 19), binario=True)
        self.assertEqual(r.status, 206)
        self.assertTrue(r.ok)
        self.assertEqual(r.datos, bytes(range(10, 20)))
        self.assertEqual(r.texto, "")

    def test_max_bytes_corta_y_no_cachea(self):
        r = comun.http_get(self.base + "/grande", robots=False, max_bytes=1000)
        self.assertEqual(len(r.datos), 1000)
        self.assertTrue(r.truncada)
        comun.http_get(self.base + "/grande", robots=False, max_bytes=1000)
        self.assertEqual(self.srv.contador["/grande"], 2)

    def test_max_bytes_con_gzip(self):
        r = comun.http_get(self.base + "/gz", robots=False, max_bytes=100)
        self.assertEqual(len(r.datos), 100)
        self.assertTrue(r.truncada)

    def test_codificacion_latin1(self):
        self.assertEqual(comun.http_get(self.base + "/latin1", robots=False).texto, "camión")

    def test_muro_cloudflare(self):
        r = comun.http_get(self.base + "/cf", robots=False)
        self.assertFalse(r.ok)
        self.assertTrue(r.muro)
        self.assertEqual(r.status, 403)
        self.assertIn("muro", r.error)

    def test_muro_con_status_200(self):
        r = comun.http_get(self.base + "/captcha200", robots=False)
        self.assertTrue(r.muro)
        self.assertFalse(r.ok)

    def test_muro_no_se_cachea_ni_se_reintenta(self):
        comun.http_get(self.base + "/cf", robots=False)
        r2 = comun.http_get(self.base + "/cf", robots=False)
        self.assertTrue(r2.muro)
        self.assertFalse(r2.de_cache)
        self.assertEqual(self.srv.contador["/cf"], 1, "tras un muro no se vuelve a llamar al servidor")

    def test_429_es_fallo_con_motivo_y_enfria_el_host(self):
        r = comun.http_get(self.base + "/429", robots=False)
        self.assertFalse(r.ok)
        self.assertTrue(r.muro)
        self.assertEqual(r.status, 429)
        self.assertIn("429", r.error)
        r2 = comun.http_get(self.base + "/hola", robots=False)
        self.assertFalse(r2.ok)
        self.assertNotIn("/hola", self.srv.contador)

    def test_pausa_minima_por_host(self):
        t0 = time.monotonic()
        comun.http_get(self.base + "/hola?a=1", robots=False, cache_dias=0, pausa=0.4)
        comun.http_get(self.base + "/hola?a=2", robots=False, cache_dias=0, pausa=0.4)
        comun.http_get(self.base + "/hola?a=3", robots=False, cache_dias=0, pausa=0.4)
        self.assertGreaterEqual(time.monotonic() - t0, 0.78)

    def test_la_cache_no_gasta_pausa(self):
        comun.http_get(self.base + "/hola", robots=False, pausa=2.0)
        t0 = time.monotonic()
        comun.http_get(self.base + "/hola", robots=False, pausa=2.0)
        self.assertLess(time.monotonic() - t0, 0.5)

    def test_robots_prohibe(self):
        r = comun.http_get(self.base + "/privado/x", robots=True, pausa=0)
        self.assertFalse(r.ok)
        self.assertTrue(r.robots)
        self.assertNotIn("/privado/x", self.srv.contador)
        self.assertFalse(comun.robots_permite(self.base + "/privado/x"))
        self.assertTrue(comun.robots_permite(self.base + "/hola"))

    def test_robots_permite_y_se_cachea_por_host(self):
        comun.http_get(self.base + "/hola?a=1", robots=True, pausa=0)
        comun.http_get(self.base + "/hola?a=2", robots=True, pausa=0)
        self.assertEqual(self.srv.contador["/robots.txt"], 1)

    def test_robots_inexistente_permite_todo(self):
        self.srv.robots_modo = "404"
        self.assertTrue(comun.robots_permite(self.base + "/privado/x"))

    def test_robots_ilegible_no_se_pide(self):
        self.srv.robots_modo = "500"
        r = comun.http_get(self.base + "/hola", robots=True, pausa=0)
        self.assertFalse(r.ok)
        self.assertTrue(r.robots)
        self.assertNotIn("/hola", self.srv.contador)

    def test_robots_servidor_caido_no_se_pide(self):
        self.assertFalse(comun.robots_permite("http://127.0.0.1:1/x"))

    def test_crawl_delay_sube_la_pausa(self):
        self.srv.robots_modo = "retraso"
        t0 = time.monotonic()
        comun.http_get(self.base + "/hola?a=1", robots=True, pausa=0, cache_dias=0)
        comun.http_get(self.base + "/hola?a=2", robots=True, pausa=0, cache_dias=0)
        self.assertGreaterEqual(time.monotonic() - t0, 0.9)

    def test_nunca_lanza(self):
        for url in ("http://127.0.0.1:1/", "ftp://x.es/a", "file:///etc/passwd", "", None, "no es una url", "http://"):
            r = comun.http_get(url, robots=False, timeout=2)
            self.assertFalse(r.ok, url)
            self.assertTrue(r.error, url)

    def test_post_form_json_y_cache(self):
        r = comun.http_post(self.base + "/eco", datos={"a": "1"})
        self.assertEqual(r.json()["cuerpo"], "a=1")
        self.assertEqual(r.json()["tipo"], "application/x-www-form-urlencoded")
        r2 = comun.http_post(self.base + "/eco", datos={"a": "1"})
        self.assertTrue(r2.de_cache)
        r3 = comun.http_post(self.base + "/eco", json_={"q": "ñ"})
        self.assertEqual(json.loads(r3.json()["cuerpo"]), {"q": "ñ"})
        self.assertEqual(r3.json()["tipo"], "application/json")
        r4 = comun.http_post(self.base + "/eco", datos={"a": "2"})
        self.assertFalse(r4.de_cache)
        self.assertEqual(self.srv.contador["POST /eco"], 3)


class TestMuro(unittest.TestCase):
    def test_es_muro(self):
        self.assertTrue(comun.es_muro("<title>Just a moment...</title>", 403))
        self.assertTrue(comun.es_muro("<title>Attention Required! | Cloudflare</title>", 403))
        self.assertTrue(comun.es_muro("", 429))
        self.assertTrue(comun.es_muro("<html>Request unsuccessful. Incapsula incident ID: 1</html>", 200))
        self.assertTrue(comun.es_muro("<html><body>Access Denied</body></html>", 403))
        self.assertFalse(comun.es_muro("<html><body><h1>Bar Pepe</h1></body></html>", 200))
        self.assertFalse(comun.es_muro("", 200))
        self.assertFalse(comun.es_muro(None, 200))
        self.assertFalse(comun.es_muro("x" * 200_000 + "just a moment", 200))

    def test_captcha_en_formulario_normal_no_es_muro(self):
        pagina = "<html><body>" + "<p>contenido</p>" * 400 + "<div class='g-recaptcha'>captcha</div></body></html>"
        self.assertFalse(comun.es_muro(pagina, 200))


class TestRutasYFicheros(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name + "/leads"})
        p.start()
        self.addCleanup(p.stop)
        self.dir = pathlib.Path(self.tmp.name)

    def test_dir_leads_y_ruta(self):
        d = comun.dir_leads()
        self.assertTrue(d.is_dir())
        r = comun.ruta("salida", "ruta.html")
        self.assertEqual(r, d / "salida" / "ruta.html")
        self.assertTrue((d / "salida").is_dir())
        self.assertEqual(comun.ruta(), d)

    def test_dir_leads_por_defecto_es_leads(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("CAZALEADS_DIR")
            cwd = os.getcwd()
            os.chdir(self.tmp.name)
            try:
                self.assertEqual(comun.dir_leads().resolve(), (self.dir / "leads").resolve())
            finally:
                os.chdir(cwd)

    def test_raiz_skill(self):
        self.assertEqual(comun.raiz_skill(), RAIZ)

    def test_jsonl_ida_y_vuelta(self):
        p = comun.ruta("a.jsonl")
        self.assertEqual(comun.escribir_jsonl(p, [{"n": "ñandú"}, {"n": 2}]), 2)
        comun.anadir_jsonl(p, {"n": 3})
        self.assertEqual([f["n"] for f in comun.leer_jsonl(p)], ["ñandú", 2, 3])
        self.assertIn("ñandú", p.read_text(encoding="utf-8"))
        self.assertEqual(list(p.parent.glob("*.tmp*")), [])

    def test_jsonl_tolera_ausente_y_lineas_rotas(self):
        self.assertEqual(comun.leer_jsonl(self.dir / "no.jsonl"), [])
        p = self.dir / "r.jsonl"
        p.write_text('{"a": 1}\n\nbasura\n{"a": 2}\n', encoding="utf-8")
        self.assertEqual(comun.leer_jsonl(p), [{"a": 1}, {"a": 2}])

    def test_escribir_jsonl_es_atomico(self):
        p = comun.ruta("b.jsonl")
        comun.escribir_jsonl(p, [{"a": 1}])

        class Malo:
            def __iter__(self):
                yield {"a": 2}
                raise RuntimeError("se corta")
        with self.assertRaises(RuntimeError):
            comun.escribir_jsonl(p, Malo())
        self.assertEqual(comun.leer_jsonl(p), [{"a": 1}])

    def test_csv_protege_formulas(self):
        p = comun.ruta("x.csv")
        filas = [{"nombre": "=HYPERLINK(\"http://x\")", "tel": "+34976555012", "nota": "-cmd", "lon": -0.88,
                  "web": "@SUM(A1)", "ok": "normal"}]
        comun.escribir_csv(p, filas, ["nombre", "tel", "nota", "lon", "web", "ok", "falta"])
        leidas = comun.leer_csv(p)
        self.assertEqual(len(leidas), 1)
        f = leidas[0]
        self.assertEqual(f["nombre"], "'=HYPERLINK(\"http://x\")")
        self.assertEqual(f["nota"], "'-cmd")
        self.assertEqual(f["web"], "'@SUM(A1)")
        self.assertEqual(f["tel"], "+34976555012")
        self.assertEqual(f["lon"], "-0.88")
        self.assertEqual(f["ok"], "normal")
        self.assertEqual(f["falta"], "")

    def test_csv_valores_raros(self):
        p = comun.ruta("y.csv")
        comun.escribir_csv(p, [{"a": None, "b": {"k": 1}, "c": True, "d": ["x"]}], ["a", "b", "c", "d"])
        f = comun.leer_csv(p)[0]
        self.assertEqual((f["a"], f["c"]), ("", "true"))
        self.assertEqual(json.loads(f["b"]), {"k": 1})

    def test_leer_csv_punto_y_coma_y_cp1252(self):
        p = self.dir / "z.csv"
        p.write_bytes("nombre;telefono\nPanadería Ñ;976 555 012\n".encode("cp1252"))
        f = comun.leer_csv(p)
        self.assertEqual(f, [{"nombre": "Panadería Ñ", "telefono": "976 555 012"}])
        self.assertEqual(comun.leer_csv(self.dir / "no.csv"), [])

    def test_fichas(self):
        self.assertEqual(comun.cargar_fichas(), [])
        n = comun.guardar_fichas([comun.ficha_nueva("A"), comun.ficha_nueva("B")])
        self.assertEqual(n, 2)
        self.assertEqual([f["nombre"] for f in comun.cargar_fichas()], ["A", "B"])
        self.assertTrue((comun.dir_leads() / "fichas.jsonl").exists())

    def test_leer_negocio(self):
        self.assertEqual(comun.leer_negocio(), {})
        comun.ruta("negocio.md").write_text("# Mi negocio\nTexto.\n\n```json\n{\"nombre\": \"Ñ\", \"pais\": \"ES\"}\n```\n",
                                            encoding="utf-8")
        self.assertEqual(comun.leer_negocio(), {"nombre": "Ñ", "pais": "ES"})
        comun.ruta("negocio.md").write_text("```json\n{roto\n```", encoding="utf-8")
        self.assertEqual(comun.leer_negocio(), {})

    def test_anotar_intento(self):
        comun.anotar_intento("buscar", "osm", "hit", n=5, segundos=1.234)
        comun.anotar_intento("buscar", "borme", "muro", motivo="403")
        f = comun.leer_jsonl(comun.ruta("intentos.jsonl"))
        self.assertEqual([x["resultado"] for x in f], ["hit", "muro"])
        self.assertEqual(f[0]["n"], 5)
        self.assertEqual(f[0]["segundos"], 1.23)
        self.assertEqual(f[1]["motivo"], "403")
        self.assertEqual(set(f[0]), {"fecha", "etapa", "fuente", "resultado", "motivo", "n", "segundos"})


class TestNormalizadores(unittest.TestCase):
    def test_hoy_ahora(self):
        self.assertRegex(comun.hoy(), r"^\d{4}-\d{2}-\d{2}$")
        self.assertRegex(comun.ahora(), r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}$")

    def test_sin_tildes(self):
        self.assertEqual(comun.sin_tildes("Camión, Ñandú, Güell"), "Camion, Nandu, Guell")
        self.assertEqual(comun.sin_tildes(None), "")

    def test_telefono_espana(self):
        casos = {
            "(+34) 976 55 50 12": ("+34976555012", "fijo"),
            "0034976555012": ("+34976555012", "fijo"),
            "976-555-012": ("+34976555012", "fijo"),
            "34 650 555 070": ("+34650555070", "movil"),
            "650555070": ("+34650555070", "movil"),
            "+34 711 234 567": ("+34711234567", "movil"),
            "+34 744 234 567": ("+34744234567", "movil"),
            "+34 751 234 567": ("+34751234567", "desconocido"),
            "700 123 456": ("+34700123456", "desconocido"),
            "902 123 456": ("+34902123456", "especial"),
            "900 123 456": ("+34900123456", "especial"),
            "901 123 456": ("+34901123456", "especial"),
            "803 123 456": ("+34803123456", "especial"),
            "tel:+34600111222": ("+34600111222", "movil"),
            "812 345 678": ("+34812345678", "fijo"),
            "976 55 50 12 / 976 55 50 13": ("+34976555012", "fijo"),
        }
        for entrada, (e164, tipo) in casos.items():
            r = comun.norm_telefono(entrada)
            self.assertIsNotNone(r, entrada)
            self.assertEqual((r["e164"], r["tipo"]), (e164, tipo), entrada)
        self.assertEqual(comun.norm_telefono("976 55 50 12")["nacional"], "976 555 012")

    def test_telefono_invalido(self):
        for malo in ("12345", "", None, "abc", "576555012", "+34 123", "00", "+0 12345678"):
            self.assertIsNone(comun.norm_telefono(malo), repr(malo))

    def test_telefono_otros_paises(self):
        r = comun.norm_telefono("+44 20 7946 0958")
        self.assertEqual((r["e164"], r["tipo"]), ("+442079460958", "desconocido"))
        r = comun.norm_telefono("00351 912 345 678", pais="PT")
        self.assertEqual((r["e164"], r["tipo"], r["nacional"]), ("+351912345678", "desconocido", "912345678"))
        self.assertIsNone(comun.norm_telefono("912 345 678", pais="PT"), "sin prefijo y fuera de España no se inventa")
        self.assertEqual(comun.norm_telefono("+34 976 555 012", pais="PT")["tipo"], "fijo")

    def test_dominio(self):
        casos = {
            "https://www.Ejemplo-Bar.example/carta?utm_source=ig#x": "ejemplo-bar.example",
            "http://shop.tienda.com.es:8080/a": "tienda.com.es",
            "Info@Mi-Tienda.CO.UK": "mi-tienda.co.uk",
            "www.pepe.es": "pepe.es",
            "https://app.pepe.com.mx/x": "pepe.com.mx",
            "barlola.wixsite.com/inicio": "barlola.wixsite.com",
            "https://www.facebook.com/barpepe/": "facebook.com",
            "mailto:hola@bar.es": "bar.es",
            "https://BÜCHER.example/": "xn--bcher-kva.example",
        }
        for entrada, esperado in casos.items():
            self.assertEqual(comun.norm_dominio(entrada), esperado, entrada)
        self.assertNotEqual(comun.norm_dominio("barlola.wixsite.com"), comun.norm_dominio("barluna.wixsite.com"))
        for malo in ("", None, "a@b", "192.168.1.1", "localhost", "no es dominio", "http://"):
            self.assertIsNone(comun.norm_dominio(malo), repr(malo))

    def test_agregadores_y_correos(self):
        self.assertTrue(comun.es_agregador("https://www.instagram.com/x"))
        self.assertTrue(comun.es_agregador("linktr.ee/bar"))
        self.assertFalse(comun.es_agregador("https://clinicapepe.es"))
        self.assertTrue(comun.es_correo_gratuito("juan@gmail.com"))
        self.assertTrue(comun.es_correo_gratuito("juan@hotmail.es"))
        self.assertTrue(comun.es_correo_gratuito("a@outlook.com"))
        self.assertTrue(comun.es_correo_gratuito("a@yahoo.co.uk"))
        self.assertFalse(comun.es_correo_gratuito("a@clinicapepe.es"))
        self.assertFalse(comun.es_correo_gratuito(""))

    def test_email_generico(self):
        for g in ("info@bar.es", "Contacto@bar.es", "hola@bar.es", "admin@bar.es", "info2@bar.es", "no-reply@bar.es"):
            self.assertTrue(comun.es_email_generico(g), g)
        for p in ("maria.lopez@bar.es", "pepe@bar.es", "", None, "sin-arroba"):
            self.assertFalse(comun.es_email_generico(p), repr(p))

    def test_url(self):
        casos = {
            "www.ejemplo.es/carta?utm_source=ig&id=3#x": "https://www.ejemplo.es/carta?id=3",
            "HTTP://Ejemplo.ES/": "http://ejemplo.es",
            "https://ejemplo.es:443/a": "https://ejemplo.es/a",
            "https://ejemplo.es:8080/a": "https://ejemplo.es:8080/a",
            "//ejemplo.es/x?fbclid=abc": "https://ejemplo.es/x",
            "https://user:clave@ejemplo.es/x": "https://ejemplo.es/x",
            "  <https://ejemplo.es/a>  ": "https://ejemplo.es/a",
            "https://ejemplo.es/?utm_medium=x": "https://ejemplo.es",
        }
        for entrada, esperado in casos.items():
            self.assertEqual(comun.norm_url(entrada), esperado, entrada)
        for malo in ("", None, "mailto:a@b.es", "tel:976555012", "javascript:void(0)", "ftp://x.es", "info@bar.es", "sinpunto"):
            self.assertIsNone(comun.norm_url(malo), repr(malo))

    def test_validar_cif(self):
        validos = {"B12345674": "B12345674", "b-12.345.674": "B12345674", "ESB12345674": "B12345674",
                   "12345678Z": "12345678Z", "X1234567L": "X1234567L", "Y1234567X": "Y1234567X"}
        for e, s in validos.items():
            self.assertEqual(comun.validar_cif(e), s, e)
        for malo in ("B12345675", "12345678A", "X1234567A", "", None, "ABC", "12345", "Z12345674"):
            self.assertIsNone(comun.validar_cif(malo), repr(malo))

    def test_cif_con_letra_de_control(self):
        # P, Q, R, S, N, W llevan letra; A, B, E, H llevan dígito; el resto, cualquiera de las dos.
        self.assertEqual(comun.validar_cif("Q2826000H"), "Q2826000H")      # Estado: letra
        self.assertEqual(comun.validar_cif("A28015865"), "A28015865")      # dígito
        self.assertIsNone(comun.validar_cif("Q28260005"))                  # dígito donde exige letra

    def test_nombre(self):
        casos = {
            "Talleres Mecánicos López, S.L.": ("talleres mecanicos lopez", "lopez"),
            "MESON DEL CIERZO SOCIEDAD LIMITADA.": ("meson cierzo", "meson cierzo"),
            "Reformas Beira S.L.U.": ("reformas beira", "beira"),
            "Taller Chapa y Pintura Ebro C.B.": ("taller chapa pintura ebro", "chapa pintura ebro"),
            "Panadería Horno S. Valero": ("panaderia horno san valero", "san valero"),
            "Carnicería Hnos. Gómez S.C.P.": ("carniceria hermanos gomez", "gomez"),
            "Cafetería Mª José & Hijos, S.A.": ("cafeteria maria jose hijos", "maria jose hijos"),
            "Bar El Rincón": ("bar rincon", "rincon"),
            "Bar": ("bar", "bar"),
        }
        for e, s in casos.items():
            self.assertEqual(comun.norm_nombre(e), s, e)
        self.assertEqual(comun.norm_nombre(""), ("", ""))
        self.assertEqual(comun.norm_nombre(None), ("", ""))
        # La forma jurídica solo se quita al final, no al principio.
        self.assertEqual(comun.norm_nombre("SL Motors Bar")[0], "sl motors bar")
        self.assertNotEqual(comun.norm_nombre("Clínica Dental Norte")[1], comun.norm_nombre("Gestoría Norte")[0])

    def test_haversine_y_geohash(self):
        d = comun.haversine_km(41.6488, -0.8891, 40.4168, -3.7038)   # Zaragoza - Madrid
        self.assertAlmostEqual(d, 274.7, delta=2.0)
        self.assertEqual(comun.haversine_km(41, -1, 41, -1), 0.0)
        self.assertEqual(comun.geohash(57.64911, 10.40744, 11), "u4pruydqqvj")   # ejemplo clásico
        self.assertEqual(len(comun.geohash(41.65, -0.88)), 7)
        self.assertEqual(comun.geohash(41.65, -0.88, 5), comun.geohash(41.65, -0.88, 7)[:5])

    def test_id_estable(self):
        a = comun.id_estable("tel:+34976555012", "dom:bar.es")
        self.assertRegex(a, r"^cz_[0-9a-f]{10}$")
        self.assertEqual(a, comun.id_estable("dom:bar.es", "tel:+34976555012"))
        self.assertEqual(a, comun.id_estable("dom:bar.es", "", None, "tel:+34976555012", "dom:bar.es"))
        self.assertNotEqual(a, comun.id_estable("dom:bar.es"))


class TestZona(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)
        self.real = (DATOS / "nominatim_zaragoza.json").read_text(encoding="utf-8")

    def test_respuesta_real_de_nominatim(self):
        fake = comun.Respuesta(ok=True, status=200, texto=self.real)
        with mock.patch.object(comun, "http_get", return_value=fake) as m:
            z = comun.resolver_zona("Zaragoza", "ES")
        self.assertEqual(z["nombre"], "Zaragoza")
        self.assertAlmostEqual(z["lat"], 41.6915847)
        self.assertAlmostEqual(z["lon"], -0.9101268)
        self.assertEqual(z["bbox"], [41.4516625, -1.1737289, 41.9314873, -0.6803895])   # sur, oeste, norte, este
        self.assertEqual((z["osm_id"], z["osm_type"], z["pais"]), (345740, "relation", "ES"))
        kw = m.call_args.kwargs
        self.assertEqual(kw["cache_dias"], 90)
        self.assertGreaterEqual(kw["pausa"], 1.0)
        self.assertFalse(kw["robots"])
        self.assertEqual(kw["params"]["countrycodes"], "es")
        self.assertEqual(kw["params"]["q"], "Zaragoza")
        self.assertEqual(comun.leer_jsonl(comun.ruta("intentos.jsonl"))[-1]["resultado"], "hit")

    def test_prefiere_una_zona_a_una_calle_con_el_mismo_nombre(self):
        # «Providencia, Santiago, Chile»: Nominatim da primero una calle y después la comuna (27-nov-2026)
        datos = [
            {"lat": "-33.48", "lon": "-70.74", "boundingbox": ["-33.4816", "-33.4814", "-70.7450", "-70.7449"],
             "category": "highway", "type": "residential", "addresstype": "road", "name": "Providencia",
             "osm_id": 1, "osm_type": "way", "address": {"country_code": "cl"}},
            {"lat": "-33.43", "lon": "-70.61", "boundingbox": ["-33.4498", "-33.4088", "-70.6363", "-70.5823"],
             "category": "boundary", "type": "administrative", "addresstype": "suburb", "name": "Providencia",
             "osm_id": 2, "osm_type": "relation", "address": {"country_code": "cl"}},
        ]
        fake = comun.Respuesta(ok=True, status=200, texto=json.dumps(datos))
        with mock.patch.object(comun, "http_get", return_value=fake) as m:
            z = comun.resolver_zona("Providencia, Santiago, Chile")
        self.assertEqual((z["osm_id"], z["osm_type"], z["pais"]), (2, "relation", "CL"))
        self.assertEqual(m.call_args.kwargs["params"]["limit"], 5)
        # si ninguno es zona, se queda el primero, como antes
        fake = comun.Respuesta(ok=True, status=200, texto=json.dumps(datos[:1]))
        with mock.patch.object(comun, "http_get", return_value=fake):
            self.assertEqual(comun.resolver_zona("Calle Providencia")["osm_id"], 1)

    def test_sin_resultados_error_y_muro(self):
        with mock.patch.object(comun, "http_get", return_value=comun.Respuesta(ok=True, status=200, texto="[]")):
            self.assertIsNone(comun.resolver_zona("Xyzzyplugh"))
        with mock.patch.object(comun, "http_get", return_value=comun.Respuesta(ok=False, status=403, muro=True, error="x")):
            self.assertIsNone(comun.resolver_zona("Zaragoza"))
        with mock.patch.object(comun, "http_get", return_value=comun.Respuesta(ok=True, status=200, texto="{no json")):
            self.assertIsNone(comun.resolver_zona("Zaragoza"))
        res = [i["resultado"] for i in comun.leer_jsonl(comun.ruta("intentos.jsonl"))]
        self.assertEqual(res, ["miss", "muro", "miss"])
        self.assertIsNone(comun.resolver_zona(""))

    def test_pais_solo_con_codigo_de_dos_letras(self):
        fake = comun.Respuesta(ok=True, status=200, texto=self.real)
        with mock.patch.object(comun, "http_get", return_value=fake) as m:
            comun.resolver_zona("Zaragoza", "España")
        self.assertNotIn("countrycodes", m.call_args.kwargs["params"])


class TestFichas(unittest.TestCase):
    def test_registro_crudo(self):
        r = comun.registro_crudo(nombre=" Bar Pepe ", fuente="osm", id_fuente=123, telefono_1="976 55 50 12")
        self.assertEqual((r["nombre"], r["id_fuente"]), ("Bar Pepe", "123"))
        self.assertEqual(r["fecha_captura"], comun.hoy())
        self.assertEqual(r["telefono_1"], "976 55 50 12", "los valores van como los da la fuente")
        r2 = comun.registro_crudo(nombre="X", fuente="f", id_fuente="1", fecha_captura="2026-01-01")
        self.assertEqual(r2["fecha_captura"], "2026-01-01")
        for faltan in ({"fuente": "f", "id_fuente": "1"}, {"nombre": "a", "id_fuente": "1"}, {"nombre": "a", "fuente": "f"},
                       {"nombre": " ", "fuente": "f", "id_fuente": "1"}):
            with self.assertRaises(ValueError):
                comun.registro_crudo(**faltan)

    def test_ficha_nueva_tiene_todos_los_campos_del_contrato(self):
        esperados = """id nombre alias categoria horario direccion cp municipio provincia pais lat lon telefono
        telefono_tipo telefonos email email_estado emails web dominio whatsapp redes razon_social cif
        direccion_social es_persona_fisica decisor senales auditoria_web fuentes procedencia confianza enlace
        posible_hermana distancia_km min_andando puntuacion razones canal canal_motivo canales_alternativos
        avisos_legales no_contactar no_contactar_motivo fecha_alta fecha_actualizacion estado_ficha""".split()
        f = comun.ficha_nueva("Bar Pepe")
        self.assertEqual(set(f), set(esperados))
        self.assertEqual(f["nombre"], "Bar Pepe")
        self.assertEqual(f["telefono"], "")
        self.assertIsNone(f["es_persona_fisica"])
        self.assertEqual(set(f["confianza"]), {"existencia", "telefono", "email", "web"})
        self.assertEqual(set(f["decisor"]), {"nombre", "cargo", "url", "fuente"})
        json.dumps(f)
        self.assertIsNot(comun.ficha_nueva("a")["alias"], comun.ficha_nueva("b")["alias"])

    def test_fijar_primer_valor_y_procedencia(self):
        f = comun.ficha_nueva("X")
        self.assertTrue(comun.fijar(f, "telefono", "+34976555012", fuente="osm", url="https://osm.org/n/1",
                                    metodo="api", fecha="2026-11-01"))
        self.assertEqual(f["telefono"], "+34976555012")
        p = f["procedencia"]["telefono"]
        self.assertEqual(len(p), 1)
        self.assertEqual({k: p[0][k] for k in ("valor", "fuente", "url", "fecha", "metodo")},
                         {"valor": "+34976555012", "fuente": "osm", "url": "https://osm.org/n/1", "fecha": "2026-11-01",
                          "metodo": "api"})
        self.assertGreater(p[0]["confianza"], 0)
        self.assertEqual(f["confianza"]["telefono"], p[0]["confianza"])

    def test_fijar_solo_sustituye_si_mejora_pero_siempre_anota(self):
        f = comun.ficha_nueva("X")
        comun.fijar(f, "telefono", "+34976000001", fuente="web", confianza=0.8)
        # Peor: no cambia el valor, pero la procedencia queda
        self.assertFalse(comun.fijar(f, "telefono", "+34976000002", fuente="osm", confianza=0.5))
        self.assertEqual(f["telefono"], "+34976000001")
        self.assertEqual([e["valor"] for e in f["procedencia"]["telefono"]], ["+34976000001", "+34976000002"])
        # Igual: tampoco cambia (hace falta que sea mayor)
        self.assertFalse(comun.fijar(f, "telefono", "+34976000003", fuente="maps", confianza=0.8))
        self.assertEqual(f["telefono"], "+34976000001")
        # Mejor: sustituye
        self.assertTrue(comun.fijar(f, "telefono", "+34976000004", fuente="manual", confianza=0.95))
        self.assertEqual(f["telefono"], "+34976000004")
        self.assertEqual(f["confianza"]["telefono"], 0.95)
        self.assertEqual(len(f["procedencia"]["telefono"]), 4)

    def test_fijar_mismo_valor_no_cuenta_como_cambio(self):
        f = comun.ficha_nueva("X")
        comun.fijar(f, "web", "https://a.es", fuente="osm", confianza=0.5)
        self.assertFalse(comun.fijar(f, "web", "https://a.es", fuente="web", confianza=0.9))
        self.assertEqual(len(f["procedencia"]["web"]), 2)

    def test_fijar_no_repite_una_anotacion_identica(self):
        f = comun.ficha_nueva("X")
        for _ in range(3):
            comun.fijar(f, "email", "a@bar.es", fuente="web", url="u", fecha="2026-11-01", confianza=0.8)
        self.assertEqual(len(f["procedencia"]["email"]), 1)

    def test_fijar_vacio_no_hace_nada(self):
        f = comun.ficha_nueva("X")
        for v in (None, "", [], {}):
            self.assertFalse(comun.fijar(f, "telefono", v, fuente="osm"))
        self.assertEqual(f["procedencia"], {})
        self.assertFalse(comun.fijar(None, "telefono", "1", fuente="osm"))

    def test_fijar_confianza_por_defecto_usa_priores(self):
        hoy = comun.hoy()
        web = comun.confianza_por_defecto("telefono", "web", "scrape_estructurado", hoy)
        osm = comun.confianza_por_defecto("telefono", "osm", "api", hoy)
        self.assertAlmostEqual(web, 0.85 * 0.9, places=3)
        self.assertAlmostEqual(osm, 0.65, places=3)
        self.assertEqual(comun.confianza_por_defecto("telefono", "borme", "api", hoy), 0.0)   # BORME no da teléfonos
        self.assertAlmostEqual(comun.confianza_por_defecto("cif", "borme", "api", hoy), 0.95, places=3)
        self.assertEqual(comun.confianza_por_defecto("telefono", "fuente_rara", "api", hoy), 0.4)
        self.assertLess(comun.confianza_por_defecto("telefono", "osm", "inferido", hoy), osm)
        vieja = comun.confianza_por_defecto("telefono", "osm", "api", "2024-01-01")
        self.assertLess(vieja, osm)
        self.assertGreaterEqual(vieja, 0.2 * 0.65 - 1e-9)       # el decaimiento tiene suelo de 0,2
        self.assertLessEqual(comun.confianza_por_defecto("telefono", "manual", "manual", hoy), 0.99)

    def test_fijar_por_defecto_web_gana_a_osm_y_borme_no_pisa(self):
        f = comun.ficha_nueva("X")
        comun.fijar(f, "telefono", "+34976000001", fuente="osm")
        self.assertTrue(comun.fijar(f, "telefono", "+34976000002", fuente="web", metodo="scrape_estructurado"))
        self.assertFalse(comun.fijar(f, "telefono", "+34976000003", fuente="borme"))
        self.assertEqual(f["telefono"], "+34976000002")
        self.assertEqual(len(f["procedencia"]["telefono"]), 3)

    def test_fijar_valor_actual_sin_procedencia_se_considera_flojo(self):
        f = comun.ficha_nueva("X")
        f["telefono"] = "+34976000009"
        self.assertTrue(comun.fijar(f, "telefono", "+34976000001", fuente="osm"))

    def test_fijar_con_dict_y_campos_no_escalares(self):
        f = comun.ficha_nueva("X")
        self.assertTrue(comun.fijar(f, "decisor", {"nombre": "Ana", "cargo": "gerente", "url": "", "fuente": "web"},
                                    fuente="web", metodo="regex"))
        self.assertEqual(f["decisor"]["cargo"], "gerente")
        self.assertTrue(comun.fijar(f, "redes", {"instagram": "bar"}, fuente="web"))
        self.assertEqual(f["redes"], {"instagram": "bar"})


if __name__ == "__main__":
    unittest.main()
