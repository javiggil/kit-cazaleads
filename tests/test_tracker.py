"""Pruebas del seguimiento como único tracker de quien vende con el contador de llamadas, sin red.

Qué cubre
    - Los dos estados nuevos (CONTADOR «contador instalado», INFORME «informe entregado»): en pipeline,
      dichos en llano, y en las cifras de una corrida.
    - «Hablé con quien decide»: se apunta hablando o con «decisor»: true, y no hace retroceder a nadie.
    - El resumen de la semana (corridas.resumen_semana y la orden «semana»): los seis números, de qué fechas
      son, lo deshecho no cuenta y un informe de centralita cuenta como contador.
    - La lista de cercanía (conocidos.py): entra a mano, se une a la ficha que ya había si es el mismo
      negocio, va a su corrida y al seguimiento sin puntuar, y se puede concretar después.
Datos: todo inventado (nombres ficticios, teléfonos 952 00 00 xx, dominios .example). «Hoy» es el lunes
2026-11-23; los eventos de las pruebas de la semana se escriben con su fecha a mano.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_tracker -v
"""
import contextlib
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
import check  # noqa: E402
import comun  # noqa: E402
import conocidos  # noqa: E402
import corridas  # noqa: E402
import panel  # noqa: E402
import pipeline  # noqa: E402
import puntuar  # noqa: E402

A, B, C, D = "cz_aaaa000001", "cz_bbbb000002", "cz_cccc000003", "cz_dddd000004"


def ficha(id_, nombre, direccion="", telefono="", canal="visita", fuentes=("osm",), **extra):
    f = comun.ficha_nueva(nombre)
    f.update({"id": id_, "direccion": direccion, "municipio": "Málaga", "telefono": telefono, "canal": canal,
              "fuentes": list(fuentes), "ids_fuente": ["%s/%s" % (fuentes[0], id_)], "puntuacion": 50})
    f.update(extra)
    return f


def fichas_prueba():
    return [ficha(A, "Clínica Dental Marmoles", "Calle Mármoles 2", "+34952000001"),
            ficha(B, "Peluquería Soho", "Calle Tomás Heredia 9", "+34952000002"),
            ficha(C, "Fisios Centro", "Plaza de la Merced 5", "+34952000003"),
            ficha(D, "Taller Victoria", "Calle Victoria 31", "+34952000004")]


