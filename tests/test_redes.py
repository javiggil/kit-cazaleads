"""Pruebas de scripts/redes.py, sin red y sin Sherlock de verdad: usuarios que salen de cada ficha, variantes del
nombre del dueño, el control que quita las webs que dicen «sí» a todo, la doble pasada, qué fichas se miran y el
recorrido entero con un Sherlock de mentira. Datos inventados.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_redes -v
"""
import json
import os
import pathlib
import stat
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import redes as R  # noqa: E402


def ficha(nombre, **campos):
    f = comun.ficha_nueva(nombre)
    f.update({"id": comun.id_estable(nombre), "municipio": "Teruel", "puntuacion": 50})
    f.update(campos)
    return f


class TestUsuarios(unittest.TestCase):
    def test_usuario_de_url(self):
        self.assertEqual(R.usuario_de_url("instagram", "https://www.instagram.com/Pelu.Inventada/"), "pelu.inventada")
        self.assertEqual(R.usuario_de_url("tiktok", "https://www.tiktok.com/@pelu_inv"), "pelu_inv")
        self.assertEqual(R.usuario_de_url("youtube", "https://youtube.com/@canalinv"), "canalinv")
        self.assertIsNone(R.usuario_de_url("youtube", "https://youtube.com/channel/UC123"))
        self.assertIsNone(R.usuario_de_url("facebook", "https://facebook.com/profile.php"))
        self.assertIsNone(R.usuario_de_url("linkedin", "https://linkedin.com/company/inventada"))
        self.assertIsNone(R.usuario_de_url("instagram", ""))

    def test_variantes_del_nombre(self):
        self.assertEqual(R.candidatos_por_nombre("Lucía Inventada"), ["luciainventada", "lucia_inventada", "lucia.inventada"])
        # tres palabras: añade la variante con los dos apellidos, y corta en el máximo
        self.assertEqual(R.candidatos_por_nombre("Lucía Inventada Ficticia"),
                         ["luciainventada", "luciainventadaficticia", "lucia_inventada"])
        # BORME: APELLIDO APELLIDO NOMBRE
        self.assertEqual(R.candidatos_por_nombre("INVENTADA FICTICIA LUCIA")[0], "luciainventada")
        self.assertEqual(R.candidatos_por_nombre("María de la Prueba")[0], "mariaprueba")
        self.assertEqual(R.candidatos_por_nombre("Lucía"), [])
        self.assertEqual(R.candidatos_por_nombre(""), [])

    def test_usuarios_de_ficha_en_orden_y_sin_repetir(self):
        f = ficha("Pelu Inventada", redes={"instagram": "https://instagram.com/lucia_inventada"},
                  decisor={"nombre": "Lucía Inventada", "cargo": "dueña", "url": "", "fuente": "web"})
        us = R.usuarios_de_ficha(f, usuarios_tuyos=["@Otra.Cuenta"])
        self.assertEqual([(u["usuario"], u["origen"]) for u in us],
                         [("otra.cuenta", "tuyo"), ("lucia_inventada", "negocio"), ("luciainventada", "nombre"),
                          ("lucia.inventada", "nombre")])
        self.assertEqual([u["origen"] for u in R.usuarios_de_ficha(f, por_nombre=False)], ["negocio"])

    def test_dueno_de_la_lista_de_cercania(self):
        f = ficha("Taller Inventado", conocido={"contacto": "mi primo", "dueno": "Pedro Ficticio", "concretado": True})
        self.assertEqual(R.nombre_dueno(f), ("Pedro Ficticio", "lista de cercanía"))


class TestSalidaDeSherlock(unittest.TestCase):
    def test_lee_csv_y_quita_linkedin(self):
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(tmp, "uno.csv").write_text(
                "username,name,url_main,url_user,exists,http_status,response_time_s\n"
                "uno,TikTok,https://tiktok.com,https://www.tiktok.com/@uno,Claimed,200,0.1\n"
                "uno,LinkedIn,https://linkedin.com,https://linkedin.com/in/uno,Claimed,200,0.1\n"
                "uno,GitHub,https://github.com,https://github.com/uno,Available,404,0.1\n", encoding="utf-8")
            res = R._leer_salida(tmp, ["uno", "dos"], "")
        self.assertEqual(res["uno"], [{"red": "TikTok", "url": "https://www.tiktok.com/@uno"}])
        self.assertEqual(res["dos"], [])

    def test_sin_csv_lee_las_lineas(self):
        salida = "[*] Checking username uno on:\n[+] TikTok: https://www.tiktok.com/@uno\n" \
                 "[*] Checking username dos on:\n[+] GitHub: https://github.com/dos\n"
        with tempfile.TemporaryDirectory() as tmp:
            res = R._leer_salida(tmp, ["uno", "dos"], salida)
        self.assertEqual(res["uno"][0]["red"], "TikTok")
        self.assertEqual(res["dos"][0]["url"], "https://github.com/dos")

    def test_control_quita_las_webs_que_dicen_si_a_todo(self):
        res = {"uno": [{"red": "TikTok", "url": "a"}, {"red": "Spotify", "url": "b"}],
               "czqcontrol": [{"red": "Spotify", "url": "c"}]}
        limpio, falsas = R.quitar_las_que_dicen_si_a_todo(res, "czqcontrol")
        self.assertEqual(falsas, ["Spotify"])
        self.assertEqual(limpio, {"uno": [{"red": "TikTok", "url": "a"}]})


