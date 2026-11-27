#!/usr/bin/env python3
"""cazaleads · motor de resolucion de entidades (solo libreria estandar de Python 3.9+).

Piezas: normalizacion -> bloqueo -> similitud -> decision -> clustering con restricciones
        -> supervivencia por campo -> confianza por dato y por ficha -> ids estables entre ejecuciones.
Ninguna parte envia nada ni hace red: las verificaciones DNS/HTTP llegan ya hechas en rec['verif'].
"""
import re, math, hashlib, unicodedata, datetime
from difflib import SequenceMatcher
from itertools import combinations

# ------------------------------------------------------------------ 1. NORMALIZACION
def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))

LEGAL_SUFFIX = re.compile(
    r'[\s,]+(sociedad limitada( unipersonal| laboral| profesional| nueva empresa)?|'
    r'sociedad anonima( laboral| unipersonal)?|sociedad civil( profesional)?|comunidad de bienes|'
    r'sociedad cooperativa|s ?\.? ?l ?\.? ?(u|l|p|ne)? ?\.?|s ?\.? ?a ?\.? ?(u|l)? ?\.?|'
    r's ?\.? ?c ?\.? ?p? ?\.?|c ?\.? ?b ?\.?|s ?\.? ?coop ?\.?)\s*\.?$')
ARTICLES = {'de', 'del', 'la', 'las', 'el', 'los', 'y', 'e', 'en', 'a'}
CATEGORY_WORDS = {'bar', 'restaurante', 'cafeteria', 'cafe', 'panaderia', 'horno', 'peluqueria', 'taller', 'talleres',
                  'tienda', 'clinica', 'centro', 'estudio', 'gestoria', 'asesoria', 'farmacia', 'ferreteria',
                  'fontaneria', 'carpinteria', 'electricidad', 'reformas', 'servicios', 'grupo', 'hermanos', 'hnos',
                  'dental', 'mecanicos', 'academia', 'floristeria', 'libreria', 'pasteleria', 'carniceria'}
ABBREV_TOKEN = {'s': 'san', 'sta': 'santa', 'sto': 'santo', 'hnos': 'hermanos', 'dr': 'doctor', 'dra': 'doctora',
                'gral': 'general', 'avda': 'avenida', 'av': 'avenida', 'cl': 'calle', 'c': 'calle', 'pza': 'plaza',
                'pl': 'plaza', 'plza': 'plaza', 'ctra': 'carretera', 'pso': 'paseo', 'pº': 'paseo', 'po': 'paseo',
                'mª': 'maria', 'ma': 'maria', 'urb': 'urbanizacion', 'pol': 'poligono', 'ind': 'industrial'}

def norm_text(s):
    s = strip_accents((s or '').lower().replace('º', 'o').replace('ª', 'a'))
    s = s.replace('&', ' y ')
    return re.sub(r'\s+', ' ', re.sub(r"[^\w\s./]", ' ', s)).strip()

def norm_name(raw):
    """-> (core, distintivo). core: sin forma juridica ni articulos; distintivo: ademas sin palabras de categoria."""
    s = norm_text(raw)
    s = re.sub(r'\.+$', '', s)
    for _ in range(2):                      # 'x s.l.u.' y 'x sociedad limitada.'
        s = LEGAL_SUFFIX.sub('', s)
    s = s.replace('.', '').replace('/', ' ')
    toks = [ABBREV_TOKEN.get(t, t) for t in s.split()]
    toks = [t for t in toks if t not in ARTICLES]
    core = ' '.join(toks)
    dist = ' '.join(t for t in toks if t not in CATEGORY_WORDS) or core
    return core, dist

def norm_phone(raw):
    """-> (e164 | None, tipo) tipo in movil|fijo|centralita|None. Solo Espana (+34)."""
    if not raw:
        return None, None
    d = re.sub(r'\D', '', raw.split('/')[0].split(';')[0])
    if d.startswith('0034'):
        d = d[4:]
    elif d.startswith('34') and len(d) == 11:
        d = d[2:]
    if len(d) != 9 or d[0] not in '6789':
        return None, None
    if d[:3] in ('900', '901', '902', '800', '803', '806', '807', '905') or d[:2] == '80':
        return '+34' + d, 'centralita'      # no sirve de clave: lo comparten cadenas y gestorias
    return '+34' + d, ('movil' if d[0] in '67' else 'fijo')

