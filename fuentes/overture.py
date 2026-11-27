"""Fuente Overture Maps Places (la principal) leyendo las teselas PMTiles por rangos HTTP.

Qué hace
    Saca negocios (nombre, dirección, coordenadas, teléfonos, webs, emails, redes, confianza) de una
    zona pequeña sin instalar nada: lee el fichero público «places.pmtiles» de Overture pidiendo solo
    los trozos que hacen falta (cabecera, directorios y las teselas de la zona), descomprime y decodifica
    el formato de teselas vectoriales (MVT) a mano. Solo biblioteca estándar. Toda la red pasa por
    comun.http_get con rango, así que cada trozo queda en la caché en disco (30 días) y repetir una
    búsqueda no vuelve a la red.

Uso
    python3 scripts/cz.py categorias --fuente overture dentista
    python3 scripts/cz.py mercado --fuente overture --zona "Zaragoza" --radio 1.5 --cat dentist
    python3 scripts/cz.py buscar  --fuente overture --lat 41.65 --lon -0.88 --radio 2 --cat dentist --cat optometrist
    python3 scripts/cz.py buscar  --fuente overture --bbox 41.64,-0.90,41.66,-0.87 --texto "reformas"
    Opciones propias (también con --extra clave=valor): --max-teselas N (por defecto 60),
    --confianza-min X (0,7), --incluir-cerrados, --version-overture AAAA-MM-DD.N, y por --extra
    pausa=0,15 (segundos entre peticiones al servidor de teselas) y confianza_min=0.5.
    Una tesela mide unos 2 km de lado a la latitud de España: 60 teselas son unos 8 km de radio.
    Si la zona pide más, se leen las 60 más cercanas al centro y se avisa (no se escala a provincias).

Filtros por defecto (ficha de Overture §5.1): confianza >= 0,7, sin «permanently_closed», un único
registro por id (las teselas repiten puntos en los bordes), categoría por taxonomy.primary o por
cualquier nivel de su jerarquía (así «health_care» recoge todo lo sanitario).

Versión de las teselas
    Se descubre sola: lista las versiones publicadas en el bucket público de Overture, prueba la más
    nueva y, si aún no tiene places.pmtiles, la anterior; si el listado falla, mira el catálogo STAC y,
    en último caso, usa la última versión conocida al escribir esto. Se puede forzar con
    --version-overture. OJO (ficha §4.1): el JSON de metadatos del fichero trae una fecha de
    construcción que no coincide con la de la ruta; no se usa para nada.

Qué entrega (registro crudo, contratos §3)
    nombre, direccion, cp, municipio, provincia, pais, lat, lon, telefono_1, telefono_2, email, web,
    redes, categoria (taxonomy.primary), fuente=overture, id_fuente, confianza_fuente, licencia,
    atribucion, fecha_dato, metodo=volcado. En extra: tipo_telefono (movil|fijo|...), telefonos,
    emails, webs, jerarquia, marca, estado (operating_status, vacío si no consta), origen (datasets
    de origen: Meta, BrightQuery...), version_teselas. Una «web» que en realidad es Facebook,
    Instagram, Linktree, WhatsApp o Google va a redes, no a web. Los móviles de autónomos son dato
    personal: el motor de canal decide con tipo_telefono y origen (ficha de legal por canal).

Fichas de docs/investigacion de las que sale cada idea
    fuentes-hueco-alternativas-bloqueadas-overture.md: §4.1 (URL, cabecera, capa y campos, método de
    rangos, tamaño), §5.1 (filtros y tope de teselas), §6 trampas 1-3 y 7-12 (duplicados, JSON dentro
    de JSON, tipos del MVT, Hilbert, estado vacío, webs que son redes, teléfonos, atribución),
    apéndice A (lector pmt.py y decodificador MVT, reutilizados) y apéndice D (qué construir).
    fuentes-legal-por-canal.md (a través de la ficha anterior): marcar tipo de teléfono y origen.
"""
import gzip
import json
import math
import pathlib
import re
import struct
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import comun  # noqa: E402

META = {
    "id": "overture", "nombre": "Overture Maps Places (teselas PMTiles)", "familia": "mapas",
    "paises": ["*"],
    "da": ["nombre", "direccion", "lat", "lon", "telefono", "web", "email", "redes", "categoria"],
    "coste": "gratis", "requiere": [], "por_defecto": True,
    "licencia": "CDLA-Permissive-2.0 / Apache-2.0 (según el dato de origen)",
    "atribucion": "© Overture Maps Foundation; © colaboradores de OpenStreetMap",
    "condiciones": "bucle público de datos abiertos; se piden solo rangos de bytes, con pausa y caché",
    "estado_prueba": "funciona-sin-clave (2026-11-22)",
    "notas": "Primera fuente para teléfono y web: unas 35 veces más con teléfono y web que OSM en "
             "València centro. Sin índice por categoría: se filtra en cliente. Zonas pequeñas, no países.",
}

URL_BUCKET = "https://overturemaps-us-west-2.s3.us-west-2.amazonaws.com/"
URL_TESELAS = "https://tiles.overturemaps.org/%s/places.pmtiles"
URL_STAC = "https://stac.overturemaps.org/catalog.json"
VERSION_RESPALDO = "2026-11-18.0"
ZOOM = 14
MAX_TESELAS = 60
PAUSA = 0.15
CONFIANZA_MIN = 0.7
CACHE_DIAS = 30
LIMITE_DEFECTO = 500

ULTIMO_INFORME = {}   # lo último que hizo buscar(): versión, teselas pedidas, recorte... (para quien quiera mirarlo)


# ---------------------------------------------------------------------------
# Lector PMTiles v3 (apéndice A de la ficha, sobre comun.http_get)
# ---------------------------------------------------------------------------

def _varint(b, i):
    r = 0
    s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        s += 7
        if c < 128:
            return r, i


def _descomprimir(b, tipo):
    """tipo PMTiles: 1 sin comprimir, 2 gzip. Otros (brotli, zstd) no están en la biblioteca estándar."""
    if tipo in (0, 1):
        return b
    if tipo == 2:
        return gzip.decompress(b)
    raise ValueError("compresión %s de PMTiles no soportada con la biblioteca estándar" % tipo)


