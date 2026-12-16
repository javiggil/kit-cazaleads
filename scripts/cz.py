#!/usr/bin/env python3
"""cazaleads · cz.py: el despachador de la skill (una sola puerta de entrada).

Qué hace
    Reparte las órdenes entre los módulos de scripts/ (web, verificar_email, fusionar, geo, canal,
    puntuar, pipeline, salidas, vigia, check), que se cargan al arrancar llamando a su
    registrar(sub). Si un módulo falta o falla al importar, cz sigue funcionando sin él y lo dice
    en «cz estado». También descubre las fuentes de fuentes/*.py (META + buscar, o un diccionario
    FUENTES) y trae las órdenes propias: fuentes, categorias, mercado, buscar y estado.

Uso
    python3 scripts/cz.py fuentes [--pais ES] [--json]
    python3 scripts/cz.py categorias --fuente osm dentista
    python3 scripts/cz.py mercado --fuente osm --zona "Zaragoza" --cat dentist
    python3 scripts/cz.py buscar  --fuente osm --zona "Zaragoza" --cat dentist --radio 3 --limite 200
    python3 scripts/cz.py estado

    Todas las órdenes aceptan --json (un único JSON por stdout). Códigos de salida: 0 hubo
    resultado útil, 2 la fuente falló, 1 el uso es incorrecto. Las órdenes de los demás módulos
    están en contratos.md §6.
    Variables: CAZALEADS_DIR (carpeta de trabajo, por defecto ./leads), CAZALEADS_FUENTES_EXTRA
    (carpetas extra de fuentes separadas por «:», para pruebas), CAZALEADS_CONTACTO (se añade al
    User-Agent), CAZALEADS_DEBUG=1 (traza completa si algo falla).

De qué ficha sale cada idea
    - contratos.md §5 y §6: interfaz de las fuentes (META, categorias, buscar, registrar) y tabla
      de órdenes; la consulta se monta como en §5.
    - 00-mapa.md §2 y §3.1: la cobertura (teléfono, web, email) se informa al buscar para que quien
      usa la skill vea enseguida si la fuente sirve; el libro de intentos anota cada intento
      (hit, miss, error, muro, sin_clave).
    - fuentes-geo-rutas-y-canal.md §2.1: la zona se resuelve con Nominatim (caché, 1 req/s) y se
      reutiliza para todas las fuentes.
"""
import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import pathlib
import re
import sys
import time
import traceback

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

try:
    import comun
except Exception as _e:          # sin comun no hay nada que hacer
    sys.stderr.write("No puedo cargar scripts/comun.py: %s\n" % _e)
    raise

MODULOS = ("web", "verificar_email", "fusionar", "geo", "canal", "puntuar", "pipeline", "corridas", "conocidos",
           "linkedin", "redes", "panel", "salidas", "vigia", "check", "diez")

# Qué módulo trae cada orden (para dar un mensaje claro si ese módulo no está).
ORDEN_MODULO = {
    "importar": "pipeline", "fusionar": "fusionar", "web": "web", "verificar": "verificar_email",
    "geo": "geo", "puntuar": "puntuar", "parecidos": "puntuar", "volumen": "puntuar", "proyecto": "puntuar", "canal": "canal", "ruta": "geo",
    "llamadas": "salidas", "pipeline": "pipeline", "exportar": "pipeline", "tablero": "salidas",
    "vigia": "vigia", "check": "check",
    "corrida": "corridas", "quien": "corridas", "apuntar": "corridas", "historial": "corridas",
    "deshacer": "corridas", "semana": "corridas", "panel": "panel",
    "conocidos": "conocidos", "linkedin": "linkedin", "redes": "redes", "diez": "diez",
}

ETAPAS_TRAS_FUSION = (
    ("web", "web", "cz web"), ("verificar", "emails", "cz verificar"), ("geo", "geo", "cz geo"),
    ("puntuar", "puntuacion", "cz puntuar"), ("canal", "canal", "cz canal"),
)

# Argumentos de «buscar» que no son opciones propias de una fuente.
_ARGS_ESTANDAR = {"orden", "func", "json", "fuente", "zona", "cat", "radio", "limite", "texto", "desde",
                  "hasta", "provincia", "municipio", "cp", "pais", "extra", "lat", "lon", "bbox"}

ESTADO_MODULOS = {}
CATALOGO = {}
ERRORES_FUENTES = []


# ---------------------------------------------------------------------------
# Utilidades de salida
# ---------------------------------------------------------------------------

def _emitir(args, datos, texto):
    """JSON si se pidió --json; si no, texto para humanos."""
    if getattr(args, "json", False):
        print(json.dumps(datos, ensure_ascii=False, indent=2, default=str))
    else:
        print(texto)


def _fallo(args, mensaje, codigo):
    if getattr(args, "json", False):
        print(json.dumps({"ok": False, "error": mensaje}, ensure_ascii=False))
    else:
        print(mensaje)
    return codigo


