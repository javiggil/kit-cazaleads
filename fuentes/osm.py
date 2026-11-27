"""Fuente OpenStreetMap por Overpass (fuentes/osm.py).

Qué hace
    Saca negocios de OpenStreetMap con la API Overpass (gratis, sin clave) y los entrega como registros
    crudos (contratos §3). Lee las etiquetas shop, amenity, office, craft, healthcare, tourism y leisure,
    y de cada elemento: nombre, dirección (addr:*), phone/contact:phone, website/contact:website,
    email/contact:email, opening_hours, brand y contact:whatsapp. Marca las cadenas (brand).
    La traducción «dentista» -> amenity=dentist la da categorias(texto): más de 100 tipos de negocio
    con sinónimos en español.

Uso
    python3 scripts/cz.py categorias --fuente osm "peluquería"
    python3 scripts/cz.py buscar --fuente osm --zona "Segovia" --cat shop=hairdresser --limite 200
    Desde Python: fuentes.osm.buscar({"zona": comun.resolver_zona("Segovia", "ES"),
                                     "categorias": ["amenity=dentist"]})
    Opciones en consulta["extra"]: servidores (lista de URLs de Overpass), sin_cadenas (true),
    timeout (segundos del servidor, 60 por defecto), incluir_sin_contacto (false: por defecto se
    descartan elementos sin nombre; los públicos office=government siempre se descartan).

    Alcance, por este orden: zona con osm_id (área por id, 3600000000 + osm_id de la relación; nunca
    por nombre) > lat, lon, radio_km (around) > bbox [sur, oeste, norte, este] > zona.bbox.

Ideas y fichas de origen
    docs/investigacion/fuentes-mapas-y-lugares.md §3.1: consulta nwr + «out tags center», área por id de
    relación, leer phone y contact:phone (y website, email), filtrar office=government (trampa 4),
    cola larga mal cubierta (trampa 1: se anota un aviso cuando salen pocos), caché y pausa tras 429/406.
    docs/investigacion/repo-harvey.md §3.1: lista de espejos Overpass probados uno tras otro; si todos
    fallan NO se devuelve «mercado vacío» sin más, se anota el fallo (resultado error en intentos.jsonl);
    solo espejos con el planeta entero; término sin mapa -> nada, nunca un comodín que devuelva todo;
    mapa de términos en castellano; id_fuente = tipo/id y url_fuente a openstreetmap.org.
    Código propio: no se copia de repos ajenos.

Licencia de los datos: ODbL, «© colaboradores de OpenStreetMap».
"""
import re
import sys
import pathlib
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import comun  # noqa: E402

META = {
    "id": "osm", "nombre": "OpenStreetMap (Overpass)", "familia": "mapas",
    "paises": ["*"],
    "da": ["nombre", "direccion", "telefono", "web", "email", "horario", "lat", "lon", "categoria"],
    "coste": "gratis", "requiere": [],
    "por_defecto": True,
    "licencia": "ODbL", "atribucion": "© colaboradores de OpenStreetMap",
    "condiciones": "servidor público, uso razonable: una consulta cada vez, con pausa y caché",
    "estado_prueba": "funciona-sin-clave (2026-11-22)",
    "notas": "Cobertura buena en restauración y farmacias; floja en peluquerías, talleres, gestorías. "
             "Teléfono en ~24 % y web en ~15 % de los elementos (Segovia). Sin email casi nunca.",
}

# Servidores con el planeta entero, en orden de preferencia. Un servidor regional daría vacíos falsos.
SERVIDORES = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
PAUSA_REINTENTO = 6.0     # segundos antes de repetir UNA vez en el mismo servidor tras un 502/503/504
FALLOS_ANOTADOS = (406, 429, 502, 504)   # además de 500, 503 y cualquier otro no 2xx
LIMITE_DEFECTO = 500
CLAVES_NEGOCIO = ("shop", "amenity", "office", "craft", "healthcare", "tourism", "leisure")

# Etiquetas amplias cuando no se pide categoría (consulta general): no se usa shop=* sin más en amenity
# porque amenity incluye bancos, papeleras, aparcamientos...
AMENITY_NEGOCIO = ("restaurant|cafe|bar|pub|fast_food|pharmacy|dentist|clinic|doctors|veterinary|"
                   "driving_school|language_school|music_school|nightclub|ice_cream|biergarten|cinema|"
                   "theatre|gym|car_rental|car_wash|bicycle_rental|childcare|school|studio|"
                   "coworking_space|marketplace|post_office|bureau_de_change")
TURISMO_NEGOCIO = "hotel|hostel|guest_house|apartment|motel|camp_site|attraction|museum|gallery"
OCIO_NEGOCIO = "fitness_centre|sports_centre|dance|swimming_pool|bowling_alley|amusement_arcade|escape_game|yoga|pitch"
OFICINAS_PUBLICAS = ("government", "diplomatic", "political_party", "association", "foundation", "ngo", "religion")

