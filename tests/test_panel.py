"""Pruebas de scripts/panel.py (panel vivo de seguimiento), sin red.
Arranca el servidor en un puerto libre con una carpeta temporal y un doble de corridas.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_panel -v
"""
import contextlib
import http.client
import io
import json
import os
import pathlib
import re
import sys
import tempfile
import threading
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import panel  # noqa: E402


class CorridasFalsas:
    """Doble de scripts/corridas.py con las firmas del §9."""

    def __init__(self):
        self.llamadas = []
        self._corridas = [
            {"id": "c-1", "nombre": "Dentistas centro", "fecha": "2026-11-20", "nota": "", "estado": "abierta", "busquedas": []},
            {"id": "c-2", "nombre": "Peluquerías", "fecha": "2026-11-21", "nota": "", "estado": "abierta", "busquedas": []},
        ]
        self._activa = "c-1"

    def lista(self):
        return list(self._corridas)

    def activa(self):
        return next((c for c in self._corridas if c["id"] == self._activa), None)

    def nueva(self, nombre, nota=""):
        c = {"id": "c-%d" % (len(self._corridas) + 1), "nombre": nombre, "fecha": "2026-11-22", "nota": nota,
             "estado": "abierta", "busquedas": []}
        self._corridas.append(c)
        self._activa = c["id"]
        self.llamadas.append(("nueva", nombre, nota))
        return c

    def usar(self, id_):
        c = next((c for c in self._corridas if c["id"] == id_), None)
        if c:
            self._activa = id_
            self.llamadas.append(("usar", id_))
        return c

    def cerrar(self, id_):
        c = next((c for c in self._corridas if c["id"] == id_), None)
        if c:
            c["estado"] = "cerrada"
            self.llamadas.append(("cerrar", id_))
        return c

    def resumen(self, corrida=None):
        fichas = [f for f in comun.cargar_fichas() if corrida is None or corrida in f.get("corridas", [])]
        return {"corrida": corrida, "leads": len(fichas), "contactados": 1, "respondieron": 1, "citas": 1,
                "ganados": 0, "por_estado": {"NUEVO": len(fichas) - 1, "CITA": 1},
                "por_canal": {"visita": {"contactados": 1, "citas": 1, "ganados": 0}},
                "por_fuente": {"osm": {"leads": len(fichas), "citas": 1, "ganados": 0}}}

    def historial(self, id_=None, corrida=None, limite=200):
        ev = [{"ts": "2026-11-22T10:00:00", "id": "cz_a", "nombre": "Clinica A", "corrida": "c-1", "tipo": "estado",
               "de": "NUEVO", "a": "CITA", "canal": "visita", "origen": "voz", "nota": "hablé con la dueña"}]
        return [e for e in ev if id_ in (None, e["id"])][:limite]

    def aplicar(self, cambio, origen="cli"):
        self.llamadas.append(("aplicar", dict(cambio), origen))
        return {"ok": True, "id": cambio.get("id"), "nombre": "Clinica A", "antes": {"estado": "NUEVO"},
                "despues": {"estado": cambio.get("estado", "NUEVO")}, "motivo": "", "candidatos": []}


