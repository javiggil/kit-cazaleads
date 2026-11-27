# La rúbrica de puntuación

Cómo decide cazaleads el orden de la lista. Todo lo que hay aquí sale de las tablas del principio de `scripts/puntuar.py`; `python3 scripts/cz.py puntuar --reglas` las imprime tal como están en tu copia.

Antes de leer los números, tres cosas:

- **Hay dos notas, no una.** La **puntuación** (0 a 100) dice a quién ir primero. La de **siguiente proyecto** (0 a 100) dice en cuáles cabe después un proyecto mayor. No se suman, porque tiran en sentidos distintos: el mejor primer cliente suele ser un negocio pequeño que decide rápido, y donde más cabe después es uno con más gente.
- **No saber no es tener poco.** Lo que no consta entra con un valor neutro y la ficha lo dice. Un dato malo conocido puntúa por debajo de un dato desconocido.
- **Nada de esto está calibrado con ventas.** Pesos, cortes y topes son criterio razonable. Sirven para ordenar, no para prometer nada.

## 1. La puntuación: a quién ir primero

Cinco bloques, cada uno de 0 a 1, multiplicados por su peso. Los pesos viven en `negocio.md > pesos` y se reparten sobre 100.

| Bloque | Qué pregunta | Peso por defecto | Peso si vendes algo que vive del teléfono |
|---|---|---|---|
| Encaje | ¿Es el tipo de negocio que buscas? | 30 | 25 |
| Señales | ¿Hay un «por qué ahora»? | 25 | 15 |
| Alcanzable | ¿Se le puede llegar? | 25 | 20 |
| Cercanía | ¿Está cerca de ti? | 20 | 15 |
| Volumen | ¿Parece tener mucho teléfono? | 0 (apagado) | 25 |

A la suma se le aplica el ajuste de aprendizaje (como mucho ±15 puntos, según lo que hayas ganado o perdido antes) y los topes del apartado 3.

### Encaje

`0,7 × categoría + palabras a favor − palabras en contra`, más `0,25 × parecido / 100` si has pasado tus mejores clientes.

| Qué | Valor |
|---|---|
| La categoría coincide con la que buscas | 1,0 |
| No has configurado categorías | 0,6 |
| La categoría no coincide | 0,2 |
| Cada palabra de `palabras_si` en el nombre | +0,15 (tope 0,3) |
| Cada palabra de `palabras_no` | −0,5 |
| Es un local vacío | −0,5 |

### Señales

Cada señal tiene un peso de 0 a 10. Las más altas: sociedad recién constituida, negocio recién abierto y web caída (9); sin web, subvención concedida y oferta de empleo de marketing (8); sin HTTPS y web no adaptada a móvil (7). La tabla entera sale con `cz puntuar --reglas`.

- **De momento** (algo que acaba de pasar): valen enteras hasta la mitad de su ventana, 30 días como mucho, y bajan en línea recta hasta cero.
- **De hueco** (algo que le falta hoy): valen 1,0 con el dato de hasta 90 días, 0,6 hasta 180 y 0,3 después.
- Sin enlace a la evidencia o sin fuente, la mitad, y no da frase de apertura.
- Las de `senales_que_importan` cuentan ×1,25; las demás, ×0,85.
- **Combinación:** la mejor pesa 1; la segunda, 0,4; la tercera, 0,2; el resto, 0,05. Dos fuertes y recientes suman 3 puntos más. Dos fuertes ganan a cinco débiles.

### Alcanzable

`0,45 × contacto + 0,25 × quién decide + 0,30 × confianza del dato`.

| Contacto | Valor |
|---|---|
| Teléfono móvil | 1,0 |
| Teléfono fijo | 0,85 |
| Teléfono de tipo desconocido | 0,6 |
| Solo email (según su estado) | 0,8 × de 0,4 a 1,0 |
| Solo dirección | 0,4 |
| Teléfono de tarifa especial (80x, 90x) | 0 |
| Publica WhatsApp | +0,15 |

Quién decide: nombre y cargo conocidos 1,0; solo un nombre 0,7; es autónomo 0,6; no se sabe 0.

### Cercanía

Dentro de tus minutos andando (`max_min_andando`), de 1,0 a 0,7. Fuera, baja con los kilómetros respecto al radio de tu zona. Sin distancia calculada, 0,5. Si no te desplazas, 0,5 para todos.

### Volumen de llamadas probable

Apagado salvo que `pesos.volumen` sea mayor que 0. Es el filtro de quien vende un agente de llamadas.

`0,55 × reseñas + 0,15 × recepción + 0,15 × equipo + 0,15 × horario`. Lo que no consta entra con 0,4.

| Reseñas (en Google o en su web) | Cómo se dice | Valor |
|---|---|---|
| Menos de 20 | Pocas | 0,1 |
| De 20 a 49 | Algunas | 0,35 |
| De 50 a 149 | Bastantes | 0,6 |
| De 150 a 399 | Muchas | 0,85 |
| 400 o más | Muchísimas | 1,0 |

En Habitissimo los cortes son 5, 15, 40 y 100. Si en la búsqueda hay 8 negocios o más de la misma categoría con el dato, quien dobla la mediana sube un tramo y quien no llega a la mitad baja uno.

| Recepción | Valor |
|---|---|
| Hay alguien en recepción | 1,0 |
| No consta, pero publica un fijo | 0,6 |
| No hay nadie | 0,15 |