def _pct(n, total):
    return round(100.0 * n / total) if total else 0


def _depurar():
    return os.environ.get("CAZALEADS_DEBUG") == "1"


# ---------------------------------------------------------------------------
# Descubrimiento de fuentes
# ---------------------------------------------------------------------------

def _carpetas_fuentes():
    carpetas = [comun.raiz_skill() / "fuentes"]
    for extra in (os.environ.get("CAZALEADS_FUENTES_EXTRA") or "").split(os.pathsep):
        if extra.strip():
            carpetas.append(pathlib.Path(extra.strip()).expanduser())
    return carpetas


def descubrir_fuentes():
    """Importa fuentes/*.py (y las carpetas extra) y rellena CATALOGO {id: entrada}. Una fuente que
    falla al importar no tumba a las demás: queda en ERRORES_FUENTES."""
    CATALOGO.clear()
    del ERRORES_FUENTES[:]
    for carpeta in _carpetas_fuentes():
        if not carpeta.is_dir():
            continue
        for fichero in sorted(carpeta.glob("*.py")):
            if fichero.name.startswith("_"):
                continue
            nombre_mod = "cz_fuente_%s_%s" % (fichero.stem, hashlib.sha1(str(fichero).encode()).hexdigest()[:6])
            try:
                spec = importlib.util.spec_from_file_location(nombre_mod, str(fichero))
                mod = importlib.util.module_from_spec(spec)
                sys.modules[nombre_mod] = mod
                spec.loader.exec_module(mod)
            except BaseException as e:   # incluye SystemExit de un script mal hecho
                sys.modules.pop(nombre_mod, None)
                ERRORES_FUENTES.append({"fichero": fichero.name, "error": "%s: %s" % (type(e).__name__, e)})
                continue
            definidas = []
            if isinstance(getattr(mod, "FUENTES", None), dict):
                for fid, d in mod.FUENTES.items():
                    if isinstance(d, dict) and callable(d.get("buscar")):
                        definidas.append((fid, d.get("META") or {}, d["buscar"], d.get("categorias"),
                                          d.get("registrar")))
            elif isinstance(getattr(mod, "META", None), dict) and callable(getattr(mod, "buscar", None)):
                definidas.append((mod.META.get("id") or fichero.stem, mod.META, mod.buscar,
                                  getattr(mod, "categorias", None), getattr(mod, "registrar", None)))
            else:
                ERRORES_FUENTES.append({"fichero": fichero.name,
                                        "error": "no define META y buscar, ni un diccionario FUENTES"})
                continue
            if isinstance(getattr(mod, "FUENTES", None), dict) and callable(getattr(mod, "registrar", None)):
                definidas = [(a, b, c, d, e or mod.registrar) for (a, b, c, d, e) in definidas]
            for fid, meta, buscar, categorias, registrar in definidas:
                if fid in CATALOGO:
                    ERRORES_FUENTES.append({"fichero": fichero.name,
                                            "error": "la fuente «%s» ya la define %s" % (fid, CATALOGO[fid]["fichero"])})
                    continue
                CATALOGO[fid] = {"id": fid, "meta": dict(meta), "buscar": buscar, "categorias": categorias,
                                 "registrar": registrar, "fichero": fichero.name}
    return CATALOGO


def _faltan_claves(entrada):
    return [v for v in (entrada["meta"].get("requiere") or []) if not os.environ.get(v)]


def _fuente(args):
    """-> (entrada, None) o (None, mensaje)."""
    fid = getattr(args, "fuente", None)
    if fid in CATALOGO:
        return CATALOGO[fid], None
    disp = ", ".join(sorted(CATALOGO)) or "ninguna"
    return None, "No conozco la fuente «%s». Fuentes disponibles: %s. Usa «cz fuentes» para verlas." % (fid, disp)


# ---------------------------------------------------------------------------
# Órdenes propias
# ---------------------------------------------------------------------------

