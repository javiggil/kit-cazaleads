#!/usr/bin/env python3
"""cazaleads · redes.py: busca las demás redes de un negocio y de su dueño a partir de un nombre de usuario,
con Sherlock (github.com/sherlock-project/sherlock), un programa aparte que el usuario instala si quiere.

Qué hace
    Cuando ya sabes quién es el dueño, o el negocio tiene un perfil en una red, el siguiente paso es ver dónde
    más está: un TikTok con el mismo usuario que su Instagram, el YouTube del dueño, su Linktree. Sherlock
    prueba un nombre de usuario en cientos de webs y dice en cuáles existe. Este módulo:
      1. Saca los nombres de usuario de cada ficha, de tres sitios, y recuerda de dónde sale cada uno:
           negocio  el usuario de sus perfiles ya conocidos (los de su web: Instagram, TikTok, X, YouTube...)
           tuyo     el que le das tú con --usuario («su Instagram personal es @ana.pelu»)
           nombre   unas pocas variantes del nombre del dueño (decisor de la web o del BORME, o el dueño que
                    dijiste en la lista de cercanía): «anagarcia», «ana_garcia»...
      2. Llama a Sherlock solo con esos usuarios y, por defecto, solo en las redes que sirven para vender
         (SITIOS_UTILES), no en los cientos de foros que trae.
      3. Apunta en la ficha lo encontrado (campo redes_encontradas, con su procedencia) y lo enseña separado
         por confianza: lo que sale del usuario del negocio o del que diste tú, y lo que sale del nombre del
         dueño, que es una pista y no un dato.
    Se lanza de dos formas:
      redes --top N      las mejores fichas que ya tienen dueño o algún perfil y aún no se han mirado
                         (o se miraron hace más de REVISAR_DIAS días). Es lo que se hace tras «cz web».
      redes ID           una ficha concreta, normalmente con --usuario cuando acabas de saber quién es el dueño.

Límites, a propósito
    - Un mismo usuario en dos webs NO es la misma persona. Lo que sale del nombre del dueño se marca «sin
      confirmar» y no cuenta para la puntuación ni para el canal: hay que abrirlo y mirarlo.
    - Solo se guardan enlaces. Nada del contenido de los perfiles, ni fotos, ni seguidores.
    - Solo para fichas que ya pasaron el filtro (las mejores, o la que pides): no se hace un índice de personas.
      Como mucho MAX_POR_VEZ fichas por orden. «No contactar» y excluidos no se miran nunca.
    - LinkedIn se quita del resultado: de LinkedIn solo se lee la página de empresa (contratos §8.13).
    - No envía nada ni sigue a nadie: los mensajes por redes son manuales, uno a uno.
    - Lo encontrado no sale en las exportaciones a CRM.

Por qué es una excepción a «solo biblioteca estándar» (contratos §8 decisión 14)
    cazaleads no importa Sherlock ni lo instala: si está en el ordenador (pipx install sherlock-project, o brew
    install sherlock), lo lanza como programa aparte; si no, lo dice, explica cómo instalarlo y da enlaces para
    buscar a mano. Las peticiones las hace Sherlock, no comun.http_get, igual que en LinkedIn las hace Chrome.

Uso
    python3 scripts/cz.py redes --estado
    python3 scripts/cz.py redes [--top 10] [--sin-nombre] [--todas-las-webs] [--sin-guardar] [--json]
    python3 scripts/cz.py redes ID [--usuario U]... [--sin-nombre] [--todas-las-webs] [--sin-guardar] [--json]
    Variables: CAZALEADS_SHERLOCK (ruta del programa si no está en el PATH).
    Códigos de salida: 0 miró algo o no había nada que mirar, 2 falta Sherlock o falló, 1 uso incorrecto.

De dónde sale
    - Idea del autor (27-nov-2026): con el dueño identificado, encontrar el resto de sus redes con Sherlock.
    - Sherlock (licencia MIT) se usa como programa aparte; no se copia su código ni su lista de webs.
    - Los usuarios del negocio salen de web.red_social (los perfiles que enlaza su propia web).
"""
import argparse
import csv

import json
import os
import pathlib
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

