#!/usr/bin/env python3
"""cazaleads · conocidos.py: la lista de cercanía. Gente que conoces y el negocio al que te lleva, en el
mismo seguimiento que los negocios que salen de las fuentes.

Qué hace
    La lista de cercanía son las personas que conoces y que te acercan a un negocio: el dueño, alguien
    que conoce al dueño, o alguien que conoce a alguien que lo conoce. Este módulo las mete en el
    seguimiento sin pasar por ninguna fuente ni por la puntuación:
      - cada entrada se guarda como un registro dado a mano en leads/crudo/conocidos-<fecha>.jsonl (igual
        que «cz importar --como leads») y se fusiona: si ese negocio ya había salido de un mapa o un
        registro, queda UNA sola ficha con su teléfono y su dirección y con tu contacto apuntado;
      - la ficha lleva «conocido»: {contacto, grado, presenta, dueno, nota};
      - todas entran en la corrida «Lista de cercanía», para comparar cómo van tus conocidos frente a
        los negocios en frío («cz corrida resumen --todas»);
      - entran directamente al seguimiento (pipeline) con una primera acción escrita en llano («Hablar
        con Ana…», «Pedir a Luis que te presente…»), repartidas por días;
      - si no sabes aún qué negocio es, la entrada se llama «Por concretar (vía …)» y se concreta después.
    No envía nada, no busca nada en la red y no adivina datos: guarda lo que le dices.

    Datos de personas: aquí sí hay nombres de gente (los tuyos). Se guarda lo mínimo: cómo la llamas tú y
    qué relación tiene con el negocio, y solo en tu ordenador. Al exportar a otra herramienta esos nombres
    no salen: las entradas sin concretar se quedan fuera y la primera acción se cambia por una frase neutra.
    Conocer a alguien no se apunta como «relación previa» (eso es haber sido cliente): no abre el email ni
    el WhatsApp como canal. Si alguien pide que no le contactes, funciona igual que con cualquier negocio.

Uso
    python3 scripts/cz.py conocidos                                  # la lista, con el estado de cada uno
    python3 scripts/cz.py conocidos --contacto "Ana, mi prima" --negocio "Peluquería Ana" --municipio Getafe
    python3 scripts/cz.py conocidos --contacto "Luis, mi cuñado" --grado 2 --negocio "Taller Ruiz" --dueno "Marta"
    python3 scripts/cz.py conocidos --contacto "Pepe, del gimnasio" --grado 3        # negocio por concretar
    python3 scripts/cz.py conocidos cz_ab12cd34ef --negocio "Clínica Sol" --telefono "952 00 00 01"   # concretar
    python3 scripts/cz.py conocidos --lote lista.json                # varios de golpe («-» = stdin)
    Todas aceptan --json. Códigos: 0 hubo resultado, 1 uso incorrecto, 2 falló la fusión.

    Una entrada (dict): {"contacto" (obligatorio; alias «presenta»), "negocio"?, "grado"? (1 es el dueño,
    2 conoce al dueño, 3 conoce a alguien que lo conoce; también en llano), "dueno"?, "telefono"?,
    "municipio"?, "direccion"?, "categoria"?, "web"?, "nota"?}.

De qué ficha sale cada idea
    - contratos.md §9 (corridas, eventos, una sola puerta para el estado) y §10 (esta lista).
    - pipeline.py: «importar --como leads» ya metía listas propias como crudo con procedencia; aquí igual.
    - Decisión de producto del 23-nov-2026 (contratos §8.11): cazaleads es el único sitio donde el usuario
      apunta sus negocios, también los conocidos. No sale de ninguna ficha de investigación.
"""
import argparse
import datetime
import json
import pathlib
import re
import sys

_AQUI = pathlib.Path(__file__).resolve().parent
if str(_AQUI) not in sys.path:
    sys.path.insert(0, str(_AQUI))
import comun  # noqa: E402
import corridas  # noqa: E402
import pipeline  # noqa: E402

# ---------------------------------------------------------------------------
# DATOS
# ---------------------------------------------------------------------------