def fichas_demo():
    f1 = comun.ficha_nueva("Clinica <b>A</b>")
    f1.update({"id": "cz_a", "lat": 36.72, "lon": -4.42, "telefono": "+34952000001", "canal": "visita",
               "razones": ["Señal: sin web"], "puntuacion": 80, "corridas": ["c-1"]})
    f2 = comun.ficha_nueva("Clinica B")
    f2.update({"id": "cz_b", "lat": 36.73, "lon": -4.41, "canal": "llamada", "puntuacion": 50, "corridas": ["c-2"]})
    f3 = comun.ficha_nueva("Clinica C")
    f3.update({"id": "cz_c", "puntuacion": 40, "corridas": ["c-1"]})
    return [f1, f2, f3]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self._env = os.environ.get("CAZALEADS_DIR")
        os.environ["CAZALEADS_DIR"] = self.tmp.name
        comun.guardar_fichas(fichas_demo())
        (self.dir / "pipeline.csv").write_text(
            "id,nombre,estado,canal,proxima_accion,fecha_proxima,toques,ultimo_contacto,resultado,relacion_previa,consentimiento,notas\n"
            "cz_a,Clinica A,CITA,visita,Preparar la cita,2026-11-01,1,,,,,\n"
            "cz_b,Clinica B,NUEVO,llamada,Llamar,2099-01-01,0,,,,,\n", encoding="utf-8")
        (self.dir / "salida").mkdir()
        (self.dir / "salida" / "tablero.html").write_text("<p>hola</p>", encoding="utf-8")
        self.falsas = CorridasFalsas()
        panel.CORRIDAS = self.falsas
        self.srv = panel.Panel(puerto=0)
        self.srv.arrancar()
        self.hilo = threading.Thread(target=self.srv.servir, daemon=True)
        self.hilo.start()
        self.puerto = self.srv.puerto
        self.tok = self.srv.token

    def tearDown(self):
        self.srv.parar()
        panel.CORRIDAS = None
        if self._env is None:
            os.environ.pop("CAZALEADS_DIR", None)
        else:
            os.environ["CAZALEADS_DIR"] = self._env
        self.tmp.cleanup()

    def pedir(self, metodo, ruta, cuerpo=None, token=True, cabeceras=None, crudo=None):
        c = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=10)
        h = {}
        if token:
            h["X-Cz-Token"] = self.tok
        h.update(cabeceras or {})
        data = crudo
        if cuerpo is not None:
            data = json.dumps(cuerpo).encode("utf-8")
            h.setdefault("Content-Type", "application/json")
        c.request(metodo, ruta, body=data, headers=h)
        r = c.getresponse()
        texto = r.read()
        c.close()
        return r.status, texto, r

    def json(self, *a, **k):
        st, t, _ = self.pedir(*a, **k)
        try:
            return st, json.loads(t.decode("utf-8"))
        except ValueError:
            return st, None


class TestLectura(Base):
    def test_estado_por_defecto_es_la_corrida_activa(self):
        st, j = self.json("GET", "/api/estado")
        self.assertEqual(st, 200)
        self.assertEqual(j["corrida"], "c-1")
        self.assertEqual(sorted(f["id"] for f in j["fichas"]), ["cz_a", "cz_c"])
        for k in ("negocio", "corridas", "activa", "resumen", "comparativa", "fichas", "hoy", "eventos", "version"):
            self.assertIn(k, j)
        self.assertEqual(len(j["comparativa"]), 2)
        a = next(f for f in j["fichas"] if f["id"] == "cz_a")
        self.assertEqual(a["estado"], "CITA")
        self.assertEqual(a["proxima_accion"], "Preparar la cita")

    def test_estado_todas(self):
        st, j = self.json("GET", "/api/estado?corrida=todas")
        self.assertEqual(len(j["fichas"]), 3)

    def test_estado_corrida_desconocida_cae_en_todas(self):
        st, j = self.json("GET", "/api/estado?corrida=nope")
        self.assertEqual(j["corrida"], "todas")

    def test_hoy_toca_incluye_atrasadas_y_no_futuras(self):
        _, j = self.json("GET", "/api/estado?corrida=todas")
        ids = [t["id"] for t in j["hoy"]]
        self.assertEqual(ids, ["cz_a"])
        self.assertGreater(j["hoy"][0]["dias_atraso"], 0)

    def test_hoy_toca_incluye_en_pausa_vencido_en_su_grupo_y_no_el_futuro(self):
        base = {"nombre": "X", "canal": "visita", "proxima_accion": "Otra ronda de tres toques"}
        fichas = [dict(base, id="p1", estado="EN_PAUSA", fecha_proxima="2026-11-20"),
                  dict(base, id="p2", estado="EN_PAUSA", fecha_proxima="2027-03-01")]
        r = panel._hoy_toca(fichas, "2026-12-10")
        self.assertEqual([(t["id"], t["canal"], t["estado"]) for t in r], [("p1", "pausa", "EN_PAUSA")])

    def test_version_barata_y_cambia_al_tocar_un_fichero(self):
        _, v1 = self.json("GET", "/api/version")
        self.assertIn("version", v1)
        self.assertIn("firma", v1)
        p = self.dir / "eventos.jsonl"
        p.write_text('{"ts":"x"}\n', encoding="utf-8")
        _, v2 = self.json("GET", "/api/version")
        self.assertNotEqual(v1["firma"], v2["firma"])
        self.assertGreaterEqual(v2["version"], v1["version"])

    def test_historial(self):
        _, j = self.json("GET", "/api/historial?id=cz_a")
        self.assertEqual(len(j["eventos"]), 1)

    def test_la_pagina_lleva_la_cabecera_de_seguridad_y_el_front(self):
        st, t, r = self.pedir("GET", "/?t=" + self.tok, token=False)
        self.assertEqual(st, 200)
        self.assertIn("default-src 'none'", r.getheader("Content-Security-Policy"))
        self.assertIn("connect-src 'self'", r.getheader("Content-Security-Policy"))
        self.assertIn("<title>", t.decode("utf-8"))

    def test_fichas_malas_no_rompen(self):
        mala = {"id": "cz_x", "nombre": 5, "lat": "no", "senales": "raro", "razones": None, "procedencia": []}
        comun.guardar_fichas(fichas_demo() + [mala])
        st, j = self.json("GET", "/api/estado?corrida=todas")
        self.assertEqual(st, 200)
        self.assertEqual(len(j["fichas"]), 4)