def leer_directorio(b):
    """Directorio PMTiles ya descomprimido -> lista de (id_tesela, longitud_de_serie, offset, longitud)."""
    i = 0
    n, i = _varint(b, i)
    ids = []
    ultimo = 0
    for _ in range(n):
        d, i = _varint(b, i)
        ultimo += d
        ids.append(ultimo)
    series = []
    for _ in range(n):
        v, i = _varint(b, i)
        series.append(v)
    largos = []
    for _ in range(n):
        v, i = _varint(b, i)
        largos.append(v)
    offs = []
    for k in range(n):
        v, i = _varint(b, i)
        if v == 0 and k > 0:
            offs.append(offs[k - 1] + largos[k - 1])
        else:
            offs.append(v - 1)
    return list(zip(ids, series, offs, largos))


def zxy_a_id(z, x, y):
    """Id de tesela de PMTiles: curva de Hilbert más el número de teselas de los zooms anteriores
    (trampa 4 de la ficha: un fallo aquí devuelve teselas vacías sin error)."""
    acc = sum(1 << (2 * t) for t in range(z))
    n = 1 << z
    d = 0
    s = n // 2
    while s > 0:
        rx = 1 if (x & s) > 0 else 0
        ry = 1 if (y & s) > 0 else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x = n - 1 - x
                y = n - 1 - y
            x, y = y, x
        s //= 2
    return acc + d


def buscar_entrada(entradas, tid):
    """(entrada, es_hoja) para una tesela en un directorio, o (None, False)."""
    lo, hi = 0, len(entradas) - 1
    while lo <= hi:
        m = (lo + hi) // 2
        if entradas[m][0] <= tid:
            lo = m + 1
        else:
            hi = m - 1
    if hi >= 0:
        e = entradas[hi]
        if e[1] == 0:
            return e, True
        if tid - e[0] < e[1]:
            return e, False
    return None, False


class Lector:
    """Lee un fichero PMTiles remoto por rangos. Nunca lanza: en fallo, tesela() devuelve None y
    self.error dice por qué (self.muro si el servidor pidió parar). Directorios en memoria y, además,
    todo trozo queda en la caché en disco de comun."""

    def __init__(self, url, pausa=PAUSA, cache_dias=CACHE_DIAS):
        self.url = url
        self.pausa = pausa
        self.cache_dias = cache_dias
        self.h = None
        self.error = None
        self.muro = False
        self.peticiones = 0
        self.de_cache = 0
        self._dirs = {}

    def _rango(self, ini, n):
        r = comun.http_get(self.url, rango=(ini, ini + n - 1), binario=True, robots=False,
                           cache_dias=self.cache_dias, pausa=self.pausa, max_bytes=n + 1, timeout=40)
        self.peticiones += 1
        if r.de_cache:
            self.de_cache += 1
        if not r.ok:
            self.error = r.error or "fallo de red"
            self.muro = self.muro or r.muro
            return None
        if len(r.datos) != n:
            self.error = ("el servidor no respetó el rango pedido (llegaron %d bytes y se esperaban %d)"
                          % (len(r.datos), n))
            return None
        return r.datos

    def cabecera(self):
        if self.h is not None:
            return self.h
        b = self._rango(0, 127)
        if b is None:
            return None
        if b[:7] != b"PMTiles" or b[7] != 3:
            self.error = "el fichero no es PMTiles v3"
            return None
        f = struct.unpack("<8Q", b[8:72])
        self.h = dict(root=(f[0], f[1]), meta=(f[2], f[3]), leaf=(f[4], f[5]), data=(f[6], f[7]),
                      ic=b[97], tc=b[98], tt=b[99], minz=b[100], maxz=b[101],
                      tiles=struct.unpack("<Q", b[80:88])[0])
        return self.h

    def _directorio(self, off, ln):
        clave = (off, ln)
        if clave not in self._dirs:
            b = self._rango(off, ln)
            if b is None:
                return None
            try:
                self._dirs[clave] = leer_directorio(_descomprimir(b, self.h["ic"]))
            except (ValueError, IndexError, OSError, EOFError) as e:
                self.error = "directorio PMTiles ilegible: %s" % e
                return None
        return self._dirs[clave]

    def tesela(self, z, x, y):
        """Bytes MVT (ya descomprimidos) de la tesela, o None si no existe o falló (mira self.error)."""
        self.error = None
        h = self.cabecera()
        if h is None:
            return None
        tid = zxy_a_id(z, x, y)
        off, ln = h["root"]
        for _ in range(4):
            ents = self._directorio(off, ln)
            if ents is None:
                return None
            e, hoja = buscar_entrada(ents, tid)
            if e is None:
                return None
            if hoja:
                off, ln = h["leaf"][0] + e[2], e[3]
                continue
            b = self._rango(h["data"][0] + e[2], e[3])
            if b is None:
                return None
            try:
                return _descomprimir(b, h["tc"])
            except (ValueError, OSError, EOFError) as ex:
                self.error = "tesela ilegible: %s" % ex
                return None
        self.error = "directorios PMTiles demasiado anidados"
        return None


# ---------------------------------------------------------------------------
# Decodificador de teselas vectoriales (MVT, protobuf a mano)
# ---------------------------------------------------------------------------

def _pb(b):
    i = 0
    out = []
    while i < len(b):
        k, i = _varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = _varint(b, i)
        elif w == 2:
            ln, i = _varint(b, i)
            v = b[i:i + ln]
            i += ln
        elif w == 1:
            v = b[i:i + 8]
            i += 8
        elif w == 5:
            v = b[i:i + 4]
            i += 4
        else:
            raise ValueError("tipo de campo protobuf %d no soportado" % w)
        out.append((f, v))
    return out


def _zz(n):
    return (n >> 1) ^ -(n & 1)


