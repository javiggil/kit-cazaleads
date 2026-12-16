"""cazaleads · diez.py: los diez primeros leads de una zona para quien vende un agente de llamadas (orden «diez»).

Qué hace
    Con una zona («Chamberí, Madrid», «Getafe») y, si se quiere, un tipo de negocio («fisioterapia»), monta
    una carpeta de trabajo de usar y tirar, escribe un negocio.md de agente de llamadas (decisión 15: oficios a
    domicilio y talleres primero, volumen encendido), y pasa el camino corto de la skill: buscar en Overture,
    fusionar, medir la distancia, puntuar y decidir canal. Devuelve los diez mejores con teléfono, cada uno con
    nombre, tipo, teléfono, web, dirección, distancia, canal y el porqué en frases cortas.

    Es el camino rápido (unos 10-20 s): no abre las webs de los negocios (eso tarda minutos) ni usa
    directorios privados. Solo fuentes que se pueden repartir: Overture Maps (CDLA-Permissive-2.0) y
    Nominatim para la zona. La atribución va en la respuesta.

Uso
    python3 scripts/cz.py diez --zona "Chamberí, Madrid"
    python3 scripts/cz.py diez --zona "Getafe" --tipo "talleres" --json
    Opciones: --tipo TEXTO (tipo de negocio en llano), --pais XX (para resolver la zona), --n 10,
    --carpeta DIR (carpeta de trabajo; por defecto una temporal que se borra al acabar).
    Variable CAZALEADS_CACHE: carpeta de caché compartida entre corridas.

Reglas
    - Nada inventado: cada frase del porqué sale de un campo de la ficha (teléfono, categoría, distancia,
      profesionales, recepción, horario, reseñas) y dice señal, nunca «pierde llamadas».
    - Fuera: sin teléfono, no_contactar, portales de avisos (por el nombre, como puntuar.py, y por el dominio de
      la web) y repetidos por teléfono.
    - Variedad: como mucho 4 del mismo tipo, para que no salgan diez fisioterapeutas.

De dónde sale cada idea
    contratos.md §8 decisiones 5, 10 y 15 (Google Maps solo como enlace, volumen, oficios a domicilio);
    references/entrevista.md (reparto de pesos para quien vende algo que vive del teléfono);
    references/legal.md (la línea de cómo llamar).
"""
import argparse
import concurrent.futures as cf
import copy
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

