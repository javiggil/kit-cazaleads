"""Pruebas de scripts/corridas.py, sin red: corridas, resolver, fechas en español, aplicar (la única puerta
para cambiar el estado de un lead), resumen, lote y migración. Cada prueba trabaja en una carpeta temporal
(CAZALEADS_DIR) y con «hoy» fijo (lunes 2026-11-23).
Ejecutar: cd cazaleads && python3 -m unittest tests.test_corridas -v
"""
import contextlib
import io
import json
import os
import pathlib
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import corridas  # noqa: E402
import fusionar  # noqa: E402
import pipeline  # noqa: E402

FALSAS = RAIZ / "tests" / "fuentes_falsas"
A, B, C, D, E, F = ("cz_aaaa000001", "cz_bbbb000002", "cz_cccc000003", "cz_dddd000004", "cz_eeee000005",
                    "cz_ffff000006")


def ficha(id_, nombre, direccion, telefono="", canal="visita", alternativos=(), fuentes=("osm",), **extra):
    f = comun.ficha_nueva(nombre)
    f.update({"id": id_, "direccion": direccion, "municipio": "Málaga", "telefono": telefono, "canal": canal,
              "canales_alternativos": [{"canal": c} for c in alternativos], "fuentes": list(fuentes),
              "ids_fuente": ["%s/%s" % (fuentes[0], id_)], "puntuacion": 50})
    f.update(extra)
    return f


def fichas_prueba():
    return [
        ficha(A, "Clínica Dental Gema Martínez", "Calle Mármoles 2", "+34952210788", alternativos=("llamada",)),
        ficha(B, "Clínica Dental La Victoria", "Calle Victoria 4", "+34952651110"),
        ficha(C, "Clínica Dental de la Victoria", "Calle Victoria 3", "+34952651110"),
        ficha(D, "Kantis", "Calle Victoria 31", "+34634173045"),
        ficha(E, "Fisios Centro Málaga", "Plaza de la Merced 5", "+34951000005", fuentes=("overture",)),
        ficha(F, "Fisioterapia Soho", "Calle Tomás Heredia 9", "+34951000006", fuentes=("overture",)),
    ]


class Base(unittest.TestCase):
    HOY = "2026-11-23"          # lunes

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cz-corridas-")
        self._env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp})
        self._env.start()
        self._hoy = mock.patch.object(comun, "hoy", lambda: self.HOY)
        self._hoy.start()

    def tearDown(self):
        self._hoy.stop()
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def pon_fichas(self, fichas=None):
        comun.guardar_fichas(fichas if fichas is not None else fichas_prueba())

    def ruta_json(self, ids, nombre="ruta-20261122.json", mtime=None):
        p = comun.ruta("salida", nombre)
        p.write_text(json.dumps({"fecha": "2026-11-22", "paradas": [
            {"orden": i + 1, "id": x} for i, x in enumerate(ids)]}), encoding="utf-8")
        if mtime:
            os.utime(p, (mtime, mtime))
        return p

    def fila(self, id_):
        return {f["id"]: f for f in pipeline._leer_pipeline()}.get(id_)

    def ficha(self, id_):
        return {f["id"]: f for f in comun.cargar_fichas()}[id_]

    def cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = corridas.main(list(argv))
        return rc, out.getvalue()


class TestFechas(unittest.TestCase):
    REF = "2026-11-23"          # lunes

    def f(self, texto):
        return corridas.parsear_fecha(texto, hoy=self.REF)

    def test_iso_y_relativas(self):
        self.assertEqual(self.f("2026-12-01"), "2026-12-01")
        self.assertEqual(self.f("hoy"), "2026-11-23")
        self.assertEqual(self.f("mañana"), "2026-11-24")
        self.assertEqual(self.f("Mañana por la mañana"), "2026-11-24")
        self.assertEqual(self.f("pasado mañana"), "2026-11-25")
        self.assertEqual(self.f("en 3 dias"), "2026-11-26")
        self.assertEqual(self.f("en 3 días"), "2026-11-26")
        self.assertEqual(self.f("dentro de dos semanas"), "2026-12-07")
        self.assertEqual(self.f("en una semana"), "2026-11-30")

    def test_dias_de_la_semana_son_el_proximo(self):
        self.assertEqual(self.f("jueves"), "2026-11-26")
        self.assertEqual(self.f("el jueves a las 10"), "2026-11-26")
        self.assertEqual(self.f("el lunes"), "2026-11-30")          # hoy es lunes: el próximo, no hoy
        self.assertEqual(self.f("el próximo domingo"), "2026-11-29")
        self.assertEqual(self.f("el miércoles"), "2026-11-25")

    def test_semana_que_viene(self):
        self.assertEqual(self.f("la semana que viene"), "2026-11-30")
        self.assertEqual(self.f("el viernes de la semana que viene"), "2026-12-04")

    def test_dia_del_mes_y_fecha_con_mes(self):
        self.assertEqual(self.f("el 3"), "2026-12-03")               # el 3 de este mes ya pasó
        self.assertEqual(self.f("el 25"), "2026-11-25")
        self.assertEqual(self.f("el 3 de diciembre"), "2026-12-03")
        self.assertEqual(self.f("3 de enero"), "2027-01-03")         # ya pasó este año: el que viene
        self.assertEqual(self.f("el 3 de diciembre de 2027"), "2027-12-03")
        self.assertEqual(self.f("24/12"), "2026-12-24")

    def test_no_entiende(self):
        for t in ("", "cuando pueda", "el 45 de nada", "2026-13-40"):
            self.assertIsNone(self.f(t), t)

    def test_usa_comun_hoy_si_no_se_inyecta(self):
        with mock.patch.object(comun, "hoy", lambda: "2026-11-23"):
            self.assertEqual(corridas.parsear_fecha("mañana"), "2026-11-24")


