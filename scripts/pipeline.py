#!/usr/bin/env python3
"""cazaleads · pipeline.py: seguimiento de contactos, lista de exclusión, importar y exportar.

Qué hace
    Lleva leads/pipeline.csv (una fila por negocio que vas a trabajar) y alrededor de él:
      pipeline alta      mete en el pipeline las fichas puntuadas, con su canal y una primera acción
                         con fecha (repartidas por días para que no te caigan 80 a la vez).
      pipeline estado    cambia el estado de un negocio (NUEVO, CONTACTADO, RESPONDIO, CITA, CONTADOR,
                         INFORME, PROPUESTA, GANADO, PERDIDO, NO_CONTACTAR, EN_PAUSA), suma un toque cuando contactas y propone el
                         siguiente canal y la fecha. Cadencia: tres toques por ronda, uno al día
                         en tres días laborables seguidos, cada uno por otro canal (visita, llamada, carta,
                         DM...). Sin respuesta al tercero, EN_PAUSA y otra ronda a los 90 días; «ahora no»
                         también pausa, con la fecha que des (--fecha). Se para a la primera negativa (PERDIDO) y a la primera petición de baja.
      pipeline hoy       lo que toca hoy y lo atrasado, agrupado por canal.
      pipeline nota      añade una nota con fecha, sin contar como toque.
      pipeline baja      «no me llames / quítame de la lista»: apunta en leads/exclusion.csv (por ID,
                         teléfono o dominio) y marca NO_CONTACTAR. Sobrevive a reimportaciones.
                         Reconoce frases de baja en español dentro de las notas y resultados.
      importar F.csv     trae un CSV tuyo: --como leads (a crudo/, luego «cz fusionar»), clientes
                         (leads/clientes.csv, para «cz parecidos», y marca a esos negocios como ya
                         clientes) o exclusion (a exclusion.csv). Las columnas se reconocen por
                         parecido de nombre (difflib); una fila mala se salta y se registra.
      exportar           CSV listos para importar en otra herramienta, en leads/salida/:
                         csv (todo), twenty (empresas, personas, oportunidades), listmonk, hubspot.
                         --solo-con-email filtra. Nunca exporta a quien está en NO_CONTACTAR ni en la
                         lista de exclusión. No envía nada: solo escribe ficheros.

Uso
    python3 scripts/cz.py pipeline alta [--min-puntos 40] [--top 50] [--por-dia 10] [--desde AAAA-MM-DD]
    python3 scripts/cz.py pipeline estado cz_ab12cd34ef CONTACTADO --nota "no estaba" --resultado sin_respuesta
    python3 scripts/cz.py pipeline hoy
    python3 scripts/cz.py pipeline nota cz_ab12cd34ef "pidió que vuelva el jueves"
    python3 scripts/cz.py pipeline baja cz_ab12cd34ef --motivo "lo pidió por teléfono"
    python3 scripts/cz.py pipeline baja +34976555012 --motivo "lista Robinson"
    python3 scripts/cz.py pipeline baja ejemplo.es --motivo "correo de baja"
    python3 scripts/cz.py importar clientes.csv --como clientes [--columnas "Cliente=nombre,Tlf=telefono_1"] [--sin-guardar]
    python3 scripts/cz.py exportar --formato csv|twenty|listmonk|hubspot [--solo-con-email]
    python3 scripts/pipeline.py ...      (suelto: mismas órdenes)
    Todas aceptan --json. Códigos de salida: 0 hubo resultado, 2 falta algo de lo que leer o falló,
    1 uso incorrecto (ID que no existe, estado desconocido...).

    CONTADOR («contador instalado») e INFORME («informe entregado») van entre CITA y PROPUESTA y son de
    quien vende con el contador de llamadas perdidas (contratos §8.11); los demás no los usan.
    Los conocidos de la lista de cercanía entran al pipeline desde conocidos.py, sin pasar por «alta».

    Columnas de leads/pipeline.csv:
      id,nombre,estado,canal,proxima_accion,fecha_proxima,toques,ultimo_contacto,resultado,
      relacion_previa,consentimiento,notas
    «canal» es el de la PRÓXIMA acción. Los canales ya usados quedan en notas como
    «[AAAA-MM-DD canal #n] texto». canal.py lee de aquí: id, estado, toques, relacion_previa y
    consentimiento (un correo o WhatsApp solo puede ser canal con base legal apuntada).

De qué ficha sale cada idea (docs/investigacion/)
    - contratos.md §6 y §8: órdenes, estados, tres toques por ronda y EN_PAUSA, parar a la primera negativa,
      NO_CONTACTAR global, orden de canales de la decisión 7, decisión 1 (email en frío).
    - repo-openprospector.md §8.6: CSV de seguimiento con estado, fecha, canal, notas y siguiente
      contacto; fecha de próxima acción obligatoria; estados reales (nuevo ... no contactar).
    - repo-leadforge.md §8.6: cada etapa por separado con salida en fichero; una CSV final con columnas
      de seguimiento (status, fecha, canal, notas, siguiente contacto).
    - repo-twenty.md §4.4, §7 y §8 (ideas 4, 5, 6, 7): cabeceras EXACTAS del CSV de Twenty (empresas,
      personas, oportunidades, padres primero), estados NEW..CUSTOMER como nombre de API, ids UUID
      estables para reimportar sin duplicar, relación por companyId, emparejado difuso de columnas
      rechazando empates, quitar el carácter de unión de ancho cero al leer.
    - repo-listmonk.md §3, §4.1, §8: CSV email,name,attributes (JSON); email en minúsculas y sin
      «Nombre <a@b>»; una fila mala se salta y se anota sin abortar el lote; atributos rotos no tiran
      la fila; modo dry-run; el «no me llames» global gana a cualquier otro estado.
    - fuentes-legal-por-canal.md §6: lista de exclusión por NIF, teléfono y dominio que se aplica
      antes de proponer canal y sobrevive a los reimports (LOPDGDD art. 23, RGPD art. 21).
"""
import argparse
import csv
import datetime
import difflib
import io
import json
import pathlib
import re
import sys
import uuid

_AQUI = pathlib.Path(__file__).resolve().parent
if str(_AQUI) not in sys.path:
    sys.path.insert(0, str(_AQUI))
import comun  # noqa: E402

# ---------------------------------------------------------------------------
# DATOS (editables sin tocar el código)
# ---------------------------------------------------------------------------

COLUMNAS = ["corrida", "id", "nombre", "estado", "canal", "proxima_accion", "fecha_proxima", "toques",
            "ultimo_contacto", "resultado", "relacion_previa", "consentimiento", "notas"]

# CONTADOR («contador instalado») e INFORME («informe entregado») son del método del contador de llamadas
# perdidas (decisión 11): se instala una semana y se vuelve con el informe antes de la propuesta. Quien no
# vende así no los usa: de CITA se pasa a PROPUESTA igual que siempre.
ESTADOS = ("NUEVO", "CONTACTADO", "RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA", "GANADO", "PERDIDO",
           "NO_CONTACTAR", "EN_PAUSA")
ESTADOS_ACTIVOS = ("NUEVO", "CONTACTADO", "RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA")
ESTADOS_DEL_CONTADOR = ("CONTADOR", "INFORME")
ESTADOS_CERRADOS = ("GANADO", "PERDIDO", "NO_CONTACTAR")
# EN_PAUSA (decisión 8): ni cerrado ni activo de la ronda. Tiene
# fecha_proxima y sale en «hoy toca» cuando vence. No está en ESTADOS_ACTIVOS a propósito.
ESTADO_PAUSA = "EN_PAUSA"

ORDEN_CANALES = ("visita", "llamada", "carta", "dm", "email", "whatsapp")     # decisión 7
CANALES_FRIOS = ("visita", "llamada", "carta", "dm")                           # los que valen en frío
MAX_TOQUES = 3                                                                 # por ronda (decisión 8)
# Días de espera tras el toque n hasta el siguiente: uno al día, tres días laborables seguidos
# (se ajusta a día laborable).
CADENCIA_DIAS = {1: 1, 2: 1}
DIAS_PAUSA = 90                                                                # tras el 3.er toque sin respuesta
ACCION_PAUSA = "Otra ronda de tres toques"
DIAS_PARA_CERRAR = 7                                                           # sin canal que proponer
PEDIR_NOMBRE = "¿A qué dueño conoces que vaya siempre a tope y no llegue al teléfono?"
# Acción por defecto al cambiar a estados de avance: (texto, días).
ACCION_ESTADO = {
    "RESPONDIO": ("Contestar y proponer una cita", 1),
    "CITA": ("Preparar y acudir a la cita", 2),
    "CONTADOR": ("Volver con el informe del contador (reunión de informe)", 7),
    "INFORME": ("Presentar la propuesta tras el informe", 2),
    "PROPUESTA": ("Seguir la propuesta (preguntar si la han visto)", 5),
}
NOMBRE_CANAL = {"visita": "Visita", "llamada": "Llamada", "carta": "Carta", "dm": "DM manual",
                "email": "Email (bajo tu responsabilidad)", "whatsapp": "WhatsApp (bajo tu responsabilidad)"}

# Resultados que cuentan como «no»: se cierra en PERDIDO (decisión 8: parar a la primera negativa).
RESULTADOS_AHORA_NO = ("ahora_no", "mas_adelante", "pausa", "en_pausa")       # «ahora no»: EN_PAUSA, no PERDIDO
RESULTADOS_NEGATIVOS = ("negativa", "no_interesa", "rechazo", "rechaza", "no", "no_interesado", "perdido")
FRASES_NEGATIVA = (
    r"\bno (me )?interesa", r"\bno estoy interesad", r"\bno estamos interesad", r"\bno gracias\b",
    r"\bno necesit", r"\bno queremos\b", r"\bno quiero\b", r"\bya tengo\b", r"\bya tenemos\b",
    r"\bno nos hace falta\b",
)
# Frases de baja en español (se miran sin tildes y en minúsculas). Es lo que activa el NO_CONTACTAR.
FRASES_BAJA = (
    r"\bno me (vuelvas|vuelva|volvais|vuelvan) a (llamar|contactar|escribir|molestar|mandar|enviar)",
    r"\bno me (llames|llame|llamen|llameis|contactes|contacte|contacten|escribas|escriba|escriban|molestes|moleste|molesten)\b",
    r"\bno (quiero|queremos|deseo|deseamos) (recibir )?(mas )?(publicidad|propaganda|correos|emails|mensajes|llamadas|comunicaciones|que me (llam|contact|escrib))",
    r"\b(dar|darme|darnos|dame|dadme|danos|dadnos|deme|denme)( de|me de| nos de)? baja\b",
    r"\bdar(me|nos)? de baja\b", r"\bquiero (la |mi )?baja\b",
    r"\b(quita|quitame|quitad|quiteme|quitenme|quitadme|borra|borrame|borrad|eliminame|eliminad|eliminen)( me| nos)? (de|a) (la |vuestra |su |sus |vuestras )?(lista|listas|base de datos|bases de datos|ficheros|fichero)",
    r"\b(borra|borrame|borrad|eliminame|eliminen|suprime|suprimid|suprimir)( me| nos)? (mis|nuestros) datos",
    r"\bborrar (mis|nuestros) datos", r"\bsuprimir (mis|nuestros) datos",
    r"\bderecho (de|a la) (oposicion|supresion|cancelacion)", r"\bejerz(o|er|amos) (mi|nuestro) derecho",
    r"\bdejad? de (llamar|contactar|escribir|molestar|enviar|mandar)", r"\bdejen de (llamar|contactar|escribir|molestar|enviar|mandar)",
    r"\bdeja(r)? de (llamarme|contactarme|escribirme|molestarme|enviarme|mandarme)", r"\bdejen? de (llamarme|contactarme|escribirme|molestarme)",
    r"\bno quiero (saber|que sepais|que sepan) nada\b", r"\blista robinson\b", r"\bme opongo\b",
    r"\bunsubscribe\b", r"\bstop\b",
    r"\bno (me )?(contacteis|llameis|escribais|molesteis)\b",
)

