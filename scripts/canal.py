#!/usr/bin/env python3
"""cazaleads · canal.py: decide el canal de primer contacto de cada ficha y deja los avisos legales.

Qué hace
    Para cada ficha de leads/fichas.jsonl escribe:
      canal                 uno de visita | llamada | carta | dm ("" si no se debe contactar)
                            (email y whatsapp solo pueden ser canal si hay consentimiento o relación
                            previa apuntados; en frío NUNCA, ver decisión 1 del contrato)
      canal_motivo          una frase en llano que explica la elección
      canales_alternativos  lista de {canal, nivel, aviso, motivo_legal, borrador} en orden de
                            preferencia. email y whatsapp en frío van aquí con el aviso
                            «bajo tu responsabilidad» y su motivo legal
      avisos_legales        frases listas para enseñar: Lista Robinson, identificarse, prefijo 400,
                            deber de informar del art. 14 RGPD con su FECHA LÍMITE
      franja_recomendada    (campo extra, el contrato lo permite: se conservan los desconocidos)
                            mejor franja según el tipo de negocio, con su horario si lo hay
    No envía nada, no llama a nadie, no usa la red.

    Cómo decide (todo son DATOS al principio del fichero, editables sin tocar el código):
      1. no_contactar (ficha, lista de exclusión o estado NO_CONTACTAR/PERDIDO del pipeline) o
         3 toques ya hechos en la ronda, o EN_PAUSA con la fecha sin vencer -> sin canal. Fin.
      2. Perfil de la ficha según distancia a pie (min_andando), nº de leads a <= 2 km, y si el
         negocio es «de calle» (PERFILES): decide el ORDEN de canales. Por defecto
         visita -> llamada -> carta -> dm -> email -> whatsapp (decisión 7).
      3. Disponibilidad real (DISPONIBILIDAD): visita si el usuario se desplaza y hay ruta;
         llamada si hay teléfono que no sea 90x/80x/400 ni esté en Robinson sin consentimiento;
         carta si hay dirección; dm si hay Instagram/LinkedIn/Facebook; email si hay un email
         usable; whatsapp SOLO si el negocio lo publica. Y solo canales que acepta el usuario
         (negocio.md -> canales).
      4. Nivel legal por país y tipo de persona (REGLAS_PAIS): si / cond / duda / no. El primer
         canal del orden que esté disponible y sea «si» o «cond» es el recomendado; el resto
         pasan a alternativos con su aviso. Con consentimiento o relación previa apuntados en el
         pipeline (o en la ficha), email y whatsapp suben a «cond» (BASE_LEGAL).
      5. es_persona_fisica null o true = autónomo (decisión 3): más protección.

Uso
    python3 scripts/cz.py canal                  # todas las fichas; guarda fichas.jsonl
    python3 scripts/cz.py canal --id cz_ab12cd34ef --sin-guardar --json
    python3 scripts/cz.py canal --reglas         # imprime las tablas de reglas (con fecha de revisión)
    python3 scripts/canal.py --help              # también suelto
    En código: canal.decidir(ficha, ctx) -> dict ; canal.canal_fichas(fichas) -> resumen

    Lee: fichas.jsonl, negocio.md, pipeline.csv (columnas opcionales: id, estado, toques,
    relacion_previa, consentimiento, escribio_antes) y exclusion.csv. Pide haber pasado antes por
    «cz geo» (distancia) para poder recomendar visita.

Códigos de salida: 0 hubo fichas decididas, 2 no hay fichas, 1 uso incorrecto.

De qué ficha sale cada idea (docs/investigacion/)
    00-mapa.md §5: modelo de decisión (reglas en orden, umbrales de 20 y 90 min, n_cerca >= 3, tabla
        legal de primer contacto en frío); §6: reglas legales por defecto (lista de exclusión antes
        de proponer, email y WhatsApp nunca recomendados en frío, ante la duda autónomo, prefijo 400,
        WhatsApp solo si está declarado, fuera de España avisar y no asumir).
    fuentes-geo-rutas-y-canal.md §4 (variables, reglas, desempate) y §3.1 (franja por tipo de
        negocio, ventana fiscal de los despachos). Los pesos de desempate (40/20/20/10/-10) NO se
        usan: la ficha los marca «a calibrar»; el orden fijo del contrato basta.
    fuentes-legal-por-canal.md §4 (marco por canal), §6 (art. 14 RGPD: un mes desde obtener el dato
        o primera comunicación; art. 21 RGPD y 23 LOPDGDD: oposición y exclusión), §7 (fuera de
        España), §8 (tabla canal -> sí / condiciones / no), §9 (textos en llano).
    docs/contratos.md §8 decisiones 1, 3 y 7.

Esto no es asesoría legal: las reglas son una guía práctica con fecha de revisión; revísalas cada
seis meses (la ficha legal avisa de que caducan).
"""
import argparse
import datetime
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comun  # noqa: E402

# ===========================================================================
# DATOS EDITABLES (las reglas viven aquí, no enterradas en ifs)
# ===========================================================================

FECHA_REVISION_REGLAS = "2026-11-22"   # última vez que se contrastaron con las fichas legales
REVISAR_CADA_DIAS = 180

CANALES = ("visita", "llamada", "carta", "dm", "email", "whatsapp")

# Umbrales (00-mapa §5; «sin calibrar»). max_min_andando del negocio.md manda sobre visita_min.
UMBRALES = {
    "visita_min": 20,        # a pie, hasta aquí se puede ir andando
    "llamada_hasta": 90,     # más allá, llamada; sin ruta posible, llamada
    "n_cerca_paquete": 3,    # vecinos a <= radio para que merezca un paquete de ruta
    "radio_cerca_km": 2.0,
    "toques_maximos": 3,     # por ronda; decisión 8
    "min_por_km": 12,        # 5 km/h, solo si la ficha trae km y no minutos
    "dias_caducada": 180,    # decisión 9
}

# Estados de la ficha que impiden recomendar visita (decisión 9: > 180 días no entra en ruta)
ESTADOS_SIN_VISITA = ("caducada", "posible_cierre")

# Estados del pipeline (decisión 8)
ESTADOS_NO_CONTACTAR = ("NO_CONTACTAR", "PERDIDO")
ESTADOS_RELACION_PREVIA = ("GANADO",)   # ya es cliente: art. 21.2 LSSI

# Un correo/WhatsApp solo se puede recomendar con alguna de estas bases (00-mapa §5 regla 7,
# legal §4.1 y §4.3). WhatsApp exige más: la relación contractual sola no es opt-in.
BASE_LEGAL = {
    "email": ("consentimiento", "relacion_previa", "escribio_antes"),
    "whatsapp": ("consentimiento", "escribio_antes"),
}
# Con base legal, email y whatsapp se colocan justo antes de esta llamada en el orden del perfil.
BASE_LEGAL_MOVER = {"canales": ["email", "whatsapp"], "antes_de": "llamada"}