class TestCorridas(Base):
    def test_nueva_lista_usar_cerrar(self):
        c1 = corridas.nueva("dentistas Málaga centro", "nota")
        self.assertEqual(c1["id"], "c-20261123-dentistas-malaga-centro")
        self.assertEqual(corridas.activa()["id"], c1["id"])
        c2 = corridas.nueva("fisios Málaga")
        self.assertEqual(corridas.activa()["id"], c2["id"])
        self.assertEqual([c["id"] for c in corridas.lista()], [c1["id"], c2["id"]])
        self.assertEqual(corridas.usar("dentistas")["id"], c1["id"])          # por trozo del nombre
        self.assertEqual(corridas.activa()["id"], c1["id"])
        self.assertEqual(corridas.cerrar(c1["id"])["estado"], "cerrada")
        self.assertEqual(corridas.activa()["id"], c2["id"])                   # pasa a otra abierta
        self.assertIsNone(corridas.usar("no existe"))
        self.assertEqual(corridas.nueva("fisios Málaga")["id"], c2["id"] + "-2")   # id único

    def test_apuntar_busqueda_crea_corrida_si_no_hay(self):
        corridas.apuntar_busqueda("osm", "dentist en Málaga", 12)
        c = corridas.activa()
        self.assertEqual(c["nombre"], "dentist en Málaga")
        self.assertEqual(c["busquedas"], [{"fuente": "osm", "resumen": "dentist en Málaga", "n": 12, "fecha": self.HOY}])
        corridas.apuntar_busqueda("overture", "dentist en Málaga", 5)
        self.assertEqual(len(corridas.activa()["busquedas"]), 2)

    def test_etiquetar_fichas_solo_las_nuevas_o_con_registros_nuevos(self):
        corridas.nueva("uno")
        fs = fichas_prueba()
        self.assertEqual(corridas.etiquetar_fichas(fs, {"osm/" + A}), 6)       # sin etiqueta: todas las que traen crudo
        corridas.nueva("dos")
        self.assertEqual(corridas.etiquetar_fichas(fs, {"osm/" + B}), 1)       # solo B recibe registro nuevo
        self.assertEqual(fs[1]["corridas"], [corridas.lista()[0]["id"], corridas.lista()[1]["id"]])
        self.assertEqual(len(fs[0]["corridas"]), 1)
        sin_crudo = ficha("cz_x", "Importado", "Calle X")
        sin_crudo["ids_fuente"] = []
        self.assertEqual(corridas.etiquetar_fichas([sin_crudo], {"osm/z"}), 0)  # sin crudo: tal cual

    def test_etiquetar_sin_corridas_crea_primera(self):
        fs = fichas_prueba()
        corridas.etiquetar_fichas(fs, None)
        self.assertEqual(corridas.lista()[0]["nombre"], "Primera corrida")
        self.assertTrue(all(f["corridas"] == [corridas.lista()[0]["id"]] for f in fs))


class TestMigracion(Base):
    def test_primera_corrida_columna_y_altas_importadas(self):
        self.pon_fichas()
        viejas = [c for c in pipeline.COLUMNAS if c != "corrida"]
        comun.escribir_csv(comun.ruta("pipeline.csv"), [
            {"id": A, "nombre": "Clínica Dental Gema Martínez", "estado": "NUEVO", "canal": "visita", "toques": "0"},
            {"id": B, "nombre": "Clínica Dental La Victoria", "estado": "CONTACTADO", "canal": "visita", "toques": "1"},
        ], viejas)
        self.assertFalse(comun.ruta("corridas.json").exists())
        lista = corridas.lista()
        self.assertEqual([c["nombre"] for c in lista], ["Primera corrida"])
        cid = lista[0]["id"]
        self.assertEqual(corridas.activa()["id"], cid)
        self.assertTrue(all(f["corridas"] == [cid] for f in comun.cargar_fichas()))
        self.assertEqual({r["id"]: r["corrida"] for r in pipeline._leer_pipeline()}, {A: cid, B: cid})
        cabecera = comun.ruta("pipeline.csv").read_text(encoding="utf-8-sig").splitlines()[0]
        self.assertTrue(cabecera.startswith("corrida,id,"))
        ev = comun.leer_jsonl(comun.ruta("eventos.jsonl"))
        self.assertEqual([(e["id"], e["tipo"], e["origen"], e["a"]) for e in ev],
                         [(A, "alta", "importado", "NUEVO"), (B, "alta", "importado", "CONTACTADO")])

    def test_es_idempotente(self):
        self.pon_fichas()
        pipeline._guardar_pipeline([dict({c: "" for c in pipeline.COLUMNAS}, id=A, nombre="x", estado="NUEVO", toques="0")])
        corridas.lista()
        corridas.lista()
        corridas.resumen()
        self.assertEqual(len(corridas.lista()), 1)
        self.assertEqual(len(comun.leer_jsonl(comun.ruta("eventos.jsonl"))), 1)

    def test_sin_fichas_no_crea_nada(self):
        self.assertEqual(corridas.lista(), [])
        self.assertIsNone(corridas.activa())