_AQUI = pathlib.Path(__file__).resolve().parent
if str(_AQUI) not in sys.path:
    sys.path.insert(0, str(_AQUI))
import comun  # noqa: E402

# ---------------------------------------------------------------------------
# DATOS
# ---------------------------------------------------------------------------

FUENTE = "sherlock"
MAX_POR_VEZ = 10
REVISAR_DIAS = 90
TIEMPO_POR_WEB = 12          # segundos que Sherlock espera a cada web
TIEMPO_TOTAL = 240           # segundos como mucho por ficha
MAX_VARIANTES_NOMBRE = 3

# Redes que sirven para conocer y contactar a un negocio o a su dueño, con el nombre que les da Sherlock.
# El resto de su lista (foros, juegos, webs de nicho) se mira solo con --todas-las-webs. Nombres comprobados
# contra la lista de Sherlock 0.16.2 (27-nov-2026); un nombre que ya no exista solo hace que Sherlock avise.
# Facebook no está en la lista de Sherlock: el de la web del negocio ya lo trae «cz web». Twitch y Kick se
# quitaron: en tandas de varios usuarios dicen «sí» a nombres que, mirados solos, no existen (27-nov-2026).
SITIOS_UTILES = (
    "Instagram", "TikTok", "Twitter", "threads", "YouTube", "Pinterest", "Snapchat", "Telegram", "Bluesky",
    "Linktree", "AllMyLinks", "Behance", "Dribbble", "Vimeo", "Medium", "Substack", "Patreon", "GitHub",
    "Reddit", "tumblr", "Flickr", "SoundCloud", "Spotify", "WordPress", "Gravatar",
    "Freelancer", "mastodon.social",
)
SITIOS_FUERA = ("linkedin",)   # nunca se guardan

# Qué redes de la ficha dan un usuario aprovechable y cómo sacarlo de su enlace.
_USUARIO_EN_RUTA = {
    "instagram": re.compile(r"^/([A-Za-z0-9_.]{2,30})/?$"),
    "tiktok": re.compile(r"^/@([A-Za-z0-9_.]{2,30})/?$"),
    "x": re.compile(r"^/([A-Za-z0-9_]{2,15})/?$"),
    "youtube": re.compile(r"^/@([A-Za-z0-9_.\-]{2,40})/?$"),
    "pinterest": re.compile(r"^/([A-Za-z0-9_]{3,30})/?$"),
    "facebook": re.compile(r"^/([A-Za-z0-9.]{5,50})/?$"),
}
_FACEBOOK_NO = {"profile.php", "people", "pages", "pg", "groups"}

CONFIANZA = {"negocio": "media", "tuyo": "media", "nombre": "baja"}
QUE_ES = {
    "negocio": "mismo usuario que un perfil del negocio",
    "tuyo": "el usuario que diste",
    "nombre": "con el nombre del dueño, sin confirmar",
}
AVISO = ("Un mismo usuario en dos webs no es la misma persona: ábrelos antes de usarlos. Lo que sale del "
         "nombre del dueño es una pista, no un dato.")


# ---------------------------------------------------------------------------
# NOMBRES DE USUARIO
# ---------------------------------------------------------------------------

def usuario_de_url(red, url):
    """El nombre de usuario de un enlace de perfil ('https://instagram.com/pelu.ana' -> 'pelu.ana'), o None."""
    rx = _USUARIO_EN_RUTA.get(red)
    if not rx or not url:
        return None
    p = urllib.parse.urlsplit(url if "://" in url else "https://" + url)
    m = rx.match(urllib.parse.unquote(p.path or ""))
    if not m:
        return None
    u = m.group(1).strip(".")
    if red == "facebook" and u.lower() in _FACEBOOK_NO:
        return None
    return u.lower() if len(u) >= 2 else None


_PARTICULAS = {"de", "del", "la", "las", "los", "y", "i", "da", "do", "dos", "van", "von"}


def _tokens(nombre):
    t = re.sub(r"[^a-z ]", " ", comun.sin_tildes(nombre or "").lower())
    return [x for x in t.split() if x not in _PARTICULAS and len(x) >= 2]


