# Proyecto — Redistribución de cámaras UOCT

Estructura:

    datos/        entradas y resultados intermedios en CSV
    scripts/      el código, numerado por paso
    resultados/   grafo, figuras y resúmenes

## Entorno virtual (hacerlo una sola vez)

Desde PowerShell, parado en esta carpeta:

    python -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install --upgrade pip
    pip install -r requirements.txt

Si PowerShell bloquea la activación con "running scripts is disabled on this
system", habilitarlo solo para esa ventana y volver a activar:

    Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass

El entorno está activo cuando el prompt parte con `(.venv)`. En las sesiones
siguientes basta con activarlo, no hay que volver a crearlo ni reinstalar.

La carpeta `cache/` guarda las respuestas de OpenStreetMap, así que las
reejecuciones del paso 1 no vuelven a descargar la red.

## Paso 0 — Preparar las cámaras  (ya ejecutado)

    python scripts/paso0_preparar_camaras.py

Lee `../data/Inventario_CCTV_RM_Actualizado_31-08-2026.xlsx`, aplica la limpieza
documentada en la propuesta y genera `datos/camaras_santiago.csv`: 58 cámaras de
la comuna de Santiago (44 en línea, 14 fuera de línea), cada una con la
incertidumbre implícita de su coordenada.

Pendiente de decidir: C045 "Nataniel Cox - Ñuble" tiene la longitud con dos
decimales, es decir unos 929 m de incertidumbre, más que el alcance de cobertura
que vamos a modelar. O se pide con más precisión a la UOCT o se excluye del
piloto dejándolo declarado.

## Paso 1 — Grafo vial y georreferenciación  (POR CORRER EN WINDOWS)

Necesita internet para consultar OpenStreetMap:

    pip install osmnx matplotlib pandas
    python scripts/paso1_grafo.py

Genera el grafo del sector, el conjunto candidato F (intersecciones
semaforizadas), la asociación de cada cámara a su nodo, y una figura de
verificación.

## Qué revisar cuando termine el paso 1

1. `resultados/fig_paso1_verificacion.png`: los puntos azules deben caer sobre
   calles reales. Uno en medio de una manzana significa coordenada mala.
2. El sistema de referencia que imprime debe ser EPSG:32719 (UTM 19S).
3. Cuántos semáforos encontró en OSM. Si son muchos menos que las cámaras
   instaladas, el mapeo de OSM está incompleto y hay que pedirle el catastro de
   semáforos a la UOCT antes de fijar F.
4. Cuántas cámaras caen sobre un nodo ya ocupado por otra: esas son la
   redundancia que describe el informe, ahora medida sobre la red.