class TestResolver(Base):
    def setUp(self):
        super().setUp()
        self.pon_fichas()

    def test_por_id_y_telefono(self):
        self.assertEqual([c["id"] for c in corridas.resolver(A)], [A])
        self.assertEqual(corridas.resolver(A)[0]["parecido"], 1.0)
        self.assertEqual([c["id"] for c in corridas.resolver("952 21 07 88")], [A])
        self.assertEqual([c["id"] for c in corridas.resolver("+34 634 17 30 45")], [D])
        # un teléfono compartido por dos fichas: dos candidatos a 1.0, es ambiguo
        cands = corridas.resolver("952651110")
        self.assertEqual({c["id"] for c in cands}, {B, C})
        self.assertTrue(corridas._es_ambiguo(cands))

    def test_por_nombre_sin_tildes_y_con_erratas(self):
        for texto in ("gema martinez", "Gema Martínez", "la de gema", "gema martines"):
            cands = corridas.resolver(texto)
            self.assertEqual(cands[0]["id"], A, texto)
            self.assertFalse(corridas._es_ambiguo(cands), texto)
        self.assertEqual(corridas.resolver("kantis")[0]["id"], D)

    def test_por_direccion(self):
        cands = corridas.resolver("la de calle victoria 31")
        self.assertEqual(cands[0]["id"], D)
        self.assertFalse(corridas._es_ambiguo(cands))

    def test_ambiguo_dos_parecidos(self):
        cands = corridas.resolver("la clínica de la victoria")
        self.assertEqual({c["id"] for c in cands[:2]}, {B, C})
        self.assertLess(abs(cands[0]["parecido"] - cands[1]["parecido"]), 0.08)
        self.assertTrue(corridas._es_ambiguo(cands))

    def test_ambiguo_si_el_mejor_no_llega_a_0_6(self):
        cands = corridas.resolver("clínica")
        self.assertTrue(corridas._es_ambiguo(cands))
        self.assertEqual(corridas.resolver("zzzz qqqq"), [])
        self.assertTrue(corridas._es_ambiguo([]))

    def test_candidatos_traen_los_campos_del_contrato(self):
        c = corridas.resolver("kantis")[0]
        for k in ("id", "nombre", "direccion", "estado", "parecido"):
            self.assertIn(k, c)

    def test_posiciones_de_la_ultima_ruta(self):
        self.ruta_json([D, A, B], "ruta-20261120.json", mtime=time.time() - 500)
        self.ruta_json([E, F, A], "ruta-20261122.json", mtime=time.time())    # la más reciente manda
        for texto, esperado in (("la primera", E), ("la 2", F), ("parada 3", A), ("la tercera", A),
                                ("la última", A), ("el 1", E), ("la segunda de la ruta", F)):
            cands = corridas.resolver(texto)
            self.assertEqual([c["id"] for c in cands], [esperado], texto)
            self.assertEqual(cands[0]["parecido"], 1.0)
            self.assertFalse(corridas._es_ambiguo(cands))
        self.assertEqual(corridas.resolver("parada 9"), [])                  # fuera de la ruta

    def test_sin_ruta_la_primera_no_es_nadie(self):
        self.assertEqual(corridas.resolver("la primera"), [])

    def test_prefiere_la_ruta_a_igualdad_de_nombre(self):
        gemela = ficha("cz_gggg000007", "Clínica Dental Gema Martínez", "Avenida Lejana 99", "+34950000007")
        self.pon_fichas(fichas_prueba() + [gemela])
        self.assertTrue(corridas._es_ambiguo(corridas.resolver("gema martinez")))
        self.ruta_json([A])
        cands = corridas.resolver("gema martinez")
        self.assertEqual(cands[0]["id"], A)
        self.assertFalse(corridas._es_ambiguo(cands))

    def test_prefiere_la_corrida_activa(self):
        gemela = ficha("cz_gggg000007", "Clínica Dental Gema Martínez", "Avenida Lejana 99", "+34950000007")
        fs = fichas_prueba() + [gemela]
        c1 = corridas.nueva("uno")
        for f in fs:
            f["corridas"] = [c1["id"]] if f["id"] != gemela["id"] else []
        self.pon_fichas(fs)
        cands = corridas.resolver("gema martinez")
        self.assertEqual(cands[0]["id"], A)
        self.assertFalse(corridas._es_ambiguo(cands))


