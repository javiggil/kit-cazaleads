---
titulo: Fuentes de geografía, rutas y canal de venta en frío (cazaleads)
fecha: 2026-11-22
---

# Geografía, rutas y canal de venta en frío

Ficha de investigación para la skill «cazaleads». Todas las pruebas se hicieron el 2026-11-22 con peticiones GET/POST de lectura, pocas, con pausa de 1-3 s y un User-Agent identificado (`cazaleads-research/0.1 (...)`). Los ejemplos de respuesta son direcciones públicas de calle (sin datos de personas). Lo que no se comprobó aparece como «sin comprobar».

Punto de prueba usado en todo: Calle Mayor 1, Madrid (28013) y dos puntos cercanos del centro de Madrid.

## 1. Tabla resumen

| Fuente | País | Qué da | Coste | Estado de la prueba (2026-11-22) | Condiciones de uso |
|---|---|---|---|---|---|
| Nominatim (nominatim.openstreetmap.org) | Mundial | Geocodificar y geocodificación inversa con desglose de dirección | Gratis | funciona-sin-clave (403 si el User-Agent es genérico) | Máx. 1 req/s absoluto; User-Agent propio; caché obligatoria; por lotes solo 1 hilo y 4 req/min si es recurrente; sin autocompletar; ODbL |
| Photon (photon.komoot.io) | Mundial | Geocodificar con sesgo de ubicación y filtros | Gratis | funciona-sin-clave (`lang=es` NO vale; usar `default`) | «Uso razonable»; puede limitar o bloquear; sin garantías |
| CartoCiudad (IGN) | España | Geocodificador oficial de portales, calles, códigos postales y referencia catastral | Gratis | funciona-sin-clave | Licencia abierta del IGN (atribución); límites numéricos sin comprobar |
| OSRM demo (router.project-osrm.org) | Mundial | Rutas y matrices, SOLO coche | Gratis | funciona-sin-clave (ignora el perfil: siempre coche) | 1 req/s; no comercial razonable; sin garantías |
| FOSSGIS routing (routing.openstreetmap.de, routed-foot / routed-car / routed-bike) | Mundial | Rutas, matrices y `trip` (TSP) a pie, coche, bici | Gratis | funciona-sin-clave | Máx. 1 req/s; prohíbe webs de mucho tráfico y descargas masivas |
| Valhalla FOSSGIS (valhalla1.openstreetmap.de) | Mundial | `route`, `sources_to_targets` (matriz), `optimized_route` (TSP), a pie | Gratis | funciona-sin-clave | Fair use ~1 req/s por usuario; solo desarrollo y pruebas; 429 si se pasa |
| openrouteservice (api.openrouteservice.org) | Mundial | Rutas, matriz, geocodificación, optimización | Gratis con cuota / de pago | necesita-clave («Authorization field missing») | Cuotas del plan gratuito: sin comprobar (la página de planes no cargó) |
| Overpass API (overpass-api.de) | Mundial | Comercios y POI de OSM con teléfono y web si el mapeador los puso | Gratis | funciona-sin-clave | Uso razonable; consultas pequeñas; ODbL. Fuera del alcance geo pero útil para leads |
| Google Maps URLs (`/maps/dir/?api=1`) | Mundial | Enlace de ruta con paradas, sin clave | Gratis | funciona-sin-clave (302 ok) | Máx. 9 paradas intermedias en escritorio, 3 en navegador móvil; URL ≤ 2048 caracteres |
| Apple Maps (maps.apple.com) | Mundial | Enlace de ruta origen-destino | Gratis | funciona-sin-clave (301 a la URL nueva) | Una sola parada final documentada; varias paradas por URL: sin comprobar en dispositivo |
| Leaflet 1.9.4 (unpkg) + teselas OSM | Mundial | Mapa en HTML autocontenido | Gratis | funciona-sin-clave (JS 200, tesela 200) | Atribución visible, User-Agent/Referer válido, sin prefetch ni offline, sin HTTP plano |
| Haversine / NN / 2-opt en Python estándar | n/a | Distancia y orden de ruta | Gratis | funciona (probado local) | Sin límites |

## 2. Detalle por fuente

### 2.1 Nominatim

Consulta exacta que funcionó:

```
GET https://nominatim.openstreetmap.org/search?q=Calle+Mayor+1,+Madrid&format=jsonv2&countrycodes=es&limit=1&addressdetails=1
User-Agent: cazaleads-research/0.1 (...)
```