# Palabras que se ignoran al comparar nombres de columna (alias por campo). Ver _alias_columna().
_ALIAS_LEADS = {
    "nombre": ["nombre", "name", "negocio", "empresa", "company", "company name", "nombre comercial", "title",
               "business name", "nombre del negocio", "razon comercial", "cliente"],
    "razon_social": ["razon social", "denominacion", "denominacion social", "legal name", "nombre fiscal"],
    "nif": ["nif", "cif", "nie", "cif nif", "nif cif", "tax id", "vat", "identificacion fiscal"],
    "direccion": ["direccion", "address", "calle", "domicilio", "street", "address 1", "address address 1",
                  "direccion postal", "via"],
    "cp": ["cp", "codigo postal", "postal code", "zip", "post code", "address post code", "cod postal", "c p"],
    "municipio": ["municipio", "ciudad", "localidad", "poblacion", "city", "address city", "town"],
    "provincia": ["provincia", "state", "province", "address state"],
    "pais": ["pais", "country", "address country"],
    "telefono_1": ["telefono", "tel", "phone", "movil", "telefono 1", "phone number", "phones primary phone number",
                   "telefono principal", "mobile", "tlf", "telf", "telefono movil", "telefono fijo", "numero de telefono"],
    "telefono_2": ["telefono 2", "phone 2", "otro telefono", "segundo telefono", "telefono secundario", "tel 2",
                   "tlf 2", "movil 2"],
    "prefijo_tel": ["prefijo", "phones primary phone calling code", "calling code", "prefijo telefono"],
    "email": ["email", "correo", "e mail", "mail", "correo electronico", "emails primary email",
              "email address", "direccion de correo", "email 1"],
    "web": ["web", "website", "sitio web", "url", "pagina web", "domain domain url", "dominio", "site",
            "web site", "pagina"],
    "categoria": ["categoria", "category", "sector", "tipo de negocio", "actividad", "industry", "giro",
                  "tipo", "epigrafe"],
    "lat": ["lat", "latitud", "latitude", "address lat"],
    "lon": ["lon", "lng", "longitud", "longitude", "long", "address lng"],
    "decisor_nombre": ["decisor", "persona de contacto", "nombre contacto", "contact name", "propietario",
                       "owner", "gerente", "responsable", "contacto", "nombre de contacto"],
    "decisor_cargo": ["cargo", "puesto", "job title", "jobtitle", "position"],
    "instagram": ["instagram", "ig", "insta"],
    "facebook": ["facebook", "fb"],
    "linkedin": ["linkedin", "linkedin link", "linkedin url"],
    "tiktok": ["tiktok"],
    "notas": ["notas", "comentarios", "observaciones", "notes", "comments", "nota", "descripcion"],
    "atributos": ["atributos", "attributes", "extra", "otros datos"],
}
_ALIAS_CLIENTES = dict(_ALIAS_LEADS)
_ALIAS_CLIENTES.update({
    "fecha_cliente": ["fecha", "fecha alta", "cliente desde", "date", "fecha cliente", "fecha de alta",
                      "fecha primera compra", "alta"],
    "importe": ["importe", "facturacion", "ingresos", "revenue", "amount", "ticket", "total", "ventas",
                "facturado", "gasto"],
})
UMBRAL_COLUMNA = 0.75        # parecido mínimo para aceptar una columna
MARGEN_EMPATE = 0.04         # si dos campos distintos puntúan casi igual, no se adivina (repo-twenty §4.4)

COLUMNAS_CLIENTES = ["nombre", "razon_social", "nif", "telefono", "email", "web", "dominio", "direccion", "cp",
                     "municipio", "provincia", "categoria", "fecha_cliente", "importe", "notas", "importado"]

PREFIJO_PAIS = {"+34": "ES", "+351": "PT", "+33": "FR", "+44": "GB", "+39": "IT", "+49": "DE", "+52": "MX",
                "+54": "AR", "+57": "CO", "+56": "CL", "+1": "US", "+31": "NL", "+32": "BE", "+41": "CH"}
NOMBRE_PAIS = {"ES": "España", "PT": "Portugal", "FR": "Francia", "GB": "Reino Unido", "IT": "Italia",
               "DE": "Alemania", "MX": "México", "AR": "Argentina", "CO": "Colombia", "CL": "Chile", "US": "Estados Unidos"}

# Estado del pipeline -> etapa de Twenty (nombre de API; PERDIDO no tiene etapa estándar y no se exporta).
ETAPA_TWENTY = {"NUEVO": "NEW", "CONTACTADO": "SCREENING", "RESPONDIO": "SCREENING", "CITA": "MEETING",
                "CONTADOR": "MEETING", "INFORME": "MEETING",
                "PROPUESTA": "PROPOSAL", "GANADO": "CUSTOMER"}

AVISO_EMAIL_FRIO = (
    "Aviso (decisión 1): el email en frío NO es un canal que cazaleads recomiende en España. Mandar correos "
    "comerciales a quien no es cliente tuyo ni te ha dado permiso puede acabar en multa (LSSI art. 21 y RGPD). "
    "Si aun así lo haces, es bajo tu responsabilidad: identifícate, di de dónde sacaste su dato y pon un modo "
    "fácil de darse de baja. En listmonk no los marques como «suscritos confirmados» si no han dado permiso. "
    "Fuera de España, mira la regla del país en references/legal.md.")


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def _hoy():
    return comun.hoy()


def _fecha(s):
    try:
        return datetime.date.fromisoformat(str(s).strip()[:10])
    except (ValueError, TypeError):
        return None


def _dia_habil(d):
    """Si cae en fin de semana, pasa al lunes."""
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d


def _sumar_dias(hoy, n):
    d = _fecha(hoy) or datetime.date.today()
    return _dia_habil(d + datetime.timedelta(days=int(n))).isoformat()


def _limpia_celda(v):
    """Quita espacios, el carácter de unión de ancho cero con que otros exportadores protegen las
    fórmulas (repo-twenty §4.4) y la comilla con que las protege comun.escribir_csv."""
    s = str(v if v is not None else "").replace("\x00", "").strip()
    s = s.lstrip("‍​﻿").strip()
    if len(s) > 1 and s[0] == "'" and s[1] in "=+-@":
        s = s[1:]
    return s


def _verdad(v):
    return str(v or "").strip().lower() in ("1", "si", "sí", "s", "true", "yes", "y", "x", "verdadero")


def _norm_estado(s):
    t = comun.sin_tildes(str(s or "")).upper().strip()
    t = re.sub(r"[\s\-]+", "_", t)
    alias = {"RESPONDIO": "RESPONDIO", "RESPONDE": "RESPONDIO", "CONTESTO": "RESPONDIO", "NOCONTACTAR": "NO_CONTACTAR",
             "BAJA": "NO_CONTACTAR", "CONTACTAR_NO": "NO_CONTACTAR", "CLIENTE": "GANADO", "NUEVA": "NUEVO",
             "CONTADOR_INSTALADO": "CONTADOR", "INFORME_ENTREGADO": "INFORME",
             "PAUSA": "EN_PAUSA", "ENPAUSA": "EN_PAUSA", "AHORA_NO": "EN_PAUSA", "MAS_ADELANTE": "EN_PAUSA"}
    t = alias.get(t, t)
    return t if t in ESTADOS else None


def _norm_canal(s):
    t = comun.sin_tildes(str(s or "")).lower().strip()
    t = {"llamar": "llamada", "telefono": "llamada", "visitar": "visita", "carta postal": "carta",
         "mensaje": "dm", "instagram": "dm", "correo": "email", "mail": "email", "wasap": "whatsapp",
         "wa": "whatsapp"}.get(t, t)
    return t if t in ORDEN_CANALES else None


def _leer_csv_simple(path):
    """Lee un CSV nuestro (coma, utf-8): pipeline.csv y exclusion.csv. [] si no existe."""
    p = pathlib.Path(path)
    if not p.exists():
        return []
    try:
        texto = p.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = p.read_bytes().decode("cp1252", errors="replace")
    out = []
    for fila in csv.DictReader(io.StringIO(texto, newline="")):
        out.append({(k or "").strip(): _limpia_celda(v) for k, v in fila.items() if k is not None})
    return out


def _leer_pipeline():
    filas = _leer_csv_simple(comun.ruta("pipeline.csv"))
    for f in filas:
        for c in COLUMNAS:
            f.setdefault(c, "")
        f["estado"] = _norm_estado(f.get("estado")) or f.get("estado") or "NUEVO"
        if not str(f.get("toques", "")).strip().isdigit():
            f["toques"] = "0"
    return filas


def _guardar_pipeline(filas):
    return comun.escribir_csv(comun.ruta("pipeline.csv"), filas, COLUMNAS)


def _leer_exclusion():
    return _leer_csv_simple(comun.ruta("exclusion.csv"))


def _guardar_exclusion(filas):
    return comun.escribir_csv(comun.ruta("exclusion.csv"), filas, ["tipo", "valor", "motivo", "fecha"])


def _corridas():
    """El módulo corridas (la única puerta para cambiar el estado de un lead) o None si no carga."""
    try:
        import corridas
        return corridas
    except Exception:
        return None


def _salida(args, objeto, texto):
    """Imprime el JSON (con --json) o el texto para personas."""
    if getattr(args, "json", False):
        print(json.dumps(objeto, ensure_ascii=False, indent=1, default=str))
    else:
        print(texto)


def _indice_por_id(filas):
    return {f.get("id"): f for f in filas if f.get("id")}


def _resolver_id(texto, *colecciones):
    """Id exacto o prefijo único entre los ids de las colecciones. Devuelve (id|None, motivo)."""
    t = str(texto or "").strip()
    ids = set()
    for col in colecciones:
        ids |= {f.get("id") for f in col if f.get("id")}
    if t in ids:
        return t, ""
    cand = sorted(i for i in ids if i.startswith(t)) if len(t) >= 4 else []
    if len(cand) == 1:
        return cand[0], ""
    if len(cand) > 1:
        return None, "«%s» encaja con varios ids (%s); escribe uno entero." % (t, ", ".join(cand[:5]))
    return None, "No encuentro el id «%s» ni en el pipeline ni en las fichas." % t


# ---------------------------------------------------------------------------
# Frases de baja y de negativa
# ---------------------------------------------------------------------------

def _plano(texto):
    return re.sub(r"\s+", " ", comun.sin_tildes(str(texto or "")).lower())


def detectar_baja(texto):
    """Devuelve la frase que parece una petición de baja («no me llames», «quítame de la lista»...) o ''."""
    t = _plano(texto)
    if not t:
        return ""
    for patron in FRASES_BAJA:
        m = re.search(patron, t)
        if m:
            return m.group(0).strip()
    return ""


def detectar_negativa(texto):
    t = _plano(texto)
    for patron in FRASES_NEGATIVA:
        m = re.search(patron, t)
        if m:
            return m.group(0).strip()
    return ""


def _es_resultado_negativo(resultado):
    r = re.sub(r"[\s\-]+", "_", _plano(resultado)).strip("_")
    return r in RESULTADOS_NEGATIVOS or bool(detectar_negativa(resultado))


# ---------------------------------------------------------------------------
# Canales: qué se puede proponer y cuál toca después
# ---------------------------------------------------------------------------

def _canales_de_ficha(ficha):
    """Canales que canal.py dejó como posibles para la ficha (recomendado + alternativos)."""
    if not ficha:
        return None
    out = []
    c = _norm_canal(ficha.get("canal"))
    if c:
        out.append(c)
    for a in ficha.get("canales_alternativos") or []:
        c2 = _norm_canal(a.get("canal") if isinstance(a, dict) else a)
        if c2 and c2 not in out:
            out.append(c2)
    return out


def _base_legal(canal, fila, ficha):
    """email y WhatsApp solo se proponen con base legal apuntada (decisión 1; misma regla que canal.py)."""
    if canal in CANALES_FRIOS:
        return True
    fuentes = [fila or {}, ficha or {}]
    consent = ""
    rel = False
    escribio = False
    for s in fuentes:
        if _verdad(s.get("relacion_previa")):
            rel = True
        if _verdad(s.get("escribio_antes")):
            escribio = True
        c = s.get("consentimiento")
        if isinstance(c, (list, tuple, set)):
            consent += " " + " ".join(str(x) for x in c)
        elif c:
            consent += " " + str(c)
    consent = comun.sin_tildes(consent).lower()
    hay_consent = bool(consent.strip()) and not re.fullmatch(r"\s*(no|false|0|n)\s*", consent)
    if _verdad(consent.strip()) or (hay_consent and canal in consent):
        return True
    if canal == "email":
        return rel or escribio
    return escribio


_RE_SELLO = re.compile(r"\[\d{4}-\d{2}-\d{2} (\w+) #\d+(?: r(\d+))?\]")


def _usados(notas, ronda=None):
    """Canales ya usados, leídos del registro de toques en notas. Con `ronda`, solo los de esa ronda
    (los toques de la primera ronda no llevan «rN»: cuentan como ronda 1)."""
    return [m.group(1) for m in _RE_SELLO.finditer(str(notas or ""))
            if ronda is None or int(m.group(2) or 1) == ronda]


def _ronda_de(notas):
    """Ronda más alta apuntada en las notas (1 si no hay ninguna marcada)."""
    return max([int(m.group(2) or 1) for m in _RE_SELLO.finditer(str(notas or ""))] or [1])


def proponer_siguiente(fila, ficha, canal_usado, toques, hoy):
    """Siguiente canal y fecha según la cadencia. Devuelve {canal, accion, fecha} o None si ya no hay
    nada que proponer (3 toques o ningún canal permitido). Cambia de canal mientras queden sin usar;
    si ya se usaron todos, repite el menos usado distinto del último."""
    if toques >= MAX_TOQUES:
        return None
    disponibles = _canales_de_ficha(ficha)
    if not disponibles:                 # sin ficha, o una ficha a la que no se le ha calculado el canal (un conocido)
        disponibles = list(CANALES_FRIOS)
    cands = [c for c in ORDEN_CANALES if c in disponibles and _base_legal(c, fila, ficha)]
    if not cands:
        return None
    usados = _usados(fila.get("notas"), _ronda_de(fila.get("notas")))     # se rota el canal en cada ronda
    sin_usar = [c for c in cands if c not in usados and c != canal_usado]
    if sin_usar:
        elegido = sin_usar[0]
    else:
        otros = [c for c in cands if c != canal_usado] or cands
        elegido = min(otros, key=lambda c: (usados.count(c), ORDEN_CANALES.index(c)))
    fecha = _sumar_dias(hoy, CADENCIA_DIAS.get(toques, 7))
    return {"canal": elegido, "accion": texto_accion(elegido, ficha, fila), "fecha": fecha}


