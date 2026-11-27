#!/usr/bin/env python3
"""cazaleads · geo.py: geografía y ruta de visitas (órdenes «geo» y «ruta»).

Qué hace
    geo    Geocodifica la base del negocio y las fichas que no tienen coordenadas, y calcula en cada
           ficha distancia_km (línea recta a la base) y min_andando (estimado: 4,5 km/h con un
           factor de rodeo de 1,3 sobre la línea recta). Cadena de geocodificadores, todos sin clave:
           CartoCiudad (IGN, España, a nivel de portal) -> Nominatim -> Photon. Un solo hilo, pausa
           de 1,1 s entre peticiones, caché en disco (también de los fallos, 7 días), y a la primera
           403/429/muro de un servicio se deja de usar ese servicio en esa ejecución. Solo se
           geocodifican fichas con dirección; nunca se inventa una coordenada de un nombre suelto,
           y un resultado que solo localiza el municipio se descarta (no es la puerta del negocio).
           Las coordenadas entran con su procedencia (comun.fijar) y nunca pisan las que ya había.
    ruta   Elige el paquete de visitas: fichas con canal «visita», no excluidas (no_contactar y
           exclusion.csv), no caducadas (estado «caducada» o dato de más de 180 días), con
           coordenadas y dentro de --radio km del origen; las de mejor puntuación hasta --max
           paradas. Las ordena con vecino más cercano + 2-opt de ruta abierta (el origen es fijo y
           el final es libre), afina los tiempos de cada tramo con FOSSGIS routed-foot (a pie) si
           responde (si no, estimado) y genera enlaces de Google Maps en tramos (9 paradas
           intermedias más el destino; en el móvil Google solo admite 3, y se avisa) y de Apple Maps
           (uno por tramo). Escribe leads/salida/ruta-AAAAMMDD.json y, si existe salidas.py con
           render_ruta(ruta), pide la hoja imprimible. Google Maps solo se usa como enlace para que
           una persona siga la ruta: no se vuelca nada de Google.

Uso
    python3 scripts/cz.py geo [--base "dirección"] [--limite N] [--sin-red] [--json]
    python3 scripts/cz.py ruta [--max 12] [--radio 2] [--desde "dirección"] [--movil] [--sin-red] [--json]
    python3 scripts/geo.py geo|ruta ...      (lo mismo, sin pasar por cz.py)
    --base TEXTO   dirección de la base; si falta se usa negocio.md (base.lat/lon o base.direccion)
    --limite N     máximo de fichas que se geocodifican en esta ejecución (por defecto 200)
    --sin-red      solo calcula distancias con lo que ya hay; no geocodifica (geo) ni pide tiempos (ruta)
    --desde TEXTO  origen de la ruta si no sales de la base (se geocodifica con la misma cadena)
    --movil        trocea los enlaces de Google en tramos de 3 paradas intermedias (límite del móvil)
    Códigos de salida: 0 hubo resultado útil, 2 la fuente falló (no se pudo geocodificar nada o no
    se supo el origen), 1 uso incorrecto.

    Contrato del fichero de ruta (lo pinta salidas.py):
    {"fecha","origen":{"nombre","lat","lon"},"paradas":[{"orden","id","km_desde_anterior",
     "min_desde_anterior"}],"tramos_google":[urls],"tramos_apple":[urls],"total_km","total_min",
     "metodo_tiempos":"fossgis|estimado"}

    Como biblioteca: Geocodificador, parsear_cartociudad, parsear_nominatim, parsear_photon,
    min_andando_estimado, ordenar_ruta, enlaces_google, enlaces_apple, seleccionar_paquete.

De qué ficha sale cada idea (todas de fuentes-geo-rutas-y-canal.md)
    - §2.1 Nominatim: User-Agent propio, 1 req/s, un hilo, caché, parar a la primera 403, máximo ~30
      direcciones nuevas por ejecución (después se deja el resto a CartoCiudad y Photon).
    - §2.2 Photon: lang=default (es no vale) y coordenadas lon,lat de GeoJSON.
    - §2.3 CartoCiudad: respuesta JSONP con envoltorio callback(...), find con número de portal,
      candidates devuelve calles sin coordenadas, licencia y límites sin comprobar (1 req/s y caché).
      Trampa hallada al probarlo el 2026-11-22: si la consulta lleva el código postal («..., 28013
      Madrid») devuelve [] aunque el portal exista; por eso aquí se quita el CP de la consulta.
      Segunda trampa hallada en la prueba real: es un geocodificador difuso. «Gran Vía 30, Madrid»
      devolvió un portal de Mula (Murcia) y «Calle Inventadazz 999» devolvió otra calle de Madrid, las
      dos con tipo «portal». Por eso se valida: mismo municipio, calle parecida y número de portal;
      si no, se descarta y pasa al siguiente servicio (validar_resultado).
    - §2.4 y §6.9: haversine para filtrar y agrupar; tiempo real solo para el recorrido final.
    - §2.6 y §6.3: FOSSGIS routed-foot (el perfil lo marca la instancia, no la ruta; lon,lat). El
      demo de OSRM se descarta porque siempre responde como coche.
    - §2.9: vecino más cercano + 2-opt de ruta abierta y recálculo de tiempos de los tramos con
      FOSSGIS; §2.10: paquete de 8-15 paradas a <= 2 km de radio.
    - §2.11 y §6.6/6.7: enlaces de Google (api=1, waypoints con %7C, 9 en escritorio, 3 en móvil,
      <= 2048 caracteres, coordenadas y no direcciones) y de Apple (saddr/daddr/dirflg=w, un enlace
      por tramo porque la multiparada no está documentada).
    - contratos.md §8.9: más de 180 días no entra en ruta; §8.3: autónomos entran, marcados.
"""
import argparse
import datetime
import json
import math
import os
import pathlib
import re
import sys
import tempfile
import time
import urllib.parse

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import comun  # noqa: E402