class TestAplicar(Base):
    def setUp(self):
        super().setUp()
        self.pon_fichas()

    def ap(self, **cambio):
        return corridas.aplicar(cambio)

    def test_alta_automatica_y_antes_despues(self):
        self.assertIsNone(self.fila(A))
        r = self.ap(id=A, estado="CONTACTADO", canal="visita", nota="pasé por allí")
        self.assertTrue(r["ok"], r)
        self.assertFalse(r["antes"]["en_pipeline"])
        self.assertEqual(r["despues"]["estado"], "CONTACTADO")
        self.assertEqual(r["despues"]["toques"], 1)
        self.assertEqual(self.fila(A)["corrida"], corridas.activa()["id"])
        tipos = [e["tipo"] for e in comun.leer_jsonl(comun.ruta("eventos.jsonl")) if e["id"] == A]
        self.assertEqual(tipos, ["alta", "toque"])

    def test_contactado_suma_toque_y_cambia_de_canal(self):
        r = self.ap(id=A, estado="hablé", canal="visita", proxima="el jueves")
        self.assertEqual(r["despues"]["estado"], "CONTACTADO")
        self.assertEqual(r["despues"]["toques"], 1)
        self.assertEqual(r["despues"]["fecha_proxima"], "2026-11-26")        # la dicha, no la de la cadencia
        self.assertEqual(r["despues"]["canal"], "llamada")                    # cadencia: cambia de canal
        r2 = self.ap(id=A, estado="contactado", canal="llamada", resultado="sin_respuesta")
        self.assertEqual(r2["despues"]["toques"], 2)
        self.assertEqual(r2["antes"]["toques"], 1)

    def test_tres_toques_y_pasa_a_en_pausa(self):
        for _ in range(3):
            r = self.ap(id=B, estado="contactado")
        self.assertEqual(r["despues"]["toques"], 3)
        self.assertEqual(r["despues"]["estado"], "EN_PAUSA")
        self.assertEqual(r["despues"]["proxima_accion"], "Otra ronda de tres toques")
        # un toque nuevo lo devuelve a CONTACTADO con el contador a cero (ronda 2)
        r4 = self.ap(id=B, estado="contactado")
        self.assertEqual((r4["despues"]["estado"], r4["despues"]["toques"]), ("CONTACTADO", 1))

    def test_no_estaba_es_toque_sin_cambio_de_estado(self):
        r = self.ap(id=A, estado="no estaba", canal="visita")
        self.assertTrue(r["ok"])
        self.assertEqual(r["despues"]["estado"], "NUEVO")                     # no cambia
        self.assertEqual(r["despues"]["toques"], 1)                           # pero cuenta como toque
        self.assertEqual(r["despues"]["resultado"], "no_estaba")
        ev = comun.leer_jsonl(comun.ruta("eventos.jsonl"))[-1]
        self.assertEqual((ev["tipo"], ev["de"], ev["a"], ev["resultado"]), ("toque", "NUEVO", "NUEVO", "no_estaba"))
        self.ap(id=A, estado="contactado")
        r3 = self.ap(id=A, estado="no estaba")                                # el tercero sin respuesta pausa
        self.assertEqual(r3["despues"]["estado"], "EN_PAUSA")
        self.assertEqual(r3["despues"]["toques"], 3)

    def test_respondio_cita_propuesta_ganado(self):
        r = self.ap(id=A, estado="respondió")
        self.assertEqual(r["despues"]["estado"], "RESPONDIO")
        r = self.ap(id=A, estado="cita", proxima="el jueves", nota="en su clínica")
        self.assertEqual((r["despues"]["estado"], r["despues"]["fecha_proxima"]), ("CITA", "2026-11-26"))
        self.assertEqual(comun.leer_jsonl(comun.ruta("eventos.jsonl"))[-1]["tipo"], "cita")
        r = self.ap(id=A, estado="propuesta")
        self.assertEqual(r["despues"]["estado"], "PROPUESTA")
        r = self.ap(id=A, estado="cliente")
        self.assertEqual(r["despues"]["estado"], "GANADO")
        self.assertEqual(self.fila(A)["relacion_previa"], "si")
        self.assertEqual(self.fila(A)["fecha_proxima"], "")

    def test_perdido_y_no_interesa(self):
        r = self.ap(id=B, estado="no interesa", nota="ya tiene quien se lo lleva")
        self.assertEqual((r["despues"]["estado"], r["despues"]["resultado"]), ("PERDIDO", "no_interesa"))
        r = self.ap(id=D, estado="contactado", resultado="negativa")           # una negativa cierra a la primera
        self.assertEqual(r["despues"]["estado"], "PERDIDO")
        r = self.ap(id=E, estado="perdido")
        self.assertEqual(r["despues"]["estado"], "PERDIDO")

    def test_baja_va_a_exclusion_y_marca_la_ficha(self):
        r = self.ap(id=A, estado="no contactar", nota="lo pidió en persona")
        self.assertEqual(r["despues"]["estado"], "NO_CONTACTAR")
        self.assertTrue(self.ficha(A)["no_contactar"])
        ex = pipeline._leer_exclusion()
        self.assertIn("+34952210788", [x["valor"] for x in ex])
        self.assertEqual(comun.leer_jsonl(comun.ruta("eventos.jsonl"))[-1]["tipo"], "baja")

    def test_frase_de_baja_en_la_nota_sin_estado(self):
        r = self.ap(id=D, nota="me dijo: no me llaméis más")
        self.assertEqual(r["despues"]["estado"], "NO_CONTACTAR")
        self.assertIn("+34634173045", [x["valor"] for x in pipeline._leer_exclusion()])
        self.assertTrue(r["lineas_baja"])

    def test_baja_con_motivo(self):
        r = self.ap(id=E, baja="a petición del titular por correo")
        self.assertEqual(r["despues"]["estado"], "NO_CONTACTAR")
        self.assertIn("a petición del titular por correo", [x["motivo"] for x in pipeline._leer_exclusion()][0])

    def test_la_baja_sobrevive_a_otros_cambios_y_a_la_fusion(self):
        self.ap(id=A, estado="no contactar")
        r = self.ap(id=A, estado="contactado")                                 # no se reabre
        self.assertFalse(r["ok"])
        self.assertIn("NO_CONTACTAR", r["motivo"])
        self.assertEqual(self.fila(A)["estado"], "NO_CONTACTAR")
        self.assertTrue(self.ap(id=A, nota="solo una nota")["ok"])             # las notas sí
        # una fusión posterior con el mismo teléfono en el crudo la deja fuera
        crudo = [comun.registro_crudo(nombre="Clínica Dental Gema Martínez SL", fuente="osm", id_fuente="n/999",
                                      telefono_1="+34952210788", direccion="Calle Mármoles 2", municipio="Málaga",
                                      lat=36.72, lon=-4.42)]
        comun.escribir_jsonl(comun.ruta("crudo", "osm-20261123-100000.jsonl"), crudo)
        inf = fusionar.ejecutar(hoy=self.HOY)
        self.assertTrue(inf["ok"])
        self.assertTrue(any(f.get("no_contactar") and f.get("telefono") == "+34952210788"
                            for f in comun.cargar_fichas()))

    def test_estado_desconocido_no_toca_nada(self):
        self.ap(id=A, estado="contactado")
        r = self.ap(id=A, estado="volando")
        self.assertFalse(r["ok"])
        self.assertIn("Estado desconocido", r["motivo"])
        self.assertEqual(r["antes"], r["despues"])
        self.assertEqual(self.fila(A)["toques"], "1")

    def test_id_inexistente_y_sin_destinatario(self):
        self.assertFalse(self.ap(id="cz_nadie", estado="cita")["ok"])
        self.assertFalse(self.ap(estado="cita")["ok"])
        self.assertFalse(self.ap(id=A)["ok"])                                  # nada que cambiar

    def test_buscar_ambiguo_no_aplica_nada_y_devuelve_candidatos(self):
        r = self.ap(buscar="la clínica de la victoria", estado="cita")
        self.assertFalse(r["ok"])
        self.assertEqual({c["id"] for c in r["candidatos"][:2]}, {B, C})
        self.assertIsNone(self.fila(B))
        self.assertIsNone(self.fila(C))
        self.assertEqual(comun.leer_jsonl(comun.ruta("eventos.jsonl")), [])
        r = self.ap(buscar="nadie de nada", estado="cita")
        self.assertFalse(r["ok"])
        self.assertEqual(r["candidatos"], [])

    def test_buscar_claro_y_posicion_de_ruta(self):
        self.ruta_json([D, A])
        r = self.ap(buscar="la primera", estado="contactado")
        self.assertEqual(r["id"], D)
        r = self.ap(buscar="gema martinez", estado="respondió")
        self.assertEqual(r["id"], A)

    def test_proxima_ininteligible(self):
        r = self.ap(id=A, estado="contactado", proxima="cuando pueda")
        self.assertTrue(r["ok"])                                               # el resto se apunta
        self.assertTrue(any("cuando pueda" in a for a in r["avisos"]))
        r = self.ap(id=B, proxima="cuando pueda")
        self.assertFalse(r["ok"])

    def test_solo_nota_o_solo_fecha(self):
        self.ap(id=A, estado="contactado")
        r = self.ap(id=A, nota="le gustó el folleto", proxima="en 3 días")
        self.assertEqual(r["despues"]["estado"], "CONTACTADO")
        self.assertEqual(r["despues"]["toques"], 1)                            # una nota no es un toque
        self.assertEqual(r["despues"]["fecha_proxima"], "2026-11-26")
        self.assertIn("le gustó el folleto", self.fila(A)["notas"])
        self.assertEqual(comun.leer_jsonl(comun.ruta("eventos.jsonl"))[-1]["tipo"], "nota")

    def test_origen_en_el_evento(self):
        corridas.aplicar({"id": A, "estado": "contactado"}, origen="panel")
        self.assertEqual(comun.leer_jsonl(comun.ruta("eventos.jsonl"))[-1]["origen"], "panel")
        corridas.aplicar({"id": B, "estado": "contactado"}, origen="raro")
        self.assertEqual(comun.leer_jsonl(comun.ruta("eventos.jsonl"))[-1]["origen"], "cli")

    def test_no_lanza_con_basura(self):
        self.assertFalse(corridas.aplicar(None)["ok"])
        self.assertFalse(corridas.aplicar({"id": ["no", "es", "texto"], "estado": 3})["ok"])