EMAIL_NO_USABLE = ("desechable", "sin-MX", "sintaxis-invalida")
REDES_DM = ("instagram", "linkedin", "facebook")      # DM manual, uno a uno (legal §4.6)
TELEFONO_TIPOS_NO_LLAMABLES = ("especial",)           # 90x, 80x...: no son un negocio atendiendo
PREFIJOS_NO_LLAMABLES = ("+34400",)                   # el 400 es solo saliente; llamarle está prohibido

# Tipo de negocio por palabras de la categoría (o del nombre si la categoría no casa).
#   de_calle:  atiende a pie de calle (paquete de ruta, visita)
#   visita:    False si no tiene local al que ir (tienda online, oficio a domicilio)
#   franja:    texto en llano (fuentes-geo §3.1, «práctica citada», casi todo sin comprobar)
#   fiscal:    ventana de cierre trimestral que conviene evitar (despachos)
TIPOS = [
    {"id": "hosteleria", "de_calle": True, "visita": True,
     "palabras": ["restaurante", "restaurant", "bar", "cafeteria", "cafe", "pub", "taberna", "cerveceria",
                  "bodega", "pizzeria", "hamburgueseria", "fast_food", "food", "catering", "bistro", "tapas"],
     "franja": "visita entre las 11:00 y las 12:30, o 16:00-17:30 si cierran entre servicios; evita 13:30-16:00 y 20:30-23:00 (inferencia, sin comprobar)"},
    {"id": "clinica", "de_calle": True, "visita": True,
     "palabras": ["dentista", "dental", "clinica", "fisioterap", "veterinari", "medico", "psicolog", "podolog",
                  "dentist", "clinic", "doctor", "physio", "nutricion", "osteopat", "logopeda"],
     "franja": "evita 9:00-12:00 y el lunes por la mañana (recepción saturada); mejor 12:00-13:00 y 16:00-17:00 (blogs de ventas, débil)"},
    {"id": "despacho", "de_calle": False, "visita": True,
     "palabras": ["abogad", "lawyer", "gestoria", "asesoria", "asesor", "consultor", "notaria", "arquitect",
                  "contable", "accountant", "advisor", "despacho", "ingenier"],
     "franja": "martes o miércoles de 11:00 a 13:00; evita los cierres trimestrales (días 1-20 de abril, julio, octubre y enero)",
     "fiscal": {"meses": [1, 4, 7, 10], "dias": [1, 20],
                "aviso": "estás en cierre trimestral de impuestos: mejor espera al día 21"}},
    # oficio va antes que taller: «reparación de calderas» es un oficio a domicilio, no un taller con local.
    {"id": "oficio", "de_calle": False, "visita": False,
     "palabras": ["fontaner", "electricista", "pintor", "reformas", "construccion", "instalador", "albanil",
                  "plumber", "plumbing", "electrician", "contractor", "limpieza", "mudanza", "jardiner",
                  "climatiz", "calefacc", "aire acondicionado", "hvac", "caldera", "frigorist", "desatasc",
                  "cerrajer", "locksmith", "antenista"],
     "franja": "llama a primera hora (8:00-9:30) o al final del día; suelen estar en obra"},
    {"id": "taller", "de_calle": True, "visita": True,
     "palabras": ["taller", "car_repair", "mecanic", "carroceria", "neumatic", "carpinteria", "auto_body", "body_shop",
                  "automotive", "chapa y pintura",
                  "garage", "repair", "reparacion", "lavadero", "autolavado"],
     "franja": "primera hora (8:00-9:30) o a la tarde-cierre (sin datos, sin comprobar)"},
    {"id": "online", "de_calle": False, "visita": False,
     "palabras": ["online", "ecommerce", "e-commerce", "tienda virtual", "marketplace"],
     "franja": "sin local al que ir: escribe o llama en horario de oficina"},
    {"id": "comercio", "de_calle": True, "visita": True,
     "palabras": ["tienda", "shop", "comercio", "boutique", "floristeria", "panaderia", "pasteleria", "carniceria",
                  "fruteria", "ferreteria", "libreria", "papeleria", "peluquer", "barberia", "estetica", "optica",
                  "supermercado", "bakery", "hairdresser", "beauty", "florist", "gimnasio", "gym", "joyeria",
                  "zapateria", "ropa", "clothes", "inmobiliaria", "estanco", "farmacia", "pharmacy"],
     "franja": "martes a jueves a primera hora de la mañana; evita sábado y lunes (SalesFuel vía blog, débil)"},
]
TIPO_GENERAL = {"id": "general", "de_calle": False, "visita": True,
                "franja": "llama entre 10:00-11:30 o 14:00-16:00; evita lunes por la mañana y viernes por la tarde (consenso de blogs, no estudio)"}

# Perfiles por situación: el PRIMERO que cumple las condiciones fija el orden de canales.
# Condiciones (valores = nombre de un umbral de UMBRALES salvo los booleanos):
#   d_hasta / d_mas_de: minutos a pie  · d_desconocida: sin distancia calculada
#   n_cerca_desde: vecinos a <= radio  · de_calle: tipo de negocio  · tipo: id de TIPOS
PERFILES = [
    # Decisión 15 (3-dic-2026): el oficio a domicilio no tiene local y el móvil lo coge el dueño; se le llama
    # primero, esté cerca o lejos. Si no lo coge, se apunta: es lo mismo que les pasa a sus clientes.
    {"id": "oficio_a_domicilio", "si": {"tipo": "oficio"},
     "orden": ["llamada", "carta", "dm", "email", "whatsapp"],
     "motivos": {"llamada": "Es un oficio a domicilio: no tiene local al que ir y el teléfono lo suele coger el dueño. Llámale; si no lo coge, apúntalo, porque eso mismo les pasa a sus clientes y es tu gancho."}},
    {"id": "visita_en_paquete", "si": {"d_hasta": "visita_min", "n_cerca_desde": "n_cerca_paquete", "de_calle": True},
     "orden": ["visita", "llamada", "carta", "dm", "email", "whatsapp"],
     "motivos": {"visita": "Está a {d} min andando y hay {n} negocios más a menos de 2 km: entra en un paquete de visitas de una sola ruta.",
                 "llamada": "No se puede ir de visita en ruta, así que se llama al número del negocio."}},
    {"id": "cerca_pocos_vecinos", "si": {"d_hasta": "visita_min", "de_calle": True},
     "orden": ["llamada", "visita", "carta", "dm", "email", "whatsapp"],
     "motivos": {"llamada": "Está cerca ({d} min) pero hay pocos negocios alrededor: no compensa una ruta, mejor llamar.",
                 "visita": "Está a {d} min andando y no hay teléfono publicado: ve a verlo si te pilla de paso."}},
    {"id": "cerca_sin_calle", "si": {"d_hasta": "visita_min"},
     "orden": ["llamada", "visita", "carta", "dm", "email", "whatsapp"],
     "motivos": {"llamada": "Es un negocio que atiende con cita o por recepción ({tipo}): mejor llamar al número del negocio.",
                 "visita": "No hay teléfono usable y está a {d} min: pasa a dejar una hoja."}},
    {"id": "distancia_media", "si": {"d_mas_de": "visita_min", "d_hasta": "llamada_hasta"},
     "orden": ["llamada", "carta", "dm", "visita", "email", "whatsapp"],
     "motivos": {"llamada": "Está a {d} min: demasiado lejos para ir a pie, se llama al número del negocio.",
                 "visita": "Está a {d} min: solo si vas a pasar por su zona."}},
    {"id": "lejos_o_sin_ruta", "si": {},
     "orden": ["llamada", "carta", "dm", "email", "whatsapp"],
     "motivos": {"llamada": "No hay ruta posible hasta el negocio ({por_que}): se llama al número del negocio."}},
]