Respuesta recortada:

```json
[{"lat":"40.4162599","lon":"-3.7046505","category":"building","type":"apartments",
  "display_name":"1, Calle Mayor, ..., Madrid, Comunidad de Madrid, 28013, España",
  "address":{"house_number":"1","road":"Calle Mayor","city":"Madrid","postcode":"28013","country_code":"es"}}]
```

Inversa que funcionó: `/reverse?lat=40.4164&lon=-3.7046&format=jsonv2&zoom=18`.

Política (leída hoy en operations.osmfoundation.org/policies/nominatim/):
- Máximo absoluto 1 petición por segundo, contado por app (todos tus usuarios juntos).
- User-Agent que identifique la app, o Referer válido. Los de librería por defecto no valen.
- Geocodificación masiva desaconsejada; trabajos pequeños y puntuales permitidos si: un solo hilo en una sola máquina y, si el script corre a diario o periódicamente, 4 peticiones por minuto.
- Caché obligatoria; repetir la misma consulta puede hacer que te bloqueen.
- Prohibidos: autocompletar, consultas sistemáticas (rejillas, enumerar códigos postales o pueblos, bajar todos los POI de una zona), rascar páginas de detalle, revender resultados.
- Atribución visible (ODbL, share-alike; extractos pequeños se consideran fair use).
- Sobre LLM: el texto de la política dice que el código generado por un LLM debe cumplir todos los términos. Por eso cazaleads los cumple por diseño.

Comprobado hoy: con User-Agent `python-requests/2.31` la misma consulta devuelve **HTTP 403**.

Receta de lote educado (para el conector): caché en disco clave = consulta normalizada; sleep 1.1 s entre llamadas; 1 hilo; si hay más de ~30 direcciones nuevas en una ejecución, preferir CartoCiudad (España) y dejar Nominatim para el resto; reintento con backoff si 429/503; parar a la primera 403.

### 2.2 Photon

Consulta que funcionó:

```
GET https://photon.komoot.io/api/?q=Calle+Mayor+1+Madrid&limit=1&lang=default
```

```json
{"type":"FeatureCollection","features":[{"properties":{"osm_type":"W","osm_id":243108803,"housenumber":"1","street":"Calle Mayor","district":"Centro","city":"Madrid","postcode":"28013","countrycode":"ES"},
 "geometry":{"type":"Point","coordinates":[-3.7046505,40.4162599]}}]}
```

Ojo: coordenadas en orden lon,lat (GeoJSON). Con `lang=es` devuelve error: `{"lang":[{"message":"Language is not supported. Supported are: default, de, en, fr"}]}`.
Condiciones: «mientras el número de peticiones sea razonable»; pueden limitar o bloquear sin aviso, sin garantías (README del repo komoot/photon). Parámetros avanzados (sesgo lat/lon, bbox, osm_tag): documentados en `docs/api-v1.md` del repo, sin comprobar hoy. Mismos datos OSM que Nominatim; sirve de respaldo.

### 2.3 CartoCiudad (IGN, España)

Consultas que funcionaron (el endpoint devuelve JSONP; con `outputformat=json` sigue envolviendo en `callback(...)`, hay que quitar el envoltorio):

```
GET https://www.cartociudad.es/geocoder/api/geocoder/findJsonp?q=Calle%20Mayor%201%20Madrid&no_process=municipio&maxresults=1&outputformat=json
GET https://www.cartociudad.es/geocoder/api/geocoder/candidatesJsonp?q=calle%20mayor%20madrid&limit=2&no_process=municipio
GET https://www.cartociudad.es/geocoder/api/geocoder/reverseGeocode?lon=-3.7046&lat=40.4164
```

Respuesta recortada (find):

```json
callback({"province":"Madrid","muni":"Madrid","muniCode":"28079","type":"portal","address":"MAYOR",
 "postalCode":"28013","tip_via":"CALLE","lat":40.41646,"lng":-3.70466,"portalNumber":1,"refCatastral":"0343302VK4704C"})
```

