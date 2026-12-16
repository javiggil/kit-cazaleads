# Cómo conseguir clientes con cazaleads

cazaleads es una ayuda para Claude Code que busca negocios reales a los que puedes ofrecer lo tuyo. Te dice por dónde empezar con cada uno y cómo contactarlo. No manda nada por ti: quien visita, llama o escribe eres tú.

No hace falta saber de programación. Le hablas a Claude en español, como a una persona, y él hace el trabajo técnico.

Al terminar la primera búsqueda tienes en la mano:

- Una **lista de negocios**, ordenada, con su teléfono cuando se ha encontrado y el motivo por el que cada uno encaja contigo.
- Una **ruta** para ir a verlos andando, sin dar vueltas.
- Una **hoja de llamadas** para los que conviene llamar.
- **Qué decir** en cada caso: lo que se dice en la puerta, por teléfono, y borradores de cartas y mensajes.
- Un **panel** donde apuntas cómo va cada uno y ves las cifras.

## Cómo funciona

Son cinco pasos, y ya has hecho el primero cuando le cuentas tu negocio.

![Cinco pasos en columna: le cuentas qué vendes, busca negocios, te dice por dónde empezar, sales con la ruta o la hoja de llamadas y le cuentas qué pasó.](img/cinco-pasos.svg)

Cada paso se puede pedir suelto. Por ejemplo: «solo búscame 50 clínicas dentales» o «hazme la ruta de mañana».

## Empezar

Necesitas Claude Code instalado y cazaleads en su carpeta de skills. Se baja con una línea en la terminal:

```
git clone https://github.com/javiggil/kit-cazaleads.git ~/.claude/skills/cazaleads
```

Si prefieres tenerla en otra carpeta y enlazarla, el [README](../README.md) dice cómo. Por detrás cazaleads usa Python 3.9 o superior, pero no tienes que tocarlo. No hace falta ninguna clave ni cuenta.

Abre Claude Code en la carpeta donde quieras trabajar y escribe:

> Búscame clientes.

La primera vez, Claude te hace una entrevista corta, una o dos preguntas cada vez. Te preguntará:

- Qué vendes y cuánto cuesta una venta típica.
- A quién se lo vendes: qué tipo de negocio es tu cliente ideal.
- Desde dónde trabajas y hasta dónde estás dispuesto a moverte.
- Si te animas a entrar en locales sin avisar y a llamar por teléfono.
- Tres a cinco clientes tuyos a los que quieras parecerte, si tienes.
- A quién no hay que contactar: competidores, conocidos, un sector entero.
- Qué puedes regalar que normalmente cobrarías (una revisión, una muestra) y que se entienda en medio minuto.
- Si hay algún cliente de la zona que te deje decir su nombre.
- El nombre de tu negocio y el país.

Lo que se puede medir, como cuántos negocios hay en tu zona, no te lo pregunta: lo mide. Si no sabes una respuesta, la deja vacía y sigue. Al final te resume lo entendido y te pregunta «¿lo dejo así?». Esa entrevista no se repite: si algo cambia, dile «cambia mi zona a…».

