# UOCT — Redistribución de cámaras CCTV (Grafos y Algoritmos, UDP)

Prototipo del proyecto semestral: ¿dónde deberían estar las cámaras de la UOCT en la comuna de Santiago y cómo se llega ahí desde donde están hoy?

## Correr

    python -m venv .venv
    .venv/Scripts/python -m pip install -r requirements.txt
    .venv/Scripts/python -m pytest
    .venv/Scripts/python run.py

`run.py` escribe en `out/` (no va al repo):

- `tablas/` — cada tabla en `.csv` y en `.tex` (para `\input` en el informe): `control` (contraste con el Estado del proyecto), `sensibilidad` (radio, peso y sentido: aguas arriba, el caso base, y sin sentido, la sensibilidad), `curva` (cobertura óptima con a lo más B traslados), `traslados` (plan de la transición lexicográfica), `traslados_B10` (plan con 10 traslados), `intercambio` (voraz de a una cámara según el umbral δ), `red_observabilidad` (tramos, nodos y rango completo de las dos variantes), `observabilidad` (cuánto se deduce con cada configuración, con y sin centroides), `curva_observabilidad` (rango del voraz de observabilidad según las cámaras), `sensibilidad_F` (el caso base frente a los cruces consolidados de Martín), `georreferencia` y `georreferencia_corregidas` (cámaras cuyo cruce coincide, se corrige o no calza con los nombres de sus calles), `escenario_43` (las 56 cámaras frente a solo las 43 en línea: actual, voraz, óptimo, traslados, segundos y gap), `alfa` (traslados mínimos exigiendo f ≥ α·f*, con α = 1; 0,99; 0,95 y 0,85, para 56 y 43 cámaras), `previos` (cobertura previa de las cámaras municipales: escenarios «ninguno» y «vías estratégicas» con φ = 0,5 y 1; `previos_camaras.csv` lista los cruces ya vistos de donde sale una cámara), `tiempos` (segundos de cada procedimiento y, en los MILP, el gap y si se probó el óptimo) y `tiempos_maquina` (procesador y versiones).
- `figuras/` — `estado.png`, `transicion.png`, `transicion_B10.png`, `curva.png`, `sensibilidad.png`, `curva_observabilidad.png`, `observabilidad_actual.png` y `observabilidad_voraz.png` (tramos medidos, deducidos y sin información).
- `mapa.html` — mapa interactivo (cruces, cámaras de hoy, configuración objetivo y traslados).

`python run.py --descargar` vuelve a bajar la red y los semáforos de OpenStreetMap. Sin esa opción se usa la copia de `data/`, para que todo el grupo corra sobre la misma red.

## Datos procesados (`data/procesados/`, en el repo)

Lo que usa el modelo, para revisarlo sin correr nada. `run.py` reescribe los tres CSV:

| Archivo | Qué es |
|---|---|
| `inventario_procesado.xlsx` | El inventario de la UOCT depurado por el equipo: 1.037 cámaras, 484 válidas sin duplicados, las sin coordenadas, las incidencias (duplicados, una longitud mal tipeada) y el resumen por comuna |
| `camaras_piloto.csv` | Las 56 cámaras del piloto: columnas del inventario, `en_linea` («Operativa» cuenta como en línea), `nodo` (su cruce de F, corregido por los nombres de sus calles), `metros` desde la coordenada hasta el cruce de F más cercano (`nodo_gps`), `estado` (`coincide`, `corregida` o `sin calce`) y `metros_correccion` entre `nodo_gps` y `nodo` |
| `cruces_F.csv` | Los 531 cruces de F: `nodo` de OSM, `x`/`y` (UTM 19S), `lat`/`lon`, `peso_jerarquia` (veh/día, el w_i provisional), `camaras` y `camaras_en_linea` |
| `camaras_excluidas.csv` | Las que no entran, con su `motivo`: las 2 rotuladas «Santiago» a más de 300 m de la comuna y las 36 dentro de la comuna sin ese rótulo (autopista o comunas vecinas, supuesto S6) |

## Preprocesamiento (Martín Ramos, `preprocesamiento/`)

El primer procesamiento del equipo, con su propia estructura (`scripts/`, `datos/`, `resultados/`) y su `LEEME.md`:

- **paso 0**: las 58 cámaras rotuladas «Santiago», con la incertidumbre que implican los decimales de cada coordenada. C045 «Nataniel Cox - Ñuble» tiene unos 929 m;
- **paso 1**: el grafo de OSM (6.519 nodos, 9.088 arcos) y los 1.011 nodos de semáforo;
- **paso 2**: los **527 cruces consolidados**. Une los semáforos a menos de 25 m entre sí; es el mayor umbral con el que ningún grupo pasa de 50 m de diámetro. Después, cada cámara va a su cruce (`datos/cruces_semaforizados.csv` y `datos/configuracion_actual.csv`).

`run.py` usa esos 527 cruces como sensibilidad del conjunto F (`desde_centroides` en `uoct/grafo.py`): cada centroide va a su nodo más cercano de nuestra red. El resultado es la tabla `sensibilidad_F`.

## Qué hace cada módulo

