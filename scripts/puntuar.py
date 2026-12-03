#!/usr/bin/env python3
"""cazaleads · puntuar.py: puntuación 0-100 explicable (orden «puntuar»), volumen de llamadas probable
(orden «volumen») y parecido a tus mejores clientes (orden «parecidos»), con aprendizaje acotado y reversible.

Qué hace
    puntuar     Para cada ficha de leads/fichas.jsonl calcula 0-100 con los pesos de negocio.md
                (por defecto encaje 30, señales 25, alcanzable 25, cercanía 20) y escribe:
                  puntuacion            entero 0-100
                  razones               frases cortas con el hecho concreto (también por qué baja)
                  puntuacion_desglose   puntos de cada bloque (campo extra, el contrato lo permite)
                  apertura              frase de apertura que habilita la MEJOR señal verificada
                  apertura_senal        qué señal la habilita (y apertura_evidencia: su URL)
                  fuera_por_tope        true si hay más de «tope_por_marca» locales mejores de la misma marca
                Se calcula al leer: cambiar negocio.md o las tablas de abajo y repetir da otro resultado.
                No envía nada y no usa la red.
    volumen     Sin argumentos, cuántas fichas traen cada dato de volumen. Con --faltan, las mejores sin
                número de reseñas y su enlace de Google Maps para mirarlas de una en una. Con un ID y un dato
                (--resenas, --nota, --profesionales, --plazas, --recepcion), lo apunta con fuente «manual» y
                su URL, y vuelve a puntuar.
    proyecto    Nota APARTE de la principal: dónde cabe después un proyecto mayor (unos 5.000 €) metiendo IA en
                otros procesos. Sin argumentos ordena los negocios por ella; con un ID enseña el detalle y lo
                que falta por preguntar; con un ID y algún dato (--empleados, --sedes, --programa, --proceso),
                apunta lo visto dentro con fuente «manual» y vuelve a calcular.
    parecidos   Saca un perfil de leads/perfil_clientes.json a partir de un CSV de tus mejores clientes
                (o de los GANADO del pipeline si no das CSV) y puntúa cada ficha por parecido (0-100,
                con desglose). Escribe parecido, parecido_razones y parecido_desglose. Si una ficha tiene
                parecido, «puntuar» lo suma un poco al encaje.

    Cómo puntúa (todo son DATOS al principio del fichero, editables sin tocar la lógica)
      Encaje      categoría contra la lista del negocio (0,7) + palabras_si (hasta 0,3) - palabras_no
                  (-0,5 cada una) + parecido. Sin categorías configuradas, neutro.
      Señales     TABLA_SENALES: peso 0-10, decaimiento en días, frase de apertura. Pleno hasta la mitad
                  de la ventana (máx. 30 días) y baja en línea recta hasta 0. Las «de hueco» (web, píxel)
                  no decaen por días, pero pierden valor si el dato es viejo (90/180 días). Una señal sin
                  evidencia_url o sin fuente cuenta la mitad y no habilita frase. Combinación: la mejor
                  pesa 1; la 2.ª 0,4; la 3.ª 0,2; el resto 0,05; y +3 si hay dos fuertes (>= 6) y
                  recientes: dos fuertes ganan a cinco débiles. Las de senales_que_importan, x1,25; el
                  resto, x0,85.
      Alcanzable  contacto (0,45: teléfono móvil/fijo, o email, o solo dirección) + decisor conocido
                  (0,25) + confianza del dato (0,30: existencia y teléfono/email de la ficha).
      Cercanía    minutos andando dentro del máximo de negocio.md -> 1,0 a 0,7; si no, decae con los km
                  respecto al radio de la zona; sin distancia, 0,5 (y lo dice).
      Volumen     APAGADO salvo que negocio.md > pesos traiga "volumen" > 0 (lo enciende la entrevista para
                  quien vende algo que vive del teléfono: un agente de llamadas). Estima cuánto teléfono
                  tiene el negocio por lo que se ve desde fuera: reseñas (0,55; por tramos y, con 8 fichas o
                  más de su categoría, respecto a la mediana), recepción (0,15; decisión 15: sin recepción suma
                  porque lo coge el dueño, con recepción es neutra; a falta del dato, un móvil publicado
                  suma como pista floja y un fijo es neutro), equipo o plazas (0,15) y horas abiertas a la semana
                  (0,15). Lo que no consta entra con VOL_NEUTRO: no saber no es tener poco. Las frases
                  dicen la señal («Muchas reseñas (412 en Google): suele tener mucho teléfono»), nunca
                  cuántas llamadas recibe ni que pierda alguna: eso no se ve desde fuera.
      Proyecto    Nota aparte (campo «proyecto»), solo si negocio.md dice "proyecto": true. Tamaño 0,35 (gente
                  y locales) + procesos con volumen 0,30 + base digital 0,20 + momento de inversión 0,15. Lo
                  que no consta entra con PRO_NEUTRO y sale en «proyecto_falta». Tope 45 para un local de
                  cadena y 35 para un autónomo solo. Solo suma a la nota principal si pesos.proyecto > 0.
      Topes       dato dado de alta como cierre -> máx. 30; caducada -> máx. 15; disolución/concurso -> 10;
                  no_contactar -> 0; marca por encima de tope_por_marca -> máx. 30.
    Aprendizaje (leads/aprendizaje.json): «puntuar --aprender» lee pipeline.csv: RESPONDIO, CITA,
      PROPUESTA y GANADO suman; PERDIDO resta. Tras 3 valoraciones ajusta por fuente (+0,03 / -0,05) y por
      señal (+0,04 / -0,05); el total por ficha queda en +-0,15 (= +-15 puntos). Es reversible
      (--revertir-aprendizaje, --reiniciar-aprendizaje) y lo que apuntes tú en "manual" no se pisa.

Uso
    python3 scripts/cz.py puntuar [--id ID] [--top 10] [--sin-guardar] [--json] [--sin-aprendizaje]
    python3 scripts/cz.py puntuar --aprender | --revertir-aprendizaje | --reiniciar-aprendizaje
    python3 scripts/cz.py puntuar --reglas          # imprime las tablas con sus pesos
    python3 scripts/cz.py volumen [--faltan] [--top 15] [--json]
    python3 scripts/cz.py volumen ID [--resenas N] [--nota 4,6] [--profesionales N] [--plazas N]
                                     [--recepcion si|no] [--url URL] [--de-buscador] [--json]
    python3 scripts/cz.py proyecto [--top 10] [--json]
    python3 scripts/cz.py proyecto ID [--empleados N] [--sedes N] [--programa P]... [--proceso P]... [--url URL]
    python3 scripts/cz.py parecidos --clientes mejores.csv [--top 10] [--sin-guardar] [--json]
    python3 scripts/puntuar.py --help               # también suelto (puntuar | parecidos)
    En código: puntuar.puntuar_ficha(ficha, ctx), puntuar.puntuar_fichas(fichas, ...),
               puntuar.calcular_volumen(ficha, grupos), puntuar.horas_semana(horario),
               puntuar.perfil_desde_clientes(filas, fichas), puntuar.parecido(ficha, perfil)
    Datos editables sin tocar código: leads/pesos_senales.json  ({"sin_web": {"peso": 9}, ...}).

    Códigos de salida: 0 hubo fichas puntuadas, 2 no hay fichas, 1 uso incorrecto.

De qué ficha sale cada idea (docs/investigacion/)
    00-mapa.md §3.5 (señales: regla «dos fuertes recientes ganan a cinco débiles», las de hueco se
        verifican y las de momento caducan; trampa de BORME: «vi que habéis constituido») y §3.6 (puntuar).
    repo-harvey.md §8.6: puntuación por reglas que devuelve razones en llano y se calcula al leer;
        aquí con encaje/señales/alcanzable/cercanía en vez de sector/decisor/alcanzable/compra.
    fuentes-senales-de-intencion.md §3: tabla señal -> peso -> decaimiento -> frase (pesos NO calibrados:
        se revisan tras las primeras 50 conversaciones). Las frases que pedían un dato que no tenemos
        (reseñas, hueco concreto) están reescritas para no afirmar nada que no conste.
    fuentes-hueco-vigia-clientes-parecidos.md §4.2: lookalike 0-100 (categoría 30, tecnología 15, zona 15,
        tamaño 15, señales 15, web 10). Diferencias: la zona se mide al cliente MÁS CERCANO, no al
        centroide (con clientes en dos ciudades el centroide no significa nada) y lo que no se puede
        comparar porque ningún cliente trae ese dato se quita y se reescala a 100.
    repo-leadhunt.md §8.6 y §4.4 (learning.py): feedback acotado a +-0,15 tras 3 valoraciones, deltas por
        fuente y señal, guardado en JSON y reversible (idea reescrita, no copiada).
    repo-openoutreach.md §8.2 (razón de una frase, <30 palabras) y §8.6 (tope por marca), vía 00-mapa.md.
    docs/contratos.md §4 (ficha), §7 (pesos, tope_por_marca) y §8 decisiones 3, 8, 9 y 10.
    Siguiente proyecto: decisión de producto del 24-nov-2026 (contratos §8.12).
        El corte de 10 a 50 personas es el del método («donde cabe el siguiente proyecto»); el resto, criterio.
    Volumen: decisión de producto del 23-nov-2026 (contratos §8.10). No sale de
        ninguna ficha de investigación: 00-mapa.md no trae reseñas en ninguna fuente abierta (§1, tabla de
        mapas), y por eso el dato principal entra por la receta 3 de references/fuentes.md (mirar, no volcar).
"""
import argparse
import copy
import datetime
import json
import math
import pathlib
import re
import sys
import urllib.parse
from collections import Counter

AQUI = pathlib.Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import comun  # noqa: E402

# ===========================================================================
# DATOS EDITABLES
# ===========================================================================

PESOS_DEFECTO = {"encaje": 30, "senales": 25, "alcanzable": 25, "cercania": 20}
# El bloque de volumen viene APAGADO: solo cuenta si negocio.md > pesos trae "volumen" con más de 0.
PESO_VOLUMEN_DEFECTO = 0
# Pesos que se proponen en la entrevista a quien vende algo que vive del teléfono (suman 100).
PESOS_CON_VOLUMEN = {"encaje": 25, "volumen": 25, "senales": 15, "alcanzable": 20, "cercania": 15}

# Volumen de llamadas probable. Nada de esto está calibrado con ventas: es criterio, y se dice.
# Cada parte vale 0-1 y, si no hay dato, entra con VOL_NEUTRO: no saber no es «tiene poco».
VOL_PARTES = {"resenas": 0.55, "recepcion": 0.15, "equipo": 0.15, "horario": 0.15}
VOL_NEUTRO = 0.4
# Reseñas: tramos, no línea recta. Cortes por plataforma (en un directorio 40 opiniones ya son muchas).
TRAMOS_RESENAS = {"defecto": (20, 50, 150, 400), "habitissimo": (5, 15, 40, 100)}
VALOR_TRAMO_RESENAS = (0.1, 0.35, 0.6, 0.85, 1.0)
NOMBRE_TRAMO_RESENAS = ("Pocas reseñas", "Algunas reseñas", "Bastantes reseñas", "Muchas reseñas", "Muchísimas reseñas")
LECTURA_TRAMO_RESENAS = ("puede que le llamen poco", "movimiento medio", "suele tener movimiento de clientes",
                         "suele tener mucho teléfono", "suele tener mucho teléfono")
ETIQUETA_PLATAFORMA = {"google": "en Google", "habitissimo": "en Habitissimo", "web": "según su web"}
# Relativo a la categoría: con al menos VOL_MIN_GRUPO fichas de la misma categoría y plataforma que traigan
# reseñas, quien dobla la mediana sube un tramo y quien no llega a la mitad baja uno.
VOL_MIN_GRUPO, VOL_RATIO_SUBE, VOL_RATIO_BAJA = 8, 2.0, 0.5
TRAMOS_EQUIPO = ((1, 0.15), (3, 0.5), (7, 0.8))            # profesionales <= corte -> valor; más, 1,0
TRAMOS_PLAZAS = ((19, 0.3), (59, 0.6), (149, 0.85))        # plazas o aforo; más, 1,0
TRAMOS_HORAS = ((29.99, 0.2), (47.99, 0.5), (59.99, 0.8))  # horas abiertas a la semana; más, 1,0
# Recepción (decisión 15, 3-dic-2026): tenerla ni suma ni resta (si la tiene es que le hace falta, y el agente
# la cubre); no tenerla SUMA: el teléfono lo coge el dueño, que pierde llamadas y es quien decide. Sin el dato,
# el tipo de teléfono es pista floja: un móvil apunta a que lo coge el dueño; un fijo no dice nada.
VOL_RECEPCION_SI, VOL_RECEPCION_NO, VOL_FIJO, VOL_MOVIL = VOL_NEUTRO, 1.0, VOL_NEUTRO, 0.8
# Siguiente proyecto: ¿cabe después un proyecto mayor (unos 5.000 €) metiendo IA en otros procesos?
# Es una nota APARTE de la principal (campo «proyecto», 0-100). Se calcula si negocio.md dice "proyecto": true
# y solo mueve la nota principal si además pesos.proyecto es mayor que 0. Criterio, sin calibrar con ventas.
PESO_PROYECTO_DEFECTO = 0
PRO_PARTES = {"tamano": 0.35, "procesos": 0.30, "base": 0.20, "momento": 0.15}
PRO_NEUTRO = 0.4
TRAMOS_PERSONAS = ((1, 0.1), (4, 0.35), (9, 0.65), (50, 1.0))      # personas que trabajan ahí; más de 50, 0,9
PRO_MAS_DE_50 = 0.9
PRO_BONUS_SEDES, PRO_AUTONOMO, PRO_SOCIEDAD = 0.15, 0.2, 0.5
VALOR_N_PROCESOS = (0.2, 0.5, 0.75, 1.0)          # 0, 1, 2 y 3 o más procesos con volumen a la vista
PRO_CADENA_DESDE = 3                              # locales con el mismo nombre y otra empresa: es una cadena
TOPE_PRO_CADENA, TOPE_PRO_AUTONOMO = 45, 35
SENALES_DE_INVERSION = ("subvencion_concedida", "ampliacion_capital", "oferta_marketing", "oferta_comercial",
                        "crecimiento", "licitacion_ganada", "catalogo_creciente", "marca_solicitada")
UMBRAL_PROYECTO_ALTO = 60

RAZON_FIJO = "Publica un teléfono fijo: puede que haya alguien en el local cogiéndolo; ni suma ni resta."
RAZON_MOVIL = "Publica un móvil: lo más probable es que lo coja el dueño, con las manos en el trabajo; suma."
PALABRAS_OFERTA_TELEFONO = ("llamada", "telefon", "recepcion", "centralita", "contestador", "agente de voz",
                            "call center")