# ---------------------------------------------------------------------------
# Taxonomía propia: (clave OSM "etiqueta=valor", etiqueta española, sinónimos)
# ---------------------------------------------------------------------------
TAXONOMIA = [
    # restauración
    ("amenity=restaurant", "Restaurantes", ["restaurante", "restauracion", "comer", "mesón", "asador", "marisqueria"]),
    ("amenity=cafe", "Cafeterías", ["cafeteria", "cafe", "cafetería", "desayunos"]),
    ("amenity=bar", "Bares", ["bar", "taberna", "tapas", "cerveceria"]),
    ("amenity=pub", "Pubs", ["pub", "irish pub", "bar de copas"]),
    ("amenity=fast_food", "Comida rápida", ["comida rapida", "hamburgueseria", "kebab", "pizzeria", "bocateria", "fast food", "para llevar"]),
    ("amenity=ice_cream", "Heladerías", ["heladeria", "helados"]),
    ("amenity=nightclub", "Discotecas", ["discoteca", "club nocturno", "sala de fiestas"]),
    ("shop=bakery", "Panaderías", ["panaderia", "panadero", "horno de pan", "pan"]),
    ("shop=pastry", "Pastelerías", ["pasteleria", "reposteria", "confiteria", "dulces"]),
    ("shop=confectionery", "Confiterías y dulces", ["golosinas", "chuches", "bombones", "bomboneria"]),
    ("shop=butcher", "Carnicerías", ["carniceria", "carnicero", "charcuteria"]),
    ("shop=seafood", "Pescaderías", ["pescaderia", "pescado", "marisco"]),
    ("shop=greengrocer", "Fruterías", ["fruteria", "verduleria", "frutas y verduras"]),
    ("shop=deli", "Ultramarinos y delicatessen", ["ultramarinos", "delicatessen", "charcuteria fina", "gourmet"]),
    ("shop=convenience", "Tiendas de barrio", ["tienda de barrio", "colmado", "alimentacion", "tienda 24 horas", "autoservicio"]),
    ("shop=supermarket", "Supermercados", ["supermercado", "super"]),
    ("shop=wine", "Bodegas y vinotecas", ["vinoteca", "bodega", "vinos", "licoreria"]),
    ("shop=alcohol", "Licorerías", ["licores", "licoreria", "bebidas alcoholicas"]),
    ("shop=beverages", "Distribución de bebidas", ["bebidas", "distribuidor de bebidas"]),
    ("shop=tea", "Teterías", ["teteria", "te"]),
    ("shop=coffee", "Tiendas de café", ["tienda de cafe", "cafe en grano", "torrefactor"]),
    ("shop=cheese", "Queserías", ["queseria", "quesos"]),
    ("shop=health_food", "Herbolarios y dietética", ["herbolario", "dietetica", "tienda ecologica", "productos naturales"]),
    ("shop=organic", "Tiendas ecológicas", ["ecologico", "bio", "tienda bio"]),
    # belleza y cuidado
    ("shop=hairdresser", "Peluquerías", ["peluqueria", "peluquero", "peluquerias", "barberia", "barbero", "pelu"]),
    ("shop=beauty", "Centros de belleza", ["belleza", "estetica", "centro de estetica", "salon de belleza", "manicura", "unas", "depilacion"]),
    ("shop=cosmetics", "Perfumerías y cosmética", ["perfumeria", "cosmetica", "cosmeticos"]),
    ("shop=massage", "Masajes", ["masaje", "masajes", "quiromasaje"]),
    ("shop=tattoo", "Tatuajes", ["tatuajes", "tatuador", "tattoo", "piercing"]),
    ("shop=chemist", "Droguerías", ["drogueria", "productos de limpieza", "perfumeria y drogueria"]),
    ("leisure=spa", "Spas", ["spa", "balneario", "centro de bienestar", "wellness"]),
    ("leisure=sauna", "Saunas", ["sauna"]),
    # salud
    ("amenity=pharmacy", "Farmacias", ["farmacia", "botica"]),
    ("amenity=dentist", "Dentistas", ["dentista", "clinica dental", "clinicas dentales", "odontologo", "odontologia", "ortodoncia"]),
    ("amenity=doctors", "Consultas médicas", ["medico", "consulta medica", "medicina general", "doctor"]),
    ("amenity=clinic", "Clínicas", ["clinica", "centro medico", "policlinica", "ambulatorio"]),
    ("amenity=veterinary", "Veterinarios", ["veterinario", "clinica veterinaria", "veterinaria", "mascotas salud"]),
    ("healthcare=physiotherapist", "Fisioterapeutas", ["fisioterapeuta", "fisioterapia", "fisio", "rehabilitacion"]),
    ("healthcare=psychotherapist", "Psicoterapeutas", ["psicologo", "psicologia", "psicoterapeuta", "terapia"]),
    ("healthcare=optometrist", "Optometristas", ["optometrista", "optometria"]),
    ("shop=optician", "Ópticas", ["optica", "gafas", "opticas", "optico"]),
    ("shop=hearing_aids", "Audioprótesis", ["audifonos", "audiologia", "audioprotesista", "aparatos auditivos"]),
    ("shop=medical_supply", "Ortopedias y material sanitario", ["ortopedia", "material sanitario", "sanitaria"]),
    ("healthcare=podiatrist", "Podólogos", ["podologo", "podologia", "quiropodista"]),
    ("healthcare=alternative", "Medicina alternativa", ["acupuntura", "naturopata", "homeopatia", "medicina alternativa"]),
    ("healthcare=laboratory", "Laboratorios clínicos", ["laboratorio", "analisis clinicos"]),
    ("healthcare=nutrition_counselling", "Nutrición", ["nutricionista", "dietista", "nutricion"]),
    ("amenity=hospital", "Hospitales", ["hospital"]),
    ("amenity=nursing_home", "Residencias", ["residencia de mayores", "geriatrico", "residencia"]),
    # deporte y ocio
    ("leisure=fitness_centre", "Gimnasios", ["gimnasio", "gym", "fitness", "centro deportivo", "crossfit"]),
    ("leisure=sports_centre", "Polideportivos", ["polideportivo", "centro deportivo", "padel", "pistas de padel"]),
    ("leisure=dance", "Academias de baile", ["baile", "academia de baile", "escuela de baile"]),
    ("sport=yoga", "Yoga y pilates", ["yoga", "pilates"]),
    ("leisure=swimming_pool", "Piscinas", ["piscina"]),
    ("leisure=bowling_alley", "Bolera", ["bolera", "bolos"]),
    ("leisure=escape_game", "Escape rooms", ["escape room", "sala de escape"]),
    ("amenity=cinema", "Cines", ["cine"]),
    ("amenity=theatre", "Teatros", ["teatro"]),
    ("shop=sports", "Tiendas de deporte", ["deportes", "tienda de deporte", "material deportivo"]),
    ("shop=bicycle", "Tiendas de bicicletas", ["bicicletas", "tienda de bicicletas", "bici"]),
    ("shop=outdoor", "Montaña y aire libre", ["montana", "camping y aventura", "outdoor"]),
    ("shop=fishing", "Pesca", ["pesca", "articulos de pesca"]),
    ("shop=hunting", "Caza", ["caza", "armeria"]),
    ("shop=toys", "Jugueterías", ["jugueteria", "juguetes"]),
    ("shop=games", "Juegos de mesa", ["juegos de mesa", "ludoteca tienda", "videojuegos tienda"]),
    ("shop=video_games", "Videojuegos", ["videojuegos", "consolas"]),
    ("shop=musical_instrument", "Instrumentos musicales", ["instrumentos musicales", "tienda de musica", "guitarras"]),
    ("shop=travel_agency", "Agencias de viajes", ["agencia de viajes", "viajes"]),
    # moda y hogar
    ("shop=clothes", "Tiendas de ropa", ["ropa", "tienda de ropa", "moda", "boutique", "textil"]),
    ("shop=shoes", "Zapaterías", ["zapateria", "zapatos", "calzado"]),
    ("shop=jewelry", "Joyerías", ["joyeria", "joyas", "relojeria"]),
    ("shop=bag", "Bolsos y complementos", ["bolsos", "complementos", "marroquineria"]),
    ("shop=fabric", "Telas y mercería", ["telas", "merceria", "costura tienda"]),
    ("shop=tailor", "Sastrerías y arreglos", ["sastreria", "arreglos de ropa", "modista", "costurera"]),
    ("shop=laundry", "Lavanderías", ["lavanderia", "tintoreria", "lavado de ropa"]),
    ("shop=dry_cleaning", "Tintorerías", ["tintoreria", "limpieza en seco"]),
    ("shop=furniture", "Muebles", ["muebles", "tienda de muebles", "mueblerias", "muebleria"]),
    ("shop=interior_decoration", "Decoración", ["decoracion", "decoracion del hogar", "interiorismo"]),
    ("shop=kitchen", "Cocinas", ["cocinas", "tienda de cocinas", "muebles de cocina"]),
    ("shop=bed", "Colchones y camas", ["colchones", "colchoneria", "camas"]),
    ("shop=carpet", "Alfombras", ["alfombras", "moquetas"]),
    ("shop=curtain", "Cortinas", ["cortinas", "estores"]),
    ("shop=houseware", "Menaje", ["menaje", "articulos del hogar", "bazar de hogar"]),
    ("shop=variety_store", "Bazares", ["bazar", "todo a cien", "tienda de chinos"]),
    ("shop=florist", "Floristerías", ["floristeria", "flores", "florista"]),
    ("shop=garden_centre", "Viveros y jardinería", ["vivero", "jardineria", "centro de jardineria", "plantas"]),
    ("shop=gift", "Regalos", ["regalos", "tienda de regalos", "souvenirs"]),
    ("shop=stationery", "Papelerías", ["papeleria", "material de oficina"]),
    ("shop=books", "Librerías", ["libreria", "libros"]),
    ("shop=second_hand", "Segunda mano", ["segunda mano", "tienda de segunda mano", "compraventa", "rastro"]),
    ("shop=antiques", "Antigüedades", ["antiguedades", "anticuario"]),
    ("shop=art", "Arte", ["arte", "tienda de arte", "marcos"]),
    ("shop=frame", "Enmarcación", ["enmarcacion", "cuadros", "marcos"]),
    ("shop=pet", "Tiendas de mascotas", ["tienda de mascotas", "mascotas", "animales tienda", "pienso"]),
    ("shop=pet_grooming", "Peluquería canina", ["peluqueria canina", "peluqueria de mascotas", "estetica canina"]),
    # tecnología y oficina
    ("shop=electronics", "Electrónica", ["electronica", "electrodomesticos", "tienda de electronica"]),
    ("shop=appliance", "Electrodomésticos", ["electrodomestico", "electrodomesticos", "linea blanca"]),
    ("shop=mobile_phone", "Telefonía móvil", ["telefonia", "tienda de moviles", "reparacion de moviles", "movil", "moviles"]),
    ("shop=computer", "Informática", ["informatica", "ordenadores", "tienda de informatica", "reparacion de ordenadores"]),
    ("shop=copyshop", "Copisterías", ["copisteria", "fotocopias", "reprografia", "impresion"]),
    ("shop=printing", "Imprentas", ["imprenta", "rotulacion", "artes graficas"]),
    ("shop=photo", "Fotografía", ["fotografia tienda", "revelado", "tienda de fotografia"]),
    ("craft=photographer", "Fotógrafos", ["fotografo", "estudio de fotografia", "fotografia"]),
    ("shop=locksmith", "Cerrajerías", ["cerrajeria", "cerrajero", "llaves", "duplicado de llaves"]),
    ("craft=locksmith", "Cerrajeros", ["cerrajero", "cerrajeria urgente"]),
    ("shop=kiosk", "Quioscos", ["quiosco", "kiosco", "prensa", "estanco quiosco"]),
    ("shop=tobacco", "Estancos", ["estanco", "tabaco", "tabaqueria"]),
    ("shop=e-cigarette", "Vapeo", ["vapeo", "cigarrillos electronicos", "vaper"]),
    ("shop=lottery", "Loterías", ["loteria", "administracion de loteria"]),
    ("shop=funeral_directors", "Funerarias", ["funeraria", "tanatorio", "pompas funebres"]),
    ("amenity=post_office", "Correos", ["correos", "oficina de correos"]),
    # motor
    ("shop=car_repair", "Talleres mecánicos", ["taller", "taller mecanico", "mecanico", "taller de coches", "reparacion de coches", "mecanica"]),
    ("shop=car", "Concesionarios", ["concesionario", "venta de coches", "coches", "automocion", "compraventa de coches"]),
    ("shop=car_parts", "Recambios de coche", ["recambios", "repuestos", "recambios de coche", "accesorios de coche"]),
    ("shop=tyres", "Neumáticos", ["neumaticos", "ruedas", "taller de neumaticos"]),
    ("shop=motorcycle", "Motos", ["motos", "concesionario de motos", "taller de motos"]),
    ("shop=motorcycle_repair", "Taller de motos", ["reparacion de motos", "taller de motos"]),
    ("shop=bicycle_repair", "Reparación de bicicletas", ["reparacion de bicicletas", "taller de bicis"]),
    ("amenity=car_wash", "Lavaderos de coches", ["lavadero", "lavadero de coches", "autolavado"]),
    ("amenity=car_rental", "Alquiler de coches", ["alquiler de coches", "rent a car", "alquiler de furgonetas"]),
    ("amenity=driving_school", "Autoescuelas", ["autoescuela", "carnet de conducir", "permiso de conducir"]),
    ("amenity=fuel", "Gasolineras", ["gasolinera", "estacion de servicio", "combustible"]),
    # construcción, hogar y oficios
    ("shop=hardware", "Ferreterías", ["ferreteria", "ferretero", "herramientas"]),
    ("shop=doityourself", "Bricolaje", ["bricolaje", "bricolage", "almacen de bricolaje"]),
    ("shop=paint", "Pinturas", ["pinturas", "tienda de pinturas", "pintura tienda"]),
    ("shop=trade", "Suministros profesionales", ["suministros", "suministros industriales", "almacen de materiales"]),
    ("shop=building_materials", "Materiales de construcción", ["materiales de construccion", "almacen de construccion", "cementos"]),
    ("shop=tiles", "Azulejos y cerámica", ["azulejos", "ceramica", "pavimentos", "baldosas"]),
    ("shop=bathroom_furnishing", "Baños y sanitarios", ["sanitarios", "muebles de bano", "bano"]),
    ("shop=electrical", "Material eléctrico", ["material electrico", "electricidad tienda", "iluminacion", "lamparas"]),
    ("shop=glaziery", "Vidrierías", ["vidrieria", "cristaleria", "cristalero", "vidrios"]),
    ("shop=doors", "Puertas y ventanas", ["puertas", "ventanas", "carpinteria de aluminio"]),
    ("craft=carpenter", "Carpinteros", ["carpintero", "carpinteria", "ebanista", "ebanisteria", "carpinteria de madera"]),
    ("craft=plumber", "Fontaneros", ["fontanero", "fontaneria", "plomero", "fontanero urgente"]),
    ("craft=electrician", "Electricistas", ["electricista", "instalaciones electricas", "electricidad"]),
    ("craft=painter", "Pintores", ["pintor", "pintores", "pintura de pisos", "pintura"]),
    ("craft=hvac", "Climatización", ["climatizacion", "aire acondicionado", "calefaccion", "instalador de climatizacion", "calderas"]),
    ("craft=roofer", "Tejados", ["tejados", "cubiertas", "tejador", "impermeabilizacion"]),
    ("craft=builder", "Constructores", ["constructor", "construccion", "reformas", "albanil", "albanileria", "obras"]),
    ("craft=tiler", "Alicatadores", ["alicatador", "solador", "alicatados"]),
    ("craft=plasterer", "Yeseros", ["yesero", "escayolista", "pladur"]),
    ("craft=gardener", "Jardineros", ["jardinero", "jardineria servicio", "mantenimiento de jardines"]),
    ("craft=glaziery", "Cristaleros", ["cristalero", "vidriero"]),
    ("craft=metal_construction", "Cerrajería metálica", ["cerrajeria metalica", "herrero", "herreria", "metalisteria", "soldador"]),
    ("craft=window_construction", "Carpintería de ventanas", ["carpinteria de ventanas", "ventanas pvc", "aluminio"]),
    ("craft=upholsterer", "Tapiceros", ["tapicero", "tapiceria"]),
    ("craft=shoemaker", "Zapateros", ["zapatero remendon", "arreglo de calzado", "reparacion de calzado"]),
    ("craft=tailor", "Sastres", ["sastre", "costurero", "arreglos"]),
    ("craft=watchmaker", "Relojeros", ["relojero", "reparacion de relojes"]),
    ("craft=jeweller", "Joyeros artesanos", ["orfebre", "joyero"]),
    ("craft=brewery", "Cerveceras artesanas", ["cerveceria artesana", "cervecera", "fabrica de cerveza"]),
    ("craft=winery", "Bodegas de vino", ["bodega de vino", "vinatero", "bodegas"]),
    ("craft=sculptor", "Escultores", ["escultor", "escultura"]),
    ("craft=pottery", "Alfarería", ["alfareria", "ceramista", "ceramica artesana"]),
    ("craft=stonemason", "Canteros", ["cantero", "marmolista", "marmoleria", "piedra"]),
    ("craft=cleaning", "Limpieza", ["limpieza", "empresa de limpieza", "limpiezas"]),
    ("craft=handicraft", "Artesanía", ["artesania", "artesano"]),
    ("craft=caterer", "Catering", ["catering", "servicio de catering", "banquetes"]),
    ("craft=confectionery", "Obradores de dulces", ["obrador", "obrador de dulces"]),
    ("craft=bakery", "Obradores de pan", ["obrador de pan"]),
    ("craft=printer", "Impresores", ["impresor", "serigrafia", "estampacion"]),
    # servicios profesionales
    ("office=lawyer", "Abogados", ["abogado", "abogados", "bufete", "despacho de abogados", "letrado"]),
    ("office=accountant", "Contables y gestorías", ["gestoria", "gestor", "asesoria", "asesoria fiscal", "contable", "contabilidad", "contador"]),
    ("office=tax_advisor", "Asesores fiscales", ["asesor fiscal", "asesoria fiscal", "impuestos", "declaracion de la renta"]),
    ("office=estate_agent", "Inmobiliarias", ["inmobiliaria", "agencia inmobiliaria", "agente inmobiliario", "fincas", "alquiler de pisos"]),
    ("office=insurance", "Seguros", ["seguros", "aseguradora", "correduria de seguros", "mediador de seguros"]),
    ("office=financial", "Servicios financieros", ["financiera", "asesor financiero", "prestamos", "financiero"]),
    ("office=financial_advisor", "Asesores financieros", ["asesor financiero", "planificacion financiera"]),
    ("office=architect", "Arquitectos", ["arquitecto", "estudio de arquitectura", "arquitectura"]),
    ("office=engineer", "Ingenieros", ["ingeniero", "ingenieria", "estudio de ingenieria"]),
    ("office=surveyor", "Topógrafos", ["topografo", "topografia", "agrimensor"]),
    ("office=employment_agency", "Empresas de empleo", ["empresa de trabajo temporal", "ett", "agencia de colocacion", "empleo", "recursos humanos"]),
    ("office=travel_agent", "Agencias de viaje (oficina)", ["agencia de viajes oficina"]),
    ("office=advertising_agency", "Agencias de publicidad", ["agencia de publicidad", "publicidad", "marketing", "agencia de marketing", "agencia de comunicacion"]),
    ("office=it", "Informática y software", ["empresa de informatica", "software", "desarrollo web", "consultoria informatica", "tecnologia"]),
    ("office=company", "Empresas (oficinas)", ["empresa", "oficina", "sede"]),
    ("office=coworking", "Coworking", ["coworking", "espacio de trabajo compartido"]),
    ("office=notary", "Notarías", ["notaria", "notario"]),
    ("office=educational_institution", "Centros de formación", ["centro de formacion", "formacion", "academia profesional"]),
    ("office=consulting", "Consultorías", ["consultoria", "consultor", "consultora"]),
    ("office=research", "Investigación", ["investigacion", "laboratorio de investigacion"]),
    ("office=logistics", "Logística", ["logistica", "transporte de mercancias", "mensajeria"]),
    ("office=moving_company", "Mudanzas", ["mudanzas", "empresa de mudanzas", "trasteros"]),
    ("office=security", "Seguridad", ["seguridad privada", "alarmas", "empresa de seguridad"]),
    ("office=translator", "Traductores", ["traductor", "traduccion", "traducciones"]),
    ("office=graphic_design", "Diseño gráfico", ["diseno grafico", "diseñador grafico", "estudio de diseno"]),
    ("office=association", "Asociaciones", ["asociacion", "asociaciones"]),
    ("office=energy_supplier", "Energía", ["energia", "comercializadora de energia", "luz y gas", "placas solares"]),
    # educación y cuidado
    ("amenity=language_school", "Academias de idiomas", ["academia de idiomas", "idiomas", "ingles", "escuela de idiomas"]),
    ("amenity=music_school", "Escuelas de música", ["escuela de musica", "academia de musica", "conservatorio"]),
    ("amenity=childcare", "Guarderías", ["guarderia", "escuela infantil", "ludoteca"]),
    ("amenity=school", "Colegios", ["colegio", "escuela", "instituto"]),
    ("amenity=prep_school", "Academias de refuerzo", ["academia", "academia de refuerzo", "clases particulares", "oposiciones"]),
    ("amenity=driving_school", "Autoescuelas", ["autoescuela"]),
    # alojamiento y turismo
    ("tourism=hotel", "Hoteles", ["hotel", "hoteles", "alojamiento"]),
    ("tourism=hostel", "Hostales", ["hostal", "albergue", "hostel"]),
    ("tourism=guest_house", "Casas rurales y pensiones", ["casa rural", "pension", "casa de huespedes", "bed and breakfast"]),
    ("tourism=apartment", "Apartamentos turísticos", ["apartamento turistico", "apartamentos", "vivienda turistica"]),
    ("tourism=camp_site", "Campings", ["camping", "area de acampada"]),
    ("tourism=gallery", "Galerías de arte", ["galeria de arte", "galeria"]),
    ("tourism=museum", "Museos", ["museo"]),
    ("tourism=attraction", "Atracciones", ["atraccion turistica", "visitas guiadas"]),
]