class TestSeguridad(Base):
    def test_sin_token_403(self):
        st, _, _ = self.pedir("GET", "/api/estado", token=False)
        self.assertEqual(st, 403)
        st, _, _ = self.pedir("GET", "/", token=False)
        self.assertEqual(st, 403)

    def test_token_malo_403(self):
        st, _, _ = self.pedir("GET", "/api/estado", token=False, cabeceras={"X-Cz-Token": "otro"})
        self.assertEqual(st, 403)

    def test_token_en_query_vale(self):
        st, _, _ = self.pedir("GET", "/api/version?t=" + self.tok, token=False)
        self.assertEqual(st, 200)

    def test_host_ajeno_rechazado(self):
        st, _, _ = self.pedir("GET", "/api/version", cabeceras={"Host": "evil.example:80"})
        self.assertEqual(st, 403)

    def test_post_sin_token_no_aplica(self):
        st, _ = self.json("POST", "/api/apuntar", {"id": "cz_a", "estado": "CITA"}, token=False)
        self.assertEqual(st, 403)
        self.assertEqual(self.falsas.llamadas, [])

    def test_post_con_token_aplica_con_origen_panel(self):
        st, j = self.json("POST", "/api/apuntar", {"id": "cz_a", "estado": "CITA", "nota": "ok", "proxima": "2026-12-01", "basura": "x"},
                          cabeceras={"Origin": "http://127.0.0.1:%d" % self.puerto})
        self.assertEqual(st, 200)
        self.assertTrue(j["ok"])
        lla = [x for x in self.falsas.llamadas if x[0] == "aplicar"][0]
        self.assertEqual(lla[2], "panel")
        self.assertEqual(lla[1], {"id": "cz_a", "estado": "CITA", "nota": "ok", "proxima": "2026-12-01"})

    def test_origin_ajeno_rechazado(self):
        st, j = self.json("POST", "/api/apuntar", {"id": "cz_a", "estado": "CITA"}, cabeceras={"Origin": "http://evil.example"})
        self.assertEqual(st, 403)
        self.assertEqual(self.falsas.llamadas, [])

    def test_post_sin_content_type_json(self):
        st, _, _ = self.pedir("POST", "/api/apuntar", crudo=b'{"id":"cz_a","estado":"CITA"}', cabeceras={"Content-Type": "text/plain"})
        self.assertEqual(st, 415)
        self.assertEqual(self.falsas.llamadas, [])

    def test_cuerpo_demasiado_grande(self):
        st, _ = self.json("POST", "/api/apuntar", {"id": "cz_a", "nota": "x" * (panel.MAX_CUERPO + 10)})
        self.assertEqual(st, 413)
        self.assertEqual(self.falsas.llamadas, [])

    def test_json_malo_y_no_objeto(self):
        st, _, _ = self.pedir("POST", "/api/apuntar", crudo=b"{no", cabeceras={"Content-Type": "application/json"})
        self.assertEqual(st, 400)
        st, _ = self.json("POST", "/api/apuntar", [1, 2])
        self.assertEqual(st, 400)

    def test_apuntar_sin_negocio_o_sin_nada(self):
        st, j = self.json("POST", "/api/apuntar", {"estado": "CITA"})
        self.assertEqual(st, 422)
        st, j = self.json("POST", "/api/apuntar", {"id": "cz_a"})
        self.assertEqual(st, 422)
        self.assertEqual(self.falsas.llamadas, [])

    def test_corrida_nueva_usar_cerrar(self):
        st, j = self.json("POST", "/api/corrida", {"accion": "nueva", "nombre": "Bares", "nota": "n"})
        self.assertTrue(j["ok"])
        self.assertEqual(j["corrida"]["nombre"], "Bares")
        st, j = self.json("POST", "/api/corrida", {"accion": "usar", "id": "c-2"})
        self.assertTrue(j["ok"])
        st, j = self.json("POST", "/api/corrida", {"accion": "cerrar", "id": "c-2"})
        self.assertTrue(j["ok"])
        st, j = self.json("POST", "/api/corrida", {"accion": "borrar"})
        self.assertEqual(st, 422)
        st, j = self.json("POST", "/api/corrida", {"accion": "nueva", "nombre": ""})
        self.assertEqual(st, 422)

    def test_metodos_raros(self):
        for m in ("PUT", "DELETE", "OPTIONS"):
            st, _, _ = self.pedir(m, "/api/estado")
            self.assertEqual(st, 405)

    def test_no_sirve_rutas_con_puntos_puntos(self):
        (self.dir / "secreto.txt").write_text("no", encoding="utf-8")
        for ruta in ("/salida/../secreto.txt", "/salida/..%2fsecreto.txt", "/salida/%2e%2e/secreto.txt",
                     "/salida/..%5csecreto.txt", "/../secreto.txt", "/fichas.jsonl", "/salida/.oculto",
                     "/salida/", "/etc/passwd", "/salida/a/b"):
            st, t, _ = self.pedir("GET", ruta)
            self.assertIn(st, (400, 404), ruta)
            self.assertNotEqual(t, b"no", ruta)
        st, t, _ = self.pedir("GET", "/salida/tablero.html")
        self.assertEqual(st, 200)
        self.assertEqual(t, b"<p>hola</p>")