# Señales. tipo: momento (caduca con los días) | hueco (estado actual de la web/ficha; se verifica) |
# alerta (resta). peso 0-10, decae en días (solo momento). frase: apertura; {campos} que se rellenan con
# datos REALES de la ficha: si falta alguno, esa señal no habilita frase.
# Campos: razon_social, nombre, calle, valor, numero, fecha, anio, puesto, marca.
# Pesos: fuentes-senales-de-intencion.md §3 (no calibrados). Los marcados «propio» no están en la ficha
# y salen del PESOS de su módulo (web.py, digital.py, borme.py) o del criterio del autor.
TABLA_SENALES = {
    "constitucion_reciente": {"peso": 9, "decae": 60, "tipo": "momento", "etiqueta": "sociedad recién constituida en el BORME",
        "frase": "Vi que habéis constituido {razon_social}; en estas semanas suele hacer falta web, ficha en Google e identidad. ¿Lo tenéis ya cubierto?"},
    "negocio_nuevo": {"peso": 9, "decae": 45, "tipo": "momento", "etiqueta": "negocio recién abierto",
        "frase": "Os he visto abrir hace poco en {calle}; he mirado vuestra ficha. ¿Os ayudo a que os encuentren desde el principio?"},
    "oferta_marketing": {"peso": 8, "decae": 30, "tipo": "momento", "etiqueta": "oferta de empleo de marketing o diseño",
        "frase": "Vi que buscáis {puesto}. Antes de contratar, ¿os interesa ver cómo cubrir eso por proyecto?"},
    "oferta_comercial": {"peso": 7, "decae": 30, "tipo": "momento", "etiqueta": "oferta de empleo comercial",
        "frase": "Vi que buscáis {puesto}; yo os dejo una lista de clientes potenciales ya filtrada mientras llega esa persona."},
    "subvencion_concedida": {"peso": 8, "decae": 90, "tipo": "momento", "etiqueta": "subvención concedida (BDNS)",
        "frase": "Os han concedido una ayuda el {fecha}; muchas obligan a justificar inversión digital. ¿Os ayudo con esa parte?"},
    "sin_web": {"peso": 8, "decae": None, "tipo": "hueco", "etiqueta": "no consta web propia",
        "frase": "No he encontrado una web vuestra en las fuentes públicas que miro (puede que la tengáis y no esté enlazada); ¿os interesa tener una que lleve a la gente a llamaros o pedir cita?"},
    "sin_https": {"peso": 7, "decae": None, "tipo": "hueco", "etiqueta": "web sin HTTPS",
        "frase": "Al abrir vuestra web el navegador avisa de que no es segura; os lo corrijo hoy."},
    "sin_viewport": {"peso": 7, "decae": None, "tipo": "hueco", "etiqueta": "web no adaptada a móvil",
        "frase": "Desde el móvil vuestra web no se adapta a la pantalla; hoy la mayoría de búsquedas locales son desde móvil."},
    "web_lenta": {"peso": 6, "decae": None, "tipo": "hueco", "etiqueta": "web lenta",
        "frase": "Vuestra web tarda {valor} en cargar; os adjunto la captura."},
    "web_caida": {"peso": 9, "decae": 7, "tipo": "momento", "etiqueta": "web caída",
        "frase": "Ahora mismo vuestra web da error; no sé si lo sabéis."},
    "resenas_sin_responder": {"peso": 6, "decae": 30, "tipo": "momento", "etiqueta": "reseñas sin responder",
        "frase": "Hay {numero} reseñas sin respuesta; responderlas ayuda a que os elijan."},
    "pocas_resenas": {"peso": 4, "decae": None, "tipo": "hueco", "etiqueta": "pocas reseñas",
        "frase": "Con {numero} reseñas os cuesta aparecer en el mapa; hay una forma sencilla de pedirlas."},
    "anunciante_sin_pixel": {"peso": 6, "decae": 30, "tipo": "momento", "etiqueta": "anuncia en Meta sin píxel",
        "frase": "Vi que estáis anunciando; sin medición en la web se pierde parte del gasto."},
    "sin_pixel": {"peso": 4, "decae": None, "tipo": "hueco", "etiqueta": "sin píxel ni analítica",
        "frase": "No detecto ninguna medición en vuestra web; no podéis saber qué visitas acaban en contacto."},
    "sin_reservas": {"peso": 5, "decae": None, "tipo": "hueco", "etiqueta": "sin reserva online",
        "frase": "Para pedir cita hay que llamar; muchos clientes se van si no pueden reservar online."},
    "marca_solicitada": {"peso": 5, "decae": 90, "tipo": "momento", "etiqueta": "marca recién solicitada",
        "frase": "Vi que registrasteis la marca {marca}; ¿tenéis ya la identidad y la web a la altura?"},
    "cambio_administrador": {"peso": 5, "decae": 60, "tipo": "momento", "etiqueta": "cambio de administrador",
        "frase": "Vi que {razon_social} cambió de administración hace poco; en esa fase suele tocar renovar web, rótulo o redes."},
    "crecimiento": {"peso": 5, "decae": 60, "tipo": "momento", "etiqueta": "noticia de crecimiento",
        "frase": "Enhorabuena por la noticia; cuando se crece suele saturarse algún proceso. ¿Cómo lo lleváis?"},
    "licitacion_ganada": {"peso": 5, "decae": 60, "tipo": "momento", "etiqueta": "licitación ganada",
        "frase": "Vi la adjudicación a {razon_social}; para ejecutarla suele hacer falta apoyo extra."},
    "web_antigua": {"peso": 4, "decae": None, "tipo": "hueco", "etiqueta": "web antigua",
        "frase": "Vuestra web parece de {anio}; los clientes comparan antes de llamar."},
    "correo_gratuito": {"peso": 3, "decae": None, "tipo": "hueco", "etiqueta": "correo gratuito o sin MX",
        "frase": "Os escribiría a un correo de Gmail o similar; con correo propio se inspira más confianza."},
    # --- propias de los módulos (sin frase de la tabla: no se inventa ninguna) ---
    "cms_antiguo": {"peso": 5, "decae": None, "tipo": "hueco", "etiqueta": "gestor de web desactualizado", "frase": None},  # propio (web.py)
    "cambio_domicilio": {"peso": 5, "decae": 60, "tipo": "momento", "etiqueta": "cambio de domicilio social", "frase": None},  # borme.py
    "cambio_objeto": {"peso": 4, "decae": 60, "tipo": "momento", "etiqueta": "cambio de objeto social", "frase": None},
    "cambio_denominacion": {"peso": 4, "decae": 60, "tipo": "momento", "etiqueta": "cambio de nombre de la sociedad", "frase": None},
    "ampliacion_capital": {"peso": 5, "decae": 60, "tipo": "momento", "etiqueta": "ampliación de capital", "frase": None},
    "reduccion_capital": {"peso": 2, "decae": 60, "tipo": "momento", "etiqueta": "reducción de capital", "frase": None},
    "unipersonalidad": {"peso": 3, "decae": 60, "tipo": "momento", "etiqueta": "pasa a sociedad unipersonal", "frase": None},
    "fusion": {"peso": 4, "decae": 60, "tipo": "momento", "etiqueta": "fusión de sociedades", "frase": None},
    "escision": {"peso": 4, "decae": 60, "tipo": "momento", "etiqueta": "escisión de sociedad", "frase": None},
    "transformacion": {"peso": 3, "decae": 60, "tipo": "momento", "etiqueta": "transformación de la sociedad", "frase": None},
    "disolucion": {"peso": 0, "decae": 60, "tipo": "alerta", "etiqueta": "sociedad en disolución", "frase": None},
    "extincion": {"peso": 0, "decae": 60, "tipo": "alerta", "etiqueta": "sociedad extinguida", "frase": None},
    "concurso": {"peso": 0, "decae": 60, "tipo": "alerta", "etiqueta": "sociedad en concurso", "frase": None},
    "plataforma_ecommerce": {"peso": 3, "decae": None, "tipo": "hueco", "etiqueta": "tienda online", "frase": None},  # digital.py
    "catalogo_tamano": {"peso": 4, "decae": None, "tipo": "hueco", "etiqueta": "tamaño del catálogo", "frase": None},
    "catalogo_creciente": {"peso": 8, "decae": 60, "tipo": "momento", "etiqueta": "catálogo que crece", "frase": None},
    "catalogo_parado": {"peso": 8, "decae": 60, "tipo": "momento", "etiqueta": "catálogo sin movimiento", "frase": None},
    "tienda_nueva": {"peso": 5, "decae": 90, "tipo": "momento", "etiqueta": "tienda nueva", "frase": None},
    "sin_resenas": {"peso": 6, "decae": None, "tipo": "hueco", "etiqueta": "tienda sin app de reseñas", "frase": None},
    "sin_pixel_meta": {"peso": 5, "decae": None, "tipo": "hueco", "etiqueta": "tienda sin píxel de Meta", "frase": None},
    "sin_email_marketing": {"peso": 4, "decae": None, "tipo": "hueco", "etiqueta": "tienda sin email marketing", "frase": None},
    "tienda_con_contrasena": {"peso": 3, "decae": None, "tipo": "hueco", "etiqueta": "tienda cerrada con contraseña", "frase": None},
    "org_nueva": {"peso": 5, "decae": 90, "tipo": "momento", "etiqueta": "organización técnica nueva", "frase": None},
    "org_tecnica": {"peso": 3, "decae": None, "tipo": "hueco", "etiqueta": "organización técnica", "frase": None},
    "lanzamiento_reciente": {"peso": 7, "decae": 45, "tipo": "momento", "etiqueta": "lanzamiento reciente", "frase": None},
}

# Cómo llaman los módulos a una señal -> nombre de la tabla.
ALIAS_SENALES = {"constituida": "constitucion_reciente", "constitucion": "constitucion_reciente",
                 "situacion_concursal": "concurso", "nombramientos": "cambio_administrador",
                 "ceses": "cambio_administrador", "sin_resenas_google": "pocas_resenas"}

FUERTE = 6.0                 # peso efectivo desde el que una señal es «fuerte»
VENTANA_RECIENTE = 30        # días: «reciente» para una señal de momento
BONUS_DOS_FUERTES = 3.0
ESCALON_COMBINACION = (1.0, 0.4, 0.2)   # 1.ª, 2.ª, 3.ª señal; el resto va con RESTO
RESTO_COMBINACION = 0.05
FACTOR_SIN_VERIFICAR = 0.5
FACTOR_IMPORTA, FACTOR_NO_IMPORTA = 1.25, 0.85
VIDA_HUECO = ((90, 1.0), (180, 0.6), (10 ** 9, 0.3))   # (edad máx. en días, factor)

TOPE_CIERRE, TOPE_CADUCADA, TOPE_ALERTA, TOPE_MARCA_PUNTOS = 30, 15, 10, 30
MAX_RAZONES = 8              # frases por ficha (dos más si el volumen está encendido)

# Encaje
ENC_CATEGORIA, ENC_SI_MAX, ENC_SI_CADA, ENC_NO_CADA, ENC_PARECIDO = 0.7, 0.3, 0.15, 0.5, 0.25
CAT_COINCIDE, CAT_NEUTRA, CAT_NO_COINCIDE = 1.0, 0.6, 0.2
CATEGORIAS_VETADAS = ("vacant",)         # local vacío: no es un negocio
# Nombre genérico de portal de avisos («Fontaneros Valencia», «Cerrajero 24 horas barato»): suele ser una web que
# capta llamadas y las revende, no el oficio. Se mira si el nombre, quitando estas palabras y el municipio, se queda
# vacío. Resta como una palabra_no y lo dice; no lo descarta, porque a veces detrás hay un profesional de verdad.
PALABRAS_NOMBRE_GENERICO = frozenset("""
fontanero fontaneros fontaneria cerrajero cerrajeros cerrajeria electricista electricistas electricidad electrico
desatasco desatascos aire acondicionado acondicionados climatizacion calefaccion calderas caldera reparacion
reparaciones reparar reformas reforma pintor pintores mudanzas taller talleres mecanico grua gruas antenista
antenistas persianas servicio servicios tecnico tecnicos oficial urgencias urgente urgentes 24 24h horas hora h
barato baratos barata baratas economico economicos economica rapido rapidos express pisos casas viviendas integrales
integral hogar decoracion pintura pinturas obras albanileria de del la las el los en y
""".split())
PREFIJOS_CATEGORIA = frozenset(("shop", "amenity", "craft", "office", "healthcare", "leisure", "tourism",
                                "building", "club", "man", "made"))

# Alcanzable
ALC_CONTACTO, ALC_DECISOR, ALC_CONFIANZA = 0.45, 0.25, 0.30
VALOR_TELEFONO = {"movil": 1.0, "fijo": 0.85, "desconocido": 0.6, "especial": 0.0, "": 0.0}
VALOR_EMAIL = {"valido-smtp": 1.0, "probable": 0.7, "catch-all": 0.5, "rol-generico": 0.5, "sin-comprobar": 0.4}
VALOR_SOLO_DIRECCION, BONUS_WHATSAPP = 0.4, 0.15

# Cercanía
CERC_ANDANDO_MIN, CERC_NEUTRA, RADIO_DEFECTO_KM, MAX_MIN_DEFECTO = 0.7, 0.5, 10.0, 20

# Aprendizaje
POSITIVOS = ("RESPONDIO", "CITA", "CONTADOR", "INFORME", "PROPUESTA", "GANADO")
NEGATIVOS = ("PERDIDO",)
MIN_VALORACIONES, LIMITE_AJUSTE, MIN_MUESTRAS_FUENTE = 3, 0.15, 2
UMBRAL_TASA_FUENTE, DELTA_FUENTE_SI, DELTA_FUENTE_NO = 0.4, 0.03, -0.05
UMBRAL_DIF_SENAL, DELTA_SENAL_SI, DELTA_SENAL_NO = 2, 0.04, -0.05
MAX_HISTORIAL = 5

# Parecido (§4.2): puntos máximos de cada componente.
PAR_PUNTOS = {"categoria": 30.0, "tecnologia": 15.0, "zona": 15.0, "marca": 7.5, "horario": 3.75, "tamano": 3.75,
              "whatsapp": 5.0, "reservas": 5.0, "carrito": 5.0, "web": 10.0}
PAR_KM_ZONA, PAR_TAGS_DIF = 10.0, 3
SINONIMOS_CSV = {
    "nombre": ("nombre", "negocio", "cliente", "empresa", "name"),
    "web": ("web", "dominio", "url", "sitio", "website", "pagina web"),
    "categoria": ("categoria", "sector", "actividad", "tipo", "giro", "category"),
    "municipio": ("municipio", "ciudad", "localidad", "poblacion", "city"),
    "provincia": ("provincia",), "cp": ("cp", "codigo postal"),
    "lat": ("lat", "latitud", "latitude"), "lon": ("lon", "lng", "longitud", "longitude"),
    "telefono": ("telefono", "tel", "movil", "phone"),
    "cms": ("cms", "tecnologia", "plataforma"),
    "marca": ("marca", "brand", "cadena"),
    "horario": ("horario",),
    "whatsapp": ("whatsapp",), "reservas": ("reservas", "cita previa", "cita online"),
    "carrito": ("carrito", "tienda online", "ecommerce"),
}


# ===========================================================================
# Utilidades
# ===========================================================================

def _plano(s):
    return re.sub(r"\s+", " ", comun.sin_tildes(str(s or "")).lower()).strip()


def _tokens(s):
    return re.findall(r"[a-z0-9ñ]+", _plano(s))


def _fecha(s):
    try:
        return datetime.date.fromisoformat(str(s or "")[:10])
    except ValueError:
        return None


def _num(x, defecto=None):
    try:
        v = float(x)
        return v if math.isfinite(v) else defecto
    except (TypeError, ValueError):
        return defecto


def _clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def _corta(s, n=70):
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _quita_prefijo(t):
    return t.split("=", 1)[1] if "=" in t else t


def _casa(palabra, tokens, texto):
    """¿La palabra (o frase) del usuario aparece? Frase: dentro del texto; palabra: igual o con
    plural/derivado (prefijo de al menos 4 letras)."""
    p = _plano(palabra)
    if not p:
        return False
    if " " in p:
        return p in texto
    for t in tokens:
        if t == p:
            return True
        if len(p) >= 4 and t.startswith(p):
            return True
        if len(t) >= 5 and p.startswith(t):
            return True
    return False


def _marca_de(ficha):
    return str(ficha.get("marca") or "").strip()


# ===========================================================================
# Señales
# ===========================================================================

def cargar_tabla_senales():
    """TABLA_SENALES con lo que haya en leads/pesos_senales.json por encima. Nunca lanza."""
    tabla = copy.deepcopy(TABLA_SENALES)
    try:
        p = comun.ruta("pesos_senales.json")
        if p.exists():
            extra = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(extra, dict):
                for k, v in extra.items():
                    if isinstance(v, dict):
                        tabla.setdefault(k, {"peso": 0, "decae": None, "tipo": "hueco", "etiqueta": k, "frase": None})
                        tabla[k].update({a: b for a, b in v.items() if a in ("peso", "decae", "tipo", "etiqueta", "frase")})
    except (OSError, ValueError):
        pass
    return tabla


def nombre_base(senal):
    """Nombre de tabla de una señal: quita «_hace_N_dias» y aplica los alias."""
    n = re.sub(r"_hace_\d+_dias$", "", _plano(senal).replace(" ", "_"))
    return ALIAS_SENALES.get(n, n)


def _factor_edad(ent, edad, hoy, caduca):
    """-> (factor 0-1, caducada). Momento: pleno hasta la mitad de la ventana (máx. 30 días) y recta a 0.
    Hueco: escalones por edad del dato. Una fecha de caducidad ya pasada vale 0."""
    d_cad = _fecha(caduca)
    if d_cad and d_cad < hoy:
        return 0.0, True
    if ent["tipo"] == "momento":
        decae = ent.get("decae") or 60
        if edad is None:
            return 0.5, False
        meseta = min(VENTANA_RECIENTE, decae / 2.0)
        if edad <= meseta:
            return 1.0, False
        if edad >= decae:
            return 0.0, True
        return (decae - edad) / float(decae - meseta), False
    if edad is None:
        return 1.0, False
    for limite, f in VIDA_HUECO:
        if edad <= limite:
            return f, False
    return VIDA_HUECO[-1][1], False


def evaluar_senal(s, tabla, hoy, importan=None):
    """Una señal de la ficha -> dict con el peso efectivo, si es fuerte/reciente/verificada, etc."""
    base = nombre_base(s.get("senal"))
    ent = tabla.get(base)
    conocida = ent is not None
    if ent is None:
        ent = {"peso": _clamp(_num(s.get("peso"), 0.0), 0, 10), "decae": None, "tipo": "hueco",
               "etiqueta": str(s.get("senal") or "señal").replace("_", " "), "frase": None}
    peso = _clamp(_num(ent.get("peso"), 0.0), 0, 10)
    f_dato = _fecha(s.get("fecha"))
    edad = (hoy - f_dato).days if f_dato else None
    if edad is not None and edad < 0:
        edad = 0
    factor, caducada = _factor_edad(ent, edad, hoy, s.get("caduca"))
    verificada = bool(str(s.get("evidencia_url") or "").strip() and str(s.get("fuente") or "").strip())
    eff = peso * factor
    if not verificada:
        eff *= FACTOR_SIN_VERIFICAR
    if importan:
        eff *= FACTOR_IMPORTA if base in importan else FACTOR_NO_IMPORTA
    if ent["tipo"] == "momento":
        reciente = edad is not None and edad <= VENTANA_RECIENTE and not caducada
    else:
        reciente = (edad is None or edad <= 90) and not caducada
    return {"base": base, "conocida": conocida, "tipo": ent["tipo"], "peso": peso, "eff": eff, "edad": edad,
            "factor": factor, "caducada": caducada, "verificada": verificada, "reciente": reciente,
            "fuerte": eff >= FUERTE and reciente and ent["tipo"] != "alerta",
            "etiqueta": ent.get("etiqueta") or base, "frase": ent.get("frase"), "valor": str(s.get("valor") or "").strip(),
            "evidencia": str(s.get("evidencia_url") or "").strip(), "fuente": str(s.get("fuente") or "").strip(),
            "fecha": str(s.get("fecha") or "")}