def texto_accion(canal, ficha, fila=None):
    f = ficha or {}
    nombre = (f.get("nombre") or (fila or {}).get("nombre") or "").strip()
    if canal == "visita":
        d = ", ".join(x for x in [f.get("direccion"), f.get("municipio")] if x)
        return "Visitar el local%s y presentarte" % (" (%s)" % d if d else "")
    if canal == "llamada":
        t = f.get("telefono") or ""
        return "Llamar%s" % (" al %s" % t if t else "") + (" (pregunta por quien decide)" if nombre else "")
    if canal == "carta":
        d = ", ".join(x for x in [f.get("direccion"), (f.get("cp") or "") + " " + (f.get("municipio") or "")] if x and x.strip())
        return "Enviar una carta%s" % (" a %s" % d.strip() if d else "")
    if canal == "dm":
        redes = f.get("redes") or {}
        red = next((k for k in ("instagram", "linkedin", "facebook", "tiktok") if redes.get(k)), "")
        return "Escribir un DM a mano%s" % (" (%s)" % red if red else "")
    if canal == "email":
        return "Escribir un correo%s" % (" a %s" % f["email"] if f.get("email") else "")
    if canal == "whatsapp":
        return "Escribir por WhatsApp%s" % (" al %s" % f["whatsapp"] if f.get("whatsapp") else "")
    return "Contactar"


# ---------------------------------------------------------------------------
# Notas
# ---------------------------------------------------------------------------

def _anadir_nota(fila, texto, hoy, canal=None, n=None, ronda=1):
    texto = re.sub(r"\s*[\r\n|]+\s*", " ", str(texto or "")).strip()
    if canal and n:
        sello = "[%s %s #%d%s]" % (hoy, canal, n, " r%d" % ronda if ronda > 1 else "")
    else:
        sello = "[%s]" % hoy
    pieza = (sello + " " + texto).strip() if (texto or canal) else ""
    if pieza:
        fila["notas"] = (fila.get("notas", "") + " | " + pieza).strip(" |") if fila.get("notas") else pieza


# ---------------------------------------------------------------------------
# Cambio de estado (lógica pura, probada sin ficheros)
# ---------------------------------------------------------------------------

def cambiar_estado(fila, estado, ficha=None, hoy=None, nota="", resultado="", canal=None, accion=None,
                   fecha=None, sin_toque=False):
    """Aplica el cambio a `fila` (dict) y devuelve {estado, toque, propuesta, avisos, baja}.
    No toca ficheros. `baja` trae la frase si en nota o resultado hay una petición de baja (el que llama
    debe entonces ejecutar la baja)."""
    hoy = hoy or _hoy()
    est = _norm_estado(estado)
    if not est:
        raise ValueError("Estado desconocido «%s». Estados: %s." % (estado, ", ".join(ESTADOS)))
    avisos = []
    frase_baja = detectar_baja("%s. %s" % (nota, resultado))
    if frase_baja and est != "NO_CONTACTAR":
        est = "NO_CONTACTAR"
        avisos.append("Has escrito «%s»: lo trato como una petición de baja y lo paso a NO_CONTACTAR." % frase_baja)
    if est in ("CONTACTADO", "RESPONDIO") and resultado and re.sub(r"[\s\-]+", "_", _plano(resultado)).strip("_") \
            in RESULTADOS_AHORA_NO and est != "NO_CONTACTAR":
        est = ESTADO_PAUSA
        avisos.append("Dijo «ahora no»: no es un no, queda EN_PAUSA.")
    elif est in ("CONTACTADO", "RESPONDIO") and resultado and _es_resultado_negativo(resultado) and est != "NO_CONTACTAR":
        est = "PERDIDO"
        avisos.append("Respondió que no: se para a la primera negativa (decisión 8) y queda en PERDIDO.")
    elif nota and detectar_negativa(nota) and est in ("CONTACTADO", "RESPONDIO"):
        avisos.append("En la nota parece una negativa («%s»). Si lo es, cierra con: pipeline estado %s PERDIDO."
                      % (detectar_negativa(nota), fila.get("id", "ID")))
    if est == "PERDIDO":
        avisos.append("Antes de irte, pídele un nombre: %s" % PEDIR_NOMBRE)

    previo = str(fila.get("estado") or "").strip()
    ronda = _ronda_de(fila.get("notas"))
    toques = int(fila.get("toques") or 0)
    if previo == ESTADO_PAUSA and est == "CONTACTADO" and not sin_toque:
        # vuelve a la acción tras la pausa: ronda nueva, contador a cero; las notas se conservan enteras
        ronda += 1
        toques = 0
        fila["toques"] = "0"
        avisos.append("Sale de EN_PAUSA: empieza la ronda %d y el contador de toques vuelve a 0." % ronda)
    fila["estado"] = est
    toque = False
    canal_usado = _norm_canal(canal) or _norm_canal(fila.get("canal")) or ""
    if canal and not _norm_canal(canal):
        avisos.append("No conozco el canal «%s»; uso el del pipeline." % canal)
    if est == "CONTACTADO" and not sin_toque:
        if toques >= MAX_TOQUES:
            avisos.append("Ya van %d toques en esta ronda, que es el máximo: no sumo otro. Pasa a EN_PAUSA." % MAX_TOQUES)
        else:
            toques += 1
            toque = True
            fila["toques"] = str(toques)
            _anadir_nota(fila, nota, hoy, canal_usado or "contacto", toques, ronda)
            nota = ""
    if est in ("CONTACTADO", "RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA", "GANADO", ESTADO_PAUSA) \
            and (toque or est != "CONTACTADO" or sin_toque):
        fila["ultimo_contacto"] = hoy
    if est == "CONTACTADO" and toque:
        fila["ultimo_contacto"] = hoy
    if nota:
        _anadir_nota(fila, nota, hoy)
    if resultado:
        fila["resultado"] = resultado
    if est == "GANADO":
        fila["relacion_previa"] = "si"

    propuesta = None
    if est == "CONTACTADO" and toques >= MAX_TOQUES:
        # tercer toque sin respuesta: EN_PAUSA solo, otra ronda a los 90 días
        est = fila["estado"] = ESTADO_PAUSA
        fila["proxima_accion"] = ACCION_PAUSA
        fila["fecha_proxima"] = _sumar_dias(hoy, DIAS_PAUSA)
        propuesta = {"canal": "", "accion": ACCION_PAUSA, "fecha": fila["fecha_proxima"]}
        avisos.append("Con %d toques sin respuesta pasa a EN_PAUSA hasta el %s (%s). Si dice que no: pipeline estado %s PERDIDO."
                      % (MAX_TOQUES, fila["fecha_proxima"], ACCION_PAUSA.lower(), fila.get("id", "ID")))
    elif est == ESTADO_PAUSA:
        fila["proxima_accion"] = ACCION_PAUSA
        fila["fecha_proxima"] = _sumar_dias(hoy, DIAS_PAUSA)
        propuesta = {"canal": "", "accion": ACCION_PAUSA, "fecha": fila["fecha_proxima"]}
        if not fecha:
            avisos.append("EN_PAUSA hasta el %s. Para otra fecha: --fecha AAAA-MM-DD (por ejemplo, «ahora no, vuelve en marzo»)."
                          % fila["fecha_proxima"])
    elif est == "CONTACTADO":
        prop = proponer_siguiente(fila, ficha, canal_usado, toques, hoy)
        if prop:
            propuesta = prop
            fila["canal"] = prop["canal"]
            fila["proxima_accion"] = prop["accion"]
            fila["fecha_proxima"] = prop["fecha"]
        else:
            fila["proxima_accion"] = "Sin más canales permitidos: valora cerrarlo (PERDIDO)"
            fila["fecha_proxima"] = _sumar_dias(hoy, DIAS_PARA_CERRAR)
            propuesta = {"canal": "", "accion": fila["proxima_accion"], "fecha": fila["fecha_proxima"]}
            avisos.append("No me queda ningún canal permitido distinto del último (email y WhatsApp en frío "
                          "no se proponen, decisión 1).")
    elif est in ACCION_ESTADO:
        texto, dias = ACCION_ESTADO[est]
        fila["proxima_accion"] = texto
        fila["fecha_proxima"] = _sumar_dias(hoy, dias)
        propuesta = {"canal": fila.get("canal", ""), "accion": texto, "fecha": fila["fecha_proxima"]}
    elif est == "NUEVO":
        pass
    else:                                   # GANADO, PERDIDO, NO_CONTACTAR
        fila["proxima_accion"] = ""
        fila["fecha_proxima"] = ""
        if est == "NO_CONTACTAR":
            fila["canal"] = ""
    if accion:
        fila["proxima_accion"] = accion
        if propuesta:
            propuesta["accion"] = accion
    if fecha:
        if _fecha(fecha):
            fila["fecha_proxima"] = _fecha(fecha).isoformat()
            if propuesta:
                propuesta["fecha"] = fila["fecha_proxima"]
        else:
            avisos.append("La fecha «%s» no es AAAA-MM-DD; dejo la que propuse." % fecha)
    return {"estado": est, "toque": toque, "toques": int(fila.get("toques") or 0), "propuesta": propuesta,
            "avisos": avisos, "baja": frase_baja}


# ---------------------------------------------------------------------------
# Lista de exclusión y búsqueda de fichas
# ---------------------------------------------------------------------------

def _inferir_tipo(valor):
    """tipo de exclusión que parece un valor suelto: nif | telefono | email | dominio | nombre."""
    v = str(valor or "").strip()
    if not v:
        return None
    if comun.validar_cif(v):
        return "nif"
    if "@" in v and " " not in v:
        return "email"
    solo_tel = re.fullmatch(r"[+\d][\d\s().\-]{7,}", v)
    if solo_tel and comun.norm_telefono(v):
        return "telefono"
    if re.fullmatch(r"(https?://)?([\w\-]+\.)+[a-z]{2,}(/.*)?", v.lower()):
        return "dominio"
    return "nombre"


def _clave_exclusion(tipo, valor):
    """Valor normalizado para comparar (como hace fusionar). None si no se puede."""
    if tipo == "nif":
        return comun.validar_cif(valor) or re.sub(r"[\s.\-]", "", str(valor).upper()) or None
    if tipo == "telefono":
        d = comun.norm_telefono(valor)
        return d["e164"] if d else None
    if tipo == "dominio":
        return comun.norm_dominio(valor)
    if tipo == "nombre":
        return comun.norm_nombre(valor)[0] or None
    return None


def _dominio_excluible(dominio):
    """No se excluye jamás un agregador ni un correo gratuito (se llevaría por delante a todos)."""
    if not dominio:
        return False
    if comun.es_agregador(dominio):
        return False
    if comun.es_correo_gratuito("x@" + dominio):
        return False
    return True


def _claves_ficha(f):
    tels = set(f.get("telefonos") or [])
    if f.get("telefono"):
        tels.add(f["telefono"])
    doms = set()
    if f.get("dominio") and _dominio_excluible(f["dominio"]):
        doms.add(f["dominio"])
    for e in list(f.get("emails") or []) + ([f["email"]] if f.get("email") else []):
        if not comun.es_correo_gratuito(e):
            d = comun.norm_dominio(e)
            if d and _dominio_excluible(d):
                doms.add(d)
    cif = comun.validar_cif(f.get("cif") or "") or ""
    nombres = {comun.norm_nombre(f.get("nombre"))[0], comun.norm_nombre(f.get("razon_social"))[0]}
    nombres |= {comun.norm_nombre(a)[0] for a in f.get("alias") or []}
    return {"telefono": tels, "dominio": doms, "nif": {cif} - {""}, "nombre": nombres - {""}}


def fichas_que_casan(fichas, tipo, clave, con_nombre=True):
    """Ids de fichas que casan con una clave de exclusión ya normalizada."""
    ids = []
    for f in fichas:
        if tipo == "nombre" and not con_nombre:
            continue
        if clave in _claves_ficha(f).get(tipo, set()):
            ids.append(f.get("id"))
    return ids


def _indice_exclusion(filas):
    ex = {"nif": set(), "telefono": set(), "dominio": set(), "nombre": set()}
    for fila in filas:
        tipo = comun.sin_tildes(str(fila.get("tipo") or "")).lower().strip()
        tipo = {"cif": "nif", "tel": "telefono", "web": "dominio"}.get(tipo, tipo)
        if tipo in ex:
            k = _clave_exclusion(tipo, fila.get("valor"))
            if k:
                ex[tipo].add(k)
    return ex


def _ficha_excluida(f, ex):
    claves = _claves_ficha(f)
    return any(claves[t] & ex[t] for t in ex)


def _entradas_de_ficha(f, motivo, hoy):
    """Qué apuntar en exclusion.csv para dejar fuera a una ficha: NIF, teléfonos y dominio; si no tiene
    ninguno, el nombre. (Nunca un agregador ni un correo gratuito.)"""
    c = _claves_ficha(f)
    out = [("nif", v) for v in sorted(c["nif"])] + [("telefono", v) for v in sorted(c["telefono"])] \
        + [("dominio", v) for v in sorted(c["dominio"])]
    if not out:
        n = comun.norm_nombre(f.get("nombre"))[0]
        if n:
            out.append(("nombre", n))
    return [{"tipo": t, "valor": v, "motivo": motivo, "fecha": hoy} for t, v in out]


def _anadir_exclusiones(nuevas):
    """Añade a exclusion.csv sin duplicar (mismo tipo y clave). Devuelve cuántas entraron."""
    filas = _leer_exclusion()
    existentes = set()
    for fila in filas:
        tipo = comun.sin_tildes(str(fila.get("tipo") or "")).lower().strip()
        existentes.add((tipo, _clave_exclusion(tipo, fila.get("valor")) or fila.get("valor")))
    n = 0
    for e in nuevas:
        k = (e["tipo"], _clave_exclusion(e["tipo"], e["valor"]) or e["valor"])
        if k in existentes:
            continue
        existentes.add(k)
        filas.append({"tipo": e["tipo"], "valor": e["valor"], "motivo": e.get("motivo", ""),
                      "fecha": e.get("fecha") or _hoy()})
        n += 1
    if n:
        _guardar_exclusion(filas)
    return n