Ventajas: geometría a nivel de portal, código postal y municipio oficiales (código INE) y referencia catastral. `candidates` devuelve calles con `lat:0.0` (sin portal); hay que llamar luego a `find`. La reverse devuelve el portal más cercano en JSON puro (sin envoltorio). La página de condiciones (cartociudad.es/web/portal/direcciones-y-topónimos) devolvió 404: **licencia y límites exactos sin comprobar**; el IGN publica sus datos con licencia abierta tipo CC BY 4.0, a verificar antes de redistribuir. Trato prudente: 1 req/s y caché igual que con Nominatim.

### 2.4 Distancia: haversine frente a tiempo real

Haversine (esfera R=6371008.8 m) es gratis, instantánea y sin red, pero ignora calles, ríos y obras. Valor real hoy para el par de prueba (Madrid centro, ~1,2 km en línea recta): OSRM a pie por FOSSGIS 1155 m / 931,7 s (15,5 min); Valhalla pedestre y OSRM coche dan órdenes de magnitud distintos (ver abajo). Regla práctica: haversine para filtrar y agrupar; tiempo real solo para decidir «visito andando o no» entre los pocos candidatos finales. Velocidad a pie asumida de respaldo: 4,5 km/h con factor de rodeo 1,3 sobre la línea recta (estimación propia, sin fuente).

### 2.5 OSRM demo (router.project-osrm.org)

```
GET https://router.project-osrm.org/route/v1/foot/-3.7038,40.4168;-3.6919,40.4153?overview=false
→ {"code":"Ok","routes":[{"duration":275.2,"distance":1826.3,...}]}
GET https://router.project-osrm.org/table/v1/driving/-3.7038,40.4168;-3.6919,40.4153;-3.7100,40.4200?annotations=duration,distance
→ {"code":"Ok","distances":[[0,1826.3,1779.5],...],"durations":[...]}
```

TRAMPA comprobada: pedir `/route/v1/foot/` al servidor demo devuelve 275,2 s para 1826 m, idéntico a pedir coche (`routed-car` de FOSSGIS da exactamente 275.2/1826.3). El demo **ignora el perfil y siempre responde como coche**. Para andar hay que usar `routing.openstreetmap.de/routed-foot/` (abajo). Las coordenadas van en orden lon,lat. Política (wiki Project-OSRM/Demo-server): máx. 1 req/s, uso razonable y no comercial, sin garantías.

### 2.6 FOSSGIS routing (OSRM con perfiles a pie / bici / coche)

```
GET https://routing.openstreetmap.de/routed-foot/route/v1/driving/-3.7038,40.4168;-3.6919,40.4153?overview=false
→ {"code":"Ok","routes":[{"duration":931.7,"distance":1155}]}
GET https://routing.openstreetmap.de/routed-foot/table/v1/foot/-3.7038,40.4168;-3.6919,40.4153?annotations=duration   → Ok
GET https://routing.openstreetmap.de/routed-foot/trip/v1/foot/-3.7038,40.4168;-3.6919,40.4153;-3.7100,40.4200?roundtrip=false&source=first&destination=last&overview=false
→ trips[0].duration 2576 s, distance 3200.6 m
```

El nombre del perfil en la URL (`driving`/`foot`) es decorativo: manda la instancia (`routed-foot`, `routed-car`, `routed-bike`). Esa es la fuente de tiempos andando sin clave. Condiciones (fossgis.de/arbeitsgruppen/osm-server/nutzungsbedingungen, vía búsqueda): máx. 1 petición por segundo, no para webs de alto tráfico, sin descargas masivas.

### 2.7 Valhalla (valhalla1.openstreetmap.de)

```
GET  https://valhalla1.openstreetmap.de/route?json={"locations":[{"lat":40.4168,"lon":-3.7038},{"lat":40.4153,"lon":-3.6919}],"costing":"pedestrian"}   (json URL-encoded)
POST https://valhalla1.openstreetmap.de/sources_to_targets   {"sources":[...],"targets":[...],"costing":"pedestrian"}
POST https://valhalla1.openstreetmap.de/optimized_route      {"locations":[4 puntos],"costing":"pedestrian"}
```

Resultados: `optimized_route` con 4 puntos devolvió orden `[0,2,1,3]`, tiempo total 3682 s, 4,771 km (campos `trip.locations[].original_index`, `trip.summary.time/length`). `sources_to_targets` devuelve `time` (s) y `distance` (km) por par. Orden lat/lon explícito por claves, no por posición. Condiciones: fair use ~1 req/s por usuario y 100 req/s global, 429 si se excede; solo desarrollo y pruebas (búsqueda sobre documentación Valhalla/FOSSGIS; cifra exacta no leída en la fuente primaria). Una ventaja: resuelve el TSP en servidor, pero para ≤25 paradas es innecesario (ver 2.9).