def combinar_senales(evals):
    """-> (valor 0-1, nº de fuertes recientes). La mejor pesa 1; las siguientes menos; +bonus si hay dos
    fuertes y recientes: dos fuertes ganan a cinco débiles."""
    efs = sorted((e["eff"] for e in evals if e["tipo"] != "alerta" and e["eff"] > 0), reverse=True)
    raw = 0.0
    for i, e in enumerate(efs):
        raw += e * (ESCALON_COMBINACION[i] if i < len(ESCALON_COMBINACION) else RESTO_COMBINACION)
    n_fuertes = sum(1 for e in evals if e["fuerte"])
    if n_fuertes >= 2:
        raw += BONUS_DOS_FUERTES
    return _clamp(raw / 10.0), n_fuertes


def _calle(ficha):
    d = str(ficha.get("direccion") or "").strip()
    return d.split(",")[0].strip() if d else ""


def _rellenos(ficha, ev):
    valor = ev["valor"]
    m = re.search(r"\d+(?:[.,]\d+)?", valor)
    f = _fecha(ev["fecha"])
    anio = re.search(r"\b(19|20)\d{2}\b", valor)
    return {"razon_social": str(ficha.get("razon_social") or ficha.get("nombre") or "").strip(),
            "nombre": str(ficha.get("nombre") or "").strip(), "calle": _calle(ficha), "valor": valor,
            "numero": m.group(0) if m else "", "fecha": f.strftime("%d/%m/%Y") if f else "",
            "anio": anio.group(0) if anio else "", "puesto": valor, "marca": _marca_de(ficha) or ""}


def frase_apertura(ficha, evals):
    """La frase de la mejor señal VERIFICADA con frase y datos para rellenarla. -> (frase, ev) o ("", None).
    Nunca inventa: si falta un dato del hueco, pasa a la siguiente señal."""
    for ev in sorted(evals, key=lambda e: -e["eff"]):
        if not (ev["frase"] and ev["verificada"] and not ev["caducada"] and ev["eff"] > 0):
            continue
        campos = _rellenos(ficha, ev)
        pedidos = re.findall(r"\{(\w+)\}", ev["frase"])
        if any(not campos.get(k) for k in pedidos):
            continue
        return ev["frase"].format(**campos), ev
    return "", None


# ===========================================================================
# Encaje, alcanzable, cercanía
# ===========================================================================

_CACHE_TAXONOMIA = {}


def _etiquetas_de_clave(fuente, clave):
    """Etiqueta y sinónimos de una clave de categoría según la taxonomía de su fuente (fuentes/<fuente>.py,
    TAXONOMIA = [(clave, etiqueta, [sinónimos])]). Las fichas guardan la ETIQUETA («Peluquerías»), no la
    clave («shop=hairdresser»), así que hace falta el puente. Mejor esfuerzo: si no se puede, []."""
    if fuente not in _CACHE_TAXONOMIA:
        mapa = {}
        try:
            import importlib.util
            fich = comun.raiz_skill() / "fuentes" / ("%s.py" % re.sub(r"\W", "", str(fuente)))
            if fich.exists():
                spec = importlib.util.spec_from_file_location("cz_tax_" + str(fuente), str(fich))
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                for fila in getattr(mod, "TAXONOMIA", []) or []:
                    mapa[str(fila[0])] = [fila[1]] + list(fila[2] if len(fila) > 2 else [])
        except Exception:
            mapa = {}
        _CACHE_TAXONOMIA[fuente] = mapa
    return _CACHE_TAXONOMIA[fuente].get(str(clave), [])


def _terminos_categoria(negocio):
    """Palabras que identifican las categorías del negocio: la clave, su etiqueta y sus sinónimos."""
    out = []
    cats = negocio.get("categorias")
    pares = []
    if isinstance(cats, dict):
        for fuente, v in cats.items():
            for c in (v if isinstance(v, list) else [v]):
                pares.append((fuente, c))
    elif isinstance(cats, list):
        pares = [("", c) for c in cats]
    for fuente, v in pares:
        textos = [str(v)] + [str(x) for x in _etiquetas_de_clave(fuente, v)]
        for texto in textos:
            t0 = _quita_prefijo(_plano(texto)) if "=" in texto else _plano(texto)
            for t in re.split(r"[.=_\s]+", t0):
                if t and t not in PREFIJOS_CATEGORIA and len(t) >= 3:
                    out.append(t)
    return out


def nombre_generico(ficha, negocio=None):
    """¿El nombre es solo «oficio + ciudad / 24 horas / barato»? Quita las PALABRAS_NOMBRE_GENERICO y las del
    municipio, la provincia y la zona; si no queda nada (y había al menos una palabra de oficio), es genérico."""
    toks = _tokens(ficha.get("nombre"))
    if not toks:
        return False
    lugar = set()
    for k in ("municipio", "provincia", "ciudad"):
        lugar.update(_tokens(ficha.get(k)))
    zona = (negocio or {}).get("zona") if isinstance((negocio or {}).get("zona"), dict) else {}
    lugar.update(_tokens(zona.get("nombre")))
    resto = [t for t in toks if t not in PALABRAS_NOMBRE_GENERICO and t not in lugar]
    return not resto and any(t in PALABRAS_NOMBRE_GENERICO and len(t) > 3 for t in toks)


def calcular_encaje(ficha, negocio):
    """-> (valor 0-1, razones [(texto, signo)], datos). Las palabras_no restan mucho."""
    cat_txt = _plano(ficha.get("categoria"))
    texto = " ".join([_plano(ficha.get("nombre")), " ".join(_plano(a) for a in ficha.get("alias") or []), cat_txt,
                      _plano(ficha.get("dominio"))])
    toks = _tokens(texto)
    cat_toks = _tokens(_quita_prefijo(cat_txt))
    razones = []
    terminos = _terminos_categoria(negocio)
    si = [p for p in negocio.get("palabras_si") or [] if str(p).strip()]
    no = [p for p in negocio.get("palabras_no") or [] if str(p).strip()]
    hay_cat = bool(terminos)
    if hay_cat:
        coincide = any(_casa(t, cat_toks, cat_txt) for t in terminos) or any(_casa(t, toks, texto) for t in terminos)
        cat = CAT_COINCIDE if coincide else CAT_NO_COINCIDE
        etiqueta = str(ficha.get("categoria") or "sin categoría")
        razones.append(("Es de la categoría «%s», la que buscas." % _corta(etiqueta, 40) if coincide
                        else "La categoría «%s» no coincide con lo que buscas." % _corta(etiqueta, 40), 1 if coincide else -1))
    else:
        cat = CAT_NEUTRA
    # si la categoría ya se compara arriba, las palabras_si se buscan solo en nombre, alias y dominio
    texto_si = texto if not hay_cat else " ".join([_plano(ficha.get("nombre")), " ".join(_plano(a) for a in ficha.get("alias") or []),
                                                   _plano(ficha.get("dominio"))])
    hits_si = [p for p in si if _casa(p, _tokens(texto_si), texto_si)]
    hits_no = [p for p in no if _casa(p, toks, texto)]
    vacio = any(v in cat_txt for v in CATEGORIAS_VETADAS)
    if hits_si:
        razones.append(("En el nombre aparece «%s», que buscas." % _corta(", ".join(hits_si[:2]), 40), 1))
    if hits_no:
        razones.append(("Aparece «%s», que descartas en negocio.md." % _corta(", ".join(hits_no[:2]), 40), -1))
    if vacio:
        razones.append(("Es un local vacío, no un negocio en marcha.", -1))
    generico = nombre_generico(ficha, negocio)
    if generico:
        razones.append(("Nombre genérico («%s»): suele ser una web que capta avisos y los revende, no el profesional; "
                        "compruébalo antes de llamar." % _corta(str(ficha.get("nombre") or ""), 40), -1))
    v = ENC_CATEGORIA * cat + min(ENC_SI_MAX, ENC_SI_CADA * len(hits_si)) \
        - ENC_NO_CADA * (len(hits_no) + (1 if vacio else 0) + (1 if generico else 0))
    par = _num(ficha.get("parecido"))
    if par is not None:
        v += ENC_PARECIDO * par / 100.0
        if par >= 60:
            razones.append(("Se parece a tus mejores clientes (%d de 100)." % round(par), 1))
    return _clamp(v), razones, {"hits_si": hits_si, "hits_no": hits_no}


def calcular_alcanzable(ficha):
    """-> (valor 0-1, razones). Contacto 0,45 + decisor 0,25 + confianza 0,30."""
    razones = []
    tel = str(ficha.get("telefono") or "").strip()
    tipo = str(ficha.get("telefono_tipo") or "") if tel else ""
    v_tel = VALOR_TELEFONO.get(tipo, 0.6) if tel else 0.0
    email = str(ficha.get("email") or "").strip()
    v_mail = VALOR_EMAIL.get(str(ficha.get("email_estado") or "sin-comprobar"), 0.0) if email else 0.0
    v_dir = VALOR_SOLO_DIRECCION if str(ficha.get("direccion") or "").strip() else 0.0
    contacto = max(v_tel, 0.8 * v_mail, v_dir)
    if ficha.get("whatsapp"):
        contacto = min(1.0, contacto + BONUS_WHATSAPP)
    if v_tel >= 0.85:
        razones.append(("Tiene teléfono %s publicado." % ("móvil" if tipo == "movil" else "fijo"), 1))
    elif tel and tipo == "especial":
        razones.append(("Su teléfono es de tarifa especial: no sirve para llamar.", -1))
    elif tel:
        razones.append(("Tiene teléfono, pero no se sabe si es fijo o móvil.", 0))
    elif v_mail > 0:
        razones.append(("Sin teléfono; solo hay un email (en frío no es canal recomendado).", -1))
    elif v_dir:
        razones.append(("Sin teléfono ni email: solo se le llega yendo al local.", -1))
    else:
        razones.append(("No hay ninguna vía de contacto.", -1))
    d = ficha.get("decisor") if isinstance(ficha.get("decisor"), dict) else {}
    if d.get("nombre") and d.get("cargo"):
        decisor = 1.0
        razones.append(("Se sabe quién decide: %s, %s." % (_corta(d["nombre"], 30), _corta(d["cargo"], 30)), 1))
    elif d.get("nombre"):
        decisor = 0.7
        razones.append(("Se conoce a una persona de contacto: %s." % _corta(d["nombre"], 30), 1))
    elif ficha.get("es_persona_fisica") is True:
        decisor = 0.6
        razones.append(("Es autónomo: quien atiende es quien decide.", 1))
    else:
        decisor = 0.0
    conf = ficha.get("confianza") if isinstance(ficha.get("confianza"), dict) else {}
    c_exist = _clamp(_num(conf.get("existencia"), 0.0) or 0.0)
    c_cont = max(_clamp(_num(conf.get("telefono"), 0.0) or 0.0) if tel else 0.0,
                 _clamp(_num(conf.get("email"), 0.0) or 0.0) if email else 0.0)
    confianza = 0.5 * c_exist + 0.5 * c_cont
    if c_exist >= 0.8:
        razones.append(("Existe con seguridad (confianza %s)." % ("%.2f" % c_exist).replace(".", ","), 1))
    elif 0 < c_exist < 0.5:
        razones.append(("Hay dudas de que siga abierto (confianza %s)." % ("%.2f" % c_exist).replace(".", ","), -1))
    return _clamp(ALC_CONTACTO * contacto + ALC_DECISOR * decisor + ALC_CONFIANZA * confianza), razones


def calcular_cercania(ficha, negocio):
    """-> (valor 0-1, razon|None, conocida)."""
    if negocio.get("se_desplaza") is False:
        return CERC_NEUTRA, None, False
    km = _num(ficha.get("distancia_km"))
    mins = _num(ficha.get("min_andando"))
    if km is None and mins is None:
        return CERC_NEUTRA, ("Sin distancia calculada: ejecuta «cz geo».", 0), False
    maxm = _num(negocio.get("max_min_andando"), MAX_MIN_DEFECTO) or MAX_MIN_DEFECTO
    radio = _num((negocio.get("zona") or {}).get("radio_km"), RADIO_DEFECTO_KM) or RADIO_DEFECTO_KM
    base = _clamp(1.0 - km / (2.0 * radio)) if km is not None else 0.0
    piso = 0.0
    if mins is not None and mins <= maxm:
        piso = 1.0 - (1.0 - CERC_ANDANDO_MIN) * mins / float(maxm)
    v = max(base, piso)
    if mins is not None and mins <= maxm:
        return v, ("Está a %d min andando." % round(mins), 1), True
    if km is not None:
        return v, ("Está a %s km%s." % (("%.1f" % km).replace(".", ","), " (más de %d min andando)" % maxm if mins is not None else ""),
                   1 if v >= 0.6 else -1), True
    return v, ("Está a %d min andando." % round(mins), -1), True


# ===========================================================================
# Volumen de llamadas probable (reseñas, recepción, equipo, horario)
# ===========================================================================

_DIAS_SEMANA = (("mo", "monday", "lunes", "lun"), ("tu", "tuesday", "martes"), ("we", "wednesday", "miercoles", "mie"),
                ("th", "thursday", "jueves", "jue"), ("fr", "friday", "viernes", "vie"),
                ("sa", "saturday", "sabados", "sabado", "sab"), ("su", "sunday", "domingos", "domingo", "dom"))
_DIA_A_N = {nombre: i for i, grupo in enumerate(_DIAS_SEMANA) for nombre in grupo}
_LETRA_A_N = {"l": 0, "m": 1, "x": 2, "j": 3, "v": 4, "s": 5, "d": 6}
_RX_DIA = "(?:%s)" % "|".join(sorted(_DIA_A_N, key=len, reverse=True))
_RX_HORA = r"\d{1,2}(?:\s*[:.h]\s*\d{2})?\s*h?"
_RX_HASTA = r"\s*(?:-|–|—|\ba\b|\bal\b|\bto\b|\bhasta\b)\s*"
_RX_HORARIO = re.compile(
    r"(?P<siempre>24\s*/\s*7)"
    r"|(?P<cerrado>\b(?:off|closed|cerrado|cerrada)\b)"
    r"|(?P<rango>\b" + _RX_DIA + r"\b\.?" + _RX_HASTA + r"\b" + _RX_DIA + r"\b)"
    r"|(?P<dia>\b" + _RX_DIA + r"\b)"
    r"|(?P<letras>\b[lmxjvsd]\s*(?:-|–|\ba\b)\s*[lmxjvsd]\b)"
    r"|(?P<letra>\b[lmxjvsd]\b(?=\s*:?\s*\d))"
    r"|(?P<hora>" + _RX_HORA + _RX_HASTA + _RX_HORA + r")"
    r"|(?P<corte>;|\n|\|)", re.I)
# Reglas que solo valen en una época (agosto, festivos, semanas pares): no describen la semana normal.
_RX_EPOCA = re.compile(r"\b(?:ph|sh|week|easter|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|ene|abr|ago|dic|"
                       r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|"
                       r"verano|invierno)\b", re.I)


def _minutos(txt):
    m = re.match(r"\s*(\d{1,2})(?:\s*[:.h]\s*(\d{2}))?", txt)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    return h * 60 + mi if (h < 24 and mi < 60) or (h == 24 and mi == 0) else None


def _dia_n(tok):
    """Día de la semana 0-6 de un token, o None. Las abreviaturas inglesas de dos letras solo valen
    escritas como en OpenStreetMap («Mo», «Su»): «su» y «tu» en minúscula son palabras del español."""
    t = tok.strip(". ")
    if len(t) == 2 and not (t[0].isupper() and t[1].islower()):
        return None
    return _DIA_A_N.get(t.lower())


