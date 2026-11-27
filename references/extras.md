# Claves opcionales y lo que desbloquean

Se lee cuando el usuario tiene o pregunta por una clave. cazaleads funciona entero sin ninguna: las claves solo abren fuentes extra. Lo que sigue es lo que el código lee **hoy**; si no está aquí, no existe.

## Claves que lee el código

Se comprueban con `python3 scripts/cz.py fuentes`: la fuente que pide una clave que falta sale con «falta clave: NOMBRE».

| Variable | Qué desbloquea | Estado |
|---|---|---|
| `COMPANIES_HOUSE_API_KEY` | `companies_house_uk`: empresas activas del Reino Unido por código SIC (`--cat`) y localidad. Clave gratuita del portal de desarrolladores | Conector escrito, **sin probar** (no hay clave en la máquina de desarrollo). Los códigos SIC están sin comprobar |
| `DENUE_TOKEN` | `denue_mx`: establecimientos de México por palabra (`--texto`) y punto (`--zona`), radio de hasta 5 km. Token gratuito de INEGI | Conector escrito, **sin probar** |
| `GITHUB_TOKEN` | Opcional en `github_orgs`: sube el límite de 60 a 5.000 peticiones por hora. Sin él funciona, con tope | Probado sin token (4 organizaciones de Madrid) |
| `CVR_USUARIO` y `CVR_CLAVE` | Nada todavía: `cvr_dk` está declarada y **no tiene conector** | Aunque se pongan, devuelve «no aplica» |
| `KVK_API_KEY` | Nada todavía: `kvk_nl` está declarada y **no tiene conector**. Además, sus condiciones dicen que es de pago por consulta, aunque `cz fuentes` diga «gratis con clave» | Igual: no hace nada |

Otras variables, que no son claves:

- `CAZALEADS_DIR`: carpeta de trabajo (por defecto `./leads`).
- `CAZALEADS_CONTACTO`: texto que se añade al User-Agent de todas las peticiones, para que los sitios sepan a quién escribir. Lo ven los servidores de terceros: que el usuario ponga lo que quiera que vean.
- `CAZALEADS_CATALOGO_DATOS`: ruta de un JSON con conjuntos de datos abiertos propios, que se suma al catálogo.
- `CAZALEADS_FUENTES_EXTRA`: carpetas extra de fuentes, separadas por `:`. Es para pruebas.
- `CAZALEADS_DEBUG=1`: traza completa si algo falla.

## Cómo se ponen

- **Las pone el usuario, en su terminal**, con `export NOMBRE=valor`. Tiene que estar en el entorno desde el que corre Claude Code: si Claude no la ve, hay que exportarla en la terminal antes de abrir la sesión.
- **Nunca se escribe en un fichero del repo ni en `leads/negocio.md`**, ni se pega en un guion, una ficha o un mensaje. Claude no la imprime, no la repite en el chat y no la guarda: el código tampoco la escribe en `intentos.jsonl` ni en la caché de DENUE (su `META` lo dice) ni la de GitHub (su cabecera dice que nunca va a un fichero).
- Si el usuario no sabe sacarla, se le dice dónde se pide (el portal de desarrolladores de la fuente) y se le deja hacerlo a él. Una clave nunca se pide por chat.
- Sin la clave, la fuente devuelve `sin_clave` y queda anotado en el cierre de la ejecución. No es «no hay negocios».

## Proveedores de pago que NO están conectados

La investigación (`docs/investigacion/`) los estudió y **ningún código de cazaleads los llama hoy**. Si el usuario tiene una clave de estos, no hay variable que la lea: no prometas que se pueda usar.

- **Hunter** (emails por dominio y verificación).
- **Apollo** (base de contactos B2B y enriquecimiento).
- **Apify** (actores de scraping de terceros; la investigación los descartó como dependencia).
- **Firecrawl** (lectura de webs a markdown; AGPL y nube de pago).
- **Google Places API**: **descartada por sus condiciones** (cláusula 3.2.3: prohíbe copiar y guardar nombres y direcciones y cachear). No se conectará salvo que cambie la decisión de producto 5.

Tampoco están conectados los demás que se estudiaron: Snov, Prospeo, Dropcontact, People Data Labs, Foursquare Places, HERE, TomTom, PageSpeed Insights, la API de la biblioteca de anuncios de Meta y openrouteservice.

**No prometas planes gratuitos de estos proveedores.** La investigación encontró cifras contradictorias entre fuentes (créditos al mes, tarjeta obligatoria, límites). Si el usuario pregunta por precio o cuota, que lo mire en la web del proveedor.

## Qué hacer si lo piden

- Si piden una de las fuentes de la tabla: comprobar con `cz fuentes` que la clave se ve y lanzar `cz buscar` normal.
- Si piden un proveedor no conectado: decirlo claro («todavía no está conectado») y ofrecer lo que sí hay: la cascada gratuita de `references/fuentes.md` (web del negocio, BORME, búsqueda web a mano).
- Una fuente nueva con clave se añade como un fichero de `fuentes/` con `META["requiere"]` (`docs/fuentes.md`, «Cómo añadir una fuente»).
