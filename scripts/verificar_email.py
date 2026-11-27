#!/usr/bin/env python3
"""verificar_email.py · etiqueta cada email de las fichas SIN enviar nada.

Qué hace
    Pasa cada email por capas, de la barata a la cara, y para en cuanto una capa decide:

      1. sintaxis      regex pragmática (parte local <= 64, total <= 254, sin «..»)  -> sintaxis-invalida
      2. desechable    lista descargada y cacheada (disposable-email-domains); si no se puede
                       bajar, una lista mínima empaquetada                           -> desechable
      3. rol/genérico  info@, contacto@, hola@, administracion@...                   -> rol-generico
      4. MX            DNS sobre HTTPS (Cloudflare, con Google de respaldo) por comun.http_get.
                       Un MX nulo («0 .», RFC 7505) no cuenta                         -> sin-MX
      5. SMTP          OPCIONAL y APAGADO por defecto (--smtp): RCPT TO sin DATA, sonda de
                       catch-all con un usuario aleatorio, EHLO con el nombre real de la máquina,
                       tope de sondeos y pausa. Si el puerto 25 no abre, se dice y se sigue.

    Etiquetas (contratos.md §4): valido-smtp | probable | catch-all | rol-generico | desechable |
    sin-MX | sintaxis-invalida | sin-comprobar. Orden de veredicto: lo inválido gana a lo de rol
    (un rol sin dominio válido es sin-MX, no rol-generico). «valido-smtp» solo significa «el servidor
    de correo acepta esa dirección», nunca «la persona existe».

    Actualiza en cada ficha: email_estado, confianza.email y un bloque email_verificacion con el
    detalle (capas, MX, proveedor, motivo, fecha). No envía nada: el SMTP se queda en RCPT TO.

Uso
    python3 scripts/cz.py verificar                 # fichas.jsonl: sintaxis, desechable, rol, MX
    python3 scripts/cz.py verificar --smtp          # además RCPT TO (puerto 25; mira el aviso)
    python3 scripts/cz.py verificar --email info@ejemplo.es   # un solo correo, sin tocar fichas
    python3 scripts/verificar_email.py --help       # también suelto
    En código: verificar_email.verificar_email("a@b.es") -> dict; verificar_fichas(fichas) -> dict

Códigos de salida: 0 hubo resultado útil (o no había nada que verificar), 2 la red de DNS falló
    por completo, 1 uso incorrecto.

De qué ficha sale cada idea (docs/investigacion/)
    repo-check-if-email-exists.md: cascada con salidas tempranas barato->caro (§4.1, idea 1), MX
        sin dependencias por DoH y MX nulo (idea 2), sonda de catch-all de 15 caracteres (idea 3),
        tabla de cadenas de error del RCPT con su orden (§4.4, idea 4: aquí propia, como datos),
        proveedor por sufijo del MX (idea 5), «ante la duda, no concluir» (idea 6), sugerencia de
        typos por Levenshtein con umbral estricto (idea 7), EHLO coherente (idea 8) y las trampas
        de §9 (no suplantar gmail.com, no sondeo masivo, avisar del puerto 25, B2C fuera del SMTP).
    fuentes-decisor-y-contacto.md («Verificación sin enviar» y «La realidad del puerto 25»):
        capas, lista de desechables ~10 455 dominios, DoH de Cloudflare, Status 3 = NXDOMAIN,
        sin Answer = A implícito, etiquetas exactas, SMTP opcional con prueba de puerto y límites.

No se copia código de repos ajenos: es reescritura propia desde las fichas.
"""
import argparse
import datetime
import os
import random
import re
import smtplib
import socket
import string
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

ETAPA = "verificar"

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

ESTADOS = ("valido-smtp", "probable", "catch-all", "rol-generico", "desechable",
           "sin-MX", "sintaxis-invalida", "sin-comprobar")

URL_DESECHABLES = ("https://raw.githubusercontent.com/disposable-email-domains/"
                   "disposable-email-domains/main/disposable_email_blocklist.conf")
URLS_DOH = ("https://cloudflare-dns.com/dns-query", "https://dns.google/resolve")

# Lista mínima de respaldo (dominios desechables muy conocidos). Solo se usa si la lista completa
# no se puede bajar ni está en caché.
DESECHABLES_MINIMOS = frozenset("""
mailinator.com guerrillamail.com guerrillamail.net guerrillamail.org guerrillamail.biz sharklasers.com
grr.la 10minutemail.com 10minutemail.net 20minutemail.com temp-mail.org temp-mail.io tempmail.com
tempmail.net tempail.com yopmail.com yopmail.fr yopmail.net throwawaymail.com trashmail.com
trashmail.net trashmail.de dispostable.com getnada.com nada.email maildrop.cc mailnesia.com
mintemail.com mytemp.email fakeinbox.com spamgourmet.com mailcatch.com mohmal.com emailondeck.com
burnermail.io discard.email moakt.com tmpmail.org tmpmail.net 33mail.com anonbox.net
getairmail.com jetable.org spambox.us spam4.me tempinbox.com 0-mail.com
""".split())

# Partes locales de rol, además de comun.GENERICOS (se comparan sin tildes y sin dígitos finales).
ROLES = frozenset("""
info informacion informaciones contacto contactar contact contacta hola hello hi admin administracion
administrador administrativo ventas venta comercial comerciales oficina reservas reserva recepcion
reception soporte support ayuda atencion atencioncliente atencionalcliente clientes cliente secretaria
gerencia gerente direccion director pedidos pedido citas cita consultas consulta correo mail web webmaster
noreply no-reply donotreply do-not-reply sales office booking bookings marketing facturacion factura
facturas compras rrhh empleo trabajo trabaja prensa press tienda online general mensajes
postmaster abuse hostmaster root dpo privacidad privacy legal rgpd lopd compliance seguridad security
sugerencias quejas reclamaciones envios pedidosonline soporteweb newsletter boletin team equipo
""".split())