def horas_semana(horario):
    """Horas abiertas en una semana normal a partir del horario de la ficha. Entiende el formato de
    OpenStreetMap («Mo-Fr 09:00-14:00,16:00-20:00; Sa 10:00-14:00»), el de schema.org y el castellano
    corriente («Lunes a viernes de 9:00 a 20:00», «L-V 9-14 y 16-20»). -> {"horas", "dias", "sabado",
    "domingo", "dias_supuestos"} o None si no se entiende: un horario ilegible no es un horario corto.
    Si no dice qué días, se cuenta de lunes a viernes y se marca dias_supuestos."""
    crudo = comun.sin_tildes(str(horario or "")).strip()
    if not crudo:
        return None
    agenda, sin_dias = {}, []

    def cerrar(dias, tramos, cerrado):
        if cerrado and dias:
            for d in dias:
                agenda[d] = []
        elif tramos and dias:
            for d in dias:
                agenda[d] = list(tramos)
        elif tramos:
            sin_dias.extend(tramos)

    for trozo in re.split(r"[;\n|]", crudo):
        if _RX_EPOCA.search(trozo):
            continue
        dias, tramos, cerrado = [], [], False
        for m in _RX_HORARIO.finditer(trozo):
            tipo, txt = m.lastgroup, m.group(0)
            if tipo == "siempre":
                for d in range(7):
                    agenda[d] = [(0, 1440)]
                dias, tramos, cerrado = [], [], False
            elif tipo in ("rango", "dia", "letras", "letra"):
                if tipo == "letra":
                    nuevos = [_LETRA_A_N[txt.lower()]] if txt.isupper() else None
                elif tipo == "letras":
                    letras = re.findall(r"[a-zA-Z]", txt)
                    a, b = _LETRA_A_N.get(letras[0].lower()), _LETRA_A_N.get(letras[-1].lower())
                    nuevos = None if a is None or b is None else [(a + i) % 7 for i in range((b - a) % 7 + 1)]
                elif tipo == "rango":
                    extremos = re.findall(r"\b" + _RX_DIA + r"\b", txt, re.I)
                    a, b = _dia_n(extremos[0]), _dia_n(extremos[-1])
                    nuevos = None if a is None or b is None else [(a + i) % 7 for i in range((b - a) % 7 + 1)]
                else:
                    a = _dia_n(txt)
                    nuevos = None if a is None else [a]
                if nuevos is None:
                    continue
                if tramos or cerrado:                     # empieza otro grupo de días dentro del mismo trozo
                    cerrar(dias, tramos, cerrado)
                    dias, tramos, cerrado = [], [], False
                dias.extend(d for d in nuevos if d not in dias)
            elif tipo == "hora":
                partes = re.split(_RX_HASTA, txt, maxsplit=1, flags=re.I)
                ini, fin = (_minutos(partes[0]), _minutos(partes[-1])) if len(partes) == 2 else (None, None)
                if ini is None or fin is None or ini == fin:
                    continue
                tramos.append((ini, fin if fin > ini else fin + 1440))
            elif tipo == "cerrado":
                cerrado = True
        cerrar(dias, tramos, cerrado)
    supuestos = not agenda and bool(sin_dias)      # horas sin decir qué días: de lunes a viernes, y se marca
    if supuestos:
        for d in range(5):
            agenda[d] = list(sin_dias)

    minutos, abiertos = 0, []
    for d in range(7):
        total, fin_prev = 0, -1
        for ini, fin in sorted(agenda.get(d) or []):
            ini = max(ini, fin_prev)
            if fin > ini:
                total += fin - ini
                fin_prev = fin
        total = min(total, 1440)
        if total:
            abiertos.append(d)
            minutos += total
    if not minutos:
        return None
    return {"horas": round(minutos / 60.0, 1), "dias": len(abiertos), "sabado": 5 in abiertos, "domingo": 6 in abiertos,
            "dias_supuestos": supuestos}


def _origen_cifra(ficha, campo):
    """-> (fuente, url) de la procedencia que respalda el valor actual de una cifra; ("", "") si no hay."""
    proc = ficha.get("procedencia") if isinstance(ficha.get("procedencia"), dict) else {}
    valor = ficha.get(campo)
    ents = [e for e in proc.get(campo) or [] if isinstance(e, dict) and e.get("valor") == valor]
    if not ents:
        return "", ""
    e = max(ents, key=lambda e: (_num(e.get("confianza"), 0.0) or 0.0, str(e.get("fecha") or "")))
    return str(e.get("fuente") or ""), str(e.get("url") or "")


def plataforma_resenas(ficha):
    """En qué sitio se contaron las reseñas: google | habitissimo | web | "" (no se sabe)."""
    fuente, url = _origen_cifra(ficha, "resenas")
    host = (_host(url) or "").lower()
    if fuente == "habitissimo" or "habitissimo." in host:
        return "habitissimo"
    if re.search(r"(^|\.)google\.[a-z.]+$|(^|\.)goo\.gl$|maps\.app\.goo\.gl$", host):
        return "google"
    if fuente == "web":
        return "web"
    return ""


def _host(url):
    m = re.match(r"^[a-z][a-z0-9+.-]*://([^/?#:]+)", str(url or "").strip(), re.I)
    return m.group(1) if m else ""


def _entero(ficha, campo):
    v = comun.a_cifra(ficha.get(campo))
    return None if v is None else int(v)


def _tramo(valor, cortes, ultimo=1.0):
    for corte, v in cortes:
        if valor <= corte:
            return v
    return ultimo


def _de_donde(fuente):
    """De dónde sale una cifra, dicho en llano para ponerlo entre paréntesis ('' si no se sabe decir)."""
    return {"web": "según su web", "manual": "apuntado a mano", "habitissimo": "en Habitissimo",
            "datos_abiertos": "según el registro público"}.get(fuente, "")


def grupos_resenas(fichas):
    """Mediana de reseñas por (plataforma, categoría) para los grupos con al menos VOL_MIN_GRUPO fichas
    con el dato. Es lo que permite medir «muchas» respecto a los negocios parecidos de esta búsqueda."""
    cubos = {}
    for f in fichas:
        n = _entero(f, "resenas")
        cat = _plano(f.get("categoria"))
        if n is None or not cat:
            continue
        cubos.setdefault((plataforma_resenas(f), cat), []).append(n)
    out = {}
    for k, vals in cubos.items():
        if len(vals) >= VOL_MIN_GRUPO:
            vals.sort()
            mitad = len(vals) // 2
            out[k] = vals[mitad] if len(vals) % 2 else (vals[mitad - 1] + vals[mitad]) / 2.0
    return out


def _miles(n):
    return ("%d" % n) if n < 10000 else ("{:,}".format(n).replace(",", "."))


def calcular_volumen(ficha, grupos=None):
    """Volumen de llamadas PROBABLE, por lo que se ve desde fuera. -> (valor 0-1, razones [(texto, signo)],
    datos). Reseñas (lo que más pesa, por tramos y, si hay grupo, respecto a su categoría), recepción (sin ella
    suma, con ella es neutra; a falta del dato, móvil suma y fijo es neutro), equipo o plazas, y horario. Lo que no consta entra con
    VOL_NEUTRO. Son señales, no medidas: ninguna frase dice cuántas llamadas recibe ni que pierda alguna."""
    partes, razones, conocidas = {}, [], []

    # --- reseñas
    n = _entero(ficha, "resenas")
    if n is not None:
        plat = plataforma_resenas(ficha)
        cortes = TRAMOS_RESENAS.get(plat, TRAMOS_RESENAS["defecto"])
        tramo = sum(1 for c in cortes if n >= c)
        relativo = ""
        mediana = (grupos or {}).get((plat, _plano(ficha.get("categoria"))))
        if mediana:
            ratio = n / float(mediana)
            if ratio >= VOL_RATIO_SUBE and tramo < len(cortes):
                tramo += 1
                relativo = ", más del doble de lo normal en su categoría aquí"
            elif ratio <= VOL_RATIO_BAJA and tramo > 0:
                tramo -= 1
                relativo = ", menos de la mitad de lo normal en su categoría aquí"
        partes["resenas"] = VALOR_TRAMO_RESENAS[tramo]
        conocidas.append("resenas")
        donde = ETIQUETA_PLATAFORMA.get(plat, "")
        razones.append(("%s (%s%s%s): %s." % (NOMBRE_TRAMO_RESENAS[tramo], _miles(n), " " + donde if donde else "",
                                             relativo, LECTURA_TRAMO_RESENAS[tramo]),
                        1 if tramo >= 2 else (-1 if tramo == 0 else 0)))

    # --- recepción: dato directo o, si no lo hay, el teléfono fijo como pista floja
    rec = ficha.get("recepcion")
    if rec is True or rec is False:
        partes["recepcion"] = VOL_RECEPCION_SI if rec else VOL_RECEPCION_NO
        conocidas.append("recepcion")
        fuente, _ = _origen_cifra(ficha, "recepcion")
        if rec:
            razones.append(("Tiene a alguien en recepción (%s): ni suma ni resta, si la tiene es que le hace falta."
                            % (_de_donde(fuente) or "consta en la ficha"), 0))
        else:
            razones.append(("No tiene a nadie en recepción (%s): el teléfono lo coge el dueño, que es quien decide."
                            % (_de_donde(fuente) or "consta en la ficha"), 1))
    elif str(ficha.get("telefono") or "").strip() and str(ficha.get("telefono_tipo") or "") == "fijo":
        partes["recepcion"] = VOL_FIJO
        conocidas.append("fijo")
        razones.append((RAZON_FIJO, 0))
    elif str(ficha.get("telefono") or "").strip() and str(ficha.get("telefono_tipo") or "") == "movil":
        partes["recepcion"] = VOL_MOVIL
        conocidas.append("movil")
        razones.append((RAZON_MOVIL, 1))

    # --- equipo (profesionales) o, a falta de eso, plazas
    prof, plazas = _entero(ficha, "profesionales"), _entero(ficha, "plazas")
    if prof is not None and prof >= 1:
        partes["equipo"] = _tramo(prof, TRAMOS_EQUIPO)
        conocidas.append("profesionales")
        donde = _de_donde(_origen_cifra(ficha, "profesionales")[0])
        if prof >= 4:
            razones.append(("%s (%d%s): suele haber más citas que coger."
                            % ("Equipo grande" if prof >= 8 else "Varios profesionales", prof, ", " + donde if donde else ""), 1))
        elif prof == 1:
            razones.append(("Consta una sola persona atendiendo%s." % (" (%s)" % donde if donde else ""), -1))
        else:
            razones.append(("Constan %d profesionales%s." % (prof, " (%s)" % donde if donde else ""), 0))
    elif plazas is not None and plazas >= 1:
        partes["equipo"] = _tramo(plazas, TRAMOS_PLAZAS)
        conocidas.append("plazas")
        donde = _de_donde(_origen_cifra(ficha, "plazas")[0])
        if plazas >= 60:
            razones.append(("Local grande (%d plazas%s): suele mover muchas reservas." % (plazas, ", " + donde if donde else ""), 1))
        else:
            razones.append(("Local de %d plazas%s." % (plazas, " (%s)" % donde if donde else ""), 0 if plazas >= 20 else -1))

    # --- horario
    h = horas_semana(ficha.get("horario"))
    if h:
        partes["horario"] = _tramo(h["horas"], TRAMOS_HORAS)
        conocidas.append("horario")
        horas = ("%g" % round(h["horas"])).replace(".", ",")
        finde = "" if h["dias_supuestos"] else (", abre sábados y domingos" if h["sabado"] and h["domingo"]
                                                 else ", abre sábados" if h["sabado"] else "")
        if partes["horario"] >= 0.8:
            razones.append(("Horario %s (%s h a la semana%s): muchas horas atendiendo."
                            % ("muy amplio" if partes["horario"] >= 1.0 else "amplio", horas, finde), 1))
        elif partes["horario"] <= 0.2:
            razones.append(("Horario corto (%s h a la semana)." % horas, -1))

    valor = sum(peso * partes.get(k, VOL_NEUTRO) for k, peso in VOL_PARTES.items()) / float(sum(VOL_PARTES.values()))
    falta = ""                                  # lo que no se ha podido mirar se dice siempre
    if not conocidas:
        falta = "Sin datos de volumen (reseñas, recepción, equipo, horario): míralo antes de ir."
    elif "resenas" not in conocidas:
        falta = "No consta cuántas reseñas tiene: míralo antes de ir."
    if falta:
        razones.append((falta, 0))
    return _clamp(valor), razones, {"conocidas": conocidas, "partes": partes, "falta": falta,
                                    "horas_semana": h["horas"] if h else None}


def volumen_activo(negocio):
    """¿Cuenta el volumen en la puntuación? Solo si negocio.md > pesos trae "volumen" con más de 0."""
    pn = (negocio or {}).get("pesos")
    v = _num(pn.get("volumen")) if isinstance(pn, dict) else None
    return (v if v is not None else PESO_VOLUMEN_DEFECTO) > 0


def oferta_habla_de_telefono(negocio):
    """¿La oferta de negocio.md es de las que viven del teléfono (agente de llamadas, recepción, centralita)?
    Solo sirve para avisar de que el criterio de volumen está apagado; no cambia nada sola."""
    texto = _plano(" ".join(str((negocio or {}).get(k) or "") for k in ("oferta", "cliente_ideal")))
    return any(p in texto for p in PALABRAS_OFERTA_TELEFONO)


# ===========================================================================
# Siguiente proyecto: ¿cabe después un proyecto mayor?
# ===========================================================================

def proyecto_activo(negocio):
    """¿Se calcula la nota de siguiente proyecto? Con "proyecto": true en negocio.md, o si pesos.proyecto > 0."""
    n = negocio or {}
    pn = n.get("pesos") if isinstance(n.get("pesos"), dict) else {}
    return n.get("proyecto") is True or str(n.get("proyecto")).lower() in ("si", "sí", "true", "1") \
        or (_num(pn.get("proyecto")) or 0) > 0


def _lista_txt(ficha, campo):
    v = ficha.get(campo)
    return [str(x).strip() for x in v if str(x).strip()] if isinstance(v, list) else []


def calcular_proyecto(ficha, tabla=None, hoy=None, grupos=None):
    """¿Cabe en este negocio, después de la primera venta, un proyecto mayor (unos 5.000 €) metiendo IA en
    otros procesos? -> {"proyecto": 0-100, "proyecto_razones": [...], "proyecto_desglose": {...},
    "proyecto_falta": [...]}. Mira cuatro cosas: tamaño (gente y locales: hay dinero y hay volumen),
    procesos con volumen a la vista (dónde quitaría horas), base digital (algo sobre lo que integrar) y si está
    invirtiendo. Lo que no consta entra con PRO_NEUTRO y sale en «proyecto_falta»: es lo que hay que preguntar
    dentro. Son señales vistas desde fuera o apuntadas a mano; no dicen que el negocio lo quiera ni lo necesite."""
    tabla = tabla or TABLA_SENALES
    hoy = hoy or datetime.date.today()
    partes, razones, falta, topes = {}, [], [], []
    evals = [evaluar_senal(s, tabla, hoy) for s in ficha.get("senales") or [] if isinstance(s, dict) and s.get("senal")]
    bases = {e["base"]: e for e in evals if not e["caducada"] and e["factor"] > 0}
    aud = ficha.get("auditoria_web") if isinstance(ficha.get("auditoria_web"), dict) else {}

    # --- tamaño: gente y locales
    emp, prof, plazas = _entero(ficha, "empleados"), _entero(ficha, "profesionales"), _entero(ficha, "plazas")
    personas, campo_p = (emp, "empleados") if emp is not None and emp >= 1 else ((prof, "profesionales") if prof else (None, ""))
    propias = len(ficha.get("sedes_misma_empresa") or [])
    hermanas = len(ficha.get("posible_hermana") or [])
    sedes = _entero(ficha, "sedes") or (1 + propias if propias else None)
    autonomo = ficha.get("es_persona_fisica") is True
    if personas is not None:
        v = _tramo(personas, TRAMOS_PERSONAS, PRO_MAS_DE_50)
        fuente_p, url_p = _origen_cifra(ficha, campo_p)
        donde = "según LinkedIn" if "linkedin." in _host(url_p).lower() else _de_donde(fuente_p)
        rango = rango_empleados(ficha.get("empleados_rango")) if campo_p == "empleados" else None
        cuantas = ("entre %d y %d personas" % rango) if rango else \
            "%s%d %s" % ("al menos " if campo_p == "profesionales" else "", personas, "persona" if personas == 1 else "personas")
        if personas >= 10:
            razones.append(("Trabajan %s%s: hay tamaño para un proyecto mayor." % (cuantas, ", " + donde if donde else ""), 1))
        elif personas >= 5:
            razones.append(("Trabajan %s%s: tamaño medio." % (cuantas, ", " + donde if donde else ""), 1))
        elif personas == 1:
            razones.append(("Consta una sola persona%s: un proyecto de ese tamaño le queda grande." % (" (%s)" % donde if donde else ""), -1))
        else:
            razones.append(("Trabajan %s%s: negocio pequeño." % (cuantas, ", " + donde if donde else ""), -1))
        partes["tamano"] = v
    elif plazas is not None and plazas >= 60:
        partes["tamano"] = 0.8 if plazas >= 150 else 0.6
        razones.append(("Local de %d plazas: por tamaño no es pequeño." % plazas, 1))
    elif autonomo:
        partes["tamano"] = PRO_AUTONOMO
        razones.append(("Es autónomo y no consta más equipo: un proyecto de ese tamaño puede quedarle grande.", -1))
    elif ficha.get("es_persona_fisica") is False:
        partes["tamano"] = PRO_SOCIEDAD
    if emp is None or emp < 1:              # lo que sale de la web es un mínimo: el dato de verdad se pregunta dentro
        falta.append("cuánta gente trabaja ahí")
    if sedes and sedes >= 2:
        partes["tamano"] = _clamp(partes.get("tamano", PRO_NEUTRO) + PRO_BONUS_SEDES)
        razones.append(("Tiene %d locales de la misma empresa: lo que funcione en uno se repite en los demás." % sedes, 1))
    elif not propias and hermanas >= PRO_CADENA_DESDE and not _entero(ficha, "sedes"):
        marca = _marca_de(ficha)
        topes.append((TOPE_PRO_CADENA, "Parece un local de una cadena%s: estas decisiones suelen tomarse en la central."
                      % (" (%s)" % _corta(marca, 30) if marca else "")))
    if autonomo and personas is not None and personas <= 1:
        topes.append((TOPE_PRO_AUTONOMO, ""))

    # --- procesos con volumen a la vista (y los apuntados desde dentro)
    n_proc, miro_algo = 0.0, bool(aud) or bool(evals)
    apuntados = _lista_txt(ficha, "procesos")
    if apuntados:
        n_proc += 1.5 * len(apuntados)
        razones.append(("Visto desde dentro: %s." % _corta("; ".join(apuntados), 110), 1))
    if "sin_reservas" in bases or (aud.get("reservas") is False):
        n_proc += 1
        razones.append(("Las citas se piden llamando: es un proceso con volumen.", 1))
    n_res = _entero(ficha, "resenas")
    if n_res is not None:
        miro_algo = True
        v_res, r_res, _ = calcular_volumen({"resenas": n_res, "procedencia": ficha.get("procedencia"), "categoria": ficha.get("categoria")}, grupos)
        if v_res > PRO_NEUTRO + 0.1:
            n_proc += 1
            razones.append(("Mucho movimiento de clientes (%s reseñas)." % _miles(n_res), 1))
    if "resenas_sin_responder" in bases:
        n_proc += 1
        razones.append(("Tiene reseñas sin contestar: la atención al cliente se le acumula.", 1))
    if "plataforma_ecommerce" in bases or "catalogo_tamano" in bases:
        n_proc += 1
        razones.append(("Vende online: pedidos, catálogo y consultas son procesos repetidos.", 1))
    canales = sum(1 for k in ("telefono", "whatsapp", "email") if str(ficha.get(k) or "").strip())
    if canales >= 3:
        n_proc += 0.5
        razones.append(("Atiende por teléfono, WhatsApp y correo: varias bandejas a la vez.", 0))
    if personas is not None and personas >= 4:
        n_proc += 0.5
    if miro_algo or apuntados or canales >= 3:
        partes["procesos"] = VALOR_N_PROCESOS[min(int(n_proc), len(VALOR_N_PROCESOS) - 1)]
    if not apuntados:
        falta.append("qué hacen a mano que se repita (presupuestos, recordatorios, facturas, pedidos)")

    # --- base digital: algo sobre lo que integrar
    programas = _lista_txt(ficha, "programas")
    tiene_web = bool(ficha.get("dominio") or ficha.get("web")) and not comun.es_agregador(ficha.get("web") or ficha.get("dominio") or "")
    herramientas = []
    cms = aud.get("cms") if isinstance(aud.get("cms"), dict) else {}
    if cms.get("nombre"):
        herramientas.append(str(cms["nombre"]))
    if aud.get("reservas") is True:
        herramientas.append("reserva online")
    if isinstance(aud.get("medicion"), list) and aud["medicion"]:
        herramientas.append("analítica")
    email = str(ficha.get("email") or "")
    correo_propio = bool(email) and not comun.es_correo_gratuito(email)
    if tiene_web or programas or "sin_web" in bases or aud:
        v = (0.3 if tiene_web else 0.0) + (0.2 if correo_propio else 0.0) + min(0.3, 0.15 * len(herramientas)) \
            + (0.3 if programas else 0.0) + (0.05 if ficha.get("redes") else 0.0)
        partes["base"] = _clamp(max(v, 0.1))
        if programas:
            razones.append(("Trabaja con %s: hay un programa sobre el que integrar." % _corta(", ".join(programas), 60), 1))
        elif herramientas:
            razones.append(("Ya usa herramientas (%s): hay base sobre la que integrar." % _corta(", ".join(herramientas), 60), 1))
        elif not tiene_web:
            razones.append(("No consta web propia: antes de integrar nada habría que montar lo básico.", -1))
    if not programas:
        falta.append("qué programa usan para la agenda, los clientes o la facturación")

    # --- momento: está invirtiendo o creciendo
    activas = [bases[b] for b in SENALES_DE_INVERSION if b in bases]
    if activas:
        partes["momento"] = 1.0 if len(activas) >= 2 else 0.8
        mejor = max(activas, key=lambda e: e["eff"])
        razones.append(("Está invirtiendo o creciendo: %s%s." % (mejor["etiqueta"], " (hace %d días)" % mejor["edad"] if mejor["edad"] is not None else ""), 1))

    valor = sum(peso * partes.get(k, PRO_NEUTRO) for k, peso in PRO_PARTES.items()) / float(sum(PRO_PARTES.values()))
    total = 100.0 * _clamp(valor)
    avisos = []
    if ficha.get("no_contactar"):
        total, avisos = 0.0, ["No se contacta."]
    else:
        alerta = [e for e in evals if e["tipo"] == "alerta" and not e["caducada"]]
        if alerta:
            total = min(total, TOPE_ALERTA)
            avisos.append("Aviso: %s." % alerta[0]["etiqueta"])
        if str(ficha.get("estado_ficha") or "") == "posible_cierre":
            total = min(total, TOPE_CIERRE)
            avisos.append("Puede haber cerrado.")
        for tope, texto in topes:
            total = min(total, tope)
            if texto:
                avisos.append(texto)
    orden = sorted(razones, key=lambda r: -abs(r[1]))
    return {"proyecto": int(round(total)),
            "proyecto_razones": (avisos + [t for t, _ in orden])[:7],
            "proyecto_desglose": {k: round(100 * PRO_PARTES[k] * partes.get(k, PRO_NEUTRO), 1) for k in PRO_PARTES},
            "proyecto_falta": falta}