SHERLOCK_FALSO = textwrap.dedent('''\
    #!/usr/bin/env python3
    """Sherlock de mentira: 'pelu_inv' existe en TikTok y GitHub; GitHub solo en la primera pasada (inestable);
    Spotify dice que sí a todo."""
    import os, sys
    args = sys.argv[1:]
    if args == ["--version"]:
        print("Sherlock v9.9.9"); sys.exit(0)
    carpeta = args[args.index("--folderoutput") + 1]
    sitios = [args[i + 1] for i, a in enumerate(args) if a == "--site"]
    usuarios = []
    for a in args:
        if a.startswith("--"):
            break
        usuarios.append(a)
    marca = os.path.join(os.environ["CZ_PRUEBA_DIR"], "pasadas")
    n = int(open(marca).read()) + 1 if os.path.exists(marca) else 1
    open(marca, "w").write(str(n))
    for u in usuarios:
        filas = []
        if u == "pelu_inv":
            filas.append(("TikTok", "https://www.tiktok.com/@pelu_inv"))
            if n == 1:
                filas.append(("GitHub", "https://github.com/pelu_inv"))
        filas.append(("Spotify", "https://open.spotify.com/user/" + u))
        with open(os.path.join(carpeta, u + ".csv"), "w") as fh:
            fh.write("username,name,url_main,url_user,exists,http_status,response_time_s\\n")
            for red, url in filas:
                if sitios and red not in sitios:
                    continue
                fh.write("%s,%s,x,%s,Claimed,200,0.1\\n" % (u, red, url))
''')


class TestRecorrido(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = pathlib.Path(self.tmp.name)
        prog = d / "sherlock"
        prog.write_text(SHERLOCK_FALSO, encoding="utf-8")
        prog.chmod(prog.stat().st_mode | stat.S_IEXEC)
        self.env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": str(d / "leads"), "CAZALEADS_SHERLOCK": str(prog),
                                                "CZ_PRUEBA_DIR": str(d)})
        self.env.start()
        self.fichas = [
            ficha("Pelu Inventada", puntuacion=80, redes={"instagram": "https://instagram.com/pelu_inv",
                                                          "tiktok": "https://www.tiktok.com/@pelu_inv"}),
            ficha("Bar Sin Nada", puntuacion=95),
            ficha("Tienda Vetada", puntuacion=99, no_contactar=True, redes={"instagram": "https://instagram.com/vetada"}),
            ficha("Por Concretar", conocido={"contacto": "Ana", "concretado": False},
                  redes={"instagram": "https://instagram.com/porconcretar"}),
        ]
        comun.guardar_fichas(self.fichas)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_pendientes(self):
        sel = R.pendientes(comun.cargar_fichas())
        self.assertEqual([f["nombre"] for f in sel], ["Pelu Inventada"])

    def test_doble_pasada_con_control(self):
        res, error, quitadas = R.ejecutar(["pelu_inv"])
        self.assertEqual(error, "")
        self.assertEqual(res["pelu_inv"], [{"red": "TikTok", "url": "https://www.tiktok.com/@pelu_inv"}])
        self.assertIn("Spotify", quitadas)   # dice que sí al usuario inventado
        self.assertIn("GitHub", quitadas)    # no lo repitió en la segunda pasada

    def test_recorrido_guarda_con_procedencia_y_no_repite_lo_conocido(self):
        res = R.mirar()
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["resultados"]), 1)
        f = next(x for x in comun.cargar_fichas() if x["nombre"] == "Pelu Inventada")
        rd = f["redes_encontradas"]
        # el TikTok ya estaba en la ficha: no sale como nuevo
        self.assertEqual(rd["perfiles"], [])
        self.assertEqual(rd["usuarios"][0]["origen"], "negocio")
        self.assertEqual(f["procedencia"]["redes_encontradas"][-1]["fuente"], "sherlock")
        # ya mirada: la siguiente vez no se repite
        self.assertEqual(R.mirar()["resultados"], [])

    def test_ficha_concreta_con_usuario_tuyo(self):
        f = next(x for x in self.fichas if x["nombre"] == "Bar Sin Nada")
        res = R.mirar(f["id"], usuarios_tuyos=["pelu_inv"], guardar=False)
        r = res["resultados"][0]
        self.assertEqual(r["perfiles"][0]["origen"], "tuyo")
        self.assertEqual(r["perfiles"][0]["confianza"], "media")
        self.assertNotIn("redes_encontradas", next(x for x in comun.cargar_fichas() if x["id"] == f["id"]))

    def test_no_contactar_no_se_mira(self):
        f = next(x for x in self.fichas if x["nombre"] == "Tienda Vetada")
        res = R.mirar(f["id"], usuarios_tuyos=["vetada"])
        self.assertIn("no contactar", res["error"])

    def test_sin_sherlock_explica_y_da_enlaces(self):
        with mock.patch.dict(os.environ, {"CAZALEADS_SHERLOCK": "/no/existe"}):
            res = R.mirar()
        self.assertTrue(res["sin_sherlock"])
        self.assertIn("pipx install sherlock-project", R.texto_resultado(res))
        self.assertTrue(res["a_mano"][0]["enlaces"][0][1].startswith("https://www.google.com/search?q="))

    def test_no_sale_en_las_exportaciones(self):
        R.mirar()
        import pipeline
        cols = " ".join(getattr(pipeline, "COLUMNAS_CSV", []))
        self.assertNotIn("redes_encontradas", cols)

    def test_cli(self):
        import io
        from contextlib import redirect_stdout
        import argparse
        p = argparse.ArgumentParser()
        sub = p.add_subparsers(dest="orden")
        R.registrar(sub)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = p.parse_args(["redes", "--json"]).func(p.parse_args(["redes", "--json"]))
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue())["resultados"][0]["nombre"], "Pelu Inventada")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(p.parse_args(["redes", "--usuario", "x"]).func(p.parse_args(["redes", "--usuario", "x"])), 1)


if __name__ == "__main__":
    unittest.main()