class TestExportar(Base):
    def test_exportar_escribe_foto_fija(self):
        ruta = panel.exportar()
        self.assertEqual(ruta, self.dir / "salida" / "panel.html")
        t = ruta.read_text(encoding="utf-8")
        self.assertIn('class="foto"', t)
        self.assertIn('id="inicial"', t)
        m = re.search(r'<script type="application/json" id="inicial">(.*?)</script>', t, re.S)
        datos = json.loads(m.group(1))
        self.assertEqual(datos["corrida"], "c-1")
        self.assertEqual(len(datos["fichas"]), 2)
        # el nombre hostil va escapado dentro del JSON incrustado
        self.assertNotIn("<b>A</b>", m.group(1))
        self.assertNotIn("</script><", t.split('id="inicial">')[1].split("</script>")[0])

    def test_exportar_todas_y_por_cli(self):
        out = io.StringIO()
        import argparse
        ap = argparse.ArgumentParser()
        sub = ap.add_subparsers()
        panel.registrar(sub)
        a = ap.parse_args(["panel", "--exportar", "--corrida", "todas"])
        with contextlib.redirect_stdout(out):
            rc = a.func(a)
        self.assertEqual(rc, 0)
        self.assertIn("panel.html", out.getvalue())
        t = (self.dir / "salida" / "panel.html").read_text(encoding="utf-8")
        m = re.search(r'<script type="application/json" id="inicial">(.*?)</script>', t, re.S)
        self.assertEqual(len(json.loads(m.group(1))["fichas"]), 3)

    def test_la_pagina_no_usa_innerhtml_ni_dominios_externos(self):
        t = panel.PAGINA
        self.assertNotIn("innerHTML", t)
        self.assertNotIn("insertAdjacentHTML", t)
        self.assertNotIn("document.write", t)
        # el único dominio externo que pide la página son las teselas de OpenStreetMap (y el enlace a su copyright)
        externos = set(re.findall(r"(?:src|href)\s*[=:]\s*[\"'](https?://[^/\"']+)", t))
        self.assertEqual(externos, {"https://tile.openstreetmap.org", "https://www.openstreetmap.org"})
        self.assertIsNone(re.search(r"@import|url\(https?:", t))