# ===========================================================================
# Aprendizaje
# ===========================================================================

def ruta_aprendizaje():
    return comun.ruta("aprendizaje.json")


def _aprendizaje_vacio():
    return {"version": 1, "activo": True, "limite": LIMITE_AJUSTE, "actualizado": "", "valoraciones": 0,
            "positivas": 0, "negativas": 0, "fuentes": {}, "senales": {}, "manual": {"fuentes": {}, "senales": {}},
            "historial": []}


def cargar_aprendizaje():
    """leads/aprendizaje.json o uno vacío. Nunca lanza."""
    try:
        p = ruta_aprendizaje()
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                base = _aprendizaje_vacio()
                base.update(d)
                base["manual"] = dict({"fuentes": {}, "senales": {}}, **(d.get("manual") or {}))
                return base
    except (OSError, ValueError):
        pass
    return _aprendizaje_vacio()


def guardar_aprendizaje(ap):
    p = ruta_aprendizaje()
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(ap, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)


def _clase_estado(estado):
    e = str(estado or "").strip().upper()
    if e in POSITIVOS:
        return 1
    if e in NEGATIVOS:
        return -1
    return 0


def _idx_pipeline(filas):
    idx = {}
    for fila in filas or []:
        for k in ("id", "ficha_id", "id_ficha", "lead_id"):
            if fila.get(k):
                idx[fila[k]] = fila
                break
    return idx


def calcular_aprendizaje(fichas, pipeline, previo=None, hoy=None):
    """Ajusta por fuente y por señal a partir de los resultados del pipeline. Acotado y sin tocar lo
    apuntado a mano. Devuelve el dict nuevo (el previo se guarda en «historial» para poder revertir)."""
    previo = previo or _aprendizaje_vacio()
    idx = _idx_pipeline(pipeline)
    por_fuente, por_senal = {}, {}
    pos = neg = 0
    for f in fichas:
        fila = idx.get(f.get("id"))
        if not fila:
            continue
        c = _clase_estado(fila.get("estado"))
        if not c:
            continue
        pos += c > 0
        neg += c < 0
        fuentes = {str(x) for x in (f.get("fuentes") or []) if x}
        senales = {nombre_base(s.get("senal")) for s in f.get("senales") or [] if isinstance(s, dict) and s.get("senal")}
        for k, conj in ((por_fuente, fuentes), (por_senal, senales)):
            for n in conj:
                a_r = k.setdefault(n, [0, 0])
                a_r[0 if c > 0 else 1] += 1
    nuevo = {k: previo[k] for k in ("version", "limite", "manual") if k in previo}
    nuevo = dict(_aprendizaje_vacio(), **nuevo)
    nuevo["activo"] = previo.get("activo", True)
    nuevo["actualizado"] = hoy or comun.hoy()
    nuevo["valoraciones"], nuevo["positivas"], nuevo["negativas"] = pos + neg, pos, neg
    nuevo["muestras"] = {"fuentes": {k: {"si": v[0], "no": v[1]} for k, v in sorted(por_fuente.items())},
                         "senales": {k: {"si": v[0], "no": v[1]} for k, v in sorted(por_senal.items())}}
    fu, se = {}, {}
    if pos + neg >= MIN_VALORACIONES:
        for n, (a, r) in por_fuente.items():
            if a + r >= MIN_MUESTRAS_FUENTE:
                tasa = (a - r) / float(a + r)
                if tasa >= UMBRAL_TASA_FUENTE:
                    fu[n] = DELTA_FUENTE_SI
                elif tasa <= -UMBRAL_TASA_FUENTE:
                    fu[n] = DELTA_FUENTE_NO
        for n, (a, r) in por_senal.items():
            if a - r >= UMBRAL_DIF_SENAL:
                se[n] = DELTA_SENAL_SI
            elif r - a >= UMBRAL_DIF_SENAL:
                se[n] = DELTA_SENAL_NO
    nuevo["fuentes"], nuevo["senales"] = fu, se
    snap = {k: v for k, v in previo.items() if k != "historial"}
    nuevo["historial"] = (list(previo.get("historial") or []) + [snap])[-MAX_HISTORIAL:]
    return nuevo


def revertir_aprendizaje(actual):
    """Vuelve a la versión anterior. -> dict o None si no hay historial."""
    h = list(actual.get("historial") or [])
    if not h:
        return None
    ant = h.pop()
    ant = dict(_aprendizaje_vacio(), **ant)
    ant["historial"] = h
    return ant


def ajuste_aprendizaje(ficha, ap, evals=None):
    """-> (puntos -15..+15, [razon]). Fuente: media de los deltas de sus fuentes; señales: suma. Los
    apuntes manuales cuentan igual. Tope +-limite."""
    if not ap or not ap.get("activo", True):
        return 0.0, []
    fu = dict(ap.get("fuentes") or {})
    fu.update((ap.get("manual") or {}).get("fuentes") or {})
    se = dict(ap.get("senales") or {})
    se.update((ap.get("manual") or {}).get("senales") or {})
    if not fu and not se:
        return 0.0, []
    d_f = [fu[x] for x in {str(x) for x in ficha.get("fuentes") or []} if x in fu]
    media_f = sum(d_f) / len(d_f) if d_f else 0.0
    bases = {nombre_base(s.get("senal")) for s in ficha.get("senales") or [] if isinstance(s, dict)}
    d_s = {b: se[b] for b in bases if b in se}
    total = media_f + sum(d_s.values())
    lim = _num(ap.get("limite"), LIMITE_AJUSTE) or LIMITE_AJUSTE
    total = max(-lim, min(lim, total))
    if abs(total) < 1e-9:
        return 0.0, []
    causas = []
    if media_f:
        causas.append("sus fuentes (%s)" % ", ".join(sorted(x for x in ficha.get("fuentes") or [] if x in fu)))
    if d_s:
        causas.append("las señales %s" % ", ".join(sorted(d_s)))
    razon = "%s%d puntos por lo que has ganado o perdido antes con %s." % ("+" if total > 0 else "-", round(abs(total) * 100), " y ".join(causas))
    return total * 100.0, [razon]


# ===========================================================================
# Puntuación de una ficha y de todas
# ===========================================================================

def _pesos(negocio):
    """Pesos de negocio.md repartidos sobre 100. «volumen» vale 0 (apagado) si no se pide."""
    p = dict(PESOS_DEFECTO, volumen=PESO_VOLUMEN_DEFECTO, proyecto=PESO_PROYECTO_DEFECTO)
    pn = negocio.get("pesos")
    if isinstance(pn, dict):
        for k in p:
            v = _num(pn.get(k))
            if v is not None and v >= 0:
                p[k] = v
    s = sum(p.values())
    if s <= 0:
        p = dict(PESOS_DEFECTO, volumen=PESO_VOLUMEN_DEFECTO, proyecto=PESO_PROYECTO_DEFECTO)
        s = float(sum(p.values()))
    return {k: 100.0 * v / s for k, v in p.items()}


def _razon_senal(ev):
    txt = ev["etiqueta"][:1].upper() + ev["etiqueta"][1:]
    if ev["valor"] and _plano(ev["valor"]) != _plano(ev["etiqueta"]) and not re.fullmatch(r"\d+", ev["valor"]):
        txt += ": " + _corta(ev["valor"], 80)
    if ev["tipo"] == "momento" and ev["edad"] is not None:
        txt += " (hace %d días)" % ev["edad"]
    pref = "Señal fuerte" if ev["fuerte"] else "Señal"
    return "%s: %s." % (pref, txt.rstrip("."))


def puntuar_ficha(ficha, ctx=None):
    """Puntúa UNA ficha sin modificarla. ctx (todo opcional): negocio, tabla, aprendizaje, hoy (date).
    Devuelve los campos a escribir: puntuacion, razones, puntuacion_desglose, apertura, apertura_senal,
    apertura_evidencia. El tope por marca se aplica después, en puntuar_fichas."""
    ctx = ctx or {}
    negocio = ctx.get("negocio") or {}
    tabla = ctx.get("tabla") or TABLA_SENALES
    hoy = ctx.get("hoy") or datetime.date.today()
    pesos = _pesos(negocio)
    if ficha.get("no_contactar"):
        motivo = str(ficha.get("no_contactar_motivo") or "está en la lista de exclusión")
        return {"puntuacion": 0, "razones": ["No se contacta: %s." % _corta(motivo, 80)],
                "puntuacion_desglose": {"encaje": 0.0, "senales": 0.0, "alcanzable": 0.0, "cercania": 0.0,
                                        "volumen": 0.0, "proyecto": 0.0, "aprendizaje": 0.0},
                "apertura": "", "apertura_senal": "", "apertura_evidencia": ""}

    importan = {nombre_base(x) for x in negocio.get("senales_que_importan") or []} or None
    evals = [evaluar_senal(s, tabla, hoy, importan) for s in ficha.get("senales") or [] if isinstance(s, dict) and s.get("senal")]
    v_enc, r_enc, _ = calcular_encaje(ficha, negocio)
    v_sen, n_fuertes = combinar_senales(evals)
    v_alc, r_alc = calcular_alcanzable(ficha)
    v_cer, r_cer, _ = calcular_cercania(ficha, negocio)
    p_enc, p_sen, p_alc, p_cer = (pesos["encaje"] * v_enc, pesos["senales"] * v_sen,
                                  pesos["alcanzable"] * v_alc, pesos["cercania"] * v_cer)
    p_vol, r_vol, falta_vol = 0.0, [], ""
    if pesos["volumen"] > 0:               # apagado (peso 0): ni puntos ni frases
        v_vol, r_vol, d_vol = calcular_volumen(ficha, ctx.get("grupos_resenas"))
        p_vol = pesos["volumen"] * v_vol
        falta_vol = d_vol["falta"]
    pro, p_pro = None, 0.0
    if proyecto_activo(negocio):           # nota aparte; solo suma a la principal si pesos.proyecto > 0
        pro = calcular_proyecto(ficha, tabla, hoy, ctx.get("grupos_resenas"))
        p_pro = pesos["proyecto"] * pro["proyecto"] / 100.0
    p_apr, r_apr = ajuste_aprendizaje(ficha, ctx.get("aprendizaje"))
    total = p_enc + p_sen + p_alc + p_cer + p_vol + p_pro + p_apr
    topes = []
    alerta = [e for e in evals if e["tipo"] == "alerta" and not e["caducada"]]
    estado = str(ficha.get("estado_ficha") or "activa")
    if alerta:
        total = min(total, TOPE_ALERTA)
        topes.append("Aviso: %s; no merece la pena." % alerta[0]["etiqueta"])
    if estado == "caducada":
        total = min(total, TOPE_CADUCADA)
        topes.append("El dato tiene más de 180 días: hay que reverificarlo.")
    elif estado == "posible_cierre":
        total = min(total, TOPE_CIERRE)
        topes.append("Puede haber cerrado: compruébalo antes de ir.")
    puntuacion = int(round(_clamp(total, 0, 100)))

    # razones: avisos, mejores señales, encaje, alcanzable, cercanía (cada una, una frase corta)
    razones = list(topes)
    con = ficha.get("conocido") if isinstance(ficha.get("conocido"), dict) else None
    if con and con.get("contacto"):         # lista de cercanía: no da puntos, pero es lo primero que hay que saber
        razones.append("Está en tu lista de cercanía: %s (%s)." % (_corta(con["contacto"], 50), con.get("relacion") or "le conoces"))
    # volumen (si está encendido): primero lo que dice algo, a favor o en contra; lo neutro, al final
    vol_orden = sorted((r for r in r_vol if r[0] != falta_vol), key=lambda r: -abs(r[1]))
    razones.extend(t for t, sg in vol_orden[:1] if sg != 0)
    con_peso = sorted((e for e in evals if e["tipo"] != "alerta" and e["eff"] > 0), key=lambda e: -e["eff"])
    for e in con_peso[:2]:
        razones.append(_razon_senal(e))
    if n_fuertes >= 2:
        razones.append("Dos señales fuertes y recientes a la vez: pesan más que varias débiles.")
    razones.extend(t for t, sg in vol_orden[:3])
    if falta_vol:
        razones.append(falta_vol)
    razones.extend(t for t, sg in r_enc if sg < 0)
    razones.extend(t for t, sg in r_enc if sg >= 0)
    if r_cer:
        razones.append(r_cer[0])
    razones.extend(t for t, sg in r_alc if sg >= 0)
    razones.extend(t for t, sg in r_alc if sg < 0)
    razones.extend(r_apr)
    if pro and pesos["proyecto"] > 0 and pro["proyecto"] >= UMBRAL_PROYECTO_ALTO:
        razones.append("Después puede caber un proyecto mayor (%d de 100)." % pro["proyecto"])
    if not con_peso:
        razones.append("No hay ninguna señal de «por qué ahora».")
    if any(t == RAZON_FIJO for t, _ in r_vol):          # ya lo dice el volumen: no se repite en «alcanzable»
        razones = [r for r in razones if r != "Tiene teléfono fijo publicado."]
    vistas, finales = set(), []
    for r in razones:
        if r not in vistas:
            vistas.add(r)
            finales.append(r)
    frase, ev = frase_apertura(ficha, evals)
    extra_pro = pro or {}
    return {**extra_pro, "puntuacion": puntuacion, "razones": finales[:MAX_RAZONES + (2 if r_vol else 0) + (1 if con else 0)],
            "puntuacion_desglose": {"encaje": round(p_enc, 1), "senales": round(p_sen, 1), "alcanzable": round(p_alc, 1),
                                    "cercania": round(p_cer, 1), "volumen": round(p_vol, 1), "proyecto": round(p_pro, 1),
                                    "aprendizaje": round(p_apr, 1)},
            "apertura": frase, "apertura_senal": ev["base"] if ev else "",
            "apertura_evidencia": ev["evidencia"] if ev else ""}