def decodificar_mvt(b):
    """MVT -> {capa: (extension, [(propiedades, (px, py) | None)])}. Tipos de valor: string, float,
    double, int, uint, sint, bool (trampa 3)."""
    res = {}
    for f, v in _pb(b):
        if f != 3:
            continue
        nombre = None
        claves, valores, feats, ext = [], [], [], 4096
        for ff, vv in _pb(v):
            if ff == 1:
                nombre = vv.decode("utf-8", "replace")
            elif ff == 3:
                claves.append(vv.decode("utf-8", "replace"))
            elif ff == 4:
                val = None
                for f2, v2 in _pb(vv):
                    if f2 == 1:
                        val = v2.decode("utf-8", "replace")
                    elif f2 == 2:
                        val = struct.unpack("<f", v2)[0]
                    elif f2 == 3:
                        val = struct.unpack("<d", v2)[0]
                    elif f2 in (4, 5):
                        val = v2
                    elif f2 == 6:
                        val = _zz(v2)
                    elif f2 == 7:
                        val = bool(v2)
                valores.append(val)
            elif ff == 5:
                ext = vv
            elif ff == 2:
                feats.append(vv)
        lista = []
        for fb in feats:
            tags, geom, gt = [], None, None
            for f3, v3 in _pb(fb):
                if f3 == 2:
                    j = 0
                    while j < len(v3):
                        t, j = _varint(v3, j)
                        tags.append(t)
                elif f3 == 3:
                    gt = v3
                elif f3 == 4:
                    geom = v3
            props = {}
            for k in range(0, len(tags) - 1, 2):
                if tags[k] < len(claves) and tags[k + 1] < len(valores):
                    props[claves[tags[k]]] = valores[tags[k + 1]]
            xy = None
            if gt == 1 and geom:
                j = 0
                _cmd, j = _varint(geom, j)
                x, j = _varint(geom, j)
                y, j = _varint(geom, j)
                xy = (_zz(x), _zz(y))
            lista.append((props, xy))
        res[nombre] = (ext, lista)
    return res


def tesela_a_ll(z, x, y, px, py, ext):
    n = 2 ** z
    lon = (x + px / ext) / n * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + py / ext) / n))))
    return lat, lon


def ll_a_tesela(lat, lon, z):
    n = 2 ** z
    lat = max(min(lat, 85.0511), -85.0511)
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return min(max(x, 0), n - 1), min(max(y, 0), n - 1)


def _limites_tesela(z, x, y):
    """(sur, oeste, norte, este) de una tesela."""
    n, ext = 2 ** z, 1
    n_lat, o_lon = tesela_a_ll(z, x, y, 0, 0, ext)
    s_lat, e_lon = tesela_a_ll(z, x, y, 1, 1, ext)
    return s_lat, o_lon, n_lat, e_lon


# ---------------------------------------------------------------------------
# Versión vigente
# ---------------------------------------------------------------------------

def _clave_version(v):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:\.(\d+))?$", v)
    return tuple(int(g or 0) for g in m.groups()) if m else (0,)


def versiones_publicadas():
    """Versiones del bucket público de Overture, de la más nueva a la más vieja. [] si no se puede."""
    r = comun.http_get(URL_BUCKET, params={"list-type": "2", "prefix": "release/", "delimiter": "/"},
                       robots=False, cache_dias=1, pausa=1.0)
    vs = set(re.findall(r"release/(\d{4}-\d{2}-\d{2}(?:\.\d+)?)/", r.texto)) if r.ok else set()
    if not vs:
        s = comun.http_get(URL_STAC, robots=False, cache_dias=1, pausa=1.0)
        vs = set(re.findall(r"stac\.overturemaps\.org/(\d{4}-\d{2}-\d{2}(?:\.\d+)?)/catalog\.json", s.texto)) \
            if s.ok else set()
    return sorted(vs, key=_clave_version, reverse=True)


def version_vigente(forzada=None, pausa=PAUSA):
    """-> (version, Lector con la cabecera ya leída) o (None, None) si ninguna responde."""
    candidatas = [forzada] if forzada else versiones_publicadas()[:3]
    if not forzada and VERSION_RESPALDO not in candidatas:
        candidatas.append(VERSION_RESPALDO)
    ultimo = None
    for v in candidatas:
        lector = Lector(URL_TESELAS % v, pausa=pausa)
        if lector.cabecera() is not None:
            return v, lector
        ultimo = lector
    return None, ultimo


