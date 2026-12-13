"""Pruebas de scripts/pipeline.py, sin red. Los CSV de tests/datos/pipeline/ son del estilo de lo que sacan
Excel (punto y coma, cp1252) y los scrapers de mapas, con datos inventados (ejemplo.es, teléfonos de prueba,
personas ficticias). Cada prueba trabaja en una carpeta temporal (CAZALEADS_DIR).
Ejecutar: cd cazaleads && python3 -m unittest tests.test_pipeline -v
"""
import contextlib
import csv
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
import comun  # noqa: E402
import pipeline  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "pipeline"


def fichas_prueba():
    return json.loads((DATOS / "fichas.json").read_text(encoding="utf-8"))


class Base(unittest.TestCase):
    HOY = "2026-11-23"          # lunes

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="cz-pipeline-")
        self._env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self.tmp})
        self._env.start()
        self._hoy = mock.patch.object(comun, "hoy", lambda: self.HOY)
        self._hoy.start()

    def tearDown(self):
        self._hoy.stop()
        self._env.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cz(self, *argv):
        """Ejecuta pipeline.main y devuelve (código, texto de stdout)."""
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            codigo = pipeline.main(list(argv))
        return codigo, buf.getvalue()

    def pon_fichas(self, fichas=None):
        comun.guardar_fichas(fichas if fichas is not None else fichas_prueba())

    def filas(self):
        return {f["id"]: f for f in pipeline._leer_pipeline()}

    def exclusion(self):
        return pipeline._leer_exclusion()


class TestBajaYNegativa(unittest.TestCase):
    def test_frases_de_baja(self):
        for t in ["No me llames más", "no me vuelvas a llamar", "Quiero darme de baja", "dadme de baja por favor",
                  "Quítame de la lista", "borrad mis datos", "Ejerzo mi derecho de oposición",
                  "dejad de llamarnos", "Ya estoy en la Lista Robinson", "NO ME CONTACTÉIS", "No quiero recibir publicidad",
                  "bórrame de vuestra base de datos"]:
            self.assertTrue(pipeline.detectar_baja(t), t)

    def test_no_son_baja(self):
        for t in ["Volver a llamar el jueves", "No estaba, dejé tarjeta", "Pidió presupuesto", "el precio de la baja temporada",
                  "está de baja médica", "Me interesa, pásame la propuesta", ""]:
            self.assertEqual(pipeline.detectar_baja(t), "", t)

    def test_negativa(self):
        self.assertTrue(pipeline.detectar_negativa("No me interesa, gracias"))
        self.assertTrue(pipeline.detectar_negativa("ya tenemos proveedor"))
        self.assertFalse(pipeline.detectar_negativa("me interesa"))
        self.assertTrue(pipeline._es_resultado_negativo("Negativa"))
        self.assertTrue(pipeline._es_resultado_negativo("no interesa"))
        self.assertFalse(pipeline._es_resultado_negativo("sin_respuesta"))


class TestColumnas(unittest.TestCase):
    def test_excel_en_espanol(self):
        cab = ["Cliente", "Teléfono", "Correo electrónico", "Sitio web", "Dirección", "C.P.", "Población",
               "Fecha de alta", "Facturación", "Observaciones"]
        mapa, ign, dud = pipeline.emparejar_columnas(cab, pipeline._ALIAS_CLIENTES)
        self.assertEqual(mapa["Cliente"], "nombre")
        self.assertEqual(mapa["Teléfono"], "telefono_1")
        self.assertEqual(mapa["Correo electrónico"], "email")
        self.assertEqual(mapa["Sitio web"], "web")
        self.assertEqual(mapa["Dirección"], "direccion")
        self.assertEqual(mapa["C.P."], "cp")
        self.assertEqual(mapa["Población"], "municipio")
        self.assertEqual(mapa["Fecha de alta"], "fecha_cliente")
        self.assertEqual(mapa["Facturación"], "importe")
        self.assertEqual(mapa["Observaciones"], "notas")
        self.assertEqual(ign, [])

    def test_estilo_scraper_de_mapas(self):
        cab = ["title", "category", "address", "phone", "website", "email", "instagram", "atributos", "rating", "reviews"]
        mapa, ign, _ = pipeline.emparejar_columnas(cab, pipeline._ALIAS_LEADS)
        self.assertEqual((mapa["title"], mapa["phone"], mapa["website"], mapa["category"]),
                         ("nombre", "telefono_1", "web", "categoria"))
        self.assertEqual(mapa["atributos"], "atributos")
        self.assertEqual(ign, ["rating", "reviews"])

    def test_un_campo_se_usa_una_sola_vez(self):
        mapa, ign, _ = pipeline.emparejar_columnas(["Teléfono", "Teléfono fijo"], pipeline._ALIAS_LEADS)
        self.assertEqual(list(mapa.values()).count("telefono_1"), 1)
        self.assertEqual(len(ign), 1)

    def test_empate_no_se_adivina(self):
        alias = {"nombre": ["nombre comercial"], "razon_social": ["nombre comerciol"]}
        mapa, ign, dud = pipeline.emparejar_columnas(["nombre comercixl"], alias, umbral=0.7)
        self.assertEqual(mapa, {})
        self.assertEqual(ign, ["nombre comercixl"])
        self.assertEqual(dud[0]["columna"], "nombre comercixl")
        self.assertEqual(sorted(dud[0]["candidatos"]), ["nombre", "razon_social"])

    def test_manual_manda(self):
        mapa, _, _ = pipeline.emparejar_columnas(["Quién", "Tlf"], pipeline._ALIAS_LEADS, manual={"Quién": "nombre"})
        self.assertEqual(mapa["Quién"], "nombre")
        self.assertEqual(mapa["Tlf"], "telefono_1")