| Equipo (personas que atienden) | Valor | | Si no consta, plazas del local | Valor |
|---|---|---|---|---|
| 1 | 0,15 | | Menos de 20 | 0,3 |
| 2 o 3 | 0,5 | | De 20 a 59 | 0,6 |
| De 4 a 7 | 0,8 | | De 60 a 149 | 0,85 |
| 8 o más | 1,0 | | 150 o más | 1,0 |

| Horas abiertas a la semana | Valor |
|---|---|
| Menos de 30 | 0,2 |
| De 30 a 47 | 0,5 |
| De 48 a 59 | 0,8 |
| 60 o más | 1,0 |

## 2. La nota de siguiente proyecto: dónde cabe más después

Apagada salvo `"proyecto": true` en `negocio.md`. Se guarda aparte (campo `proyecto`). Solo mueve la puntuación principal si además le das peso con `pesos.proyecto`.

`100 × (0,35 × tamaño + 0,30 × procesos + 0,20 × base digital + 0,15 × momento)`. Lo que no consta entra con 0,4 y sale en la lista de «por preguntar dentro».

| Tamaño: personas que trabajan ahí | Valor |
|---|---|
| 1 | 0,1 |
| De 2 a 4 | 0,35 |
| De 5 a 9 | 0,65 |
| De 10 a 50 | 1,0 |
| Más de 50 | 0,9 |
| No consta y es autónomo | 0,2 |
| No consta y es una sociedad | 0,5 |
| No consta y el local tiene 60 plazas o más | 0,6 a 0,8 |
| Varios locales de la misma empresa | +0,15 |

| Procesos con volumen a la vista | Cuenta |
|---|---|
| Cada proceso apuntado desde dentro («presupuestos a mano») | 1,5 |
| Las citas se piden llamando | 1 |
| Mucho movimiento de clientes (reseñas de «bastantes» para arriba) | 1 |
| Reseñas sin contestar | 1 |
| Vende online | 1 |
| Atiende por teléfono, WhatsApp y correo a la vez | 0,5 |
| Cuatro personas o más | 0,5 |

Con la suma: ninguno 0,2 · uno 0,5 · dos 0,75 · tres o más 1,0.

| Base digital | Suma |
|---|---|
| Web propia | 0,3 |
| Correo con dominio propio | 0,2 |
| Herramientas vistas en su web (gestor, reserva online, analítica) | 0,15 cada una, tope 0,3 |
| Programa de gestión apuntado desde dentro | 0,3 |
| Redes | 0,05 |

Momento: una señal vigente de inversión o crecimiento (subvención concedida, ampliación de capital, ofertas de empleo, crecimiento, licitación ganada, catálogo que crece, marca solicitada), 0,8; dos o más, 1,0.

## 3. Topes

Da igual lo que sume: estas situaciones ponen un máximo.

| Situación | Puntuación | Siguiente proyecto |
|---|---|---|
| Pidió que no se le contacte | 0 | 0 |
| Sociedad en disolución, extinción o concurso | 10 | 10 |
| Dato de más de 180 días | 15 | — |
| Puede haber cerrado | 30 | 30 |
| Hay más locales mejores de la misma marca (`tope_por_marca`) | 30 | — |
| Parece un local de una cadena (tres o más con el mismo nombre y otra empresa) | — | 45 |
| Autónomo que trabaja solo | — | 35 |

## 4. De dónde sale cada dato

| Dato | Viene solo | Hay que apuntarlo |
|---|---|---|
| Categoría, dirección, teléfono, web | Mapas, registros y directorios | — |
| Distancia | `cz geo` | — |
| Señales de la web (sin HTTPS, sin reserva online…) | `cz web` | — |
| Horario | OpenStreetMap y la web del negocio | — |
| Reseñas de Google | Ninguna fuente | `cz volumen ID --resenas N` |
| Recepción y cuánta gente atiende | A veces, su web | `cz volumen ID --recepcion si --profesionales N` |
| Plantilla | Ninguna fuente española | `cz proyecto ID --empleados N`, o el tramo de LinkedIn, que lee `cz linkedin leer` con tu sesión |
| Programa que usan y qué hacen a mano | Ninguna fuente | `cz proyecto ID --programa "…" --proceso "…"` |

Por eso las dos notas mejoran con el uso: la primera cuando se miran las reseñas de los mejores, la segunda cuando ya se ha estado dentro del negocio.

## 5. Cómo se lee una ficha

Cada nota va con sus frases, y las frases dicen el hecho y de dónde sale: «Muchas reseñas (412 en Google): suele tener mucho teléfono», «Trabajan entre 11 y 50 personas, según LinkedIn: hay tamaño para un proyecto mayor». Ninguna afirma lo que no se ha medido: no dicen cuántas llamadas recibe un negocio, ni que pierda alguna, ni que necesite o vaya a comprar nada.

`puntuacion_desglose` y `proyecto_desglose` guardan los puntos de cada bloque, por si quieres ver de dónde sale un número.

## 6. Cómo cambiarla

- **Los pesos de los bloques:** en `negocio.md`, dentro de `pesos`. Un bloque a 0 se apaga.
- **El peso de una señal:** en `leads/pesos_senales.json` (`{"sin_web": {"peso": 9}}`).
- **Los cortes y tramos:** al principio de `scripts/puntuar.py`, en la parte marcada como datos editables.
- **Con resultados apuntados,** `cz puntuar --aprender` ajusta un poco por fuente y por señal, y se puede deshacer.
