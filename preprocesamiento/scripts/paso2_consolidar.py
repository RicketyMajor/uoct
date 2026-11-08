# -*- coding: utf-8 -*-
"""
PASO 2 — Consolidar el conjunto candidato F y expresar la configuración actual C
sobre él.

El paso 1 dejó dos cosas por resolver:
  * OSM etiqueta un nodo de semáforo por cada acceso al cruce, así que los 1.011
    nodos no son 1.011 ubicaciones distintas. Hay que agruparlos.
  * Las cámaras quedaron emparejadas al nodo más cercano del grafo, que muchas
    veces es un nodo a mitad de cuadra. Para el modelo, la configuración actual
    tiene que estar expresada sobre el mismo conjunto de ubicaciones candidatas.

Solo usa pandas y numpy, no necesita osmnx ni el entorno virtual.

    python scripts/paso2_consolidar.py

Salidas:
  datos/cruces_semaforizados.csv   conjunto F: un registro por cruce semaforizado
  datos/configuracion_actual.csv   conjunto C: cada cámara sobre su cruce
  resultados/paso2_resumen.txt
"""
from pathlib import Path
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent.parent
# Umbral elegido por criterio geométrico, no a ojo: es el mayor valor con el que
# ningún grupo supera los ~50 m de diámetro, que es lo que mide un cruce real con
# sus accesos. Con umbrales mayores el agrupamiento encadena cruces contiguos
# (a 40 m aparecen grupos de 97 m, más que una cuadra del centro de Santiago).
UMBRAL_CRUCE_M = 25.0
UMBRAL_EN_CRUCE_M = 60.0  # una cámara más cerca que esto se considera instalada en el cruce
UMBRAL_FUERA_SECTOR_M = 500.0

lineas = []
def log(m=""):
    print(m); lineas.append(str(m))

sem = pd.read_csv(BASE / "datos" / "candidatas_semaforos.csv")
cam = pd.read_csv(BASE / "datos" / "camaras_con_nodo.csv")

# Proyección local equirectangular centrada en el sector: el error es inferior al
# 0,1 % en un área de pocos kilómetros, suficiente para agrupar y medir cercanía.
lat0 = float(sem["lat"].mean()); lon0 = float(sem["lon"].mean())
M_LAT = 110_540.0
M_LON = 111_320.0 * np.cos(np.radians(lat0))
def xy(df):
    return (df["lon"].values - lon0) * M_LON, (df["lat"].values - lat0) * M_LAT

log("=" * 70)
log("PASO 2 — Consolidación del conjunto candidato y de la configuración actual")
log("=" * 70)

# ---------------------------------------------------- 1. agrupar nodos en cruces
sx, sy = xy(sem)
n = len(sem)
padre = list(range(n))
def raiz(a):
    while padre[a] != a:
        padre[a] = padre[padre[a]]; a = padre[a]
    return a
d = np.hypot(sx[None, :] - sx[:, None], sy[None, :] - sy[:, None])
for i, j in zip(*np.where(np.triu(d < UMBRAL_CRUCE_M, k=1))):
    ri, rj = raiz(int(i)), raiz(int(j))
    if ri != rj:
        padre[ri] = rj
sem["grupo"] = [raiz(i) for i in range(n)]

cruces = (sem.groupby("grupo")
            .agg(lat=("lat", "mean"), lon=("lon", "mean"),
                 n_nodos=("nodo", "size"), nodos=("nodo", lambda s: "|".join(map(str, s))))
            .reset_index(drop=True))
cruces.insert(0, "id_cruce", ["X%03d" % (i + 1) for i in range(len(cruces))])

# sensibilidad del umbral: cuántos cruces y qué diámetro máximo resulta en cada caso
import collections
log("\nSensibilidad del umbral de agrupamiento:")
log("  umbral | cruces | diámetro máx. del grupo")
for u in [15, 20, 25, 30, 40, 50]:
    padre_u = list(range(n))
    def raiz_u(a):
        while padre_u[a] != a:
            padre_u[a] = padre_u[padre_u[a]]; a = padre_u[a]
        return a
    for i, j in zip(*np.where(np.triu(d < u, k=1))):
        ri, rj = raiz_u(int(i)), raiz_u(int(j))
        if ri != rj:
            padre_u[ri] = rj
    g = [raiz_u(i) for i in range(n)]
    gr = collections.defaultdict(list)
    for i, gi in enumerate(g):
        gr[gi].append(i)
    diam = max(d[np.ix_(v, v)].max() for v in gr.values())
    marca = "  <- elegido" if u == UMBRAL_CRUCE_M else ""
    log(f"  {u:5d} m | {len(set(g)):6d} | {diam:7.0f} m{marca}")