FUENTE = "conocidos"
NOMBRE_CORRIDA = "Lista de cercanía"
NOTA_CORRIDA = "Gente que conoces y el negocio al que te lleva. Se rellena con «cz conocidos»."
GRADOS = {1: "es quien decide", 2: "conoce a quien decide", 3: "conoce a alguien que conoce a quien decide"}
# Cómo se dice el grado en llano (sin tildes, minúsculas) -> número.
GRADOS_LLANOS = {
    "1": 1, "dueno": 1, "duena": 1, "es el dueno": 1, "es la duena": 1, "propietario": 1, "propietaria": 1,
    "gerente": 1, "decide": 1, "es quien decide": 1, "directo": 1, "primer grado": 1,
    "2": 2, "conoce al dueno": 2, "conoce a la duena": 2, "conoce a quien decide": 2, "segundo grado": 2,
    "3": 3, "conoce a alguien": 3, "conoce a alguien que conoce al dueno": 3, "tercer grado": 3,
}
POR_CONCRETAR = "Por concretar (vía %s)"
META_LISTA = 50              # la lista de cercanía del método son unos 50 nombres
PREGUNTAS_LISTA = ("¿Qué dueños de negocio conoces?", "¿Quién de los que conoces conoce a un dueño de negocio?",
                   "¿Quién conoce a alguien que conoce a uno?")
POR_DIA = 10                 # altas por día laborable, para que no caigan las 50 el mismo día
MAX_TEXTO = 160


# ---------------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------------

def _plano(s):
    return re.sub(r"\s+", " ", comun.sin_tildes(str(s or "")).lower()).strip()


def _texto(v, n=MAX_TEXTO):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def grado_de(valor, defecto=1):
    """1, 2 o 3 a partir de un número o de una frase llana. Lo que no se entiende, `defecto`."""
    if isinstance(valor, bool) or valor in (None, ""):
        return defecto
    if isinstance(valor, (int, float)) and int(valor) in GRADOS:
        return int(valor)
    return GRADOS_LLANOS.get(_plano(valor).strip(" .,"), defecto)


def normalizar(entrada):
    """Entrada dicha a mano -> (dict limpio, "") o (None, motivo). No inventa nada: lo que falta queda vacío."""
    if not isinstance(entrada, dict):
        return None, "no es una entrada (hace falta al menos «contacto»)"
    contacto = _texto(entrada.get("contacto") or entrada.get("presenta") or entrada.get("persona"), 120)
    if not contacto:
        return None, "falta «contacto»: la persona que conoces"
    negocio = _texto(entrada.get("negocio") or entrada.get("nombre"), 200)
    hay_grado = entrada.get("grado") not in (None, "")
    dueno = _texto(entrada.get("dueno") or entrada.get("dueño") or entrada.get("decisor"), 120)
    grado = grado_de(entrada.get("grado"), 2 if (dueno and not hay_grado) else 1)
    e = {"contacto": contacto, "negocio": negocio, "grado": grado, "dueno": dueno if grado > 1 else "",
         "nota": _texto(entrada.get("nota") or entrada.get("notas"), 300), "concretado": bool(negocio)}
    for k in ("telefono", "municipio", "direccion", "categoria", "web", "provincia", "cp"):
        e[k] = _texto(entrada.get(k), 200)
    if e["telefono"] and not comun.norm_telefono(e["telefono"]):
        e["telefono_descartado"], e["telefono"] = e["telefono"], ""
    e["id_fuente"] = _texto(entrada.get("id_fuente"), 60) or comun.id_estable("conocido", _plano(contacto), _plano(negocio))
    return e, ""


def datos_conocido(e):
    """Lo que se guarda en la ficha (ficha["conocido"])."""
    return {"contacto": e["contacto"], "grado": e["grado"], "relacion": GRADOS[e["grado"]],
            "presenta": e["contacto"] if e["grado"] > 1 else "", "dueno": e.get("dueno", ""),
            "nota": e.get("nota", ""), "concretado": bool(e.get("concretado")), "id_fuente": e["id_fuente"],
            "fecha": e.get("fecha") or comun.hoy()}


