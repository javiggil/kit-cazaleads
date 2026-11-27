"""Pruebas de fuentes/digital.py, sin red.

Datos: tests/datos/digital/. Son respuestas REALES recortadas del 22-nov-2026 (lista Tranco, meta.json y
products.json de Shopify, Store API y /wp-json/ de WooCommerce, home de PrestaShop, API de GitHub, feed de
Product Hunt), con nombres, dominios, productos y emails sustituidos por ejemplos y sin autores del feed.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_digital -v
"""
import datetime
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
import digital  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "digital"


def leer(n):
    return (DATOS / n).read_text(encoding="utf-8")


def jleer(n):
    return json.loads(leer(n))


def resp(texto="", ok=True, status=200, cab=None, url="https://x.example/", muro=False, robots=False,
         truncada=False):
    if not isinstance(texto, str):
        texto = json.dumps(texto)
    return comun.Respuesta(ok=ok, status=status, texto=texto, datos=texto.encode("utf-8"),
                           cabeceras={k.lower(): v for k, v in (cab or {}).items()}, url=url, muro=muro,
                           robots=robots, truncada=truncada)


def fallo(status=404, **kw):
    return resp("", ok=False, status=status, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(digital.time, "sleep", lambda s: None)
        q.start()
        self.addCleanup(q.stop)

    def con_red(self, enrutador, fn, *a, **kw):
        """Ejecuta fn con comun.http_get sustituido por enrutador(url, **kwargs) -> Respuesta."""
        self.peticiones = []

        def falso(url, **kwargs):
            self.peticiones.append((url, kwargs))
            return enrutador(url, **kwargs)
        with mock.patch.object(comun, "http_get", side_effect=falso):
            return fn(*a, **kw)


class TestLista(Base):
    def test_tranco_filtra_tld_y_quita_crlf(self):
        filas = digital.parsear_tranco(leer("tranco_muestra.csv"), "es")
        doms = [d for _, d in filas]
        self.assertIn("tiendasmgi.es", doms)
        self.assertNotIn("google.com", doms)
        self.assertTrue(all(not d.endswith("\r") for d in doms))
        self.assertEqual(filas, sorted(filas))

    def test_candidatos_quitan_ruido(self):
        cands = digital._candidatos(leer("tranco_muestra.csv"), "tranco", "es", [], 1, 10**7)
        doms = [d for _, d, _ in cands]
        for ruido in ("administracionelectronica.gob.es", "eldiario.es", "blogspot.com.es", "clave.gob.es"):
            self.assertNotIn(ruido, doms)
        self.assertIn("tienda-solar.es", doms)
        self.assertEqual(len(doms), len(set(doms)))

    def test_palabras_y_rango(self):
        cands = digital._candidatos(leer("tranco_muestra.csv"), "tranco", "es", ["tienda"], 100_000, 10**7)
        doms = [d for _, d, _ in cands]
        self.assertNotIn("tiendasmgi.es", doms)      # rango 89716 < 100000
        self.assertIn("tienda-solar.es", doms)
        self.assertNotIn("bikeshop.es", doms)        # no contiene «tienda»

    def test_dominio_candidato(self):
        self.assertEqual(digital.dominio_candidato("www.mitienda.es", "es"), "mitienda.es")
        self.assertIsNone(digital.dominio_candidato("algo.gob.es", "es"))
        self.assertIsNone(digital.dominio_candidato("mitienda.com", "es"))
        self.assertIsNone(digital.dominio_candidato("xxx-video.es", "es"))
        self.assertEqual(digital.dominio_candidato("sub.mitienda.es", "es"), "mitienda.es")

    def test_majestic(self):
        csv = ("GlobalRank,TldRank,Domain,TLD,RefSubNets,RefIPs,IDN_Domain,IDN_TLD,PrevGlobalRank,PrevTldRank\r\n"
               "1,1,google.com,com,1,1,google.com,com,1,1\r\n"
               "50000,120,mitienda.es,es,10,10,mitienda.es,es,60000,150\r\n"
               "60000,130,otra.es,es,5,5,otra.es,es,59000,128\r\n")
        filas = digital.parsear_majestic(csv, "es")
        self.assertEqual([f[1] for f in filas], ["mitienda.es", "otra.es"])
        self.assertEqual(filas[0][2], {"tld_rank": 120, "rango_previo": 60000})
        self.assertEqual(digital.parsear_majestic("cabecera,rara\n1,2\n", "es"), [])

    def test_cargar_tranco_usa_list_id(self):
        def red(url, **kw):
            if "api/lists" in url:
                return resp({"list_id": "46YLX", "available": True})
            return resp(leer("tranco_muestra.csv"), url=url)
        with mock.patch.object(comun, "http_get", side_effect=lambda u, **k: red(u, **k)):
            texto, url, atrib, lic, err = digital._cargar_lista("tranco")
        self.assertEqual(err, "")
        self.assertTrue(url.endswith("/download/46YLX/1000000"))
        self.assertIn("46YLX", atrib)

    def test_cargar_tranco_id_raro(self):
        with mock.patch.object(comun, "http_get", return_value=resp({"list_id": "../x", "available": True})):
            *_, err = digital._cargar_lista("tranco")
        self.assertIn("no valido", err)


class TestHuellas(unittest.TestCase):
    def test_shopify_por_cdn_y_por_cabecera(self):
        p, ev = digital.detectar_plataforma({}, leer("shopify_home.html"))
        self.assertEqual(p, "shopify")
        p, _ = digital.detectar_plataforma(jleer("shopify_home_cabeceras.json"), "<html></html>")
        self.assertEqual(p, "shopify")

    def test_prestashop_real(self):
        self.assertEqual(digital.detectar_plataforma({}, leer("prestashop_home.html"))[0], "prestashop")

    def test_woocommerce_exige_dos_huellas(self):
        self.assertEqual(digital.detectar_plataforma({}, "x /wp-content/ y woocommerce")[0], "woocommerce")
        self.assertEqual(digital.detectar_plataforma({}, "solo /wp-content/ aqui")[0], "")

    def test_magento_no_confunde_image(self):
        self.assertEqual(digital.detectar_plataforma({}, '<img src="image/x.png"> mage/cookies')[0], "")
        self.assertEqual(digital.detectar_plataforma({}, "require Magento_Catalog/js")[0], "magento")

    def test_wix_y_squarespace_marcan_sin_contrastar(self):
        p, ev = digital.detectar_plataforma({}, '<script src="https://static.wixstatic.com/x.js">')
        self.assertEqual(p, "wix")
        self.assertIn("sin contrastar", ev[0])
        self.assertNotIn("wix", digital.PLATAFORMAS_TIENDA)

    def test_senales_home(self):
        s = digital.senales_home("<script>fbq('init')</script> cdn.judge.me/x klaviyo.com")
        self.assertTrue(s["pixel_meta"])
        self.assertEqual(s["resenas"], "judge.me")
        self.assertEqual(s["email_marketing"], "klaviyo")
        s = digital.senales_home("<html>nada</html>")
        self.assertFalse(s["pixel_meta"])
        self.assertEqual(s["resenas"], "")

    def test_titulo(self):
        self.assertEqual(digital.titulo_home(leer("shopify_home.html")), "Tienda A")
        self.assertEqual(digital.titulo_home("<title>Mi tienda | Ropa</title>"), "Mi tienda")
        self.assertEqual(digital.titulo_home("<html></html>"), "")


class TestDatosDeTienda(unittest.TestCase):
    def test_meta_shopify(self):
        m = digital.parsear_meta_shopify(jleer("shopify_meta.json"))
        self.assertEqual(m["nombre"], "Tienda A")
        self.assertEqual(m["pais"], "ES")
        self.assertEqual(m["productos"], 76)
        self.assertEqual(m["colecciones"], 115)
        self.assertIsNone(digital.parsear_meta_shopify({"x": 1}))
        self.assertIsNone(digital.parsear_meta_shopify([]))

    def test_resumen_catalogo(self):
        c = digital.resumen_catalogo(jleer("shopify_products.json"))
        self.assertEqual(c["n_muestra"], 3)
        self.assertEqual(c["creado_min"], "2024-10-24")
        self.assertEqual(c["creado_max"], "2026-08-26")
        self.assertEqual(c["pct_disponible"], 50)
        self.assertIsNone(digital.resumen_catalogo({"products": []}))

    def test_wp_json_cortado_se_lee_por_regex(self):
        txt = leer("wp_json_cortado.txt")
        with self.assertRaises(ValueError):
            json.loads(txt)
        ij = digital.interpretar_wp(txt)
        self.assertTrue(ij["tiene_wc"])
        self.assertIn("jetpack/v4", ij["namespaces"])
        self.assertFalse(ij["pixel_meta"])

    def test_wp_namespaces_delatan_plugins(self):
        ij = digital.interpretar_wp({"name": "X", "namespaces": ["wp/v2", "pys/v1", "mailin/v1"]})
        self.assertTrue(ij["pixel_meta"])
        self.assertEqual(ij["email_marketing"], "brevo")
        self.assertFalse(ij["tiene_wc"])
        self.assertIsNone(digital.interpretar_wp("sin namespaces"))


class TestSenales(unittest.TestCase):
    HOY = "2026-11-22"

    def base(self, **kw):
        info = {"plataforma": "shopify", "productos": 76, "catalogo": None, "home": digital.senales_home("x"),
                "ecommerce_visible": True, "contrasena": False}
        info.update(kw)
        return info

    def nombres(self, info):
        return {s["senal"]: s for s in digital.construir_senales(info, "https://t.example/", self.HOY)}

    def test_creciente(self):
        cat = {"n_muestra": 76, "creado_min": "2024-01-01", "creado_max": "2026-11-10", "actualizado_max": "2026-11-20"}
        n = self.nombres(self.base(catalogo=cat))
        self.assertIn("catalogo_creciente", n)
        self.assertNotIn("catalogo_parado", n)
        self.assertEqual(n["catalogo_creciente"]["peso"], 8)

    def test_parado(self):
        cat = {"n_muestra": 76, "creado_min": "2020-01-01", "creado_max": "2025-01-10", "actualizado_max": "2025-03-01"}
        n = self.nombres(self.base(catalogo=cat))
        self.assertIn("catalogo_parado", n)
        self.assertNotIn("catalogo_creciente", n)

    def test_muestra_parcial_se_dice(self):
        cat = {"n_muestra": 250, "creado_min": "2026-10-01", "creado_max": "2026-11-20", "actualizado_max": "2026-11-21"}
        n = self.nombres(self.base(productos=5000, catalogo=cat))
        self.assertIn("muestra de 250", n["catalogo_creciente"]["valor"])
        self.assertNotIn("tienda_nueva", n)      # con muestra parcial no se afirma que la tienda sea nueva

    def test_tienda_nueva(self):
        cat = {"n_muestra": 20, "creado_min": "2026-05-01", "creado_max": "2026-11-01", "actualizado_max": "2026-11-01"}
        self.assertIn("tienda_nueva", self.nombres(self.base(productos=20, catalogo=cat)))

    def test_ausencias_solo_con_home_completa(self):
        self.assertIn("sin_resenas", self.nombres(self.base()))
        self.assertNotIn("sin_resenas", self.nombres(self.base(ecommerce_visible=False)))
        home = digital.senales_home("judge.me fbq( klaviyo")
        n = self.nombres(self.base(home=home))
        for s in ("sin_resenas", "sin_pixel_meta", "sin_email_marketing"):
            self.assertNotIn(s, n)

    def test_ausencias_respetan_wp(self):
        n = self.nombres(self.base(plataforma="woocommerce", pixel_wp=True, email_wp="brevo"))
        self.assertNotIn("sin_pixel_meta", n)
        self.assertNotIn("sin_email_marketing", n)

    def test_senal_cumple_esquema(self):
        for s in self.nombres(self.base()).values():
            for k in ("senal", "valor", "peso", "evidencia_url", "fuente", "fecha", "caduca"):
                self.assertIn(k, s)
            self.assertEqual(s["caduca"], "2027-02-20")


def enrutador_shopify(url, **kw):
    if url.endswith("/meta.json"):
        return resp(leer("shopify_meta.json"), url=url)
    if url.endswith("/products.json"):
        return resp(leer("shopify_products.json"), url=url)
    if url.endswith("/") and url.count("/") == 3:
        return resp(leer("shopify_home.html"), cab={"powered-by": "Shopify"}, url="https://tienda-a.es/")
    return fallo()


class TestSondeo(Base):
    def test_shopify_completo(self):
        info, motivo = self.con_red(enrutador_shopify, digital._sondear_dominio, "tienda-a.es", "2026-11-22")
        self.assertEqual(motivo, "")
        self.assertEqual(info["plataforma"], "shopify")
        self.assertEqual(info["productos"], 76)
        self.assertEqual(info["catalogo"]["n_muestra"], 3)
        self.assertEqual(info["origen"], "https://tienda-a.es")
        self.assertFalse(info["avisos"])

    def test_shopify_limita_products(self):
        def red(url, **kw):
            if url.endswith("/products.json"):
                return resp("local_rate_limited", ok=False, status=429, muro=True, url=url)
            return enrutador_shopify(url, **kw)
        info, _ = self.con_red(red, digital._sondear_dominio, "tienda-a.es", "2026-11-22")
        self.assertIsNone(info["catalogo"])
        self.assertEqual(info["productos"], 76)          # meta.json sigue valiendo
        self.assertTrue(any("429" in a for a in info["avisos"]))
        # una sola peticion a products.json: no se reintenta
        self.assertEqual(sum(1 for u, _k in self.peticiones if u.endswith("/products.json")), 1)

    def test_catalogo_false_no_pide_products(self):
        self.con_red(enrutador_shopify, digital._sondear_dominio, "tienda-a.es", "2026-11-22", False)
        self.assertFalse(any(u.endswith("/products.json") for u, _k in self.peticiones))

    def test_products_con_pausa_larga(self):
        self.con_red(enrutador_shopify, digital._sondear_dominio, "tienda-a.es", "2026-11-22")
        kw = [k for u, k in self.peticiones if u.endswith("/products.json")][0]
        self.assertGreaterEqual(kw["pausa"], 5)
        self.assertEqual(kw["params"]["limit"], 250)

    def test_woocommerce_confirmado(self):
        home = "<html><link href='/wp-content/x.css'> woocommerce </html>"

        def red(url, **kw):
            if "/wp-json/wc/store/products" in url:
                return resp(leer("woo_products.json"), cab=jleer("woo_cabeceras.json"), url=url)
            if url.endswith("/wp-json/"):
                return resp(leer("wp_json_cortado.txt"), url=url, truncada=True)
            return resp(home, url="https://tienda-b.es/")
        info, _ = self.con_red(red, digital._sondear_dominio, "tienda-b.es", "2026-11-22")
        self.assertEqual(info["plataforma"], "woocommerce")
        self.assertTrue(info["confirmada"])
        self.assertEqual(info["productos"], 1427)
        self.assertTrue(info["wp"]["tiene_wc"])

    def test_wordpress_sin_tienda_se_degrada(self):
        home = "<html>wp-content ... el plugin woocommerce es bueno</html>"

        def red(url, **kw):
            if url.endswith("/wp-json/"):
                return resp({"name": "Blog", "namespaces": ["wp/v2", "oembed/1.0"]}, url=url)
            if "/wp-json/wc/" in url:
                return fallo(404)
            return resp(home, url="https://blog.es/")
        info, _ = self.con_red(red, digital._sondear_dominio, "blog.es", "2026-11-22")
        self.assertEqual(info["plataforma"], "wordpress")
        self.assertTrue(info["avisos"])

    def test_home_con_muro_no_insiste(self):
        def red(url, **kw):
            return resp("Just a moment...", ok=False, status=403, muro=True, url=url)
        info, motivo = self.con_red(red, digital._sondear_dominio, "x.es", "2026-11-22")
        self.assertIsNone(info)
        self.assertIn("muro", motivo)
        self.assertEqual(len(self.peticiones), 1)

    def test_home_prueba_con_www(self):
        def red(url, **kw):
            if "://www." in url:
                return resp("<html>cdn.shopify.com</html>", url=url)
            return fallo(0)
        info, motivo = self.con_red(red, digital._sondear_dominio, "x.es", "2026-11-22", False)
        self.assertEqual(motivo, "")
        self.assertEqual(info["origen"], "https://www.x.es")

    def test_robots_se_respeta(self):
        def red(url, **kw):
            return resp("", ok=False, status=0, robots=True, url=url)
        info, motivo = self.con_red(red, digital._sondear_dominio, "x.es", "2026-11-22")
        self.assertIsNone(info)
        self.assertIn("robots", motivo)


class TestRegistro(Base):
    def info(self):
        i, _ = self.con_red(enrutador_shopify, digital._sondear_dominio, "tienda-a.es", "2026-11-22")
        return i

    def test_registro_shopify(self):
        r = digital.info_a_registro(self.info(), "tranco", 632513, "2026-11-22", "Tranco", "uso libre", "https://t/")
        self.assertEqual(r["nombre"], "Tienda A")
        self.assertEqual(r["fuente"], "tiendas_es")
        self.assertEqual(r["id_fuente"], "tienda-a.es")
        self.assertEqual(r["web"], "https://tienda-a.es")
        self.assertEqual(r["pais"], "ES")
        self.assertEqual(r["municipio"], "Alberic")
        self.assertEqual(r["provincia"], "Valencia")
        self.assertEqual(r["extra"]["productos"], 76)
        self.assertEqual(r["extra"]["plataforma"], "shopify")
        self.assertIn("plataforma_ecommerce", [s["senal"] for s in r["senales"]])

    def test_sin_contacto_inventado(self):
        r = digital.info_a_registro(self.info(), "tranco", 1, "2026-11-22", "T", "L", "u")
        for campo in ("telefono_1", "telefono_2", "email", "nif", "direccion", "decisor", "redes"):
            self.assertNotIn(campo, r)
        self.assertIn("cz web", r["extra"]["nota"])

    def test_zona(self):
        r = {"municipio": "Alberic", "provincia": "Valencia"}
        self.assertTrue(digital._casa_zona(r, {"provincia": "valencia"}))
        self.assertFalse(digital._casa_zona(r, {"provincia": "Sevilla"}))
        self.assertTrue(digital._casa_zona({}, {"provincia": "Sevilla"}))     # sin dato de lugar se deja pasar
        self.assertTrue(digital._casa_zona(r, {}))


class TestBuscarTiendas(Base):
    def enrutador(self, url, **kw):
        if "api/lists" in url:
            return resp({"list_id": "46YLX", "available": True})
        if "/download/" in url:
            return resp(leer("tranco_muestra.csv"), url=url)
        if "tienda-a" in url or "maiashop" in url or "yellowshop" in url:
            return enrutador_shopify(url, **kw)
        return fallo(404)

    def buscar(self, consulta):
        filas = self.con_red(self.enrutador, lambda: list(digital.FUENTES["tiendas_es"]["buscar"](consulta)))
        return filas

    def test_flujo_completo(self):
        # el enrutador responde Shopify solo para dominios con «yellowshop», «maiashop» o «tienda-a»
        filas = self.buscar({"limite": 5, "extra": {"pausa": "0", "rango_min": "1", "palabras": "shop"}})
        ids = [f["id_fuente"] for f in filas]
        self.assertIn("yellowshop.es", ids)
        self.assertIn("maiashop.es", ids)
        self.assertNotIn("bikeshop.es", ids)    # 404: no se pudo leer
        for f in filas:
            self.assertEqual(f["fuente"], "tiendas_es")
            self.assertEqual(f["extra"]["plataforma"], "shopify")
        self.assertEqual(digital.ULTIMO_ESTADO["resultado"], "hit")
        self.assertTrue(any("no se pudo leer" in k for k in digital.ULTIMO_ESTADO["descartados"]))

    def test_limite(self):
        filas = self.buscar({"limite": 1, "extra": {"pausa": "0", "rango_min": "1", "palabras": "shop"}})
        self.assertEqual(len(filas), 1)

    def test_pais_distinto_se_descarta(self):
        filas = self.buscar({"limite": 5, "pais": "FR", "extra": {"pausa": "0", "rango_min": "1", "palabras": "shop", "tld": "es"}})
        self.assertEqual(filas, [])
        self.assertTrue(any("pais" in k for k in digital.ULTIMO_ESTADO["descartados"]))

    def test_filtro_de_plataforma_pedida(self):
        filas = self.buscar({"limite": 5, "categorias": ["woocommerce"], "extra": {"pausa": "0", "rango_min": "1", "palabras": "shop"}})
        self.assertEqual(filas, [])

    def test_lista_caida_no_lanza_y_anota(self):
        def red(url, **kw):
            return fallo(503)
        filas = self.con_red(red, lambda: list(digital._buscar_tiendas({"limite": 3})))
        self.assertEqual(filas, [])
        self.assertEqual(digital.ULTIMO_ESTADO["resultado"], "error")
        intentos = comun.leer_jsonl(comun.ruta("intentos.jsonl"))
        self.assertEqual(intentos[-1]["resultado"], "error")
        self.assertEqual(intentos[-1]["fuente"], "tiendas_es")

    def test_sin_candidatos_es_miss(self):
        filas = self.buscar({"limite": 3, "extra": {"pausa": "0", "palabras": "zzzzzz"}})
        self.assertEqual(filas, [])
        self.assertEqual(digital.ULTIMO_ESTADO["resultado"], "miss")

    def test_excepcion_inesperada_no_sale(self):
        with mock.patch.object(digital, "_cargar_lista", side_effect=RuntimeError("boom")):
            self.assertEqual(list(digital._buscar_tiendas({})), [])
        self.assertEqual(digital.ULTIMO_ESTADO["resultado"], "error")

    def test_categorias(self):
        claves = [c["clave"] for c in digital._categorias_tiendas("shopify")]
        self.assertIn("shopify", claves)
        self.assertEqual(digital._categorias_tiendas(""), [])


class TestGithub(Base):
    def test_consulta(self):
        q = digital.construir_consulta_github({"zona": {"nombre": "Madrid, Comunidad de Madrid"}})
        self.assertEqual(q, "type:org location:Madrid repos:>3")
        q = digital.construir_consulta_github({"municipio": "Las Palmas", "desde": "2026-01-01", "texto": "saas",
                                               "extra": {"minimo_repos": "5"}})
        self.assertIn('location:"Las Palmas"', q)
        self.assertIn("created:>=2026-01-01", q)
        self.assertIn("repos:>5", q)
        self.assertTrue(q.endswith("saas"))
        self.assertIn("location:Spain", digital.construir_consulta_github({}))
        self.assertNotIn("*", digital.construir_consulta_github({"texto": "*"}))

    def test_org_con_contacto(self):
        o = jleer("github_orgs.json")["org-b"]
        r = digital.org_a_registro(o, "2026-11-22")
        self.assertEqual(r["fuente"], "github_orgs")
        self.assertEqual(r["id_fuente"], "org-b")
        self.assertTrue(r["web"].startswith("https://"))
        self.assertTrue(r["email"].endswith("@org-b.example.org"))
        self.assertEqual(r["senales"][0]["senal"], "org_tecnica")

    def test_org_nueva(self):
        r = digital.org_a_registro(jleer("github_orgs.json")["org-nueva"], "2026-11-22")
        self.assertIn("org_nueva", [s["senal"] for s in r["senales"]])
        self.assertNotIn("email", r)

    def test_org_sin_contacto_se_descarta(self):
        self.assertIsNone(digital.org_a_registro(jleer("github_orgs.json")["org-sin-contacto"], "2026-11-22"))
        self.assertIsNone(digital.org_a_registro({}, "2026-11-22"))

    def test_buscar_completo(self):
        orgs = jleer("github_orgs.json")

        def red(url, **kw):
            if "/search/users" in url:
                self.assertIn("type:org", kw["params"]["q"])
                return resp(leer("github_busqueda.json"), cab={"x-ratelimit-remaining": "50"})
            login = url.rsplit("/", 1)[-1]
            if login in orgs:
                return resp(orgs[login], cab={"x-ratelimit-remaining": "40"})
            return fallo(404)
        filas = self.con_red(red, lambda: list(digital.FUENTES["github_orgs"]["buscar"](
            {"zona": {"nombre": "Madrid"}, "limite": 10})))
        self.assertEqual(len(filas), 4)
        self.assertEqual(digital.ULTIMO_ESTADO["resultado"], "hit")
        # las peticiones a GitHub no consultan robots y llevan pausa
        self.assertTrue(all(k.get("robots") is False for _u, k in self.peticiones))

    def test_limite_de_la_api_para_sin_insistir(self):
        orgs = jleer("github_orgs.json")

        def red(url, **kw):
            if "/search/users" in url:
                return resp(leer("github_busqueda.json"), cab={"x-ratelimit-remaining": "3"})
            if url.endswith("org-a"):
                return resp(orgs["org-a"], cab={"x-ratelimit-remaining": "2"})
            return resp({"message": "API rate limit exceeded"}, ok=False, status=403, cab={"x-ratelimit-remaining": "0"})
        filas = self.con_red(red, lambda: list(digital._buscar_github({"limite": 10})))
        self.assertEqual(len(filas), 1)
        detalle = [u for u, _k in self.peticiones if "/orgs/" in u]
        self.assertLessEqual(len(detalle), 2)
        intentos = comun.leer_jsonl(comun.ruta("intentos.jsonl"))
        self.assertTrue(any(i["resultado"] == "muro" for i in intentos))

    def test_busqueda_limitada(self):
        def red(url, **kw):
            return resp({"message": "rate limit"}, ok=False, status=403)
        filas = self.con_red(red, lambda: list(digital._buscar_github({})))
        self.assertEqual(filas, [])
        self.assertEqual(digital.ULTIMO_ESTADO["resultado"], "muro")
        self.assertIn("60", digital.ULTIMO_ESTADO["motivo"])

    def test_token_va_en_cabecera_y_no_en_ficheros(self):
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "ghp_secreto_de_prueba"}):
            def red(url, **kw):
                self.assertEqual(kw["cabeceras"]["Authorization"], "Bearer ghp_secreto_de_prueba")
                return resp({"total_count": 0, "items": []})
            self.con_red(red, lambda: list(digital._buscar_github({})))
        for p in pathlib.Path(self.tmp.name).rglob("*"):
            if p.is_file():
                self.assertNotIn("ghp_secreto_de_prueba", p.read_text(errors="ignore"))