def candidatos_por_nombre(nombre, maximo=MAX_VARIANTES_NOMBRE):
    """Unas pocas variantes de usuario a partir del nombre de una persona. Con un solo nombre, ninguna (saldría
    de todo). Los nombres en mayúsculas del BORME vienen como «APELLIDO APELLIDO NOMBRE»: se reordenan."""
    crudo = (nombre or "").strip()
    toks = _tokens(crudo)
    if len(toks) < 2:
        return []
    if crudo.isupper() and len(toks) >= 3:
        toks = [toks[-1]] + toks[:-1]
    n, a1 = toks[0], toks[1]
    out = [n + a1, n + "_" + a1, n + "." + a1]
    if len(toks) >= 3:
        out.insert(1, n + a1 + toks[2])
    vistos = []
    for u in out:
        if u not in vistos and 4 <= len(u) <= 30:
            vistos.append(u)
    return vistos[:max(0, maximo)]


def nombre_dueno(f):
    """(nombre, de_donde) del dueño o decisor de la ficha, o ('', '')."""
    dec = f.get("decisor") if isinstance(f.get("decisor"), dict) else {}
    if (dec.get("nombre") or "").strip():
        return dec["nombre"].strip(), "decisor"
    con = f.get("conocido") if isinstance(f.get("conocido"), dict) else {}
    if (con.get("dueno") or "").strip():
        return con["dueno"].strip(), "lista de cercanía"
    return "", ""


def usuarios_de_ficha(f, usuarios_tuyos=(), por_nombre=True):
    """[{"usuario", "origen": negocio|tuyo|nombre, "de"}] sin repetir, en ese orden de confianza."""
    out, vistos = [], set()

    def add(u, origen, de):
        u = (u or "").strip().lstrip("@").lower()
        if u and u not in vistos and re.fullmatch(r"[a-z0-9_.\-]{2,40}", u):
            vistos.add(u)
            out.append({"usuario": u, "origen": origen, "de": de})

    for u in usuarios_tuyos or ():
        add(u, "tuyo", "dado por ti")
    redes = f.get("redes") if isinstance(f.get("redes"), dict) else {}
    for red, url in redes.items():
        add(usuario_de_url(red, url), "negocio", "su %s" % red)
    if por_nombre:
        nombre, de = nombre_dueno(f)
        for u in candidatos_por_nombre(nombre):
            add(u, "nombre", "%s (%s)" % (nombre, de))
    return out


# ---------------------------------------------------------------------------
# SHERLOCK
# ---------------------------------------------------------------------------

def binario():
    """Ruta del programa sherlock, o None si no está."""
    env = os.environ.get("CAZALEADS_SHERLOCK", "").strip()
    if env:
        return env if os.path.exists(env) else None
    for cand in (shutil.which("sherlock"), str(pathlib.Path.home() / ".local" / "bin" / "sherlock")):
        if cand and os.path.exists(cand):
            return cand
    return None


def version():
    b = binario()
    if not b:
        return ""
    try:
        r = subprocess.run([b, "--version"], capture_output=True, text=True, timeout=30)
        m = re.search(r"(\d+\.\d+(?:\.\d+)?)", (r.stdout or "") + (r.stderr or ""))
        return "sherlock " + m.group(1) if m else "sherlock"
    except (OSError, subprocess.SubprocessError):
        return "sherlock"


_LINEA_ENCONTRADO = re.compile(r"^\[\+\]\s*([^:]+):\s*(https?://\S+)")


def _leer_salida(carpeta, usuarios, stdout):
    """{usuario: [{"red", "url"}]} de los CSV que deja Sherlock; si no hay CSV, de las líneas «[+] Red: url»."""
    res = {u: [] for u in usuarios}
    hubo_csv = False
    for u in usuarios:
        p = pathlib.Path(carpeta) / ("%s.csv" % u)
        if not p.exists():
            continue
        hubo_csv = True
        with open(p, newline="", encoding="utf-8", errors="replace") as fh:
            for fila in csv.DictReader(fh):
                if (fila.get("exists") or "").strip().lower() in ("claimed", "true", "yes"):
                    url = (fila.get("url_user") or "").strip()
                    if url.startswith("http"):
                        res[u].append({"red": (fila.get("name") or "").strip(), "url": url})
    if not hubo_csv:
        actual = usuarios[0] if len(usuarios) == 1 else None
        for linea in (stdout or "").splitlines():
            m = re.search(r"Checking username\s+(\S+)", linea)
            if m and m.group(1).lower() in res:
                actual = m.group(1).lower()
                continue
            m = _LINEA_ENCONTRADO.match(linea.strip())
            if m and actual:
                res[actual].append({"red": m.group(1).strip(), "url": m.group(2).strip()})
    for u in res:
        res[u] = [x for x in res[u] if not any(s in x["url"].lower() or s in x["red"].lower() for s in SITIOS_FUERA)]
    return res


