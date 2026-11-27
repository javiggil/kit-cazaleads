"""Pruebas de scripts/verificar_email.py, sin red de Internet.

Respuestas reales de DNS sobre HTTPS (Cloudflare) y un recorte de la lista de desechables, grabadas en
tests/datos/verificar_email/ (solo dominios públicos, ningún dato de personas). La capa SMTP se prueba
contra un servidor falso en 127.0.0.1 (socket local, no sale a ninguna red). La red de verdad se
sustituye por RedFalsa, que además falla si el módulo pide una URL que no esperaba.
Ejecutar: cd cazaleads && python3 -m unittest tests.test_verificar_email -v
"""
import json
import os
import pathlib
import socket
import socketserver
import sys
import tempfile
import threading
import unittest
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
import comun  # noqa: E402
import verificar_email as ve  # noqa: E402

DATOS = RAIZ / "tests" / "datos" / "verificar_email"


def _f(nombre):
    return (DATOS / nombre).read_text(encoding="utf-8")


def doh_json(mx=None, status=0, a=None):
    """Respuesta DoH mínima fabricada (solo para casos que no hay forma de grabar, como un MX a 127.0.0.1)."""
    resp = {"Status": status, "Answer": []}
    for pref, host in mx or []:
        resp["Answer"].append({"name": "x", "type": 15, "TTL": 60, "data": "%d %s" % (pref, host)})
    for ip in a or []:
        resp["Answer"].append({"name": "x", "type": 1, "TTL": 60, "data": ip})
    if not resp["Answer"]:
        del resp["Answer"]
    return json.dumps(resp)


class RedFalsa:
    """Sustituye comun.http_get. `dns` = {(dominio, tipo): texto json}; `lista` = texto de desechables o None."""

    def __init__(self, dns=None, lista=None, caida=False):
        self.dns = dns or {}
        self.lista = lista
        self.caida = caida
        self.urls = []

    def __call__(self, url, **kw):
        self.urls.append((url, kw.get("params")))
        if self.caida:
            return comun.Respuesta(ok=False, error="sin conexión", url=url)
        if "disposable" in url:
            if self.lista is None:
                return comun.Respuesta(ok=False, status=404, error="HTTP 404", url=url)
            return comun.Respuesta(ok=True, status=200, texto=self.lista, url=url)
        if "cloudflare-dns.com" in url or "dns.google" in url:
            p = kw.get("params") or {}
            clave = (p.get("name"), p.get("type"))
            if clave not in self.dns:
                raise AssertionError("consulta DNS no esperada: %r" % (clave,))
            return comun.Respuesta(ok=True, status=200, texto=self.dns[clave], url=url)
        raise AssertionError("URL no esperada: %s" % url)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._env = mock.patch.dict(os.environ, {"CAZALEADS_DIR": self._tmp.name})
        self._env.start()
        ve._reset()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def con_red(self, red):
        p = mock.patch.object(comun, "http_get", red)
        p.start()
        self.addCleanup(p.stop)
        return red


DNS_REAL = {
    ("casadellibro.com", "MX"): _f("doh-mx-casadellibro.json"),
    ("example.com", "MX"): _f("doh-mx-nulo-example.json"),
    ("dominio-que-no-existe-zz93k1.com", "MX"): _f("doh-mx-nxdomain.json"),
    ("www.example.com", "MX"): _f("doh-mx-nodata-www-example.json"),
    ("www.example.com", "A"): _f("doh-a-www-example.json"),
}


