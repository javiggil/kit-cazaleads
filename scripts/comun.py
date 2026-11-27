#!/usr/bin/env python3
"""cazaleads · comun.py: red educada, caché, robots, normalizadores y ficheros.

Qué hace
    Es la única pieza que comparten todos los módulos. Reúne:
    - Red: http_get / http_post con User-Agent propio, pausa mínima por host, caché en disco
      (leads/cache/), robots.txt, detección de muros (Cloudflare, captcha, 429) y gzip.
      Nunca lanzan excepciones: devuelven una Respuesta con ok=False y el motivo en español.
    - Ficheros: jsonl, csv (con protección contra fórmulas), fichas, negocio.md, libro de intentos.
    - Normalizadores: teléfono (E.164 y tipo), dominio, URL, CIF/NIF/NIE, nombre, geohash, id estable.
    - Zona: resolver_zona con Nominatim (caché de 90 días, 1 petición por segundo).
    - Fichas: registro_crudo, ficha_nueva y fijar (procedencia por campo y confianza).

Uso
    import sys; sys.path.insert(0, "<carpeta scripts>"); import comun
    r = comun.http_get("https://ejemplo.es/contacto"); r.ok, r.texto, r.json()
    comun.norm_telefono("(+34) 976 55 50 12")  ->  {"e164": "+34976555012", ...}
    python3 scripts/comun.py            (imprime la versión y la carpeta de trabajo)

De qué ficha sale cada idea
    - contratos.md §2: firmas y nombres exactos de la API.
    - fuentes-hueco-fusion-dedupe-confianza.md §4.1: normalización de nombre, teléfono, dominio
      (plataformas con subdominio propio, redes y agregadores), CIF con dígito de control, geohash;
      §4.7: confianza = prior × decaimiento × método × verificación (vidas medias, tope 0,99);
      §4.9: la procedencia nunca borra el valor anterior; §11 (trampas 3, 4, 5, 14).
    - fuentes-decisor-y-contacto.md («España (+34)» y «Otros países»): tipos de teléfono por prefijo.
    - fuentes-geo-rutas-y-canal.md §2.1 y §6: política de Nominatim (UA propio, 1 req/s, caché,
      parar a la primera 403) y la trampa del User-Agent genérico (403).
    - 00-mapa.md §4.2: priores de fiabilidad por fuente y método.
"""
import csv
import hashlib
import http.client
import json
import math
import os
import pathlib
import re
import socket
import ssl
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import zlib
import datetime

VERSION = "0.1.0"
UA = "cazaleads/0.1 (prospeccion local; +contacto en README)"

RESULTADOS_INTENTO = ("hit", "miss", "error", "muro", "sin_clave", "sin_creditos", "no_aplica")
METODOS = ("api", "volcado", "scrape_estructurado", "regex", "llm", "inferido", "manual")

# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------


def dir_leads():
    """Carpeta de trabajo: CAZALEADS_DIR o ./leads. La crea si no existe."""
    base = os.environ.get("CAZALEADS_DIR") or "leads"
    p = pathlib.Path(base).expanduser()
    try:
        p.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return p


def ruta(*partes):
    """Ruta dentro de dir_leads(); crea las carpetas padre."""
    p = dir_leads().joinpath(*[str(x) for x in partes]) if partes else dir_leads()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    return p


def raiz_skill():
    """Carpeta raíz de la skill (la que contiene scripts/, fuentes/, docs/)."""
    return pathlib.Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Tiempo y texto
# ---------------------------------------------------------------------------


def hoy():
    return datetime.date.today().isoformat()


def ahora():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def sin_tildes(s):
    if s is None:
        return ""
    return "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c))


# ---------------------------------------------------------------------------
# Red
# ---------------------------------------------------------------------------

_SIN_JSON = object()


class Respuesta:
    """Resultado de una petición. Atributos: ok, status, texto, datos, cabeceras (claves en
    minúsculas), url (la final tras redirecciones), de_cache, error (str o None), muro.
    Extras: robots (True si robots.txt impidió pedirla) y truncada (se cortó por max_bytes)."""

    def __init__(self, ok=False, status=0, texto="", datos=b"", cabeceras=None, url="",
                 de_cache=False, error=None, muro=False, robots=False, truncada=False):
        self.ok = bool(ok)
        self.status = int(status or 0)
        self.texto = texto or ""
        self.datos = datos or b""
        self.cabeceras = dict(cabeceras or {})
        self.url = url or ""
        self.de_cache = bool(de_cache)
        self.error = error
        self.muro = bool(muro)
        self.robots = bool(robots)
        self.truncada = bool(truncada)
        self._json = _SIN_JSON

    def json(self):
        """El cuerpo como dict/list, o None si no es JSON."""
        if self._json is _SIN_JSON:
            try:
                t = self.texto.lstrip("\ufeff").strip()
                self._json = json.loads(t) if t else None
            except (ValueError, TypeError):
                self._json = None
        return self._json

    def __bool__(self):
        return self.ok

    def __repr__(self):
        return "<Respuesta ok=%s status=%s url=%s%s%s>" % (
            self.ok, self.status, self.url, " cache" if self.de_cache else "",
            " muro" if self.muro else "")


_MARCAS_MURO_FUERTES = (
    "just a moment", "attention required! | cloudflare", "cf-browser-verification",
    "cf-chl-", "_incapsula_resource", "incapsula incident", "request unsuccessful. incapsula",
    "geo.captcha-delivery.com", "px-captcha", "verify you are human", "verifying you are human",
    "unusual traffic from your computer", "pardon our interruption",
    "checking your browser before accessing", "please complete the security check",
    "sorry, you have been blocked", "ddos protection by", "are you a robot",
    "enable javascript and cookies to continue", "comprobando que eres humano",
    "verifica que eres humano", "eres un robot",
)
_MARCAS_MURO_DEBILES = ("captcha", "access denied", "acceso denegado", "forbidden", "blocked")


def es_muro(texto, status):
    """¿La respuesta es un muro (desafío de Cloudflare, captcha, Incapsula, 429...)?
    Un 429 siempre cuenta. Las marcas fuertes se buscan en páginas de hasta 150 KB; las débiles
    (la palabra captcha puede salir en un formulario normal) solo con 403/429/503 o páginas muy cortas."""
    try:
        st = int(status or 0)
    except (TypeError, ValueError):
        st = 0
    if st == 429:
        return True
    t = (texto or "")
    if not t:
        return False
    if len(t) > 150_000:
        return False
    bajo = t[:60_000].lower()
    if any(m in bajo for m in _MARCAS_MURO_FUERTES):
        return True
    if st in (401, 403, 503) or len(t) < 4000:
        if any(m in bajo for m in _MARCAS_MURO_DEBILES) and (st in (401, 403, 503) or "<html" in bajo):
            return True
    return False