def cmd_fuentes(args):
    filas = []
    for fid in sorted(CATALOGO):
        e = CATALOGO[fid]
        m = e["meta"]
        paises = m.get("paises") or ["*"]
        if args.pais and "*" not in paises and args.pais.upper() not in [p.upper() for p in paises]:
            continue
        faltan = _faltan_claves(e)
        filas.append({
            "id": fid, "nombre": m.get("nombre", fid), "familia": m.get("familia", ""), "paises": paises,
            "coste": m.get("coste", ""), "requiere": m.get("requiere") or [], "faltan": faltan,
            "por_defecto": bool(m.get("por_defecto")), "licencia": m.get("licencia", ""),
            "estado_prueba": m.get("estado_prueba", ""), "disponible": not faltan,
            "sin_conector": "sin conector" in str(m.get("estado_prueba", "")),
        })
    if getattr(args, "json", False):
        print(json.dumps({"fuentes": filas, "errores": ERRORES_FUENTES}, ensure_ascii=False, indent=2))
        return 0
    if not filas and not ERRORES_FUENTES:
        print("No hay fuentes instaladas todavía (carpeta fuentes/ vacía).")
        return 0
    ancho = max([len(f["id"]) for f in filas] + [2])
    for f in filas:
        if "sin conector" in f["estado_prueba"]:
            estado = "DECLARADA, SIN CONECTOR (no busca aún)" + (" · falta clave: " + ", ".join(f["faltan"]) if f["faltan"] else "")
        else:
            estado = ("falta clave: " + ", ".join(f["faltan"])) if f["faltan"] else "lista"
        marca = "*" if f["por_defecto"] else " "
        print("%s %-*s  %-34s %-10s %-9s %s" % (marca, ancho, f["id"], f["nombre"][:34], f["familia"][:10],
                                                  f["coste"][:9], estado))
        if f["estado_prueba"]:
            print("  %s  probada: %s" % (" " * ancho, f["estado_prueba"]))
    if filas:
        print("\n* = viene encendida por defecto. «cz categorias --fuente ID texto» para ver sus categorías.")
    for er in ERRORES_FUENTES:
        print("No se pudo cargar %s: %s" % (er["fichero"], er["error"]))
    return 0


def cmd_categorias(args):
    e, err = _fuente(args)
    if err:
        return _fallo(args, err, 1)
    texto = " ".join(args.texto).strip()
    if not callable(e["categorias"]):
        datos = {"fuente": e["id"], "categorias": [], "nota": "esta fuente no tiene taxonomía propia"}
        _emitir(args, datos, "La fuente «%s» no tiene lista de categorías propia: usa --texto en «buscar»." % e["id"])
        return 0
    try:
        res = e["categorias"](texto) or []
    except Exception as ex:
        comun.anotar_intento("categorias", e["id"], "error", str(ex))
        return _fallo(args, "La fuente «%s» falló al buscar categorías: %s" % (e["id"], ex), 2)
    cats = [c for c in res if isinstance(c, dict) and c.get("clave")]
    if args.json:
        print(json.dumps({"fuente": e["id"], "texto": texto, "categorias": cats}, ensure_ascii=False, indent=2))
        return 0
    if not cats:
        print("«%s» no casa con ninguna categoría de %s. Prueba otra palabra o usa --texto en «buscar»." % (texto, e["id"]))
        return 0
    for c in cats:
        n = c.get("n")
        print("%-28s %s%s" % (c["clave"], c.get("etiqueta", ""), "" if n is None else "  (%s)" % n))
    return 0


def _parsear_extra(lista):
    d = {}
    for item in lista or []:
        if "=" not in item:
            raise ValueError("--extra espera clave=valor, y recibí «%s»" % item)
        k, v = item.split("=", 1)
        d[k.strip()] = v.strip()
    return d


_RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _montar_consulta(args):
    """Consulta del §5 a partir de la línea de órdenes. -> (consulta, zona, error)."""
    for nombre in ("desde", "hasta"):
        v = getattr(args, nombre, None)
        if v and not _RE_FECHA.match(v):
            return None, None, "--%s espera una fecha AAAA-MM-DD y recibí «%s»." % (nombre, v)
    try:
        extra = _parsear_extra(args.extra)
    except ValueError as ex:
        return None, None, str(ex)
    consulta = {}
    zona = None
    if args.zona:
        zona = comun.resolver_zona(args.zona, args.pais)
        if not zona:
            return None, None, ("No pude resolver la zona «%s» (no existe o no hay red). "
                                "Prueba con otro nombre o con --lat y --lon." % args.zona)
        consulta["zona"] = zona
    if args.lat is not None and args.lon is not None:
        consulta["lat"], consulta["lon"] = args.lat, args.lon
    elif zona and args.radio:
        consulta["lat"], consulta["lon"] = zona["lat"], zona["lon"]
    if args.radio:
        consulta["radio_km"] = args.radio
        if "lat" not in consulta:
            return None, None, "--radio necesita --zona o --lat y --lon."
    if args.bbox:
        try:
            bb = [float(x) for x in args.bbox.split(",")]
            assert len(bb) == 4
        except (ValueError, AssertionError):
            return None, None, "--bbox espera sur,oeste,norte,este (cuatro números)."
        consulta["bbox"] = bb
    cats = []
    for c in args.cat or []:
        cats.extend(x.strip() for x in str(c).split(",") if x.strip())
    if cats:
        consulta["categorias"] = cats
    for k in ("texto", "provincia", "municipio", "cp", "desde", "hasta"):
        v = getattr(args, k, None)
        if v:
            consulta[k] = v
    pais = args.pais or (zona or {}).get("pais")
    if pais:
        consulta["pais"] = pais
    consulta["limite"] = args.limite
    propios = {k: v for k, v in vars(args).items() if k not in _ARGS_ESTANDAR and v is not None}
    propios.update(extra)
    if propios:
        consulta["extra"] = propios
    if not any(k in consulta for k in ("zona", "lat", "bbox", "provincia", "municipio", "cp", "texto", "categorias")):
        return None, None, "Falta saber dónde o qué buscar: usa --zona, --lat/--lon, --provincia, --cp o --texto."
    return consulta, zona, None


