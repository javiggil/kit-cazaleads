"""Pruebas de scripts/puntuar.py, sin red de Internet.

Usa recortes REALES de fichas hechas con OpenStreetMap (peluquerías y panaderías del centro de Zaragoza,
con distancia ya calculada) y con el BORME de Zaragoza (sociedades recién constituidas, con su señal real),
grabados en tests/datos/puntuar/ (nombres de persona sustituidos). Las señales «de hueco» de la web
(sin_web, sin_https...) se fabrican a mano con el formato exacto que escribe web.py. Cada prueba que toca
disco usa una carpeta temporal en CAZALEADS_DIR.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_puntuar -v
"""
import contextlib
import copy
import csv
import datetime
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import puntuar  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "puntuar"
HOY = datetime.date(2026, 11, 22)
NEGOCIO = {"nombre": "Estudio web local", "pais": "ES", "zona": {"nombre": "Zaragoza", "radio_km": 3},
           "categorias": {"osm": ["shop=hairdresser", "shop=bakery"]},
           "palabras_si": ["peluqueria", "barberia"], "palabras_no": ["franquicia"],
           "senales_que_importan": ["sin_web", "web_antigua", "sin_https"],
           "se_desplaza": True, "max_min_andando": 20,
           "pesos": {"encaje": 30, "senales": 25, "alcanzable": 25, "cercania": 20}, "tope_por_marca": 2}


def cargar(nombre):
    return json.loads((DATOS / nombre).read_text(encoding="utf-8"))


def ficha(**campos):
    f = comun.ficha_nueva(campos.pop("nombre", "Negocio de prueba"))
    f["id"] = campos.pop("id", "cz_prueba0001")
    f.update(campos)
    return f


def sen(nombre, dias=0, valor="", url="https://ejemplo.test/ev", fuente="web", caduca="", **extra):
    fecha = (HOY - datetime.timedelta(days=dias)).isoformat()
    s = {"senal": nombre, "valor": valor, "peso": 5, "evidencia_url": url, "fuente": fuente, "fecha": fecha, "caduca": caduca}
    s.update(extra)
    return s


def punt(f, negocio=None, **ctx):
    c = {"negocio": NEGOCIO if negocio is None else negocio, "hoy": HOY}
    c.update(ctx)
    return puntuar.puntuar_ficha(f, c)


@contextlib.contextmanager
def carpeta():
    """CAZALEADS_DIR temporal; restaura el entorno."""
    antes = os.environ.get("CAZALEADS_DIR")
    with tempfile.TemporaryDirectory() as d:
        os.environ["CAZALEADS_DIR"] = d
        try:
            yield pathlib.Path(d)
        finally:
            if antes is None:
                os.environ.pop("CAZALEADS_DIR", None)
            else:
                os.environ["CAZALEADS_DIR"] = antes


