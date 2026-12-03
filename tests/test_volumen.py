"""Pruebas del criterio de volumen de llamadas probable, sin red.

Qué cubre
    - comun.a_cifra / comun.fijar_cifra (cifras con procedencia que se refrescan).
    - puntuar.horas_semana (horarios de OpenStreetMap, de schema.org y en castellano corriente).
    - puntuar.calcular_volumen y su encaje en la puntuación: apagado por defecto, configurable, funciona
      sin datos, por tramos, relativo a la categoría, y con frases que no afirman lo que no se sabe.
    - La orden «cz volumen» (qué falta, apuntar a mano).
    - De dónde llega cada dato: Habitissimo y registros (fusionar.py), la web del negocio (web.py) y el gate.
Datos
    - tests/datos/directorios/habitissimo_listado.html: listado REAL grabado (valoración y nº de opiniones).
    - El resto se construye en el propio test: nombres inventados y dominios .example.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_volumen -v
"""
import contextlib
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
sys.path.insert(0, str(RAIZ / "fuentes"))
import check  # noqa: E402
import comun  # noqa: E402
import directorios  # noqa: E402
import fusionar  # noqa: E402
import puntuar  # noqa: E402
import web  # noqa: E402

HOY = datetime.date(2026, 11, 23)
HOY_S = HOY.isoformat()
MAPS = "https://www.google.com/maps/search/?api=1&query=Clinica+Dental+Prueba"
SIN_VOLUMEN = {"nombre": "Agencia web", "pais": "ES", "zona": {"nombre": "Málaga", "radio_km": 5},
               "pesos": {"encaje": 30, "senales": 25, "alcanzable": 25, "cercania": 20}}
CON_VOLUMEN = dict(SIN_VOLUMEN, nombre="Agentes de llamadas", oferta="Agente de llamadas con IA que coge el teléfono",
                   pesos=dict(puntuar.PESOS_CON_VOLUMEN))
# Palabras que afirmarían un dato que nadie ha medido: ninguna frase de volumen puede llevarlas.
PROHIBIDAS = ("pierde", "perdid", "no coge", "no contesta", "sin atender", "se le escapan", "desatendid")


def ficha(nombre="Clínica Dental Prueba", **campos):
    f = comun.ficha_nueva(nombre)
    f["id"] = campos.pop("id", comun.id_estable(nombre))
    f["categoria"] = campos.pop("categoria", "Clínicas dentales")
    f.update(campos)
    return f


def con_resenas(n, url=MAPS, fuente="manual", **campos):
    f = ficha(**campos)
    comun.fijar_cifra(f, "resenas", n, fuente=fuente, url=url, metodo="manual", fecha=HOY_S)
    return f


def punt(f, negocio=CON_VOLUMEN, **ctx):
    c = {"negocio": negocio, "hoy": HOY}
    c.update(ctx)
    return puntuar.puntuar_ficha(f, c)


@contextlib.contextmanager
def carpeta():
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
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        try:
            rc = puntuar.main(list(argv))
        except SystemExit as e:
            rc = e.code
    return rc, out.getvalue()