def _validar(r, entrada):
    """Registro crudo aceptable o None. Rellena fuente, fecha, licencia y atribución si faltan."""
    if not isinstance(r, dict):
        return None
    if not str(r.get("nombre") or "").strip() or not str(r.get("id_fuente") or "").strip():
        return None
    r.setdefault("fuente", entrada["id"])
    if not r.get("fuente"):
        r["fuente"] = entrada["id"]
    if not r.get("fecha_captura"):
        r["fecha_captura"] = comun.hoy()
    for k in ("licencia", "atribucion"):
        if not r.get(k) and entrada["meta"].get(k):
            r[k] = entrada["meta"][k]
    return r


def _ejecutar(entrada, consulta):
    """Recorre la fuente con red de seguridad. -> (registros, descartados, error|None)."""
    registros, descartados, error = [], 0, None
    limite = int(consulta.get("limite") or 500)
    try:
        gen = entrada["buscar"](consulta)
        for r in (gen or []):
            r = _validar(r, entrada)
            if r is None:
                descartados += 1
                continue
            registros.append(r)
            if len(registros) >= limite:
                break
    except Exception as ex:
        error = "%s: %s" % (type(ex).__name__, ex)
        if _depurar():
            traceback.print_exc()
    return registros, descartados, error


def _cobertura(registros):
    n = len(registros)

    def cuenta(f):
        return sum(1 for r in registros if f(r))
    base = {
        "telefono": cuenta(lambda r: r.get("telefono_1") or r.get("telefono_2") or r.get("telefono")),
        "web": cuenta(lambda r: r.get("web")),
        "email": cuenta(lambda r: r.get("email")),
        "direccion": cuenta(lambda r: r.get("direccion")),
        "coordenadas": cuenta(lambda r: r.get("lat") is not None and r.get("lon") is not None),
    }
    return {k: {"n": v, "pct": _pct(v, n)} for k, v in base.items()}


def _texto_cobertura(cob, n):
    if not n:
        return ""
    return "con teléfono %d %% · con web %d %% · con email %d %% · con dirección %d %% · con coordenadas %d %%" % (
        cob["telefono"]["pct"], cob["web"]["pct"], cob["email"]["pct"], cob["direccion"]["pct"],
        cob["coordenadas"]["pct"])


def _comprobar_clave(args, entrada, etapa):
    faltan = _faltan_claves(entrada)
    if faltan:
        motivo = "falta la variable de entorno %s" % ", ".join(faltan)
        comun.anotar_intento(etapa, entrada["id"], "sin_clave", motivo)
        return _fallo(args, "La fuente «%s» necesita una clave que no tengo: %s." % (entrada["id"], motivo), 2)
    return None


def _apuntar_para_vigia(fuente, consulta):
    """Apunta la búsqueda en leads/busquedas.json para «cz vigia» (misma fuente + misma consulta = una sola vez).
    Tolerante: si vigia no carga o no se puede escribir, no pasa nada."""
    try:
        import vigia
        vigia.apuntar_busqueda(dict(consulta, fuente=fuente))
    except Exception:
        if _depurar():
            traceback.print_exc()


def _apuntar_corrida(args, fuente, consulta, zona, n):
    """Apunta la búsqueda en la corrida activa (leads/corridas.json). Si no hay ninguna, crea una con nombre
    derivado de categoría y zona. Devuelve (id_corrida, nombre, creada) o None. Tolerante: si corridas no
    carga o no se puede escribir, la búsqueda sigue como si nada."""
    try:
        import corridas
        cats = " ".join(consulta.get("categorias") or []) or str(consulta.get("texto") or "").strip()
        lugar = (getattr(args, "zona", None) or (zona or {}).get("nombre") or "").strip()
        resumen = (cats + (" en " if cats and lugar else "") + lugar).strip() or fuente
        c = corridas.activa()
        creada = c is None
        if creada:
            c = corridas.nueva(resumen)
        corridas.apuntar_busqueda(fuente, resumen, n)
        return c["id"], c["nombre"], creada
    except Exception:
        if _depurar():
            traceback.print_exc()
        return None


def _motivo_fallo(error, fallos):
    return "; ".join([x for x in [error] + list(fallos) if x])