def a_crudo(e, pais="ES"):
    """Entrada limpia -> registro crudo (contratos §3), con el contacto en extra.conocido."""
    reg = {"nombre": e["negocio"] or POR_CONCRETAR % e["contacto"], "fuente": FUENTE, "id_fuente": e["id_fuente"],
           "metodo": "manual", "licencia": "datos aportados por el usuario", "url_fuente": "", "pais": pais,
           "confianza_fuente": None, "es_persona_fisica": None, "extra": {"conocido": datos_conocido(e)}}
    for campo, clave in (("telefono_1", "telefono"), ("municipio", "municipio"), ("direccion", "direccion"),
                         ("categoria", "categoria"), ("web", "web"), ("provincia", "provincia"), ("cp", "cp")):
        if e.get(clave):
            reg[campo] = e[clave]
    return comun.registro_crudo(**reg)


def primera_accion(c, ficha=None):
    """Qué hacer primero con un conocido, en llano. c = ficha["conocido"]."""
    nombre = (ficha or {}).get("nombre") or ""
    negocio = nombre if c.get("concretado") else ""
    quien = c.get("contacto") or "tu contacto"
    if c.get("grado", 1) == 1:
        return "Hablar con %s (le conoces)%s" % (quien, " sobre %s" % negocio if negocio else "")
    if c.get("dueno"):
        a_quien = "a %s%s" % (c["dueno"], " (%s)" % negocio if negocio else "")
    else:
        a_quien = "a quien decide en %s" % negocio if negocio else "al dueño del negocio que conoce"
    if c.get("grado") == 2:
        return "Pedir a %s que te presente %s" % (quien, a_quien)
    return "Preguntar a %s quién te puede presentar %s" % (quien, a_quien)


# ---------------------------------------------------------------------------
# Alta
# ---------------------------------------------------------------------------

def _corrida_cercania():
    """La corrida «Lista de cercanía» (la crea si falta) sin cambiar cuál está activa. -> dict."""
    datos, _ = corridas._leer_corridas()
    c = next((x for x in datos["corridas"] if corridas._plano(x.get("nombre")) == corridas._plano(NOMBRE_CORRIDA)), None)
    if c is None:
        activa = datos.get("activa")
        c = corridas._corrida_nueva(datos, NOMBRE_CORRIDA, NOTA_CORRIDA)
        if activa:
            datos["activa"] = activa
        corridas._guardar_corridas(datos)
    elif c.get("estado") == "cerrada":
        c["estado"] = "abierta"
        corridas._guardar_corridas(datos)
    return c


def _fusionar_con_corrida(cid):
    """Lanza la fusión con «Lista de cercanía» como corrida activa (así las fichas nuevas quedan en ella) y
    devuelve la activa a su sitio. -> informe de fusionar."""
    import fusionar
    datos, _ = corridas._leer_corridas()
    antes = datos.get("activa")
    datos["activa"] = cid
    corridas._guardar_corridas(datos)
    try:
        return fusionar.ejecutar()
    finally:
        datos, _ = corridas._leer_corridas()
        datos["activa"] = antes or cid
        corridas._guardar_corridas(datos)


def _dudosas_de_conocidos():
    """Parejas pendientes de leads/dudosas.jsonl en las que uno de los dos es un conocido: puede que ese
    conocido sea un negocio que ya estaba en las fichas. -> [(nombre a, nombre b)]"""
    out = []
    for d in comun.leer_jsonl(comun.ruta("dudosas.jsonl")):
        if not isinstance(d, dict) or d.get("decision") in ("misma", "distinta"):
            continue
        a, b = d.get("a") or {}, d.get("b") or {}
        if FUENTE in (a.get("fuente"), b.get("fuente")):
            out.append((str(a.get("nombre") or ""), str(b.get("nombre") or "")))
    return out