def _marcar_no_contactar(ids, motivo, hoy, fichas, filas_pl):
    """Marca fichas (no_contactar) y pipeline (NO_CONTACTAR); crea la fila del pipeline si faltaba.
    Devuelve (fichas_tocadas, filas_tocadas)."""
    ids = set(i for i in ids if i)
    idx = _indice_por_id(filas_pl)
    nf = 0
    for f in fichas:
        if f.get("id") in ids:
            f["no_contactar"] = True
            f["no_contactar_motivo"] = ("pipeline: baja. " + motivo).strip()
            f["canal"] = ""
            nf += 1
    for i in sorted(ids):
        fila = idx.get(i)
        if not fila:
            ficha = next((f for f in fichas if f.get("id") == i), {})
            fila = {c: "" for c in COLUMNAS}
            fila.update({"id": i, "nombre": ficha.get("nombre", ""), "toques": "0"})
            filas_pl.append(fila)
        fila["estado"] = "NO_CONTACTAR"
        fila["canal"] = ""
        fila["proxima_accion"] = ""
        fila["fecha_proxima"] = ""
        fila["resultado"] = "baja"
        _anadir_nota(fila, "BAJA: " + motivo, hoy)
    return nf, len(ids)


# ---------------------------------------------------------------------------
# pipeline alta
# ---------------------------------------------------------------------------