RODEO = 1.3
VEL_KMH = 4.5
PAUSA = 1.1
DIAS_CACHE_ACIERTO = 90
DIAS_CACHE_FALLO = 7
MAX_NOMINATIM = 30
MAX_PHOTON = 60
DIAS_CADUCA = 180
MAX_GOOGLE_ESCRITORIO = 9
MAX_GOOGLE_MOVIL = 3
LIMITE_URL = 2048
URL_CARTO = "https://www.cartociudad.es/geocoder/api/geocoder/findJsonp"
URL_NOMINATIM = "https://nominatim.openstreetmap.org/search"
URL_PHOTON = "https://photon.komoot.io/api/"
URL_FOSSGIS = "https://routing.openstreetmap.de/routed-foot/route/v1/foot/"


# ---------------------------------------------------------------------------
# Distancias estimadas
# ---------------------------------------------------------------------------

def min_andando_estimado(km_recto):
    """Minutos andando para una distancia en línea recta: km × 1,3 de rodeo a 4,5 km/h."""
    return int(round(float(km_recto) * RODEO / VEL_KMH * 60))


def _coord_valida(lat, lon):
    try:
        return -90 <= float(lat) <= 90 and -180 <= float(lon) <= 180 and not (float(lat) == 0 and float(lon) == 0)
    except (TypeError, ValueError):
        return False


def _num(v):
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _tiene_coords(ficha):
    lat, lon = _num(ficha.get("lat")), _num(ficha.get("lon"))
    return lat is not None and lon is not None and _coord_valida(lat, lon)


# ---------------------------------------------------------------------------
# Geocodificadores: analizadores puros (sin red)
# ---------------------------------------------------------------------------

def _en_espana(lat, lon):
    """Caja amplia de España con Canarias y Baleares: descarta resultados absurdos."""
    return 27.0 <= lat <= 44.5 and -19.0 <= lon <= 5.5


def parsear_cartociudad(texto):
    """Respuesta JSONP de CartoCiudad find -> {"lat","lon","precision","confianza","detalle"} o None.
    Quita el envoltorio callback(...). Solo vale un portal (0,9) o una calle (0,55); un municipio,
    un código postal o una provincia no son la puerta del negocio y se descartan."""
    t = (texto or "").strip()
    m = re.match(r"^[\w$.]*\(\s*(.*)\)\s*;?\s*$", t, re.S)
    if m:
        t = m.group(1)
    try:
        d = json.loads(t)
    except (ValueError, TypeError):
        return None
    if isinstance(d, list):
        d = d[0] if d and isinstance(d[0], dict) else None
    if not isinstance(d, dict):
        return None
    lat, lon = _num(d.get("lat")), _num(d.get("lng"))
    if lat is None or lon is None or not _coord_valida(lat, lon):
        return None
    tipo = str(d.get("type") or "").lower()
    if tipo == "portal":
        prec, conf = "portal", 0.9
    elif tipo == "callejero":
        prec, conf = "calle", 0.55
    else:
        return None
    num = d.get("portalNumber")
    return {"lat": lat, "lon": lon, "precision": prec, "confianza": conf,
            "municipio": str(d.get("muni") or ""), "calle": str(d.get("address") or ""),
            "numero": int(num) if isinstance(num, (int, float)) and not isinstance(num, bool) else None,
            "detalle": " ".join(str(x) for x in (d.get("tip_via"), d.get("address"), d.get("portalNumber"),
                                                  d.get("postalCode"), d.get("muni")) if x)}


def parsear_nominatim(datos, pais=None):
    """Lista JSON de Nominatim (/search, jsonv2) -> dict como el de CartoCiudad o None.
    Con número de portal 0,8; calle 0,6; se descartan los resultados de rango < 26 (municipio, barrio)
    y los de otro país."""
    if not isinstance(datos, list) or not datos or not isinstance(datos[0], dict):
        return None
    z = datos[0]
    lat, lon = _num(z.get("lat")), _num(z.get("lon"))
    if lat is None or lon is None or not _coord_valida(lat, lon):
        return None
    dir_ = z.get("address") if isinstance(z.get("address"), dict) else {}
    cc = str(dir_.get("country_code") or "").upper()
    if pais and cc and cc != str(pais).upper():
        return None
    rango = _num(z.get("place_rank"))
    if rango is not None and rango < 26:
        return None
    if dir_.get("house_number"):
        prec, conf = "portal", 0.8
    else:
        prec, conf = "calle", 0.6
    muni = next((str(dir_[k]) for k in ("city", "town", "village", "municipality") if dir_.get(k)), "")
    return {"lat": lat, "lon": lon, "precision": prec, "confianza": conf, "municipio": muni, "calle": "",
            "numero": None, "detalle": str(z.get("display_name") or "")[:120]}


def parsear_photon(datos, pais=None):
    """GeoJSON de Photon -> dict como el de CartoCiudad o None. Las coordenadas vienen lon,lat.
    Vale una casa (0,75) o una calle (0,5); el resto (ciudad, barrio, provincia) se descarta."""
    if not isinstance(datos, dict):
        return None
    feats = datos.get("features")
    if not isinstance(feats, list) or not feats or not isinstance(feats[0], dict):
        return None
    f = feats[0]
    prop = f.get("properties") if isinstance(f.get("properties"), dict) else {}
    coords = (f.get("geometry") or {}).get("coordinates") if isinstance(f.get("geometry"), dict) else None
    if not isinstance(coords, list) or len(coords) < 2:
        return None
    lon, lat = _num(coords[0]), _num(coords[1])
    if lat is None or lon is None or not _coord_valida(lat, lon):
        return None
    cc = str(prop.get("countrycode") or "").upper()
    if pais and cc and cc != str(pais).upper():
        return None
    tipo = str(prop.get("type") or "").lower()
    if tipo == "house":
        prec, conf = "portal", 0.75
    elif tipo == "street":
        prec, conf = "calle", 0.5
    else:
        return None
    return {"lat": lat, "lon": lon, "precision": prec, "confianza": conf, "municipio": str(prop.get("city") or ""),
            "calle": "", "numero": None,
            "detalle": " ".join(str(prop.get(k)) for k in ("street", "housenumber", "postcode", "city") if prop.get(k))}


# ---------------------------------------------------------------------------
# Validar lo que devuelve un geocodificador difuso
# ---------------------------------------------------------------------------

_VIAS = {"calle", "c", "cl", "avenida", "avda", "av", "plaza", "pza", "pl", "paseo", "pso", "po", "camino", "cmno",
         "travesia", "trv", "carretera", "ctra", "ronda", "glorieta", "de", "del", "la", "el", "los", "las", "y",
         "sn", "s", "n", "numero", "num", "bajo", "local", "edificio"}