class TestLecturaCsv(unittest.TestCase):
    def test_excel_cp1252_punto_y_coma_con_filas_malas(self):
        cab, filas, problemas = pipeline.leer_csv_usuario(DATOS / "clientes_excel.csv")
        self.assertEqual(cab[1], "Teléfono")           # la tilde sobrevive a cp1252
        self.assertEqual(filas[0][1]["Cliente"], "Panadería Ejemplo Uno")
        motivos = {n: m for n, m, _ in problemas}
        self.assertEqual(len(problemas), 2)
        self.assertTrue(any("faltan columnas" in m for m in motivos.values()))
        self.assertTrue(any("más columnas" in m for m in motivos.values()))

    def test_celda_protegida_se_limpia(self):
        self.assertEqual(pipeline._limpia_celda("'=Cuenta"), "=Cuenta")
        self.assertEqual(pipeline._limpia_celda("‍=SUMA(A1)"), "=SUMA(A1)")
        self.assertEqual(pipeline._limpia_celda("  hola \x00"), "hola")

    def test_vacio(self):
        p = pathlib.Path(tempfile.mkdtemp()) / "v.csv"
        p.write_text("", encoding="utf-8")
        self.assertEqual(pipeline.leer_csv_usuario(p), ([], [], []))
        shutil.rmtree(p.parent)


class TestImportar(Base):
    def test_leads_a_crudo_y_errores(self):
        cod, out = self.cz("importar", str(DATOS / "leads_maps.csv"), "--como", "leads")
        self.assertEqual(cod, 0, out)
        crudos = list(pathlib.Path(self.tmp, "crudo").glob("manual-*.jsonl"))
        self.assertEqual(len(crudos), 1)
        regs = comun.leer_jsonl(crudos[0])
        self.assertEqual([r["nombre"] for r in regs], ["Peluquería Ejemplo Cinco", "Bar Ejemplo Seis", "Gimnasio Ejemplo Siete"])
        r0 = regs[0]
        self.assertEqual((r0["fuente"], r0["metodo"], r0["telefono_1"], r0["email"]), ("manual", "manual", "976 00 00 11", "contacto@ejemplo5.es"))
        self.assertEqual(r0["redes"]["instagram"], "https://instagram.com/ejemplo5")
        self.assertEqual(r0["extra"]["atributos"], {"zona": "centro"})
        self.assertTrue(r0["id_fuente"].startswith("cz_"))
        r1 = regs[1]                                   # email malo y JSON roto: la fila entra igual
        self.assertNotIn("email", r1)
        self.assertEqual(r1["extra"]["email_descartado"], "no es un email")
        self.assertEqual(r1["extra"]["atributos_ignorados"], "JSON roto")
        # la fila corta se salta y queda registrada
        errores = list(pathlib.Path(self.tmp, "salida").glob("importar-errores-*.csv"))
        self.assertEqual(len(errores), 1)
        txt = errores[0].read_text(encoding="utf-8-sig")
        self.assertIn("faltan columnas", txt)
        self.assertIn("Columnas reconocidas", out)
        self.assertIn("3 buenas, 1 saltadas", out)

    def test_id_fuente_estable_al_reimportar(self):
        self.cz("importar", str(DATOS / "leads_maps.csv"))
        self.cz("importar", str(DATOS / "leads_maps.csv"))
        import time
        time.sleep(1.1)                                   # el nombre del crudo lleva segundos
        self.cz("importar", str(DATOS / "leads_maps.csv"))
        a, b = sorted(pathlib.Path(self.tmp, "crudo").glob("manual-*.jsonl"))[:2]
        self.assertEqual([r["id_fuente"] for r in comun.leer_jsonl(a)], [r["id_fuente"] for r in comun.leer_jsonl(b)])

    def test_sin_guardar_no_escribe(self):
        cod, out = self.cz("importar", str(DATOS / "leads_maps.csv"), "--sin-guardar")
        self.assertEqual(cod, 0)
        self.assertFalse(pathlib.Path(self.tmp, "crudo").exists() and list(pathlib.Path(self.tmp, "crudo").glob("*")))
        self.assertIn("no he escrito nada", out)

    def test_sin_columna_de_nombre_pide_ayuda(self):
        p = pathlib.Path(self.tmp) / "raro.csv"
        p.write_text("zzz,qqq\n1,2\n", encoding="utf-8")
        cod, out = self.cz("importar", str(p))
        self.assertEqual(cod, 1)
        self.assertIn("--columnas", out)

    def test_columnas_a_mano(self):
        p = pathlib.Path(self.tmp) / "raro.csv"
        p.write_text("Quién,Qué\nBar Ejemplo Ocho,x\n", encoding="utf-8")
        cod, out = self.cz("importar", str(p), "--columnas", "Quién=nombre")
        self.assertEqual(cod, 0, out)

    def test_fichero_inexistente(self):
        cod, out = self.cz("importar", "/no/existe.csv")
        self.assertEqual(cod, 1)

    def test_clientes_y_marca_de_relacion_previa(self):
        self.pon_fichas()
        cod, out = self.cz("importar", str(DATOS / "clientes_excel.csv"), "--como", "clientes", "--json")
        self.assertEqual(cod, 0, out)
        j = json.loads(out)
        self.assertEqual(j["buenas"], 5)        # panadería, clínica, solo-teléfono, taller y '=Cuenta rara
        self.assertEqual(len(j["saltadas"]), 2)  # bar corto (faltan columnas) y ferretería (sobran)
        cl = pipeline._leer_csv_simple(pathlib.Path(self.tmp, "clientes.csv"))
        self.assertEqual(cl[0]["telefono"], "+34976555012")
        self.assertEqual(cl[0]["dominio"], "ejemplo1.es")
        self.assertEqual(cl[1]["dominio"], "ejemplo2.es")   # sin utm ni www
        self.assertEqual((cl[3]["nombre"], cl[3]["dominio"]), ("Taller Ejemplo Tres", ""))   # gmail no es dominio
        self.assertEqual(cl[4]["nombre"], "=Cuenta rara")   # la comilla de protección se quitó al leer
        self.assertEqual(j["fichas_marcadas"], 3)           # panadería, clínica (tel) y taller (tel)
        f = {x["id"]: x for x in comun.cargar_fichas()}
        self.assertTrue(f["cz_0000000001"]["relacion_previa"])
        self.assertFalse(f["cz_0000000004"].get("relacion_previa"))
        # reimportar no duplica
        self.cz("importar", str(DATOS / "clientes_excel.csv"), "--como", "clientes")
        self.assertEqual(len(pipeline._leer_csv_simple(pathlib.Path(self.tmp, "clientes.csv"))), 5)

    def test_exclusion_importada(self):
        self.pon_fichas()
        cod, out = self.cz("importar", str(DATOS / "exclusion_robinson.csv"), "--como", "exclusion", "--json")
        self.assertEqual(cod, 0, out)
        j = json.loads(out)
        tipos = {(e["tipo"], e["valor"]) for e in self.exclusion()}
        self.assertIn(("telefono", "+34976000002"), tipos)
        self.assertIn(("dominio", "ejemplo4.es"), tipos)
        self.assertIn(("nombre", "taller ejemplo tres"), tipos)
        self.assertNotIn("facebook.com", {v for _, v in tipos})        # no se excluye un agregador
        self.assertFalse(any("gmail" in v for _, v in tipos))
        self.assertEqual(j["buenas"], 3)
        self.assertEqual(len(j["saltadas"]), 2)
        marcadas = {f["id"] for f in comun.cargar_fichas() if f.get("no_contactar")}
        self.assertTrue({"cz_0000000003", "cz_0000000004"} <= marcadas)
        self.assertEqual(self.filas()["cz_0000000003"]["estado"], "NO_CONTACTAR")