def usuario_control():
    """Un usuario al azar que no puede existir. Las webs que dicen que existe dicen «sí» a todo."""
    return "czq" + secrets.token_hex(6)


def quitar_las_que_dicen_si_a_todo(res, control):
    """Quita del resultado las webs que encontraron también al usuario de control. -> (res, [webs quitadas])."""
    falsas = sorted({x["red"] for x in res.pop(control, [])})
    if falsas:
        for u in res:
            res[u] = [x for x in res[u] if x["red"] not in falsas]
    return res, falsas


def _pasada(b, usuarios, sitios, tiempo_web, tiempo_total):
    """Una llamada a Sherlock con estos usuarios y uno de control.
    -> ({usuario: [{"red","url"}]}, error_o_'', [webs que dicen «sí» a todo])."""
    control = usuario_control()
    todos = list(usuarios) + [control]
    with tempfile.TemporaryDirectory(prefix="cz-sherlock-") as tmp:
        cmd = [b] + todos + ["--print-found", "--no-color", "--csv",
                             "--folderoutput", tmp, "--timeout", str(int(tiempo_web))]
        for s in sitios or ():
            cmd += ["--site", s]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=tiempo_total, cwd=tmp)
        except subprocess.TimeoutExpired:
            if not (pathlib.Path(tmp) / ("%s.csv" % control)).exists():
                return {}, "Sherlock tardó más de %d s y lo he cortado" % tiempo_total, []
            res, falsas = quitar_las_que_dicen_si_a_todo(_leer_salida(tmp, todos, ""), control)
            return res, "Sherlock tardó más de %d s y lo he cortado" % tiempo_total, falsas
        except OSError as e:
            return {}, "no he podido lanzar Sherlock (%s)" % e, []
        res, falsas = quitar_las_que_dicen_si_a_todo(_leer_salida(tmp, todos, r.stdout), control)
        if r.returncode != 0 and not any(res.values()):
            err = (r.stderr or r.stdout or "").strip().splitlines()
            return res, "Sherlock falló: %s" % (err[-1][:200] if err else "código %d" % r.returncode), falsas
        return res, "", falsas


def ejecutar(usuarios, todas_las_webs=False, tiempo_web=TIEMPO_POR_WEB, tiempo_total=TIEMPO_TOTAL):
    """Lanza Sherlock dos veces y se queda con lo que sale en las dos: la primera en todas las redes útiles, la
    segunda solo en las webs que dieron algo. Cada pasada lleva un usuario de control y quita las webs que lo
    «encuentran». -> ({usuario: [{"red","url"}]}, error_o_'', [webs quitadas]). Nunca lanza excepción."""
    b = binario()
    if not b:
        return {}, "sin_sherlock", []
    if not usuarios:
        return {}, "", []
    res, error, falsas = _pasada(b, usuarios, None if todas_las_webs else SITIOS_UTILES, tiempo_web, tiempo_total)
    sitios = sorted({x["red"] for v in res.values() for x in v})
    if not sitios:
        return res, error, falsas
    res2, error2, falsas2 = _pasada(b, [u for u in usuarios if res.get(u)], sitios, tiempo_web, tiempo_total)
    if error2 and not any(res2.values()):
        return res, (error + "; " if error else "") + "no he podido repetir la comprobación (%s): sin confirmar" % error2, falsas
    dobles = {u: {(x["red"], x["url"]) for x in res2.get(u, [])} for u in res}
    confirmado = {u: [x for x in v if (x["red"], x["url"]) in dobles.get(u, set())] for u, v in res.items()}
    caidas = sorted({x["red"] for u, v in res.items() for x in v if (x["red"], x["url"]) not in dobles.get(u, set())})
    return confirmado, error, sorted(set(falsas) | set(falsas2) | set(caidas))