# ---------------------------------------------------------------------------
# Taxonomía: categorías comunes con etiqueta en español
# ---------------------------------------------------------------------------
# (clave de Overture, etiqueta, grupo, sinónimos). Las claves se comprobaron contra 80.000 lugares reales
# de València (tests/datos/overture/taxonomia_valencia.json; ojo: algunas claves del ejemplo de la ficha,
# como building_contractor, apenas existen: las reales son contractor, building_or_construction_service...). Una clave desconocida igualmente funciona: se
# compara con taxonomy.primary y con la jerarquía.
CATEGORIAS = [
    ('health_care', 'Salud (todo el sector sanitario)', 'Salud', 'sanidad,sanitario'),
    ('dental_clinic', 'Clínicas dentales', 'Salud', 'dentista,dentistas,odontologo,odontologia,clinica dental'),
    ('general_dentistry', 'Odontología general', 'Salud', 'dentista,dentista general'),
    ('cosmetic_dentistry', 'Odontología estética', 'Salud', 'dentista,estetica dental'),
    ('orthodontics', 'Ortodoncia', 'Salud', 'ortodoncista,dentista,brackets'),
    ('doctors_office', 'Consultas médicas', 'Salud', 'medico,doctor,consulta medica'),
    ('hospital', 'Hospitales', 'Salud', 'hospital,urgencias'),
    ('pediatric_clinic', 'Clínicas pediátricas', 'Salud', 'pediatra,pediatria,ninos'),
    ('dermatology', 'Dermatología', 'Salud', 'dermatologo,piel'),
    ('psychology', 'Psicología', 'Salud', 'psicologo,psicologa,terapia,psicoterapia'),
    ('counseling', 'Orientación y terapia', 'Salud', 'terapeuta,counselling,coaching'),
    ('physical_therapy', 'Fisioterapia', 'Salud', 'fisio,fisioterapeuta,rehabilitacion'),
    ('podiatry', 'Podología', 'Salud', 'podologo,pies,quiropodia'),
    ('nutrition_service', 'Nutrición', 'Salud', 'nutricionista,dietista,dietetica'),
    ('massage_therapy', 'Masajes', 'Salud', 'masajista,quiromasaje'),
    ('vision_or_eye_care_clinic', 'Clínicas oftalmológicas', 'Salud', 'oftalmologo,optometrista,ojos'),
    ('eyewear_store', 'Ópticas', 'Salud', 'optica,gafas,lentillas'),
    ('pharmacy', 'Farmacias', 'Salud', 'farmacia,botica,parafarmacia'),
    ('veterinarian', 'Veterinarios', 'Salud', 'veterinario,veterinaria,clinica veterinaria,mascotas'),
    ('public_health_clinic', 'Centros de salud', 'Salud', 'centro de salud,ambulatorio'),
    ('complementary_and_alternative_medicine', 'Medicina alternativa', 'Salud', 'acupuntura,homeopatia,naturopata'),
    ('food_and_drink', 'Comida y bebida (todo)', 'Hostelería', 'hosteleria,restauracion'),
    ('restaurant', 'Restaurantes', 'Hostelería', 'restaurante,comer'),
    ('bar', 'Bares', 'Hostelería', 'bar,cerveceria,copas'),
    ('tapas_bar', 'Bares de tapas', 'Hostelería', 'tapas,tapeo,taberna'),
    ('cafe', 'Cafeterías', 'Hostelería', 'cafeteria,desayunos'),
    ('coffee_shop', 'Cafés de especialidad', 'Hostelería', 'cafe,cafeteria'),
    ('bakery', 'Panaderías', 'Hostelería', 'panaderia,pasteleria,horno,reposteria'),
    ('pub', 'Pubs', 'Hostelería', 'pub,copas'),
    ('fast_food_restaurant', 'Comida rápida', 'Hostelería', 'fast food,comida rapida'),
    ('pizza_restaurant', 'Pizzerías', 'Hostelería', 'pizzeria,pizza'),
    ('caterer', 'Catering', 'Hostelería', 'catering,eventos,banquetes'),
    ('hotel', 'Hoteles', 'Hostelería', 'hotel,alojamiento'),
    ('hostel', 'Hostales y albergues', 'Hostelería', 'hostal,albergue'),
    ('bed_and_breakfast', 'Casas rurales y B&B', 'Hostelería', 'casa rural,bed and breakfast'),
    ('holiday_rental_home', 'Viviendas vacacionales', 'Hostelería', 'apartamento turistico,alquiler vacacional'),
    ('lodging', 'Alojamiento (todo)', 'Hostelería', 'alojamiento,hospedaje'),
    ('shopping', 'Comercio (todo)', 'Comercio', 'tienda,tiendas,comercio'),
    ('clothing_store', 'Tiendas de ropa', 'Comercio', 'ropa,moda,boutique'),
    ('shoe_store', 'Zapaterías', 'Comercio', 'zapateria,calzado'),
    ('jewelry_store', 'Joyerías', 'Comercio', 'joyeria,relojeria'),
    ('grocery_store', 'Alimentación', 'Comercio', 'supermercado,ultramarinos,colmado,tienda de barrio'),
    ('butcher_shop', 'Carnicerías', 'Comercio', 'carniceria,charcuteria'),
    ('convenience_store', 'Tiendas de conveniencia', 'Comercio', '24 horas,tienda de barrio'),
    ('furniture_store', 'Tiendas de muebles', 'Comercio', 'muebles,mobiliario'),
    ('home_improvement_store', 'Bricolaje y hogar', 'Comercio', 'bricolaje,ferreteria,hogar'),
    ('hardware_store', 'Ferreterías', 'Comercio', 'ferreteria,herramientas'),
    ('flowers_and_gifts_store', 'Floristerías y regalos', 'Comercio', 'floristeria,flores,regalos'),
    ('bookstore', 'Librerías', 'Comercio', 'libreria,libros,papeleria'),
    ('electronics_store', 'Electrónica', 'Comercio', 'electronica,informatica'),
    ('mobile_phone_store', 'Tiendas de móviles', 'Comercio', 'moviles,telefonia'),
    ('sporting_goods_store', 'Deportes (tienda)', 'Comercio', 'deportes,material deportivo'),
    ('bike_store', 'Tiendas de bicicletas', 'Comercio', 'bicicletas,bici'),
    ('beauty_supply_store', 'Perfumerías y cosmética', 'Comercio', 'perfumeria,cosmetica,droguería'),
    ('pet_store', 'Tiendas de mascotas', 'Comercio', 'mascotas,animales'),
    ('toy_store', 'Jugueterías', 'Comercio', 'juguetes,jugueteria'),
    ('home_service', 'Servicios del hogar y oficios (todo)', 'Oficios', 'oficios,reformas,hogar'),
    ('contractor', 'Contratistas', 'Oficios', 'obras,reformas,constructor'),
    ('altering_and_remodeling_contractor', 'Reformas', 'Oficios', 'reformas,obras,reformista'),
    ('building_or_construction_service', 'Construcción', 'Oficios', 'construccion,obra,constructora'),
    ('electrician', 'Electricistas', 'Oficios', 'electricista,electricidad,instalaciones'),
    ('plumbing', 'Fontanería', 'Oficios', 'fontanero,fontaneria,tuberias'),
    ('hvac_service', 'Climatización', 'Oficios', 'aire acondicionado,calefaccion,climatizacion'),
    ('key_and_locksmith', 'Cerrajería', 'Oficios', 'cerrajero,llaves'),
    ('interior_design', 'Interiorismo', 'Oficios', 'interiorista,decoracion,decorador'),
    ('painting', 'Pintura', 'Oficios', 'pintor,pintores'),
    ('carpenter', 'Carpintería', 'Oficios', 'carpintero,madera'),
    ('masonry_contractor', 'Albañilería', 'Oficios', 'albanil,albanileria'),
    ('windows_installation', 'Ventanas y cerramientos', 'Oficios', 'ventanas,aluminio,carpinteria de aluminio'),
    ('cleaning_service', 'Limpieza', 'Oficios', 'limpieza,limpiadora'),
    ('pest_control_service', 'Control de plagas', 'Oficios', 'plagas,desratizacion,fumigacion'),
    ('appliance_repair_service', 'Reparación de electrodomésticos', 'Oficios', 'electrodomesticos,sat'),
    ('solar_installation', 'Instalación solar', 'Oficios', 'placas solares,fotovoltaica'),
    ('mover', 'Mudanzas', 'Oficios', 'mudanza,mudanzas,transporte'),
    ('services_and_business', 'Servicios y empresas (todo)', 'Despachos', 'servicios,empresas'),
    ('attorney_or_law_firm', 'Abogados', 'Despachos', 'abogado,abogados,despacho,bufete'),
    ('legal_service', 'Servicios jurídicos', 'Despachos', 'juridico,asesoria juridica'),
    ('notary_public', 'Notarías', 'Despachos', 'notario,notaria'),
    ('tax_service', 'Asesorías fiscales', 'Despachos', 'gestoria,asesoria,fiscal,impuestos,gestor'),
    ('accountant', 'Contables', 'Despachos', 'contable,contabilidad,asesoria'),
    ('insurance_agency', 'Seguros', 'Despachos', 'seguros,aseguradora,corredor'),
    ('real_estate_agent', 'Inmobiliarias', 'Despachos', 'inmobiliaria,agente inmobiliario,pisos'),
    ('real_estate_service', 'Servicios inmobiliarios', 'Despachos', 'inmobiliaria,pisos'),
    ('property_management', 'Administración de fincas', 'Despachos', 'administrador de fincas,comunidades'),
    ('architect', 'Arquitectos', 'Despachos', 'arquitecto,arquitectura,estudio de arquitectura'),
    ('engineering_service', 'Ingeniería', 'Despachos', 'ingeniero,ingenieria'),
    ('business_consulting', 'Consultoría', 'Despachos', 'consultora,consultor,asesor'),
    ('marketing_agency', 'Agencias de marketing', 'Despachos', 'marketing,agencia'),
    ('advertising_agency', 'Agencias de publicidad', 'Despachos', 'publicidad,agencia'),
    ('web_designer', 'Diseño web', 'Despachos', 'diseno web,paginas web,webs'),
    ('graphic_designer', 'Diseño gráfico', 'Despachos', 'diseno grafico,disenador,branding'),
    ('information_technology_company', 'Empresas de informática', 'Despachos', 'informatica,software,tecnologia'),
    ('it_service_and_computer_repair', 'Servicio informático', 'Despachos', 'reparacion de ordenadores,informatico'),
    ('financial_service', 'Servicios financieros', 'Despachos', 'finanzas,financiero'),
    ('bank', 'Bancos', 'Despachos', 'banco,oficina bancaria'),
    ('photography_service', 'Fotografía', 'Despachos', 'fotografo,fotografia,estudio fotografico'),
    ('printing_service', 'Imprentas y copisterías', 'Despachos', 'imprenta,copisteria,reprografia'),
    ('employment_agency', 'Agencias de empleo', 'Despachos', 'empleo,seleccion,rrhh'),
    ('travel_agent', 'Agencias de viajes', 'Despachos', 'viajes,agencia de viajes'),
    ('beauty_salon', 'Centros de belleza', 'Belleza', 'estetica,esteticista,centro de belleza'),
    ('hair_salon', 'Peluquerías', 'Belleza', 'peluqueria,peluquero,pelo'),
    ('barber', 'Barberías', 'Belleza', 'barbero,barberia'),
    ('nail_salon', 'Uñas', 'Belleza', 'manicura,unas,pedicura'),
    ('spa', 'Spas', 'Belleza', 'spa,balneario,relax'),
    ('tattoo_and_piercing', 'Tatuajes y piercing', 'Belleza', 'tatuador,tatuajes'),
    ('laser_hair_removal', 'Depilación láser', 'Belleza', 'depilacion,laser'),
    ('pet_groomer', 'Peluquería canina', 'Belleza', 'peluqueria canina,mascotas'),
    ('vehicle_service', 'Servicios del vehículo (todo)', 'Motor', 'coche,vehiculo,motor'),
    ('automotive_service', 'Automoción (servicios)', 'Motor', 'automocion,coches'),
    ('automotive_repair', 'Talleres de coches', 'Motor', 'taller,mecanico,mecanica,reparacion de coches'),
    ('auto_body_shop', 'Chapa y pintura', 'Motor', 'carroceria,chapista'),
    ('tire_shop', 'Neumáticos', 'Motor', 'ruedas,neumaticos'),
    ('car_wash', 'Lavado de coches', 'Motor', 'lavadero,autolavado'),
    ('auto_dealer', 'Concesionarios', 'Motor', 'concesionario,venta de coches,compraventa'),
    ('car_rental_service', 'Alquiler de coches', 'Motor', 'rent a car,alquiler de coches'),
    ('motorcycle_dealer', 'Motos', 'Motor', 'moto,motocicletas'),
    ('gas_station', 'Gasolineras', 'Motor', 'gasolinera,estacion de servicio'),
    ('auto_parts_store', 'Recambios', 'Motor', 'recambios,repuestos'),
    ('education', 'Educación (todo)', 'Educación', 'formacion,ensenanza'),
    ('school', 'Colegios y escuelas', 'Educación', 'colegio,escuela'),
    ('preschool', 'Escuelas infantiles', 'Educación', 'guarderia,infantil'),
    ('language_school', 'Academias de idiomas', 'Educación', 'idiomas,ingles,academia'),
    ('driving_school', 'Autoescuelas', 'Educación', 'autoescuela,carnet'),
    ('vocational_and_technical_school', 'Formación profesional', 'Educación', 'fp,academia,formacion'),
    ('tutoring_service', 'Clases particulares', 'Educación', 'academia,refuerzo,profesor particular'),
    ('music_school', 'Escuelas de música', 'Educación', 'musica,conservatorio'),
    ('college_university', 'Universidades', 'Educación', 'universidad,facultad'),
    ('gym', 'Gimnasios', 'Deporte', 'gimnasio,fitness'),
    ('yoga_studio', 'Yoga', 'Deporte', 'yoga'),
    ('pilates_studio', 'Pilates', 'Deporte', 'pilates'),
    ('fitness_trainer', 'Entrenadores personales', 'Deporte', 'entrenador,personal trainer'),
    ('dance_studio', 'Estudios de baile', 'Deporte', 'baile,danza'),
    ('martial_arts_club', 'Artes marciales', 'Deporte', 'karate,judo,boxeo'),
]


