# Entrevista de la primera vez

Se lee cuando no existe `leads/negocio.md` o el usuario quiere rehacerlo. Objetivo: escribir esa ficha con lo mínimo que hay que preguntar. Lo que se puede medir (cuántos negocios hay, qué categorías existen, dónde queda su dirección) no se pregunta: se mide.

## Cómo preguntar

- Una pregunta cada vez, o una tanda corta de dos o tres si son obvias juntas. Nunca los siete bloques de golpe.
- En llano, sin jerga. Si la respuesta es vaga («a empresas»), repregunta una vez con un ejemplo («¿un restaurante, una clínica, una constructora?»).
- Si el usuario ya contó algo en la conversación, no se vuelve a preguntar: se confirma en una línea.
- Si no sabe una respuesta, se deja el campo vacío o con el valor por defecto y se sigue. Nada se inventa.

## Las preguntas

1. **Qué vendes y a qué precio.** «¿Qué vendes, y cuánto cuesta una venta típica?» Con eso se rellenan `oferta` y `ticket`: hasta unos 300 € es `bajo`, de 300 a 3.000 € `medio`, más de 3.000 € o contrato recurrente grande `alto`. El ticket decide si compensa ir a la puerta (alto) o solo llamar (bajo). De esta misma respuesta sale si lo que vende **vive del teléfono del cliente** (un agente de llamadas con IA, una recepcionista virtual, una centralita, un sistema de citas o reservas): si es así, se enciende el criterio de volumen de llamadas (abajo, `pesos`). No se pregunta aparte: se deduce de lo que vende y se confirma en el resumen final («voy a dar prioridad a los negocios con más movimiento de teléfono»).
2. **A quién.** «¿Quién es tu cliente ideal? Dime tipo de negocio y, si importa, tamaño.» Se guarda con sus palabras en `cliente_ideal`. Si vende a varios tipos, se pide el principal y se anota el resto como segundo lote.
   - **Si vende un agente de llamadas y no tiene claro a quién** (decisión 15 de `docs/contratos.md`), se le propone de entrada, por este orden: **oficios a domicilio** (fontanería, climatización, cerrajería, electricistas, reformas) y luego **talleres**. El perfil bueno: de 3 a 9 empleados, sin recepción, el dueño coge el móvil con las manos en el trabajo y trabaja para particulares (tiene reseñas en Google; el que solo hace obra para constructoras no recibe llamadas de clientes). En `cliente_ideal` se escribe así; `palabras_si`: «fontanería», «climatización», «cerrajería», «electricista», «reformas», «taller»; `palabras_no`: «obra nueva», «industrial», «promociones». El resto de sectores no se descarta: baja. Por qué y con qué números: lo pierden casi todo cuando están en obra y cada aviso perdido se lo lleva el siguiente al que llaman.
