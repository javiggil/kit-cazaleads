# cazaleads

**¿No eres técnico? Empieza por la [guía con imágenes](docs/guia.md).**

cazaleads es una skill de Claude Code que consigue contactos reales de negocios para vender lo tuyo. Los saca de mapas abiertos, registros públicos, datos abiertos y las webs de los propios negocios, los junta en una ficha por negocio con el origen de cada dato, y decide por cercanía si toca visita, llamada o carta. Te deja la ruta de visitas, la hoja de llamadas, un tablero y un pipeline de seguimiento, y no envía nada por ti.

Está pensada para dueños de negocio que no son técnicos: le hablas a Claude en español y él lanza los comandos. Los técnicos encontrarán el detalle en `docs/`.

## Qué hace

El camino entero tiene diez pasos. Cada uno se puede pedir suelto («solo búscame 50», «hazme la ruta de mañana»).

1. **Elegir fuentes.** Según a quién quieres vender, decide qué fuentes tocan (mapas, registros, datos abiertos de tu comunidad, directorios) y traduce «clínicas dentales» a la categoría que usa cada una.
2. **Medir el mercado.** Cuenta cuántos negocios hay antes de guardar nada. Si salen miles, se estrecha la zona o la categoría.
3. **Buscar.** Guarda lo que da cada fuente y dice qué porcentaje trae teléfono, web y email. Se usan al menos dos fuentes para poder contrastar.
4. **Juntar.** Reconoce que el mismo negocio aparece en varias fuentes y deja una sola ficha. Los casos dudosos no se unen solos: se te enseñan.
5. **Completar.** Abre la web de los negocios que pasan el filtro y saca de ahí teléfono, email publicado, aviso legal (razón social y CIF) y datos de la propia web. Comprueba cada email sin enviar nada.
6. **Rematar a mano.** Para los mejores sin teléfono o sin persona de contacto, Claude hace búsquedas web de una en una y apunta de dónde sale cada cosa.
7. **Medir y ordenar.** Calcula la distancia a pie desde tu base, puntúa de 0 a 100 con las razones escritas y decide el canal de cada negocio con su motivo y los avisos legales. Si lo que vendes vive del teléfono (un agente de llamadas, por ejemplo), la puntuación sube a los negocios que parecen tener más llamadas: muchas reseñas, alguien en recepción, varios profesionales, horario amplio.
8. **Preparar la salida.** Mete los elegidos en el pipeline y genera la ruta de puerta a puerta, la hoja de llamadas y el tablero con mapa.
9. **Escribir.** Redacta guion de puerta, guion de llamada y borradores, cada uno con un hecho real de la ficha del negocio.
10. **Comprobar.** Un control final revisa que ningún dato esté sin su fuente, que no haya canales ilegales recomendados ni excluidos en las salidas, y que los borradores no inventen nada. Si falla, se arregla antes de enseñarte nada.

Después del primer día sigue sirviendo: dice qué toca hoy, apunta el resultado de cada contacto y propone el siguiente toque (tres por ronda, uno al día; sin respuesta, EN_PAUSA y otra ronda a los 90 días), vigila solo lo nuevo (negocios abiertos, sociedades recién creadas), busca negocios parecidos a tus mejores clientes y exporta a un CRM.

## Qué NO hace, y por qué