# ---------------------------------------------------------------------------
# FICHAS
# ---------------------------------------------------------------------------

def _ya_conocidas(f):
    redes = f.get("redes") if isinstance(f.get("redes"), dict) else {}
    return {str(u).rstrip("/").lower().replace("://www.", "://") for u in redes.values() if u}


def _caducada(f, hoy=None):
    rd = f.get("redes_encontradas")
    if not isinstance(rd, dict) or not rd.get("fecha"):
        return True
    try:
        from datetime import date
        a = date.fromisoformat(rd["fecha"][:10])
        b = date.fromisoformat((hoy or comun.hoy())[:10])
        return (b - a).days > REVISAR_DIAS
    except ValueError:
        return True


def _mirable(f):
    if f.get("no_contactar"):
        return False
    con = f.get("conocido") if isinstance(f.get("conocido"), dict) else None
    if con and not con.get("concretado") and not con.get("dueno"):
        return False
    return True


def pendientes(fichas, top=MAX_POR_VEZ, por_nombre=True, hoy=None):
    """Las mejores fichas con algún usuario que probar y sin mirar (o mirada hace más de REVISAR_DIAS días)."""
    out = []
    for f in fichas:
        if not _mirable(f) or not _caducada(f, hoy):
            continue
        if usuarios_de_ficha(f, por_nombre=por_nombre):
            out.append(f)
    out.sort(key=lambda f: (-(f.get("puntuacion") or 0), str(f.get("nombre") or "")))
    return out[:max(1, min(top, MAX_POR_VEZ))]


def resultado_ficha(f, usuarios, encontrados, motor, hoy=None, descartadas=()):
    """Junta lo que dio Sherlock en el campo redes_encontradas de la ficha y apunta su procedencia."""
    hoy = hoy or comun.hoy()
    conocidas = _ya_conocidas(f)
    perfiles, vistos = [], set()
    for u in usuarios:
        for x in encontrados.get(u["usuario"], []):
            clave = x["url"].rstrip("/").lower().replace("://www.", "://")
            if clave in vistos or clave in conocidas:
                continue
            vistos.add(clave)
            perfiles.append({"red": x["red"], "url": x["url"], "usuario": u["usuario"], "origen": u["origen"],
                             "de": u["de"], "confianza": CONFIANZA[u["origen"]]})
    valor = {"fecha": hoy, "motor": motor or "sherlock", "usuarios": usuarios, "perfiles": perfiles,
             "descartadas": list(descartadas), "aviso": AVISO}
    f["redes_encontradas"] = valor
    proc = f.get("procedencia") if isinstance(f.get("procedencia"), dict) else {}
    f["procedencia"] = proc
    lista = proc.get("redes_encontradas") if isinstance(proc.get("redes_encontradas"), list) else []
    lista.append({"valor": len(perfiles), "fuente": FUENTE, "url": "https://github.com/sherlock-project/sherlock",
                  "fecha": hoy, "metodo": "inferido", "confianza": 0.5,
                  "usuarios": [u["usuario"] for u in usuarios]})
    proc["redes_encontradas"] = lista[-5:]
    return valor


def enlaces_a_mano(f):
    """Búsquedas para hacer a mano cuando no hay Sherlock: una persona abre y mira."""
    out = []
    nombre, _ = nombre_dueno(f)
    lugar = f.get("municipio") or ""
    q = lambda s: "https://www.google.com/search?q=" + urllib.parse.quote(s)  # noqa: E731
    if nombre:
        out.append(("Dueño en redes", q('"%s" %s (instagram OR tiktok OR facebook)' % (nombre, lugar))))
    out.append(("Negocio en redes", q('"%s" %s (instagram OR tiktok OR facebook)' % (f.get("nombre") or "", lugar))))
    return out