_CLAVES_GENERICAS = (
    ("shop=*", "Todas las tiendas (muy amplio)", ["todas las tiendas", "comercios", "comercio", "tiendas"]),
    ("craft=*", "Todos los oficios (muy amplio)", ["todos los oficios", "oficios", "artesanos y oficios"]),
    ("office=*", "Todas las oficinas (muy amplio, sin públicas)", ["todas las oficinas", "oficinas"]),
    ("healthcare=*", "Toda la sanidad (muy amplio)", ["sanidad", "salud", "sanitario"]),
)


def _stem(s):
    s = comun.sin_tildes(s or "").lower().strip()
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    s = " ".join(w[:-2] if len(w) > 5 and w.endswith("es") else (w[:-1] if len(w) > 3 and w.endswith("s") else w)
                 for w in s.split())
    return s


_INDICE = []     # (clave, etiqueta, [sinonimos stem])


def _construir_indice():
    if _INDICE:
        return
    for clave, etq, sins in list(TAXONOMIA) + list(_CLAVES_GENERICAS):
        _INDICE.append((clave, etq, {_stem(x) for x in sins} | {_stem(etq)}))


def categorias(texto):
    """Términos de OSM que casan con un texto libre ('dentista', 'peluquería', 'taller').
    -> [{"clave": "amenity=dentist", "etiqueta": "Dentistas", "n": None}, ...]. [] si no hay mapa:
    nunca devuelve un comodín que traiga toda la ciudad. Sin texto, devuelve el catálogo entero."""
    _construir_indice()
    t = _stem(texto)
    if not t:
        return [{"clave": c, "etiqueta": e, "n": None} for c, e, _ in _INDICE if not c.endswith("=*")]
    # una clave OSM escrita tal cual («shop=bakery») también vale
    m = re.fullmatch(r"([a-z_:]+)=([a-z0-9_;|]+)", (texto or "").strip().lower())
    if m:
        for c, e, _ in _INDICE:
            if c == m.group(0):
                return [{"clave": c, "etiqueta": e, "n": None}]
        return [{"clave": m.group(0), "etiqueta": m.group(0), "n": None}]
    puntuadas = []
    for clave, etq, sins in _INDICE:
        pt = 0
        if t in sins:
            pt = 100
        else:
            for s in sins:
                if len(t) >= 4 and (re.search(r"\b%s\b" % re.escape(t), s) or re.search(r"\b%s\b" % re.escape(s), t)) and len(s) >= 3:
                    pt = max(pt, 50)
        if pt:
            puntuadas.append((-pt, len(puntuadas), clave, etq))
    puntuadas.sort()
    out, vistos = [], set()
    for _, _, clave, etq in puntuadas:
        if clave not in vistos:
            vistos.add(clave)
            out.append({"clave": clave, "etiqueta": etq, "n": None})
    return out