_lock_red = threading.Lock()
_ultimo_por_host = {}      # host -> instante (monotonic) de la última petición planificada
_pausa_robots = {}         # host -> segundos pedidos por Crawl-delay
_bloqueo_host = {}         # host -> instante (monotonic) hasta el que no se vuelve a pedir
_robots_mem = {}           # origen -> (RobotFileParser | None)


def _reset_estado():
    """Vacía los relojes y cachés en memoria (para los tests)."""
    with _lock_red:
        _ultimo_por_host.clear()
        _pausa_robots.clear()
        _bloqueo_host.clear()
        _robots_mem.clear()


def _ua():
    extra = (os.environ.get("CAZALEADS_CONTACTO") or "").strip()
    return UA + (" " + extra if extra else "")


def _esperar_turno(host, pausa):
    """Reserva el siguiente hueco para el host y duerme lo que falte."""
    pausa = max(float(pausa or 0), _pausa_robots.get(host, 0.0))
    with _lock_red:
        ahora_m = time.monotonic()
        previo = _ultimo_por_host.get(host)
        turno = ahora_m if previo is None else max(ahora_m, previo + pausa)
        _ultimo_por_host[host] = turno
    espera = turno - time.monotonic()
    if espera > 0:
        time.sleep(espera)


def _url_con_params(url, params):
    if not params:
        return url
    partes = urllib.parse.urlsplit(url)
    q = urllib.parse.urlencode(params, doseq=True)
    nueva = partes.query + ("&" if partes.query and q else "") + q
    return urllib.parse.urlunsplit((partes.scheme, partes.netloc, partes.path, nueva, partes.fragment))


def _cabeceras_finales(cabeceras, rango):
    h = {"user-agent": _ua(), "accept": "*/*"}
    if rango is None:
        h["accept-encoding"] = "gzip, deflate"
    for k, v in (cabeceras or {}).items():
        if str(k).lower() == "user-agent":
            continue          # el User-Agent propio no se sustituye (nada de cabeceras de navegador)
        h[str(k).lower()] = str(v)
    if rango is not None:
        ini, fin = rango
        h["range"] = "bytes=%s-%s" % ("" if ini is None else int(ini), "" if fin is None else int(fin))
        h["accept-encoding"] = "identity"
    return h


def _decodificar(datos, cabeceras):
    if not datos:
        return ""
    cs = None
    m = re.search(r"charset=([\w\-]+)", cabeceras.get("content-type", ""), re.I)
    if m:
        cs = m.group(1)
    try:
        return datos.decode("utf-8")
    except UnicodeDecodeError:
        pass
    if not cs:
        m = re.search(rb"<meta[^>]+charset=[\"']?([\w\-]+)", datos[:3000], re.I)
        if m:
            cs = m.group(1).decode("ascii", "ignore")
    for c in (cs, "latin-1"):
        if not c:
            continue
        try:
            return datos.decode(c, errors="replace")
        except LookupError:
            continue
    return datos.decode("utf-8", errors="replace")


def _descomprimir(raw, codificacion, max_bytes):
    """-> (bytes, truncado). Limita el tamaño ya descomprimido (protege de bombas)."""
    cod = (codificacion or "").lower().strip()
    if cod in ("gzip", "x-gzip"):
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    elif cod == "deflate":
        d = zlib.decompressobj()
        try:
            datos = d.decompress(raw, max_bytes + 1)
            return datos[:max_bytes], len(datos) > max_bytes
        except zlib.error:
            d = zlib.decompressobj(-zlib.MAX_WBITS)
    else:
        return raw, False
    datos = d.decompress(raw, max_bytes + 1)
    return datos[:max_bytes], len(datos) > max_bytes


# --- caché en disco -------------------------------------------------------


def _clave_cache(metodo, url, params, cuerpo, rango, accept):
    base = "|".join([
        metodo, url,
        json.dumps(params, sort_keys=True, default=str) if params else "",
        cuerpo.decode("utf-8", "replace") if isinstance(cuerpo, (bytes, bytearray)) else (cuerpo or ""),
        "" if rango is None else "%s-%s" % tuple(rango),
        accept or "",
    ])
    return hashlib.sha1(base.encode("utf-8")).hexdigest()


def _ficheros_cache(clave):
    d = dir_leads() / "cache" / clave[:2]
    return d / (clave + ".json"), d / (clave + ".bin")