# Proveedores de internet y correo gratuito/personal: no se sondean por SMTP (RGPD y reputación de IP).
# Se reutiliza comun.es_correo_gratuito; esto añade los que no sirven para sondear por su cuenta.
MX_NO_SONDEABLES = ("yahoodns.net", "icloud.com", "me.com", "mail.protection.outlook.com",
                    "olc.protection.outlook.com")
# Nota: Microsoft 365 acepta casi todo; se deja fuera del SMTP para no dar falsos «valido-smtp».

PROVEEDORES_MX = (            # (sufijo del host MX, nombre). Primero el más específico.
    ("olc.protection.outlook.com", "microsoft-personal"),
    ("mail.protection.outlook.com", "microsoft-365"),
    ("mx.microsoft", "microsoft-365"),
    ("googlemail.com", "google"), ("google.com", "google"),
    ("yahoodns.net", "yahoo"),
    ("pphosted.com", "proofpoint"), ("ppe-hosted.com", "proofpoint"),
    ("mimecast.com", "mimecast"),
    ("ionos.es", "ionos"), ("ionos.com", "ionos"), ("kundenserver.de", "ionos"),
    ("ovh.net", "ovh"), ("mail.ovh.net", "ovh"),
    ("iberlayer.com", "iberlayer"), ("arsys.es", "arsys"), ("dinahosting.com", "dinahosting"),
    ("zoho.com", "zoho"), ("zoho.eu", "zoho"), ("secureserver.net", "godaddy"),
    ("protonmail.ch", "proton"), ("icloud.com", "icloud"),
)

PROVEEDORES_TYPO = ("gmail.com", "yahoo.com", "yahoo.es", "outlook.com", "outlook.es", "hotmail.com",
                    "hotmail.es", "protonmail.com", "icloud.com", "telefonica.net", "movistar.es",
                    "terra.es", "ono.com")

# Confianza máxima del email según el estado (ver confianza_para()).
TOPE_CONFIANZA = {"valido-smtp": 0.95, "probable": 0.70, "catch-all": 0.45, "rol-generico": 0.65,
                  "desechable": 0.05, "sin-MX": 0.0, "sintaxis-invalida": 0.0, "sin-comprobar": 0.50}
BASE_SI_NO_HAY = {"valido-smtp": 0.90, "probable": 0.60, "catch-all": 0.40, "rol-generico": 0.55,
                  "sin-comprobar": 0.30}

# Cadenas de error del servidor al RCPT TO, en minúsculas. Son datos (hechos observados en servidores
# reales, ver la ficha de check-if-email-exists §4.4), no código. El orden de decisión está en
# clasificar_rcpt().
_BLOQUEO_IP = ("blacklist", "black list", "block list", "blocklist", "spamhaus", "dnsbl", "abusix",
               "banned", "blocked", "poor reputation", "junkmail", "refused by proofpoint",
               "sbrs score", "relaying denied", "relay not permitted", "access denied",
               "administratively denied", "connection rejected", "not yet authorized", "spam")
_NECESITA_RDNS = ("reverse hostname", "reverse dns", "rdns", "ptr record")
_GREYLIST = ("greylist", "graylist", "grey-list", "gray-list", "postgrey", "try again later",
             "temporarily deferred", "temporarily rejected")
_DESHABILITADO = ("disabled", "discontinued", "inactive", "suspended", "deactivated")
_LLENO = ("insufficient", "mailbox full", "mailbox is full", "quota exceeded", "over quota",
          "too many messages", "out of storage", "exceeded storage", "storage allocation")
_LIMITA = ("receiving mail at a rate that",)
_NO_EXISTE = ("address rejected", "unrouteable", "does not exist", "doesn't exist", "doesnt exist",
              "invalid address", "invalid recipient", "user unknown", "unknown user", "no such user",
              "no such recipient", "no such address", "mailbox not found", "invalid mailbox", "no mailbox",
              "no such mailbox", "not our customer", "account closed", "mailbox unavailable",
              "not a valid mailbox", "unknown local part", "no longer available", "could not be found",
              "no such person", "address error", "address is not handled", "recipient not found",
              "recipient unknown", "unknown recipient", "verify address failed", "unable to verify user",
              "utilisateur inconnu", "no mail-enabled", "user not found", "unknown mailbox",
              "recipient address rejected", "5.1.1", "5.1.10", "usuario desconocido", "no existe")

_RE_LOCAL = re.compile(r"^[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*$")
_RE_ETIQ = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
_RE_TLD = re.compile(r"^([a-z]{2,63}|xn--[a-z0-9-]{2,59})$")

DIAS_VIGENCIA = 90        # contratos.md §8.9: con más de 90 días se reverifica

# Estado de la sesión (se reinicia con _reset()).
_ESTADO = {}


def _reset():
    """Vacía cachés y contadores en memoria (los tests y cada ejecución de la CLI)."""
    _ESTADO.clear()
    _ESTADO.update({"desechables": None, "mx": {}, "catchall": {}, "sondeos": 0, "fallos_25": 0,
                    "puerto25_bloqueado": False, "aviso_25": False, "saltados_tope": 0, "red_dns_caida": 0, "red_dns_ok": 0})


_reset()


# ---------------------------------------------------------------------------
# Capa 1 · sintaxis
# ---------------------------------------------------------------------------

def limpiar_email(texto):
    """«<Mailto:Ana@Ejemplo.ES>» -> «Ana@ejemplo.es» (el dominio va en minúsculas; la parte local se respeta)."""
    t = str(texto or "").strip().strip("<>").strip()
    if t.lower().startswith("mailto:"):
        t = t[7:]
    t = t.split("?", 1)[0].strip().strip("<>").strip()
    if "@" not in t:
        return t
    local, _, dom = t.rpartition("@")
    return local + "@" + dom.lower().rstrip(".")