MOTIVOS_GENERALES = {
    "carta": "No se puede llamar ({no_llamada}): una carta a la dirección del negocio es lo más limpio.",
    "dm": "No hay teléfono ni dirección útiles ({no_llamada}): mensaje manual, uno a uno, por su red social.",
    "email": "Hay relación previa o consentimiento apuntado: puedes escribirle, con baja en cada envío.",
    "whatsapp": "Hay consentimiento o escribió él primero: puedes responderle por WhatsApp.",
}

# Nivel legal de cada canal, por país y tipo de persona (empresa = persona jurídica confirmada;
# autonomo = es_persona_fisica true o null).
#   si    recomendable sin más · cond  recomendable con los avisos · duda  no se recomienda en frío
#   no    prohibido en frío (solo como borrador, bajo tu responsabilidad)
# estado: verificado | secundaria | sin comprobar (lo que dice la ficha legal sobre su propia fuente)
REGLAS_PAIS = {
    "ES": {
        "nombre": "España", "revisado": "2026-11-22", "estado": "verificado en BOE/EUR-Lex salvo lo marcado dudoso",
        "art14": True,
        "niveles": {
            "visita":   {"empresa": "si",   "autonomo": "si"},
            "llamada":  {"empresa": "cond", "autonomo": "cond"},
            "carta":    {"empresa": "si",   "autonomo": "cond"},
            "dm":       {"empresa": "cond", "autonomo": "cond"},
            "email":    {"empresa": "no",   "autonomo": "no"},
            "whatsapp": {"empresa": "no",   "autonomo": "no"},
        },
        "motivo_legal": {
            "email": "El art. 21 LSSI prohíbe la publicidad por email no pedida y no hace excepción por ser empresa; que la dirección esté publicada en su web no da permiso. Un info@ es zona dudosa: la práctica lo hace, la ley no lo ampara (multa leve de hasta 30.000 €).",
            "whatsapp": "WhatsApp cuenta como medio electrónico equivalente (art. 21 LSSI) y la política de WhatsApp Business exige que el otro haya dicho antes que sí; en frío no se puede.",
            "dm": "Mensaje manual, individual, relevante y con una forma fácil de decir que no; nada de automatizar (LinkedIn lo prohíbe).",
            "llamada": "Llamada comercial: interés legítimo ponderado, consulta de exclusiones y parar al primer no (Circular AEPD 1/2023). Si es empresa, la ley no aclara si cuenta como «usuario final».",
            "carta": "Correo postal: no es medio electrónico, vale interés legítimo con el aviso del art. 14 en el envío.",
            "visita": "No hay norma que prohíba presentarse en un negocio abierto al público: respeta el no y apunta solo lo necesario.",
        },
        "avisos": {
            "visita": ["Preséntate, di que es una visita comercial sin cita y, si te dicen que no, te vas."],
            "llamada": ["Al empezar identifícate («Soy X, de Y»), di que es una llamada comercial y para a la primera negativa.",
                        "Consulta antes la Lista Robinson (Adigital): si el teléfono está inscrito, solo con consentimiento específico.",
                        "Desde el 17-oct-2026 las llamadas comerciales deben salir de un número 400; en una pyme no está claro que te obligue, pero te pueden bloquear la llamada."],
            "carta": ["Incluye en la carta quién eres, de dónde sacaste los datos y cómo pedir que no se le escriba más (art. 14 y 21 RGPD)."],
            "dm": ["Un solo mensaje, escrito a mano, con una forma fácil de decir que no."],
        },
        "avisos_autonomo": {
            "visita": ["Si es autónomo, ve a su local profesional; a su domicilio es dudoso."],
            "llamada": ["Es autónomo (o no se sabe): llama solo por algo de su actividad profesional, no a título personal."],
            "carta": ["Es autónomo (o no se sabe): mira antes la Lista Robinson, que cubre también el correo postal."],
        },
    },
    "US": {
        "nombre": "Estados Unidos", "revisado": "2026-11-22", "estado": "CAN-SPAM verificado (FTC); TCPA secundaria; DNC de empresas sin comprobar",
        "art14": False,
        "niveles": {
            "visita":   {"empresa": "si",   "autonomo": "si"},
            "llamada":  {"empresa": "cond", "autonomo": "cond"},
            "carta":    {"empresa": "si",   "autonomo": "si"},
            "dm":       {"empresa": "cond", "autonomo": "cond"},
            "email":    {"empresa": "cond", "autonomo": "cond"},
            "whatsapp": {"empresa": "duda", "autonomo": "duda"},
        },
        "mover": {"canales": ["email"], "antes_de": "carta"},
        "motivo_legal": {
            "email": "CAN-SPAM es opt-out y no tiene excepción B2B: cabecera veraz, dirección postal física y baja atendida en 10 días hábiles (multas de hasta 53.088 $ por email).",
            "whatsapp": "No hay comprobación de la regla para WhatsApp en frío en EE. UU.; consulta antes.",
            "llamada": "TCPA: llamadas automáticas o pregrabadas a móviles exigen consentimiento escrito; si llamas tú a mano a un negocio, comprueba además las listas Do Not Call (para empresas, sin comprobar).",
        },
        "avisos": {
            "email": ["Incluye tu dirección postal física y una baja que funcione (atenderla en 10 días hábiles)."],
            "llamada": ["Llama a mano, nunca con marcador automático ni mensaje grabado a un móvil sin consentimiento por escrito."],
        },
        "avisos_generales": ["Las leyes de cada estado pueden ser más estrictas (horarios, registros propios): sin comprobar."],
    },
    "UK": {
        "nombre": "Reino Unido", "revisado": "2026-11-22", "estado": "ICO verificado para email; teléfono (TPS/CTPS) sin comprobar",
        "art14": True,
        "niveles": {
            "visita":   {"empresa": "si",   "autonomo": "si"},
            "llamada":  {"empresa": "cond", "autonomo": "cond"},
            "carta":    {"empresa": "cond", "autonomo": "cond"},
            "dm":       {"empresa": "cond", "autonomo": "cond"},
            "email":    {"empresa": "cond", "autonomo": "no"},
            "whatsapp": {"empresa": "duda", "autonomo": "no"},
        },
        "motivo_legal": {
            "email": "PECR: a empresas (sociedades, LLP) se puede; a autónomos y algunas sociedades de personas se les trata como particulares (consentimiento o soft opt-in de clientes).",
            "whatsapp": "No hay comprobación de WhatsApp en frío en el Reino Unido; a autónomos se les trata como particulares. Consulta antes.",
            "llamada": "Hay que consultar el TPS (particulares) y el CTPS (empresas); sin comprobar en esta revisión.",
        },
        "avisos": {"llamada": ["Consulta el TPS y el CTPS antes de llamar (sin comprobar el detalle)."],
                   "email": ["Incluye cómo darse de baja y quién eres; mantén tu propia lista de «no»."]},
    },
    "FR": {
        "nombre": "Francia", "revisado": "2026-11-22", "estado": "CNIL por búsqueda (secundaria); Légifrance sin comprobar",
        "art14": True,
        "niveles": {
            "visita":   {"empresa": "si",   "autonomo": "si"},
            "llamada":  {"empresa": "cond", "autonomo": "cond"},
            "carta":    {"empresa": "cond", "autonomo": "cond"},
            "dm":       {"empresa": "cond", "autonomo": "cond"},
            "email":    {"empresa": "cond", "autonomo": "cond"},
            "whatsapp": {"empresa": "duda", "autonomo": "duda"},
        },
        "mover": {"canales": ["email"], "antes_de": "carta"},
        "motivo_legal": {
            "email": "CNIL: a profesionales basta información previa y derecho de oposición (el opt-in es para particulares); una dirección con nombre exige ponderación documentada.",
            "whatsapp": "No hay comprobación de WhatsApp en frío en Francia; consulta antes.",
            "llamada": "Desde el 11-ago-2026 (Ley 2025-594) al consumidor solo con consentimiento previo; a profesionales, con derecho de oposición. Los textos de aplicación aún estaban pendientes.",
        },
        "avisos": {"llamada": ["Si es un particular y no un negocio, necesitas su consentimiento previo (desde el 11-ago-2026)."],
                   "email": ["Informa antes de quién eres y de cómo oponerse; atiende la oposición al momento."]},
    },
    "DE": {
        "nombre": "Alemania", "revisado": "2026-11-22", "estado": "IHK por búsqueda (secundaria); UWG §7 sin leer",
        "art14": True,
        "niveles": {
            "visita":   {"empresa": "si",   "autonomo": "si"},
            "llamada":  {"empresa": "duda", "autonomo": "duda"},
            "carta":    {"empresa": "cond", "autonomo": "cond"},
            "dm":       {"empresa": "cond", "autonomo": "cond"},
            "email":    {"empresa": "no",   "autonomo": "no"},
            "whatsapp": {"empresa": "no",   "autonomo": "no"},
        },
        "motivo_legal": {
            "email": "UWG §7: el email, SMS y fax exigen consentimiento expreso, también a empresas; la presunción no basta.",
            "whatsapp": "Es mensajería electrónica: exige consentimiento expreso, también a empresas (UWG §7).",
            "llamada": "A empresas basta consentimiento presunto, pero con relación concreta con su actividad; que el teléfono salga en el Impressum o en un directorio no lo da, y una negativa expresa lo excluye.",
        },
        "avisos": {"llamada": ["Solo si hay una relación concreta con su actividad; el teléfono publicado no basta."]},
    },
    "LATAM": {
        "nombre": "Latinoamérica (regla prudente)", "revisado": "2026-11-22",
        "estado": "Colombia y Chile por búsqueda (secundaria); México, Argentina, Brasil y el resto sin comprobar",
        "art14": False,
        "niveles": {
            "visita":   {"empresa": "si",   "autonomo": "si"},
            "llamada":  {"empresa": "cond", "autonomo": "cond"},
            "carta":    {"empresa": "cond", "autonomo": "cond"},
            "dm":       {"empresa": "cond", "autonomo": "cond"},
            "email":    {"empresa": "duda", "autonomo": "duda"},
            "whatsapp": {"empresa": "duda", "autonomo": "duda"},
        },
        "motivo_legal": {
            "email": "Cada país tiene su regla y no la he comprobado: consulta antes de escribir.",
            "whatsapp": "Cada país tiene su regla y no la he comprobado: consulta antes de escribir.",
        },
        "avisos_generales": ["No asumas que aquí vale lo de España: cada país es distinto y esta regla no está comprobada."],
    },
    "CO": {
        "hereda": "LATAM", "nombre": "Colombia", "revisado": "2026-11-22", "estado": "Ley 2300/2023 por búsqueda (secundaria)",
        "avisos_generales": ["Colombia (Ley 2300 de 2023, «Dejen de fregar»): regula canales, horarios y frecuencia de contacto comercial; vigila la SIC."],
    },
    "CL": {
        "hereda": "LATAM", "nombre": "Chile", "revisado": "2026-11-22", "estado": "Ley 21.719 por búsqueda (secundaria)",
        "art14": True,
        "avisos_generales": ["Chile: la Ley 21.719 de datos personales tenía vigencia prevista el 1-dic-2026 con proyecto para aplazarla (fecha dudosa)."],
    },
    "DESCONOCIDO": {
        "hereda": "LATAM", "nombre": "País sin regla en la tabla", "revisado": "2026-11-22", "estado": "sin comprobar",
        "avisos_generales": ["No tengo la regla de ese país: consulta antes de contactar."],
    },
}
# Códigos de país que usan la regla prudente de LatAm sin tener entrada propia
PAISES_LATAM = ("MX", "AR", "BR", "PE", "UY", "EC", "BO", "PY", "VE", "CR", "PA", "DO", "GT", "HN", "SV", "NI", "CU")
ALIAS_PAIS = {"UK": "UK", "GB": "UK", "REINO UNIDO": "UK", "UNITED KINGDOM": "UK", "ESPANA": "ES", "SPAIN": "ES",
              "ESTADOS UNIDOS": "US", "USA": "US", "FRANCIA": "FR", "FRANCE": "FR", "ALEMANIA": "DE",
              "GERMANY": "DE", "COLOMBIA": "CO", "CHILE": "CL", "MEXICO": "MX", "ARGENTINA": "AR", "BRASIL": "BR"}