def construir_alta(fichas, filas_pl, ex, hoy, min_puntos=0, top=0, por_dia=10, solo_id=None,
                   incluir_sin_puntuar=False):
    """Devuelve (filas_nuevas, saltadas {motivo: n}). Las más puntuadas primero, `por_dia` por día laborable."""
    en_pl = {f.get("id") for f in filas_pl}
    saltadas = {}

    def saltar(m):
        saltadas[m] = saltadas.get(m, 0) + 1

    cand = []
    for f in fichas:
        if solo_id and f.get("id") != solo_id:
            continue
        if f.get("id") in en_pl:
            saltar("ya estaba en el pipeline")
        elif f.get("no_contactar") or _ficha_excluida(f, ex):
            saltar("no contactar / lista de exclusión")
        elif f.get("estado_ficha") == "caducada":
            saltar("ficha caducada (más de 180 días)")
        elif f.get("puntuacion") is None and not (incluir_sin_puntuar or solo_id):
            saltar("sin puntuar (pasa por «cz puntuar» o usa --incluir-sin-puntuar)")
        elif f.get("puntuacion") is not None and float(f["puntuacion"]) < min_puntos:
            saltar("por debajo de %s puntos" % min_puntos)
        elif not _norm_canal(f.get("canal")):
            saltar("sin canal recomendado (pasa por «cz canal»)")
        else:
            cand.append(f)
    cand.sort(key=lambda f: (-(float(f["puntuacion"]) if f.get("puntuacion") is not None else -1), f.get("nombre", "")))
    if top:
        for _ in cand[top:]:
            saltar("fuera del top %d" % top)
        cand = cand[:top]
    nuevas = []
    d = _dia_habil(_fecha(hoy) or datetime.date.today())
    por_dia = max(1, int(por_dia or 10))
    for i, f in enumerate(cand):
        # cada `por_dia` fichas, el siguiente día laborable
        dia = d
        for _ in range(i // por_dia):
            dia = _dia_habil(dia + datetime.timedelta(days=1))
        canal = _norm_canal(f.get("canal"))
        consent = f.get("consentimiento")
        if isinstance(consent, (list, tuple, set)):
            consent = ",".join(str(x) for x in consent)
        notas = "[%s] Alta" % hoy
        if f.get("puntuacion") is not None:
            notas += " con puntuación %s" % f["puntuacion"]
            razones = [str(r) for r in (f.get("razones") or [])[:2]]
            if razones:
                notas += " (%s)" % "; ".join(razones)
        fila = {c: "" for c in COLUMNAS}
        fila.update({
            "id": f.get("id", ""), "nombre": f.get("nombre", ""), "estado": "NUEVO", "canal": canal,
            "proxima_accion": texto_accion(canal, f), "fecha_proxima": dia.isoformat(), "toques": "0",
            "relacion_previa": "si" if _verdad(f.get("relacion_previa")) else "",
            "consentimiento": str(consent or ""), "notas": notas})
        nuevas.append(fila)
    return nuevas, saltadas


def _asegurar_corridas():
    co = _corridas()
    if co is not None:
        try:
            co.asegurar()                       # migración suave: corrida por defecto, columna y eventos importados
        except Exception:
            pass
    return co


def cmd_alta(args):
    _asegurar_corridas()
    fichas = comun.cargar_fichas()
    if not fichas:
        return _salida(args, {"ok": False, "error": "no hay fichas"},
                       "No hay fichas en leads/fichas.jsonl. Primero «cz buscar» y «cz fusionar».") or 2
    filas = _leer_pipeline()
    ex = _indice_exclusion(_leer_exclusion())
    solo_id = None
    if args.id:
        solo_id, motivo = _resolver_id(args.id, fichas)
        if not solo_id:
            return _salida(args, {"ok": False, "error": motivo}, motivo) or 1
    nuevas, saltadas = construir_alta(fichas, filas, ex, args.desde or _hoy(), args.min_puntos, args.top,
                                      args.por_dia, solo_id, args.incluir_sin_puntuar)
    if nuevas:
        co = _corridas()
        if co is not None:
            try:
                co.registrar_altas(nuevas, fichas, origen="cli")      # columna corrida + evento «alta»
            except Exception:
                pass
        _guardar_pipeline(filas + nuevas)
    comun.anotar_intento("pipeline", "alta", "hit" if nuevas else "miss", "%d saltadas" % sum(saltadas.values()), len(nuevas))
    por_canal = {}
    for f in nuevas:
        por_canal[f["canal"]] = por_canal.get(f["canal"], 0) + 1
    lineas = ["Pipeline: añadidas %d fichas (ya había %d)." % (len(nuevas), len(filas))]
    if por_canal:
        lineas.append("Por canal: " + ", ".join("%s %d" % (NOMBRE_CANAL.get(c, c), n) for c, n in sorted(por_canal.items())))
        fechas = sorted({f["fecha_proxima"] for f in nuevas})
        lineas.append("Primeras acciones del %s al %s (%d por día laborable)." % (fechas[0], fechas[-1], args.por_dia))
    for m, n in sorted(saltadas.items(), key=lambda x: -x[1]):
        lineas.append("  no entran %d: %s" % (n, m))
    if nuevas:
        lineas.append("Mira lo de hoy con: python3 scripts/cz.py pipeline hoy")
    _salida(args, {"ok": True, "añadidas": len(nuevas), "por_canal": por_canal, "saltadas": saltadas,
                   "filas": nuevas}, "\n".join(lineas))
    return 0


# ---------------------------------------------------------------------------
# pipeline estado / nota / hoy
# ---------------------------------------------------------------------------

def _cmd_estado_clasico(args):
    filas = _leer_pipeline()
    fichas = comun.cargar_fichas()
    i, motivo = _resolver_id(args.id, filas)
    if not i:
        return _salida(args, {"ok": False, "error": motivo}, motivo) or 1
    try:
        fila = _indice_por_id(filas)[i]
        ficha = _indice_por_id(fichas).get(i)
        hoy = _hoy()
        r = cambiar_estado(fila, args.estado, ficha, hoy, args.nota or "", args.resultado or "", args.canal,
                           args.accion, args.fecha, args.sin_toque)
    except ValueError as e:
        return _salida(args, {"ok": False, "error": str(e)}, str(e)) or 1
    lineas = []
    if r["baja"] or r["estado"] == "NO_CONTACTAR":
        # NO_CONTACTAR es global: además de la fila, va a exclusion.csv para sobrevivir a reimportaciones
        motivo_baja = ("frase de baja: «%s»" % r["baja"]) if r["baja"] else "marcado a mano como NO_CONTACTAR"
        lineas += _ejecutar_baja_ids([i], motivo_baja, hoy, filas, fichas)
    _guardar_pipeline(filas)
    out = ["%s (%s): ahora %s%s." % (fila["nombre"], i, r["estado"],
                                     ", toque %d de %d" % (r["toques"], MAX_TOQUES) if r["toque"] else "")]
    out += r["avisos"]
    p = r["propuesta"]
    if p and p.get("fecha"):
        out.append("Siguiente: %s%s, el %s." % ("[%s] " % NOMBRE_CANAL.get(p["canal"], p["canal"]) if p.get("canal") else "",
                                                  p["accion"], p["fecha"]))
    out += lineas
    _salida(args, {"ok": True, "id": i, **r, "fila": fila}, "\n".join(out))
    return 0


def cmd_estado(args):
    co = _corridas()
    if co is None:                                   # sin corridas no hay historial, pero el estado sigue funcionando
        return _cmd_estado_clasico(args)
    cambio = {"id": args.id, "estado": args.estado}
    for k, v in (("nota", args.nota), ("resultado", args.resultado), ("canal", args.canal),
                 ("accion", args.accion), ("proxima", args.fecha)):
        if v:
            cambio[k] = v
    if args.sin_toque:
        cambio["sin_toque"] = True
    r = co.aplicar(cambio, origen="cli")
    if not r["ok"]:
        return _salida(args, {"ok": False, "error": r["motivo"]}, r["motivo"]) or 1
    i = r["id"]
    fila = r["fila"]
    out = ["%s (%s): ahora %s%s." % (fila["nombre"], i, r["estado"],
                                     ", toque %d de %d" % (r["toques"], MAX_TOQUES) if r["toque"] else "")]
    out += r["avisos"]
    p = r["propuesta"]
    if p and p.get("fecha"):
        out.append("Siguiente: %s%s, el %s." % ("[%s] " % NOMBRE_CANAL.get(p["canal"], p["canal"]) if p.get("canal") else "",
                                                  p["accion"], p["fecha"]))
    out += r["lineas_baja"]
    _salida(args, {"ok": True, "id": i, "estado": r["estado"], "toque": r["toque"], "toques": r["toques"],
                   "propuesta": p, "avisos": r["avisos"], "baja": r["baja"], "fila": fila}, "\n".join(out))
    return 0


def _cmd_nota_clasico(args):
    filas = _leer_pipeline()
    fichas = comun.cargar_fichas()
    i, motivo = _resolver_id(args.id, filas)
    if not i:
        return _salida(args, {"ok": False, "error": motivo}, motivo) or 1
    fila = _indice_por_id(filas)[i]
    texto = " ".join(args.texto).strip()
    if not texto:
        return _salida(args, {"ok": False, "error": "nota vacía"}, "La nota está vacía.") or 1
    hoy = _hoy()
    _anadir_nota(fila, texto, hoy)
    extra = []
    frase = detectar_baja(texto)
    if frase:
        extra.append("Aviso: en la nota pone «%s». Lo paso a NO_CONTACTAR y lo apunto en la lista de exclusión." % frase)
        extra += _ejecutar_baja_ids([i], "frase de baja en una nota: «%s»" % frase, hoy, filas, fichas)
    elif detectar_negativa(texto):
        extra.append("Parece una negativa («%s»). Si lo es: pipeline estado %s PERDIDO." % (detectar_negativa(texto), i))
    _guardar_pipeline(filas)
    _salida(args, {"ok": True, "id": i, "baja": frase, "notas": fila["notas"]},
            "\n".join(["Nota apuntada en %s (%s)." % (fila["nombre"], i)] + extra))
    return 0


def cmd_nota(args):
    co = _corridas()
    if co is None:
        return _cmd_nota_clasico(args)
    filas = _leer_pipeline()
    i, motivo = _resolver_id(args.id, filas, comun.cargar_fichas())
    if not i:
        return _salida(args, {"ok": False, "error": motivo}, motivo) or 1
    texto = " ".join(args.texto).strip()
    if not texto:
        return _salida(args, {"ok": False, "error": "nota vacía"}, "La nota está vacía.") or 1
    r = co.aplicar({"id": i, "nota": texto}, origen="cli")
    if not r["ok"]:
        return _salida(args, {"ok": False, "error": r["motivo"]}, r["motivo"]) or 1
    fila = r["fila"]
    frase = r["baja"]
    extra = []
    if frase:
        extra.append("Aviso: en la nota pone «%s». Lo paso a NO_CONTACTAR y lo apunto en la lista de exclusión." % frase)
        extra += r["lineas_baja"]
    elif detectar_negativa(texto):
        extra.append("Parece una negativa («%s»). Si lo es: pipeline estado %s PERDIDO." % (detectar_negativa(texto), i))
    _salida(args, {"ok": True, "id": i, "baja": frase, "notas": fila["notas"]},
            "\n".join(["Nota apuntada en %s (%s)." % (fila["nombre"], i)] + extra))
    return 0


def _vencimientos(filas, hoy):
    """Filas activas con fecha_proxima <= hoy. Devuelve lista de (fila, dias_de_retraso)."""
    h = _fecha(hoy)
    out = []
    for f in filas:
        if f.get("estado") not in ESTADOS_ACTIVOS and f.get("estado") != ESTADO_PAUSA:
            continue
        d = _fecha(f.get("fecha_proxima"))
        if d and d <= h:
            out.append((f, (h - d).days))
    return out


def agrupar_hoy(filas, hoy, fichas=None):
    """{canal: [item]} con lo que toca hoy y lo atrasado; los EN_PAUSA vencidos van a 'pausa'
    y los CONTACTADO que ya pasaron de 3 toques (pipeline empezado con la regla anterior, de cinco toques) a 'cerrar'."""
    idx = _indice_por_id(fichas or [])
    grupos = {}
    for fila, retraso in _vencimientos(filas, hoy):
        ficha = idx.get(fila.get("id")) or {}
        cerrar = int(fila.get("toques") or 0) >= MAX_TOQUES and fila.get("estado") == "CONTACTADO"
        canal = "pausa" if fila.get("estado") == ESTADO_PAUSA else "cerrar" if cerrar else (_norm_canal(fila.get("canal")) or "sin canal")
        dato = ""
        if canal in ("llamada", "whatsapp"):
            dato = ficha.get("telefono") or ""
        elif canal in ("visita", "carta"):
            dato = ", ".join(x for x in [ficha.get("direccion"), ficha.get("municipio")] if x)
        elif canal == "email":
            dato = ficha.get("email") or ""
        item = {"id": fila["id"], "nombre": fila.get("nombre", ""), "accion": fila.get("proxima_accion", ""),
                "fecha": fila.get("fecha_proxima", ""), "retraso_dias": retraso, "estado": fila.get("estado"),
                "toques": int(fila.get("toques") or 0), "dato": dato}
        grupos.setdefault(canal, []).append(item)
    for g in grupos.values():
        g.sort(key=lambda it: (-it["retraso_dias"], it["nombre"]))
    return grupos


def cmd_hoy(args):
    filas = _leer_pipeline()
    if not filas:
        return _salida(args, {"ok": False, "error": "pipeline vacío"},
                       "El pipeline está vacío. Empieza con: python3 scripts/cz.py pipeline alta") or 2
    hoy = args.fecha or _hoy()
    # lo que se haya marcado como no contactar desde la última vez no debe salir
    ex = _indice_exclusion(_leer_exclusion())
    fichas = comun.cargar_fichas()
    excluidos = {f.get("id") for f in fichas if f.get("no_contactar") or _ficha_excluida(f, ex)}
    vivas = [f for f in filas if f.get("id") not in excluidos]
    grupos = agrupar_hoy(vivas, hoy, fichas)
    total = sum(len(g) for g in grupos.values())
    atras = sum(1 for g in grupos.values() for it in g if it["retraso_dias"] > 0)
    orden = [c for c in list(ORDEN_CANALES) + ["sin canal", "cerrar", "pausa"] if c in grupos]
    lineas = ["Hoy (%s): %d cosas por hacer, %d de ellas atrasadas." % (hoy, total, atras)]
    if not total:
        lineas = ["Hoy (%s): nada pendiente. Próxima fecha: %s." % (hoy, min(
            [f["fecha_proxima"] for f in vivas if f.get("estado") in ESTADOS_ACTIVOS and f.get("fecha_proxima")] or ["—"]))]
    for c in orden:
        titulo = {"cerrar": "Pasar a EN_PAUSA (más de 3 toques sin respuesta)",
                  "pausa": "Otra ronda de tres toques (EN_PAUSA vencidos)"}.get(c) or NOMBRE_CANAL.get(c, c.capitalize())
        lineas.append("")
        lineas.append("%s (%d)" % (titulo, len(grupos[c])))
        for it in grupos[c]:
            marca = "  ATRASADO %d d" % it["retraso_dias"] if it["retraso_dias"] > 0 else ""
            lineas.append("- %s [%s] %s%s%s" % (it["nombre"], it["id"], it["accion"],
                                                 " · " + it["dato"] if it["dato"] else "", marca))
    if total:
        lineas.append("")
        lineas.append("Al terminar cada uno: pipeline estado ID CONTACTADO --resultado sin_respuesta (o RESPONDIO, CITA...).")
    _salida(args, {"ok": True, "fecha": hoy, "total": total, "atrasadas": atras, "grupos": grupos}, "\n".join(lineas))
    return 0


# ---------------------------------------------------------------------------
# pipeline baja
# ---------------------------------------------------------------------------

def _ejecutar_baja_ids(ids, motivo, hoy, filas_pl, fichas):
    """Apunta en exclusion.csv, marca fichas y pipeline. Modifica filas_pl y fichas en memoria y guarda
    fichas y exclusion; el pipeline lo guarda quien llama. Devuelve líneas de texto."""
    nuevas = []
    idx = _indice_por_id(fichas)
    for i in ids:
        f = idx.get(i)
        if f:
            nuevas += _entradas_de_ficha(f, motivo, hoy)
    n_ex = _anadir_exclusiones(nuevas)
    nf, nfilas = _marcar_no_contactar(ids, motivo, hoy, fichas, filas_pl)
    if nf:
        comun.guardar_fichas(fichas)
    comun.anotar_intento("pipeline", "baja", "hit", motivo[:80], len(ids))
    out = ["Baja hecha: %d en NO_CONTACTAR, %d entradas nuevas en exclusion.csv." % (nfilas, n_ex)]
    if not nuevas and any(i not in idx for i in ids):
        out.append("Esa ficha no está en fichas.jsonl: solo queda marcada en el pipeline. Si me das su teléfono o "
                   "dominio, la apunto también en la lista de exclusión: pipeline baja TELEFONO --motivo ...")
    return out


def resolver_objetivo(texto, fichas, filas_pl):
    """Qué es lo que se da de baja. Devuelve {tipo: id|telefono|dominio, valor, ids, entradas, error}."""
    t = _limpia_celda(texto)
    i, _ = _resolver_id(t, filas_pl, fichas)
    if i:
        return {"tipo": "id", "valor": i, "ids": [i], "entradas": [], "error": ""}
    tipo = _inferir_tipo(t)
    if tipo == "telefono":
        k = _clave_exclusion("telefono", t)
        return {"tipo": "telefono", "valor": k, "ids": fichas_que_casan(fichas, "telefono", k),
                "entradas": [("telefono", k)], "error": ""}
    if tipo == "email":
        dom = comun.norm_dominio(t)
        if comun.es_correo_gratuito(t) or not _dominio_excluible(dom):
            ids = [f["id"] for f in fichas if t.lower() in [e.lower() for e in (f.get("emails") or []) + [f.get("email") or ""]]]
            if ids:
                return {"tipo": "email", "valor": t.lower(), "ids": ids, "entradas": [], "error": ""}
            return {"tipo": "email", "valor": t, "ids": [], "entradas": [],
                    "error": "Ese correo es de un servicio gratuito (gmail, hotmail...): no puedo excluir a todo el "
                             "dominio. Dame el ID del negocio o su teléfono."}
        return {"tipo": "dominio", "valor": dom, "ids": fichas_que_casan(fichas, "dominio", dom),
                "entradas": [("dominio", dom)], "error": ""}
    if tipo == "dominio":
        dom = comun.norm_dominio(t)
        if not dom or not _dominio_excluible(dom):
            return {"tipo": "dominio", "valor": dom or t, "ids": [], "entradas": [],
                    "error": "«%s» es una red social, directorio o correo gratuito: excluirlo dejaría fuera a "
                             "todos los negocios que lo usan. Dame el ID del negocio o su teléfono." % t}
        return {"tipo": "dominio", "valor": dom, "ids": fichas_que_casan(fichas, "dominio", dom),
                "entradas": [("dominio", dom)], "error": ""}
    if tipo == "nif":
        k = _clave_exclusion("nif", t)
        return {"tipo": "nif", "valor": k, "ids": fichas_que_casan(fichas, "nif", k), "entradas": [("nif", k)], "error": ""}
    return {"tipo": "", "valor": t, "ids": [], "entradas": [],
            "error": "No sé qué es «%s». Dame un ID (cz_...), un teléfono o un dominio." % t}


def _cmd_baja_clasico(args):
    fichas = comun.cargar_fichas()
    filas = _leer_pipeline()
    obj = resolver_objetivo(args.objetivo, fichas, filas)
    if obj["error"]:
        return _salida(args, {"ok": False, "error": obj["error"]}, obj["error"]) or 1
    hoy = _hoy()
    motivo = (args.motivo or "").strip() or "a petición del interesado"
    nuevas = [{"tipo": t, "valor": v, "motivo": motivo, "fecha": hoy} for t, v in obj["entradas"]]
    ids = obj["ids"]
    lineas = []
    if obj["tipo"] == "id":
        lineas += _ejecutar_baja_ids(ids, motivo, hoy, filas, fichas)
    else:
        n_ex = _anadir_exclusiones(nuevas)
        nf, nfilas = _marcar_no_contactar(ids, motivo, hoy, fichas, filas)
        if nf:
            comun.guardar_fichas(fichas)
        # las demás claves de las fichas halladas (su teléfono y su dominio) también quedan en la lista
        extra = []
        idx = _indice_por_id(fichas)
        for i in ids:
            extra += _entradas_de_ficha(idx[i], motivo, hoy) if i in idx else []
        n_ex += _anadir_exclusiones(extra)
        comun.anotar_intento("pipeline", "baja", "hit", motivo[:80], len(ids))
        lineas.append("Baja hecha: %s «%s». %d entradas nuevas en exclusion.csv; %d negocios de tus fichas "
                      "quedan en NO_CONTACTAR." % (obj["tipo"], obj["valor"], n_ex, nfilas))
        if not ids:
            lineas.append("No hay ninguna ficha con ese dato todavía; queda en la lista para cuando aparezca "
                          "(«cz fusionar» la respeta).")
    _guardar_pipeline(filas)
    _salida(args, {"ok": True, "objetivo": obj["tipo"], "valor": obj["valor"], "ids": ids, "motivo": motivo},
            "\n".join(lineas))
    return 0


def cmd_baja(args):
    co = _corridas()
    if co is None:
        return _cmd_baja_clasico(args)
    fichas = comun.cargar_fichas()
    filas = _leer_pipeline()
    obj = resolver_objetivo(args.objetivo, fichas, filas)
    if obj["error"]:
        return _salida(args, {"ok": False, "error": obj["error"]}, obj["error"]) or 1
    hoy = _hoy()
    motivo = (args.motivo or "").strip() or "a petición del interesado"
    ids = obj["ids"]
    lineas = []
    if obj["tipo"] == "id":
        r = co.aplicar({"id": ids[0], "baja": motivo}, origen="cli")
        if not r["ok"]:
            return _salida(args, {"ok": False, "error": r["motivo"]}, r["motivo"]) or 1
        lineas += r["lineas_baja"]
    else:
        antes = len(_leer_exclusion())
        _anadir_exclusiones([{"tipo": t, "valor": v, "motivo": motivo, "fecha": hoy} for t, v in obj["entradas"]])
        for i in ids:                                # cada negocio hallado pasa por la puerta única (estado, fichas, evento)
            co.aplicar({"id": i, "baja": motivo}, origen="cli")
        n_ex = len(_leer_exclusion()) - antes
        comun.anotar_intento("pipeline", "baja", "hit", motivo[:80], len(ids))
        lineas.append("Baja hecha: %s «%s». %d entradas nuevas en exclusion.csv; %d negocios de tus fichas "
                      "quedan en NO_CONTACTAR." % (obj["tipo"], obj["valor"], n_ex, len(set(ids))))
        if not ids:
            lineas.append("No hay ninguna ficha con ese dato todavía; queda en la lista para cuando aparezca "
                          "(«cz fusionar» la respeta).")
    _salida(args, {"ok": True, "objetivo": obj["tipo"], "valor": obj["valor"], "ids": ids, "motivo": motivo},
            "\n".join(lineas))
    return 0


# ---------------------------------------------------------------------------
# importar: lectura de CSV ajenos y emparejado de columnas por parecido
# ---------------------------------------------------------------------------

def _norm_cabecera(s):
    t = comun.sin_tildes(str(s or "")).lower().replace("﻿", "")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _puntuar_cabecera(h, alias):
    """Parecido 0-1 entre una cabecera normalizada y la lista de alias de un campo."""
    mejor = 0.0
    for a in alias:
        if h == a:
            return 1.0
        r = difflib.SequenceMatcher(None, h, a).ratio()
        if len(a) >= 4 and len(h) >= 4 and (a in h.split() or h in a.split()):
            r = max(r, 0.85)
        mejor = max(mejor, r)
    return mejor


def emparejar_columnas(cabeceras, alias, umbral=UMBRAL_COLUMNA, manual=None):
    """Empareja cada columna del CSV con un campo. Devuelve (mapa {cabecera: campo}, ignoradas, dudosas).
    Un campo se usa una sola vez; si una columna casa casi igual con dos campos distintos, no se adivina
    (se anota como dudosa, idea de repo-twenty §4.4). `manual` {cabecera original: campo} manda sobre todo."""
    mapa = {}
    manual = manual or {}
    usados = set()
    for h, campo in manual.items():
        if h in cabeceras and campo in alias:
            mapa[h] = campo
            usados.add(campo)
    pares = []
    dudosas = []
    for h in cabeceras:
        if h in mapa:
            continue
        hn = _norm_cabecera(h)
        if not hn:
            continue
        pun = sorted(((_puntuar_cabecera(hn, al), campo) for campo, al in alias.items()), reverse=True)
        if not pun or pun[0][0] < umbral:
            continue
        if len(pun) > 1 and pun[0][0] < 1.0 and pun[1][0] >= umbral and pun[0][0] - pun[1][0] < MARGEN_EMPATE:
            dudosas.append({"columna": h, "candidatos": [pun[0][1], pun[1][1]]})
            continue
        pares.append((pun[0][0], h, pun[0][1]))
    for _, h, campo in sorted(pares, key=lambda x: (-x[0], x[1])):
        if campo in usados:
            continue
        mapa[h] = campo
        usados.add(campo)
    ignoradas = [h for h in cabeceras if h not in mapa]
    return mapa, ignoradas, dudosas


def leer_csv_usuario(path):
    """Lee un CSV del usuario. Devuelve (cabeceras, filas, problemas) con filas = [(nº de línea, {cab: valor})]
    y problemas = [(nº de línea, motivo, texto)]. Una fila mala no aborta el resto (repo-listmonk §4.1).
    Acepta utf-8 con o sin BOM o cp1252, y coma, punto y coma o tabulador."""
    p = pathlib.Path(path)
    bruto = p.read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252", errors="replace")
    if not texto.strip():
        return [], [], []
    primera = texto.lstrip("\n").split("\n", 1)[0]
    cuenta = {d: primera.count(d) for d in (",", ";", "\t")}
    delim = max(cuenta, key=cuenta.get) if max(cuenta.values()) else ","
    lector = csv.reader(io.StringIO(texto, newline=""), delimiter=delim)
    cabeceras = None
    filas, problemas = [], []
    while True:
        try:
            fila = next(lector)
        except StopIteration:
            break
        except csv.Error as e:
            problemas.append((lector.line_num, "fila ilegible (%s)" % e, ""))
            continue
        n = lector.line_num
        if not any(c.strip() for c in fila):
            continue
        if cabeceras is None:
            cabeceras = [_limpia_celda(c) for c in fila]
            continue
        crudo = delim.join(fila)[:200]
        if len(fila) > len(cabeceras):
            problemas.append((n, "tiene más columnas que la cabecera (%d y esperaba %d)" % (len(fila), len(cabeceras)), crudo))
            continue
        if len(fila) < len(cabeceras):
            problemas.append((n, "le faltan columnas (%d y esperaba %d)" % (len(fila), len(cabeceras)), crudo))
            continue
        filas.append((n, {cabeceras[i]: _limpia_celda(v) for i, v in enumerate(fila)}))
    return cabeceras or [], filas, problemas


def _parse_manual(texto):
    """'Cliente=nombre,Tlf=telefono_1' -> {'Cliente': 'nombre', ...}"""
    out = {}
    for par in re.split(r"\s*,\s*", texto or ""):
        if "=" in par:
            a, b = par.split("=", 1)
            if a.strip() and b.strip():
                out[a.strip()] = b.strip()
    return out


def _valores(fila, mapa):
    """{campo: valor} a partir de una fila y el mapa columna -> campo."""
    return {campo: fila.get(h, "") for h, campo in mapa.items() if fila.get(h, "") != ""}


def _telefono_con_prefijo(v):
    tel = v.get("telefono_1", "")
    pref = v.get("prefijo_tel", "")
    if tel and pref and not tel.strip().startswith("+") and re.fullmatch(r"\+\d{1,3}", pref.strip()):
        return pref.strip() + re.sub(r"\D", "", tel)
    return tel


def _a_crudo(v, fichero, n):
    """Valores ya emparejados -> registro crudo (contratos §3) o (None, motivo)."""
    nombre = v.get("nombre", "").strip()
    if not nombre:
        return None, "no tiene nombre"
    if len(nombre) > 200:
        return None, "el nombre es demasiado largo (más de 200 caracteres)"
    tel1 = _telefono_con_prefijo(v)
    web = v.get("web", "")
    email = v.get("email", "")
    if email and not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+", email):
        # como listmonk: el email se valida; uno malo no tira la fila, se descarta el dato y se avisa
        email_malo = email
        email = ""
    else:
        email_malo = ""
        email = email.lower()
    redes = {k: v[k] for k in ("instagram", "facebook", "linkedin", "tiktok") if v.get(k)}
    extra = {"fichero": fichero, "linea": n}
    if v.get("notas"):
        extra["notas"] = v["notas"]
    if v.get("atributos"):
        try:
            a = json.loads(v["atributos"])
            if isinstance(a, dict):
                extra["atributos"] = a
            else:
                extra["atributos_ignorados"] = "no es un objeto JSON"
        except ValueError:
            extra["atributos_ignorados"] = "JSON roto"
    if email_malo:
        extra["email_descartado"] = email_malo
    decisor = {}
    if v.get("decisor_nombre"):
        decisor = {"nombre": v["decisor_nombre"], "cargo": v.get("decisor_cargo", ""), "url": ""}
    clave_id = comun.norm_telefono(tel1)["e164"] if tel1 and comun.norm_telefono(tel1) else ""
    clave_id = clave_id or comun.norm_dominio(web) or comun.norm_nombre(nombre)[0]
    reg = {"nombre": nombre, "fuente": "manual", "id_fuente": comun.id_estable("importado", nombre, clave_id),
           "metodo": "manual", "licencia": "datos aportados por el usuario",
           "url_fuente": "", "extra": extra, "confianza_fuente": None, "es_persona_fisica": None}
    campos = {"razon_social": v.get("razon_social"), "nif": v.get("nif"), "direccion": v.get("direccion"),
              "cp": v.get("cp"), "municipio": v.get("municipio"), "provincia": v.get("provincia"),
              "pais": v.get("pais"), "telefono_1": tel1, "telefono_2": v.get("telefono_2"),
              "email": email, "web": web, "categoria": v.get("categoria")}
    for k, val in campos.items():
        if val:
            reg[k] = val
    for k in ("lat", "lon"):
        if v.get(k):
            try:
                reg[k] = float(v[k].replace(",", "."))
            except ValueError:
                extra[k + "_ignorada"] = v[k]
    if redes:
        reg["redes"] = redes
    if decisor:
        reg["decisor"] = decisor
    return comun.registro_crudo(**reg), ""


def _a_cliente(v):
    nombre = v.get("nombre", "").strip()
    tel = _telefono_con_prefijo(v)
    t = comun.norm_telefono(tel) if tel else None
    web = v.get("web", "")
    email = v.get("email", "").lower()
    dominio = comun.norm_dominio(web) or ""
    if not dominio and email and not comun.es_correo_gratuito(email):
        dominio = comun.norm_dominio(email) or ""
    if dominio and not _dominio_excluible(dominio):
        dominio = ""
    nif = comun.validar_cif(v.get("nif", "")) or v.get("nif", "")
    if not (nombre or t or dominio or nif):
        return None, "no tiene nombre, teléfono, web ni NIF"
    return {"nombre": nombre, "razon_social": v.get("razon_social", ""), "nif": nif,
            "telefono": t["e164"] if t else tel, "email": email, "web": web, "dominio": dominio,
            "direccion": v.get("direccion", ""), "cp": v.get("cp", ""), "municipio": v.get("municipio", ""),
            "provincia": v.get("provincia", ""), "categoria": v.get("categoria", ""),
            "fecha_cliente": v.get("fecha_cliente", ""), "importe": v.get("importe", ""),
            "notas": v.get("notas", ""), "importado": _hoy()}, ""


def _clave_cliente(c):
    return c.get("nif") or c.get("telefono") or c.get("dominio") or comun.norm_nombre(c.get("nombre", ""))[0]


def _a_exclusion(fila, mapa_excl, hoy):
    """Una fila del CSV de exclusión -> lista de entradas, o (None, motivo)."""
    entradas = []
    motivo_fila = fila.get(mapa_excl.get("motivo", ""), "") if mapa_excl.get("motivo") else ""
    fecha = fila.get(mapa_excl.get("fecha", ""), "") if mapa_excl.get("fecha") else ""
    fecha = (_fecha(fecha).isoformat() if _fecha(fecha) else hoy)
    avisos = []
    pares = []
    if mapa_excl.get("valor"):
        valor = fila.get(mapa_excl["valor"], "")
        tipo = comun.sin_tildes(fila.get(mapa_excl.get("tipo", ""), "")).lower().strip() if mapa_excl.get("tipo") else ""
        tipo = {"cif": "nif", "tel": "telefono", "web": "dominio"}.get(tipo, tipo)
        if tipo not in ("nif", "telefono", "dominio", "nombre", "email"):
            tipo = _inferir_tipo(valor)
        if valor:
            pares.append((tipo, valor))
    for campo, tipo in (("nif", "nif"), ("telefono_1", "telefono"), ("telefono_2", "telefono"),
                        ("web", "dominio"), ("email", "email"), ("nombre", "nombre")):
        col = mapa_excl.get(campo)
        if col and fila.get(col):
            pares.append((tipo, fila[col]))
    for tipo, valor in pares:
        if tipo == "email":
            if comun.es_correo_gratuito(valor):
                avisos.append("el correo «%s» es gratuito y no se puede apuntar como dominio" % valor)
                continue
            tipo, valor = "dominio", comun.norm_dominio(valor) or ""
        k = _clave_exclusion(tipo, valor)
        if not k:
            avisos.append("«%s» no es un %s válido" % (valor, tipo))
            continue
        if tipo == "dominio" and not _dominio_excluible(k):
            avisos.append("«%s» es una red social, directorio o correo gratuito: no se puede excluir un dominio así" % valor)
            continue
        entradas.append({"tipo": tipo, "valor": k, "motivo": motivo_fila or "importado de lista de exclusión", "fecha": fecha})
    if not entradas:
        return None, "; ".join(avisos) or "no hay ningún valor que apuntar"
    return entradas, "; ".join(avisos)


ALIAS_EXCLUSION = {
    "valor": ["valor", "dato", "value"], "tipo": ["tipo", "type", "clase"], "motivo": ["motivo", "razon", "reason", "causa"],
    "fecha": ["fecha", "date", "fecha baja"],
    "nif": _ALIAS_LEADS["nif"], "telefono_1": _ALIAS_LEADS["telefono_1"], "telefono_2": _ALIAS_LEADS["telefono_2"],
    "web": _ALIAS_LEADS["web"], "email": _ALIAS_LEADS["email"], "nombre": _ALIAS_LEADS["nombre"],
}


def importar_filas(cabeceras, filas, como, fichero, columnas_manual=None, umbral=UMBRAL_COLUMNA):
    """Convierte las filas leídas. Devuelve dict con: mapa, ignoradas, dudosas, validas (según `como`),
    rechazadas [(línea, motivo)]. No escribe nada."""
    if como == "leads":
        alias = _ALIAS_LEADS
    elif como == "clientes":
        alias = _ALIAS_CLIENTES
    else:
        alias = ALIAS_EXCLUSION
    mapa, ignoradas, dudosas = emparejar_columnas(cabeceras, alias, umbral, columnas_manual)
    res = {"mapa": mapa, "ignoradas": ignoradas, "dudosas": dudosas, "validas": [], "rechazadas": [], "avisos": []}
    campos = set(mapa.values())
    if como in ("leads", "clientes") and "nombre" not in campos and not (como == "clientes" and campos & {"telefono_1", "web", "nif"}):
        res["error"] = ("No encuentro una columna con el nombre del negocio. Columnas del fichero: %s. "
                        "Dime cuál es con --columnas \"TuColumna=nombre\"." % ", ".join(cabeceras))
        return res
    if como == "exclusion" and not (campos & {"valor", "nif", "telefono_1", "web", "email", "nombre"}):
        res["error"] = ("No encuentro qué apuntar en la lista de exclusión (necesito una columna «valor», o teléfono, "
                        "web, NIF o nombre). Columnas: %s." % ", ".join(cabeceras))
        return res
    hoy = _hoy()
    vistos = set()
    for n, fila in filas:
        v = _valores(fila, mapa)
        if como == "leads":
            reg, motivo = _a_crudo(v, fichero, n)
            if reg:
                res["validas"].append(reg)
                if reg["extra"].get("atributos_ignorados"):
                    res["avisos"].append((n, "los atributos se ignoran: %s" % reg["extra"]["atributos_ignorados"]))
                if reg["extra"].get("email_descartado"):
                    res["avisos"].append((n, "email no válido descartado: %s" % reg["extra"]["email_descartado"]))
                continue
        elif como == "clientes":
            reg, motivo = _a_cliente(v)
            if reg:
                k = _clave_cliente(reg)
                if k in vistos:
                    res["rechazadas"].append((n, "repetido dentro del fichero"))
                    continue
                vistos.add(k)
                res["validas"].append(reg)
                continue
        else:
            ents, motivo = _a_exclusion(fila, {c: h for h, c in mapa.items()}, hoy)
            if ents:
                res["validas"].extend(ents)
                if motivo:
                    res["avisos"].append((n, motivo))
                continue
        res["rechazadas"].append((n, motivo))
    return res


def cmd_importar(args):
    p = pathlib.Path(args.fichero).expanduser()
    if not p.exists():
        return _salida(args, {"ok": False, "error": "no existe"}, "No encuentro el fichero %s." % p) or 1
    try:
        cabeceras, filas, problemas = leer_csv_usuario(p)
    except OSError as e:
        return _salida(args, {"ok": False, "error": str(e)}, "No puedo leer %s: %s" % (p, e)) or 2
    if not cabeceras:
        return _salida(args, {"ok": False, "error": "vacío"}, "El fichero %s está vacío." % p.name) or 1
    como = args.como
    res = importar_filas(cabeceras, filas, como, p.name, _parse_manual(args.columnas), args.umbral)
    if res.get("error"):
        comun.anotar_intento("importar", p.name, "error", res["error"][:100])
        return _salida(args, {"ok": False, "error": res["error"], "mapa": res["mapa"]}, res["error"]) or 1
    rechazadas = [(n, m) for n, m, _ in problemas] + res["rechazadas"]
    textos = {n: t for n, _, t in problemas}
    sello = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    lineas = []
    # qué columna fue a qué campo
    lineas.append("%s: %d filas leídas, %d buenas, %d saltadas." % (p.name, len(filas) + len(problemas),
                                                                   len(res["validas"]), len(rechazadas)))
    lineas.append("Columnas reconocidas: " + (", ".join("«%s» → %s" % (h, c) for h, c in res["mapa"].items()) or "ninguna"))
    if res["ignoradas"]:
        lineas.append("Columnas que no uso: " + ", ".join("«%s»" % h for h in res["ignoradas"]))
    for d in res["dudosas"]:
        lineas.append("Dudo con «%s» (podría ser %s): no la adivino. Dímelo con --columnas \"%s=%s\"."
                      % (d["columna"], " o ".join(d["candidatos"]), d["columna"], d["candidatos"][0]))
    for n, m in res["avisos"][:8]:
        lineas.append("  línea %d: %s" % (n, m))
    salida_info = {}
    if not args.sin_guardar:
        if como == "leads" and res["validas"]:
            dest = comun.ruta("crudo", "manual-%s.jsonl" % sello)
            comun.escribir_jsonl(dest, res["validas"])
            salida_info["crudo"] = str(dest)
            lineas.append("Guardado %s (%d negocios). Siguiente paso: python3 scripts/cz.py fusionar" % (dest.name, len(res["validas"])))
            comun.anotar_intento("importar", p.name, "hit", "leads", len(res["validas"]))
        elif como == "clientes" and res["validas"]:
            existentes = _leer_csv_simple(comun.ruta("clientes.csv"))
            claves = {_clave_cliente(c) for c in existentes}
            nuevos = [c for c in res["validas"] if _clave_cliente(c) not in claves]
            comun.escribir_csv(comun.ruta("clientes.csv"), existentes + nuevos, COLUMNAS_CLIENTES)
            salida_info["clientes_nuevos"] = len(nuevos)
            lineas.append("leads/clientes.csv: %d clientes nuevos (ya había %d). Úsalo con: cz parecidos --clientes %s"
                          % (len(nuevos), len(existentes), comun.ruta("clientes.csv")))
            marcados = _marcar_clientes(res["validas"])
            salida_info["fichas_marcadas"] = marcados
            if marcados:
                lineas.append("%d de tus fichas ya son clientes tuyos: quedan con relacion_previa (ya no son prospección "
                              "en frío)." % marcados)
            comun.anotar_intento("importar", p.name, "hit", "clientes", len(nuevos))
        elif como == "exclusion" and res["validas"]:
            n_nuevas = _anadir_exclusiones(res["validas"])
            fichas = comun.cargar_fichas()
            filas_pl = _leer_pipeline()
            ids = set()
            for e in res["validas"]:
                ids |= set(fichas_que_casan(fichas, e["tipo"], e["valor"]))
            nf, nfilas = _marcar_no_contactar(ids, "importado de lista de exclusión", _hoy(), fichas, filas_pl) if ids else (0, 0)
            if ids:
                comun.guardar_fichas(fichas)
                _guardar_pipeline(filas_pl)
            salida_info["exclusion_nuevas"] = n_nuevas
            lineas.append("exclusion.csv: %d entradas nuevas (%d repetidas). %d negocios de tus fichas pasan a NO_CONTACTAR."
                          % (n_nuevas, len(res["validas"]) - n_nuevas, nfilas))
            comun.anotar_intento("importar", p.name, "hit", "exclusion", n_nuevas)
        if rechazadas:
            err = comun.ruta("salida", "importar-errores-%s.csv" % sello)
            comun.escribir_csv(err, [{"linea": n, "motivo": m, "contenido": textos.get(n, json.dumps(
                dict(filas_dict(filas).get(n, {})), ensure_ascii=False)[:200])} for n, m in sorted(rechazadas)],
                ["linea", "motivo", "contenido"])
            salida_info["errores"] = str(err)
            lineas.append("Las filas saltadas están en %s con su motivo." % err)
            comun.anotar_intento("importar", p.name, "error", "%d filas saltadas" % len(rechazadas), len(rechazadas))
        if not res["validas"]:
            lineas.append("No he guardado nada: ninguna fila sirvió.")
    else:
        lineas.append("(--sin-guardar: no he escrito nada.)")
        for n, m in sorted(rechazadas)[:10]:
            lineas.append("  línea %d saltada: %s" % (n, m))
    _salida(args, {"ok": bool(res["validas"]), "leidas": len(filas) + len(problemas), "buenas": len(res["validas"]),
                   "saltadas": [{"linea": n, "motivo": m} for n, m in sorted(rechazadas)], "mapa": res["mapa"],
                   "ignoradas": res["ignoradas"], "dudosas": res["dudosas"], **salida_info}, "\n".join(lineas))
    return 0 if res["validas"] else 2


def filas_dict(filas):
    return {n: f for n, f in filas}


def _marcar_clientes(clientes):
    """Marca relacion_previa en las fichas que ya son clientes (por NIF, teléfono o dominio; nunca solo por nombre)."""
    fichas = comun.cargar_fichas()
    if not fichas:
        return 0
    filas_pl = _leer_pipeline()
    idx_pl = _indice_por_id(filas_pl)
    n = 0
    for c in clientes:
        ids = set()
        if c.get("nif"):
            ids |= set(fichas_que_casan(fichas, "nif", comun.validar_cif(c["nif"]) or c["nif"], con_nombre=False))
        if c.get("telefono") and comun.norm_telefono(c["telefono"]):
            ids |= set(fichas_que_casan(fichas, "telefono", comun.norm_telefono(c["telefono"])["e164"]))
        if c.get("dominio"):
            ids |= set(fichas_que_casan(fichas, "dominio", c["dominio"]))
        for f in fichas:
            if f.get("id") in ids and not _verdad(f.get("relacion_previa")):
                f["relacion_previa"] = True
                f["cliente"] = True
                n += 1
            if f.get("id") in ids and f["id"] in idx_pl:
                idx_pl[f["id"]]["relacion_previa"] = "si"
    if n:
        comun.guardar_fichas(fichas)
    if idx_pl and n:
        _guardar_pipeline(filas_pl)
    return n


# ---------------------------------------------------------------------------
# exportar
# ---------------------------------------------------------------------------

COLUMNAS_CSV = ["id", "nombre", "categoria", "direccion", "cp", "municipio", "provincia", "pais", "telefono",
                "telefono_tipo", "email", "email_estado", "web", "dominio", "whatsapp", "instagram", "facebook",
                "linkedin", "cif", "razon_social", "decisor_nombre", "decisor_cargo", "distancia_km", "min_andando",
                "puntuacion", "razones", "canal", "canal_motivo", "estado", "toques", "proxima_accion", "fecha_proxima",
                "ultimo_contacto", "avisos_legales", "fuentes", "fecha_actualizacion"]


def _email_de(f):
    return (f.get("email") or next(iter(f.get("emails") or []), "") or "").strip().lower()


def seleccionar_exportables(fichas, filas_pl, ex, solo_con_email=False, min_puntos=None, solo_pipeline=False):
    """Fichas que pueden salir. Devuelve (lista, excluidas): jamás sale quien está en no_contactar, en
    NO_CONTACTAR del pipeline o en exclusion.csv."""
    idx = _indice_por_id(filas_pl)
    out, excluidas = [], 0
    for f in fichas:
        fila = idx.get(f.get("id"))
        if f.get("no_contactar") or _ficha_excluida(f, ex) or (fila and fila.get("estado") == "NO_CONTACTAR"):
            excluidas += 1
            continue
        if solo_pipeline and not fila:
            continue
        con = f.get("conocido") if isinstance(f.get("conocido"), dict) else None
        if con and not con.get("concretado"):          # «por concretar (vía …)»: aún no es un negocio, y lleva un nombre de persona
            continue
        if solo_con_email and not _email_de(f):
            continue
        if min_puntos is not None and (f.get("puntuacion") is None or float(f["puntuacion"]) < min_puntos):
            continue
        out.append(f)
    return out, excluidas


def _fila_csv(f, fila):
    redes = f.get("redes") or {}
    dec = f.get("decisor") or {}
    fila = fila or {}
    # Lista de cercanía: lo que sale de aquí va a otra herramienta, así que no lleva el nombre de tus conocidos.
    con = f.get("conocido") if isinstance(f.get("conocido"), dict) else None
    razones = [r for r in f.get("razones") or [] if not (con and str(r).startswith("Está en tu lista de cercanía"))]
    proxima = fila.get("proxima_accion")
    if con and con.get("contacto") and str(con["contacto"]) in str(proxima or ""):
        proxima = "Entrar por tu contacto de la lista de cercanía"
    return {
        "id": f.get("id"), "nombre": f.get("nombre"), "categoria": f.get("categoria"), "direccion": f.get("direccion"),
        "cp": f.get("cp"), "municipio": f.get("municipio"), "provincia": f.get("provincia"), "pais": f.get("pais"),
        "telefono": f.get("telefono"), "telefono_tipo": f.get("telefono_tipo"), "email": _email_de(f),
        "email_estado": f.get("email_estado"), "web": f.get("web"), "dominio": f.get("dominio"),
        "whatsapp": f.get("whatsapp"), "instagram": redes.get("instagram"), "facebook": redes.get("facebook"),
        "linkedin": redes.get("linkedin"), "cif": f.get("cif"), "razon_social": f.get("razon_social"),
        "decisor_nombre": dec.get("nombre"), "decisor_cargo": dec.get("cargo"), "distancia_km": f.get("distancia_km"),
        "min_andando": f.get("min_andando"), "puntuacion": f.get("puntuacion"),
        "razones": " | ".join(str(r) for r in razones), "canal": fila.get("canal") or f.get("canal"),
        "canal_motivo": f.get("canal_motivo"), "estado": fila.get("estado"), "toques": fila.get("toques"),
        "proxima_accion": proxima, "fecha_proxima": fila.get("fecha_proxima"),
        "ultimo_contacto": fila.get("ultimo_contacto"),
        "avisos_legales": " | ".join(str(a) for a in f.get("avisos_legales") or []),
        "fuentes": ", ".join(str(x) for x in f.get("fuentes") or []), "fecha_actualizacion": f.get("fecha_actualizacion")}


def _uuid(tipo, id_):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "cazaleads:%s:%s" % (tipo, id_)))


