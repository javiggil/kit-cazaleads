#!/usr/bin/env python3
"""cazaleads · linkedin.py: lee el tamaño de una empresa en su página de LinkedIn, con un Chrome propio y la
sesión del usuario. Solo eso: el tramo de plantilla («11-50 empleados»).

Qué hace
    La nota de «siguiente proyecto» necesita saber cuánta gente trabaja en un negocio, y ninguna fuente abierta
    lo da. La página de empresa de LinkedIn sí. LinkedIn no responde a un programa suelto, así que se hace como
    se lee Instagram en la skill ig-research: un Chrome aparte, abierto con un puerto de control y un perfil
    propio, donde el usuario inicia sesión UNA vez; después este módulo lo conduce.
      linkedin chrome    abre ese Chrome (suelto, sigue abierto al acabar la orden) en la página de inicio de
                         sesión. La contraseña la escribe la persona; aquí no se guarda ni se teclea.
      linkedin estado    dice si el Chrome está abierto y si hay sesión.
      linkedin leer      coge las mejores fichas sin plantilla (puntuar.faltan_empleados), abre de una en una su
                         página de empresa (o la busca por nombre y ciudad), lee el tramo de empleados y lo apunta
                         en la ficha con su procedencia. Al acabar vuelve a puntuar.
    Límites, a propósito:
      - Solo páginas de empresa. Nunca perfiles de personas ni listas de empleados; no guarda ningún nombre.
      - Solo lee: no sigue, no escribe, no manda mensajes ni invitaciones.
      - Como mucho MAX_POR_VEZ empresas por orden y una pausa fija entre una y otra (mínimo PAUSA_MIN segundos).
      - Si LinkedIn pide iniciar sesión, una verificación o un captcha, PARA y lo dice. No lo resuelve.
      - En una búsqueda solo entra si el nombre casa con el de la ficha; con dudas, se salta.
    Las condiciones de uso de LinkedIn prohíben el acceso automatizado. Decisión de producto del 25-nov-2026
    (contratos §8.13): se hace igualmente, a este ritmo y con estos límites, y el riesgo es de la cuenta de
    quien lo usa. La primera vez hay que decírselo.

Uso
    python3 scripts/cz.py linkedin chrome
    python3 scripts/cz.py linkedin estado
    python3 scripts/cz.py linkedin leer [--top 10] [--pausa 8] [--id cz_…] [--sin-guardar] [--json]
    Variables: CAZALEADS_CHROME (ruta del ejecutable de Chrome), CAZALEADS_LINKEDIN_PUERTO (por defecto 9223:
    el 9222 es el del Chrome de Instagram y no se comparte).
    Códigos de salida: 0 leyó algo o no había nada que leer, 2 no hay Chrome o no hay sesión, 1 uso incorrecto.

Cómo está hecho
    Sin dependencias: habla con Chrome por su protocolo de control (CDP) con un cliente WebSocket mínimo escrito
    con la biblioteca estándar. No usa comun.http_get porque no hace peticiones propias: quien navega es el
    navegador del usuario.

De dónde sale
    - El patrón (Chrome con --remote-debugging-port y --user-data-dir, lanzado con nohup, sesión en el perfil) es
      el de la skill ig-research. El código es nuevo.
    - docs/contratos.md §8 decisión 13; references/fuentes.md receta 9.
"""
import argparse
import base64
import difflib
import json
import os
import pathlib
import re
import socket
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

_AQUI = pathlib.Path(__file__).resolve().parent
if str(_AQUI) not in sys.path:
    sys.path.insert(0, str(_AQUI))
import comun  # noqa: E402
import puntuar  # noqa: E402

# ---------------------------------------------------------------------------
# DATOS
# ---------------------------------------------------------------------------