# Deber de información del art. 14 RGPD (legal §6.1): a más tardar un mes desde obtener el dato, o en
# la primera comunicación si es antes.
ART14 = {
    "meses": 1,
    "texto": ("Si los datos de contacto de esta persona no te los dio ella, avísala como tarde el {fecha} "
              "(un mes desde que se obtuvo el dato: {desde}) o en tu primer mensaje, lo que ocurra antes: quién eres, "
              "de dónde sacaste el dato, para qué lo usas y cómo pedir que lo borres (art. 14 RGPD)."),
    "campos_personales": ("decisor", "telefono", "email"),
}

AVISO_BAJO_RESPONSABILIDAD = "Bajo tu responsabilidad"
AVISO_CONSULTA = "Consulta antes: no hay regla comprobada para este caso"

# ===========================================================================
# Utilidades
# ===========================================================================


def _verdad(v):
    """Interpreta una celda de CSV o un valor JSON como sí/no."""
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    return str(v).strip().lower() in ("1", "si", "sí", "s", "true", "yes", "y", "x", "ok")


def _fecha(s):
    try:
        return datetime.date.fromisoformat(str(s)[:10])
    except (ValueError, TypeError):
        return None


def sumar_meses(fecha, meses):
    """Suma meses de calendario (el 31 de enero + 1 mes = último día de febrero)."""
    m = fecha.month - 1 + meses
    anio, mes = fecha.year + m // 12, m % 12 + 1
    ultimo = [31, 29 if (anio % 4 == 0 and (anio % 100 != 0 or anio % 400 == 0)) else 28,
              31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mes - 1]
    return datetime.date(anio, mes, min(fecha.day, ultimo))