class TestAlta(Base):
    def test_alta_basica(self):
        self.pon_fichas()
        cod, out = self.cz("pipeline", "alta", "--json")
        self.assertEqual(cod, 0, out)
        j = json.loads(out)
        f = self.filas()
        # entran 1,2,3,4,7,8 ; no: 5 (sin puntuar), 6 (no contactar)
        self.assertEqual(sorted(f), ["cz_0000000001", "cz_0000000002", "cz_0000000003", "cz_0000000004",
                                     "cz_0000000007", "cz_0000000008"])
        self.assertEqual(j["añadidas"], 6)
        self.assertEqual(sum(j["saltadas"].values()), 2)
        a = f["cz_0000000001"]
        self.assertEqual((a["estado"], a["canal"], a["toques"], a["fecha_proxima"]), ("NUEVO", "visita", "0", "2026-11-23"))
        self.assertIn("Visitar el local", a["proxima_accion"])
        self.assertIn("puntuación 90", a["notas"])
        self.assertEqual(f["cz_0000000002"]["proxima_accion"].split(" (")[0], "Llamar al +34910000003")
        # segunda vez: no duplica
        cod, out = self.cz("pipeline", "alta")
        self.assertIn("añadidas 0", out)
        self.assertEqual(len(self.filas()), 6)

    def test_por_dia_y_fin_de_semana(self):
        self.pon_fichas()
        self.cz("pipeline", "alta", "--por-dia", "2", "--desde", "2026-11-27")   # viernes
        fechas = [f["fecha_proxima"] for f in sorted(self.filas().values(), key=lambda x: x["id"])]
        self.assertEqual(sorted(set(fechas)), ["2026-11-27", "2026-11-30", "2026-12-01"])   # sábado y domingo no
        self.assertEqual(len(fechas), 6)

    def test_min_puntos_top_y_sin_puntuar(self):
        self.pon_fichas()
        self.cz("pipeline", "alta", "--min-puntos", "70", "--top", "2")
        self.assertEqual(sorted(self.filas()), ["cz_0000000001", "cz_0000000002"])
        self.cz("pipeline", "alta", "--incluir-sin-puntuar")
        self.assertIn("cz_0000000005", self.filas())

    def test_respeta_la_lista_de_exclusion(self):
        self.pon_fichas()
        pipeline._guardar_exclusion([{"tipo": "dominio", "valor": "cadena7.es", "motivo": "x", "fecha": self.HOY}])
        self.cz("pipeline", "alta")
        f = self.filas()
        self.assertNotIn("cz_0000000007", f)
        self.assertNotIn("cz_0000000008", f)

    def test_sin_fichas(self):
        cod, out = self.cz("pipeline", "alta")
        self.assertEqual(cod, 2)


