"""Pruebas de scripts/vigia.py, sin red.

Datos (tests/datos/vigia/), grabados el 2026-11-22 y anonimizados (nombres de personas, teléfonos, webs y
emails sustituidos o quitados):
  overpass_dentistas_segovia.json  respuesta real de Overpass para dentistas de Segovia (5 elementos)
  borme_segovia.jsonl              4 registros reales de la fuente borme (Segovia, 16-22 nov), sin decisor
Ejecutar: cd cazaleads && python3 -m unittest tests.test_vigia -v
"""
import contextlib
import copy
import datetime
import io
import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(RAIZ / "fuentes"))
import comun  # noqa: E402
import cz  # noqa: E402
import osm  # noqa: E402
import vigia  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "vigia"
SEGOVIA = {"nombre": "Segovia", "lat": 40.95, "lon": -4.12, "bbox": [40.9, -4.2, 41.0, -4.0],
           "osm_id": 346134, "osm_type": "relation", "pais": "ES"}


def overpass():
    return json.loads((DATOS / "overpass_dentistas_segovia.json").read_text(encoding="utf-8"))


def registros_borme():
    return [json.loads(x) for x in (DATOS / "borme_segovia.jsonl").read_text(encoding="utf-8").splitlines() if x]


def resp(js):
    return comun.Respuesta(ok=True, status=200, texto=json.dumps(js))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("CAZALEADS_DIR")
        os.environ["CAZALEADS_DIR"] = self.tmp.name
        p = mock.patch.object(vigia.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        if self.old is None:
            os.environ.pop("CAZALEADS_DIR", None)
        else:
            os.environ["CAZALEADS_DIR"] = self.old
        self.tmp.cleanup()

    def busquedas(self, lista):
        p = comun.ruta("busquedas.json")
        p.write_text(json.dumps(lista, ensure_ascii=False), encoding="utf-8")
        return p

    def db(self):
        return sqlite3.connect(str(comun.ruta("vigia.db")))

    def informe(self, hoy):
        return comun.ruta("salida", "novedades-%s.md" % hoy).read_text(encoding="utf-8")


def fuente_falsa(registros, anota=None, consultas=None):
    """Catálogo con una fuente que devuelve «registros» (copias) y, si se pide, anota intentos."""
    def buscar(consulta):
        if consultas is not None:
            consultas.append(dict(consulta))
        for tipo, motivo in (anota or []):
            comun.anotar_intento("buscar", "ejemplo", tipo, motivo)
        for r in registros():
            yield copy.deepcopy(r)
    return {"ejemplo": {"id": "ejemplo", "meta": {"id": "ejemplo"}, "buscar": buscar, "fichero": "ejemplo.py"},
            "borme": {"id": "borme", "meta": {"id": "borme"}, "buscar": buscar, "fichero": "borme.py"}}


def reg(i, **kw):
    r = {"nombre": "Negocio %d" % i, "fuente": "ejemplo", "id_fuente": "n%d" % i, "direccion": "Calle %d" % i,
         "municipio": "Segovia", "telefono_1": "", "url_fuente": "https://ejemplo.test/%d" % i, "extra": {}}
    r.update(kw)
    return r


class TestBusquedas(Base):
    def test_no_existe(self):
        lista, err = vigia.cargar_busquedas()
        self.assertEqual(lista, [])
        self.assertEqual(err, "no existe")

    def test_formatos_y_descarte(self):
        p = self.busquedas([{"fuente": "osm", "zona": "X"}, {"zona": "sin fuente"}, "basura"])
        lista, err = vigia.cargar_busquedas(p)
        self.assertIsNone(err)
        self.assertEqual(len(lista), 1)
        p.write_text(json.dumps({"busquedas": [{"fuente": "borme"}]}), encoding="utf-8")
        self.assertEqual(len(vigia.cargar_busquedas(p)[0]), 1)
        p.write_text("{no es json", encoding="utf-8")
        self.assertIn("no se puede leer", vigia.cargar_busquedas(p)[1])

    def test_apuntar_sin_duplicar(self):
        q = {"fuente": "osm", "zona": "Segovia", "categorias": ["amenity=dentist"], "nombre": "A"}
        self.assertTrue(vigia.apuntar_busqueda(q))
        self.assertFalse(vigia.apuntar_busqueda(dict(q, nombre="otro nombre", limite=5)))
        self.assertEqual(len(vigia.cargar_busquedas()[0]), 1)
        with self.assertRaises(ValueError):
            vigia.apuntar_busqueda({"zona": "sin fuente"})

    def test_id_estable_ignora_nombre(self):
        a = vigia.id_busqueda({"fuente": "osm", "nombre": "A", "zona": "x"})
        b = vigia.id_busqueda({"fuente": "osm", "nombre": "B", "zona": "x", "limite": 3})
        self.assertEqual(a, b)
        self.assertNotEqual(a, vigia.id_busqueda({"fuente": "osm", "zona": "y"}))


class TestHash(unittest.TestCase):
    def test_ignora_lo_trivial(self):
        a = reg(1, extra={"tags_osm": {"name": "x", "check_date": "2024-01-01"}}, fecha_captura="2026-01-01")
        b = reg(1, extra={"tags_osm": {"name": "x", "check_date": "2026-11-01"}}, fecha_captura="2026-11-22")
        self.assertEqual(vigia.hash_ficha(a), vigia.hash_ficha(b))

    def test_detecta_cambio_real(self):
        a, b = reg(1), reg(1, telefono_1="976000000")
        self.assertNotEqual(vigia.hash_ficha(a), vigia.hash_ficha(b))
        self.assertEqual(vigia.diferencias(vigia.reducir(a), vigia.reducir(b)),
                         ["telefono_1: (vacío) -> 976000000"])

    def test_no_guarda_personas(self):
        r = reg(1, decisor={"nombre": "Persona Inventada", "cargo": "Administrador"},
                extra={"user": "alguien", "uid": 3, "cnae": ["4771"]})
        red = json.dumps(vigia.reducir(r))
        self.assertNotIn("Persona Inventada", red)
        self.assertNotIn("alguien", red)
        self.assertIn("4771", red)


class TestSincronizar(Base):
    def paso(self, db, items, completo, dia):
        return vigia.sincronizar(db, "b1", "ejemplo", {"ejemplo:" + r["id_fuente"]: r for r in items}, completo, dia)

    def test_nuevo_igual_cambiado(self):
        db = vigia.abrir_db()
        c = self.paso(db, [reg(1), reg(2)], True, "2026-11-01")
        self.assertEqual((c["nuevo"], c["igual"]), (2, 0))
        c = self.paso(db, [reg(1), reg(2)], True, "2026-11-02")
        self.assertEqual((c["nuevo"], c["cambiado"], c["igual"]), (0, 0, 2))
        c = self.paso(db, [reg(1, telefono_1="976111222"), reg(2)], True, "2026-11-03")
        self.assertEqual((c["cambiado"], c["igual"]), (1, 1))
        det = json.loads(db.execute("SELECT detalle FROM evento WHERE tipo='cambiado'").fetchone()[0])
        self.assertEqual(det["cambios"], ["telefono_1: (vacío) -> 976111222"])

    def test_desaparece_tras_dos_sondeos_completos(self):
        db = vigia.abrir_db()
        self.paso(db, [reg(1), reg(2)], True, "2026-11-01")
        c = self.paso(db, [reg(1)], True, "2026-11-02")
        self.assertEqual(c["desaparecido"], 0)
        self.assertEqual(db.execute("SELECT no_visto, estado FROM ficha WHERE id='ejemplo:n2'").fetchone(), (1, "nuevo"))
        c = self.paso(db, [reg(1)], True, "2026-11-03")
        self.assertEqual(c["desaparecido"], 1)
        self.assertEqual(db.execute("SELECT estado FROM ficha WHERE id='ejemplo:n2'").fetchone()[0], "desaparecido")
        c = self.paso(db, [reg(1)], True, "2026-11-04")          # no se repite el aviso
        self.assertEqual(c["desaparecido"], 0)

    def test_un_sondeo_incompleto_no_cuenta(self):
        db = vigia.abrir_db()
        self.paso(db, [reg(1), reg(2)], True, "2026-11-01")
        for dia in ("2026-11-02", "2026-11-03", "2026-11-04"):
            self.assertEqual(self.paso(db, [reg(1)], False, dia)["desaparecido"], 0)
        self.assertEqual(db.execute("SELECT no_visto FROM ficha WHERE id='ejemplo:n2'").fetchone()[0], 0)

    def test_vuelve_a_aparecer(self):
        db = vigia.abrir_db()
        self.paso(db, [reg(1), reg(2)], True, "2026-11-01")
        self.paso(db, [reg(1)], True, "2026-11-02")
        self.paso(db, [reg(1)], True, "2026-11-03")
        c = self.paso(db, [reg(1), reg(2)], True, "2026-11-04")
        self.assertEqual(c["nuevo"], 1)
        self.assertEqual(db.execute("SELECT estado, no_visto FROM ficha WHERE id='ejemplo:n2'").fetchone(), ("nuevo", 0))

    def test_busquedas_separadas(self):
        db = vigia.abrir_db()
        vigia.sincronizar(db, "b1", "ejemplo", {"ejemplo:n1": reg(1)}, True, "2026-11-01")
        c = vigia.sincronizar(db, "b2", "ejemplo", {"ejemplo:n1": reg(1)}, True, "2026-11-01")
        self.assertEqual(c["nuevo"], 1)            # la misma ficha en otra búsqueda es nueva para esa búsqueda


class TestOsmDeVerdad(Base):
    """Fuente osm real con la respuesta real de Overpass grabada."""

    def pasada(self, js, hoy, **kw):
        with mock.patch.object(comun, "http_post", return_value=resp(js)), \
                mock.patch.object(comun, "resolver_zona", return_value=SEGOVIA):
            return vigia.ejecutar({"osm"}, hoy=hoy, **kw)

    def test_ciclo_completo(self):
        self.busquedas([{"nombre": "Dentistas de Segovia", "fuente": "osm", "zona": "Segovia",
                         "categorias": ["amenity=dentist"]}])
        js = overpass()
        r = self.pasada(js, "2026-11-22")
        self.assertEqual(r["codigo"], 0)
        self.assertEqual(r["totales"]["nuevo"], 5)
        md = self.informe("2026-11-22")
        self.assertIn("## Nuevo (5)", md)
        self.assertIn("Dentistas de Segovia", md)
        self.assertIn("Clínica dental Ejemplo Uno", md)
        # segunda pasada: idéntica -> nada nuevo
        r = self.pasada(js, "2026-11-23")
        self.assertEqual((r["totales"]["nuevo"], r["totales"]["igual"]), (0, 5))
        self.assertIn("## Nuevo (0)", self.informe("2026-11-23"))
        # edición trivial (check_date) -> no es un cambio
        js2 = copy.deepcopy(js)
        for el in js2["elements"]:
            el["tags"]["check_date"] = "2026-11-23"
        self.assertEqual(self.pasada(js2, "2026-11-24")["totales"]["cambiado"], 0)
        # un teléfono nuevo -> cambiado
        js3 = copy.deepcopy(js)
        js3["elements"][0]["tags"]["phone"] = "+34 921 00 00 00"
        r = self.pasada(js3, "2026-11-25")
        self.assertEqual(r["totales"]["cambiado"], 1)
        md = self.informe("2026-11-25")
        self.assertIn("## Cambiado (1)", md)
        self.assertIn("telefono_1", md)
        # un negocio sale de OSM: una pasada no basta, dos sí
        js4 = copy.deepcopy(js3)
        quitado = js4["elements"].pop(1)
        self.assertEqual(self.pasada(js4, "2026-11-26")["totales"]["desaparecido"], 0)
        r = self.pasada(js4, "2026-11-27")
        self.assertEqual(r["totales"]["desaparecido"], 1)
        md = self.informe("2026-11-27")
        self.assertIn("## Desaparecido (1)", md)
        self.assertIn("openstreetmap.org/node/%d" % quitado["id"], md)

    def test_overpass_caido_no_hace_desaparecer_nada(self):
        self.busquedas([{"fuente": "osm", "zona": "Segovia", "categorias": ["amenity=dentist"]}])
        self.pasada(overpass(), "2026-11-22")
        caido = comun.Respuesta(ok=False, status=504, texto="", error="HTTP 504")
        with mock.patch.object(comun, "http_post", return_value=caido), \
                mock.patch.object(comun, "resolver_zona", return_value=SEGOVIA), \
                mock.patch.object(osm.time, "sleep"):
            for dia in ("2026-11-23", "2026-11-24", "2026-11-25"):
                r = vigia.ejecutar({"osm"}, hoy=dia)
                self.assertEqual(r["codigo"], 2)
                self.assertEqual(r["sondeos"][0]["estado"], "fallo")
        self.assertEqual(self.db().execute("SELECT count(*) FROM ficha WHERE estado='desaparecido'").fetchone()[0], 0)
        cur = self.db().execute("SELECT valor, fallos, reintentar_tras FROM cursor").fetchone()
        self.assertEqual(cur[0], "2026-11-22")             # el cursor no avanzó
        self.assertEqual(cur[1], 3)
        self.assertEqual(cur[2], "2026-11-29")             # 2026-11-25 + 2**2 días


class TestVentana(Base):
    def test_borme_cursor_solape_y_sin_desaparicion(self):
        self.busquedas([{"nombre": "Segovia", "fuente": "borme", "provincia": "Segovia"}])
        consultas = []
        cat = fuente_falsa(registros_borme, consultas=consultas)
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat, [])):
            r = vigia.ejecutar({"borme"}, hoy="2026-11-22")
            self.assertEqual(r["totales"]["nuevo"], 4)
            self.assertNotIn("desde", consultas[0])          # primera vez: la fuente decide su ventana
            self.assertEqual(consultas[0]["hasta"], "2026-11-22")
            # el día siguiente la ventana trae otras cosas y las de ayer no están: no es «desaparecido»
            cat2 = fuente_falsa(lambda: [])
            with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat2, [])):
                for dia in ("2026-11-23", "2026-11-24", "2026-11-25"):
                    r = vigia.ejecutar({"borme"}, hoy=dia)
                    self.assertEqual(r["totales"]["desaparecido"], 0)
            self.assertEqual(self.db().execute("SELECT count(*) FROM ficha WHERE estado='desaparecido'").fetchone()[0], 0)
            consultas2 = []
            with mock.patch.object(vigia, "descubrir_fuentes",
                                   return_value=(fuente_falsa(registros_borme, consultas=consultas2), [])):
                r = vigia.ejecutar({"borme"}, hoy="2026-11-26")
            self.assertEqual(consultas2[0]["desde"], "2026-11-24")   # cursor 25 menos un día de solape
            self.assertEqual(r["totales"]["nuevo"], 0)               # los 4 ya estaban vistos

    def test_desde_manual_manda(self):
        self.busquedas([{"fuente": "borme", "provincia": "Segovia"}])
        consultas = []
        cat = fuente_falsa(lambda: [], consultas=consultas)
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat, [])):
            vigia.ejecutar({"borme"}, desde="2026-10-01", hoy="2026-11-22")
        self.assertEqual(consultas[0]["desde"], "2026-10-01")

    def test_borme_no_guarda_decisores(self):
        regs = registros_borme()
        regs[0]["decisor"] = {"nombre": "Persona Inventada", "cargo": "Administrador"}
        self.busquedas([{"fuente": "borme", "provincia": "Segovia"}])
        cat = fuente_falsa(lambda: regs)
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat, [])):
            vigia.ejecutar({"borme"}, hoy="2026-11-22")
        todo = json.dumps(self.db().execute("SELECT json FROM ficha").fetchall())
        self.assertNotIn("Persona Inventada", todo)
        self.assertNotIn("Persona Inventada", self.informe("2026-11-22"))