def _grupos_marca(fichas):
    """Unión de: marca que ya puso fusionar, mismo dominio, posible_hermana y mismo nombre distintivo
    (>= 5 letras). -> lista de listas de posiciones con >= 2 fichas."""
    padre = list(range(len(fichas)))

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    def unir(a, b):
        ra, rb = raiz(a), raiz(b)
        if ra != rb:
            padre[rb] = ra

    claves = {}
    por_id = {f.get("id"): i for i, f in enumerate(fichas) if f.get("id")}
    for i, f in enumerate(fichas):
        ks = []
        if _marca_de(f):
            ks.append("m:" + _plano(_marca_de(f)))
        if f.get("dominio") and not comun.es_agregador(f["dominio"]):
            ks.append("d:" + f["dominio"])
        try:
            core, dist = comun.norm_nombre(f.get("nombre") or "")
        except Exception:
            core, dist = "", ""
        if dist and len(dist) >= 5:
            ks.append("n:" + dist)
        for k in ks:
            if k in claves:
                unir(claves[k], i)
            else:
                claves[k] = i
        for h in f.get("posible_hermana") or []:
            if h in por_id:
                unir(i, por_id[h])
    grupos = {}
    for i in range(len(fichas)):
        grupos.setdefault(raiz(i), []).append(i)
    return [g for g in grupos.values() if len(g) > 1]


def aplicar_tope_marca(fichas, tope):
    """Dentro de cada marca se quedan las `tope` mejores; las demás bajan a TOPE_MARCA_PUNTOS como
    mucho y se marcan fuera_por_tope. -> nº de fichas rebajadas."""
    for f in fichas:
        f["fuera_por_tope"] = False
    try:
        tope = int(tope or 0)
    except (TypeError, ValueError):
        tope = 0
    if tope <= 0:
        return 0
    n = 0
    for g in _grupos_marca(fichas):
        orden = sorted(g, key=lambda i: (-(fichas[i].get("puntuacion") or 0), str(fichas[i].get("id"))))
        for i in orden[tope:]:
            f = fichas[i]
            f["fuera_por_tope"] = True
            f["puntuacion"] = min(f.get("puntuacion") or 0, TOPE_MARCA_PUNTOS)
            f["razones"] = ["Hay %d locales mejores de la misma marca (tope %d): este queda atrás." % (tope, tope)] + \
                [r for r in f.get("razones") or []][:7]
            n += 1
    return n


def puntuar_fichas(fichas, negocio=None, aprendizaje=None, hoy=None, tabla=None):
    """Puntúa todas las fichas en el sitio (conservando los campos que no conoce) y aplica el tope por
    marca. -> resumen {fichas, media, con_apertura, fuera_por_tope, distribucion}."""
    negocio = negocio if negocio is not None else comun.leer_negocio()
    ctx = {"negocio": negocio, "tabla": tabla or cargar_tabla_senales(), "aprendizaje": aprendizaje, "hoy": hoy}
    activo = volumen_activo(negocio)
    if activo or proyecto_activo(negocio):
        ctx["grupos_resenas"] = grupos_resenas(fichas)
    for f in fichas:
        f.update(puntuar_ficha(f, ctx))
    rebajadas = aplicar_tope_marca(fichas, negocio.get("tope_por_marca"))
    pts = [f["puntuacion"] for f in fichas]
    dist = Counter("80-100" if p >= 80 else "60-79" if p >= 60 else "40-59" if p >= 40 else "0-39" for p in pts)
    return {"fichas": len(fichas), "media": round(sum(pts) / len(pts), 1) if pts else 0,
            "con_apertura": sum(1 for f in fichas if f.get("apertura")), "fuera_por_tope": rebajadas,
            "distribucion": {k: dist.get(k, 0) for k in ("80-100", "60-79", "40-59", "0-39")},
            "volumen": dict(cobertura_volumen(fichas), activo=activo, peso=round(_pesos(negocio)["volumen"], 1),
                            oferta_de_telefono=oferta_habla_de_telefono(negocio)),
            "proyecto": {"activo": proyecto_activo(negocio), "peso": round(_pesos(negocio)["proyecto"], 1),
                         "altos": sum(1 for f in fichas if (f.get("proyecto") or 0) >= UMBRAL_PROYECTO_ALTO),
                         "con_gente": sum(1 for f in fichas if _entero(f, "empleados") or _entero(f, "profesionales"))}
            if proyecto_activo(negocio) else {"activo": False}}


def cobertura_volumen(fichas):
    """Cuántas fichas traen cada dato de volumen. Sirve para decir con cifras qué se ha podido mirar."""
    c = {"con_resenas": 0, "con_recepcion": 0, "con_equipo": 0, "con_horario": 0, "sin_datos": 0}
    for f in fichas:
        hay = False
        if _entero(f, "resenas") is not None:
            c["con_resenas"] += 1
            hay = True
        if f.get("recepcion") in (True, False):
            c["con_recepcion"] += 1
            hay = True
        if (_entero(f, "profesionales") or 0) >= 1 or (_entero(f, "plazas") or 0) >= 1:
            c["con_equipo"] += 1
            hay = True
        if horas_semana(f.get("horario")):
            c["con_horario"] += 1
            hay = True
        if not hay:
            c["sin_datos"] += 1
    return c


def aviso_volumen(resumen):
    """Frases en llano sobre el criterio de volumen para el resumen de «cz puntuar». -> lista (puede ir vacía)."""
    v = (resumen or {}).get("volumen") or {}
    n = (resumen or {}).get("fichas") or 0
    if not v.get("activo"):
        if v.get("oferta_de_telefono"):
            return ["Tu oferta habla de llamadas y el criterio de volumen está apagado. Para que suban los "
                    "negocios con más teléfono, pon \"volumen\": 25 dentro de \"pesos\" en negocio.md."]
        return []
    out = ["Volumen de llamadas probable: encendido (%s de cada 100 puntos). De %d fichas, %d traen reseñas, %d horario, "
           "%d equipo o plazas y %d dato de recepción; %d no traen nada (no se les resta: se dice)."
           % (("%g" % v.get("peso", 0)).replace(".", ","), n, v.get("con_resenas", 0), v.get("con_horario", 0),
              v.get("con_equipo", 0), v.get("con_recepcion", 0), v.get("sin_datos", 0))]
    if n and v.get("con_resenas", 0) * 2 < n:
        out.append("Las fuentes abiertas casi nunca dan reseñas: mira las de los mejores a mano con «cz volumen --faltan» "
                   "y apúntalas con «cz volumen ID --resenas N».")
    return out


# ===========================================================================
# Parecidos (lookalike)
# ===========================================================================

def _col(fila, clave):
    """Valor de una columna del CSV por sinónimos (sin tildes ni mayúsculas)."""
    norm = {_plano(k): v for k, v in fila.items() if k}
    for s in SINONIMOS_CSV[clave]:
        v = norm.get(s)
        if v not in (None, ""):
            return str(v).strip()
    return ""


def _si_no(v):
    t = _plano(v)
    if t in ("1", "si", "s", "true", "x", "yes", "y", "con"):
        return True
    if t in ("0", "no", "n", "false", "sin"):
        return False
    return None


def _tags(f):
    return sum(1 for v in (f.get("telefono"), f.get("email"), f.get("web"), f.get("horario"), f.get("direccion"),
                           f.get("whatsapp"), f.get("redes"), (f.get("decisor") or {}).get("nombre")) if v)


def _rasgos_ficha(f):
    """Rasgos comparables de una ficha: categoría, cms, coordenadas, marca, horario, tags, señales."""
    aud = f.get("auditoria_web") if isinstance(f.get("auditoria_web"), dict) else {}
    cms = aud.get("cms") if isinstance(aud.get("cms"), dict) else {}
    senales = {nombre_base(s.get("senal")) for s in f.get("senales") or [] if isinstance(s, dict)}
    return {"categoria": _plano(f.get("categoria")), "cms": _plano(cms.get("nombre")), "lat": _num(f.get("lat")),
            "lon": _num(f.get("lon")), "municipio": _plano(f.get("municipio")), "marca": _plano(_marca_de(f)),
            "horario": _plano(f.get("horario")), "tags": _tags(f), "dominio": f.get("dominio") or "",
            "whatsapp": bool(f.get("whatsapp")),
            "reservas": aud.get("reservas") if isinstance(aud.get("reservas"), bool) else None,
            "carrito": True if "plataforma_ecommerce" in senales else None,
            "tiene_web": bool(f.get("dominio") or f.get("web")),
            "accesible": (aud.get("estado") in ("ok", "ok_js", "activa", "")) if aud else bool(f.get("web"))}


def _buscar_ficha(semilla, fichas):
    """La ficha que corresponde a un cliente del CSV: dominio, teléfono o nombre (+ municipio)."""
    for f in fichas:
        if semilla["dominio"] and f.get("dominio") == semilla["dominio"]:
            return f
    tel = comun.norm_telefono(semilla["telefono"]) if semilla["telefono"] else None
    if tel:
        for f in fichas:
            if f.get("telefono") == tel["e164"] or tel["e164"] in (f.get("telefonos") or []):
                return f
    if semilla["nombre"]:
        core, dist = comun.norm_nombre(semilla["nombre"])
        for f in fichas:
            c2, d2 = comun.norm_nombre(f.get("nombre") or "")
            if core and c2 == core and (not semilla["municipio"] or not f.get("municipio")
                                        or _plano(f["municipio"]) == _plano(semilla["municipio"])):
                return f
    return None