class TestSintaxis(unittest.TestCase):
    def test_validos(self):
        for e in ("ana@casadellibro.com", "a.b+c@sub.dominio.es", "<mailto:Ana@Ejemplo.ES?subject=hola>"):
            ok, _, _, _ = ve.comprobar_sintaxis(e)
            self.assertTrue(ok, e)

    def test_dominio_en_minusculas_y_limpio(self):
        self.assertEqual(ve.limpiar_email("<mailto:Ana@Ejemplo.ES?subject=x>"), "Ana@ejemplo.es")

    def test_invalidos(self):
        for e in ("", "sin-arroba", "a@@b.es", "a..b@x.es", ".a@x.es", "a@x", "a@-x.es", "a@x.c", "a b@x.es",
                  "a@x.es" + "m" * 260, ("x" * 65) + "@x.es", "a@x.123"):
            self.assertFalse(ve.comprobar_sintaxis(e)[0], e)

    def test_idn_pasa_a_punycode(self):
        ok, _, _, dom = ve.comprobar_sintaxis("info@cañon.es")
        self.assertTrue(ok)
        self.assertEqual(dom, "xn--caon-hqa.es")


class TestDesechable(Base):
    def test_lista_descargada_y_subdominios(self):
        self.con_red(RedFalsa(lista=_f("disposable-recorte.conf")))
        self.assertTrue(ve.es_desechable("mailinator.com"))
        self.assertTrue(ve.es_desechable("buzon.mailinator.com"))       # subdominio de un desechable
        self.assertFalse(ve.es_desechable("casadellibro.com"))
        self.assertIn("descargada", ve.cargar_desechables()[1])

    def test_respaldo_empaquetado_si_no_hay_red(self):
        self.con_red(RedFalsa(lista=None))
        self.assertTrue(ve.es_desechable("yopmail.com"))
        self.assertFalse(ve.es_desechable("casadellibro.com"))
        self.assertIn("mínima", ve.cargar_desechables()[1])

    def test_pagina_de_error_no_se_toma_por_lista(self):
        self.con_red(RedFalsa(lista="<html>404</html>\nNot Found\n"))
        self.assertIn("mínima", ve.cargar_desechables()[1])

    def test_sin_descarga_no_pide_nada(self):
        red = self.con_red(RedFalsa(lista=_f("disposable-recorte.conf")))
        self.assertTrue(ve.es_desechable("yopmail.com", descargar=False))
        self.assertEqual(red.urls, [])


class TestRol(unittest.TestCase):
    def test_roles(self):
        for e in ("info@x.es", "Contacto@x.es", "administracion2@x.es", "hola", "ventas+web@x.es",
                  "atención@x.es", "reservas@x.es", "dpo@x.es"):
            self.assertTrue(ve.es_rol(e), e)

    def test_personas(self):
        for e in ("ana.garcia@x.es", "jlopez@x.es", "maria@x.es"):
            self.assertFalse(ve.es_rol(e), e)


class TestMX(Base):
    def test_mx_real_ordenado_y_proveedor(self):
        self.con_red(RedFalsa(DNS_REAL))
        r = ve.consultar_mx("casadellibro.com")
        self.assertEqual(r["estado"], "ok")
        prefs = [p for p, _ in r["mx"]]
        self.assertEqual(prefs, sorted(prefs))
        self.assertEqual(ve.proveedor_de_mx(r["mx"]), "iberlayer")

    def test_mx_nulo_no_cuenta(self):
        self.con_red(RedFalsa(DNS_REAL))
        r = ve.consultar_mx("example.com")
        self.assertEqual(r["estado"], "mx-nulo")
        self.assertEqual(r["mx"], [])

    def test_nxdomain(self):
        self.con_red(RedFalsa(DNS_REAL))
        r = ve.consultar_mx("dominio-que-no-existe-zz93k1.com")
        self.assertEqual(r["estado"], "sin-mx")
        self.assertTrue(r["nxdomain"])

    def test_sin_mx_pero_con_a_es_implicito(self):
        self.con_red(RedFalsa(DNS_REAL))
        r = ve.consultar_mx("www.example.com")
        self.assertEqual(r["estado"], "mx-implicito")

    def test_red_caida_no_es_sin_mx(self):
        self.con_red(RedFalsa(caida=True))
        r = ve.consultar_mx("casadellibro.com")
        self.assertEqual(r["estado"], "error")

    def test_cache_en_memoria_una_consulta_por_dominio(self):
        red = self.con_red(RedFalsa(DNS_REAL))
        ve.consultar_mx("casadellibro.com")
        ve.consultar_mx("casadellibro.com")
        self.assertEqual(len(red.urls), 1)

    def test_doh_pide_json_sin_cabeceras_falsas(self):
        capt = {}

        def red(url, **kw):
            capt.update(kw)
            return comun.Respuesta(ok=True, status=200, texto=DNS_REAL[("casadellibro.com", "MX")], url=url)
        self.con_red(red)
        ve.consultar_mx("casadellibro.com")
        self.assertEqual(capt["cabeceras"], {"Accept": "application/dns-json"})
        self.assertFalse(capt["robots"])