class TestEstado(Base):
    def setUp(self):
        super().setUp()
        self.pon_fichas()
        self.cz("pipeline", "alta")
        self.id = "cz_0000000001"        # visita; alternativas llamada, carta, dm, email

    def test_cadencia_de_un_dia_cambia_de_canal_y_el_tercero_pausa_a_90_dias(self):
        esperado = [("llamada", "2026-11-25"), ("carta", "2026-11-26")]     # un día laborable entre toques
        dias = ["2026-11-24", "2026-11-25", "2026-11-26"]
        for k, (canal, fecha) in enumerate(esperado):
            with mock.patch.object(comun, "hoy", lambda d=dias[k]: d):
                cod, out = self.cz("pipeline", "estado", self.id, "CONTACTADO", "--nota", "no estaba",
                                   "--resultado", "sin_respuesta", "--json")
            j = json.loads(out)
            self.assertEqual(j["toques"], k + 1)
            self.assertEqual(j["propuesta"]["canal"], canal, out)
            self.assertEqual(j["propuesta"]["fecha"], fecha)
        f = self.filas()[self.id]
        self.assertEqual(f["canal"], "carta")
        self.assertIn("#1]", f["notas"])
        # tercer toque sin respuesta: EN_PAUSA solo, a 90 días (ajustado a día hábil)
        with mock.patch.object(comun, "hoy", lambda: "2026-11-26"):
            cod, out = self.cz("pipeline", "estado", self.id, "CONTACTADO", "--json")
        j = json.loads(out)
        self.assertEqual((j["estado"], j["toques"]), ("EN_PAUSA", 3))
        f = self.filas()[self.id]
        self.assertEqual(f["estado"], "EN_PAUSA")
        self.assertEqual(f["fecha_proxima"], pipeline._sumar_dias("2026-11-26", 90))
        self.assertEqual(f["fecha_proxima"], "2027-02-24")
        self.assertEqual(f["proxima_accion"], "Otra ronda de tres toques")

    def test_ahora_no_con_fecha_pausa_hasta_esa_fecha(self):
        cod, out = self.cz("pipeline", "estado", self.id, "EN_PAUSA", "--fecha", "2027-03-15", "--nota", "ahora no, en marzo", "--json")
        j = json.loads(out)
        self.assertEqual(j["estado"], "EN_PAUSA")
        f = self.filas()[self.id]
        self.assertEqual((f["estado"], f["fecha_proxima"]), ("EN_PAUSA", "2027-03-15"))
        # --hasta es lo mismo; y «ahora no» como resultado de un contacto también pausa (no es un no)
        cod, out = self.cz("pipeline", "estado", self.id, "CONTACTADO", "--resultado", "ahora_no", "--hasta", "2027-04-12", "--json")
        f = self.filas()[self.id]
        self.assertEqual((f["estado"], f["fecha_proxima"]), ("EN_PAUSA", "2027-04-12"))
        # sin fecha: 90 días
        cod, out = self.cz("pipeline", "estado", self.id, "EN_PAUSA", "--json")
        self.assertEqual(self.filas()[self.id]["fecha_proxima"], pipeline._sumar_dias(self.HOY, 90))

    def test_un_no_cierra_y_pide_un_nombre(self):
        cod, out = self.cz("pipeline", "estado", self.id, "CONTACTADO", "--resultado", "no_interesa", "--json")
        j = json.loads(out)
        self.assertEqual(j["estado"], "PERDIDO")
        self.assertTrue(any("a tope y no llegue al teléfono" in a for a in j["avisos"]))

    def test_de_en_pausa_vuelve_a_contactado_con_el_contador_a_cero_y_conserva_las_notas(self):
        for d in ("2026-11-24", "2026-11-25", "2026-11-26"):
            with mock.patch.object(comun, "hoy", lambda d=d: d):
                self.cz("pipeline", "estado", self.id, "CONTACTADO", "--nota", "toque")
        self.assertEqual(self.filas()[self.id]["estado"], "EN_PAUSA")
        with mock.patch.object(comun, "hoy", lambda: "2027-02-24"):
            cod, out = self.cz("pipeline", "estado", self.id, "CONTACTADO", "--nota", "otra vez", "--canal", "visita", "--json")
        j = json.loads(out)
        f = self.filas()[self.id]
        self.assertEqual((f["estado"], f["toques"], j["toques"]), ("CONTACTADO", "1", 1))
        self.assertEqual(f["notas"].count("#1"), 2)                         # el historial de la ronda 1 sigue
        self.assertIn("2027-02-24 visita #1 r2]", f["notas"])               # y la ronda 2 va marcada
        self.assertEqual(pipeline._ronda_de(f["notas"]), 2)
        self.assertEqual(len(pipeline._usados(f["notas"])), 4)             # _usados lee ambos formatos de sello
        self.assertEqual(pipeline._usados(f["notas"], 2), ["visita"])

    def test_en_pausa_vencido_sale_en_hoy_y_sin_vencer_no(self):
        self.cz("pipeline", "estado", self.id, "EN_PAUSA", "--fecha", "2026-12-01")
        cod, out = self.cz("pipeline", "hoy", "--fecha", "2026-11-30", "--json")
        self.assertNotIn(self.id, json.dumps(json.loads(out)["grupos"].get("pausa", [])))
        cod, out = self.cz("pipeline", "hoy", "--fecha", "2026-12-03", "--json")
        g = json.loads(out)["grupos"]
        self.assertEqual([it["id"] for it in g["pausa"]], [self.id])
        self.assertEqual(g["pausa"][0]["retraso_dias"], 2)
        cod, texto = self.cz("pipeline", "hoy", "--fecha", "2026-12-03")
        self.assertIn("EN_PAUSA vencidos", texto)

    def test_email_en_frio_nunca_se_propone_pero_con_consentimiento_si(self):
        f = pipeline._leer_pipeline()
        fila = [x for x in f if x["id"] == self.id][0]
        ficha = fichas_prueba()[0]
        # solo quedan email y alguno ya usado
        fila["notas"] = "[2026-11-01 visita #1] x | [2026-11-04 llamada #2] x | [2026-11-08 carta #3] x | [2026-11-15 dm #4] x"
        prop = pipeline.proponer_siguiente(fila, ficha, "dm", 2, self.HOY)
        self.assertNotEqual(prop["canal"], "email")
        fila["consentimiento"] = "email"
        prop = pipeline.proponer_siguiente(fila, ficha, "dm", 2, self.HOY)
        self.assertEqual(prop["canal"], "email")
        fila["consentimiento"] = ""
        fila["relacion_previa"] = "si"
        self.assertEqual(pipeline.proponer_siguiente(fila, ficha, "dm", 2, self.HOY)["canal"], "email")

    def test_whatsapp_exige_consentimiento(self):
        ficha = {"canal": "llamada", "canales_alternativos": [{"canal": "whatsapp"}]}
        fila = {"relacion_previa": "si", "notas": "[2026-11-01 llamada #1] x", "consentimiento": ""}
        p = pipeline.proponer_siguiente(fila, ficha, "llamada", 1, self.HOY)
        self.assertEqual(p["canal"], "llamada")        # relación previa no basta para WhatsApp: repite llamada
        fila["consentimiento"] = "whatsapp"
        self.assertEqual(pipeline.proponer_siguiente(fila, ficha, "llamada", 1, self.HOY)["canal"], "whatsapp")

    def test_negativa_cierra(self):
        cod, out = self.cz("pipeline", "estado", self.id, "CONTACTADO", "--resultado", "negativa", "--nota", "no le interesa")
        f = self.filas()[self.id]
        self.assertEqual(f["estado"], "PERDIDO")
        self.assertEqual((f["proxima_accion"], f["fecha_proxima"]), ("", ""))
        self.assertIn("primera negativa", out)
        self.assertEqual(f["toques"], "0")

    def test_baja_por_frase_en_la_nota(self):
        cod, out = self.cz("pipeline", "estado", self.id, "RESPONDIO", "--nota", "dice que no me llames más")
        f = self.filas()[self.id]
        self.assertEqual(f["estado"], "NO_CONTACTAR")
        self.assertIn("petición de baja", out)
        tipos = {(e["tipo"], e["valor"]) for e in self.exclusion()}
        self.assertIn(("telefono", "+34976555012"), tipos)
        self.assertIn(("dominio", "ejemplo1.es"), tipos)
        ficha = {x["id"]: x for x in comun.cargar_fichas()}[self.id]
        self.assertTrue(ficha["no_contactar"])

    def test_no_contactar_a_mano_tambien_va_a_exclusion(self):
        self.cz("pipeline", "estado", "cz_0000000003", "NO_CONTACTAR")
        self.assertIn(("telefono", "+34976000002"), {(e["tipo"], e["valor"]) for e in self.exclusion()})

    def test_estados_de_avance_y_ganado(self):
        cod, out = self.cz("pipeline", "estado", self.id, "RESPONDIO")
        f = self.filas()[self.id]
        self.assertEqual((f["estado"], f["fecha_proxima"], f["toques"]), ("RESPONDIO", "2026-11-24", "0"))
        self.cz("pipeline", "estado", self.id, "CITA", "--fecha", "2026-12-02", "--accion", "Cita en su local")
        f = self.filas()[self.id]
        self.assertEqual((f["fecha_proxima"], f["proxima_accion"]), ("2026-12-02", "Cita en su local"))
        self.cz("pipeline", "estado", self.id, "GANADO")
        f = self.filas()[self.id]
        self.assertEqual((f["estado"], f["fecha_proxima"], f["relacion_previa"]), ("GANADO", "", "si"))

    def test_errores(self):
        self.assertEqual(self.cz("pipeline", "estado", "cz_nada", "CONTACTADO")[0], 1)
        self.assertEqual(self.cz("pipeline", "estado", self.id, "VOLANDO")[0], 1)
        # prefijo único de id
        self.assertEqual(self.cz("pipeline", "estado", "cz_000000000", "CONTACTADO")[0], 1)    # ambiguo
        self.assertEqual(self.cz("pipeline", "estado", "cz_0000000001", "contactado")[0], 0)

    def test_estado_con_tilde_y_espacios(self):
        self.assertEqual(pipeline._norm_estado("Respondió"), "RESPONDIO")
        self.assertEqual(pipeline._norm_estado("no contactar"), "NO_CONTACTAR")
        self.assertIsNone(pipeline._norm_estado("xx"))

    def test_nota_y_baja_en_nota(self):
        cod, out = self.cz("pipeline", "nota", self.id, "pidió", "que", "vuelva el jueves")
        f = self.filas()[self.id]
        self.assertIn("pidió que vuelva el jueves", f["notas"])
        self.assertEqual(f["toques"], "0")
        cod, out = self.cz("pipeline", "nota", self.id, "Me ha dicho que quiere darse de baja")
        # «darse de baja» no es de las frases; sí «quiero la baja»
        cod, out = self.cz("pipeline", "nota", self.id, "Dice: quiero la baja de su lista")
        self.assertEqual(self.filas()[self.id]["estado"], "NO_CONTACTAR")
        self.assertIn("NO_CONTACTAR", out)