def _tokens(s):
    s = comun.sin_tildes(s or "").lower()
    return {t for t in re.findall(r"[a-z]+", s) if t not in _VIAS and len(t) > 0}


def _norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", comun.sin_tildes(s or "").lower())).strip()


def municipio_coincide(esperado, obtenido):
    """¿Es el mismo municipio? Sin tildes ni mayúsculas, y vale que uno contenga al otro
    («Zaragoza» y «Zaragoza capital»). Si falta uno de los dos no se puede juzgar: se acepta."""
    a, b = _norm(esperado), _norm(obtenido)
    if not a or not b:
        return True
    return a == b or a in b or b in a


def _municipio_esperado(texto, municipio):
    if municipio and municipio.strip():
        return municipio.strip()
    partes = [p.strip() for p in (texto or "").split(",") if p.strip()]
    if len(partes) >= 2:
        return re.sub(r"\b\d{4,5}\b", "", partes[-1]).strip()
    return ""


def validar_resultado(r, texto, municipio_esperado):
    """CartoCiudad y los demás son difusos: «Gran Vía 30, Madrid» puede devolver un portal de Mula y una
    calle inventada puede devolver otra con nombre distinto (comprobado en la prueba real). Se descarta
    si el municipio no es el esperado o si la calle devuelta no se parece a la pedida; si el número de
    portal difiere, se acepta como calle (0,55) salvo que esté a <= 4 números (0,75)."""
    if not r:
        return None
    if not municipio_coincide(municipio_esperado, r.get("municipio")):
        return None
    r = dict(r)
    calle = r.get("calle") or ""
    if calle:
        via = (texto or "").split(",")[0]
        tq, tr = _tokens(via), _tokens(calle)
        if tr and (not tq or len(tq & tr) / float(len(tr)) < 0.5):
            return None
        m = re.search(r"(?<!\d)(\d{1,4})(?!\d)", via)
        pedido = int(m.group(1)) if m else None
        if r.get("precision") == "portal" and pedido is not None and r.get("numero") is not None \
                and pedido != r["numero"]:
            if abs(pedido - r["numero"]) <= 4:
                r["confianza"] = min(r["confianza"], 0.75)
            else:
                r["precision"], r["confianza"] = "calle", 0.55
    return r


# ---------------------------------------------------------------------------
# Geocodificador con caché, tope y parada a la primera negativa
# ---------------------------------------------------------------------------

def _clave(*partes):
    return comun.sin_tildes("|".join(str(p or "") for p in partes)).lower().strip()


def _limpiar_espacios(s):
    s = re.sub(r"\s*,\s*(,\s*)+", ", ", s or "")
    return re.sub(r"\s+", " ", s).strip(" ,")