def _dia(n, hoy):
    d = pipeline._dia_habil(pipeline._fecha(hoy) or datetime.date.today())
    for _ in range(n // POR_DIA):
        d = pipeline._dia_habil(d + datetime.timedelta(days=1))
    return d.isoformat()


def alta(entradas, origen="voz"):
    """Mete una lista de conocidos en el seguimiento. -> {"ok", "apuntados": [...], "rechazados": [...],
    "corrida", "fusion": informe, "nuevos", "unidos", "ya_estaban", "no_contactar"}.
    Cada apuntado: {"id", "nombre", "contacto", "grado", "accion", "fecha", "situacion"}, con situacion en
    nuevo | unido (ya tenías la ficha de otra fuente) | ya_en_seguimiento | no_contactar."""
    hoy = comun.hoy()
    limpias, rechazados = [], []
    for n, e in enumerate(entradas or [], 1):
        ok, motivo = normalizar(e)
        if ok is None:
            rechazados.append({"n": n, "motivo": motivo, "entrada": e if isinstance(e, dict) else str(e)[:80]})
        else:
            limpias.append(ok)
    res = {"ok": False, "apuntados": [], "rechazados": rechazados, "corrida": "", "fusion": {}, "nuevos": 0,
           "unidos": 0, "ya_estaban": 0, "no_contactar": 0}
    if not limpias:
        res["error"] = "No hay ninguna entrada válida." if rechazados else "No me has dado ningún conocido."
        return res
    antes = {f.get("id"): set(f.get("ids_fuente") or []) for f in comun.cargar_fichas() if f.get("id")}
    c = _corrida_cercania()
    res["corrida"] = c["id"]
    pais = str((comun.leer_negocio() or {}).get("pais") or "ES")
    sello = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    comun.escribir_jsonl(comun.ruta("crudo", "%s-%s.jsonl" % (FUENTE, sello)), [a_crudo(e, pais) for e in limpias])
    inf = _fusionar_con_corrida(c["id"])
    res["fusion"] = {k: inf.get(k) for k in ("fichas", "fichas_nuevas", "fusionadas", "dudosas")} if isinstance(inf, dict) else {}
    res["dudosas_de_conocidos"] = _dudosas_de_conocidos()
    res["avisos"] = ["«%s»: el teléfono «%s» no es un número válido y no lo he guardado." % (e["contacto"], e["telefono_descartado"])
                     for e in limpias if e.get("telefono_descartado")]
    if not isinstance(inf, dict) or inf.get("ok") is False:
        res["error"] = "La fusión falló: %s" % ((inf or {}).get("error") if isinstance(inf, dict) else "sin informe")
        return res
    corridas.asegurar()
    fichas = comun.cargar_fichas()
    por_clave = {}
    for f in fichas:
        for clave in f.get("ids_fuente") or []:
            por_clave[clave] = f
    filas = pipeline._leer_pipeline()
    en_pl = {r.get("id"): r for r in filas}
    ex = pipeline._indice_exclusion(pipeline._leer_exclusion())
    cambiadas, n_alta = False, 0
    for e in limpias:
        f = por_clave.get("%s/%s" % (FUENTE, e["id_fuente"]))
        if f is None:
            rechazados.append({"n": 0, "motivo": "no ha quedado ficha tras fusionar", "entrada": e["contacto"]})
            continue
        con = f.get("conocido") if isinstance(f.get("conocido"), dict) else datos_conocido(e)
        cs = list(f.get("corridas") or [])
        if c["id"] not in cs:
            cs.append(c["id"])
            f["corridas"], cambiadas = cs, True
        accion = primera_accion(con, f)
        item = {"id": f.get("id"), "nombre": f.get("nombre", ""), "contacto": con.get("contacto", ""),
                "grado": con.get("grado", 1), "accion": accion, "fecha": "", "situacion": "nuevo"}
        era_otra = bool(antes.get(f.get("id"))) and not any(k.startswith(FUENTE + "/") for k in antes[f.get("id")])
        if f.get("no_contactar") or pipeline._ficha_excluida(f, ex):
            item["situacion"], item["accion"] = "no_contactar", ""
            res["no_contactar"] += 1
        elif f.get("id") in en_pl:
            fila = en_pl[f["id"]]
            item["situacion"], item["fecha"] = "ya_en_seguimiento", fila.get("fecha_proxima", "")
            if "lista de cercanía" not in str(fila.get("notas") or ""):
                corridas.aplicar({"id": f["id"], "nota": "Está en tu lista de cercanía: %s (%s)" % (con.get("contacto"), con.get("relacion"))},
                                 origen=origen)
                filas = pipeline._leer_pipeline()
                en_pl = {r.get("id"): r for r in filas}
            res["ya_estaban"] += 1
        else:
            canal = pipeline._norm_canal(f.get("canal")) or ("llamada" if f.get("telefono") else "")
            fila = {col: "" for col in pipeline.COLUMNAS}
            fila.update({"corrida": c["id"], "id": f["id"], "nombre": f.get("nombre", ""), "estado": "NUEVO",
                         "canal": canal, "proxima_accion": accion, "fecha_proxima": _dia(n_alta, hoy), "toques": "0",
                         "notas": "[%s] Alta desde la lista de cercanía: %s (%s)" % (hoy, con.get("contacto"), con.get("relacion"))})
            filas.append(fila)
            en_pl[f["id"]] = fila
            corridas._evento(fila, f, "alta", "", "NUEVO", origen, canal=canal, nota="lista de cercanía")
            item["fecha"] = fila["fecha_proxima"]
            item["situacion"] = "unido" if era_otra else "nuevo"
            res["unidos" if era_otra else "nuevos"] += 1
            n_alta += 1
        res["apuntados"].append(item)
    if cambiadas:
        comun.guardar_fichas(fichas)
    pipeline._guardar_pipeline(filas)
    comun.anotar_intento("conocidos", FUENTE, "hit" if res["apuntados"] else "miss", "%d rechazados" % len(rechazados),
                         len(res["apuntados"]))
    res["ok"] = bool(res["apuntados"])
    return res


def concretar(id_ficha, cambios, origen="voz"):
    """Pone nombre (o teléfono, municipio...) al negocio de un conocido que estaba «por concretar», sin perder
    su seguimiento: vuelve a escribir su registro con el mismo id y fusiona. -> como alta(), o {"ok": False}."""
    fichas = comun.cargar_fichas()
    f = next((x for x in fichas if x.get("id") == id_ficha), None)
    con = (f or {}).get("conocido") if isinstance((f or {}).get("conocido"), dict) else None
    if f is None or not con:
        return {"ok": False, "error": "No hay ningún conocido con el id «%s». Mira la lista con «cz conocidos»." % id_ficha}
    entrada = {"contacto": con.get("contacto"), "grado": con.get("grado"), "dueno": con.get("dueno"), "nota": con.get("nota"),
               "negocio": f.get("nombre") if con.get("concretado") else "", "id_fuente": con.get("id_fuente"),
               "telefono": f.get("telefono"), "municipio": f.get("municipio"), "direccion": f.get("direccion"),
               "categoria": f.get("categoria"), "web": f.get("web")}
    entrada.update({k: v for k, v in (cambios or {}).items() if v not in (None, "")})
    res = alta([entrada], origen=origen)
    if res.get("ok"):
        nuevo = res["apuntados"][0]
        filas = pipeline._leer_pipeline()
        for fila in filas:
            if fila.get("id") == nuevo["id"] and fila.get("nombre") != nuevo["nombre"]:
                fila["nombre"] = nuevo["nombre"]
                if fila.get("estado") == "NUEVO":
                    fichas2 = {x.get("id"): x for x in comun.cargar_fichas()}
                    c2 = (fichas2.get(nuevo["id"]) or {}).get("conocido") or {}
                    fila["proxima_accion"] = primera_accion(c2, fichas2.get(nuevo["id"]))
                pipeline._guardar_pipeline(filas)
                break
    return res


def lista():
    """Los conocidos que hay en las fichas, con su estado en el seguimiento. -> [dict]"""
    filas = {r.get("id"): r for r in pipeline._leer_pipeline()}
    out = []
    for f in comun.cargar_fichas():
        c = f.get("conocido")
        if not isinstance(c, dict):
            continue
        fila = filas.get(f.get("id")) or {}
        out.append({"id": f.get("id"), "nombre": f.get("nombre", ""), "contacto": c.get("contacto", ""),
                    "grado": c.get("grado", 1), "relacion": c.get("relacion", ""), "dueno": c.get("dueno", ""),
                    "concretado": bool(c.get("concretado")),
                    "estado": "NO_CONTACTAR" if f.get("no_contactar") else (fila.get("estado") or "sin seguimiento"),
                    "proxima_accion": fila.get("proxima_accion", ""), "fecha_proxima": fila.get("fecha_proxima", "")})
    out.sort(key=lambda x: (x["grado"], x["nombre"]))
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _out(args, obj, texto):
    if getattr(args, "json", False):
        print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))
    else:
        print(texto)