3. **Dónde estás y hasta dónde te mueves.** «¿Desde qué dirección o barrio trabajas, y hasta dónde irías a ver a un cliente?» Da `base`, `zona.nombre` y `zona.radio_km`. Si trabaja en remoto, se pregunta en qué ciudades o regiones vende y `se_desplaza` queda en `false`.
4. **Ir a negocios que no te conocen y llamadas.** (Para el agente de llamadas el orden del método es: primero sus conocidos —pregunta 5—, luego la puerta a los negocios con local, como talleres, y a la vez llamar a los oficios a domicilio, que no tienen local: `cz canal` ya les pone «llamada». Si no lo cogen, se apunta: es el gancho de la primera conversación.) «¿Te animas a entrar en los locales sin avisar? ¿Y a llamar por teléfono?» Cada «no» quita ese canal de `canales`. Si dice que solo escribe, se explica en una frase que en España el email y WhatsApp en frío no se recomiendan y salen como borrador bajo su responsabilidad (`references/legal.md`).
5. **A quién conoces ya.** Solo si vende con el contador de llamadas (o si el usuario dice que quiere empezar por sus conocidos): la lista de cercanía del método son unos **50 nombres** y salen de tres preguntas, en este orden: «¿Qué dueños de negocio conoces?» (grado 1), «¿Quién de los que conoces conoce a un dueño de negocio?» (grado 2) y «¿Quién conoce a alguien que conoce a uno?» (grado 3). Se hacen las tres, una cada vez, y se le deja soltar nombres como le salgan. No hace falta llegar a 50 de golpe: se apuntan los que diga, `cz conocidos` dice cuántos lleva de 50 y de qué grado le faltan, y se vuelve a ello otro día. Cada uno se pasa a `cz conocidos --lote -` con `contacto` (como le llama él: «Ana, mi prima»), `grado` (1 es el dueño, 2 conoce al dueño, 3 conoce a alguien que lo conoce), y `negocio`, `dueno`, `telefono` y `municipio` solo si los dice. Lo que no dice se deja vacío: un negocio sin nombre queda «por concretar». No se le pide el teléfono de nadie.
5 bis. **Tus 3 a 5 mejores clientes.** «Dime tres a cinco clientes tuyos que quieras repetir: nombre y ciudad, o un CSV.» Sirven para `cz parecidos --clientes` y para sacar `palabras_si`. Si no tiene clientes aún, se salta.
6. **A quién no contactar.** «¿Hay alguien a quien no quieras que te acerques: competidores, ex clientes, conocidos, un sector?» Los nombres, teléfonos o dominios van a `exclusion.csv` con `cz importar FICHERO --como exclusion` o con `cz pipeline baja`; los sectores o palabras van a `palabras_no`.
7. **Qué regalas.** «¿Qué puedes dar gratis que normalmente cobrarías y que se entienda en medio minuto?» (una revisión, una muestra, un arreglo pequeño). Va a `regalo`. Es lo que se ofrece en la llamada y en la puerta; si no tiene nada, se deja vacío y el guion no ofrece nada inventado.
8. **Un cliente cercano que puedas nombrar.** «¿Algún cliente de la zona o del mismo gremio al que le hayas resuelto algo, y que te deje decir su nombre?» Va a `caso_cercano` (nombre, qué se hizo, resultado). Sin permiso, se guarda sin nombre («una barbería del barrio»).
9. **Nombre del negocio y país.** Solo si no se ha dicho ya. `pais` es ES salvo que diga otro.

Al final, resumen en seis líneas con lo entendido y una sola pregunta: «¿Lo dejo así?». Se escribe la ficha tras el sí.

## De las respuestas al bloque json

Las reglas de abajo están también en código, en `scripts/perfil.py` (las usa `cz diez` y la API de los diez leads). Si cambias una, cambia las dos.

El bloque va dentro de `leads/negocio.md` entre ```` ```json ```` y ```` ``` ````. Lo lee `comun.leer_negocio()`. Formato exacto (contrato §7):

```json
{
  "nombre": "", "oferta": "", "pais": "ES",
  "base": {"direccion": "", "lat": null, "lon": null},
  "zona": {"nombre": "", "radio_km": 10},
  "cliente_ideal": "", "categorias": {"overture": [], "osm": []},
  "palabras_si": [], "palabras_no": [],
  "senales_que_importan": ["sin_web", "web_antigua"],
  "canales": ["visita", "llamada", "carta", "dm", "email", "whatsapp"],
  "se_desplaza": true, "max_min_andando": 20, "ticket": "bajo|medio|alto",
  "pesos": {"encaje": 30, "senales": 25, "alcanzable": 25, "cercania": 20, "volumen": 0},
  "contador": false, "proyecto": false,
  "regalo": "", "caso_cercano": "",
  "tope_por_marca": 3
}
```

Reglas de traducción:

- `nombre`, `oferta`, `cliente_ideal`: palabras del usuario, una línea cada una.
- `pais`: código de dos letras. `base.direccion`: la dirección tal cual; `lat` y `lon` quedan en `null` hasta que `cz geo --base "dirección"` los rellene.
- `zona.nombre`: el nombre que entiende Nominatim («Delicias, Zaragoza», «Valencia»). Se comprueba una vez con `cz mercado` o `cz buscar`; si no resuelve, se pide otro nombre. `radio_km`: con coche o sin límite 10 a 30; a pie o en bici 2 a 5.
- `se_desplaza`: `false` si vende en remoto o no quiere visitar. Con `false`, la visita no se recomienda.
- `max_min_andando`: minutos a pie que aguanta para una visita (20 por defecto, 10 si quiere ruta corta).
- `canales`: solo los que el usuario usará. Se parte de la lista completa y se quita lo que rechaza. `email` y `whatsapp` se dejan: saldrán como borrador marcado, nunca como canal recomendado.
- `ticket`: de la pregunta 1.
- `senales_que_importan`: la lista corta de lo que haría que su producto le encaje a alguien. Ejemplos: vende webs, entonces `sin_web`, `web_antigua`, `sin_https`, `web_lenta`; vende gestión de reseñas, `resenas_sin_responder`, `pocas_resenas`; vende servicios a empresas nuevas, `constitucion_reciente`, `negocio_nuevo`; vende publicidad, `anunciante_sin_pixel`, `sin_pixel_meta`; vende tiendas online o logística, `plataforma_ecommerce`, `tienda_nueva`; vende un agente de llamadas o algo que coge el teléfono, `sin_reservas` (para pedir cita hay que llamar). Si no está claro, se dejan `sin_web` y `web_antigua`.
- `palabras_si`: palabras que describen a sus mejores clientes y aparecen en nombre o categoría («clínica», «estética», «reformas»). Se sacan de la pregunta 5 y de `cliente_ideal`. `palabras_no`: de la pregunta 6 y de sectores que no vende («banco», «gestoría» si no tocan).
- `pesos`: se dejan los de por defecto. Solo se cambian si el usuario lo pide («me importa más la cercanía») o si toca encender el volumen; se reparten sobre 100.
- `pesos.volumen`: cuánto pesa el **volumen de llamadas probable** del negocio (muchas reseñas, alguien en recepción, varios profesionales, horario amplio). Viene en `0`, que es apagado: quien vende webs, diseño o cualquier cosa que no dependa del teléfono no quiere este criterio. Si lo que vende vive del teléfono del cliente (pregunta 1), se escribe este reparto: `"pesos": {"encaje": 25, "volumen": 25, "senales": 15, "alcanzable": 20, "cercania": 15}`. El sector no descarta a nadie (clínica, fisio, peluquería, restaurante, taller, inmobiliaria): lo que sube o baja es cuánto teléfono parece tener cada uno. Para apagarlo después, `"volumen": 0`. Cómo se mira y se apunta lo que las fuentes no traen: `references/fuentes.md`, receta 3.
- `contador`: `true` si vende con el contador de llamadas perdidas (lo instala una semana en el negocio y vuelve con el informe antes de vender el agente). Va junto a `pesos.volumen`: quien vende un agente de llamadas con ese método lleva los dos. Con `true`, el panel enseña los pasos «contador instalado» e «informe entregado» y los seis números de la semana. Para cualquier otro negocio, `false`.
- `proyecto`: `true` si después de la primera venta piensa venderle a ese mismo negocio un proyecto mayor (meter IA en otros procesos, unos miles de euros). Enciende una nota aparte, «siguiente proyecto», que no cambia a quién ir primero: dice en cuáles cabe más después. Quien vende con el método del contador lo lleva en `true`. Si además quiere que esa nota mueva el orden, se añade `"proyecto": 10` dentro de `pesos`; por defecto no se añade.
- `tope_por_marca`: 3 por defecto. Una cadena con 40 locales no debe copar la lista. Si vende a franquicias, se sube a 10 o se pone `null`.
- `categorias`: las claves de cada fuente. Se rellenan con el paso siguiente, no de memoria.