class TestSugerencia(unittest.TestCase):
    def test_typos(self):
        self.assertEqual(ve.sugerir_dominio("gmial.com"), "gmail.com")
        self.assertEqual(ve.sugerir_dominio("hotmial.com"), "hotmail.com")
        self.assertEqual(ve.sugerir_dominio("casadellibro.com"), "")
        self.assertEqual(ve.sugerir_dominio("gmail.com"), "")


class TestCascada(Base):
    def setUp(self):
        super().setUp()
        self.red = self.con_red(RedFalsa(DNS_REAL, lista=_f("disposable-recorte.conf")))

    def test_sintaxis_corta_sin_red(self):
        r = ve.verificar_email("esto no es un email")
        self.assertEqual(r["estado"], "sintaxis-invalida")
        self.assertEqual(r["capas"], ["sintaxis"])
        self.assertEqual(self.red.urls, [])

    def test_desechable_corta_antes_del_dns(self):
        r = ve.verificar_email("x@mailinator.com")
        self.assertEqual(r["estado"], "desechable")
        self.assertFalse(any("cloudflare" in u for u, _ in self.red.urls))

    def test_sin_mx(self):
        r = ve.verificar_email("ana@dominio-que-no-existe-zz93k1.com")
        self.assertEqual(r["estado"], "sin-MX")
        self.assertIn("NXDOMAIN", r["motivo"])

    def test_mx_nulo_es_sin_mx(self):
        self.assertEqual(ve.verificar_email("ana@example.com")["estado"], "sin-MX")

    def test_rol_sin_mx_gana_lo_invalido(self):
        self.assertEqual(ve.verificar_email("info@example.com")["estado"], "sin-MX")

    def test_rol_con_mx(self):
        r = ve.verificar_email("info@casadellibro.com")
        self.assertEqual(r["estado"], "rol-generico")
        self.assertIn("mx", r["capas"])
        self.assertNotIn("smtp", r["capas"])

    def test_persona_con_mx_es_probable(self):
        r = ve.verificar_email("ana.lopez@casadellibro.com")
        self.assertEqual(r["estado"], "probable")
        self.assertEqual(r["proveedor"], "iberlayer")
        self.assertFalse(r["smtp"])

    def test_gratuito_queda_probable_con_nota(self):
        self.red.dns[("gmail.com", "MX")] = doh_json(mx=[(10, "alt1.gmail-smtp-in.l.google.com.")])
        r = ve.verificar_email("ana@gmail.com", smtp=True)
        self.assertEqual(r["estado"], "probable")
        self.assertFalse(r["smtp"])
        self.assertTrue(any("personal" in n for n in r["notas"]))

    def test_red_dns_caida_es_sin_comprobar(self):
        self.red.caida = True
        r = ve.verificar_email("ana@casadellibro.com")
        self.assertEqual(r["estado"], "sin-comprobar")
        self.assertIn("DNS", r["motivo"])

    def test_estados_siempre_dentro_del_contrato(self):
        for e in ("x", "a@mailinator.com", "ana@casadellibro.com", "info@casadellibro.com", "a@example.com"):
            self.assertIn(ve.verificar_email(e)["estado"], ve.ESTADOS)

    def test_no_lanza_con_basura(self):
        for basura in (None, 12, "", "\x00@\x00", {"a": 1}):
            self.assertIn(ve.verificar_email(basura)["estado"], ve.ESTADOS)