### 2.8 openrouteservice

`GET https://api.openrouteservice.org/v2/directions/foot-walking?start=-3.7038,40.4168&end=-3.6919,40.4153` → `{"error":"Authorization field missing"}`. Estado: **necesita-clave** (registro gratuito). Cuotas del plan gratuito: sin comprobar (account.heigit.org/info/plans no devolvió contenido). Entra solo como extra opcional con clave en variable de entorno.

### 2.9 Ordenar 10-25 paradas con Python estándar (vecino más cercano + 2-opt)

Probado hoy con `python3 -I` y paradas aleatorias en un cuadrado de ~5x6 km:

| Paradas | Longitud NN (m) | Tras 2-opt (m) | Mejora | Tiempo |
|---|---|---|---|---|
| 10 | 14860 | 14264 | 4,0 % | <1 ms |
| 25 | 20090 | 19517 | 2,8 % | <1 ms |
| 60 | 39267 | 34561 | 12,0 % | 2 ms |

Algoritmo: matriz haversine; NN desde la parada de origen; 2-opt de ruta abierta (invertir el tramo `i..j` si acorta; repetir hasta no mejorar). Se tira de coste O(n²) por pasada, sobrado para 25. Dos refinamientos recomendados: (1) tras ordenar por haversine, recalcular solo los tiempos de los tramos consecutivos con FOSSGIS `routed-foot` (n-1 llamadas, con 1 s de pausa); (2) añadir restricciones de ventana horaria como penalización simple (negocio que abre a las 11:00 no va el primero). Aclaración: NN+2-opt no es óptimo, pero queda típicamente a pocos % del óptimo con n pequeño (afirmación general, no medida aquí contra un óptimo).

### 2.10 Agrupar por barrio y código postal

Agrupar primero por código postal (lo da CartoCiudad y Nominatim `address.postcode`) y, dentro, ordenar con 2-opt. Sin postal: celdas de rejilla de ~500 m (redondear lat/lon) o agrupamiento por umbral de distancia haversine. Regla: un «paquete de visita» = 8-15 paradas dentro de ≤ 2 km de radio, para que el tiempo total de caminar sea menor que el de visitar. (Umbral propuesto, sin fuente.)

### 2.11 Enlaces de ruta con varias paradas

Google (leído en developers.google.com/maps/documentation/urls):

```
https://www.google.com/maps/dir/?api=1&origin=40.4168,-3.7038&destination=40.4100,-3.7000&waypoints=40.4153,-3.6919%7C40.4200,-3.7100&travelmode=walking
```
Comprobado: HTTP 302 (redirige a la web). `api=1` obligatorio; `waypoints` separados por `|` codificado `%7C`; `travelmode`: driving, walking, bicycling, two-wheeler, transit; **máx. 9 waypoints en escritorio y 3 en navegador móvil**; URL máx. 2048 caracteres. Por tanto una ruta de 25 paradas se parte en tramos de 9 intermedias + destino (o 3+1 para móvil, que es el caso real del comercial en la calle): el conector debe generar «enlace del tramo 1, tramo 2…», encadenando el destino de uno como origen del siguiente. Coordenadas en lugar de direcciones evitan ambigüedad.

Apple Maps: `GET https://maps.apple.com/?saddr=40.4168,-3.7038&daddr=40.4153,-3.6919&dirflg=w` → 301 a `https://maps.apple.com/directions?mode=walking&source=40.4168%2C-3.7038&destination=40.4153%2C-3.6919` (formato actual). Referencia archivada: `saddr`, `daddr`, `dirflg` (`d` coche, `w` andando, `r` transporte); solo `daddr` obligatorio. **Varias paradas por URL: no documentado oficialmente**; un informe de comunidad cita `daddr=` repetido pero está sin confirmar y Apple dice que no comparte rutas multiparada. Decisión: Apple Maps = un enlace por tramo (origen → siguiente parada), sin comprobar en dispositivo real.

### 2.12 Mapa en HTML autocontenido (Leaflet + teselas OSM)