def _msg_fallo(fuente, motivo):
    return ("%s falló: %s. No es que no haya negocios: vuelve a intentarlo en unos minutos o usa otra fuente"
            % (fuente, motivo))


def cmd_buscar(args):
    e, err = _fuente(args)
    if err:
        return _fallo(args, err, 1)
    t0 = time.time()
    consulta, zona, err = _montar_consulta(args)
    if err:
        return _fallo(args, err, 1 if "zona «" not in err else 2)
    sin = _comprobar_clave(args, e, "buscar")
    if sin is not None:
        return sin
    inicio = comun.marca_intentos()
    registros, descartados, error = _ejecutar(e, consulta)
    seg = time.time() - t0
    n = len(registros)
    fallos = comun.intentos_fallidos_desde(inicio, e["id"])
    if not n and (error or fallos):
        motivo = _motivo_fallo(error, fallos)
        comun.anotar_intento("buscar", e["id"], "error", motivo, 0, seg)
        datos = {"ok": False, "fallo": True, "motivo": motivo, "fuente": e["id"], "n": 0, "fichero": None,
                 "descartados": descartados, "segundos": round(seg, 2), "zona": (zona or {}).get("nombre"),
                 "error": motivo, "consulta": consulta}
        _emitir(args, datos, _msg_fallo(e["id"], motivo) + ".")
        return 2
    parcial = bool(n and fallos)
    fichero = None
    if n:
        sello = time.strftime("%Y%m%d-%H%M%S")
        fichero = comun.ruta("crudo", "%s-%s.jsonl" % (e["id"], sello))
        comun.escribir_jsonl(fichero, registros)
    if error:
        comun.anotar_intento("buscar", e["id"], "error", error, n, seg)
    else:
        comun.anotar_intento("buscar", e["id"], "hit" if n else "miss",
                             "" if n else "la fuente no devolvió nada para esta consulta", n, seg)
    if n and not error and not parcial:
        _apuntar_para_vigia(e["id"], consulta)      # una búsqueda parcial no es completa: el vigía marcaría «desaparecidos»
    corrida = None
    if n and not error:
        corrida = _apuntar_corrida(args, e["id"], consulta, zona, n)
    cob = _cobertura(registros)
    datos = {"ok": not error or n > 0, "fuente": e["id"], "n": n, "fichero": str(fichero) if fichero else None,
             "cobertura": cob, "descartados": descartados, "segundos": round(seg, 2),
             "zona": (zona or {}).get("nombre"), "error": error, "consulta": consulta,
             "parcial": parcial, "motivo": _motivo_fallo("", fallos) if parcial else None,
             "atribucion": e["meta"].get("atribucion", ""),
             "corrida": {"id": corrida[0], "nombre": corrida[1], "creada": corrida[2]} if corrida else None}
    lineas = []
    if n:
        lineas.append("%s: %d negocios guardados en %s" % (e["id"], n, fichero))
        lineas.append("  " + _texto_cobertura(cob, n))
    else:
        lineas.append("%s: no devolvió ningún negocio para esta consulta." % e["id"])
    if descartados:
        lineas.append("  %d registros descartados por no traer nombre o id_fuente." % descartados)
    if error:
        lineas.append("  La fuente falló a medias: %s" % error)
    if parcial:
        lineas.append("  resultado parcial: %s" % _motivo_fallo("", fallos))
    if e["meta"].get("atribucion") and n:
        lineas.append("  Atribución obligatoria al usarlos: %s" % e["meta"]["atribucion"])
    if corrida:
        lineas.append("  Corrida: %s «%s» (%s)." % ("creada y activa" if corrida[2] else "apuntada en", corrida[1], corrida[0]))
    _emitir(args, datos, "\n".join(lineas))
    return 0 if n else (2 if error else 0)