AGGREGATORS = {'facebook.com', 'instagram.com', 'linktr.ee', 'wixsite.com', 'business.site', 'google.com', 'goo.gl',
               'paginasamarillas.es', 'tripadvisor.es', 'tripadvisor.com', 'youtube.com', 'x.com', 'twitter.com',
               'tiktok.com', 'linkedin.com', 'wa.me', 'milanuncios.com', 'yelp.es', 'infoempresa.com', 'einforma.com',
               'ejemplo-directorio.example', 'sites.google.com', 'blogspot.com', 'wordpress.com', 'webnode.es'}
PLATFORM_SUBDOMAIN = {'wixsite.com', 'business.site', 'blogspot.com', 'wordpress.com', 'webnode.es', 'myshopify.com'}
FREE_MAIL = {'gmail.com', 'hotmail.com', 'hotmail.es', 'outlook.com', 'outlook.es', 'yahoo.es', 'yahoo.com', 'icloud.com',
             'telefonica.net', 'movistar.es', 'live.com', 'protonmail.com', 'terra.es'}
TWO_LEVEL = {'com.es', 'org.es', 'nom.es', 'gob.es', 'edu.es'}

def norm_domain(raw):
    """-> (clave, es_agregador). Quita esquema, www, puerto, ruta y utm. Redes: dominio+primer segmento."""
    if not raw:
        return None, False
    u = raw.strip().lower()
    u = re.sub(r'^[a-z]+://', '', u)
    u = u.split('?')[0].split('#')[0]
    host, _, path = u.partition('/')
    host = re.sub(r':\d+$', '', host).replace('www.', '', 1) if host.startswith('www.') else re.sub(r':\d+$', '', host)
    parts = host.split('.')
    last2 = '.'.join(parts[-2:])
    reg = '.'.join(parts[-3:]) if last2 in TWO_LEVEL and len(parts) >= 3 else last2
    if reg in PLATFORM_SUBDOMAIN:            # el subdominio ES la identidad: barlola.wixsite.com != barluna.wixsite.com
        return host, False
    if reg in AGGREGATORS:
        seg = path.strip('/').split('/')[0]
        return (reg + '/' + seg if seg else None), True
    return reg, False

def mx_ok(doh_json):
    """Respuesta de DNS-over-HTTPS (dns.google/resolve?type=MX) -> True/False. MX nulo '0 .' = el dominio NO recibe correo."""
    ans = [a['data'] for a in (doh_json or {}).get('Answer', []) if a.get('type') == 15]
    return any(not d.strip().endswith(' .') and d.split()[-1] != '.' for d in ans)

def norm_email_domain(email):
    if not email or '@' not in email:
        return None
    return email.rsplit('@', 1)[1].strip().lower()

def cif_valid(raw):
    """Valida CIF (personas juridicas), NIF y NIE. -> (valido, tipo)."""
    if not raw:
        return False, None
    c = re.sub(r'[\s.-]', '', raw.upper())
    if re.fullmatch(r'[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]', c):
        digs = [int(x) for x in c[1:8]]
        odd = sum(sum(divmod(2 * d, 10)) for d in digs[0::2])      # posiciones 1,3,5,7
        even = sum(digs[1::2])
        k = (10 - (odd + even) % 10) % 10
        letter = 'JABCDEFGHI'[k]
        if c[0] in 'PQRSNW':
            ok = c[8] == letter
        elif c[0] in 'ABEH':
            ok = c[8] == str(k)
        else:
            ok = c[8] in (str(k), letter)
        return ok, 'CIF'
    m = re.fullmatch(r'([XYZ]?)(\d{7,8})([A-Z])', c)
    if m:
        pre, num, l = m.groups()
        n = int(({'X': '0', 'Y': '1', 'Z': '2'}.get(pre, '')) + num)
        return 'TRWAGMYFPDXBNJZSQVHLCKE'[n % 23] == l, ('NIE' if pre else 'NIF')
    return False, None

STREET_TYPES = {'calle', 'avenida', 'plaza', 'carretera', 'paseo', 'camino', 'ronda', 'travesia', 'urbanizacion',
                'poligono', 'callejon', 'glorieta', 'bulevar'}