class TestPipelinePasaPorCorridas(Base):
    def setUp(self):
        super().setUp()
        self.pon_fichas()

    def cz(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = pipeline.main(["pipeline"] + list(argv))
        return rc, out.getvalue()

    def test_estado_nota_y_baja_dejan_eventos(self):
        self.cz("alta", "--incluir-sin-puntuar")
        rc, out = self.cz("estado", A, "CONTACTADO", "--canal", "visita", "--nota", "primera visita")
        self.assertEqual(rc, 0)
        self.assertIn("ahora CONTACTADO, toque 1 de 3", out)
        self.cz("nota", A, "le llamo el jueves")
        rc, out = self.cz("baja", B, "--motivo", "lo pidió")
        self.assertIn("Baja hecha", out)
        ev = [(e["id"], e["tipo"], e["origen"]) for e in comun.leer_jsonl(comun.ruta("eventos.jsonl"))
              if e["tipo"] != "alta"]
        self.assertEqual(ev, [(A, "toque", "cli"), (A, "nota", "cli"), (B, "baja", "cli")])

    def test_alta_rellena_corrida_y_registra_eventos(self):
        cid = corridas.nueva("dentistas")["id"]
        self.pon_fichas([dict(f, corridas=[cid]) for f in fichas_prueba()])
        rc, out = self.cz("alta", "--incluir-sin-puntuar")
        self.assertEqual(rc, 0)
        filas = pipeline._leer_pipeline()
        self.assertEqual(len(filas), 6)
        self.assertTrue(all(f["corrida"] == cid for f in filas))
        altas = [e for e in comun.leer_jsonl(comun.ruta("eventos.jsonl")) if e["tipo"] == "alta"]
        self.assertEqual(len(altas), 6)
        self.assertEqual({e["origen"] for e in altas}, {"cli"})

    def test_estado_acepta_expresiones_del_lenguaje_llano_y_conserva_errores(self):
        self.cz("alta", "--incluir-sin-puntuar")
        rc, out = self.cz("estado", A, "CITA", "--fecha", "el jueves")
        self.assertEqual(rc, 0)
        self.assertEqual(self.fila(A)["fecha_proxima"], "2026-11-26")
        rc, out = self.cz("estado", A, "VOLANDO")
        self.assertEqual(rc, 1)
        self.assertIn("Estado desconocido", out)
        rc, out = self.cz("estado", "cz_nadie", "CITA")
        self.assertEqual(rc, 1)
        rc, out = self.cz("estado", A, "RESPONDIO", "--fecha", "zzz")           # fecha mala: aviso y sigue, como siempre
        self.assertEqual(rc, 0)
        self.assertIn("no es AAAA-MM-DD", out)


class TestResumen(Base):
    def test_dos_corridas(self):
        c1 = corridas.nueva("dentistas")
        c2 = corridas.nueva("fisios")
        fs = fichas_prueba()
        for f in fs:
            f["corridas"] = [c1["id"]] if f["id"] in (A, B, C, D) else [c2["id"]]
        self.pon_fichas(fs)
        ap = corridas.aplicar
        ap({"id": A, "estado": "contactado", "canal": "visita"})
        ap({"id": A, "estado": "cita", "proxima": "el jueves"})
        ap({"id": A, "estado": "ganado"})
        ap({"id": B, "estado": "contactado", "canal": "llamada"})
        ap({"id": B, "estado": "no interesa"})
        ap({"id": C, "estado": "no estaba", "canal": "visita"})
        ap({"id": D, "estado": "no contactar"})
        ap({"id": E, "estado": "contactado", "canal": "visita"})
        ap({"id": E, "estado": "respondió"})
        ap({"id": E, "nota": "llamar esta tarde", "proxima": "hoy"})
        ap({"id": F, "nota": "pendiente de mirar", "proxima": "2026-11-20"})    # en pipeline, atrasada
        s1, s2, st = corridas.resumen(c1["id"]), corridas.resumen(c2["id"]), corridas.resumen()
        self.assertEqual((s1["corrida"], s2["corrida"], st["corrida"]), (c1["id"], c2["id"], "todas"))
        self.assertEqual((s1["leads"], s1["con_telefono"], s1["en_pipeline"]), (4, 4, 4))
        self.assertEqual(s1["por_estado"], {"GANADO": 1, "PERDIDO": 1, "NUEVO": 1, "NO_CONTACTAR": 1})
        self.assertEqual((s1["contactados"], s1["respondieron"], s1["citas"], s1["ganados"]), (3, 1, 1, 1))
        self.assertEqual((s1["perdidos"], s1["no_contactar"], s1["propuestas"]), (1, 1, 1))
        self.assertEqual(s1["toques"], 3)                                       # A:1, B:1, C(no estaba):1
        self.assertEqual(s1["toques_medios"], 1.0)
        self.assertEqual(s1["tasa_contacto"], 0.75)                             # 3 de 4 en pipeline
        self.assertAlmostEqual(s1["tasa_respuesta"], 1 / 3, places=3)
        self.assertAlmostEqual(s1["tasa_cita"], 1 / 3, places=3)
        self.assertAlmostEqual(s1["tasa_ganado"], 1 / 3, places=3)
        self.assertEqual(s1["por_canal"], {"visita": {"contactados": 2, "citas": 1, "ganados": 1},
                                           "llamada": {"contactados": 1, "citas": 0, "ganados": 0}})
        self.assertEqual(s1["por_fuente"], {"osm": {"leads": 4, "citas": 1, "ganados": 1}})
        self.assertEqual((s2["leads"], s2["en_pipeline"], s2["contactados"], s2["respondieron"], s2["citas"]),
                         (2, 2, 1, 1, 0))
        self.assertEqual((s2["hoy"], s2["atrasadas"]), (1, 1))
        self.assertEqual(s2["por_fuente"], {"overture": {"leads": 2, "citas": 0, "ganados": 0}})
        self.assertEqual((st["leads"], st["en_pipeline"], st["contactados"]), (6, 6, 4))
        self.assertEqual(st["toques"], s1["toques"] + s2["toques"])
        self.assertTrue(st["ultimo_evento"])
        self.assertTrue(set(s1) >= {"tasa_contacto", "tasa_respuesta", "tasa_cita", "tasa_ganado", "por_canal",
                                    "por_fuente", "hoy", "atrasadas", "ultimo_evento", "toques_medios"})

    def test_denominador_cero(self):
        c = corridas.nueva("vacía")
        self.pon_fichas([dict(f, corridas=[c["id"]]) for f in fichas_prueba()[:2]])
        s = corridas.resumen(c["id"])
        self.assertEqual((s["tasa_contacto"], s["tasa_respuesta"], s["tasa_cita"], s["tasa_ganado"]), (0, 0, 0, 0))
        self.assertEqual((s["leads"], s["en_pipeline"], s["toques_medios"]), (2, 0, 0))

    def test_historial_filtra_y_ordena(self):
        c1 = corridas.nueva("uno")
        self.pon_fichas([dict(f, corridas=[c1["id"]]) for f in fichas_prueba()])
        corridas.aplicar({"id": A, "estado": "contactado"})
        corridas.aplicar({"id": B, "estado": "contactado"})
        corridas.aplicar({"id": A, "estado": "cita"})
        h = corridas.historial(A)
        self.assertEqual([e["tipo"] for e in h], ["cita", "toque", "alta"])      # de lo último a lo primero
        self.assertEqual(len(corridas.historial(corrida=c1["id"])), 5)
        self.assertEqual(len(corridas.historial(limite=2)), 2)
        self.assertEqual(corridas.historial(corrida="otra"), [])
        for k in ("ts", "id", "nombre", "corrida", "tipo", "de", "a", "canal", "resultado", "nota", "proxima", "origen"):
            self.assertIn(k, h[0])


class TestCLI(Base):
    def setUp(self):
        super().setUp()
        self.pon_fichas()

    def test_corrida_ordenes(self):
        rc, out = self.cli("corrida", "nueva", "dentistas", "Málaga", "--nota", "x")
        self.assertEqual(rc, 0)
        self.assertIn("creada y activa", out)
        rc, out = self.cli("corrida", "lista")
        self.assertIn("dentistas Málaga", out)
        rc, out = self.cli("corrida", "lista", "--json")
        self.assertEqual(json.loads(out)["activa"], corridas.activa()["id"])
        self.assertEqual(self.cli("corrida", "usar", "zzz")[0], 1)
        rc, out = self.cli("corrida", "cerrar", "dentistas")
        self.assertIn("cerrada", out)

    def test_resumen_y_todas(self):
        self.cli("corrida", "nueva", "uno")
        self.cli("corrida", "nueva", "dos")
        rc, out = self.cli("corrida", "resumen", "--todas")
        self.assertIn("Comparativa de 3 corridas", out)                          # Primera corrida + uno + dos
        rc, out = self.cli("corrida", "resumen", "--todas", "--json")
        d = json.loads(out)
        self.assertEqual(len(d["corridas"]), 3)
        self.assertIn("todas", d)
        rc, out = self.cli("corrida", "resumen", "--json")                       # la activa
        self.assertEqual(json.loads(out)["nombre"], "dos")

    def test_quien(self):
        rc, out = self.cli("quien", "gema martinez")
        self.assertEqual(rc, 0)
        self.assertIn("Clínica Dental Gema Martínez", out)
        rc, out = self.cli("quien", "la clínica de la victoria", "--json")
        d = json.loads(out)
        self.assertTrue(d["ambiguo"])
        self.assertFalse(d["ok"])
        self.assertEqual(self.cli("quien", "zzz qqq")[0], 1)

    def test_apuntar_uno(self):
        rc, out = self.cli("apuntar", "gema", "martinez", "--estado", "hablé", "--nota", "vuelve el jueves",
                           "--proxima", "el jueves", "--canal", "visita")
        self.assertEqual(rc, 0)
        self.assertIn("sin seguimiento → CONTACTADO", out)
        self.assertEqual(self.fila(A)["fecha_proxima"], "2026-11-26")
        self.assertEqual(comun.leer_jsonl(comun.ruta("eventos.jsonl"))[-1]["origen"], "voz")
        rc, out = self.cli("apuntar", "la clínica de la victoria", "--estado", "cita")
        self.assertEqual(rc, 1)
        self.assertIn("no he tocado nada", out)

    def test_lote_con_uno_dudoso(self):
        self.ruta_json([D, A])
        lote = [
            {"buscar": "la primera", "estado": "no interesa"},
            {"buscar": "la clínica de la victoria", "estado": "no estaba"},
            {"buscar": "gema martinez", "estado": "cita", "proxima": "el jueves"},
            {"buscar": "fisios centro", "estado": "volando"},
        ]
        p = pathlib.Path(self.tmp) / "lote.json"
        p.write_text(json.dumps(lote), encoding="utf-8")
        rc, out = self.cli("apuntar", "--lote", str(p), "--json")
        self.assertEqual(rc, 0)
        d = json.loads(out)
        self.assertEqual((d["aplicados"], d["dudosos"]), (2, 2))
        self.assertEqual([r["ok"] for r in d["resultados"]], [True, False, True, False])
        self.assertEqual({c["id"] for c in d["resultados"][1]["candidatos"][:2]}, {B, C})
        self.assertEqual(self.fila(D)["estado"], "PERDIDO")
        self.assertEqual(self.fila(A)["estado"], "CITA")
        self.assertIsNone(self.fila(B))                                           # el dudoso, intacto
        self.assertIsNone(self.fila(C))
        rc, out = self.cli("apuntar", "--lote", str(p))
        self.assertIn("Quedaron 2 sin aplicar", out)
        self.assertIn("Apliqué", out)

    def test_lote_por_stdin_y_formato_objeto(self):
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps({"cambios": [{"id": A, "estado": "contactado"}]}))):
            rc, out = self.cli("apuntar", "--lote", "-")
        self.assertEqual(rc, 0)
        self.assertIn("Apliqué 1 de 1", out)
        self.assertEqual(self.cli("apuntar", "--lote", "/no/existe.json")[0], 1)

    def test_historial(self):
        self.cli("apuntar", "gema martinez", "--estado", "contactado", "--nota", "primera")
        rc, out = self.cli("historial", "gema martinez")
        self.assertEqual(rc, 0)
        self.assertIn("toque NUEVO → CONTACTADO", out)
        rc, out = self.cli("historial", "--json", "--limite", "1")
        self.assertEqual(json.loads(out)["n"], 1)