def _partir_nombre(nombre):
    p = str(nombre or "").split()
    return (p[0], " ".join(p[1:])) if p else ("", "")


def _tel_partes(e164):
    """(número sin prefijo, país, prefijo) para el formato de Twenty. Vacíos si no se sabe."""
    if not e164 or not str(e164).startswith("+"):
        return (re.sub(r"\D", "", str(e164 or "")), "", "")
    for pref in sorted(PREFIJO_PAIS, key=len, reverse=True):
        if e164.startswith(pref):
            return e164[len(pref):], PREFIJO_PAIS[pref], pref
    return e164[1:], "", ""


def formato_twenty(fichas, idx_pl):
    """Tres tablas con las cabeceras exactas del importador de Twenty (repo-twenty.md §7), padres primero.
    Los id son UUID estables (uuid5 sobre nuestro id): reimportar actualiza en vez de duplicar y las
    relaciones van por companyId, que funciona también para negocios sin web."""
    empresas, personas, oportunidades = [], [], []
    dominios, emails = set(), set()
    n_dom_repetido = n_email_repetido = n_placeholder = 0
    for f in fichas:
        cid = _uuid("empresa", f["id"])
        dom = f.get("dominio") or ""
        if dom and not _dominio_excluible(dom):
            dom = ""
        if dom in dominios:
            n_dom_repetido += 1
            dom = ""
        if dom:
            dominios.add(dom)
        pais = f.get("pais") or ""
        empresas.append({"id": cid, "name": f.get("nombre"),
                         "Domain / Domain URL": "https://" + dom if dom else "", "Domain / Domain Label": dom,
                         "Address / Address 1": f.get("direccion"), "Address / City": f.get("municipio"),
                         "Address / State": f.get("provincia"), "Address / Country": NOMBRE_PAIS.get(pais, pais),
                         "Address / Post Code": f.get("cp")})
        email = _email_de(f)
        tel = f.get("telefono") or ""
        dec = f.get("decisor") or {}
        pid = ""
        if email or tel or dec.get("nombre"):
            pid = _uuid("persona", f["id"])
            nom, ape = _partir_nombre(dec.get("nombre"))
            if not nom:
                nom, ape = "Contacto", f.get("nombre") or ""
                n_placeholder += 1
            if email and email in emails:
                n_email_repetido += 1
                email_fila = ""
            else:
                email_fila = email
                if email:
                    emails.add(email)
            adicionales = [e.lower() for e in (f.get("emails") or []) if e.lower() != email]
            num, cc, pref = _tel_partes(tel)
            personas.append({"id": pid, "firstName": nom, "lastName": ape, "email": email_fila,
                             "Emails / Additional Emails": json.dumps(adicionales, ensure_ascii=False) if adicionales else "",
                             "jobTitle": dec.get("cargo"), "companyId": cid,
                             "Phones / Primary Phone Number": num, "Phones / Primary Phone Country Code": cc,
                             "Phones / Primary Phone Calling Code": pref})
        fila = idx_pl.get(f["id"])
        if fila and fila.get("estado") in ETAPA_TWENTY:
            oportunidades.append({"id": _uuid("oportunidad", f["id"]), "name": f.get("nombre"),
                                  "stage": ETAPA_TWENTY[fila["estado"]], "companyId": cid, "pointOfContactId": pid})
    cols_emp = ["id", "name", "Domain / Domain URL", "Domain / Domain Label", "Address / Address 1", "Address / City",
                "Address / State", "Address / Country", "Address / Post Code"]
    cols_per = ["id", "firstName", "lastName", "email", "Emails / Additional Emails", "jobTitle", "companyId",
                "Phones / Primary Phone Number", "Phones / Primary Phone Country Code", "Phones / Primary Phone Calling Code"]
    cols_opo = ["id", "name", "stage", "companyId", "pointOfContactId"]
    return ({"empresas": (cols_emp, empresas), "personas": (cols_per, personas), "oportunidades": (cols_opo, oportunidades)},
            {"dominio_repetido": n_dom_repetido, "email_repetido": n_email_repetido, "contacto_generico": n_placeholder})