def norm_address(raw):
    """-> (tipo, nombre_calle, numero). Tolera 'C/', 'Avda.', 'n.o', 's/n', coma y piso."""
    if not raw:
        return None, None, None
    s = norm_text(raw)
    s = re.sub(r'\bc ?/', 'calle ', s)
    s = re.sub(r'\bs ?/ ?n\b', ' sn ', s)
    s = re.sub(r'\b(numero|num|nro|no)\b\.?', ' ', s)
    s = s.replace('/', ' ').replace('.', ' ')
    toks = [ABBREV_TOKEN.get(t, t) for t in s.split()]
    num = None
    for i, t in enumerate(toks):
        if re.fullmatch(r'\d+[a-z]?|sn', t) and i > 0:
            num = t
            toks = toks[:i]
            break
    tipo = toks[0] if toks and toks[0] in STREET_TYPES else None
    if tipo:
        toks = toks[1:]
    toks = [t for t in toks if t not in ARTICLES]
    return tipo, ' '.join(toks), num

_B32 = '0123456789bcdefghjkmnpqrstuvwxyz'
def geohash(lat, lon, prec=7):
    la, lo, bits, ch, even, out = [-90.0, 90.0], [-180.0, 180.0], 0, 0, True, []
    while len(out) < prec:
        rng, v = (lo, lon) if even else (la, lat)
        mid = (rng[0] + rng[1]) / 2
        if v >= mid:
            ch = ch * 2 + 1; rng[0] = mid
        else:
            ch = ch * 2; rng[1] = mid
        even = not even; bits += 1
        if bits == 5:
            out.append(_B32[ch]); bits = ch = 0
    return ''.join(out)

def geohash_cell(prec=7):
    # tamano de celda en grados: 5*prec bits repartidos entre lon (ceil) y lat (floor)
    b = 5 * prec
    return 180.0 / 2 ** (b // 2), 360.0 / 2 ** ((b + 1) // 2)

def geohash_with_neighbors(lat, lon, prec=7):
    dla, dlo = geohash_cell(prec)
    return {geohash(lat + i * dla, lon + j * dlo, prec) for i in (-1, 0, 1) for j in (-1, 0, 1)}

def haversine_m(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))

def normalize(rec):
    """Anade rec['n'] con todo lo normalizado; no toca los valores originales (procedencia intacta)."""
    n = {}
    n['core'], n['dist'] = norm_name(rec.get('name'))
    n['tel'], n['tel_tipo'] = norm_phone(rec.get('phone'))
    n['dom'], n['dom_agreg'] = norm_domain(rec.get('web'))
    n['mail_dom'] = norm_email_domain(rec.get('email'))
    if not n['dom'] and n['mail_dom'] and n['mail_dom'] not in FREE_MAIL:
        n['dom'], n['dom_agreg'] = n['mail_dom'], False      # el dominio del correo propio vale como dominio
    n['cat'] = rec.get('cat')
    ok, _ = cif_valid(rec.get('cif'))
    n['cif'] = re.sub(r'[\s.-]', '', rec['cif'].upper()) if ok else None
    n['cif_invalido'] = bool(rec.get('cif')) and not ok
    n['tipo'], n['calle'], n['num'] = norm_address(rec.get('address'))
    n['cp'] = rec.get('cp')
    n['pos'] = (rec['lat'], rec['lon']) if rec.get('lat') is not None else None
    n['geo7'] = geohash(rec['lat'], rec['lon'], 7) if n['pos'] else None
    rec['n'] = n
    return rec

