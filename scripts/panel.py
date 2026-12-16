#!/usr/bin/env python3
"""cazaleads · panel.py: el panel vivo de seguimiento (una sola página en el navegador).

Qué hace
    Levanta un servidor local (biblioteca estándar) que enseña, para la corrida elegida o para todas:
    las cifras, el embudo, lo que toca hoy, la comparativa entre corridas, la lista y el mapa de
    negocios, y la actividad reciente. Cada negocio se abre en un panel lateral (hoja inferior en
    el móvil) con sus datos, su procedencia, su historial y botones de un toque para apuntar qué
    pasó (No estaba, Hablé, Cita, Propuesta, Ganado, No interesa, No contactar). Todo lo que se
    apunta pasa por corridas.aplicar(cambio, origen="panel"), la única puerta para cambiar el
    estado de un lead. La página consulta /api/version cada 3 s y se refresca sola cuando algo
    cambia, también si el cambio lo hizo Claude hablando o la CLI.
    No envía nada a nadie. Sin dependencias ni peticiones a dominios externos.

Uso
    python3 scripts/cz.py panel [--puerto 8765] [--abrir] [--exportar] [--corrida ID|todas] [--red]
    python3 scripts/panel.py   (igual, sin pasar por cz)
    --exportar escribe leads/salida/panel.html: una foto fija con los mismos datos incrustados y sin
    botones de apuntar, para mandarla o guardarla. Se para el servidor con Ctrl+C.

Seguridad
    - Escucha solo en 127.0.0.1 (con --red, en todas las interfaces y avisa).
    - Un token aleatorio en la URL (/?t=<token>); toda petición lo lleva (cabecera X-Cz-Token) y se
      comprueba con tiempo constante. En cada petición se comprueba Host y, en los POST, Origin.
    - Cuerpos JSON con tope (64 KB). Solo sirve la página, /api/* y ficheros planos de leads/salida
      (nunca rutas con «..», barras ni ficheros ocultos).
    - Cabecera Content-Security-Policy que prohíbe cualquier conexión fuera del propio panel.
    - Todo texto de las fichas es dato de terceros: el front lo inserta con textContent, nunca con
      innerHTML; el JSON incrustado en la foto fija se escapa.

De qué ficha sale cada idea
    - contratos.md §9: endpoints, forma de /api/estado, token y comprobación de Host/Origin.
    - contratos.md §8 punto 8: estados del pipeline y NO_CONTACTAR global (pide confirmación).
    - scripts/salidas.py: proyección equirrectangular con corrección de coseno del mapa SVG y la
      regla de escapar siempre lo que viene de una ficha.
"""
import argparse
import csv
import hmac
import http.server
import json
import os
import pathlib
import re
import secrets
import socket
import socketserver
import sys
import threading
import urllib.parse

_AQUI = pathlib.Path(__file__).resolve().parent
if str(_AQUI) not in sys.path:
    sys.path.insert(0, str(_AQUI))
import comun  # noqa: E402
import docs_web  # noqa: E402

try:                                       # tolerante: otro agente escribe corridas.py a la vez
    import corridas as _corridas_real      # noqa: E402
except Exception:                          # pragma: no cover
    _corridas_real = None

# Las pruebas ponen aquí un doble; si es None se usa el módulo real.
CORRIDAS = None
GEO = None                                 # doble de geo.py (generar_ruta) en las pruebas

MAX_CUERPO = 64 * 1024
ESTADOS_ACTIVOS = ("NUEVO", "CONTACTADO", "RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA")
CLAVES_CAMBIO = ("id", "buscar", "estado", "resultado", "nota", "proxima", "canal",
                 "relacion_previa", "consentimiento", "baja")
TOPE_TEXTO = 2000
RE_SALIDA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
TIPOS_MIME = {".html": "text/html; charset=utf-8", ".md": "text/plain; charset=utf-8",
              ".csv": "text/csv; charset=utf-8", ".json": "application/json; charset=utf-8",
              ".txt": "text/plain; charset=utf-8"}
TESELAS = "https://tile.openstreetmap.org"
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "connect-src 'self'; img-src data: " + TESELAS + "; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
CSP_DOCS = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; form-action 'none'; "
            "frame-ancestors 'none'")
# Imágenes de la documentación: aunque alguien abra una SVG como página, sin scripts y en caja aislada.
CSP_IMG = "default-src 'none'; style-src 'unsafe-inline'; sandbox; frame-ancestors 'none'"
RE_RUTA = re.compile(r"^ruta-(\d{8})\.json$")
RADIO_MAX_KM = 25.0
PARADAS_MAX = 30


def _corr():
    return CORRIDAS if CORRIDAS is not None else _corridas_real


def _geo():
    if GEO is not None:
        return GEO
    try:
        import geo
        return geo
    except Exception:                      # pragma: no cover
        return None


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------

def _s(x, tope=TOPE_TEXTO):
    if x is None or isinstance(x, (dict, list)):
        return ""
    t = re.sub(r"\s+", " ", str(x)).strip()
    return t[:tope]