SITUACION = {"nuevo": "nuevo", "unido": "ya lo tenías de otra fuente: unido", "ya_en_seguimiento": "ya estaba en seguimiento",
             "no_contactar": "está en tu lista de no contactar: no lo meto"}


def texto_alta(res):
    if not res.get("ok") and res.get("error"):
        L = [res["error"]]
    else:
        L = ["Lista de cercanía: %d apuntados (%d nuevos, %d unidos a una ficha que ya tenías, %d ya estaban en seguimiento%s)."
             % (len(res["apuntados"]), res["nuevos"], res["unidos"], res["ya_estaban"],
                ", %d en no contactar" % res["no_contactar"] if res["no_contactar"] else "")]
    for a in res.get("apuntados") or []:
        L.append("  %s · %s (%s) [%s] · %s%s" % (a["nombre"], a["contacto"], GRADOS.get(a["grado"], ""), a["id"],
                                               SITUACION.get(a["situacion"], a["situacion"]),
                                               ". Primero: %s, el %s" % (a["accion"], a["fecha"]) if a["accion"] and a["fecha"] else ""))
    for r in res.get("rechazados") or []:
        L.append("  ??  entrada %s sin apuntar: %s" % (r.get("n") or "", r["motivo"]))
    L.extend("  Aviso: " + a for a in res.get("avisos") or [])
    for a, b in res.get("dudosas_de_conocidos") or []:
        L.append("  ¿Es el mismo negocio? «%s» y «%s» se parecen y no los he unido. Dime si son el mismo antes de "
                 "contactar en frío al segundo." % (a, b))
    return "\n".join(L)