def dominio_idna(dominio):
    """Dominio en ASCII (punycode) para el DNS; None si no se puede."""
    try:
        return dominio.encode("idna").decode("ascii").lower()
    except (UnicodeError, ValueError):
        return None


def comprobar_sintaxis(email):
    """(ok, motivo, local, dominio). Regex pragmática, no la RFC entera."""
    e = limpiar_email(email)
    if not e:
        return False, "vacío", "", ""
    if len(e) > 254:
        return False, "demasiado largo (más de 254 caracteres)", "", ""
    if e.count("@") != 1:
        return False, "debe tener una sola @", "", ""
    local, dom = e.split("@")
    if not local or not dom:
        return False, "falta la parte antes o después de la @", local, dom
    if len(local) > 64:
        return False, "la parte local pasa de 64 caracteres", local, dom
    if ".." in local or not _RE_LOCAL.match(local):
        return False, "la parte local tiene caracteres o puntos no válidos", local, dom
    ascii_dom = dominio_idna(dom)
    if not ascii_dom or "." not in ascii_dom:
        return False, "el dominio no es válido", local, dom
    etiquetas = ascii_dom.split(".")
    if not all(_RE_ETIQ.match(x) for x in etiquetas) or not _RE_TLD.match(etiquetas[-1]):
        return False, "el dominio no es válido", local, dom
    return True, "", local, ascii_dom


# ---------------------------------------------------------------------------
# Capa 2 · desechable
# ---------------------------------------------------------------------------

def _parsear_lista(texto):
    out = set()
    for linea in str(texto or "").splitlines():
        t = linea.strip().lower()
        if t and not t.startswith("#") and " " not in t:
            out.add(t)
    return out


def cargar_desechables(descargar=True):
    """Conjunto de dominios desechables. Lo baja una vez (caché 30 días de comun) y, si no puede,
    usa la lista mínima empaquetada. Devuelve (conjunto, origen)."""
    if _ESTADO.get("desechables") is not None:
        return _ESTADO["desechables"]
    conjunto, origen = set(DESECHABLES_MINIMOS), "lista mínima empaquetada"
    if descargar:
        try:
            r = comun.http_get(URL_DESECHABLES, robots=False, cache_dias=30, pausa=1.0, timeout=30)
        except Exception as e:  # comun no lanza, pero por si acaso
            r = None
            comun.anotar_intento(ETAPA, "desechables", "error", str(e)[:120])
        if r is not None and r.ok:
            lista = _parsear_lista(r.texto)
            if len(lista) >= 50:         # una lista de verdad, no una página de error
                conjunto = lista | set(DESECHABLES_MINIMOS)
                origen = "lista descargada (%d dominios)%s" % (len(lista), ", de caché" if r.de_cache else "")
                comun.anotar_intento(ETAPA, "desechables", "hit", origen, n=len(lista))
            else:
                comun.anotar_intento(ETAPA, "desechables", "error", "lista descargada demasiado corta")
        elif r is not None:
            comun.anotar_intento(ETAPA, "desechables", "muro" if r.muro else "error",
                                 (r.error or "HTTP %s" % r.status)[:120])
    _ESTADO["desechables"] = (conjunto, origen)
    return _ESTADO["desechables"]


def es_desechable(dominio, descargar=True):
    """¿El dominio (o un dominio padre suyo) está en la lista de desechables?"""
    conjunto, _ = cargar_desechables(descargar)
    partes = str(dominio or "").lower().split(".")
    return any(".".join(partes[i:]) in conjunto for i in range(len(partes) - 1))


# ---------------------------------------------------------------------------
# Capa 3 · rol / genérico
# ---------------------------------------------------------------------------

def es_rol(email_o_local):
    """¿Buzón de rol y no de una persona? Une comun.es_email_generico con la lista de roles de aquí."""
    t = str(email_o_local or "").strip().lower()
    if not t:
        return False
    local = t.rsplit("@", 1)[0] if "@" in t else t
    if comun.es_email_generico(local + "@x.es"):
        return True
    local = comun.sin_tildes(local).split("+", 1)[0]
    local = re.sub(r"[.\-_]?\d+$", "", local)
    return local in ROLES or local.replace(".", "").replace("-", "").replace("_", "") in ROLES


# ---------------------------------------------------------------------------
# Capa 4 · MX por DNS sobre HTTPS
# ---------------------------------------------------------------------------

def _doh(dominio, tipo):
    """Una consulta DoH. Devuelve (json | None, error | None). Prueba Cloudflare y luego Google."""
    ultimo = None
    for url in URLS_DOH:
        try:
            r = comun.http_get(url, params={"name": dominio, "type": tipo},
                               cabeceras={"Accept": "application/dns-json"},
                               robots=False, cache_dias=2, pausa=0.3, timeout=15)
        except Exception as e:
            ultimo = "excepción: %s" % e
            continue
        if not r.ok:
            ultimo = r.error or "HTTP %s" % r.status
            continue
        j = r.json()
        if isinstance(j, dict) and "Status" in j:
            return j, None
        ultimo = "respuesta DNS ilegible"
    return None, ultimo or "sin respuesta"


def _registros(j, tipo_num):
    out = []
    for a in (j or {}).get("Answer") or []:
        if isinstance(a, dict) and a.get("type") == tipo_num and a.get("data"):
            out.append(str(a["data"]).strip())
    return out