class TestHoy(Base):
    def test_agrupa_por_canal_y_marca_atrasados(self):
        self.pon_fichas()
        self.cz("pipeline", "alta", "--por-dia", "3")          # 3 el lunes 23, 3 el martes 24
        cod, out = self.cz("pipeline", "hoy", "--fecha", "2026-11-24", "--json")
        j = json.loads(out)
        self.assertEqual(j["total"], 6)
        self.assertEqual(j["atrasadas"], 3)
        self.assertEqual(set(j["grupos"]), {"visita", "llamada", "carta"})
        v = j["grupos"]["visita"]
        self.assertEqual(v[0]["retraso_dias"], 1)              # atrasados primero
        cod, out = self.cz("pipeline", "hoy", "--fecha", "2026-11-23")
        self.assertIn("Hoy (2026-11-23): 3 cosas", out)
        self.assertNotIn("ATRASADO", out)
        cod, out = self.cz("pipeline", "hoy", "--fecha", "2026-11-24")
        self.assertIn("ATRASADO 1 d", out)
        self.assertIn("Llamada", out)

    def test_no_muestra_a_los_excluidos_ni_cerrados(self):
        self.pon_fichas()
        self.cz("pipeline", "alta")
        self.cz("pipeline", "estado", "cz_0000000001", "PERDIDO")
        self.cz("pipeline", "baja", "cz_0000000002")
        cod, out = self.cz("pipeline", "hoy", "--json")
        ids = {it["id"] for g in json.loads(out)["grupos"].values() for it in g}
        self.assertNotIn("cz_0000000001", ids)
        self.assertNotIn("cz_0000000002", ids)

    def test_pipeline_vacio(self):
        self.assertEqual(self.cz("pipeline", "hoy")[0], 2)

    def test_cinco_toques_salen_en_cerrar(self):
        fila = {c: "" for c in pipeline.COLUMNAS}
        fila.update({"id": "cz_x", "nombre": "X", "estado": "CONTACTADO", "toques": "5", "fecha_proxima": "2026-11-20", "canal": "visita"})
        g = pipeline.agrupar_hoy([fila], self.HOY)
        self.assertEqual(list(g), ["cerrar"])