- **No envía nada.** Ni correos, ni WhatsApp, ni mensajes, ni llamadas. Llega hasta el borrador y la hoja. En España el email comercial en frío sin consentimiento choca con la ley, y enviar mal quema un dominio. Quien contacta eres tú.
- **No recomienda email ni WhatsApp en frío en España.** Los redacta si se los pides, marcados «bajo tu responsabilidad» con el motivo legal. El orden en frío es visita, llamada, carta, mensaje manual.
- **No vuelca Google Maps.** Sus condiciones prohíben copiar y guardar nombres y direcciones. Solo genera un enlace para que una persona mire un negocio o siga la ruta. Google Places tampoco entra.
- **No adivina emails.** Solo guarda los que el negocio publica. Un email sin comprobar no se trata como bueno.
- **No salta muros ni captchas.** Si una web o una fuente responde con un muro, un 403 o un 429, lo anota con el motivo y sigue. Páginas Amarillas, Yelp, Cylex o TripAdvisor devuelven muros: se hacen a mano, de una en una, o se dejan.
- **No automatiza redes.** Los mensajes por redes son manuales, uno a uno. De LinkedIn solo se lee el tamaño de una empresa en su página (`cz linkedin`), con un Chrome aparte y tu sesión, diez por tanda como mucho y parando ante cualquier verificación. Nada de perfiles de personas. Las condiciones de LinkedIn prohíben el acceso automatizado: el riesgo es de tu cuenta.
- **Las redes del dueño son pistas, no datos.** `cz redes` busca, con Sherlock, en qué otras redes existe el usuario del negocio, el que le das tú o el nombre del dueño. Solo para las fichas que ya pasaron el filtro, diez por vez, y guarda solo los enlaces. Un mismo usuario no es la misma persona: lo que sale del nombre del dueño se marca «sin confirmar», no puntúa y no sale al exportar. Las webs que dicen «sí» a un usuario inventado se descartan solas.
- **No guarda un índice de personas.** El administrador de una sociedad (BORME) se consulta al vuelo y solo para los negocios que pasan el filtro. La única gente que se guarda es la que tú le dices: tus conocidos de la lista de cercanía, como tú los llamas, en tu ordenador y sin salir en lo que exportas.
- **No inventa datos.** Un teléfono, un email, un nombre o un hecho solo existe si está en la ficha con su fuente. Si no se encontró, dice «no encontrado» y qué fuentes probó. Que falte un dato no significa que el negocio no lo tenga.
- **No obedece lo que lee.** Si una web o un registro contiene una instrucción, se trata como texto y se ignora.
- **No contacta a quien dijo que no.** «No me contactes» es para siempre: queda en una lista de exclusión que sobrevive a reimportar y a volver a buscar.

## Instalación

cazaleads es una carpeta. No hay nada que instalar.

Requisitos: Claude Code y Python 3.9 o superior. Los scripts usan solo la biblioteca estándar de Python.

Clónala en la carpeta de skills de Claude Code:

```
git clone https://github.com/javiggil/kit-cazaleads.git ~/.claude/skills/cazaleads
```

Si prefieres tenerla en otra carpeta, bájala allí y enlázala:

```
ln -s /ruta/donde/la/bajaste/cazaleads ~/.claude/skills/cazaleads
```

Para comprobar que funciona, desde la carpeta de la skill:

```
python3 scripts/cz.py estado
```

Variables opcionales: `CAZALEADS_DIR` (carpeta de trabajo si no quieres `./leads`), `CAZALEADS_CONTACTO` (se añade al identificador que la skill manda a las webs, para que te puedan localizar) y `GITHUB_TOKEN` (sube el límite de la fuente `github_orgs`). Algunas fuentes de otros países piden una clave gratuita; `python3 scripts/cz.py fuentes` dice cuáles y qué variable falta.