def consultar_mx(dominio):
    """Resuelve el correo de un dominio. Devuelve un dict:
        {"estado": "ok"|"sin-mx"|"mx-nulo"|"mx-implicito"|"error", "mx": [(pref, host)...] ordenados,
         "motivo": str, "nxdomain": bool}
    «error» = no se pudo consultar (no es lo mismo que «no tiene MX»). Un MX nulo («0 .») no cuenta."""
    cache = _ESTADO["mx"]
    if dominio in cache:
        return cache[dominio]
    j, err = _doh(dominio, "MX")
    if j is None:
        _ESTADO["red_dns_caida"] += 1
        comun.anotar_intento(ETAPA, "doh-mx", "error", "%s: %s" % (dominio, err))
        res = {"estado": "error", "mx": [], "motivo": "no se pudo consultar el DNS (%s)" % err,
               "nxdomain": False}
        return res            # los errores no se cachean: se puede reintentar
    _ESTADO["red_dns_ok"] += 1
    if j.get("Status") == 3:
        res = {"estado": "sin-mx", "mx": [], "nxdomain": True, "motivo": "el dominio no existe (NXDOMAIN)"}
    elif j.get("Status") not in (0, None):
        _ESTADO["red_dns_caida"] += 1
        res = {"estado": "error", "mx": [], "nxdomain": False,
               "motivo": "el DNS respondió con error %s" % j.get("Status")}
        return res
    else:
        crudos, nulos = [], 0
        for dato in _registros(j, 15):
            m = re.match(r"^(\d+)\s+(\S+)$", dato)
            if not m:
                continue
            host = m.group(2).rstrip(".").lower()
            if host == "":
                nulos += 1          # «0 .»: MX nulo, el dominio declara que no recibe correo
                continue
            crudos.append((int(m.group(1)), host))
        crudos.sort()
        if crudos:
            res = {"estado": "ok", "mx": crudos, "nxdomain": False, "motivo": ""}
        elif nulos:
            res = {"estado": "mx-nulo", "mx": [], "nxdomain": False,
                   "motivo": "MX nulo (el dominio declara que no recibe correo)"}
        else:
            # Sin MX pero el dominio existe: RFC 5321 manda usar el registro A como MX implícito.
            ja, erra = _doh(dominio, "A")
            if ja is not None and _registros(ja, 1):
                res = {"estado": "mx-implicito", "mx": [(0, dominio)], "nxdomain": False,
                       "motivo": "sin registro MX; recibe correo por su registro A (implícito)"}
            elif ja is None:
                return {"estado": "error", "mx": [], "nxdomain": False,
                        "motivo": "no se pudo consultar el DNS (%s)" % erra}
            else:
                res = {"estado": "sin-mx", "mx": [], "nxdomain": False,
                       "motivo": "el dominio no tiene registros MX ni A"}
    cache[dominio] = res
    return res


def proveedor_de_mx(mx):
    """Nombre del proveedor de correo por el sufijo del host MX de menor preferencia ('' si no se conoce)."""
    if not mx:
        return ""
    host = mx[0][1].lower().rstrip(".")
    for sufijo, nombre in PROVEEDORES_MX:
        if host == sufijo or host.endswith("." + sufijo):
            return nombre
    return ""


