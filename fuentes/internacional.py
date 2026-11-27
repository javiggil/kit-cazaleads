"""Fuentes internacionales: registros oficiales de fuera de España con API pública y sin clave.

Que hace
    Declara, en un solo fichero (FUENTES = {id: {META, buscar, categorias}}, contratos §5), los
    registros mercantiles abiertos de cinco países y deja declarados cuatro que piden clave:

      brreg_no   Noruega · Brønnøysund Enhetsregisteret. CNAE + municipio, con web, teléfono, móvil
                 y email cuando la empresa los registró. Es la que mejor rinde.
      prh_fi     Finlandia · PRH/YTJ v3. Actividad + ciudad, con web si la registró. Sin teléfono ni email.
      sirene_fr  Francia · recherche-entreprises (SIRENE). NAF + código postal, departamento o radio
                 alrededor de un punto. Entrega establecimientos abiertos con coordenadas. Sin contacto.
      krs_pl     Polonia · KRS (extracto actual). SOLO por número KRS: no hay búsqueda. Da dirección,
                 web, email de notificación y actividad PKD.
      cnpj_br    Brasil · BrasilAPI (espejo minhareceita.org). SOLO por CNPJ: sirve para enriquecer un
                 CNPJ que ya tienes (de Maps, Instagram o la web). No existe búsqueda por actividad.

    Con clave (quedan declaradas con requiere=[variable] y devuelven «sin_clave» si falta):
      companies_house_uk  Reino Unido · Companies House (COMPANIES_HOUSE_API_KEY)
      denue_mx            México · DENUE de INEGI (DENUE_TOKEN)
      cvr_dk              Dinamarca · CVR (CVR_USUARIO y CVR_CLAVE). Declarada; sin conector todavía.
      kvk_nl              Países Bajos · KVK (KVK_API_KEY). Declarada; sin conector todavía.

Uso (desde la CLI de cazaleads)
    python3 scripts/cz.py categorias --fuente brreg_no dentista
    python3 scripts/cz.py buscar --fuente brreg_no --zona "Bergen" --cat 96.21 --limite 100
    python3 scripts/cz.py buscar --fuente prh_fi --municipio Helsinki --cat 9621
    python3 scripts/cz.py buscar --fuente sirene_fr --zona "Bordeaux" --cat 56.10A,56.10C --radio 3
    python3 scripts/cz.py buscar --fuente sirene_fr --cp 33000 --cat 96.02A
    python3 scripts/cz.py buscar --fuente krs_pl --texto 0000019193,0000028860
    python3 scripts/cz.py buscar --fuente cnpj_br --texto 00000000000191,33000167000101
      (KRS y CNPJ: la orden «buscar» exige --texto o --zona; con --texto basta pasar los números.
       Con --extra krs=... o --extra cnpj=... sirve igual, pero hay que dejar también un --texto.)
    Opciones propias (--extra clave=valor):
      incluir_personas=1   también empresarios individuales (NO: ENK; FR: entrepreneur individuel;
                           FI: yksityinen elinkeinonharjoittaja; BR: MEI/empresário individual),
                           siempre marcados es_persona_fisica=true. Por defecto se descartan.
      max_paginas=N        tope de páginas (por defecto 5; NO y FI 100 filas, FR 25 por página)
      kommunenummer=0301   NO: número de municipio en vez de nombre
      departement=33       FR: departamento
      max_estab=10         FR: establecimientos por empresa que se devuelven (1-100)
      krs=...  cnpj=...    PL y BR: lista separada por comas

Reglas de privacidad (fuentes-hueco-registros-europa-latam.md §5.5 y §6 «Datos personales»)
    - La unidad es la empresa. NO se consulta /roller (Noruega), no se guardan los representantes del
      KRS (solo el cargo y cuántos hay), no se guardan los socios (QSA) de Brasil ni los dirigentes
      de Francia. Nada de fechas de nacimiento ni CPF.
    - Empresarios individuales: se descartan por defecto (su nombre ES el de una persona).
    - Francia: se descartan los registros «no diffusibles» y los que se oponen a la difusión comercial.
    - Los códigos de identidad nacional (orgnr, Y-tunnus, SIRET, KRS, CNPJ) van en extra.id_nacional,
      NUNCA en `nif`: el campo `nif` del contrato es el español y fusionar lo valida como tal.
    - Los teléfonos se entregan con prefijo internacional (+47, +55) porque comun.norm_telefono solo
      normaliza fuera de España los que lo traen. No se inventa ningún dato.

Red
    Todo por comun.http_get, sin robots (son APIs oficiales), pausa de 1 s (1,5 s Brasil), caché de
    1 día. Un 429 o un muro se anota y se PARA; no se reintenta ni se disfraza el cliente.

Limites conocidos
    - Los códigos de actividad difieren por país (ver categorias()): NO y FI usan hoy NACE Rev. 2.1
      (SN2025 y TOL 2025, comprobado en vivo el 22-nov-2026); FR sigue en NAF 2008 (rev. 2); UK es SIC 2007.
    - FI filtra por «contiene» el código, no por prefijo: se vuelve a filtrar aquí por prefijo.
    - FR: el filtro por fecha de creación del servidor no funciona; se filtra aquí.
    - Sin comprobar: Companies House y DENUE con clave (no hay clave en esta máquina); CVR y KVK
      no tienen conector.

Ideas de: fuentes-hueco-registros-europa-latam.md (§1 tabla, §2.1 Noruega, §2.2 Finlandia, §2.8
Polonia, §2.9 Brasil, §5 contrato de conector, §6 trampas), fuentes-registros-y-datos-abiertos.md
(§2.11 Companies House, §2.12 SIRENE/recherche-entreprises, §2.17 DENUE, §4 RGPD y personas físicas).
"""
import base64
import datetime
import os
import re
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep + "scripts")
import comun  # noqa: E402

PAUSA = 1.0
PAUSA_BR = 1.5
CACHE_DIAS = 1
PAGINAS_POR_DEFECTO = 5
PAGINAS_MAXIMO = 40

URL_NO = "https://data.brreg.no/enhetsregisteret/api/enheter"
URL_FI = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"
URL_FR = "https://recherche-entreprises.api.gouv.fr"
URL_KRS = "https://api-krs.ms.gov.pl/api/krs/OdpisAktualny/"
URL_BR = ("https://brasilapi.com.br/api/cnpj/v1/", "https://minhareceita.org/")
URL_CH = "https://api.company-information.service.gov.uk/advanced-search/companies"
URL_DENUE = "https://www.inegi.org.mx/app/api/denue/v1/consulta/Buscar/"