# ------------------------------------------------------------------ 2. SIMILITUD
def jaro(a, b):
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    w = max(max(len(a), len(b)) // 2 - 1, 0)
    ma, mb = [False] * len(a), [False] * len(b)
    m = 0
    for i, ca in enumerate(a):
        for j in range(max(0, i - w), min(len(b), i + w + 1)):
            if not mb[j] and b[j] == ca:
                ma[i] = mb[j] = True; m += 1; break
    if not m:
        return 0.0
    t, k = 0, 0
    for i in range(len(a)):
        if ma[i]:
            while not mb[k]:
                k += 1
            if a[i] != b[k]:
                t += 1
            k += 1
    return (m / len(a) + m / len(b) + (m - t / 2) / m) / 3

def jaro_winkler(a, b, p=0.1):
    j = jaro(a, b)
    if j <= 0.7:
        return j
    l = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        l += 1
    return j + l * p * (1 - j)

def tok_sorted(s):
    return ' '.join(sorted(s.split()))

def str_sim(a, b):
    """Mejor de: Jaro-Winkler, SequenceMatcher, JW con tokens ordenados, solapamiento de tokens."""
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    overlap = len(ta & tb) / min(len(ta), len(tb))          # 'bar pepe' vs 'bar el rincon de pepe'
    contain = 0.9 * overlap if overlap == 1 and min(len(ta), len(tb)) >= 2 else 0.0
    return max(jaro_winkler(a, b), SequenceMatcher(None, a, b).ratio(),
               jaro_winkler(tok_sorted(a), tok_sorted(b)), contain)

def name_sim(na, nb):
    s_core = str_sim(na['core'], nb['core'])
    s_dist = str_sim(na['dist'], nb['dist'])
    if na['dist'] == na['core'] and nb['dist'] == nb['core']:
        return s_core
    return 0.35 * s_core + 0.65 * s_dist        # 'Peluqueria Ana' vs 'Peluqueria Eva' no deben puntuar alto

# ------------------------------------------------------------------ 3. BLOQUEO
def blocking_keys(rec):
    n, ks = rec['n'], set()
    if n['tel'] and n['tel_tipo'] != 'centralita':
        ks.add('tel:' + n['tel'])
    if n['dom'] and not n['dom_agreg']:
        ks.add('dom:' + n['dom'])
    elif n['dom'] and n['dom_agreg']:
        ks.add('soc:' + n['dom'])
    if n['cif']:
        ks.add('cif:' + n['cif'])
    if n['pos']:
        for g in geohash_with_neighbors(*n['pos']):
            ks.add('geo:' + g)
    if n['cp'] and n['dist']:
        ks.add('cpi:%s|%s' % (n['cp'], n['dist'][:1]))
    if n['calle'] and n['num'] and n['cp']:
        ks.add('adr:%s|%s|%s' % (n['cp'], n['calle'][:12], n['num']))
    return ks

def candidate_pairs(recs, max_block=60):
    """Indice invertido por clave; descarta bloques gigantes (cadenas) para no explotar."""
    idx, big = {}, set()
    for i, r in enumerate(recs):
        for k in blocking_keys(r):
            idx.setdefault(k, []).append(i)
    pairs = set()
    for k, ids in idx.items():
        if len(ids) > max_block:
            big.add(k); continue
        for a, b in combinations(ids, 2):
            if recs[a]['source'] == recs[b]['source'] and recs[a].get('src_id') == recs[b].get('src_id') and recs[a].get('src_id'):
                continue
            pairs.add((a, b))
    return pairs, big

# ------------------------------------------------------------------ 4. DECISION
W = dict(cif_eq=12, cif_conf=-12, tel_eq=6, tel_conf=-1.5, dom_eq=5, dom_conf=-1.0, soc_eq=3,
         dist50=3, dist150=2, dist400=0.5, dist1000=-1.0, dist_far=-3.0,
         adr_eq=3, adr_num_conf=-3, adr_street_eq=2, cp_eq=0.5, cp_conf=-1.5)
NAME_TABLE = [(0.95, 4.0), (0.88, 3.0), (0.80, 1.5), (0.65, 0.0), (0.50, -2.0), (0.0, -4.0)]
T_SAME, T_PROB, T_DIST = 9.0, 5.0, 2.0

def score_pair(a, b, w=W):
    """Suma de pesos tipo Fellegi-Sunter fijados a mano. -> (score, razones, flags)."""
    na, nb, s, why, fl = a['n'], b['n'], 0.0, [], set()
    def add(v, t):
        nonlocal s; s += v; why.append('%s%+.1f' % (t, v))
    if na['cif'] and nb['cif']:
        add(w['cif_eq'], 'cif') if na['cif'] == nb['cif'] else add(w['cif_conf'], 'cif!=')
    if na['tel'] and nb['tel'] and 'centralita' not in (na['tel_tipo'], nb['tel_tipo']):
        add(w['tel_eq'], 'tel') if na['tel'] == nb['tel'] else add(w['tel_conf'], 'tel!=')
    if na['dom'] and nb['dom']:
        if na['dom'] == nb['dom']:
            add(w['soc_eq'] if na['dom_agreg'] else w['dom_eq'], 'dom')
        elif not (na['dom_agreg'] or nb['dom_agreg']):
            add(w['dom_conf'], 'dom!=')
    social = 'borme' in (a['source'], b['source'])      # domicilio social != local: solo suma si coincide, nunca resta
    ns = name_sim(na, nb)
    add(next(v for th, v in NAME_TABLE if ns >= th), 'nom%.2f' % ns)
    d = None
    if na['pos'] and nb['pos']:
        d = haversine_m(na['pos'], nb['pos'])
        add(w['dist50'] if d <= 50 else w['dist150'] if d <= 150 else w['dist400'] if d <= 400
            else w['dist1000'] if d <= 1000 else w['dist_far'], 'd%dm' % d)
    if na['calle'] and nb['calle']:
        cs = str_sim(na['calle'], nb['calle'])
        if cs >= 0.85 and na['num'] and nb['num']:
            if na['num'] == nb['num']:
                add(w['adr_eq'], 'dir')
            elif not social:
                add(w['adr_num_conf'], 'dir#!=')
        elif cs >= 0.85:
            add(w['adr_street_eq'] - 1, 'calle')
    if na['cat'] and nb['cat']:
        add(0.5, 'cat') if na['cat'] == nb['cat'] else add(-5.0, 'cat!=')
    if na['cp'] and nb['cp']:
        if na['cp'] == nb['cp']:
            add(w['cp_eq'], 'cp')
        elif not social:
            add(w['cp_conf'], 'cp!=')
    tel_comun = bool(na['tel'] and na['tel'] == nb['tel'] and na['tel_tipo'] != 'centralita')
    if ns >= 0.88 and d is not None and d > 400 and not tel_comun:
        fl.add('posible_hermana')          # misma marca, otro local: cadena o franquicia
    if na['cif'] and na['cif'] == nb['cif'] and not tel_comun:
        otra_calle = not social and na['calle'] and nb['calle'] and str_sim(na['calle'], nb['calle']) < 0.6
        otro_cp = not social and na['cp'] and nb['cp'] and na['cp'] != nb['cp']
        if (d is not None and d > 150 and not social) or otra_calle or otro_cp:
            fl.add('hermana_mismo_cif')      # misma empresa (CIF), otro local: se enlaza como sede, no se fusiona
    return s, why, fl, ns

def decide(score, flags=(), t=(T_SAME, T_PROB, T_DIST)):
    if 'hermana_mismo_cif' in flags:
        return 'distinta'                                    # mismo CIF != mismo local
    if 'posible_hermana' in flags:
        return 'dudosa' if score >= t[0] else 'distinta'     # misma marca lejos y sin telefono comun: sede distinta
    return 'misma' if score >= t[0] else 'probable' if score >= t[1] else 'dudosa' if score > t[2] else 'distinta'

def p_match(score):
    """Logistica a ojo (SIN calibrar): 9 -> 0.85, 5 -> 0.5, 1 -> 0.12. Calibrar con revisiones humanas."""
    return 1 / (1 + math.exp(-(score - 5) / 2.2))

# ------------------------------------------------------------------ 5. CLUSTERING CON RESTRICCIONES
def cluster(recs, pairs, accept=('misma', 'probable')):
    parent = list(range(len(recs)))
    members = {i: {i} for i in range(len(recs))}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    scored = []
    for a, b in pairs:
        sc, why, fl, ns = score_pair(recs[a], recs[b])
        scored.append((sc, a, b, decide(sc, fl), fl, why))
    scored.sort(reverse=True)
    rejected = []
    for sc, a, b, dec, fl, why in scored:
        if dec not in accept:
            continue
        ra, rb = find(a), find(b)
        if ra == rb:
            continue
        # restriccion: ningun par cruzado puede ser claramente distinto (evita encadenamiento A~B, B~C, A!=C)
        bad = None
        for x in members[ra]:
            for y in members[rb]:
                s2, _, f2, _ = score_pair(recs[x], recs[y])
                if decide(s2, f2) == 'distinta' or (recs[x]['n']['cif'] and recs[y]['n']['cif'] and recs[x]['n']['cif'] != recs[y]['n']['cif']):
                    bad = (x, y); break
            if bad: break
        if bad:
            rejected.append((a, b, 'conflicto_en_cluster', bad)); continue
        parent[rb] = ra; members[ra] |= members.pop(rb)
    return [sorted(m) for m in members.values()], scored, rejected

# ------------------------------------------------------------------ 6. SUPERVIVENCIA Y CONFIANZA
SOURCE_FAMILY = {'osm': 'osm', 'maps': 'google', 'google_places': 'google', 'directorio': 'dir', 'paginasamarillas': 'dir',
                 'borme': 'registro', 'web': 'web', 'overture': 'overture', 'foursquare': 'overture'}
PRIOR = {  # fiabilidad base del (campo, fuente): 0 = no vale para ese campo
    'telefono':  {'web': .85, 'maps': .80, 'google_places': .80, 'osm': .65, 'directorio': .55, 'overture': .55, 'borme': 0},
    'web':       {'web': .90, 'maps': .80, 'google_places': .80, 'osm': .65, 'directorio': .55, 'overture': .55, 'borme': 0},
    'email':     {'web': .85, 'directorio': .45, 'osm': .60, 'maps': .60, 'borme': 0},
    'direccion': {'maps': .85, 'google_places': .85, 'web': .80, 'osm': .75, 'directorio': .60, 'overture': .60, 'borme': 0},
    'nombre':    {'maps': .85, 'google_places': .85, 'web': .80, 'osm': .75, 'directorio': .60, 'overture': .60, 'borme': .50},
    'razon_social': {'borme': .95, 'web': .70, 'directorio': .50},
    'cif':       {'borme': .95, 'web': .80, 'directorio': .50},
    'decisor':   {'borme': .75, 'web': .70, 'directorio': .40},
}
HALF_LIFE_DAYS = {'telefono': 540, 'web': 720, 'email': 365, 'direccion': 1500, 'nombre': 1500, 'razon_social': 3000,
                  'cif': 9999, 'decisor': 365}
METHOD = {'api': 1.0, 'dump': 0.95, 'scrape_estructurado': 0.9, 'scrape_regex': 0.8, 'llm': 0.7, 'inferido': 0.5, 'manual': 1.0}
FIELD_WEIGHT = {'nombre': .15, 'telefono': .30, 'web': .15, 'direccion': .20, 'email': .10, 'cif': .05, 'decisor': .05}

def age_days(date_s, today):
    if not date_s:
        return 730
    return max((today - datetime.date.fromisoformat(date_s)).days, 0)

def evidence_conf(field, ev, today):
    prior = PRIOR.get(field, {}).get(ev['source'], 0.4)
    decay = max(0.5 ** (age_days(ev.get('fetched'), today) / HALF_LIFE_DAYS[field]), 0.2)
    m = METHOD.get(ev.get('method', 'scrape_estructurado'), 0.8)
    v = ev.get('verif', {})
    vf = 1.0
    if field == 'web':
        vf = 1.1 if v.get('http') == 200 else 0.2 if v.get('http') in (404, 410, 0) or v.get('dns') is False else 1.0
    if field == 'email':
        vf = 1.0 if v.get('mx') else 0.3 if v.get('mx') is False else 0.8
    if field == 'telefono' and v.get('tipo') == 'centralita':
        vf = 0.5
    return min(prior * decay * m * vf, 0.99)

def noisy_or_by_family(items):
    """items: [(familia, conf)]. Dentro de una familia (maps y sus clones) se toma el maximo: no son independientes."""
    best = {}
    for fam, c in items:
        best[fam] = max(best.get(fam, 0), c)
    p = 1.0
    for c in best.values():
        p *= (1 - c)
    return 1 - p, sorted(best)

def field_value_key(field, value):
    if field == 'telefono': return norm_phone(value)[0]
    if field == 'web': return norm_domain(value)[0]
    if field == 'email': return (value or '').lower().strip()
    if field in ('nombre', 'razon_social'): return norm_name(value)[0]
    if field == 'direccion':
        t, c, n = norm_address(value); return '%s|%s' % (c, n)
    if field == 'cif': return re.sub(r'[\s.-]', '', value.upper())
    return norm_text(value)

def collect_evidence(cluster_recs):
    """Convierte registros en evidencias por campo (valor original + fuente + fecha + metodo)."""
    out = {f: [] for f in PRIOR}
    for r in cluster_recs:
        base = dict(source=r['source'], fetched=r.get('fetched'), method=r.get('method', 'scrape_estructurado'),
                    verif=r.get('verif', {}), src_id=r.get('src_id'))
        for f, key in (('telefono', 'phone'), ('web', 'web'), ('email', 'email'), ('direccion', 'address'),
                       ('cif', 'cif'), ('decisor', 'decisor')):
            if r.get(key) and (f != 'cif' or r['n']['cif']):
                out[f].append(dict(base, value=r[key]))
        if r.get('name'):
            out['razon_social' if r['source'] == 'borme' else 'nombre'].append(dict(base, value=r['name']))
            if r['source'] == 'borme':
                out['nombre'].append(dict(base, value=r['name']))
        if r['source'] == 'borme' and r.get('address'):       # domicilio social no es el local
            out['direccion'] = [e for e in out['direccion'] if not (e['source'] == 'borme' and e['value'] == r['address'])]
    return out

def survive(field, evidences, today):
    groups = {}
    for e in evidences:
        k = field_value_key(field, e['value'])
        if k:
            groups.setdefault(k, []).append(e)
    if not groups:
        return None
    if field in ('nombre', 'razon_social', 'direccion'):       # variantes de escritura = misma afirmacion, no conflicto
        keys = sorted(groups, key=lambda k: -len(groups[k]))
        for i, k in enumerate(keys):
            if k in groups:
                for k2 in keys[i + 1:]:
                    if k2 in groups and str_sim(k, k2) >= 0.85:
                        groups[k] += groups.pop(k2)
    scored = []
    for k, evs in groups.items():
        confs = [(SOURCE_FAMILY.get(e['source'], e['source']), evidence_conf(field, e, today)) for e in evs]
        c, fams = noisy_or_by_family(confs)
        newest = max(e.get('fetched') or '0000' for e in evs)
        scored.append((c, newest, k, evs, fams))
    scored.sort(reverse=True)
    c, newest, k, evs, fams = scored[0]
    rival = scored[1][0] if len(scored) > 1 else 0.0
    conf = round(c * (1 - 0.5 * rival), 3)         # valores en conflicto bajan la confianza del ganador
    win = max(evs, key=lambda e: (evidence_conf(field, e, today), e.get('fetched') or ''))
    return dict(valor=win['value'], confianza=conf, fuentes=fams, n_fuentes_independientes=len(fams),
                procedencia=[dict(fuente=e['source'], fecha=e.get('fetched'), metodo=e.get('method'),
                                  verif=e.get('verif') or None) for e in sorted(evs, key=lambda e: e.get('fetched') or '', reverse=True)],
                alternativas=[dict(valor=s[3][0]['value'], confianza=round(s[0], 3), fuentes=s[4]) for s in scored[1:3]])

CLOSED_WORDS = ('CLOSED_PERMANENTLY', 'disused', 'extincion', 'disolucion', 'cese', 'baja')

def existence(cluster_recs, today):
    fams = {SOURCE_FAMILY.get(r['source'], r['source']) for r in cluster_recs}
    p = min(0.60 + 0.10 * len(fams), 0.95)
    closed = [r for r in cluster_recs if any(w in (r.get('status') or '') for w in CLOSED_WORDS)]
    status = 'activa'
    if closed:
        p *= 0.3; status = 'posible_cierre'
    webs = [r for r in cluster_recs if r.get('verif', {}).get('http') in (404, 410, 0) or r.get('verif', {}).get('dns') is False]
    if webs and not closed:
        p *= 0.8
    return round(p, 3), status

def identity_conf(cluster_recs, link_scores):
    """link_scores: {(i,j): score} con indices locales. Cada registro debe estar bien atado a ALGUN otro:
    identidad = min sobre miembros del mejor enlace de cada uno (un registro flojo no hunde al resto si otro lo ata)."""
    n = len(cluster_recs)
    if n == 1:
        return 1.0
    best = [0.0] * n
    for (i, j), sc in link_scores.items():
        best[i] = max(best[i], p_match(sc)); best[j] = max(best[j], p_match(sc))
    return round(min(best), 3)

def merge_cluster(cluster_recs, link_scores, today, ficha_id=None):
    ev = collect_evidence(cluster_recs)
    campos = {}
    for f in ev:
        r = survive(f, ev[f], today)
        if r:
            campos[f] = r
    p_exist, status = existence(cluster_recs, today)
    ident = identity_conf(cluster_recs, link_scores)
    num = sum(FIELD_WEIGHT[f] * campos[f]['confianza'] for f in FIELD_WEIGHT if f in campos)
    den = sum(FIELD_WEIGHT.values())
    contacto = max([campos[f]['confianza'] for f in ('telefono', 'email', 'web') if f in campos] or [0])
    return dict(id=ficha_id, estado=status, campos=campos,
                confianza=dict(existencia=p_exist, identidad=ident, contacto=round(contacto, 3),
                               datos=round(num / den, 3), ficha=round(p_exist * ident * (num / den), 3)),
                registros=[dict(fuente=r['source'], src_id=r.get('src_id')) for r in cluster_recs])

# ------------------------------------------------------------------ 7. IDS ESTABLES ENTRE EJECUCIONES
def strong_keys(recs):
    ks = set()
    for r in recs:
        n = r['n']
        if n['cif'] and n['cp']: ks.add('cif+cp:%s|%s' % (n['cif'], n['cp']))
        if n['tel'] and n['tel_tipo'] != 'centralita': ks.add('tel:' + n['tel'])
        if n['dom'] and not n['dom_agreg']: ks.add('dom:' + n['dom'])
        if n['geo7'] and n['dist']: ks.add('geo+nom:%s|%s' % (n['geo7'], n['dist'][:8]))
        if n['cp'] and n['dist']: ks.add('nom+cp:%s|%s' % (n['dist'], n['cp']))      # clave debil: solo vota si es unica
        if r.get('src_id'): ks.add('src:%s/%s' % (r['source'], r['src_id']))
    return ks

def assign_ids(clusters_recs, registry):
    """registry: {id: set(claves)}. Un cluster hereda el id con mas claves fuertes en comun (history match).
    Claves compartidas por varios ids (dominio de cadena, centralita) son ambiguas: no votan ni se registran.
    Dos clusters de la misma ejecucion nunca comparten id."""
    owner = {}
    for fid, kk in registry.items():
        for k in kk:
            owner.setdefault(k, set()).add(fid)
    out, taken = [], set()
    for recs in clusters_recs:
        ks = strong_keys(recs)
        votes = {}
        for k in ks:
            o = owner.get(k, ())
            if len(o) == 1:
                fid = next(iter(o)); votes[fid] = votes.get(fid, 0) + 1
        cands = sorted((f for f in votes if f not in taken), key=lambda f: (-votes[f], f))
        if cands:
            fid = cands[0]
        else:
            fid = 'cz_' + hashlib.sha1(('|'.join(sorted(ks)) + str(len(registry))).encode()).hexdigest()[:10]
            registry[fid] = set()
        taken.add(fid)
        for k in ks:
            if not owner.get(k) or owner[k] == {fid}:
                registry[fid].add(k); owner.setdefault(k, set()).add(fid)
        out.append(fid)
    return out

# ------------------------------------------------------------------ 8. PIPELINE
def resolve(recs, today=None):
    today = today or datetime.date(2026, 11, 22)
    for r in recs:
        normalize(r)
    pairs, big = candidate_pairs(recs)
    cl, scored, rejected = cluster(recs, pairs)
    link = {(a, b): sc for sc, a, b, dec, fl, why in scored}
    fichas = []
    for members in cl:
        pos = {m: k for k, m in enumerate(members)}
        scs = {(pos[a], pos[b]): link[(a, b)] for a, b in combinations(members, 2) if (a, b) in link}
        fichas.append(merge_cluster([recs[i] for i in members], scs, today))
    dudosas = [(a, b, round(sc, 1), why) for sc, a, b, dec, fl, why in scored if dec == 'dudosa']
    return dict(clusters=cl, fichas=fichas, pairs=pairs, scored=scored, dudosas=dudosas, rejected=rejected, big_blocks=big)
