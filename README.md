# UOCT — Redistribución de cámaras CCTV en la comuna de Santiago

Proyecto semestral de Grafos y Algoritmos (UDP). La UOCT tiene 56 cámaras CCTV en la comuna de Santiago, y este software responde dos preguntas: **dónde deberían estar** para cubrir la mayor parte posible del tránsito (estimado) de los cruces semaforizados y **cómo llegar ahí** desde donde están hoy.
En el caso base (cobertura a 300 m por las calles, respetando su sentido), moviendo 51 de las 56 cámaras la cobertura sube de **46,0 % a 71,1 %**, con 39,8 km de traslados por la red. Como camino gradual, la secuencia recomendada parte por reinstalar las 13 cámaras fuera de línea donde más aportan (57,9 %) y sigue con dos etapas de traslados: 5 cámaras (61,7 %) y 7 más (64,8 %).

**App pública: https://uoct-camaras-santiago.streamlit.app** — resuelve cada escenario en vivo con el mismo código de este repositorio.

[Cómo se ve](#cómo-se-ve) · [Usar la app](#usar-la-app-en-la-web) · [Ejecutarlo en local](#ejecutarlo-en-local-paso-a-paso) · [Cómo funciona](#cómo-funciona) · [Comprobar el código](#comprobar-que-la-app-corre-el-mismo-código) · [Detalles técnicos](#detalles-técnicos)

## Cómo se ve

![La app al abrirla: la respuesta en una frase, la tarjeta con la cobertura de hoy y la óptima, y el mapa con los traslados](docs/img/app.png)

*El caso base al abrir la app: 51 traslados llevan la cobertura de 46,0 % a 71,1 %; en el mapa, cada línea azul es un traslado y cada disco azul una ubicación nueva.*

![Clic en los cuatro botones de escenario de la barra lateral](docs/gif/escenarios.gif)

***Escenarios.*** Los botones de la barra lateral cargan los escenarios de la demo, aquí Caso base → 10 traslados (B = 10) → Solo las 43 en línea → Con municipales (φ = 0,5); la frase, las cifras y el mapa cambian con cada uno.

![El globo de un traslado y el selector Traslados, Hoy y Plan del mapa](docs/gif/vistas-del-mapa.gif)

***Vistas del mapa.*** Al pasar el mouse sobre un traslado aparece su globo (número, metros por la red y sus dos cruces); el selector cambia entre Traslados, Hoy (dónde están las cámaras) y Plan (dónde quedan).

![Clic en dos filas de la tabla y su traslado destacado en el mapa](docs/gif/tabla-y-mapa.gif)

***De la tabla al mapa.*** Un clic en una fila de «Qué cámara va a dónde» destaca ese traslado en el mapa y atenúa los demás (aquí, los N.º 1 y 4).

![El radio de cobertura pasa de 300 a 200 y a 400 m, y la app vuelve a resolver](docs/gif/controles.gif)

***Controles.*** Al mover el radio de cobertura (300 → 200 → 400 m) la app vuelve a resolver el modelo: cambian la cobertura de hoy, la del plan, los traslados y el mapa.

## Usar la app en la web

La app corre en Streamlit Community Cloud desde la rama `main` de este repositorio, con los datos de `data/` (no descarga nada de OpenStreetMap).

1. **Abrir** https://uoct-camaras-santiago.streamlit.app. Si estuvo inactiva, Streamlit muestra un botón para despertarla y tarda unos segundos. Se abre en el caso base del informe: 56 cámaras, 300 m respetando el sentido de las calles, sin cobertura externa.
2. **Elegir un escenario** con los cuatro botones de arriba de la barra lateral: **Caso base**, **10 traslados (B = 10)**, **Solo las 43 en línea** y **Con municipales (φ = 0,5)**. El activo lleva un check; si se mueve un control a mano, la línea del escenario dice «Escenario propio».
3. **Ajustar los controles**, si se quiere otro escenario. Cada uno explica su efecto en su «?», que se ve al pasar el mouse:
   - **Cámaras de la UOCT en la comuna**: las 56 del inventario, o solo las 43 en línea (entonces solo se reubican las que hoy transmiten).
   - **Radio de cobertura**: una cámara cubre los cruces semaforizados a esa distancia o menos, medida por la red vial (100 a 400 m).
   - **Sentido de las calles**: respetarlo (aguas arriba, el caso base: la cámara cubre los cruces desde donde se llega a ella respetando el sentido de las calles) o ignorarlo (como si todas fueran de doble vía; sensibilidad).
   - **Traslados permitidos (B)**: sin límite, o la mejor cobertura moviendo a lo más B cámaras.
   - **Cobertura exigida (α)**: se exige al menos α veces la cobertura máxima y, entre esas configuraciones, se elige la que mueve menos cámaras (α = 1: la cobertura máxima). No se usa si hay un límite de traslados.
   - **Cámaras municipales** (plegable): las que la UOCT ya ve, ninguna (caso base) o «vías estratégicas», que supone una cámara municipal en cada cruce de una vía troncal o primaria (aparece «ubicaciones reales» si existe `data/procesados/camaras_municipales.csv`), y su **aporte φ**: la fracción del peso de un cruce que cubre una cámara que la UOCT ve pero no controla (φ = 1: igual que una propia).
   - **Opciones avanzadas** (plegable): el **tope de tiempo del solver**, de 5 a 120 s. Si HiGHS no prueba el óptimo antes, la app muestra la mejor solución que encontró y su gap.
4. **Leer la respuesta**, arriba: la frase («Moviendo 51 de las 56 cámaras, la cobertura sube de 46,0 % a 71,1 %»), el escenario activo y una tarjeta con la cobertura de hoy y la del plan (en % del peso total de los cruces), los traslados con sus kilómetros por la red y una línea de verificación (si HiGHS probó el óptimo, el tiempo del solver y el gap). «Cómo se calcula» despliega el método en un párrafo.
5. **Mirar el mapa**: muestra los **Traslados**, la situación de **Hoy** o el **Plan**, según el selector de arriba a la derecha, con su leyenda. Solo la respuesta va en color: la ubicación nueva es un disco azul y cada traslado una línea azul con una flecha en su sentido. La cámara que se queda es un disco oscuro, la que se mueve un anillo hueco y cada cruce semaforizado un punto gris; los cruces que ya ven cámaras municipales van en naranjo. Al pasar el mouse sobre un punto se ven las calles del cruce, y sobre una línea, el número del traslado y sus metros. La rueda del mouse baja la página; el zoom va con + y −.
6. **Revisar la tabla** «Qué cámara va a dónde»: lista los traslados del más largo al más corto (N.º, Desde, Hasta y Metros por la red, con las calles de cada cruce). Un clic en una fila destaca su traslado en el mapa.

El tema sigue al del sistema (claro u oscuro) y se cambia en el menú ⋮ → Settings; los colores son los de las láminas de la defensa y están en `.streamlit/config.toml` y `uoct/mapa.py`.

## Ejecutarlo en local, paso a paso

**Requisitos:** Python 3.12 y git. Las versiones de `requirements.txt` están fijadas: son las que se probaron. En Streamlit Community Cloud la app también se despliega con Python 3.12, que se elige al crearla (el repositorio no lo fija). La red de OpenStreetMap y el inventario vienen en `data/`, así que el modelo no los descarga.

**1. Clonar el repositorio**

```
git clone https://github.com/RicketyMajor/uoct.git
cd uoct
```

Queda la carpeta `uoct` con `app.py`, `run.py`, `requirements.txt` y las carpetas `data/`, `uoct/` (el paquete del modelo) y `tests/`. Sin acceso al repositorio, sirve igual la carpeta `codigo/` del zip de la entrega, que es el mismo commit.

**2. Crear el entorno virtual e instalar las dependencias**

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

macOS o Linux:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Se debería ver `(.venv)` al comienzo de la línea de comandos, `python --version` debería decir `Python 3.12.x` y pip debería terminar con `Successfully installed …`. Si PowerShell no deja correr `Activate.ps1`, basta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. Sin activar el entorno, cada comando de abajo también corre con `.venv/Scripts/python` (Windows) o `.venv/bin/python` (macOS o Linux) en vez de `python`.

**3. Abrir la app**

```
streamlit run app.py
```

La terminal muestra `Local URL: http://localhost:8501` y el navegador abre la app (si no, se copia esa dirección). La primera carga dice «Cargando la red vial, los cruces semaforizados y las cámaras…» y después muestra el caso base: «Moviendo 51 de las 56 cámaras, la cobertura sube de 46,0 % a 71,1 %». Al pie aparece el commit que está corriendo. Si es la primera vez que se usa Streamlit en el equipo, puede pedir un correo: se deja en blanco con Enter. `Ctrl+C` en la terminal la detiene.

**4. Generar las tablas y figuras del informe**

```
python run.py
```

Corre todo el prototipo, imprime cada tabla en la terminal a medida que la escribe (la última es `tiempos_maquina`) y deja en `out/`, que no va al repo:

- `out/tablas/`: cada tabla del informe en `.csv` y en `.tex` (para `\input` en el informe);
- `out/figuras/`: las figuras en `.png` (`estado.png`, `transicion.png`, `etapas.png`, `curva.png`, …);
- `out/mapa.html`: el mapa interactivo (cruces, cámaras de hoy, configuración objetivo y traslados).

La lista completa está en «Lo que escribe `run.py` en `out/`», en los [detalles técnicos](#detalles-técnicos). En un i5-12400 tardó 168,6 s (tabla `tiempos_maquina`). Necesita internet para el fondo de las figuras con mapa (teselas de Esri, con `contextily`). Sin los siniestros de CONASET (paso 7) corre igual, lo avisa en una línea y no escribe las tablas de siniestros, pero el informe las necesita. `python run.py --descargar` vuelve a bajar la red y los semáforos de OpenStreetMap; sin esa opción se usa la copia de `data/`, para que todo el grupo corra sobre la misma red.

**5. Llevar los resultados al informe en LaTeX**

```
python informe/sincronizar.py "ruta/a/informe_final"
```

Copia `out/tablas/*.tex` a `<informe>/tablas/`, `out/figuras/*.png` a `<informe>/figuras/` y escribe `<informe>/cifras.tex`, con una macro por cifra (`\cobHoy`, `\traslados`, …). Termina con una línea del tipo «N cifras en …/cifras.tex; tablas y figuras copiadas». Así ninguna cifra del texto se escribe a mano: si `run.py` cambia, se vuelve a correr este script y se recompila.

**6. Correr las pruebas**

```
python -m pytest
```

Corre todas las pruebas, también la de la app (que arranque sin red y que dé las cifras del caso base). Deberían pasar todas; las tres de `informe/sincronizar.py` que leen `out/` se saltan (`skipped`) hasta que `run.py` lo haya escrito con los siniestros.

**7. (Opcional) Bajar los siniestros de CONASET**

```
python preprocesamiento/descargar_siniestros.py
```

Se hace una vez, antes de `run.py`, si se quieren las tablas de siniestros del informe. Termina con una línea del tipo «N siniestros en data/externos/… (md5 …, consulta del …)». Qué baja y por qué no se versiona: «Siniestros de CONASET», en los [detalles técnicos](#detalles-técnicos).

## Cómo funciona

```mermaid
flowchart TD
    subgraph datos ["Datos"]
        INV["Inventario CCTV<br/>de la UOCT<br/>hoja RM, 31-08-2026"]
        OSM["OpenStreetMap<br/>red para autos<br/>y semáforos"]
        CON["CONASET<br/>siniestros 2020-2025"]
    end
    OSM --> RED["Red vial dirigida<br/>la comuna y 500 m<br/>de margen"]
    RED --> F["F: 531 cruces<br/>semaforizados<br/>peso w_i por tránsito<br/>estimado"]
    INV --> C["C: 56 cámaras,<br/>43 en línea<br/>cada una en su<br/>cruce de F"]
    F --> N["Vecindades N_i<br/>cruces a 300 m o menos<br/>por la red, aguas arriba"]
    N --> F1["Fase 1: MCLP exacto<br/>con HiGHS<br/>cobertura máxima f*"]
    C --> F1
    F1 --> F2["Fase 2 lexicográfica<br/>mínimos traslados<br/>con f ≥ α·f*"]
    C -. ubicaciones de hoy .-> F2
    F2 --> H["Algoritmo húngaro<br/>qué cámara va a cada<br/>ubicación nueva"]
    H --> SEC["Reinstalar las fuera<br/>de línea, y plan<br/>por etapas: voraz de<br/>intercambio + húngaro<br/>por etapa"]
    SEC --> VAL["Validaciones<br/>azar, robustez,<br/>siniestros"]
    CON --> VAL
    subgraph salidas ["Salidas"]
        RUN["run.py<br/>tablas y figuras<br/>del informe en out/"]
        APP["app.py<br/>resolver() en vivo"]
    end
    VAL --> RUN
    H --> APP
```

**Conceptos clave.** Un cruce semaforizado queda *cubierto* si una cámara está a 300 m o menos de él por la red vial, medidos aguas arriba: desde el cruce se llega a la cámara recorriendo las calles en su sentido. Cada cruce pesa según el tránsito estimado de sus calles (w_i: la mitad de la suma del tránsito diario medio de la clase de cada calle que llega al cruce, con los valores de Shen et al., 2024), y la *cobertura* es el porcentaje del peso total de los cruces que queda cubierto. El MCLP (modelo de cobertura máxima) elige entre los 531 cruces de F dónde poner las cámaras para maximizar esa cobertura; la segunda fase, entre las configuraciones con al menos α veces la cobertura máxima, elige la que conserva más ubicaciones de hoy, y la asignación húngara decide qué cámara va a cada lugar nuevo con el menor recorrido. La secuencia recomendada parte por reinstalar las 13 fuera de línea donde más aportan, con las en línea fijas, y sigue por etapas: el voraz de intercambio elige los sitios que se vacían y los que se ocupan, y el húngaro, dentro de cada etapa, qué cámara va a cada destino.

**Límites.** El peso es un proxy hasta tener el flujo de la UOCT: la clase de la vía sola explica alrededor del 44 % de la varianza del flujo. 300 m es una referencia y no un alcance medido (ningún trabajo revisado da un radio para observar el tránsito); la app deja moverlo entre 100 y 400 m. Y el caso base no cuenta las cámaras municipales, porque no hay un listado de sus ubicaciones: entran como sensibilidad.

## Comprobar que la app corre el mismo código

La app muestra al pie el commit que está corriendo (y avisa si hay cambios sin commit). El zip de la entrega lleva ese mismo commit en su nombre (`UOCT-FPS-Grupo1-<commit>.zip`), y su carpeta `codigo/` es exactamente ese commit (`git archive`). Para comparar sin acceso al repositorio: el pie de la app y el nombre del zip deben coincidir, y `unzip -z UOCT-FPS-Grupo1-<commit>.zip` muestra el hash completo del commit, que `git archive` guarda como comentario del zip. Con acceso al repositorio, también coincide con `git rev-parse --short HEAD`.

La app resuelve cada escenario en vivo con el mismo código de `run.py` (en 15 combinaciones probadas de la barra lateral, HiGHS llegó al óptimo en 10 s o menos), así que no guarda resultados precalculados.

## Detalles técnicos

<details>
<summary><b>Lo que escribe <code>run.py</code> en <code>out/</code></b></summary>

- `tablas/` — cada tabla en `.csv` y en `.tex` (para `\input` en el informe): `control` (contraste con el Estado del proyecto), `inventario` (registros de la hoja «RM», cuántos traen coordenadas y cuántos están rotulados con la comuna), `red` (nodos, arcos y tramos de la red, pares de nodos de F a menos de 30 m y distancias cámara-cruce), `sensibilidad` (radio, peso y sentido: aguas arriba, el caso base, y sin sentido, la sensibilidad), `curva` (cobertura óptima con a lo más B traslados), `traslados` (plan de la transición lexicográfica), `traslados_B10` (plan con 10 traslados), `traslados_calles` (el plan del caso base con las calles de cada cruce y los metros por la red, el del anexo C del informe), `intercambio` (voraz de a una cámara según el umbral δ), `recuperacion` (cobertura de los planes si solo vuelven a operar las cámaras trasladadas), `etapas` (el plan por etapas, que parte de la configuración con las fuera de línea reinstaladas, hasta un aporte de 0,25 puntos: el voraz de intercambio elige los sitios que se vacían y los que se ocupan, y el húngaro, dentro de cada etapa, qué cámara va a cada destino; con las calles, los metros y la cobertura al cerrar cada etapa), `intercambio_reinstalada` (el voraz de intercambio desde esa configuración, según el umbral δ), `planes` (traslados y km acumulados desde hoy, cruces cubiertos y cobertura de hoy, de reinstalar las fuera de línea, de la secuencia de reinstalar y cada etapa, y de la óptima), `reinstalar` (las fuera de línea reinstaladas donde más aportan, con las en línea fijas: el primer paso de la secuencia recomendada), `azar` (la línea base de 5.000 configuraciones al azar), `con_camara` (peso y siniestros medios de los cruces con y sin cámara), `robustez` (el plan base y la secuencia recomendada, reinstalar y la etapa uno, medidos con otros criterios, y la ganancia que captura cada uno), `cruces_fisicos` (nodos de F agrupados en cruces físicos y los traslados que no cambian de cruce), `siniestros_agrupados` (el ρ de Spearman con los nodos agrupados), `red_observabilidad` (tramos, nodos y rango completo de las dos variantes), `observabilidad` (cuánto se deduce con cada configuración, con y sin centroides), `curva_observabilidad` (rango del voraz de observabilidad según las cámaras), `sensibilidad_F` (el caso base frente a los cruces consolidados de Martín), `georreferencia` y `georreferencia_corregidas` (cámaras cuyo cruce coincide, se corrige o no calza con los nombres de sus calles), `escenario_43` (las 56 cámaras frente a solo las 43 en línea: actual, voraz, óptimo, traslados, segundos y gap), `alfa` (traslados mínimos exigiendo f ≥ α·f*, con α = 1; 0,99; 0,95 y 0,85, para 56 y 43 cámaras), `previos` (cobertura previa de cámaras que la UOCT ve pero no son suyas: «ninguno», «vías estratégicas» (municipales) y «autopistas», con φ = 0,5 y 1; `previos_camaras.csv` lista los cruces ya vistos de donde sale una cámara), `autopistas` (las cámaras de autopista dentro de la comuna y cuántas quedan a ≤ 50 m de un cruce), `siniestros` (siniestros de la comuna en cruces cubiertos: hoy, en la configuración óptima y en la de referencia, que usa los siniestros como peso; también por la red como sensibilidad), `siniestros_correlacion` (ρ de Spearman entre el peso por jerarquía y los siniestros de cada cruce), `siniestros_hoy` (dónde ocurren los siniestros respecto de los cruces que cubren hoy las cámaras), `siniestros_datos` (el conjunto: fecha de consulta, registros, asignación a cruces), `pesos_clase` (los cuatro valores de tránsito por clase de vía del peso y cuántos tramos tiene cada clase), `siniestros_por_cruce.csv` (peso y siniestros de cada cruce, para la figura), `tiempos` (segundos de cada procedimiento y, en los MILP, el gap y si se probó el óptimo) , `tiempos_fases` (cada fase del modelo: cuántos MILP resolvió, su tiempo y su peor gap) y `tiempos_maquina` (procesador, versiones y tiempo total de `run.py`).
- `figuras/` — `estado.png`, `transicion.png`, `transicion_B10.png`, `etapas.png` (la reinstalación, R1 a R13, en naranjo, y los traslados de la etapa uno en rojo y de la dos en azul, numerados como en las tablas), `curva.png`, `sensibilidad.png`, `curva_observabilidad.png`, `observabilidad_actual.png` y `observabilidad_voraz.png` (tramos medidos, deducidos y sin información); de `uoct/figuras_informe.py`: `arquitectura.png` (el diagrama del informe) y, dibujadas desde las tablas, `curva_alfa.png`, `escenarios.png`, `previos_phi.png` y `siniestros.png`.
- `mapa.html` — mapa interactivo (cruces, cámaras de hoy, configuración objetivo y traslados).

</details>

<details>
<summary><b>Datos procesados</b> (<code>data/procesados/</code>, en el repo)</summary>

Lo que usa el modelo, para revisarlo sin correr nada. `run.py` reescribe los tres CSV:

| Archivo | Qué es |
|---|---|
| `inventario_procesado.xlsx` | El inventario de la UOCT depurado por el equipo: 1.037 cámaras, 484 válidas sin duplicados, las sin coordenadas, las incidencias (duplicados, una longitud mal tipeada) y el resumen por comuna |
| `camaras_piloto.csv` | Las 56 cámaras del piloto: columnas del inventario, `en_linea` («Operativa» cuenta como en línea), `nodo` (su cruce de F, corregido por los nombres de sus calles), `metros` desde la coordenada hasta el cruce de F más cercano (`nodo_gps`), `estado` (`coincide`, `corregida` o `sin calce`) y `metros_correccion` entre `nodo_gps` y `nodo` |
| `cruces_F.csv` | Los 531 cruces de F: `nodo` de OSM, `x`/`y` (UTM 19S), `lat`/`lon`, `peso_jerarquia` (veh/día, el w_i provisional), `camaras` y `camaras_en_linea` |
| `camaras_excluidas.csv` | Las que no entran, con su `motivo`: las 2 rotuladas «Santiago» a más de 300 m de la comuna y las 36 dentro de la comuna sin ese rótulo (autopista o comunas vecinas, supuesto S6) |

</details>

<details>
<summary><b>Preprocesamiento</b> (Martín Ramos, <code>preprocesamiento/</code>)</summary>

El primer procesamiento del equipo, con su propia estructura (`scripts/`, `datos/`, `resultados/`) y su `LEEME.md`:

- **paso 0**: las 58 cámaras rotuladas «Santiago», con la incertidumbre que implican los decimales de cada coordenada. C045 «Nataniel Cox - Ñuble» tiene unos 929 m;
- **paso 1**: el grafo de OSM (6.519 nodos, 9.088 arcos) y los 1.011 nodos de semáforo;
- **paso 2**: los **527 cruces consolidados**. Une los semáforos a menos de 25 m entre sí; es el mayor umbral con el que ningún grupo pasa de 50 m de diámetro. Después, cada cámara va a su cruce (`datos/cruces_semaforizados.csv` y `datos/configuracion_actual.csv`).

`run.py` usa esos 527 cruces como sensibilidad del conjunto F (`desde_centroides` en `uoct/grafo.py`): cada centroide va a su nodo más cercano de nuestra red. El resultado es la tabla `sensibilidad_F`.

</details>

<details>
<summary><b>Siniestros de CONASET</b> (<code>data/externos/</code>, fuera del repo)</summary>

    python preprocesamiento/descargar_siniestros.py

Baja la capa «Siniestros individuales» 2020–2025 del portal de datos abiertos de CONASET (servicio `Base_SINIESTROS_2020_2025`, ArcGIS) en una envolvente de la comuna, a `data/externos/conaset_siniestros_2020_2025_bbox_santiago.geojson`, y deja al lado `conaset_siniestros_consulta.json` con la fecha de consulta, el número de registros y el md5. El portal no declara licencia y advierte que la información es «REFERENCIAL», por eso los datos no se versionan (`data/externos/` está en `.gitignore`); en el informe se citan como CONASET, «Siniestros individuales», con la fecha de consulta que queda en la tabla `siniestros_datos`. La ruta la fija `SINIESTROS`, arriba de `run.py`; si el archivo no está, `run.py` lo dice en una línea y sigue sin las tablas de siniestros.

</details>

<details>
<summary><b>Qué hace cada módulo</b></summary>

| Módulo | Qué hace |
|---|---|
| `uoct/datos.py` | Lee el inventario CCTV (hoja «RM») y filtra las cámaras de la comuna, en UTM 19S (EPSG:32719) |
| `uoct/grafo.py` | Red para autos de OSM con 500 m de margen; F = intersecciones a ≤ 50 m de un semáforo; cada cámara a su cruce de F más cercano; `desde_centroides` lleva cruces ya consolidados (los de Martín) a la red |
| `uoct/caso.py` | El caso de estudio armado una vez (red, F, cámaras corregidas, pesos), la vecindad N para un radio y un sentido, los cruces ya cubiertos de cada escenario de cámaras externas (municipales y de autopista) y `resolver`: un escenario de la aplicación de punta a punta (coberturas, traslados, tiempos, gap, plan con las calles y puntos del mapa) |
| `uoct/siniestros.py` | Los siniestros de CONASET contra la cobertura: recorte con la comuna, cada siniestro a su cruce de F más cercano a ≤ 50 m, cuáles caen en cruces cubiertos (y, como sensibilidad, a ≤ R por la red de una cámara) y el ρ de Spearman entre el peso y los siniestros de cada cruce |
| `uoct/figuras_informe.py` | Las figuras del informe: el diagrama de la arquitectura y, desde las tablas de `out/tablas/`, la curva α, los escenarios de 56 y 43 cámaras, la cobertura previa con φ y los siniestros |
| `informe/sincronizar.py` | Lleva las tablas, las figuras y una macro por cifra (`cifras.tex`) al informe en LaTeX; las macros se declaran en su diccionario `CIFRAS` |
| `informe/arquitectura/` | El diagrama interactivo de la arquitectura, para presentaciones: `arquitectura.json` (la fuente, para Archify), `arquitectura.html` y `arquitectura.png`. El del informe lo dibuja `uoct/figuras_informe.py` |
| `uoct/georef.py` | Georreferencia por los nombres de las calles: lleva cada cámara al cruce donde se juntan las dos calles de su nombre |
| `uoct/cobertura.py` | Distancias por la red (sin sentido, o dirigida aguas arriba), vecindades N_i para un radio R, pesos w_i, la cobertura f(X) y la cobertura previa (`cubiertos_por`, `troncales`, `descontar`) |
| `uoct/modelo.py` | MCLP con p cámaras: voraz, exacto (Pyomo + HiGHS, con tope de tiempo, gap y optimalidad), lexicográfico en dos fases (con f ≥ α·f* en la segunda) y curva f*(B) |
| `uoct/transicion.py` | Asignación húngara (qué cámara va a dónde), voraz de a una cámara, qué cámara mueve cada paso y el plan por etapas con el húngaro |
| `uoct/validacion.py` | Validaciones del plan: línea base al azar, cruces físicos (nodos de F cercanos), traslados efectivos y ganancia capturada con otro criterio |
| `uoct/observabilidad.py` | Cuántos flujos de tramo se deducen con las cámaras: red de conservación, tramos identificables (puentes), rango y voraz perezoso |
| `uoct/mapa.py` | El mapa interactivo (folium) de `out/mapa.html` y de la aplicación |
| `uoct/salidas.py` | Tablas, mapas y gráficos del informe, y `out/mapa.html` |
| `app.py` | La aplicación web (Streamlit): solo dibuja lo que devuelve `caso.resolver` |
| `empaquetar.py` | Arma el zip de la entrega |

</details>

<details>
<summary><b>El zip de la entrega</b></summary>

    python empaquetar.py "ruta/al/Informe Final.pdf"

Exige que no haya cambios sin commit y deja en la raíz del repositorio `UOCT-FPS-Grupo1-<commit>.zip`, con `codigo/` (el commit exacto, sin `.venv`, `cache` ni `out`), el informe en PDF y este README. Si se cambia algo después, se hace commit y se vuelve a correr: el nombre del zip cambia con el commit.

</details>

<details>
<summary><b>Parámetros</b> (arriba de <code>run.py</code>)</summary>

- `R_BASE = 300` m y `RADIOS` para la sensibilidad (0 a 400 m). 300 m es una referencia, del orden de los ~305 m en línea recta de Wheeler (2026), que el autor llama «deliberadamente generosos»; 50 y 100 m son el alcance visual que usan Boldt et al. (2026). Ningún trabajo revisado da un radio para observar el tránsito.
- `DELTAS`: ganancia neta mínima (en % del peso total de los cruces) para que el voraz de a una cámara haga un traslado.
- `B_PLAN = 10`: traslados del plan que se dibuja aparte.
- `ETAPAS = [0.5, 0.25]`: aporte mínimo (puntos, valores de `DELTAS`) de las etapas uno y dos del plan por etapas, que parte de la configuración con las fuera de línea reinstaladas; cada etapa termina donde se detiene el voraz de intercambio con ese umbral.
- `SORTEOS = 5000` y `SEMILLA = 1`: la línea base al azar (configuraciones de tantos cruces distintos de F como cámaras, sorteados con semilla fija).
- `CRUCE_FISICO_M = 30` m: nodos de F a esa distancia o menos, encadenados, son un mismo cruce físico (traslados dentro de un cruce y ρ con los nodos agrupados).
- `SENTIDOS`: la distancia aguas arriba (dirigida: una cámara cubre los cruces desde donde se llega a ella) es el caso base; sin sentido, la sensibilidad.
- `LIMITE = 3600` s: tope de HiGHS por MILP, con gap exigido 0. Si llega antes, el resultado es el óptimo; si no, la tabla `tiempos` muestra el gap que quedó.
- `ALFAS` (α de la segunda fase lexicográfica) y `PHIS` (φ: la fracción del peso de un cruce que cubre una cámara externa, municipal o de autopista).
- `SINIESTROS` (ruta del GeoJSON de CONASET), `ANIO_RECIENTE = 2024` (el año que se separa: el último cuyo informe anual de CONASET se consultó) y `MAX_M = 50` m (un siniestro o una cámara externa va a su cruce de F si está a esa distancia o menos).
- Solver: HiGHS (`highspy`) a través de la interfaz `appsi` de Pyomo; es el único que se usa.

</details>

<details>
<summary><b>Datos y supuestos</b></summary>

- **Inventario CCTV de la UOCT** al 31-08-2026 (`data/`): 1.037 cámaras en la RM, 496 con coordenadas (484 válidas y sin duplicados, según el inventario procesado), 58 rotuladas «Santiago». Dos caen a ~1 km fuera de la comuna y se descartan: quedan 56, 43 en línea («Operativa» cuenta como en línea).
- **OpenStreetMap** (descarga del 2026-10-11): red `drive` de la comuna con 500 m de margen y los nodos `highway=traffic_signals` de la comuna.
- **Peso w_i provisional** hasta tener el flujo de la UOCT: la mitad de la suma del tránsito diario medio de la clase de cada calle que llega al cruce. Los valores por clase (autopista o troncal 46.632; primaria 13.022; secundaria o terciaria 5.852; el resto 1.392 veh/día) son los medidos por Shen et al. (2024, *Atmospheric Environment* 335, 120719, Tabla 3) en 10.698 puntos de conteo europeos. La clase sola explica alrededor del 44 % de la varianza del flujo: es un proxy, no una medición.
- Las cámaras fuera de línea se pueden reubicar (supuesto S5 del Informe 1); la línea base se mide con todas y con las en línea.
- **Georreferencia**: cada cámara va primero al cruce de F más cercano a su coordenada; después, si el nombre del inventario («Calle A - Calle B») calza con dos calles de OSM que se juntan a ≤ 400 m, al nodo de ese cruce (o al de F a ≤ 50 m de él). La tabla `georreferencia` cuenta cuántas coinciden, se corrigen o no calzan.
- **Cobertura municipal**: el convenio con la Municipalidad de Santiago da a la UOCT visualización de sus cámaras de seguridad, sin listado ni ubicaciones. El caso base va sin cobertura externa; la municipal entra como sensibilidad (tabla `previos`). Si se obtienen las ubicaciones, basta dejarlas en `data/procesados/camaras_municipales.csv` (columnas `lat`, `lon`) y `run.py` agrega el escenario «ubicaciones reales».
- **Cámaras de autopista** (escenario «autopistas»): las del inventario que están dentro de la comuna sin rótulo de comuna (Autopista Central, trinchera de la Alameda, Túnel Costanera; están en `camaras_excluidas.csv`). Cada una va a su cruce de F más cercano si está a ≤ 50 m y cubre como una cámara del modelo. Miran la autopista y no el cruce, así que el escenario es una cota superior; las dos rotuladas con una comuna vecina no entran.
- **Siniestros**: cada siniestro va a su cruce de F más cercano en línea recta si está a ≤ 50 m (la misma regla de las cámaras externas) y cuenta como cubierto si su cruce lo está. Como sensibilidad, se lleva al nodo más cercano de la red y cuenta como cubierto si una cámara está a ≤ R por la red, aguas arriba. La columna `UBICACION` de CONASET («CRUCE CON SEMAFORO FUNCIONANDO», …) solo describe el lugar: no se usa para asignar.
- **Observabilidad** (Li et al., 2023; Zhuo et al., 2024), con supuestos que la UOCT no ha confirmado:
  - una cámara cuenta sin error el flujo de todos los tramos de su cruce (cada sentido de una calle es un tramo);
  - el flujo se conserva en todos los nodos de la comuna, y el exterior se contrae a un nodo virtual. En la variante «solo F», los nodos que no son cruces semaforizados se tratan como centroides (generan o atraen viajes) y también se contraen al nodo virtual;
  - un tramo sin cámara se deduce si y solo si es un puente de la red sin los tramos medidos. Los tests lo comprueban contra el rango de la matriz de conservación en 300 redes al azar.

</details>

<details>
<summary><b>Captura para las láminas</b></summary>

Con la app desplegada (la primera línea, solo la primera vez):

```
npx playwright install chromium
npx playwright screenshot --viewport-size=1600,900 --wait-for-timeout=15000 https://uoct-camaras-santiago.streamlit.app app.png
```

La dirección `https://uoct-camaras-santiago.streamlit.app/~/+/` abre la app sin la barra de Streamlit Community Cloud; así se tomaron la captura y los GIF de `docs/`, de la app pública en el commit 3e6821b.

</details>