def negocio_md(d, negocio):
    (d / "negocio.md").write_text("# Prueba\n\n```json\n%s\n```\n" % json.dumps(negocio, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------------------
# Cifras con procedencia
# ---------------------------------------------------------------------------

class TestCifras(unittest.TestCase):
    def test_a_cifra(self):
        self.assertEqual(comun.a_cifra("412"), 412)
        self.assertEqual(comun.a_cifra(" 1.240 "), 1240)
        self.assertEqual(comun.a_cifra("4,6"), 4.6)
        self.assertEqual(comun.a_cifra(4.0), 4)
        self.assertEqual(comun.a_cifra(0), 0)
        for malo in (None, "", "muchas", "-3", True, float("nan"), "12 reseñas", {"n": 1}):
            self.assertIsNone(comun.a_cifra(malo), malo)

    def test_fijar_cifra_guarda_procedencia(self):
        f = ficha()
        self.assertTrue(comun.fijar_cifra(f, "resenas", "412", fuente="manual", url=MAPS, metodo="manual", fecha=HOY_S))
        self.assertEqual(f["resenas"], 412)
        e = f["procedencia"]["resenas"][0]
        self.assertEqual((e["valor"], e["fuente"], e["url"], e["fecha"]), (412, "manual", MAPS, HOY_S))

    def test_no_numero_no_hace_nada(self):
        f = ficha()
        self.assertFalse(comun.fijar_cifra(f, "resenas", "muchas", fuente="manual"))
        self.assertNotIn("resenas", f)
        self.assertNotIn("resenas", f["procedencia"])

    def test_la_misma_fuente_refresca_el_dato(self):
        f = ficha()
        comun.fijar_cifra(f, "resenas", 14, fuente="habitissimo", url="https://h.example/a", fecha="2026-10-01")
        self.assertTrue(comun.fijar_cifra(f, "resenas", 17, fuente="habitissimo", url="https://h.example/a", fecha=HOY_S))
        self.assertEqual(f["resenas"], 17)
        self.assertEqual(len(f["procedencia"]["resenas"]), 2)        # la medida vieja no se borra

    def test_una_medida_mas_antigua_no_pisa_la_nueva(self):
        f = ficha()
        comun.fijar_cifra(f, "resenas", 17, fuente="habitissimo", fecha=HOY_S)
        comun.fijar_cifra(f, "resenas", 14, fuente="habitissimo", fecha="2026-10-01")
        self.assertEqual(f["resenas"], 17)

    def test_lo_apuntado_a_mano_gana_al_directorio(self):
        f = ficha()
        comun.fijar_cifra(f, "resenas", 412, fuente="manual", url=MAPS, metodo="manual", fecha=HOY_S)
        self.assertFalse(comun.fijar_cifra(f, "resenas", 17, fuente="habitissimo", metodo="scrape_estructurado", fecha=HOY_S))
        self.assertEqual(f["resenas"], 412)

    def test_cero_es_un_dato(self):
        f = ficha()
        self.assertTrue(comun.fijar_cifra(f, "resenas", 0, fuente="manual", url=MAPS))
        self.assertEqual(f["resenas"], 0)


# ---------------------------------------------------------------------------
# Horario -> horas a la semana
# ---------------------------------------------------------------------------

class TestHorario(unittest.TestCase):
    def horas(self, texto):
        h = puntuar.horas_semana(texto)
        return None if h is None else h["horas"]

    def test_formato_openstreetmap(self):
        self.assertEqual(self.horas("Mo-Fr 09:00-14:00,16:00-20:00; Sa 10:00-14:00"), 49.0)
        self.assertEqual(self.horas("Mo-Su 08:00-22:00"), 98.0)
        self.assertEqual(self.horas("24/7"), 168.0)
        self.assertEqual(self.horas("Mo,We,Fr 10:00-14:00"), 12.0)
        self.assertEqual(self.horas("Mo-Fr 09:00-14:00, Sa 10:00-13:00"), 28.0)

    def test_cierres_y_reglas_de_epoca(self):
        self.assertEqual(self.horas("Mo-Fr 09:00-20:00; Sa 09:00-14:00; Su off"), 60.0)
        self.assertEqual(self.horas("Mo-Fr 09:00-18:00; PH off"), 45.0)
        self.assertEqual(self.horas("Mo-Fr 10:00-20:00; Aug Mo-Fr 10:00-14:00"), 50.0)     # agosto no es la semana normal
        self.assertIsNone(self.horas("Mo 09:00-14:00; Mo off"))

    def test_pasa_de_medianoche(self):
        self.assertEqual(self.horas("Fr-Sa 20:00-02:00"), 12.0)

    def test_castellano_corriente(self):
        self.assertEqual(self.horas("Lunes a viernes de 9:00 a 14:00 y de 16:00 a 20:00"), 45.0)
        self.assertEqual(self.horas("De lunes a sábado de 10 a 21h"), 66.0)
        self.assertEqual(self.horas("L-V 9-14 y 16-20; S 10-14"), 49.0)
        self.assertEqual(self.horas("Lun-Vie 8:00 a 20:00 h, Sab 9:00 a 14:00 h"), 65.0)
        self.assertEqual(self.horas("Lunes a jueves 9:00-19:00; Viernes 9:00-15:00"), 46.0)

    def test_dias_y_fin_de_semana(self):
        h = puntuar.horas_semana("Mo-Fr 09:00-20:00; Sa 09:00-14:00")
        self.assertEqual((h["dias"], h["sabado"], h["domingo"], h["dias_supuestos"]), (6, True, False, False))

    def test_sin_dias_se_supone_de_lunes_a_viernes_y_se_marca(self):
        h = puntuar.horas_semana("09:00-21:00")
        self.assertEqual((h["horas"], h["dias"], h["dias_supuestos"]), (60.0, 5, True))

    def test_lo_que_no_se_entiende_es_none_no_un_horario_corto(self):
        for texto in ("", None, "consulta su horario en tu centro", "sunrise-sunset", "Mo-Fr", "cita previa"):
            self.assertIsNone(puntuar.horas_semana(texto), texto)

    def test_su_y_tu_en_minuscula_no_son_dias(self):
        # «su» y «tu» son palabras del español: no pueden leerse como domingo y martes
        self.assertEqual(self.horas("su horario: lunes a viernes 9:00-14:00"), 25.0)


# ---------------------------------------------------------------------------
# El cálculo del volumen
# ---------------------------------------------------------------------------

class TestCalcularVolumen(unittest.TestCase):
    def test_sin_datos_es_neutro_y_lo_dice(self):
        v, razones, datos = puntuar.calcular_volumen(ficha())
        self.assertAlmostEqual(v, puntuar.VOL_NEUTRO)
        self.assertEqual(datos["conocidas"], [])
        self.assertIn("Sin datos de volumen", razones[0][0])

    def test_tramos_no_lineales(self):
        vals = [puntuar.calcular_volumen(con_resenas(n))[0] for n in (5, 30, 80, 200, 500, 5000)]
        self.assertEqual(vals, sorted(vals))
        self.assertLess(vals[0], puntuar.VOL_NEUTRO)                  # pocas conocidas < no saber
        self.assertGreater(vals[2], puntuar.VOL_NEUTRO)
        self.assertEqual(vals[4], vals[5])                            # a partir del último corte ya no sube
        # de 150 a 399 es el mismo tramo: no es una línea recta
        self.assertEqual(puntuar.calcular_volumen(con_resenas(150))[0], puntuar.calcular_volumen(con_resenas(399))[0])

    def test_frase_como_la_pedida(self):
        _, razones, _ = puntuar.calcular_volumen(con_resenas(412))
        self.assertEqual(razones[0], ("Muchísimas reseñas (412 en Google): suele tener mucho teléfono.", 1))
        _, razones, _ = puntuar.calcular_volumen(con_resenas(200))
        self.assertEqual(razones[0][0], "Muchas reseñas (200 en Google): suele tener mucho teléfono.")

    def test_pocas_resenas_resta_sin_afirmar(self):
        _, razones, _ = puntuar.calcular_volumen(con_resenas(4))
        self.assertEqual(razones[0], ("Pocas reseñas (4 en Google): puede que le llamen poco.", -1))

    def test_plataforma_segun_de_donde_sale(self):
        self.assertEqual(puntuar.plataforma_resenas(con_resenas(10)), "google")
        self.assertEqual(puntuar.plataforma_resenas(con_resenas(10, url="https://www.habitissimo.es/pro/x", fuente="habitissimo")), "habitissimo")
        self.assertEqual(puntuar.plataforma_resenas(con_resenas(10, url="https://clinica.example/", fuente="web")), "web")
        self.assertEqual(puntuar.plataforma_resenas(con_resenas(10, url="https://otro.example/x")), "")
        self.assertEqual(puntuar.plataforma_resenas(ficha()), "")

    def test_en_un_directorio_los_cortes_son_mas_bajos(self):
        hab = con_resenas(45, url="https://www.habitissimo.es/pro/x", fuente="habitissimo")
        goo = con_resenas(45)
        self.assertGreater(puntuar.calcular_volumen(hab)[0], puntuar.calcular_volumen(goo)[0])
        self.assertIn("en Habitissimo", puntuar.calcular_volumen(hab)[1][0][0])

    def test_relativo_a_la_categoria_si_hay_grupo(self):
        grupo = [con_resenas(n, nombre="Restaurante %d" % i, categoria="Restaurantes") for i, n in enumerate([300] * 8)]
        normal = con_resenas(160, nombre="Restaurante normalito", categoria="Restaurantes")
        estrella = con_resenas(700, nombre="Restaurante estrella", categoria="Restaurantes")
        grupos = puntuar.grupos_resenas(grupo + [normal, estrella])
        self.assertEqual(grupos[("google", "restaurantes")], 300)
        sin_grupo = puntuar.calcular_volumen(normal)[0]
        v, razones, _ = puntuar.calcular_volumen(normal, grupos)          # 160 son pocas para un restaurante de aquí
        self.assertEqual(v, sin_grupo)                                    # 160/300 > 0,5: no baja
        flojo = con_resenas(140, nombre="Restaurante flojo", categoria="Restaurantes")
        v2, r2, _ = puntuar.calcular_volumen(flojo, grupos)
        self.assertLess(v2, puntuar.calcular_volumen(flojo)[0])
        self.assertIn("menos de la mitad de lo normal en su categoría aquí", r2[0][0])
        medio = con_resenas(130, nombre="Dentista", categoria="Clínicas dentales")
        self.assertEqual(puntuar.calcular_volumen(medio, grupos)[0], puntuar.calcular_volumen(medio)[0])   # otra categoría: no aplica

    def test_doblar_la_mediana_sube_un_tramo(self):
        grupo = [con_resenas(40, nombre="Fisio %d" % i, categoria="Fisioterapia") for i in range(8)]
        alto = con_resenas(100, nombre="Fisio grande", categoria="Fisioterapia")
        grupos = puntuar.grupos_resenas(grupo + [alto])
        v, razones, _ = puntuar.calcular_volumen(alto, grupos)
        self.assertGreater(v, puntuar.calcular_volumen(alto)[0])
        self.assertIn("más del doble de lo normal en su categoría aquí", razones[0][0])

    def test_con_pocas_fichas_no_hay_grupo(self):
        pocas = [con_resenas(40, nombre="Fisio %d" % i, categoria="Fisioterapia") for i in range(puntuar.VOL_MIN_GRUPO - 1)]
        self.assertEqual(puntuar.grupos_resenas(pocas), {})

    def test_recepcion_equipo_y_horario_suman(self):
        base = puntuar.calcular_volumen(con_resenas(200))[0]
        f = con_resenas(200, horario="Mo-Fr 09:00-21:00; Sa 09:00-14:00")
        comun.fijar_cifra(f, "profesionales", 6, fuente="web", url="https://clinica.example/equipo", metodo="regex", fecha=HOY_S)
        comun.fijar(f, "recepcion", True, fuente="web", url="https://clinica.example/equipo", metodo="regex", fecha=HOY_S)
        v, razones, datos = puntuar.calcular_volumen(f)
        self.assertGreater(v, base)
        self.assertEqual(set(datos["conocidas"]), {"resenas", "recepcion", "profesionales", "horario"})
        textos = " | ".join(t for t, _ in razones)
        self.assertIn("Tiene a alguien en recepción (según su web): ni suma ni resta, si la tiene es que le hace falta.", textos)
        self.assertIn("Varios profesionales (6, según su web): suele haber más citas que coger.", textos)
        self.assertIn("Horario muy amplio (65 h a la semana, abre sábados): muchas horas atendiendo.", textos)

    def test_una_sola_persona_resta_y_sin_recepcion_suma(self):
        # decisión 15: sin recepción el teléfono lo coge el dueño, y eso suma
        f = con_resenas(200)
        comun.fijar(f, "recepcion", False, fuente="manual", url=MAPS, metodo="manual")
        self.assertGreater(puntuar.calcular_volumen(f)[0], puntuar.calcular_volumen(con_resenas(200))[0])
        comun.fijar_cifra(f, "profesionales", 1, fuente="manual", url=MAPS, metodo="manual")
        textos = [t for t, _ in puntuar.calcular_volumen(f)[1]]
        self.assertIn("Consta una sola persona atendiendo (apuntado a mano).", textos)
        self.assertIn("No tiene a nadie en recepción (apuntado a mano): el teléfono lo coge el dueño, que es quien decide.", textos)

    def test_con_recepcion_ni_suma_ni_resta(self):
        f = con_resenas(200)
        comun.fijar(f, "recepcion", True, fuente="manual", url=MAPS, metodo="manual")
        self.assertAlmostEqual(puntuar.calcular_volumen(f)[0], puntuar.calcular_volumen(con_resenas(200))[0])

    def test_movil_suma_y_fijo_es_neutro_si_no_hay_dato_de_recepcion(self):
        f = ficha(telefono="+34952000001", telefono_tipo="fijo")
        v, razones, datos = puntuar.calcular_volumen(f)
        self.assertAlmostEqual(v, puntuar.VOL_NEUTRO)
        self.assertEqual(datos["conocidas"], ["fijo"])
        self.assertIn(puntuar.RAZON_FIJO, [t for t, _ in razones])
        movil = ficha(telefono="+34600000001", telefono_tipo="movil")
        v, razones, datos = puntuar.calcular_volumen(movil)
        self.assertGreater(v, puntuar.VOL_NEUTRO)
        self.assertEqual(datos["conocidas"], ["movil"])
        self.assertIn((puntuar.RAZON_MOVIL, 1), razones)

    def test_plazas_cuando_no_hay_profesionales(self):
        f = ficha(categoria="Restaurantes")
        comun.fijar_cifra(f, "plazas", 120, fuente="datos_abiertos", url="https://datos.example/turismo", fecha=HOY_S)
        v, razones, datos = puntuar.calcular_volumen(f)
        self.assertIn("plazas", datos["conocidas"])
        self.assertIn("Local grande (120 plazas, según el registro público): suele mover muchas reservas.", [t for t, _ in razones])

    def test_horario_ilegible_no_cuenta(self):
        f = ficha(horario="consultar por teléfono")
        self.assertEqual(puntuar.calcular_volumen(f)[2]["conocidas"], [])

    def test_ninguna_frase_afirma_que_pierde_llamadas(self):
        casos = [ficha(), con_resenas(3), con_resenas(60), con_resenas(900, horario="24/7"),
                 ficha(telefono="+34952000001", telefono_tipo="fijo", horario="Mo-Fr 10:00-13:00")]
        ext = con_resenas(900, horario="Mo-Su 08:00-23:00")
        comun.fijar_cifra(ext, "profesionales", 12, fuente="web", url="https://c.example/", metodo="regex")
        comun.fijar(ext, "recepcion", True, fuente="web", url="https://c.example/", metodo="regex")
        for f in casos + [ext]:
            for texto, _ in puntuar.calcular_volumen(f)[1]:
                for palabra in PROHIBIDAS:
                    self.assertNotIn(palabra, texto.lower())


# ---------------------------------------------------------------------------
# Dentro de la puntuación
# ---------------------------------------------------------------------------

class TestEnLaPuntuacion(unittest.TestCase):
    def test_apagado_por_defecto(self):
        self.assertFalse(puntuar.volumen_activo({}))
        self.assertFalse(puntuar.volumen_activo(SIN_VOLUMEN))
        self.assertTrue(puntuar.volumen_activo(CON_VOLUMEN))
        self.assertFalse(puntuar.volumen_activo(dict(CON_VOLUMEN, pesos=dict(CON_VOLUMEN["pesos"], volumen=0))))

    def test_apagado_no_cambia_nada(self):
        muchas, sin = con_resenas(900, horario="24/7"), ficha()
        a, b = punt(muchas, SIN_VOLUMEN), punt(sin, SIN_VOLUMEN)
        self.assertEqual(a["puntuacion"], b["puntuacion"])
        self.assertEqual(a["razones"], b["razones"])
        self.assertEqual(a["puntuacion_desglose"]["volumen"], 0.0)
        self.assertFalse(any("reseñas" in r for r in a["razones"]))

    def test_peso_cero_apaga_aunque_este_escrito(self):
        neg = dict(CON_VOLUMEN, pesos=dict(SIN_VOLUMEN["pesos"], volumen=0))
        self.assertEqual(punt(con_resenas(900), neg)["puntuacion"], punt(ficha(), neg)["puntuacion"])

    def test_encendido_sube_al_que_tiene_mas_volumen(self):
        muchas, pocas, nada = punt(con_resenas(500)), punt(con_resenas(6)), punt(ficha())
        self.assertGreater(muchas["puntuacion"], nada["puntuacion"])
        self.assertGreater(nada["puntuacion"], pocas["puntuacion"])
        self.assertGreater(muchas["puntuacion_desglose"]["volumen"], pocas["puntuacion_desglose"]["volumen"])

    def test_el_porque_va_en_las_razones_y_arriba(self):
        r = punt(con_resenas(500))["razones"]
        self.assertEqual(r[0], "Muchísimas reseñas (500 en Google): suele tener mucho teléfono.")

    def test_sin_datos_puntua_igual_y_lo_dice(self):
        r = punt(ficha())
        self.assertIsInstance(r["puntuacion"], int)
        self.assertIn("Sin datos de volumen (reseñas, recepción, equipo, horario): míralo antes de ir.", r["razones"])
        self.assertAlmostEqual(r["puntuacion_desglose"]["volumen"], round(puntuar.PESOS_CON_VOLUMEN["volumen"] * puntuar.VOL_NEUTRO, 1))

    def test_el_fijo_no_se_dice_dos_veces(self):
        f = ficha(telefono="+34952000001", telefono_tipo="fijo", direccion="Calle Larios 1")
        r = punt(f)["razones"]
        self.assertIn(puntuar.RAZON_FIJO, r)
        self.assertNotIn("Tiene teléfono fijo publicado.", r)
        self.assertIn("Tiene teléfono fijo publicado.", punt(f, SIN_VOLUMEN)["razones"])      # apagado: como siempre

    def test_lo_que_falta_se_dice_aunque_haya_muchas_razones(self):
        f = ficha(telefono="+34952000001", telefono_tipo="fijo", direccion="Calle Larios 1", horario="Mo-Su 08:00-22:00",
                  distancia_km=0.3, min_andando=5)
        comun.fijar_cifra(f, "profesionales", 9, fuente="web", url="https://c.example/equipo", metodo="regex")
        comun.fijar(f, "recepcion", True, fuente="web", url="https://c.example/equipo", metodo="regex")
        r = punt(f)["razones"]
        self.assertIn("No consta cuántas reseñas tiene: míralo antes de ir.", r)
        self.assertLessEqual(len(r), puntuar.MAX_RAZONES + 2)
        self.assertLessEqual(len(punt(f, SIN_VOLUMEN)["razones"]), puntuar.MAX_RAZONES)

    def test_el_peso_es_configurable(self):
        mas = dict(CON_VOLUMEN, pesos=dict(CON_VOLUMEN["pesos"], volumen=60))
        f = con_resenas(500)
        self.assertGreater(punt(f, mas)["puntuacion_desglose"]["volumen"], punt(f)["puntuacion_desglose"]["volumen"])

    def test_pesos_viejos_mas_volumen_se_reparten_sobre_100(self):
        neg = dict(SIN_VOLUMEN, pesos=dict(SIN_VOLUMEN["pesos"], volumen=25))
        p = puntuar._pesos(neg)
        self.assertAlmostEqual(sum(p.values()), 100.0)
        self.assertAlmostEqual(p["volumen"], 20.0)

    def test_el_desglose_suma_el_total(self):
        f = con_resenas(200, horario="Mo-Fr 09:00-20:00", telefono="+34952000001", telefono_tipo="fijo", direccion="Calle Larios 1")
        r = punt(f)
        self.assertAlmostEqual(sum(r["puntuacion_desglose"].values()), r["puntuacion"], delta=1.5)

    def test_no_contactar_sigue_en_cero(self):
        f = con_resenas(900, no_contactar=True, no_contactar_motivo="pidió baja")
        r = punt(f)
        self.assertEqual(r["puntuacion"], 0)
        self.assertEqual(r["puntuacion_desglose"]["volumen"], 0.0)

    def test_puntuar_fichas_usa_el_grupo_y_resume_la_cobertura(self):
        fs = [con_resenas(40, nombre="Fisio %d" % i, categoria="Fisioterapia") for i in range(8)]
        fs.append(con_resenas(100, nombre="Fisio grande", categoria="Fisioterapia", horario="Mo-Fr 08:00-21:00"))
        fs.append(ficha("Fisio sin datos", categoria="Fisioterapia"))
        res = puntuar.puntuar_fichas(fs, CON_VOLUMEN, hoy=HOY)
        grande = next(f for f in fs if f["nombre"] == "Fisio grande")
        self.assertTrue(any("más del doble de lo normal en su categoría aquí" in r for r in grande["razones"]))
        self.assertEqual(max(fs, key=lambda f: f["puntuacion"])["nombre"], "Fisio grande")
        v = res["volumen"]
        self.assertEqual((v["activo"], v["con_resenas"], v["con_horario"], v["sin_datos"]), (True, 9, 1, 1))
        self.assertTrue(v["oferta_de_telefono"])

    def test_resumen_con_el_criterio_apagado(self):
        res = puntuar.puntuar_fichas([con_resenas(40)], SIN_VOLUMEN, hoy=HOY)
        self.assertFalse(res["volumen"]["activo"])
        self.assertEqual(puntuar.aviso_volumen(res), [])

    def test_una_oferta_de_webs_con_reservas_no_dispara_el_aviso(self):
        neg = dict(SIN_VOLUMEN, oferta="Webs con reservas y citas online para peluquerías")
        self.assertFalse(puntuar.oferta_habla_de_telefono(neg))
        self.assertEqual(puntuar.aviso_volumen(puntuar.puntuar_fichas([ficha()], neg, hoy=HOY)), [])

    def test_aviso_si_la_oferta_es_de_llamadas_y_esta_apagado(self):
        neg = dict(SIN_VOLUMEN, oferta="Agente de llamadas con IA")
        res = puntuar.puntuar_fichas([ficha()], neg, hoy=HOY)
        aviso = puntuar.aviso_volumen(res)
        self.assertEqual(len(aviso), 1)
        self.assertIn("apagado", aviso[0])

    def test_aviso_de_cobertura_con_el_criterio_encendido(self):
        res = puntuar.puntuar_fichas([ficha("A"), ficha("B"), con_resenas(50, nombre="C")], CON_VOLUMEN, hoy=HOY)
        aviso = puntuar.aviso_volumen(res)
        self.assertIn("De 3 fichas, 1 traen reseñas", aviso[0])
        self.assertIn("cz volumen --faltan", aviso[1])


# ---------------------------------------------------------------------------
# La orden «cz volumen»
# ---------------------------------------------------------------------------

class TestOrdenVolumen(unittest.TestCase):
    def preparar(self, d, negocio=CON_VOLUMEN):
        negocio_md(d, negocio)
        fs = [ficha("Clínica Uno", direccion="Calle Larios 1", municipio="Málaga", telefono="+34952000001", telefono_tipo="fijo"),
              ficha("Clínica Dos", direccion="Calle Nueva 2", municipio="Málaga"),
              con_resenas(80, nombre="Clínica Tres")]
        puntuar.puntuar_fichas(fs, negocio, hoy=HOY)
        comun.guardar_fichas(fs)
        return fs

    def test_sin_fichas(self):
        with carpeta():
            rc, out = ejecutar("volumen")
            self.assertEqual(rc, 2)

    def test_cobertura(self):
        with carpeta() as d:
            self.preparar(d)
            rc, out = ejecutar("volumen")
            self.assertEqual(rc, 0)
            self.assertIn("encendido", out)
            self.assertIn("De 3 fichas: 1 con reseñas", out)

    def test_faltan_lista_las_mejores_sin_resenas_con_su_enlace(self):
        with carpeta() as d:
            fs = self.preparar(d)
            rc, out = ejecutar("volumen", "--faltan", "--json")
            self.assertEqual(rc, 0)
            datos = json.loads(out)
            self.assertEqual({x["nombre"] for x in datos["faltan"]}, {"Clínica Uno", "Clínica Dos"})
            self.assertTrue(all(x["mirar_en"].startswith("https://www.google.com/maps/search/?api=1&query=") for x in datos["faltan"]))
            self.assertIn("Calle+Larios+1", next(x for x in datos["faltan"] if x["nombre"] == "Clínica Uno")["mirar_en"])
            puntos = [x["puntuacion"] for x in datos["faltan"]]
            self.assertEqual(puntos, sorted(puntos, reverse=True))

    def test_apuntar_guarda_con_fuente_manual_y_vuelve_a_puntuar(self):
        with carpeta() as d:
            fs = self.preparar(d)
            uno = next(f for f in fs if f["nombre"] == "Clínica Uno")
            rc, out = ejecutar("volumen", uno["id"], "--resenas", "412", "--nota", "4,6", "--recepcion", "si",
                               "--profesionales", "5", "--json")
            self.assertEqual(rc, 0)
            datos = json.loads(out)
            self.assertEqual(set(datos["apuntado"]), {"resenas", "valoracion", "profesionales", "recepcion"})
            self.assertGreater(datos["puntuacion"], datos["puntuacion_antes"])
            g = next(f for f in comun.cargar_fichas() if f["id"] == uno["id"])
            self.assertEqual((g["resenas"], g["valoracion"], g["profesionales"], g["recepcion"]), (412, 4.6, 5, True))
            e = g["procedencia"]["resenas"][-1]
            self.assertEqual((e["fuente"], e["metodo"]), ("manual", "manual"))
            self.assertTrue(e["url"].startswith("https://www.google.com/maps/search/"))
            self.assertEqual(g["razones"][0], "Muchísimas reseñas (412 en Google): suele tener mucho teléfono.")
            intentos = comun.leer_jsonl(d / "intentos.jsonl")
            self.assertTrue(any(i.get("fuente") == "volumen" and i.get("resultado") == "hit" for i in intentos))

    def test_apuntar_con_url_propia_y_de_buscador(self):
        with carpeta() as d:
            fs = self.preparar(d)
            dos = next(f for f in fs if f["nombre"] == "Clínica Dos")
            rc, _ = ejecutar("volumen", dos["id"], "--resenas", "90", "--url", "https://resenas.example/dos", "--de-buscador")
            self.assertEqual(rc, 0)
            g = next(f for f in comun.cargar_fichas() if f["id"] == dos["id"])
            e = g["procedencia"]["resenas"][-1]
            self.assertEqual((e["url"], e["metodo"]), ("https://resenas.example/dos", "llm"))

    def test_corregir_un_dato_apuntado(self):
        with carpeta() as d:
            fs = self.preparar(d)
            tres = next(f for f in fs if f["nombre"] == "Clínica Tres")
            ejecutar("volumen", tres["id"], "--resenas", "95")
            g = next(f for f in comun.cargar_fichas() if f["id"] == tres["id"])
            self.assertEqual(g["resenas"], 95)

    def test_un_no_numero_no_apunta_nada(self):
        with carpeta() as d:
            fs = self.preparar(d)
            rc, out = ejecutar("volumen", fs[0]["id"], "--resenas", "muchas")
            self.assertEqual(rc, 1)
            self.assertIn("No he apuntado nada", out)
            self.assertNotIn("resenas", comun.cargar_fichas()[0])

    def test_id_desconocido_y_apuntar_sin_id(self):
        with carpeta() as d:
            self.preparar(d)
            self.assertEqual(ejecutar("volumen", "cz_noexiste", "--resenas", "5")[0], 2)
            self.assertEqual(ejecutar("volumen", "--resenas", "5")[0], 1)

    def test_ver_una_ficha(self):
        with carpeta() as d:
            fs = self.preparar(d)
            rc, out = ejecutar("volumen", fs[2]["id"])
            self.assertEqual(rc, 0)
            self.assertIn("Bastantes reseñas (80 en Google)", out)

    def test_con_el_criterio_apagado_guarda_pero_avisa(self):
        with carpeta() as d:
            fs = self.preparar(d, SIN_VOLUMEN)
            antes = fs[0]["puntuacion"]
            rc, out = ejecutar("volumen", fs[0]["id"], "--resenas", "412")
            self.assertEqual(rc, 0)
            self.assertIn("apagado", out)
            g = comun.cargar_fichas()[0]
            self.assertEqual((g["resenas"], g["puntuacion"]), (412, antes))

    def test_puntuar_imprime_la_cobertura_y_las_reglas(self):
        with carpeta() as d:
            self.preparar(d)
            rc, out = ejecutar("puntuar")
            self.assertEqual(rc, 0)
            self.assertIn("Volumen de llamadas probable: encendido", out)
            rc, out = ejecutar("puntuar", "--reglas")
            self.assertIn("Volumen de llamadas probable (apagado salvo", out)

    def test_esta_registrada_en_cz(self):
        import cz
        self.assertEqual(cz.ORDEN_MODULO.get("volumen"), "puntuar")


# ---------------------------------------------------------------------------
# De dónde llega cada dato
# ---------------------------------------------------------------------------

class TestFuentes(unittest.TestCase):
    def crudos_habitissimo(self):
        texto = (RAIZ / "tests" / "datos" / "directorios" / "habitissimo_listado.html").read_text(encoding="utf-8")
        out = []
        for t in directorios.parsear_habitissimo(texto):      # igual que lo arma la fuente
            out.append(comun.registro_crudo(
                nombre=t["nombre"], fuente="habitissimo", id_fuente=t["slug"], url_fuente=t["url"],
                telefono_1=t["telefono"] or None, categoria="reformas", provincia="Madrid", pais="ES",
                metodo="scrape_estructurado", fecha_captura=HOY_S,
                extra={"valoracion": t["valoracion"], "opiniones": t["opiniones"], "servicios": t["servicios"]}))
        return out

    def test_habitissimo_trae_opiniones_y_llegan_a_la_ficha(self):
        crudos = self.crudos_habitissimo()
        self.assertTrue(crudos and all(c["extra"]["opiniones"] is not None for c in crudos))
        fichas = fusionar.fusionar_registros(crudos, hoy=HOY_S)["fichas"]
        self.assertEqual(len(fichas), len(crudos))
        for f in fichas:
            crudo = next(c for c in crudos if c["nombre"] == f["nombre"])
            self.assertEqual(f["resenas"], crudo["extra"]["opiniones"])
            self.assertEqual(f["valoracion"], crudo["extra"]["valoracion"])
            e = f["procedencia"]["resenas"][0]
            self.assertEqual((e["fuente"], e["url"], e["fecha"]), ("habitissimo", crudo["url_fuente"], HOY_S))
            self.assertEqual(puntuar.plataforma_resenas(f), "habitissimo")

    def test_lo_apuntado_a_mano_sobrevive_a_otra_fusion(self):
        crudos = self.crudos_habitissimo()
        fichas = fusionar.fusionar_registros(crudos, hoy=HOY_S)["fichas"]
        puntuar.apuntar_volumen(fichas[0], resenas=412, recepcion=True)
        otra = fusionar.fusionar_registros(crudos, fichas_previas=fichas, hoy=HOY_S)["fichas"]
        f = next(x for x in otra if x["id"] == fichas[0]["id"])
        self.assertEqual((f["resenas"], f["recepcion"]), (412, True))
        self.assertEqual(puntuar.plataforma_resenas(f), "google")

    def test_fuente_sin_cifras_no_inventa_campos(self):
        crudos = [comun.registro_crudo(nombre="Clínica Dental Sol", fuente="overture", id_fuente="ov-1",
                                       direccion="Calle Larios 1", lat=36.72, lon=-4.42, telefono_1="952 00 00 01",
                                       categoria="dental_clinic", fecha_captura=HOY_S, metodo="volcado", extra={"marca": ""})]
        f = fusionar.fusionar_registros(crudos, hoy=HOY_S)["fichas"][0]
        for campo in comun.CAMPOS_VOLUMEN:
            self.assertNotIn(campo, f)
        self.assertIsInstance(punt(f)["puntuacion"], int)

    def test_plazas_y_empleados_de_los_registros(self):
        crudos = [comun.registro_crudo(nombre="Restaurante El Puerto", fuente="datos_abiertos", id_fuente="tur-1",
                                       direccion="Paseo Marítimo 3", municipio="Málaga", fecha_captura=HOY_S,
                                       url_fuente="https://datos.example/turismo/1", extra={"plazas": "120"}),
                  comun.registro_crudo(nombre="Nordisk Tannklinikk AS", fuente="brreg_no", id_fuente="no-1", pais="NO",
                                       direccion="Storgata 1", municipio="Oslo", fecha_captura=HOY_S, extra={"empleados": 9})]
        fichas = {f["nombre"]: f for f in fusionar.fusionar_registros(crudos, hoy=HOY_S)["fichas"]}
        self.assertEqual(fichas["Restaurante El Puerto"]["plazas"], 120)
        self.assertEqual(fichas["Nordisk Tannklinikk AS"]["profesionales"], 9)

    def test_valoracion_absurda_no_entra(self):
        crudos = [comun.registro_crudo(nombre="Reformas Luna", fuente="habitissimo", id_fuente="h-1", fecha_captura=HOY_S,
                                       extra={"valoracion": 47, "opiniones": "no disponible"})]
        f = fusionar.fusionar_registros(crudos, hoy=HOY_S)["fichas"][0]
        self.assertNotIn("valoracion", f)
        self.assertNotIn("resenas", f)


JSONLD = [{
    "@context": "https://schema.org", "@type": "Dentist", "name": "Clínica Dental Prueba",
    "aggregateRating": {"@type": "AggregateRating", "ratingValue": "4.7", "reviewCount": "312"},
    "numberOfEmployees": {"@type": "QuantitativeValue", "value": 9},
    "openingHoursSpecification": [
        {"@type": "OpeningHoursSpecification", "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"], "opens": "09:00", "closes": "14:00"},
        {"@type": "OpeningHoursSpecification", "dayOfWeek": ["https://schema.org/Monday", "https://schema.org/Tuesday", "Wednesday", "Thursday"], "opens": "16:00", "closes": "20:00"},
        {"@type": "OpeningHoursSpecification", "dayOfWeek": "Saturday", "opens": "10:00", "closes": "14:00"},
        {"@type": "OpeningHoursSpecification", "dayOfWeek": "Sunday", "opens": "10:00", "closes": "14:00", "validFrom": "2026-12-01", "validThrough": "2026-12-31"},
    ]}]


class TestWeb(unittest.TestCase):
    def test_jsonld_resenas_nota_y_plantilla(self):
        j = web.extraer_jsonld(JSONLD)
        self.assertEqual((j["resenas"], j["valoracion"], j["empleados"]), (312, 4.7, 9))

    def test_jsonld_sin_valoracion_no_inventa(self):
        j = web.extraer_jsonld([{"@type": "Dentist", "name": "X"}])
        self.assertEqual((j["resenas"], j["valoracion"], j["empleados"]), (None, None, None))

    def test_la_valoracion_de_un_producto_no_es_del_negocio(self):
        j = web.extraer_jsonld([{"@type": "Product", "name": "Cepillo", "aggregateRating": {"ratingValue": 5, "reviewCount": 900}}])
        self.assertIsNone(j["resenas"])

    def test_nota_en_otra_escala_no_se_guarda(self):
        j = web.extraer_jsonld([{"@type": "Dentist", "name": "X", "aggregateRating": {"ratingValue": 9.2, "bestRating": 10, "ratingCount": 40}}])
        self.assertEqual((j["resenas"], j["valoracion"]), (40, None))

    def test_horario_estructurado_se_convierte_y_se_entiende(self):
        j = web.extraer_jsonld(JSONLD)
        self.assertEqual(j["horario"], "Mo,Tu,We,Th 09:00-14:00,16:00-20:00; Fr 09:00-14:00; Sa 10:00-14:00")
        self.assertEqual(puntuar.horas_semana(j["horario"])["horas"], 45.0)      # el domingo de diciembre no cuenta

    def test_contar_equipo_cifra_declarada(self):
        self.assertEqual(web.contar_equipo("Somos un equipo de 12 profesionales con más de 20 años de experiencia.")["profesionales"], 12)
        self.assertEqual(web.contar_equipo("La clínica dispone de 6 gabinetes totalmente equipados.")["profesionales"], 6)
        self.assertEqual(web.contar_equipo("Contamos con más de 15 especialistas y 4 boxes.")["profesionales"], 15)

    def test_contar_equipo_no_confunde_anios_ni_clientes(self):
        for texto in ("Más de 20 años cuidando tu sonrisa.", "Ya confían en nosotros 5.000 pacientes.",
                      "Abrimos 6 días a la semana.", "Equipo de profesionales titulados.", ""):
            self.assertIsNone(web.contar_equipo(texto)["profesionales"], texto)

    def test_contar_equipo_doctores_distintos(self):
        texto = "Dra. Elena Prueba, odontóloga. Dr. Marcos Ensayo, implantólogo. Dra. Elena Prueba atiende los lunes. Dr. Luis Ficticio."
        self.assertEqual(web.contar_equipo(texto)["profesionales"], 3)
        self.assertIsNone(web.contar_equipo("Pregunta por la Dra. Elena Prueba.")["profesionales"])     # uno solo no dice nada

    def test_recepcion(self):
        self.assertTrue(web.contar_equipo("Marta, recepcionista. Te atenderá al llegar.")["recepcion"])
        self.assertTrue(web.contar_equipo("Nuestro equipo de recepción gestiona tu cita.")["recepcion"])
        self.assertFalse(web.contar_equipo("Recepción de pedidos de lunes a viernes.")["recepcion"])
        self.assertFalse(web.contar_equipo("Clínica dental en el centro.")["recepcion"])

    def test_la_web_lo_escribe_en_la_ficha_con_su_pagina(self):
        html = ("<html><head><script type=\"application/ld+json\">%s</script></head><body><h1>Nuestro equipo</h1>"
                "<p>Somos un equipo de 12 profesionales. Marta, recepcionista.</p></body></html>") % json.dumps(JSONLD[0])
        url = "https://clinica.example/equipo"
        pag = web.parsear_html(html, url)
        acu = web._Acumulado()
        web._absorber(acu, pag, url, "equipo", "ES", "clinica.example")
        f = ficha(web="https://clinica.example/", dominio="clinica.example")
        cambios, _ = web._aplicar(f, acu, "https://clinica.example/", "clinica.example", "ES")
        self.assertEqual((f["resenas"], f["valoracion"], f["profesionales"], f["recepcion"]), (312, 4.7, 12, True))
        self.assertTrue({"resenas", "profesionales", "recepcion", "horario"} <= set(cambios))
        for campo in ("resenas", "profesionales", "recepcion"):
            e = f["procedencia"][campo][0]
            self.assertEqual((e["fuente"], e["url"]), ("web", url))
        self.assertEqual(puntuar.plataforma_resenas(f), "web")
        self.assertIn("según su web", punt(f)["razones"][0])

    def test_un_aviso_legal_no_cuenta_plantilla(self):
        pag = web.parsear_html("<html><body><p>Obligatorio en plantillas: equipo de 50 trabajadores o más.</p></body></html>", "https://c.example/legal")
        acu = web._Acumulado()
        web._absorber(acu, pag, "https://c.example/legal", "legal", "ES", "c.example")
        self.assertEqual(acu.equipo, [])

    def test_la_web_no_pisa_lo_apuntado_a_mano(self):
        f = ficha(web="https://clinica.example/", dominio="clinica.example")
        puntuar.apuntar_volumen(f, resenas=412, recepcion=False)
        pag = web.parsear_html("<html><head><script type=\"application/ld+json\">%s</script></head><body><p>Marta, recepcionista.</p></body></html>"
                               % json.dumps(JSONLD[0]), "https://clinica.example/")
        acu = web._Acumulado()
        web._absorber(acu, pag, "https://clinica.example/", "home", "ES", "clinica.example")
        web._aplicar(f, acu, "https://clinica.example/", "clinica.example", "ES")
        self.assertEqual((f["resenas"], f["recepcion"]), (412, False))


class TestGate(unittest.TestCase):
    def test_cifra_con_procedencia_pasa(self):
        f = con_resenas(412)
        self.assertEqual([c for c, v in check.valores_con_dato(f) if c == "resenas"], ["resenas"])
        self.assertEqual(check.problema_procedencia(f, "resenas", "412"), "")

    def test_cifra_sin_procedencia_es_un_fallo(self):
        f = ficha(resenas=412, recepcion=False)
        campos = dict(check.valores_con_dato(f))
        self.assertEqual((campos["resenas"], campos["recepcion"]), ("412", "False"))
        self.assertIn("sin procedencia", check.problema_procedencia(f, "resenas", "412"))

    def test_procedencia_de_otro_valor_no_vale(self):
        f = con_resenas(412)
        f["resenas"] = 999
        self.assertIn("otro valor", check.problema_procedencia(f, "resenas", "999"))

    def test_ficha_sin_cifras_no_pide_nada(self):
        self.assertFalse(set(dict(check.valores_con_dato(ficha()))) & set(comun.CAMPOS_VOLUMEN))


if __name__ == "__main__":
    unittest.main()