Comprobado: `https://unpkg.com/leaflet@1.9.4/dist/leaflet.js` → 200; tesela `https://tile.openstreetmap.org/12/2008/1523.png` con User-Agent y Referer → 200. Política leída (operations.osmfoundation.org/policies/tiles/): permitido ver el mapa interactivo y cargar solo las teselas de la vista; prohibido precargar/descargar áreas, uso offline, no-cache, HTTP plano, User-Agent genérico, Referer eliminado, ocultar atribución; respetar Cache-Control; atribución OSM visible abajo a la derecha; puede bloquear sin aviso, sin SLA; uso comercial «puede ser retirado».

Receta: un solo `.html` con marcadores numerados en orden de ruta, polilínea y `L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© OpenStreetMap'})`. Trampas: si se abre desde `file://` el navegador no manda Referer, lo cual la política permite para apps nativas pero en web es dudoso; no poner `<meta name="referrer" content="no-referrer">`. Alternativa sin teselas (cero dependencias de red): SVG puro con puntos proyectados, que cazaleads debe ofrecer como respaldo. El script de Leaflet es una dependencia externa CDN: para cero dependencias, embeber el JS en el HTML (sin comprobar tamaño, ~140 KB).

## 3. Venta en frío presencial y por teléfono

Aviso de calidad: casi todo lo cuantitativo viene de blogs de proveedores de herramientas (Gong, ZoomInfo, Instantly, SalesHive, Mailshake, Valpak, Prospeo/Tomba). No hay estudios independientes por sector ni para España. Marco como «práctica citada», no como evidencia.

### 3.1 Mejores franjas por tipo de negocio

| Tipo | Franja recomendada | Base |
|---|---|---|
| Hostelería (bar, restaurante) | Visita entre las ~11:00 y las 12:30 y, si hay pausa, 16:00-17:30, entre servicios. Evitar 13:30-16:00 y 20:30-23:00 | Inferencia mía a partir de que el servicio de comida en España se pide hacia 14:30 y la cena hacia 21:30 (ara.cat) y de que en punta el personal no puede atender. Ninguna fuente trata la venta a hostelería directamente: sin comprobar |
| Clínicas y dentistas | Evitar bloque 9:00-12:00 (recepción saturada) y lunes por la mañana; mejor 12:00-13:00 y 16:00-17:00 | Blogs de ventas (via búsqueda); débil |
| Comercio minorista | Martes-jueves a primera hora de la mañana, evitar sábado y lunes | SalesFuel citado por Valpak: miércoles por la mañana; blog: evitar sábado |
| Despachos (abogados, asesores, gestorías) | Martes-miércoles, 11:00-13:00; evitar cierres trimestrales de impuestos (en España: días 1-20 de abril, julio, octubre y enero para modelos 111/115/130/303; fechas del calendario de la AEAT, sin comprobar este año) | SalesFuel/Valpak para martes-miércoles; periodo fiscal es conocimiento general |
| Talleres | Primera hora (8:00-9:30) o tarde-cierre; sin datos de timing | Sin fuente: sin comprobar |
| General (B2B) | Llamar 10:00-11:30 y 14:00-16:00, evitar lunes mañana y viernes tarde | Mailshake (consenso de blogs), no estudio riguroso |

### 3.2 Los primeros 15 segundos en la puerta

Práctica citada (tomba.io, prospeo.io, inc.com): (1) desarmar e identificarte: nombre, empresa, reconocer que la visita no estaba programada; (2) una observación concreta y verdadera sobre el negocio; (3) no abrir con pregunta de sí/no; (4) una sola petición («¿puedo dejarle una hoja y volver el jueves?»).

Guion propuesto (adaptado, sin fuente de eficacia): «Hola, soy [nombre] de [marca], paso sin avisar y le robo 20 segundos. He visto que [observación real: p. ej. no tienen reservas online en la web]. Ayudo a locales como el suyo a [resultado]. ¿Con quién hablo para dejarle una hoja de una página?» En llamada (Gong, 90.380 llamadas conectadas): «How have you been?» 6,6x y 10 % de avance frente a un 1,5 % base; «¿te pillo en mal momento?» 0,9 %; decir el motivo de la llamada multiplica ×2,1; opener «permiso adaptado»: contexto, reconocer que es llamada en frío, pedir permiso. Cifras de Gong, sin verificación independiente y con vida útil limitada.

### 3.3 Qué dejar