class Geocodificador:
    """Cadena CartoCiudad -> Nominatim -> Photon con caché propia (leads/cache/geo-consultas.json)."""

    def __init__(self, pausa=PAUSA, red=True):
        self.pausa = pausa
        self.red = red
        self.apagados = {}      # servicio -> motivo (403, 429, muro): no se vuelve a pedir en esta ejecución
        self.contadores = {"cartociudad": 0, "nominatim": 0, "photon": 0}
        self.topes = {"nominatim": MAX_NOMINATIM, "photon": MAX_PHOTON}
        self.errores = 0
        self.aciertos = 0
        self.fallos = 0
        self.de_cache = 0
        self._cache = None
        self._sucio = False

    # -- caché -------------------------------------------------------------
    def _fichero(self):
        return comun.ruta("cache", "geo-consultas.json")

    def _cargar(self):
        if self._cache is None:
            try:
                d = json.loads(self._fichero().read_text(encoding="utf-8"))
                self._cache = d if isinstance(d, dict) else {}
            except (OSError, ValueError):
                self._cache = {}
        return self._cache

    def guardar(self):
        if not self._sucio or self._cache is None:
            return
        try:
            f = self._fichero()
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_text(json.dumps(self._cache, ensure_ascii=False), encoding="utf-8")
            os.replace(str(tmp), str(f))
            self._sucio = False
        except OSError:
            pass

    def _de_cache(self, clave):
        e = self._cargar().get(clave)
        if not isinstance(e, dict):
            return False, None
        try:
            edad = (time.time() - float(e.get("t", 0))) / 86400.0
        except (TypeError, ValueError):
            return False, None
        res = e.get("res")
        if res is not None and edad <= DIAS_CACHE_ACIERTO:
            return True, res
        if res is None and edad <= DIAS_CACHE_FALLO:
            return True, None
        return False, None

    def _a_cache(self, clave, res):
        self._cargar()[clave] = {"t": time.time(), "res": res}
        self._sucio = True

    # -- servicios ---------------------------------------------------------
    def _pedir(self, servicio, url, params):
        """Una petición educada. Devuelve la Respuesta, o False si el servicio está apagado, agotado o falló."""
        if servicio in self.apagados:
            return False
        tope = self.topes.get(servicio)
        if tope is not None and self.contadores[servicio] >= tope:
            return False
        self.contadores[servicio] += 1
        t0 = time.time()
        r = comun.http_get(url, params=params, cache_dias=DIAS_CACHE_ACIERTO, pausa=self.pausa,
                           robots=False, timeout=25)
        if not r.ok:
            self.errores += 1
            if r.muro or r.status in (403, 429):
                self.apagados[servicio] = "%s" % (r.status or "muro")
                comun.anotar_intento("geo", servicio, "muro", "respuesta %s: se deja de usar en esta ejecución"
                                     % (r.status or "muro"), 0, time.time() - t0)
            else:
                comun.anotar_intento("geo", servicio, "error", r.error or "sin respuesta", 0, time.time() - t0)
            return False
        r._t0 = t0
        return r

    def _carto(self, texto, municipio, provincia):
        q = re.sub(r"\b\d{5}\b", "", texto or "")
        q = _limpiar_espacios(q)
        lugar = municipio or provincia
        if lugar and comun.sin_tildes(lugar).lower() not in comun.sin_tildes(q).lower():
            q = "%s, %s" % (q, lugar)
        r = self._pedir("cartociudad", URL_CARTO, {"q": q, "no_process": "municipio", "maxresults": 1,
                                                    "outputformat": "json"})
        if r is None or r is False:
            return r
        res = parsear_cartociudad(r.texto)
        comun.anotar_intento("geo", "cartociudad", "hit" if res else "miss", "" if res else "sin portal ni calle",
                             1 if res else 0, time.time() - r._t0)
        return res

    def _nominatim(self, texto, pais):
        params = {"q": texto, "format": "jsonv2", "limit": 1, "addressdetails": 1}
        if pais:
            params["countrycodes"] = str(pais).lower()
        r = self._pedir("nominatim", URL_NOMINATIM, params)
        if r is None or r is False:
            return r
        res = parsear_nominatim(r.json(), pais)
        comun.anotar_intento("geo", "nominatim", "hit" if res else "miss", "" if res else "sin resultado útil",
                             1 if res else 0, time.time() - r._t0)
        return res

    def _photon(self, texto, pais):
        r = self._pedir("photon", URL_PHOTON, {"q": texto, "limit": 1, "lang": "default"})
        if r is None or r is False:
            return r
        res = parsear_photon(r.json(), pais)
        comun.anotar_intento("geo", "photon", "hit" if res else "miss", "" if res else "sin resultado útil",
                             1 if res else 0, time.time() - r._t0)
        return res

    # -- API ---------------------------------------------------------------
    def geocodificar(self, texto, municipio="", cp="", provincia="", pais="ES"):
        """Dirección -> {"lat","lon","precision","confianza","fuente","url"} o None. No lanza nunca.
        Para Nominatim y Photon la consulta lleva código postal y municipio; para CartoCiudad, no
        el CP (lo rompe)."""
        try:
            return self._geocodificar(texto, municipio, cp, provincia, pais)
        except Exception as e:  # un fallo imprevisto no debe tumbar el lote
            comun.anotar_intento("geo", "geocodificador", "error", "%s: %s" % (type(e).__name__, e))
            return None

    def _geocodificar(self, texto, municipio, cp, provincia, pais):
        texto = _limpiar_espacios(texto)
        pais = (pais or "ES").upper()
        if not texto:
            return None
        clave = _clave(pais, texto, municipio, cp, provincia)
        hay, res = self._de_cache(clave)
        if hay:
            self.de_cache += 1
            if res:
                self.aciertos += 1
            else:
                self.fallos += 1
            return res
        if not self.red:
            return None

        completo = texto
        sin_t = comun.sin_tildes(texto).lower()
        if cp and str(cp) not in texto:
            completo += ", %s" % cp
        if municipio and comun.sin_tildes(municipio).lower() not in sin_t:
            completo += " %s" % municipio if cp and str(cp) not in texto else ", %s" % municipio
        if not municipio and provincia and comun.sin_tildes(provincia).lower() not in sin_t:
            completo += ", %s" % provincia
        completo = _limpiar_espacios(completo)

        hubo_error = False
        pasos = []
        if pais == "ES":
            pasos.append(("cartociudad", lambda: self._carto(texto, municipio, provincia)))
        pasos.append(("nominatim", lambda: self._nominatim(completo, pais)))
        pasos.append(("photon", lambda: self._photon(completo, pais)))
        for servicio, paso in pasos:
            r = paso()
            if r is False:
                hubo_error = True
                continue
            if r is None:
                continue
            if pais == "ES" and not _en_espana(r["lat"], r["lon"]):
                continue
            r = validar_resultado(r, texto, _municipio_esperado(texto, municipio))
            if not r:
                comun.anotar_intento("geo", servicio, "miss", "devolvió otro municipio u otra calle: descartado")
                continue
            r = dict(r)
            r["fuente"] = servicio
            r["url"] = {"cartociudad": "https://www.cartociudad.es/geocoder/",
                        "nominatim": "https://nominatim.openstreetmap.org/",
                        "photon": "https://photon.komoot.io/"}[servicio]
            self._a_cache(clave, r)
            self.aciertos += 1
            return r
        # Un fallo de red o un servicio apagado no se guarda como «no existe»: se reintentará otro día.
        if not hubo_error and not self.apagados:
            self._a_cache(clave, None)
        self.fallos += 1
        return None


# ---------------------------------------------------------------------------
# Base del negocio y fichas
# ---------------------------------------------------------------------------

def resolver_punto(geo, texto=None, negocio=None, nombre_defecto="Base del negocio"):
    """Origen {"nombre","lat","lon"} a partir de un texto libre o de negocio.base; None si no se sabe.
    Con texto se geocodifica (con la caché). Sin texto, negocio.base.lat/lon o, si no hay, base.direccion."""
    negocio = negocio or {}
    pais = (negocio.get("pais") or "ES")
    if texto and str(texto).strip():
        r = geo.geocodificar(str(texto).strip(), pais=pais)
        if r:
            return {"nombre": str(texto).strip(), "lat": r["lat"], "lon": r["lon"], "fuente": r["fuente"],
                    "precision": r["precision"]}
        return None
    base = negocio.get("base") if isinstance(negocio.get("base"), dict) else {}
    lat, lon = _num(base.get("lat")), _num(base.get("lon"))
    nombre = str(base.get("direccion") or negocio.get("nombre") or nombre_defecto)
    if lat is not None and lon is not None and _coord_valida(lat, lon):
        return {"nombre": nombre, "lat": lat, "lon": lon, "fuente": "negocio.md", "precision": "dada"}
    if str(base.get("direccion") or "").strip():
        r = geo.geocodificar(str(base["direccion"]).strip(), pais=pais)
        if r:
            return {"nombre": nombre, "lat": r["lat"], "lon": r["lon"], "fuente": r["fuente"],
                    "precision": r["precision"]}
    return None


def calcular_distancia(ficha, base):
    """Pone distancia_km (línea recta, 2 decimales) y min_andando (estimado) a una ficha con coordenadas."""
    if not _tiene_coords(ficha) or not base:
        return False
    km = comun.haversine_km(base["lat"], base["lon"], float(ficha["lat"]), float(ficha["lon"]))
    ficha["distancia_km"] = round(km, 2)
    ficha["min_andando"] = min_andando_estimado(km)
    return True