def _etiqueta_de(clave):
    _construir_indice()
    for c, e, _ in _INDICE:
        if c == clave:
            return e
    return None


# ---------------------------------------------------------------------------
# Consulta Overpass
# ---------------------------------------------------------------------------
def _alcance(consulta):
    """-> (texto del filtro de alcance, descripcion) o (None, motivo)."""
    zona = consulta.get("zona") or {}
    osm_id, osm_t = zona.get("osm_id"), (zona.get("osm_type") or "")
    if osm_id and str(osm_t).lower() in ("relation", "way"):
        base = 3600000000 if str(osm_t).lower() == "relation" else 2400000000
        try:
            aid = base + int(osm_id)
            return "(area:%d)" % aid, "área %d (%s %s)" % (aid, osm_t, osm_id)
        except (TypeError, ValueError):
            pass
    try:
        if consulta.get("lat") is not None and consulta.get("lon") is not None and consulta.get("radio_km"):
            r = int(float(consulta["radio_km"]) * 1000)
            return "(around:%d,%.6f,%.6f)" % (r, float(consulta["lat"]), float(consulta["lon"])), \
                "radio %d m" % r
        bb = consulta.get("bbox") or zona.get("bbox")
        if bb and len(bb) == 4:
            s, o, n, e = (float(x) for x in bb)
            return "(%.6f,%.6f,%.6f,%.6f)" % (s, o, n, e), "bbox"
        if zona.get("lat") is not None and zona.get("lon") is not None:
            r = int(float(consulta.get("radio_km") or 5) * 1000)
            return "(around:%d,%.6f,%.6f)" % (r, float(zona["lat"]), float(zona["lon"])), "radio %d m en torno a la zona" % r
    except (TypeError, ValueError):
        pass
    return None, "falta la zona: da zona, lat/lon/radio_km o bbox"