| Módulo | Qué hace |
|---|---|
| `uoct/datos.py` | Lee el inventario CCTV (hoja «RM») y filtra las cámaras de la comuna, en UTM 19S (EPSG:32719) |
| `uoct/grafo.py` | Red para autos de OSM con 500 m de margen; F = intersecciones a ≤ 50 m de un semáforo; cada cámara a su cruce de F más cercano; `desde_centroides` lleva cruces ya consolidados (los de Martín) a la red |
| `uoct/caso.py` | El caso de estudio armado una vez (red, F, cámaras corregidas, pesos), la vecindad N para un radio y un sentido, y los cruces ya cubiertos de cada escenario municipal |
| `uoct/georef.py` | Georreferencia por los nombres de las calles: lleva cada cámara al cruce donde se juntan las dos calles de su nombre |
| `uoct/cobertura.py` | Distancias por la red (sin sentido, o dirigida aguas arriba), vecindades N_i para un radio R, pesos w_i, la cobertura f(X) y la cobertura previa (`cubiertos_por`, `troncales`, `descontar`) |
| `uoct/modelo.py` | MCLP con p cámaras: voraz, exacto (Pyomo + HiGHS, con tope de tiempo, gap y optimalidad), lexicográfico en dos fases (con f ≥ α·f* en la segunda) y curva f*(B) |
| `uoct/transicion.py` | Asignación húngara (qué cámara va a dónde) y voraz de a una cámara |
| `uoct/observabilidad.py` | Cuántos flujos de tramo se deducen con las cámaras: red de conservación, tramos identificables (puentes), rango y voraz perezoso |
| `uoct/salidas.py` | Tablas, mapas, gráficos y mapa HTML |

## Parámetros (arriba de `run.py`)

- `R_BASE = 300` m y `RADIOS` para la sensibilidad (0 a 400 m). 300 m es una referencia, del orden de los ~305 m en línea recta de Wheeler (2026), que el autor llama «deliberadamente generosos»; 50 y 100 m son el alcance visual que usan Boldt et al. (2026). Ningún trabajo revisado da un radio para observar el tránsito.
- `DELTAS`: ganancia neta mínima (en % del peso total de los cruces) para que el voraz de a una cámara haga un traslado.
- `B_PLAN = 10`: traslados del plan que se dibuja aparte.
- `SENTIDOS`: la distancia aguas arriba (dirigida: una cámara cubre los cruces desde donde se llega a ella) es el caso base; sin sentido, la sensibilidad.
- `LIMITE = 3600` s: tope de HiGHS por MILP, con gap exigido 0. Si llega antes, el resultado es el óptimo; si no, la tabla `tiempos` muestra el gap que quedó.
- `ALFAS` (α de la segunda fase lexicográfica) y `PHIS` (φ: la fracción del peso de un cruce que cubre una cámara municipal).
- Solver: HiGHS (`highspy`) a través de la interfaz `appsi` de Pyomo; es el único que se usa.

## Datos y supuestos

- **Inventario CCTV de la UOCT** al 31-08-2026 (`data/`): 1.037 cámaras en la RM, 496 con coordenadas (484 válidas y sin duplicados, según el inventario procesado), 58 rotuladas «Santiago». Dos caen a ~1 km fuera de la comuna y se descartan: quedan 56, 43 en línea («Operativa» cuenta como en línea).
- **OpenStreetMap** (descarga del 2026-10-11): red `drive` de la comuna con 500 m de margen y los nodos `highway=traffic_signals` de la comuna.
- **Peso w_i provisional** hasta tener el flujo de la UOCT: la mitad de la suma del tránsito diario medio de la clase de cada calle que llega al cruce. Los valores por clase (autopista o troncal 46.632; primaria 13.022; secundaria o terciaria 5.852; el resto 1.392 veh/día) son los medidos por Shen et al. (2024, *Atmospheric Environment* 335, 120719, Tabla 3) en 10.698 puntos de conteo europeos. La clase sola explica alrededor del 44 % de la varianza del flujo: es un proxy, no una medición.
- Las cámaras fuera de línea se pueden reubicar (supuesto S5 del Informe 1); la línea base se mide con todas y con las en línea.
- **Georreferencia**: cada cámara va primero al cruce de F más cercano a su coordenada; después, si el nombre del inventario («Calle A - Calle B») calza con dos calles de OSM que se juntan a ≤ 400 m, al nodo de ese cruce (o al de F a ≤ 50 m de él). La tabla `georreferencia` cuenta cuántas coinciden, se corrigen o no calzan.
- **Cobertura municipal**: el convenio con la Municipalidad de Santiago da a la UOCT visualización de sus cámaras de seguridad, sin listado ni ubicaciones. El caso base va sin cobertura externa; la municipal entra como sensibilidad (tabla `previos`). Si se obtienen las ubicaciones, basta dejarlas en `data/procesados/camaras_municipales.csv` (columnas `lat`, `lon`) y `run.py` agrega el escenario «ubicaciones reales».
- **Observabilidad** (Li et al., 2023; Zhuo et al., 2024), con supuestos que la UOCT no ha confirmado:
  - una cámara cuenta sin error el flujo de todos los tramos de su cruce (cada sentido de una calle es un tramo);
  - el flujo se conserva en todos los nodos de la comuna, y el exterior se contrae a un nodo virtual. En la variante «solo F», los nodos que no son cruces semaforizados se tratan como centroides (generan o atraen viajes) y también se contraen al nodo virtual;
  - un tramo sin cámara se deduce si y solo si es un puente de la red sin los tramos medidos. Los tests lo comprueban contra el rango de la matriz de conservación en 300 redes al azar.