def geocodificar_fichas(fichas, geo, limite=200):
    """Geocodifica las fichas sin coordenadas y con dirección. Devuelve un resumen con contadores."""
    res = {"intentadas": 0, "geocodificadas": 0, "sin_direccion": 0, "sin_resultado": 0,
           "pendientes_por_limite": 0, "por_fuente": {}}
    for f in fichas:
        if _tiene_coords(f):
            continue
        direccion = str(f.get("direccion") or "").strip()
        if not direccion:
            res["sin_direccion"] += 1
            continue
        if res["intentadas"] >= limite:
            res["pendientes_por_limite"] += 1
            continue
        res["intentadas"] += 1
        r = geo.geocodificar(direccion, municipio=str(f.get("municipio") or ""), cp=str(f.get("cp") or ""),
                             provincia=str(f.get("provincia") or ""), pais=str(f.get("pais") or "ES"))
        if not r:
            res["sin_resultado"] += 1
            continue
        comun.fijar(f, "lat", r["lat"], fuente=r["fuente"], url=r["url"], metodo="api", confianza=r["confianza"])
        comun.fijar(f, "lon", r["lon"], fuente=r["fuente"], url=r["url"], metodo="api", confianza=r["confianza"])
        res["geocodificadas"] += 1
        res["por_fuente"][r["fuente"]] = res["por_fuente"].get(r["fuente"], 0) + 1
        if res["geocodificadas"] % 20 == 0:
            geo.guardar()
    geo.guardar()
    return res


# ---------------------------------------------------------------------------
# Elegir el paquete de visitas
# ---------------------------------------------------------------------------