class TestClasificarRcpt(unittest.TestCase):
    def test_tabla(self):
        casos = [
            (250, "2.1.5 Ok", "acepta"),
            (550, "5.1.1 The email account that you tried to reach does not exist", "rechazado"),
            (550, "5.1.1 <x@y.es>: Recipient address rejected: User unknown in virtual mailbox table", "rechazado"),
            (451, "4.7.1 Greylisted, please try again in 300 seconds", "temporal"),
            (550, "Recipient address rejected: Greylisted for 5 minutes", "temporal"),
            (421, "4.3.2 service shutting down", "temporal"),
            (550, "5.7.1 Service unavailable; client host blocked using Spamhaus", "bloqueo"),
            (554, "5.7.1 Relay access denied", "bloqueo"),
            (550, "Cannot find your reverse hostname, please set up PTR", "bloqueo"),
            (550, "5.2.1 The email account is disabled", "deshabilitado"),
            (552, "5.2.2 Mailbox full, quota exceeded", "lleno"),
            (550, "the user you are trying to contact is receiving mail at a rate that prevents additional messages",
             "acepta"),
            (550, "5.0.0 cosa rara que no sé interpretar", "no-concluyente"),
        ]
        for cod, txt, esperado in casos:
            self.assertEqual(ve.clasificar_rcpt(cod, txt)[0], esperado, "%s %s" % (cod, txt))


# --- servidor SMTP falso en 127.0.0.1 --------------------------------------------------------------

class _Manejador(socketserver.StreamRequestHandler):
    def _r(self, linea):
        self.wfile.write((linea + "\r\n").encode())
        self.wfile.flush()

    def handle(self):
        cfg = self.server.cfg
        cfg["conexiones"] += 1
        self._r("220 falso.local ESMTP")
        while True:
            linea = self.rfile.readline()
            if not linea:
                return
            t = linea.decode("utf-8", "replace").strip()
            cfg["comandos"].append(t)
            u = t.upper()
            if u.startswith("EHLO"):
                cfg["ehlo"] = t.split(" ", 1)[1] if " " in t else ""
                self._r("250 falso.local")
            elif u.startswith("HELO"):
                self._r("250 falso.local")
            elif u.startswith("MAIL"):
                self._r("250 2.1.0 Ok")
            elif u.startswith("RCPT"):
                dest = t[t.index("<") + 1:t.index(">")].lower()
                local = dest.split("@")[0]
                cfg["rcpt"].append(dest)
                modo = cfg["modo"]
                if modo == "catchall":
                    self._r("250 2.1.5 Ok")
                elif modo == "greylist":
                    self._r("451 4.7.1 Greylisted, try again later")
                elif local in cfg["existentes"]:
                    self._r("250 2.1.5 Ok")
                else:
                    self._r("550 5.1.1 <%s>: Recipient address rejected: User unknown" % dest)
            elif u.startswith("QUIT"):
                self._r("221 2.0.0 Bye")
                return
            elif u.startswith("DATA"):
                cfg["data"] += 1
                self._r("354 go")
            else:
                self._r("500 no")