class TestProductHunt(Base):
    def test_parseo_sin_autor(self):
        e = digital.parsear_feed_ph(leer("producthunt_feed.xml"))
        self.assertEqual(len(e), 3)
        self.assertEqual(e[0]["titulo"], "Saparo")
        self.assertEqual(e[0]["id"], "1322672")
        self.assertEqual(e[0]["publicado"], "2026-11-19")
        self.assertEqual(e[0]["lema"], "Muse for shopping with deals stacks")
        self.assertNotIn("?", e[0]["url"])
        self.assertEqual(digital.parsear_feed_ph("no es xml"), [])

    def test_registro(self):
        e = digital.parsear_feed_ph(leer("producthunt_feed.xml"))[0]
        r = digital.entrada_ph_a_registro(e, "2026-11-22", "e-commerce")
        self.assertEqual(r["id_fuente"], "Post/1322672")
        self.assertNotIn("web", r)
        self.assertNotIn("email", r)
        s = r["senales"][0]
        self.assertEqual(s["senal"], "lanzamiento_reciente")
        self.assertEqual(s["fecha"], "2026-11-19")
        self.assertEqual(s["caduca"], "2027-01-18")

    def test_buscar_con_filtros(self):
        def red(url, **kw):
            self.assertEqual(kw["params"], {"category": "e-commerce"})
            return resp(leer("producthunt_feed.xml"), url=url)
        todo = self.con_red(red, lambda: list(digital._buscar_ph({"extra": {"categoria": "e-commerce"}, "texto": "*"})))
        self.assertEqual(len(todo), 3)
        desde = self.con_red(red, lambda: list(digital._buscar_ph({"extra": {"categoria": "e-commerce"}, "desde": "2026-11-18"})))
        self.assertEqual([r["nombre"] for r in desde], ["Saparo"])
        texto = self.con_red(red, lambda: list(digital._buscar_ph({"extra": {"categoria": "e-commerce"}, "texto": "pin, boost"})))
        self.assertEqual(len(texto), 1)

    def test_feed_roto(self):
        filas = self.con_red(lambda u, **k: resp("<html>mantenimiento</html>"), lambda: list(digital._buscar_ph({})))
        self.assertEqual(filas, [])
        self.assertEqual(digital.ULTIMO_ESTADO["resultado"], "error")

    def test_robots(self):
        filas = self.con_red(lambda u, **k: resp("", ok=False, status=0, robots=True), lambda: list(digital._buscar_ph({})))
        self.assertEqual(filas, [])
        self.assertIn("robots", digital.ULTIMO_ESTADO["motivo"])