def cmd_mercado(args):
    """Cuenta lo que hay sin guardar nada."""
    e, err = _fuente(args)
    if err:
        return _fallo(args, err, 1)
    t0 = time.time()
    consulta, zona, err = _montar_consulta(args)
    if err:
        return _fallo(args, err, 1 if "zona «" not in err else 2)
    sin = _comprobar_clave(args, e, "mercado")
    if sin is not None:
        return sin
    inicio = comun.marca_intentos()
    registros, descartados, error = _ejecutar(e, consulta)
    seg = time.time() - t0
    n = len(registros)
    fallos = comun.intentos_fallidos_desde(inicio, e["id"])
    if not n and (error or fallos):
        motivo = _motivo_fallo(error, fallos)
        comun.anotar_intento("mercado", e["id"], "error", motivo, 0, seg)
        datos = {"ok": False, "fallo": True, "motivo": motivo, "fuente": e["id"], "n": 0,
                 "descartados": descartados, "segundos": round(seg, 2), "zona": (zona or {}).get("nombre"),
                 "error": motivo}
        _emitir(args, datos, _msg_fallo(e["id"], motivo) + ".")
        return 2
    parcial = bool(n and fallos)
    tope = n >= int(consulta.get("limite") or 500)
    comun.anotar_intento("mercado", e["id"], "error" if error and not n else ("hit" if n else "miss"),
                         error or "", n, seg)
    cob = _cobertura(registros)
    porcat = {}
    for r in registros:
        c = r.get("categoria") or r.get("categoria_fuente") or "(sin categoría)"
        porcat[c] = porcat.get(c, 0) + 1
    top = sorted(porcat.items(), key=lambda x: -x[1])[:8]
    datos = {"ok": not error or n > 0, "fuente": e["id"], "n": n, "alcanza_el_limite": tope,
             "cobertura": cob, "categorias": dict(top), "segundos": round(seg, 2),
             "zona": (zona or {}).get("nombre"), "error": error, "descartados": descartados,
             "parcial": parcial, "motivo": _motivo_fallo("", fallos) if parcial else None}
    lineas = ["%s: %s%d negocios en esa consulta (no se ha guardado nada)." % (
        e["id"], "al menos " if tope else "", n)]
    if n:
        lineas.append("  " + _texto_cobertura(cob, n))
        lineas.append("  Más frecuentes: " + ", ".join("%s (%d)" % kv for kv in top))
    if tope:
        lineas.append("  Hay más: sube --limite para contarlos todos.")
    if error:
        lineas.append("  La fuente falló a medias: %s" % error)
    if parcial:
        lineas.append("  resultado parcial: %s" % _motivo_fallo("", fallos))
    _emitir(args, datos, "\n".join(lineas))
    return 0