def _fecha(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _telefonos_de(f):
    out = set()
    for t in [f.get("telefono")] + list(f.get("telefonos") or []):
        if isinstance(t, dict):
            t = t.get("e164") or t.get("valor") or t.get("telefono")
        n = comun.norm_telefono(t) if t else None
        if n:
            out.add(n["e164"])
    return out


def esta_excluida(ficha, exclusion):
    """¿La ficha coincide con alguna fila de exclusion.csv (nif, telefono, dominio, nombre)?"""
    if not exclusion:
        return False
    cif = (ficha.get("cif") or "").upper()
    tels = _telefonos_de(ficha)
    dom = ficha.get("dominio") or comun.norm_dominio(ficha.get("web") or "") or ""
    nombre = comun.norm_nombre(ficha.get("nombre") or "")[0]
    for fila in exclusion:
        tipo = str(fila.get("tipo") or "").strip().lower()
        valor = str(fila.get("valor") or "").strip()
        if not valor:
            continue
        if tipo == "nif" and cif and (comun.validar_cif(valor) or valor.upper()) == cif:
            return True
        if tipo == "telefono":
            n = comun.norm_telefono(valor)
            if n and n["e164"] in tels:
                return True
        if tipo == "dominio" and dom and (comun.norm_dominio(valor) or valor.lower()) == dom:
            return True
        if tipo == "nombre" and nombre and comun.norm_nombre(valor)[0] == nombre:
            return True
    return False


def seleccionar_paquete(fichas, origen, radio_km=2.0, max_paradas=12, exclusion=None, hoy=None):
    """Fichas para la ruta -> (lista de fichas elegidas por puntuación, dict de descartes por motivo).
    Criterios: canal «visita», no_contactar falso, no en exclusion.csv, no caducada (estado o más de 180
    días), con coordenadas y a <= radio_km del origen."""
    hoy = hoy or datetime.date.today()
    d = {"otro_canal": 0, "no_contactar": 0, "excluida": 0, "caducada": 0, "sin_coordenadas": 0,
         "fuera_de_radio": 0, "recortadas_por_max": 0}
    cand = []
    for f in fichas:
        if not isinstance(f, dict) or (f.get("canal") or "") != "visita":
            d["otro_canal"] += 1
            continue
        if f.get("no_contactar"):
            d["no_contactar"] += 1
            continue
        if esta_excluida(f, exclusion):
            d["excluida"] += 1
            continue
        fa = _fecha(f.get("fecha_actualizacion") or f.get("fecha_alta"))
        if f.get("estado_ficha") == "caducada" or (fa and (hoy - fa).days > DIAS_CADUCA):
            d["caducada"] += 1
            continue
        if not _tiene_coords(f):
            d["sin_coordenadas"] += 1
            continue
        km = comun.haversine_km(origen["lat"], origen["lon"], float(f["lat"]), float(f["lon"]))
        if km > radio_km:
            d["fuera_de_radio"] += 1
            continue
        cand.append((f, km))
    # mejor puntuación primero; a igualdad, la más cercana y luego el id (orden estable)
    cand.sort(key=lambda t: (-(_num(t[0].get("puntuacion")) if _num(t[0].get("puntuacion")) is not None else -1),
                             t[1], str(t[0].get("id") or "")))
    d["recortadas_por_max"] = max(0, len(cand) - max_paradas)
    return [f for f, _ in cand[:max_paradas]], d


# ---------------------------------------------------------------------------
# Orden de la ruta: vecino más cercano + 2-opt de ruta abierta
# ---------------------------------------------------------------------------

def _matriz(puntos):
    n = len(puntos)
    m = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            m[i][j] = m[j][i] = comun.haversine_km(puntos[i][0], puntos[i][1], puntos[j][0], puntos[j][1])
    return m


def longitud_ruta(orden, m):
    return sum(m[orden[i]][orden[i + 1]] for i in range(len(orden) - 1))


def ordenar_ruta(origen, paradas):
    """origen (lat, lon) y paradas [(lat, lon)...] -> lista de índices de `paradas` en orden de visita.
    Vecino más cercano desde el origen y 2-opt de ruta abierta (origen fijo, final libre)."""
    n = len(paradas)
    if n <= 1:
        return list(range(n))
    pts = [origen] + list(paradas)
    m = _matriz(pts)
    # vecino más cercano (índices 1..n sobre la matriz)
    sin_visitar = set(range(1, n + 1))
    ruta = [0]
    while sin_visitar:
        ult = ruta[-1]
        sig = min(sin_visitar, key=lambda j: (m[ult][j], j))
        ruta.append(sig)
        sin_visitar.discard(sig)
    # 2-opt: invertir el tramo i..j si acorta; el origen (posición 0) no se mueve
    mejora = True
    pasadas = 0
    while mejora and pasadas < 200:
        mejora = False
        pasadas += 1
        for i in range(1, n):
            for j in range(i + 1, n + 1):
                antes = m[ruta[i - 1]][ruta[i]]
                despues = m[ruta[i - 1]][ruta[j]]
                if j < n:
                    antes += m[ruta[j]][ruta[j + 1]]
                    despues += m[ruta[i]][ruta[j + 1]]
                if despues < antes - 1e-9:
                    ruta[i:j + 1] = reversed(ruta[i:j + 1])
                    mejora = True
    return [k - 1 for k in ruta[1:]]


# ---------------------------------------------------------------------------
# Tiempos reales con FOSSGIS routed-foot
# ---------------------------------------------------------------------------

def parsear_fossgis(datos):
    """JSON de OSRM -> (km, minutos) o None."""
    if not isinstance(datos, dict) or datos.get("code") != "Ok":
        return None
    rs = datos.get("routes")
    if not isinstance(rs, list) or not rs or not isinstance(rs[0], dict):
        return None
    dur, dist = _num(rs[0].get("duration")), _num(rs[0].get("distance"))
    if dur is None or dist is None:
        return None
    return dist / 1000.0, dur / 60.0


def tiempos_fossgis(puntos, pausa=PAUSA):
    """Tramos consecutivos de `puntos` [(lat, lon)...] a pie con FOSSGIS -> lista de (km, min) o None
    si algún tramo falla (a la primera negativa se para y se usará el estimado para todos)."""
    tramos = []
    for i in range(len(puntos) - 1):
        a, b = puntos[i], puntos[i + 1]
        url = URL_FOSSGIS + "%.6f,%.6f;%.6f,%.6f" % (a[1], a[0], b[1], b[0])
        t0 = time.time()
        r = comun.http_get(url, params={"overview": "false"}, cache_dias=30, pausa=pausa, robots=False, timeout=25)
        if not r.ok:
            comun.anotar_intento("ruta", "fossgis", "muro" if r.muro else "error",
                                 r.error or "sin respuesta; se usa el tiempo estimado", 0, time.time() - t0)
            return None
        kt = parsear_fossgis(r.json())
        if not kt:
            comun.anotar_intento("ruta", "fossgis", "miss", "sin ruta a pie entre dos paradas; se usa el estimado",
                                 0, time.time() - t0)
            return None
        comun.anotar_intento("ruta", "fossgis", "hit", "", 1, time.time() - t0)
        tramos.append(kt)
    return tramos


# ---------------------------------------------------------------------------
# Enlaces de Google Maps y Apple Maps
# ---------------------------------------------------------------------------

def _ll(p):
    return "%.6f,%.6f" % (p[0], p[1])


def enlaces_google(origen, paradas, max_intermedias=MAX_GOOGLE_ESCRITORIO):
    """Enlaces de ruta a pie en tramos. Cada enlace: origen, hasta `max_intermedias` paradas
    intermedias (waypoints separados por %7C) y un destino; el destino de un tramo es el origen del
    siguiente. Todo con coordenadas. Nunca pasa de 2048 caracteres (si pasara, se reduce el tramo)."""
    max_inter = max(0, int(max_intermedias))
    enlaces = []
    ini = tuple(origen)
    i = 0
    while i < len(paradas):
        k = min(max_inter + 1, len(paradas) - i)
        while True:
            grupo = paradas[i:i + k]
            wp = "%7C".join(_ll(p) for p in grupo[:-1])
            url = "https://www.google.com/maps/dir/?api=1&origin=%s&destination=%s" % (_ll(ini), _ll(grupo[-1]))
            if wp:
                url += "&waypoints=" + wp
            url += "&travelmode=walking"
            if len(url) <= LIMITE_URL or k == 1:
                break
            k -= 1
        enlaces.append(url)
        ini = tuple(grupo[-1])
        i += k
    return enlaces


def enlaces_apple(origen, paradas):
    """Un enlace de Apple Maps a pie por tramo (parada anterior -> siguiente). La multiparada por URL
    no está documentada por Apple, por eso un enlace por tramo."""
    out = []
    ini = tuple(origen)
    for p in paradas:
        out.append("https://maps.apple.com/?saddr=%s&daddr=%s&dirflg=w" % (_ll(ini), _ll(p)))
        ini = tuple(p)
    return out


# ---------------------------------------------------------------------------
# La ruta completa
# ---------------------------------------------------------------------------

def construir_ruta(origen, fichas_elegidas, red=True, movil=False, fecha=None):
    """Ordena, mide y enlaza. origen = {"nombre","lat","lon"}; devuelve el dict del contrato de ruta."""
    pts = [(float(f["lat"]), float(f["lon"])) for f in fichas_elegidas]
    o = (float(origen["lat"]), float(origen["lon"]))
    orden = ordenar_ruta(o, pts)
    ordenadas = [fichas_elegidas[i] for i in orden]
    pts_o = [pts[i] for i in orden]

    cadena = [o] + pts_o
    reales = tiempos_fossgis(cadena) if (red and pts_o) else None
    metodo = "fossgis" if reales else "estimado"
    paradas = []
    for k, f in enumerate(ordenadas):
        if reales:
            km, minutos = reales[k]
        else:
            rect = comun.haversine_km(cadena[k][0], cadena[k][1], cadena[k + 1][0], cadena[k + 1][1])
            km, minutos = rect * RODEO, rect * RODEO / VEL_KMH * 60
        paradas.append({"orden": k + 1, "id": f.get("id") or "", "km_desde_anterior": round(km, 2),
                        "min_desde_anterior": int(round(minutos))})
    return {
        "fecha": fecha or comun.hoy(),
        "origen": {"nombre": origen.get("nombre") or "Origen", "lat": o[0], "lon": o[1]},
        "paradas": paradas,
        "tramos_google": enlaces_google(o, pts_o, MAX_GOOGLE_MOVIL if movil else MAX_GOOGLE_ESCRITORIO),
        "tramos_apple": enlaces_apple(o, pts_o),
        "total_km": round(sum(p["km_desde_anterior"] for p in paradas), 2),
        "total_min": sum(p["min_desde_anterior"] for p in paradas),
        "metodo_tiempos": metodo,
    }


def _escribir_json(path, datos):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(datos, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, str(path))
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass
    return path


def pintar_hoja(ruta_dict):
    """Si existe salidas.py con render_ruta(ruta), le pide la hoja imprimible. Devuelve (ruta|None, aviso)."""
    try:
        import importlib
        mod = importlib.import_module("salidas")
    except ImportError:
        return None, "Todavía no hay módulo de salidas: solo se ha guardado el fichero de ruta."
    except Exception as e:
        return None, "No se pudo cargar salidas.py (%s: %s)." % (type(e).__name__, e)
    fn = getattr(mod, "render_ruta", None)
    if not callable(fn):
        return None, "salidas.py no tiene render_ruta: solo se ha guardado el fichero de ruta."
    try:
        return fn(json.loads(json.dumps(ruta_dict))), ""
    except Exception as e:
        return None, "La hoja imprimible falló (%s: %s); el fichero de ruta sí se guardó." % (type(e).__name__, e)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _salida(args, datos, texto):
    if getattr(args, "json", False):
        print(json.dumps(datos, ensure_ascii=False))
    else:
        print(texto)


def generar_ruta(max_paradas=12, radio_km=2.0, desde=None, movil=False, red=True):
    """La lógica de `cz ruta` sin imprimir nada: elige, ordena, mide, guarda ruta-AAAAMMDD.json y pinta
    la hoja. La usa el panel (POST /api/ruta). Devuelve {"ok", "ruta", "fichero", "hoja", "avisos",
    "descartes"} o {"ok": False, "motivo", ...}."""
    if max_paradas < 1 or radio_km <= 0:
        return {"ok": False, "motivo": "Hacen falta al menos 1 parada y un radio mayor que 0."}
    negocio = comun.leer_negocio()
    geo = Geocodificador(red=red)
    origen = resolver_punto(geo, texto=desde, negocio=negocio, nombre_defecto="Base del negocio")
    geo.guardar()
    if not origen:
        return {"ok": False, "motivo": "No sé desde dónde sales: pon la base en negocio.md."}
    fichas = comun.cargar_fichas()
    try:
        exclusion = comun.leer_csv(comun.ruta("exclusion.csv"))
    except Exception:
        exclusion = []
    elegidas, descartes = seleccionar_paquete(fichas, origen, radio_km=radio_km, max_paradas=max_paradas,
                                              exclusion=exclusion)
    if not elegidas:
        return {"ok": False, "motivo": "No hay negocios para una ruta a %s km. Prueba con un radio mayor." % radio_km,
                "descartes": descartes}
    ruta = construir_ruta(origen, elegidas, red=red, movil=movil)
    destino = _escribir_json(comun.ruta("salida", "ruta-%s.json" % ruta["fecha"].replace("-", "")), ruta)
    hoja, aviso = pintar_hoja(ruta)
    avisos = []
    if ruta["metodo_tiempos"] == "estimado" and red:
        avisos.append("Los tiempos son estimados (línea recta × 1,3 a 4,5 km/h).")
    if any(f.get("estado_ficha") == "posible_cierre" for f in elegidas):
        avisos.append("Alguna parada figura como «posible cierre»: compruébala antes de ir.")
    if aviso:
        avisos.append(aviso)
    return {"ok": True, "ruta": ruta, "fichero": str(destino), "hoja": str(hoja) if hoja else None,
            "avisos": avisos, "descartes": descartes}


def cmd_geo(args):
    negocio = comun.leer_negocio()
    geo = Geocodificador(pausa=getattr(args, "pausa", PAUSA) or PAUSA, red=not args.sin_red)
    fichas = comun.cargar_fichas()
    base = resolver_punto(geo, texto=args.base, negocio=negocio)
    res = {"base": base, "fichas": len(fichas), "con_coordenadas_antes": sum(1 for f in fichas if _tiene_coords(f))}
    lineas = []
    if base:
        lineas.append("Base: %s (%.5f, %.5f), localizada con %s." % (base["nombre"], base["lat"], base["lon"],
                                                                       base["fuente"]))
    else:
        lineas.append("No sé dónde está tu base: pon base.lat/lon o base.direccion en negocio.md, o usa --base \"dirección\". "
                      "Sin ella no se puede calcular la distancia.")
    g = geocodificar_fichas(fichas, geo, limite=max(0, args.limite)) if fichas else {
        "intentadas": 0, "geocodificadas": 0, "sin_direccion": 0, "sin_resultado": 0,
        "pendientes_por_limite": 0, "por_fuente": {}}
    res["geocodificacion"] = g
    midieron = 0
    if base:
        for f in fichas:
            if calcular_distancia(f, base):
                midieron += 1
    res["con_distancia"] = midieron
    if fichas:
        comun.guardar_fichas(fichas)
    if not fichas:
        lineas.append("No hay fichas todavía (leads/fichas.jsonl): primero «buscar» y «fusionar».")
    else:
        lineas.append("Fichas: %d. Sin coordenadas y con dirección: %d intentadas, %d localizadas%s."
                      % (len(fichas), g["intentadas"], g["geocodificadas"],
                         (" (" + ", ".join("%s %d" % kv for kv in sorted(g["por_fuente"].items())) + ")")
                         if g["por_fuente"] else ""))
        if g["sin_resultado"]:
            lineas.append("  %d direcciones no se pudieron localizar (queda anotado en intentos.jsonl)." % g["sin_resultado"])
        if g["sin_direccion"]:
            lineas.append("  %d fichas no tienen dirección: no se inventa su posición." % g["sin_direccion"])
        if g["pendientes_por_limite"]:
            lineas.append("  %d quedan para otra ejecución (límite de %d por vez)." % (g["pendientes_por_limite"], args.limite))
        if geo.apagados:
            lineas.append("  Servicios que dijeron basta y se dejaron de usar: %s." % ", ".join(sorted(geo.apagados)))
        if base:
            lineas.append("Distancia y minutos andando (estimados: línea recta × 1,3 a 4,5 km/h) calculados en %d fichas." % midieron)
    _salida(args, res, "\n".join(lineas))
    return 0 if (base or g["geocodificadas"] > 0 or midieron > 0) else 2


def cmd_ruta(args):
    if args.max < 1 or args.radio <= 0:
        print("Uso incorrecto: --max debe ser al menos 1 y --radio mayor que 0.", file=sys.stderr)
        return 1
    negocio = comun.leer_negocio()
    geo = Geocodificador(red=not args.sin_red)
    origen = resolver_punto(geo, texto=args.desde, negocio=negocio, nombre_defecto="Base del negocio")
    geo.guardar()
    if not origen:
        _salida(args, {"error": "sin_origen"},
                "No sé desde dónde sales: pon base.lat/lon o base.direccion en negocio.md, o usa --desde \"dirección\".")
        return 2
    fichas = comun.cargar_fichas()
    try:
        exclusion = comun.leer_csv(comun.ruta("exclusion.csv"))
    except Exception:
        exclusion = []
    elegidas, descartes = seleccionar_paquete(fichas, origen, radio_km=args.radio, max_paradas=args.max,
                                              exclusion=exclusion)
    if not elegidas:
        motivos = ["%d %s" % (v, k.replace("_", " ")) for k, v in descartes.items() if v and k != "recortadas_por_max"]
        _salida(args, {"paradas": [], "descartes": descartes},
                "No hay fichas para una ruta de visitas a %s km de «%s». Descartadas: %s. "
                "Prueba con un radio mayor, o ejecuta antes «geo» y «canal»."
                % (args.radio, origen["nombre"], ", ".join(motivos) or "ninguna ficha"))
        return 0
    ruta = construir_ruta(origen, elegidas, red=not args.sin_red, movil=args.movil)
    fecha = ruta["fecha"].replace("-", "")
    destino = _escribir_json(comun.ruta("salida", "ruta-%s.json" % fecha), ruta)
    hoja, aviso = pintar_hoja(ruta)
    por_id = {f.get("id"): f for f in elegidas}
    avisos = []
    if ruta["metodo_tiempos"] == "estimado" and not args.sin_red:
        avisos.append("FOSSGIS no respondió: los tiempos son estimados (línea recta × 1,3 a 4,5 km/h).")
    if args.movil is False and any(u.count("%7C") + 1 > MAX_GOOGLE_MOVIL for u in ruta["tramos_google"]):
        avisos.append("Ojo: en el navegador del móvil Google Maps solo admite 3 paradas intermedias por enlace; "
                      "con más, usa --movil para tramos de 3 o abre los enlaces en el ordenador.")
    if any(f.get("estado_ficha") == "posible_cierre" for f in elegidas):
        avisos.append("Alguna parada figura como «posible cierre»: compruébala antes de ir.")
    if aviso:
        avisos.append(aviso)
    if args.json:
        print(json.dumps({"ruta": ruta, "fichero": str(destino), "hoja": str(hoja) if hoja else None,
                          "descartes": descartes, "avisos": avisos}, ensure_ascii=False))
        return 0
    print("Ruta de %d paradas desde «%s»: %.2f km, unos %d min andando (%s)."
          % (len(ruta["paradas"]), ruta["origen"]["nombre"], ruta["total_km"], ruta["total_min"],
             "tiempos de FOSSGIS a pie" if ruta["metodo_tiempos"] == "fossgis" else "tiempos estimados"))
    for p in ruta["paradas"]:
        f = por_id.get(p["id"], {})
        print("  %2d. %s · %s · +%.2f km, %d min" % (p["orden"], f.get("nombre") or p["id"],
                                                   f.get("direccion") or "sin dirección", p["km_desde_anterior"],
                                                   p["min_desde_anterior"]))
    print("Google Maps (%d tramo%s):" % (len(ruta["tramos_google"]), "" if len(ruta["tramos_google"]) == 1 else "s"))
    for i, u in enumerate(ruta["tramos_google"], 1):
        print("  %d. %s" % (i, u))
    print("Apple Maps: un enlace por tramo, en el fichero de ruta.")
    for a in avisos:
        print(a)
    print("Guardada en %s%s" % (destino, ("\nHoja imprimible: %s" % hoja) if hoja else ""))
    return 0


def _args_geo(p):
    p.add_argument("--base", default=None, help="dirección de la base (si falta, la de negocio.md)")
    p.add_argument("--limite", type=int, default=200, help="máximo de fichas a geocodificar por ejecución (200)")
    p.add_argument("--sin-red", dest="sin_red", action="store_true", help="no geocodifica: solo usa la caché y calcula distancias")
    p.add_argument("--pausa", type=float, default=PAUSA, help="segundos entre peticiones (mínimo recomendado 1,1)")
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    p.set_defaults(func=cmd_geo)


def _args_ruta(p):
    p.add_argument("--max", type=int, default=12, help="paradas como máximo (12)")
    p.add_argument("--radio", type=float, default=2.0, help="radio en km desde el origen (2)")
    p.add_argument("--desde", default=None, help="origen de la ruta si no sales de la base")
    p.add_argument("--movil", action="store_true", help="enlaces de Google en tramos de 3 paradas intermedias (móvil)")
    p.add_argument("--sin-red", dest="sin_red", action="store_true", help="no pide tiempos a FOSSGIS ni geocodifica el origen")
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    p.set_defaults(func=cmd_ruta)


def registrar(sub):
    descr = __doc__.split("Uso")[0].strip().replace("Qué hace\n", "").strip()
    nombres = {}
    for nombre, ayuda, f in (
            ("geo", "geocodifica la base y las fichas sin coordenadas; distancia y minutos andando", _args_geo),
            ("ruta", "paquete de visitas ordenado, enlaces de Google/Apple Maps y hoja imprimible", _args_ruta)):
        try:
            p = sub.add_parser(nombre, help=ayuda, description=descr,
                               formatter_class=argparse.RawDescriptionHelpFormatter)
        except Exception:
            continue   # otro módulo ya registró esa orden: se respeta
        f(p)
        nombres[nombre] = p


def main(argv=None):
    ap = argparse.ArgumentParser(prog="geo.py", description="Geografía y ruta de visitas de cazaleads.")
    sub = ap.add_subparsers(dest="orden", metavar="{geo,ruta}")
    registrar(sub)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 1
    if not getattr(args, "func", None):
        ap.print_help()
        return 1
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