def _filtros(claves):
    """['shop=bakery','shop=hairdresser','craft=*'] -> lista de filtros Overpass agrupados por etiqueta."""
    por = {}
    for c in claves:
        if "=" not in c:
            continue
        k, v = c.split("=", 1)
        k, v = k.strip(), v.strip()
        if not re.fullmatch(r"[a-z_:]+", k) or not re.fullmatch(r"[a-zA-Z0-9_:;|*]+", v):
            continue
        por.setdefault(k, []).append(v)
    out = []
    for k, vs in por.items():
        if "*" in vs:
            out.append('["%s"]' % k)
        else:
            vals = sorted({x for v in vs for x in v.split("|") if x})
            out.append('["%s"~"^(%s)$"]' % (k, "|".join(vals)))
    return out


def _filtros_generales():
    return ['["shop"]', '["craft"]', '["office"]', '["healthcare"]',
            '["amenity"~"^(%s)$"]' % AMENITY_NEGOCIO, '["tourism"~"^(%s)$"]' % TURISMO_NEGOCIO,
            '["leisure"~"^(%s)$"]' % OCIO_NEGOCIO]


def construir_consulta(alcance, filtros, limite, timeout=60):
    cuerpo = "".join('nwr%s["name"]%s;' % (f, alcance) for f in filtros)
    return "[out:json][timeout:%d];(%s);out tags center %d;" % (int(timeout), cuerpo, int(limite))