class TestPuerto(unittest.TestCase):
    def test_puerto_ocupado_prueba_el_siguiente(self):
        a = panel.Panel(puerto=0)
        a.arrancar()
        try:
            b = panel.Panel(puerto=a.puerto)
            b.arrancar()
            try:
                self.assertNotEqual(a.puerto, b.puerto)
                self.assertGreater(b.puerto, a.puerto)
            finally:
                b.httpd.server_close()
        finally:
            a.httpd.server_close()

    def test_escucha_solo_en_loopback(self):
        a = panel.Panel(puerto=0)
        a.arrancar()
        try:
            self.assertEqual(a.httpd.server_address[0], "127.0.0.1")
        finally:
            a.httpd.server_close()


class TestSinCorridas(unittest.TestCase):
    def test_estado_sin_modulo_de_corridas_no_cae(self):
        tmp = tempfile.TemporaryDirectory()
        old = os.environ.get("CAZALEADS_DIR")
        os.environ["CAZALEADS_DIR"] = tmp.name
        panel.CORRIDAS = None
        real = panel._corridas_real
        panel._corridas_real = None
        try:
            j = panel.construir_estado()
            self.assertEqual(j["fichas"], [])
            self.assertEqual(j["corrida"], "todas")
            self.assertFalse(panel.apuntar({"id": "x", "estado": "CITA"})["ok"])
        finally:
            panel._corridas_real = real
            if old is None:
                os.environ.pop("CAZALEADS_DIR", None)
            else:
                os.environ["CAZALEADS_DIR"] = old
            tmp.cleanup()


if __name__ == "__main__":
    unittest.main()


class GeoFalso:
    """Doble de geo.py: solo lo que usa el panel."""
    MAX_GOOGLE_MOVIL = 3

    def __init__(self):
        self.llamadas = []

    def enlaces_google(self, origen, paradas, max_inter):
        return ["https://www.google.com/maps/dir/?api=1&origin=%.6f,%.6f&movil=%d&n=%d" % (origen[0], origen[1], max_inter, len(paradas))]

    def generar_ruta(self, max_paradas=12, radio_km=2.0, desde=None, movil=False, red=True):
        self.llamadas.append((max_paradas, radio_km))
        return {"ok": True, "ruta": {"paradas": [{"id": "cz_a"}] * min(max_paradas, 2), "total_km": 1.5, "total_min": 20},
                "avisos": ["Los tiempos son estimados."]}


def escribir_ruta(dir_, fecha="20261122", html=True):
    ruta = {"fecha": "2026-11-22", "origen": {"nombre": "Base <i>", "lat": 36.7, "lon": -4.4},
            "paradas": [{"orden": 1, "id": "cz_a", "km_desde_anterior": 0.25, "min_desde_anterior": 3},
                        {"orden": 2, "id": "cz_b", "km_desde_anterior": 0.4, "min_desde_anterior": 5},
                        {"orden": 3, "id": "cz_borrada", "km_desde_anterior": 0.1, "min_desde_anterior": 1}],
            "tramos_google": ["https://www.google.com/maps/dir/?api=1&origin=1,1&destination=2,2",
                              "javascript:alert(1)"],
            "tramos_apple": ["https://maps.apple.com/?saddr=1,1&daddr=2,2&dirflg=w", "https://evil.example/x"],
            "total_km": 0.75, "total_min": 9, "metodo_tiempos": "estimado"}
    (dir_ / "salida" / ("ruta-%s.json" % fecha)).write_text(json.dumps(ruta), encoding="utf-8")
    if html:
        (dir_ / "salida" / ("ruta-%s.html" % fecha)).write_text("<p>hoja</p>", encoding="utf-8")
    return ruta


