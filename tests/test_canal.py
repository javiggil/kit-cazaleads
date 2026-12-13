"""Pruebas de scripts/canal.py, sin red de Internet.

Usa un recorte real de fichas hechas con OpenStreetMap (Chamberí, Madrid), grabado en
tests/datos/canal/fichas_osm_madrid.json con teléfonos y emails sustituidos por valores ficticios,
más fichas escritas a mano para cada regla.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_canal -v
"""
import copy
import datetime
import json
import os
import pathlib
import sys
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import canal  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "canal"
HOY = datetime.date(2026, 11, 22)
NEGOCIO = {"se_desplaza": True, "max_min_andando": 20,
           "canales": ["visita", "llamada", "carta", "dm", "email", "whatsapp"]}


def ficha(**campos):
    f = comun.ficha_nueva(campos.pop("nombre", "Negocio de prueba"))
    f["id"] = campos.pop("id", "cz_prueba0001")
    f["categoria"] = campos.pop("categoria", "restaurante")
    f["direccion"] = campos.pop("direccion", "Calle Falsa 1, Madrid")
    f["lat"], f["lon"] = campos.pop("lat", 40.43), campos.pop("lon", -3.70)
    f["min_andando"] = campos.pop("min_andando", 10)
    f["fecha_alta"] = "2026-11-22"
    f.update(campos)
    return f


def decidir(f, **ctx):
    ctx.setdefault("negocio", NEGOCIO)
    ctx.setdefault("hoy", HOY)
    ctx.setdefault("n_cerca", 5)
    return canal.decidir(f, ctx)


def alt(res, nombre):
    return next((a for a in res["canales_alternativos"] if a["canal"] == nombre), None)


class TestOrdenEnFrioEspana(unittest.TestCase):
    def test_cerca_y_con_vecinos_es_visita_en_paquete(self):
        r = decidir(ficha(telefono="+34910000001", telefono_tipo="fijo"))
        self.assertEqual(r["canal"], "visita")
        self.assertIn("paquete", r["canal_motivo"])
        self.assertIn("10 min", r["canal_motivo"])

    def test_oficio_a_domicilio_es_llamada_aunque_este_cerca_y_en_paquete(self):
        r = decidir(ficha(categoria="Fontanería", telefono="+34600000001", telefono_tipo="movil"))
        self.assertEqual(r["canal"], "llamada")
        self.assertIn("oficio a domicilio", r["canal_motivo"])
        self.assertIn("gancho", r["canal_motivo"])
        self.assertIsNone(alt(r, "visita"))

    def test_taller_sigue_siendo_visita(self):
        r = decidir(ficha(categoria="Taller mecánico", telefono="+34910000001", telefono_tipo="fijo"))
        self.assertEqual(r["canal"], "visita")

    def test_cerca_con_pocos_vecinos_es_llamada(self):
        r = decidir(ficha(telefono="+34910000001", telefono_tipo="fijo"), n_cerca=1)
        self.assertEqual(r["canal"], "llamada")
        self.assertEqual(alt(r, "visita")["nivel"], "recomendable")

    def test_cerca_con_pocos_vecinos_y_sin_telefono_es_visita(self):
        r = decidir(ficha(), n_cerca=0)
        self.assertEqual(r["canal"], "visita")
        self.assertIn("no hay teléfono", r["canal_motivo"])

    def test_distancia_media_es_llamada(self):
        r = decidir(ficha(min_andando=45, telefono="+34910000001", telefono_tipo="fijo"))
        self.assertEqual(r["canal"], "llamada")
        self.assertIn("45 min", r["canal_motivo"])

    def test_lejos_es_llamada_y_carta_queda_de_alternativa(self):
        r = decidir(ficha(min_andando=200, telefono="+34910000001", telefono_tipo="fijo"))
        self.assertEqual(r["canal"], "llamada")
        self.assertIsNone(alt(r, "visita"))
        self.assertEqual(alt(r, "carta")["nivel"], "recomendable")

    def test_sin_distancia_no_se_recomienda_visita(self):
        r = decidir(ficha(min_andando=None, telefono="+34910000001", telefono_tipo="fijo"))
        self.assertEqual(r["canal"], "llamada")
        self.assertIn("sin distancia", r["canal_motivo"])

    def test_distancia_en_km_se_estima_en_minutos(self):
        f = ficha(min_andando=None, distancia_km=1.0)  # 12 min estimados
        r = decidir(f)
        self.assertEqual(r["canal"], "visita")
        self.assertIn("estimado", r["canal_motivo"])

    def test_despacho_cerca_es_llamada_aunque_este_cerca(self):
        r = decidir(ficha(categoria="office=lawyer", telefono="+34910000001", telefono_tipo="fijo"))
        self.assertEqual(r["canal"], "llamada")
        self.assertIn("recepción", r["canal_motivo"])

    def test_max_min_andando_del_negocio_manda(self):
        neg = dict(NEGOCIO, max_min_andando=8)
        r = decidir(ficha(min_andando=10, telefono="+34910000001", telefono_tipo="fijo"), negocio=neg)
        self.assertEqual(r["canal"], "llamada")

    def test_no_se_desplaza_quita_la_visita(self):
        r = decidir(ficha(telefono="+34910000001", telefono_tipo="fijo"), negocio=dict(NEGOCIO, se_desplaza=False))
        self.assertEqual(r["canal"], "llamada")
        self.assertIsNone(alt(r, "visita"))

    def test_solo_canales_que_acepta_el_usuario(self):
        neg = dict(NEGOCIO, canales=["carta", "dm"])
        r = decidir(ficha(telefono="+34910000001", telefono_tipo="fijo"), negocio=neg)
        self.assertEqual(r["canal"], "carta")

    def test_sin_telefono_ni_direccion_cae_a_dm(self):
        f = ficha(min_andando=None, direccion="", lat=None, lon=None, redes={"instagram": "https://instagram.com/x"})
        r = decidir(f)
        self.assertEqual(r["canal"], "dm")

    def test_nada_disponible_deja_canal_vacio_con_motivo(self):
        f = ficha(min_andando=None, direccion="", lat=None, lon=None)
        r = decidir(f)
        self.assertEqual(r["canal"], "")
        self.assertTrue(r["canal_motivo"])

    def test_estado_caducado_no_entra_en_ruta(self):
        r = decidir(ficha(estado_ficha="caducada", telefono="+34910000001", telefono_tipo="fijo"))
        self.assertEqual(r["canal"], "llamada")

    def test_telefono_especial_no_se_llama(self):
        r = decidir(ficha(min_andando=60, telefono="+34902123456", telefono_tipo="especial"))
        self.assertNotEqual(r["canal"], "llamada")

    def test_un_400_no_se_llama(self):
        r = decidir(ficha(min_andando=60, telefono="+34400123456", telefono_tipo="desconocido"))
        self.assertNotEqual(r["canal"], "llamada")