def _norm(t):
    return re.sub(r"[^a-z0-9]+", " ", comun.sin_tildes(t or "").lower()).strip()


def categorias(texto):
    """Términos de la taxonomía de Overture que casan con un texto libre ('dentista')."""
    q = _norm(texto)
    if not q:
        return []
    palabras = [p for p in q.split() if len(p) > 2]
    out, vistas = [], set()

    def sin_plural(p):
        return p[:-1] if p.endswith("s") and len(p) > 4 else p

    for clave, etiqueta, grupo, sinonimos in CATEGORIAS:
        campos = [_norm(etiqueta), _norm(clave), _norm(grupo)] + [_norm(s) for s in sinonimos.split(",") if s.strip()]
        casa = any(q in c or (c and c in q) for c in campos)
        if not casa and palabras:
            raiz = [sin_plural(p) for p in palabras]
            casa = all(any(r in c for c in campos) for r in raiz)
        if casa and clave not in vistas:
            vistas.add(clave)
            out.append({"clave": clave, "etiqueta": etiqueta, "n": None})
    if not out and re.match(r"^[a-z][a-z0-9]*(_[a-z0-9]+)+$", str(texto or "").strip()):
        t = str(texto).strip()
        out.append({"clave": t, "etiqueta": "%s (clave de Overture sin etiqueta propia)" % t, "n": None})
    return out