AQUI = pathlib.Path(__file__).resolve().parent
RAIZ = AQUI.parent
for _p in (str(AQUI), str(RAIZ / "fuentes")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import comun  # noqa: E402
import expediente as _exp  # noqa: E402
import perfil as _perfil  # noqa: E402
from expediente import (  # noqa: E402,F401  (los nombres de antes siguen valiendo, tests y api incluidos)
    DATO_POR_SENAL, DE_ANALISIS, DE_FICHA, DE_LEGAL, DE_WEB, ETIQUETAS_DESGLOSE, RADIO_COMPETENCIA_KM, SENALES_DE_WEB,
    competencia, dato_para_entrar, dominio_muerto, senales_de,
)

_generico = _exp.es_nombre_portal
_portal = _exp.es_web_portal

# Decisión 15: si no dice tipo, oficios a domicilio y talleres primero; luego los de cita por teléfono.
CATEGORIAS_DEFECTO = [
    "plumbing", "hvac_service", "key_and_locksmith", "electrician", "altering_and_remodeling_contractor",
    "automotive_repair", "dental_clinic", "physical_therapy", "veterinarian",
]
PALABRAS_SI_DEFECTO = ["fontaner", "climatiz", "cerrajer", "electricista", "reformas", "taller"]
PALABRAS_NO = ["obra nueva", "industrial", "promociones"]
PESOS = _perfil.PESOS_TELEFONO
# Quien no vende algo del teléfono y no dice a quién (8-dic-2026): negocios de barrio variados, con local y clientes
# particulares. Sin restaurantes ni bares: copan la búsqueda y casi nunca tienen quien decida en el local.
CATEGORIAS_GENERALES = [
    "beauty_salon", "hair_salon", "dental_clinic", "physical_therapy", "gym", "real_estate_agent",
    "automotive_repair", "clothing_store", "veterinarian", "furniture_store",
]

ETIQUETAS = {
    "plumbing": "Fontanería", "hvac_service": "Climatización", "key_and_locksmith": "Cerrajería",
    "electrician": "Electricista", "altering_and_remodeling_contractor": "Reformas",
    "automotive_repair": "Taller", "dental_clinic": "Clínica dental", "general_dentistry": "Dentista",
    "physical_therapy": "Fisioterapia", "veterinarian": "Veterinario",
}
MAX_POR_TIPO = 4
ATRIBUCION = "Datos: © Overture Maps Foundation (CDLA-Permissive-2.0) · © colaboradores de OpenStreetMap"
COMO_LLAMAR = ("Llama de negocio a negocio: di quién eres y para qué llamas, cuelga al primer «no» y, si es el móvil "
               "de un autónomo, mira antes la Lista Robinson (listarobinson.es).")


def _cz(args, env, timeout=120):
    """Lanza una orden de la skill en la carpeta de trabajo. -> (código, salida)."""
    try:
        r = subprocess.run([sys.executable, str(AQUI / "cz.py")] + args, env=env, capture_output=True, text=True,
                           timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 2, "tardó demasiado"


def categorias_de(tipo, telefono=True):
    """Claves de Overture para un tipo en llano. -> (claves, reconocido: bool)."""
    defecto = CATEGORIAS_DEFECTO if telefono else CATEGORIAS_GENERALES
    if not (tipo or "").strip():
        return list(defecto), True
    try:
        import overture
        claves = [c["clave"] for c in overture.categorias(tipo) if "sin etiqueta propia" not in c["etiqueta"]]
        # «fisioterapia» casa también con «Orientación y terapia»: si alguna categoría tiene una palabra que empieza
        # como lo pedido (etiqueta o sinónimos), se quedan solo esas.
        raices = [w[:6] for w in re.split(r"[^a-z]+", comun.sin_tildes(tipo).lower()) if len(w) > 3]
        fuertes = []
        for clave, etiqueta, _g, sinonimos in overture.CATEGORIAS:
            if clave not in claves:
                continue
            palabras = re.split(r"[^a-z]+", comun.sin_tildes(etiqueta + " " + sinonimos).lower())
            if any(p.startswith(r) for r in raices for p in palabras if p):
                fuertes.append(clave)
        claves = fuertes or claves
    except Exception:
        claves = []
    if not claves:
        return list(defecto), False
    return claves[:8], True


def _radio_inicial(zona):
    """Barrio o pueblo: 2,5 km; ciudad grande: 4 km (la tesela de Overture mide unos 2 km)."""
    try:
        s, o, n, e = zona["bbox"]
        diag = comun.haversine_km(s, o, n, e)
    except Exception:
        return 3.0
    return 2.5 if diag < 6 else 4.0


def _negocio(zona, claves, tipo, pf=None):
    pf = pf or _perfil.perfil()
    tel = pf["telefono"]
    palabras = [t for t in re.split(r"[,;/]+| y ", tipo or "") if t.strip()] or (PALABRAS_SI_DEFECTO if tel else [])
    return {
        "nombre": "Diez leads", "oferta": pf["oferta"],
        "pais": (zona.get("pais") or "ES").upper(),
        "base": {"direccion": zona["nombre"], "lat": zona["lat"], "lon": zona["lon"]},
        "zona": {"nombre": zona["nombre"], "radio_km": 8},
        "cliente_ideal": (tipo or ("negocios con mucho teléfono: oficios a domicilio y talleres de 3 a 9 empleados, sin "
                                   "recepción, con el dueño al móvil y trabajando para particulares" if tel
                                   else "negocios de barrio con local y clientes particulares")),
        "categorias": {"overture": claves, "osm": []},
        "palabras_si": [p.strip() for p in palabras],
        "palabras_no": (PALABRAS_NO if tel else []) + pf["palabras_no"],
        "senales_que_importan": [] if tel else pf["senales_que_importan"], "canales": pf["canales"],
        "se_desplaza": pf["se_desplaza"], "max_min_andando": max(pf["max_min_andando"], 40 if tel else 0),
        "ticket": pf["ticket"],
        "pesos": pf["pesos"], "contador": False, "proyecto": False, "tope_por_marca": 1,
    }


def _escribir_negocio(carpeta, negocio):
    texto = ("# Negocio de prueba (orden diez)\n\nLo escribe diez.py para una sola corrida.\n\n```json\n%s\n```\n"
             % json.dumps(negocio, ensure_ascii=False, indent=1))
    (carpeta / "negocio.md").write_text(texto, encoding="utf-8")


def porque(f, telefono=True):
    """Frases cortas del porqué, solo con lo que trae la ficha. La primera es la más fuerte. Sin teléfono (quien no
    vende algo que viva de las llamadas), solo lo que es un hecho útil para él: móvil del dueño, web y distancia."""
    out = []
    if not telefono:
        if not f.get("web"):
            out.append("Su ficha no trae web: quien le busca solo encuentra su ficha del mapa.")
        if f.get("telefono_tipo") == "movil":
            out.append("Publica un móvil: lo coge el dueño, hablas con quien decide.")
        m = f.get("min_andando")
        km = f.get("distancia_km")
        if isinstance(m, (int, float)) and m <= 30:
            out.append("A %d min andando de ti." % max(1, round(m)))
        elif isinstance(km, (int, float)):
            out.append("A %s km de ti." % (("%.1f" % km).replace(".", ",")))
        return out[:4]
    tipo_canal = ""
    try:
        import canal as _canal
        tipo_canal = _canal.tipo_de_negocio(f).get("id", "")
    except Exception:
        pass
    res = f.get("resenas")
    if isinstance(res, (int, float)) and res >= 150:
        out.append("%d reseñas: mucha gente le busca y le llama." % res)
    if f.get("recepcion") is True:
        out.append("Tiene a alguien en recepción: el teléfono es parte de su día.")
    prof = f.get("profesionales")
    if isinstance(prof, (int, float)) and prof >= 2:
        out.append("Atienden %d profesionales: varias agendas que se llenan por teléfono." % prof)
    if tipo_canal == "oficio":
        out.append("Oficio a domicilio: trabaja fuera y el teléfono le suena en plena faena.")
    if f.get("telefono_tipo") == "movil":
        out.append("Publica un móvil: lo suele coger el dueño, con las manos en el trabajo.")
    if _exp.es_cita(f.get("categoria")):
        out.append("Las citas se piden llamando.")
    try:
        import puntuar as _p
        h = _p.horas_semana(f.get("horario"))
        if h and h.get("horas", 0) >= 50:
            out.append("Abre unas %d horas a la semana: muchas horas en las que entra una llamada." % h["horas"])
    except Exception:
        pass
    m = f.get("min_andando")
    km = f.get("distancia_km")
    if isinstance(m, (int, float)) and m <= 30:
        out.append("A %d min andando de ti." % max(1, round(m)))
    elif isinstance(km, (int, float)):
        out.append("A %s km de ti." % (("%.1f" % km).replace(".", ",")))
    return out[:4]


def _etiqueta(cat):
    if cat in ETIQUETAS:
        return ETIQUETAS[cat]
    try:
        import overture
        for clave, etiqueta, _g, _s in overture.CATEGORIAS:
            if clave == cat:
                return etiqueta
    except Exception:
        pass
    return (cat or "").replace("_", " ").capitalize()


def _mapa(f):
    q = ", ".join(x for x in (f.get("nombre"), f.get("direccion"), f.get("municipio")) if x)
    return "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote(q)


def elegir(fichas, n=10):
    """Los n mejores con teléfono, sin portales ni repetidos y con variedad de tipo; los de dominio muerto, al final."""
    buenas = [f for f in fichas if f.get("telefono") and not f.get("no_contactar") and not _generico(f)
              and not _portal(f)
              and (f.get("estado_ficha") or "activa") == "activa"]
    buenas.sort(key=lambda f: (dominio_muerto(f), -(f.get("puntuacion") or 0),
                               f.get("distancia_km") if f.get("distancia_km") is not None else 99))
    out, tels, por_tipo = [], set(), {}
    for f in buenas:
        if f["telefono"] in tels:
            continue
        t = f.get("categoria") or ""
        if por_tipo.get(t, 0) >= MAX_POR_TIPO:
            continue
        tels.add(f["telefono"])
        por_tipo[t] = por_tipo.get(t, 0) + 1
        out.append(f)
        if len(out) >= n:
            break
    if len(out) < n:                       # si la variedad deja hueco, se rellena con lo siguiente
        for f in buenas:
            if len(out) >= n:
                break
            if f["telefono"] not in tels:
                tels.add(f["telefono"])
                out.append(f)
    return out


# ---------------------------------------------------------------------------
# El expediente de cada negocio (3-dic-2026, «que se sienta premium»): las señales con de dónde salen, su puesto,
# la competencia que tiene cerca, el dato más fuerte para entrar y la franja orientativa. Solo hechos de la ficha;
# lo que no consta no sale. Nunca nombres de personas (ni el administrador ni el titular de un autónomo).
# ---------------------------------------------------------------------------

CANDIDATOS_WEB = 14            # webs que se leen: las de los 14 mejores antes de leerlas
PRESUPUESTO_WEB = 22.0         # segundos como mucho leyendo webs; lo que no llega se queda como estaba
PAGINAS_WEB = 3
def _leer_webs(fichas, candidatos, presupuesto=PRESUPUESTO_WEB):
    """Lee a la vez la web de cada candidato (web.auditar_ficha) con un tope de tiempo. Trabaja sobre copias y solo
    se queda con las que acaban a tiempo: lo que no llega no cambia nada. Cambia `fichas` en su sitio. -> leídas."""
    try:
        import web as _web
    except Exception:
        return 0
    copias = {f["id"]: copy.deepcopy(f) for f in candidatos if f.get("web") and f.get("id")}
    if not copias:
        return 0
    ex = cf.ThreadPoolExecutor(max_workers=len(copias))
    futuros = {ex.submit(_web.auditar_ficha, c, PAGINAS_WEB, 0.3): i for i, c in copias.items()}
    hechos, _ = cf.wait(futuros, timeout=presupuesto)
    ex.shutdown(wait=False, cancel_futures=True)
    sitio = {f.get("id"): k for k, f in enumerate(fichas)}
    leidas = 0
    for fu in hechos:
        i = futuros[fu]
        try:
            r = fu.result()
        except Exception:
            continue
        if i in sitio:
            fichas[sitio[i]] = copias[i]
            leidas += r.get("estado") in ("ok", "caida", "solo_redes")
    return leidas


def a_lead(f, orden, todas=None, pf=None):
    pf = pf or _perfil.perfil()
    tel = comun.norm_telefono(f.get("telefono"), (f.get("pais") or "ES")) or {}
    canal = f.get("canal") or "llamada"
    return {
        "orden": orden,
        "nombre": f.get("nombre") or "",
        "tipo": _etiqueta(f.get("categoria")),
        "telefono": tel.get("e164") or f.get("telefono"),
        "telefono_ver": tel.get("nacional") or f.get("telefono"),
        "movil": f.get("telefono_tipo") == "movil",
        "web": f.get("web") or "",
        "direccion": ", ".join(x for x in (f.get("direccion"), f.get("municipio")) if x),
        "min_andando": round(f["min_andando"]) if isinstance(f.get("min_andando"), (int, float)) else None,
        "km": round(f["distancia_km"], 1) if isinstance(f.get("distancia_km"), (int, float)) else None,
        "porque": porque(f, pf["telefono"]),
        "canal": "visita" if canal == "visita" else "llamada",
        "puntuacion": f.get("puntuacion"),
        "mapa": _mapa(f),
        "expediente": _exp.expediente(f, todas, pf["pesos"], pf["telefono"], pf["senales_que_importan"]),
    }


def diez(zona_texto, tipo="", pais=None, n=10, carpeta=None, leer_webs=True, respuestas=None):
    """La corrida entera. Nunca lanza: devuelve {"ok": False, "error", "motivo"} si algo falla. `respuestas`: lo que
    contestó en la entrevista corta (perfil.py: oferta, precio, cliente, como, alcance, evitar); sin ella, el agente
    de llamadas."""
    t0 = time.time()
    pf = _perfil.perfil(respuestas)
    zona_texto = re.sub(r"\s+", " ", str(zona_texto or "")).strip()[:120]
    tipo = re.sub(r"\s+", " ", str(tipo or pf["cliente"] or "")).strip()[:60]
    if len(zona_texto) < 2:
        return {"ok": False, "error": "zona", "motivo": "Falta la zona."}
    propia = carpeta is None
    carpeta = pathlib.Path(carpeta or tempfile.mkdtemp(prefix="cz-diez-"))
    carpeta.mkdir(parents=True, exist_ok=True)
    cache = os.environ.get("CAZALEADS_CACHE")
    if cache and not (carpeta / "cache").exists():
        pathlib.Path(cache).mkdir(parents=True, exist_ok=True)
        os.symlink(cache, carpeta / "cache")
    antes = os.environ.get("CAZALEADS_DIR")
    os.environ["CAZALEADS_DIR"] = str(carpeta)
    env = dict(os.environ)
    try:
        zona = comun.resolver_zona(zona_texto, pais=pais)
        if not zona:
            return {"ok": False, "error": "zona", "motivo": "No encuentro «%s». Prueba con barrio y ciudad." % zona_texto}
        claves, reconocido = categorias_de(tipo, pf["telefono"])
        _escribir_negocio(carpeta, _negocio(zona, claves, tipo if reconocido else "", pf))
        radio = min(_radio_inicial(zona), pf["radio_km"])
        fichas = []
        for intento in range(2):
            cod, salida = _cz(["buscar", "--fuente", "overture", "--lat", str(zona["lat"]), "--lon", str(zona["lon"]),
                               "--radio", str(radio), "--limite", "400", "--cat"] + claves, env)
            if cod not in (0,):
                return {"ok": False, "error": "fuente", "motivo": "La búsqueda no ha respondido. Prueba en un rato."}
            for orden in (["fusionar"], ["geo"], ["puntuar"], ["canal"]):
                _cz(orden, env)
            fichas = comun.cargar_fichas()
            con_tel = [f for f in fichas if f.get("telefono")]
            if len(con_tel) >= 3 * n or radio >= 8:
                break
            radio = 8.0                     # pueblo o zona floja: se abre una vez, hasta unos 8 km
            for p in (carpeta / "crudo").glob("*.jsonl"):
                p.unlink()
        con_tel = [f for f in fichas if f.get("telefono")]
        portales = sum(1 for f in con_tel if _generico(f) or _portal(f))
        leidas = 0
        if leer_webs and fichas:
            leidas = _leer_webs(fichas, elegir(fichas, CANDIDATOS_WEB))
            if leidas:                      # con lo leído se vuelve a puntuar y a decidir canal
                comun.guardar_fichas(fichas)
                for orden in (["puntuar"], ["canal"]):
                    _cz(orden, env)
                fichas = comun.cargar_fichas()
        elegidos = elegir(fichas, n)
        avisos = []
        if tipo and not reconocido:
            avisos.append("No he reconocido «%s» como tipo de negocio: te dejo %s." % (
                tipo, "los que más teléfono suelen tener" if pf["telefono"] else "negocios de barrio variados"))
        if len(elegidos) < n:
            avisos.append("En esta zona solo salen %d con teléfono. Prueba con la ciudad entera." % len(elegidos))
        return {
            "ok": True,
            "zona": {"nombre": zona["nombre"], "lat": zona["lat"], "lon": zona["lon"]},
            "tipo": tipo if reconocido else "",
            "radio_km": radio,
            "encontrados": len([f for f in fichas if f.get("telefono")]),
            "para": {"oferta": pf["oferta"], "telefono": pf["telefono"], "familia": pf["familia"]},
            "leads": [a_lead(f, i + 1, fichas, pf) for i, f in enumerate(elegidos)],
            "informe": {"analizados": len(fichas), "con_telefono": len(con_tel), "portales": portales,
                        "webs_leidas": leidas,
                        "senales": sum(len(senales_de(f, fichas, pf["telefono"], pf["senales_que_importan"]))
                                       for f in elegidos)},
            "avisos": avisos,
            "como_llamar": COMO_LLAMAR,
            "atribucion": ATRIBUCION,
            "segundos": round(time.time() - t0, 1),
        }
    except Exception as e:                  # contrato: nunca lanzar hacia fuera
        comun.anotar_intento("diez", "diez", "error", type(e).__name__, 0, time.time() - t0)
        return {"ok": False, "error": "interno", "motivo": "Algo ha fallado al buscar. Prueba otra vez."}
    finally:
        if antes is None:
            os.environ.pop("CAZALEADS_DIR", None)
        else:
            os.environ["CAZALEADS_DIR"] = antes
        if propia:
            shutil.rmtree(carpeta, ignore_errors=True)


def cmd_diez(args):
    respuestas = {k: getattr(args, k, None) for k in ("oferta", "precio", "como", "alcance", "evitar")}
    r = diez(args.zona, args.tipo or "", pais=args.pais, n=args.n, carpeta=args.carpeta, leer_webs=not args.sin_webs,
             respuestas=respuestas)
    if args.json:
        print(json.dumps(r, ensure_ascii=False))
        return 0 if r.get("ok") else 2
    if not r.get("ok"):
        print(r.get("motivo"))
        return 2
    print("Tus %d primeros leads cerca de %s (%s s, %d con teléfono en %s km):\n"
          % (len(r["leads"]), r["zona"]["nombre"], r["segundos"], r["encontrados"], r["radio_km"]))
    for l in r["leads"]:
        print("%2d. %s · %s · %s%s" % (l["orden"], l["nombre"], l["tipo"], l["telefono_ver"], " · " + l["web"] if l["web"] else ""))
        print("    %s · %s" % (l["direccion"], "ve a verle" if l["canal"] == "visita" else "llámale"))
        e = l.get("expediente") or {}
        if e.get("dato"):
            print("    > " + e["dato"])
        for s in e.get("senales") or []:
            print("    - %s (%s): %s" % (s["titulo"], s["de"], s["detalle"]))
        if e.get("franja"):
            print("    Cuándo: " + e["franja"])
    for a in r["avisos"]:
        print("\nAviso: " + a)
    print("\n" + r["como_llamar"])
    print(r["atribucion"])
    return 0


def registrar(sub):
    p = sub.add_parser("diez", help="los diez primeros leads de una zona para quien vende un agente de llamadas",
                       description=__doc__.split("\n\nUso")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--zona", required=True, help="barrio, pueblo o ciudad: «Chamberí, Madrid»")
    p.add_argument("--tipo", help="tipo de negocio en llano: «talleres», «fisioterapia»")
    p.add_argument("--pais", help="código de país de 2 letras para resolver la zona")
    p.add_argument("--oferta", help="qué vende quien busca: «webs», «gestión de redes» (sin ella, agente de llamadas)")
    p.add_argument("--precio", help="a qué precio, más o menos: «1.500 €», «50 € al mes»")
    p.add_argument("--como", help="cómo entra: llamar, visitar o las dos")
    p.add_argument("--alcance", help="hasta dónde se mueve: barrio, ciudad o remoto")
    p.add_argument("--evitar", help="a quién no: «gestorías, franquicias»")
    p.add_argument("--n", type=int, default=10, help="cuántos (por defecto 10)")
    p.add_argument("--carpeta", help="carpeta de trabajo (por defecto, una temporal que se borra)")
    p.add_argument("--sin-webs", action="store_true", help="no lee las webs (unos 5 s en vez de unos 25 s)")
    p.add_argument("--json", action="store_true", help="salida en JSON")
    p.set_defaults(func=cmd_diez)
    return p