class TestEmailYWhatsAppEnFrio(unittest.TestCase):
    def test_nunca_son_canal_en_frio_en_espana(self):
        # sin teléfono, sin dirección, sin redes: solo quedan email y WhatsApp y NO se recomiendan
        f = ficha(min_andando=None, direccion="", lat=None, lon=None, email="info@ejemplo.es",
                  email_estado="rol-generico", whatsapp="https://wa.me/34600000000")
        r = decidir(f)
        self.assertEqual(r["canal"], "")
        for c in ("email", "whatsapp"):
            a = alt(r, c)
            self.assertIsNotNone(a)
            self.assertEqual(a["aviso"], "Bajo tu responsabilidad")
            self.assertTrue(a["borrador"])
            self.assertIn("LSSI", a["motivo_legal"])

    def test_van_a_alternativos_con_aviso_aunque_haya_otro_canal(self):
        f = ficha(telefono="+34910000001", telefono_tipo="fijo", email="info@ejemplo.es", whatsapp="https://wa.me/34600000000")
        r = decidir(f)
        self.assertEqual(r["canal"], "visita")
        self.assertEqual(alt(r, "email")["nivel"], "bajo_tu_responsabilidad")
        self.assertEqual(alt(r, "whatsapp")["nivel"], "bajo_tu_responsabilidad")

    def test_whatsapp_solo_si_el_negocio_lo_publica(self):
        # móvil pero sin whatsapp publicado: no hay alternativa whatsapp
        f = ficha(telefono="+34600000000", telefono_tipo="movil")
        r = decidir(f)
        self.assertIsNone(alt(r, "whatsapp"))

    def test_email_desechable_no_se_ofrece(self):
        f = ficha(email="x@desechable.test", email_estado="desechable")
        self.assertIsNone(alt(decidir(f), "email"))

    def test_relacion_previa_en_la_ficha_habilita_email(self):
        f = ficha(telefono="+34910000001", telefono_tipo="fijo", email="info@ejemplo.es", relacion_previa=True)
        r = decidir(f, n_cerca=1)
        self.assertEqual(r["canal"], "email")
        self.assertTrue(any("art. 21.2" in a for a in r["avisos_legales"]))

    def test_relacion_previa_sola_no_habilita_whatsapp(self):
        f = ficha(whatsapp="https://wa.me/34600000000", email="info@ejemplo.es", relacion_previa=True,
                  telefono="+34910000001", telefono_tipo="fijo")
        r = decidir(f, n_cerca=1)
        self.assertEqual(r["canal"], "email")
        self.assertEqual(alt(r, "whatsapp")["nivel"], "bajo_tu_responsabilidad")

    def test_consentimiento_apuntado_en_pipeline_habilita_whatsapp(self):
        f = ficha(whatsapp="https://wa.me/34600000000", telefono="+34910000001", telefono_tipo="fijo")
        r = decidir(f, n_cerca=1, pipeline={"id": f["id"], "estado": "CONTACTADO", "consentimiento": "whatsapp"})
        self.assertEqual(r["canal"], "whatsapp")

    def test_consentimiento_de_otro_canal_no_vale(self):
        f = ficha(whatsapp="https://wa.me/34600000000", telefono="+34910000001", telefono_tipo="fijo")
        r = decidir(f, n_cerca=1, pipeline={"consentimiento": "email"})
        self.assertNotEqual(r["canal"], "whatsapp")

    def test_cliente_ganado_es_relacion_previa(self):
        f = ficha(email="hola@ejemplo.es", telefono="+34910000001", telefono_tipo="fijo")
        r = decidir(f, n_cerca=1, pipeline={"estado": "GANADO"})
        self.assertEqual(r["canal"], "email")

    def test_con_base_legal_y_visita_en_paquete_gana_la_visita_y_email_va_antes_que_llamada(self):
        f = ficha(email="hola@ejemplo.es", telefono="+34910000001", telefono_tipo="fijo", relacion_previa=True)
        r = decidir(f)
        self.assertEqual(r["canal"], "visita")
        nombres = [a["canal"] for a in r["canales_alternativos"]]
        self.assertLess(nombres.index("email"), nombres.index("llamada"))