_EMAIL_RE = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")
_EMAIL_NO = ("sintaxis-invalida", "desechable", "sin-MX")


def formato_listmonk(fichas, idx_pl, solo_con_base_legal=False):
    """CSV email,name,attributes (repo-listmonk §3 y §4.2: email en minúsculas, dirección desnuda, atributos
    en JSON). Una fila por negocio con su email principal. Devuelve (filas, estadísticas)."""
    filas, descartes, con_base, sin_base = [], {}, 0, 0
    vistos = set()
    for f in fichas:
        email = _email_de(f)
        if not email:
            continue
        if not _EMAIL_RE.match(email) or len(email) > 1000:
            descartes["email con formato raro"] = descartes.get("email con formato raro", 0) + 1
            continue
        if f.get("email_estado") in _EMAIL_NO:
            descartes["email %s" % f["email_estado"]] = descartes.get("email %s" % f["email_estado"], 0) + 1
            continue
        if email in vistos:
            descartes["email repetido"] = descartes.get("email repetido", 0) + 1
            continue
        fila = idx_pl.get(f["id"]) or {}
        base = "ninguna (frío)"
        if _base_legal("email", fila, f):
            base = "consentimiento o relación previa apuntados"
        if base.startswith("ninguna"):
            sin_base += 1
            if solo_con_base_legal:
                descartes["sin base legal"] = descartes.get("sin base legal", 0) + 1
                continue
        else:
            con_base += 1
        vistos.add(email)
        attr = {k: v for k, v in {
            "id": f.get("id"), "ciudad": f.get("municipio"), "provincia": f.get("provincia"),
            "categoria": f.get("categoria"), "web": f.get("web"), "telefono": f.get("telefono"),
            "puntuacion": f.get("puntuacion"), "canal": fila.get("canal") or f.get("canal"),
            "estado_pipeline": fila.get("estado"), "email_estado": f.get("email_estado"),
            "email_generico": comun.es_email_generico(email), "base_legal": base,
            "fuentes": f.get("fuentes")}.items() if v not in (None, "", [])}
        filas.append({"email": email, "name": f.get("nombre"), "attributes": json.dumps(attr, ensure_ascii=False)})
    return filas, {"con_base_legal": con_base, "sin_base_legal": sin_base, "descartes": descartes}