# ---------------------------------------------------------------------------
# Propiedades de un lugar -> registro crudo
# ---------------------------------------------------------------------------

_SOCIALES = {
    "facebook.com": "facebook", "fb.com": "facebook", "fb.me": "facebook", "instagram.com": "instagram",
    "linktr.ee": "linktree", "wa.me": "whatsapp", "whatsapp.com": "whatsapp", "api.whatsapp.com": "whatsapp",
    "google.com": "google", "g.page": "google", "goo.gl": "google", "maps.app.goo.gl": "google",
    "tiktok.com": "tiktok", "twitter.com": "twitter", "x.com": "twitter", "youtube.com": "youtube",
    "youtu.be": "youtube", "linkedin.com": "linkedin", "pinterest.com": "pinterest", "t.me": "telegram",
}


def _lista(p, k):
    """Los campos de lista llegan como texto JSON dentro del MVT (trampa 2)."""
    v = p.get(k)
    if v in (None, ""):
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    try:
        d = json.loads(v)
    except (ValueError, TypeError):
        return []
    return d if isinstance(d, list) else [d]


def _objeto(p, k):
    v = p.get(k)
    if isinstance(v, dict):
        return v
    try:
        d = json.loads(v) if v else {}
    except (ValueError, TypeError):
        d = {}
    return d if isinstance(d, dict) else {}


def _red_de(url):
    dom = comun.norm_dominio(url)
    if not dom:
        return None
    if dom in _SOCIALES:
        return _SOCIALES[dom]
    for base, red in _SOCIALES.items():
        if dom.endswith("." + base):
            return red
    return None


def _confianza(p):
    try:
        return float(p.get("confidence"))
    except (TypeError, ValueError):
        return None


def _categoria(p):
    tax = _objeto(p, "taxonomy")
    primaria = tax.get("primary") or p.get("basic_category") or ""
    jer = [str(x) for x in (tax.get("hierarchy") or []) if x]
    return str(primaria), jer


def _nombre(p):
    n = p.get("@name")
    if n:
        return str(n).strip()
    pr = _objeto(p, "names").get("primary")
    return str(pr or "").strip()


def _fecha_dato(fuentes, version):
    fechas = []
    for s in fuentes:
        if isinstance(s, dict):
            t = str(s.get("update_time") or "")[:10]
            if re.match(r"^\d{4}-\d{2}-\d{2}$", t):
                fechas.append(t)
    if fechas:
        return max(fechas)
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", version or "")
    return m.group(1) if m else ""