def regla_de_pais(codigo):
    """Regla efectiva de un país (aplica «hereda»). Devuelve (clave, regla)."""
    c = comun.sin_tildes(str(codigo or "ES")).strip().upper() or "ES"
    c = ALIAS_PAIS.get(c, c)
    if c in PAISES_LATAM:
        c = "LATAM"
    if c not in REGLAS_PAIS:
        c = "DESCONOCIDO"
    regla = dict(REGLAS_PAIS[c])
    base = regla.get("hereda")
    if base:
        padre = REGLAS_PAIS[base]
        for k, v in padre.items():
            regla.setdefault(k, v)
        regla["avisos_generales"] = list(padre.get("avisos_generales", [])) + list(regla.get("avisos_generales", []))
    return c, regla


def tipo_de_negocio(ficha):
    """Tipo de negocio (de TIPOS) por categoría; si no casa, por el nombre; si no, TIPO_GENERAL."""
    for texto in (ficha.get("categoria"), ficha.get("nombre")):
        t = " " + comun.sin_tildes(str(texto or "")).lower().replace("_", " ").replace("=", " ").replace("-", " ") + " "
        if not t.strip():
            continue
        for tipo in TIPOS:
            for p in tipo["palabras"]:
                p = comun.sin_tildes(p).lower().replace("_", " ")
                # palabras cortas: palabra entera; largas: prefijo (peluquer -> peluquería)
                patron = (r"\b%s\b" % re.escape(p)) if len(p) <= 4 else (r"\b%s" % re.escape(p))
                if re.search(patron, t):
                    return tipo
    return TIPO_GENERAL