class TestFallos(Base):
    def test_error_seguido_de_hit_es_exito(self):
        self.busquedas([{"fuente": "ejemplo", "zona": {"nombre": "x"}}])
        cat = fuente_falsa(lambda: [reg(1)], anota=[("error", "servidor 1 caído"), ("hit", "ok en el 2")])
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat, [])):
            r = vigia.ejecutar({"ejemplo"}, hoy="2026-11-22")
        self.assertEqual(r["sondeos"][0]["estado"], "ok")
        self.assertEqual(r["codigo"], 0)

    def test_fallo_final_deja_pasar_lo_recibido_pero_no_mueve_cursor(self):
        self.busquedas([{"fuente": "ejemplo", "zona": {"nombre": "x"}}])
        cat = fuente_falsa(lambda: [reg(1)], anota=[("muro", "Just a moment")])
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat, [])):
            r = vigia.ejecutar({"ejemplo"}, hoy="2026-11-22")
        self.assertEqual(r["codigo"], 2)
        self.assertEqual(r["sondeos"][0]["estado"], "fallo")
        self.assertEqual(r["sondeos"][0]["nuevo"], 1)
        self.assertEqual(self.db().execute("SELECT fallos, valor FROM cursor").fetchone(), (1, ""))
        self.assertIn("fallo", self.informe("2026-11-22"))
        self.assertIn("reintentar a partir del 2026-11-23", self.informe("2026-11-22"))

    def test_excepcion_de_la_fuente(self):
        def mala(consulta):
            raise RuntimeError("se cayó")
            yield
        cat = {"ejemplo": {"id": "ejemplo", "meta": {}, "buscar": mala, "fichero": "x.py"}}
        self.busquedas([{"fuente": "ejemplo", "zona": {"nombre": "x"}}])
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat, [])):
            r = vigia.ejecutar({"ejemplo"}, hoy="2026-11-22")
        self.assertEqual(r["codigo"], 2)
        self.assertIn("se cayó", r["sondeos"][0]["motivo"])

    def test_corte_por_limite_no_es_sondeo_completo(self):
        self.busquedas([{"fuente": "ejemplo", "zona": {"nombre": "x"}}])
        with mock.patch.object(vigia, "descubrir_fuentes",
                               return_value=(fuente_falsa(lambda: [reg(1), reg(2), reg(3)]), [])):
            vigia.ejecutar({"ejemplo"}, hoy="2026-11-01", limite=10)
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(fuente_falsa(lambda: [reg(1), reg(2)]), [])):
            for dia in ("2026-11-02", "2026-11-03"):
                r = vigia.ejecutar({"ejemplo"}, hoy=dia, limite=2)
                self.assertEqual(r["sondeos"][0]["estado"], "cortado")
                self.assertEqual(r["totales"]["desaparecido"], 0)
        self.assertEqual(self.db().execute("SELECT count(*) FROM ficha WHERE estado='desaparecido'").fetchone()[0], 0)

    def test_fuente_desconocida_y_falta_de_clave(self):
        self.busquedas([{"fuente": "inexistente", "texto": "x"}, {"fuente": "ejemplo", "texto": "y"}])
        cat = fuente_falsa(lambda: [])
        cat["ejemplo"]["meta"] = {"requiere": ["CZ_CLAVE_QUE_NO_EXISTE"]}
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat, [])):
            r = vigia.ejecutar({"inexistente", "ejemplo"}, hoy="2026-11-22")
        self.assertEqual([s["estado"] for s in r["sondeos"]], ["fallo", "fallo"])
        self.assertIn("no conozco la fuente", r["sondeos"][0]["motivo"])
        self.assertIn("CZ_CLAVE_QUE_NO_EXISTE", r["sondeos"][1]["motivo"])

    def test_fuente_que_no_aplica_se_omite(self):
        self.busquedas([{"fuente": "ejemplo", "texto": "x"}])
        cat = fuente_falsa(lambda: [], anota=[("no_aplica", "sin equivalente")])
        with mock.patch.object(vigia, "descubrir_fuentes", return_value=(cat, [])):
            r = vigia.ejecutar({"ejemplo"}, hoy="2026-11-22")
        self.assertEqual(r["sondeos"][0]["estado"], "omitida")