def correr(modulo, *argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            rc = modulo.main(list(argv))
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue()


class Base(unittest.TestCase):
    HOY = "2026-11-23"          # lunes

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cz-tracker-")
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

    def fila(self, id_):
        return next((r for r in pipeline._leer_pipeline() if r.get("id") == id_), None)

    def evento(self, id_, ts, a, de="NUEVO", tipo="estado", **extra):
        e = {"ts": ts + "T10:00:00", "id": id_, "nombre": id_, "corrida": "", "tipo": tipo, "de": de, "a": a,
             "canal": "", "resultado": "", "nota": "", "proxima": "", "origen": "voz"}
        e.update(extra)
        comun.anadir_jsonl(comun.ruta("eventos.jsonl"), e)


# ---------------------------------------------------------------------------
# Estados nuevos
# ---------------------------------------------------------------------------

class TestEstados(Base):
    def test_existen_y_son_activos(self):
        for e in ("CONTADOR", "INFORME"):
            self.assertIn(e, pipeline.ESTADOS)
            self.assertIn(e, pipeline.ESTADOS_ACTIVOS)
            self.assertIn(e, check.ESTADOS_ACTIVOS)
            self.assertIn(e, panel.ESTADOS_ACTIVOS)
            self.assertIn(e, puntuar.POSITIVOS)
        orden = pipeline.ESTADOS
        self.assertLess(orden.index("CITA"), orden.index("CONTADOR"))
        self.assertLess(orden.index("CONTADOR"), orden.index("INFORME"))
        self.assertLess(orden.index("INFORME"), orden.index("PROPUESTA"))

    def test_etapas_en_orden(self):
        e = corridas.ETAPA
        self.assertTrue(e["CITA"] < e["CONTADOR"] < e["INFORME"] < e["PROPUESTA"] < e["GANADO"])

    def test_contador_deja_la_reunion_de_informe_a_una_semana(self):
        fila = {"id": A, "estado": "RESPONDIO", "toques": "1", "canal": "visita", "notas": ""}
        r = pipeline.cambiar_estado(fila, "CONTADOR", hoy="2026-11-23")
        self.assertEqual(r["estado"], "CONTADOR")
        self.assertEqual(fila["fecha_proxima"], "2026-11-30")
        self.assertIn("informe", fila["proxima_accion"].lower())
        self.assertEqual(fila["ultimo_contacto"], "2026-11-23")

    def test_informe_pide_la_propuesta(self):
        fila = {"id": A, "estado": "CONTADOR", "toques": "1", "canal": "visita", "notas": ""}
        pipeline.cambiar_estado(fila, "informe_entregado", hoy="2026-11-30")
        self.assertEqual(fila["estado"], "INFORME")
        self.assertIn("propuesta", fila["proxima_accion"].lower())

    def test_alias_del_estado(self):
        self.assertEqual(pipeline._norm_estado("contador instalado"), "CONTADOR")
        self.assertEqual(pipeline._norm_estado("Informe-entregado"), "INFORME")

    def test_dichos_en_llano(self):
        for frase, estado in (("contador instalado", "CONTADOR"), ("Instalé el contador", "CONTADOR"), ("contador", "CONTADOR"),
                              ("informe entregado", "INFORME"), ("Entregué el informe", "INFORME"),
                              ("reunión de informe", "INFORME"), ("informe de centralita", "INFORME")):
            self.assertEqual(corridas.normalizar_estado(frase)[0], estado, frase)
        self.assertEqual(corridas.normalizar_estado("informe de centralita")[2], "centralita")

    def test_se_apuntan_hablando(self):
        self.pon_fichas()
        r = corridas.aplicar({"buscar": "taller victoria", "estado": "contador instalado", "proxima": "el lunes"}, "voz")
        self.assertTrue(r["ok"], r["motivo"])
        self.assertEqual(self.fila(D)["estado"], "CONTADOR")
        self.assertEqual(self.fila(D)["fecha_proxima"], "2026-11-30")
        r = corridas.aplicar({"id": D, "estado": "le llevé el informe"}, "voz")
        self.assertEqual(self.fila(D)["estado"], "INFORME")
        ev = [e for e in corridas.historial(D) if e["tipo"] == "estado"]
        self.assertEqual([e["a"] for e in ev], ["INFORME", "CONTADOR"])

    def test_se_puede_deshacer(self):
        self.pon_fichas()
        corridas.aplicar({"id": D, "estado": "CONTACTADO"}, "voz")
        corridas.aplicar({"id": D, "estado": "contador"}, "voz")
        corridas.deshacer(D)
        self.assertEqual(self.fila(D)["estado"], "CONTACTADO")

    def test_resumen_de_corrida_cuenta_contadores_e_informes(self):
        self.pon_fichas()
        corridas.aplicar({"id": A, "estado": "contador"}, "voz")
        corridas.aplicar({"id": B, "estado": "contador"}, "voz")
        corridas.aplicar({"id": B, "estado": "informe"}, "voz")
        corridas.aplicar({"id": C, "estado": "propuesta"}, "voz")
        s = corridas.resumen()
        self.assertEqual((s["contadores"], s["informes"], s["propuestas"], s["ganados"]), (2, 1, 1, 0))
        self.assertEqual(s["con_decisor"], 3)
        self.assertIn("contadores instalados 2", corridas._texto_resumen(s))

    def test_sin_contadores_el_resumen_no_los_nombra(self):
        self.pon_fichas()
        corridas.aplicar({"id": A, "estado": "cita"}, "voz")
        self.assertNotIn("contadores", corridas._texto_resumen(corridas.resumen()))

    def test_exportar_a_twenty_conoce_los_estados(self):
        self.assertEqual(pipeline.ETAPA_TWENTY["CONTADOR"], "MEETING")
        self.assertEqual(pipeline.ETAPA_TWENTY["INFORME"], "MEETING")


class TestConQuienDecide(Base):
    def test_frase_llana_marca_la_conversacion(self):
        self.pon_fichas()
        r = corridas.aplicar({"id": A, "estado": "hablé con la dueña", "nota": "le interesa medir"}, "voz")
        self.assertTrue(r["ok"])
        self.assertEqual(self.fila(A)["estado"], "RESPONDIO")
        self.assertTrue(r["eventos"][-1].get("decisor"))
        self.assertEqual(self.fila(A)["resultado"], "decisor")

    def test_no_hace_retroceder_al_que_iba_mas_avanzado(self):
        self.pon_fichas()
        corridas.aplicar({"id": A, "estado": "cita"}, "voz")
        r = corridas.aplicar({"id": A, "estado": "hablé con el dueño"}, "voz")
        self.assertTrue(r["ok"], r["motivo"])
        self.assertEqual(self.fila(A)["estado"], "CITA")
        self.assertTrue(r["eventos"][-1].get("decisor"))

    def test_con_la_marca_en_cualquier_cambio(self):
        self.pon_fichas()
        r = corridas.aplicar({"id": B, "estado": "cita", "decisor": True}, "voz")
        self.assertTrue(r["eventos"][-1].get("decisor"))
        self.assertEqual(self.fila(B)["estado"], "CITA")

    def test_la_marca_sola_ya_es_una_respuesta(self):
        self.pon_fichas()
        r = corridas.aplicar({"id": C, "decisor": True}, "voz")
        self.assertTrue(r["ok"], r["motivo"])
        self.assertEqual(self.fila(C)["estado"], "RESPONDIO")

    def test_hablar_con_recepcion_no_cuenta(self):
        self.pon_fichas()
        r = corridas.aplicar({"id": A, "estado": "hablé con recepción"}, "voz")
        self.assertEqual(self.fila(A)["estado"], "CONTACTADO")
        self.assertFalse(r["eventos"][-1].get("decisor"))
        self.assertEqual(self.fila(A)["resultado"], "filtro")

    def test_orden_apuntar_con_decisor(self):
        self.pon_fichas()
        rc, _ = correr(corridas, "apuntar", "peluqueria soho", "--estado", "cita", "--decisor")
        self.assertEqual(rc, 0)
        self.assertTrue(corridas.historial(B)[0].get("decisor"))


# ---------------------------------------------------------------------------
# El resumen de la semana
# ---------------------------------------------------------------------------

class TestSemana(Base):
    def test_por_defecto_la_ultima_semana_completa(self):
        self.assertEqual([d.isoformat() for d in corridas.semana_de()], ["2026-11-16", "2026-11-22"])
        self.assertEqual([d.isoformat() for d in corridas.semana_de(hoy="2026-11-26")], ["2026-11-16", "2026-11-22"])
        self.assertEqual([d.isoformat() for d in corridas.semana_de(hoy="2026-11-29")], ["2026-11-16", "2026-11-22"])

    def test_semana_en_curso_y_la_de_una_fecha(self):
        self.assertEqual([d.isoformat() for d in corridas.semana_de(actual=True)], ["2026-11-23", "2026-11-29"])
        self.assertEqual([d.isoformat() for d in corridas.semana_de("2026-12-03")], ["2026-11-30", "2026-12-06"])
        self.assertIsNone(corridas.semana_de("ayer"))

    def sembrar(self):
        self.pon_fichas()
        # semana del 9 al 15: A contactado
        self.evento(A, "2026-11-10", "CONTACTADO", tipo="toque")
        # semana del 16 al 22
        self.evento(A, "2026-11-16", "RESPONDIO", de="CONTACTADO", decisor=True)       # con quien decide
        self.evento(A, "2026-11-17", "CONTADOR", de="RESPONDIO")                       # contador
        self.evento(B, "2026-11-17", "CONTACTADO", tipo="toque")                       # no estaba
        self.evento(B, "2026-11-19", "CONTACTADO", de="CONTACTADO", tipo="toque")      # segundo toque: mismo negocio
        self.evento(C, "2026-11-18", "INFORME", de="RESPONDIO")                        # informe de centralita
        self.evento(D, "2026-11-20", "PERDIDO", de="NUEVO")                            # dijo que no
        # semana del 23 al 29
        self.evento(A, "2026-11-24", "INFORME", de="CONTADOR")                         # reunión de informe
        self.evento(A, "2026-11-25", "PROPUESTA", de="INFORME")
        self.evento(C, "2026-11-26", "GANADO", de="INFORME")

    def test_los_seis_numeros_de_una_semana(self):
        self.sembrar()
        s = corridas.resumen_semana("2026-11-16", "2026-11-22")
        self.assertEqual(s["numeros"], {"ofrecidos": 2, "contadores": 2, "demos_ofrecidas": 0, "demos_hechas": 0,
                                        "informes": 1, "clientes": 0})
        self.assertEqual(s["otros"], {"contactados": 4, "decisor": 2, "propuestas": 0})
        self.assertEqual(s["de_centralita"], 1)
        self.assertEqual((s["desde"], s["hasta"]), ("2026-11-16", "2026-11-22"))

    def test_la_semana_siguiente_no_repite_lo_anterior(self):
        self.sembrar()
        s = corridas.resumen_semana("2026-11-23", "2026-11-29")
        self.assertEqual(s["numeros"], {"ofrecidos": 0, "contadores": 0, "demos_ofrecidas": 0, "demos_hechas": 0,
                                        "informes": 1, "clientes": 1})
        self.assertEqual(s["otros"], {"contactados": 2, "decisor": 2, "propuestas": 1})
        self.assertEqual(s["de_centralita"], 0)          # A ya tenía contador de la semana anterior

    def test_acumulado_hasta_la_fecha(self):
        self.sembrar()
        s = corridas.resumen_semana("2026-11-23", "2026-11-29")
        self.assertEqual(s["acumulado"], {"ofrecidos": 2, "contadores": 2, "demos_ofrecidas": 0, "demos_hechas": 0,
                                          "informes": 2, "clientes": 1})
        self.assertEqual(s["acumulado_otros"], {"contactados": 4, "decisor": 2, "propuestas": 1})

    def test_cuenta_negocios_no_toques(self):
        self.sembrar()
        s = corridas.resumen_semana("2026-11-16", "2026-11-22")
        self.assertEqual(s["negocios"]["contactados"].count("Peluquería Soho") + s["negocios"]["contactados"].count(B), 1)

    def test_lo_deshecho_no_cuenta(self):
        self.pon_fichas()
        corridas.aplicar({"id": A, "estado": "contador"}, "voz")
        corridas.deshacer(A)
        s = corridas.resumen_semana("2026-11-01", "2099-12-31")
        self.assertEqual(s["numeros"]["contadores"], 0)
        self.assertEqual(s["numeros"]["ofrecidos"], 0)
        self.assertEqual(s["otros"]["contactados"], 0)

    def test_notas_y_altas_no_son_contactos(self):
        self.pon_fichas()
        self.evento(A, "2026-11-17", "NUEVO", de="", tipo="alta")
        self.evento(A, "2026-11-17", "NUEVO", tipo="nota")
        self.evento(B, "2026-11-17", "NO_CONTACTAR", tipo="baja")
        s = corridas.resumen_semana("2026-11-16", "2026-11-22")
        self.assertEqual(sum(s["numeros"].values()) + sum(s["otros"].values()), 0)

    def test_ofertas_y_demos_se_apuntan_hablando(self):
        self.pon_fichas()
        r = corridas.aplicar({"id": A, "estado": "ofrecí el contador"}, "voz")
        self.assertTrue(r["ok"])
        self.assertEqual((self.fila(A)["estado"], self.fila(A)["resultado"], self.fila(A)["toques"]),
                         ("CONTACTADO", "contador_ofrecido", "1"))
        corridas.aplicar({"id": B, "estado": "contador"}, "voz")              # instalado sin apuntar la oferta
        corridas.aplicar({"id": B, "estado": "ofrecí la demo"}, "voz")        # ya va más avanzado: no retrocede
        self.assertEqual((self.fila(B)["estado"], self.fila(B)["resultado"]), ("CONTADOR", "demo_ofrecida"))
        toques = self.fila(B)["toques"]
        corridas.aplicar({"id": B, "estado": "demo hecha"}, "voz")
        self.assertEqual((self.fila(B)["estado"], self.fila(B)["toques"]), ("CONTADOR", toques))   # una demo no gasta toque
        corridas.aplicar({"id": C, "estado": "demo hecha"}, "voz")            # demo sin apuntar la oferta
        self.assertEqual(self.fila(C)["estado"], "RESPONDIO")
        s = corridas.resumen_semana("2026-11-01", "2099-12-31")
        self.assertEqual(s["numeros"], {"ofrecidos": 2, "contadores": 1, "demos_ofrecidas": 2, "demos_hechas": 2,
                                        "informes": 0, "clientes": 0})

    def test_lo_ofrecido_una_semana_no_se_repite_al_instalar_la_siguiente(self):
        self.pon_fichas()
        self.evento(A, "2026-11-17", "CONTACTADO", tipo="toque", resultado="contador_ofrecido")
        self.evento(A, "2026-11-24", "CONTADOR", de="CONTACTADO")
        self.evento(A, "2026-11-25", "CONTADOR", de="CONTADOR", tipo="nota", resultado="demo_ofrecida")
        self.evento(A, "2026-12-01", "INFORME", de="CONTADOR")
        self.evento(A, "2026-12-01", "INFORME", de="INFORME", tipo="nota", resultado="demo_hecha")
        n = lambda d, h: corridas.resumen_semana(d, h)["numeros"]
        self.assertEqual((n("2026-11-16", "2026-11-22")["ofrecidos"], n("2026-11-16", "2026-11-22")["contadores"]), (1, 0))
        self.assertEqual((n("2026-11-23", "2026-11-29")["ofrecidos"], n("2026-11-23", "2026-11-29")["contadores"]), (0, 1))
        self.assertEqual((n("2026-11-23", "2026-11-29")["demos_ofrecidas"], n("2026-11-23", "2026-11-29")["demos_hechas"]), (1, 0))
        dic = n("2026-11-30", "2026-12-06")
        self.assertEqual((dic["demos_ofrecidas"], dic["demos_hechas"], dic["informes"]), (0, 1, 1))

    def test_contadores_a_la_espera_de_informe(self):
        self.pon_fichas()
        corridas.aplicar({"id": A, "estado": "contador"}, "voz")
        s = corridas.resumen_semana("2026-11-01", "2099-12-31")
        self.assertEqual([(x["id"], x["informe_el"]) for x in s["pendientes_de_informe"]], [(A, "2026-11-30")])

    def test_por_corrida(self):
        self.sembrar()
        corridas.asegurar()
        otra = corridas.nueva("Otra")
        s = corridas.resumen_semana("2026-11-16", "2026-11-22", otra["id"])
        self.assertEqual(sum(s["numeros"].values()), 0)

    def test_texto_listo_para_pegar(self):
        self.sembrar()
        t = corridas.texto_semana(corridas.resumen_semana("2026-11-16", "2026-11-22"))
        lineas = t.split("\n")
        self.assertEqual(lineas[0], "Semana del lunes 16 de noviembre al domingo 22 de noviembre de 2026")
        self.assertEqual(lineas[2:8], ["Contadores ofrecidos: 2", "Contadores instalados: 2", "Demos ofrecidas: 0",
                                       "Demos hechas: 0", "Reuniones del informe: 1", "Clientes: 0"])
        self.assertIn("negocios contactados 4 · conversaciones con quien decide 2 · propuestas 0", t)
        self.assertIn("1 es un informe de centralita", t)
        self.assertIn("Acumulado hasta el domingo 22 de noviembre", t)
        self.assertIn("Cómo se cuenta", t)

    def test_tramo_que_no_es_una_semana(self):
        self.sembrar()
        t = corridas.texto_semana(corridas.resumen_semana("2026-11-10", "2026-11-12"))
        self.assertTrue(t.startswith("Del martes 10 de noviembre al jueves 12 de noviembre de 2026"))

    def test_semana_vacia_lo_dice(self):
        self.pon_fichas()
        t = corridas.texto_semana(corridas.resumen_semana())
        self.assertIn("No hay nada apuntado en esas fechas", t)

    def test_orden_semana_escribe_el_fichero_y_no_envia_nada(self):
        self.sembrar()
        rc, out = correr(corridas, "semana", "--semana", "2026-11-18")
        self.assertEqual(rc, 0)
        self.assertIn("Contadores instalados: 2", out)
        p = pathlib.Path(self.tmp) / "salida" / "semana-2026-11-16.txt"
        self.assertTrue(p.exists())
        guardado = p.read_text(encoding="utf-8").strip().split("\n")
        self.assertEqual(len(guardado), 8)                # cabecera, línea en blanco y los seis números
        self.assertEqual(guardado[-1], "Clientes: 0")

    def test_orden_semana_por_defecto_json_y_sin_guardar(self):
        self.sembrar()
        rc, out = correr(corridas, "semana", "--json", "--sin-guardar")
        d = json.loads(out)
        self.assertEqual((rc, d["desde"], d["hasta"], d["fichero"]), (0, "2026-11-16", "2026-11-22", ""))
        self.assertFalse((pathlib.Path(self.tmp) / "salida" / "semana-2026-11-16.txt").exists())

    def test_orden_semana_actual_y_tramo(self):
        self.sembrar()
        rc, out = correr(corridas, "semana", "--actual", "--json", "--sin-guardar")
        self.assertEqual(json.loads(out)["numeros"]["clientes"], 1)
        rc, out = correr(corridas, "semana", "--desde", "2026-11-01", "--hasta", "2026-11-30", "--json", "--sin-guardar")
        self.assertEqual(json.loads(out)["numeros"]["contadores"], 2)

    def test_fechas_malas(self):
        self.pon_fichas()
        self.assertEqual(correr(corridas, "semana", "--semana", "ayer")[0], 1)
        self.assertEqual(correr(corridas, "semana", "--desde", "2026-11-30", "--hasta", "2026-11-01")[0], 1)

    def test_el_panel_lleva_las_dos_semanas_de_todas_las_corridas(self):
        self.sembrar()
        corridas.asegurar()
        corridas.nueva("Otra vacía")                       # la corrida activa no filtra el formulario
        e = panel.construir_estado()
        self.assertEqual((e["semana"]["pasada"]["desde"], e["semana"]["actual"]["desde"]), ("2026-11-16", "2026-11-23"))
        self.assertEqual(e["semana"]["pasada"]["numeros"]["contadores"], 2)
        self.assertIn("Contadores instalados: 2", e["semana"]["pasada"]["texto"])

    def test_esta_registrada_en_cz(self):
        import cz
        self.assertEqual(cz.ORDEN_MODULO.get("semana"), "corridas")
        self.assertEqual(cz.ORDEN_MODULO.get("conocidos"), "conocidos")
        self.assertIn("conocidos", cz.MODULOS)


# ---------------------------------------------------------------------------
# La lista de cercanía
# ---------------------------------------------------------------------------

LISTA = [
    {"contacto": "Ana, mi prima", "negocio": "Peluquería Ana", "municipio": "Getafe", "telefono": "952 00 00 21"},
    {"contacto": "Luis, mi cuñado", "grado": "conoce al dueño", "negocio": "Taller Ruiz", "dueno": "Marta"},
    {"contacto": "Pepe, del gimnasio", "grado": 3},
]


class TestConocidos(Base):
    def test_grado_en_numero_y_en_llano(self):
        self.assertEqual(conocidos.grado_de(2), 2)
        self.assertEqual(conocidos.grado_de("3"), 3)
        self.assertEqual(conocidos.grado_de("Es la dueña"), 1)
        self.assertEqual(conocidos.grado_de("conoce al dueño"), 2)
        self.assertEqual(conocidos.grado_de("ni idea"), 1)
        self.assertEqual(conocidos.grado_de(None, 2), 2)

    def test_normalizar(self):
        e, _ = conocidos.normalizar({"contacto": "  Ana,  mi prima ", "negocio": "Peluquería Ana"})
        self.assertEqual((e["contacto"], e["grado"], e["concretado"]), ("Ana, mi prima", 1, True))
        e, _ = conocidos.normalizar({"presenta": "Luis", "dueno": "Marta"})        # con dueño aparte, es de segundo grado
        self.assertEqual((e["contacto"], e["grado"], e["dueno"], e["concretado"]), ("Luis", 2, "Marta", False))
        self.assertEqual(conocidos.normalizar({"negocio": "Sin nadie"})[0], None)
        self.assertEqual(conocidos.normalizar("Ana")[0], None)

    def test_un_telefono_que_no_lo_es_no_se_guarda(self):
        e, _ = conocidos.normalizar({"contacto": "Rosa", "telefono": "no lo sé"})
        self.assertEqual((e["telefono"], e["telefono_descartado"]), ("", "no lo sé"))

    def test_primera_accion_en_llano(self):
        f = {"nombre": "Taller Ruiz"}
        self.assertEqual(conocidos.primera_accion({"contacto": "Ana", "grado": 1, "concretado": True}, f),
                         "Hablar con Ana (le conoces) sobre Taller Ruiz")
        self.assertEqual(conocidos.primera_accion({"contacto": "Luis", "grado": 2, "dueno": "Marta", "concretado": True}, f),
                         "Pedir a Luis que te presente a Marta (Taller Ruiz)")
        self.assertEqual(conocidos.primera_accion({"contacto": "Luis", "grado": 2, "concretado": True}, f),
                         "Pedir a Luis que te presente a quien decide en Taller Ruiz")
        self.assertEqual(conocidos.primera_accion({"contacto": "Pepe", "grado": 3, "concretado": False}, {"nombre": "Por concretar (vía Pepe)"}),
                         "Preguntar a Pepe quién te puede presentar al dueño del negocio que conoce")

    def test_alta_los_mete_en_fichas_corrida_y_seguimiento(self):
        res = conocidos.alta(LISTA)
        self.assertTrue(res["ok"], res)
        self.assertEqual((len(res["apuntados"]), res["nuevos"], res["unidos"], res["rechazados"]), (3, 3, 0, []))
        fichas = {f["nombre"]: f for f in comun.cargar_fichas()}
        self.assertEqual(set(fichas), {"Peluquería Ana", "Taller Ruiz", "Por concretar (vía Pepe, del gimnasio)"})
        ana = fichas["Peluquería Ana"]
        self.assertEqual((ana["conocido"]["contacto"], ana["conocido"]["grado"], ana["conocido"]["presenta"]), ("Ana, mi prima", 1, ""))
        self.assertEqual(ana["telefono"], "+34952000021")
        self.assertEqual(ana["procedencia"]["telefono"][0]["fuente"], "conocidos")
        self.assertEqual(ana["fuentes"], ["conocidos"])
        ruiz = fichas["Taller Ruiz"]["conocido"]
        self.assertEqual((ruiz["grado"], ruiz["presenta"], ruiz["dueno"], ruiz["relacion"]), (2, "Luis, mi cuñado", "Marta", "conoce a quien decide"))
        c = next(x for x in corridas.lista() if x["nombre"] == conocidos.NOMBRE_CORRIDA)
        for f in fichas.values():
            self.assertEqual(f["corridas"], [c["id"]])
            fila = self.fila(f["id"])
            self.assertEqual((fila["estado"], fila["corrida"], fila["toques"]), ("NUEVO", c["id"], "0"))
            self.assertIn("lista de cercanía", fila["notas"])
            self.assertEqual(fila["fecha_proxima"], "2026-11-23")
            self.assertIsNone(f.get("puntuacion"))                         # no pasan por la puntuación
            self.assertEqual([e["tipo"] for e in corridas.historial(f["id"])], ["alta"])
        self.assertEqual(self.fila(ana["id"])["proxima_accion"], "Hablar con Ana, mi prima (le conoces) sobre Peluquería Ana")
        self.assertEqual(self.fila(ana["id"])["canal"], "llamada")
        self.assertEqual(self.fila(fichas["Taller Ruiz"]["id"])["relacion_previa"], "")          # conocer a alguien no es base legal

    def test_el_crudo_queda_guardado_con_su_fuente(self):
        conocidos.alta(LISTA[:1])
        crudo = list((pathlib.Path(self.tmp) / "crudo").glob("conocidos-*.jsonl"))
        self.assertEqual(len(crudo), 1)
        reg = comun.leer_jsonl(crudo[0])[0]
        self.assertEqual((reg["fuente"], reg["metodo"], reg["extra"]["conocido"]["contacto"]), ("conocidos", "manual", "Ana, mi prima"))

    def test_no_cambia_la_corrida_activa(self):
        self.pon_fichas()
        corridas.asegurar()
        activa = corridas.activa()["id"]
        conocidos.alta(LISTA)
        self.assertEqual(corridas.activa()["id"], activa)
        self.assertEqual(len([c for c in corridas.lista() if c["nombre"] == conocidos.NOMBRE_CORRIDA]), 1)
        conocidos.alta([{"contacto": "Otra persona", "negocio": "Bar Central"}])
        self.assertEqual(len([c for c in corridas.lista() if c["nombre"] == conocidos.NOMBRE_CORRIDA]), 1)

    def test_las_fichas_que_ya_habia_siguen_ahi(self):
        self.pon_fichas()
        conocidos.alta(LISTA)
        ids = {f["id"] for f in comun.cargar_fichas()}
        self.assertTrue({A, B, C, D} <= ids)
        self.assertEqual(len(ids), 7)

    def test_los_sin_concretar_no_se_mezclan_entre_si(self):
        res = conocidos.alta([{"contacto": "Pepe, del gimnasio", "grado": 3}, {"contacto": "Marta, vecina", "grado": 2},
                              {"contacto": "Juan, del trabajo", "grado": 2}])
        self.assertEqual(len({a["id"] for a in res["apuntados"]}), 3)
        self.assertEqual(len(comun.cargar_fichas()), 3)

    def test_se_une_a_la_ficha_que_ya_venia_de_una_fuente(self):
        crudo = [comun.registro_crudo(nombre="Clínica Dental Alameda", fuente="osm", id_fuente="node/1", direccion="Calle Inventada 12",
                                      municipio="Málaga", lat=36.7245, lon=-4.4205, telefono_1="952 00 00 31",
                                      categoria="Dentistas", fecha_captura=self.HOY)]
        comun.escribir_jsonl(comun.ruta("crudo", "osm-20261123-100000.jsonl"), crudo)
        import fusionar
        fusionar.ejecutar()
        previa = comun.cargar_fichas()[0]
        res = conocidos.alta([{"contacto": "Luis, mi cuñado", "grado": 2, "negocio": "Clínica Dental Alameda",
                               "direccion": "Calle Inventada 12", "municipio": "Málaga", "telefono": "952 00 00 31"}])
        self.assertEqual((res["nuevos"], res["unidos"]), (0, 1))
        fichas = comun.cargar_fichas()
        self.assertEqual(len(fichas), 1)
        f = fichas[0]
        self.assertEqual(f["id"], previa["id"])
        self.assertEqual(f["conocido"]["contacto"], "Luis, mi cuñado")
        self.assertEqual(sorted(f["fuentes"]), ["conocidos", "osm"])
        self.assertEqual(len(f["corridas"]), 2)                               # la de la búsqueda y la de cercanía
        self.assertEqual(self.fila(f["id"])["proxima_accion"], "Pedir a Luis, mi cuñado que te presente a quien decide en Clínica Dental Alameda")

    def test_si_ya_estaba_en_seguimiento_solo_lo_anota(self):
        self.test_se_une_a_la_ficha_que_ya_venia_de_una_fuente()
        f = comun.cargar_fichas()[0]
        corridas.aplicar({"id": f["id"], "estado": "cita"}, "voz")
        res = conocidos.alta([{"contacto": "Sara, del colegio", "grado": 1, "negocio": "Clínica Dental Alameda",
                               "direccion": "Calle Inventada 12", "municipio": "Málaga", "telefono": "952 00 00 31"}])
        self.assertEqual(res["apuntados"][0]["situacion"], "ya_en_seguimiento")
        self.assertEqual(self.fila(f["id"])["estado"], "CITA")                # no lo devuelve a NUEVO
        g = comun.cargar_fichas()[0]
        self.assertEqual(g["conocido"]["contacto"], "Sara, del colegio")      # manda el más directo
        self.assertEqual(g["conocido"]["tambien"], ["Luis, mi cuñado"])

    def test_quien_pidio_no_ser_contactado_no_entra(self):
        comun.escribir_csv(comun.ruta("exclusion.csv"), [{"tipo": "telefono", "valor": "+34952000021", "motivo": "lo pidió",
                                                          "fecha": "2026-11-01"}], ["tipo", "valor", "motivo", "fecha"])
        res = conocidos.alta(LISTA[:1])
        self.assertEqual((res["no_contactar"], res["apuntados"][0]["situacion"]), (1, "no_contactar"))
        self.assertEqual(pipeline._leer_pipeline(), [])

    def test_entradas_malas_se_dicen_y_no_tumban_el_lote(self):
        res = conocidos.alta([{"negocio": "Sin contacto"}, "texto suelto", LISTA[0], {"contacto": "Rosa", "telefono": "no lo sé"}])
        self.assertEqual(len(res["apuntados"]), 2)
        self.assertEqual([r["n"] for r in res["rechazados"]], [1, 2])
        self.assertIn("no es un número válido", res["avisos"][0])

    def test_lista_vacia(self):
        res = conocidos.alta([])
        self.assertFalse(res["ok"])
        self.assertIn("ningún conocido", res["error"])

    def test_concretar_mantiene_la_ficha_y_su_seguimiento(self):
        res = conocidos.alta([{"contacto": "Marta, vecina", "grado": 2}])
        i = res["apuntados"][0]["id"]
        corridas.aplicar({"id": i, "nota": "dice que conoce al de una clínica"}, "voz")
        r2 = conocidos.concretar(i, {"negocio": "Fisio Centro", "telefono": "952 00 00 41"})
        self.assertTrue(r2["ok"], r2)
        fichas = comun.cargar_fichas()
        self.assertEqual(len(fichas), 1)
        f = fichas[0]
        self.assertEqual((f["id"], f["nombre"], f["telefono"], f["conocido"]["concretado"]), (i, "Fisio Centro", "+34952000041", True))
        fila = self.fila(i)
        self.assertEqual(fila["nombre"], "Fisio Centro")
        self.assertEqual(fila["proxima_accion"], "Pedir a Marta, vecina que te presente a quien decide en Fisio Centro")
        self.assertIn("dice que conoce", fila["notas"])

    def test_concretar_un_id_que_no_es_conocido(self):
        self.pon_fichas()
        self.assertFalse(conocidos.concretar(A, {"negocio": "X"})["ok"])
        self.assertFalse(conocidos.concretar("cz_noexiste", {"negocio": "X"})["ok"])

    def test_lista_con_estado(self):
        conocidos.alta(LISTA)
        ruiz = next(f for f in comun.cargar_fichas() if f["nombre"] == "Taller Ruiz")
        corridas.aplicar({"id": ruiz["id"], "estado": "contador instalado"}, "voz")
        L = conocidos.lista()
        self.assertEqual([x["grado"] for x in L], [1, 2, 3])
        self.assertEqual(next(x for x in L if x["nombre"] == "Taller Ruiz")["estado"], "CONTADOR")
        self.assertFalse(next(x for x in L if x["grado"] == 3)["concretado"])

    def test_cuentan_en_la_semana_como_cualquier_negocio(self):
        conocidos.alta(LISTA)
        ana = next(f for f in comun.cargar_fichas() if f["nombre"] == "Peluquería Ana")
        corridas.aplicar({"id": ana["id"], "estado": "hablé con la dueña"}, "voz")
        s = corridas.resumen_semana("2026-01-01", "2099-12-31")
        self.assertEqual((s["otros"]["contactados"], s["otros"]["decisor"]), (1, 1))

    def test_tras_el_primer_toque_propone_otro_canal(self):
        conocidos.alta(LISTA[1:2])                        # sin teléfono: fila sin canal
        ruiz = comun.cargar_fichas()[0]
        r = corridas.aplicar({"id": ruiz["id"], "estado": "no estaba"}, "voz")
        self.assertTrue(r["ok"], r["motivo"])
        self.assertIn(self.fila(ruiz["id"])["canal"], pipeline.CANALES_FRIOS)
        self.assertNotIn("Sin más canales", self.fila(ruiz["id"])["proxima_accion"])

    def test_la_puntuacion_lo_dice_sin_dar_puntos(self):
        conocidos.alta(LISTA[:1])
        f = comun.cargar_fichas()[0]
        sin = dict(f)
        sin.pop("conocido")
        con_p, sin_p = puntuar.puntuar_ficha(f, {"negocio": {}}), puntuar.puntuar_ficha(sin, {"negocio": {}})
        self.assertEqual(con_p["puntuacion"], sin_p["puntuacion"])
        self.assertEqual(con_p["razones"][0], "Está en tu lista de cercanía: Ana, mi prima (es quien decide).")

    def test_el_gate_no_pide_atribucion_ni_falla(self):
        conocidos.alta(LISTA)
        r = check.comprobar(hoy="2026-11-23", catalogo={})
        self.assertEqual([x for x in r["fallos"] if x["comprobacion"] == 1], [])
        self.assertFalse([x for x in r["no_mirado"] if "conocidos" in x])

    def test_exportar_no_lleva_nombres_de_tus_conocidos(self):
        conocidos.alta(LISTA)
        puntuar.puntuar_fichas(fichas := comun.cargar_fichas(), {})
        comun.guardar_fichas(fichas)
        vistos = 0
        for formato in ("csv", "twenty", "hubspot"):
            rc, _ = correr(pipeline, "exportar", "--formato", formato)
            self.assertEqual(rc, 0)
        for p in (pathlib.Path(self.tmp) / "salida").glob("export-*"):
            texto = p.read_text(encoding="utf-8")
            vistos += 1
            for nombre in ("mi prima", "mi cuñado", "Pepe", "Marta", "Por concretar"):
                self.assertNotIn(nombre, texto, p.name)
        self.assertGreaterEqual(vistos, 3)
        completo = next(t for t in (p.read_text(encoding="utf-8") for p in (pathlib.Path(self.tmp) / "salida").glob("export-*"))
                        if "proxima_accion" in t)
        self.assertIn("Peluquería Ana", completo)                                    # el negocio sí sale
        self.assertIn("Entrar por tu contacto de la lista de cercanía", completo)

    def test_el_panel_ensena_el_contacto(self):
        conocidos.alta(LISTA[:1])
        e = panel.construir_estado("todas")
        self.assertEqual(e["fichas"][0]["conocido"], {"contacto": "Ana, mi prima", "relacion": "es quien decide",
                                                      "dueno": "", "concretado": True})
        self.assertIsNone(panel.reducir(fichas_prueba()[0], None)["conocido"])

    def test_orden_con_lote_por_fichero_y_listado(self):
        p = pathlib.Path(self.tmp) / "lista.json"
        p.write_text(json.dumps({"conocidos": LISTA}, ensure_ascii=False), encoding="utf-8")
        rc, out = correr(conocidos, "conocidos", "--lote", str(p))
        self.assertEqual(rc, 0)
        self.assertIn("3 apuntados (3 nuevos", out)
        rc, out = correr(conocidos, "conocidos")
        self.assertIn("Lista de cercanía: 3 de 50", out)
        self.assertIn("Faltan 47 para la lista entera.", out)
        self.assertIn("1 sin negocio concreto todavía", out)
        rc, out = correr(conocidos, "conocidos", "--json")
        self.assertEqual(len(json.loads(out)["conocidos"]), 3)

    def test_orden_uno_a_mano_y_concretar(self):
        rc, out = correr(conocidos, "conocidos", "--contacto", "Marta, vecina", "--grado", "2", "--json")
        self.assertEqual(rc, 0)
        i = json.loads(out)["apuntados"][0]["id"]
        rc, out = correr(conocidos, "conocidos", i, "--negocio", "Fisio Centro")
        self.assertEqual(rc, 0)
        self.assertIn("Fisio Centro", out)
        self.assertEqual(correr(conocidos, "conocidos", i)[0], 1)              # un id sin nada que concretar

    def test_orden_usos_incorrectos(self):
        self.assertEqual(correr(conocidos, "conocidos", "--negocio", "Sin contacto")[0], 1)
        self.assertEqual(correr(conocidos, "conocidos", "--lote", "/no/existe.json")[0], 1)
        rc, out = correr(conocidos, "conocidos")
        self.assertEqual(rc, 0)
        self.assertIn("está vacía", out)
        self.assertIn("¿Qué dueños de negocio conoces?", out)


class TestPanelEstatico(unittest.TestCase):
    def test_el_panel_conoce_los_estados_y_solo_los_ensena_si_tocan(self):
        html = pathlib.Path(RAIZ / "scripts" / "panel.py").read_text(encoding="utf-8")
        self.assertIn('CONTADOR:"Contador instalado"', html)
        self.assertIn('INFORME:"Informe entregado"', html)
        self.assertIn("function usaContador()", html)
        self.assertIn("function estadosVisibles()", html)
        self.assertIn('id="semana" hidden', html)


if __name__ == "__main__":
    unittest.main()