def a_registro(p, lat, lon, version):
    """Propiedades de una tesela (ya con los campos de lista como texto) -> registro crudo del §3, o
    None si no tiene nombre o id."""
    nombre = _nombre(p)
    ident = str(p.get("id") or "").strip()
    if not nombre or not ident:
        return None
    primaria, jerarquia = _categoria(p)
    dirs = [d for d in _lista(p, "addresses") if isinstance(d, dict)]
    d0 = dirs[0] if dirs else {}
    tels = [str(t).strip() for t in _lista(p, "phones") if str(t).strip()]
    tipos = {}
    for t in tels:
        info = comun.norm_telefono(t)
        tipos[t] = info["tipo"] if info else "desconocido"
    emails = [str(e).strip() for e in _lista(p, "emails") if str(e).strip()]
    webs, redes = [], {}
    for u in [str(w).strip() for w in _lista(p, "websites") if str(w).strip()]:
        red = _red_de(u)
        if red:
            redes.setdefault(red, u)
        else:
            webs.append(u)
    for u in [str(w).strip() for w in _lista(p, "socials") if str(w).strip()]:
        redes.setdefault(_red_de(u) or "otro", u)
    fuentes = [s for s in _lista(p, "sources") if isinstance(s, dict)]
    origen = sorted({str(s.get("dataset")) for s in fuentes if s.get("dataset")})
    marca = _objeto(p, "brand").get("names", {})
    marca = marca.get("primary") if isinstance(marca, dict) else ""
    campos = dict(
        nombre=nombre, fuente="overture", id_fuente=ident,
        direccion=str(d0.get("freeform") or "").strip(), cp=str(d0.get("postcode") or "").strip(),
        municipio=str(d0.get("locality") or "").strip(), provincia=str(d0.get("region") or "").strip(),
        pais=str(d0.get("country") or "").strip(), lat=round(lat, 6), lon=round(lon, 6),
        categoria=primaria, categoria_fuente=primaria,
        licencia=META["licencia"], atribucion=META["atribucion"],
        fecha_dato=_fecha_dato(fuentes, version), metodo="volcado",
        es_persona_fisica=None, confianza_fuente=_confianza(p),
    )
    if tels:
        campos["telefono_1"] = tels[0]
    if len(tels) > 1:
        campos["telefono_2"] = tels[1]
    if emails:
        campos["email"] = emails[0]
    if webs:
        campos["web"] = webs[0]
    if redes:
        campos["redes"] = redes
    campos["extra"] = {
        "tipo_telefono": tipos.get(tels[0], "") if tels else "",
        "telefonos": [{"telefono": t, "tipo": tipos[t]} for t in tels],
        "emails": emails, "webs": webs, "jerarquia": jerarquia, "marca": marca or "",
        "estado": str(p.get("operating_status") or ""), "origen": origen, "version_teselas": version,
    }
    return comun.registro_crudo(**campos)


# ---------------------------------------------------------------------------
# Zona -> teselas
# ---------------------------------------------------------------------------

def _num(v, defecto):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return defecto


def _opciones(extra):
    e = extra or {}

    def verdad(v):
        return str(v).strip().lower() in ("1", "true", "si", "sí", "yes", "on")

    return {
        "max_teselas": max(1, int(_num(e.get("max_teselas"), MAX_TESELAS))),
        "pausa": max(0.0, _num(e.get("pausa"), PAUSA)),
        "confianza_min": _num(e.get("confianza_min"), CONFIANZA_MIN),
        "incluir_cerrados": verdad(e.get("incluir_cerrados")),
        "version": (str(e.get("version_overture") or e.get("version") or "").strip() or None),
    }


def zona_de(consulta):
    """Consulta -> {"bbox": [s,o,n,e], "centro": (lat, lon), "radio_km": float|None} o None si no hay zona.
    Orden: bbox explícito; lat/lon con radio (2 km si no se dice); zona de comun.resolver_zona."""
    bb = consulta.get("bbox")
    if bb and len(bb) == 4:
        s, o, n, e = [float(x) for x in bb]
        return {"bbox": [s, o, n, e], "centro": ((s + n) / 2, (o + e) / 2), "radio_km": None}
    lat, lon = consulta.get("lat"), consulta.get("lon")
    zona = consulta.get("zona") or {}
    if lat is None and zona.get("lat") is not None and consulta.get("radio_km"):
        lat, lon = zona["lat"], zona["lon"]
    if lat is not None and lon is not None:
        r = _num(consulta.get("radio_km"), 2.0)
        lat, lon = float(lat), float(lon)
        dlat = r / 111.32
        dlon = r / (111.32 * max(math.cos(math.radians(lat)), 0.01))
        return {"bbox": [lat - dlat, lon - dlon, lat + dlat, lon + dlon], "centro": (lat, lon), "radio_km": r}
    if zona.get("bbox") and len(zona["bbox"]) == 4:
        s, o, n, e = [float(x) for x in zona["bbox"]]
        return {"bbox": [s, o, n, e], "centro": (float(zona.get("lat", (s + n) / 2)),
                                                float(zona.get("lon", (o + e) / 2))), "radio_km": None}
    return None


def teselas_de(zona, z=ZOOM):
    """Teselas que tocan la zona, de la más cercana al centro a la más lejana. Con radio, se descartan
    las que quedan fuera del círculo."""
    s, o, n, e = zona["bbox"]
    x0, y1 = ll_a_tesela(s, o, z)
    x1, y0 = ll_a_tesela(n, e, z)
    clat, clon = zona["centro"]
    out = []
    for x in range(min(x0, x1), max(x0, x1) + 1):
        for y in range(min(y0, y1), max(y0, y1) + 1):
            ts, to, tn, te = _limites_tesela(z, x, y)
            plat = min(max(clat, ts), tn)
            plon = min(max(clon, to), te)
            d = comun.haversine_km(clat, clon, plat, plon)
            if zona["radio_km"] is not None and d > zona["radio_km"]:
                continue
            out.append((d, x, y))
    out.sort()
    return [(x, y) for _d, x, y in out]


# ---------------------------------------------------------------------------
# Filtros
# ---------------------------------------------------------------------------

def _claves_categoria(consulta):
    claves = set()
    for c in consulta.get("categorias") or []:
        c = str(c).strip()
        if c:
            claves.add(c)
    nombre = ""
    if not claves and consulta.get("texto"):
        for c in categorias(consulta["texto"]):
            claves.add(c["clave"])
        if not claves:
            nombre = _norm(consulta["texto"])
    return claves, nombre


def pasa_filtros(p, opc, claves, nombre_txt, pais=None):
    """Confianza, estado, categoría y país. Un registro sin confianza no pasa el filtro de confianza."""
    c = _confianza(p)
    if opc["confianza_min"] > 0 and (c is None or c < opc["confianza_min"]):
        return False
    if not opc["incluir_cerrados"] and str(p.get("operating_status") or "") == "permanently_closed":
        return False
    if claves:
        primaria, jer = _categoria(p)
        if primaria not in claves and not claves.intersection(jer):
            return False
    elif nombre_txt and nombre_txt not in _norm(_nombre(p)):
        return False
    if pais:
        dirs = _lista(p, "addresses")
        cp = str(dirs[0].get("country") or "") if dirs and isinstance(dirs[0], dict) else ""
        if cp and cp.upper() != str(pais).upper():
            return False
    return True