class TestBaja(Base):
    def setUp(self):
        super().setUp()
        self.pon_fichas()

    def test_por_id(self):
        cod, out = self.cz("pipeline", "baja", "cz_0000000001", "--motivo", "lo pidió por teléfono")
        self.assertEqual(cod, 0, out)
        ex = {(e["tipo"], e["valor"]): e for e in self.exclusion()}
        self.assertIn(("telefono", "+34976555012"), ex)
        self.assertIn(("dominio", "ejemplo1.es"), ex)
        self.assertEqual(ex[("telefono", "+34976555012")]["motivo"], "lo pidió por teléfono")
        self.assertEqual(ex[("telefono", "+34976555012")]["fecha"], self.HOY)
        self.assertEqual(self.filas()["cz_0000000001"]["estado"], "NO_CONTACTAR")
        self.assertTrue({x["id"]: x for x in comun.cargar_fichas()}["cz_0000000001"]["no_contactar"])

    def test_por_telefono_y_dominio(self):
        cod, out = self.cz("pipeline", "baja", "976 00 00 02", "--motivo", "Robinson")
        self.assertEqual(cod, 0, out)
        self.assertIn(("telefono", "+34976000002"), {(e["tipo"], e["valor"]) for e in self.exclusion()})
        self.assertEqual(self.filas()["cz_0000000003"]["estado"], "NO_CONTACTAR")
        cod, out = self.cz("pipeline", "baja", "https://www.cadena7.es/contacto", "--motivo", "dominio")
        self.assertEqual(cod, 0, out)
        f = self.filas()
        self.assertEqual(f["cz_0000000007"]["estado"], "NO_CONTACTAR")
        self.assertEqual(f["cz_0000000008"]["estado"], "NO_CONTACTAR")      # la cadena entera

    def test_agregador_y_correo_gratuito_se_rechazan(self):
        self.assertEqual(self.cz("pipeline", "baja", "facebook.com")[0], 1)
        self.assertEqual(self.cz("pipeline", "baja", "alguien@gmail.com")[0], 1)
        self.assertEqual(self.exclusion(), [])

    def test_correo_de_empresa_va_al_dominio(self):
        cod, out = self.cz("pipeline", "baja", "info@ejemplo1.es")
        self.assertEqual(cod, 0)
        self.assertIn(("dominio", "ejemplo1.es"), {(e["tipo"], e["valor"]) for e in self.exclusion()})

    def test_dato_sin_ficha_queda_en_la_lista(self):
        cod, out = self.cz("pipeline", "baja", "+34 976 111 222", "--motivo", "baja")
        self.assertEqual(cod, 0)
        self.assertIn("para cuando aparezca", out)
        self.assertIn(("telefono", "+34976111222"), {(e["tipo"], e["valor"]) for e in self.exclusion()})

    def test_no_duplica_y_desconocido(self):
        self.cz("pipeline", "baja", "cz_0000000001")
        n = len(self.exclusion())
        self.cz("pipeline", "baja", "cz_0000000001")
        self.assertEqual(len(self.exclusion()), n)
        self.assertEqual(self.cz("pipeline", "baja", "¿qué?")[0], 1)

    def test_sobrevive_a_reimportar_fichas(self):
        self.cz("pipeline", "baja", "cz_0000000001")
        self.pon_fichas()                    # como si «cz fusionar» regenerase fichas.jsonl sin la marca
        pathlib.Path(self.tmp, "pipeline.csv").unlink()
        cod, out = self.cz("pipeline", "alta")
        self.assertNotIn("cz_0000000001", self.filas())          # la exclusión lo frena igualmente
        self.assertEqual(len(self.filas()), 5)


