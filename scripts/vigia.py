#!/usr/bin/env python3
"""cazaleads · vigia.py: el modo vigía, «trae solo lo nuevo».

Qué hace
    Vuelve a lanzar las búsquedas guardadas en leads/busquedas.json contra las fuentes de fuentes/
    (borme, bdns, osm, overture...), compara con lo que ya se vio en leads/vigia.db (sqlite3) y escribe
    leads/salida/novedades-<fecha>.md con tres listas: NUEVO, CAMBIADO y DESAPARECIDO. No envía
    avisos ni mensajes de ningún tipo: solo escribe ese fichero. Se puede lanzar a mano o desde un
    cron/launchd/rutina que solo lea el markdown.

Uso
    python3 scripts/cz.py vigia [--fuentes borme,bdns,osm,overture] [--desde AAAA-MM-DD]
                                [--busquedas FICHERO] [--limite N] [--json]

    leads/busquedas.json es una lista de consultas con el mismo formato que el contrato §5 más la
    clave «fuente» (y, si quieres, «nombre»). Las apunta «cz buscar»; también se pueden escribir a
    mano. Ejemplo:
        [
          {"nombre": "Constituciones en Segovia", "fuente": "borme", "provincia": "Segovia"},
          {"nombre": "Dentistas de Zaragoza", "fuente": "osm", "zona": "Zaragoza", "categorias": ["dentist"]}
        ]
    «zona» puede ser el nombre (se resuelve con Nominatim, con caché) o el diccionario de resolver_zona.
    Desde Python: vigia.apuntar_busqueda({...}) añade una consulta sin duplicarla.

    Base de datos (leads/vigia.db, solo biblioteca estándar):
        cursor(clave PK, fuente, valor, actualizado, fallos, reintentar_tras, ultimo_error)
        ficha(id, busqueda, fuente, hash, estado, primera_vez, ultima_vez, no_visto, reintentar_tras, json)
        evento(id PK, ficha_id, busqueda, tipo, fecha, detalle)         tipo: nuevo | cambiado | desaparecido

    Reglas (ficha fuentes-hueco-vigia-clientes-parecidos.md §3):
      - Fuentes con ventana de fechas (borme, bdns): el cursor es la fecha del último sondeo bueno y
        el siguiente arranca ese día menos uno (los datos llegan con retraso y se corrigen). Solo
        pueden dar «nuevo» o «cambiado»; nunca «desaparecido», porque lo que sale de la ventana no
        ha desaparecido de verdad.
      - Fuentes de foto completa (osm, overture, directorios...): si el sondeo fue completo (sin fallo
        y sin cortar por el límite), cada ficha no vista suma 1 a no_visto y a la segunda vez seguida
        pasa a «desaparecido». Un sondeo con fallo o cortado NO cuenta y no mueve nada.
      - Si una fuente falla, el cursor no avanza y se anota «reintentar más tarde» con espera
        creciente (1, 2, 4... hasta 30 días, solo informativa: a mano se puede relanzar siempre).
      - El hash ignora lo trivial (fechas de captura, check_date, version, usuario...), así que una
        edición menor en OpenStreetMap no es un «cambiado».

    Privacidad: no se guarda ningún nombre de persona (se quita «decisor» y cualquier clave de
    usuario) y, como la BDNS ya filtra personas físicas en su fuente, aquí tampoco entran.

    Variables: CAZALEADS_DIR, CAZALEADS_FUENTES_EXTRA (carpetas extra de fuentes, para pruebas).
    Códigos de salida: 0 hubo sondeo útil, 2 todas las fuentes fallaron, 1 el uso es incorrecto.

De qué ficha sale cada idea
    - fuentes-hueco-vigia-clientes-parecidos.md §3: SQLite con cursor/ficha/evento, estados, hash sin
      campos volátiles, regla de 2 sondeos completos para «desaparecido», sin desaparición en
      fuentes con ventana, «reintentar más tarde» con espera 2^fallos días (tope 30), cursor que no
      avanza si la fuente falla, y que la skill solo escribe un markdown (sin canal de salida).
    - fuentes-hueco-vigia-clientes-parecidos.md §2.1 y §2.3: BORME sin boletín en fin de semana no
      es un error; BDNS llega con retraso, de ahí el solape de un día.
    - fuentes-hueco-vigia-clientes-parecidos.md §6: no guardar nombres de personas; Overpass a veces
      está lleno y las ediciones triviales no son novedades.
    - contratos.md §0, §5 y §6: consulta común, fuentes importadas dinámicamente desde fuentes/ como
      hace cz.py, fallo no es vacío (intentos.jsonl) y códigos de salida.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import sqlite3
import sys
import time
import datetime

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import comun  # noqa: E402

FUENTES_DEFECTO = ("borme", "bdns", "osm", "overture")
# Fuentes que se consultan por ventana de fechas: nunca marcan «desaparecido».
VENTANA = {"borme", "bdns"}
LIMITE_DEFECTO = 1000
MAX_SIN_VER = 2            # sondeos completos seguidos sin verse => desaparecido
TOPE_ESPERA_DIAS = 30
SOLAPE_DIAS = 1
MAX_FILAS_SECCION = 300

# Campos del registro crudo que cuentan para saber si algo cambió.
CAMPOS_HASH = ("nombre", "razon_social", "nif", "direccion", "cp", "municipio", "provincia", "ccaa", "pais",
               "telefono_1", "telefono_2", "email", "web", "redes", "categoria", "categoria_fuente",
               "horario", "es_persona_fisica", "lat", "lon", "extra")
# Claves que cambian sin que el negocio cambie, o que identifican a personas.
VOLATIL = {"timestamp", "version", "changeset", "check_date", "survey:date", "last_edit", "user", "uid",
           "usuario", "fecha_captura", "decisor", "edad", "dias", "check_date:opening_hours"}

SQL = """
CREATE TABLE IF NOT EXISTS cursor(
  clave TEXT PRIMARY KEY, fuente TEXT, valor TEXT, actualizado TEXT,
  fallos INTEGER DEFAULT 0, reintentar_tras TEXT, ultimo_error TEXT);