## Elegir las categorías de cada fuente

Cada fuente tiene su taxonomía propia. Tú traduces el cliente ideal con `cz categorias`:

1. Toma dos o tres palabras del cliente ideal («dentista», «clínica dental», «ortodoncia»).
2. Por cada fuente que vayas a usar (orden y criterio en `references/fuentes.md`): `python3 scripts/cz.py categorias --fuente overture dentista`, y lo mismo con `osm`, `datos_abiertos`, `habitissimo` o `hotfrog` si tocan.
3. Lee la lista que devuelve. Cada línea es `clave   etiqueta [ámbito]  (n)`.
4. Elige las claves que son el cliente ideal, no las vecinas. Ejemplo: para dentistas en Overture, `dental_clinic` y `general_dentistry`; `orthodontics` solo si le interesa. En OSM, `amenity=dentist`.
5. Si salen demasiadas y no se distinguen, se mide con `cz mercado --fuente F --zona Z --cat C` antes de decidir. Un número de miles ya dice que hay que estrechar.
6. Si «no casa con ninguna categoría», se prueba un sinónimo o se usa `--texto` en `buscar`. Si ninguna fuente tiene taxonomía para ese cliente, se deja `categorias` vacío para esa fuente y se anota en el texto de la ficha.
7. Se guardan en `categorias` bajo el id de la fuente: `"categorias": {"overture": ["dental_clinic"], "osm": ["amenity=dentist"]}`. Para `datos_abiertos` la clave es el id del conjunto (`cat-clinicas-dentales`). Una fuente sin categorías en la ficha se consulta con `--texto` o se salta.

## Plantilla de `leads/negocio.md`

Se escribe en la carpeta de trabajo (`./leads/` o `CAZALEADS_DIR`). Las líneas de texto son para el usuario; solo el bloque json lo lee el código. Se rellena con lo contestado y se enseña antes de guardar.

````
# <Nombre del negocio>

Qué vendo: <oferta en una línea>.
A quién: <cliente ideal en una línea>.
Zona: <zona y hasta dónde me muevo>.
Cómo contacto: <visita / llamada / carta / mensaje manual, según lo que dijo>.
No contactar: <lista corta o «nadie por ahora»>.
Creada el <AAAA-MM-DD>. Se edita a mano o diciendo «cambia mi zona a…».

```json
{
  "nombre": "<nombre>", "oferta": "<oferta>", "pais": "ES",
  "base": {"direccion": "<dirección>", "lat": null, "lon": null},
  "zona": {"nombre": "<zona>", "radio_km": 10},
  "cliente_ideal": "<cliente ideal>", "categorias": {"overture": [], "osm": []},
  "palabras_si": [], "palabras_no": [],
  "senales_que_importan": ["sin_web", "web_antigua"],
  "canales": ["visita", "llamada", "carta", "dm", "email", "whatsapp"],
  "se_desplaza": true, "max_min_andando": 20, "ticket": "medio",
  "pesos": {"encaje": 30, "senales": 25, "alcanzable": 25, "cercania": 20, "volumen": 0},
  "contador": false, "proyecto": false,
  "regalo": "", "caso_cercano": "",
  "tope_por_marca": 3
}
```
````

Después de guardar:

1. Comprueba que `comun.leer_negocio()` devuelve el bloque (`python3 -I -c` con `sys.path.insert(0, "scripts")` e `import comun`).
2. Mete las exclusiones de la pregunta 6.
3. Si dio clientes, guárdalos para `cz parecidos`. Si dio conocidos, mételos con `cz conocidos --lote -`.
4. Enseña una vez el aviso de `references/legal.md` y pasa a elegir fuentes con `references/fuentes.md`.

Cambios posteriores («amplía el radio a 20 km»): se edita solo ese campo del bloque y se confirma en una línea. No se repite la entrevista.
