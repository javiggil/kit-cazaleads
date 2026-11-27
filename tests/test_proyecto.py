"""Pruebas de la nota de «siguiente proyecto», sin red: ¿cabe después un proyecto mayor en este negocio?

Qué cubre
    - puntuar.calcular_proyecto: tamaño, procesos con volumen, base digital y momento; lo que falta se dice y
      no resta; topes (cadena, autónomo solo, cierre, no contactar); frases que no afirman lo que no se sabe.
    - Que es una nota APARTE: apagada por defecto, no mueve la principal salvo que se le dé peso.
    - La orden «cz proyecto» (ordenar, ver una ficha, apuntar lo visto dentro) y el gate.
Datos: todo inventado (nombres ficticios, teléfonos 952 00 00 xx, dominios .example).
Ejecutar: cd cazaleads && python3 -m unittest tests.test_proyecto -v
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
import check  # noqa: E402
import comun  # noqa: E402
import panel  # noqa: E402
import puntuar  # noqa: E402

HOY = datetime.date(2026, 11, 24)
HOY_S = HOY.isoformat()
APAGADO = {"nombre": "Agencia", "pais": "ES", "pesos": {"encaje": 30, "senales": 25, "alcanzable": 25, "cercania": 20}}
APARTE = dict(APAGADO, proyecto=True)
CON_PESO = dict(APAGADO, pesos=dict(APAGADO["pesos"], proyecto=20))
# Una nota de viabilidad no puede decir que el negocio lo necesita, lo quiere o lo va a comprar.
PROHIBIDAS = ("necesita", "quiere", "comprar", "seguro que", "pierde", "le sobra", "sobran")


def ficha(nombre="Clínica Prueba", **campos):
    f = comun.ficha_nueva(nombre)
    f["id"] = campos.pop("id", comun.id_estable(nombre))
    f.update(campos)
    return f


def cifra(f, campo, valor, fuente="manual"):
    comun.fijar_cifra(f, campo, valor, fuente=fuente, url="https://ejemplo.example/x", metodo="manual", fecha=HOY_S)
    return f


def sen(nombre, dias=5):
    return {"senal": nombre, "valor": "", "peso": 5, "evidencia_url": "https://ejemplo.example/ev", "fuente": "web",
            "fecha": (HOY - datetime.timedelta(days=dias)).isoformat(), "caduca": ""}


def pro(f):
    return puntuar.calcular_proyecto(f, hoy=HOY)


def grande():
    """Un negocio con todo a favor: 14 personas, dos locales, programa, procesos apuntados y una subvención."""
    f = ficha("Clínica Grande", web="https://grande.example/", dominio="grande.example", email="hola@grande.example",
              telefono="+34952000001", whatsapp="https://wa.me/34600000001",
              auditoria_web={"cms": {"nombre": "WordPress"}, "reservas": True, "medicion": ["ga4"]},
              senales=[sen("subvencion_concedida", 20)])
    cifra(f, "empleados", 14)
    cifra(f, "sedes", 2)
    puntuar.apuntar_proyecto(f, programas=["Gesden"], procesos=["presupuestos a mano", "recordatorios uno a uno"])
    return f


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


class TestCalculo(unittest.TestCase):
    def test_sin_datos_es_neutro_y_dice_que_preguntar(self):
        r = pro(ficha())
        self.assertEqual(r["proyecto"], round(100 * puntuar.PRO_NEUTRO))
        self.assertEqual(r["proyecto_razones"], [])
        self.assertEqual(len(r["proyecto_falta"]), 3)
        self.assertIn("cuánta gente trabaja ahí", r["proyecto_falta"])

    def test_el_desglose_suma_la_nota(self):
        for f in (ficha(), grande(), cifra(ficha(), "empleados", 3)):
            r = pro(f)
            self.assertAlmostEqual(sum(r["proyecto_desglose"].values()), r["proyecto"], delta=1.0)
            self.assertEqual(set(r["proyecto_desglose"]), set(puntuar.PRO_PARTES))

    def test_el_tamano_va_por_tramos(self):
        notas = [pro(cifra(ficha(), "empleados", n))["proyecto"] for n in (1, 3, 7, 12, 40)]
        self.assertEqual(notas, sorted(notas))
        self.assertEqual(notas[3], notas[4])                       # de 10 a 50 es el mismo tramo
        self.assertLess(notas[0], pro(ficha())["proyecto"])        # una sola persona conocida < no saber
        self.assertGreater(notas[3], pro(ficha())["proyecto"])
        self.assertLess(pro(cifra(ficha(), "empleados", 200))["proyecto"], notas[3] + 1)

    def test_frases_del_tamano(self):
        self.assertIn("Trabajan 14 personas, apuntado a mano: hay tamaño para un proyecto mayor.",
                      pro(cifra(ficha(), "empleados", 14))["proyecto_razones"])
        self.assertIn("Consta una sola persona (apuntado a mano): un proyecto de ese tamaño le queda grande.",
                      pro(cifra(ficha(), "empleados", 1))["proyecto_razones"])

    def test_los_profesionales_de_la_web_valen_como_minimo(self):
        f = cifra(ficha(), "profesionales", 6, fuente="web")
        r = pro(f)
        self.assertIn("Trabajan al menos 6 personas, según su web: tamaño medio.", r["proyecto_razones"])
        self.assertIn("cuánta gente trabaja ahí", r["proyecto_falta"])          # sigue faltando el dato de verdad
        f2 = cifra(cifra(ficha(), "profesionales", 6, fuente="web"), "empleados", 15)
        self.assertNotIn("cuánta gente trabaja ahí", pro(f2)["proyecto_falta"])
        self.assertIn("Trabajan 15 personas", " ".join(pro(f2)["proyecto_razones"]))

    def test_varios_locales_de_la_misma_empresa_suman(self):
        uno = cifra(ficha(), "empleados", 6)
        tres = cifra(cifra(ficha(), "empleados", 6), "sedes", 3)
        self.assertGreater(pro(tres)["proyecto"], pro(uno)["proyecto"])
        self.assertIn("Tiene 3 locales de la misma empresa: lo que funcione en uno se repite en los demás.", pro(tres)["proyecto_razones"])
        por_cif = cifra(ficha(sedes_misma_empresa=["cz_otra1"]), "empleados", 6)
        self.assertIn("Tiene 2 locales de la misma empresa", " ".join(pro(por_cif)["proyecto_razones"]))

    def test_local_de_cadena_tiene_tope(self):
        f = cifra(ficha("Dental Cadena Centro", marca="dental cadena", posible_hermana=["a", "b", "c"]), "empleados", 20)
        r = pro(f)
        self.assertLessEqual(r["proyecto"], puntuar.TOPE_PRO_CADENA)
        self.assertEqual(r["proyecto_razones"][0], "Parece un local de una cadena (dental cadena): estas decisiones suelen tomarse en la central.")
        dos = cifra(ficha(posible_hermana=["a"]), "empleados", 20)                # dos locales con el mismo nombre no es una cadena
        self.assertGreater(pro(dos)["proyecto"], puntuar.TOPE_PRO_CADENA)
        propio = cifra(cifra(ficha(posible_hermana=["a", "b", "c"]), "empleados", 20), "sedes", 4)   # apuntado que son suyos
        self.assertGreater(pro(propio)["proyecto"], puntuar.TOPE_PRO_CADENA)

    def test_autonomo(self):
        solo = cifra(ficha(es_persona_fisica=True), "empleados", 1)
        self.assertLessEqual(pro(solo)["proyecto"], puntuar.TOPE_PRO_AUTONOMO)
        sin_dato = ficha(es_persona_fisica=True)
        self.assertIn("Es autónomo y no consta más equipo: un proyecto de ese tamaño puede quedarle grande.", pro(sin_dato)["proyecto_razones"])
        con_equipo = cifra(ficha(es_persona_fisica=True), "empleados", 8)          # autónomo con ocho personas: cuenta el equipo
        self.assertGreater(pro(con_equipo)["proyecto"], puntuar.TOPE_PRO_AUTONOMO)

    def test_procesos_apuntados_desde_dentro_pesan_mas(self):
        base = pro(ficha())["proyecto_desglose"]["procesos"]
        f = ficha()
        puntuar.apuntar_proyecto(f, procesos=["presupuestos a mano", "facturas en papel"])
        r = pro(f)
        self.assertEqual(r["proyecto_desglose"]["procesos"], round(100 * puntuar.PRO_PARTES["procesos"], 1))
        self.assertGreater(r["proyecto_desglose"]["procesos"], base)
        self.assertIn("Visto desde dentro: presupuestos a mano; facturas en papel.", r["proyecto_razones"])
        self.assertNotIn("qué hacen a mano", " ".join(r["proyecto_falta"]))

    def test_procesos_vistos_desde_fuera(self):
        f = ficha(auditoria_web={"reservas": False}, telefono="+34952000001", whatsapp="https://wa.me/34600000001",
                  email="info@x.example", senales=[sen("resenas_sin_responder")])
        cifra(f, "resenas", 300)
        textos = pro(f)["proyecto_razones"]
        self.assertIn("Las citas se piden llamando: es un proceso con volumen.", textos)
        self.assertIn("Mucho movimiento de clientes (300 reseñas).", textos)
        self.assertIn("Tiene reseñas sin contestar: la atención al cliente se le acumula.", textos)
        self.assertIn("Atiende por teléfono, WhatsApp y correo: varias bandejas a la vez.", textos)

    def test_web_mirada_sin_procesos_a_la_vista_es_bajo_no_neutro(self):
        f = ficha(web="https://x.example/", dominio="x.example", auditoria_web={"reservas": True})
        self.assertLess(pro(f)["proyecto_desglose"]["procesos"], pro(ficha())["proyecto_desglose"]["procesos"])

    def test_pocas_resenas_no_cuentan_como_proceso(self):
        self.assertNotIn("Mucho movimiento", " ".join(pro(cifra(ficha(), "resenas", 12))["proyecto_razones"]))

    def test_base_digital(self):
        sin = ficha(senales=[sen("sin_web")])
        self.assertIn("No consta web propia: antes de integrar nada habría que montar lo básico.", pro(sin)["proyecto_razones"])
        con = ficha(web="https://x.example/", dominio="x.example", email="hola@x.example",
                    auditoria_web={"cms": {"nombre": "WordPress"}, "reservas": True, "medicion": ["ga4"]})
        self.assertGreater(pro(con)["proyecto_desglose"]["base"], pro(sin)["proyecto_desglose"]["base"])
        self.assertIn("Ya usa herramientas (WordPress, reserva online, analítica): hay base sobre la que integrar.", pro(con)["proyecto_razones"])
        f = ficha()
        puntuar.apuntar_proyecto(f, programas=["Gesden"])
        self.assertIn("Trabaja con Gesden: hay un programa sobre el que integrar.", pro(f)["proyecto_razones"])
        self.assertNotIn("qué programa usan", " ".join(pro(f)["proyecto_falta"]))

    def test_un_perfil_de_red_social_no_es_web_propia(self):
        f = ficha(web="https://www.instagram.com/negocio", auditoria_web={"estado": "solo_redes"})
        self.assertLessEqual(pro(f)["proyecto_desglose"]["base"], round(100 * puntuar.PRO_PARTES["base"] * 0.1, 1) + 0.01)

    def test_momento_de_inversion(self):
        f = ficha(senales=[sen("subvencion_concedida", 20)])
        r = pro(f)
        self.assertGreater(r["proyecto_desglose"]["momento"], pro(ficha())["proyecto_desglose"]["momento"])
        self.assertIn("Está invirtiendo o creciendo: subvención concedida (BDNS) (hace 20 días).", r["proyecto_razones"])
        vieja = ficha(senales=[sen("subvencion_concedida", 400)])                 # caducada: ya no cuenta
        self.assertEqual(pro(vieja)["proyecto_desglose"]["momento"], pro(ficha())["proyecto_desglose"]["momento"])

    def test_todo_a_favor_es_alto(self):
        r = pro(grande())
        self.assertGreaterEqual(r["proyecto"], 90)
        self.assertEqual(r["proyecto_falta"], [])

    def test_topes_de_cierre_alerta_y_baja(self):
        f = grande()
        f["estado_ficha"] = "posible_cierre"
        self.assertLessEqual(pro(f)["proyecto"], puntuar.TOPE_CIERRE)
        g = grande()
        g["senales"].append(sen("concurso"))
        self.assertLessEqual(pro(g)["proyecto"], puntuar.TOPE_ALERTA)
        h = grande()
        h["no_contactar"] = True
        self.assertEqual(pro(h)["proyecto"], 0)

    def test_ninguna_frase_afirma_que_lo_quiere_o_lo_necesita(self):
        casos = [ficha(), grande(), cifra(ficha(es_persona_fisica=True), "empleados", 1),
                 cifra(ficha(marca="cadena", posible_hermana=["a", "b", "c"]), "empleados", 30),
                 ficha(auditoria_web={"reservas": False}, senales=[sen("sin_web"), sen("resenas_sin_responder")])]
        for f in casos:
            r = pro(f)
            for texto in r["proyecto_razones"] + r["proyecto_falta"]:
                for palabra in PROHIBIDAS:
                    self.assertNotIn(palabra, texto.lower(), texto)


class TestEnLaPuntuacion(unittest.TestCase):
    def punt(self, f, negocio):
        return puntuar.puntuar_ficha(f, {"negocio": negocio, "hoy": HOY})

    def test_apagada_por_defecto(self):
        self.assertFalse(puntuar.proyecto_activo({}))
        self.assertFalse(puntuar.proyecto_activo(APAGADO))
        self.assertTrue(puntuar.proyecto_activo(APARTE))
        self.assertTrue(puntuar.proyecto_activo(CON_PESO))
        r = self.punt(grande(), APAGADO)
        self.assertNotIn("proyecto", r)
        self.assertEqual(r["puntuacion_desglose"]["proyecto"], 0.0)

    def test_aparte_no_mueve_la_nota_principal(self):
        f = grande()
        apagada, aparte = self.punt(f, APAGADO), self.punt(f, APARTE)
        self.assertEqual(apagada["puntuacion"], aparte["puntuacion"])
        self.assertEqual(apagada["razones"], aparte["razones"])
        self.assertGreaterEqual(aparte["proyecto"], 90)
        self.assertTrue(aparte["proyecto_razones"])

    def test_con_peso_si_la_mueve_y_lo_dice(self):
        con_g, con_p = self.punt(grande(), CON_PESO), self.punt(cifra(ficha("Clínica Grande"), "empleados", 1), CON_PESO)
        self.assertGreater(con_g["puntuacion_desglose"]["proyecto"], con_p["puntuacion_desglose"]["proyecto"])
        self.assertTrue(any(r.startswith("Después puede caber un proyecto mayor") for r in con_g["razones"]))
        self.assertAlmostEqual(sum(puntuar._pesos(CON_PESO).values()), 100.0)
        self.assertAlmostEqual(sum(con_g["puntuacion_desglose"].values()), con_g["puntuacion"], delta=1.5)

    def test_puntuar_fichas_lo_escribe_y_lo_resume(self):
        fs = [grande(), ficha("Otra")]
        res = puntuar.puntuar_fichas(fs, APARTE, hoy=HOY)
        self.assertEqual((res["proyecto"]["activo"], res["proyecto"]["altos"], res["proyecto"]["con_gente"]), (True, 1, 1))
        self.assertIn("proyecto", fs[1])
        self.assertEqual(puntuar.puntuar_fichas([ficha()], APAGADO, hoy=HOY)["proyecto"], {"activo": False})

    def test_el_panel_la_lleva(self):
        f = grande()
        f.update(self.punt(f, APARTE))
        red = panel.reducir(f, None)
        self.assertGreaterEqual(red["proyecto"], 90)
        self.assertTrue(red["proyecto_razones"])
        self.assertIsNone(panel.reducir(ficha(), None)["proyecto"])


class TestOrden(unittest.TestCase):
    def preparar(self, d, negocio=APARTE):
        (d / "negocio.md").write_text("# P\n\n```json\n%s\n```\n" % json.dumps(negocio, ensure_ascii=False), encoding="utf-8")
        fs = [grande(), ficha("Bar Pequeño"), cifra(ficha("Asesoría Media"), "empleados", 6)]
        puntuar.puntuar_fichas(fs, negocio, hoy=HOY)
        comun.guardar_fichas(fs)
        return fs

    def test_ordena_por_la_nota_aparte(self):
        with carpeta() as d:
            self.preparar(d)
            rc, out = ejecutar("proyecto", "--json")
            datos = json.loads(out)
            self.assertEqual(rc, 0)
            self.assertEqual([x["nombre"] for x in datos["fichas"]], ["Clínica Grande", "Asesoría Media", "Bar Pequeño"])
            rc, out = ejecutar("proyecto", "--top", "1")
            self.assertIn("Clínica Grande", out)
            self.assertNotIn("Bar Pequeño", out)
            self.assertIn("no es la nota de a quién ir primero", out)

    def test_apagada_calcula_pero_avisa(self):
        with carpeta() as d:
            self.preparar(d, APAGADO)
            rc, out = ejecutar("proyecto")
            self.assertEqual(rc, 0)
            self.assertIn("está apagada", out)

    def test_apuntar_lo_visto_dentro(self):
        with carpeta() as d:
            fs = self.preparar(d)
            bar = next(f for f in fs if f["nombre"] == "Bar Pequeño")
            antes = bar["proyecto"]
            rc, out = ejecutar("proyecto", bar["id"], "--empleados", "12", "--sedes", "2", "--programa", "TPV Uno",
                               "--proceso", "pedidos a proveedores por teléfono", "--json")
            self.assertEqual(rc, 0)
            datos = json.loads(out)
            self.assertEqual(set(datos["apuntado"]), {"empleados", "sedes", "programas", "procesos"})
            g = next(f for f in comun.cargar_fichas() if f["id"] == bar["id"])
            self.assertEqual((g["empleados"], g["sedes"], g["programas"], g["procesos"]),
                             (12, 2, ["TPV Uno"], ["pedidos a proveedores por teléfono"]))
            self.assertEqual(g["procedencia"]["empleados"][-1]["fuente"], "manual")
            self.assertGreater(g["proyecto"], antes)
            ejecutar("proyecto", bar["id"], "--proceso", "Pedidos a proveedores por teléfono", "--proceso", "turnos en papel")
            g = next(f for f in comun.cargar_fichas() if f["id"] == bar["id"])
            self.assertEqual(g["procesos"], ["pedidos a proveedores por teléfono", "turnos en papel"])      # se suman, sin repetir

    def test_tramo_de_linkedin(self):
        self.assertEqual(puntuar.rango_empleados("11-50"), (11, 50))
        self.assertEqual(puntuar.rango_empleados("de 51 a 200 empleados"), (51, 200))
        for malo in ("14", "muchos", "50-11", None):
            self.assertIsNone(puntuar.rango_empleados(malo))
        with carpeta() as d:
            fs = self.preparar(d)
            bar = next(f for f in fs if f["nombre"] == "Bar Pequeño")
            rc, _ = ejecutar("proyecto", bar["id"], "--empleados", "11-50", "--url", "https://www.linkedin.com/company/bar-example", "--de-buscador")
            self.assertEqual(rc, 0)
            g = next(f for f in comun.cargar_fichas() if f["id"] == bar["id"])
            self.assertEqual((g["empleados"], g["empleados_rango"], g["procedencia"]["empleados"][-1]["metodo"]), (30, "11-50", "llm"))
            self.assertIn("Trabajan entre 11 y 50 personas, según LinkedIn: hay tamaño para un proyecto mayor.", g["proyecto_razones"])
            ejecutar("proyecto", bar["id"], "--empleados", "9")                    # el dato exacto quita el tramo
            g = next(f for f in comun.cargar_fichas() if f["id"] == bar["id"])
            self.assertNotIn("empleados_rango", g)

    def test_faltan_da_el_enlace_de_linkedin(self):
        con_pagina = ficha("Asesoría Con Página", municipio="Madrid", redes={"linkedin": "https://www.linkedin.com/company/asesoria-ejemplo/?trk=x"})
        de_persona = ficha("Despacho Persona", municipio="Madrid", redes={"linkedin": "https://www.linkedin.com/in/alguien"})
        self.assertEqual(puntuar.enlace_linkedin(con_pagina), ("https://www.linkedin.com/company/asesoria-ejemplo/", "pagina"))
        url, tipo = puntuar.enlace_linkedin(de_persona)                       # un perfil de persona no se usa: se busca la empresa
        self.assertEqual(tipo, "busqueda")
        self.assertTrue(url.startswith("https://www.linkedin.com/search/results/companies/?keywords=Despacho+Persona+Madrid"))
        fs = [con_pagina, de_persona, cifra(ficha("Ya Sabida"), "empleados", 20), ficha("Autónoma", es_persona_fisica=True),
              ficha("Por concretar (vía Pepe)", conocido={"contacto": "Pepe", "concretado": False}), ficha("Baja", no_contactar=True)]
        self.assertEqual({x["nombre"] for x in puntuar.faltan_empleados(fs)}, {"Asesoría Con Página", "Despacho Persona"})
        with carpeta() as d:
            self.preparar(d)
            rc, out = ejecutar("proyecto", "--faltan")
            self.assertEqual(rc, 0)
            self.assertIn("linkedin.com/search/results/companies", out)
            self.assertNotIn("Clínica Grande", out)                           # esa ya tiene plantilla

    def test_lote(self):
        with carpeta() as d:
            fs = self.preparar(d)
            bar, ase = (next(f for f in fs if f["nombre"] == n) for n in ("Bar Pequeño", "Asesoría Media"))
            lote = [{"id": bar["id"], "empleados": "11-50", "url": "https://www.linkedin.com/company/bar-example"},
                    {"id": ase["id"], "empleados": 40, "sedes": 2, "programas": "A3"},
                    {"id": "cz_noexiste", "empleados": 5}, {"id": bar["id"], "empleados": "un montón"}, {"empleados": 3}]
            p = d / "lote.json"
            p.write_text(json.dumps(lote, ensure_ascii=False), encoding="utf-8")
            rc, out = ejecutar("proyecto", "--lote", str(p), "--json")
            datos = json.loads(out)
            self.assertEqual((rc, len(datos["apuntados"]), len(datos["fallos"])), (0, 2, 3))
            g = {f["nombre"]: f for f in comun.cargar_fichas()}
            self.assertEqual((g["Bar Pequeño"]["empleados_rango"], g["Asesoría Media"]["empleados"], g["Asesoría Media"]["programas"]),
                             ("11-50", 40, ["A3"]))
            self.assertIn("según LinkedIn", " ".join(g["Bar Pequeño"]["proyecto_razones"]))
            self.assertEqual(ejecutar("proyecto", "--lote", "/no/existe.json")[0], 1)

    def test_ver_una_ficha_y_usos_incorrectos(self):
        with carpeta() as d:
            fs = self.preparar(d)
            rc, out = ejecutar("proyecto", fs[2]["id"])
            self.assertEqual(rc, 0)
            self.assertIn("Por preguntar dentro", out)
            self.assertEqual(ejecutar("proyecto", "cz_noexiste")[0], 2)
            self.assertEqual(ejecutar("proyecto", "--empleados", "5")[0], 1)
            rc, out = ejecutar("proyecto", fs[2]["id"], "--empleados", "muchos")
            self.assertEqual(rc, 1)
            self.assertIn("No he apuntado nada", out)
        with carpeta():
            self.assertEqual(ejecutar("proyecto")[0], 2)

    def test_puntuar_lo_menciona_y_cz_la_registra(self):
        with carpeta() as d:
            self.preparar(d)
            rc, out = ejecutar("puntuar")
            self.assertIn("Siguiente proyecto (nota aparte): 1 de 3 fichas con 60 o más", out)
        import cz
        self.assertEqual(cz.ORDEN_MODULO.get("proyecto"), "puntuar")

    def test_el_gate_pide_procedencia_a_las_cifras(self):
        f = cifra(ficha(), "empleados", 14)
        self.assertEqual(check.problema_procedencia(f, "empleados", "14"), "")
        g = ficha(empleados=14, sedes=2)
        campos = dict(check.valores_con_dato(g))
        self.assertEqual((campos["empleados"], campos["sedes"]), ("14", "2"))
        self.assertIn("sin procedencia", check.problema_procedencia(g, "empleados", "14"))


if __name__ == "__main__":
    unittest.main()