def perfil_desde_clientes(filas, fichas=None):
    """Perfil de tus mejores clientes. filas: dicts de un CSV (columnas por parecido). Cada cliente se
    enlaza con su ficha si existe (dominio, teléfono o nombre) para heredar categoría, coordenadas, cms,
    horario... Lo que el CSV dice manda sobre la ficha. -> dict serializable."""
    fichas = fichas or []
    semillas = []
    for fila in filas or []:
        nombre = _col(fila, "nombre")
        web = _col(fila, "web")
        s = {"nombre": nombre, "dominio": comun.norm_dominio(web) or "", "telefono": _col(fila, "telefono"),
             "municipio": _col(fila, "municipio")}
        if not (nombre or s["dominio"]):
            continue
        ficha = _buscar_ficha(s, fichas)
        r = _rasgos_ficha(ficha) if ficha else {}
        csv = {"categoria": _plano(_col(fila, "categoria")), "cms": _plano(_col(fila, "cms")),
               "marca": _plano(_col(fila, "marca")), "horario": _plano(_col(fila, "horario")),
               "municipio": _plano(s["municipio"]), "lat": _num(_col(fila, "lat").replace(",", ".")),
               "lon": _num(_col(fila, "lon").replace(",", "."))}
        sem = {"nombre": nombre or (ficha or {}).get("nombre", ""), "id": (ficha or {}).get("id", ""),
               "dominio": s["dominio"] or r.get("dominio", "")}
        for k in ("categoria", "cms", "marca", "horario", "municipio", "lat", "lon"):
            sem[k] = csv[k] if csv[k] not in ("", None) else r.get(k, "" if k not in ("lat", "lon") else None)
        sem["tags"] = r.get("tags") if ficha else None
        for k in ("whatsapp", "reservas", "carrito"):
            v = _si_no(_col(fila, k))
            sem[k] = v if v is not None else (r.get(k) if ficha else None)
        sem["tiene_web"] = bool(sem["dominio"])
        semillas.append(sem)
    n = len(semillas)
    cuenta = lambda k: Counter(s[k] for s in semillas if s.get(k))  # noqa: E731
    tags = sorted(s["tags"] for s in semillas if s.get("tags") is not None)
    def prop(k):
        vs = [s[k] for s in semillas if s.get(k) is not None]
        return round(sum(1 for v in vs if v) / float(len(vs)), 3) if vs else None
    return {"n": n, "creado": comun.hoy(), "semillas": semillas, "categorias": dict(cuenta("categoria")),
            "cms": dict(cuenta("cms")), "marcas": sorted(cuenta("marca")), "horarios": sorted(cuenta("horario")),
            "municipios": dict(cuenta("municipio")),
            "tags_mediana": tags[len(tags) // 2] if tags else None,
            "prop": {k: prop(k) for k in ("whatsapp", "reservas", "carrito", "tiene_web")}}


def _comparten_categoria(a, b):
    ta, tb = _tokens(_quita_prefijo(a)), _tokens(_quita_prefijo(b))
    return bool(a and b) and (a == b or any(_casa(x, tb, b) for x in ta if len(x) >= 4))


def parecido(ficha, perfil):
    """Parecido 0-100 de una ficha con el perfil. -> (puntos, razones, desglose). Lo que ningún cliente
    permite comparar se quita y se reescala; lo que el cliente tiene y la ficha no, vale 0."""
    if not perfil or not perfil.get("n"):
        return 0, ["No hay perfil de clientes."], {}
    r = _rasgos_ficha(ficha)
    sem = perfil["semillas"]
    n = float(len(sem))
    comp = []      # (clave, máximo, obtenido|None, razón)

    # categoría: la parte de clientes con esa categoría, relativa a la más frecuente
    cats = perfil.get("categorias") or {}
    if cats:
        mejor = max(cats.values())
        comparte = sum(c for k, c in cats.items() if _comparten_categoria(r["categoria"], k))
        comp.append(("categoria", PAR_PUNTOS["categoria"], PAR_PUNTOS["categoria"] * min(1.0, comparte / float(mejor)) if r["categoria"] else 0.0,
                     "Misma categoría que %d de tus %d clientes." % (comparte, n) if comparte else None))
    cmss = perfil.get("cms") or {}
    if cmss:
        c = cmss.get(r["cms"], 0) if r["cms"] else 0
        comp.append(("tecnologia", PAR_PUNTOS["tecnologia"], PAR_PUNTOS["tecnologia"] * c / float(max(cmss.values())) if c else 0.0,
                     "Su web usa %s, como tus clientes." % r["cms"] if c else None))
    # zona: cliente más cercano (km) o, sin coordenadas, mismo municipio
    puntos_cli = [(s["lat"], s["lon"]) for s in sem if s.get("lat") is not None and s.get("lon") is not None]
    muni = perfil.get("municipios") or {}
    if puntos_cli or muni:
        if r["lat"] is not None and r["lon"] is not None and puntos_cli:
            km = min(comun.haversine_km(r["lat"], r["lon"], a, b) for a, b in puntos_cli)
            pts = PAR_PUNTOS["zona"] * max(0.0, 1 - km / PAR_KM_ZONA)
            txt = "Está a %s km de uno de tus clientes." % ("%.1f" % km).replace(".", ",") if pts > 0 else None
        elif r["municipio"] and muni:
            igual = r["municipio"] in muni
            pts = PAR_PUNTOS["zona"] if igual else 0.0
            txt = "Es del mismo municipio que tus clientes." if igual else None
        else:
            pts, txt = 0.0, None
        comp.append(("zona", PAR_PUNTOS["zona"], pts, txt))
    if perfil.get("marcas"):
        ok = bool(r["marca"]) and r["marca"] in perfil["marcas"]
        comp.append(("marca", PAR_PUNTOS["marca"], PAR_PUNTOS["marca"] if ok else 0.0, "Es de la misma marca que un cliente." if ok else None))
    if perfil.get("horarios"):
        ok = bool(r["horario"]) and r["horario"] in perfil["horarios"]
        comp.append(("horario", PAR_PUNTOS["horario"], PAR_PUNTOS["horario"] if ok else 0.0, "Tiene el mismo horario que un cliente." if ok else None))
    if perfil.get("tags_mediana") is not None:
        ok = abs(r["tags"] - perfil["tags_mediana"]) <= PAR_TAGS_DIF
        comp.append(("tamano", PAR_PUNTOS["tamano"], PAR_PUNTOS["tamano"] if ok else 0.0, "Tiene una ficha de tamaño parecido." if ok else None))
    for k, txt_si in (("whatsapp", "Publica WhatsApp, como la mayoría de tus clientes."),
                      ("reservas", "Tiene reserva online, como la mayoría de tus clientes."),
                      ("carrito", "Vende online, como la mayoría de tus clientes.")):
        p = (perfil.get("prop") or {}).get(k)
        if p is None:
            continue
        v = r.get(k)
        pts = 0.0 if v is None else PAR_PUNTOS[k] * (p if v else 1 - p)
        comp.append((k, PAR_PUNTOS[k], pts, txt_si if v and p >= 0.5 else None))
    p = (perfil.get("prop") or {}).get("tiene_web")
    if p is not None:
        pts = PAR_PUNTOS["web"] * (p if r["tiene_web"] else 1 - p)
        comp.append(("web", PAR_PUNTOS["web"], pts, ("Tiene web, como tus clientes." if r["tiene_web"] else "No tiene web, como tus clientes.") if pts >= PAR_PUNTOS["web"] / 2 else None))
    maximo = sum(c[1] for c in comp)
    if maximo <= 0:
        return 0, ["No hay nada que comparar con los clientes."], {}
    total = 100.0 * sum(c[2] for c in comp) / maximo
    razones = [c[3] for c in sorted(comp, key=lambda c: -c[2]) if c[3]][:4]
    desglose = {c[0]: round(100.0 * c[2] / maximo, 1) for c in comp}
    return int(round(total)), razones, desglose


def parecidos_fichas(fichas, perfil):
    """Escribe parecido, parecido_razones y parecido_desglose en las fichas. Las que son clientes
    (semillas) quedan con parecido None. -> resumen."""
    ids = {s["id"] for s in perfil.get("semillas", []) if s.get("id")}
    vals = []
    for f in fichas:
        if f.get("id") in ids:
            f["parecido"], f["parecido_razones"], f["parecido_desglose"] = None, ["Es uno de tus clientes."], {}
            continue
        p, r, d = parecido(f, perfil)
        f["parecido"], f["parecido_razones"], f["parecido_desglose"] = p, r, d
        vals.append(p)
    return {"fichas": len(fichas), "semillas": len(ids), "media": round(sum(vals) / len(vals), 1) if vals else 0,
            "de_60_o_mas": sum(1 for v in vals if v >= 60)}


# ===========================================================================
# CLI
# ===========================================================================

def _imprime_ficha(f, detalle=True):
    print("%3s  %s" % (f.get("puntuacion"), f.get("nombre")))
    if detalle:
        for r in f.get("razones") or []:
            print("       - " + r)
        if f.get("apertura"):
            print("       Apertura: «%s»" % f["apertura"])


def cmd_puntuar(args):
    if getattr(args, "reglas", False):
        print("Pesos del negocio (negocio.md > pesos): %s" % json.dumps(PESOS_DEFECTO))
        print("\nSeñales (peso 0-10, decae en días, tipo):")
        for k, e in sorted(cargar_tabla_senales().items(), key=lambda kv: -kv[1]["peso"]):
            print("  %-24s %2s  %-6s %-8s %s" % (k, e["peso"], e["decae"] or "-", e["tipo"], ("«%s»" % e["frase"]) if e.get("frase") else "(sin frase)"))
        print("\nFuerte = peso efectivo >= %g y reciente. Dos fuertes recientes suman +%g. Tabla editable en leads/pesos_senales.json." % (FUERTE, BONUS_DOS_FUERTES))
        print("\nVolumen de llamadas probable (apagado salvo que negocio.md > pesos traiga \"volumen\"; propuesta para quien "
              "vende algo que vive del teléfono: %s):" % json.dumps(PESOS_CON_VOLUMEN))
        print("  Partes: %s. Lo que no consta entra con %s (no saber no es tener poco)."
              % (", ".join("%s %d %%" % (k, round(100 * v)) for k, v in VOL_PARTES.items()), ("%g" % VOL_NEUTRO).replace(".", ",")))
        for plat, cortes in sorted(TRAMOS_RESENAS.items()):
            print("  Reseñas (%s): %s." % (plat, " · ".join(
                "%s %s" % (NOMBRE_TRAMO_RESENAS[i].split()[0].lower(),
                           ("menos de %d" % cortes[0]) if i == 0 else ("desde %d" % cortes[i - 1])) for i in range(len(cortes) + 1))))
        print("  Con %d o más fichas de la misma categoría con reseñas: el doble de la mediana sube un tramo; menos de la mitad, baja uno."
              % VOL_MIN_GRUPO)
        print("  Equipo: 1 persona, 2-3, 4-7, 8 o más. Horario: menos de 30 h a la semana, hasta 48, hasta 60, más de 60.")
        print("  Recepción: sí / no (apuntado o visto en su web); si no consta, un teléfono fijo cuenta como pista floja.")
        return 0
    if args.reiniciar_aprendizaje:
        p = ruta_aprendizaje()
        if p.exists():
            actual = cargar_aprendizaje()
            nuevo = _aprendizaje_vacio()
            nuevo["manual"] = actual.get("manual") or nuevo["manual"]
            nuevo["historial"] = (list(actual.get("historial") or []) + [{k: v for k, v in actual.items() if k != "historial"}])[-MAX_HISTORIAL:]
            guardar_aprendizaje(nuevo)
        print("Aprendizaje a cero (puedes volver atrás con --revertir-aprendizaje). Lo apuntado en «manual» se conserva.")
        return 0
    if args.revertir_aprendizaje:
        ant = revertir_aprendizaje(cargar_aprendizaje())
        if ant is None:
            print("No hay una versión anterior del aprendizaje a la que volver.")
            return 2
        guardar_aprendizaje(ant)
        print("Aprendizaje devuelto a la versión del %s." % (ant.get("actualizado") or "origen"))
        return 0

    fichas = comun.cargar_fichas()
    if not fichas:
        msg = "No hay fichas en %s. Primero «cz buscar» y «cz fusionar»." % comun.ruta("fichas.jsonl")
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else msg)
        return 2
    negocio = comun.leer_negocio()
    ap = cargar_aprendizaje()
    aviso = ""
    if args.aprender:
        pipeline = comun.leer_csv(comun.ruta("pipeline.csv"))
        ap = calcular_aprendizaje(fichas, pipeline, ap)
        guardar_aprendizaje(ap)
        if ap["valoraciones"] < MIN_VALORACIONES:
            aviso = "Solo %d resultados en el pipeline (hacen falta %d): todavía no ajusto nada." % (ap["valoraciones"], MIN_VALORACIONES)
        else:
            aviso = "Aprendido de %d resultados (%d buenos, %d malos): %d fuentes y %d señales ajustadas." % (
                ap["valoraciones"], ap["positivas"], ap["negativas"], len(ap["fuentes"]), len(ap["senales"]))
    if args.sin_aprendizaje:
        ap = None
    objetivo = [f for f in fichas if not args.id or f.get("id") == args.id]
    if not objetivo:
        print("No hay ninguna ficha con id %s." % args.id)
        return 2
    resumen = puntuar_fichas(fichas, negocio, ap)       # el tope por marca necesita verlas todas
    if not args.sin_guardar:
        comun.guardar_fichas(fichas)
    comun.anotar_intento("puntuar", "puntuar", "hit", n=len(fichas))
    orden = sorted(objetivo, key=lambda f: -f["puntuacion"])
    mostrar = orden if args.id else orden[:args.top]
    if args.json:
        print(json.dumps({"resumen": resumen, "aprendizaje": aviso, "fichas": [
            {k: f.get(k) for k in ("id", "nombre", "puntuacion", "razones", "puntuacion_desglose", "apertura",
                                   "apertura_senal", "apertura_evidencia", "fuera_por_tope")} for f in mostrar]},
            ensure_ascii=False, indent=2))
        return 0
    print("Puntuadas %d fichas%s. Media %s." % (len(fichas), " (sin guardar)" if args.sin_guardar else "", resumen["media"]))
    print("  " + " · ".join("%s: %d" % kv for kv in resumen["distribucion"].items()))
    if resumen["fuera_por_tope"]:
        print("  %d locales rebajados por el tope por marca." % resumen["fuera_por_tope"])
    if aviso:
        print(aviso)
    for linea in aviso_volumen(resumen):
        print(linea)
    pr = resumen.get("proyecto") or {}
    if pr.get("activo"):
        print("Siguiente proyecto (nota aparte): %d de %d fichas con 60 o más. De %d consta cuánta gente trabaja. "
              "«cz proyecto» las ordena por esa nota." % (pr["altos"], len(fichas), pr["con_gente"]))
    print("\n%s:" % ("Detalle" if args.id else "Las %d mejores" % len(mostrar)))
    for f in mostrar:
        _imprime_ficha(f, detalle=True)
    return 0