CREATE TABLE IF NOT EXISTS ficha(
  id TEXT, busqueda TEXT, fuente TEXT, hash TEXT, estado TEXT, primera_vez TEXT, ultima_vez TEXT,
  no_visto INTEGER DEFAULT 0, reintentar_tras TEXT, json TEXT, PRIMARY KEY(id, busqueda));
CREATE TABLE IF NOT EXISTS evento(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ficha_id TEXT, busqueda TEXT, tipo TEXT, fecha TEXT, detalle TEXT);
CREATE INDEX IF NOT EXISTS evento_fecha ON evento(fecha);
"""

AYUDA_BUSQUEDAS = (
    "Todavía no hay búsquedas guardadas, así que el vigía no tiene qué repetir.\n"
    "Crea el fichero %(ruta)s con una lista de consultas (el mismo formato de consulta de contratos.md §5, "
    "más la clave «fuente»). Por ejemplo:\n"
    "  [\n"
    "    {\"nombre\": \"Constituciones en Segovia\", \"fuente\": \"borme\", \"provincia\": \"Segovia\"},\n"
    "    {\"nombre\": \"Dentistas de Zaragoza\", \"fuente\": \"osm\", \"zona\": \"Zaragoza\", \"categorias\": [\"dentist\"]}\n"
    "  ]\n"
    "«cz buscar» las apunta ahí solo (también se puede escribir a mano o con vigia.apuntar_busqueda()). "
    "Luego vuelve a lanzar «cz vigia»."
)


# ---------------------------------------------------------------------------
# Fuentes (importadas dinámicamente desde fuentes/, como hace cz.py)
# ---------------------------------------------------------------------------

def _carpetas_fuentes():
    carpetas = [comun.raiz_skill() / "fuentes"]
    for extra in (os.environ.get("CAZALEADS_FUENTES_EXTRA") or "").split(os.pathsep):
        if extra.strip():
            carpetas.append(pathlib.Path(extra.strip()).expanduser())
    return carpetas


def descubrir_fuentes():
    """-> ({id: {"meta", "buscar", "fichero"}}, [errores]). Una fuente que no importa no tumba a las demás."""
    catalogo, errores = {}, []
    for carpeta in _carpetas_fuentes():
        if not carpeta.is_dir():
            continue
        for fichero in sorted(carpeta.glob("*.py")):
            if fichero.name.startswith("_"):
                continue
            nombre_mod = "vigia_fuente_%s_%s" % (fichero.stem, hashlib.sha1(str(fichero).encode()).hexdigest()[:6])
            try:
                spec = importlib.util.spec_from_file_location(nombre_mod, str(fichero))
                mod = importlib.util.module_from_spec(spec)
                sys.modules[nombre_mod] = mod
                spec.loader.exec_module(mod)
            except BaseException as e:
                sys.modules.pop(nombre_mod, None)
                errores.append({"fichero": fichero.name, "error": "%s: %s" % (type(e).__name__, e)})
                continue
            definidas = []
            if isinstance(getattr(mod, "FUENTES", None), dict):
                for fid, d in mod.FUENTES.items():
                    if isinstance(d, dict) and callable(d.get("buscar")):
                        definidas.append((fid, d.get("META") or {}, d["buscar"]))
            elif isinstance(getattr(mod, "META", None), dict) and callable(getattr(mod, "buscar", None)):
                definidas.append((mod.META.get("id") or fichero.stem, mod.META, mod.buscar))
            else:
                errores.append({"fichero": fichero.name, "error": "no define META y buscar, ni un diccionario FUENTES"})
                continue
            for fid, meta, buscar in definidas:
                if fid in catalogo:
                    errores.append({"fichero": fichero.name,
                                    "error": "la fuente «%s» ya la define %s" % (fid, catalogo[fid]["fichero"])})
                    continue
                catalogo[fid] = {"id": fid, "meta": dict(meta), "buscar": buscar, "fichero": fichero.name}
    return catalogo, errores


# ---------------------------------------------------------------------------
# Búsquedas guardadas
# ---------------------------------------------------------------------------

def ruta_busquedas():
    return comun.ruta("busquedas.json")


def _leer_json(path):
    with open(str(path), "r", encoding="utf-8") as f:
        return json.load(f)


def cargar_busquedas(path=None):
    """-> (lista_de_consultas, error|None). error==«no existe» si falta el fichero."""
    p = pathlib.Path(path) if path else ruta_busquedas()
    if not p.exists():
        return [], "no existe"
    try:
        datos = _leer_json(p)
    except (OSError, ValueError) as e:
        return [], "no se puede leer %s: %s" % (p, e)
    if isinstance(datos, dict):
        datos = datos.get("busquedas")
    if not isinstance(datos, list):
        return [], "%s debe ser una lista de consultas (o {\"busquedas\": [...]})" % p
    out = []
    for q in datos:
        if isinstance(q, dict) and str(q.get("fuente") or "").strip():
            out.append(q)
    return out, None


def id_busqueda(q):
    """Identificador estable de una búsqueda (ignora nombre y límite)."""
    base = {k: v for k, v in q.items() if k not in ("nombre", "limite")}
    return comun.id_estable(json.dumps(base, sort_keys=True, ensure_ascii=False, default=str))


def apuntar_busqueda(consulta, path=None):
    """Añade una consulta (con clave «fuente») a busquedas.json si no estaba. -> True si se añadió."""
    if not isinstance(consulta, dict) or not consulta.get("fuente"):
        raise ValueError("la consulta necesita la clave «fuente»")
    p = pathlib.Path(path) if path else ruta_busquedas()
    actuales, err = cargar_busquedas(p)
    if err and err != "no existe":
        raise ValueError(err)
    ids = {id_busqueda(q) for q in actuales}
    if id_busqueda(consulta) in ids:
        return False
    actuales.append(consulta)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(actuales, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(p))
    return True


# ---------------------------------------------------------------------------
# Limpieza y hash
# ---------------------------------------------------------------------------

def _limpiar(v):
    """Copia sin claves volátiles ni de personas, a cualquier profundidad."""
    if isinstance(v, dict):
        return {k: _limpiar(x) for k, x in v.items()
                if k not in VOLATIL and not str(k).startswith("_") and x not in (None, "", [], {})}
    if isinstance(v, (list, tuple)):
        return [_limpiar(x) for x in v]
    if isinstance(v, float):
        return round(v, 5)
    return v


def reducir(registro):
    """Registro crudo -> lo que se guarda en vigia.db (sin personas, sin volátiles)."""
    return _limpiar(registro)


def hash_ficha(registro):
    base = {k: _limpiar(registro.get(k)) for k in CAMPOS_HASH if registro.get(k) not in (None, "", [], {})}
    return hashlib.sha1(json.dumps(base, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def diferencias(viejo, nuevo):
    """Lista legible de campos que cambiaron entre dos registros reducidos."""
    out = []
    for k in CAMPOS_HASH:
        a, b = _limpiar(viejo.get(k)), _limpiar(nuevo.get(k))
        if k == "extra" and isinstance(a, dict) and isinstance(b, dict):
            for kk in sorted(set(a) | set(b)):
                if a.get(kk) != b.get(kk):
                    out.append("%s.%s: %s -> %s" % (k, kk, _corto(a.get(kk)), _corto(b.get(kk))))
        elif a != b:
            out.append("%s: %s -> %s" % (k, _corto(a), _corto(b)))
    return out


def _corto(v, n=80):
    if v in (None, "", [], {}):
        return "(vacío)"
    s = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, sort_keys=True, default=str)
    return s if len(s) <= n else s[:n - 1] + "…"


# ---------------------------------------------------------------------------
# Base de datos
# ---------------------------------------------------------------------------

def abrir_db(path=None):
    p = pathlib.Path(path) if path else comun.ruta("vigia.db")
    db = sqlite3.connect(str(p))
    db.executescript(SQL)
    return db


def _evento(db, ficha_id, busqueda, tipo, hoy, detalle):
    db.execute("INSERT INTO evento(ficha_id, busqueda, tipo, fecha, detalle) VALUES (?,?,?,?,?)",
               (ficha_id, busqueda, tipo, hoy, json.dumps(detalle, ensure_ascii=False, default=str)))


def _resumen(r):
    return {"nombre": r.get("nombre") or "", "direccion": r.get("direccion") or "",
            "municipio": r.get("municipio") or "", "categoria": r.get("categoria") or "",
            "url": r.get("url_fuente") or "", "fuente": r.get("fuente") or ""}


def sincronizar(db, busqueda, fuente, items, completo, hoy):
    """Compara items {id: registro} con lo visto. -> {"nuevo": n, "cambiado": n, "desaparecido": n, "igual": n}."""
    cuenta = {"nuevo": 0, "cambiado": 0, "desaparecido": 0, "igual": 0}
    vistos = set()
    for id_, reg in items.items():
        vistos.add(id_)
        red = reducir(reg)
        nh = hash_ficha(reg)
        fila = db.execute("SELECT hash, estado, json FROM ficha WHERE id=? AND busqueda=?", (id_, busqueda)).fetchone()
        if fila is None:
            db.execute("INSERT INTO ficha(id, busqueda, fuente, hash, estado, primera_vez, ultima_vez, no_visto, json)"
                       " VALUES (?,?,?,?,?,?,?,0,?)",
                       (id_, busqueda, fuente, nh, "nuevo", hoy, hoy, json.dumps(red, ensure_ascii=False, default=str)))
            _evento(db, id_, busqueda, "nuevo", hoy, dict(_resumen(reg)))
            cuenta["nuevo"] += 1
        elif fila[1] == "desaparecido":
            db.execute("UPDATE ficha SET hash=?, estado='nuevo', ultima_vez=?, no_visto=0, json=? WHERE id=? AND busqueda=?",
                       (nh, hoy, json.dumps(red, ensure_ascii=False, default=str), id_, busqueda))
            d = dict(_resumen(reg))
            d["nota"] = "vuelve a aparecer tras haber desaparecido"
            _evento(db, id_, busqueda, "nuevo", hoy, d)
            cuenta["nuevo"] += 1
        elif fila[0] != nh:
            try:
                viejo = json.loads(fila[2] or "{}")
            except ValueError:
                viejo = {}
            d = dict(_resumen(reg))
            d["cambios"] = diferencias(viejo, red)
            db.execute("UPDATE ficha SET hash=?, estado='cambiado', ultima_vez=?, no_visto=0, json=? WHERE id=? AND busqueda=?",
                       (nh, hoy, json.dumps(red, ensure_ascii=False, default=str), id_, busqueda))
            _evento(db, id_, busqueda, "cambiado", hoy, d)
            cuenta["cambiado"] += 1
        else:
            db.execute("UPDATE ficha SET estado='igual', ultima_vez=?, no_visto=0 WHERE id=? AND busqueda=?",
                       (hoy, id_, busqueda))
            cuenta["igual"] += 1
    if completo:
        for id_, js in db.execute("SELECT id, json FROM ficha WHERE busqueda=? AND estado!='desaparecido'",
                                  (busqueda,)).fetchall():
            if id_ in vistos:
                continue
            db.execute("UPDATE ficha SET no_visto=no_visto+1 WHERE id=? AND busqueda=?", (id_, busqueda))
            n = db.execute("SELECT no_visto FROM ficha WHERE id=? AND busqueda=?", (id_, busqueda)).fetchone()[0]
            if n >= MAX_SIN_VER:
                db.execute("UPDATE ficha SET estado='desaparecido' WHERE id=? AND busqueda=?", (id_, busqueda))
                try:
                    r = json.loads(js or "{}")
                except ValueError:
                    r = {}
                d = dict(_resumen(r))
                d["nota"] = "no se ha visto en %d sondeos completos seguidos" % n
                _evento(db, id_, busqueda, "desaparecido", hoy, d)
                cuenta["desaparecido"] += 1
    db.commit()
    return cuenta


# ---------------------------------------------------------------------------
# Cursor y reintentos
# ---------------------------------------------------------------------------

def _clave_cursor(fuente, busqueda):
    return "%s:%s" % (fuente, busqueda)


def leer_cursor(db, fuente, busqueda):
    f = db.execute("SELECT valor, fallos, reintentar_tras, ultimo_error FROM cursor WHERE clave=?",
                   (_clave_cursor(fuente, busqueda),)).fetchone()
    if not f:
        return {"valor": "", "fallos": 0, "reintentar_tras": "", "ultimo_error": ""}
    return {"valor": f[0] or "", "fallos": f[1] or 0, "reintentar_tras": f[2] or "", "ultimo_error": f[3] or ""}


def guardar_cursor_ok(db, fuente, busqueda, valor, hoy):
    db.execute("INSERT OR REPLACE INTO cursor(clave, fuente, valor, actualizado, fallos, reintentar_tras, ultimo_error)"
               " VALUES (?,?,?,?,0,'','')", (_clave_cursor(fuente, busqueda), fuente, valor, hoy))
    db.commit()


def guardar_fallo(db, fuente, busqueda, motivo, hoy):
    """El cursor NO avanza; se apunta cuándo reintentar (1, 2, 4... días, tope 30)."""
    previo = leer_cursor(db, fuente, busqueda)
    fallos = previo["fallos"] + 1
    espera = min(2 ** (fallos - 1), TOPE_ESPERA_DIAS)
    tras = (datetime.date.fromisoformat(hoy) + datetime.timedelta(days=espera)).isoformat()
    db.execute("INSERT OR REPLACE INTO cursor(clave, fuente, valor, actualizado, fallos, reintentar_tras, ultimo_error)"
               " VALUES (?,?,?,?,?,?,?)",
               (_clave_cursor(fuente, busqueda), fuente, previo["valor"], hoy, fallos, tras, str(motivo)[:300]))
    db.execute("UPDATE ficha SET reintentar_tras=? WHERE busqueda=? AND estado!='desaparecido'", (tras, busqueda))
    db.commit()
    return tras


# ---------------------------------------------------------------------------
# Un sondeo
# ---------------------------------------------------------------------------

def _fecha(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _leer_intentos():
    try:
        return comun.leer_jsonl(comun.ruta("intentos.jsonl"))
    except Exception:
        return []


def _veredicto(antes, fuente):
    """Lo que dice el último intento anotado por la fuente desde «antes» (nº de líneas del libro).
    -> (resultado|None, motivo). Un error al que sigue un hit (p. ej. Overpass cambia de servidor) no es un fallo."""
    ultimo = None
    for i in _leer_intentos()[antes:]:
        if i.get("fuente") == fuente and i.get("resultado") in ("hit", "miss", "error", "muro", "sin_clave", "no_aplica"):
            ultimo = i
    if not ultimo:
        return None, ""
    return ultimo["resultado"], ultimo.get("motivo") or ultimo["resultado"]


def _preparar_consulta(q, desde, limite, es_ventana, cursor_valor, hoy):
    """Consulta lista para la fuente. -> (consulta, error|None)."""
    c = {k: v for k, v in q.items() if k not in ("fuente", "nombre")}
    if isinstance(c.get("zona"), str):
        z = comun.resolver_zona(c["zona"], c.get("pais"))
        if not z:
            return None, "no pude resolver la zona «%s» (no existe o no hay red)" % c["zona"]
        c["zona"] = z
    c["limite"] = int(c.get("limite") or limite)
    if desde:
        c["desde"] = desde
    elif es_ventana:
        cur = _fecha(cursor_valor)
        if cur:
            c["desde"] = (cur - datetime.timedelta(days=SOLAPE_DIAS)).isoformat()
    if es_ventana:
        c.setdefault("hasta", hoy)
    return c, None


def sondear(db, catalogo, q, desde, limite, hoy):
    """Lanza una búsqueda guardada y la sincroniza. -> dict con el resultado para el informe."""
    fuente = str(q["fuente"]).strip()
    bid = id_busqueda(q)
    nombre = q.get("nombre") or "%s (%s)" % (fuente, bid)
    res = {"busqueda": bid, "nombre": nombre, "fuente": fuente, "estado": "", "motivo": "", "n": 0,
           "completo": False, "nuevo": 0, "cambiado": 0, "desaparecido": 0, "igual": 0, "desde": ""}
    ent = catalogo.get(fuente)
    if not ent:
        res.update(estado="fallo", motivo="no conozco la fuente «%s» (mira «cz fuentes»)" % fuente)
        return res
    faltan = [v for v in (ent["meta"].get("requiere") or []) if not os.environ.get(v)]
    if faltan:
        comun.anotar_intento("vigia", fuente, "sin_clave", "falta la variable de entorno %s" % ", ".join(faltan))
        res.update(estado="fallo", motivo="falta la variable de entorno %s" % ", ".join(faltan))
        guardar_fallo(db, fuente, bid, res["motivo"], hoy)
        return res
    es_ventana = bool(q.get("ventana")) if "ventana" in q else fuente in VENTANA
    cur = leer_cursor(db, fuente, bid)
    consulta, err = _preparar_consulta(q, desde, limite, es_ventana, cur["valor"], hoy)
    if err:
        res.update(estado="fallo", motivo=err)
        guardar_fallo(db, fuente, bid, err, hoy)
        return res
    consulta.pop("ventana", None)
    res["desde"] = consulta.get("desde", "")
    lim = consulta["limite"]
    antes = len(_leer_intentos())
    items, excepcion = {}, None
    try:
        for r in (ent["buscar"](consulta) or []):
            if not isinstance(r, dict) or not str(r.get("nombre") or "").strip() or not str(r.get("id_fuente") or "").strip():
                continue
            r.setdefault("fuente", fuente)
            items["%s:%s" % (fuente, r["id_fuente"])] = r
            if len(items) >= lim:
                break
    except Exception as e:
        excepcion = "%s: %s" % (type(e).__name__, e)
        comun.anotar_intento("vigia", fuente, "error", excepcion, len(items))
    veredicto, motivo_v = _veredicto(antes, fuente)
    if excepcion:
        motivo = excepcion
    elif veredicto in ("error", "muro", "sin_clave"):
        motivo = motivo_v
    else:
        motivo = ""
    cortado = len(items) >= lim
    omitida = (not items) and veredicto == "no_aplica"
    res["n"] = len(items)
    if motivo:
        # lo que haya llegado es verdad (puede dar «nuevo»), pero ni avanza el cursor ni cuenta para desaparecer
        c = sincronizar(db, bid, fuente, items, False, hoy)
        res.update(c)
        tras = guardar_fallo(db, fuente, bid, motivo, hoy)
        res.update(estado="fallo", motivo="%s (reintentar a partir del %s)" % (motivo, tras))
        return res
    if omitida:
        res.update(estado="omitida", motivo=motivo_v or "la fuente no aplica a esta consulta")
        return res
    completo = (not es_ventana) and not cortado
    c = sincronizar(db, bid, fuente, items, completo, hoy)
    res.update(c)
    res["completo"] = completo
    res["estado"] = "cortado" if cortado else "ok"
    if cortado:
        res["motivo"] = "se llegó al límite de %d registros: no cuenta como sondeo completo (sube --limite)" % lim
    if not cortado:          # un sondeo cortado por el límite no mueve el cursor: se vuelve a pedir lo mismo
        previo = _fecha(cur["valor"])
        hoy_d = _fecha(hoy)
        guardar_cursor_ok(db, fuente, bid, (max(previo, hoy_d) if previo else hoy_d).isoformat(), hoy)
    return res


# ---------------------------------------------------------------------------
# Informe
# ---------------------------------------------------------------------------

def _celda(s):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s.replace("|", "/")


def _eventos_del_dia(db, hoy):
    out = {"nuevo": [], "cambiado": [], "desaparecido": []}
    for ficha_id, busqueda, tipo, detalle in db.execute(
            "SELECT ficha_id, busqueda, tipo, detalle FROM evento WHERE fecha=? ORDER BY id", (hoy,)):
        try:
            d = json.loads(detalle or "{}")
        except ValueError:
            d = {}
        if tipo in out:
            out[tipo].append((ficha_id, busqueda, d))
    return out


def escribir_informe(db, resultados, hoy, fichero=None):
    """Escribe salida/novedades-<fecha>.md con todo lo ocurrido hoy. -> ruta."""
    ruta = pathlib.Path(fichero) if fichero else comun.ruta("salida", "novedades-%s.md" % hoy)
    nombres = {}
    for q in db.execute("SELECT DISTINCT busqueda FROM evento WHERE fecha=?", (hoy,)):
        nombres[q[0]] = q[0]
    for r in resultados:
        nombres[r["busqueda"]] = r["nombre"]
    ev = _eventos_del_dia(db, hoy)
    L = ["# Novedades del vigía · %s" % hoy, "",
         "Nuevo %d · Cambiado %d · Desaparecido %d. Este fichero solo se escribe: no se ha enviado nada a nadie."
         % (len(ev["nuevo"]), len(ev["cambiado"]), len(ev["desaparecido"])), ""]

    def seccion(titulo, tipo, vacio):
        L.append("## %s (%d)" % (titulo, len(ev[tipo])))
        L.append("")
        filas = ev[tipo]
        if not filas:
            L.extend([vacio, ""])
            return
        por_busqueda = {}
        for fid, b, d in filas:
            por_busqueda.setdefault(b, []).append((fid, d))
        mostradas = 0
        for b, lista in por_busqueda.items():
            L.append("### %s" % _celda(nombres.get(b, b)))
            L.append("")
            L.append("| Negocio | Dónde | Categoría | Detalle | Fuente |")
            L.append("|---|---|---|---|---|")
            for fid, d in lista:
                if mostradas >= MAX_FILAS_SECCION:
                    break
                mostradas += 1
                donde = ", ".join(x for x in (d.get("direccion"), d.get("municipio")) if x)
                if tipo == "cambiado":
                    det = "; ".join(d.get("cambios") or [])
                else:
                    det = d.get("nota") or ""
                enlace = ("[%s](%s)" % (_celda(d.get("fuente")), d["url"])) if d.get("url") else _celda(d.get("fuente"))
                L.append("| %s | %s | %s | %s | %s |" % (_celda(d.get("nombre")), _celda(donde), _celda(d.get("categoria")),
                                                         _celda(det), enlace))
            L.append("")
        if len(filas) > mostradas:
            L.append("… y %d más; están todos en vigia.db (tabla evento)." % (len(filas) - mostradas))
            L.append("")

    seccion("Nuevo", "nuevo", "Nada nuevo desde el último sondeo.")
    seccion("Cambiado", "cambiado", "Ningún negocio ha cambiado de datos.")
    seccion("Desaparecido", "desaparecido",
            "Nada ha desaparecido (hacen falta 2 sondeos completos seguidos sin verlo).")
    L.append("## Estado de los sondeos de esta pasada")
    L.append("")
    if resultados:
        L.append("| Búsqueda | Fuente | Estado | Registros | Desde | Detalle |")
        L.append("|---|---|---|---|---|---|")
        for r in resultados:
            L.append("| %s | %s | %s | %d | %s | %s |" % (_celda(r["nombre"]), r["fuente"], r["estado"], r["n"],
                                                        r["desde"] or "-", _celda(r["motivo"])))
    else:
        L.append("No se sondeó nada en esta pasada.")
    L.append("")
    fallidas = [r for r in resultados if r["estado"] == "fallo"]
    if fallidas:
        L.append("Las fuentes que fallaron no avanzaron su cursor: la próxima pasada vuelve a pedir lo mismo.")
        L.append("")
    L.append("Datos de BORME y BDNS: reutilización con cita de la fuente; la BDNS puede corregir datos "
             "después de publicarlos. OpenStreetMap: © colaboradores de OpenStreetMap (ODbL).")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text("\n".join(L) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(ruta))
    return ruta


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def ejecutar(fuentes, desde=None, limite=LIMITE_DEFECTO, busquedas=None, hoy=None):
    """Lógica de la orden, sin imprimir. -> dict (con "ok", "codigo" y, si procede, "informe")."""
    hoy = hoy or comun.hoy()
    lista, err = cargar_busquedas(busquedas)
    if err == "no existe":
        return {"ok": False, "codigo": 1, "error": AYUDA_BUSQUEDAS % {"ruta": busquedas or ruta_busquedas()}}
    if err:
        return {"ok": False, "codigo": 1, "error": err}
    if not lista:
        return {"ok": False, "codigo": 1, "error": AYUDA_BUSQUEDAS % {"ruta": busquedas or ruta_busquedas()}}
    elegidas = [q for q in lista if str(q["fuente"]).strip() in fuentes]
    if not elegidas:
        hay = sorted({str(q["fuente"]) for q in lista})
        return {"ok": False, "codigo": 1,
                "error": "Ninguna búsqueda guardada usa las fuentes pedidas (%s). Las guardadas son de: %s."
                         % (", ".join(sorted(fuentes)), ", ".join(hay))}
    catalogo, errores = descubrir_fuentes()
    db = abrir_db()
    resultados = []
    try:
        for i, q in enumerate(elegidas):
            if i:
                time.sleep(0.5)
            resultados.append(sondear(db, catalogo, q, desde, limite, hoy))
        informe = escribir_informe(db, resultados, hoy)
    finally:
        db.close()
    utiles = [r for r in resultados if r["estado"] in ("ok", "cortado")]
    tot = {k: sum(r[k] for r in resultados) for k in ("nuevo", "cambiado", "desaparecido", "igual")}
    return {"ok": bool(utiles), "codigo": 0 if utiles else 2, "informe": str(informe), "totales": tot,
            "sondeos": resultados, "errores_fuentes": errores, "fecha": hoy}


def cmd_vigia(args):
    def fallo(msg, cod):
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
        else:
            print(msg)
        return cod
    fuentes = [f.strip() for f in (args.fuentes or ",".join(FUENTES_DEFECTO)).split(",") if f.strip()]
    if not fuentes:
        return fallo("--fuentes espera una lista separada por comas, por ejemplo borme,bdns,osm,overture.", 1)
    if args.desde and not _fecha(args.desde):
        return fallo("--desde espera una fecha AAAA-MM-DD y recibí «%s»." % args.desde, 1)
    if args.limite is not None and args.limite < 1:
        return fallo("--limite espera un número positivo.", 1)
    r = ejecutar(set(fuentes), args.desde, args.limite or LIMITE_DEFECTO, args.busquedas)
    if "informe" not in r:
        return fallo(r["error"], r["codigo"])
    if getattr(args, "json", False):
        print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
        return r["codigo"]
    t = r["totales"]
    print("Vigía del %s: %d nuevos, %d cambiados, %d desaparecidos (%d sin cambios)." % (
        r["fecha"], t["nuevo"], t["cambiado"], t["desaparecido"], t["igual"]))
    for s in r["sondeos"]:
        extra = (" · " + s["motivo"]) if s["motivo"] else ""
        print("  %-9s %-9s %-34s %4d registros%s" % (s["estado"], s["fuente"], s["nombre"][:34], s["n"], extra))
    for e in r["errores_fuentes"]:
        print("  No se pudo cargar la fuente %s: %s" % (e["fichero"], e["error"]))
    print("Informe: %s" % r["informe"])
    if r["codigo"] == 2:
        print("Ninguna fuente respondió: el cursor no se ha movido, vuelve a probar más tarde.")
    return r["codigo"]


def registrar(sub):
    p = sub.add_parser("vigia", help="vuelve a lanzar las búsquedas guardadas y escribe solo lo nuevo, cambiado o desaparecido",
                       description="Repite las búsquedas de leads/busquedas.json, compara con lo visto (leads/vigia.db) y "
                                   "escribe leads/salida/novedades-<fecha>.md. No envía nada.")
    p.add_argument("--fuentes", help="fuentes a vigilar, separadas por comas (por defecto borme,bdns,osm,overture)")
    p.add_argument("--desde", help="fecha AAAA-MM-DD desde la que mirar (por defecto, el cursor de cada búsqueda)")
    p.add_argument("--busquedas", metavar="FICHERO", help="fichero de búsquedas (por defecto leads/busquedas.json)")
    p.add_argument("--limite", type=int, help="máximo de registros por búsqueda (por defecto %d)" % LIMITE_DEFECTO)
    if "--json" not in p._option_string_actions:
        p.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    p.set_defaults(func=cmd_vigia)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="vigia", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="orden")
    registrar(sub)
    args = parser.parse_args(["vigia"] + list(sys.argv[1:] if argv is None else argv))
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