# --- tabla de actividades más comunes -----------------------------------------------------------
# (id, etiqueta, palabras que la describen, NO NACE 2.1 prefijo, FI TOL 2025 (4 cifras),
#  FR NAF 2008 (lista), UK SIC 2007 (lista)).  Cada código de NO, FI y FR se comprobó en vivo el
# 22-nov-2026 (devolvió empresas de esa actividad); los de UK salen de memoria: sin comprobar.
CONCEPTOS = [
    ("restaurante", "Restaurantes", "restaurante restaurantes comida cocina restaurant ravintola restauration",
     "56.11", "5611", "56.10A,56.10B,56.10C", "56101,56102"),
    ("bar", "Bares y cafeterías", "bar bares cafeteria cafe pub copas kahvila",
     "56.3", "5630", "56.30Z", "56302,56301"),
    ("hotel", "Hoteles y alojamiento", "hotel hoteles hostal alojamiento hospedaje",
     "55.1", "5510", "55.10Z", "55100"),
    ("peluqueria", "Peluquerías y barberías", "peluqueria peluquerias barberia peluquero salon hair coiffure frisor kampaamo",
     "96.21", "9621", "96.02A", "96020"),
    ("estetica", "Estética y belleza", "estetica belleza spa unas manicura beauty skjonnhet",
     "96.22", "9622", "96.02B", "96020"),
    ("dentista", "Dentistas y clínicas dentales", "dentista dentistas dental clinica dental odontologo dentist tannlege",
     "86.23", "8623", "86.23Z", "86230"),
    ("electricista", "Electricistas e instalaciones eléctricas", "electricista electricidad instalador electrico electrician",
     "43.21", "4321", "43.21A,43.21B", "43210"),
    ("fontanero", "Fontanería, calefacción y climatización", "fontanero fontaneria calefaccion climatizacion aire acondicionado plomero plumber",
     "43.22", "4322", "43.22A,43.22B", "43220"),
    ("pintor", "Pintores", "pintor pintores pintura painter maler",
     "43.34", "4334", "43.34Z", "43341,43342"),
    ("carpintero", "Carpintería (instalación)", "carpintero carpinteria ventanas puertas joinery snekker",
     "43.32", "4332", "43.32A,43.32B", "43320"),
    ("construccion", "Construcción de edificios", "construccion obra constructora edificios construction",
     "", "4120", "41.20A,41.20B", "41201,41202"),
    ("inmobiliaria", "Inmobiliarias", "inmobiliaria inmobiliarias inmuebles real estate agent",
     "68.31", "6831", "68.31Z", "68310"),
    ("abogado", "Abogados y servicios jurídicos", "abogado abogados bufete juridico legal lawyer",
     "69.10", "6910", "69.10Z", "69102,69101"),
    ("contable", "Contabilidad y asesoría fiscal", "contable contabilidad gestoria asesoria fiscal accountant",
     "69.20", "6920", "69.20Z", "69201"),
    ("arquitecto", "Arquitectos", "arquitecto arquitectos arquitectura architect",
     "71.11", "7111", "71.11Z", "71111"),
    ("software", "Programación informática", "software programacion desarrollo web developer",
     "62.10", "6210", "62.01Z", "62012"),
    ("consultoria_it", "Consultoría informática", "consultoria informatica sistemas it tecnologia",
     "62.20", "6220", "62.02A", "62020"),
    ("consultoria", "Consultoría de gestión", "consultoria gestion consultor management consulting",
     "70.2", "7022", "70.22Z", "70229"),
    ("publicidad", "Agencias de publicidad y marketing", "publicidad marketing agencia advertising",
     "73.11", "7311", "73.11Z", "73110"),
    ("gimnasio", "Gimnasios y centros deportivos", "gimnasio gym fitness crossfit entrenamiento treningssenter",
     "93.13", "9313", "93.13Z", "93130"),
    ("limpieza", "Limpieza de edificios", "limpieza limpiezas cleaning rengjoring",
     "81.21", "8121", "81.21Z", "81210"),
    ("ropa", "Tiendas de ropa", "ropa moda boutique clothing tienda de ropa",
     "47.71", "4771", "47.71Z", "47710"),
    ("panaderia", "Panaderías y pastelerías", "panaderia pasteleria pan horno bakery",
     "10.71", "1071", "10.71C,10.71D", "10710"),
    ("floristeria", "Floristerías, jardinería y mascotas", "floristeria flores jardineria florist mascotas",
     "47.76", "4776", "47.76Z", "47760"),
    ("farmacia", "Farmacias", "farmacia farmacias pharmacy apotek",
     "47.73", "4773", "47.73Z", "47730"),
    ("optica", "Ópticas y otro comercio especializado", "optica opticas gafas optician",
     "47.78", "4778", "47.78A", "47782"),
    ("veterinario", "Veterinarios", "veterinario veterinaria clinica veterinaria vet",
     "75.00", "7500", "75.00Z", "75000"),
    ("fotografia", "Fotografía", "fotografo fotografia photographer foto",
     "74.20", "7420", "74.20Z", "74201"),
    ("taxi", "Taxis y VTC", "taxi taxis vtc transporte pasajeros",
     "49.32", "4932", "49.32Z", "49320"),
    ("autoescuela", "Autoescuelas", "autoescuela autoescuelas driving school trafikkskole",
     "85.53", "8553", "85.53Z", "85530"),
    ("supermercado", "Supermercados y alimentación", "supermercado alimentacion tienda de barrio supermarket",
     "47.11", "4711", "47.11B,47.11C,47.11D,47.11F", "47110"),
    ("formacion", "Formación y academias", "formacion academia academias cursos training",
     "85.59", "8559", "85.59A,85.59B", "85590"),
    ("taller", "Talleres de coches", "taller mecanico coches automocion car repair",
     "", "", "45.20A,45.20B", "45200"),
    ("fisioterapia", "Fisioterapia y otras actividades sanitarias", "fisioterapia fisioterapeuta rehabilitacion physio",
     "", "", "86.90E", ""),
]
_COL = {"no": 3, "fi": 4, "fr": 5, "uk": 6}


def _categorias_de(col, nombre_clasif):
    """Función categorias(texto) para una fuente: busca en la tabla por palabras."""
    def categorias(texto):
        q = comun.sin_tildes(str(texto or "")).lower().strip()
        if not q:
            return []
        palabras = [p for p in re.split(r"[^a-z0-9]+", q) if len(p) > 2]
        out = []
        for c in CONCEPTOS:
            codigo = c[_COL[col]]
            if not codigo:
                continue
            claves = set(c[2].split()) | set(re.split(r"[^a-z0-9]+", comun.sin_tildes(c[1]).lower()))
            if q in " ".join(claves) or q == c[0] or any(p in claves or any(p in k or k in p for k in claves if len(k) > 3) for p in palabras):
                out.append({"clave": codigo, "etiqueta": "%s (%s %s)" % (c[1], nombre_clasif, codigo), "n": None})
        return out[:25]
    return categorias


def _etiqueta_codigo(col, codigo):
    for c in CONCEPTOS:
        if codigo and codigo in c[_COL[col]].split(","):
            return c[1]
    return ""


# --- utilidades ---------------------------------------------------------------------------------


def _extra(consulta):
    e = consulta.get("extra")
    return e if isinstance(e, dict) else {}


def _verdadero(v):
    return str(v).strip().lower() in ("1", "true", "si", "sí", "s", "yes", "y", "on")


def _incluir_personas(consulta):
    return _verdadero(_extra(consulta).get("incluir_personas"))


def _entero(v, defecto, minimo=1, maximo=None):
    try:
        n = int(v)
    except (TypeError, ValueError):
        n = defecto
    n = max(minimo, n)
    return min(n, maximo) if maximo else n


def _limite(consulta):
    return _entero(consulta.get("limite"), 500)


def _paginas(consulta):
    return _entero(_extra(consulta).get("max_paginas"), PAGINAS_POR_DEFECTO, 1, PAGINAS_MAXIMO)