class TestNoContactarYPipeline(unittest.TestCase):
    def test_no_contactar_no_lleva_canal(self):
        r = decidir(ficha(no_contactar=True, no_contactar_motivo="pidió que no le llamen"))
        self.assertEqual(r["canal"], "")
        self.assertEqual(r["canales_alternativos"], [])
        self.assertEqual(r["avisos_legales"], [])
        self.assertIn("pidió que no le llamen", r["canal_motivo"])

    def test_estado_no_contactar_del_pipeline(self):
        r = decidir(ficha(), pipeline={"estado": "NO_CONTACTAR"})
        self.assertEqual(r["canal"], "")

    def test_tres_toques_es_el_maximo_por_ronda(self):
        r = decidir(ficha(), pipeline={"estado": "CONTACTADO", "toques": "3"})
        self.assertEqual(r["canal"], "")
        self.assertIn("3 toques", r["canal_motivo"])
        self.assertNotEqual(decidir(ficha(), pipeline={"estado": "CONTACTADO", "toques": "2"})["canal"], "")

    def test_en_pausa_sin_vencer_no_se_contacta_y_vencida_empieza_otra_ronda(self):
        hoy = datetime.date(2026, 12, 10)
        fila = {"estado": "EN_PAUSA", "toques": "3", "fecha_proxima": "2027-03-10"}
        r = decidir(ficha(), pipeline=fila, hoy=hoy)
        self.assertEqual(r["canal"], "")
        self.assertIn("En pausa hasta el 2027-03-10", r["canal_motivo"])
        fila["fecha_proxima"] = "2026-12-10"                      # vence hoy: otra ronda, toques a cero
        self.assertNotEqual(decidir(ficha(), pipeline=fila, hoy=hoy)["canal"], "")

    def test_robinson_sin_consentimiento_quita_llamada_y_carta_a_autonomo(self):
        f = ficha(min_andando=60, telefono="+34910000001", telefono_tipo="fijo", robinson=True)
        r = decidir(f)
        self.assertNotIn(r["canal"], ("llamada", "carta"))

    def test_exclusion_csv_marca_no_contactar(self):
        fs = [ficha(id="a", telefono="+34910000001", telefono_tipo="fijo"), ficha(id="b", dominio="ejemplo.es")]
        marcadas = canal.aplicar_exclusion(fs, [
            {"tipo": "telefono", "valor": "910 00 00 01", "motivo": "dijo que no", "fecha": "2026-11-01"},
            {"tipo": "dominio", "valor": "https://www.ejemplo.es/x", "motivo": "", "fecha": ""}])
        self.assertEqual(marcadas, 2)
        self.assertTrue(fs[0]["no_contactar"] and "dijo que no" in fs[0]["no_contactar_motivo"])
        self.assertTrue(fs[1]["no_contactar"])