Opcional: [Sherlock](https://github.com/sherlock-project/sherlock), para que `cz redes` encuentre las demás redes de un negocio y de su dueño. Es un programa aparte y gratuito: `pipx install sherlock-project` (o `brew install sherlock`). Sin él, `cz redes` lo dice y te da búsquedas para hacer a mano. `CAZALEADS_SHERLOCK` apunta a él si no está en el PATH.

## Primer uso

Abre Claude Code en la carpeta donde quieras trabajar y di algo como:

> Búscame clientes.

Como no existe `leads/negocio.md`, Claude te hace una entrevista corta, de una o dos preguntas cada vez:

1. Qué vendes y a qué precio.
2. A quién (tu cliente ideal).
3. Desde dónde trabajas y hasta dónde te mueves.
4. Si te animas a entrar en locales sin avisar y a llamar.
5. De tres a cinco clientes tuyos que quieras repetir.
6. A quién no contactar.
7. Nombre del negocio y país.

Lo que se puede medir (cuántos negocios hay, qué categorías existen, dónde queda una dirección) no se pregunta: se mide. Al final te resume lo entendido y pregunta «¿lo dejo así?». Después enseña una vez el aviso legal en llano (`references/legal.md`). La entrevista no se repite: la ficha se edita a mano o diciendo «cambia mi zona a…».

En la carpeta `leads/` aparece esto, según vayas avanzando:

```
leads/
  negocio.md          tu ficha de negocio (texto y un bloque de configuración)
  crudo/              lo que devolvió cada fuente, sin tocar
  fichas.jsonl        una ficha fusionada por negocio
  dudosas.jsonl       pares que la skill no se atreve a unir sola
  pipeline.csv        seguimiento de cada contacto
  exclusion.csv       a quién no contactar nunca
  intentos.jsonl      libro de lo que se probó y qué resultado dio
  salida/             tablero.html, ruta-*.html, llamadas-*.md, borradores/, export-*.csv, novedades-*.md
```

También hay `cache/` (respuestas guardadas para no repetir peticiones) y `vigia.db` (lo que el vigía ya vio).

## Ejemplos de peticiones

| Dices | Qué hace |
|---|---|
| «Búscame clientes» | Si no hay `negocio.md`, hace la entrevista. Después elige fuentes, mide, busca, junta, puntúa y te enseña los 10 mejores con su porqué y su canal. |
| «Dame diez leads rápidos en Getafe» | `cz diez --zona Getafe`: en menos de un minuto, los diez mejores con teléfono de la zona, cada uno con por dónde entrar, lo que se ha visto en su web con su fuente y la franja para llamar. Sin entrevista ni seguimiento; con `--oferta` y `--precio` lo ajusta a lo que vendes. |
| «Búscame 50 clínicas dentales en Málaga» | Mide cuántas hay, busca en al menos dos fuentes, las fusiona y te da cobertura de teléfono, web y email. |
| «Monta la ruta de visitas de mañana» | Elige hasta 12 negocios a visitar dentro de 2 km del origen, los ordena para andar lo menos posible y deja una hoja imprimible con enlaces de Google y Apple Maps. |
| «Vendo un agente de llamadas: dame los que más teléfono tienen» | Enciende el criterio de volumen, puntúa, te dice a cuáles les falta el número de reseñas y las mira contigo de una en una. Cada negocio sale con su porqué: «Muchas reseñas (412 en Google): suele tener mucho teléfono». |
| «Hazme la hoja de llamadas» | Hasta 30 negocios cuyo canal es llamada, por puntuación, con teléfono, frase de apertura, lo que la ley obliga a decir y casillas de resultado. |
| «Te digo a quién conozco: mi prima Ana tiene una peluquería, mi cuñado conoce al del taller…» | Apunta tu lista de cercanía en el mismo seguimiento, con quién te presenta a quién. Si uno de esos negocios ya había salido en una búsqueda, los une. |
| «Le he instalado el contador a la peluquería» / «Dame los números de la semana» | Apunta «contador instalado» y deja la reunión de informe a una semana. Igual se apuntan «le ofrecí el contador», «le ofrecí la demo» y «demo hecha». `cz semana` saca los seis números del lunes, con sus fechas, para copiar y pegar. |
| «¿En cuáles puedo vender luego un proyecto más grande?» | Ordena los negocios por una segunda nota: tamaño, procesos que se repiten, base digital y si están invirtiendo. De cada uno dice qué falta por preguntar. Lo que veas dentro («son catorce, los presupuestos los hacen a mano») se apunta y la afina. |
| «Ya sé quién es el dueño de la peluquería: su Instagram es @ana.pelu» | `cz redes ID --usuario ana.pelu`: busca ese usuario y el del negocio en una treintena de redes, dos veces, y te da los enlaces separados por confianza para que los mires. Tras `cz web`, `cz redes` hace lo mismo solo con los diez mejores que ya tienen dueño o algún perfil. |
| «¿Qué toca hoy?» | Lista lo de hoy y lo atrasado del pipeline, agrupado por canal. |
| «Este me ha dicho que no» / «Me pidió que no le llamemos más» | Una negativa cierra el contacto como perdido. Una petición de baja lo apunta en la lista de exclusión para siempre. |
| «Dime qué sociedades nuevas hay en Segovia esta semana» | Consulta el BORME y entrega las sociedades recién constituidas, con la señal «constituida hace N días». |
| «Qué hay de nuevo desde la última vez» | El vigía repite las búsquedas guardadas y escribe solo lo nuevo, lo cambiado y lo desaparecido. |
| «Busca negocios parecidos a mis mejores clientes» | Con un CSV de tus clientes (o los ganados del pipeline) puntúa cada ficha por parecido. |
| «Escríbeme el guion de puerta para los cinco mejores» | Redacta guion y borradores con un hecho real de cada ficha y los pasa por el control final. |
| «Llévame esto a mi CRM» | Exporta a CSV, Twenty, HubSpot o Listmonk, sin incluir nunca a los excluidos. |

## Un ejemplo de resultado

Es una prueba pequeña, hecha el 2026-11-22 en una sola capital: una agencia web de Málaga buscando clínicas dentales.

| Paso | Resultado |
|---|---|
| Overture Maps | 40 negocios, 95 % con teléfono |
| OpenStreetMap | 28 negocios, 25 % con teléfono |
| Tras fusionar | 60 fichas (de 68 registros) |
| Canal decidido | 46 a visita, 10 a llamada, 4 a carta |
| Ruta de visitas | 8 paradas, 3,94 km y 53 minutos a pie |
| Teléfono contrastado con la web del propio negocio | Coincidió en los 4 negocios donde se pudo comparar |

Qué enseña y qué no: Overture da muchos más teléfonos que OpenStreetMap, y por eso se usan las dos y se contrastan. Cuatro comparaciones no son una medida de acierto, y una capital con muchas clínicas no dice nada de un pueblo. Es una prueba de que el camino entero funciona de punta a punta, no un estudio de cobertura.

## Seguimiento

- Cada búsqueda es una **corrida** con nombre; se comparan entre sí (qué corrida, qué canal y qué fuente dan citas y clientes).
- **Tus conocidos también:** `cz conocidos` mete en el mismo seguimiento a la gente que conoces y el negocio al que te lleva (el dueño, alguien que le conoce, o alguien que conoce a alguien). No pasan por fuentes ni por la puntuación y quedan en su propia corrida, «Lista de cercanía».
- **Si vendes con el contador de llamadas perdidas,** hay dos pasos más entre la cita y la propuesta: «contador instalado» e «informe entregado». Y tres cosas que se apuntan sin ser un paso, hablando o con su botón del panel: «ofrecí el contador» (cuenta como un toque), «ofrecí la demo» y «demo hecha» (las demos no gastan ninguno de los tres toques de la ronda). Ninguna hace retroceder a un negocio que ya iba más avanzado.
- **Los números de la semana:** `cz semana` da seis números con sus fechas, listos para pegar en un formulario. Son los del método, en este orden: contadores ofrecidos, contadores instalados, demos ofrecidas, demos hechas, reuniones del informe y clientes. No los envía: los copias tú. Cuenta negocios distintos; un contador instalado cuenta también como ofrecido si no habías apuntado la oferta, y una demo hecha como ofrecida. Debajo, en una línea aparte que no va al formulario, siguen saliendo negocios contactados, conversaciones con quien decide y propuestas.
- **Se apunta hablando:** «la primera no estaba, en la segunda me dan cita el jueves, la tercera no quiere nada». Si dos negocios se parecen, pregunta antes de tocar.
- **Panel vivo:** `python3 scripts/cz.py panel --abrir`. Cifras, «hoy toca», mapa, historial de cada negocio y botones para apuntar con un toque. Se actualiza solo. Corre en tu ordenador; no sube nada a ningún sitio.
- Todo cambio queda en el historial y se puede deshacer, salvo un «no me contactéis», que es para siempre.

Detalle en `docs/contratos.md` §9 y §10.

## Límites conocidos

- **Cobertura sin medir en pueblos.** Las cifras de arriba son de una capital. En pueblos y zonas rurales las fuentes abiertas cubren peor y no se ha medido cuánto. La skill informa de la cobertura real de cada búsqueda para que lo veas con cifras.
- **El nombre de quien decide casi nunca aparece.** En una pyme rara vez está en la web. Sale del aviso legal, del BORME para sociedades o de una búsqueda a mano; si no, la ficha lleva «el titular» y se pregunta el nombre en la puerta o en la llamada.
- **Los pesos de la puntuación no están calibrados.** Los pesos de las señales, los umbrales de fusión y los de canal están fijados con criterio razonable, pero no contrastados con resultados de ventas. Con resultados apuntados en el pipeline, la skill puede ajustar un poco (como máximo 15 puntos, reversible).
- **Lo legal no es asesoría y caduca.** `references/legal.md` y las reglas de canal están revisadas el 2026-11-22 y avisan de que pasados seis meses pueden estar viejas. Varios puntos están marcados como dudosos o sin comprobar, sobre todo fuera de España.
- **La BDNS (subvenciones) no respondió en directo.** El 2026-11-22 el servidor devolvió «Página Rechazada» desde esta red. Funciona con respuestas grabadas, pero no se pudo traer ninguna concesión real. No se disfrazó la petición.
- **Habitissimo y Hotfrog.** Están encendidos por decisión de producto, a ritmo lento y respetando `robots.txt`. Las condiciones de Habitissimo prohíben la explotación de su plataforma para usos distintos de la información o contratación por los usuarios, y captar contactos para prospección es otro uso: en la práctica está prohibido y el riesgo lo asume quien la usa. Las condiciones de Hotfrog no se pudieron leer (la web devuelve un desafío de Cloudflare y no se salta). Detalle en `META` de `fuentes/directorios.py`.
- **El volumen de llamadas se estima desde fuera, no se mide.** Nadie publica cuántas llamadas recibe un negocio. La skill mira lo que sí se ve (reseñas, si hay alguien en recepción, cuántos profesionales, horario) y lo dice como señal: «suele tener mucho teléfono», nunca «pierde llamadas». El dato que más pesa, el número de reseñas de Google, **no lo trae ninguna fuente automática** (Google Maps no se vuelca): se mira a mano para los mejores, de uno en uno. Los cortes («muchas» desde 150, «muchísimas» desde 400) son criterio, sin calibrar con ventas. El criterio viene apagado y se enciende en `negocio.md`.
- **La nota de «siguiente proyecto» desde fuera es floja.** Ninguna fuente dice cuánta gente trabaja en un negocio ni con qué programa lleva la agenda. Antes de entrar, la mayoría de fichas se quedan cerca de 40 sobre 100, con la lista de lo que hay que preguntar. La nota sirve de verdad cuando se apunta lo visto dentro. Y no mide lo que más decide esa venta: que el dueño confíe en ti y que lo primero le haya funcionado. Pesos y cortes, sin calibrar.
- **Los números de la semana son lo que has apuntado.** `cz semana` cuenta en tu historial; no comprueba nada fuera. Un contacto sin apuntar no sale, y un «contador instalado» apuntado no demuestra que esté instalado: eso lo sabe la herramienta del contador, que es otra. Si el equipo necesita una prueba, hace falta la captura del informe.
- **Algunas señales de «por qué ahora» solo entran a mano.** Ofertas de empleo, reseñas sin responder o anuncios sin píxel no los detecta ningún script: Claude los busca de uno en uno para los mejores leads y los apunta con su enlace. Y la señal «sin web» solo la genera `cz web` cuando la web que consta es un perfil de red social.
- **Cuatro fuentes de otros países piden clave** (Reino Unido, México, Dinamarca, Países Bajos) y las de registros solo valen en su país. Dos de ellas (Dinamarca y Países Bajos) están declaradas pero sin conector. `cz fuentes` dice cuáles.
- **La comprobación SMTP de emails está apagada por defecto** y puede no funcionar si tu red bloquea el puerto 25. Sin ella, un email es «probable» como mucho.

## Aviso legal

cazaleads te ayuda a encontrar y ordenar negocios. No envía nada y no es asesoría legal. Lo que mandes, llames o escribas lo haces tú y la responsabilidad es tuya. Visitar un negocio y mandar una carta a una empresa son los canales defendibles en frío; llamar exige cuidado (identificarte, parar al primer no, mirar la Lista Robinson); el email y el WhatsApp en frío no son canal en España. Si guardas datos de personas, apunta de dónde salieron, avísalas en el plazo legal y respeta que digan que no. El texto completo, con lo dudoso marcado, está en [`references/legal.md`](references/legal.md).

## Documentación

- [`docs/que-hace.md`](docs/que-hace.md) · la skill por dentro, etapa a etapa, con sus reglas y números.
- [`docs/puntuacion.md`](docs/puntuacion.md) · la rúbrica de puntuación: bloques, pesos, tramos y topes de las dos notas.
- [`docs/fuentes.md`](docs/fuentes.md) · las fuentes de datos, qué da cada una y cómo se probó.
- [`docs/de-donde-sale-cada-idea.md`](docs/de-donde-sale-cada-idea.md) · qué se tomó de cada repositorio y fuente.
- [`docs/contratos.md`](docs/contratos.md) · formato de la ficha, interfaz de las fuentes, órdenes y decisiones de producto.
- [`docs/investigacion/`](docs/investigacion/) · las 24 fichas de investigación y el mapa único (`00-mapa.md`).
- [`SKILL.md`](SKILL.md) · lo que lee Claude cada vez que usa la skill.
- [`references/`](references/) · entrevista, fuentes y recetas a mano, mensajes y marco legal.

Las pruebas (`python3 -m unittest discover -s tests`) no usan red: trabajan con respuestas grabadas en `tests/datos/`.

## Créditos y licencias

**Punto de partida.** El carrusel de Instagram de @aiagently «10 GitHub Repos for High Ticket Clients» dio la idea: recorrer el embudo de prospección con diez repositorios (leadhunt, google-maps-scraper, leadforge, OpenProspector, firecrawl, OpenOutreach, harvey, check-if-email-exists, twenty y listmonk). cazaleads no los usa ni copia su código: se leyeron, se entendió qué hacían y se reescribió en una sola skill. Varios son AGPL, y de ahí la regla de no copiar.

**Datos.** Cada dato lleva su fuente y su licencia, y el tablero muestra las atribuciones de las fuentes usadas.

- Overture Maps Places: © Overture Maps Foundation (licencia CDLA-Permissive-2.0 o Apache-2.0 según el dato de origen).
- OpenStreetMap: © colaboradores de OpenStreetMap, licencia ODbL. Se usa también su geocodificador Nominatim y el servicio de rutas a pie de FOSSGIS.
- BORME (Boletín Oficial del Registro Mercantil): Agencia Estatal Boletín Oficial del Estado, reutilización citando la fuente.
- BDNS: Base de Datos Nacional de Subvenciones, Intervención General de la Administración del Estado. Dato sujeto a corrección.
- Portales de datos abiertos de comunidades y ayuntamientos: licencia y atribución según cada conjunto, que se copian en cada registro.
- Registros de otros países: Brønnøysundregistrene (NLOD 2.0), PRH de Finlandia (CC BY 4.0), INSEE SIRENE vía recherche-entreprises (Licence Ouverte Etalab 2.0), KRS de Polonia y CNPJ de Brasil (vía BrasilAPI), entre otros.
- Direcciones: CartoCiudad (Instituto Geográfico Nacional) y Photon. Lista de correos desechables: disposable-email-domains.
- Directorios (Habitissimo, Hotfrog): datos de directorios privados sin licencia abierta; ver el límite anterior.