def _cache_leer(clave, dias, binario):
    if not dias or dias <= 0:
        return None
    try:
        meta_p, bin_p = _ficheros_cache(clave)
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if time.time() - float(meta["ts"]) > dias * 86400:
            return None
        datos = bin_p.read_bytes() if bin_p.exists() else b""
        cab = meta.get("cabeceras") or {}
        st = int(meta.get("status", 0))
        ok = 200 <= st < 300
        return Respuesta(ok=ok, status=st, texto="" if binario else _decodificar(datos, cab),
                         datos=datos, cabeceras=cab, url=meta.get("url", ""), de_cache=True,
                         error=None if ok else "HTTP %d" % st)
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _cache_escribir(clave, resp):
    try:
        meta_p, bin_p = _ficheros_cache(clave)
        meta_p.parent.mkdir(parents=True, exist_ok=True)
        tmp_b = bin_p.with_suffix(".bin.tmp%d" % os.getpid())
        tmp_b.write_bytes(resp.datos)
        os.replace(tmp_b, bin_p)
        tmp_m = meta_p.with_suffix(".json.tmp%d" % os.getpid())
        tmp_m.write_text(json.dumps({"ts": time.time(), "status": resp.status, "url": resp.url,
                                     "cabeceras": resp.cabeceras}, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp_m, meta_p)
    except OSError:
        pass


# --- robots -----------------------------------------------------------------


def _origen(url):
    p = urllib.parse.urlsplit(url)
    return "%s://%s" % (p.scheme.lower(), p.netloc.lower())


def robots_permite(url):
    """¿robots.txt deja pedir esta URL a cazaleads? Si el robots.txt no se puede leer
    (error de red, 5xx, 429, muro) devuelve False: a una web de terceros no se le pide.
    Un robots.txt inexistente (404/410 y otros 4xx) equivale a «todo permitido» (RFC 9309)."""
    try:
        partes = urllib.parse.urlsplit(url)
        if partes.scheme.lower() not in ("http", "https") or not partes.netloc:
            return False
        origen = _origen(url)
        with _lock_red:
            presente = origen in _robots_mem
            rp = _robots_mem.get(origen)
        if not presente:
            r = _peticion("GET", origen + "/robots.txt", None, None, None, 15, 1, 1.0,
                          False, False, None, 500_000)
            if r.muro or r.status == 429 or r.status == 0 or r.status >= 500:
                rp = None
            else:
                rp = urllib.robotparser.RobotFileParser()
                if 200 <= r.status < 300:
                    rp.parse(r.texto.splitlines())
                else:
                    rp.parse([])     # no existe: todo permitido
                try:
                    cd = rp.crawl_delay("cazaleads") or rp.crawl_delay("*")
                    if cd:
                        _pausa_robots[partes.netloc.lower()] = min(float(cd), 30.0)
                except Exception:
                    pass
            with _lock_red:
                _robots_mem[origen] = rp
        if rp is None:
            return False
        return bool(rp.can_fetch("cazaleads", url))
    except Exception:
        return False


# --- petición ---------------------------------------------------------------


def _peticion(metodo, url, params, cuerpo, cabeceras, timeout, cache_dias, pausa, robots,
              binario, rango, max_bytes, tipo_cuerpo=None):
    try:
        return _peticion_interna(metodo, url, params, cuerpo, cabeceras, timeout, cache_dias, pausa,
                                 robots, binario, rango, max_bytes, tipo_cuerpo)
    except Exception as e:       # última red de seguridad: nunca lanza hacia fuera
        return Respuesta(ok=False, url=str(url), error="fallo inesperado: %s" % e)


def _peticion_interna(metodo, url, params, cuerpo, cabeceras, timeout, cache_dias, pausa, robots,
                      binario, rango, max_bytes, tipo_cuerpo):
    url = str(url or "").strip()
    if not url or not re.match(r"^https?://[^/\s]+", url, re.I):
        return Respuesta(url=url, error="solo se piden direcciones http o https")
    url_final = _url_con_params(url, params)
    host = urllib.parse.urlsplit(url_final).netloc.lower()
    hdr = _cabeceras_finales(cabeceras, rango)
    if tipo_cuerpo and "content-type" not in hdr:
        hdr["content-type"] = tipo_cuerpo
    clave = _clave_cache(metodo, url, params, cuerpo, rango, hdr.get("accept"))

    hit = _cache_leer(clave, cache_dias, binario)
    if hit is not None:
        return hit

    if robots and not robots_permite(url_final):
        return Respuesta(url=url_final, robots=True,
                         error="robots.txt no permite pedir esta dirección (o no se pudo leer): no se pide")

    with _lock_red:
        hasta = _bloqueo_host.get(host, 0)
    if hasta > time.monotonic():
        return Respuesta(url=url_final, muro=True,
                         error="el servidor %s pidió parar hace poco (muro o 429): no se insiste" % host)

    _esperar_turno(host, pausa)
    req = urllib.request.Request(url_final, data=cuerpo, headers={k.title() if k != "user-agent" else "User-Agent": v
                                                                  for k, v in hdr.items()}, method=metodo)
    cab = {}
    status = 0
    raw = b""
    final = url_final
    error = None
    truncada = False
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
        try:
            status = resp.status
            cab = {k.lower(): v for k, v in resp.headers.items()}
            final = resp.geturl()
            raw, truncada = _leer(resp, cab, max_bytes)
        finally:
            resp.close()
    except urllib.error.HTTPError as e:
        status = e.code
        cab = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        final = getattr(e, "url", None) or url_final
        try:
            raw, truncada = _leer(e, cab, min(max_bytes, 2_000_000))
        except Exception:
            raw = b""
        finally:
            try:
                e.close()
            except Exception:
                pass
        error = "HTTP %d" % status
    except urllib.error.URLError as e:
        mot = e.reason
        if isinstance(mot, ssl.SSLError) or "CERTIFICATE" in str(mot).upper():
            error = "certificado TLS no válido (no se desactiva la comprobación): %s" % mot
        elif isinstance(mot, (socket.timeout, TimeoutError)):
            error = "tiempo agotado (%ss)" % timeout
        else:
            error = "no se pudo conectar: %s" % mot
        return Respuesta(url=url_final, error=error)
    except (socket.timeout, TimeoutError):
        return Respuesta(url=url_final, error="tiempo agotado (%ss)" % timeout)
    except (http.client.HTTPException, OSError, ValueError) as e:
        return Respuesta(url=url_final, error="no se pudo completar la petición: %s" % e)

    texto = "" if binario else _decodificar(raw, cab)
    muro = es_muro(_decodificar(raw[:60_000], cab) if binario else texto, status)
    ok = 200 <= status < 300 and not muro
    if muro:
        error = "muro detectado (HTTP %d): no se salta ni se reintenta" % status if status != 429 \
            else "el servidor pide ir más despacio (HTTP 429): no se insiste"
        espera = 60.0 if status == 429 else 300.0
        if status == 429:
            try:
                espera = min(float(cab.get("retry-after", "")), 300.0)
            except ValueError:
                pass
        with _lock_red:
            _bloqueo_host[host] = time.monotonic() + max(espera, 5.0)
    elif not ok and error is None:
        error = "HTTP %d" % status
    r = Respuesta(ok=ok, status=status, texto=texto, datos=raw, cabeceras=cab, url=final,
                  error=error, muro=muro, truncada=truncada)
    if (ok or status in (404, 410)) and not truncada and not muro:
        if cache_dias and cache_dias > 0:
            _cache_escribir(clave, r)
    return r


def _leer(resp, cab, max_bytes):
    """Lee el cuerpo con tope, descomprime si hace falta. -> (bytes, truncado)."""
    try:
        raw = resp.read(max_bytes + 1)
    except http.client.IncompleteRead as e:
        raw = e.partial
    trunc = len(raw) > max_bytes
    if trunc:
        raw = raw[:max_bytes]
    cod = cab.get("content-encoding", "")
    if cod:
        try:
            raw, t2 = _descomprimir(raw, cod, max_bytes)
            trunc = trunc or t2
        except zlib.error:
            raw = b""
            trunc = True
    return raw, trunc


def http_get(url, *, params=None, cabeceras=None, timeout=25, cache_dias=7, pausa=1.0,
             robots=True, binario=False, rango=None, max_bytes=15_000_000):
    """GET educado: caché, pausa por host, robots.txt, muros. Nunca lanza excepciones.
    rango=(inicio, fin) añade la cabecera Range (la respuesta parcial entra en la caché con su rango).
    max_bytes corta la lectura (r.truncada=True y no se cachea). binario=True deja texto vacío."""
    return _peticion("GET", url, params, None, cabeceras, timeout, cache_dias, pausa, robots,
                     binario, rango, max_bytes)


def http_post(url, *, datos=None, json_=None, cabeceras=None, timeout=40, cache_dias=7,
              pausa=1.0, robots=False):
    """POST educado. datos: dict (formulario), str o bytes; json_: cualquier cosa serializable."""
    cuerpo = None
    tipo = None
    try:
        if json_ is not None:
            cuerpo = json.dumps(json_, ensure_ascii=False, sort_keys=True).encode("utf-8")
            tipo = "application/json"
        elif isinstance(datos, dict):
            cuerpo = urllib.parse.urlencode(datos, doseq=True).encode("utf-8")
            tipo = "application/x-www-form-urlencoded"
        elif isinstance(datos, str):
            cuerpo = datos.encode("utf-8")
            tipo = "application/x-www-form-urlencoded"
        elif isinstance(datos, (bytes, bytearray)):
            cuerpo = bytes(datos)
            tipo = "application/octet-stream"
    except (TypeError, ValueError) as e:
        return Respuesta(url=str(url), error="no se pudo preparar el cuerpo: %s" % e)
    return _peticion("POST", url, None, cuerpo, cabeceras, timeout, cache_dias, pausa, robots,
                     False, None, 15_000_000, tipo)


# ---------------------------------------------------------------------------
# Ficheros
# ---------------------------------------------------------------------------


def leer_jsonl(path):
    """Lista de dicts. Si el fichero no existe, []. Las líneas rotas se saltan."""
    out = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for linea in f:
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    out.append(json.loads(linea))
                except ValueError:
                    continue
    except OSError:
        return []
    return out


def _atomico(path, escribir):
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp%d" % os.getpid())
    try:
        escribir(tmp)
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def escribir_jsonl(path, filas):
    """Escribe todas las filas de golpe (tmp + rename). Devuelve cuántas."""
    filas = list(filas)

    def _w(tmp):
        with open(tmp, "w", encoding="utf-8") as f:
            for fila in filas:
                f.write(json.dumps(fila, ensure_ascii=False, default=str) + "\n")
    _atomico(path, _w)
    return len(filas)


def anadir_jsonl(path, fila):
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(fila, ensure_ascii=False, default=str) + "\n")