class TestAutonomoYAvisos(unittest.TestCase):
    def test_null_se_trata_como_autonomo(self):
        r = decidir(ficha(es_persona_fisica=None, telefono="+34910000001", telefono_tipo="fijo"), n_cerca=1)
        self.assertEqual(r["canal"], "llamada")
        txt = " ".join(r["avisos_legales"])
        self.assertIn("autónomo", txt)
        self.assertIn("Lista Robinson", txt)

    def test_empresa_confirmada_no_lleva_aviso_de_autonomo(self):
        r = decidir(ficha(es_persona_fisica=False, telefono="+34910000001", telefono_tipo="fijo"), n_cerca=1)
        self.assertNotIn("autónomo", " ".join(r["avisos_legales"]))
        self.assertFalse(any("art. 14" in a for a in r["avisos_legales"]))

    def test_aviso_de_llamada_trae_identificarse_robinson_y_prefijo_400(self):
        r = decidir(ficha(telefono="+34910000001", telefono_tipo="fijo"), n_cerca=1)
        txt = " ".join(r["avisos_legales"])
        self.assertIn("identifícate", txt)
        self.assertIn("comercial", txt)
        self.assertIn("Robinson", txt)
        self.assertIn("400", txt)

    def test_deber_de_informar_con_fecha_limite_desde_la_procedencia_mas_antigua(self):
        f = ficha(es_persona_fisica=True, procedencia={
            "telefono": [{"valor": "x", "fuente": "osm", "fecha": "2026-10-31"}],
            "email": [{"valor": "y", "fuente": "web", "fecha": "2026-11-10"}]})
        r = decidir(f)
        art14 = [a for a in r["avisos_legales"] if "art. 14" in a]
        self.assertEqual(len(art14), 1)
        self.assertIn("2026-11-30", art14[0])   # 31 oct + 1 mes = 30 nov (fin de mes)
        self.assertIn("2026-10-31", art14[0])

    def test_suma_de_meses_respeta_fin_de_mes(self):
        self.assertEqual(canal.sumar_meses(datetime.date(2026, 1, 31), 1), datetime.date(2026, 2, 28))
        self.assertEqual(canal.sumar_meses(datetime.date(2028, 1, 31), 1), datetime.date(2028, 2, 29))
        self.assertEqual(canal.sumar_meses(datetime.date(2026, 12, 15), 1), datetime.date(2027, 1, 15))

    def test_deber_de_informar_si_hay_decisor_con_nombre_aunque_sea_empresa(self):
        f = ficha(es_persona_fisica=False, decisor={"nombre": "Persona Ficticia", "cargo": "administrador", "url": "", "fuente": "borme"})
        r = decidir(f)
        self.assertTrue(any("art. 14" in a for a in r["avisos_legales"]))