Después te enseña una vez un aviso legal en lenguaje llano. Está más abajo, en [lo que tienes que decir por ley](#lo-que-tienes-que-decir-por-ley).

## Tu primera búsqueda

Claude cuenta primero cuántos negocios hay en tu zona. Si salen miles, te propone estrechar la zona o el tipo de negocio. Luego busca en al menos dos fuentes (mapas abiertos, registros públicos, las webs de los propios negocios) para poder contrastar los datos, y junta los repetidos: si el mismo negocio sale en dos fuentes, queda una sola ficha. Cuando dos fichas se parecen pero no está claro que sean el mismo negocio, no las junta por su cuenta: te las enseña.

Esto es lo que verás en el panel al terminar:

![Panel con las cifras de una búsqueda: 22 negocios, 5 contactados, 3 respondieron, 1 cita, 0 ganados, y unas frases que lo resumen.](img/cifras.png)
*Datos de ejemplo. Los negocios de todas las capturas de esta guía son inventados: nombres, calles, teléfonos y webs. Las citas y los «no estaba» también.*

Y esta es la lista, con los mejores primero:

![Lista de negocios del panel, ordenados por puntuación. Cada uno lleva su número de 0 a 100, el motivo, el estado, el canal y el siguiente paso.](img/lista.png)
*Datos de ejemplo. Los teléfonos son inventados.*

Cada negocio lleva un número de 0 a 100. Cuanto más alto, mejor encaja con lo que vendes y con lo que has contado de tu cliente ideal. Esa puntuación sale de reglas fijadas con criterio razonable, no de resultados de ventas comprobados: sirve para ordenar, no para prometer nada.

### Qué significa «por qué él»

Al abrir un negocio, el panel dice por qué está en tu lista. Son frases sacadas de su ficha, por ejemplo «es de la categoría que buscas» o «no tiene reserva online». Debajo ves de dónde sale cada dato.

![Ficha de un negocio en el panel: cómo contactarle, los avisos legales y la lista de «por qué él», que empieza por «Muchas reseñas (198): suele tener mucho teléfono».](img/por-que-el.png)
*Datos de ejemplo.*

Si un dato no se ha encontrado, la ficha dice «no encontrado» y qué fuentes se probaron. Que falte un dato no significa que el negocio no lo tenga.

### Si vendes algo que coge el teléfono

Si lo que vendes es un agente de llamadas, una recepción virtual o un sistema de citas, díselo a Claude al principio («vendo un agente de llamadas»). Entonces la lista da prioridad a los negocios que parecen tener más movimiento de teléfono, y lo explica en el «por qué él»: «Muchas reseñas (412 en Google): suele tener mucho teléfono», «Tiene a alguien en recepción», «Varios profesionales», «Horario amplio».

Dos cosas que conviene saber. La primera: son pistas vistas desde fuera, no una medida. Nadie sabe cuántas llamadas recibe un negocio hasta que se lo preguntas. La segunda: el número de reseñas de Google no viene en ninguna de las fuentes que se leen solas. Claude te dirá a cuáles de los mejores les falta y las mira contigo de una en una, o lo apuntas tú hablando: «la clínica de la calle Larios tiene 412 reseñas y una chica en recepción».

Si vendes otra cosa (webs, diseño, publicidad), este criterio viene apagado y no cambia nada.

### Cómo decide por dónde empezar

cazaleads decide el primer contacto por cercanía, y además te dice el motivo de cada decisión. Si el negocio está cerca, es de calle y tiene más negocios al lado, lo mejor es visitarlo. Si no, llamar. Después vienen la carta y el mensaje escrito a mano.

![Un punto que eres tú con dos círculos alrededor. Cerca y con más negocios al lado, visita. Más lejos, llamada. Después, carta o mensaje manual.](img/por-cercania.svg)

Por defecto, «cerca» es una distancia que aguantas andando, unos 20 minutos. Se puede cambiar en la entrevista.

## La ruta

Para los negocios que conviene visitar, Claude te monta una ruta de puerta a puerta: hasta 12 negocios a menos de 2 kilómetros de tu punto de salida, ordenados para andar lo menos posible. Dile: «monta la ruta de visitas de mañana».

![Mapa con la ruta de diez paradas numeradas, 4 kilómetros y 53 minutos a pie, con los botones para abrirla en Google Maps, en Apple Maps o imprimir la hoja.](img/ruta-mapa.png)
*Datos de ejemplo: las paradas son puntos inventados sobre un mapa real de OpenStreetMap.*

Desde el panel puedes abrir la ruta en Google Maps o en Apple Maps, o sacar la **hoja para imprimir**. La hoja es una página con el dibujo de la ruta, una chuleta de qué decir al entrar y los enlaces de cada tramo.

![Hoja de la ruta: título, dibujo con las diez paradas unidas por una línea y una caja con qué decir al entrar.](img/hoja-ruta.png)
*Datos de ejemplo.*

Si vas a seguirla desde el móvil, pídele «la ruta para el móvil»: parte los enlaces de Google en tramos de tres paradas, que es lo que admite el teléfono. La hoja no lleva códigos QR; los enlaces van escritos para pulsarlos o teclearlos.

## Las llamadas

Para los negocios cuyo canal es llamar, Claude te prepara una **hoja de llamadas**: hasta 30 negocios, de mayor a menor puntuación, con su teléfono, la mejor franja para llamar según el tipo de negocio, una frase de apertura y unas casillas para apuntar cómo fue.

![Una llamada de la hoja: teléfono, franja recomendada, por dónde entrar, frase de apertura, avisos y casillas con los nueve pasos y con los resultados posibles.](img/hoja-llamadas.png)
*Datos de ejemplo. El teléfono es inventado.*

El guion de la llamada tiene nueve pasos. Lo basa en el método de llamada en frío de Alex Hormozi, y solo usa lo que se ha podido comprobar en sus propias fuentes:

1. Preguntas por la persona (o por quien lleva el tema) y esperas.
2. Dices quién eres y que es una llamada comercial. Esto lo exige la ley.
3. Abres con algo verdadero del negocio, sacado de su ficha, y un halago sobre ello.
4. Cuando responde, reconoces lo que ha dicho, lo halagas y haces otra pregunta que lleve a lo tuyo.
5. Dices qué haces, en una frase.
6. Citas un caso cercano, solo si es real y tienes permiso. Si no, se salta.
7. Haces una pregunta fácil, de las que se contestan con un sí.
8. Ofreces lo que regalas, grande y rápido, sin inventar nada.
9. Fijas la cita en la misma llamada: día y hora.

Las cifras de Hormozi (por ejemplo, de 100 llamadas contestan unas 20) son su ejemplo. Sirven de referencia, no son una promesa.

### Lo que tienes que decir por ley

En España, nada más empezar la llamada hay que decir:

- Quién eres y a quién representas.
- Que es una llamada comercial, y para qué llamas (algo relacionado con la actividad del negocio).
- Que pueden oponerse: «si prefieres que no vuelva a llamar, dímelo y lo apunto».

Cualquier negativa clara se respeta en el acto: cuelgas, lo apuntas y no vuelves a llamar. Antes de llamar a un autónomo conviene mirar la Lista Robinson (un registro de quien no quiere publicidad). Y desde el 17 de octubre de 2026 las llamadas comerciales deben salir de un número que empiece por 400. Si eres una empresa pequeña, no está claro que te obligue, pero pueden bloquearte la llamada: pregunta a tu operador. Todo esto sale también en la propia hoja, en un recuadro al principio:

![Recuadro de la hoja de llamadas con lo que la ley obliga a decir, una frase de arranque para adaptar y los avisos antes de empezar.](img/hoja-ley.png)
*Datos de ejemplo.*

## Apuntar lo que pasó

Después de visitar o llamar, cuéntaselo a Claude como se lo contarías a un compañero:

> La primera no estaba, en la segunda me dan cita el jueves, la tercera no quiere nada.

Él lo convierte en apuntes. Cuando dices «la primera» o «la tercera», se refiere a la última ruta. Si dos negocios se parecen y no está claro de cuál hablas, te pregunta antes de tocar nada. Y no apunta nada que no hayas dicho: una cita sin fecha se apunta sin fecha, y te pregunta el día.

También puedes hacerlo con un toque en el panel. Al abrir un negocio salen estos botones:

![Ficha de un negocio en el panel con los botones para apuntar: «No estaba», «Hablé», «Hablé con quien decide», «Cita», «Ofrecí el contador», «Contador instalado», «Ofrecí la demo», «Demo hecha», «Informe entregado», «Propuesta», «Ganado», «Ahora no» y «No interesa». Debajo, un cuadro para una nota, la fecha de la próxima vez y el botón «No contactar nunca más».](img/ficha-apuntar.png)
*Datos de ejemplo. El teléfono y el email son inventados. Los botones del contador y de la demo solo salen si vendes con el contador de llamadas.*

**Si te dicen «no me llames más».** Un «no me interesa» cierra ese contacto como perdido. Una petición de que no vuelvas a contactar es distinta: se apunta en una lista de exclusión y esa persona no vuelve a salir en nada, ni siquiera si repites la búsqueda o importas una lista nueva. Es lo único que no se puede deshacer. Todo lo demás queda en un historial y se puede deshacer.

Tras cada contacto, Claude te propone el siguiente toque cambiando de canal, con tres toques por ronda: uno al día, tres días laborables seguidos, cada uno por una vía distinta. Si no responde al tercero, el negocio queda EN PAUSA y vuelve a «hoy toca» a los 90 días para otra ronda. Con un «ahora no» también queda en pausa, con la fecha que le digas. Con el primer «no», se para (y se le pide un nombre).

## Ver cómo va

El panel corre en tu ordenador. Pídele a Claude «ábreme el panel». Se actualiza solo, también con lo que apuntas hablando. Allí tienes:

- **Las cifras:** cuántos has contactado, cuántos responden, cuántas citas y cuántos ganados. Con frases del tipo «1 de cada 4 contactados acaba en cita».
- **Hoy toca:** lo que toca hoy y lo que lleva retraso. Si no hay nada, lo dice.
- **El historial** de cada negocio y la actividad reciente.
- **Comparar búsquedas:** cada búsqueda con nombre (en el panel se llama «corrida») se compara con las demás. Así ves qué búsqueda, qué canal y qué fuente te dan citas y clientes.

## Empieza por quien conoces

Antes de ir a negocios que no te conocen, dile a Claude a quién conoces: «mi prima Ana tiene una peluquería en Getafe, mi cuñado Luis conoce al dueño del Taller Ruiz, y Pepe, el del gimnasio, dice que conoce a alguien con una clínica». Claude lo apunta en el mismo sitio que los negocios de las búsquedas, cada uno con quién te lleva hasta él y qué tienes que hacer primero («Hablar con Ana», «Pedir a Luis que te presente»).

No hace falta que sepas el nombre del negocio: se queda como «por concretar» y lo completas cuando lo sepas. Y si uno de tus conocidos resulta ser un negocio que ya había salido en una búsqueda, Claude los junta, para que no acabes llamando en frío a alguien al que podías entrar presentado.

Lo que le digas de tus conocidos se queda en tu ordenador.

## Si vendes con el contador de llamadas

Cuéntale a Claude cada paso, con tus palabras:

- Cuando le ofrezcas el contador a un negocio: «le ofrecí el contador al taller». Cuenta como uno de los tres toques de la ronda.
- Cuando lo instales: «le he instalado el contador a la peluquería». Queda apuntado y la reunión de informe se pone sola a una semana.
- Cuando le ofrezcas la demo: «le ofrecí la demo a la clínica». Y cuando la hagas: «le hice la demo a la clínica». Las demos no gastan ninguno de los tres toques.
- Cuando vuelvas con el informe: «ya le he entregado el informe al taller».
- Cuando hables con el dueño y no con recepción, dilo así: «hablé con la dueña».

Si prefieres el panel, al abrir un negocio tienes un botón para cada uno: «Ofrecí el contador», «Contador instalado», «Ofrecí la demo», «Demo hecha» e «Informe entregado». Apuntar una oferta o una demo nunca hace retroceder a un negocio que ya iba más avanzado.

**Los números del lunes.** Pídele «dame los números de la semana». Te da seis, con las fechas de las que son y en este orden:

1. Contadores ofrecidos
2. Contadores instalados
3. Demos ofrecidas
4. Demos hechas
5. Reuniones del informe
6. Clientes

Los copias y los pegas en el formulario. Claude no los envía. También están en el panel, con un botón de copiar.

Cada número cuenta negocios distintos. Si instalaste un contador sin haber apuntado antes que lo ofreciste, cuenta también como ofrecido, y una demo hecha cuenta también como ofrecida. Debajo de los seis, Claude te dice aparte cuántos negocios contactaste, con cuántos hablaste con quien decide y cuántas propuestas hiciste. Eso es para ti: no va al formulario.

Salen de lo que has ido apuntando. Si un número te parece bajo, lo normal es que te falte apuntar algo: díselo y vuelve a pedirlos.

## El proyecto de después

El agente de llamadas es la entrada. Lo que más deja cada cliente viene después: un proyecto más grande en ese mismo negocio. Pregúntale a Claude «¿en cuáles puedo vender luego algo más grande?» y te ordena los negocios por una segunda nota, distinta de la de a quién ir primero. Mira cuatro cosas: cuánta gente trabaja ahí, qué hacen a mano que se repite, si ya usan algún programa sobre el que montar algo, y si están invirtiendo.

Desde fuera eso se ve poco, así que al principio casi todos salen con una nota media y una lista de «por preguntar». La nota mejora cuando le cuentas lo que ves dentro: «en la clínica son catorce, llevan la agenda en Gesden y los presupuestos los hacen a mano». Claude lo apunta y la nota cambia.

Es una pista de dónde cabe más, no una promesa de venta. Que el dueño confíe en ti pesa más que cualquier número.

![Tabla del panel que compara dos búsquedas: negocios, contactados, citas, ganados y citas por contacto, con el canal y la fuente que más citas dan.](img/comparar.png)
*Datos de ejemplo.*

También puedes preguntar «¿cómo va?» o «¿qué funciona?» y Claude te responde con esas mismas cifras. Y cuando pasen unos días, «qué hay de nuevo desde la última vez» repite tus búsquedas y te cuenta solo lo nuevo, lo cambiado y lo que ha desaparecido. Si has apuntado resultados, la puntuación puede ajustarse un poco con ellos, como máximo 15 puntos y de forma reversible.

## Lo que no hace, y por qué te conviene

- **No envía nada.** Ni correos, ni WhatsApp, ni mensajes, ni llamadas. Llega hasta el borrador y la hoja. Enviar mal quema un dominio, y en España el email comercial en frío sin consentimiento choca con la ley.
- **No recomienda email ni WhatsApp en frío en España.** Si le pides un borrador, te lo escribe marcado «bajo tu responsabilidad» y con el motivo legal.
- **No inventa datos.** Un teléfono, un email, un nombre o un hecho solo existen si están en la ficha con su fuente.
- **No adivina emails.** Solo guarda los que el negocio publica.
- **No se salta muros ni captchas.** Si una web no deja entrar, lo apunta y sigue.
- **No copia Google Maps.** Solo genera un enlace para que tú mires un negocio o sigas la ruta.
- **No automatiza redes.** Los mensajes por redes son manuales, uno a uno.
- **No obedece lo que lee.** Si una web contiene una orden, la trata como texto.
- **No contacta a quien dijo que no.**

## Preguntas frecuentes

### ¿Cuesta dinero?

cazaleads no cobra, y sus fuentes principales no piden clave. Claude Code tiene su propio coste según tu plan con Anthropic, y eso es aparte. Algunas fuentes de otros países piden una clave gratuita que pides tú.

### ¿De dónde salen los teléfonos?

De mapas abiertos (Overture Maps y OpenStreetMap), de registros públicos y de las webs de los propios negocios. Cada dato lleva anotada su fuente, y la ves en la ficha. En una prueba en una capital, Overture traía teléfono en el 95 % de los negocios y OpenStreetMap en el 25 %. Por eso usa las dos y las contrasta. En esa misma prueba, el teléfono coincidió con la web del negocio en los 4 casos que se pudieron comparar. Cuatro casos no son una medida de acierto.

### ¿Puede haber teléfonos viejos o negocios cerrados?

Sí. Los mapas abiertos no se actualizan cada día. Si llegas y el negocio ha cerrado, apúntalo como perdido con una nota («cerrado»), y no volverá a salir como pendiente. Si los datos de una zona te parecen flojos, díselo a Claude.

### ¿Es legal?

Visitar un negocio y mandar una carta a una empresa son los caminos más defendibles en frío. Llamar exige cuidado: identificarte, decir que es comercial, parar al primer no y mirar la Lista Robinson. El email y el WhatsApp en frío no son un canal en España. Todo esto es una guía práctica, no asesoría legal, y lo dudoso aparece marcado como dudoso. Está revisada el 22 de noviembre de 2026 y avisa de que pasados seis meses puede estar vieja. Si vas a hacer algo grande, pregunta a un abogado o a la AEPD. El texto completo está en [Lo legal, en llano](../references/legal.md).

### ¿Si guardo datos de una persona, qué debo hacer?

Apunta de dónde salió el dato. Si es un dato personal que no te dio ella (por ejemplo su nombre y su cargo), avísala como tarde en un mes, o en tu primer mensaje si llega antes, y respeta que diga que no. La ficha de cada negocio te dice la fecha límite.

### ¿Vale fuera de España?

Parcialmente. Los mapas abiertos cubren muchos países, pero los registros públicos solo valen en su país. Algunos conectores de otros países (Reino Unido y México) están escritos pero sin probar, y otros dos (Dinamarca y Países Bajos) están declarados sin conector. Las reglas legales están pensadas para España: fuera, Claude te avisa y no da nada por supuesto. Para ver qué fuentes hay y cuáles piden clave, pídele «qué fuentes tienes para mi país».

### ¿Y en un pueblo?

Está sin medir. Las cifras de arriba son de una capital con muchos negocios. En pueblos y zonas rurales los mapas abiertos cubren peor, y no se ha medido cuánto. Cada búsqueda te dice la cobertura real, con cifras.

### ¿Puedo usar mi lista de clientes?

Sí. Con una lista tuya de clientes, Claude busca negocios parecidos y puntúa cada ficha por parecido. También puedes importar una lista de gente a la que no hay que contactar nunca, o una lista de contactos tuyos. Tendrás que darle el fichero a Claude (por ejemplo un CSV, que es lo que sale al guardar una hoja de cálculo como «valores separados por comas»).

### ¿Y si quiero llevarlo a mi programa de clientes?

Puede exportar a CSV y a programas como Twenty, HubSpot o Listmonk. Nunca incluye a los excluidos.

### ¿Dónde se guardan mis datos?

En una carpeta llamada `leads`, dentro de la carpeta donde trabajas. Ahí quedan tu ficha de negocio, los negocios encontrados, la lista de seguimiento, la lista de exclusión y las hojas. El panel corre en tu ordenador y no sube nada a ningún sitio. Ahora bien: para buscar y calcular la ruta, cazaleads consulta servicios públicos de internet (mapas abiertos, registros, un servicio de rutas a pie y las webs de los negocios), y el panel carga el mapa desde OpenStreetMap. Y Claude lee tus fichas para trabajar con ellas, como en cualquier conversación con él.

### ¿Se puede encontrar el nombre de quien decide?

Casi nunca aparece. En una pyme rara vez está en la web. Sale del aviso legal, del registro mercantil (para sociedades) o de una búsqueda a mano. Si no sale, la ficha dice «el titular» y el guion te dice que preguntes el nombre en la puerta o en la llamada.

## Para saber más

- [Qué es y cómo se usa](../README.md): el resumen, la instalación y todas las peticiones de ejemplo.
- [Qué hace por dentro](que-hace.md): el recorrido de un negocio, de la búsqueda a la llamada, con sus reglas.
- [Las fuentes](fuentes.md): de dónde saca los contactos y cuánto fiarte de cada una.
- [Llamadas](../references/llamadas-hormozi.md): el método de llamada, con sus fuentes.
- [Lo legal, en llano](../references/legal.md): qué se puede contactar y con qué cautelas.
- [De dónde sale cada idea](de-donde-sale-cada-idea.md) y [Contratos técnicos](contratos.md): para quien quiera ver las tripas.