class TestRuta(Base):
    def setUp(self):
        super().setUp()
        self.geo = GeoFalso()
        panel.GEO = self.geo

    def tearDown(self):
        panel.GEO = None
        super().tearDown()

    def test_sin_ruta_el_estado_trae_none(self):
        st, j = self.json("GET", "/api/estado?corrida=todas")
        self.assertEqual(st, 200)
        self.assertIn("ruta", j)
        self.assertIsNone(j["ruta"])

    def test_ruta_enriquecida_en_el_estado(self):
        escribir_ruta(self.dir)
        st, j = self.json("GET", "/api/estado?corrida=todas")
        r = j["ruta"]
        self.assertEqual(r["fecha"], "2026-11-22")
        self.assertEqual(r["total_km"], 0.75)
        self.assertEqual(r["total_min"], 9)
        self.assertEqual(r["hoja"], "ruta-20261122.html")
        self.assertEqual([p["orden"] for p in r["paradas"]], [1, 2, 3])
        a, b, c = r["paradas"]
        self.assertEqual(a["nombre"], "Clinica <b>A</b>")        # dato crudo: el front usa textContent
        self.assertEqual((a["lat"], a["lon"]), (36.72, -4.42))
        self.assertEqual(a["estado"], "CITA")
        self.assertTrue(a["hecha"])
        self.assertEqual(a["metros"], 250)
        self.assertEqual(a["min"], 3)
        self.assertEqual(a["porque"], "sin web")
        self.assertEqual(b["estado"], "NUEVO")
        self.assertFalse(b["hecha"])
        self.assertFalse(c["en_fichas"])                           # ficha que ya no existe: no rompe
        self.assertEqual(r["hechas"], 1)

    def test_los_enlaces_se_filtran_y_hay_tramos_de_movil(self):
        escribir_ruta(self.dir)
        st, j = self.json("GET", "/api/estado?corrida=todas")
        r = j["ruta"]
        self.assertEqual(r["tramos_google"], ["https://www.google.com/maps/dir/?api=1&origin=1,1&destination=2,2"])
        self.assertEqual(r["tramos_apple"], ["https://maps.apple.com/?saddr=1,1&daddr=2,2&dirflg=w"])
        # una parada sin coordenadas (ficha borrada): no se inventa el tramo de móvil
        self.assertEqual(r["tramos_google_movil"], [])

    def test_tramos_de_movil_con_todas_las_coordenadas(self):
        escribir_ruta(self.dir)
        ruta = json.loads((self.dir / "salida" / "ruta-20261122.json").read_text(encoding="utf-8"))
        ruta["paradas"] = ruta["paradas"][:2]
        (self.dir / "salida" / "ruta-20261122.json").write_text(json.dumps(ruta), encoding="utf-8")
        st, j = self.json("GET", "/api/estado?corrida=todas")
        self.assertEqual(len(j["ruta"]["tramos_google_movil"]), 1)
        self.assertIn("movil=3&n=2", j["ruta"]["tramos_google_movil"][0])

    def test_la_ruta_mas_reciente_gana_y_un_fichero_roto_se_salta(self):
        escribir_ruta(self.dir, "20261120")
        (self.dir / "salida" / "ruta-20261125.json").write_text("{no es json", encoding="utf-8")
        st, j = self.json("GET", "/api/estado?corrida=todas")
        self.assertEqual(j["ruta"]["hoja"], "ruta-20261120.html")

    def test_la_hoja_se_sirve_con_token(self):
        escribir_ruta(self.dir)
        st, t, r = self.pedir("GET", "/salida/ruta-20261122.html?t=" + self.tok, token=False)
        self.assertEqual(st, 200)
        self.assertIn(b"hoja", t)
        st, _, _ = self.pedir("GET", "/salida/ruta-20261122.html", token=False)
        self.assertEqual(st, 403)

    def test_la_firma_cambia_al_aparecer_una_ruta(self):
        _, a = self.json("GET", "/api/version")
        escribir_ruta(self.dir)
        _, b = self.json("GET", "/api/version")
        self.assertNotEqual(a["firma"], b["firma"])

    def test_post_ruta_con_token_llama_a_geo(self):
        st, j = self.json("POST", "/api/ruta", {"max": 8, "radio": 1.5})
        self.assertEqual(st, 200, j)
        self.assertTrue(j["ok"])
        self.assertEqual(j["paradas"], 2)
        self.assertEqual(j["total_km"], 1.5)
        self.assertEqual(self.geo.llamadas, [(8, 1.5)])

    def test_post_ruta_sin_token_u_origen_ajeno_no_calcula(self):
        st, j = self.json("POST", "/api/ruta", {"max": 8, "radio": 1.5}, token=False)
        self.assertEqual(st, 403)
        st, j = self.json("POST", "/api/ruta", {"max": 8, "radio": 1.5}, cabeceras={"Origin": "http://evil.example"})
        self.assertEqual(st, 403)
        self.assertEqual(self.geo.llamadas, [])

    def test_post_ruta_valida_los_numeros(self):
        for cuerpo in ({}, {"max": 0, "radio": 2}, {"max": 99, "radio": 2}, {"max": 5, "radio": 0},
                       {"max": 5, "radio": 500}, {"max": "x", "radio": 2}, {"max": True, "radio": 2}):
            st, j = self.json("POST", "/api/ruta", cuerpo)
            self.assertEqual(st, 422, cuerpo)
            self.assertFalse(j["ok"])
        self.assertEqual(self.geo.llamadas, [])

    def test_post_ruta_si_geo_dice_que_no_devuelve_el_motivo(self):
        self.geo.generar_ruta = lambda **k: {"ok": False, "motivo": "No hay negocios para una ruta a 2 km."}
        st, j = self.json("POST", "/api/ruta", {"max": 5, "radio": 2})
        self.assertEqual(st, 422)
        self.assertIn("No hay negocios", j["motivo"])

    def test_csp_deja_solo_las_teselas_de_osm(self):
        st, t, r = self.pedir("GET", "/?t=" + self.tok, token=False)
        csp = r.getheader("Content-Security-Policy")
        self.assertIn("img-src data: https://tile.openstreetmap.org;", csp)
        self.assertEqual(csp.count("tile.openstreetmap.org"), 1)
        self.assertIn("connect-src 'self'", csp)
        self.assertNotIn("*", csp)
        self.assertEqual(r.getheader("Referrer-Policy"), "strict-origin-when-cross-origin")
        # la API sigue sin Referer y la página no pide nada fuera de OSM
        st, t, r = self.pedir("GET", "/api/version")
        self.assertEqual(r.getheader("Referrer-Policy"), "no-referrer")

    def test_la_pagina_trae_el_mapa_a_mano_sin_librerias(self):
        t = panel.PAGINA
        self.assertIn("tile.openstreetmap.org", t)
        self.assertIn("colaboradores de OpenStreetMap", t)
        self.assertNotRegex(t, r"(?i)leaflet|openlayers|maplibre|mapbox")
        self.assertNotRegex(t, r"<script[^>]+src=")
        self.assertIn("ZMIN=12,ZMAX=18", t)
        self.assertNotIn("linear-gradient", t)
        self.assertNotIn("box-shadow", t)

    def test_foto_fija_con_ruta_y_teselas(self):
        escribir_ruta(self.dir)
        ruta = panel.exportar()
        t = ruta.read_text(encoding="utf-8")
        meta = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)"', t).group(1)
        self.assertIn("img-src data: https://tile.openstreetmap.org;", meta)
        self.assertNotIn("connect-src", meta)
        datos = json.loads(re.search(r'<script type="application/json" id="inicial">(.*?)</script>', t, re.S).group(1))
        self.assertEqual(len(datos["ruta"]["paradas"]), 3)
        self.assertNotIn("<i>", t.split('id="inicial">')[1].split("</script>")[0])