def _num(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def _leer_pipeline():
    """pipeline.csv como {id: fila}. Tolera que no exista."""
    ruta = comun.dir_leads() / "pipeline.csv"
    filas = {}
    try:
        with open(str(ruta), newline="", encoding="utf-8-sig") as f:
            for fila in csv.DictReader(f):
                if fila and fila.get("id"):
                    filas[fila["id"]] = {k: (v or "") for k, v in fila.items() if k}
    except (OSError, UnicodeDecodeError, csv.Error):
        pass
    return filas


def _mejor_procedencia(ficha):
    """[{campo, valor, fuente, url, fecha, metodo}]: de dónde sale cada dato (el de más confianza)."""
    sal = []
    proc = ficha.get("procedencia")
    if not isinstance(proc, dict):
        return sal
    for campo in list(proc)[:20]:
        entradas = [e for e in (proc[campo] if isinstance(proc[campo], list) else []) if isinstance(e, dict)]
        if not entradas:
            continue
        e = max(entradas, key=lambda x: _num(x.get("confianza")) or 0.0)
        sal.append({"campo": _s(campo, 40), "valor": _s(e.get("valor"), 200), "fuente": _s(e.get("fuente"), 60),
                    "url": _s(e.get("url"), 400), "fecha": _s(e.get("fecha"), 20), "metodo": _s(e.get("metodo"), 30)})
    return sal


def reducir(ficha, fila):
    """Ficha reducida + fila del pipeline: lo justo para pintar el panel."""
    fila = fila or {}
    estado = "NO_CONTACTAR" if ficha.get("no_contactar") else (_s(fila.get("estado")).upper() or "NUEVO")
    senales = []
    for s in (ficha.get("senales") if isinstance(ficha.get("senales"), list) else [])[:30]:
        if isinstance(s, dict):
            senales.append({"senal": _s(s.get("senal"), 60), "valor": _s(s.get("valor"), 300),
                            "evidencia_url": _s(s.get("evidencia_url"), 400), "fuente": _s(s.get("fuente"), 60),
                            "fecha": _s(s.get("fecha"), 20)})
    lista = lambda k, n=12, t=400: [_s(x, t) for x in (ficha.get(k) if isinstance(ficha.get(k), list) else [])[:n] if _s(x, t)]  # noqa: E731
    con = ficha.get("conocido") if isinstance(ficha.get("conocido"), dict) else None
    conocido = {"contacto": _s(con.get("contacto"), 120), "relacion": _s(con.get("relacion"), 80),
                "dueno": _s(con.get("dueno"), 120), "concretado": bool(con.get("concretado"))} if con else None
    return {
        "conocido": conocido,
        "id": _s(ficha.get("id"), 40), "nombre": _s(ficha.get("nombre"), 200), "categoria": _s(ficha.get("categoria"), 100),
        "direccion": _s(ficha.get("direccion"), 300), "cp": _s(ficha.get("cp"), 12), "municipio": _s(ficha.get("municipio"), 100),
        "lat": _num(ficha.get("lat")), "lon": _num(ficha.get("lon")),
        "telefono": _s(ficha.get("telefono"), 30), "telefono_tipo": _s(ficha.get("telefono_tipo"), 20),
        "web": _s(ficha.get("web"), 300), "whatsapp": _s(ficha.get("whatsapp"), 300), "email": _s(ficha.get("email"), 200),
        "puntuacion": _num(ficha.get("puntuacion")), "razones": lista("razones"),
        "proyecto": _num(ficha.get("proyecto")), "proyecto_razones": lista("proyecto_razones", 8),
        "proyecto_falta": lista("proyecto_falta", 4, 200),
        "canal": _s(ficha.get("canal"), 20), "canal_motivo": _s(ficha.get("canal_motivo"), 500),
        "avisos_legales": lista("avisos_legales", 8, 600), "senales": senales,
        "procedencia": _mejor_procedencia(ficha), "fuentes": lista("fuentes", 10, 60),
        "corridas": lista("corridas", 30, 80), "sin_corridas": "corridas" not in ficha,
        "distancia_km": _num(ficha.get("distancia_km")), "min_andando": _num(ficha.get("min_andando")),
        "no_contactar": bool(ficha.get("no_contactar")), "no_contactar_motivo": _s(ficha.get("no_contactar_motivo"), 300),
        "estado": estado,
        "proxima_accion": _s(fila.get("proxima_accion"), 400), "fecha_proxima": _s(fila.get("fecha_proxima"), 20),
        "toques": _s(fila.get("toques"), 6), "ultimo_contacto": _s(fila.get("ultimo_contacto"), 20),
        "resultado": _s(fila.get("resultado"), 200), "notas": _s(fila.get("notas"), 1500),
    }


def _en_corrida(f, corrida):
    if not corrida or corrida == "todas":
        return True
    if "corridas" not in f or not isinstance(f.get("corridas"), list):
        return True                           # ficha anterior a las corridas: pertenece a la única
    return corrida in f["corridas"]


def _hoy_toca(fichas_red, hoy):
    """Lo de hoy y lo atrasado: [{id,nombre,canal,estado,proxima_accion,fecha_proxima,dias_atraso}]."""
    import datetime
    try:
        d0 = datetime.date.fromisoformat(hoy)
    except ValueError:
        return []
    sal = []
    for f in fichas_red:
        if (f["estado"] not in ESTADOS_ACTIVOS and f["estado"] != "EN_PAUSA") or not f["fecha_proxima"]:
            continue
        try:
            d = datetime.date.fromisoformat(f["fecha_proxima"][:10])
        except ValueError:
            continue
        if d <= d0:
            # los EN_PAUSA vencidos (otra ronda de tres toques) van en su propio grupo
            sal.append({"id": f["id"], "nombre": f["nombre"], "canal": "pausa" if f["estado"] == "EN_PAUSA" else f["canal"],
                        "estado": f["estado"],
                        "proxima_accion": f["proxima_accion"], "fecha_proxima": f["fecha_proxima"][:10],
                        "dias_atraso": (d0 - d).days})
    sal.sort(key=lambda x: (-x["dias_atraso"], x["nombre"].lower()))
    return sal


ESTADOS_HECHOS = ("CONTACTADO", "RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA", "GANADO", "PERDIDO", "NO_CONTACTAR", "EN_PAUSA")


def _ultima_ruta():
    """(ruta del fichero, dict) de la última leads/salida/ruta-AAAAMMDD.json legible, o (None, None)."""
    base = comun.dir_leads() / "salida"
    try:
        cands = sorted(p for p in base.iterdir() if RE_RUTA.match(p.name))
    except OSError:
        return None, None
    for p in reversed(cands):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and isinstance(d.get("paradas"), list):
            return p, d
    return None, None


def _enlaces_validos(lista, prefijo):
    return [u for u in (lista if isinstance(lista, list) else []) if isinstance(u, str) and u.startswith(prefijo)
            and len(u) < 2100 and not re.search(r"[\s<>\"']", u)][:60]


def ruta_enriquecida(por_id):
    """La última ruta con nombre, dirección, lat/lon, estado y porqué de cada parada. None si no hay."""
    p, d = _ultima_ruta()
    if not d:
        return None
    o = d.get("origen") if isinstance(d.get("origen"), dict) else {}
    paradas = []
    for k, x in enumerate(d["paradas"][:PARADAS_MAX * 2], 1):
        if not isinstance(x, dict):
            continue
        f = por_id.get(_s(x.get("id"), 40)) or {}
        km = _num(x.get("km_desde_anterior"))
        razon = ((f.get("razones") or [""])[0] or f.get("categoria") or "")
        razon = re.sub(r"^Señal:\s*", "", razon)[:200]
        estado = f.get("estado") or ""
        paradas.append({"orden": int(_num(x.get("orden")) or k), "id": _s(x.get("id"), 40), "nombre": f.get("nombre") or _s(x.get("id"), 40),
                        "direccion": ", ".join(t for t in (f.get("direccion"), f.get("municipio")) if t),
                        "lat": f.get("lat"), "lon": f.get("lon"), "estado": estado, "en_fichas": bool(f),
                        "hecha": estado in ESTADOS_HECHOS, "porque": razon,
                        "km": km, "metros": int(round(km * 1000)) if km is not None else None,
                        "min": _num(x.get("min_desde_anterior"))})
    movil = []
    olat, olon = _num(o.get("lat")), _num(o.get("lon"))
    g = _geo()
    if g is not None and olat is not None and olon is not None and paradas and all(
            q["lat"] is not None and q["lon"] is not None for q in paradas):
        try:
            movil = g.enlaces_google((olat, olon), [(q["lat"], q["lon"]) for q in paradas], g.MAX_GOOGLE_MOVIL)
        except Exception:
            movil = []
    hoja = p.with_suffix(".html")
    return {"fecha": _s(d.get("fecha"), 10), "origen": {"nombre": _s(o.get("nombre"), 120) or "Origen", "lat": olat, "lon": olon},
            "paradas": paradas, "total_km": _num(d.get("total_km")), "total_min": _num(d.get("total_min")),
            "metodo_tiempos": _s(d.get("metodo_tiempos"), 20),
            "tramos_google": _enlaces_validos(d.get("tramos_google"), "https://www.google.com/maps/"),
            "tramos_google_movil": _enlaces_validos(movil, "https://www.google.com/maps/"),
            "tramos_apple": _enlaces_validos(d.get("tramos_apple"), "https://maps.apple.com/"),
            "hoja": hoja.name if hoja.is_file() else "",
            "hechas": sum(1 for q in paradas if q["hecha"])}


def firma_version():
    """(mtime máximo en ms, firma con tamaños): barato; es lo que consulta el front cada 3 s."""
    mt, partes = 0, []
    for nombre in ("fichas.jsonl", "pipeline.csv", "eventos.jsonl", "corridas.json"):
        try:
            st = (comun.dir_leads() / nombre).stat()
            mt = max(mt, int(st.st_mtime * 1000))
            partes.append("%d.%d" % (int(st.st_mtime * 1000), st.st_size))
        except OSError:
            partes.append("0")
    try:
        rs = sorted(q for q in (comun.dir_leads() / "salida").iterdir() if RE_RUTA.match(q.name))
        if rs:
            st = rs[-1].stat()
            mt = max(mt, int(st.st_mtime * 1000))
            partes.append("%s.%d.%d" % (rs[-1].name[5:13], int(st.st_mtime * 1000), st.st_size))
    except OSError:
        pass
    return mt, "-".join(partes)


def _seguro(fn, defecto, *a, **k):
    try:
        return fn(*a, **k)
    except Exception as e:          # un fallo de corridas no tumba el panel
        sys.stderr.write("panel: %s falló: %s\n" % (getattr(fn, "__name__", "?"), e))
        return defecto


def construir_estado(corrida=None, eventos=100):
    """El JSON de /api/estado (y de la foto fija)."""
    c = _corr()
    lista = (_seguro(c.lista, []) if c else []) or []
    activa = (_seguro(c.activa, None) if c else None) or None
    ids = [x.get("id") for x in lista if isinstance(x, dict)]
    if not corrida:
        corrida = (activa or {}).get("id") or "todas"
    if corrida != "todas" and corrida not in ids:
        corrida = "todas"
    pipe = _leer_pipeline()
    crudas = [f for f in comun.cargar_fichas() if isinstance(f, dict) and f.get("id")]
    todas = {}
    for f in crudas:
        todas[f["id"]] = reducir(f, pipe.get(f.get("id")))
    fichas = [todas[f["id"]] for f in crudas if _en_corrida(f, corrida)]
    hoy = comun.hoy()
    mt, firma = firma_version()
    resumen = (_seguro(c.resumen, {}, None if corrida == "todas" else corrida) if c else {}) or {}
    comparativa = [(_seguro(c.resumen, {}, i) or {}) for i in ids] if c else []
    ev = (_seguro(c.historial, [], None, None if corrida == "todas" else corrida, eventos) if c else []) or []
    return {"negocio": comun.leer_negocio() or {}, "corridas": lista, "activa": (activa or {}).get("id"),
            "corrida": corrida, "fecha": hoy, "resumen": resumen, "comparativa": comparativa, "fichas": fichas,
            "hoy": _hoy_toca(fichas, hoy), "eventos": ev, "ruta": _seguro(ruta_enriquecida, None, todas),
            "semana": _seguro(_semanas, None, c),
            "version": mt, "firma": firma}


def _semanas(c):
    """Los seis números del resumen semanal: la última semana completa y la que está en curso, con el
    texto ya montado para copiar. Siempre de TODAS las corridas: el formulario es de la semana entera de
    quien vende, no de una búsqueda. None si corridas no está."""
    if c is None:
        return None
    out = {}
    for clave, actual in (("pasada", False), ("actual", True)):
        lunes, domingo = c.semana_de(actual=actual)
        s = c.resumen_semana(lunes.isoformat(), domingo.isoformat())
        out[clave] = {"desde": s["desde"], "hasta": s["hasta"], "numeros": s["numeros"], "acumulado": s["acumulado"],
                      "de_centralita": s["de_centralita"], "texto": c.texto_semana(s, detalle=False)}
    return out


# ---------------------------------------------------------------------------
# Servidor
# ---------------------------------------------------------------------------

class _Servidor(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = False


class Panel:
    """Estado del servidor: token, hosts permitidos y cerrojo de escritura."""

    def __init__(self, puerto=8765, red=False, token=None):
        self.token = token or secrets.token_urlsafe(18)
        self.red = red
        self.cerrojo = threading.Lock()
        self.httpd = None
        self.puerto = None
        self._puerto_pedido = puerto

    def hosts_permitidos(self):
        return {"127.0.0.1:%d" % self.puerto, "localhost:%d" % self.puerto, "[::1]:%d" % self.puerto}

    def arrancar(self, intentos=20):
        panel = self
        base = self._puerto_pedido
        ultimo = None
        for p in ([base] if base == 0 else range(base, base + intentos)):
            try:
                self.httpd = _Servidor(("0.0.0.0" if self.red else "127.0.0.1", p), _crear_handler(panel))
                self.puerto = self.httpd.server_address[1]
                return self.puerto
            except OSError as e:
                ultimo = e
        raise OSError("No he encontrado un puerto libre desde el %d: %s" % (base, ultimo))

    def url(self):
        return "http://127.0.0.1:%d/?t=%s" % (self.puerto, self.token)

    def servir(self):
        self.httpd.serve_forever(poll_interval=0.2)

    def parar(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()


def _crear_handler(panel):
    class Manejador(http.server.BaseHTTPRequestHandler):
        server_version = "cazaleads-panel"
        sys_version = ""
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):          # silencio: el panel no ensucia la consola
            pass

        # -- respuestas ------------------------------------------------------
        def _enviar(self, codigo, cuerpo, tipo, extra=None, csp=None, referrer="no-referrer"):
            if isinstance(cuerpo, str):
                cuerpo = cuerpo.encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", referrer)
            self.send_header("Content-Security-Policy", csp or CSP)
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            if self.command == "POST" or codigo >= 400:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(cuerpo)

        def _json(self, codigo, obj):
            self._enviar(codigo, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

        def _error(self, codigo, texto):
            self._json(codigo, {"ok": False, "motivo": texto})

        # -- comprobaciones --------------------------------------------------
        def _host_ok(self):
            if panel.red:
                return bool(self.headers.get("Host"))
            return (self.headers.get("Host") or "").lower() in panel.hosts_permitidos()

        def _token_ok(self, query):
            dado = self.headers.get("X-Cz-Token") or (query.get("t") or [""])[0]
            return hmac.compare_digest(dado.encode("utf-8"), panel.token.encode("utf-8"))

        def _origen_ok(self):
            origen = self.headers.get("Origin")
            if origen is None:
                return True                  # cliente sin navegador (curl): sigue exigiendo token
            host = (self.headers.get("Host") or "").lower()
            return origen.lower() in ("http://" + host,) and self._host_ok()

        def _prologo(self, metodo):
            """Devuelve (ruta, query) o None si ya respondió con un error."""
            if not self._host_ok():
                self._error(403, "Dirección no permitida.")
                return None
            partes = urllib.parse.urlsplit(self.path)
            query = urllib.parse.parse_qs(partes.query)
            if not self._token_ok(query):
                self._error(403, "Falta el enlace con clave: abre el panel con «cz panel».")
                return None
            if metodo == "POST" and not self._origen_ok():
                self._error(403, "Origen no permitido.")
                return None
            return partes.path, query

        # -- GET -------------------------------------------------------------
        def do_GET(self):
            r = self._prologo("GET")
            if r is None:
                return
            ruta, query = r
            try:
                if ruta == "/":
                    # Referer solo con el origen (sin token): las teselas de OSM lo piden.
                    return self._enviar(200, pagina(None), "text/html; charset=utf-8",
                                        referrer="strict-origin-when-cross-origin")
                if ruta == "/docs" or ruta == "/docs/":
                    return self._enviar(200, docs_web.pagina_portada(panel.token), "text/html; charset=utf-8", csp=CSP_DOCS)
                if ruta.startswith("/docs/img/"):
                    img = docs_web.leer_imagen(urllib.parse.unquote(ruta[len("/docs/img/"):]))
                    if img is None:
                        return self._error(404, "No existe.")
                    return self._enviar(200, img[0], img[1], csp=CSP_IMG)
                if ruta.startswith("/docs/"):
                    slug = ruta[len("/docs/"):]
                    h = docs_web.pagina_doc(slug, panel.token) if slug in docs_web.SLUGS else None
                    if h is None:
                        return self._enviar(404, docs_web.pagina_no_encontrada(panel.token), "text/html; charset=utf-8", csp=CSP_DOCS)
                    return self._enviar(200, h, "text/html; charset=utf-8", csp=CSP_DOCS)
                if ruta == "/api/version":
                    mt, firma = firma_version()
                    return self._json(200, {"version": mt, "firma": firma})
                if ruta == "/api/estado":
                    corrida = (query.get("corrida") or [""])[0] or None
                    return self._json(200, construir_estado(corrida))
                if ruta == "/api/historial":
                    c = _corr()
                    id_ = (query.get("id") or [""])[0] or None
                    corr = (query.get("corrida") or [""])[0] or None
                    if corr == "todas":
                        corr = None
                    ev = (_seguro(c.historial, [], id_, corr, 200) if c else []) or []
                    return self._json(200, {"eventos": ev})
                if ruta.startswith("/salida/"):
                    return self._salida(ruta[len("/salida/"):])
            except Exception as e:
                sys.stderr.write("panel: error en GET %s: %s\n" % (ruta, e))
                return self._error(500, "Algo ha fallado en el panel. Mira la consola donde lo arrancaste.")
            return self._error(404, "No existe.")

        def _salida(self, resto):
            nombre = urllib.parse.unquote(resto)
            if not RE_SALIDA.match(nombre) or ".." in nombre:
                return self._error(404, "No existe.")
            base = (comun.dir_leads() / "salida").resolve()
            f = (base / nombre).resolve()
            if f.parent != base or not f.is_file():
                return self._error(404, "No existe.")
            tipo = TIPOS_MIME.get(f.suffix.lower())
            if not tipo:
                return self._error(404, "No existe.")
            return self._enviar(200, f.read_bytes(), tipo)

        # -- POST ------------------------------------------------------------
        def do_POST(self):
            r = self._prologo("POST")
            if r is None:
                return
            ruta, _ = r
            if ruta not in ("/api/apuntar", "/api/corrida", "/api/deshacer", "/api/ruta"):
                return self._error(404, "No existe.")
            if not (self.headers.get("Content-Type") or "").lower().startswith("application/json"):
                return self._error(415, "El cuerpo tiene que ser JSON.")
            try:
                n = int(self.headers.get("Content-Length") or "")
            except ValueError:
                return self._error(411, "Falta la longitud del cuerpo.")
            if n < 0:
                return self._error(400, "Cuerpo no válido.")
            if n > MAX_CUERPO:
                return self._error(413, "El cuerpo es demasiado grande.")
            try:
                datos = json.loads(self.rfile.read(n).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                return self._error(400, "El cuerpo no es un JSON válido.")
            if not isinstance(datos, dict):
                return self._error(400, "Se esperaba un objeto JSON.")
            with panel.cerrojo:
                try:
                    if ruta == "/api/apuntar":
                        res = apuntar(datos)
                    elif ruta == "/api/deshacer":
                        res = deshacer_lead(datos)
                    elif ruta == "/api/ruta":
                        res = hacer_ruta(datos)
                    else:
                        res = gestionar_corrida(datos)
                except Exception as e:
                    sys.stderr.write("panel: error en POST %s: %s\n" % (ruta, e))
                    return self._error(500, "No he podido apuntarlo. Mira la consola donde arrancaste el panel.")
            self._json(200 if res.get("ok") else 422, res)

        def do_HEAD(self):
            self._error(405, "Método no permitido.")

        do_PUT = do_DELETE = do_PATCH = do_HEAD

        def do_OPTIONS(self):               # sin CORS: nadie de fuera puede preguntar
            self._error(405, "Método no permitido.")

    return Manejador


def apuntar(datos):
    """POST /api/apuntar: un cambio, filtrado a las claves del contrato, a corridas.aplicar."""
    c = _corr()
    if c is None or not hasattr(c, "aplicar"):
        return {"ok": False, "motivo": "El seguimiento de corridas no está disponible."}
    cambio = {}
    for k in CLAVES_CAMBIO:
        if k in datos and datos[k] not in (None, ""):
            v = datos[k]
            if isinstance(v, bool):
                cambio[k] = v
            elif isinstance(v, (str, int, float)):
                cambio[k] = _s(v)
    if not (cambio.get("id") or cambio.get("buscar")):
        return {"ok": False, "motivo": "Falta decir de qué negocio se trata."}
    if len(cambio) < 2:
        return {"ok": False, "motivo": "No hay nada que apuntar."}
    res = c.aplicar(cambio, origen="panel")
    return res if isinstance(res, dict) else {"ok": False, "motivo": "Respuesta inesperada."}


def deshacer_lead(datos):
    """POST /api/deshacer {id}: corridas.deshacer(id, origen="panel"): restaura la fila exacta de antes."""
    c = _corr()
    if c is None or not hasattr(c, "deshacer"):
        return {"ok": False, "motivo": "El seguimiento de corridas no está disponible."}
    i = _s(datos.get("id"))
    if not i:
        return {"ok": False, "motivo": "Falta decir de qué negocio se trata."}
    res = c.deshacer(i, origen="panel")
    return res if isinstance(res, dict) else {"ok": False, "motivo": "Respuesta inesperada."}


def hacer_ruta(datos):
    """POST /api/ruta {max, radio}: la misma lógica que `cz ruta` (geo.generar_ruta)."""
    g = _geo()
    if g is None or not hasattr(g, "generar_ruta"):
        return {"ok": False, "motivo": "El cálculo de rutas no está disponible."}
    n = _num(datos.get("max"))
    r = _num(datos.get("radio"))
    if n is None or r is None or isinstance(datos.get("max"), bool) or isinstance(datos.get("radio"), bool):
        return {"ok": False, "motivo": "Pon cuántas paradas y qué radio en km."}
    n = int(n)
    if not 1 <= n <= PARADAS_MAX:
        return {"ok": False, "motivo": "Las paradas van de 1 a %d." % PARADAS_MAX}
    if not 0.1 <= r <= RADIO_MAX_KM:
        return {"ok": False, "motivo": "El radio va de 0,1 a %d km." % RADIO_MAX_KM}
    res = g.generar_ruta(max_paradas=n, radio_km=r, movil=False, red=True)
    if not isinstance(res, dict):
        return {"ok": False, "motivo": "Respuesta inesperada."}
    if not res.get("ok"):
        return {"ok": False, "motivo": _s(res.get("motivo"), 300) or "No he podido hacer la ruta."}
    ruta = res.get("ruta") or {}
    return {"ok": True, "paradas": len(ruta.get("paradas") or []), "total_km": ruta.get("total_km"),
            "total_min": ruta.get("total_min"), "avisos": [_s(a, 300) for a in (res.get("avisos") or [])][:5]}


def gestionar_corrida(datos):
    """POST /api/corrida: nueva | usar | cerrar."""
    c = _corr()
    if c is None:
        return {"ok": False, "motivo": "El seguimiento de corridas no está disponible."}
    accion = _s(datos.get("accion"), 20)
    if accion == "nueva":
        nombre = _s(datos.get("nombre"), 120)
        if not nombre:
            return {"ok": False, "motivo": "Ponle un nombre a la corrida."}
        r = c.nueva(nombre, _s(datos.get("nota"), 500))
    elif accion in ("usar", "cerrar"):
        id_ = _s(datos.get("id"), 80)
        if not id_:
            return {"ok": False, "motivo": "Falta qué corrida."}
        r = c.usar(id_) if accion == "usar" else c.cerrar(id_)
    else:
        return {"ok": False, "motivo": "Acción no válida."}
    if not r:
        return {"ok": False, "motivo": "No he encontrado esa corrida."}
    return {"ok": True, "corrida": r}


# ---------------------------------------------------------------------------
# Página y foto fija
# ---------------------------------------------------------------------------

def json_en_script(obj):
    t = json.dumps(obj, ensure_ascii=True)
    return t.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def pagina(estado_foto):
    """HTML de la página. estado_foto=None: modo vivo; si no, foto fija con los datos incrustados."""
    t = PAGINA
    modo = "vivo" if estado_foto is None else "foto"
    t = t.replace("__MODO__", modo)
    t = t.replace("__DATOS__", json_en_script(estado_foto) if estado_foto is not None else "null")
    csp = "" if estado_foto is None else '<meta http-equiv="Content-Security-Policy" content="%s"><meta name="referrer" content="strict-origin-when-cross-origin">' % (
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: " + TESELAS + "; base-uri 'none'; form-action 'none'")
    t = t.replace("__TOKENS__", docs_web.TOKENS_CSS)
    return t.replace("__CSP__", csp)


def exportar(corrida=None):
    """Escribe leads/salida/panel.html (foto fija). Devuelve la ruta."""
    estado = construir_estado(corrida, eventos=500)
    ruta = comun.ruta("salida", "panel.html")
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(pagina(estado), encoding="utf-8")
    os.replace(str(tmp), str(ruta))
    return ruta


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _ip_local():
    try:
        return socket.gethostbyname(socket.gethostname())
    except OSError:
        return "la-ip-de-este-ordenador"


def cmd_panel(args):
    if getattr(args, "exportar", False):
        ruta = exportar(getattr(args, "corrida", None))
        print("Foto fija del panel escrita en %s (sin botones de apuntar)." % ruta)
        return 0
    panel = Panel(puerto=args.puerto, red=getattr(args, "red", False))
    try:
        panel.arrancar()
    except OSError as e:
        print("No he podido arrancar el panel: %s" % e, file=sys.stderr)
        return 2
    if panel.puerto != args.puerto:
        print("El puerto %d estaba ocupado; uso el %d." % (args.puerto, panel.puerto))
    if panel.red:
        print("AVISO: --red abre el panel a toda tu red local. Cualquiera que tenga el enlace con clave "
              "puede apuntar en tus leads. Úsalo solo en una red de confianza.")
        print("Desde otro dispositivo: http://%s:%d/?t=%s" % (_ip_local(), panel.puerto, panel.token))
    print("Panel listo: %s" % panel.url())
    print("Para pararlo: Ctrl+C en esta ventana (o kill %d)." % os.getpid())
    sys.stdout.flush()
    if getattr(args, "abrir", False):
        try:
            import webbrowser
            webbrowser.open(panel.url())
        except Exception:
            pass
    try:
        panel.servir()
    except KeyboardInterrupt:
        print("\nPanel parado.")
    finally:
        panel.parar()
    return 0


def registrar(sub):
    p = sub.add_parser("panel", help="panel vivo de seguimiento en el navegador",
                       description="Abre el panel de seguimiento (cifras, embudo, hoy toca, mapa, apuntar con un toque).")
    p.add_argument("--puerto", type=int, default=8765, help="puerto (si está ocupado prueba los siguientes)")
    p.add_argument("--abrir", action="store_true", help="abrir el navegador")
    p.add_argument("--exportar", action="store_true", help="escribir leads/salida/panel.html (foto fija) y salir")
    p.add_argument("--corrida", default=None, help="con --exportar: id de corrida o «todas» (por defecto, la activa)")
    p.add_argument("--red", action="store_true", help="abrir a la red local (avisa; solo en redes de confianza)")
    p.set_defaults(func=cmd_panel)
    return p


def main(argv=None):
    ap = argparse.ArgumentParser(prog="panel", description="Panel vivo de seguimiento de cazaleads.")
    sub = ap.add_subparsers(dest="orden")
    registrar(sub)
    a = ap.parse_args(["panel"] + list(sys.argv[1:] if argv is None else argv))
    return a.func(a)


# ---------------------------------------------------------------------------
# El front: una sola página, HTML + CSS + JS sin dependencias
# ---------------------------------------------------------------------------

PAGINA = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="color-scheme" content="light dark">
__CSP__
<title>Panel de seguimiento</title>
<style>
__TOKENS__
:root{--r:0;--ease:cubic-bezier(.22,1,.36,1)}
*{box-sizing:border-box}
[hidden]{display:none!important}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:400 15px/1.55 var(--sans);-webkit-font-smoothing:antialiased}
button,input,select,textarea{font:inherit;color:inherit}
button{cursor:pointer}
:focus-visible{outline:2px solid var(--foco);outline-offset:2px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.saltar{position:absolute;left:16px;top:-80px;background:var(--ink);color:var(--bg);padding:12px 16px;z-index:90;text-decoration:none}
.saltar:focus{top:8px}
a{color:var(--ink);text-decoration-thickness:1px;text-underline-offset:3px;text-decoration-color:var(--mut)}
a:hover{text-decoration-color:var(--ink)}
h1,h2,h3{margin:0;font-weight:400}
.num{font-variant-numeric:tabular-nums}
.mut{color:var(--mut)}
.serif{font-family:var(--serif)}

/* cabecera */
.cab{border-bottom:1px solid var(--line);padding:calc(14px + env(safe-area-inset-top)) 20px 14px}
.cab-in{max-width:1360px;margin:0 auto;display:flex;flex-wrap:wrap;align-items:center;gap:12px 24px}
.marca{flex:1 1 240px;min-width:0}
.marca h1{font:400 1.7rem/1.05 var(--serif);letter-spacing:-.015em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.marca p{margin:4px 0 0;font-size:.8rem;color:var(--mut)}
.estado-sync{display:inline-flex;align-items:center;gap:7px}
.estado-sync i{width:6px;height:6px;border-radius:50%;background:var(--acc);display:inline-block}
.estado-sync.act i{background:var(--mut);animation:lat 1s ease-in-out infinite}
.estado-sync.mal i{background:var(--warn)}
@keyframes lat{50%{opacity:.25}}
.ctl{display:flex;gap:12px;align-items:center;flex:1 1 360px;justify-content:flex-end}
.ctl select{flex:1 1 200px;max-width:320px}
@media (max-width:640px){.ctl{flex-wrap:wrap}.ctl select{flex:1 1 100%;max-width:none}.ctl .btn{flex:1 1 40%}}
select,input[type=search],input[type=text],input[type=number],input[type=date],textarea{
  min-height:44px;border:1px solid var(--line2);border-radius:0;background:transparent;padding:8px 12px;width:100%}
select:hover,input:hover,textarea:hover{border-color:var(--ink)}
select{appearance:none;-webkit-appearance:none;padding-right:34px;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='10' height='6' fill='none' stroke='%23888' stroke-width='1.4'%3E%3Cpath d='M1 1l4 4 4-4'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right 13px center}
select option{background:var(--surf);color:var(--ink)}
textarea{resize:vertical;min-height:64px}
.btn{min-height:44px;padding:8px 18px;border-radius:0;border:1px solid var(--ink);background:transparent;font-weight:500;
  display:inline-flex;align-items:center;justify-content:center;gap:8px;text-decoration:none;color:var(--ink);white-space:nowrap;font-size:.95rem}
.btn:hover{background:var(--surf2)}
.btn.prim{background:var(--ink);color:var(--bg)}
.btn.prim:hover{background:color-mix(in srgb,var(--ink) 82%,var(--bg))}
.btn.txt{border-color:transparent;text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:4px;padding:8px 6px}
.btn.txt:hover{background:transparent;text-decoration-thickness:2px}
.btn.peligro{color:var(--warn);border-color:var(--warn)}
.btn.peligro.firme{background:var(--warn);color:var(--bg)}
.btn[disabled],.btn[aria-disabled=true]{opacity:.45;cursor:not-allowed}
.btn.mini{padding:6px 14px;font-size:.9rem}

/* estructura */
main{max-width:1360px;margin:0 auto;padding:32px 20px 96px;display:grid;gap:56px 0;grid-template-columns:minmax(0,1fr);
  grid-template-areas:"cifras" "ruta" "hoy" "embudo" "lista" "comp" "act"}
@media (min-width:1040px){main{gap:64px 72px;grid-template-columns:minmax(0,5fr) minmax(0,7fr);grid-template-rows:auto auto auto 1fr auto auto auto;
  grid-template-areas:"cifras ruta" "embudo ruta" "hoy ruta" ". ruta" "lista lista" "comp comp" "act act"}}
.sec{min-width:0}
.sec>h2,.etq-s{font:500 .72rem/1.2 var(--sans);letter-spacing:.1em;text-transform:uppercase;color:var(--mut);margin-bottom:16px;display:block}
.sec-cifras{grid-area:cifras}.sec-hoy{grid-area:hoy}.sec-embudo{grid-area:embudo}.sec-lista{grid-area:lista}
.sec-ruta{grid-area:ruta}.sec-comp{grid-area:comp}.sec-act{grid-area:act}
.vacio{padding:12px 0;color:var(--mut);max-width:52ch}

/* cifras */
.sub-corrida{display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;margin:0 0 20px;color:var(--mut);font-size:.9rem}
.sub-corrida b{color:var(--ink);font-weight:500}
.cifras{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-top:1px solid var(--ink)}
.cifra{padding:20px 0 18px;min-width:0;border-bottom:1px solid var(--line)}
.cifra:first-child{grid-column:1/-1}
.cifra:nth-child(n+3):nth-child(odd){padding-left:20px;border-left:1px solid var(--line)}
.cifra .n{display:block;font:400 clamp(2.6rem,8vw,4.4rem)/1 var(--serif);letter-spacing:-.03em;font-variant-numeric:lining-nums tabular-nums}
.cifra .t{display:block;margin-top:8px;font-size:.88rem;color:var(--mut)}
.cifra.gran .n{color:var(--acc)}
.semana{margin:28px 0 0;padding-top:20px;border-top:1px solid var(--line);max-width:56ch}
.semana h3{margin:0 0 4px;font-size:1rem}
.semana pre{margin:10px 0;padding:12px 14px;border:1px solid var(--line);white-space:pre-wrap;font:inherit;font-variant-numeric:tabular-nums}
.semana .fila{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.frases{list-style:none;margin:24px 0 0;padding:0;display:grid;gap:10px;font-size:.98rem;max-width:56ch}
.frases li{padding-left:18px;position:relative}
.frases li::before{content:"";position:absolute;left:0;top:.7em;width:8px;height:1px;background:var(--ink)}
.frases b{font-weight:600}

/* embudo */
.emb{display:grid;gap:0;margin:0;padding:0;list-style:none;border-top:1px solid var(--line)}
.emb li{border-bottom:1px solid var(--line)}
.emb button{all:unset;box-sizing:border-box;width:100%;display:grid;grid-template-columns:minmax(96px,130px) 1fr 44px;align-items:center;gap:12px;
  min-height:44px;cursor:pointer;padding:0 2px}
.emb button:hover{background:var(--surf2)}
.emb button:focus-visible{outline:2px solid var(--foco);outline-offset:-2px}
.emb .nom{font-size:.92rem}
.emb .pista{height:4px;background:var(--line)}
.emb .barra{display:block;height:100%}
.emb .cant{text-align:right;font:400 1.25rem/1 var(--serif);font-variant-numeric:lining-nums tabular-nums}
.emb button[aria-pressed=true] .nom{font-weight:600;text-decoration:underline;text-underline-offset:4px}

/* estados: punto + texto */
.e-NUEVO{--c:var(--bg)}.e-CONTACTADO{--c:var(--mut)}.e-RESPONDIO{--c:color-mix(in srgb,var(--ink) 55%,var(--bg))}
.e-CITA{--c:var(--acc)}.e-CONTADOR{--c:var(--acc)}.e-INFORME{--c:var(--acc)}.e-PROPUESTA{--c:var(--acc)}.e-GANADO{--c:var(--acc)}
.e-PERDIDO{--c:var(--line2)}.e-NO_CONTACTAR{--c:var(--warn)}.e-EN_PAUSA{--c:var(--mut)}
.barra{background:var(--ink)}
.barra.e-GANADO,.barra.e-CITA{background:var(--acc)}.barra.e-NO_CONTACTAR{background:var(--warn)}
.barra.e-NUEVO,.barra.e-PERDIDO,.barra.e-EN_PAUSA{background:var(--mut)}
.chip{display:inline-flex;align-items:center;gap:7px;font-size:.85rem;font-weight:500;white-space:nowrap}
.chip::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--c,var(--line2));border:1px solid var(--ink);flex:none}
.chip.e-NUEVO::before{background:transparent}
.chip.e-PERDIDO::before,.chip.e-EN_PAUSA::before{border-color:var(--mut)}
.chip.e-NO_CONTACTAR{color:var(--warn)}.chip.e-NO_CONTACTAR::before{border-color:var(--warn)}
.chip.e-CITA::before,.chip.e-CONTADOR::before,.chip.e-INFORME::before,.chip.e-PROPUESTA::before,.chip.e-GANADO::before{border-color:var(--acc)}
.chip.e-CITA,.chip.e-GANADO{color:var(--acc)}

/* hoy toca */
.grupo+.grupo{margin-top:24px}
.grupo h3{font:500 .85rem/1.3 var(--sans);margin-bottom:6px;display:flex;gap:10px;align-items:baseline}
.grupo h3 span{color:var(--mut);font-weight:400;font-size:.82rem}
.tareas{list-style:none;margin:0;padding:0;border-top:1px solid var(--line)}
.tarea{all:unset;box-sizing:border-box;display:block;width:100%;min-height:44px;padding:11px 2px;border-bottom:1px solid var(--line);cursor:pointer}
.tarea:hover{background:var(--surf2)}
.tarea:focus-visible{outline:2px solid var(--foco);outline-offset:-2px}
.tarea .q{display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.tarea .q b{font:400 1.1rem/1.2 var(--serif);overflow-wrap:anywhere}
.tarea .cuando{font-size:.8rem;white-space:nowrap;color:var(--mut)}
.tarea .cuando.tarde{color:var(--warn);font-weight:600}
.tarea .fr{display:block;color:var(--mut);font-size:.9rem;overflow-wrap:anywhere}

/* comparativa */
.tabla-w{width:100%;overflow-x:auto}
table.comp{width:100%;border-collapse:collapse}
.comp th{font:500 .72rem/1.2 var(--sans);letter-spacing:.08em;text-transform:uppercase;color:var(--mut);text-align:right;padding:8px 10px;border-bottom:1px solid var(--ink)}
.comp th:first-child,.comp td:first-child{text-align:left;padding-left:0}
.comp td{padding:14px 10px;border-bottom:1px solid var(--line);text-align:right;font-variant-numeric:tabular-nums;vertical-align:middle}
.comp td:first-child{font:400 1.1rem/1.2 var(--serif);overflow-wrap:anywhere}
.comp .mb{display:flex;align-items:center;gap:8px;justify-content:flex-end}
.comp .mb i{display:block;height:3px;background:var(--ink);min-width:0}
.comp tr.sel td:first-child{text-decoration:underline;text-underline-offset:5px;text-decoration-thickness:1px}
.mejores{margin:18px 0 0;display:grid;gap:4px;max-width:64ch}
@media (max-width:639px){
  table.comp,.comp tbody,.comp tr,.comp td{display:block;width:100%}
  .comp thead{display:none}
  .comp tr{padding:14px 0;border-bottom:1px solid var(--line);display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 16px}
  .comp td{border:0;padding:0;text-align:left;display:flex;justify-content:space-between;gap:8px}
  .comp td:first-child{grid-column:1/-1;margin-bottom:4px}
  .comp td::before{content:attr(data-l);color:var(--mut);font-size:.85rem}
  .comp td:first-child::before{content:none}
  .comp td:last-child{grid-column:1/-1}.comp td:last-child .mb{flex:0 0 auto}
  .comp .mb{justify-content:flex-end}
}

/* lista */
.barra-lista{display:grid;grid-template-columns:1fr;gap:12px;margin-bottom:8px}
@media (min-width:900px){.barra-lista{grid-template-columns:minmax(0,5fr) minmax(0,7fr)}}
.fil{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
@media (max-width:480px){.fil{grid-template-columns:1fr 1fr}.fil select:first-of-type{grid-column:1/-1}}
.cuenta{font-size:.85rem;color:var(--mut);margin:12px 0 6px}
.negocios{list-style:none;margin:0;padding:0;border-top:1px solid var(--ink)}
.neg{all:unset;box-sizing:border-box;display:grid;grid-template-columns:56px minmax(0,1fr) auto;grid-template-areas:"pun nom der" "pun raz raz" "pun prox prox";gap:2px 16px;width:100%;padding:16px 4px;border-bottom:1px solid var(--line);cursor:pointer;min-height:44px}
@media (min-width:900px){.neg{grid-template-columns:72px minmax(0,5fr) minmax(0,7fr) 200px;grid-template-areas:"pun nom raz der" "pun nom prox der";gap:2px 32px;align-items:start}}
.neg:hover{background:var(--surf2)}
.neg:focus-visible{outline:2px solid var(--foco);outline-offset:-2px}
.neg[aria-current=true]{background:var(--surf2)}
.neg .nom{grid-area:nom;font:400 1.2rem/1.15 var(--serif);letter-spacing:-.005em;overflow-wrap:anywhere}
.neg .raz{grid-area:raz;color:var(--mut);font-size:.9rem;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
.neg .der{grid-area:der;display:flex;flex-direction:column;align-items:flex-end;gap:4px;text-align:right}
.neg .prox{grid-area:prox;font-size:.85rem;color:var(--mut);overflow-wrap:anywhere}
.neg .prox.tarde{color:var(--warn)}
.neg .pts{font-size:.8rem;color:var(--mut)}
.neg .pun{grid-area:pun;display:flex;flex-direction:column;align-items:flex-start;gap:2px}
.neg .pun-n{font:400 1.9rem/1 var(--serif);letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.neg .pun-r{font-size:.72rem;color:var(--mut);letter-spacing:.02em;white-space:nowrap}
.orden-nota{margin:0 0 4px;font-size:.9rem;color:var(--mut);max-width:68ch}
.orden-nota strong{color:var(--ink,inherit);font-weight:500}
.mas{margin-top:14px}

/* ruta */
.ruta-tit{font:400 clamp(2rem,4.4vw,3rem)/1.05 var(--serif);letter-spacing:-.02em;margin:0 0 6px}
.ruta-sub{margin:0 0 18px;color:var(--mut);font-size:.9rem}
.ruta-aviso{margin:0 0 18px;padding:12px 0;border-top:1px solid var(--line2);border-bottom:1px solid var(--line2);font-size:.92rem;display:flex;gap:8px 16px;flex-wrap:wrap;align-items:center;justify-content:space-between}
.ruta-btns{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 20px}
.ruta-btns details{position:relative}
.ruta-btns summary{list-style:none}
.ruta-btns summary::-webkit-details-marker{display:none}
.ruta-btns details[open] .tramos{display:grid}
.tramos{display:none;margin:6px 0 0;padding:6px 0;border:1px solid var(--line2);background:var(--surf);gap:0;min-width:260px;position:absolute;z-index:10}
.tramos a{display:block;padding:10px 14px;min-height:44px;font-size:.9rem;text-decoration:none}
.tramos a:hover{background:var(--surf2)}
.form-ruta{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:0 0 20px;padding:16px 0;border-top:1px solid var(--ink);border-bottom:1px solid var(--line2)}
.form-ruta[hidden]{display:none}
.form-ruta .etq{margin-top:0}
.form-ruta .fila,.form-ruta p{grid-column:1/-1;margin:0}
.form-ruta .fila{display:flex;gap:8px;flex-wrap:wrap}
.calc{color:var(--mut);font-size:.9rem}
.conmuta{display:inline-flex;border:1px solid var(--ink);margin:0 0 10px}
.conmuta button{background:transparent;border:0;min-height:44px;padding:6px 16px;font-size:.88rem;font-weight:500}
.conmuta button+button{border-left:1px solid var(--ink)}
.conmuta button[aria-pressed=true]{background:var(--ink);color:var(--bg)}
.paradas{list-style:none;margin:12px 0 0;padding:0;border-top:1px solid var(--ink)}
.det-paradas{margin-top:28px;border-top:1px solid var(--ink);border-bottom:1px solid var(--line)}
.det-paradas>summary{list-style:none;cursor:pointer;display:flex;align-items:baseline;justify-content:space-between;gap:16px;padding:16px 4px;min-height:44px}
.det-paradas>summary::-webkit-details-marker{display:none}
.det-paradas>summary:focus-visible{outline:2px solid var(--foco);outline-offset:-2px}
.det-paradas .det-tit{font:400 1.35rem/1.15 var(--serif);letter-spacing:-.01em}
.det-paradas>summary{align-items:center}
.det-paradas .det-sub{display:inline-flex;align-items:center;min-height:44px;padding:0 20px;background:var(--ink);color:var(--bg);font:500 .95rem/1 var(--sans);white-space:nowrap;border:1px solid var(--ink)}
.det-paradas .det-sub::after{content:"Ver las paradas  +"}
.det-paradas[open] .det-sub{background:transparent;color:var(--ink)}
.det-paradas[open] .det-sub::after{content:"Ocultar  −"}
.det-paradas>summary:hover .det-sub{opacity:.85}
.det-paradas .det-nota{margin:0 4px 4px;font-size:.9rem;color:var(--mut);max-width:68ch}
.det-paradas[open]{border-bottom:0}
.parada{all:unset;box-sizing:border-box;display:grid;grid-template-columns:36px minmax(0,1fr) auto;gap:2px 14px;width:100%;padding:14px 2px;border-bottom:1px solid var(--line);cursor:pointer;min-height:44px}
.parada:hover{background:var(--surf2)}
.parada:focus-visible{outline:2px solid var(--foco);outline-offset:-2px}
.parada[aria-current=true]{background:var(--surf2)}
.parada .no{grid-row:1/4;font:400 1.5rem/1 var(--serif);font-variant-numeric:lining-nums;padding-top:2px}
.parada .nom{font:400 1.2rem/1.15 var(--serif);overflow-wrap:anywhere}
.parada .dir,.parada .por{font-size:.88rem;color:var(--mut);overflow-wrap:anywhere;grid-column:2}
.parada .mi{grid-column:3;grid-row:1;text-align:right;font-size:.82rem;color:var(--mut);white-space:nowrap}
.parada .es{grid-column:3;grid-row:2;justify-self:end}
.parada.hecha .nom{text-decoration:line-through;text-decoration-thickness:1px}
.parada.hecha .no,.parada.hecha .nom,.parada.hecha .dir,.parada.hecha .por,.parada.hecha .mi{opacity:.5}
@media (max-width:520px){.parada{grid-template-columns:30px minmax(0,1fr)}.parada .mi,.parada .es{grid-column:2;grid-row:auto;justify-self:start;text-align:left}}

/* mapa */
.mapa-w{margin:0}
.mapa{position:relative;width:100%;height:520px;border:1px solid var(--line2);background:var(--surf2);overflow:hidden;touch-action:none;cursor:grab;user-select:none;-webkit-user-select:none}
.mapa.mueve{cursor:grabbing}
@media (max-width:640px){.mapa{height:340px}}
.m-escena{position:absolute;inset:0;will-change:transform}
.m-teselas{position:absolute;inset:0;overflow:hidden;filter:grayscale(.85) contrast(.95) brightness(1.03)}
@media (prefers-color-scheme:dark){.m-teselas{filter:grayscale(1) brightness(.5) contrast(1.15)}}
.m-teselas img{position:absolute;width:256px;height:256px;max-width:none;display:block;-webkit-user-drag:none;pointer-events:none}
.m-svg{position:absolute;inset:0;width:100%;height:100%;display:block}
.m-svg text{font:500 11px var(--sans);fill:var(--ink);paint-order:stroke;stroke:var(--bg);stroke-width:3px;stroke-linejoin:round}
.m-svg .num-p{font:600 12px var(--sans);fill:var(--bg);stroke:none;text-anchor:middle;pointer-events:none}
.m-svg .cuad line{stroke:var(--line2);stroke-width:1}
.m-svg .linea-h{fill:none;stroke:var(--bg);stroke-width:6;stroke-linejoin:round;stroke-linecap:round;opacity:.85}
.m-svg .linea-r{fill:none;stroke:var(--ink);stroke-width:2.2;stroke-linejoin:round;stroke-linecap:round}
.m-svg .pt{cursor:pointer}
.m-svg .pt .hit{fill:transparent}
.m-svg .pt .f{fill:var(--c);stroke:var(--ink);stroke-width:1.4}
.m-svg .pt.e-NUEVO .f{fill:var(--bg)}
.m-svg .pt.e-CITA .f,.m-svg .pt.e-CONTADOR .f,.m-svg .pt.e-INFORME .f,.m-svg .pt.e-PROPUESTA .f,.m-svg .pt.e-GANADO .f{stroke:var(--acc)}
.m-svg .pt.e-NO_CONTACTAR .f{stroke:var(--warn)}
.m-svg .pt.e-PERDIDO .f,.m-svg .pt.e-EN_PAUSA .f{stroke:var(--mut);stroke-dasharray:2 2}
.m-svg .pt.parada-p .f{fill:var(--ink);stroke:var(--bg);stroke-width:2}
.m-svg .pt.parada-p.hecha .f{fill:var(--bg);stroke:var(--mut);stroke-width:1.6;stroke-dasharray:3 2}
.m-svg .pt.parada-p.hecha .num-p{fill:var(--mut)}
.m-svg .pt .anillo{fill:none;stroke:var(--ink);stroke-width:2}
.m-svg .origen .f{fill:var(--acc);stroke:var(--bg);stroke-width:2}
.m-ctl{position:absolute;left:12px;top:12px;display:grid;border:1px solid var(--ink);background:var(--bg);z-index:3}
.m-ctl button{width:44px;height:44px;border:0;background:transparent;font:400 1.5rem/1 var(--sans)}
.m-ctl button+button{border-top:1px solid var(--ink)}
.m-ctl button:hover{background:var(--surf2)}
.m-ctl button[disabled]{opacity:.35;cursor:not-allowed}
.m-atr{position:absolute;right:0;bottom:0;margin:0;padding:2px 8px;background:color-mix(in srgb,var(--bg) 88%,transparent);font-size:.72rem;color:var(--mut);z-index:3}
.m-atr a{color:var(--mut)}
.m-vacio{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;padding:24px;text-align:center;color:var(--mut);margin:0}
.leyenda{display:flex;flex-wrap:wrap;gap:6px 18px;margin:14px 0 0;padding:0;list-style:none;font-size:.82rem;color:var(--mut)}
.leyenda li{display:inline-flex;gap:7px;align-items:center}
.leyenda svg{width:14px;height:14px}
.leyenda .f{fill:var(--c);stroke:var(--ink);stroke-width:1.4}
.leyenda .e-NUEVO .f{fill:var(--bg)}
.leyenda .e-CITA .f,.leyenda .e-CONTADOR .f,.leyenda .e-INFORME .f,.leyenda .e-PROPUESTA .f,.leyenda .e-GANADO .f{stroke:var(--acc)}
.leyenda .e-NO_CONTACTAR .f{stroke:var(--warn)}

/* actividad */
.acts{list-style:none;margin:0;padding:0;max-width:760px;border-top:1px solid var(--ink)}
.act{display:grid;grid-template-columns:110px minmax(0,1fr);gap:2px 16px;padding:12px 0;border-bottom:1px solid var(--line)}
.act time{color:var(--mut);font-size:.82rem;font-variant-numeric:tabular-nums;padding-top:2px}
.act .tx{overflow-wrap:anywhere}
.act .tx b{font:400 1.05rem/1.2 var(--serif)}
.act .nota{display:block;color:var(--mut);font-size:.9rem}
.org{font-size:.7rem;text-transform:uppercase;letter-spacing:.08em;color:var(--mut);border:1px solid var(--line2);padding:0 6px;margin-left:8px;vertical-align:1px}
@media (max-width:420px){.act{grid-template-columns:1fr}}

/* detalle */
.velo{position:fixed;inset:0;background:rgba(10,10,8,.4);z-index:40;opacity:0;pointer-events:none;transition:opacity .2s}
.velo.on{opacity:1;pointer-events:auto}
.det{position:fixed;z-index:50;background:var(--bg);color:var(--ink);display:flex;flex-direction:column;
  right:0;top:0;bottom:0;width:min(520px,100vw);border-left:1px solid var(--ink);transform:translateX(102%);transition:transform .25s var(--ease);visibility:hidden}
.det.on{transform:none;visibility:visible}
@media (max-width:719px){.det{top:auto;left:0;right:0;width:auto;max-height:90dvh;height:90dvh;border-left:0;border-top:1px solid var(--ink);transform:translateY(102%)}}
@media (prefers-reduced-motion:reduce){.det,.velo{transition:none}.estado-sync.act i{animation:none}html{scroll-behavior:auto}}
.det-cab{padding:20px 20px 14px;border-bottom:1px solid var(--line2);display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;align-items:start}
.det-cab h2{font:400 1.8rem/1.08 var(--serif);letter-spacing:-.015em;overflow-wrap:anywhere}
.det-cab p{margin:0;color:var(--mut);font-size:.9rem;grid-column:1}
.det-cab .cerrar{grid-column:2;grid-row:1/3}
.asa{display:none}
.det-cuerpo{overflow:auto;padding:20px 20px calc(32px + env(safe-area-inset-bottom));flex:1;-webkit-overflow-scrolling:touch}
.bl{padding:20px 0;border-top:1px solid var(--line)}
.bl:first-child{border-top:0;padding-top:0}
.bl h3{font:500 .72rem/1.2 var(--sans);letter-spacing:.1em;text-transform:uppercase;color:var(--mut);margin-bottom:10px}
.contacto{display:grid;gap:8px}
.acc2{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.dato{display:block;overflow-wrap:anywhere}
.aviso{border:1px solid var(--warn);color:var(--warn);padding:10px 12px;margin:0 0 8px;font-size:.92rem}
.aviso.neutro{border-color:var(--line2);color:var(--ink)}
.lst{margin:0;padding-left:18px;display:grid;gap:6px}
.lst li{overflow-wrap:anywhere}
.lst small{display:block;color:var(--mut)}
.botones{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.botones .btn{min-height:48px}
.botones .btn.prim{grid-column:1/-1}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.chipf{min-height:44px;padding:6px 14px;border:1px solid var(--line2);background:transparent;border-radius:0}
.chipf:hover{border-color:var(--ink)}
.chipf[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.etq{display:block;font-size:.85rem;color:var(--mut);margin:14px 0 4px}
.conf{border:1px solid var(--warn);padding:12px;margin-top:10px}
.conf p{margin:0 0 10px}
.conf .fila{display:flex;gap:8px;flex-wrap:wrap}
.proc{display:grid;gap:8px}
.proc div{display:grid;grid-template-columns:100px minmax(0,1fr);gap:2px 12px;font-size:.88rem}
.proc dt{color:var(--mut)}
.proc dd{margin:0;overflow-wrap:anywhere}
@media (max-width:420px){.proc div{grid-template-columns:1fr}}
.linea{list-style:none;margin:0;padding:0 0 0 18px;border-left:1px solid var(--line2);display:grid;gap:14px}
.linea li{position:relative}
.linea li::before{content:"";position:absolute;left:-23px;top:.5em;width:9px;height:9px;border-radius:50%;background:var(--bg);border:1px solid var(--ink)}
.linea time{display:block;font-size:.8rem;color:var(--mut)}
.nota-prev{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.9rem;color:var(--mut);margin:0}

/* aviso flotante */
.toast{position:fixed;left:50%;bottom:calc(16px + env(safe-area-inset-bottom));transform:translate(-50%,20px);z-index:70;max-width:min(560px,calc(100vw - 24px));
  background:var(--ink);color:var(--bg);padding:10px 12px 10px 16px;display:flex;align-items:center;gap:12px;
  opacity:0;pointer-events:none;transition:opacity .2s,transform .2s var(--ease)}
.toast.on{opacity:1;transform:translate(-50%,0);pointer-events:auto}
.toast.err{background:var(--warn);color:var(--bg)}
.toast button{background:transparent;border:1px solid currentColor;color:inherit;border-radius:0;min-height:44px;padding:4px 14px;font-weight:500}
@media (min-width:720px){.toast{left:24px;transform:translateY(20px)}.toast.on{transform:none}}

/* diálogo nueva corrida */
dialog{border:1px solid var(--ink);border-radius:0;padding:0;background:var(--bg);color:var(--ink);width:min(440px,calc(100vw - 24px))}
dialog::backdrop{background:rgba(10,10,8,.5)}
dialog form{padding:24px;display:grid;gap:4px}
dialog h2{font:400 1.6rem/1.1 var(--serif);margin-bottom:8px}
dialog .fila{display:flex;gap:8px;justify-content:flex-end;margin-top:16px}
.foto .solo-vivo{display:none!important}
@media print{.cab,.det,.velo,.toast,.m-ctl{display:none}body{background:#fff}}
</style>
</head>
<body class="__MODO__">
<a class="saltar" href="#main">Saltar al contenido</a>
<header class="cab">
  <div class="cab-in">
    <div class="marca">
      <h1 id="negocio">Panel de seguimiento</h1>
      <p><span class="estado-sync" id="sync" role="status"><i></i><span id="sync-t">Cargando</span></span></p>
    </div>
    <div class="ctl">
      <a class="btn txt solo-vivo" id="a-docs" href="#">Documentación</a>
      <label class="sr" for="sel-corrida">Corrida</label>
      <select id="sel-corrida" aria-label="Corrida"></select>
      <button class="btn prim solo-vivo" id="b-nueva" type="button">Nueva corrida</button>
    </div>
  </div>
</header>

<main id="main">
  <section class="sec sec-cifras" aria-labelledby="h-cifras">
    <h2 id="h-cifras">La corrida en cifras</h2>
    <p class="sub-corrida" id="sub-corrida"></p>
    <div class="cifras" id="cifras" role="list"></div>
    <ul class="frases" id="frases"></ul>
    <div class="semana" id="semana" hidden></div>
  </section>

  <section class="sec sec-ruta" aria-labelledby="h-ruta">
    <h2 id="h-ruta">Ruta</h2>
    <div id="ruta-res"></div>
    <form class="form-ruta solo-vivo" id="form-ruta" hidden>
      <div><label class="etq" for="r-max">Cuántas paradas</label><input id="r-max" type="number" inputmode="numeric" min="1" max="30" value="12"></div>
      <div><label class="etq" for="r-radio">Radio en km</label><input id="r-radio" type="number" inputmode="decimal" min="0.1" max="25" step="0.1" value="2"></div>
      <div class="fila">
        <button class="btn prim" type="submit" id="r-ok">Calcular la ruta</button>
        <button class="btn" type="button" id="r-no">Cancelar</button>
      </div>
      <p class="calc" id="r-est" role="status" aria-live="polite"></p>
    </form>
    <div class="mapa-w">
      <div class="conmuta" id="conmuta" role="group" aria-label="Qué negocios enseña el mapa" hidden>
        <button type="button" id="m-ruta" aria-pressed="true">Solo la ruta</button><button type="button" id="m-todos" aria-pressed="false">Todos</button>
      </div>
      <div class="mapa" id="mapa"></div>
      <ul class="leyenda" id="leyenda"></ul>
      <p class="cuenta" id="mapa-nota"></p>
      <p class="cuenta" id="mapa-fb" role="status"></p>
    </div>
    <details class="det-paradas" id="det-paradas" hidden>
      <summary><span class="det-tit" id="det-paradas-tit">Los negocios de esta ruta</span><span class="det-sub" aria-hidden="true"></span></summary>
      <p class="det-nota">Son solo los negocios que entran en la ruta, en el orden de visita. <a href="#h-lista">La lista completa de negocios, por puntuación, está más abajo.</a></p>
      <ol class="paradas" id="paradas"></ol>
    </details>
  </section>

  <section class="sec sec-embudo" aria-labelledby="h-emb">
    <h2 id="h-emb">Dónde está cada negocio</h2>
    <ul class="emb" id="embudo"></ul>
  </section>

  <section class="sec sec-hoy" aria-labelledby="h-hoy">
    <h2 id="h-hoy">Hoy toca</h2>
    <div id="hoy"></div>
  </section>

  <section class="sec sec-lista" aria-labelledby="h-lista">
    <h2 id="h-lista">Negocios</h2>
    <div class="barra-lista">
      <div class="busca">
        <label class="sr" for="q">Buscar un negocio</label>
        <input id="q" type="search" placeholder="Buscar por nombre, calle o motivo" autocomplete="off" spellcheck="false">
      </div>
      <div class="fil">
        <label class="sr" for="f-estado">Estado</label><select id="f-estado"></select>
        <label class="sr" for="f-canal">Canal</label><select id="f-canal"></select>
        <label class="sr" for="f-orden">Orden</label>
        <select id="f-orden"><option value="punt">Por puntuación</option><option value="prox">Por próxima acción</option><option value="nom">Por nombre</option></select>
      </div>
    </div>
    <p class="cuenta" id="cuenta" aria-live="polite"></p>
    <p class="orden-nota" id="orden-nota"></p>
    <ul class="negocios" id="lista"></ul>
  </section>

  <section class="sec sec-comp" aria-labelledby="h-comp">
    <h2 id="h-comp">Comparar corridas</h2>
    <div id="comp"></div>
  </section>

  <section class="sec sec-act" aria-labelledby="h-act">
    <h2 id="h-act">Actividad reciente</h2>
    <ul class="acts" id="acts"></ul>
  </section>
</main>

<div class="velo" id="velo"></div>
<aside class="det" id="det" role="dialog" aria-modal="true" aria-labelledby="det-t" aria-hidden="true">
  <div class="asa" aria-hidden="true"></div>
  <div class="det-cab">
    <h2 id="det-t"></h2>
    <button class="btn mini cerrar" id="det-x" type="button" aria-label="Cerrar">Cerrar</button>
    <p id="det-s"></p>
  </div>
  <div class="det-cuerpo" id="det-c"></div>
</aside>

<div class="toast" id="toast" role="status" aria-live="polite"><span id="toast-t"></span><button type="button" id="toast-b" hidden>Deshacer</button></div>

<dialog id="dlg-nueva" aria-labelledby="dlg-t">
  <form method="dialog" id="form-nueva">
    <h2 id="dlg-t">Nueva corrida</h2>
    <p class="mut" style="margin:0 0 8px">Una corrida es una tanda de búsqueda con nombre. Se queda como la activa.</p>
    <label class="etq" for="n-nombre">Nombre</label>
    <input id="n-nombre" type="text" maxlength="120" placeholder="Dentistas Málaga centro" required>
    <label class="etq" for="n-nota">Nota (opcional)</label>
    <input id="n-nota" type="text" maxlength="300">
    <div class="fila">
      <button class="btn" type="button" id="n-cancel">Cancelar</button>
      <button class="btn prim" type="submit">Crear corrida</button>
    </div>
  </form>
</dialog>

<script type="application/json" id="inicial">__DATOS__</script>
<script>
(function(){
"use strict";
var MODO=document.body.className.indexOf("foto")>=0?"foto":"vivo";
var ESTADOS=["NUEVO","CONTACTADO","RESPONDIO","CITA","CONTADOR","INFORME","PROPUESTA","GANADO","PERDIDO","NO_CONTACTAR","EN_PAUSA"];
var NOM_ESTADO={NUEVO:"Nuevo",CONTACTADO:"Contactado",RESPONDIO:"Respondió",CITA:"Cita",CONTADOR:"Contador instalado",INFORME:"Informe entregado",PROPUESTA:"Propuesta",GANADO:"Ganado",PERDIDO:"Perdido",NO_CONTACTAR:"No contactar",EN_PAUSA:"En pausa"};
/* Los dos pasos del contador de llamadas solo se enseñan a quien vende así: negocio.md lo dice ("contador": true)
   o ya hay algún negocio en ellos. Para los demás el panel queda como siempre. */
var ESTADOS_CONTADOR=["CONTADOR","INFORME"];
function usaContador(){
  var e=S.estado||{},n=e.negocio||{},sem=(e.semana||{}),i,k;
  if(n.contador===true||n.contador==="si"||n.contador===1)return true;
  var fs=e.fichas||[];for(i=0;i<fs.length;i++){if(ESTADOS_CONTADOR.indexOf(fs[i].estado)>=0)return true;}
  for(k in sem){if(sem[k]&&sem[k].acumulado&&(sem[k].acumulado.contadores||sem[k].acumulado.informes))return true;}
  return false;
}
function estadosVisibles(){var u=usaContador();return ESTADOS.filter(function(e){return u||ESTADOS_CONTADOR.indexOf(e)<0;});}
var NOM_CANAL={pausa:"Otra ronda de tres toques (en pausa)",visita:"Visita",llamada:"Llamada",carta:"Carta",dm:"DM",email:"Email",whatsapp:"WhatsApp"};
var VERBO_CANAL={visita:"visitas",llamada:"llamadas",carta:"cartas",dm:"mensajes directos",email:"emails",whatsapp:"mensajes de WhatsApp"};
var NOM_ORIGEN={panel:"panel",voz:"voz",cli:"cli",importado:"importado"};
var TOKEN="";
try{TOKEN=new URLSearchParams(location.search).get("t")||"";if(TOKEN)sessionStorage.setItem("cz_t",TOKEN);else TOKEN=sessionStorage.getItem("cz_t")||"";}catch(e){}
var S={estado:null,corrida:null,sel:null,q:"",fe:"",fc:"",orden:"punt",pagina:1,firma:null,hist:null,ocupado:false,mapaModo:"ruta",calculando:false};
var $=function(id){return document.getElementById(id);};

function h(tag,attrs){
  var el=document.createElement(tag),i,k,c;
  if(attrs){for(k in attrs){if(!Object.prototype.hasOwnProperty.call(attrs,k)||attrs[k]==null||attrs[k]===false)continue;
    if(k==="class")el.className=attrs[k];else if(k==="text")el.textContent=attrs[k];
    else if(k.slice(0,2)==="on")el.addEventListener(k.slice(2),attrs[k]);else el.setAttribute(k,attrs[k]===true?"":String(attrs[k]));}}
  for(i=2;i<arguments.length;i++){c=arguments[i];if(c==null||c===false)continue;
    if(Array.isArray(c)){c.forEach(function(x){if(x!=null)el.appendChild(typeof x==="string"?document.createTextNode(x):x);});}
    else el.appendChild(typeof c==="string"||typeof c==="number"?document.createTextNode(String(c)):c);}
  return el;
}
function vaciar(el){while(el.firstChild)el.removeChild(el.firstChild);}
function svg(tag,attrs){var el=document.createElementNS("http://www.w3.org/2000/svg",tag),k;
  for(k in (attrs||{}))el.setAttribute(k,attrs[k]);for(var i=2;i<arguments.length;i++)if(arguments[i])el.appendChild(arguments[i]);return el;}
function pl(n,s,p){return n+" "+(n===1?s:p);}
function urlSegura(u){return /^https?:\/\/[^\s<>"'`\\]+$/i.test(u||"")?u:"";}
function norm(s){return String(s||"").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g,"");}

/* fechas */
function iso(d){return d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");}
function parse(s){var m=/^(\d{4})-(\d{2})-(\d{2})/.exec(s||"");return m?new Date(+m[1],+m[2]-1,+m[3]):null;}
function hoyISO(){return (S.estado&&S.estado.fecha)||iso(new Date());}
function sumar(n){var d=parse(hoyISO());d.setDate(d.getDate()+n);return iso(d);}
function lunesQueViene(){var d=parse(hoyISO()),n=((8-d.getDay())%7)||7;d.setDate(d.getDate()+n);return iso(d);}
function diasEntre(a,b){return Math.round((parse(b)-parse(a))/864e5);}
function fechaLarga(s){var d=parse(s);if(!d)return "";var dif=diasEntre(hoyISO(),s);
  if(dif===0)return "hoy";if(dif===1)return "mañana";if(dif===-1)return "ayer";
  return d.toLocaleDateString("es-ES",{weekday:"short",day:"numeric",month:"short"}).replace(".","");}
function cuando(s){return fechaLarga(s);}
function fechaHora(ts){var m=/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/.exec(ts||"");if(!m)return ts||"";
  var f=fechaLarga(m[1]);return (f==="hoy"?"hoy":f)+", "+m[2];}

/* datos */
function fichas(){return (S.estado&&S.estado.fichas)||[];}
function porId(id){var a=fichas(),i;for(i=0;i<a.length;i++)if(a[i].id===id)return a[i];return null;}
function nombreCorrida(id){var c=((S.estado&&S.estado.corridas)||[]).filter(function(x){return x.id===id;})[0];return c?c.nombre:id;}

/* peticiones */
function api(ruta,opts){
  opts=opts||{};opts.headers=Object.assign({"X-Cz-Token":TOKEN},opts.headers||{});
  return fetch(ruta,opts).then(function(r){return r.json().catch(function(){return {ok:false,motivo:"Respuesta no válida."};}).then(function(j){j._status=r.status;return j;});});
}
function cargar(silencioso){
  if(MODO==="foto")return Promise.resolve();
  if(!silencioso)sync("act","Actualizando");
  var q=S.corrida?"?corrida="+encodeURIComponent(S.corrida):"";
  return api("/api/estado"+q).then(function(j){
    if(j._status===403){sync("mal","El enlace ha caducado");mensaje("Este enlace ya no vale. Vuelve a abrir el panel con «cz panel».",true);return;}
    if(!j.fichas){sync("mal","No se pudo cargar");return;}
    aplicarEstado(j);sync("ok","Al día");
  }).catch(function(){sync("mal","Sin conexión con el panel");});
}
function aplicarEstado(j){
  S.estado=j;S.firma=j.firma;
  if(S.corrida===null)S.corrida=j.corrida;
  pintarTodo();
}
function sync(modo,t){var e=$("sync");e.className="estado-sync "+(modo==="act"?"act":modo==="mal"?"mal":"");$("sync-t").textContent=t;}
function vigilar(){
  if(MODO==="foto")return;
  setInterval(function(){
    if(document.hidden||S.ocupado)return;
    api("/api/version").then(function(v){
      if(v._status===403){sync("mal","El enlace ha caducado");return;}
      if(v.firma!=null&&v.firma!==S.firma){cargar(false);}else if(v.firma!=null){sync("ok","Al día");}
    }).catch(function(){sync("mal","Sin conexión con el panel");});
  },3000);
  document.addEventListener("visibilitychange",function(){if(!document.hidden)cargar(true);});
}

/* ---------- cifras ---------- */
function resumenDe(r){
  r=r||{};var f=fichas(),n=r.leads;
  if(n==null)n=f.length;
  return {leads:n,contactados:r.contactados||0,respondieron:r.respondieron||0,citas:r.citas||0,propuestas:r.propuestas||0,
    ganados:r.ganados||0,perdidos:r.perdidos||0,por_canal:r.por_canal||{},por_fuente:r.por_fuente||{},por_estado:r.por_estado||null};
}
function cadaN(a,b){
  if(!b)return null;if(!a)return {ninguno:true};
  var n=Math.max(1,Math.round(b/a));return {n:n};
}
function frase(a,b,sujeto,verbo,ninguno){
  var c=cadaN(a,b);if(!c)return null;
  if(c.ninguno)return [h("b",{text:ninguno}),"."];
  return [h("b",{text:c.n===1?"Todos "+sujeto+" "+verbo.pl:"1 de cada "+c.n+" "+sujeto+" "+verbo.sg}),"."];
}
function pintarCifras(){
  var r=resumenDe(S.estado.resumen);
  var datos=[["Negocios",r.leads,false],["Contactados",r.contactados,false],["Respondieron",r.respondieron,false],["Citas",r.citas,true],["Ganados",r.ganados,true]];
  var c=$("cifras");vaciar(c);
  datos.forEach(function(d){c.appendChild(h("div",{class:"cifra"+(d[2]?" gran":""),role:"listitem"},h("span",{class:"n",text:String(d[1])}),h("span",{class:"t",text:d[0]})));});
  var sub=$("sub-corrida");vaciar(sub);
  var est=S.estado,idc=est.corrida;
  if(idc==="todas"){sub.appendChild(h("span",null,h("b",{text:"Todas las corridas"})," juntas"));}
  else{
    var co=(est.corridas||[]).filter(function(x){return x.id===idc;})[0]||{};
    sub.appendChild(h("span",null,h("b",{text:co.nombre||idc}),co.fecha?" · desde "+(fechaLarga(co.fecha)||co.fecha):""," · "+(co.estado==="cerrada"?"cerrada":"abierta")+(idc===est.activa?" · activa":"")));
    if(MODO==="vivo"){
      if(idc!==est.activa&&co.estado!=="cerrada")sub.appendChild(h("button",{class:"btn mini",type:"button",onclick:function(){accionCorrida("usar",idc);}},"Dejarla activa"));
      if(co.estado!=="cerrada")sub.appendChild(h("button",{class:"btn mini",type:"button",onclick:function(){if(confirm("¿Cerrar la corrida «"+(co.nombre||idc)+"»? Sus datos se conservan."))accionCorrida("cerrar",idc);}},"Cerrarla"));
    }
  }
  var fr=$("frases");vaciar(fr);
  var lis=[];
  var tot=r.leads;
  if(tot&&!r.contactados)lis.push([h("b",{text:"Aún no has contactado a nadie"}),": hay "+pl(tot,"negocio","negocios")+" esperando."]);
  else if(tot)lis.push([h("b",{text:"Has contactado a "+r.contactados+" de "+tot}),pctTxt(r.contactados,tot)+"."]);
  var f1=frase(r.respondieron,r.contactados,"contactados",{sg:"responde",pl:"responden"},"Ninguno de los "+r.contactados+" contactados ha respondido todavía");if(f1&&r.contactados)lis.push(f1);
  var f2=frase(r.citas,r.contactados,"contactados",{sg:"acaba en cita",pl:"acaban en cita"},"Ninguno de los "+r.contactados+" contactados ha llegado a cita todavía");if(f2&&r.contactados)lis.push(f2);
  var f3=frase(r.ganados,r.citas,"citas",{sg:"acaba en venta",pl:"acaban en venta"},"Ninguna de las "+r.citas+" citas ha acabado en venta todavía");if(f3&&r.citas)lis.push(f3);
  var mc=mejorDe(r.por_canal,"citas");
  if(mc&&mc.v>0){var cc=r.por_canal[mc.k]||{};var fc=cadaN(cc.citas,cc.contactados);
    lis.push(fc&&fc.n?[h("b",{text:"1 de cada "+fc.n+" "+(VERBO_CANAL[mc.k]||mc.k)+" acaba en cita"})," (tu mejor canal)."]:[h("b",{text:"Mejor canal: "+(NOM_CANAL[mc.k]||mc.k).toLowerCase()}),", con "+pl(mc.v,"cita","citas")+"."]);}
  lis.forEach(function(x){fr.appendChild(h("li",null,x));});
}
/* los seis números del resumen semanal: solo para quien vende con el contador */
var SEM_CUAL="pasada";
function pintarSemana(){
  var caja=$("semana"),sem=(S.estado||{}).semana;vaciar(caja);
  if(!sem||!usaContador()){caja.hidden=true;return;}
  caja.hidden=false;
  var s=sem[SEM_CUAL]||sem.pasada||sem.actual;if(!s)return;
  caja.appendChild(h("h3",{text:"Resumen de la semana"}));
  caja.appendChild(h("p",{class:"mut",style:"margin:0;font-size:.9rem",text:"Seis números contados en lo que has apuntado. Cópialos y pégalos: el panel no envía nada."}));
  var pre=h("pre",{id:"sem-txt",tabindex:"0",text:s.texto||""});caja.appendChild(pre);
  var fila=h("div",{class:"fila"});
  fila.appendChild(h("button",{class:"btn mini",type:"button",onclick:function(ev){
    var b=ev.currentTarget,ok=function(){b.textContent="Copiado";setTimeout(function(){b.textContent="Copiar";},1800);};
    var t=s.texto||"";
    if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(t).then(ok,function(){seleccionar(pre);});}
    else{seleccionar(pre);try{if(document.execCommand("copy"))ok();}catch(e){}}
  }},"Copiar"));
  [["pasada","La semana pasada"],["actual","Esta semana"]].forEach(function(o){
    if(!sem[o[0]])return;
    fila.appendChild(h("button",{class:"chipf",type:"button","aria-pressed":SEM_CUAL===o[0]?"true":"false",onclick:function(){SEM_CUAL=o[0];pintarSemana();}},o[1]));
  });
  caja.appendChild(fila);
}
function seleccionar(el){try{var r=document.createRange();r.selectNodeContents(el);var x=window.getSelection();x.removeAllRanges();x.addRange(r);}catch(e){}}
function pctTxt(a,b){return b?" ("+Math.round(100*a/b)+" %)":"";}
function mejorDe(obj,clave){var best=null,k;obj=obj||{};
  for(k in obj){if(!Object.prototype.hasOwnProperty.call(obj,k))continue;var v=(obj[k]||{})[clave]||0;if(!best||v>best.v)best={k:k,v:v};}return best;}

/* ---------- embudo ---------- */
function conteoEstados(){
  var c={},i;ESTADOS.forEach(function(e){c[e]=0;});
  fichas().forEach(function(f){c[f.estado]=(c[f.estado]||0)+1;});return c;
}
function pintarEmbudo(){
  var c=conteoEstados(),max=1,ul=$("embudo");vaciar(ul);
  var EV=estadosVisibles();
  EV.forEach(function(e){if(c[e]>max)max=c[e];});
  if(!fichas().length){ul.appendChild(h("li",{class:"vacio",text:"Todavía no hay negocios en esta corrida."}));return;}
  EV.forEach(function(e){
    var w=c[e]?Math.max(3,Math.round(100*c[e]/max)):0;
    var b=h("button",{type:"button","aria-pressed":S.fe===e?"true":"false","aria-label":NOM_ESTADO[e]+": "+pl(c[e],"negocio","negocios")+". Filtrar la lista.",
        onclick:function(){S.fe=(S.fe===e?"":e);S.pagina=1;$("f-estado").value=S.fe;pintarLista();pintarEmbudo();pintarMapa();$("h-lista").scrollIntoView({behavior:"smooth",block:"start"});}},
      h("span",{class:"nom",text:NOM_ESTADO[e]}),
      h("span",{class:"pista"},h("span",{class:"barra e-"+e,style:"width:"+w+"%"})),
      h("span",{class:"cant",text:String(c[e])}));
    ul.appendChild(h("li",null,b));
  });
}

/* ---------- hoy toca ---------- */
function textoAccion(t){return t.proxima_accion||"Mirar qué toca con este negocio";}
function pintarHoy(){
  var cont=$("hoy");vaciar(cont);
  var lista=(S.estado.hoy||[]);
  if(!lista.length){
    var hayAlgo=fichas().some(function(f){return f.fecha_proxima;});
    cont.appendChild(h("p",{class:"vacio",text:hayAlgo?"Nada pendiente para hoy. Lo siguiente está en la lista, con su fecha.":
      "Nada pendiente para hoy. Cuando apuntes un contacto con «próxima fecha», lo verás aquí ese día."}));return;}
  var grupos={},orden=[],total=lista.length;
  if(!S.hoyTodo&&total>8)lista=lista.slice(0,8);
  lista.forEach(function(t){var k=t.canal||"otros";if(!grupos[k]){grupos[k]=[];orden.push(k);}grupos[k].push(t);});
  orden.sort(function(a,b){return grupos[b].length-grupos[a].length;});
  orden.forEach(function(k){
    var ul=h("ul",{class:"tareas"});
    grupos[k].forEach(function(t){
      var tarde=t.dias_atraso>0;
      ul.appendChild(h("li",null,h("button",{class:"tarea",type:"button",onclick:function(){abrir(t.id);}},
        h("span",{class:"q"},h("b",{text:t.nombre}),h("span",{class:"cuando"+(tarde?" tarde":""),text:tarde?"Atrasada "+pl(t.dias_atraso,"día","días"):"Hoy"})),
        h("span",{class:"fr",text:textoAccion(t)}))));
    });
    cont.appendChild(h("div",{class:"grupo"},h("h3",null,k==="otros"?"Sin canal":(NOM_CANAL[k]||k),h("span",{text:pl(grupos[k].length,"pendiente","pendientes")})),ul));
  });
  if(total>8)cont.appendChild(h("button",{class:"btn mini",type:"button",style:"margin-top:12px","aria-expanded":S.hoyTodo?"true":"false",
    onclick:function(){S.hoyTodo=!S.hoyTodo;pintarHoy();}},S.hoyTodo?"Ver solo las primeras 8":"Ver las "+total+" de hoy"));
}

/* ---------- comparativa ---------- */
function pintarComparativa(){
  var cont=$("comp");vaciar(cont);
  var cs=(S.estado.comparativa||[]).map(resumenDe);
  var info=(S.estado.corridas||[]);
  if(!cs.length||!info.length){cont.appendChild(h("p",{class:"vacio",text:"Aún no hay corridas que comparar. Crea una con «Nueva corrida» y compara las siguientes."}));return;}
  var maxT=0;cs.forEach(function(r){var t=r.contactados?r.citas/r.contactados:0;if(t>maxT)maxT=t;});
  var tb=h("tbody");
  info.forEach(function(co,i){
    var r=cs[i]||resumenDe({}),tasa=r.contactados?r.citas/r.contactados:0;
    var w=maxT>0?Math.max(tasa>0?4:0,Math.round(70*tasa/maxT)):0;
    tb.appendChild(h("tr",{class:co.id===S.estado.corrida?"sel":null},
      h("td",{text:co.nombre||co.id}),
      h("td",{"data-l":"Negocios",text:String(r.leads)}),
      h("td",{"data-l":"Contactados",text:String(r.contactados)}),
      h("td",{"data-l":"Citas",text:String(r.citas)}),
      h("td",{"data-l":"Ganados",text:String(r.ganados)}),
      h("td",{"data-l":"Citas por contacto"},h("span",{class:"mb"},h("i",{style:"width:"+w+"px","aria-hidden":"true"}),r.contactados?Math.round(100*tasa)+" %":"–"))));
  });
  cont.appendChild(h("div",{class:"tabla-w"},h("table",{class:"comp"},
    h("thead",null,h("tr",null,["Corrida","Negocios","Contactados","Citas","Ganados","Citas por contacto"].map(function(t){return h("th",{scope:"col",text:t});}))),tb)));
  var canal={},fuente={};
  cs.forEach(function(r){
    Object.keys(r.por_canal).forEach(function(k){var x=r.por_canal[k]||{};canal[k]=canal[k]||{contactados:0,citas:0};canal[k].contactados+=x.contactados||0;canal[k].citas+=x.citas||0;});
    Object.keys(r.por_fuente).forEach(function(k){var x=r.por_fuente[k]||{};fuente[k]=fuente[k]||{leads:0,citas:0};fuente[k].leads+=x.leads||0;fuente[k].citas+=x.citas||0;});
  });
  var bc=mejorDe(canal,"citas"),bf=mejorDe(fuente,"citas"),m=h("div",{class:"mejores"});
  if(bc&&bc.v>0){var x=canal[bc.k];m.appendChild(h("p",{style:"margin:0"},"Canal que más citas da: ",h("b",{text:(NOM_CANAL[bc.k]||bc.k).toLowerCase()}),", con "+pl(bc.v,"cita","citas")+(x.contactados?" en "+pl(x.contactados,"contacto","contactos"):"")+"."));}
  if(bf&&bf.v>0){m.appendChild(h("p",{style:"margin:0"},"Fuente que más citas da: ",h("b",{text:bf.k}),", con "+pl(bf.v,"cita","citas")+"."));}
  if(!m.firstChild)m.appendChild(h("p",{class:"mut",style:"margin:0",text:"Todavía no hay citas. Cuando las haya, aquí verás qué canal y qué fuente funcionan mejor."}));
  cont.appendChild(m);
}

/* ---------- lista ---------- */
function filtradas(){
  var q=norm(S.q).trim(),terms=q?q.split(/\s+/):[];
  var a=fichas().filter(function(f){
    if(S.fe&&f.estado!==S.fe)return false;
    if(S.fc&&(f.canal||"")!==S.fc)return false;
    if(terms.length){var hay=norm([f.nombre,f.direccion,f.municipio,f.categoria,(f.razones||[])[0],f.proxima_accion].join(" "));
      for(var i=0;i<terms.length;i++)if(hay.indexOf(terms[i])<0)return false;}
    return true;});
  var cmp={
    punt:function(x,y){return (y.puntuacion||0)-(x.puntuacion||0)||x.nombre.localeCompare(y.nombre,"es");},
    prox:function(x,y){var a1=x.fecha_proxima||"9999",b1=y.fecha_proxima||"9999";return a1<b1?-1:a1>b1?1:(y.puntuacion||0)-(x.puntuacion||0);},
    nom:function(x,y){return x.nombre.localeCompare(y.nombre,"es");}}[S.orden];
  return a.sort(cmp);
}
function primeraRazon(f){var r=(f.razones&&f.razones[0])||"";return r.replace(/^Señal:\s*/,"");}
function pintarLista(){
  var a=filtradas(),ul=$("lista");vaciar(ul);
  var total=fichas().length;
  $("cuenta").textContent=total?(a.length===total?pl(total,"negocio","negocios"):a.length+" de "+total+" negocios"):"";
  if(!total){ul.appendChild(h("li",{class:"vacio",text:"Esta corrida aún no tiene negocios. Busca fuentes con «cz buscar» o pídeselo a Claude."}));return;}
  if(!a.length){ul.appendChild(h("li",{class:"vacio",text:"Ningún negocio coincide con esa búsqueda."},h("br"),h("button",{class:"btn mini",type:"button",style:"margin-top:8px",onclick:function(){S.q="";S.fe="";S.fc="";$("q").value="";$("f-estado").value="";$("f-canal").value="";pintarLista();pintarEmbudo();pintarMapa();}},"Quitar filtros")));return;}
  var nota=$("orden-nota");vaciar(nota);
  if(S.orden==="punt"){nota.appendChild(h("strong",{text:"Ordenados por puntuación, de mayor a menor."}));
    nota.appendChild(document.createTextNode(" El número grande (de 0 a 100) dice cuánto encaja contigo, qué señales tiene, lo fácil que es dar con él y lo cerca que está. Empieza por arriba."));}
  else if(S.orden==="prox"){nota.appendChild(h("strong",{text:"Ordenados por próxima acción."}));nota.appendChild(document.createTextNode(" Primero lo que toca antes. El número grande sigue siendo la puntuación."));}
  else{nota.appendChild(h("strong",{text:"Ordenados por nombre."}));nota.appendChild(document.createTextNode(" El número grande sigue siendo la puntuación."));}
  var hoy=hoyISO(),lim=S.pagina*100;
  a.slice(0,lim).forEach(function(f,i){
    var tarde=f.fecha_proxima&&f.fecha_proxima<hoy&&["NUEVO","CONTACTADO","RESPONDIO","CITA","CONTADOR","INFORME","PROPUESTA"].indexOf(f.estado)>=0;
    var prox=f.proxima_accion?(f.fecha_proxima?cuando(f.fecha_proxima)+": ":"")+f.proxima_accion:(f.fecha_proxima?"Para "+cuando(f.fecha_proxima):"");
    ul.appendChild(h("li",null,h("button",{class:"neg",type:"button","aria-current":S.sel===f.id?"true":null,"data-id":f.id,onclick:function(){abrir(f.id);}},
      h("span",{class:"pun","aria-label":(f.puntuacion!=null?"Puntuación "+Math.round(f.puntuacion)+" de 100":"Sin puntuar")+(S.orden==="punt"?", puesto "+(i+1):"")},
        h("span",{class:"pun-n",text:f.puntuacion!=null?String(Math.round(f.puntuacion)):"·"}),
        h("span",{class:"pun-r",text:S.orden==="punt"?"n.º "+(i+1):"puntos"})),
      h("span",{class:"nom",text:f.nombre}),
      h("span",{class:"der"},h("span",{class:"chip e-"+f.estado,text:NOM_ESTADO[f.estado]||f.estado}),
        h("span",{class:"pts",text:(f.canal?(NOM_CANAL[f.canal]||f.canal):"Sin canal")})),
      h("span",{class:"raz",text:primeraRazon(f)||f.categoria||""}),
      prox?h("span",{class:"prox"+(tarde?" tarde":""),text:prox}):null)));
  });
  if(a.length>lim)ul.appendChild(h("li",null,h("button",{class:"btn mas",type:"button",onclick:function(){S.pagina++;pintarLista();}},"Ver "+Math.min(100,a.length-lim)+" más")));
}
function opcionesFiltro(){
  var fe=$("f-estado"),fc=$("f-canal"),c=conteoEstados(),canales={};
  vaciar(fe);fe.appendChild(h("option",{value:"",text:"Cualquier estado"}));
  estadosVisibles().forEach(function(e){fe.appendChild(h("option",{value:e,text:NOM_ESTADO[e]+" ("+c[e]+")"}));});fe.value=S.fe;
  fichas().forEach(function(f){var k=f.canal||"";canales[k]=(canales[k]||0)+1;});
  vaciar(fc);fc.appendChild(h("option",{value:"",text:"Cualquier canal"}));
  Object.keys(canales).sort().forEach(function(k){if(k)fc.appendChild(h("option",{value:k,text:(NOM_CANAL[k]||k)+" ("+canales[k]+")"}));});fc.value=S.fc;
}

/* ---------- mapa ---------- */
function formaEstado(e,cx,cy,r){
  if(e==="GANADO")return svg("path",{class:"f",d:"M"+cx+" "+(cy-r*1.25)+"L"+(cx+r*1.25)+" "+cy+"L"+cx+" "+(cy+r*1.25)+"L"+(cx-r*1.25)+" "+cy+"Z"});
  if(e==="NO_CONTACTAR")return svg("rect",{class:"f",x:cx-r,y:cy-r,width:2*r,height:2*r,rx:1.5});
  return svg("circle",{class:"f",cx:cx,cy:cy,r:r});
}
function pintarLeyenda(){
  var ul=$("leyenda");vaciar(ul);
  estadosVisibles().forEach(function(e){var s=svg("svg",{viewBox:"0 0 14 14","aria-hidden":"true"});s.appendChild(formaEstado(e,7,7,4.6));
    ul.appendChild(h("li",{class:"e-"+e},s,NOM_ESTADO[e]));});
}

/* ---------- ruta ---------- */
var R=null;
function esMovil(){return /Android|iPhone|iPad|iPod|Mobi/i.test(navigator.userAgent)||window.innerWidth<720;}
function nKm(n){return (Math.round(n*10)/10).toLocaleString("es-ES")+" km";}
function nMin(n){n=Math.round(n);return n<60?n+" min":Math.floor(n/60)+" h"+(n%60?" "+String(n%60).padStart(2,"0")+" min":"");}
function metros(p){return p.metros==null?"":(p.metros>=1000?nKm(p.metros/1000):p.metros+" m");}
function pintarRuta(){
  R=(S.estado&&S.estado.ruta)||null;
  var res=$("ruta-res");vaciar(res);
  var lista=$("paradas");vaciar(lista);
  $("conmuta").hidden=!R;
  $("det-paradas").hidden=!R;
  if(R){var np=R.paradas.length;$("det-paradas-tit").textContent=np===1?"El negocio de esta ruta":"Los "+np+" negocios de esta ruta";}
  if(!R){
    S.mapaModo="todos";
    res.appendChild(h("p",{class:"ruta-tit",text:"Todavía no hay ruta"}));
    res.appendChild(h("p",{class:"vacio",text:"Una ruta es el orden más corto para visitar a pie los negocios más cercanos a tu base: te dice el camino, los minutos de uno a otro y te deja abrirla en Google Maps o Apple Maps."}));
    if(MODO==="vivo")res.appendChild(h("div",{class:"ruta-btns"},h("button",{class:"btn prim",type:"button",onclick:function(){abrirFormRuta(true);}},"Hacer ruta nueva")));
    return;
  }
  var n=R.paradas.length,hechas=R.hechas||0;
  res.appendChild(h("p",{class:"ruta-tit",text:pl(n,"parada","paradas")+(R.total_km!=null?" · "+nKm(R.total_km):"")+(R.total_min!=null?" · "+nMin(R.total_min):"")}));
  res.appendChild(h("p",{class:"ruta-sub",text:"A pie desde "+R.origen.nombre+(R.metodo_tiempos==="estimado"?". Tiempos estimados.":".")}));
  var vieja=R.fecha&&R.fecha<hoyISO();
  if(vieja||hechas>0){
    var f=R.fecha?(fechaLarga(R.fecha)||R.fecha):"";
    res.appendChild(h("div",{class:"ruta-aviso",role:"note"},
      h("span",{text:"Esta ruta es de "+f+(hechas>0?"; hay "+pl(hechas,"parada ya hecha","paradas ya hechas")+".":".")}),
      MODO==="vivo"?h("button",{class:"btn mini",type:"button",onclick:function(){abrirFormRuta(true);}},"Rehacerla"):null));
  }
  var b=h("div",{class:"ruta-btns"});
  var gg=(esMovil()&&R.tramos_google_movil&&R.tramos_google_movil.length)?R.tramos_google_movil:R.tramos_google;
  gg.forEach(function(u,i){
    b.appendChild(h("a",{class:"btn"+(i===0?" prim":""),href:u,target:"_blank",rel:"noopener noreferrer"},
      gg.length===1?"Abrir en Google Maps":"Google Maps, tramo "+(i+1)+" de "+gg.length));});
  if(R.tramos_apple&&R.tramos_apple.length){
    var det=h("details",null,h("summary",{class:"btn"},"Abrir en Apple Maps"),h("div",{class:"tramos"},
      R.tramos_apple.map(function(u,i){var p=R.paradas[i];return h("a",{href:u,target:"_blank",rel:"noopener noreferrer",text:"Parada "+(i+1)+(p?": "+p.nombre:"")});})));
    b.appendChild(det);}
  if(MODO==="vivo"&&R.hoja)b.appendChild(h("a",{class:"btn",href:"/salida/"+encodeURIComponent(R.hoja)+"?t="+encodeURIComponent(TOKEN),target:"_blank",rel:"noopener"},"Hoja para imprimir"));
  if(MODO==="vivo")b.appendChild(h("button",{class:"btn txt",type:"button",onclick:function(){abrirFormRuta(true);}},"Hacer ruta nueva"));
  res.appendChild(b);
  R.paradas.forEach(function(p){
    var meta=[p.min!=null?Math.round(p.min)+" min":"",metros(p)].filter(Boolean).join(" · ");
    lista.appendChild(h("li",null,h("button",{class:"parada"+(p.hecha?" hecha":""),type:"button","data-id":p.id,"aria-current":S.sel===p.id?"true":null,
        "aria-label":"Parada "+p.orden+": "+p.nombre+(p.estado?", "+(NOM_ESTADO[p.estado]||p.estado):""),
        onclick:function(){if(p.en_fichas)abrir(p.id);else mensaje("Esa ficha ya no está en el seguimiento.",true);}},
      h("span",{class:"no",text:String(p.orden)}),
      h("span",{class:"nom",text:p.nombre}),
      h("span",{class:"mi",text:meta?meta+(p.orden===1?" desde el inicio":" desde la anterior"):""}),
      h("span",{class:"dir",text:p.direccion||"Sin dirección"}),
      p.estado?h("span",{class:"es chip e-"+p.estado,text:NOM_ESTADO[p.estado]||p.estado}):null,
      p.porque?h("span",{class:"por",text:p.porque}):null)));
  });
  if(S.mapaModo!=="todos"&&S.mapaModo!=="ruta")S.mapaModo="ruta";
  marcarConmuta();
}
function marcarConmuta(){$("m-ruta").setAttribute("aria-pressed",S.mapaModo==="ruta"?"true":"false");$("m-todos").setAttribute("aria-pressed",S.mapaModo==="todos"?"true":"false");}
function abrirFormRuta(v){
  var f=$("form-ruta");if(MODO!=="vivo")return;
  f.hidden=!v;if(v){$("r-est").textContent="";$("r-max").focus();}
}
function calcularRuta(e){
  e.preventDefault();
  if(S.calculando)return;
  var n=parseInt($("r-max").value,10),r=parseFloat(String($("r-radio").value).replace(",","."));
  if(!(n>=1&&n<=30)){mensaje("Las paradas van de 1 a 30.",true);return;}
  if(!(r>=0.1&&r<=25)){mensaje("El radio va de 0,1 a 25 km.",true);return;}
  S.calculando=true;S.ocupado=true;$("r-ok").disabled=true;$("r-ok").textContent="Calculando…";$("r-est").textContent="Calculando la ruta. Puede tardar unos segundos.";sync("act","Calculando la ruta");
  api("/api/ruta",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({max:n,radio:r})}).then(function(j){
    S.calculando=false;S.ocupado=false;$("r-ok").disabled=false;$("r-ok").textContent="Calcular la ruta";
    if(j._status===403){mensaje("Este enlace ya no vale. Vuelve a abrir el panel con «cz panel».",true);sync("mal","El enlace ha caducado");return;}
    if(!j.ok){$("r-est").textContent=j.motivo||"No he podido hacer la ruta.";mensaje(j.motivo||"No he podido hacer la ruta.",true);sync("ok","Al día");return;}
    $("r-est").textContent="";abrirFormRuta(false);S.mapaModo="ruta";M.key="";
    mensaje("Ruta hecha: "+pl(j.paradas,"parada","paradas")+(j.avisos&&j.avisos.length?". "+j.avisos[0]:"."));cargar(true);
  }).catch(function(){S.calculando=false;S.ocupado=false;$("r-ok").disabled=false;$("r-ok").textContent="Calcular la ruta";$("r-est").textContent="El panel no responde.";sync("mal","Sin conexión con el panel");});
}

/* ---------- mapa: teselas de OpenStreetMap con Web Mercator, a mano ---------- */
var ZMIN=12,ZMAX=18;
var M={z:15,wx:.5,wy:.5,w:0,h:0,ok:0,err:0,fb:false,tiles:{},d:null,key:"",drag:null,ptrs:{},pinch:null,rt:null,wacc:0,wt:null,ini:false,arrastro:false,forzar:false};
function mx(lon){return (lon+180)/360;}
function my(lat){var r=Math.max(-85,Math.min(85,lat))*Math.PI/180;return (1-Math.log(Math.tan(r)+1/Math.cos(r))/Math.PI)/2;}
function mTam(){return 256*Math.pow(2,M.z);}
function aPant(lat,lon){var t=mTam();return [(mx(lon)-M.wx)*t+M.w/2,(my(lat)-M.wy)*t+M.h/2];}
function conCoords(f){return f.lat!=null&&f.lon!=null;}
function datosMapa(){
  var stops=R?R.paradas.filter(conCoords):[],ids={};
  stops.forEach(function(p){ids[p.id]=1;});
  var otros=(S.mapaModo==="todos"||!R)?filtradas().filter(function(f){return conCoords(f)&&!ids[f.id];}):[];
  var origen=(R&&R.origen&&R.origen.lat!=null)?R.origen:null;
  return {stops:stops,otros:otros,origen:origen,modo:(S.mapaModo==="todos"||!R)?"todos":"ruta"};
}
function initMapa(){
  if(M.ini)return;M.ini=true;
  var c=$("mapa");
  M.escena=h("div",{class:"m-escena"});
  M.capa=h("div",{class:"m-teselas","aria-hidden":"true"});
  M.svg=svg("svg",{class:"m-svg",role:"group","aria-label":"Mapa de los negocios y de la ruta. La lista de paradas y la de negocios tienen la misma información."});
  M.escena.appendChild(M.capa);M.escena.appendChild(M.svg);
  M.mas=h("button",{type:"button","aria-label":"Acercar",onclick:function(){zoomA(M.z+1);}},"+");
  M.menos=h("button",{type:"button","aria-label":"Alejar",onclick:function(){zoomA(M.z-1);}},"−");
  M.vacio=h("p",{class:"m-vacio",hidden:true});
  c.appendChild(M.escena);
  c.appendChild(h("div",{class:"m-ctl",role:"group","aria-label":"Zoom"},M.mas,M.menos));
  c.appendChild(h("p",{class:"m-atr"},h("a",{href:"https://www.openstreetmap.org/copyright",target:"_blank",rel:"noopener noreferrer",text:"© colaboradores de OpenStreetMap"})));
  c.appendChild(M.vacio);
  c.setAttribute("tabindex","0");c.setAttribute("role","group");c.setAttribute("aria-label","Mapa. Flechas para mover, más y menos para el zoom.");
  c.addEventListener("pointerdown",mDown);c.addEventListener("pointermove",mMove);
  c.addEventListener("pointerup",mUp);c.addEventListener("pointercancel",mUp);
  c.addEventListener("wheel",function(e){
    e.preventDefault();var r=c.getBoundingClientRect();M.wx0=e.clientX-r.left;M.wy0=e.clientY-r.top;
    M.wacc+=e.deltaY*(e.deltaMode===1?30:1);clearTimeout(M.wt);
    M.wt=setTimeout(function(){var p=M.wacc;M.wacc=0;if(Math.abs(p)>=30)zoomA(M.z+(p<0?1:-1),M.wx0,M.wy0);},140);},{passive:false});
  c.addEventListener("keydown",function(e){
    var t=mTam(),paso=80/t,k=e.key,hecho=true;
    if(k==="ArrowLeft")M.wx-=paso;else if(k==="ArrowRight")M.wx+=paso;else if(k==="ArrowUp")M.wy-=paso;else if(k==="ArrowDown")M.wy+=paso;
    else if(k==="+"||k==="=")zoomA(M.z+1);else if(k==="-"||k==="_")zoomA(M.z-1);else hecho=false;
    if(hecho){e.preventDefault();repintar();}});
  if(window.ResizeObserver)new ResizeObserver(function(){if(M.d)pintarMapa();}).observe(c);
}
function limpiarTeselas(){Object.keys(M.tiles).forEach(function(k){var t=M.tiles[k];if(t.el&&t.el.parentNode)t.el.parentNode.removeChild(t.el);});M.tiles={};M.ok=0;M.err=0;}
function zoomA(nz,px,py){
  nz=Math.max(ZMIN,Math.min(ZMAX,nz));if(nz===M.z)return;
  if(px==null){px=M.w/2;py=M.h/2;}
  var t=mTam(),a=M.wx+(px-M.w/2)/t,b=M.wy+(py-M.h/2)/t;
  M.z=nz;var t2=mTam();M.wx=a-(px-M.w/2)/t2;M.wy=b-(py-M.h/2)/t2;
  limpiarTeselas();M.fb=false;M.forzar=true;repintar();
}
function ajustar(){
  var d=M.d,pts=[];
  d.stops.forEach(function(p){pts.push([p.lat,p.lon]);});
  if(d.modo==="todos")d.otros.forEach(function(f){pts.push([f.lat,f.lon]);});
  if(d.origen)pts.push([d.origen.lat,d.origen.lon]);
  if(!pts.length)return;
  var xs=pts.map(function(p){return mx(p[1]);}),ys=pts.map(function(p){return my(p[0]);});
  var x0=Math.min.apply(null,xs),x1=Math.max.apply(null,xs),y0=Math.min.apply(null,ys),y1=Math.max.apply(null,ys);
  M.wx=(x0+x1)/2;M.wy=(y0+y1)/2;
  var pad=44,z;
  for(z=ZMAX;z>ZMIN;z--){var t=256*Math.pow(2,z);if((x1-x0)*t<=M.w-2*pad&&(y1-y0)*t<=M.h-2*pad)break;}
  if(z!==M.z){M.z=z;limpiarTeselas();}
  M.fb=false;M.forzar=true;
}
function pintarMapa(){
  initMapa();
  var c=$("mapa");M.w=c.clientWidth;M.h=c.clientHeight;
  var d=datosMapa();M.d=d;
  var a=filtradas(),sin=a.length-a.filter(conCoords).length;
  $("mapa-nota").textContent=(d.modo==="todos"&&sin>0)?pl(sin,"negocio sin coordenadas no sale","negocios sin coordenadas no salen")+" en el mapa.":"";
  var tot=d.stops.length+d.otros.length;
  M.vacio.hidden=tot>0;M.escena.style.display=tot>0?"":"none";
  if(!tot){M.vacio.textContent="Ningún negocio tiene coordenadas todavía. Ejecuta «cz geo» para ponerlos en el mapa.";return;}
  if(!M.w||!M.h)return;
  var key=[S.corrida,S.fe,S.fc,S.q,d.modo,R&&R.fecha,d.stops.length,d.otros.length>0?1:0].join("|");
  if(key!==M.key){M.key=key;ajustar();}
  repintar();
}
function repintar(){
  if(!M.w||!M.h)return;
  M.escena.style.transform="";
  teselas();dibujar();
  M.mas.disabled=M.z>=ZMAX;M.menos.disabled=M.z<=ZMIN;
  $("mapa-fb").textContent=M.fb?"Sin conexión con el mapa de fondo: se enseña una rejilla.":"";
}
function teselas(){
  M.capa.style.display=M.fb?"none":"";
  var z=M.z,n=Math.pow(2,z),t=256*n,x0=M.wx*t-M.w/2,y0=M.wy*t-M.h/2;
  var tx0=Math.floor(x0/256),tx1=Math.floor((x0+M.w)/256),ty0=Math.max(0,Math.floor(y0/256)),ty1=Math.min(n-1,Math.floor((y0+M.h)/256));
  var need={},cuenta=0,tx,ty;
  for(ty=ty0;ty<=ty1;ty++)for(tx=tx0;tx<=tx1;tx++){if(++cuenta>40)break;need[z+"/"+tx+"/"+ty]=[tx,ty];}
  Object.keys(M.tiles).forEach(function(k){if(!need[k]){var o=M.tiles[k];if(o.el&&o.el.parentNode)o.el.parentNode.removeChild(o.el);delete M.tiles[k];}});
  var pedir=!M.fb||M.forzar;M.forzar=false;
  Object.keys(need).forEach(function(k){
    var tt=need[k],o=M.tiles[k],px=Math.round(tt[0]*256-x0),py=Math.round(tt[1]*256-y0);
    if(!o){
      if(!pedir)return;
      var wrap=((tt[0]%n)+n)%n,im=document.createElement("img");
      im.alt="";im.width=256;im.height=256;im.decoding="async";im.draggable=false;
      o={el:im,fallo:false};M.tiles[k]=o;
      im.onload=function(){M.ok++;if(M.fb){M.fb=false;repintar();}};
      im.onerror=function(){M.err++;o.fallo=true;im.style.display="none";if(M.ok===0&&M.err>=2&&!M.fb){M.fb=true;repintar();}};
      im.src="https://tile.openstreetmap.org/"+z+"/"+wrap+"/"+tt[1]+".png";
      M.capa.appendChild(im);
    }
    o.el.style.left=px+"px";o.el.style.top=py+"px";
  });
}
function dibujar(){
  var s=M.svg,d=M.d;vaciar(s);
  s.setAttribute("viewBox","0 0 "+M.w+" "+M.h);s.setAttribute("width",M.w);s.setAttribute("height",M.h);
  if(M.fb){
    var cu=svg("g",{class:"cuad"}),i;
    for(i=1;i<8;i++){cu.appendChild(svg("line",{x1:M.w*i/8,y1:0,x2:M.w*i/8,y2:M.h}));cu.appendChild(svg("line",{x1:0,y1:M.h*i/6,x2:M.w,y2:M.h*i/6}));}
    s.appendChild(cu);
  }
  /* escala */
  var mpp=156543.03392*Math.cos(my2lat(M.wy)*Math.PI/180)/Math.pow(2,M.z),opc=[2000,1000,500,200,100,50,20],m=opc.filter(function(v){return v/mpp<=M.w*.3;})[0]||20;
  var len=m/mpp,yy=M.h-18;
  s.appendChild(svg("line",{x1:14,y1:yy,x2:14+len,y2:yy,stroke:"var(--ink)","stroke-width":2}));
  var te=svg("text",{x:14,y:yy-6});te.textContent=m>=1000?(m/1000)+" km":m+" m";s.appendChild(te);
  var ord=d.stops.map(function(p){return aPant(p.lat,p.lon);});
  if(d.origen){
    var o=aPant(d.origen.lat,d.origen.lon);
    if(ord.length){var pts=[o].concat(ord).map(function(q){return q[0].toFixed(1)+","+q[1].toFixed(1);}).join(" ");
      s.appendChild(svg("polyline",{class:"linea-h",points:pts}));s.appendChild(svg("polyline",{class:"linea-r",points:pts}));}
  }else if(ord.length>1){var pts2=ord.map(function(q){return q[0].toFixed(1)+","+q[1].toFixed(1);}).join(" ");
    s.appendChild(svg("polyline",{class:"linea-h",points:pts2}));s.appendChild(svg("polyline",{class:"linea-r",points:pts2}));}
  /* el resto de negocios: puntos pequeños */
  d.otros.slice().sort(function(a,b){return (a.id===S.sel)-(b.id===S.sel);}).forEach(function(f){
    var q=aPant(f.lat,f.lon);if(q[0]<-20||q[1]<-20||q[0]>M.w+20||q[1]>M.h+20)return;
    var g=svg("g",{class:"pt e-"+f.estado,role:"button","aria-label":f.nombre+", "+(NOM_ESTADO[f.estado]||f.estado),tabindex:"-1"});
    var ti=svg("title");ti.textContent=f.nombre+" · "+(NOM_ESTADO[f.estado]||f.estado);g.appendChild(ti);
    g.appendChild(svg("circle",{class:"hit",cx:q[0],cy:q[1],r:14}));
    if(f.id===S.sel)g.appendChild(svg("circle",{class:"anillo",cx:q[0],cy:q[1],r:10}));
    g.appendChild(formaEstado(f.estado,q[0],q[1],4.5));
    g.addEventListener("click",function(){if(!M.arrastro)abrir(f.id);});
    s.appendChild(g);
  });
  /* paradas numeradas */
  d.stops.forEach(function(p,i){
    var q=ord[i];
    var g=svg("g",{class:"pt parada-p"+(p.hecha?" hecha":""),role:"button","aria-label":"Parada "+p.orden+": "+p.nombre,tabindex:"-1"});
    var ti=svg("title");ti.textContent=p.orden+". "+p.nombre+(p.estado?" · "+(NOM_ESTADO[p.estado]||p.estado):"");g.appendChild(ti);
    g.appendChild(svg("circle",{class:"hit",cx:q[0],cy:q[1],r:18}));
    if(p.id===S.sel)g.appendChild(svg("circle",{class:"anillo",cx:q[0],cy:q[1],r:17}));
    g.appendChild(svg("circle",{class:"f",cx:q[0],cy:q[1],r:12}));
    var nt=svg("text",{class:"num-p",x:q[0],y:q[1]+4});nt.textContent=String(p.orden);g.appendChild(nt);
    g.addEventListener("click",function(){if(M.arrastro)return;if(p.en_fichas)abrir(p.id);});
    s.appendChild(g);
  });
  if(d.origen){
    var o2=aPant(d.origen.lat,d.origen.lon),go=svg("g",{class:"origen"});
    go.appendChild(svg("rect",{class:"f",x:o2[0]-7,y:o2[1]-7,width:14,height:14}));
    var tt=svg("text",{x:o2[0]+12,y:o2[1]+4});tt.textContent="Tú";go.appendChild(tt);
    var ti2=svg("title");ti2.textContent="Tú: "+d.origen.nombre;go.appendChild(ti2);
    s.appendChild(go);
  }
}
function my2lat(y){var n=Math.PI*(1-2*y);return 180/Math.PI*Math.atan(.5*(Math.exp(n)-Math.exp(-n)));}
function mDist(){var k=Object.keys(M.ptrs);if(k.length<2)return 0;var a=M.ptrs[k[0]],b=M.ptrs[k[1]];return Math.hypot(a.x-b.x,a.y-b.y);}
function mDown(e){
  if(e.target.closest&&e.target.closest(".m-ctl,.m-atr"))return;
  M.ptrs[e.pointerId]={x:e.clientX,y:e.clientY};
  var n=Object.keys(M.ptrs).length;
  if(n===1){M.drag={sx:e.clientX,sy:e.clientY,wx:M.wx,wy:M.wy,moved:false,px:0,py:0,dx:0,dy:0,id:e.pointerId};}
  else if(n===2){M.drag=null;M.pinch={d0:mDist(),z0:M.z};}
}
function mCommit(){var d=M.drag;if(!d)return;d.px=d.dx;d.py=d.dy;repintar();}
function mMove(e){
  if(!M.ptrs[e.pointerId])return;
  M.ptrs[e.pointerId]={x:e.clientX,y:e.clientY};
  if(M.pinch&&Object.keys(M.ptrs).length>=2){M.pinch.d=mDist();return;}
  var d=M.drag;if(!d||d.id!==e.pointerId)return;
  var dx=e.clientX-d.sx,dy=e.clientY-d.sy;
  if(!d.moved){if(Math.hypot(dx,dy)<5)return;d.moved=true;try{$("mapa").setPointerCapture(e.pointerId);}catch(x){}$("mapa").classList.add("mueve");}
  var t=mTam();M.wx=d.wx-dx/t;M.wy=d.wy-dy/t;d.dx=dx;d.dy=dy;
  M.escena.style.transform="translate("+(dx-d.px)+"px,"+(dy-d.py)+"px)";
  if(!M.rt)M.rt=setTimeout(function(){M.rt=null;if(M.drag)mCommit();},280);
}
function mUp(e){
  var antes=Object.keys(M.ptrs).length;delete M.ptrs[e.pointerId];
  if(M.pinch&&antes>=2){var pn=M.pinch;M.pinch=null;
    if(pn.d0&&pn.d){var dz=Math.round(Math.log(pn.d/pn.d0)/Math.LN2);if(dz)zoomA(pn.z0+dz);}}
  var d=M.drag;
  if(d&&d.id===e.pointerId){
    $("mapa").classList.remove("mueve");
    if(d.moved){clearTimeout(M.rt);M.rt=null;mCommit();M.arrastro=true;setTimeout(function(){M.arrastro=false;},60);}
    M.drag=null;
  }
}

/* ---------- actividad ---------- */
function textoEvento(e){
  var t=e.tipo,de=NOM_ESTADO[e.de]||e.de,a=NOM_ESTADO[e.a]||e.a;
  if(t==="alta")return "entró en el seguimiento";
  if(t==="estado"||t==="cita")return (de&&a&&de!==a)?"pasó de "+de+" a "+a:(a?"quedó en "+a:"actualizado");
  if(t==="toque")return "toque"+(e.canal?" por "+(NOM_CANAL[e.canal]||e.canal).toLowerCase():"")+(e.resultado?": "+String(e.resultado).replace(/_/g," "):"");
  if(t==="nota")return "nota apuntada";
  if(t==="baja")return "dado de baja: no contactar";
  if(t==="deshecho")return "cambio deshecho";
  return t||"cambio";
}
function eventoLi(e,conNombre){
  var org=NOM_ORIGEN[e.origen]||e.origen||"";
  return h("li",{class:"act"},h("time",{datetime:e.ts||"",text:fechaHora(e.ts)}),
    h("div",{class:"tx"},conNombre?h("b",{text:e.nombre||e.id}):null,conNombre?" ":null,textoEvento(e),org?h("span",{class:"org",text:org}):null,
      e.nota?h("span",{class:"nota",text:e.nota}):null,
      e.proxima?h("span",{class:"nota",text:"Próxima: "+(fechaLarga(e.proxima)||e.proxima)}):null));
}
function pintarActividad(){
  var ul=$("acts");vaciar(ul);var ev=(S.estado.eventos||[]).slice(0,25);
  if(!ev.length){ul.appendChild(h("li",{class:"vacio",text:"Aún no has apuntado ningún contacto. Dile a Claude qué pasó en la ruta o toca un negocio."}));return;}
  ev.forEach(function(e){ul.appendChild(eventoLi(e,true));});
}

/* ---------- cabecera ---------- */
function pintarCabecera(){
  var n=S.estado.negocio||{};$("negocio").textContent=n.nombre||"Panel de seguimiento";
  var sel=$("sel-corrida");vaciar(sel);
  sel.appendChild(h("option",{value:"todas",text:"Todas las corridas"}));
  (S.estado.corridas||[]).forEach(function(c){sel.appendChild(h("option",{value:c.id,text:(c.nombre||c.id)+(c.estado==="cerrada"?" (cerrada)":"")}));});
  sel.value=S.estado.corrida;
  if(MODO==="foto"){sel.disabled=true;}
}
function pintarTodo(){
  pintarCabecera();pintarCifras();pintarSemana();pintarEmbudo();pintarLeyenda();pintarHoy();opcionesFiltro();pintarLista();pintarRuta();pintarMapa();pintarComparativa();pintarActividad();
  if(S.sel){var f=porId(S.sel);if(f)refrescarDetalle(f);else cerrar();}
}

/* ---------- detalle ---------- */
var foco=null;
function abrir(id){
  var f=porId(id);if(!f)return;
  S.sel=id;foco=document.activeElement;
  construirDetalle(f);
  $("det").classList.add("on");$("det").setAttribute("aria-hidden","false");$("velo").classList.add("on");
  document.body.style.overflow="hidden";
  $("det-x").focus();
  document.querySelectorAll(".neg,.parada").forEach(function(b){b.setAttribute("aria-current",b.getAttribute("data-id")===id?"true":"false");});
  pintarMapa();
}
function cerrar(){
  S.sel=null;$("det").classList.remove("on");$("det").setAttribute("aria-hidden","true");$("velo").classList.remove("on");
  document.body.style.overflow="";
  document.querySelectorAll(".neg,.parada").forEach(function(b){b.removeAttribute("aria-current");});
  pintarMapa();
  if(foco&&foco.focus)try{foco.focus();}catch(e){}
}
function bloque(titulo,contenido){return h("section",{class:"bl"},h("h3",{text:titulo}),contenido);}
function construirDetalle(f){
  $("det-t").textContent=f.nombre;
  $("det-s").textContent=[f.categoria,f.municipio].filter(Boolean).join(" · ");
  var c=$("det-c");vaciar(c);c.scrollTop=0;
  c.appendChild(h("div",{id:"d-estado",class:"bl"}));
  c.appendChild(h("div",{id:"d-contacto"}));
  if(MODO==="vivo")c.appendChild(h("div",{id:"d-form"}));
  c.appendChild(h("div",{id:"d-resto"}));
  c.appendChild(h("div",{id:"d-hist"}));
  refrescarDetalle(f,true);
}
function refrescarDetalle(f,primera){
  if(S.sel!==f.id)return;
  $("det-t").textContent=f.nombre;
  var e=$("d-estado");vaciar(e);
  e.appendChild(h("p",{style:"margin:0 0 6px"},h("span",{class:"chip e-"+f.estado,text:NOM_ESTADO[f.estado]||f.estado}),
    f.toques?h("span",{class:"mut",style:"margin-left:10px;font-size:.9rem",text:pl(+f.toques||0,"toque","toques")}):null));
  if(f.no_contactar)e.appendChild(h("p",{class:"aviso"},"No contactar"+(f.no_contactar_motivo?": "+f.no_contactar_motivo:".")));
  if(f.conocido&&f.conocido.contacto)e.appendChild(h("p",{style:"margin:0 0 6px"},h("b",{text:"De tu lista de cercanía: "}),
    f.conocido.contacto+(f.conocido.relacion?" ("+f.conocido.relacion+")":"")+(f.conocido.dueno?". Quien decide: "+f.conocido.dueno:"")+"."));
  e.appendChild(h("p",{style:"margin:0"},h("b",{text:"Siguiente paso: "}),f.proxima_accion||"sin definir",f.fecha_proxima?" ("+cuando(f.fecha_proxima)+")":""));
  /* contacto */
  var k=$("d-contacto");vaciar(k);
  var dir=[f.direccion,f.cp,f.municipio].filter(Boolean).join(", ");
  var rows=h("div",{class:"contacto"}),acc=h("div",{class:"acc2"});
  if(f.telefono){var tel=f.telefono.replace(/[^\d+]/g,"");
    acc.appendChild(h("a",{class:"btn prim",href:"tel:"+tel},"Llamar"));
    rows.appendChild(h("span",{class:"dato"},"Teléfono: ",h("a",{href:"tel:"+tel,text:f.telefono}),f.telefono_tipo&&f.telefono_tipo!=="desconocido"?" ("+f.telefono_tipo+")":""));}
  else rows.appendChild(h("span",{class:"dato mut",text:"Sin teléfono publicado."}));
  var mapa=(dir||(f.lat!=null&&f.lon!=null))?"https://www.google.com/maps/search/?api=1&query="+encodeURIComponent(dir?f.nombre+", "+dir:f.lat+","+f.lon):"";
  if(mapa)acc.appendChild(h("a",{class:"btn",href:mapa,target:"_blank",rel:"noopener noreferrer"},"Cómo llegar"));
  if(dir)rows.appendChild(h("span",{class:"dato"},"Dirección: ",h("a",{href:mapa,target:"_blank",rel:"noopener noreferrer",text:dir}),f.min_andando!=null?" · a "+Math.round(f.min_andando)+" min andando":""));
  var w=urlSegura(f.web);if(w)rows.appendChild(h("span",{class:"dato"},"Web: ",h("a",{href:w,target:"_blank",rel:"noopener noreferrer",text:w.replace(/^https?:\/\//,"")})));
  if(f.email)rows.appendChild(h("span",{class:"dato",text:"Email: "+f.email}));
  var cont=h("section",{class:"bl"},h("h3",{text:"Contacto"}),rows);
  if(acc.firstChild)cont.insertBefore(acc,rows),acc.style.marginBottom="10px";
  k.appendChild(cont);
  if(MODO=="vivo"){if(primera)construirForm(f);else actualizarForm(f);}
  /* resto */
  var r=$("d-resto");vaciar(r);
  var canal=h("div");
  canal.appendChild(h("p",{style:"margin:0 0 8px"},h("b",{text:f.canal?(NOM_CANAL[f.canal]||f.canal):"Sin canal recomendado"}),f.canal_motivo?": "+f.canal_motivo:""));
  (f.avisos_legales||[]).forEach(function(a){canal.appendChild(h("p",{class:"aviso",text:a}));});
  r.appendChild(bloque("Cómo contactarle",canal));
  if((f.razones||[]).length)r.appendChild(bloque("Por qué él",h("ul",{class:"lst"},f.razones.map(function(x){return h("li",{text:x});}))));
  if(f.proyecto!=null&&(S.estado.negocio||{}).proyecto){
    var pr=h("div",null,h("p",{style:"margin:0 0 6px"},h("b",{text:Math.round(f.proyecto)+" de 100"})," · nota aparte: no dice a quién ir primero, sino dónde cabe más después."));
    if((f.proyecto_razones||[]).length)pr.appendChild(h("ul",{class:"lst"},f.proyecto_razones.map(function(x){return h("li",{text:x});})));
    if((f.proyecto_falta||[]).length)pr.appendChild(h("p",{class:"mut",style:"margin:8px 0 0;font-size:.9rem",text:"Por preguntar dentro: "+f.proyecto_falta.join("; ")+"."}));
    r.appendChild(bloque("¿Cabe un proyecto mayor después?",pr));
  }
  if((f.senales||[]).length)r.appendChild(bloque("Señales",h("ul",{class:"lst"},f.senales.map(function(s){
    var u=urlSegura(s.evidencia_url);
    return h("li",null,h("b",{text:(s.senal||"").replace(/_/g," ")}),s.valor?": "+s.valor:"",u?h("small",null,h("a",{href:u,target:"_blank",rel:"noopener noreferrer",text:"Ver evidencia"})):null);}))));
  if((f.procedencia||[]).length){
    var dl=h("dl",{class:"proc",style:"margin:0"});
    f.procedencia.forEach(function(p){var u=urlSegura(p.url);
      dl.appendChild(h("div",null,h("dt",{text:p.campo}),h("dd",null,p.fuente||"?",p.fecha?" · "+p.fecha:"",p.metodo?" · "+p.metodo:"",u?[" · ",h("a",{href:u,target:"_blank",rel:"noopener noreferrer",text:"fuente"})]:null)));});
    r.appendChild(bloque("De dónde sale cada dato",dl));}
  if(f.notas)r.appendChild(bloque("Notas",h("p",{class:"nota-prev",text:f.notas})));
  cargarHistorial(f.id);
}
function cargarHistorial(id){
  var cont=$("d-hist");
  function pintar(ev){
    if(S.sel!==id)return;vaciar(cont);
    if(!ev.length){cont.appendChild(bloque("Historial",h("p",{class:"mut",style:"margin:0",text:"Aún no hay nada apuntado de este negocio."})));return;}
    cont.appendChild(bloque("Historial",h("ol",{class:"linea"},ev.map(function(e){
      var org=NOM_ORIGEN[e.origen]||e.origen||"";
      return h("li",null,h("time",{text:fechaHora(e.ts)+(org?" · "+org:"")}),textoEvento(e),e.nota?h("span",{class:"nota-prev",style:"display:block",text:e.nota}):null);}))));
  }
  if(MODO==="foto"){pintar((S.estado.eventos||[]).filter(function(e){return e.id===id;}));return;}
  api("/api/historial?id="+encodeURIComponent(id)).then(function(j){pintar(j.eventos||[]);}).catch(function(){pintar([]);});
}

/* formulario de apuntar */
var F={proxima:"",nota:""};
var BOTONES=[
  {t:"No estaba",c:{estado:"CONTACTADO",resultado:"no_estaba"},d:3},
  {t:"Hablé",c:{estado:"RESPONDIO",resultado:"hablamos"}},
  {t:"Hablé con quien decide",c:{estado:"hable con quien decide"},contador:true},
  {t:"Cita",c:{estado:"CITA",resultado:"cita"}},
  {t:"Ofrecí el contador",c:{estado:"ofreci el contador"},contador:true},
  {t:"Contador instalado",c:{estado:"CONTADOR",resultado:"contador"},contador:true},
  {t:"Ofrecí la demo",c:{estado:"ofreci la demo"},contador:true},
  {t:"Demo hecha",c:{estado:"demo hecha"},contador:true},
  {t:"Informe entregado",c:{estado:"INFORME",resultado:"informe"},contador:true},
  {t:"Propuesta",c:{estado:"PROPUESTA",resultado:"propuesta"}},
  {t:"Ganado",c:{estado:"GANADO",resultado:"ganado"},prim:true},
  {t:"Ahora no",c:{estado:"EN_PAUSA",resultado:"ahora_no"}},
  {t:"No interesa",c:{estado:"PERDIDO",resultado:"no_interesa"}}
];
function construirForm(f){
  F={proxima:"",nota:""};
  var cont=$("d-form");vaciar(cont);
  var bl=h("section",{class:"bl",id:"f-bl"});
  bl.appendChild(h("h3",{text:"Apuntar qué ha pasado"}));
  var botones=h("div",{class:"botones",id:"f-botones"});
  var conContador=usaContador();
  BOTONES.forEach(function(b){
    if(b.contador&&!conContador)return;
    botones.appendChild(h("button",{class:"btn"+(b.prim?"":""),type:"button","data-t":b.t,onclick:function(){enviar(f.id,b);}},b.t));
  });
  bl.appendChild(botones);
  bl.appendChild(h("div",{id:"f-nc"}));
  bl.appendChild(h("label",{class:"etq",for:"f-nota"},"Nota rápida (opcional)"));
  bl.appendChild(h("textarea",{id:"f-nota",rows:"2",maxlength:"500",placeholder:"Lo que te dijeron, a qué hora volver…"}));
  bl.appendChild(h("span",{class:"etq",id:"f-p-l"},"Próxima vez (opcional; con «Ahora no», hasta cuándo se pausa, y si no pones nada, 90 días)"));
  var chips=h("div",{class:"chips",role:"group","aria-labelledby":"f-p-l"});
  [["Mañana",function(){return sumar(1);}],["En 3 días",function(){return sumar(3);}],["La semana que viene",lunesQueViene],["En 3 meses",function(){return sumar(90);}]].forEach(function(c){
    chips.appendChild(h("button",{class:"chipf",type:"button","aria-pressed":"false",onclick:function(ev){
      var v=c[1](),on=F.proxima!==v;F.proxima=on?v:"";$("f-fecha").value=F.proxima;marcarChips();}},c[0]));
  });
  bl.appendChild(chips);
  bl.appendChild(h("label",{class:"sr",for:"f-fecha"},"Elegir otra fecha"));
  bl.appendChild(h("input",{id:"f-fecha",type:"date",min:hoyISO(),onchange:function(ev){F.proxima=ev.target.value;marcarChips();}}));
  bl.appendChild(h("div",{style:"margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"},
    h("button",{class:"btn",type:"button",id:"f-solo",onclick:function(){enviarNota(f.id);}},"Guardar solo nota y fecha")));
  cont.appendChild(bl);
  cont.appendChild(h("div",{class:"bl",id:"f-baja"}));
  actualizarForm(f);
}
function marcarChips(){
  var vals=[sumar(1),sumar(3),lunesQueViene()];
  document.querySelectorAll("#f-bl .chipf").forEach(function(b,i){b.setAttribute("aria-pressed",F.proxima===vals[i]?"true":"false");});
}
var confirmando=false;
function actualizarForm(f){
  var bloq=f.no_contactar,bs=document.querySelectorAll("#f-bl .btn");
  bs.forEach(function(b){b.disabled=bloq||S.ocupado;});
  var nc=$("f-baja");if(!nc)return;vaciar(nc);
  if(bloq){nc.appendChild(h("p",{class:"mut",style:"margin:0",text:"Este negocio está en la lista de no contactar. No se puede apuntar nada más."}));return;}
  if(!confirmando){
    nc.appendChild(h("button",{class:"btn peligro",type:"button",style:"width:100%",onclick:function(){confirmando=true;actualizarForm(f);var b=document.querySelector("#f-baja .firme");if(b)b.focus();}},"No contactar nunca más"));
  }else{
    nc.appendChild(h("div",{class:"conf",role:"alertdialog","aria-label":"Confirmar no contactar"},
      h("p",null,h("b",{text:"¿Seguro?"})," «"+f.nombre+"» entra en la lista de no contactar y no se le volverá a proponer ni siquiera si reimportas datos."),
      h("div",{class:"fila"},
        h("button",{class:"btn peligro firme",type:"button",onclick:function(){confirmando=false;enviar(f.id,{t:"No contactar",baja:true});}},"Sí, no contactar"),
        h("button",{class:"btn",type:"button",onclick:function(){confirmando=false;actualizarForm(f);}},"Cancelar"))));
  }
}
function datosForm(){
  var d={},n=($("f-nota")||{}).value||"";
  if(n.trim())d.nota=n.trim();
  if(F.proxima)d.proxima=F.proxima;
  return d;
}
function enviar(id,b){
  var f=porId(id);if(!f)return;
  var cambio=Object.assign({id:id},datosForm());
  if(b.baja){cambio.baja=(cambio.nota||"Pedido desde el panel");}
  else{Object.assign(cambio,b.c);if(f.canal&&b.c.estado==="CONTACTADO")cambio.canal=f.canal;
    if(b.d&&!cambio.proxima)cambio.proxima=sumar(b.d);}
  mandar(cambio,function(r){
    var antes=r.antes&&typeof r.antes==="object"?r.antes.estado:r.antes,despues=r.despues&&typeof r.despues==="object"?r.despues.estado:r.despues;
    var nom=r.nombre||f.nombre;
    var txt=b.baja?"«"+nom+"» ya no se contactará.":"Apuntado: "+nom+(despues?" queda en "+(NOM_ESTADO[despues]||despues).toLowerCase():"")+".";
    var deshacer=(!b.baja)?function(){deshacerCambio(id,nom);}:null;
    mensaje(txt,false,deshacer);
    var nt=$("f-nota");if(nt)nt.value="";F.proxima="";var fe=$("f-fecha");if(fe)fe.value="";marcarChips();
  });
}
function deshacerCambio(id,nom){
  S.ocupado=true;sync("act","Guardando");
  api("/api/deshacer",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({id:id})}).then(function(r){
    S.ocupado=false;
    if(r._status===403){mensaje("Este enlace ya no vale. Vuelve a abrir el panel con «cz panel».",true);sync("mal","El enlace ha caducado");return;}
    if(!r.ok){mensaje(r.motivo||"No he podido deshacerlo.",true);sync("ok","Al día");return;}
    mensaje("Deshecho: «"+nom+"» vuelve a como estaba.");cargar(true);
  }).catch(function(){S.ocupado=false;sync("mal","Sin conexión con el panel");mensaje("No he podido deshacerlo: el panel no responde.",true);});
}
function enviarNota(id){
  var d=datosForm();if(!d.nota&&!d.proxima){mensaje("Escribe una nota o elige una fecha.",true);return;}
  mandar(Object.assign({id:id},d),function(r){mensaje("Guardado.");var nt=$("f-nota");if(nt)nt.value="";F.proxima="";var fe=$("f-fecha");if(fe)fe.value="";marcarChips();});
}
function mandar(cambio,ok){
  S.ocupado=true;sync("act","Guardando");
  api("/api/apuntar",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(cambio)}).then(function(r){
    S.ocupado=false;
    if(r._status===403){mensaje("Este enlace ya no vale. Vuelve a abrir el panel con «cz panel».",true);sync("mal","El enlace ha caducado");return;}
    if(!r.ok){
      var c=(r.candidatos||[]);
      mensaje(c.length?"Hay varios negocios parecidos; elígelo de la lista.":(r.motivo||"No he podido apuntarlo."),true);sync("ok","Al día");return;}
    ok(r);cargar(true);
  }).catch(function(){S.ocupado=false;sync("mal","Sin conexión con el panel");
    mensaje("No he podido apuntarlo: el panel no responde. Comprueba que sigue abierto en el ordenador.",true);});
}
function accionCorrida(accion,id,extra){
  S.ocupado=true;
  api("/api/corrida",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(Object.assign({accion:accion,id:id},extra||{}))}).then(function(r){
    S.ocupado=false;
    if(!r.ok){mensaje(r.motivo||"No he podido hacerlo.",true);return;}
    if(accion==="nueva"&&r.corrida&&r.corrida.id)S.corrida=r.corrida.id;
    mensaje(accion==="nueva"?"Corrida creada y activa.":accion==="usar"?"Ahora es la corrida activa.":"Corrida cerrada.");
    cargar(true);
  }).catch(function(){S.ocupado=false;mensaje("El panel no responde.",true);});
}

/* aviso flotante */
var tTimer=null;
function mensaje(txt,error,deshacer){
  var t=$("toast"),b=$("toast-b");$("toast-t").textContent=txt;t.className="toast on"+(error?" err":"");
  b.hidden=!deshacer;b.onclick=deshacer?function(){clearTimeout(tTimer);t.className="toast";deshacer();}:null;
  clearTimeout(tTimer);tTimer=setTimeout(function(){t.className="toast";},deshacer?9000:error?7000:4000);
}

/* eventos */
function iniciar(){
  document.body.classList.toggle("foto",MODO==="foto");
  $("q").addEventListener("input",function(e){S.q=e.target.value;S.pagina=1;pintarLista();pintarMapa();});
  $("f-estado").addEventListener("change",function(e){S.fe=e.target.value;S.pagina=1;pintarLista();pintarEmbudo();pintarMapa();});
  $("f-canal").addEventListener("change",function(e){S.fc=e.target.value;S.pagina=1;pintarLista();pintarMapa();});
  $("f-orden").addEventListener("change",function(e){S.orden=e.target.value;pintarLista();});
  $("sel-corrida").addEventListener("change",function(e){S.corrida=e.target.value;S.sel=null;cerrar();cargar(false);});
  $("velo").addEventListener("click",cerrar);$("det-x").addEventListener("click",cerrar);
  document.addEventListener("keydown",function(e){
    if(e.key==="Escape"&&S.sel){cerrar();return;}
    if(e.key==="Tab"&&S.sel){var els=$("det").querySelectorAll("a[href],button:not([disabled]),input,select,textarea");
      if(!els.length)return;var p=els[0],u=els[els.length-1];
      if(e.shiftKey&&document.activeElement===p){e.preventDefault();u.focus();}else if(!e.shiftKey&&document.activeElement===u){e.preventDefault();p.focus();}}
  });
  var dlg=$("dlg-nueva");
  $("b-nueva").addEventListener("click",function(){$("n-nombre").value="";$("n-nota").value="";if(dlg.showModal)dlg.showModal();else dlg.setAttribute("open","");$("n-nombre").focus();});
  $("n-cancel").addEventListener("click",function(){dlg.close();});
  $("form-nueva").addEventListener("submit",function(e){e.preventDefault();var n=$("n-nombre").value.trim();if(!n)return;dlg.close();accionCorrida("nueva",null,{nombre:n,nota:$("n-nota").value.trim()});});
  pintarLeyenda();
  $("form-ruta").addEventListener("submit",calcularRuta);
  $("r-no").addEventListener("click",function(){abrirFormRuta(false);});
  $("m-ruta").addEventListener("click",function(){S.mapaModo="ruta";marcarConmuta();pintarMapa();});
  $("m-todos").addEventListener("click",function(){S.mapaModo="todos";marcarConmuta();pintarMapa();});
  if(MODO==="vivo")$("a-docs").setAttribute("href","/docs?t="+encodeURIComponent(TOKEN));
  var ini=null;try{ini=JSON.parse($("inicial").textContent);}catch(e){}
  if(MODO==="foto"&&ini){
    S.corrida=ini.corrida;aplicarEstado(ini);
    var f=ini.fecha?parse(ini.fecha):null;
    sync("ok","Foto fija"+(f?" del "+f.toLocaleDateString("es-ES",{day:"numeric",month:"long"}):""));
  }else{cargar(false);vigilar();}
}
iniciar();
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    sys.exit(main())