class TestEnganches(Base):
    """cz buscar apunta la búsqueda; fusionar etiqueta las fichas; cz estado muestra la corrida."""

    def setUp(self):
        super().setUp()
        import cz
        self.cz_mod = cz
        self.scripts = pathlib.Path(self.tmp) / "scripts_vacios"
        self.scripts.mkdir()
        for p in (mock.patch.dict(os.environ, {"CAZALEADS_FUENTES_EXTRA": str(FALSAS)}),
                  mock.patch.object(cz, "AQUI", self.scripts),
                  mock.patch.object(comun, "raiz_skill", return_value=self.scripts),
                  mock.patch.object(comun, "resolver_zona", return_value={
                      "nombre": "Zaragoza", "lat": 41.69, "lon": -0.91, "bbox": [41.45, -1.17, 41.93, -0.68],
                      "osm_id": 1, "osm_type": "relation", "pais": "ES"})):
            p.start()
            self.addCleanup(p.stop)

    def correr(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = self.cz_mod.main(list(argv))
        return rc, out.getvalue()

    def test_buscar_crea_corrida_y_apunta(self):
        rc, out = self.correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--cat", "dentist")
        self.assertEqual(rc, 0)
        self.assertIn("Corrida: creada y activa «dentist en Zaragoza»", out)
        c = corridas.activa()
        self.assertEqual(c["nombre"], "dentist en Zaragoza")
        self.assertEqual(c["busquedas"][0]["fuente"], "falsa")
        self.assertGreater(c["busquedas"][0]["n"], 0)
        rc, out = self.correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--cat", "dentist")
        self.assertIn("apuntada en", out)
        self.assertEqual(len(corridas.activa()["busquedas"]), 2)
        self.assertEqual(len(corridas.lista()), 1)

    def test_buscar_json_trae_la_corrida(self):
        rc, out = self.correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza", "--json")
        d = json.loads(out)
        self.assertTrue(d["corrida"]["creada"])

    def test_buscar_sin_resultados_no_crea_corrida(self):
        with mock.patch.object(self.cz_mod, "_ejecutar", return_value=([], 0, None)):
            self.correr("buscar", "--fuente", "falsa", "--zona", "Zaragoza")
        self.assertEqual(corridas.lista(), [])

    def test_estado_muestra_la_corrida_activa(self):
        corridas.nueva("fisios Málaga")
        rc, out = self.correr("estado")
        self.assertIn("Corrida activa: «fisios Málaga»", out)
        rc, out = self.correr("estado", "--json")
        self.assertEqual(json.loads(out)["corrida_activa"]["nombre"], "fisios Málaga")

    def test_fusionar_etiqueta_por_corrida_y_repetidas_cuentan(self):
        c1 = corridas.nueva("uno")
        a = comun.registro_crudo(nombre="Fisio Uno", fuente="osm", id_fuente="n/1", telefono_1="+34951111111",
                                 direccion="Calle Uno 1", municipio="Málaga", lat=36.7, lon=-4.4)
        b = comun.registro_crudo(nombre="Estudio Dos", fuente="osm", id_fuente="n/2", telefono_1="+34952222222",
                                 direccion="Calle Dos 2", municipio="Málaga", lat=36.71, lon=-4.41)
        comun.escribir_jsonl(comun.ruta("crudo", "osm-20261123-090000.jsonl"), [a, b])
        self.assertTrue(fusionar.ejecutar(hoy=self.HOY)["ok"])
        self.assertTrue(all(f["corridas"] == [c1["id"]] for f in comun.cargar_fichas()))
        # segunda corrida: vuelve a salir «Fisio Uno» (ya conocido) y aparece uno nuevo
        c2 = corridas.nueva("dos")
        n = comun.registro_crudo(nombre="Centro Tres", fuente="osm", id_fuente="n/3", telefono_1="+34953333333",
                                 direccion="Calle Tres 3", municipio="Málaga", lat=36.72, lon=-4.42)
        p2 = comun.ruta("crudo", "osm-20261123-100000.jsonl")
        comun.escribir_jsonl(p2, [a, n])
        futuro = time.time() + 30
        os.utime(p2, (futuro, futuro))
        self.assertTrue(fusionar.ejecutar(hoy=self.HOY)["ok"])
        por_nombre = {f["nombre"]: f["corridas"] for f in comun.cargar_fichas()}
        self.assertEqual(por_nombre["Fisio Uno"], [c1["id"], c2["id"]])
        self.assertEqual(por_nombre["Estudio Dos"], [c1["id"]])
        self.assertEqual(por_nombre["Centro Tres"], [c2["id"]])

class TestDeshacer(Base):
    def setUp(self):
        super().setUp()
        self.pon_fichas()

    def test_no_estaba_y_deshacer_restaura_la_fila_exacta(self):
        r0 = corridas.aplicar({"id": B, "estado": "CONTACTADO", "nota": "primero", "canal": "visita"})
        self.assertTrue(r0["ok"])
        antes = dict(self.fila(B))
        r = corridas.aplicar({"id": B, "estado": "no estaba"})
        self.assertTrue(r["ok"], r.get("motivo"))
        self.assertEqual(self.fila(B)["toques"], "2")
        d = corridas.deshacer(B)
        self.assertTrue(d["ok"], d["motivo"])
        self.assertEqual(self.fila(B), antes)
        self.assertEqual(corridas.historial(B)[0]["tipo"], "deshecho")
        self.assertEqual(len(corridas.historial(B)), 4)         # alta, estado, toque, deshecho: nada se borra

    def test_lead_nuevo_toque_uno_y_vuelta_identica(self):
        corridas.aplicar({"id": E, "nota": "alta"})             # entra en el pipeline
        antes = dict(self.fila(E))
        corridas.aplicar({"id": E, "estado": "no estaba"})
        self.assertEqual(self.fila(E)["toques"], "1")
        self.assertTrue(corridas.deshacer(E)["ok"])
        self.assertEqual(self.fila(E), antes)
        self.assertEqual(self.fila(E)["toques"], "0")

    def test_deshacer_varias_veces_va_hacia_atras(self):
        corridas.aplicar({"id": B, "estado": "no estaba"})
        f1 = dict(self.fila(B))
        corridas.aplicar({"id": B, "estado": "no estaba"})
        corridas.deshacer(B)
        self.assertEqual(self.fila(B), f1)
        corridas.deshacer(B)
        self.assertEqual(self.fila(B)["toques"], "0")
        self.assertFalse(corridas.deshacer(B)["ok"])            # ya solo queda el alta

    def test_resumen_no_cuenta_un_toque_deshecho(self):
        corridas.aplicar({"id": B, "estado": "CITA"})
        self.assertEqual(corridas.resumen()["citas"], 1)
        corridas.deshacer(B)
        s = corridas.resumen()
        self.assertEqual((s["citas"], s["contactados"]), (0, 0))

    def test_una_baja_no_se_deshace(self):
        corridas.aplicar({"id": B, "estado": "no contactar", "nota": "pide que no le llamen"})
        r = corridas.deshacer(B)
        self.assertFalse(r["ok"])
        self.assertIn("baja", r["motivo"])
        self.assertEqual(self.fila(B)["estado"], "NO_CONTACTAR")

    def test_cli_deshacer(self):
        corridas.aplicar({"id": B, "estado": "no estaba"})
        rc, out = self.cli("deshacer", B)
        self.assertEqual(rc, 0, out)
        self.assertIn("Deshecho", out)
        self.assertEqual(self.fila(B)["toques"], "0")

    def test_panel_api_deshacer(self):
        import panel
        corridas.aplicar({"id": B, "estado": "no estaba"})
        self.assertTrue(panel.deshacer_lead({"id": B})["ok"])
        self.assertEqual(self.fila(B)["toques"], "0")
        self.assertFalse(panel.deshacer_lead({})["ok"])


class TestAvisoBaja(Base):
    def test_baja_avisa_de_salidas_que_contienen_al_negocio(self):
        self.pon_fichas()
        self.ruta_json([B])
        comun.ruta("salida", "export-a.csv").write_text("nombre\nClínica Dental La Victoria\n", encoding="utf-8")
        comun.ruta("salida", "export-b.csv").write_text("id\n%s\n" % B, encoding="utf-8")
        comun.ruta("salida", "export-c.csv").write_text("id\ncz_otro\n", encoding="utf-8")
        r = corridas.aplicar({"id": B, "estado": "no contactar", "nota": "no me llames más"})
        self.assertTrue(r["ok"])
        linea = [a for a in r["avisos"] if a.startswith("Sale aún en")]
        self.assertEqual(len(linea), 1, r["avisos"])
        self.assertIn("ruta-20261122", linea[0])
        self.assertIn("2 exports", linea[0])
        self.assertIn("cz check --arreglar", linea[0])
        self.assertIn("Sale aún en", corridas._texto_resultado(r))
        self.assertTrue(comun.ruta("salida", "export-a.csv").read_text(encoding="utf-8").count("La Victoria"))

    def test_sin_salidas_no_hay_aviso(self):
        self.pon_fichas()
        r = corridas.aplicar({"id": B, "estado": "no contactar", "nota": "no me llames más"})
        self.assertEqual(r["sale_en"], [])


if __name__ == "__main__":
    unittest.main()