# ---------------------------------------------------------------------------
# buscar
# ---------------------------------------------------------------------------

def _decir(msg):
    try:
        sys.stderr.write(msg + "\n")
    except Exception:
        pass


def buscar(consulta):
    """Generador de registros crudos de Overture. Nunca lanza excepción."""
    t0 = time.time()
    n = 0
    ULTIMO_INFORME.clear()
    try:
        for r in _buscar(consulta or {}, ULTIMO_INFORME):
            n += 1
            yield r
    except GeneratorExit:
        _anotar_teselas(n, t0, "cortado por el límite pedido")
        raise
    except Exception as ex:
        _decir("Overture: algo falló y paro aquí (%s)." % ex)
        comun.anotar_intento("buscar", "overture", "error", motivo="fallo inesperado: %s" % ex, n=n,
                             segundos=time.time() - t0)
        return
    _anotar_teselas(n, t0, "")


def _anotar_teselas(n, t0, extra):
    """Detalle de lo que costó en la red (cz ya anota el resultado global de la búsqueda)."""
    i = ULTIMO_INFORME
    if not i.get("version"):
        return                                   # los fallos ya se anotaron donde ocurrieron
    partes = ["versión %s" % i["version"], "%s teselas con datos de %s previstas" % (
        i.get("teselas_leidas", 0), i.get("teselas_previstas", 0)), "%s peticiones (%s de caché)" % (
        i.get("peticiones", 0), i.get("de_cache", 0))]
    if i.get("recortada"):
        partes.append("zona recortada al tope de teselas (%s en la zona)" % i.get("teselas_zona"))
    if extra:
        partes.append(extra)
    comun.anotar_intento("teselas", "overture", "hit" if n else "miss", motivo="; ".join(partes), n=n,
                         segundos=time.time() - t0)


def _buscar(consulta, informe):
    opc = _opciones(consulta.get("extra"))
    zona = zona_de(consulta)
    if zona is None:
        informe["motivo"] = "falta la zona"
        _decir("Overture necesita una zona: --zona, --lat y --lon con --radio, o --bbox. "
               "No leo países ni provincias enteras (son miles de teselas).")
        comun.anotar_intento("buscar", "overture", "no_aplica", motivo="falta la zona")
        return
    claves, nombre_txt = _claves_categoria(consulta)
    limite = int(consulta.get("limite") or LIMITE_DEFECTO)
    teselas = teselas_de(zona)
    total = len(teselas)
    if total > opc["max_teselas"]:
        teselas = teselas[:opc["max_teselas"]]
        informe["recortada"] = True
        _decir("Overture: la zona toca %d teselas y el tope es %d; leo las %d más cercanas al centro. "
               "Para más, sube --max-teselas o reduce la zona." % (total, opc["max_teselas"], opc["max_teselas"]))
    informe.update(teselas_zona=total, teselas_previstas=len(teselas))
    version, lector = version_vigente(opc["version"], opc["pausa"])
    if version is None:
        err = (lector.error if lector else None) or "no responde"
        muro = bool(lector and lector.muro)
        informe["motivo"] = err
        _decir("Overture no responde ahora (%s). No es que no haya negocios: prueba más tarde." % err)
        comun.anotar_intento("buscar", "overture", "muro" if muro else "error", motivo=err)
        return
    informe["version"] = version
    lector.pausa = opc["pausa"]
    vistos = set()
    n = 0
    con_datos = 0
    fallos = 0
    pais = consulta.get("pais")
    z = min(ZOOM, lector.h["maxz"] or ZOOM)
    for (x, y) in teselas:
        b = lector.tesela(z, x, y)
        if b is None:
            if lector.error:
                fallos += 1
                informe["motivo"] = lector.error
                if lector.muro:
                    _decir("Overture pidió parar (%s): lo dejo aquí." % lector.error)
                    break
                if fallos >= 3:
                    _decir("Overture falla una y otra vez (%s): lo dejo aquí." % lector.error)
                    break
            continue
        con_datos += 1
        try:
            capas = decodificar_mvt(b)
        except (ValueError, IndexError, struct.error) as ex:
            fallos += 1
            informe["motivo"] = "tesela %d/%d ilegible: %s" % (x, y, ex)
            continue
        for _ext_nombre, (ext, feats) in capas.items():
            for props, xy in feats:
                ident = props.get("id")
                if not xy or not ident or ident in vistos:
                    continue                      # dedupe por id (trampa 1)
                vistos.add(ident)
                lat, lon = tesela_a_ll(z, x, y, xy[0], xy[1], ext)
                s, o, nn, e = zona["bbox"]
                if not (s <= lat <= nn and o <= lon <= e):
                    continue
                if zona["radio_km"] is not None and \
                        comun.haversine_km(zona["centro"][0], zona["centro"][1], lat, lon) > zona["radio_km"]:
                    continue
                if not pasa_filtros(props, opc, claves, nombre_txt, pais):
                    continue
                r = a_registro(props, lat, lon, version)
                if r is None:
                    continue
                n += 1
                yield r
                if n >= limite:
                    informe.update(teselas_leidas=con_datos, peticiones=lector.peticiones,
                                   de_cache=lector.de_cache)
                    return
    informe.update(teselas_leidas=con_datos, peticiones=lector.peticiones, de_cache=lector.de_cache)


def registrar(sub):
    """Opciones propias en «cz buscar/mercado»: pasan a consulta['extra']."""
    sub.add_argument("--max-teselas", dest="max_teselas", type=int, default=None,
                     help="tope de teselas por ejecución (60; una tesela son ~2 km de lado)")
    sub.add_argument("--confianza-min", dest="confianza_min", type=float, default=None,
                     help="confianza mínima de existencia de Overture (0,7)")
    sub.add_argument("--incluir-cerrados", dest="incluir_cerrados", action="store_const", const=True,
                     default=None, help="no descartar los marcados como cerrados para siempre")
    sub.add_argument("--version-overture", dest="version_overture", default=None, metavar="AAAA-MM-DD.N",
                     help="forzar una versión de las teselas en vez de descubrir la última")