Hoja de una página con: nombre, foto o resultado, precio o rango, un solo QR a una página/WhatsApp. Razón citada: la tarjeta se tira, la hoja con precio dura una semana (tomba.io). Pedir el nombre del que te atiende para la segunda visita («Hola, Marta, ¿está Dani?»). Si hay un no firme: dejar la hoja y preguntar si el próximo material va al responsable o a recepción.

### 3.4 Pasar el filtro al teléfono y buzón de voz

Citado (ZoomInfo, Expert Beacon): los directos esquivan la recepción; tratar al filtro como aliado y explicarle por qué importa; la mayoría necesita 5-8 intentos para contactar. Buzón de voz: callback medio 4-5 % (SalesHive), un tercer intento con valor nuevo hasta 33 % (Instantly, dato de proveedor), y un buzón puede subir la respuesta a email de 2,73 % a 5,87 % (Gong vía SalesHive). Se usa como toque de apoyo, no como canal. Mensaje corto: nombre, motivo, un dato concreto, y «le escribo por WhatsApp». Éxito de reunión en frío: 2-3 % (ZoomInfo) a 6,7 % con multicanal (Instantly).

### 3.5 Cadencias multicanal citadas

Secuencias de 10-14 días (Mailshake) y de 4-6 semanas (Expert Beacon). Ejemplo citado: día 1 buzón + email; día 3 buzón con otro ángulo; día 7 buzón que cita los anteriores. Para visita: email o mensaje en los primeros 10 minutos tras irte, mejor martes-jueves (tomba.io). Cadencia propuesta para cazaleads (síntesis propia): día 0 visita (hoja + nombre) → día 0 WhatsApp corto desde el móvil de la marca si el contacto es el número público del negocio → día 2 email con la misma hoja → día 5 llamada (franja del §3.1) → día 7 segunda visita citando el nombre → día 14 último toque con cierre cortés. Máximo 5 toques y parar a la primera negativa.

### 3.6 Marco legal en España (resumen, sin asesoría jurídica)

- Llamadas: art. 66.1.b Ley 11/2022 General de Telecomunicaciones: sin consentimiento previo u otra base legal no hay llamadas comerciales; Lista Robinson (Adigital) hay que consultarla; la AEPD dice que a personas de contacto de una entidad solo se les puede llamar para relacionarse con la entidad (circular AEPD 1/2023). Que haya interés legítimo B2B: no confirmado en lo leído, **sin comprobar**.
- Email: LSSI art. 21: prohíbe comunicaciones comerciales electrónicas no solicitadas; la excepción es relación contractual previa y productos similares; sanción leve hasta 30.000 € (citas AEPD de 2014-2021, texto consolidado sin comprobar).
- WhatsApp: la plataforma de Meta exige opt-in para mensajes iniciados por la empresa y plantillas aprobadas; Meta y RGPD son reglas distintas. Si la LSSI cubre un WhatsApp frío: **sin comprobar**.
- Consecuencia de diseño: cazaleads no envía nada; por defecto sugiere visita y llamada al número público del negocio, y marca email/WhatsApp en frío como «requiere revisión legal del usuario».

## 4. Modelo de decisión de canal

Variables (por lead): `d` = tiempo andando desde el origen o desde la parada anterior (min); `n_cerca` = nº de leads a ≤ 2 km; `tipo` (hostelería, clínica, comercio, despacho, taller); `franja_ahora` = hora actual en ventana buena del §3.1; `tel_directo` (móvil o fijo del negocio), `tel_fijo`; `whatsapp_visible`; `email_generico` o `email_nominal`; `web`; `puntos_contacto_previos`; `respuesta_previa` (sí/no); `consentimiento` (sí/no); `robinson` (marcado/no); `intencion` (por señales de la fuente, 0-3).

Reglas, en orden (primera que se cumpla):
1. `respuesta_previa = no_quiere` o `robinson` sin consentimiento → no contactar por teléfono; fin.
2. `d ≤ 20 min` y `n_cerca ≥ 3` y tipo es de calle (hostelería, comercio, taller, clínica) → **visita** dentro de un paquete de ruta, en su franja; dejar hoja con QR.
3. `d ≤ 20 min` y `n_cerca < 3` → visita solo si hay hueco en una ruta existente; si no, llamada.
4. `20 < d ≤ 90 min` o tipo despacho/clínica con recepción filtrando → **llamada** en franja buena; si `tel_directo`, llamar al directo; buzón con mensaje de apoyo.
5. `d > 90 min` o sin ruta posible → **WhatsApp** si hay número visible y base legal documentada; si no, **email** nominal; si no, email genérico con aviso legal.
6. Tras el primer toque sin respuesta, escalar según la cadencia del §3.5; cada toque cambia de canal y nunca repite el mensaje.
7. Empate: gana el canal con más cercanía y menos fricción legal (visita > llamada > email > WhatsApp frío).