def _levenshtein(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def sugerir_dominio(dominio):
    """Typo probable de un proveedor común (gmial.com -> gmail.com). Umbral <= 2; ''si no hay."""
    d = str(dominio or "").lower()
    if d in PROVEEDORES_TYPO:
        return ""
    mejor, dist = "", 3
    for p in PROVEEDORES_TYPO:
        x = _levenshtein(d, p)
        if x < dist and abs(len(d) - len(p)) <= 2:
            mejor, dist = p, x
    return mejor if dist <= 2 and len(d) >= 6 else ""


# ---------------------------------------------------------------------------
# Capa 5 · SMTP (RCPT TO, opcional)
# ---------------------------------------------------------------------------

def nombre_ehlo(forzado=None):
    """Nombre con el que la máquina se presenta en EHLO: el real, nunca el de otro. Si no hay nombre
    con punto, se usa tal cual el de la máquina (algunos servidores lo rechazarán: se verá como
    «no concluyente», no como fallo del correo)."""
    if forzado:
        return forzado
    for f in (socket.getfqdn, socket.gethostname):
        try:
            n = (f() or "").strip().strip(".")
        except OSError:
            n = ""
        if n and n.lower() != "localhost":
            return n
    return "localhost"


def usuario_aleatorio(n=15):
    """Usuario inexistente de 15 caracteres para la sonda de catch-all (ficha §4.2, paso 4)."""
    return "".join(random.SystemRandom().choice(string.ascii_lowercase + string.digits) for _ in range(n))


def clasificar_rcpt(codigo, texto):
    """Interpreta la respuesta del servidor a un RCPT TO. Devuelve (veredicto, motivo):
        acepta | rechazado | lleno | deshabilitado | temporal | bloqueo | no-concluyente
    El orden importa (ficha §4.4): primero el código, luego el texto; el greylisting va antes que
    «rechazado» porque esos mensajes suelen decir también «recipient rejected»."""
    t = str(texto or "").lower()
    cod = int(codigo or 0)
    if 200 <= cod < 300:
        return "acepta", "el servidor acepta la dirección (%s)" % cod
    if cod == 421:
        return "temporal", "el servidor cortó la conexión (421)"
    if any(x in t for x in _NECESITA_RDNS):
        return "bloqueo", "el servidor exige DNS inverso en tu IP"
    if any(x in t for x in _BLOQUEO_IP):
        return "bloqueo", "el servidor rechaza tu IP, no la dirección (lista de bloqueo o reputación)"
    if any(x in t for x in _GREYLIST):
        return "temporal", "el servidor pide reintentar más tarde (greylisting)"
    if 400 <= cod < 500:
        return "temporal", "respuesta temporal del servidor (%s)" % cod
    if any(x in t for x in _LIMITA):
        return "acepta", "el buzón existe pero limita el ritmo de entrada"
    if any(x in t for x in _DESHABILITADO):
        return "deshabilitado", "buzón deshabilitado"
    if any(x in t for x in _LLENO):
        return "lleno", "buzón lleno (existe pero no recibe)"
    if any(x in t for x in _NO_EXISTE):
        return "rechazado", "el servidor dice que ese buzón no existe (%s)" % cod
    return "no-concluyente", "respuesta que no sé interpretar (%s)" % cod


def _texto_msg(msg):
    if isinstance(msg, bytes):
        return msg.decode("utf-8", "replace")
    return str(msg)


def abrir_puerto(host, puerto, timeout=5.0):
    """Abre la conexión TCP (sin enviar nada) probando como mucho dos direcciones del host, para no esperar
    minutos cuando la red bloquea el 25. Devuelve (socket | None, motivo, fue_timeout). El socket abierto
    se reutiliza para la sesión SMTP: así el servidor ve una sola conexión."""
    try:
        infos = socket.getaddrinfo(host, puerto, type=socket.SOCK_STREAM)
    except OSError as e:
        return None, "no se resolvió %s (%s)" % (host, str(e)[:50]), False
    ultimo, tiempo = "sin direcciones", False
    for fam, tipo, proto, _, dir_ in infos[:2]:
        s = None
        try:
            s = socket.socket(fam, tipo, proto)
            s.settimeout(timeout)
            s.connect(dir_)
            return s, "", False
        except socket.timeout:
            ultimo, tiempo = "sin respuesta en %.0f s" % timeout, True
        except OSError as e:
            ultimo, tiempo = str(e)[:60], False
        if s is not None:
            s.close()
    return None, ultimo, tiempo


class _SMTPConSocket(smtplib.SMTP):
    """smtplib.SMTP que usa un socket ya abierto (ver abrir_puerto) en vez de abrir otro."""

    def __init__(self, sock, timeout):
        self._sock_previo = sock
        super().__init__(timeout=timeout)

    def _get_socket(self, host, port, timeout):
        self._sock_previo.settimeout(timeout)
        return self._sock_previo


def sonda_smtp(host, correo, dominio, *, puerto=25, ehlo=None, timeout=8, sonda_catchall=True,
               ya_catchall=None):
    """Una sesión SMTP contra `host`: EHLO, MAIL FROM:<> y RCPT TO, sin DATA ni envío; cierra con QUIT.
    Primero (si procede) RCPT TO a un usuario aleatorio: si lo aceptan, el dominio acepta todo y la
    respuesta del buzón real no vale. Devuelve:
        {"conexion": bool, "veredicto": str, "motivo": str, "catch_all": True|False|None,
         "codigo": int|None}
    veredicto ∈ acepta | rechazado | lleno | deshabilitado | temporal | bloqueo | no-concluyente |
                catch-all | sin-conexion"""
    r = {"conexion": False, "veredicto": "sin-conexion", "motivo": "", "catch_all": ya_catchall,
         "codigo": None, "timeout": False}
    sock, motivo_p, fue_timeout = abrir_puerto(host, puerto, min(timeout, 5.0))
    if sock is None:
        r.update(motivo="no se pudo conectar: " + motivo_p, timeout=fue_timeout)
        return r
    s = None
    try:
        s = _SMTPConSocket(sock, timeout)
        s.connect(host, puerto)          # el banner 220 llega aquí
        r["conexion"] = True
        cod, msg = s.ehlo(nombre_ehlo(ehlo))
        if cod >= 400:
            cod, msg = s.helo(nombre_ehlo(ehlo))
        if cod >= 400:
            r.update(veredicto="no-concluyente", codigo=cod,
                     motivo="el servidor rechazó la presentación EHLO/HELO (%s)" % cod)
            return r
        cod, msg = s.mail("")             # remitente nulo «<>»: no suplanta ningún dominio
        if cod >= 400:
            v, m = clasificar_rcpt(cod, _texto_msg(msg))
            r.update(veredicto="bloqueo" if v == "bloqueo" else "no-concluyente", codigo=cod,
                     motivo="el servidor no acepta el remitente de prueba (%s): %s" % (cod, m))
            return r
        if sonda_catchall and ya_catchall is None:
            falso = "%s@%s" % (usuario_aleatorio(), dominio)
            cod, msg = s.rcpt(falso)
            v, m = clasificar_rcpt(cod, _texto_msg(msg))
            if v == "acepta":
                r.update(veredicto="catch-all", catch_all=True, codigo=cod,
                         motivo="el dominio acepta cualquier dirección (sonda con usuario inventado)")
                return r
            if v in ("temporal", "bloqueo", "no-concluyente"):
                r.update(veredicto=v, codigo=cod, motivo="en la sonda de catch-all: " + m)
                return r
            r["catch_all"] = False
        elif ya_catchall:
            r.update(veredicto="catch-all", codigo=None, motivo="el dominio ya salió catch-all")
            return r
        cod, msg = s.rcpt(correo)
        v, m = clasificar_rcpt(cod, _texto_msg(msg))
        r.update(veredicto=v, motivo=m, codigo=cod)
        return r
    except smtplib.SMTPServerDisconnected as e:
        r.update(veredicto="temporal" if r["conexion"] else "sin-conexion",
                 motivo="el servidor cerró la conexión (%s)" % (str(e)[:60] or "sin detalle"))
        return r
    except (OSError, smtplib.SMTPException) as e:
        r.update(veredicto="no-concluyente" if r["conexion"] else "sin-conexion",
                 motivo=("error SMTP: %s" if r["conexion"] else "no se pudo conectar: %s") % str(e)[:80])
        return r
    finally:
        if s is not None:
            try:
                s.quit()
            except Exception:
                try:
                    s.close()
                except Exception:
                    pass


def _sondear(correo, dominio, mx, opciones):
    """Orquesta el SMTP de un correo respetando tope, pausa y el aviso del puerto 25.
    Devuelve (resultado_de_sonda | None, nota). None = no se sondeó (la nota dice por qué)."""
    if _ESTADO["puerto25_bloqueado"]:
        return None, "puerto 25 saliente bloqueado en esta red: buzón sin comprobar"
    if _ESTADO["sondeos"] >= opciones["max_smtp"]:
        _ESTADO["saltados_tope"] += 1
        return None, "tope de sondeos SMTP alcanzado (%d): buzón sin comprobar" % opciones["max_smtp"]
    if comun.es_correo_gratuito(correo):
        return None, "correo personal de proveedor gratuito: no se sondea (RGPD y reputación de IP)"
    host_mx = mx[0][1] if mx else ""
    if any(host_mx == x or host_mx.endswith("." + x) for x in MX_NO_SONDEABLES):
        return None, "ese proveedor no permite comprobar buzones por SMTP: buzón sin comprobar"
    ya = _ESTADO["catchall"].get(dominio)
    if _ESTADO["sondeos"] > 0 and opciones["pausa"] > 0:
        time.sleep(opciones["pausa"])
    _ESTADO["sondeos"] += 1
    res = None
    for _, host in mx[:2]:               # el principal y, si no responde, un respaldo
        res = sonda_smtp(host, correo, dominio, puerto=opciones["puerto"], ehlo=opciones["ehlo"],
                         timeout=opciones["timeout"], ya_catchall=ya)
        if res["conexion"] or res.get("timeout"):
            break                        # si el puerto no responde, el servidor de respaldo tampoco lo hará
    if not res["conexion"]:
        _ESTADO["fallos_25"] += 1
        comun.anotar_intento(ETAPA, "smtp", "error", "%s: %s" % (dominio, res["motivo"]))
        if _ESTADO["fallos_25"] >= 2:
            _ESTADO["puerto25_bloqueado"] = True
            _ESTADO["aviso_25"] = True
        return None, "no se pudo hablar con el servidor de correo por el puerto %d (no abre o no saluda a tiempo): " \
            "buzón sin comprobar" % opciones["puerto"]
    _ESTADO["fallos_25"] = 0
    if res["catch_all"] is not None:
        _ESTADO["catchall"][dominio] = res["catch_all"]
    comun.anotar_intento(ETAPA, "smtp", "hit" if res["veredicto"] in ("acepta", "catch-all", "rechazado")
                         else "miss", "%s: %s" % (dominio, res["veredicto"]))
    return res, ""


# ---------------------------------------------------------------------------
# Cascada de un correo
# ---------------------------------------------------------------------------

def opciones_por_defecto(**kw):
    o = {"smtp": False, "max_smtp": 20, "pausa": 2.0, "puerto": 25, "ehlo": None, "timeout": 8,
         "descargar": True}
    o.update({k: v for k, v in kw.items() if v is not None})
    return o


def verificar_email(email, **kw):
    """Cascada completa de UN correo. Nunca lanza. Devuelve:
        {"email", "estado" (una de ESTADOS), "capas": [capas recorridas], "motivo", "mx": [hosts],
         "proveedor", "smtp": bool (se llegó a hablar con el servidor), "rechazado": bool,
         "sugerencia": str, "notas": [str], "fecha"}
    Opciones: smtp, max_smtp, pausa, puerto, ehlo, timeout, descargar."""
    o = opciones_por_defecto(**kw)
    out = {"email": limpiar_email(email), "estado": "sin-comprobar", "capas": [], "motivo": "", "mx": [],
           "proveedor": "", "smtp": False, "rechazado": False, "sugerencia": "", "notas": [],
           "fecha": comun.hoy()}
    try:
        return _cascada(out, o)
    except Exception as e:          # defensa: un correo raro no tumba el lote
        out["estado"] = "sin-comprobar"
        out["motivo"] = "fallo inesperado al verificar: %s" % e
        comun.anotar_intento(ETAPA, "cascada", "error", str(e)[:120])
        return out


def _cascada(out, o):
    ok, motivo, local, dom = comprobar_sintaxis(out["email"])
    out["capas"].append("sintaxis")
    if not ok:
        out.update(estado="sintaxis-invalida", motivo="sintaxis: " + motivo)
        return out
    out["email"] = limpiar_email(out["email"]).rsplit("@", 1)[0] + "@" + dom

    out["capas"].append("desechable")
    if es_desechable(dom, o["descargar"]):
        out.update(estado="desechable", motivo="dominio de correo desechable (%s)" % dom)
        return out

    out["capas"].append("rol")
    rol = es_rol(local)

    out["capas"].append("mx")
    mx = consultar_mx(dom)
    if mx["estado"] == "error":
        out.update(estado="sin-comprobar", motivo=mx["motivo"])
        if rol:
            out["estado"] = "rol-generico"
            out["motivo"] = "buzón de rol (%s@); MX sin comprobar: %s" % (local, mx["motivo"])
        return out
    if mx["estado"] in ("sin-mx", "mx-nulo"):
        out.update(estado="sin-MX", motivo=mx["motivo"], sugerencia=sugerir_dominio(dom))
        if out["sugerencia"]:
            out["notas"].append("¿quisiste decir %s@%s?" % (local, out["sugerencia"]))
        return out
    out["mx"] = [h for _, h in mx["mx"]]
    out["proveedor"] = proveedor_de_mx(mx["mx"])
    if mx["estado"] == "mx-implicito":
        out["notas"].append(mx["motivo"])

    if rol:
        out.update(estado="rol-generico", motivo="buzón de rol (%s@): llega a la empresa, no a una persona" % local)
    else:
        out.update(estado="probable", motivo="el dominio recibe correo (MX correcto); buzón sin comprobar")
    if comun.es_correo_gratuito(out["email"]):
        out["notas"].append("correo personal de proveedor gratuito: para prospección B2B se descarta o se degrada")

    if not o["smtp"]:
        return out

    out["capas"].append("smtp")
    res, nota = _sondear(out["email"], dom, mx["mx"], o)
    if res is None:
        out["notas"].append(nota)
        return out
    out["smtp"] = True
    v = res["veredicto"]
    if v == "catch-all":
        out.update(estado="catch-all", motivo="el servidor acepta cualquier dirección: no se puede saber si el buzón existe")
    elif v in ("acepta", "lleno"):
        if rol:
            out["notas"].append("el servidor acepta la dirección")
        else:
            out.update(estado="valido-smtp", motivo="el servidor de correo acepta esa dirección (no prueba que la persona exista)")
        if v == "lleno":
            out["notas"].append(res["motivo"])
    elif v in ("rechazado", "deshabilitado"):
        # El contrato no tiene etiqueta de «buzón rechazado»: se queda en sin-comprobar con confianza mínima
        # y la marca rechazado=True (ver desviaciones en el informe del módulo).
        out.update(estado="sin-comprobar", rechazado=True,
                   motivo="el servidor rechazó la dirección: %s" % res["motivo"])
    else:
        out["notas"].append("SMTP no concluyente: " + res["motivo"])
    return out


# ---------------------------------------------------------------------------
# Fichas
# ---------------------------------------------------------------------------

def confianza_para(estado, actual=None, rechazado=False):
    """Confianza del email (0-1) según el estado, partiendo de la que ya tenía por procedencia:
    nunca sube por encima del tope del estado (un desechable o sin-MX se hunde aunque venga de la web)
    y «valido-smtp» la sube al menos a 0,90."""
    if rechazado:
        return 0.05
    tope = TOPE_CONFIANZA.get(estado, 0.3)
    try:
        previa = float(actual) if actual not in (None, "") else 0.0
    except (TypeError, ValueError):
        previa = 0.0
    if estado == "valido-smtp":
        return round(min(max(previa, BASE_SI_NO_HAY[estado]), tope), 3)
    base = previa if previa > 0 else BASE_SI_NO_HAY.get(estado, 0.0)
    return round(min(base, tope), 3)


def _vigente(ficha, smtp):
    """¿El veredicto guardado sigue valiendo? (menos de 90 días y, si se pide SMTP, ya con SMTP)."""
    v = ficha.get("email_verificacion")
    if not isinstance(v, dict) or not v.get("fecha") or ficha.get("email_estado") in ("", None):
        return False
    try:
        edad = (datetime.date.today() - datetime.date.fromisoformat(str(v["fecha"])[:10])).days
    except ValueError:
        return False
    if edad > DIAS_VIGENCIA or v.get("email") != ficha.get("email"):
        return False
    if v.get("estado") == "sin-comprobar" and not v.get("rechazado"):
        return False
    return not (smtp and not v.get("smtp") and not v.get("rechazado"))


def aplicar_a_ficha(ficha, res):
    """Escribe el veredicto en la ficha (email_estado, confianza.email, email_verificacion)."""
    ficha["email_estado"] = res["estado"]
    if not isinstance(ficha.get("confianza"), dict):
        ficha["confianza"] = {"existencia": 0.0, "telefono": 0.0, "email": 0.0, "web": 0.0}
    ficha["confianza"]["email"] = confianza_para(res["estado"], ficha["confianza"].get("email"),
                                                res.get("rechazado"))
    ficha["email_verificacion"] = {
        "email": ficha.get("email"), "estado": res["estado"], "fecha": res["fecha"], "capas": res["capas"],
        "motivo": res["motivo"], "mx": res["mx"][:3], "proveedor": res["proveedor"], "smtp": res["smtp"],
        "rechazado": bool(res.get("rechazado")), "sugerencia": res["sugerencia"], "notas": res["notas"][:4]}
    ficha["fecha_actualizacion"] = comun.hoy()


def verificar_fichas(fichas, *, smtp=False, forzar=False, id_ficha=None, **kw):
    """Verifica el email principal de cada ficha (modifica las fichas en sitio) y devuelve el resumen:
        {"total", "con_email", "verificadas", "saltadas", "sin_email", "por_estado": {...}, "avisos": [...],
         "dns_caido": bool, "origen_desechables": str}"""
    if not kw.pop("conservar_estado", False):
        _reset()
    o = opciones_por_defecto(smtp=smtp, **kw)
    resumen = {"total": len(fichas), "con_email": 0, "verificadas": 0, "saltadas": 0, "sin_email": 0,
               "por_estado": {}, "avisos": [], "dns_caido": False, "origen_desechables": ""}
    t0 = time.time()
    for f in fichas:
        if not isinstance(f, dict):
            continue
        if id_ficha and f.get("id") != id_ficha:
            continue
        email = str(f.get("email") or "").strip()
        if not email:
            resumen["sin_email"] += 1
            continue
        resumen["con_email"] += 1
        if not forzar and _vigente(f, smtp):
            resumen["saltadas"] += 1
            e = f.get("email_estado") or "sin-comprobar"
            resumen["por_estado"][e] = resumen["por_estado"].get(e, 0) + 1
            continue
        res = verificar_email(email, **o)
        aplicar_a_ficha(f, res)
        resumen["verificadas"] += 1
        resumen["por_estado"][res["estado"]] = resumen["por_estado"].get(res["estado"], 0) + 1
    resumen["origen_desechables"] = (_ESTADO["desechables"] or (None, "sin usar"))[1]
    resumen["dns_caido"] = _ESTADO["red_dns_ok"] == 0 and _ESTADO["red_dns_caida"] > 0
    if _ESTADO["aviso_25"] or _ESTADO["fallos_25"]:
        resumen["avisos"].append(
            "No se pudo hablar con los servidores de correo por el puerto 25 (no abre o no saludan; "
            "muchos operadores y wifis lo bloquean). Los buzones no se han podido comprobar por SMTP; el resto de capas sí se hizo.")
    if o["smtp"] and _ESTADO["saltados_tope"]:
        resumen["avisos"].append("Se llegó al tope de %d sondeos SMTP; %d emails quedaron sin comprobar el buzón. "
                                 "Sube --max-smtp si quieres más, con cuidado con tu IP."
                                 % (o["max_smtp"], _ESTADO["saltados_tope"]))
    comun.anotar_intento(ETAPA, "verificar", "hit" if resumen["verificadas"] else "no_aplica",
                         "smtp" if o["smtp"] else "sin smtp", n=resumen["verificadas"],
                         segundos=time.time() - t0)
    return resumen


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _linea_estado(res):
    extra = (" · " + "; ".join(res["notas"])) if res["notas"] else ""
    return "%-18s %s%s" % (res["estado"], res["motivo"], extra)


def cmd_verificar(args):
    import json as _json
    smtp = bool(getattr(args, "smtp", False))
    as_json = bool(getattr(args, "json", False))
    if args.max_smtp < 0 or args.pausa < 0 or args.timeout <= 0:
        sys.stderr.write("--max-smtp y --pausa no pueden ser negativos y --timeout debe ser mayor que 0.\n")
        return 1
    opts = dict(max_smtp=args.max_smtp, pausa=args.pausa, ehlo=args.ehlo, puerto=args.puerto,
                timeout=args.timeout, descargar=not args.sin_descarga)
    if smtp and not as_json:
        print("Aviso: --smtp se conecta al servidor de correo de cada dominio (puerto %d) y le pregunta si acepta "
              "la dirección, sin enviar ningún mensaje. Tu IP queda en sus registros. Máximo %d sondeos, con %.0f s "
              "de pausa; si el puerto no abre, se dice y se sigue." % (args.puerto, args.max_smtp, args.pausa))

    if args.email:
        _reset()
        res = verificar_email(args.email, smtp=smtp, **opts)
        avisos = []
        if _ESTADO["aviso_25"] or _ESTADO["fallos_25"]:
            avisos.append("No se pudo hablar con el servidor de correo por el puerto %d (no abre o no saluda a "
                          "tiempo): buzón sin comprobar por SMTP." % args.puerto)
        if as_json:
            print(_json.dumps({"resultado": res, "avisos": avisos}, ensure_ascii=False))
        else:
            print("%s -> %s" % (res["email"], _linea_estado(res)))
            for a in avisos:
                print(a)
        return 2 if res["motivo"].startswith("no se pudo consultar el DNS") else 0

    fichas = comun.cargar_fichas()
    if not fichas:
        msg = "No hay fichas en %s. Primero: cz buscar … y cz fusionar." % comun.ruta("fichas.jsonl")
        print(_json.dumps({"fichas": 0, "mensaje": msg}, ensure_ascii=False) if as_json else msg)
        return 0
    resumen = verificar_fichas(fichas, smtp=smtp, forzar=args.forzar, id_ficha=args.id, **opts)
    if resumen["verificadas"]:
        comun.guardar_fichas(fichas)
    if as_json:
        print(_json.dumps(resumen, ensure_ascii=False))
    else:
        print("Emails: %d fichas, %d con email, %d verificados ahora, %d ya vigentes (menos de %d días), "
              "%d sin email." % (resumen["total"], resumen["con_email"], resumen["verificadas"],
                                 resumen["saltadas"], DIAS_VIGENCIA, resumen["sin_email"]))
        for est in ESTADOS:
            if resumen["por_estado"].get(est):
                print("  %-18s %d" % (est, resumen["por_estado"][est]))
        print("Lista de desechables: %s" % resumen["origen_desechables"])
        for a in resumen["avisos"]:
            print("Aviso: " + a)
        if resumen["dns_caido"]:
            print("No pude consultar el DNS (¿sin internet?): los emails quedan sin comprobar el dominio.")
    return 2 if resumen["dns_caido"] else 0


def _argumentos(p):
    p.add_argument("--smtp", action="store_true",
                   help="además pregunta al servidor de correo con RCPT TO (apagado por defecto; ver el aviso)")
    p.add_argument("--email", help="verifica solo este correo y no toca fichas.jsonl")
    p.add_argument("--id", help="solo la ficha con este id")
    p.add_argument("--forzar", action="store_true", help="reverifica aunque el veredicto tenga menos de 90 días")
    p.add_argument("--max-smtp", type=int, default=20, help="tope de sondeos SMTP por ejecución (20)")
    p.add_argument("--pausa", type=float, default=2.0, help="segundos entre sondeos SMTP (2)")
    p.add_argument("--ehlo", help="nombre con el que presentarse en EHLO (por defecto, el real de esta máquina)")
    p.add_argument("--puerto", type=int, default=25, help="puerto SMTP (25)")
    p.add_argument("--timeout", type=float, default=8.0, help="segundos por conexión SMTP (8)")
    p.add_argument("--sin-descarga", action="store_true",
                   help="no baja la lista de desechables: usa solo la mínima empaquetada")
    p.set_defaults(func=cmd_verificar)


def registrar(sub):
    p = sub.add_parser("verificar", help="etiqueta cada email sin enviar nada (sintaxis, desechable, rol, MX, SMTP opcional)",
                       description=__doc__.split("\n\nUso")[0],
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    _argumentos(p)
    return p


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Uso incorrecto: %s\n" % message)
        self.print_usage(sys.stderr)
        raise SystemExit(1)


def main(argv=None):
    parser = _Parser(prog="verificar_email.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    _argumentos(parser)
    parser.add_argument("--json", action="store_true", help="salida en JSON (un único objeto por stdout)")
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