PUERTO_DEFECTO = 9223
PERFIL = pathlib.Path.home() / ".cazaleads" / "chrome-linkedin"
URL_LOGIN = "https://www.linkedin.com/login"
MAX_POR_VEZ = 10             # empresas por orden, como mucho
PAUSA_MIN, PAUSA_DEFECTO = 5.0, 8.0
ESPERA_CARGA = 20.0
PARECIDO_MIN = 0.72          # parecido de nombre para aceptar un resultado de búsqueda
# Los tramos de plantilla que usa LinkedIn. Solo se acepta uno de estos: así «10-12 empleados» en un texto
# cualquiera no se confunde con el tamaño de la empresa.
TRAMOS = ((2, 10), (11, 50), (51, 200), (201, 500), (501, 1000), (1001, 5000), (5001, 10000))
TRAMO_MAXIMO = (10001, 50000)
CHROMES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
           "/Applications/Chromium.app/Contents/MacOS/Chromium",
           "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
           r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def puerto():
    try:
        return int(os.environ.get("CAZALEADS_LINKEDIN_PUERTO") or PUERTO_DEFECTO)
    except ValueError:
        return PUERTO_DEFECTO


# ---------------------------------------------------------------------------
# Leer lo que dice la página (puro, probado sin red)
# ---------------------------------------------------------------------------

def _n(txt):
    return int(re.sub(r"[.,\s]", "", txt))


def extraer_tramo(texto):
    """El tramo de plantilla de una página de empresa: «11-50 empleados», «De 51 a 200 empleados»,
    «201-500 employees», «Más de 10.001 empleados», «10,001+ employees». -> (min, max) o None.
    Solo vale un tramo de los que usa LinkedIn; cualquier otra cifra se ignora."""
    t = comun.sin_tildes(str(texto or "")).lower()
    if re.search(r"(?:mas de\s*)?10[.,]?001\s*\+?\s*(?:empleados|employees)|10[.,]?001\+", t):
        return TRAMO_MAXIMO
    for m in re.finditer(r"(\d[\d.,]{0,6})\s*(?:-|–|—|a|to)\s*(\d[\d.,]{0,6})\s*(?:empleados|employees)", t):
        try:
            par = (_n(m.group(1)), _n(m.group(2)))
        except ValueError:
            continue
        if par in TRAMOS:
            return par
    return None


def es_muro(url, texto):
    """¿LinkedIn pide sesión, una verificación o un captcha? -> motivo en llano, o ''. Ante cualquiera, se para."""
    u = str(url or "").lower()
    t = comun.sin_tildes(str(texto or ""))[:4000].lower()
    if re.search(r"/(login|uas/login|authwall|signup)", u):
        return "LinkedIn pide iniciar sesión"
    if re.search(r"/checkpoint|/challenge", u) or re.search(r"verificacion de seguridad|security verification|"
                                                            r"comprobacion de seguridad|captcha|no eres un robot|not a robot", t):
        return "LinkedIn pide una verificación de seguridad"
    if re.search(r"actividad inusual|unusual activity|has alcanzado el limite|you.ve reached the|limite de busquedas|"
                 r"commercial use limit|limite de uso comercial", t):
        return "LinkedIn avisa de un límite o de actividad inusual"
    return ""