class _Servidor(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class TestSMTP(Base):
    def levantar(self, modo="normal", existentes=("ana",)):
        srv = _Servidor(("127.0.0.1", 0), _Manejador)
        srv.cfg = {"modo": modo, "existentes": set(existentes), "rcpt": [], "comandos": [], "conexiones": 0,
                   "data": 0, "ehlo": None}
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def verificar(self, srv, correo, dominio="falso.test", **kw):
        puerto = srv.server_address[1]
        dns = dict(DNS_REAL)
        dns[(dominio, "MX")] = doh_json(mx=[(10, "127.0.0.1")])
        self.con_red(RedFalsa(dns, lista=_f("disposable-recorte.conf")))
        return ve.verificar_email(correo, smtp=True, puerto=puerto, pausa=0, timeout=3, **kw)

    def test_buzon_que_existe(self):
        srv = self.levantar()
        r = self.verificar(srv, "ana@falso.test")
        self.assertEqual(r["estado"], "valido-smtp")
        self.assertTrue(r["smtp"])
        # primero la sonda con usuario aleatorio de 15 caracteres, luego el correo real
        self.assertEqual(len(srv.cfg["rcpt"]), 2)
        self.assertEqual(len(srv.cfg["rcpt"][0].split("@")[0]), 15)
        self.assertEqual(srv.cfg["rcpt"][1], "ana@falso.test")

    def test_no_envia_nada(self):
        srv = self.levantar()
        self.verificar(srv, "ana@falso.test")
        self.assertEqual(srv.cfg["data"], 0)
        self.assertFalse([c for c in srv.cfg["comandos"] if c.upper().startswith("DATA")])
        self.assertTrue(srv.cfg["comandos"][-1].upper().startswith("QUIT"))

    def test_mail_from_nulo_y_ehlo_real(self):
        srv = self.levantar()
        with mock.patch.object(ve.socket, "getfqdn", return_value="equipo-de-ana.local"):
            self.verificar(srv, "ana@falso.test")
        self.assertEqual(srv.cfg["ehlo"], "equipo-de-ana.local")
        mails = [c for c in srv.cfg["comandos"] if c.upper().startswith("MAIL")]
        self.assertEqual(mails[0].replace(" ", "").upper(), "MAILFROM:<>")
        self.assertNotIn("gmail", " ".join(srv.cfg["comandos"]).lower())

    def test_ehlo_forzado(self):
        srv = self.levantar()
        self.verificar(srv, "ana@falso.test", ehlo="mi.nombre.es")
        self.assertEqual(srv.cfg["ehlo"], "mi.nombre.es")

    def test_buzon_rechazado(self):
        srv = self.levantar()
        r = self.verificar(srv, "nadie@falso.test")
        self.assertEqual(r["estado"], "sin-comprobar")
        self.assertTrue(r["rechazado"])
        self.assertIn("no existe", r["motivo"])

    def test_catch_all_no_mira_el_buzon_real(self):
        srv = self.levantar(modo="catchall")
        r = self.verificar(srv, "ana@falso.test")
        self.assertEqual(r["estado"], "catch-all")
        self.assertEqual(len(srv.cfg["rcpt"]), 1)       # solo la sonda aleatoria

    def test_greylisting_no_concluye(self):
        srv = self.levantar(modo="greylist")
        r = self.verificar(srv, "ana@falso.test")
        self.assertEqual(r["estado"], "probable")
        self.assertTrue(any("no concluyente" in n for n in r["notas"]))

    def test_rol_sigue_siendo_rol(self):
        srv = self.levantar(existentes=("info",))
        r = self.verificar(srv, "info@falso.test")
        self.assertEqual(r["estado"], "rol-generico")
        self.assertTrue(r["smtp"])

    def test_rol_en_catch_all_sale_catch_all(self):
        srv = self.levantar(modo="catchall")
        self.assertEqual(self.verificar(srv, "info@falso.test")["estado"], "catch-all")

    def test_smtp_apagado_por_defecto_no_abre_sockets(self):
        srv = self.levantar()
        dns = dict(DNS_REAL)
        dns[("falso.test", "MX")] = doh_json(mx=[(10, "127.0.0.1")])
        self.con_red(RedFalsa(dns, lista=_f("disposable-recorte.conf")))
        r = ve.verificar_email("ana@falso.test", puerto=srv.server_address[1])
        self.assertEqual(r["estado"], "probable")
        self.assertEqual(srv.cfg["conexiones"], 0)

    def test_puerto_cerrado_se_dice_y_se_sigue(self):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        libre = s.getsockname()[1]
        s.close()
        dns = dict(DNS_REAL)
        for d in ("uno.test", "dos.test", "tres.test"):
            dns[(d, "MX")] = doh_json(mx=[(10, "127.0.0.1")])
        self.con_red(RedFalsa(dns, lista=_f("disposable-recorte.conf")))
        fichas = [{"id": "cz_%d" % i, "email": "ana@%s.test" % n, "email_estado": "", "confianza": {"email": 0.8}}
                  for i, n in enumerate(("uno", "dos", "tres"))]
        resumen = ve.verificar_fichas(fichas, smtp=True, puerto=libre, pausa=0, timeout=2)
        self.assertEqual(resumen["verificadas"], 3)                    # se siguió
        self.assertTrue(all(f["email_estado"] == "probable" for f in fichas))
        self.assertTrue(any("puerto 25" in a for a in resumen["avisos"]))
        self.assertTrue(ve._ESTADO["puerto25_bloqueado"])
        # tras el segundo fallo seguido ya no se intenta abrir más
        self.assertTrue(any("bloqueado" in n for n in fichas[2]["email_verificacion"]["notas"]))

    def test_tope_de_sondeos(self):
        srv = self.levantar(existentes=("ana",))
        puerto = srv.server_address[1]
        dns = dict(DNS_REAL)
        for n in ("uno", "dos", "tres"):
            dns[(n + ".test", "MX")] = doh_json(mx=[(10, "127.0.0.1")])
        self.con_red(RedFalsa(dns, lista=_f("disposable-recorte.conf")))
        fichas = [{"id": str(i), "email": "ana@%s.test" % n} for i, n in enumerate(("uno", "dos", "tres"))]
        resumen = ve.verificar_fichas(fichas, smtp=True, puerto=puerto, pausa=0, max_smtp=2)
        self.assertEqual(srv.cfg["conexiones"], 2)
        self.assertEqual(sorted(f["email_estado"] for f in fichas), ["probable", "valido-smtp", "valido-smtp"])
        self.assertTrue(any("tope" in a for a in resumen["avisos"]))

    def test_catch_all_se_recuerda_por_dominio(self):
        srv = self.levantar(modo="catchall")
        puerto = srv.server_address[1]
        dns = dict(DNS_REAL)
        dns[("falso.test", "MX")] = doh_json(mx=[(10, "127.0.0.1")])
        self.con_red(RedFalsa(dns, lista=_f("disposable-recorte.conf")))
        fichas = [{"id": "1", "email": "ana@falso.test"}, {"id": "2", "email": "luis@falso.test"}]
        ve.verificar_fichas(fichas, smtp=True, puerto=puerto, pausa=0)
        self.assertEqual([f["email_estado"] for f in fichas], ["catch-all", "catch-all"])
        self.assertEqual(len(srv.cfg["rcpt"]), 1)       # la segunda ficha no repite sonda


class TestFichas(Base):
    def setUp(self):
        super().setUp()
        self.red = self.con_red(RedFalsa(DNS_REAL, lista=_f("disposable-recorte.conf")))

    def ficha(self, email, **extra):
        f = comun.ficha_nueva("Negocio de prueba")
        f["id"] = "cz_%s" % abs(hash(email))
        f["email"] = email
        f["confianza"]["email"] = 0.85
        f.update(extra)
        return f

    def test_actualiza_estado_y_confianza(self):
        a, b, c, d = (self.ficha("ana.lopez@casadellibro.com"), self.ficha("info@casadellibro.com"),
                      self.ficha("x@mailinator.com"), self.ficha("ana@dominio-que-no-existe-zz93k1.com"))
        resumen = ve.verificar_fichas([a, b, c, d])
        self.assertEqual([x["email_estado"] for x in (a, b, c, d)],
                         ["probable", "rol-generico", "desechable", "sin-MX"])
        self.assertEqual(a["confianza"]["email"], 0.70)         # tope de «probable»
        self.assertEqual(b["confianza"]["email"], 0.65)
        self.assertEqual(c["confianza"]["email"], 0.05)
        self.assertEqual(d["confianza"]["email"], 0.0)
        self.assertEqual(resumen["verificadas"], 4)
        self.assertEqual(resumen["por_estado"]["desechable"], 1)

    def test_no_sube_la_confianza_por_encima_de_la_que_tenia(self):
        f = self.ficha("ana.lopez@casadellibro.com")
        f["confianza"]["email"] = 0.4
        ve.verificar_fichas([f])
        self.assertEqual(f["confianza"]["email"], 0.4)

    def test_conserva_campos_desconocidos_y_sin_email(self):
        f = self.ficha("ana.lopez@casadellibro.com", campo_raro={"x": 1})
        g = self.ficha("")
        resumen = ve.verificar_fichas([f, g])
        self.assertEqual(f["campo_raro"], {"x": 1})
        self.assertEqual(g["email_estado"], "")
        self.assertEqual(resumen["sin_email"], 1)

    def test_vigente_no_se_reverifica_y_forzar_si(self):
        f = self.ficha("ana.lopez@casadellibro.com")
        ve.verificar_fichas([f])
        n = len(self.red.urls)
        resumen = ve.verificar_fichas([f])
        self.assertEqual(resumen["saltadas"], 1)
        self.assertEqual(len(self.red.urls), n)
        self.assertEqual(ve.verificar_fichas([f], forzar=True)["verificadas"], 1)

    def test_a_los_91_dias_se_reverifica(self):
        f = self.ficha("ana.lopez@casadellibro.com")
        ve.verificar_fichas([f])
        f["email_verificacion"]["fecha"] = "2020-01-01"
        self.assertEqual(ve.verificar_fichas([f])["verificadas"], 1)

    def test_pedir_smtp_reverifica_lo_hecho_sin_smtp(self):
        f = self.ficha("ana.lopez@casadellibro.com")
        ve.verificar_fichas([f])
        with mock.patch.object(ve, "_sondear", return_value=(None, "sin puerto")) as m:
            resumen = ve.verificar_fichas([f], smtp=True)
        self.assertEqual(resumen["verificadas"], 1)
        self.assertTrue(m.called)

    def test_dns_caido_se_avisa_y_no_hunde_a_nadie(self):
        self.red.caida = True
        f = self.ficha("ana.lopez@casadellibro.com")
        resumen = ve.verificar_fichas([f])
        self.assertTrue(resumen["dns_caido"])
        self.assertEqual(f["email_estado"], "sin-comprobar")
        self.assertEqual(f["confianza"]["email"], 0.5)          # tope de sin-comprobar, no a cero

    def test_cli_guarda_fichas_y_codigo_de_salida(self):
        comun.guardar_fichas([self.ficha("ana.lopez@casadellibro.com"), self.ficha("info@casadellibro.com")])
        import io
        import contextlib
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = ve.main([])
        self.assertEqual(codigo, 0)
        guardadas = comun.cargar_fichas()
        self.assertEqual(sorted(f["email_estado"] for f in guardadas), ["probable", "rol-generico"])
        self.assertIn("Emails: 2 fichas", salida.getvalue())

    def test_cli_json_y_un_correo_suelto(self):
        import io
        import contextlib
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            codigo = ve.main(["--email", "info@casadellibro.com", "--json"])
        self.assertEqual(codigo, 0)
        datos = json.loads(salida.getvalue())
        self.assertEqual(datos["resultado"]["estado"], "rol-generico")
        self.assertEqual(comun.cargar_fichas(), [])

    def test_cli_sin_fichas_no_falla(self):
        import io
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ve.main([]), 0)

    def test_cli_uso_incorrecto_es_1(self):
        import io
        import contextlib
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as c:
                ve.main(["--no-existe"])
        self.assertEqual(c.exception.code, 1)

    def test_cli_dns_caido_sale_2(self):
        self.red.caida = True
        import io
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ve.main(["--email", "ana@casadellibro.com"]), 2)


if __name__ == "__main__":
    unittest.main()