def _lista_texto(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        v = ",".join(str(x) for x in v)
    return [p.strip() for p in re.split(r"[,;\s]+", str(v)) if p.strip()]


def _claves(consulta):
    """Claves de categorías pedidas, cada una puede ser una lista separada por comas."""
    cats = consulta.get("categorias") or []
    if isinstance(cats, str):
        cats = [cats]
    out = []
    for c in cats:
        out.extend(_lista_texto(c))
    return list(dict.fromkeys(out))


def _ciudad(consulta):
    for clave in ("municipio",):
        v = consulta.get(clave)
        if v:
            return str(v).strip()
    z = consulta.get("zona")
    if isinstance(z, dict) and z.get("nombre"):
        return str(z["nombre"]).split(",")[0].strip()
    if consulta.get("provincia"):
        return str(consulta["provincia"]).strip()
    return ""


def _pais_pedido(consulta):
    p = consulta.get("pais")
    if not p and isinstance(consulta.get("zona"), dict):
        p = consulta["zona"].get("pais")
    p = str(p or "").strip().upper()
    return p if len(p) == 2 else ""


def _no_es_mi_pais(consulta, fuente, pais):
    """True (y lo anota) si la consulta es de otro país. Sin país en la consulta, sigue."""
    p = _pais_pedido(consulta)
    if p and p != pais:
        comun.anotar_intento("buscar", fuente, "no_aplica", "esta fuente es de %s y la consulta es de %s" % (pais, p))
        return True
    return False


def _fecha_ok(fecha, desde, hasta):
    f = (fecha or "")[:10]
    if not f:
        return True
    if desde and f < desde:
        return False
    if hasta and f > hasta:
        return False
    return True


def _json(url, fuente, params=None, pausa=PAUSA, cache_dias=CACHE_DIAS, cabeceras=None, etiqueta=None):
    """GET de una API. -> (datos, estado) con estado ok | 404 | muro | error. Anota el fallo.
    `etiqueta` sustituye a la URL en el libro de intentos (cuando la URL lleva una clave)."""
    r = comun.http_get(url, params=params, cabeceras=cabeceras, pausa=pausa, cache_dias=cache_dias,
                       robots=False, timeout=30)
    donde = etiqueta or url
    if r.muro:
        comun.anotar_intento("buscar", fuente, "muro", "%s: %s" % (donde, r.error or "HTTP %s" % r.status))
        return None, "muro"
    if r.status == 404:
        return None, "404"
    if not r.ok:
        comun.anotar_intento("buscar", fuente, "error", "%s: %s" % (donde, r.error or "HTTP %s" % r.status))
        return None, "error"
    d = r.json()
    if d is None:
        comun.anotar_intento("buscar", fuente, "error", "%s: la respuesta no es JSON" % donde)
        return None, "error"
    return d, "ok"


def _tel_int(valor, prefijo, largos):
    """Teléfono con prefijo internacional, o '' si no se puede asegurar. Nunca inventa el país:
    solo antepone `prefijo` cuando el país de la fuente es ese y el número tiene un largo nacional."""
    t = str(valor or "").strip()
    if not t:
        return ""
    solo = re.sub(r"\D", "", t)
    if t.startswith("+"):
        return "+" + solo if len(solo) >= 8 else ""
    if t.startswith("00"):
        return "+" + solo[2:] if len(solo) >= 10 else ""
    if len(solo) in largos:
        return "+" + prefijo + solo
    return ""


def _limpio(s):
    return re.sub(r"\s+", " ", str(s or "").replace("\xa0", " ")).strip()


def _crudo(meta, **campos):
    campos.setdefault("licencia", meta["licencia"])
    campos.setdefault("atribucion", meta["atribucion"])
    campos.setdefault("metodo", "api")
    campos.setdefault("fecha_captura", comun.hoy())
    campos["fuente"] = meta["id"]
    for k in [k for k, v in campos.items() if v in (None, "") and k not in ("fuente",)]:
        if k in ("telefono_1", "telefono_2", "email", "web", "direccion", "cp", "municipio", "provincia", "lat", "lon"):
            del campos[k]
    return comun.registro_crudo(**campos)


def _seguro(nombre_fuente, generador):
    """Un generador que nunca lanza hacia fuera."""
    def f(consulta):
        try:
            yield from generador(consulta or {})
        except Exception as e:
            comun.anotar_intento("buscar", nombre_fuente, "error", "%s: %s" % (type(e).__name__, e))
    return f


# ==================================================================================================
# Noruega · Brønnøysund (brreg_no)
# ==================================================================================================

ATRIB_NO = "© Brønnøysundregistrene, Enhetsregisteret (data.brreg.no), licencia NLOD 2.0"
FORMAS_PERSONA_NO = {"ENK"}   # enkeltpersonforetak: empresa de una persona


def _kommune(consulta):
    return _ciudad(consulta).upper()


def parsear_no(e):
    """Una entidad del Enhetsregisteret -> dict plano con lo que usamos. Pura, sin red."""
    dir_ = e.get("forretningsadresse") or {}
    nace = e.get("naeringskode1") or {}
    forma = e.get("organisasjonsform") or {}
    return {
        "orgnr": str(e.get("organisasjonsnummer") or ""), "nombre": _limpio(e.get("navn")),
        "forma": forma.get("kode") or "", "forma_texto": forma.get("beskrivelse") or "",
        "calle": ", ".join(_limpio(x) for x in (dir_.get("adresse") or []) if x),
        "cp": dir_.get("postnummer") or "", "poststed": _limpio(dir_.get("poststed")),
        "kommune": _limpio(dir_.get("kommune")), "kommunenr": dir_.get("kommunenummer") or "",
        "telefono": e.get("telefon") or "", "movil": e.get("mobil") or "",
        "email": (e.get("epostadresse") or "").strip(), "web": (e.get("hjemmeside") or "").strip(),
        "codigo": nace.get("kode") or "", "actividad": nace.get("beskrivelse") or "",
        "empleados": e.get("antallAnsatte"), "alta": e.get("registreringsdatoEnhetsregisteret") or "",
        "fundada": e.get("stiftelsesdato") or "", "quiebra": bool(e.get("konkurs")),
        "liquidacion": bool(e.get("underAvvikling") or e.get("underTvangsavviklingEllerTvangsopplosning")),
    }


def _buscar_no(consulta):
    f = "brreg_no"
    if _no_es_mi_pais(consulta, f, "NO"):
        return
    ex = _extra(consulta)
    claves = _claves(consulta)
    texto = str(consulta.get("texto") or "").strip()
    nombre = ""
    if not claves and texto:
        claves = [c["clave"] for c in _categorias_de("no", "NACE")(texto)]
        if not claves:
            nombre = texto
    kom_nr = str(ex.get("kommunenummer") or "").strip()
    cp = re.sub(r"\D", "", str(consulta.get("cp") or ""))
    ciudad = "" if (kom_nr or cp) else _kommune(consulta)
    if not claves and not nombre:
        comun.anotar_intento("buscar", f, "no_aplica", "falta la actividad: usa --cat con un código NACE "
                             "(«cz categorias --fuente brreg_no texto») o --texto")
        return
    if not (kom_nr or cp or ciudad or nombre):
        comun.anotar_intento("buscar", f, "no_aplica", "falta el sitio: --zona, --municipio, --cp o --extra kommunenummer=0301")
        return
    params = {"konkurs": "false", "underAvvikling": "false"}
    if claves:
        params["naeringskode"] = ",".join(claves)
    if nombre:
        params["navn"] = nombre
    if kom_nr:
        params["kommunenummer"] = kom_nr
    elif cp:
        params["forretningsadresse.postnummer"] = cp
    elif ciudad:
        params["forretningsadresse.kommune"] = ciudad
    if consulta.get("desde"):
        params["fraRegistreringsdatoEnhetsregisteret"] = consulta["desde"]
    if consulta.get("hasta"):
        params["tilRegistreringsdatoEnhetsregisteret"] = consulta["hasta"]
    limite, paginas, personas = _limite(consulta), _paginas(consulta), _incluir_personas(consulta)
    n = descartados = 0
    for pag in range(paginas):
        p = dict(params, size=100, page=pag)
        d, est = _json(URL_NO, f, p)
        if d is None:
            if est == "404":
                comun.anotar_intento("buscar", f, "miss", "sin resultados", n=n)
            return
        entes = ((d.get("_embedded") or {}).get("enheter")) or []
        info = d.get("page") or {}
        if not entes:
            comun.anotar_intento("buscar", f, "miss" if not n else "hit", "sin más resultados (total %s)" % info.get("totalElements", 0), n=n)
            return
        for e in entes:
            x = parsear_no(e)
            if not x["orgnr"] or not x["nombre"] or x["quiebra"] or x["liquidacion"]:
                continue
            persona = x["forma"] in FORMAS_PERSONA_NO
            if persona and not personas:
                descartados += 1
                continue
            reg = _crudo(
                META_NO, nombre=x["nombre"], razon_social=x["nombre"], id_fuente=x["orgnr"],
                url_fuente=URL_NO + "/" + x["orgnr"], direccion=x["calle"], cp=x["cp"],
                municipio=x["poststed"] or x["kommune"], provincia=x["kommune"], pais="NO",
                telefono_1=_tel_int(x["telefono"], "47", (8,)), telefono_2=_tel_int(x["movil"], "47", (8,)),
                email=x["email"].lower(), web=x["web"], categoria=x["actividad"], categoria_fuente=x["codigo"],
                fecha_dato=x["alta"], es_persona_fisica=True if persona else False,
                confianza_fuente=0.9,
                extra={"id_nacional": {"tipo": "organisasjonsnummer", "valor": x["orgnr"]},
                       "forma_juridica": x["forma_texto"] or x["forma"], "empleados": x["empleados"],
                       "fundada": x["fundada"], "kommunenummer": x["kommunenr"],
                       **({"aviso": "empresario individual: contactar solo sobre su actividad profesional"} if persona else {})})
            yield reg
            n += 1
            if n >= limite:
                comun.anotar_intento("buscar", f, "hit", "límite alcanzado (%d descartados por ser personas)" % descartados, n=n)
                return
        total = info.get("totalPages") or 1
        if pag + 1 >= total or (pag + 1) * 100 >= 10000:
            break
    comun.anotar_intento("buscar", f, "hit" if n else "miss",
                         "%d registros, %d empresarios individuales descartados" % (n, descartados), n=n)


# ==================================================================================================
# Finlandia · PRH/YTJ v3 (prh_fi)
# ==================================================================================================

ATRIB_FI = "© Patentti- ja rekisterihallitus (PRH), avoindata.prh.fi, CC BY 4.0"
_RE_PERSONA_FI = re.compile(r"private trader|yksityinen elinkeinonharjoittaja|privat n[aä]rings", re.I)


def _desc(lista, preferido="3"):
    """Descripción en inglés (languageCode 3) o la primera disponible."""
    for d in lista or []:
        if str(d.get("languageCode")) == preferido and d.get("description"):
            return d["description"]
    for d in lista or []:
        if d.get("description"):
            return d["description"]
    return ""


def parsear_fi(c):
    """Una empresa del YTJ v3 -> dict plano. Pura, sin red."""
    bid = (c.get("businessId") or {}).get("value") or ""
    nombres = [n for n in (c.get("names") or []) if not n.get("endDate")]
    prim = [n for n in nombres if str(n.get("type")) == "1"]
    prim.sort(key=lambda n: str(n.get("registrationDate") or ""), reverse=True)
    nombre = _limpio((prim or nombres or [{}])[0].get("name"))
    otras = [_limpio(n.get("name")) for n in nombres if _limpio(n.get("name")) != nombre]
    formas = [f for f in (c.get("companyForms") or []) if not f.get("endDate")] or (c.get("companyForms") or [])
    forma = _desc(formas[-1].get("descriptions")) if formas else ""
    dirs = c.get("addresses") or []
    calle = next((a for a in dirs if a.get("type") == 1), None)
    a = calle or (dirs[0] if dirs else {})
    ciudad = ""
    for po in a.get("postOffices") or []:
        if str(po.get("languageCode")) == "1" and po.get("city"):
            ciudad = po["city"].title()
    if not ciudad and a.get("postOffices"):
        ciudad = (a["postOffices"][0].get("city") or "").title()
    via = " ".join(x for x in (_limpio(a.get("street")), _limpio(a.get("buildingNumber")) + (_limpio(a.get("entrance"))
                   if a.get("entrance") else "")) if x).strip()
    ml = c.get("mainBusinessLine") or {}
    web = (c.get("website") or {}).get("url") or ""
    return {"id": bid, "nombre": nombre, "otras": otras, "forma": forma, "via": via,
            "cp": a.get("postCode") or "", "ciudad": ciudad, "postal": bool(a) and not calle,
            "codigo": str(ml.get("type") or ""), "actividad": _desc(ml.get("descriptions")),
            "web": web.strip(), "estado": str(c.get("tradeRegisterStatus") or ""), "fin": c.get("endDate"),
            "alta": c.get("registrationDate") or (c.get("businessId") or {}).get("registrationDate") or "",
            "modificado": (c.get("lastModified") or "")[:10], "persona": bool(_RE_PERSONA_FI.search(forma))}


def _buscar_fi(consulta):
    f = "prh_fi"
    if _no_es_mi_pais(consulta, f, "FI"):
        return
    texto = str(consulta.get("texto") or "").strip()
    claves = [c for c in _claves(consulta)]
    busquedas = []   # (valor de mainBusinessLine, prefijo para filtrar o None)
    for c in claves:
        busquedas.append((c, c if c.isdigit() else None))
    if not busquedas and texto:
        cs = [c["clave"] for c in _categorias_de("fi", "TOL")(texto)]
        busquedas = [(c, c) for c in cs] or [(texto, None)]
    if not busquedas:
        comun.anotar_intento("buscar", f, "no_aplica", "falta la actividad: usa --cat con un código TOL de 4 cifras "
                             "(«cz categorias --fuente prh_fi texto») o --texto")
        return
    ciudad, cp = _ciudad(consulta), re.sub(r"\D", "", str(consulta.get("cp") or ""))
    base = {}
    if cp:
        base["postCode"] = cp
    elif ciudad:
        base["location"] = ciudad
    if consulta.get("desde"):
        base["registrationDateStart"] = consulta["desde"]
    if consulta.get("hasta"):
        base["registrationDateEnd"] = consulta["hasta"]
    limite, paginas, personas = _limite(consulta), _paginas(consulta), _incluir_personas(consulta)
    visto, n, cerradas, descartados = set(), 0, 0, 0
    for valor, prefijo in busquedas:
        for pag in range(1, paginas + 1):
            d, est = _json(URL_FI, f, dict(base, mainBusinessLine=valor, page=pag))
            if d is None:
                if est == "404":
                    continue
                return
            cs = d.get("companies") or []
            total = int(d.get("totalResults") or 0)
            if not cs:
                break
            for c in cs:
                x = parsear_fi(c)
                if not x["id"] or not x["nombre"] or x["id"] in visto:
                    continue
                if x["estado"] != "1" or x["fin"]:
                    cerradas += 1
                    continue
                if prefijo and not x["codigo"].startswith(prefijo):
                    continue
                if not _fecha_ok(x["alta"], consulta.get("desde"), consulta.get("hasta")):
                    continue
                if x["persona"] and not personas:
                    descartados += 1
                    continue
                visto.add(x["id"])
                yield _crudo(
                    META_FI, nombre=x["nombre"], razon_social=x["nombre"], id_fuente=x["id"],
                    url_fuente=URL_FI + "?businessId=" + x["id"], direccion=x["via"], cp=x["cp"],
                    municipio=x["ciudad"], pais="FI", web=x["web"], categoria=x["actividad"],
                    categoria_fuente=x["codigo"], fecha_dato=x["modificado"] or x["alta"],
                    es_persona_fisica=True if x["persona"] else False, confianza_fuente=0.85,
                    extra={"id_nacional": {"tipo": "Y-tunnus", "valor": x["id"]}, "forma_juridica": x["forma"],
                           "otros_nombres": x["otras"][:5], "fecha_alta": x["alta"],
                           **({"direccion_tipo": "postal"} if x["postal"] else {}),
                           **({"aviso": "empresario individual: contactar solo sobre su actividad profesional"} if x["persona"] else {})})
                n += 1
                if n >= _limite(consulta):
                    comun.anotar_intento("buscar", f, "hit", "límite alcanzado", n=n)
                    return
            if pag * 100 >= total:   # una página fuera de rango devuelve la primera: no pasarse
                break
    comun.anotar_intento("buscar", f, "hit" if n else "miss",
                         "%d registros, %d cerradas o no registradas, %d empresarios individuales descartados" % (n, cerradas, descartados), n=n)


# ==================================================================================================
# Francia · recherche-entreprises / SIRENE (sirene_fr)
# ==================================================================================================

ATRIB_FR = "Base SIRENE de l'INSEE vía recherche-entreprises.api.gouv.fr (Licence Ouverte Etalab 2.0)"
_RE_NAF = re.compile(r"^\d{2}\.\d{2}[A-Z]$")


def _direccion_fr(est):
    adr = _limpio(est.get("adresse"))
    cp, com = est.get("code_postal") or "", _limpio(est.get("libelle_commune"))
    if adr and cp and com:
        fin = ("%s %s" % (cp, com)).upper()
        if adr.upper().endswith(fin):
            adr = adr[: len(adr) - len(fin)].strip(" ,")
    return adr


def _flt(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def parsear_fr(r, solo_abiertos=True, max_estab=10):
    """Un resultado de recherche-entreprises -> lista de dicts (uno por establecimiento).
    Descarta no diffusibles y opuestos a la difusión comercial. Pura, sin red.
    Devuelve (establecimientos, motivo_descarte)."""
    if str(r.get("statut_diffusion") or "O").upper() != "O":
        return [], "no_diffusible"
    if r.get("opposition_diffusion_commerciale"):
        return [], "oposicion"
    comp = r.get("complements") or {}
    persona = bool(comp.get("est_entrepreneur_individuel")) or str(r.get("nature_juridique") or "") == "1000"
    ests = r.get("matching_etablissements") or ([r["siege"]] if r.get("siege") else [])
    out = []
    for est in ests[:max_estab]:
        if solo_abiertos and str(est.get("etat_administratif") or "A") != "A":
            continue
        if not est.get("siret"):
            continue
        ens = [e for e in (est.get("liste_enseignes") or []) if e]
        nom = _limpio(ens[0] if ens else (est.get("nom_commercial") or r.get("nom_complet") or r.get("nom_raison_sociale")))
        out.append({
            "siret": est["siret"], "siren": r.get("siren") or "", "nombre": nom,
            "razon": _limpio(r.get("nom_raison_sociale") or r.get("nom_complet")),
            "direccion": _direccion_fr(est), "cp": est.get("code_postal") or "",
            "municipio": _limpio(est.get("libelle_commune")).title(), "lat": _flt(est.get("latitude")),
            "lon": _flt(est.get("longitude")), "naf": est.get("activite_principale") or "",
            "naf25": est.get("activite_principale_naf25") or r.get("activite_principale_naf25") or "",
            "alta": est.get("date_creation") or r.get("date_creation") or "",
            "modificado": (r.get("date_mise_a_jour_insee") or "")[:10], "persona": persona,
            "enseignes": ens[:3], "sede": bool(est.get("est_siege")), "n_estab": r.get("nombre_etablissements"),
            "tamano": est.get("tranche_effectif_salarie") or r.get("tranche_effectif_salarie") or "",
            "categoria": r.get("categorie_entreprise") or "", "juridica": r.get("nature_juridique") or ""})
    return out, ""


def _buscar_fr(consulta):
    f = "sirene_fr"
    if _no_es_mi_pais(consulta, f, "FR"):
        return
    ex = _extra(consulta)
    codigos = [c.upper() for c in _claves(consulta)]
    texto = str(consulta.get("texto") or "").strip()
    q = ""
    if not codigos and texto:
        codigos = [c for cl in (c["clave"] for c in _categorias_de("fr", "NAF")(texto)) for c in cl.split(",")]
        if not codigos:
            q = texto
    malos = [c for c in codigos if not _RE_NAF.match(c)]
    if malos:
        comun.anotar_intento("buscar", f, "no_aplica", "código NAF no válido: %s (formato 56.10A)" % ", ".join(malos))
        return
    if not codigos and not q:
        comun.anotar_intento("buscar", f, "no_aplica", "falta la actividad: usa --cat con un código NAF "
                             "(«cz categorias --fuente sirene_fr texto») o --texto")
        return
    params = {"etat_administratif": "A", "per_page": 25,
              "limite_matching_etablissements": _entero(ex.get("max_estab"), 10, 1, 100)}
    if codigos:
        params["activite_principale"] = ",".join(codigos)
    if q:
        params["q"] = q
    cp = re.sub(r"\D", "", str(consulta.get("cp") or ""))
    ruta, lat, lon = "/search", None, None
    z = consulta.get("zona") if isinstance(consulta.get("zona"), dict) else {}
    if cp:
        params["code_postal"] = cp
    elif ex.get("departement"):
        params["departement"] = str(ex["departement"])
    else:
        lat, lon = _flt(consulta.get("lat")), _flt(consulta.get("lon"))
        if lat is None and z:
            lat, lon = _flt(z.get("lat")), _flt(z.get("lon"))
        if lat is None and _ciudad(consulta):
            z2 = comun.resolver_zona(_ciudad(consulta), "FR")
            if z2:
                lat, lon = _flt(z2.get("lat")), _flt(z2.get("lon"))
        if lat is None:
            comun.anotar_intento("buscar", f, "no_aplica", "falta el sitio: --zona, --cp, --extra departement=33 o lat/lon")
            return
        ruta = "/near_point"
        params.update({"lat": lat, "long": lon, "radius": min(max(_flt(consulta.get("radio_km")) or 5.0, 0.1), 50.0)})
    limite, paginas, personas = _limite(consulta), _paginas(consulta), _incluir_personas(consulta)
    max_estab = params["limite_matching_etablissements"]
    visto, n = set(), 0
    desc = {"no_diffusible": 0, "oposicion": 0, "personas": 0, "fecha": 0}
    for pag in range(1, paginas + 1):
        d, est = _json(URL_FR + ruta, f, dict(params, page=pag))
        if d is None:
            if est != "404":
                return
            break
        res = d.get("results") or []
        if not res:
            break
        for r in res:
            ests, motivo = parsear_fr(r, True, max_estab)
            if motivo:
                desc[motivo] += 1
                continue
            for x in ests:
                if x["siret"] in visto:
                    continue
                if not _fecha_ok(x["alta"], consulta.get("desde"), consulta.get("hasta")):
                    desc["fecha"] += 1
                    continue
                if x["persona"] and not personas:
                    desc["personas"] += 1
                    continue
                visto.add(x["siret"])
                yield _crudo(
                    META_FR, nombre=x["nombre"], razon_social=x["razon"], id_fuente=x["siret"],
                    url_fuente="https://annuaire-entreprises.data.gouv.fr/etablissement/" + x["siret"],
                    direccion=x["direccion"], cp=x["cp"], municipio=x["municipio"], pais="FR",
                    lat=x["lat"], lon=x["lon"], categoria=_etiqueta_codigo("fr", x["naf"]) or ("NAF " + x["naf"]),
                    categoria_fuente=x["naf"], fecha_dato=x["modificado"] or x["alta"],
                    es_persona_fisica=True if x["persona"] else False, confianza_fuente=0.9,
                    extra={"id_nacional": {"tipo": "SIRET", "valor": x["siret"]}, "siren": x["siren"],
                           "naf25": x["naf25"], "es_sede": x["sede"], "establecimientos_empresa": x["n_estab"],
                           "enseignes": x["enseignes"], "fecha_creacion": x["alta"], "tramo_empleados": x["tamano"],
                           "categoria_empresa": x["categoria"],
                           **({"aviso": "empresario individual: contactar solo sobre su actividad profesional"} if x["persona"] else {})})
                n += 1
                if n >= limite:
                    comun.anotar_intento("buscar", f, "hit", "límite alcanzado", n=n)
                    return
        if pag >= int(d.get("total_pages") or 1):
            break
    comun.anotar_intento("buscar", f, "hit" if n else "miss",
                         "%d establecimientos; descartados: %d no diffusibles, %d con oposición comercial, %d empresarios individuales, %d fuera de fechas"
                         % (n, desc["no_diffusible"], desc["oposicion"], desc["personas"], desc["fecha"]), n=n)


# ==================================================================================================
# Polonia · KRS (krs_pl) — solo por número KRS
# ==================================================================================================

ATRIB_PL = "Krajowy Rejestr Sądowy (Ministerstwo Sprawiedliwości), api-krs.ms.gov.pl · datos públicos"


def _fecha_pl(s):
    m = re.match(r"^(\d{2})\.(\d{2})\.(\d{4})$", str(s or ""))
    return "%s-%s-%s" % (m.group(3), m.group(2), m.group(1)) if m else ""


def parsear_krs(d):
    """Extracto actual del KRS -> dict plano (sin nombres de personas). Pura, sin red."""
    o = (d or {}).get("odpis") or {}
    h = o.get("naglowekA") or {}
    dane = o.get("dane") or {}
    d1 = dane.get("dzial1") or {}
    pod = d1.get("danePodmiotu") or {}
    ident = pod.get("identyfikatory") or {}
    sed = d1.get("siedzibaIAdres") or {}
    adr = sed.get("adres") or {}
    s = sed.get("siedziba") or {}
    calle = " ".join(x for x in (_limpio(adr.get("ulica")), _limpio(adr.get("nrDomu")) + ("/" + _limpio(adr.get("nrLokalu")) if adr.get("nrLokalu") else "")) if x).strip()
    rep = ((dane.get("dzial2") or {}).get("reprezentacja")) or {}
    cargos = [_limpio(p.get("funkcjaWOrganie")) for p in (rep.get("sklad") or []) if p.get("funkcjaWOrganie")]
    obj = (dane.get("dzial3") or {}).get("przedmiotDzialalnosci") or {}
    prin = (obj.get("przedmiotPrzewazajacejDzialalnosci") or [{}])[0] if obj.get("przedmiotPrzewazajacejDzialalnosci") else {}
    pkd = ""
    if prin.get("kodDzial"):
        pkd = "%s.%s.%s" % (prin.get("kodDzial"), prin.get("kodKlasa", ""), prin.get("kodPodklasa", ""))
    web = _limpio(sed.get("adresStronyInternetowej"))
    return {"krs": h.get("numerKRS") or "", "nombre": _limpio(pod.get("nazwa")), "forma": _limpio(pod.get("formaPrawna")),
            "nip": ident.get("nip") or "", "regon": ident.get("regon") or "", "calle": calle,
            "cp": adr.get("kodPocztowy") or "", "ciudad": _limpio(adr.get("miejscowosc") or s.get("miejscowosc")).title(),
            "provincia": _limpio(s.get("wojewodztwo")).title(), "web": web, "email": _limpio(sed.get("adresPocztyElektronicznej")).lower(),
            "pkd": pkd, "pkd_texto": _limpio(prin.get("opis")), "cargos": cargos, "fecha": _fecha_pl(h.get("stanZDnia")),
            "alta": _fecha_pl(h.get("dataRejestracjiWKRS")), "sucursales": len(d1.get("jednostkiTerenoweOddzialy") or [])}


def _buscar_krs(consulta):
    f = "krs_pl"
    if _no_es_mi_pais(consulta, f, "PL"):
        return
    lista = _lista_texto(_extra(consulta).get("krs"))
    if not lista and re.fullmatch(r"[\d,;\s]{1,200}", str(consulta.get("texto") or "")) and consulta.get("texto"):
        lista = _lista_texto(consulta["texto"])
    if not lista:
        comun.anotar_intento("buscar", f, "no_aplica", "el KRS no tiene búsqueda: pasa números con --extra krs=0000019193,... "
                             "(salen de la Lista blanca de IVA o de GUS)")
        return
    limite = _limite(consulta)
    n = 0
    for num in lista:
        if not num.isdigit() or len(num) > 10:
            comun.anotar_intento("buscar", f, "no_aplica", "número KRS no válido: %s" % num[:20])
            continue
        num = num.zfill(10)
        d, est = _json(URL_KRS + num, f, {"rejestr": "P", "format": "json"})
        if d is None:
            if est == "404":
                comun.anotar_intento("buscar", f, "miss", "KRS %s no existe en el registro de empresas" % num)
                continue
            return
        x = parsear_krs(d)
        if not x["nombre"]:
            comun.anotar_intento("buscar", f, "miss", "KRS %s sin nombre en el extracto" % num)
            continue
        yield _crudo(
            META_PL, nombre=x["nombre"], razon_social=x["nombre"], id_fuente=num,
            url_fuente=URL_KRS + num + "?rejestr=P&format=json", direccion=x["calle"], cp=x["cp"],
            municipio=x["ciudad"], provincia=x["provincia"], pais="PL", email=x["email"], web=x["web"],
            categoria=x["pkd_texto"], categoria_fuente=x["pkd"], fecha_dato=x["fecha"], es_persona_fisica=False,
            confianza_fuente=0.95,
            extra={"id_nacional": {"tipo": "KRS", "valor": num}, "nip": x["nip"], "regon": x["regon"],
                   "forma_juridica": x["forma"], "fecha_alta_krs": x["alta"], "sucursales": x["sucursales"],
                   "cargos_representacion": x["cargos"]})
        n += 1
        if n >= limite:
            break
    comun.anotar_intento("buscar", f, "hit" if n else "miss", "%d extractos de %d números" % (n, len(lista)), n=n)


# ==================================================================================================
# Brasil · BrasilAPI / CNPJ (cnpj_br) — solo por CNPJ
# ==================================================================================================

ATRIB_BR = "Dados abertos do CNPJ (Receita Federal do Brasil) vía BrasilAPI (brasilapi.com.br)"


def cnpj_valido(c):
    """CNPJ de 14 cifras con sus dos dígitos de control."""
    c = re.sub(r"\D", "", str(c or ""))
    if len(c) != 14 or len(set(c)) == 1:
        return None
    for i in (12, 13):
        pesos = ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if i == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
        s = sum(int(a) * b for a, b in zip(c[:i], pesos))
        dv = 0 if s % 11 < 2 else 11 - s % 11
        if int(c[i]) != dv:
            return None
    return c


def parsear_cnpj(d):
    """Respuesta de BrasilAPI -> dict plano (sin socios). Pura, sin red."""
    tipo = _limpio(d.get("descricao_tipo_de_logradouro"))
    via = " ".join(x for x in (tipo, _limpio(d.get("logradouro"))) if x).strip()
    num = _limpio(d.get("numero"))
    calle = ("%s, %s" % (via, num) if num and num.upper() != "SN" else via)
    comp = _limpio(d.get("complemento"))
    cep = re.sub(r"\D", "", str(d.get("cep") or ""))
    nat = d.get("codigo_natureza_juridica")
    persona = str(nat) == "2135" or d.get("opcao_pelo_mei") is True
    return {"cnpj": str(d.get("cnpj") or ""), "razon": _limpio(d.get("razao_social")), "fantasia": _limpio(d.get("nome_fantasia")),
            "calle": calle, "complemento": comp, "bairro": _limpio(d.get("bairro")),
            "cp": ("%s-%s" % (cep[:5], cep[5:])) if len(cep) == 8 else cep, "municipio": _limpio(d.get("municipio")).title(),
            "uf": d.get("uf") or "", "tel1": re.sub(r"\D", "", str(d.get("ddd_telefone_1") or "")),
            "tel2": re.sub(r"\D", "", str(d.get("ddd_telefone_2") or "")), "email": _limpio(d.get("email")).lower(),
            "cnae": str(d.get("cnae_fiscal") or ""), "cnae_texto": _limpio(d.get("cnae_fiscal_descricao")),
            "situacion": _limpio(d.get("descricao_situacao_cadastral")), "inicio": d.get("data_inicio_atividade") or "",
            "porte": _limpio(d.get("porte")), "natureza": _limpio(d.get("natureza_juridica")),
            "matriz": _limpio(d.get("descricao_identificador_matriz_filial")), "persona": bool(persona),
            "capital": d.get("capital_social")}


def _buscar_cnpj(consulta):
    f = "cnpj_br"
    if _no_es_mi_pais(consulta, f, "BR"):
        return
    crudos = _lista_texto(_extra(consulta).get("cnpj"))
    if not crudos and consulta.get("texto") and re.fullmatch(r"[\d.\-/,;\s]{14,400}", str(consulta["texto"])):
        crudos = _lista_texto(consulta["texto"])
    if not crudos:
        comun.anotar_intento("buscar", f, "no_aplica", "Brasil no tiene búsqueda por actividad: pasa CNPJ con "
                             "--extra cnpj=00000000000191 (de Maps, Instagram o la web del negocio)")
        return
    limite = _limite(consulta)
    n = 0
    for crudo in crudos:
        c = cnpj_valido(crudo)
        if not c:
            comun.anotar_intento("buscar", f, "no_aplica", "CNPJ no válido (14 cifras con dígitos de control): %s" % crudo[:24])
            continue
        d = est = None
        for base in URL_BR:
            d, est = _json(base + c, f, pausa=PAUSA_BR)
            if d is not None or est == "404":
                break
            if est == "muro":
                return
        if d is None:
            if est == "404":
                comun.anotar_intento("buscar", f, "miss", "CNPJ %s no existe" % c)
                continue
            return
        x = parsear_cnpj(d)
        if not x["razon"]:
            comun.anotar_intento("buscar", f, "miss", "CNPJ %s sin razón social" % c)
            continue
        dire = x["calle"] + ((" · " + x["complemento"]) if x["complemento"] else "")
        yield _crudo(
            META_BR, nombre=x["fantasia"] or x["razon"], razon_social=x["razon"], id_fuente=c,
            url_fuente=URL_BR[0] + c, direccion=dire, cp=x["cp"], municipio=x["municipio"], provincia=x["uf"], pais="BR",
            telefono_1=_tel_int(x["tel1"], "55", (10, 11)), telefono_2=_tel_int(x["tel2"], "55", (10, 11)),
            email=x["email"], categoria=x["cnae_texto"], categoria_fuente=x["cnae"], fecha_dato=comun.hoy(),
            es_persona_fisica=True if x["persona"] else False, confianza_fuente=0.9,
            extra={"id_nacional": {"tipo": "CNPJ", "valor": c}, "situacion_cadastral": x["situacion"],
                   "inicio_actividad": x["inicio"], "porte": x["porte"], "natureza_juridica": x["natureza"],
                   "matriz_filial": x["matriz"], "barrio": x["bairro"], "capital_social": x["capital"],
                   **({"aviso": "empresario individual o MEI: contactar solo sobre su actividad profesional"} if x["persona"] else {}),
                   **({"aviso_situacion": "la Receita no la da como ATIVA: comprobar antes de visitar"}
                      if x["situacion"] and x["situacion"].upper() != "ATIVA" else {})})
        n += 1
        if n >= limite:
            break
    comun.anotar_intento("buscar", f, "hit" if n else "miss", "%d CNPJ resueltos de %d" % (n, len(crudos)), n=n)


# ==================================================================================================
# Con clave: Companies House (UK) y DENUE (MX) con conector; CVR (DK) y KVK (NL) solo declaradas
# ==================================================================================================

ATRIB_UK = "Contains public sector information licensed under the Open Government Licence v3.0 (Companies House)"
ATRIB_MX = "INEGI, Directorio Estadístico Nacional de Unidades Económicas (DENUE)"


def _falta_clave(fuente, variables):
    faltan = [v for v in variables if not os.environ.get(v)]
    if faltan:
        comun.anotar_intento("buscar", fuente, "sin_clave", "falta la variable de entorno %s" % ", ".join(faltan))
    return bool(faltan)


def _buscar_uk(consulta):
    f = "companies_house_uk"
    if _falta_clave(f, ["COMPANIES_HOUSE_API_KEY"]):
        return
    if _no_es_mi_pais(consulta, f, "GB"):
        return
    claves = _claves(consulta)
    if not claves and consulta.get("texto"):
        claves = [c for cl in (c["clave"] for c in _categorias_de("uk", "SIC")(consulta["texto"])) for c in cl.split(",")]
    if not claves:
        comun.anotar_intento("buscar", f, "no_aplica", "falta la actividad: usa --cat con un código SIC de 5 cifras")
        return
    ciudad = _ciudad(consulta)
    aut = "Basic " + base64.b64encode((os.environ["COMPANIES_HOUSE_API_KEY"] + ":").encode()).decode()
    params = {"sic_codes": ",".join(claves), "company_status": "active", "size": 100}
    if ciudad:
        params["location"] = ciudad
    if consulta.get("desde"):
        params["incorporated_from"] = consulta["desde"]
    if consulta.get("hasta"):
        params["incorporated_to"] = consulta["hasta"]
    limite, paginas = _limite(consulta), _paginas(consulta)
    n = 0
    for pag in range(paginas):
        d, est = _json(URL_CH, f, dict(params, start_index=pag * 100), pausa=0.6, cabeceras={"Authorization": aut},
                       cache_dias=0, etiqueta=URL_CH)
        if d is None:
            return
        items = d.get("items") or []
        if not items:
            break
        for it in items:
            ad = it.get("registered_office_address") or {}
            nombre = _limpio(it.get("company_name"))
            num = str(it.get("company_number") or "")
            if not nombre or not num:
                continue
            sic = (it.get("sic_codes") or [""])[0]
            yield _crudo(
                META_UK, nombre=nombre, razon_social=nombre, id_fuente=num,
                url_fuente="https://find-and-update.company-information.service.gov.uk/company/" + num,
                direccion=", ".join(x for x in (ad.get("address_line_1"), ad.get("address_line_2")) if x),
                cp=ad.get("postal_code") or "", municipio=ad.get("locality") or "", provincia=ad.get("region") or "",
                pais="GB", categoria=_etiqueta_codigo("uk", sic) or ("SIC " + sic), categoria_fuente=sic,
                fecha_dato=it.get("date_of_creation") or "", es_persona_fisica=False, confianza_fuente=0.85,
                extra={"id_nacional": {"tipo": "company_number", "valor": num}, "sic_codes": it.get("sic_codes") or [],
                       "direccion_tipo": "domicilio social (puede ser de un gestor)"})
            n += 1
            if n >= limite:
                comun.anotar_intento("buscar", f, "hit", "límite alcanzado", n=n)
                return
        if len(items) < 100:
            break
    comun.anotar_intento("buscar", f, "hit" if n else "miss", "%d empresas" % n, n=n)


def _buscar_mx(consulta):
    f = "denue_mx"
    if _falta_clave(f, ["DENUE_TOKEN"]):
        return
    if _no_es_mi_pais(consulta, f, "MX"):
        return
    z = consulta.get("zona") if isinstance(consulta.get("zona"), dict) else {}
    lat, lon = _flt(consulta.get("lat")), _flt(consulta.get("lon"))
    if lat is None:
        lat, lon = _flt(z.get("lat")), _flt(z.get("lon"))
    palabra = str(consulta.get("texto") or " ".join(_claves(consulta)) or "").strip()
    if lat is None or not palabra:
        comun.anotar_intento("buscar", f, "no_aplica", "DENUE necesita una palabra (--texto) y un punto (--zona o lat/lon)")
        return
    metros = int(min(max(_flt(consulta.get("radio_km")) or 2.0, 0.1), 5.0) * 1000)
    token = os.environ["DENUE_TOKEN"]
    url = "%s%s/%s,%s/%d/%s" % (URL_DENUE, urllib.parse.quote(palabra, safe=""), lat, lon, metros, token)
    d, est = _json(url, f, cache_dias=0, etiqueta=URL_DENUE + "…(token omitido)")
    if not isinstance(d, list):
        return
    n = 0
    for it in d:
        nombre = _limpio(it.get("Nombre"))
        clee = str(it.get("CLEE") or it.get("Id") or "")
        if not nombre or not clee:
            continue
        calle = " ".join(x for x in (_limpio(it.get("Tipo_vialidad")), _limpio(it.get("Calle")), _limpio(it.get("Num_Exterior"))) if x)
        web = _limpio(it.get("Sitio_internet"))
        yield _crudo(
            META_MX, nombre=nombre, razon_social=_limpio(it.get("Razon_social")), id_fuente=clee,
            url_fuente="https://www.inegi.org.mx/app/mapa/denue/", direccion=calle, cp=_limpio(it.get("CP")),
            municipio=_limpio(it.get("Ubicacion")), pais="MX", telefono_1=_tel_int(it.get("Telefono"), "52", (10,)),
            email=_limpio(it.get("Correo_e")).lower(), web="" if web.lower() in ("", "0") else web,
            lat=_flt(it.get("Latitud")), lon=_flt(it.get("Longitud")), categoria=_limpio(it.get("Clase_actividad")),
            fecha_dato=comun.hoy(), es_persona_fisica=None, confianza_fuente=0.8,
            extra={"id_nacional": {"tipo": "CLEE", "valor": clee}, "estrato": _limpio(it.get("Estrato"))})
        n += 1
        if n >= _limite(consulta):
            break
    comun.anotar_intento("buscar", f, "hit" if n else "miss", "%d establecimientos" % n, n=n)


def _sin_conector(fuente, variables, motivo):
    def buscar(consulta):
        if _falta_clave(fuente, variables):
            return
        comun.anotar_intento("buscar", fuente, "no_aplica", motivo)
        return
        yield  # pragma: no cover
    return buscar


# --- declaración de las fuentes -----------------------------------------------------------------

def _meta(id_, nombre, paises, da, licencia, atribucion, condiciones, estado, notas, requiere=(), por_defecto=False):
    return {"id": id_, "nombre": nombre, "familia": "registros", "paises": paises, "da": da,
            "coste": "gratis" if not requiere else "gratis con clave", "requiere": list(requiere),
            "por_defecto": por_defecto, "licencia": licencia, "atribucion": atribucion,
            "condiciones": condiciones, "estado_prueba": estado, "notas": notas}


META_NO = _meta(
    "brreg_no", "Brønnøysund · Enhetsregisteret (Noruega)", ["NO"],
    ["nombre", "direccion", "telefono", "email", "web", "categoria"], "NLOD 2.0", ATRIB_NO,
    "NLOD 2.0 (licencia abierta noruega): uso libre citando la fuente. Sin límite publicado: pausa de 1 s y "
    "parar al primer 429. No se consulta /roller (personas con fecha de nacimiento). Empresas individuales (ENK) descartadas por defecto.",
    "funciona-sin-clave (2026-11-22)",
    "Códigos NACE Rev. 2.1 (SN2025) por prefijo, p. ej. 56.11. Email, teléfono y web solo cuando la empresa los registró (minoría).",
    por_defecto=True)
META_FI = _meta(
    "prh_fi", "PRH/YTJ · Registro mercantil de Finlandia", ["FI"],
    ["nombre", "direccion", "web", "categoria"], "CC BY 4.0", ATRIB_FI,
    "CC BY 4.0 (declarada en el esquema OpenAPI de la API v3): citar a PRH. Límite no publicado: responde 429 si se abusa y aquí se para. "
    "Sin teléfono ni email. Empresarios individuales descartados por defecto.",
    "funciona-sin-clave (2026-11-22)",
    "Códigos TOL 2025 de 4 cifras (misma base que NACE 2.1). La API busca «contiene», aquí se filtra por prefijo. La web, solo si la registró.",
    por_defecto=True)
META_FR = _meta(
    "sirene_fr", "recherche-entreprises · SIRENE (Francia)", ["FR"],
    ["nombre", "direccion", "coordenadas", "categoria"], "Licence Ouverte Etalab 2.0", ATRIB_FR,
    "Licence Ouverte Etalab 2.0 (atribución). API pública de la administración francesa; su documentación fija un límite por segundo "
    "(sin comprobar); aquí 1 petición por segundo. Se descartan los «non diffusibles», los que se oponen a la difusión comercial y los "
    "empresarios individuales. No se piden dirigentes (personas).",
    "funciona-sin-clave (2026-11-22)",
    "Códigos NAF 2008 (56.10A). Solo establecimientos abiertos. Sin teléfono, email ni web: el contacto sale de otras fuentes. "
    "Con zona usa el radio (/near_point, hasta 50 km).",
    por_defecto=True)
META_PL = _meta(
    "krs_pl", "KRS · Registro de empresas de Polonia (por número)", ["PL"],
    ["nombre", "direccion", "web", "email", "categoria"], "Datos públicos (Ministerio de Justicia de Polonia)", ATRIB_PL,
    "Datos públicos del KRS, sin licencia explícita en la respuesta. Solo extracto actual por número KRS (rejestr=P, empresas). "
    "No se guardan los nombres de los representantes: solo su cargo.",
    "funciona-sin-clave (2026-11-22)",
    "No hay búsqueda por nombre ni actividad: sirve para enriquecer un número KRS que ya tienes. Pasa --extra krs=0000019193,...")
META_BR = _meta(
    "cnpj_br", "BrasilAPI · CNPJ (Brasil, por CNPJ)", ["BR"],
    ["nombre", "direccion", "telefono", "email", "categoria"], "Datos públicos (Receita Federal, dados abertos do CNPJ)", ATRIB_BR,
    "Proyecto comunitario sobre datos públicos de la Receita Federal; sin SLA ni límite publicado: pausa de 1,5 s y espejo minhareceita.org si cae. "
    "No se guardan los socios (QSA). MEI y empresario individual = persona física, marcados.",
    "funciona-sin-clave (2026-11-22)",
    "Solo por CNPJ (no hay búsqueda por CNAE y ciudad sin clave). Los teléfonos llegan con DDD y se les antepone +55. El email suele venir vacío.")
META_UK = _meta(
    "companies_house_uk", "Companies House (Reino Unido)", ["GB"],
    ["nombre", "direccion", "categoria"], "Open Government Licence v3.0", ATRIB_UK,
    "Necesita una clave gratuita (portal de desarrolladores); autenticación HTTP Basic con la clave como usuario. Según su documentación: "
    "600 peticiones por 5 minutos. El domicilio social puede ser el de un gestor, no el local.",
    "necesita-clave (sin probar: no hay clave en esta máquina)",
    "Códigos SIC 2007 de 5 cifras (de memoria, sin comprobar). Variable: COMPANIES_HOUSE_API_KEY.",
    requiere=["COMPANIES_HOUSE_API_KEY"])
META_MX = _meta(
    "denue_mx", "DENUE · INEGI (México)", ["MX"],
    ["nombre", "direccion", "coordenadas", "telefono", "email", "web", "categoria"], "Datos abiertos de INEGI (términos de libre uso del DENUE)",
    ATRIB_MX, "Token gratuito por correo (inegi.org.mx). Búsqueda por palabra y radio de hasta 5 km. Más de 5 millones de establecimientos.",
    "necesita-clave (sin probar: no hay token en esta máquina)",
    "Sin taxonomía propia aquí (usa SCIAN): pasa --texto con la palabra. Variable: DENUE_TOKEN. El token no se guarda en el libro de intentos ni en caché.",
    requiere=["DENUE_TOKEN"])
META_DK = _meta(
    "cvr_dk", "CVR · Registro de empresas de Dinamarca", ["DK"],
    ["nombre", "direccion", "telefono", "email", "categoria"], "Datos abiertos del CVR (Erhvervsstyrelsen)", "Erhvervsstyrelsen, CVR",
    "Hay que pedir usuario y contraseña gratuitos a Erhvervsstyrelsen (la API devuelve 401 sin ellos). El envoltorio cvrapi.dk dio 403 por cuota.",
    "necesita-clave (declarada; sin conector)", "Variables: CVR_USUARIO y CVR_CLAVE. Sin conector: no se pudo probar el esquema.",
    requiere=["CVR_USUARIO", "CVR_CLAVE"])
META_NL = _meta(
    "kvk_nl", "KVK · Cámara de Comercio de Países Bajos", ["NL"],
    ["nombre", "direccion", "categoria"], "Contrato KVK", "Kamer van Koophandel",
    "API de pago por consulta (401 incluso en /test sin clave). El Open Dataset gratuito no da nombre ni dirección y limita a 1 petición por minuto.",
    "necesita-clave (declarada; sin conector)", "Variable: KVK_API_KEY. Sin conector.",
    requiere=["KVK_API_KEY"])
META_NL["coste"] = "de pago"      # sus condiciones: API de pago por consulta (no «gratis con clave»)

FUENTES = {
    "brreg_no": {"META": META_NO, "buscar": _seguro("brreg_no", _buscar_no), "categorias": _categorias_de("no", "NACE")},
    "prh_fi": {"META": META_FI, "buscar": _seguro("prh_fi", _buscar_fi), "categorias": _categorias_de("fi", "TOL")},
    "sirene_fr": {"META": META_FR, "buscar": _seguro("sirene_fr", _buscar_fr), "categorias": _categorias_de("fr", "NAF")},
    "krs_pl": {"META": META_PL, "buscar": _seguro("krs_pl", _buscar_krs), "categorias": lambda texto: []},
    "cnpj_br": {"META": META_BR, "buscar": _seguro("cnpj_br", _buscar_cnpj), "categorias": lambda texto: []},
    "companies_house_uk": {"META": META_UK, "buscar": _seguro("companies_house_uk", _buscar_uk), "categorias": _categorias_de("uk", "SIC")},
    "denue_mx": {"META": META_MX, "buscar": _seguro("denue_mx", _buscar_mx), "categorias": lambda texto: []},
    "cvr_dk": {"META": META_DK, "buscar": _seguro("cvr_dk", _sin_conector("cvr_dk", ["CVR_USUARIO", "CVR_CLAVE"],
               "el conector del CVR aún no está escrito: hace falta el esquema real con una clave")),
               "categorias": lambda texto: []},
    "kvk_nl": {"META": META_NL, "buscar": _seguro("kvk_nl", _sin_conector("kvk_nl", ["KVK_API_KEY"],
               "el conector de KVK aún no está escrito: hace falta el esquema real con una clave")),
               "categorias": lambda texto: []},
}