def _contar_lineas(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return sum(1 for linea in f if linea.strip())
    except OSError:
        return 0


def cmd_estado(args):
    leads = comun.dir_leads()
    fichas = comun.cargar_fichas()
    nf = len(fichas)
    crudos = {}
    for p in sorted((leads / "crudo").glob("*.jsonl")) if (leads / "crudo").is_dir() else []:
        fuente = p.name.rsplit("-", 2)[0]
        crudos.setdefault(fuente, {"ficheros": 0, "registros": 0})
        crudos[fuente]["ficheros"] += 1
        crudos[fuente]["registros"] += _contar_lineas(p)

    def con(f):
        return sum(1 for x in fichas if f(x))
    cobertura = {
        "telefono": con(lambda x: x.get("telefono")), "email": con(lambda x: x.get("email")),
        "web": con(lambda x: x.get("web")), "cif": con(lambda x: x.get("cif")),
        "decisor": con(lambda x: (x.get("decisor") or {}).get("nombre")),
    }
    etapas = {
        "buscar": bool(crudos), "fusionar": nf > 0,
        "web": con(lambda x: x.get("auditoria_web")) > 0,
        "verificar": con(lambda x: x.get("email_estado") not in ("", None, "sin-comprobar")) > 0,
        "geo": con(lambda x: x.get("lat") is not None and x.get("distancia_km") is not None) > 0,
        "puntuar": con(lambda x: x.get("puntuacion") is not None) > 0,
        "canal": con(lambda x: x.get("canal")) > 0,
    }
    if not etapas["buscar"]:
        siguiente = "cz buscar --fuente ID --zona ZONA --cat CATEGORIA   (mira «cz fuentes»)"
    elif not etapas["fusionar"]:
        siguiente = "cz fusionar"
    else:
        siguiente = next((cmd for et, _, cmd in ETAPAS_TRAS_FUSION if not etapas[et]), "cz tablero  (o cz ruta, cz llamadas)")
    pipeline = comun.leer_csv(comun.ruta("pipeline.csv"))
    exclusion = comun.leer_csv(comun.ruta("exclusion.csv"))
    intentos = comun.leer_jsonl(comun.ruta("intentos.jsonl"))
    cuenta_int = {}
    for i in intentos[-200:]:
        r = i.get("resultado", "?")
        cuenta_int[r] = cuenta_int.get(r, 0) + 1
    negocio = comun.leer_negocio()
    corrida_activa = None
    try:
        import corridas
        corrida_activa = corridas.activa()
    except Exception:
        corrida_activa = None
    datos = {
        "version": comun.VERSION, "corrida_activa": corrida_activa, "carpeta": str(leads), "negocio_md": bool(negocio),
        "crudo": crudos, "fichas": nf, "cobertura": {k: {"n": v, "pct": _pct(v, nf)} for k, v in cobertura.items()},
        "etapas": etapas, "siguiente": siguiente, "pipeline": len(pipeline), "exclusion": len(exclusion),
        "intentos_recientes": cuenta_int, "modulos": ESTADO_MODULOS,
        "fuentes": {"cargadas": sorted(CATALOGO), "con_error": ERRORES_FUENTES},
    }
    if args.json:
        print(json.dumps(datos, ensure_ascii=False, indent=2, default=str))
        return 0
    L = ["cazaleads %s · carpeta de trabajo: %s" % (comun.VERSION, leads)]
    L.append("Negocio: %s" % ("negocio.md leído" if negocio else "sin negocio.md (la skill te ayuda a crearlo)"))
    if corrida_activa:
        L.append("Corrida activa: «%s» (%s) · %d búsquedas" % (corrida_activa["nombre"], corrida_activa["id"],
                                                          len(corrida_activa.get("busquedas") or [])))
    else:
        L.append("Corrida activa: ninguna (se crea sola con la próxima búsqueda, o: cz corrida nueva \"nombre\")")
    if crudos:
        L.append("Crudo: " + ", ".join("%s %d registros" % (k, v["registros"]) for k, v in crudos.items()))
    else:
        L.append("Crudo: nada buscado todavía.")
    if nf:
        L.append("Fichas: %d  ·  con teléfono %d %%, email %d %%, web %d %%, CIF %d %%, decisor %d %%" % (
            nf, _pct(cobertura["telefono"], nf), _pct(cobertura["email"], nf), _pct(cobertura["web"], nf),
            _pct(cobertura["cif"], nf), _pct(cobertura["decisor"], nf)))
    else:
        L.append("Fichas: ninguna (falta fusionar).")
    hechas = [et for et, v in etapas.items() if v]
    faltan = [et for et, v in etapas.items() if not v]
    L.append("Etapas hechas: %s" % (", ".join(hechas) or "ninguna"))
    if faltan:
        L.append("Etapas que faltan: %s" % ", ".join(faltan))
    L.append("Pipeline: %d en seguimiento  ·  exclusión: %d" % (len(pipeline), len(exclusion)))
    if cuenta_int:
        L.append("Últimos intentos: " + ", ".join("%s %d" % kv for kv in sorted(cuenta_int.items())))
    L.append("Siguiente paso: %s" % siguiente)
    L.append("")
    L.append("Módulos:")
    for m in MODULOS:
        s = ESTADO_MODULOS.get(m, {"estado": "sin cargar"})
        if s["estado"] == "cargado":
            L.append("  %-16s cargado" % m)
        elif s["estado"] == "falta":
            L.append("  %-16s todavía no instalado" % m)
        else:
            L.append("  %-16s NO carga: %s" % (m, s.get("error", "")))
    L.append("Fuentes: %s" % (", ".join(sorted(CATALOGO)) or "ninguna instalada"))
    for er in ERRORES_FUENTES:
        L.append("  Fuente que no carga (%s): %s" % (er["fichero"], er["error"]))
    print("\n".join(L))
    return 0


# ---------------------------------------------------------------------------
# Parser y carga de módulos
# ---------------------------------------------------------------------------

class _Parser(argparse.ArgumentParser):
    """argparse que sale con 1 (uso incorrecto) en vez de 2, como pide el contrato."""

    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        raise SystemExit(1)


def _anadir_json(p):
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")


def registrar_propias(sub):
    p = sub.add_parser("fuentes", help="lista el catálogo de fuentes con su estado")
    p.add_argument("--pais", help="solo las fuentes que valen para este país (ES, PT...)")
    p.set_defaults(func=cmd_fuentes)

    p = sub.add_parser("categorias", help="términos de la taxonomía de una fuente")
    p.add_argument("--fuente", required=True, help="id de la fuente (mira «cz fuentes»)")
    p.add_argument("texto", nargs="+", help="texto libre, por ejemplo: dentista")
    p.set_defaults(func=cmd_categorias)

    for nombre, ayuda, func in (("mercado", "cuenta lo que hay sin guardar nada", cmd_mercado),
                                ("buscar", "guarda el crudo de una fuente e informa de la cobertura", cmd_buscar)):
        p = sub.add_parser(nombre, help=ayuda)
        p.add_argument("--fuente", required=True, help="id de la fuente")
        p.add_argument("--zona", help="nombre de la zona (se resuelve con Nominatim): «Zaragoza», «Delicias, Zaragoza»")
        p.add_argument("--cat", nargs="+", action="extend", metavar="C",
                       help="claves de categoría de ESA fuente (mira «cz categorias»); se pueden repetir")
        p.add_argument("--radio", type=float, metavar="KM", help="radio en km alrededor de la zona o de --lat/--lon")
        p.add_argument("--lat", type=float, help="latitud del centro (alternativa a --zona)")
        p.add_argument("--lon", type=float, help="longitud del centro")
        p.add_argument("--bbox", help="caja sur,oeste,norte,este")
        p.add_argument("--limite", type=int, default=500 if nombre == "buscar" else 2000,
                       help="máximo de registros (por defecto %(default)s)")
        p.add_argument("--texto", help="texto libre para las fuentes que buscan por palabra")
        p.add_argument("--desde", help="fecha mínima AAAA-MM-DD (fuentes con fechas)")
        p.add_argument("--hasta", help="fecha máxima AAAA-MM-DD")
        p.add_argument("--provincia")
        p.add_argument("--municipio")
        p.add_argument("--cp", help="código postal")
        p.add_argument("--pais", help="código de país de 2 letras (ES, PT...)")
        p.add_argument("--extra", action="append", metavar="k=v", help="opción propia de la fuente; se puede repetir")
        p.set_defaults(func=func)
        # Las fuentes que definen registrar(...) añaden aquí sus argumentos propios.
        if nombre == "buscar":
            ya = set()
            for fid in sorted(CATALOGO):
                reg = CATALOGO[fid].get("registrar")
                if callable(reg) and reg not in ya:
                    ya.add(reg)
                    grupo = p.add_argument_group("opciones de la fuente %s" % fid)
                    try:
                        reg(grupo)
                    except Exception as ex:
                        ERRORES_FUENTES.append({"fichero": CATALOGO[fid]["fichero"],
                                                "error": "registrar() de «%s» falló: %s" % (fid, ex)})

    p = sub.add_parser("estado", help="resumen: fichas, cobertura y qué etapas faltan")
    p.set_defaults(func=cmd_estado)


def _quitar_subparser(sub, nombre):
    sub._name_parser_map.pop(nombre, None)
    sub._choices_actions[:] = [a for a in sub._choices_actions if getattr(a, "dest", None) != nombre]


def cargar_modulos(sub):
    """Importa cada módulo de scripts/ y llama a registrar(sub). Tolera que falten o fallen."""
    ESTADO_MODULOS.clear()
    for nombre in MODULOS:
        if not (AQUI / (nombre + ".py")).exists():
            ESTADO_MODULOS[nombre] = {"estado": "falta"}
            continue
        previos = dict(sub._name_parser_map)
        try:
            mod = importlib.import_module(nombre)
            reg = getattr(mod, "registrar", None)
            if not callable(reg):
                raise AttributeError("el módulo no define registrar(sub)")
            reg(sub)
        except BaseException as e:
            for n in set(sub._name_parser_map) - set(previos):
                _quitar_subparser(sub, n)
            for n, p in previos.items():
                sub._name_parser_map[n] = p      # por si el módulo pisó una orden ya definida
            sys.modules.pop(nombre, None)
            ESTADO_MODULOS[nombre] = {"estado": "error", "error": "%s: %s" % (type(e).__name__, e)}
            continue
        for n, p in sub._name_parser_map.items():
            if n not in previos and previos.get(n) is not p:
                _anadir_json(p)
            elif n in previos and previos[n] is not p:
                sub._name_parser_map[n] = previos[n]
        ESTADO_MODULOS[nombre] = {"estado": "cargado"}


def construir_parser():
    descubrir_fuentes()
    parser = _Parser(prog="cz", description="cazaleads: contactos de negocios locales, fusionados, con canal y ruta. "
                                            "Cada orden acepta --json.",
                     formatter_class=argparse.RawDescriptionHelpFormatter,
                     epilog="Empieza por «cz estado» y «cz fuentes». Ayuda de una orden: cz <orden> --help")
    parser.add_argument("--version", action="version", version="cazaleads " + comun.VERSION)
    sub = parser.add_subparsers(dest="orden", metavar="orden", parser_class=_Parser)
    registrar_propias(sub)
    cargar_modulos(sub)
    for p in sub._name_parser_map.values():
        _anadir_json(p)
    return parser, sub


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        parser, sub = construir_parser()
    except Exception as e:
        sys.stderr.write("cz no pudo arrancar: %s\n" % e)
        if _depurar():
            traceback.print_exc()
        return 2
    # Orden conocida pero de un módulo que no está: mensaje claro en vez de «invalid choice».
    primero = next((a for a in argv if not a.startswith("-")), None)
    if primero in ORDEN_MODULO and primero not in sub._name_parser_map:
        modulo = ORDEN_MODULO[primero]
        s = ESTADO_MODULOS.get(modulo, {"estado": "falta"})
        if s["estado"] == "falta":
            print("La orden «%s» todavía no está disponible: falta el módulo %s.py." % (primero, modulo))
        else:
            print("La orden «%s» no está disponible: el módulo %s no carga (%s)." % (primero, modulo, s.get("error", "")))
        return 1
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    if not getattr(args, "func", None):
        parser.print_help()
        return 1
    try:
        codigo = args.func(args)
    except KeyboardInterrupt:
        print("Interrumpido.")
        return 1
    except Exception as e:
        if _depurar():
            traceback.print_exc()
        return _fallo(args, "Algo falló en «%s»: %s: %s" % (args.orden, type(e).__name__, e), 2)
    return int(codigo or 0)


if __name__ == "__main__":
    sys.exit(main())