def vecinos_cerca(fichas, radio_km=None):
    """{posición en la lista: n} con los leads ACTIVOS (sin no_contactar, con coordenadas) a <= radio_km de cada ficha.
    Cuadrícula de celdas del tamaño del radio para no comparar todas contra todas."""
    radio = float(radio_km if radio_km is not None else UMBRALES["radio_cerca_km"])
    puntos = []
    for i, f in enumerate(fichas):
        try:
            lat, lon = float(f.get("lat")), float(f.get("lon"))
        except (TypeError, ValueError):
            continue
        if f.get("no_contactar") or f.get("estado_ficha") == "caducada":
            continue
        puntos.append((i, lat, lon))
    if not puntos:
        return {}
    dlat = radio / 111.0
    lat_media = sum(p[1] for p in puntos) / len(puntos)
    dlon = radio / (111.0 * max(0.2, abs(math.cos(math.radians(lat_media)))))
    celdas = {}
    for i, lat, lon in puntos:
        celdas.setdefault((int(lat // dlat), int(lon // dlon)), []).append((i, lat, lon))
    cuenta = {}
    for i, lat, lon in puntos:
        cy, cx = int(lat // dlat), int(lon // dlon)
        n = 0
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for j, la2, lo2 in celdas.get((cy + dy, cx + dx), ()):
                    if j != i and comun.haversine_km(lat, lon, la2, lo2) <= radio:
                        n += 1
        cuenta[i] = n
    return cuenta


def _minutos(ficha):
    """(minutos a pie, de_donde): de min_andando; si solo hay km, los estima; si no, (None, '')."""
    m = ficha.get("min_andando")
    try:
        if m is not None and m != "":
            return float(m), "medido"
    except (TypeError, ValueError):
        pass
    try:
        km = ficha.get("distancia_km")
        if km is not None and km != "":
            return float(km) * UMBRALES["min_por_km"], "estimado"
    except (TypeError, ValueError):
        pass
    return None, ""


def _cumple(cond, d, n_cerca, de_calle, umbrales, tipo_id=None):
    for k, v in cond.items():
        if k == "tipo":
            if tipo_id != v:
                return False
            continue
        if k == "d_hasta":
            if d is None or d > umbrales[v]:
                return False
        elif k == "d_mas_de":
            if d is None or d <= umbrales[v]:
                return False
        elif k == "d_desconocida":
            if (d is None) != bool(v):
                return False
        elif k == "n_cerca_desde":
            if n_cerca < umbrales[v]:
                return False
        elif k == "n_cerca_menos_de":
            if n_cerca >= umbrales[v]:
                return False
        elif k == "de_calle":
            if bool(v) != bool(de_calle):
                return False
    return True


def elegir_perfil(d, n_cerca, de_calle, umbrales=None, tipo_id=None):
    umbrales = umbrales or UMBRALES
    for p in PERFILES:
        if _cumple(p["si"], d, n_cerca, de_calle, umbrales, tipo_id):
            return p
    return PERFILES[-1]


def _bases_legales(ficha, fila_pipeline):
    """Conjunto de bases apuntadas (consentimiento|relacion_previa|escribio_antes) y a qué canales
    alcanza el consentimiento. Se miran la ficha y el pipeline."""
    bases, consent_canales = set(), set()
    fuentes = [ficha or {}, fila_pipeline or {}]
    for src in fuentes:
        for base in ("relacion_previa", "escribio_antes"):
            if _verdad(src.get(base)):
                bases.add(base)
        c = src.get("consentimiento")
        if isinstance(c, (list, tuple, set)):
            canales = {str(x).strip().lower() for x in c if str(x).strip()}
        elif isinstance(c, str) and not _verdad(c) and c.strip() and c.strip().lower() not in ("no", "false", "0", "n"):
            canales = {x.strip().lower() for x in re.split(r"[,;/ ]+", c) if x.strip()}
        elif _verdad(c):
            canales = {"email", "whatsapp", "llamada", "carta", "dm", "visita"}
        else:
            canales = set()
        if canales:
            bases.add("consentimiento")
            consent_canales |= canales
    estado = str((fila_pipeline or {}).get("estado", "")).strip().upper()
    if estado in ESTADOS_RELACION_PREVIA:
        bases.add("relacion_previa")
    return bases, consent_canales


def _base_para(canal, bases, consent_canales):
    """Qué base legal habilita este canal (o None)."""
    for b in BASE_LEGAL.get(canal, ()):
        if b == "consentimiento":
            if "consentimiento" in bases and canal in consent_canales:
                return b
        elif b in bases:
            return b
    return None


def _disponibilidad(ficha, negocio, d, tipo):
    """{canal: None si se puede, o el motivo de que no}. Solo hechos de la ficha y del negocio."""
    aceptados = negocio.get("canales")
    aceptados = set(aceptados) if isinstance(aceptados, list) and aceptados else set(CANALES)
    tel = ficha.get("telefono") or ""
    redes = ficha.get("redes") if isinstance(ficha.get("redes"), dict) else {}
    umbral_ruta = UMBRALES["llamada_hasta"]
    out = {}
    for c in CANALES:
        if c not in aceptados:
            out[c] = "no está entre los canales que aceptas"
            continue
        if c == "visita":
            if negocio.get("se_desplaza") is False:
                out[c] = "indicas que no te desplazas"
            elif not tipo.get("visita", True):
                out[c] = "no tiene un local al que ir"
            elif ficha.get("estado_ficha") in ESTADOS_SIN_VISITA:
                out[c] = "el dato está %s: no entra en ruta" % ficha.get("estado_ficha").replace("_", " ")
            elif not (ficha.get("direccion") or (ficha.get("lat") is not None and ficha.get("lon") is not None)):
                out[c] = "no hay dirección"
            elif d is None:
                out[c] = "no hay distancia calculada (falta «cz geo»)"
            elif d > umbral_ruta:
                out[c] = "está a más de %d min" % umbral_ruta
            else:
                out[c] = None
        elif c == "llamada":
            if not tel:
                out[c] = "no hay teléfono"
            elif ficha.get("telefono_tipo") in TELEFONO_TIPOS_NO_LLAMABLES:
                out[c] = "el teléfono es de numeración especial (90x/80x), no atiende un negocio"
            elif any(str(tel).replace(" ", "").startswith(p) for p in PREFIJOS_NO_LLAMABLES):
                out[c] = "es un 400: ese rango es solo saliente y está prohibido llamarle"
            else:
                out[c] = None
        elif c == "carta":
            out[c] = None if ficha.get("direccion") else "no hay dirección postal"
        elif c == "dm":
            out[c] = None if any(redes.get(r) for r in REDES_DM) else "no hay Instagram, LinkedIn ni Facebook"
        elif c == "email":
            if not ficha.get("email"):
                out[c] = "no hay email publicado"
            elif ficha.get("email_estado") in EMAIL_NO_USABLE:
                out[c] = "el email no es usable (%s)" % ficha.get("email_estado")
            else:
                out[c] = None
        elif c == "whatsapp":
            out[c] = None if ficha.get("whatsapp") else "el negocio no publica WhatsApp"
    return out


def _nivel(regla, canal, persona, base):
    niveles = regla["niveles"].get(canal, {"empresa": "duda", "autonomo": "duda"})
    nivel = niveles[persona]
    if base and nivel in ("no", "duda"):
        nivel = "cond"
    return nivel


def fecha_limite_art14(ficha, hoy=None):
    """(fecha límite, fecha de obtención) del aviso del art. 14: un mes desde que se obtuvo el primer
    dato personal (procedencia más antigua de decisor, teléfono o email); si no hay, fecha_alta; si no, hoy."""
    fechas = []
    proc = ficha.get("procedencia") if isinstance(ficha.get("procedencia"), dict) else {}
    for campo in ART14["campos_personales"]:
        for p in proc.get(campo, []) or []:
            f = _fecha(p.get("fecha")) if isinstance(p, dict) else None
            if f:
                fechas.append(f)
    desde = min(fechas) if fechas else (_fecha(ficha.get("fecha_alta")) or _fecha(hoy) or datetime.date.today())
    return sumar_meses(desde, ART14["meses"]), desde


def _hay_datos_personales(ficha, persona):
    dec = ficha.get("decisor") if isinstance(ficha.get("decisor"), dict) else {}
    return persona == "autonomo" or bool(dec.get("nombre"))


def _franja(ficha, tipo, hoy):
    partes = [tipo["franja"]]
    fis = tipo.get("fiscal")
    if fis and hoy and fis["meses"] and hoy.month in fis["meses"] and fis["dias"][0] <= hoy.day <= fis["dias"][1]:
        partes.append(fis["aviso"])
    if ficha.get("horario"):
        partes.append("horario publicado: %s" % ficha["horario"])
    return ". ".join(p[:1].upper() + p[1:] if p else p for p in partes)


def _sin_canal(motivo):
    return {"canal": "", "canal_motivo": motivo, "canales_alternativos": [], "avisos_legales": [],
            "franja_recomendada": ""}


def decidir(ficha, ctx=None):
    """Decide el canal de UNA ficha. ctx (todo opcional): negocio (dict), n_cerca (int), pipeline (fila
    del pipeline), hoy (date). Devuelve los campos a escribir; no modifica la ficha."""
    ctx = ctx or {}
    negocio = ctx.get("negocio") or {}
    fila = ctx.get("pipeline") or {}
    hoy = ctx.get("hoy") or datetime.date.today()
    n_cerca = int(ctx.get("n_cerca") or 0)

    # 1 · no contactar
    if ficha.get("no_contactar"):
        return _sin_canal("No se contacta: %s." % (ficha.get("no_contactar_motivo") or "está marcado como no contactar").rstrip("."))
    estado_pl = str(fila.get("estado", "")).strip().upper()
    if estado_pl in ESTADOS_NO_CONTACTAR:
        return _sin_canal("No se contacta: el pipeline lo tiene en %s." % estado_pl)
    if estado_pl == "EN_PAUSA":
        # en pausa: no se contacta hasta su fecha; vencida, empieza otra ronda de tres toques (toques a cero)
        try:
            vence = datetime.date.fromisoformat(str(fila.get("fecha_proxima") or "").strip()[:10])
        except ValueError:
            vence = None
        if vence and vence > hoy:
            return _sin_canal("En pausa hasta el %s (otra ronda de tres toques)." % vence.isoformat())
        fila = dict(fila, toques="0")
    try:
        if int(float(fila.get("toques") or 0)) >= UMBRALES["toques_maximos"]:
            return _sin_canal("No se contacta más: ya van %d toques en esta ronda, el máximo." % UMBRALES["toques_maximos"])
    except (TypeError, ValueError):
        pass

    pais_clave, regla = regla_de_pais(ficha.get("pais") or negocio.get("pais") or "ES")
    persona = "empresa" if ficha.get("es_persona_fisica") is False else "autonomo"
    tipo = tipo_de_negocio(ficha)
    d, d_origen = _minutos(ficha)
    umbrales = dict(UMBRALES)
    try:
        if negocio.get("max_min_andando"):
            umbrales["visita_min"] = float(negocio["max_min_andando"])
    except (TypeError, ValueError):
        pass
    bases, consent_canales = _bases_legales(ficha, fila)
    dispon = _disponibilidad(ficha, negocio, d, tipo)

    # Robinson inscrito y sin consentimiento: ni llamada ni carta a una persona física
    robinson = _verdad(ficha.get("robinson")) and "consentimiento" not in bases
    if robinson:
        if dispon["llamada"] is None:
            dispon["llamada"] = "el teléfono está en la Lista Robinson y no hay consentimiento"
        if persona == "autonomo" and dispon["carta"] is None:
            dispon["carta"] = "está en la Lista Robinson y no hay consentimiento"

    perfil = elegir_perfil(d, n_cerca, tipo["de_calle"], umbrales, tipo["id"])
    orden = list(perfil["orden"])
    habilitados = [c for c in BASE_LEGAL_MOVER["canales"] + list(regla.get("mover", {}).get("canales", []))
                   if _base_para(c, bases, consent_canales)]
    if habilitados:
        resto = [c for c in orden if c not in habilitados]
        pos = resto.index(BASE_LEGAL_MOVER["antes_de"]) if BASE_LEGAL_MOVER["antes_de"] in resto else 0
        orden = resto[:pos] + [c for c in BASE_LEGAL_MOVER["canales"] if c in habilitados] + resto[pos:]
    elif regla.get("mover"):
        m = regla["mover"]
        resto = [c for c in orden if c not in m["canales"]]
        pos = resto.index(m["antes_de"]) if m["antes_de"] in resto else len(resto)
        orden = resto[:pos] + [c for c in m["canales"] if c in perfil["orden"]] + resto[pos:]

    recomendado, alternativos, descartados = None, [], {}
    for c in orden:
        if dispon.get(c) is not None:
            descartados[c] = dispon[c]
            continue
        base = _base_para(c, bases, consent_canales)
        nivel = _nivel(regla, c, persona, base)
        if nivel in ("si", "cond") and recomendado is None:
            recomendado = (c, nivel, base)
            continue
        alternativos.append(_alternativo(c, nivel, base, regla, persona))

    if recomendado is None:
        res = _sin_canal("No hay un canal limpio para este negocio: %s." % (
            "; ".join("%s (%s)" % (c, m) for c, m in descartados.items() if c in ("visita", "llamada", "carta"))
            or "faltan datos de contacto"))
        res["canales_alternativos"] = alternativos
        res["franja_recomendada"] = _franja(ficha, tipo, hoy)
        return res

    canal, nivel, base = recomendado
    motivo = _motivo(canal, perfil, d, n_cerca, tipo, d_origen, base, nivel, descartados, ficha)
    avisos = list(regla.get("avisos_generales", []))
    avisos += list(regla.get("avisos", {}).get(canal, []))
    if persona == "autonomo":
        avisos += list(regla.get("avisos_autonomo", {}).get(canal, []))
    if canal in ("email", "whatsapp") and base:
        avisos.append("Tienes %s apuntado: incluye en cada mensaje quién eres y una forma sencilla y gratuita de pedir la baja (art. 21.2 LSSI)."
                      % {"consentimiento": "consentimiento", "relacion_previa": "relación previa de cliente",
                         "escribio_antes": "que el negocio te escribió antes"}[base])
    if regla.get("art14") and _hay_datos_personales(ficha, persona):
        limite, desde = fecha_limite_art14(ficha, hoy)
        avisos.append(ART14["texto"].format(fecha=limite.isoformat(), desde=desde.isoformat()))
    if regla.get("art14") and persona == "autonomo" and ficha.get("es_persona_fisica") is None:
        avisos.append("No se sabe si es sociedad o autónomo: se trata como autónomo, que tiene más protección.")
    if robinson:
        avisos.append("Su teléfono consta en la Lista Robinson: no se propone llamar sin su consentimiento.")
    avisos = [a for a in dict.fromkeys(avisos) if a]
    return {"canal": canal, "canal_motivo": motivo, "canales_alternativos": alternativos,
            "avisos_legales": avisos, "franja_recomendada": _franja(ficha, tipo, hoy)}


def _alternativo(canal, nivel, base, regla, persona):
    texto = regla.get("motivo_legal", {}).get(canal, "")
    if nivel in ("si", "cond"):
        aviso, etiqueta = "", "recomendable"
        if canal in ("llamada", "carta", "dm") and persona == "autonomo":
            aviso = " ".join(regla.get("avisos_autonomo", {}).get(canal, []))
    elif nivel == "no":
        aviso, etiqueta = AVISO_BAJO_RESPONSABILIDAD, "bajo_tu_responsabilidad"
    else:
        aviso, etiqueta = AVISO_CONSULTA, "consulta_antes"
    borrador = canal in ("email", "whatsapp")
    return {"canal": canal, "nivel": etiqueta, "aviso": aviso, "motivo_legal": texto,
            "borrador": borrador and nivel in ("no", "duda")}


def _motivo(canal, perfil, d, n_cerca, tipo, d_origen, base, nivel, descartados, ficha):
    plantilla = perfil["motivos"].get(canal)
    if canal in ("email", "whatsapp") and base:
        plantilla = MOTIVOS_GENERALES[canal]
    if not plantilla:
        plantilla = MOTIVOS_GENERALES.get(canal) or "Es el canal más limpio que hay disponible para este negocio."
        # carta/dm/llamada que llegan por descarte de los anteriores
        previos = [c for c in ("visita", "llamada") if c in descartados and c != canal]
        if previos and canal in ("carta", "dm"):
            plantilla = MOTIVOS_GENERALES[canal]
    por_que = "sin distancia calculada" if d is None else "a %d min" % round(d)
    no_llamada = descartados.get("llamada") or "no se recomienda llamar en frío aquí"
    frase = plantilla.format(d=("%d" % round(d)) if d is not None else "?", n=n_cerca, tipo=tipo["id"],
                             por_que=por_que, no_llamada=no_llamada)
    if d_origen == "estimado" and "{d}" in plantilla:
        frase = frase.rstrip(".") + " (tiempo estimado desde los km)."
    return frase


# ===========================================================================
# Fichas en bloque
# ===========================================================================


def _indice_pipeline(filas):
    """{id de ficha: fila}. Admite varias cabeceras para el id."""
    idx = {}
    for fila in filas or []:
        for k in ("id", "ficha_id", "id_ficha", "lead_id"):
            if fila.get(k):
                idx[fila[k]] = fila
                break
    return idx


def aplicar_exclusion(fichas, exclusion):
    """Marca no_contactar en las fichas que casen con exclusion.csv (nif|telefono|dominio|nombre).
    Solo marca (nunca desmarca). Devuelve cuántas marcó."""
    por_tipo = {"nif": set(), "telefono": set(), "dominio": set(), "nombre": set()}
    motivos = {}
    for fila in exclusion or []:
        t = str(fila.get("tipo", "")).strip().lower()
        v = str(fila.get("valor", "")).strip()
        if t not in por_tipo or not v:
            continue
        if t == "nif":
            v = comun.validar_cif(v) or v.upper()
        elif t == "telefono":
            n = comun.norm_telefono(v)
            v = n["e164"] if n else v
        elif t == "dominio":
            v = comun.norm_dominio(v) or v.lower()
        else:
            v = comun.norm_nombre(v)[0]
        por_tipo[t].add(v)
        motivos[(t, v)] = fila.get("motivo", "")
    marcadas = 0
    for f in fichas:
        if f.get("no_contactar"):
            continue
        claves = [("nif", f.get("cif")), ("telefono", f.get("telefono")), ("dominio", f.get("dominio")),
                  ("nombre", comun.norm_nombre(f.get("nombre") or "")[0])]
        claves += [("telefono", t) for t in (f.get("telefonos") or []) if isinstance(t, str)]
        for t, v in claves:
            if v and v in por_tipo[t]:
                f["no_contactar"] = True
                f["no_contactar_motivo"] = "lista de exclusión (%s)%s" % (t, (": " + motivos[(t, v)]) if motivos.get((t, v)) else "")
                marcadas += 1
                break
    return marcadas


def canal_fichas(fichas, negocio=None, pipeline=None, exclusion=None, hoy=None):
    """Decide y escribe canal en cada ficha (modifica la lista). Devuelve un resumen."""
    negocio = negocio if negocio is not None else comun.leer_negocio()
    hoy = hoy or datetime.date.today()
    if isinstance(hoy, str):
        hoy = _fecha(hoy) or datetime.date.today()
    marcadas = aplicar_exclusion(fichas, exclusion)
    idx = _indice_pipeline(pipeline)
    cerca = vecinos_cerca(fichas, UMBRALES["radio_cerca_km"])
    resumen = {"fichas": len(fichas), "por_canal": {}, "sin_canal": 0, "no_contactar": 0, "exclusion_nuevas": marcadas,
               "sin_distancia": 0, "con_email_alternativo": 0, "con_whatsapp_alternativo": 0}
    for pos, f in enumerate(fichas):
        res = decidir(f, {"negocio": negocio, "n_cerca": cerca.get(pos), "pipeline": idx.get(f.get("id")), "hoy": hoy})
        for k, v in res.items():
            f[k] = v
        c = res["canal"] or "(ninguno)"
        resumen["por_canal"][c] = resumen["por_canal"].get(c, 0) + 1
        if f.get("no_contactar"):
            resumen["no_contactar"] += 1
        if not res["canal"]:
            resumen["sin_canal"] += 1
        if _minutos(f)[0] is None:
            resumen["sin_distancia"] += 1
        alts = {a["canal"] for a in res["canales_alternativos"]}
        resumen["con_email_alternativo"] += "email" in alts
        resumen["con_whatsapp_alternativo"] += "whatsapp" in alts
    return resumen


# ===========================================================================
# CLI
# ===========================================================================


def _imprimir_reglas():
    L = ["Reglas del canal (revisadas el %s; vuelve a revisarlas cada %d días):" % (FECHA_REVISION_REGLAS, REVISAR_CADA_DIAS), ""]
    L.append("Umbrales: " + ", ".join("%s=%s" % kv for kv in UMBRALES.items()))
    L.append("")
    L.append("Perfiles (el primero que cumple fija el orden):")
    for p in PERFILES:
        L.append("  %-20s si %s -> %s" % (p["id"], p["si"] or "(siempre)", " > ".join(p["orden"])))
    L.append("")
    for k in sorted(REGLAS_PAIS):
        _, r = regla_de_pais(k)
        L.append("%s · %s · revisado %s · %s" % (k, r.get("nombre"), r.get("revisado"), r.get("estado")))
        for c in CANALES:
            n = r["niveles"][c]
            L.append("    %-9s empresa=%-5s autonomo=%s" % (c, n["empresa"], n["autonomo"]))
    return "\n".join(L)


def cmd_canal(args):
    if getattr(args, "reglas", False):
        print(_imprimir_reglas())
        return 0
    fichas = comun.cargar_fichas()
    if not fichas:
        msg = "No hay fichas en %s. Primero «cz buscar» y «cz fusionar»." % comun.ruta("fichas.jsonl")
        if args.json:
            print(json.dumps({"error": msg}, ensure_ascii=False))
        else:
            print(msg)
        return 2
    objetivo = [f for f in fichas if not args.id or f.get("id") == args.id]
    if not objetivo:
        print("No hay ninguna ficha con id %s." % args.id)
        return 2
    negocio = comun.leer_negocio()
    pipeline = comun.leer_csv(comun.ruta("pipeline.csv"))
    exclusion = comun.leer_csv(comun.ruta("exclusion.csv"))
    if args.id:
        # la densidad se calcula con todas, pero solo se escribe la pedida
        cerca = vecinos_cerca(fichas)
        idx = _indice_pipeline(pipeline)
        for pos, f in enumerate(fichas):
            if f in objetivo:
                f.update(decidir(f, {"negocio": negocio, "n_cerca": cerca.get(pos), "pipeline": idx.get(f.get("id"))}))
        resumen = {"fichas": len(objetivo), "por_canal": {objetivo[0].get("canal") or "(ninguno)": 1}}
    else:
        resumen = canal_fichas(fichas, negocio, pipeline, exclusion)
    if not args.sin_guardar:
        comun.guardar_fichas(fichas)
    comun.anotar_intento("canal", "canal", "hit", n=len(objetivo))
    if args.json:
        print(json.dumps({"resumen": resumen, "fichas": [{k: f.get(k) for k in ("id", "nombre", "canal", "canal_motivo", "canales_alternativos", "avisos_legales", "franja_recomendada")} for f in objetivo]},
                         ensure_ascii=False, indent=2))
        return 0
    print("Canal decidido para %d fichas%s." % (len(objetivo), " (sin guardar)" if args.sin_guardar else ""))
    for c, n in sorted(resumen["por_canal"].items(), key=lambda kv: -kv[1]):
        print("  %-10s %d" % (c, n))
    if resumen.get("sin_distancia"):
        print("%d fichas sin distancia: ejecuta «cz geo» para poder recomendar visita." % resumen["sin_distancia"])
    if resumen.get("no_contactar"):
        print("%d fichas en no contactar: no llevan canal." % resumen["no_contactar"])
    print("Recuerda: no envío nada y esto no es asesoría legal; email y WhatsApp en frío quedan solo como alternativa, bajo tu responsabilidad.")
    if args.id:
        f = objetivo[0]
        print("\n%s -> %s\n  %s" % (f.get("nombre"), f.get("canal") or "(ninguno)", f.get("canal_motivo")))
        for a in f.get("avisos_legales", []):
            print("  - " + a)
    return 0


def _argumentos(p):
    p.add_argument("--id", help="solo esta ficha")
    p.add_argument("--sin-guardar", action="store_true", help="calcula pero no escribe fichas.jsonl")
    p.add_argument("--reglas", action="store_true", help="imprime las tablas de reglas y su fecha de revisión")
    p.add_argument("--json", action="store_true", help="salida en JSON")
    p.set_defaults(func=cmd_canal)


def registrar(sub):
    p = sub.add_parser("canal", help="decide el canal de cada ficha (visita, llamada, carta, dm) y deja los avisos legales",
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
    parser = _Parser(prog="canal.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    _argumentos(parser)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