def _pedir(consulta_op, servidores, timeout_srv):
    """Prueba un servidor tras otro. -> (elementos | None, motivo, servidor)."""
    motivos = []
    for url in servidores:
        t0 = time.time()
        host = re.sub(r"^https?://([^/]+).*", r"\1", url)
        r = comun.http_post(url, datos={"data": consulta_op}, timeout=int(timeout_srv) + 30,
                            cache_dias=1, pausa=2.0, robots=False)
        if not r.ok and not r.muro and (r.status or 0) in (502, 503, 504):
            # pasarela con un mal momento (se vio en pruebas reales): una sola repetición, tras una pausa
            comun.anotar_intento("descubrir", "osm", "error", "%s: HTTP %s, se repite una vez" % (host, r.status),
                                 0, time.time() - t0)
            time.sleep(PAUSA_REINTENTO)
            r = comun.http_post(url, datos={"data": consulta_op}, timeout=int(timeout_srv) + 30,
                                cache_dias=1, pausa=2.0, robots=False)
        if r.ok:
            js = r.json()
            if isinstance(js, dict) and isinstance(js.get("elements"), list):
                rem = js.get("remark") or ""
                if rem and "runtime error" in rem.lower() and not js["elements"]:
                    motivos.append("%s: %s" % (host, rem[:120]))
                    comun.anotar_intento("descubrir", "osm", "error", "%s: %s" % (host, rem[:160]), 0, time.time() - t0)
                    continue
                if rem:
                    comun.anotar_intento("descubrir", "osm", "error",
                                         "%s devolvió resultado parcial: %s" % (host, rem[:160]),
                                         len(js["elements"]), time.time() - t0)
                return js["elements"], "", url
            motivos.append("%s: respuesta que no es JSON de Overpass" % host)
            comun.anotar_intento("descubrir", "osm", "error", motivos[-1], 0, time.time() - t0)
            continue
        st = r.status or 0
        if r.muro or st in FALLOS_ANOTADOS:
            motivo = "%s: HTTP %s (%s)" % (host, st, "saturado o límite de uso" if st in (406, 429) else "servidor caído o lento")
            comun.anotar_intento("descubrir", "osm", "muro" if st == 429 or r.muro else "error", motivo, 0, time.time() - t0)
        else:
            motivo = "%s: %s" % (host, r.error or "HTTP %s" % st)
            comun.anotar_intento("descubrir", "osm", "error", motivo, 0, time.time() - t0)
        motivos.append(motivo)
    return None, "; ".join(motivos) or "sin servidores", None