class TestInterfaz(unittest.TestCase):
    def test_fuentes_declaradas(self):
        self.assertEqual(set(digital.FUENTES), {"tiendas_es", "github_orgs", "producthunt"})
        for fid, d in digital.FUENTES.items():
            self.assertTrue(callable(d["buscar"]))
            self.assertTrue(callable(d["categorias"]))
            m = d["META"]
            self.assertEqual(m["id"], fid)
            for k in ("nombre", "familia", "paises", "da", "coste", "requiere", "por_defecto", "licencia",
                      "atribucion", "condiciones", "estado_prueba", "notas"):
                self.assertIn(k, m)
            self.assertEqual(m["requiere"], [])

    def test_registros_validos_para_fusionar(self):
        # el registro pasa comun.registro_crudo (nombre, fuente, id_fuente) y todo es serializable
        e = digital.parsear_feed_ph(leer("producthunt_feed.xml"))[1]
        r = digital.entrada_ph_a_registro(e, "2026-11-22")
        json.dumps(r)
        self.assertTrue(r["fecha_captura"])

    def test_cz_las_descubre(self):
        import cz
        cz.descubrir_fuentes()
        for fid in ("tiendas_es", "github_orgs", "producthunt"):
            self.assertIn(fid, cz.CATALOGO)


if __name__ == "__main__":
    unittest.main()