class TestTipoYFranja(unittest.TestCase):
    def test_tipos_por_categoria(self):
        casos = {"amenity=restaurant": "hosteleria", "Dentistas": "clinica", "office=lawyer": "despacho",
                 "shop=car_repair": "taller", "Peluquerías": "comercio", "Fontanero": "oficio",
                 "Tienda online": "online", "": "general", "Cosa rara": "general"}
        for cat, esperado in casos.items():
            self.assertEqual(canal.tipo_de_negocio({"categoria": cat, "nombre": "X"})["id"], esperado, cat)

    def test_oficios_a_domicilio(self):
        for cat in ("Fontanería", "plumbing", "hvac_service", "Climatización", "key_and_locksmith", "Cerrajería",
                    "Electricistas", "Reparación de calderas", "Reformas"):
            self.assertEqual(canal.tipo_de_negocio({"categoria": cat, "nombre": "X"})["id"], "oficio", cat)
        for cat in ("Taller mecánico", "automotive_repair", "auto_body_shop", "tire_dealer_and_repair"):
            self.assertEqual(canal.tipo_de_negocio({"categoria": cat, "nombre": "X"})["id"], "taller", cat)

    def test_tipo_por_nombre_si_la_categoria_no_dice(self):
        self.assertEqual(canal.tipo_de_negocio({"categoria": "", "nombre": "Bar Manolo"})["id"], "hosteleria")

    def test_palabra_corta_no_casa_dentro_de_otra(self):
        self.assertEqual(canal.tipo_de_negocio({"categoria": "barbaridad", "nombre": "Zzz"})["id"], "general")

    def test_franja_incluye_horario_publicado(self):
        r = decidir(ficha(horario="Mo-Fr 09:00-18:00"))
        self.assertIn("Horario publicado: Mo-Fr 09:00-18:00", r["franja_recomendada"])
        self.assertIn("11:00", r["franja_recomendada"])

    def test_despacho_en_cierre_trimestral_avisa(self):
        f = ficha(categoria="gestoria")
        self.assertIn("cierre trimestral", decidir(f, hoy=datetime.date(2026, 4, 10))["franja_recomendada"])
        self.assertNotIn("cierre trimestral", decidir(f, hoy=datetime.date(2026, 11, 22))["franja_recomendada"])


class TestPaises(unittest.TestCase):
    def test_estados_unidos_email_es_recomendable_con_direccion_postal(self):
        f = ficha(pais="US", min_andando=300, email="sales@example.com", telefono="", direccion="1 Main St")
        r = decidir(f)
        self.assertEqual(r["canal"], "email")
        self.assertTrue(any("dirección postal" in a for a in r["avisos_legales"]))
        self.assertFalse(any("art. 14" in a for a in r["avisos_legales"]))

    def test_alemania_email_no_y_llamada_solo_alternativa(self):
        f = ficha(pais="DE", min_andando=300, telefono="+4930123456", telefono_tipo="fijo", email="info@example.de", direccion="")
        r = decidir(f)
        self.assertEqual(r["canal"], "")
        self.assertEqual(alt(r, "email")["nivel"], "bajo_tu_responsabilidad")
        self.assertEqual(alt(r, "llamada")["nivel"], "consulta_antes")

    def test_reino_unido_email_a_empresa_si_a_autonomo_no(self):
        base = dict(pais="UK", min_andando=300, email="info@example.co.uk", direccion="", telefono="")
        r1 = decidir(ficha(es_persona_fisica=False, **base))
        r2 = decidir(ficha(es_persona_fisica=True, **base))
        self.assertEqual(r1["canal"], "email")
        self.assertEqual(r2["canal"], "")
        self.assertEqual(alt(r2, "email")["nivel"], "bajo_tu_responsabilidad")

    def test_francia_email_a_profesionales_con_condiciones(self):
        r = decidir(ficha(pais="FR", min_andando=300, email="contact@example.fr", direccion="", telefono=""))
        self.assertEqual(r["canal"], "email")

    def test_latam_prudente_y_colombia_hereda(self):
        f = ficha(pais="CO", min_andando=300, email="a@example.co", telefono="+576011234567", telefono_tipo="fijo")
        r = decidir(f)
        self.assertEqual(r["canal"], "llamada")
        self.assertEqual(alt(r, "email")["nivel"], "consulta_antes")
        self.assertTrue(any("Ley 2300" in a for a in r["avisos_legales"]))
        self.assertEqual(canal.regla_de_pais("MX")[0], "LATAM")

    def test_pais_desconocido_avisa(self):
        clave, regla = canal.regla_de_pais("ZZ")
        self.assertEqual(clave, "DESCONOCIDO")
        self.assertTrue(any("consulta antes" in a for a in regla["avisos_generales"]))

    def test_nombres_de_pais(self):
        self.assertEqual(canal.regla_de_pais("España")[0], "ES")
        self.assertEqual(canal.regla_de_pais("Reino Unido")[0], "UK")
        self.assertEqual(canal.regla_de_pais("GB")[0], "UK")

    def test_todas_las_reglas_tienen_fecha_de_revision_y_los_seis_canales(self):
        for k in canal.REGLAS_PAIS:
            _, r = canal.regla_de_pais(k)
            self.assertRegex(r["revisado"], r"^\d{4}-\d{2}-\d{2}$", k)
            for c in canal.CANALES:
                self.assertIn(r["niveles"][c]["empresa"], ("si", "cond", "duda", "no"), (k, c))
                self.assertIn(r["niveles"][c]["autonomo"], ("si", "cond", "duda", "no"), (k, c))
        self.assertRegex(canal.FECHA_REVISION_REGLAS, r"^\d{4}-\d{2}-\d{2}$")

    def test_en_espana_email_y_whatsapp_son_no_en_las_dos_columnas(self):
        n = canal.REGLAS_PAIS["ES"]["niveles"]
        for c in ("email", "whatsapp"):
            self.assertEqual((n[c]["empresa"], n[c]["autonomo"]), ("no", "no"))