class TestExportar(Base):
    def setUp(self):
        super().setUp()
        self.pon_fichas()
        self.cz("pipeline", "alta")
        self.cz("pipeline", "estado", "cz_0000000002", "CITA")
        self.cz("pipeline", "estado", "cz_0000000001", "CONTACTADO")

    def leer(self, nombre):
        return list(csv.DictReader(io.StringIO(pathlib.Path(self.tmp, "salida", nombre).read_text(encoding="utf-8-sig"), newline="")))

    def test_csv(self):
        cod, out = self.cz("exportar", "--formato", "csv")
        self.assertEqual(cod, 0, out)
        filas = self.leer("export-csv-20261123.csv")
        self.assertEqual(len(filas), 7)               # 8 fichas menos la marcada no_contactar
        self.assertNotIn("Marcado Ejemplo Seis", {f["nombre"] for f in filas})
        a = {f["id"]: f for f in filas}["cz_0000000001"]
        self.assertEqual((a["estado"], a["toques"], a["canal"]), ("CONTACTADO", "1", "llamada"))
        self.assertIn("dejo fuera 1", out)

    def test_solo_con_email_y_exclusion_global(self):
        self.cz("pipeline", "baja", "cz_0000000001")
        self.cz("exportar", "--formato", "csv", "--solo-con-email")
        ids = {f["id"] for f in self.leer("export-csv-20261123.csv")}
        self.assertEqual(ids, {"cz_0000000002", "cz_0000000007", "cz_0000000008"})   # 1 excluida, 3/4/5 sin email

    def test_nombre_con_formula_se_protege(self):
        fs = fichas_prueba()
        fs[0]["nombre"] = "=HYPERLINK(\"http://x\")"
        comun.guardar_fichas(fs)
        self.cz("exportar", "--formato", "csv")
        crudo = pathlib.Path(self.tmp, "salida", "export-csv-20261123.csv").read_text(encoding="utf-8-sig")
        self.assertIn("'=HYPERLINK", crudo)

    def test_twenty(self):
        cod, out = self.cz("exportar", "--formato", "twenty", "--json")
        self.assertEqual(cod, 0, out)
        j = json.loads(out)
        nombres = sorted(pathlib.Path(f["fichero"]).name for f in j["ficheros"])
        self.assertEqual(nombres, ["export-twenty-empresas-20261123.csv", "export-twenty-oportunidades-20261123.csv",
                                   "export-twenty-personas-20261123.csv"])
        emp = self.leer("export-twenty-empresas-20261123.csv")
        self.assertEqual(list(emp[0]), ["id", "name", "Domain / Domain URL", "Domain / Domain Label", "Address / Address 1",
                                        "Address / City", "Address / State", "Address / Country", "Address / Post Code"])
        e1 = [e for e in emp if e["name"] == "Panadería Ejemplo Uno"][0]
        self.assertEqual((e1["Domain / Domain URL"], e1["Domain / Domain Label"], e1["Address / Country"]),
                         ("https://ejemplo1.es", "ejemplo1.es", "España"))
        # la cadena comparte dominio: solo la primera lo conserva
        c = [e for e in emp if e["name"].startswith("Cadena")]
        self.assertEqual(sorted(x["Domain / Domain Label"] for x in c), ["", "cadena7.es"])
        per = self.leer("export-twenty-personas-20261123.csv")
        self.assertEqual(list(per[0]), ["id", "firstName", "lastName", "email", "Emails / Additional Emails", "jobTitle",
                                        "companyId", "Phones / Primary Phone Number", "Phones / Primary Phone Country Code",
                                        "Phones / Primary Phone Calling Code"])
        p1 = [p for p in per if p["companyId"] == e1["id"]][0]
        self.assertEqual((p1["firstName"], p1["lastName"], p1["email"]), ("Contacto", "Panadería Ejemplo Uno", "info@ejemplo1.es"))
        self.assertEqual((p1["Phones / Primary Phone Number"], p1["Phones / Primary Phone Country Code"],
                          p1["Phones / Primary Phone Calling Code"]), ("976555012", "ES", "+34"))
        e2 = [e for e in emp if e["name"].startswith("Clínica")][0]
        p2 = [p for p in per if p["companyId"] == e2["id"]][0]
        self.assertEqual((p2["firstName"], p2["lastName"], p2["jobTitle"]), ("Persona", "Ficticia", "Gerente"))
        opo = self.leer("export-twenty-oportunidades-20261123.csv")
        self.assertEqual(list(opo[0]), ["id", "name", "stage", "companyId", "pointOfContactId"])
        etapas = {o["name"]: o["stage"] for o in opo}
        self.assertEqual(etapas["Clínica Dental Ejemplo Dos"], "MEETING")
        self.assertEqual(etapas["Panadería Ejemplo Uno"], "SCREENING")
        self.assertEqual(etapas["Taller Ejemplo Tres"], "NEW")
        # ids estables
        self.assertEqual(pipeline._uuid("empresa", "cz_0000000001"), e1["id"])
        self.assertEqual(len(e1["id"]), 36)

    def test_twenty_perdido_no_tiene_etapa(self):
        self.cz("pipeline", "estado", "cz_0000000003", "PERDIDO")
        self.cz("exportar", "--formato", "twenty")
        opo = self.leer("export-twenty-oportunidades-20261123.csv")
        self.assertNotIn("Taller Ejemplo Tres", {o["name"] for o in opo})

    def test_listmonk_avisa_y_exporta(self):
        cod, out = self.cz("exportar", "--formato", "listmonk", "--json")
        self.assertEqual(cod, 0, out)
        j = json.loads(out)
        txt = "\n".join(j["avisos"])
        self.assertIn("decisión 1", txt)
        self.assertIn("NO es un canal", txt)
        self.assertIn("bajo tu responsabilidad", txt)
        filas = self.leer("export-listmonk-20261123.csv")
        self.assertEqual(list(filas[0]), ["email", "name", "attributes"])
        self.assertEqual(sorted(f["email"] for f in filas),
                         ["cita@ejemplo2.es", "info@ejemplo1.es", "norte@cadena7.es", "sur@cadena7.es"])
        attr = json.loads({f["email"]: f for f in filas}["info@ejemplo1.es"]["attributes"])
        self.assertEqual(attr["base_legal"], "ninguna (frío)")
        self.assertTrue(attr["email_generico"])
        self.assertEqual(j["sin_base_legal"], 4)
        # texto para personas también lleva el aviso
        cod, out = self.cz("exportar", "--formato", "listmonk")
        self.assertIn("decisión 1", out)

    def test_listmonk_con_base_legal(self):
        fs = fichas_prueba()
        fs[1]["relacion_previa"] = True              # la clínica ya es cliente
        comun.guardar_fichas(fs)
        cod, out = self.cz("exportar", "--formato", "listmonk", "--solo-con-base-legal", "--json")
        filas = self.leer("export-listmonk-20261123.csv")
        self.assertEqual([f["email"] for f in filas], ["cita@ejemplo2.es"])
        self.assertEqual(json.loads(filas[0]["attributes"])["base_legal"], "consentimiento o relación previa apuntados")

    def test_listmonk_descarta_emails_malos(self):
        fs = fichas_prueba()
        fs[0]["email_estado"] = "sin-MX"
        fs[1]["email"] = "Nombre <cita@ejemplo2.es>"
        fs[1]["emails"] = ["Nombre <cita@ejemplo2.es>"]
        comun.guardar_fichas(fs)
        cod, out = self.cz("exportar", "--formato", "listmonk", "--json")
        j = json.loads(out)
        self.assertEqual(sorted(f["email"] for f in self.leer("export-listmonk-20261123.csv")),
                         ["norte@cadena7.es", "sur@cadena7.es"])

    def test_hubspot(self):
        cod, out = self.cz("exportar", "--formato", "hubspot", "--solo-con-email")
        self.assertEqual(cod, 0, out)
        emp = self.leer("export-hubspot-empresas-20261123.csv")
        con = self.leer("export-hubspot-contactos-20261123.csv")
        self.assertEqual(list(emp[0])[:3], ["Company name", "Company Domain Name", "Phone Number"])
        self.assertEqual(len(emp), 4)
        self.assertIn("Email", con[0])
        # el contacto sin nombre de decisor no inventa nombre
        c1 = [c for c in con if c["Email"] == "info@ejemplo1.es"][0]
        self.assertEqual((c1["First Name"], c1["Last Name"]), ("", ""))

    def test_sin_fichas_o_sin_nada_que_exportar(self):
        comun.guardar_fichas([])
        self.assertEqual(self.cz("exportar")[0], 2)

    def test_listmonk_sin_emails(self):
        fs = fichas_prueba()
        for f in fs:
            f["email"], f["emails"] = "", []
        comun.guardar_fichas(fs)
        cod, out = self.cz("exportar", "--formato", "listmonk")
        self.assertEqual(cod, 2)
        self.assertIn("email utilizable", out)


class TestCz(Base):
    def test_se_engancha_a_cz(self):
        import cz
        self.pon_fichas()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = cz.main(["pipeline", "alta", "--json"])
        self.assertEqual(cod, 0, buf.getvalue())
        self.assertEqual(json.loads(buf.getvalue())["añadidas"], 6)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = cz.main(["pipeline", "--json", "hoy"])
        self.assertEqual(cod, 0)
        self.assertTrue(json.loads(buf.getvalue())["ok"])
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cod = cz.main(["exportar", "--formato", "csv", "--json"])
        self.assertEqual(cod, 0)


if __name__ == "__main__":
    unittest.main()