def url_de_empresa(url):
    """La URL limpia de una página de empresa (sin parámetros ni subpáginas), o '' si no lo es. Un perfil de
    persona (/in/) nunca vale."""
    m = re.match(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/(company|school|showcase)/([^/?#]+)", str(url or ""), re.I)
    return "https://www.linkedin.com/%s/%s/" % (m.group(1).lower(), m.group(2)) if m else ""


def mejor_resultado(resultados, nombre):
    """De los resultados de una búsqueda de empresas ([{"href", "texto"}]), el que es la empresa de la ficha.
    -> (url, parecido) o ("", mejor parecido). Exige parecido de nombre >= PARECIDO_MIN y que no haya otro
    resultado distinto casi igual de parecido: con dudas no se entra en ninguno."""
    objetivo = comun.norm_nombre(nombre)[0] or comun.sin_tildes(str(nombre)).lower()
    puntuados = {}
    for r in resultados or []:
        url = url_de_empresa((r or {}).get("href"))
        texto = str((r or {}).get("texto") or "").split("\n")[0].strip()
        if not url or not texto:
            continue
        cand = comun.norm_nombre(texto)[0] or comun.sin_tildes(texto).lower()
        p = difflib.SequenceMatcher(None, objetivo, cand).ratio()
        puntuados[url] = max(puntuados.get(url, 0.0), p)
    if not puntuados:
        return "", 0.0
    orden = sorted(puntuados.items(), key=lambda kv: -kv[1])
    url, p = orden[0]
    if p < PARECIDO_MIN or (len(orden) > 1 and orden[1][1] >= p - 0.05 and orden[1][1] >= PARECIDO_MIN):
        return "", round(p, 2)
    return url, round(p, 2)


# ---------------------------------------------------------------------------
# Chrome: WebSocket y CDP mínimos, con la biblioteca estándar
# ---------------------------------------------------------------------------

def trama(texto, mascara=None):
    """Mensaje de texto -> trama WebSocket de cliente (enmascarada, RFC 6455)."""
    datos = texto.encode("utf-8")
    mascara = mascara if mascara is not None else os.urandom(4)
    n = len(datos)
    cab = b"\x81" + (struct.pack("!B", 0x80 | n) if n < 126 else
                     struct.pack("!BH", 0x80 | 126, n) if n < 65536 else struct.pack("!BQ", 0x80 | 127, n))
    return cab + mascara + bytes(b ^ mascara[i % 4] for i, b in enumerate(datos))


def leer_trama(leer):
    """Lee una trama con `leer(n) -> bytes`. -> (opcode, fin, datos)."""
    b1, b2 = leer(2)
    n = b2 & 0x7F
    if n == 126:
        n = struct.unpack("!H", leer(2))[0]
    elif n == 127:
        n = struct.unpack("!Q", leer(8))[0]
    mascara = leer(4) if b2 & 0x80 else None
    datos = leer(n) if n else b""
    if mascara:
        datos = bytes(b ^ mascara[i % 4] for i, b in enumerate(datos))
    return b1 & 0x0F, bool(b1 & 0x80), datos


class Pestana:
    """Una pestaña de Chrome por su puerto de control. Solo sabe navegar y evaluar una expresión."""

    def __init__(self, ws_url, timeout=30):
        u = urllib.parse.urlparse(ws_url)
        self.s = socket.create_connection((u.hostname, u.port), timeout=timeout)
        clave = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(("GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (u.path, u.hostname, u.port, clave)).encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            trozo = self.s.recv(4096)
            if not trozo:
                raise ConnectionError("Chrome cerró la conexión")
            resp += trozo
        if b" 101 " not in resp.split(b"\r\n", 1)[0]:
            raise ConnectionError("Chrome no aceptó la conexión de control")
        self.resto = resp.split(b"\r\n\r\n", 1)[1]
        self.n = 0

    def _leer(self, n):
        while len(self.resto) < n:
            trozo = self.s.recv(65536)
            if not trozo:
                raise ConnectionError("Chrome cerró la conexión")
            self.resto += trozo
        out, self.resto = self.resto[:n], self.resto[n:]
        return out

    def orden(self, metodo, **params):
        self.n += 1
        mio = self.n
        self.s.sendall(trama(json.dumps({"id": mio, "method": metodo, "params": params})))
        acumulado = b""
        while True:
            op, fin, datos = leer_trama(self._leer)
            if op == 0x9:                                  # ping
                continue
            if op == 0x8:
                raise ConnectionError("Chrome cerró la pestaña")
            acumulado += datos
            if not fin:
                continue
            try:
                msg = json.loads(acumulado.decode("utf-8", "replace"))
            except ValueError:
                msg = {}
            acumulado = b""
            if msg.get("id") == mio:
                if msg.get("error"):
                    raise RuntimeError(str(msg["error"].get("message") or msg["error"]))
                return msg.get("result") or {}

    def evaluar(self, expresion):
        r = self.orden("Runtime.evaluate", expression=expresion, returnByValue=True, awaitPromise=True)
        return (r.get("result") or {}).get("value")

    def ir(self, url, espera=ESPERA_CARGA, reposo=2.0):
        """Navega y espera a que la página termine de cargar. -> (url final, texto visible)."""
        self.orden("Page.navigate", url=url)
        fin = time.time() + espera
        while time.time() < fin:
            time.sleep(0.5)
            try:
                if self.evaluar("document.readyState") == "complete":
                    break
            except RuntimeError:
                pass
        time.sleep(reposo)                                 # LinkedIn pinta el contenido después de cargar
        return str(self.evaluar("location.href") or ""), str(self.evaluar("document.body ? document.body.innerText : ''") or "")

    def cerrar(self):
        try:
            self.s.close()
        except OSError:
            pass


def pestanas(p=None):
    """Las pestañas del Chrome de control, o None si no está abierto."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/json" % (p or puerto()), timeout=3) as r:
            return [t for t in json.loads(r.read().decode("utf-8", "replace")) if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
    except (OSError, ValueError, urllib.error.URLError):
        return None


def ejecutable_chrome():
    cand = [os.environ.get("CAZALEADS_CHROME") or ""] + list(CHROMES)
    return next((c for c in cand if c and pathlib.Path(c).exists()), "")


def orden_chrome(p=None):
    """La orden que abre el Chrome de LinkedIn (lista de argumentos). [] si no se encuentra Chrome."""
    exe = ejecutable_chrome()
    if not exe:
        return []
    return [exe, "--remote-debugging-port=%d" % (p or puerto()), "--user-data-dir=%s" % PERFIL, "--no-first-run",
            "--no-default-browser-check", URL_LOGIN]


def abrir_chrome(p=None):
    """Abre el Chrome de LinkedIn suelto (sigue vivo al acabar esta orden). -> (ok, mensaje)."""
    if pestanas(p) is not None:
        return True, "El Chrome de LinkedIn ya estaba abierto en el puerto %d." % (p or puerto())
    args = orden_chrome(p)
    if not args:
        return False, "No encuentro Chrome. Pon su ruta en la variable CAZALEADS_CHROME."
    PERFIL.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    for _ in range(20):
        time.sleep(0.5)
        if pestanas(p) is not None:
            return True, ("Chrome abierto en el puerto %d con su propio perfil. Si es la primera vez, inicia sesión en "
                          "LinkedIn en esa ventana (la contraseña la escribes tú) y déjala abierta." % (p or puerto()))
    return False, "He lanzado Chrome pero no responde en el puerto %d." % (p or puerto())


# ---------------------------------------------------------------------------
# Leer el tamaño de las empresas
# ---------------------------------------------------------------------------

JS_RESULTADOS = ("JSON.stringify(Array.from(document.querySelectorAll('a[href*=\"/company/\"]')).map(function(a){"
                 "return {href:a.href,texto:(a.innerText||'').trim()};}).filter(function(x){return x.texto;}).slice(0,40))")


def leer_una(pestana, item):
    """Lee el tramo de una ficha. item: de puntuar.faltan_empleados. -> {"id","nombre","estado","tramo","url","motivo"}
    estado: leido | sin_dato | no_encontrada | muro."""
    r = {"id": item["id"], "nombre": item["nombre"], "estado": "", "tramo": None, "url": "", "motivo": ""}
    destino = url_de_empresa(item["linkedin"]) if item.get("enlace") == "pagina" else ""
    if not destino:
        url, texto = pestana.ir(item["linkedin"])
        muro = es_muro(url, texto)
        if muro:
            r.update(estado="muro", motivo=muro)
            return r
        try:
            resultados = json.loads(pestana.evaluar(JS_RESULTADOS) or "[]")
        except (ValueError, RuntimeError):
            resultados = []
        destino, parecido = mejor_resultado(resultados, item["nombre"])
        if not destino:
            r.update(estado="no_encontrada", motivo="ningún resultado casa con el nombre (mejor parecido %s)" % parecido)
            return r
    url, texto = pestana.ir(destino + "about/")
    muro = es_muro(url, texto)
    if muro:
        r.update(estado="muro", motivo=muro)
        return r
    r["url"] = url_de_empresa(url) or destino
    tramo = extraer_tramo(texto)
    if not tramo:
        r.update(estado="sin_dato", motivo="la página no dice el tamaño de la empresa")
        return r
    r.update(estado="leido", tramo="%d-%d" % tramo)
    return r


def leer(top=MAX_POR_VEZ, pausa=PAUSA_DEFECTO, solo_id=None, guardar=True, pestana=None, dormir=time.sleep):
    """Lee el tamaño de las mejores empresas sin plantilla y lo apunta. -> {"ok", "leidas": [...], "resultados":
    [...], "parado": motivo|"", "pendientes": n}. `pestana` y `dormir` se pueden inyectar en las pruebas."""
    fichas = comun.cargar_fichas()
    top = max(1, min(int(top or MAX_POR_VEZ), MAX_POR_VEZ))
    pausa = max(PAUSA_MIN, float(pausa or PAUSA_DEFECTO))
    cola = puntuar.faltan_empleados(fichas, 10 ** 6)
    if solo_id:
        cola = [x for x in cola if x["id"] == solo_id]
    total = len(cola)
    cola = cola[:top]
    res = {"ok": False, "leidas": [], "resultados": [], "parado": "", "pendientes": total}
    if not cola:
        res["ok"] = True
        return res
    propia = pestana is None
    if propia:
        ts = pestanas()
        if ts is None:
            res["parado"] = "El Chrome de LinkedIn no está abierto: «cz linkedin chrome»."
            return res
        if not ts:
            res["parado"] = "El Chrome de LinkedIn no tiene ninguna pestaña abierta."
            return res
        pestana = Pestana(ts[0]["webSocketDebuggerUrl"])
    idx = {f.get("id"): f for f in fichas}
    try:
        for n, item in enumerate(cola):
            if n:
                dormir(pausa)
            r = leer_una(pestana, item)
            res["resultados"].append(r)
            if r["estado"] == "muro":
                res["parado"] = "%s. He parado y no he insistido; ábrelo en esa ventana y resuélvelo tú." % r["motivo"]
                break
            if r["estado"] == "leido":
                puntuar.apuntar_proyecto(idx[item["id"]], empleados=r["tramo"], url=r["url"], metodo="scrape_estructurado")
                res["leidas"].append(r)
    except (ConnectionError, OSError, RuntimeError) as e:
        res["parado"] = "Se cortó la conexión con Chrome (%s)." % e
    finally:
        if propia:
            pestana.cerrar()
    if res["leidas"] and guardar:
        if any(f.get("puntuacion") is not None for f in fichas):
            puntuar.puntuar_fichas(fichas, comun.leer_negocio(), puntuar.cargar_aprendizaje())
        comun.guardar_fichas(fichas)
    comun.anotar_intento("linkedin", "linkedin", "hit" if res["leidas"] else ("muro" if res["parado"] else "miss"),
                         res["parado"][:100], len(res["leidas"]))
    res["pendientes"] = total - len(res["leidas"])
    res["ok"] = not res["parado"] or bool(res["leidas"])
    return res


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _out(args, obj, texto):
    print(json.dumps(obj, ensure_ascii=False, indent=2) if getattr(args, "json", False) else texto)


def cmd_chrome(args):
    ok, msg = abrir_chrome()
    _out(args, {"ok": ok, "mensaje": msg, "puerto": puerto(), "perfil": str(PERFIL)}, msg)
    return 0 if ok else 2


def cmd_estado(args):
    ts = pestanas()
    if ts is None:
        m = "El Chrome de LinkedIn no está abierto. Ábrelo con «cz linkedin chrome»."
        return _out(args, {"abierto": False, "sesion": None}, m) or 2
    sesion, motivo = None, ""
    if ts:
        try:
            p = Pestana(ts[0]["webSocketDebuggerUrl"])
            url, texto = p.ir("https://www.linkedin.com/feed/", reposo=1.0)
            p.cerrar()
            motivo = es_muro(url, texto)
            sesion = not motivo
        except (ConnectionError, OSError, RuntimeError) as e:
            motivo = "no he podido comprobarlo (%s)" % e
    m = "Chrome abierto en el puerto %d. %s" % (puerto(), "Hay sesión de LinkedIn." if sesion else
                                                "Sin sesión: %s. Inicia sesión en esa ventana." % (motivo or "no hay pestañas"))
    _out(args, {"abierto": True, "sesion": sesion, "motivo": motivo}, m)
    return 0 if sesion else 2


def cmd_leer(args):
    if not comun.cargar_fichas():
        m = "No hay fichas. Primero «cz buscar» y «cz fusionar», o «cz conocidos»."
        return _out(args, {"ok": False, "error": m}, m) or 2
    res = leer(args.top, args.pausa, args.id, not args.sin_guardar)
    L = []
    if not res["resultados"] and not res["parado"]:
        L.append("No queda ninguna empresa sin plantilla que se pueda mirar en LinkedIn.")
    for r in res["resultados"]:
        if r["estado"] == "leido":
            a, b = r["tramo"].split("-")
            L.append("  OK  %s: entre %s y %s personas" % (r["nombre"], a, b))
        elif r["estado"] != "muro":
            L.append("  --  %s: %s" % (r["nombre"], r["motivo"]))
    if res["resultados"]:
        L.insert(0, "LinkedIn: %d leídas de %d miradas%s." % (len(res["leidas"]), len(res["resultados"]),
                                                             " (sin guardar)" if args.sin_guardar else ""))
    if res["parado"]:
        L.append(res["parado"])
    elif res["pendientes"] > 0 and res["resultados"]:
        L.append("Quedan %d sin mirar. Son %d por vez como mucho: deja pasar un rato antes de la siguiente tanda."
                 % (res["pendientes"], MAX_POR_VEZ))
    _out(args, res, "\n".join(L))
    return 0 if res["ok"] else 2


def registrar(sub):
    p = sub.add_parser("linkedin", help="lee el tamaño de una empresa en LinkedIn con un Chrome propio y tu sesión",
                       description="Solo páginas de empresa y solo el tramo de empleados. Como mucho %d por vez, con pausa, "
                                   "y para ante cualquier verificación. Las condiciones de LinkedIn prohíben el acceso "
                                   "automatizado: el riesgo es de tu cuenta." % MAX_POR_VEZ)
    ps = p.add_subparsers(dest="accion", metavar="chrome|estado|leer")
    ps.required = True
    a = ps.add_parser("chrome", help="abre el Chrome de LinkedIn (inicias sesión tú, una vez)")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_chrome)
    a = ps.add_parser("estado", help="¿está abierto y con sesión?")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_estado)
    a = ps.add_parser("leer", help="lee el tramo de empleados de las mejores fichas sin plantilla")
    a.add_argument("--top", type=int, default=MAX_POR_VEZ, help="cuántas mirar (máximo %d)" % MAX_POR_VEZ)
    a.add_argument("--pausa", type=float, default=PAUSA_DEFECTO, help="segundos entre una y otra (mínimo %g)" % PAUSA_MIN)
    a.add_argument("--id", help="solo esta ficha")
    a.add_argument("--sin-guardar", action="store_true", help="lee y enseña, pero no escribe fichas.jsonl")
    a.add_argument("--json", action="store_true")
    a.set_defaults(func=cmd_leer)
    return p


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Uso incorrecto: %s\n" % message)
        self.print_usage(sys.stderr)
        raise SystemExit(1)


def main(argv=None):
    parser = _Parser(prog="linkedin.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="orden")
    sub.required = True
    registrar(sub)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