# ---------------------------------------------------------------------------
# Elemento OSM -> registro crudo
# ---------------------------------------------------------------------------
def _separar(valor):
    return [x.strip() for x in re.split(r"[;,/]", valor or "") if x.strip()]


def _primero(tags, *claves):
    for c in claves:
        v = (tags.get(c) or "").strip()
        if v:
            return v
    return ""


def _clave_categoria(tags):
    for k in CLAVES_NEGOCIO:
        v = tags.get(k)
        if v and v != "yes":
            return "%s=%s" % (k, v.split(";")[0].strip())
    for k in CLAVES_NEGOCIO:
        if tags.get(k):
            return "%s=%s" % (k, tags[k])
    if tags.get("sport") == "yoga":
        return "sport=yoga"
    return ""


def _es_publica(tags):
    return tags.get("office") in OFICINAS_PUBLICAS or tags.get("amenity") in ("townhall", "courthouse", "police", "fire_station")


def elemento_a_registro(el):
    """Convierte un elemento de Overpass en registro crudo, o None si no sirve (sin nombre, público...)."""
    tags = el.get("tags") or {}
    nombre = _primero(tags, "name", "brand", "operator")
    if not nombre or _es_publica(tags):
        return None
    tipo, oid = el.get("type"), el.get("id")
    if tipo not in ("node", "way", "relation") or oid is None:
        return None
    lat = el.get("lat") if el.get("lat") is not None else (el.get("center") or {}).get("lat")
    lon = el.get("lon") if el.get("lon") is not None else (el.get("center") or {}).get("lon")
    calle = _primero(tags, "addr:street")
    num = _primero(tags, "addr:housenumber")
    direccion = (calle + (" " + num if num else "")).strip() or _primero(tags, "addr:place", "addr:full")
    tels = []
    for k in ("phone", "contact:phone", "mobile", "contact:mobile"):
        for t in _separar(tags.get(k)):
            if t not in tels:
                tels.append(t)
    web = _primero(tags, "website", "contact:website", "url")
    email = _separar(_primero(tags, "email", "contact:email"))
    redes = {}
    for k, nom in (("contact:facebook", "facebook"), ("facebook", "facebook"), ("contact:instagram", "instagram"),
                   ("instagram", "instagram"), ("contact:twitter", "twitter"), ("contact:youtube", "youtube"),
                   ("contact:tiktok", "tiktok"), ("contact:telegram", "telegram")):
        if tags.get(k) and nom not in redes:
            redes[nom] = tags[k]
    wa = _primero(tags, "contact:whatsapp", "whatsapp")
    if wa:
        redes["whatsapp"] = wa
    ck = _clave_categoria(tags)
    marca = _primero(tags, "brand", "operator:brand")
    extra = {"tags_osm": {k: v for k, v in tags.items() if k in CLAVES_NEGOCIO or k in ("brand", "operator", "cuisine", "branch")}}
    if marca:
        extra["marca"] = marca
        extra["cadena"] = True
    if tags.get("brand:wikidata"):
        extra["marca_wikidata"] = tags["brand:wikidata"]
        extra["cadena"] = True
    if tags.get("operator") and not marca:
        extra["operador"] = tags["operator"]
    if wa:
        extra["whatsapp"] = wa
    if len(email) > 1:
        extra["emails_adicionales"] = email[1:]
    cp = _primero(tags, "addr:postcode")
    reg = comun.registro_crudo(
        nombre=nombre, direccion=direccion, cp=cp,
        municipio=_primero(tags, "addr:city", "addr:town", "addr:village", "addr:municipality"),
        provincia=_primero(tags, "addr:province", "addr:state"),
        pais=(_primero(tags, "addr:country") or "").upper() or None,
        lat=lat, lon=lon,
        telefono_1=tels[0] if tels else "", telefono_2=tels[1] if len(tels) > 1 else "",
        email=email[0] if email else "", web=web, redes=redes,
        categoria=_etiqueta_de(ck) or ck, categoria_fuente=ck,
        horario=_primero(tags, "opening_hours"),
        fuente="osm", id_fuente="%s/%s" % (tipo, oid),
        url_fuente="https://www.openstreetmap.org/%s/%s" % (tipo, oid),
        licencia=META["licencia"], atribucion=META["atribucion"],
        fecha_dato=_primero(tags, "check_date", "survey:date") or None,
        metodo="api", es_persona_fisica=None, decisor=None, senales=[], confianza_fuente=0.6,
        extra=extra,
    )
    return reg