def formato_hubspot(fichas, idx_pl):
    """Empresas y contactos con las cabeceras habituales del importador de HubSpot (sin comprobar contra el
    importador real). Un contacto solo si hay email o nombre de decisor; no se inventan nombres."""
    empresas, contactos = [], []
    for f in fichas:
        pais = f.get("pais") or ""
        empresas.append({"Company name": f.get("nombre"), "Company Domain Name": f.get("dominio"),
                         "Phone Number": f.get("telefono"), "Street Address": f.get("direccion"),
                         "City": f.get("municipio"), "State/Region": f.get("provincia"),
                         "Postal Code": f.get("cp"), "Country/Region": NOMBRE_PAIS.get(pais, pais)})
        email = _email_de(f)
        dec = f.get("decisor") or {}
        if email or dec.get("nombre"):
            nom, ape = _partir_nombre(dec.get("nombre"))
            contactos.append({"First Name": nom, "Last Name": ape, "Email": email, "Phone Number": f.get("telefono"),
                              "Job Title": dec.get("cargo"), "Company Name": f.get("nombre"),
                              "Website URL": f.get("web")})
    cols_emp = ["Company name", "Company Domain Name", "Phone Number", "Street Address", "City", "State/Region",
                "Postal Code", "Country/Region"]
    cols_con = ["First Name", "Last Name", "Email", "Phone Number", "Job Title", "Company Name", "Website URL"]
    return {"empresas": (cols_emp, empresas), "contactos": (cols_con, contactos)}


def cmd_exportar(args):
    fichas = comun.cargar_fichas()
    if not fichas:
        return _salida(args, {"ok": False, "error": "no hay fichas"},
                       "No hay fichas en leads/fichas.jsonl. Primero «cz buscar» y «cz fusionar».") or 2
    filas_pl = _leer_pipeline()
    idx_pl = _indice_por_id(filas_pl)
    ex = _indice_exclusion(_leer_exclusion())
    sel, excluidas = seleccionar_exportables(fichas, filas_pl, ex, args.solo_con_email, args.min_puntos, args.solo_pipeline)
    fmt = args.formato
    fecha = _hoy().replace("-", "")
    ficheros = []
    lineas = []
    avisos = []
    extra = {}
    if not sel:
        msg = "No queda ninguna ficha para exportar (%d fuera por no contactar o lista de exclusión)." % excluidas
        return _salida(args, {"ok": False, "error": msg}, msg) or 2

    def escribir(nombre, columnas, filas):
        dest = comun.ruta("salida", nombre)
        comun.escribir_csv(dest, filas, columnas)
        ficheros.append({"fichero": str(dest), "filas": len(filas)})
        lineas.append("  %s (%d filas)" % (dest, len(filas)))

    if fmt == "csv":
        escribir("export-csv-%s.csv" % fecha, COLUMNAS_CSV, [_fila_csv(f, idx_pl.get(f["id"])) for f in sel])
    elif fmt == "twenty":
        tablas, st = formato_twenty(sel, idx_pl)
        for nombre in ("empresas", "personas", "oportunidades"):
            cols, filas = tablas[nombre]
            if filas:
                escribir("export-twenty-%s-%s.csv" % (nombre, fecha), cols, filas)
        avisos.append("Importa en este orden: empresas, personas, oportunidades (los padres primero). Las personas y "
                      "oportunidades se enlazan por companyId; los id son estables, así que reimportar actualiza.")
        if st["contacto_generico"]:
            avisos.append("%d personas llevan «Contacto» como nombre y el negocio como apellido: Twenty guarda los "
                          "teléfonos solo en personas y no tengo el nombre de nadie. Cámbialo si luego lo sabes." % st["contacto_generico"])
        if st["dominio_repetido"]:
            avisos.append("%d negocios comparten dominio con otro (cadenas): a esos les dejo la web vacía para que Twenty "
                          "no los fusione en uno solo." % st["dominio_repetido"])
        if st["email_repetido"]:
            avisos.append("%d emails repetidos: Twenty solo admite uno por persona, el resto quedan sin email." % st["email_repetido"])
        extra = st
    elif fmt == "listmonk":
        filas, st = formato_listmonk(sel, idx_pl, args.solo_con_base_legal)
        extra = st
        if not filas:
            msg = "Ninguna ficha tiene un email utilizable (listmonk solo entiende emails).\n" + AVISO_EMAIL_FRIO
            return _salida(args, {"ok": False, "error": msg}, msg) or 2
        escribir("export-listmonk-%s.csv" % fecha, ["email", "name", "attributes"], filas)
        avisos.append(AVISO_EMAIL_FRIO)
        avisos.append("De los %d correos, %d tienen base legal apuntada y %d no (van marcados en el atributo base_legal)."
                      % (len(filas), st["con_base_legal"] if not args.solo_con_base_legal else len(filas),
                         st["sin_base_legal"] if not args.solo_con_base_legal else 0))
        for m, n in st["descartes"].items():
            avisos.append("%d fuera: %s." % (n, m))
        avisos.append("Listmonk solo guarda negocios con email: el resto de tus fichas no salen en este fichero.")
    elif fmt == "hubspot":
        tablas = formato_hubspot(sel, idx_pl)
        for nombre, (cols, filas) in tablas.items():
            if filas:
                escribir("export-hubspot-%s-%s.csv" % (nombre, fecha), cols, filas)
        avisos.append("Importa primero empresas y después contactos. Las cabeceras son las habituales de HubSpot; "
                      "si tu cuenta usa otras, mapéalas en su asistente de importación.")
    cab = "Exportado «%s»: %d fichas" % (fmt, len(sel))
    if excluidas:
        cab += " (dejo fuera %d por no contactar o lista de exclusión)" % excluidas
    texto = cab + ". Ficheros:\n" + "\n".join(lineas) + ("\n" + "\n".join(avisos) if avisos else "")
    comun.anotar_intento("exportar", fmt, "hit", "", len(sel))
    _salida(args, {"ok": True, "formato": fmt, "fichas": len(sel), "excluidas": excluidas, "ficheros": ficheros,
                   "avisos": avisos, **{k: v for k, v in extra.items()}}, texto)
    return 0


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _json(p):
    if "--json" not in p._option_string_actions:
        # SUPPRESS: así el --json del nivel de arriba (que añade cz) no lo pisa el de abajo
        p.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                       help="salida en JSON (un único objeto por stdout)")


def registrar(sub):
    raw = argparse.RawDescriptionHelpFormatter
    p = sub.add_parser("pipeline", help="seguimiento: alta, estado, hoy, nota, baja",
                       description="Seguimiento de contactos en leads/pipeline.csv y lista de exclusión.\n"
                                   "Estados: " + ", ".join(ESTADOS) + ". Tres toques por ronda (uno al día, cambiando de canal); sin respuesta, EN_PAUSA y otra ronda a los 90 días.",
                       formatter_class=raw)
    _json(p)
    ps = p.add_subparsers(dest="accion", metavar="alta|estado|hoy|nota|baja")
    ps.required = True

    a = ps.add_parser("alta", help="mete las fichas puntuadas con su canal y primera acción")
    a.add_argument("--min-puntos", type=float, default=0, help="puntuación mínima (por defecto 0)")
    a.add_argument("--top", type=int, default=0, help="solo las N mejores")
    a.add_argument("--por-dia", type=int, default=10, help="primeras acciones por día laborable (10)")
    a.add_argument("--desde", help="primer día, AAAA-MM-DD (por defecto hoy)")
    a.add_argument("--id", help="solo esta ficha (aunque no esté puntuada)")
    a.add_argument("--incluir-sin-puntuar", action="store_true", help="admite fichas sin puntuación (si ya tienen canal)")
    _json(a)
    a.set_defaults(func=cmd_alta)

    e = ps.add_parser("estado", help="cambia el estado, suma el toque y propone lo siguiente")
    e.add_argument("id")
    e.add_argument("estado", help="/".join(ESTADOS))
    e.add_argument("--nota", help="qué pasó")
    e.add_argument("--resultado", help="sin_respuesta, negativa, interesado... (una negativa cierra en PERDIDO)")
    e.add_argument("--canal", help="canal que acabas de usar (por defecto el del pipeline)")
    e.add_argument("--accion", help="otra próxima acción distinta de la propuesta")
    e.add_argument("--fecha", "--hasta", dest="fecha",
                   help="otra fecha para la próxima acción, AAAA-MM-DD; con EN_PAUSA («ahora no»), hasta cuándo se pausa "
                        "(por defecto 90 días)")
    e.add_argument("--sin-toque", action="store_true", help="no sumar toque")
    _json(e)
    e.set_defaults(func=cmd_estado)

    h = ps.add_parser("hoy", help="lo que toca hoy y lo atrasado, por canal")
    h.add_argument("--fecha", help="mirar como si fuera otro día, AAAA-MM-DD")
    _json(h)
    h.set_defaults(func=cmd_hoy)

    n = ps.add_parser("nota", help="añade una nota con fecha")
    n.add_argument("id")
    n.add_argument("texto", nargs="+")
    _json(n)
    n.set_defaults(func=cmd_nota)

    b = ps.add_parser("baja", help="no contactar nunca más: por ID, teléfono o dominio")
    b.add_argument("objetivo", help="ID (cz_...), teléfono, dominio o NIF")
    b.add_argument("--motivo", help="por qué (por defecto: a petición del interesado)")
    _json(b)
    b.set_defaults(func=cmd_baja)

    i = sub.add_parser("importar", help="importa un CSV tuyo (leads, clientes o exclusión)",
                       description="Trae un CSV tuyo. Las columnas se reconocen por parecido con difflib; una fila mala "
                                   "se salta y queda registrada en leads/salida/importar-errores-*.csv.",
                       formatter_class=raw)
    i.add_argument("fichero")
    i.add_argument("--como", choices=["leads", "clientes", "exclusion"], default="leads")
    i.add_argument("--columnas", help="emparejado a mano: \"Mi columna=nombre,Tlf=telefono_1\"")
    i.add_argument("--umbral", type=float, default=UMBRAL_COLUMNA, help="parecido mínimo de columnas, 0-1 (%.2f)" % UMBRAL_COLUMNA)
    i.add_argument("--sin-guardar", action="store_true", help="solo cuenta y enseña el emparejado, no escribe")
    _json(i)
    i.set_defaults(func=cmd_importar)

    x = sub.add_parser("exportar", help="CSV listo para importar en otra herramienta",
                       description="Escribe en leads/salida/. Nunca incluye a quien está en NO_CONTACTAR ni en la lista de exclusión.",
                       formatter_class=raw)
    x.add_argument("--formato", choices=["csv", "twenty", "listmonk", "hubspot"], default="csv")
    x.add_argument("--solo-con-email", action="store_true", help="solo negocios con email")
    x.add_argument("--min-puntos", type=float, default=None, help="puntuación mínima")
    x.add_argument("--solo-pipeline", action="store_true", help="solo los que ya están en el pipeline")
    x.add_argument("--solo-con-base-legal", action="store_true",
                   help="listmonk: solo correos con consentimiento o relación previa apuntados")
    _json(x)
    x.set_defaults(func=cmd_exportar)
    return p


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Uso incorrecto: %s\n" % message)
        self.print_usage(sys.stderr)
        raise SystemExit(1)


def main(argv=None):
    parser = _Parser(prog="pipeline.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="orden", metavar="pipeline|importar|exportar")
    sub.required = True
    registrar(sub)
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