def ejecutar(*argv):
    """Lanza puntuar.main y devuelve (código, salida)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            cod = puntuar.main(list(argv))
        except SystemExit as e:
            cod = e.code
    return cod, out.getvalue()


class TestSenales(unittest.TestCase):
    def test_nombre_base_quita_dias_y_aplica_alias(self):
        self.assertEqual(puntuar.nombre_base("constituida_hace_24_dias"), "constitucion_reciente")
        self.assertEqual(puntuar.nombre_base("cambio_administrador_hace_9_dias"), "cambio_administrador")
        self.assertEqual(puntuar.nombre_base("sin_web"), "sin_web")

    def test_decaimiento_con_borme_real(self):
        """La señal de BORME de 9 puntos baja con los días: reciente, a media vida y casi caducada."""
        por_nombre = {f["nombre"].split()[0]: f for f in cargar("fichas_borme_zaragoza.json")}
        t = puntuar.TABLA_SENALES
        e_nueva = puntuar.evaluar_senal(por_nombre["VITALNANO"]["senales"][0], t, HOY)       # hace 9 días
        e_media = puntuar.evaluar_senal(por_nombre["TRAINING"]["senales"][0], t, HOY)        # hace 46 días
        e_vieja = puntuar.evaluar_senal(por_nombre["INDIE"]["senales"][0], t, HOY)           # hace 58 días
        self.assertEqual(e_nueva["factor"], 1.0)
        self.assertTrue(e_nueva["fuerte"])
        self.assertLess(e_media["eff"], e_nueva["eff"])
        self.assertLess(e_vieja["eff"], e_media["eff"])
        self.assertFalse(e_media["fuerte"])
        self.assertEqual(e_nueva["base"], "constitucion_reciente")
        self.assertTrue(e_nueva["verificada"])

    def test_senal_caducada_no_cuenta(self):
        e = puntuar.evaluar_senal(sen("subvencion_concedida", dias=10, fuente="bdns", caduca="2026-11-01"), puntuar.TABLA_SENALES, HOY)
        self.assertTrue(e["caducada"])
        self.assertEqual(e["eff"], 0)

    def test_sin_evidencia_vale_la_mitad_y_no_hay_frase(self):
        f = ficha(senales=[sen("sin_web", url="", fuente="web", valor="la web que consta es un perfil de instagram.com")])
        e = puntuar.evaluar_senal(f["senales"][0], puntuar.TABLA_SENALES, HOY)
        self.assertFalse(e["verificada"])
        self.assertEqual(e["eff"], 4.0)
        self.assertEqual(punt(f)["apertura"], "")

    def test_dos_fuertes_recientes_ganan_a_cinco_debiles(self):
        fuertes = [puntuar.evaluar_senal(s, puntuar.TABLA_SENALES, HOY, None)
                   for s in (sen("constituida_hace_5_dias", 5, fuente="borme"), sen("sin_web"))]
        debiles = [puntuar.evaluar_senal(s, puntuar.TABLA_SENALES, HOY, None)
                   for s in (sen("sin_pixel"), sen("web_antigua"), sen("correo_gratuito"), sen("pocas_resenas", valor="3"),
                             sen("cms_antiguo"))]
        v_fuertes, n = puntuar.combinar_senales(fuertes)
        v_debiles, m = puntuar.combinar_senales(debiles)
        self.assertEqual(n, 2)
        self.assertEqual(m, 0)
        self.assertGreater(v_fuertes, v_debiles)
        self.assertGreater(v_debiles, 0.4)          # cinco débiles valen algo, pero no ganan

    def test_senales_que_importan_pesan_mas(self):
        f = ficha(senales=[sen("sin_https", valor="el certificado caducó")])
        con = punt(f)["puntuacion_desglose"]["senales"]
        sin = punt(f, negocio=dict(NEGOCIO, senales_que_importan=["web_antigua"]))["puntuacion_desglose"]["senales"]
        self.assertGreater(con, sin)

    def test_senal_desconocida_usa_su_peso_con_tope(self):
        e = puntuar.evaluar_senal({"senal": "algo_nuevo", "peso": 99, "evidencia_url": "u", "fuente": "x", "fecha": "2026-11-20"},
                                  puntuar.TABLA_SENALES, HOY)
        self.assertEqual(e["peso"], 10)
        self.assertIsNone(e["frase"])

    def test_tabla_editable_desde_disco(self):
        with carpeta() as d:
            (d / "pesos_senales.json").write_text(json.dumps({"sin_web": {"peso": 2}, "mi_senal": {"peso": 7, "etiqueta": "mi señal"}}))
            t = puntuar.cargar_tabla_senales()
        self.assertEqual(t["sin_web"]["peso"], 2)
        self.assertEqual(t["sin_web"]["frase"], puntuar.TABLA_SENALES["sin_web"]["frase"])
        self.assertEqual(t["mi_senal"]["peso"], 7)
        self.assertEqual(puntuar.TABLA_SENALES["sin_web"]["peso"], 8)        # la tabla del código no se toca


class TestApertura(unittest.TestCase):
    def test_borme_real_dice_habeis_constituido_no_acabais(self):
        f = [x for x in cargar("fichas_borme_zaragoza.json") if x["nombre"].startswith("VITALNANO")][0]
        r = punt(f)
        self.assertIn("Vi que habéis constituido VITALNANO SOCIEDAD LIMITADA", r["apertura"])
        self.assertNotIn("acabáis", r["apertura"])
        self.assertEqual(r["apertura_senal"], "constitucion_reciente")
        self.assertTrue(r["apertura_evidencia"].startswith("https://www.boe.es/"))

    def test_la_frase_es_de_la_mejor_senal_verificada(self):
        f = ficha(razon_social="Panadería Test SL",
                  senales=[sen("sin_pixel", valor="no hay píxel"), sen("sin_https", valor="certificado caducado", url=""),
                           sen("web_caida", dias=1, valor="no responde en dos comprobaciones")])
        r = punt(f)
        self.assertEqual(r["apertura_senal"], "web_caida")
        self.assertIn("da error", r["apertura"])

    def test_sin_dato_para_rellenar_pasa_a_la_siguiente(self):
        # reseñas sin responder pide un número; el valor no lo trae -> cae a sin_pixel
        f = ficha(senales=[sen("resenas_sin_responder", dias=2, valor="varias"), sen("sin_pixel", valor="sin medición")])
        r = punt(f)
        self.assertEqual(r["apertura_senal"], "sin_pixel")
        f2 = ficha(senales=[sen("resenas_sin_responder", dias=2, valor="7 reseñas sin respuesta")])
        self.assertIn("7 reseñas", punt(f2)["apertura"])

    def test_sin_senales_no_hay_apertura(self):
        r = punt(ficha())
        self.assertEqual(r["apertura"], "")
        self.assertEqual(r["apertura_senal"], "")
        self.assertIn("No hay ninguna señal", " ".join(r["razones"]))

    def test_alerta_no_da_frase_y_limita(self):
        f = ficha(telefono="+34976000000", telefono_tipo="fijo", distancia_km=0.2, min_andando=3, categoria="Peluquerías",
                  senales=[sen("disolucion_hace_3_dias", 3, fuente="borme"), sen("sin_web", valor="sin web")])
        r = punt(f)
        self.assertLessEqual(r["puntuacion"], puntuar.TOPE_ALERTA)
        self.assertTrue(any("disolución" in x for x in r["razones"]))


class TestEncaje(unittest.TestCase):
    def test_categoria_por_etiqueta_de_la_taxonomia_de_osm(self):
        """Las fichas traen «Peluquerías», no «shop=hairdresser»: el puente sale de fuentes/osm.py."""
        pel = [f for f in cargar("fichas_osm_zaragoza.json") if f["categoria"] == "Peluquerías"][0]
        v, razones, _ = puntuar.calcular_encaje(pel, NEGOCIO)
        self.assertGreaterEqual(v, 0.7)
        self.assertTrue(any("Peluquerías" in t for t, _ in razones))

    def test_categoria_que_no_es_la_buscada(self):
        f = ficha(categoria="Restaurantes", nombre="Casa Pepe")
        v, razones, _ = puntuar.calcular_encaje(f, NEGOCIO)
        self.assertLess(v, 0.3)
        self.assertTrue(any("no coincide" in t for t, _ in razones))

    def test_palabras_si_suben_y_palabras_no_bajan(self):
        base = puntuar.calcular_encaje(ficha(nombre="Salón Mari", categoria="Peluquerías"), NEGOCIO)[0]
        si = puntuar.calcular_encaje(ficha(nombre="Peluquería y barbería Mari", categoria="Peluquerías"), NEGOCIO)[0]
        no, razones, _ = puntuar.calcular_encaje(ficha(nombre="Franquicia Mari", categoria="Peluquerías"), NEGOCIO)
        self.assertGreater(si, base)
        self.assertLess(no, base)
        self.assertTrue(any("«franquicia»" in t and "descartas" in t for t, _ in razones))

    def test_sin_categorias_en_negocio_es_neutro(self):
        v, razones, _ = puntuar.calcular_encaje(ficha(categoria="Lo que sea"), {})
        self.assertAlmostEqual(v, 0.7 * puntuar.CAT_NEUTRA, places=3)
        self.assertEqual(razones, [])

    def test_local_vacio_no_es_negocio(self):
        v, razones, _ = puntuar.calcular_encaje(ficha(categoria="shop=vacant", nombre=""), {})
        self.assertLess(v, 0.2)
        self.assertTrue(any("vacío" in t for t, _ in razones))

    def test_parecido_suma_al_encaje(self):
        a = puntuar.calcular_encaje(ficha(categoria="Peluquerías"), NEGOCIO)[0]
        b = puntuar.calcular_encaje(ficha(categoria="Peluquerías", parecido=90), NEGOCIO)[0]
        self.assertGreater(b, a)


class TestAlcanzableYCercania(unittest.TestCase):
    def test_telefono_movil_gana_a_fijo_y_a_nada(self):
        movil = puntuar.calcular_alcanzable(ficha(telefono="+34600000000", telefono_tipo="movil"))[0]
        fijo = puntuar.calcular_alcanzable(ficha(telefono="+34976000000", telefono_tipo="fijo"))[0]
        nada = puntuar.calcular_alcanzable(ficha())[0]
        solo_dir = puntuar.calcular_alcanzable(ficha(direccion="Calle Mayor 1"))[0]
        self.assertGreater(movil, fijo)
        self.assertGreater(fijo, solo_dir)
        self.assertGreater(solo_dir, nada)

    def test_telefono_especial_no_sirve(self):
        v, razones = puntuar.calcular_alcanzable(ficha(telefono="+34901000000", telefono_tipo="especial"))
        self.assertEqual(v, 0.0)
        self.assertTrue(any("tarifa especial" in t for t, _ in razones))

    def test_decisor_y_confianza_suben(self):
        base = ficha(telefono="+34976000000", telefono_tipo="fijo")
        con = copy.deepcopy(base)
        con["decisor"] = {"nombre": "Persona Ficticia", "cargo": "Gerente", "url": "", "fuente": "web"}
        con["confianza"] = {"existencia": 0.95, "telefono": 0.9, "email": 0.0, "web": 0.0}
        self.assertGreater(puntuar.calcular_alcanzable(con)[0], puntuar.calcular_alcanzable(base)[0])
        self.assertTrue(any("quién decide" in t for t, _ in puntuar.calcular_alcanzable(con)[1]))

    def test_autonomo_cuenta_como_decisor(self):
        a = puntuar.calcular_alcanzable(ficha(es_persona_fisica=True, telefono="+34600000000", telefono_tipo="movil"))
        b = puntuar.calcular_alcanzable(ficha(es_persona_fisica=None, telefono="+34600000000", telefono_tipo="movil"))
        self.assertGreater(a[0], b[0])

    def test_cercania_real_osm(self):
        fs = cargar("fichas_osm_zaragoza.json")
        cerca = min(fs, key=lambda f: f["min_andando"])
        lejos = max(fs, key=lambda f: f["min_andando"])
        vc, rc, _ = puntuar.calcular_cercania(cerca, NEGOCIO)
        vl, rl, _ = puntuar.calcular_cercania(lejos, NEGOCIO)
        self.assertGreater(vc, vl)
        self.assertIn("min andando", rc[0])
        self.assertGreaterEqual(vl, puntuar.CERC_ANDANDO_MIN)

    def test_cercania_lejos_decae_con_los_km(self):
        v1 = puntuar.calcular_cercania(ficha(distancia_km=2.0, min_andando=40), NEGOCIO)[0]
        v2 = puntuar.calcular_cercania(ficha(distancia_km=5.0, min_andando=90), NEGOCIO)[0]
        v3 = puntuar.calcular_cercania(ficha(distancia_km=30.0, min_andando=500), NEGOCIO)[0]
        self.assertGreater(v1, v2)
        self.assertGreater(v2, v3)
        self.assertEqual(v3, 0.0)

    def test_sin_distancia_es_neutra_y_lo_dice(self):
        v, razon, conocida = puntuar.calcular_cercania(ficha(), NEGOCIO)
        self.assertEqual(v, puntuar.CERC_NEUTRA)
        self.assertFalse(conocida)
        self.assertIn("cz geo", razon[0])

    def test_si_no_se_desplaza_la_cercania_es_neutra(self):
        v, razon, _ = puntuar.calcular_cercania(ficha(distancia_km=0.1, min_andando=1), dict(NEGOCIO, se_desplaza=False))
        self.assertEqual(v, puntuar.CERC_NEUTRA)
        self.assertIsNone(razon)


class TestPuntuacion(unittest.TestCase):
    def test_rango_y_explicacion_con_fichas_reales(self):
        for f in cargar("fichas_osm_zaragoza.json") + cargar("fichas_borme_zaragoza.json"):
            r = punt(f)
            self.assertTrue(0 <= r["puntuacion"] <= 100, f["nombre"])
            self.assertIsInstance(r["puntuacion"], int)
            self.assertTrue(r["razones"], f["nombre"])
            for t in r["razones"]:
                self.assertLess(len(t.split()), 30, t)
            self.assertAlmostEqual(sum(r["puntuacion_desglose"].values()), r["puntuacion"], delta=1.5)

    def test_no_modifica_la_ficha(self):
        f = cargar("fichas_borme_zaragoza.json")[0]
        antes = copy.deepcopy(f)
        punt(f)
        self.assertEqual(f, antes)

    def test_ficha_vacia_no_rompe(self):
        r = punt({})
        self.assertTrue(0 <= r["puntuacion"] <= 100)
        r2 = punt({"senales": [None, "x", {"senal": ""}], "decisor": "mal", "confianza": None})
        self.assertTrue(0 <= r2["puntuacion"] <= 100)

    def test_razones_llevan_el_hecho_concreto(self):
        f = ficha(nombre="Peluquería Ana", categoria="Peluquerías", distancia_km=0.4, min_andando=5,
                  telefono="+34600000000", telefono_tipo="movil",
                  senales=[sen("sin_web", valor="la web que consta es un perfil de instagram.com")])
        t = " | ".join(punt(f)["razones"])
        self.assertIn("perfil de instagram.com", t)
        self.assertIn("5 min andando", t)
        self.assertIn("teléfono móvil", t)
        self.assertIn("Peluquerías", t)

    def test_mejor_ficha_completa_supera_a_la_vacia(self):
        buena = ficha(nombre="Peluquería Ana", categoria="Peluquerías", distancia_km=0.4, min_andando=5,
                      telefono="+34600000000", telefono_tipo="movil", confianza={"existencia": 0.9, "telefono": 0.9, "email": 0, "web": 0},
                      senales=[sen("sin_web", valor="sin web"), sen("sin_https", valor="caducado")])
        mala = ficha(nombre="Casa Pepe", categoria="Restaurantes", distancia_km=9.0, min_andando=120)
        self.assertGreater(punt(buena)["puntuacion"], 70)
        self.assertLess(punt(mala)["puntuacion"], 30)
        self.assertGreater(punt(buena)["puntuacion"], punt(mala)["puntuacion"])

    def test_pesos_de_negocio_cambian_el_resultado(self):
        f = ficha(categoria="Peluquerías", distancia_km=0.2, min_andando=3)
        todo_cercania = dict(NEGOCIO, pesos={"encaje": 0, "senales": 0, "alcanzable": 0, "cercania": 100})
        todo_senales = dict(NEGOCIO, pesos={"encaje": 0, "senales": 100, "alcanzable": 0, "cercania": 0})
        self.assertGreater(punt(f, todo_cercania)["puntuacion"], 90)
        self.assertEqual(punt(f, todo_senales)["puntuacion"], 0)

    def test_pesos_que_no_suman_100_se_normalizan(self):
        f = ficha(categoria="Peluquerías", distancia_km=0.2, min_andando=3)
        a = punt(f, dict(NEGOCIO, pesos={"encaje": 30, "senales": 25, "alcanzable": 25, "cercania": 20}))["puntuacion"]
        b = punt(f, dict(NEGOCIO, pesos={"encaje": 3, "senales": 2.5, "alcanzable": 2.5, "cercania": 2}))["puntuacion"]
        self.assertEqual(a, b)

    def test_no_contactar_es_cero_y_dice_por_que(self):
        r = punt(ficha(no_contactar=True, no_contactar_motivo="pidió que no le escribieran", categoria="Peluquerías"))
        self.assertEqual(r["puntuacion"], 0)
        self.assertIn("pidió que no le escribieran", r["razones"][0])
        self.assertEqual(r["apertura"], "")

    def test_cierre_y_caducada_topan(self):
        f = ficha(categoria="Peluquerías", distancia_km=0.2, min_andando=3, telefono="+34600000000", telefono_tipo="movil",
                  senales=[sen("sin_web"), sen("sin_https")])
        self.assertGreater(punt(f)["puntuacion"], 60)
        f["estado_ficha"] = "posible_cierre"
        r = punt(f)
        self.assertLessEqual(r["puntuacion"], puntuar.TOPE_CIERRE)
        self.assertIn("Puede haber cerrado", r["razones"][0])
        f["estado_ficha"] = "caducada"
        self.assertLessEqual(punt(f)["puntuacion"], puntuar.TOPE_CADUCADA)


class TestTopePorMarca(unittest.TestCase):
    def test_tres_panishop_reales_solo_dos_se_quedan(self):
        fs = [f for f in cargar("fichas_osm_zaragoza.json") if f["nombre"] == "Panishop"]
        self.assertEqual(len(fs), 3)
        puntuar.puntuar_fichas(fs, dict(NEGOCIO, tope_por_marca=2), hoy=HOY)
        fuera = [f for f in fs if f["fuera_por_tope"]]
        self.assertEqual(len(fuera), 1)
        self.assertLessEqual(fuera[0]["puntuacion"], puntuar.TOPE_MARCA_PUNTOS)
        self.assertIn("tope 2", fuera[0]["razones"][0])
        mejores = [f for f in fs if not f["fuera_por_tope"]]
        self.assertGreaterEqual(min(f["puntuacion"] for f in mejores), fuera[0]["puntuacion"])

    def test_por_dominio_y_por_marca_de_fusionar(self):
        a = ficha(id="cz_a", nombre="Uno", dominio="cadena.test", categoria="Peluquerías", distancia_km=0.1, min_andando=2)
        b = ficha(id="cz_b", nombre="Dos", dominio="cadena.test", categoria="Peluquerías", distancia_km=1.0, min_andando=15)
        c = ficha(id="cz_c", nombre="Tres", marca="Mi Cadena", categoria="Peluquerías", distancia_km=0.3, min_andando=4)
        d = ficha(id="cz_d", nombre="Cuatro", marca="Mi Cadena", categoria="Peluquerías", distancia_km=0.5, min_andando=6)
        e = ficha(id="cz_e", nombre="Suelto", categoria="Peluquerías", distancia_km=0.5, min_andando=6)
        fs = [a, b, c, d, e]
        puntuar.puntuar_fichas(fs, dict(NEGOCIO, tope_por_marca=1), hoy=HOY)
        self.assertFalse(a["fuera_por_tope"])
        self.assertTrue(b["fuera_por_tope"])
        self.assertFalse(c["fuera_por_tope"])
        self.assertTrue(d["fuera_por_tope"])
        self.assertFalse(e["fuera_por_tope"])

    def test_sin_tope_nadie_se_rebaja(self):
        fs = [f for f in cargar("fichas_osm_zaragoza.json") if f["nombre"] == "Panishop"]
        puntuar.puntuar_fichas(fs, dict(NEGOCIO, tope_por_marca=0), hoy=HOY)
        self.assertFalse(any(f["fuera_por_tope"] for f in fs))

    def test_resumen(self):
        fs = cargar("fichas_osm_zaragoza.json") + cargar("fichas_borme_zaragoza.json")
        res = puntuar.puntuar_fichas(fs, NEGOCIO, hoy=HOY)
        self.assertEqual(res["fichas"], len(fs))
        self.assertEqual(sum(res["distribucion"].values()), len(fs))
        self.assertEqual(res["con_apertura"], 6)          # las 6 de BORME


def fila_pl(f, estado):
    return {"id": f["id"], "estado": estado}


class TestAprendizaje(unittest.TestCase):
    def fichas(self):
        out = []
        for i in range(6):
            f = ficha(id="cz_l%d" % i, fuentes=["osm"] if i < 4 else ["directorios"],
                      senales=[sen("sin_web")] if i < 4 else [sen("sin_pixel")])
            out.append(f)
        return out

    def test_menos_de_tres_valoraciones_no_ajusta(self):
        fs = self.fichas()
        ap = puntuar.calcular_aprendizaje(fs, [fila_pl(fs[0], "GANADO"), fila_pl(fs[1], "PERDIDO")])
        self.assertEqual(ap["valoraciones"], 2)
        self.assertEqual(ap["fuentes"], {})
        self.assertEqual(ap["senales"], {})

    def test_ajusta_por_fuente_y_senal(self):
        fs = self.fichas()
        pl = [fila_pl(fs[0], "GANADO"), fila_pl(fs[1], "RESPONDIO"), fila_pl(fs[2], "CITA"),
              fila_pl(fs[4], "PERDIDO"), fila_pl(fs[5], "PERDIDO"), fila_pl(fs[3], "NUEVO")]
        ap = puntuar.calcular_aprendizaje(fs, pl)
        self.assertEqual((ap["positivas"], ap["negativas"]), (3, 2))        # NUEVO no cuenta
        self.assertEqual(ap["fuentes"]["osm"], puntuar.DELTA_FUENTE_SI)
        self.assertEqual(ap["fuentes"]["directorios"], puntuar.DELTA_FUENTE_NO)
        self.assertEqual(ap["senales"]["sin_web"], puntuar.DELTA_SENAL_SI)
        self.assertEqual(ap["senales"]["sin_pixel"], puntuar.DELTA_SENAL_NO)

    def test_el_ajuste_mueve_la_puntuacion_y_lo_explica(self):
        f = ficha(fuentes=["osm"], senales=[sen("sin_web")], categoria="Peluquerías")
        ap = dict(puntuar._aprendizaje_vacio(), fuentes={"osm": 0.03}, senales={"sin_web": 0.04})
        base = punt(f)
        con = punt(f, aprendizaje=ap)
        self.assertEqual(con["puntuacion_desglose"]["aprendizaje"], 7.0)
        self.assertGreater(con["puntuacion"], base["puntuacion"])
        self.assertTrue(any(t.startswith("+7 puntos") and "osm" in t and "sin_web" in t for t in con["razones"]))

    def test_el_ajuste_esta_acotado_a_mas_menos_15(self):
        f = ficha(fuentes=["a", "b"], senales=[sen(n) for n in ("sin_web", "sin_https", "sin_pixel", "web_antigua", "correo_gratuito")])
        ap = dict(puntuar._aprendizaje_vacio(), fuentes={"a": 0.03, "b": 0.03},
                  senales={n: 0.04 for n in ("sin_web", "sin_https", "sin_pixel", "web_antigua", "correo_gratuito")})
        self.assertEqual(puntuar.ajuste_aprendizaje(f, ap)[0], 15.0)
        ap2 = dict(puntuar._aprendizaje_vacio(), senales={n: -0.05 for n in ("sin_web", "sin_https", "sin_pixel", "web_antigua", "correo_gratuito")})
        self.assertEqual(puntuar.ajuste_aprendizaje(f, ap2)[0], -15.0)

    def test_manual_cuenta_y_no_se_pisa(self):
        fs = self.fichas()
        previo = puntuar._aprendizaje_vacio()
        previo["manual"] = {"fuentes": {"osm": -0.05}, "senales": {}}
        ap = puntuar.calcular_aprendizaje(fs, [fila_pl(fs[0], "GANADO")], previo)
        self.assertEqual(ap["manual"]["fuentes"], {"osm": -0.05})
        f = ficha(fuentes=["osm"])
        self.assertEqual(puntuar.ajuste_aprendizaje(f, ap)[0], -5.0)

    def test_desactivado_no_ajusta(self):
        ap = dict(puntuar._aprendizaje_vacio(), activo=False, fuentes={"osm": 0.03})
        self.assertEqual(puntuar.ajuste_aprendizaje(ficha(fuentes=["osm"]), ap)[0], 0.0)

    def test_revertir_vuelve_a_la_version_anterior(self):
        fs = self.fichas()
        v1 = puntuar.calcular_aprendizaje(fs, [fila_pl(fs[0], "GANADO"), fila_pl(fs[1], "GANADO"), fila_pl(fs[2], "GANADO")])
        v2 = puntuar.calcular_aprendizaje(fs, [fila_pl(fs[0], "PERDIDO"), fila_pl(fs[1], "PERDIDO"), fila_pl(fs[2], "PERDIDO")], v1)
        self.assertEqual(v1["fuentes"]["osm"], 0.03)
        self.assertEqual(v2["fuentes"]["osm"], -0.05)
        vuelta = puntuar.revertir_aprendizaje(v2)
        self.assertEqual(vuelta["fuentes"], v1["fuentes"])
        self.assertEqual(vuelta["senales"], v1["senales"])
        self.assertIsNone(puntuar.revertir_aprendizaje(puntuar._aprendizaje_vacio()))

    def test_historial_acotado(self):
        fs = self.fichas()
        ap = puntuar._aprendizaje_vacio()
        for _ in range(9):
            ap = puntuar.calcular_aprendizaje(fs, [fila_pl(fs[0], "GANADO")], ap)
        self.assertEqual(len(ap["historial"]), puntuar.MAX_HISTORIAL)

    def test_cli_aprender_revertir_y_reiniciar(self):
        with carpeta() as d:
            fs = self.fichas()
            for f in fs:
                f["categoria"] = "Peluquerías"
            comun.guardar_fichas(fs)
            (d / "negocio.md").write_text("```json\n" + json.dumps(NEGOCIO) + "\n```\n", encoding="utf-8")
            comun.escribir_csv(d / "pipeline.csv", [fila_pl(fs[0], "GANADO"), fila_pl(fs[1], "RESPONDIO"), fila_pl(fs[2], "GANADO")], ["id", "estado"])
            cod, salida = ejecutar("puntuar", "--aprender", "--sin-guardar")
            self.assertEqual(cod, 0)
            self.assertIn("Aprendido de 3 resultados", salida)
            ap = json.loads((d / "aprendizaje.json").read_text(encoding="utf-8"))
            self.assertEqual(ap["fuentes"]["osm"], 0.03)
            cod, salida = ejecutar("puntuar", "--revertir-aprendizaje")
            self.assertEqual(cod, 0)
            self.assertEqual(json.loads((d / "aprendizaje.json").read_text(encoding="utf-8"))["fuentes"], {})
            cod, _ = ejecutar("puntuar", "--revertir-aprendizaje")       # ya no hay más versiones anteriores
            self.assertEqual(cod, 2)
            ejecutar("puntuar", "--aprender", "--sin-guardar")
            cod, salida = ejecutar("puntuar", "--reiniciar-aprendizaje")
            self.assertEqual(cod, 0)
            self.assertEqual(json.loads((d / "aprendizaje.json").read_text(encoding="utf-8"))["fuentes"], {})
            cod, _ = ejecutar("puntuar", "--revertir-aprendizaje")       # reiniciar también se puede deshacer
            self.assertEqual(cod, 0)
            self.assertEqual(json.loads((d / "aprendizaje.json").read_text(encoding="utf-8"))["fuentes"]["osm"], 0.03)

    def test_pocos_resultados_avisa(self):
        with carpeta() as d:
            fs = self.fichas()
            comun.guardar_fichas(fs)
            comun.escribir_csv(d / "pipeline.csv", [fila_pl(fs[0], "GANADO")], ["id", "estado"])
            cod, salida = ejecutar("puntuar", "--aprender", "--sin-guardar")
            self.assertEqual(cod, 0)
            self.assertIn("todavía no ajusto nada", salida)

    def test_aprendizaje_corrupto_se_ignora(self):
        with carpeta() as d:
            (d / "aprendizaje.json").write_text("{esto no es json", encoding="utf-8")
            ap = puntuar.cargar_aprendizaje()
            self.assertEqual(ap["fuentes"], {})
            self.assertTrue(ap["activo"])


class TestParecidos(unittest.TestCase):
    def setUp(self):
        self.fichas = cargar("fichas_osm_zaragoza.json")
        self.por = {}
        for f in self.fichas:
            self.por.setdefault(f["nombre"], f)

    def perfil(self):
        filas = [{"Nombre": "Palace Peluquería", "Ciudad": "Zaragoza", "Sector": "peluquería"},
                 {"Nombre": "Alafa", "Ciudad": "Zaragoza"}]
        return puntuar.perfil_desde_clientes(filas, self.fichas)

    def test_perfil_enlaza_con_fichas_y_hereda(self):
        p = self.perfil()
        self.assertEqual(p["n"], 2)
        ids = {s["id"] for s in p["semillas"]}
        self.assertEqual(ids, {self.por["Palace Peluquería"]["id"], self.por["Alafa"]["id"]})
        self.assertTrue(all(s["lat"] is not None for s in p["semillas"]))       # heredado de la ficha
        self.assertEqual(sum(p["categorias"].values()), 2)
        self.assertEqual(p["prop"]["tiene_web"], 0.0)

    def test_parecido_mayor_en_misma_categoria_y_cerca(self):
        p = self.perfil()
        pel = puntuar.parecido(self.por["Figaro"], p)
        pan = puntuar.parecido(self.por["Bakery&Cakes"], p)
        self.assertGreater(pel[0], pan[0])
        self.assertGreater(pel[0], 80)
        self.assertTrue(any("categoría" in t for t in pel[1]))
        self.assertTrue(0 <= pan[0] <= 100)

    def test_desglose_suma_el_total(self):
        p = self.perfil()
        total, razones, desglose = puntuar.parecido(self.por["Josgel"], p)
        self.assertAlmostEqual(sum(desglose.values()), total, delta=1.0)
        self.assertLessEqual(len(razones), 4)

    def test_lo_que_ninguna_semilla_aporta_se_quita_y_reescala(self):
        # semillas solo con nombre, web y categoría: sin zona, sin tamaño, sin marca...
        p = puntuar.perfil_desde_clientes([{"nombre": "Cliente A", "web": "https://clientea.test", "categoria": "dentista"}], [])
        cand = ficha(nombre="Otra clínica", categoria="Dentistas", dominio="otra.test", web="https://otra.test")
        total, _, desglose = puntuar.parecido(cand, p)
        self.assertNotIn("zona", desglose)
        self.assertNotIn("tamano", desglose)
        self.assertNotIn("marca", desglose)
        self.assertEqual(set(desglose), {"categoria", "web"})
        self.assertEqual(total, 100)          # misma categoría y también tiene web
        sin_web = puntuar.parecido(ficha(nombre="X", categoria="Dentistas"), p)[0]
        self.assertEqual(sin_web, 75)         # 30 de 40 puntos comparables

    def test_zona_por_municipio_si_no_hay_coordenadas(self):
        p = puntuar.perfil_desde_clientes([{"nombre": "Cliente A", "ciudad": "Zaragoza", "categoria": "dentista"}], [])
        a = puntuar.parecido(ficha(categoria="Dentistas", municipio="Zaragoza"), p)
        b = puntuar.parecido(ficha(categoria="Dentistas", municipio="Huesca"), p)
        self.assertGreater(a[0], b[0])
        self.assertIn("mismo municipio", " ".join(a[1]))

    def test_sin_perfil(self):
        self.assertEqual(puntuar.parecido(ficha(), {})[0], 0)
        self.assertEqual(puntuar.perfil_desde_clientes([], [])["n"], 0)
        self.assertEqual(puntuar.perfil_desde_clientes([{"otra": "cosa"}], [])["n"], 0)

    def test_semillas_quedan_sin_parecido(self):
        fs = copy.deepcopy(self.fichas)
        res = puntuar.parecidos_fichas(fs, self.perfil())
        self.assertEqual(res["semillas"], 2)
        sem = [f for f in fs if f["nombre"] in ("Alafa", "Palace Peluquería")]
        self.assertTrue(all(f["parecido"] is None for f in sem))
        self.assertIn("Es uno de tus clientes.", sem[0]["parecido_razones"])
        self.assertTrue(all(0 <= f["parecido"] <= 100 for f in fs if f["parecido"] is not None))

    def test_cli_parecidos_con_csv(self):
        with carpeta() as d:
            con_extra = copy.deepcopy(self.fichas)
            for f in con_extra:
                f["campo_ajeno"] = "se conserva"
            comun.guardar_fichas(con_extra)
            with open(d / "mejores.csv", "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["nombre", "ciudad", "categoria"])
                w.writerow(["Palace Peluquería", "Zaragoza", "peluquería"])
            cod, salida = ejecutar("parecidos", "--clientes", str(d / "mejores.csv"), "--top", "3")
            self.assertEqual(cod, 0)
            self.assertIn("Perfil de 1 clientes", salida)
            guardadas = comun.cargar_fichas()
            self.assertTrue(any(f.get("parecido") for f in guardadas))
            self.assertTrue((d / "perfil_clientes.json").exists())
            self.assertTrue(all(f["campo_ajeno"] == "se conserva" for f in guardadas))   # lo que no conoce se conserva
            # y puntuar lo usa en el encaje
            cod, salida = ejecutar("puntuar", "--sin-guardar", "--json", "--top", "50")
            self.assertEqual(cod, 0)
            res = json.loads(salida)
            self.assertTrue(any("tus mejores clientes" in " ".join(x["razones"]) for x in res["fichas"]))

    def test_cli_codigos_de_salida(self):
        with carpeta() as d:
            self.assertEqual(ejecutar("parecidos", "--clientes", str(d / "no.csv"))[0], 2)   # sin fichas
            self.assertEqual(ejecutar("puntuar")[0], 2)
            comun.guardar_fichas(copy.deepcopy(self.fichas))
            self.assertEqual(ejecutar("parecidos", "--clientes", str(d / "no_existe.csv"))[0], 1)
            self.assertEqual(ejecutar("parecidos")[0], 1)                                    # sin clientes ni GANADO
            self.assertEqual(ejecutar("puntuar", "--id", "cz_noexiste")[0], 2)
            self.assertEqual(ejecutar("puntuar", "--top", "abc")[0], 1)

    def test_sin_csv_usa_los_ganado(self):
        with carpeta() as d:
            fs = copy.deepcopy(self.fichas)
            comun.guardar_fichas(fs)
            comun.escribir_csv(d / "pipeline.csv", [{"id": self.por["Figaro"]["id"], "estado": "GANADO"}], ["id", "estado"])
            cod, salida = ejecutar("parecidos", "--json")
            self.assertEqual(cod, 0)
            self.assertEqual(json.loads(salida)["resumen"]["semillas"], 1)


class TestCLIPuntuar(unittest.TestCase):
    def test_puntuar_guarda_y_conserva_campos(self):
        with carpeta() as d:
            fs = cargar("fichas_osm_zaragoza.json") + cargar("fichas_borme_zaragoza.json")
            for f in fs:
                f["campo_ajeno"] = "se conserva"
            comun.guardar_fichas(fs)
            (d / "negocio.md").write_text("Texto libre\n```json\n" + json.dumps(NEGOCIO) + "\n```\n", encoding="utf-8")
            cod, salida = ejecutar("puntuar", "--top", "3")
            self.assertEqual(cod, 0)
            self.assertIn("Puntuadas 20 fichas", salida)
            guardadas = comun.cargar_fichas()
            self.assertTrue(all(isinstance(f["puntuacion"], int) and f["razones"] for f in guardadas))
            self.assertTrue(all(f["campo_ajeno"] == "se conserva" for f in guardadas))
            self.assertTrue(any(f.get("apertura") for f in guardadas))
            self.assertTrue((d / "intentos.jsonl").exists())

    def test_sin_guardar_no_escribe(self):
        with carpeta() as d:
            comun.guardar_fichas(cargar("fichas_osm_zaragoza.json"))
            antes = (d / "fichas.jsonl").read_text(encoding="utf-8")
            cod, _ = ejecutar("puntuar", "--sin-guardar")
            self.assertEqual(cod, 0)
            self.assertEqual((d / "fichas.jsonl").read_text(encoding="utf-8"), antes)

    def test_json_de_una_ficha_y_reglas(self):
        with carpeta():
            fs = cargar("fichas_borme_zaragoza.json")
            comun.guardar_fichas(fs)
            cod, salida = ejecutar("puntuar", "--id", fs[0]["id"], "--json", "--sin-guardar")
            self.assertEqual(cod, 0)
            datos = json.loads(salida)
            self.assertEqual(len(datos["fichas"]), 1)
            self.assertEqual(datos["fichas"][0]["id"], fs[0]["id"])
            cod, salida = ejecutar("puntuar", "--reglas")
            self.assertEqual(cod, 0)
            self.assertIn("constitucion_reciente", salida)
            self.assertIn("leads/pesos_senales.json", salida)

    def test_sin_aprendizaje_lo_ignora(self):
        with carpeta() as d:
            f = ficha(fuentes=["osm"], senales=[sen("sin_web")], categoria="Peluquerías")
            comun.guardar_fichas([f])
            (d / "aprendizaje.json").write_text(json.dumps(dict(puntuar._aprendizaje_vacio(), fuentes={"osm": 0.03})), encoding="utf-8")
            _, con = ejecutar("puntuar", "--sin-guardar", "--json")
            _, sin = ejecutar("puntuar", "--sin-guardar", "--json", "--sin-aprendizaje")
            self.assertEqual(json.loads(con)["fichas"][0]["puntuacion_desglose"]["aprendizaje"], 3.0)
            self.assertEqual(json.loads(sin)["fichas"][0]["puntuacion_desglose"]["aprendizaje"], 0.0)


if __name__ == "__main__":
    unittest.main()


class TestNombreGenerico(unittest.TestCase):
    """Decisión 15: los portales que captan avisos («Fontaneros Valencia») restan y se avisan."""
    def test_genericos(self):
        n = {"zona": {"nombre": "Valencia"}}
        for nom in ("Fontaneros Valencia", "Cerrajero 24 horas barato", "Desatascos Valencia",
                    "Aire acondicionado Valencia", "Reformas De Pisos Valencia"):
            self.assertTrue(puntuar.nombre_generico({"nombre": nom, "municipio": "València"}, n), nom)
        for nom in ("Cerrajeros 24 Horas Javi", "Fontanería Boj", "Talleres García Sport",
                    "Electricistas de Urgencias 24 Horas Electricidad JMP", "Bar Manolo"):
            self.assertFalse(puntuar.nombre_generico({"nombre": nom, "municipio": "València"}, n), nom)

    def test_resta_en_el_encaje_y_lo_dice(self):
        n = {"zona": {"nombre": "Valencia"}, "categorias": {"overture": ["plumbing"]}}
        bueno = puntuar.calcular_encaje({"nombre": "Fontanería Boj", "categoria": "plumbing"}, n)
        portal = puntuar.calcular_encaje({"nombre": "Fontaneros Valencia", "categoria": "plumbing"}, n)
        self.assertLess(portal[0], bueno[0])
        self.assertTrue(any("Nombre genérico" in t for t, _ in portal[1]))