def cmd_parecidos(args):
    fichas = comun.cargar_fichas()
    if not fichas:
        msg = "No hay fichas en %s. Primero «cz buscar» y «cz fusionar»." % comun.ruta("fichas.jsonl")
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else msg)
        return 2
    if args.clientes:
        p = pathlib.Path(args.clientes)
        if not p.exists():
            print("No encuentro %s." % args.clientes)
            return 1
        filas = comun.leer_csv(p)
        origen = args.clientes
    else:
        pl = _idx_pipeline(comun.leer_csv(comun.ruta("pipeline.csv")))
        filas = [{"nombre": f.get("nombre"), "web": f.get("web") or f.get("dominio"), "telefono": f.get("telefono")}
                 for f in fichas if str((pl.get(f.get("id")) or {}).get("estado", "")).upper() == "GANADO"]
        origen = "los GANADO del pipeline"
    if not filas:
        print("No hay clientes de los que sacar un perfil: da --clientes mejores.csv (columnas como nombre, web, categoria, ciudad).")
        return 1
    perfil = perfil_desde_clientes(filas, fichas)
    if not perfil["n"]:
        print("El CSV no trae ningún cliente con nombre o web.")
        return 1
    try:
        p = comun.ruta("perfil_clientes.json")
        p.write_text(json.dumps(perfil, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    resumen = parecidos_fichas(fichas, perfil)
    if not args.sin_guardar:
        comun.guardar_fichas(fichas)
    comun.anotar_intento("parecidos", "puntuar", "hit", n=len(fichas))
    cand = sorted((f for f in fichas if f.get("parecido") is not None), key=lambda f: -f["parecido"])[:args.top]
    if args.json:
        print(json.dumps({"perfil": {k: perfil[k] for k in ("n", "categorias", "cms", "tags_mediana", "prop")}, "resumen": resumen,
                          "fichas": [{k: f.get(k) for k in ("id", "nombre", "parecido", "parecido_razones", "parecido_desglose")} for f in cand]},
                         ensure_ascii=False, indent=2))
        return 0
    print("Perfil de %d clientes de %s%s." % (perfil["n"], origen, " (%d enlazados con una ficha)" % resumen["semillas"] if resumen["semillas"] else ""))
    if perfil["categorias"]:
        print("  Categorías: " + ", ".join("%s (%d)" % kv for kv in sorted(perfil["categorias"].items(), key=lambda kv: -kv[1])[:5]))
    print("  Parecido medio %s; %d fichas con 60 o más." % (resumen["media"], resumen["de_60_o_mas"]))
    print("\nLas %d más parecidas%s:" % (len(cand), " (sin guardar)" if args.sin_guardar else ""))
    for f in cand:
        print("%3s  %s" % (f["parecido"], f.get("nombre")))
        for r in f["parecido_razones"]:
            print("       - " + r)
    return 0


def enlace_maps(ficha):
    """Enlace para MIRAR un negocio en Google Maps (no se pide desde aquí: lo abre una persona)."""
    partes = [str(ficha.get(k) or "").strip() for k in ("nombre", "direccion", "municipio")]
    consulta = ", ".join(x for x in partes if x)
    if not consulta:
        return ""
    return "https://www.google.com/maps/search/?api=1&query=" + urllib.parse.quote_plus(consulta)


def apuntar_volumen(ficha, resenas=None, nota=None, profesionales=None, plazas=None, recepcion=None, url=None,
                    metodo="manual"):
    """Apunta en la ficha lo que una persona (o Claude, de uno en uno) ha visto: nº de reseñas, nota,
    profesionales, plazas y si hay alguien en recepción. Siempre con fuente «manual» y la URL donde se vio
    (por defecto, el enlace de Google Maps del negocio). -> lista de campos apuntados."""
    url = url or enlace_maps(ficha)
    hechos = []
    for campo, valor in (("resenas", resenas), ("valoracion", nota), ("profesionales", profesionales), ("plazas", plazas)):
        if valor is None or comun.a_cifra(valor) is None:
            continue
        if campo == "valoracion" and not 0 <= comun.a_cifra(valor) <= 10:
            continue
        ficha[campo] = None                      # lo apuntado a mano manda sobre lo que hubiera
        comun.fijar_cifra(ficha, campo, valor, fuente="manual", url=url, metodo=metodo)
        hechos.append(campo)
    if recepcion in (True, False):
        ficha["recepcion"] = None
        comun.fijar(ficha, "recepcion", recepcion, fuente="manual", url=url, metodo=metodo)
        hechos.append("recepcion")
    return hechos


def cmd_volumen(args):
    fichas = comun.cargar_fichas()
    if not fichas:
        msg = "No hay fichas en %s. Primero «cz buscar» y «cz fusionar»." % comun.ruta("fichas.jsonl")
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else msg)
        return 2
    negocio = comun.leer_negocio()
    quiere_apuntar = any(v is not None for v in (args.resenas, args.nota, args.profesionales, args.plazas, args.recepcion))
    if args.id or quiere_apuntar:
        if not args.id:
            print("Di de qué ficha: «cz volumen ID --resenas N». El ID sale en «cz volumen --faltan».")
            return 1
        f = next((x for x in fichas if x.get("id") == args.id), None)
        if f is None:
            print("No hay ninguna ficha con id %s." % args.id)
            return 2
        if not quiere_apuntar:
            v, razones, datos = calcular_volumen(f, grupos_resenas(fichas))
            if args.json:
                print(json.dumps({"id": f.get("id"), "nombre": f.get("nombre"), "volumen": round(v, 2), "razones": [t for t, _ in razones],
                                  "datos": {k: f.get(k) for k in comun.CAMPOS_VOLUMEN}, "horario": f.get("horario") or "",
                                  "horas_semana": datos["horas_semana"], "mirar_en": enlace_maps(f)}, ensure_ascii=False, indent=2))
                return 0
            print("%s · volumen probable %d de 100" % (f.get("nombre"), round(v * 100)))
            for t, _ in razones:
                print("   - " + t)
            print("   Para mirarlo a mano: %s" % (enlace_maps(f) or "(sin nombre ni dirección)"))
            return 0
        for nombre, valor in (("--resenas", args.resenas), ("--nota", args.nota), ("--profesionales", args.profesionales),
                              ("--plazas", args.plazas)):
            if valor is not None and comun.a_cifra(valor) is None:
                print("%s tiene que ser un número («%s» no lo es). No he apuntado nada." % (nombre, valor))
                return 1
        rec = None if args.recepcion is None else args.recepcion == "si"
        hechos = apuntar_volumen(f, args.resenas, args.nota, args.profesionales, args.plazas, rec, args.url,
                                 "llm" if args.de_buscador else "manual")
        if not hechos:
            print("No había nada válido que apuntar.")
            return 1
        antes = f.get("puntuacion")
        if antes is not None:                    # ya estaba puntuada: se recalcula todo (el tope por marca las necesita)
            puntuar_fichas(fichas, negocio, cargar_aprendizaje())
        comun.guardar_fichas(fichas)
        comun.anotar_intento("manual", "volumen", "hit", motivo=", ".join(hechos), n=1)
        if args.json:
            print(json.dumps({"id": f.get("id"), "nombre": f.get("nombre"), "apuntado": hechos, "puntuacion_antes": antes,
                              "puntuacion": f.get("puntuacion"), "volumen_activo": volumen_activo(negocio)}, ensure_ascii=False, indent=2))
            return 0
        print("Apuntado en %s: %s." % (f.get("nombre"), ", ".join(hechos)))
        if antes is not None and volumen_activo(negocio):
            print("Puntuación: %s -> %s." % (antes, f.get("puntuacion")))
        elif not volumen_activo(negocio):
            print("El criterio de volumen está apagado en negocio.md: el dato queda guardado pero no mueve la puntuación.")
        return 0

    cob = cobertura_volumen(fichas)
    if args.faltan:
        cand = [f for f in fichas if _entero(f, "resenas") is None and not f.get("no_contactar")]
        cand.sort(key=lambda f: -(f.get("puntuacion") or 0))
        cand = cand[:max(1, args.top)]
        if args.json:
            print(json.dumps({"cobertura": cob, "faltan": [{"id": f.get("id"), "nombre": f.get("nombre"), "puntuacion": f.get("puntuacion"),
                                                            "mirar_en": enlace_maps(f)} for f in cand]}, ensure_ascii=False, indent=2))
            return 0
        if not cand:
            print("Todas las fichas traen ya su número de reseñas.")
            return 0
        print("Las %d mejores sin número de reseñas. Se miran de una en una (no en bucle) y se apuntan con "
              "«cz volumen ID --resenas N [--nota 4,6] [--recepcion si|no] [--profesionales N]»:" % len(cand))
        for f in cand:
            print("%3s  %s  [%s]" % (f.get("puntuacion") if f.get("puntuacion") is not None else "-", f.get("nombre"), f.get("id")))
            print("       %s" % (enlace_maps(f) or "(sin nombre ni dirección)"))
        return 0
    if args.json:
        print(json.dumps({"fichas": len(fichas), "activo": volumen_activo(negocio), "cobertura": cob}, ensure_ascii=False, indent=2))
        return 0
    print("Criterio de volumen de llamadas: %s." % ("encendido" if volumen_activo(negocio) else "apagado (negocio.md > pesos > volumen)"))
    print("De %d fichas: %d con reseñas, %d con horario legible, %d con equipo o plazas, %d con dato de recepción, %d sin nada."
          % (len(fichas), cob["con_resenas"], cob["con_horario"], cob["con_equipo"], cob["con_recepcion"], cob["sin_datos"]))
    print("«cz volumen --faltan» enseña las mejores sin reseñas, con su enlace para mirarlas.")
    return 0


def rango_empleados(valor):
    """«11-50», «de 11 a 50», «51–200 empleados» -> (11, 50). Un número suelto o algo ilegible -> None.
    Es como da el tamaño la página de empresa de LinkedIn."""
    m = re.fullmatch(r"\D*(\d{1,6})\s*(?:-|–|—|a|y)\s*(\d{1,6})\D*", comun.sin_tildes(str(valor or "")).lower().replace(".", "").strip())
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return (a, b) if 0 < a < b else None


def apuntar_proyecto(ficha, empleados=None, sedes=None, programas=(), procesos=(), url=None, metodo="manual"):
    """Apunta lo que se ha visto o preguntado dentro del negocio: cuánta gente trabaja, cuántos locales tiene,
    con qué programas trabaja y qué hace a mano que se repite. Fuente «manual». Los programas y procesos se
    suman a los que hubiera. -> lista de campos apuntados."""
    url = url or enlace_maps(ficha)
    hechos = []
    rango = rango_empleados(empleados)
    if rango:                                   # un tramo («11-50»): se guarda el punto medio y el tramo tal cual
        empleados = (rango[0] + rango[1]) // 2
        ficha["empleados_rango"] = "%d-%d" % rango
    elif empleados is not None and comun.a_cifra(empleados) is not None:
        ficha.pop("empleados_rango", None)
    for campo, valor in (("empleados", empleados), ("sedes", sedes)):
        if valor is None or comun.a_cifra(valor) is None:
            continue
        ficha[campo] = None
        comun.fijar_cifra(ficha, campo, valor, fuente="manual", url=url, metodo=metodo)
        hechos.append(campo)
    for campo, nuevos in (("programas", programas), ("procesos", procesos)):
        nuevos = [re.sub(r"\s+", " ", str(x)).strip()[:120] for x in (nuevos or []) if str(x).strip()]
        if not nuevos:
            continue
        actual = _lista_txt(ficha, campo)
        lista = actual + [x for x in nuevos if _plano(x) not in {_plano(y) for y in actual}]
        ficha[campo] = None
        comun.fijar(ficha, campo, lista, fuente="manual", url=url, metodo=metodo)
        hechos.append(campo)
    return hechos


def enlace_linkedin(ficha):
    """Dónde mirar el tamaño de una empresa en LinkedIn: su página de empresa si la ficha la trae (la publica el
    propio negocio en su web) y, si no, la búsqueda de empresas con su nombre. -> (url, "pagina" | "busqueda").
    Es un enlace para abrir en el navegador del usuario, con su sesión; desde aquí no se pide nada."""
    redes = ficha.get("redes") if isinstance(ficha.get("redes"), dict) else {}
    u = str(redes.get("linkedin") or "")
    if re.match(r"https?://([a-z]+\.)?linkedin\.com/(company|school|showcase)/[^/?#]+", u, re.I):
        return u.split("?")[0], "pagina"
    nombre = str(ficha.get("razon_social") or ficha.get("nombre") or "").strip()
    if not nombre:
        return "", ""
    consulta = " ".join(x for x in (nombre, str(ficha.get("municipio") or "").strip()) if x)
    return "https://www.linkedin.com/search/results/companies/?keywords=" + urllib.parse.quote_plus(consulta), "busqueda"


def faltan_empleados(fichas, top=10):
    """Las fichas mejor puntuadas a las que les falta la plantilla, con su enlace de LinkedIn. No entran los
    autónomos ni lo que está «por concretar»: ahí LinkedIn no tiene nada que decir."""
    out = []
    for f in fichas:
        con = f.get("conocido") if isinstance(f.get("conocido"), dict) else None
        if f.get("no_contactar") or _entero(f, "empleados") or f.get("es_persona_fisica") is True \
                or (con and not con.get("concretado")):
            continue
        url, tipo = enlace_linkedin(f)
        if url:
            out.append({"id": f.get("id"), "nombre": f.get("nombre"), "municipio": f.get("municipio") or "",
                        "puntuacion": f.get("puntuacion"), "proyecto": f.get("proyecto"), "linkedin": url, "enlace": tipo})
    out.sort(key=lambda x: (-(x["puntuacion"] or 0), -(x["proyecto"] or 0), str(x["nombre"])))
    return out[:max(1, top)]


def apuntar_proyecto_lote(fichas, lote, metodo="manual"):
    """Apunta de golpe lo visto en varias fichas: [{"id", "empleados"?, "sedes"?, "programas"?, "procesos"?, "url"?}].
    -> (hechos [{"id","nombre","apuntado"}], fallos [{"id","motivo"}]). No guarda: lo hace quien llama."""
    idx = {f.get("id"): f for f in fichas}
    hechos, fallos = [], []
    for e in lote or []:
        if not isinstance(e, dict) or not e.get("id"):
            fallos.append({"id": "", "motivo": "falta el id"})
            continue
        f = idx.get(e["id"])
        if f is None:
            fallos.append({"id": e["id"], "motivo": "no hay ninguna ficha con ese id"})
            continue
        emp = e.get("empleados")
        if emp not in (None, "") and comun.a_cifra(emp) is None and not rango_empleados(emp):
            fallos.append({"id": e["id"], "motivo": "«%s» no es un número ni un tramo como 11-50" % emp})
            continue
        lista = lambda v: [v] if isinstance(v, str) else list(v or [])  # noqa: E731
        ap = apuntar_proyecto(f, emp if emp not in (None, "") else None, e.get("sedes"), lista(e.get("programas")),
                              lista(e.get("procesos")), e.get("url") or None, metodo)
        (hechos if ap else fallos).append({"id": e["id"], "nombre": f.get("nombre"), "apuntado": ap} if ap
                                          else {"id": e["id"], "motivo": "no traía nada que apuntar"})
    return hechos, fallos


def _texto_proyecto(f, r):
    L = ["%3d  %s  [%s]" % (r["proyecto"], f.get("nombre"), f.get("id"))]
    L.extend("       - " + t for t in r["proyecto_razones"])
    if r["proyecto_falta"]:
        L.append("       Por preguntar dentro: " + "; ".join(r["proyecto_falta"]) + ".")
    return "\n".join(L)


def cmd_proyecto(args):
    fichas = comun.cargar_fichas()
    if not fichas:
        msg = "No hay fichas en %s. Primero «cz buscar» y «cz fusionar», o «cz conocidos»." % comun.ruta("fichas.jsonl")
        print(json.dumps({"error": msg}, ensure_ascii=False) if args.json else msg)
        return 2
    negocio = comun.leer_negocio()
    tabla, hoy, grupos = cargar_tabla_senales(), datetime.date.today(), grupos_resenas(fichas)
    activo = proyecto_activo(negocio)
    quiere_apuntar = any(v not in (None, [], ()) for v in (args.empleados, args.sedes, args.programa, args.proceso))
    if args.lote:
        try:
            crudo = sys.stdin.read() if args.lote == "-" else pathlib.Path(args.lote).read_text(encoding="utf-8")
            lote = json.loads(crudo)
        except (OSError, ValueError) as e:
            print("No puedo leer el lote: %s" % e)
            return 1
        if not isinstance(lote, list):
            print("El lote tiene que ser una lista: [{\"id\": \"cz_…\", \"empleados\": \"11-50\", \"url\": \"…\"}].")
            return 1
        hechos, fallos = apuntar_proyecto_lote(fichas, lote, "llm" if args.de_buscador else "manual")
        if hechos:
            if any(f.get("puntuacion") is not None for f in fichas):
                puntuar_fichas(fichas, negocio, cargar_aprendizaje())
            comun.guardar_fichas(fichas)
            comun.anotar_intento("manual", "proyecto", "hit", motivo="lote", n=len(hechos))
        if args.json:
            print(json.dumps({"apuntados": hechos, "fallos": fallos}, ensure_ascii=False, indent=2))
        else:
            print("Apuntados %d de %d." % (len(hechos), len(lote)))
            for h in hechos:
                print("  OK  %s: %s" % (h["nombre"], ", ".join(h["apuntado"])))
            for x in fallos:
                print("  ??  %s: %s" % (x["id"] or "(sin id)", x["motivo"]))
        return 0 if hechos or not lote else 1
    if args.faltan:
        pend = faltan_empleados(fichas, args.top)
        if args.json:
            print(json.dumps({"faltan": pend}, ensure_ascii=False, indent=2))
            return 0
        if not pend:
            print("No queda ninguna empresa sin plantilla que se pueda mirar en LinkedIn.")
            return 0
        print("Las %d mejores sin plantilla. Se abren en el Chrome del usuario, con su sesión, de una en una y sin "
              "prisa; se lee el tramo de empleados y se apunta con «cz proyecto --lote -»:" % len(pend))
        for x in pend:
            print("%3s  %s  [%s]%s" % (x["puntuacion"] if x["puntuacion"] is not None else "-", x["nombre"], x["id"],
                                      "" if x["enlace"] == "pagina" else "  (búsqueda: confirma que es la misma empresa)"))
            print("       %s" % x["linkedin"])
        return 0
    if args.id or quiere_apuntar:
        if not args.id:
            print("Di de qué negocio: «cz proyecto ID --empleados N --programa \"…\" --proceso \"…\"».")
            return 1
        f = next((x for x in fichas if x.get("id") == args.id), None)
        if f is None:
            print("No hay ninguna ficha con id %s." % args.id)
            return 2
        hechos = []
        if quiere_apuntar:
            for nombre, valor in (("--empleados", args.empleados), ("--sedes", args.sedes)):
                if valor is not None and comun.a_cifra(valor) is None and not (nombre == "--empleados" and rango_empleados(valor)):
                    print("%s tiene que ser un número («%s» no lo es). No he apuntado nada." % (nombre, valor))
                    return 1
            hechos = apuntar_proyecto(f, args.empleados, args.sedes, args.programa or (), args.proceso or (), args.url,
                                      "llm" if args.de_buscador else "manual")
            if f.get("puntuacion") is not None:
                puntuar_fichas(fichas, negocio, cargar_aprendizaje())
            else:
                f.update(calcular_proyecto(f, tabla, hoy, grupos))
            comun.guardar_fichas(fichas)
            comun.anotar_intento("manual", "proyecto", "hit", motivo=", ".join(hechos), n=1)
        r = calcular_proyecto(f, tabla, hoy, grupos)
        if args.json:
            print(json.dumps(dict(r, id=f.get("id"), nombre=f.get("nombre"), apuntado=hechos, activo=activo), ensure_ascii=False, indent=2))
            return 0
        if hechos:
            print("Apuntado en %s: %s." % (f.get("nombre"), ", ".join(hechos)))
        print(_texto_proyecto(f, r))
        return 0
    filas = [(f, calcular_proyecto(f, tabla, hoy, grupos)) for f in fichas if not f.get("no_contactar")]
    filas.sort(key=lambda x: (-x[1]["proyecto"], -(x[0].get("puntuacion") or 0), str(x[0].get("nombre"))))
    filas = filas[:max(1, args.top)]
    if args.json:
        print(json.dumps({"activo": activo, "fichas": [dict(r, id=f.get("id"), nombre=f.get("nombre"), puntuacion=f.get("puntuacion"))
                                                       for f, r in filas]}, ensure_ascii=False, indent=2))
        return 0
    print("Dónde cabe después un proyecto mayor (0 a 100; no es la nota de a quién ir primero). Las %d primeras:" % len(filas))
    for f, r in filas:
        print(_texto_proyecto(f, r))
    if not activo:
        print("En negocio.md esta nota está apagada: se calcula aquí, pero «cz puntuar» y el panel no la enseñan. "
              "Para encenderla, \"proyecto\": true.")
    print("Lo que veas o preguntes dentro pesa más que lo de fuera: «cz proyecto ID --empleados N --sedes N "
          "--programa \"…\" --proceso \"…\"».")
    return 0


def registrar(sub):
    pr = sub.add_parser("proyecto", help="dónde cabe después un proyecto mayor: nota aparte, y apuntar lo visto dentro",
                        description="Sin argumentos ordena los negocios por la nota de siguiente proyecto (tamaño, procesos "
                                    "con volumen, base digital y si está invirtiendo). Con un ID enseña su detalle y lo que "
                                    "falta por preguntar. Con un ID y algún dato, lo apunta con fuente «manual».")
    pr.add_argument("id", nargs="?", help="id de la ficha (cz_…)")
    pr.add_argument("--top", type=int, default=10, help="cuántas enseñar (por defecto 10)")
    pr.add_argument("--empleados", help="cuánta gente trabaja ahí: un número, o un tramo como «11-50» (así lo da LinkedIn)")
    pr.add_argument("--de-buscador", action="store_true", help="el dato sale de un resumen de buscador, no de la página abierta")
    pr.add_argument("--sedes", help="cuántos locales tiene la misma empresa")
    pr.add_argument("--programa", action="append", help="programa con el que trabajan (agenda, clientes, facturación); se puede repetir")
    pr.add_argument("--proceso", action="append", help="algo que hacen a mano y se repite («presupuestos a mano»); se puede repetir")
    pr.add_argument("--url", help="dónde se vio (por defecto, el enlace de Google Maps del negocio)")
    pr.add_argument("--faltan", action="store_true", help="las mejores sin plantilla, con su enlace de LinkedIn para mirarlas")
    pr.add_argument("--lote", metavar="FICHERO", help="lista JSON de lo visto en varias fichas; «-» para leerla por stdin")
    pr.add_argument("--json", action="store_true", help="salida en JSON")
    pr.set_defaults(func=cmd_proyecto)
    v = sub.add_parser("volumen", help="volumen de llamadas probable: qué datos hay, cuáles faltan y apuntar lo visto a mano",
                       description="Sin argumentos dice cuántas fichas traen cada dato de volumen. Con --faltan lista las mejores "
                                   "sin número de reseñas y su enlace de Google Maps para mirarlas de una en una. Con un ID y "
                                   "algún dato, lo apunta en la ficha con fuente «manual» y vuelve a puntuar.")
    v.add_argument("id", nargs="?", help="id de la ficha (cz_…) que se mira o en la que se apunta")
    v.add_argument("--faltan", action="store_true", help="lista las mejores fichas sin número de reseñas")
    v.add_argument("--top", type=int, default=15, help="cuántas enseñar con --faltan (por defecto 15)")
    v.add_argument("--resenas", help="número de reseñas visto")
    v.add_argument("--nota", help="nota media (por ejemplo 4,6)")
    v.add_argument("--profesionales", help="personas que atienden (sillones, cabinas, consultas)")
    v.add_argument("--plazas", help="plazas o aforo del local")
    v.add_argument("--recepcion", choices=("si", "no"), help="si hay alguien en recepción o cogiendo el teléfono")
    v.add_argument("--url", help="dónde se vio (por defecto, el enlace de Google Maps del negocio)")
    v.add_argument("--de-buscador", action="store_true", help="el dato sale de un resumen de buscador, no de la página abierta (confianza más baja)")
    v.add_argument("--json", action="store_true", help="salida en JSON")
    v.set_defaults(func=cmd_volumen)
    p = sub.add_parser("puntuar", help="puntuación 0-100 con razones y frase de apertura",
                       description=__doc__.split("\n\nUso")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--id", help="solo enseñar esta ficha (se puntúan todas: el tope por marca las necesita)")
    p.add_argument("--top", type=int, default=10, help="cuántas enseñar (por defecto 10)")
    p.add_argument("--sin-guardar", action="store_true", help="calcula pero no escribe fichas.jsonl")
    p.add_argument("--sin-aprendizaje", action="store_true", help="ignora leads/aprendizaje.json en esta pasada")
    p.add_argument("--aprender", action="store_true", help="antes de puntuar, ajusta fuentes y señales con los resultados de pipeline.csv")
    p.add_argument("--revertir-aprendizaje", action="store_true", help="vuelve a la versión anterior de aprendizaje.json")
    p.add_argument("--reiniciar-aprendizaje", action="store_true", help="deja el aprendizaje a cero (reversible)")
    p.add_argument("--reglas", action="store_true", help="imprime la tabla de señales y pesos")
    p.add_argument("--json", action="store_true", help="salida en JSON")
    p.set_defaults(func=cmd_puntuar)
    q = sub.add_parser("parecidos", help="parecido a tus mejores clientes (0-100)",
                       description=__doc__.split("\n\nUso")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    q.add_argument("--clientes", help="CSV de tus mejores clientes (nombre, web, categoria, ciudad...); sin él, los GANADO del pipeline")
    q.add_argument("--top", type=int, default=10, help="cuántas enseñar (por defecto 10)")
    q.add_argument("--sin-guardar", action="store_true", help="calcula pero no escribe fichas.jsonl")
    q.add_argument("--json", action="store_true", help="salida en JSON")
    q.set_defaults(func=cmd_parecidos)
    return p


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("Uso incorrecto: %s\n" % message)
        self.print_usage(sys.stderr)
        raise SystemExit(1)


def main(argv=None):
    parser = _Parser(prog="puntuar.py", description=__doc__.split("\n\nUso")[0],
                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="orden")
    sub.required = True
    registrar(sub)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