class TestDescubrir(Base):
    def test_importa_fuentes_dinamicamente(self):
        cat, errores = vigia.descubrir_fuentes()
        self.assertTrue({"osm", "borme", "bdns", "overture"} <= set(cat))
        os.environ["CAZALEADS_FUENTES_EXTRA"] = str(RAIZ / "tests" / "fuentes_falsas")
        try:
            cat, errores = vigia.descubrir_fuentes()
        finally:
            del os.environ["CAZALEADS_FUENTES_EXTRA"]
        self.assertIn("falsa", cat)
        self.assertTrue(any(e["fichero"] == "rota.py" for e in errores))   # una rota no tumba a las demás


class TestCLI(Base):
    def correr(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = cz.main(list(argv))
        return rc, out.getvalue()

    def test_sin_fichero_explica_como_crearlo(self):
        rc, out = self.correr("vigia")
        self.assertEqual(rc, 1)
        self.assertIn("busquedas.json", out)
        self.assertIn("\"fuente\"", out)
        self.assertFalse(comun.ruta("salida", "novedades-%s.md" % comun.hoy()).exists())

    def test_fuentes_sin_busquedas(self):
        self.busquedas([{"fuente": "osm", "zona": "x"}])
        rc, out = self.correr("vigia", "--fuentes", "borme")
        self.assertEqual(rc, 1)
        self.assertIn("osm", out)

    def test_fecha_mala(self):
        self.busquedas([{"fuente": "osm", "zona": "x"}])
        rc, out = self.correr("vigia", "--desde", "ayer")
        self.assertEqual(rc, 1)
        self.assertIn("AAAA-MM-DD", out)

    def test_orden_completa_con_json(self):
        self.busquedas([{"nombre": "Dentistas", "fuente": "osm", "zona": "Segovia", "categorias": ["amenity=dentist"]}])
        with mock.patch.object(comun, "http_post", return_value=resp(overpass())), \
                mock.patch.object(comun, "resolver_zona", return_value=SEGOVIA):
            rc, out = self.correr("vigia", "--fuentes", "osm", "--json")
        self.assertEqual(rc, 0)
        d = json.loads(out)
        self.assertEqual(d["totales"]["nuevo"], 5)
        self.assertTrue(pathlib.Path(d["informe"]).exists())
        self.assertTrue(pathlib.Path(d["informe"]).name.startswith("novedades-"))

    def test_texto_humano(self):
        self.busquedas([{"nombre": "Dentistas", "fuente": "osm", "zona": "Segovia", "categorias": ["amenity=dentist"]}])
        with mock.patch.object(comun, "http_post", return_value=resp(overpass())), \
                mock.patch.object(comun, "resolver_zona", return_value=SEGOVIA):
            rc, out = self.correr("vigia", "--fuentes", "osm")
        self.assertEqual(rc, 0)
        self.assertIn("5 nuevos", out)
        self.assertIn("Informe:", out)

    def test_no_envia_nada(self):
        # el módulo no importa nada de correo ni sockets propios: solo comun.http_* a través de las fuentes
        src = (RAIZ / "scripts" / "vigia.py").read_text(encoding="utf-8")
        for prohibido in ("smtplib", "socket", "urllib", "requests", "http.client"):
            self.assertNotIn("import " + prohibido, src)


if __name__ == "__main__":
    unittest.main()