def buscar(consulta):
    """Generador de registros crudos de OpenStreetMap. Nunca lanza excepción: si Overpass falla en
    todos los servidores lo deja anotado en intentos.jsonl y no devuelve nada."""
    t0 = time.time()
    try:
        consulta = consulta or {}
        extra = consulta.get("extra") or {}
        try:
            limite = int(consulta.get("limite") or LIMITE_DEFECTO)
        except (TypeError, ValueError):
            limite = LIMITE_DEFECTO
        limite = max(1, limite)
        alc, desc = _alcance(consulta)
        if alc is None:
            comun.anotar_intento("descubrir", "osm", "no_aplica", desc, 0, 0)
            return
        claves = list(consulta.get("categorias") or [])
        if not claves and consulta.get("texto"):
            claves = [c["clave"] for c in categorias(consulta["texto"])]
            if not claves:
                comun.anotar_intento("descubrir", "osm", "no_aplica",
                                     "«%s» no tiene equivalente en OpenStreetMap: no se lanza una consulta "
                                     "genérica que traería todo" % consulta["texto"], 0, 0)
                return
        filtros = _filtros(claves) if claves else _filtros_generales()
        if claves and not filtros:
            comun.anotar_intento("descubrir", "osm", "no_aplica", "categorías sin formato etiqueta=valor", 0, 0)
            return
        tmo = int(extra.get("timeout") or 60)
        op = construir_consulta(alc, filtros, limite * 2 if limite < 5000 else limite, tmo)
        servidores = list(extra.get("servidores") or SERVIDORES)
        elementos, motivo, srv = _pedir(op, servidores, tmo)
        if elementos is None:
            comun.anotar_intento("descubrir", "osm", "error", "Overpass no respondió en ningún servidor: " + motivo,
                                 0, time.time() - t0)
            return
        registros, vistos = [], set()
        for el in elementos:
            try:
                reg = elemento_a_registro(el)
            except Exception:
                reg = None
            if reg and reg["id_fuente"] not in vistos:
                vistos.add(reg["id_fuente"])
                registros.append(reg)
        # cadenas sin etiqueta brand: mismo nombre 3 veces o más en el resultado
        cuentan = {}
        for r in registros:
            k = comun.norm_nombre(r["nombre"])[0]
            cuentan[k] = cuentan.get(k, 0) + 1
        for r in registros:
            k = comun.norm_nombre(r["nombre"])[0]
            if cuentan.get(k, 0) >= 3 and k and not r["extra"].get("cadena"):
                r["extra"]["cadena"] = True
                r["extra"]["marca"] = r["nombre"]
                r["extra"]["cadena_inferida"] = True
        if extra.get("sin_cadenas"):
            registros = [r for r in registros if not r["extra"].get("cadena")]
        registros = registros[:limite]
        aviso = ""
        if len(registros) < 10:
            aviso = " Cobertura baja en este sector: OpenStreetMap suele quedarse corto en comercios pequeños; prueba otra fuente."
        comun.anotar_intento("descubrir", "osm", "hit" if registros else "miss",
                             "%s; %d elementos de %s.%s" % (desc, len(elementos), srv, aviso), len(registros),
                             time.time() - t0)
        for r in registros:
            yield r
    except GeneratorExit:
        raise
    except Exception as e:
        comun.anotar_intento("descubrir", "osm", "error", "fallo inesperado: %s" % e, 0, time.time() - t0)
        return


def registrar(sub):
    sub.add_argument("--sin-cadenas", action="store_true",
                     help="osm: deja fuera las cadenas (etiqueta brand o nombre repetido 3 veces)")