Pesos de desempate (propuesta, a calibrar con datos reales de la skill): proximidad 40 %, franja 20 %, disponibilidad de contacto directo 20 %, intención 10 %, riesgo legal -10 %.

## 5. Recomendación de integración

**Conector en código (Python estándar, sin clave):**
- Geocodificación: CartoCiudad primero (España), Nominatim de respaldo, Photon como segundo respaldo. Caché en disco, 1 hilo, 1,1 s de pausa, User-Agent propio configurable.
- Distancia y ruta: haversine + NN + 2-opt local; tiempos reales solo con FOSSGIS `routed-foot` para el recorrido final.
- Generador de enlaces Google (troceo 9+1 y 3+1) y Apple (un tramo por enlace).
- Generador de mapa HTML con Leaflet y respaldo en SVG puro.
- Modelo de decisión de canal del §4 (puro cálculo).

**Receta con navegador (el usuario o el agente con navegador):**
- Confirmar horarios del negocio en su ficha, ver si abre y fotos de fachada.
- Probar el enlace de Apple Maps en el iPhone real.
- Comprobar condiciones del IGN para CartoCiudad.

**Solo como extra opcional con clave:** openrouteservice (matriz y optimización); Valhalla `optimized_route` como alternativa sin clave si el usuario quiere TSP en servidor.

**Descartar:** OSRM demo (`router.project-osrm.org`) para andar (siempre coche); autocompletar con Nominatim (prohibido); precargar teselas OSM para offline (prohibido); Overpass para barridos masivos (prohibido ampliarlo como enumeración sistemática; usar solo consultas pequeñas acotadas).

## 6. Trampas

1. User-Agent genérico en Nominatim: 403 (comprobado).
2. OSRM demo ignora el perfil: «foot» devuelve tiempo de coche (comprobado).
3. En FOSSGIS el perfil lo marca la instancia (`routed-foot`), no el texto de la ruta.
4. Photon rechaza `lang=es`; coordenadas GeoJSON en lon,lat; OSRM también lon,lat; Valhalla y Leaflet lat,lon.
5. CartoCiudad `candidates` devuelve calles sin coordenadas; `find` necesita el número; respuestas JSONP con envoltorio `callback(...)`.
6. Google: 3 paradas en móvil, 9 en escritorio, 2048 caracteres; el pipe debe ir como `%7C`.
7. Apple Maps redirige al formato nuevo `maps.apple.com/directions?...`; varias paradas no están documentadas.
8. Las políticas de OSM son por app y prohíben el bulk: un cazaleads instalado por muchos usuarios multiplica el tráfico desde distintas IP pero con un mismo User-Agent; usar User-Agent con identificador único del usuario o dejar que lo configure.
9. 2-opt sobre haversine puede cruzar un río; re-ordenar con tiempos reales si hay barreras.
10. Los benchmarks de ventas son de proveedores y mezclan EEUU y España; no prometer porcentajes.
11. Los datos personales de contactos nominales son de RGPD; guardar solo lo necesario y respetar Lista Robinson.

## 7. Cómo se hizo (trazabilidad)

Pruebas con `curl` y `WebFetch` el 2026-11-22; todo GET salvo dos POST a Valhalla. Script de prueba de ruta: Python estándar con `-I`, semilla aleatoria 1. Fuentes leídas: operations.osmfoundation.org (políticas de Nominatim y teselas), developers.google.com/maps/documentation/urls, github.com/Project-OSRM/osrm-backend (wiki Demo-server), github.com/komoot/photon, búsquedas web sobre Valhalla/FOSSGIS, AEPD, Meta (WhatsApp opt-in), Gong, ZoomInfo, Instantly, Mailshake, tomba.io, prospeo.io, Valpak/SalesFuel. No cargaron: developer.apple.com (documento de enlaces de Apple, 404/vacío), cartociudad.es (condiciones, 404), account.heigit.org (planes ORS, sin contenido). Todo lo que depende de ellos queda marcado «sin comprobar».