def cmd_conocidos(args):
    campos = {k: getattr(args, k, None) for k in ("contacto", "negocio", "grado", "dueno", "telefono", "municipio",
                                                  "direccion", "categoria", "web", "nota")}
    origen = args.origen or "voz"
    if args.lote:
        try:
            crudo = sys.stdin.read() if args.lote == "-" else pathlib.Path(args.lote).read_text(encoding="utf-8")
            lote = json.loads(crudo)
        except (OSError, ValueError) as e:
            m = "No puedo leer el lote: %s" % e
            return _out(args, {"ok": False, "error": m}, m) or 1
        if isinstance(lote, dict):
            lote = lote.get("conocidos") or []
        if not isinstance(lote, list):
            m = "El lote tiene que ser una lista de conocidos (o {\"conocidos\": [...]})."
            return _out(args, {"ok": False, "error": m}, m) or 1
        res = alta(lote, origen=origen)
        _out(args, res, texto_alta(res))
        return 0 if res["ok"] else (2 if "fusión" in str(res.get("error")) else 1)
    if args.id:
        cambios = {k: v for k, v in campos.items() if v}
        if not cambios:
            m = "Dime qué concretar: «cz conocidos %s --negocio \"Nombre\" [--telefono …]»." % args.id
            return _out(args, {"ok": False, "error": m}, m) or 1
        res = concretar(args.id, cambios, origen=origen)
        _out(args, res, texto_alta(res) if "apuntados" in res else res.get("error", ""))
        return 0 if res.get("ok") else 1
    if campos["contacto"]:
        res = alta([{k: v for k, v in campos.items() if v}], origen=origen)
        _out(args, res, texto_alta(res))
        return 0 if res["ok"] else (2 if "fusión" in str(res.get("error")) else 1)
    if any(campos.values()):
        m = "Falta «--contacto»: la persona que conoces."
        return _out(args, {"ok": False, "error": m}, m) or 1
    L = lista()
    if not L:
        t = ("Tu lista de cercanía está vacía. Son unos %d nombres y salen de tres preguntas: %s"
             % (META_LISTA, " ".join(PREGUNTAS_LISTA)))
        return _out(args, {"ok": True, "conocidos": []}, t) or 0
    por_grado = {}
    for x in L:
        por_grado[x["grado"]] = por_grado.get(x["grado"], 0) + 1
    T = ["Lista de cercanía: %d de %d (%s)." % (len(L), META_LISTA, " · ".join("%s: %d" % (GRADOS[g], n) for g, n in sorted(por_grado.items())))]
    if len(L) < META_LISTA:
        pocos = [g for g in GRADOS if not por_grado.get(g)]
        T.append("Faltan %d para la lista entera.%s" % (META_LISTA - len(L), (" Aún no hay nadie que " + " ni que ".join(GRADOS[g] for g in pocos) + ".") if pocos else ""))
    for x in L:
        T.append("  %s · %s (%s) [%s] · %s%s" % (x["nombre"], x["contacto"], x["relacion"] or GRADOS.get(x["grado"], ""), x["id"],
                                               x["estado"], " · %s, el %s" % (x["proxima_accion"], x["fecha_proxima"])
                                               if x["proxima_accion"] and x["fecha_proxima"] else ""))
    sin = sum(1 for x in L if not x["concretado"])
    if sin:
        T.append("%d sin negocio concreto todavía: cuando lo sepas, «cz conocidos ID --negocio \"Nombre\"»." % sin)
    _out(args, {"ok": True, "conocidos": L, "meta": META_LISTA, "faltan": max(0, META_LISTA - len(L))}, "\n".join(T))
    return 0