def mirar(id_=None, top=MAX_POR_VEZ, usuarios_tuyos=(), por_nombre=True, todas_las_webs=False, guardar=True,
          ejecutor=None):
    """Recorrido entero. -> {"ok", "motor", "sin_sherlock", "resultados": [...], "pendientes", "error"}"""
    ejecutor = ejecutor or ejecutar
    fichas = comun.cargar_fichas()
    res = {"ok": False, "motor": "", "sin_sherlock": False, "resultados": [], "pendientes": 0, "error": ""}
    if id_:
        sel = [f for f in fichas if f.get("id") == id_]
        if not sel:
            res["error"] = "No hay ninguna ficha con el id %s." % id_
            return res
        if not _mirable(sel[0]):
            res["error"] = "«%s» está en no contactar o por concretar: no se mira." % sel[0].get("nombre")
            return res
    else:
        sel = pendientes(fichas, top, por_nombre)
        res["pendientes"] = max(0, len(pendientes(fichas, 10 ** 6, por_nombre)) - len(sel)) if sel else 0
    if ejecutor is ejecutar and not binario():
        res["sin_sherlock"] = True
        res["error"] = "sin_sherlock"
        res["a_mano"] = [{"id": f.get("id"), "nombre": f.get("nombre"), "enlaces": enlaces_a_mano(f)} for f in sel]
        comun.anotar_intento("redes", FUENTE, "no_aplica", "sherlock no instalado", 0)
        return res
    res["motor"] = version() if ejecutor is ejecutar else "sherlock (prueba)"
    hechas = 0
    for f in sel:
        us = usuarios_de_ficha(f, usuarios_tuyos if id_ else (), por_nombre)
        if not us:
            res["resultados"].append({"id": f.get("id"), "nombre": f.get("nombre"), "estado": "sin_usuarios",
                                      "motivo": "no tiene dueño conocido ni perfiles: dame un usuario con --usuario"})
            continue
        encontrados, error, falsas = ejecutor([u["usuario"] for u in us], todas_las_webs)
        if error and not any(encontrados.values()):
            res["resultados"].append({"id": f.get("id"), "nombre": f.get("nombre"), "estado": "error", "motivo": error})
            continue
        valor = resultado_ficha(f, us, encontrados, res["motor"], descartadas=falsas)
        hechas += 1
        res["resultados"].append({"id": f.get("id"), "nombre": f.get("nombre"), "estado": "mirada",
                                  "dueno": nombre_dueno(f)[0], "usuarios": us, "perfiles": valor["perfiles"],
                                  "descartadas": falsas, "aviso_parcial": error})
    if hechas and guardar:
        comun.guardar_fichas(fichas)
    n_perf = sum(len(r.get("perfiles") or []) for r in res["resultados"])
    comun.anotar_intento("redes", FUENTE, "hit" if n_perf else ("miss" if hechas else "error"), "", n_perf)
    res["ok"] = bool(hechas) or not sel
    return res


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

INSTALAR = ("Sherlock no está instalado. Es un programa aparte y gratuito; para instalarlo, en la terminal:\n"
            "    pipx install sherlock-project      (o: brew install sherlock)\n"
            "Si no tienes pipx: brew install pipx && pipx ensurepath, y abre otra terminal.")


def _out(args, obj, texto):
    print(json.dumps(obj, ensure_ascii=False, indent=2) if getattr(args, "json", False) else texto)