log(f"\nNodos de semáforo en OSM            : {len(sem)}")
log(f"Cruces semaforizados tras agrupar   : {len(cruces)}   <- este es el conjunto F")
log(f"Nodos por cruce (promedio)          : {len(sem)/len(cruces):.2f}")
log(f"Distribución de accesos por cruce   : " +
    ", ".join(f"{k} nodo(s): {v}" for k, v in cruces["n_nodos"].value_counts().sort_index().items()))

# ---------------------------------------------------- 2. cámaras fuera del sector
fuera = cam[cam["dist_snap_m"] > UMBRAL_FUERA_SECTOR_M]
log(f"\nCámaras que caen fuera de la red vial del sector (> {UMBRAL_FUERA_SECTOR_M:.0f} m): {len(fuera)}")
for _, r in fuera.iterrows():
    log(f"  {r['id']}  {str(r['nombre'])[:42]:44} {r['dist_snap_m']:7.1f} m  ({r['lat']}, {r['lon']})")
cam_ok = cam[cam["dist_snap_m"] <= UMBRAL_FUERA_SECTOR_M].copy()
log(f"Cámaras que quedan en el piloto     : {len(cam_ok)}   <- este es el p del modelo")

# ---------------------------------------------------- 3. cada cámara a su cruce
cx, cy = xy(cam_ok)
gx, gy = xy(cruces)
dist = np.hypot(gx[None, :] - cx[:, None], gy[None, :] - cy[:, None])
k = dist.argmin(axis=1)
cam_ok["id_cruce"] = cruces["id_cruce"].values[k]
cam_ok["dist_cruce_m"] = np.round(dist[np.arange(len(k)), k], 1)
cam_ok["en_cruce"] = cam_ok["dist_cruce_m"] <= UMBRAL_EN_CRUCE_M

log(f"\nDistancia de cada cámara al cruce semaforizado más cercano:")
log(f"  mediana {cam_ok['dist_cruce_m'].median():6.1f} m | "
    f"promedio {cam_ok['dist_cruce_m'].mean():6.1f} m | máxima {cam_ok['dist_cruce_m'].max():6.1f} m")
for lim in [30, 60, 100, 200]:
    c = int((cam_ok["dist_cruce_m"] <= lim).sum())
    log(f"  a {lim:3d} m o menos de un cruce semaforizado: {c:2d} de {len(cam_ok)} ({100*c/len(cam_ok):.0f} %)")

lejos = cam_ok[cam_ok["dist_cruce_m"] > 200].sort_values("dist_cruce_m", ascending=False)
if len(lejos):
    log(f"\n  Cámaras a más de 200 m de cualquier cruce semaforizado ({len(lejos)}):")
    for _, r in lejos.iterrows():
        log(f"    {r['id']}  {str(r['nombre'])[:40]:42} {r['dist_cruce_m']:7.1f} m")

# ---------------------------------------------------- 4. redundancia sobre F
ocupacion = cam_ok.groupby("id_cruce").size()
log(f"\nRedundancia medida sobre el conjunto candidato:")
log(f"  Cruces distintos ocupados por al menos una cámara: {len(ocupacion)}")
log(f"  Cruces con 2 o más cámaras                       : {int((ocupacion >= 2).sum())}")
if (ocupacion >= 2).any():
    for cruce, cuenta in ocupacion[ocupacion >= 2].items():
        nombres = " | ".join(str(x)[:32] for x in cam_ok[cam_ok["id_cruce"] == cruce]["nombre"])
        log(f"    {cruce}: {cuenta} cámaras -> {nombres}")

# ---------------------------------------------------- salidas
cruces.to_csv(BASE / "datos" / "cruces_semaforizados.csv", index=False, encoding="utf-8-sig")
cam_ok.to_csv(BASE / "datos" / "configuracion_actual.csv", index=False, encoding="utf-8-sig")
(BASE / "resultados" / "paso2_resumen.txt").write_text("\n".join(lineas), encoding="utf-8")
log(f"\nArchivos: datos/cruces_semaforizados.csv (F) y datos/configuracion_actual.csv (C)")