def registrar(sub):
    p = sub.add_parser("conocidos", help="lista de cercanía: gente que conoces y el negocio al que te lleva",
                       description="Sin argumentos enseña la lista. Con --contacto apunta a un conocido (y, si lo sabes, "
                                   "su negocio) y lo mete en el seguimiento; con --lote, varios de golpe; con un ID, "
                                   "concreta el negocio de uno que estaba por concretar. No busca nada ni envía nada.",
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("id", nargs="?", help="id de la ficha (cz_…) de un conocido, para concretar su negocio")
    p.add_argument("--contacto", help="la persona que conoces, como la llamas tú («Ana, mi prima»)")
    p.add_argument("--negocio", help="el negocio al que te lleva; si no lo sabes aún, déjalo")
    p.add_argument("--grado", help="1 es quien decide · 2 conoce a quien decide · 3 conoce a alguien que lo conoce")
    p.add_argument("--dueno", help="cómo se llama quien decide, si lo sabes y no es tu contacto")
    p.add_argument("--telefono", help="teléfono del negocio, si lo tienes")
    p.add_argument("--municipio")
    p.add_argument("--direccion")
    p.add_argument("--categoria", help="tipo de negocio (peluquería, clínica dental...)")
    p.add_argument("--web")
    p.add_argument("--nota")
    p.add_argument("--lote", metavar="FICHERO", help="lista JSON de conocidos; «-» para leerla por stdin")
    p.add_argument("--origen", choices=["cli", "voz", "panel"], help="de dónde viene (por defecto voz)")
    p.add_argument("--json", action="store_true", help="salida en JSON")
    p.set_defaults(func=cmd_conocidos)
    return p


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Uso incorrecto: %s\n" % message)
        self.print_usage(sys.stderr)
        raise SystemExit(1)


def main(argv=None):
    parser = _Parser(prog="conocidos.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="orden")
    sub.required = True
    registrar(sub)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