def leer_csv(path):
    """Lista de dicts. Acepta coma, punto y coma o tabulador, y UTF-8 (con o sin BOM) o cp1252."""
    try:
        bruto = pathlib.Path(path).read_bytes()
    except OSError:
        return []
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252", errors="replace")
    if not texto.strip():
        return []
    try:
        delim = csv.Sniffer().sniff(texto[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        delim = ","
    filas = []
    for fila in csv.DictReader(texto.splitlines(), delimiter=delim):
        limpia = {(k or "").strip(): (v if v is not None else "") for k, v in fila.items() if k is not None}
        filas.append(limpia)
    return filas


_RE_NUMERO = re.compile(r"^[+-]?\d+([.,]\d+)?$")


def _celda_segura(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, (dict, list, tuple)):
        v = json.dumps(v, ensure_ascii=False)
    s = str(v)
    if s and s[0] in "=+-@\t\r" and not _RE_NUMERO.match(s):
        return "'" + s
    return s


def escribir_csv(path, filas, columnas):
    """CSV con BOM UTF-8 (Excel). Las celdas de texto que empiezan por = + - @ llevan una comilla
    delante para que ninguna hoja las ejecute como fórmula (los números sueltos como -3.7 o +34976555012
    no se tocan). Las columnas que falten salen vacías; las que sobren se ignoran."""
    filas = list(filas)
    columnas = list(columnas)

    def _w(tmp):
        with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(columnas)
            for fila in filas:
                w.writerow([_celda_segura(fila.get(c)) for c in columnas])
    _atomico(path, _w)
    return len(filas)


def cargar_fichas():
    return leer_jsonl(ruta("fichas.jsonl"))


def guardar_fichas(fichas):
    return escribir_jsonl(ruta("fichas.jsonl"), fichas)


def leer_negocio():
    """El bloque ```json de leads/negocio.md como dict; {} si no existe o no se entiende."""
    try:
        texto = ruta("negocio.md").read_text(encoding="utf-8")
    except OSError:
        return {}
    m = re.search(r"```json\s*(.*?)```", texto, re.S | re.I)
    if not m:
        return {}
    try:
        d = json.loads(m.group(1))
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def anotar_intento(etapa, fuente, resultado, motivo="", n=0, segundos=0.0):
    """Añade una línea a leads/intentos.jsonl. Nunca lanza. resultado ∈ hit miss error muro
    sin_clave sin_creditos no_aplica."""
    try:
        anadir_jsonl(ruta("intentos.jsonl"), {
            "fecha": ahora(), "etapa": etapa, "fuente": fuente, "resultado": resultado,
            "motivo": motivo, "n": n, "segundos": round(float(segundos or 0), 2)})
    except Exception:
        pass


RESULTADOS_FALLIDOS = ("error", "muro", "sin_clave", "sin_creditos")


def marca_intentos():
    """Punto de partida para leer solo los intentos anotados a partir de ahora (nº de líneas de
    intentos.jsonl; exacto aunque dos ejecuciones caigan en el mismo segundo). Nunca lanza."""
    try:
        return len(leer_jsonl(ruta("intentos.jsonl")))
    except Exception:
        return 0


def intentos_fallidos_desde(marca, fuente):
    """Motivos (sin repetir) de los intentos fallidos que `fuente` anotó en intentos.jsonl después de
    `marca` (de marca_intentos()). Sirve para saber si una fuente-generador falló aunque no lance
    excepciones. Nunca lanza; [] si no hay nada."""
    motivos = []
    try:
        for i in leer_jsonl(ruta("intentos.jsonl"))[marca:]:
            if i.get("fuente") == fuente and i.get("resultado") in RESULTADOS_FALLIDOS:
                m = str(i.get("motivo") or i.get("resultado")).strip()
                if m not in motivos:
                    motivos.append(m)
    except Exception:
        pass
    return motivos


# ---------------------------------------------------------------------------
# Normalizadores
# ---------------------------------------------------------------------------


def norm_telefono(s, pais="ES"):
    """Teléfono -> {"e164", "nacional", "tipo"} o None.
    España: 6 y 71-74 móvil; 8 y 9 fijo; 800/900/901/902/80x/90x especial; 70, 75-79 desconocido.
    Otros países: solo si viene con prefijo internacional (+ o 00): e164 y tipo «desconocido»."""
    if s is None:
        return None
    t = str(s).strip()
    t = re.split(r"[/;]|\bext\b|\bextension\b|\bo\b\s", t, maxsplit=1, flags=re.I)[0]
    t = re.sub(r"(?i)^(tel[eé]?fono|tel|tlf|movil|móvil|whatsapp)\s*[:.]?\s*", "", t.strip())
    t = re.sub(r"(?i)^tel:", "", t)
    solo = re.sub(r"[^\d+]", "", t.replace("(", "").replace(")", ""))
    if not solo:
        return None
    internacional = False
    if solo.startswith("+"):
        digitos = solo[1:].replace("+", "")
        internacional = True
    elif solo.startswith("00"):
        digitos = solo[2:]
        internacional = True
    else:
        digitos = solo.replace("+", "")
    if not digitos.isdigit():
        return None
    pais = (pais or "ES").upper()

    if internacional:
        if digitos.startswith("34"):
            return _tel_es(digitos[2:])
        if not (8 <= len(digitos) <= 15) or digitos[0] == "0":
            return None
        cod = _prefijo_pais(digitos)
        nacional = digitos[len(cod):] if cod else digitos
        return {"e164": "+" + digitos, "nacional": nacional, "tipo": "desconocido"}
    if pais == "ES":
        if len(digitos) == 11 and digitos.startswith("34"):
            digitos = digitos[2:]
        return _tel_es(digitos)
    return None   # sin prefijo y fuera de España: no se inventa el país


_PREFIJOS_PAIS = ("351", "353", "352", "358", "359", "420", "421", "380", "212", "213", "216",
                  "506", "507", "502", "503", "504", "505", "591", "593", "595", "598", "58", "57",
                  "56", "55", "54", "53", "52", "51", "49", "48", "47", "46", "45", "44", "43",
                  "41", "40", "39", "36", "33", "32", "31", "30", "27", "20", "7", "1")


def _prefijo_pais(digitos):
    for p in _PREFIJOS_PAIS:
        if digitos.startswith(p):
            return p
    return ""


def _tel_es(d):
    if len(d) != 9 or not d.isdigit() or d[0] not in "6789":
        return None
    if d[0] == "6":
        tipo = "movil"
    elif d[0] == "7":
        tipo = "movil" if d[1] in "1234" else "desconocido"
    elif d[:2] == "80" or d[:2] == "90":
        tipo = "especial"
    else:
        tipo = "fijo"
    return {"e164": "+34" + d, "nacional": "%s %s %s" % (d[:3], d[3:6], d[6:]), "tipo": tipo}


COMPUESTOS = frozenset("""com.es org.es nom.es gob.es edu.es co.uk org.uk ac.uk gov.uk me.uk ltd.uk plc.uk
com.mx org.mx gob.mx edu.mx com.ar org.ar gob.ar edu.ar com.co org.co gov.co edu.co com.br org.br gov.br
net.br com.pe org.pe gob.pe com.ve com.uy com.py com.ec com.bo com.pt org.pt com.au org.au co.nz
co.za com.tr co.jp co.in com.sg com.hk com.cn com.ua com.pl""".split())

PLATAFORMAS = frozenset("""wixsite.com business.site blogspot.com wordpress.com webnode.es myshopify.com
weebly.com webnode.com jimdosite.com jimdofree.com squarespace.com github.io netlify.app vercel.app
godaddysites.com site123.me strikingly.com carrd.co negocio.site""".split())

AGREGADORES = frozenset("""facebook.com instagram.com linktr.ee google.com goo.gl g.page youtube.com x.com
twitter.com tiktok.com linkedin.com wa.me whatsapp.com pinterest.com paginasamarillas.es tripadvisor.es
tripadvisor.com yelp.es yelp.com milanuncios.com infoempresa.com einforma.com habitissimo.es hotfrog.es
cylex.es 11870.com foursquare.com thefork.es thefork.com booking.com airbnb.es airbnb.com telegram.me
t.me bit.ly""".split())

CORREOS_GRATUITOS = frozenset("""gmail.com googlemail.com msn.com icloud.com me.com mac.com aol.com
protonmail.com proton.me pm.me gmx.com gmx.es gmx.net mail.com yandex.com yandex.ru zoho.com
telefonica.net movistar.es terra.es ono.com ya.com wanadoo.es orange.es jazztel.com mixmail.com
tutanota.com tuta.io""".split())
_FAMILIAS_GRATUITAS = ("hotmail.", "outlook.", "live.", "yahoo.", "ymail.")

GENERICOS = frozenset("""info informacion contacto contact hola hello admin administracion administrador
ventas comercial oficina reservas reserva recepcion reception soporte support ayuda atencion clientes cliente
secretaria secretaría gerencia direccion pedidos citas consultas correo mail web webmaster noreply no-reply
donotreply sales office booking marketing facturacion compras rrhh empleo prensa tienda online
administracion1 general""".split())

_RE_ETIQUETA = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


def _host_de(entrada):
    """Extrae el host en minúsculas de una URL, dominio suelto o email. None si no hay."""
    if entrada is None:
        return None
    s = str(entrada).strip().strip("<>\"' ,;").lower()
    if not s:
        return None
    s = re.sub(r"^mailto:", "", s)
    if "://" in s:
        try:
            s = urllib.parse.urlsplit(s).netloc
        except ValueError:
            return None
    elif s.startswith("//"):
        s = s[2:]
    s = re.split(r"[/?#]", s, maxsplit=1)[0]
    if "@" in s:
        s = s.rsplit("@", 1)[1]
    s = re.sub(r":\d+$", "", s).strip(".")
    s = s.split()[0] if s.split() else ""
    if not s:
        return None
    if re.match(r"^[\d.]+$", s) or ":" in s:
        return None
    try:
        s = s.encode("idna").decode("ascii") if not s.isascii() else s
    except UnicodeError:
        return None
    if s.startswith("www."):
        s = s[4:]
    etiquetas = s.split(".")
    if len(etiquetas) < 2 or not all(_RE_ETIQUETA.match(e) for e in etiquetas):
        return None
    if etiquetas[-1].isdigit():
        return None
    return s


def _registrable(host):
    e = host.split(".")
    if len(e) >= 3 and ".".join(e[-2:]) in COMPUESTOS:
        return ".".join(e[-3:])
    return ".".join(e[-2:])


def norm_dominio(url_o_email):
    """Dominio registrable en minúsculas y sin www (de una URL, dominio o email).
    Excepción deliberada (ficha de fusión §4.1, trampa 3): en plataformas de webs gratuitas
    (wixsite.com, business.site, blogspot.com...) el subdominio ES la identidad y se devuelve entero.
    None si no hay un dominio válido (IP, sin punto...)."""
    h = _host_de(url_o_email)
    if not h:
        return None
    reg = _registrable(h)
    if reg in PLATAFORMAS:
        return h
    return reg


def es_agregador(url_o_dominio):
    """¿Es una red social, buscador, directorio o agregador (no la web propia del negocio)?"""
    h = _host_de(url_o_dominio)
    return bool(h) and _registrable(h) in AGREGADORES


_PARAMS_RASTREO = ("utm_", "fbclid", "gclid", "msclkid", "igshid", "mc_cid", "mc_eid", "_ga", "yclid", "gbraid", "wbraid")


def norm_url(url):
    """URL con esquema (https si faltaba), host en minúsculas, sin utm_* ni parámetros de rastreo,
    sin fragmento ni credenciales ni puerto por defecto. None si no es http(s) o no es una URL."""
    if url is None:
        return None
    u = str(url).strip().strip("<>\"' ")
    if not u:
        return None
    u = u.split()[0]
    if u.startswith("//"):
        u = "https:" + u
    elif re.match(r"^(mailto|tel|javascript|data|sms|whatsapp|file|ftp):", u, re.I):
        return None
    elif "://" not in u:
        if "@" in re.split(r"[/?#]", u, maxsplit=1)[0]:
            return None          # es un email, no una web
        u = "https://" + u
    try:
        p = urllib.parse.urlsplit(u)
        host = (p.hostname or "").lower()
        puerto = p.port
    except ValueError:
        return None
    if p.scheme.lower() not in ("http", "https") or not host:
        return None
    if "." not in host or " " in host:
        return None
    if host.isascii() and not re.match(r"^[a-z0-9_-]+(\.[a-z0-9_-]+)+$", host):
        return None
    netloc = host
    if puerto and not ((p.scheme.lower() == "http" and puerto == 80) or (p.scheme.lower() == "https" and puerto == 443)):
        netloc += ":%d" % puerto
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
         if not k.lower().startswith(_PARAMS_RASTREO)]
    path = "" if p.path in ("", "/") and not q else p.path
    return urllib.parse.urlunsplit((p.scheme.lower(), netloc, path, urllib.parse.urlencode(q), ""))


_LETRAS_NIF = "TRWAGMYFPDXBNJZSQVHLCKE"


def validar_cif(s):
    """CIF, NIF o NIE español con dígito de control correcto, en mayúsculas y sin separadores;
    None si no es válido. Acepta el prefijo ES del IVA. K, L y M (NIF especiales) se validan con la
    letra del NIF sobre sus 7 dígitos."""
    if not s:
        return None
    c = re.sub(r"[\s.\-_/]", "", str(s).upper())
    if len(c) == 11 and c.startswith("ES"):
        c = c[2:]
    if re.fullmatch(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]", c):
        digs = [int(x) for x in c[1:8]]
        impares = sum(sum(divmod(2 * d, 10)) for d in digs[0::2])
        pares = sum(digs[1::2])
        k = (10 - (impares + pares) % 10) % 10
        letra = "JABCDEFGHI"[k]
        if c[0] in "PQRSNW":
            ok = c[8] == letra
        elif c[0] in "ABEH":
            ok = c[8] == str(k)
        else:
            ok = c[8] in (str(k), letra)
        return c if ok else None
    m = re.fullmatch(r"([XYZ])(\d{7})([A-Z])", c)
    if m:
        n = int({"X": "0", "Y": "1", "Z": "2"}[m.group(1)] + m.group(2))
        return c if _LETRAS_NIF[n % 23] == m.group(3) else None
    m = re.fullmatch(r"(\d{8})([A-Z])", c)
    if m:
        return c if _LETRAS_NIF[int(m.group(1)) % 23] == m.group(2) else None
    m = re.fullmatch(r"[KLM](\d{7})([A-Z])", c)
    if m:
        return c if _LETRAS_NIF[int(m.group(1)) % 23] == m.group(2) else None
    return None


_FORMA_JURIDICA = re.compile(
    r"[\s,]+(sociedad limitada( unipersonal| laboral| profesional| nueva empresa)?|"
    r"sociedad anonima( laboral| unipersonal)?|sociedad civil( profesional)?|comunidad de bienes|"
    r"sociedad cooperativa|s ?\.? ?l ?\.? ?(u|l|p|ne)? ?\.?|s ?\.? ?a ?\.? ?(u|l)? ?\.?|"
    r"s ?\.? ?c ?\.? ?p? ?\.?|c ?\.? ?b ?\.?|s ?\.? ?coop ?\.?)\s*\.?$")
_ARTICULOS = frozenset(("de", "del", "la", "las", "el", "los", "y", "e", "en", "a"))
_PALABRAS_CATEGORIA = frozenset("""bar restaurante cafeteria cafe panaderia horno peluqueria taller talleres
tienda clinica centro estudio gestoria asesoria farmacia ferreteria fontaneria carpinteria electricidad
reformas servicios grupo hermanos hnos dental mecanicos academia floristeria libreria pasteleria
carniceria""".split())
_ABREV_NOMBRE = {"s": "san", "sta": "santa", "sto": "santo", "hnos": "hermanos", "dr": "doctor",
                 "dra": "doctora", "gral": "general"}


def norm_nombre(s):
    """(core, distintivo): minúsculas, sin tildes, sin forma jurídica (solo al final), sin artículos,
    con abreviaturas expandidas (S.→san, Hnos.→hermanos, Mª→maria). El distintivo además sin palabras de
    categoría (bar, taller, clínica...); si no queda nada, igual al core."""
    if not s:
        return "", ""
    t = str(s).lower().replace("mª", " maria ")
    t = sin_tildes(t.replace("º", "o").replace("ª", "a")).replace("&", " y ")
    t = re.sub(r"\s+", " ", re.sub(r"[^\w\s./]", " ", t)).strip()
    t = re.sub(r"\.+$", "", t)
    for _ in range(2):
        t = _FORMA_JURIDICA.sub("", t)
    t = t.replace(".", " ").replace("/", " ")
    toks = [_ABREV_NOMBRE.get(x, x) for x in t.split()]
    toks = [x for x in toks if x not in _ARTICULOS]
    core = " ".join(toks)
    dist = " ".join(x for x in toks if x not in _PALABRAS_CATEGORIA) or core
    return core, dist


def es_email_generico(email):
    """¿Buzón de rol (info@, contacto@, hola@, admin@...) y no de una persona?"""
    if not email or "@" not in str(email):
        return False
    local = str(email).strip().lower().rsplit("@", 1)[0]
    local = re.sub(r"[.\-_]?\d+$", "", local)
    return local in GENERICOS


def es_correo_gratuito(email):
    """¿gmail, hotmail, yahoo, outlook, icloud, proveedores de internet...?"""
    h = _host_de(email)
    if not h:
        return False
    return h in CORREOS_GRATUITOS or h.startswith(_FAMILIAS_GRATUITAS)


def haversine_km(lat1, lon1, lat2, lon2):
    la1, lo1, la2, lo2 = map(math.radians, (float(lat1), float(lon1), float(lat2), float(lon2)))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371.0088 * math.asin(min(1.0, math.sqrt(h)))


_B32 = "0123456789bcdefghjkmnpqrstuvwxyz"


def geohash(lat, lon, precision=7):
    la, lo = [-90.0, 90.0], [-180.0, 180.0]
    bits, ch, par, out = 0, 0, True, []
    lat, lon = float(lat), float(lon)
    while len(out) < precision:
        rng, v = (lo, lon) if par else (la, lat)
        mid = (rng[0] + rng[1]) / 2
        if v >= mid:
            ch = ch * 2 + 1
            rng[0] = mid
        else:
            ch = ch * 2
            rng[1] = mid
        par = not par
        bits += 1
        if bits == 5:
            out.append(_B32[ch])
            bits = ch = 0
    return "".join(out)


def id_estable(*claves):
    """«cz_» + 10 hex de sha1 sobre las claves (sin vacías, sin repetidas, ordenadas): el mismo
    conjunto de claves da siempre el mismo id, sea cual sea el orden."""
    ks = sorted({str(c).strip() for c in claves if c is not None and str(c).strip()})
    return "cz_" + hashlib.sha1("|".join(ks).encode("utf-8")).hexdigest()[:10]


# ---------------------------------------------------------------------------
# Zona (Nominatim)
# ---------------------------------------------------------------------------


_TIPOS_ZONA = {"city", "town", "village", "hamlet", "municipality", "suburb", "borough", "quarter", "neighbourhood",
               "city_district", "district", "county", "state", "region", "province", "state_district", "country",
               "administrative", "postcode"}


def _es_zona(d):
    """¿El resultado de Nominatim es un sitio con superficie (ciudad, barrio, comuna, provincia) y no una calle,
    un edificio o un punto?"""
    if str(d.get("category") or d.get("class") or "") in ("boundary", "place"):
        return True
    return str(d.get("addresstype") or d.get("type") or "") in _TIPOS_ZONA


def resolver_zona(nombre, pais=None):
    """Zona por nombre -> {"nombre","lat","lon","bbox":[sur,oeste,norte,este],"osm_id","osm_type","pais"}
    o None. Nominatim: User-Agent propio, 1 petición por segundo (pausa 1,1 s), caché de 90 días,
    sin robots (es una API) y sin insistir tras un 403/429 (política de OSM)."""
    t0 = time.time()
    nombre = (str(nombre) if nombre is not None else "").strip()
    if not nombre:
        return None
    # Cinco candidatos y no uno: «Providencia, Santiago, Chile» devuelve primero una calle llamada Providencia
    # (un recuadro de 20 m) y la comuna después. Se prefiere una zona de verdad (ver _es_zona).
    params = {"q": nombre, "format": "jsonv2", "limit": 5, "addressdetails": 1, "accept-language": "es"}
    if pais and re.fullmatch(r"[A-Za-z]{2}", str(pais).strip()):
        params["countrycodes"] = str(pais).strip().lower()
    r = http_get("https://nominatim.openstreetmap.org/search", params=params, cache_dias=90,
                 pausa=1.1, robots=False, timeout=25)
    if not r.ok:
        anotar_intento("zona", "nominatim", "muro" if r.muro else "error", r.error or "", 0, time.time() - t0)
        return None
    datos = r.json()
    if not isinstance(datos, list) or not datos:
        anotar_intento("zona", "nominatim", "miss", "sin resultados para «%s»" % nombre, 0, time.time() - t0)
        return None
    z = next((d for d in datos if isinstance(d, dict) and _es_zona(d)), datos[0])
    try:
        lat, lon = float(z["lat"]), float(z["lon"])
        bb = z.get("boundingbox")
        if bb and len(bb) == 4:
            s_, n_, o_, e_ = (float(x) for x in bb)
            bbox = [s_, o_, n_, e_]
        else:
            bbox = [lat - 0.01, lon - 0.01, lat + 0.01, lon + 0.01]
    except (KeyError, TypeError, ValueError):
        anotar_intento("zona", "nominatim", "error", "respuesta inesperada", 0, time.time() - t0)
        return None
    dir_ = z.get("address") or {}
    nom = z.get("name") or (z.get("display_name") or nombre).split(",")[0].strip() or nombre
    anotar_intento("zona", "nominatim", "hit", "", 1, time.time() - t0)
    return {"nombre": nom, "lat": lat, "lon": lon, "bbox": bbox, "osm_id": z.get("osm_id"),
            "osm_type": z.get("osm_type"), "pais": (dir_.get("country_code") or "").upper() or None}


# ---------------------------------------------------------------------------
# Fichas
# ---------------------------------------------------------------------------

_OBLIGATORIOS_CRUDO = ("nombre", "fuente", "id_fuente")


def registro_crudo(**campos):
    """Registro crudo (contratos §3). Exige nombre, fuente e id_fuente (ValueError con el campo que
    falta: es un error de programación de la fuente) y rellena fecha_captura. Los valores se dejan
    como los da la fuente."""
    for c in _OBLIGATORIOS_CRUDO:
        v = campos.get(c)
        if v is None or str(v).strip() == "":
            raise ValueError("registro_crudo: falta el campo obligatorio «%s»" % c)
    campos["nombre"] = str(campos["nombre"]).strip()
    campos["fuente"] = str(campos["fuente"]).strip()
    campos["id_fuente"] = str(campos["id_fuente"]).strip()
    if not campos.get("fecha_captura"):
        campos["fecha_captura"] = hoy()
    return campos


def ficha_nueva(nombre):
    """Ficha con todos los campos del §4 vacíos (id vacío: lo asigna fusionar)."""
    h = hoy()
    return {
        "id": "", "nombre": str(nombre or "").strip(), "alias": [], "categoria": "", "horario": "",
        "direccion": "", "cp": "", "municipio": "", "provincia": "", "pais": "ES", "lat": None, "lon": None,
        "telefono": "", "telefono_tipo": "", "telefonos": [],
        "email": "", "email_estado": "", "emails": [],
        "web": "", "dominio": "", "whatsapp": "", "redes": {},
        "razon_social": "", "cif": "", "direccion_social": "", "es_persona_fisica": None,
        "decisor": {"nombre": "", "cargo": "", "url": "", "fuente": ""},
        "senales": [], "auditoria_web": {},
        "fuentes": [], "procedencia": {},
        "confianza": {"existencia": 0.0, "telefono": 0.0, "email": 0.0, "web": 0.0},
        "enlace": "", "posible_hermana": [],
        "distancia_km": None, "min_andando": None,
        "puntuacion": None, "razones": [],
        "canal": "", "canal_motivo": "", "canales_alternativos": [], "avisos_legales": [],
        "no_contactar": False, "no_contactar_motivo": "",
        "fecha_alta": h, "fecha_actualizacion": h, "estado_ficha": "activa",
    }


# Priores de fiabilidad (campo, familia de fuente). Salen de la ficha de fusión §4.7 y del prototipo;
# las filas de datos_abiertos, bdns, digital, internacional y manual son criterio propio (0-1).
_FAMILIA_FUENTE = {
    "osm": "osm", "overture": "overture", "foursquare": "overture", "maps": "maps", "google_places": "maps",
    "borme": "borme", "bdns": "bdns", "web": "web", "manual": "manual", "conocidos": "manual",
    "datos_abiertos": "datos_abiertos",
    "digital": "digital", "internacional": "internacional", "directorios": "directorio",
    "directorio": "directorio", "habitissimo": "directorio", "hotfrog": "directorio",
    "paginasamarillas": "directorio", "cylex": "directorio",
}
_PRIOR = {
    "telefono": {"web": .85, "maps": .80, "osm": .65, "directorio": .55, "overture": .55, "borme": 0, "bdns": 0,
                 "datos_abiertos": .60, "digital": .70, "internacional": .60, "manual": .95},
    "web": {"web": .90, "maps": .80, "osm": .65, "directorio": .55, "overture": .55, "borme": 0, "bdns": 0,
            "datos_abiertos": .60, "digital": .85, "internacional": .60, "manual": .95},
    "email": {"web": .85, "directorio": .45, "osm": .60, "maps": .60, "overture": .50, "borme": 0, "bdns": 0,
              "datos_abiertos": .55, "digital": .70, "internacional": .50, "manual": .95},
    "direccion": {"maps": .85, "web": .80, "osm": .75, "directorio": .60, "overture": .60, "borme": 0, "bdns": 0,
                  "datos_abiertos": .80, "digital": .60, "internacional": .60, "manual": .95},
    "nombre": {"maps": .85, "web": .80, "osm": .75, "directorio": .60, "overture": .60, "borme": .50, "bdns": .70,
               "datos_abiertos": .80, "digital": .70, "internacional": .65, "manual": .95},
    "razon_social": {"borme": .95, "web": .70, "directorio": .50, "bdns": .90, "datos_abiertos": .85,
                     "internacional": .80, "manual": .95},
    "cif": {"borme": .95, "web": .80, "directorio": .50, "bdns": .95, "datos_abiertos": .90, "manual": .95},
    "decisor": {"borme": .75, "web": .70, "directorio": .40, "manual": .95},
}
_ALIAS_CAMPO = {
    "telefono_tipo": "telefono", "telefonos": "telefono", "emails": "email", "email_estado": "email",
    "dominio": "web", "redes": "web", "whatsapp": "web", "lat": "direccion", "lon": "direccion",
    "cp": "direccion", "municipio": "direccion", "provincia": "direccion", "direccion_social": "direccion",
    "categoria": "nombre", "horario": "nombre", "alias": "nombre",
}
_VIDA_MEDIA = {"telefono": 540, "web": 720, "email": 365, "direccion": 1500, "nombre": 1500,
               "razon_social": 3000, "cif": 9999, "decisor": 365}
_FACTOR_METODO = {"api": 1.0, "volcado": 0.95, "scrape_estructurado": 0.9, "regex": 0.8, "llm": 0.7,
                  "inferido": 0.5, "manual": 1.0}
_CAMPOS_CON_CONFIANZA = ("telefono", "email", "web")


def confianza_por_defecto(campo, fuente, metodo="api", fecha=None):
    """prior(campo, fuente) × decaimiento por edad × método, máximo 0,99 (ficha de fusión §4.7).
    Fuente desconocida: prior 0,40. Sin fecha: no hay decaimiento (el dato es de hoy)."""
    base = _ALIAS_CAMPO.get(campo, campo)
    fam = _FAMILIA_FUENTE.get(str(fuente or "").lower(), None)
    fila = _PRIOR.get(base, _PRIOR["nombre"])
    prior = fila.get(fam, 0.40) if fam else 0.40
    vida = _VIDA_MEDIA.get(base, 730)
    try:
        edad = max((datetime.date.today() - datetime.date.fromisoformat(str(fecha)[:10])).days, 0) if fecha else 0
    except ValueError:
        edad = 730
    decae = max(0.5 ** (edad / vida), 0.2)
    c = prior * decae * _FACTOR_METODO.get(metodo, 0.8)
    return round(min(c, 0.99), 3)


def _vacio(v):
    return v is None or v == "" or v == [] or v == {}


def fijar(ficha, campo, valor, *, fuente, url=None, metodo="api", confianza=None, fecha=None):
    """Anota SIEMPRE la procedencia en ficha["procedencia"][campo] (sin repetir una anotación idéntica) y
    solo sustituye el valor principal si la confianza nueva es mayor que la del valor actual.
    Con confianza=None se calcula por fuente y método (confianza_por_defecto). Devuelve True si el
    valor principal cambió. Un valor vacío no hace nada."""
    if not isinstance(ficha, dict) or not campo or _vacio(valor):
        return False
    fecha = fecha or hoy()
    if confianza is None:
        conf = confianza_por_defecto(campo, fuente, metodo, fecha)
    else:
        try:
            conf = round(max(0.0, min(float(confianza), 1.0)), 3)
        except (TypeError, ValueError):
            conf = 0.0
    entrada = {"valor": valor, "fuente": fuente, "url": url or "", "fecha": fecha, "metodo": metodo,
               "confianza": conf}
    proc = ficha.get("procedencia")
    if not isinstance(proc, dict):
        proc = ficha["procedencia"] = {}
    lista = proc.get(campo)
    if not isinstance(lista, list):
        lista = proc[campo] = []

    actual = ficha.get(campo)
    conf_actual = 0.0
    if not _vacio(actual):
        previas = [e.get("confianza", 0.0) for e in lista if isinstance(e, dict) and e.get("valor") == actual]
        if previas:
            conf_actual = max(float(x or 0) for x in previas)
        elif isinstance(ficha.get("confianza"), dict) and isinstance(ficha["confianza"].get(campo), (int, float)):
            conf_actual = float(ficha["confianza"][campo])

    if not any(e == entrada for e in lista):
        lista.append(entrada)

    if _vacio(actual):
        gana = True
    elif actual == valor:
        gana = False
    else:
        gana = conf > conf_actual
    if gana:
        ficha[campo] = valor
        if campo in _CAMPOS_CON_CONFIANZA:
            if not isinstance(ficha.get("confianza"), dict):
                ficha["confianza"] = {}
            ficha["confianza"][campo] = conf
        return True
    return False


# Cifras del negocio que sirven de señal de volumen (las lee puntuar.py). Todas opcionales.
CAMPOS_VOLUMEN = ("resenas", "valoracion", "profesionales", "plazas", "recepcion")


# Lo que se apunta al mirar si cabe un proyecto mayor después (lo lee puntuar.py). Todo opcional.
CAMPOS_PROYECTO = ("empleados", "sedes")


def a_cifra(valor):
    """Número no negativo a partir de lo que dé una fuente («412», «4,6», «1.240», 37.0). Entero si lo es;
    si no, con dos decimales. None si no es un número (o es un booleano, negativo o no finito)."""
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, (int, float)):
        n = float(valor)
    else:
        t = re.sub(r"\s+", "", str(valor))
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", t):          # 1.240 = mil doscientos cuarenta
            t = t.replace(".", "")
        t = t.replace(",", ".")
        if not re.fullmatch(r"\d+(\.\d+)?", t):
            return None
        n = float(t)
    if n != n or n in (float("inf"), float("-inf")) or n < 0:
        return None
    return int(n) if n == int(n) else round(n, 2)


def fijar_cifra(ficha, campo, valor, *, fuente, url=None, metodo="api", fecha=None):
    """Como fijar(), para cifras que cambian con el tiempo (reseñas, valoración, profesionales, plazas):
    una medida nueva de la MISMA fuente sustituye a la que había si no es más antigua; entre fuentes
    distintas decide la confianza, como siempre. Devuelve True si el valor principal cambió.
    Un valor que no es un número no hace nada."""
    n = a_cifra(valor)
    if not isinstance(ficha, dict) or not campo or n is None:
        return False
    fecha = fecha or hoy()
    actual = ficha.get(campo)
    if actual is not None and actual != "" and actual != n:
        proc = ficha.get("procedencia") if isinstance(ficha.get("procedencia"), dict) else {}
        misma = [str(e.get("fecha") or "") for e in proc.get(campo) or []
                 if isinstance(e, dict) and e.get("valor") == actual and e.get("fuente") == fuente]
        if misma and max(misma) <= str(fecha):
            ficha[campo] = None
    return fijar(ficha, campo, n, fuente=fuente, url=url, metodo=metodo, fecha=fecha)


if __name__ == "__main__":
    print("cazaleads comun.py %s · carpeta de trabajo: %s" % (VERSION, dir_leads()))