class TestDocsRutas(Base):
    def test_indice_y_documento_con_token(self):
        st, t, r = self.pedir("GET", "/docs?t=" + self.tok, token=False)
        self.assertEqual(st, 200)
        txt = t.decode("utf-8")
        self.assertIn("Documentación", txt)
        self.assertIn("/docs/legal?t=" + self.tok, txt)
        self.assertNotIn("<script", txt)
        self.assertNotIn("script-src", r.getheader("Content-Security-Policy"))
        st, t, r = self.pedir("GET", "/docs/legal?t=" + self.tok, token=False)
        self.assertEqual(st, 200)
        self.assertIn("Volver al panel", t.decode("utf-8"))
        self.assertIn("Saltar al contenido", t.decode("utf-8"))

    def test_todos_los_documentos_de_la_lista_blanca_se_sirven(self):
        import docs_web
        for slug in docs_web.SLUGS:
            st, t, _ = self.pedir("GET", "/docs/%s?t=%s" % (slug, self.tok), token=False)
            self.assertEqual(st, 200, slug)
            self.assertIn(b"<h1", t)

    def test_sin_token_403(self):
        for ruta in ("/docs", "/docs/legal"):
            st, _, _ = self.pedir("GET", ruta, token=False)
            self.assertEqual(st, 403, ruta)

    def test_slug_desconocido_y_rutas_con_puntos_son_404(self):
        for ruta in ("/docs/nope", "/docs/..", "/docs/../README.md", "/docs/%2e%2e/README.md", "/docs/legal/x",
                     "/docs/README.md", "/docs/legal.md", "/docs//etc/passwd"):
            st, t, _ = self.pedir("GET", ruta + ("&" if "?" in ruta else "?") + "t=" + self.tok, token=False)
            self.assertEqual(st, 404, ruta)

    def test_la_portada_de_la_documentacion_es_la_guia(self):
        st, t, r = self.pedir("GET", "/docs?t=" + self.tok, token=False)
        txt = t.decode("utf-8")
        self.assertEqual(st, 200)
        self.assertIn("<title>Guía rápida", txt)
        self.assertIn("Cómo conseguir clientes con cazaleads", txt)
        self.assertLess(txt.index("/docs/guia?t=" + self.tok), txt.index("/docs/legal?t=" + self.tok))
        self.assertIn("img-src 'self'", r.getheader("Content-Security-Policy"))
        self.assertIn("/docs/img/cinco-pasos.svg?t=" + self.tok, txt)
        st2, t2, _ = self.pedir("GET", "/docs/guia?t=" + self.tok, token=False)
        self.assertEqual((st2, t2), (st, t))

    def test_imagen_de_la_lista_blanca_se_sirve_con_su_tipo(self):
        st, t, r = self.pedir("GET", "/docs/img/ruta-mapa.png?t=" + self.tok, token=False)
        self.assertEqual(st, 200)
        self.assertEqual(r.getheader("Content-Type"), "image/png")
        self.assertTrue(t.startswith(b"\x89PNG"))
        self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")

    def test_svg_se_sirve_con_nosniff_y_csp_restrictiva(self):
        st, t, r = self.pedir("GET", "/docs/img/cinco-pasos.svg?t=" + self.tok, token=False)
        self.assertEqual(st, 200)
        self.assertEqual(r.getheader("Content-Type"), "image/svg+xml")
        self.assertEqual(r.getheader("X-Content-Type-Options"), "nosniff")
        csp = r.getheader("Content-Security-Policy")
        self.assertIn("default-src 'none'", csp)
        self.assertIn("sandbox", csp)
        self.assertNotIn("script-src", csp)
        self.assertNotIn(b"<script", t)

    def test_imagen_sin_token_403(self):
        st, _, _ = self.pedir("GET", "/docs/img/cinco-pasos.svg", token=False)
        self.assertEqual(st, 403)
        st, _, _ = self.pedir("GET", "/docs/img/cinco-pasos.svg?t=otra", token=False)
        self.assertEqual(st, 403)

    def test_imagen_fuera_del_patron_o_con_puntos_404(self):
        for nombre in ("..", "../README.md", "..%2fREADME.md", "%2e%2e/README.md", "%2e%2e%2fREADME.md", "CINCO-PASOS.svg",
                       "cinco-pasos.gif", "cinco-pasos.svg/", "a/b.png", "no-existe.png", "cinco_pasos.svg", "x..png",
                       "cinco-pasos.svg%00.png", "", ".png"):
            st, _, _ = self.pedir("GET", "/docs/img/%s?t=%s" % (nombre, self.tok), token=False)
            self.assertEqual(st, 404, nombre)

    def test_la_foto_fija_no_enlaza_a_la_documentacion(self):
        t = panel.exportar().read_text(encoding="utf-8")
        self.assertIn("solo-vivo", t)                # el enlace lleva la clase que la foto oculta
        self.assertIn('href="#"', t)                 # y sin token no apunta a ninguna parte
        self.assertNotIn(self.tok, t)                 # el token no se cuela en el fichero