def texto_resultado(res, guardado=True):
    L = []
    if res["error"] == "sin_sherlock":
        L.append(INSTALAR)
        if res.get("a_mano"):
            L.append("\nMientras, se puede mirar a mano:")
            for x in res["a_mano"]:
                L.append("  %s" % x["nombre"])
                for etiqueta, url in x["enlaces"]:
                    L.append("    %s: %s" % (etiqueta, url))
        return "\n".join(L)
    if res["error"]:
        return res["error"]
    if not res["resultados"]:
        return ("No queda ninguna ficha con dueño o perfiles sin mirar. Cuando sepas quién es el dueño de uno: "
                "«cz redes ID --usuario su_usuario».")
    miradas = [r for r in res["resultados"] if r["estado"] == "mirada"]
    L.append("Redes con %s: %d fichas miradas%s." % (res["motor"] or "Sherlock", len(miradas),
                                                    "" if guardado else " (sin guardar)"))
    for r in res["resultados"]:
        L.append("")
        cab = r["nombre"] + (" · dueño: %s" % r["dueno"] if r.get("dueno") else "")
        if r["estado"] != "mirada":
            L.append("  %s: %s" % (cab, r["motivo"]))
            continue
        L.append("  " + cab)
        L.append("    probados: " + ", ".join("%s (%s)" % (u["usuario"], u["de"]) for u in r["usuarios"]))
        if not r["perfiles"]:
            L.append("    nada nuevo")
        for origen in ("tuyo", "negocio", "nombre"):
            grupo = [p for p in r["perfiles"] if p["origen"] == origen]
            if grupo:
                L.append("    %s:" % QUE_ES[origen].capitalize())
                for p in grupo:
                    L.append("      %s  %s" % (p["red"], p["url"]))
        if r.get("descartadas"):
            L.append("    quitadas porque dicen «sí» a un usuario inventado o no lo repitieron: " + ", ".join(r["descartadas"]))
        if r.get("aviso_parcial"):
            L.append("    aviso: " + r["aviso_parcial"])
    L.append("")
    L.append(AVISO)
    if res.get("pendientes"):
        L.append("Quedan %d por mirar: «cz redes» otra vez." % res["pendientes"])
    return "\n".join(L)


def cmd_redes(args):
    if args.estado:
        b = binario()
        fichas = comun.cargar_fichas()
        n = len(pendientes(fichas, 10 ** 6, not args.sin_nombre)) if fichas else 0
        m = ("%s instalado (%s). %d fichas con dueño o perfiles por mirar." % (version(), b, n) if b
             else INSTALAR + "\n%d fichas esperan." % n)
        return _out(args, {"instalado": bool(b), "ruta": b or "", "pendientes": n}, m) or (0 if b else 2)
    if not comun.cargar_fichas():
        m = "No hay fichas. Primero «cz buscar» y «cz fusionar», o «cz conocidos»."
        return _out(args, {"ok": False, "error": m}, m) or 2
    if args.usuario and not args.id:
        m = "--usuario va con una ficha: «cz redes ID --usuario su_usuario» («cz quien NOMBRE» te da el id)."
        return _out(args, {"ok": False, "error": m}, m) or 1
    res = mirar(args.id, args.top, args.usuario or (), not args.sin_nombre, args.todas_las_webs, not args.sin_guardar)
    _out(args, res, texto_resultado(res, not args.sin_guardar))
    if res["error"]:
        return 2
    return 0 if res["ok"] else 2


def registrar(sub):
    p = sub.add_parser("redes", help="busca las demás redes del negocio y de su dueño con Sherlock",
                       description="Prueba los usuarios del negocio, el que le des y el nombre del dueño en las redes "
                                   "útiles, con Sherlock (programa aparte). Como mucho %d fichas por vez. Un mismo "
                                   "usuario no es la misma persona: lo que sale es para mirarlo." % MAX_POR_VEZ)
    p.add_argument("id", nargs="?", help="solo esta ficha (cz quien NOMBRE te da el id)")
    p.add_argument("--usuario", action="append", help="un usuario que ya sabes (se puede repetir)")
    p.add_argument("--top", type=int, default=MAX_POR_VEZ, help="cuántas fichas mirar (máximo %d)" % MAX_POR_VEZ)
    p.add_argument("--sin-nombre", action="store_true", help="no probar variantes del nombre del dueño")
    p.add_argument("--todas-las-webs", action="store_true", help="toda la lista de Sherlock, no solo las redes útiles")
    p.add_argument("--sin-guardar", action="store_true", help="mira y enseña, pero no escribe fichas.jsonl")
    p.add_argument("--estado", action="store_true", help="¿está Sherlock instalado y cuántas fichas esperan?")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_redes)
    return p


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Uso incorrecto: %s\n" % message)
        self.print_usage(sys.stderr)
        raise SystemExit(1)


def main(argv=None):
    parser = _Parser(prog="redes.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="orden")
    sub.required = True
    registrar(sub)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