class TestVecinos(unittest.TestCase):
    def test_cuenta_vecinos_a_menos_de_2_km(self):
        fs = [ficha(id="a", lat=40.000, lon=-3.0), ficha(id="b", lat=40.005, lon=-3.0),
              ficha(id="c", lat=40.010, lon=-3.0), ficha(id="d", lat=40.100, lon=-3.0),
              ficha(id="e", lat=40.0, lon=-3.0, no_contactar=True)]
        c = canal.vecinos_cerca(fs, 2.0)
        self.assertEqual(c[0], 2)    # b y c; e no cuenta (no_contactar)
        self.assertEqual(c[3], 0)    # d está a 11 km
        self.assertNotIn(4, c)

    def test_sin_coordenadas_no_rompe(self):
        self.assertEqual(canal.vecinos_cerca([ficha(lat=None, lon=None)]), {})


class TestFichasReales(unittest.TestCase):
    """Recorte real de OSM (Chamberí) de punta a punta, con la carpeta de trabajo en un directorio temporal."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.viejo = os.environ.get("CAZALEADS_DIR")
        os.environ["CAZALEADS_DIR"] = self.tmp.name
        self.addCleanup(self._restaurar)
        self.fichas = json.loads((DATOS / "fichas_osm_madrid.json").read_text(encoding="utf-8"))

    def _restaurar(self):
        if self.viejo is None:
            os.environ.pop("CAZALEADS_DIR", None)
        else:
            os.environ["CAZALEADS_DIR"] = self.viejo

    def test_canal_fichas_en_bloque(self):
        fs = copy.deepcopy(self.fichas)
        res = canal.canal_fichas(fs, NEGOCIO, [], [], HOY)
        self.assertEqual(res["fichas"], len(fs))
        self.assertEqual(sum(res["por_canal"].values()), len(fs))
        for f in fs:
            self.assertIn(f["canal"], ("visita", "llamada", "carta", "dm", ""))
            self.assertTrue(f["canal_motivo"])
            self.assertIsInstance(f["avisos_legales"], list)
        # ninguna ficha recomienda email ni whatsapp en frío
        self.assertFalse(any(f["canal"] in ("email", "whatsapp") for f in fs))
        # conserva los campos que no conoce
        self.assertEqual([f["nombre"] for f in fs], [f["nombre"] for f in self.fichas])

    def test_cli_guarda_y_json(self):
        comun.guardar_fichas(copy.deepcopy(self.fichas))
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with redirect_stdout(out):
            codigo = canal.main(["--json"])
        self.assertEqual(codigo, 0)
        datos = json.loads(out.getvalue())
        self.assertEqual(datos["resumen"]["fichas"], len(self.fichas))
        guardadas = comun.cargar_fichas()
        self.assertTrue(all(f["canal_motivo"] for f in guardadas))

    def test_cli_sin_fichas_sale_con_2(self):
        import io
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()):
            self.assertEqual(canal.main([]), 2)

    def test_cli_una_ficha_sin_guardar(self):
        comun.guardar_fichas(copy.deepcopy(self.fichas))
        import io
        from contextlib import redirect_stdout
        with redirect_stdout(io.StringIO()):
            self.assertEqual(canal.main(["--id", self.fichas[0]["id"], "--sin-guardar"]), 0)
        self.assertFalse(comun.cargar_fichas()[0].get("canal"))

    def test_reglas_se_imprimen(self):
        import io
        from contextlib import redirect_stdout
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(canal.main(["--reglas"]), 0)
        self.assertIn("revisadas el", out.getvalue())
        self.assertIn("Alemania", out.getvalue())


if __name__ == "__main__":
    unittest.main()
