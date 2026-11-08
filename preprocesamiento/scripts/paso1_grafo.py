# -*- coding: utf-8 -*-
"""
PASO 1 — Construcción del grafo vial del sector piloto y georreferenciación
de las cámaras sobre él.

CORRER EN WINDOWS (necesita internet para consultar OpenStreetMap):
    pip install osmnx matplotlib pandas
    python scripts/paso1_grafo.py

Cambios respecto de la primera versión:
  * El grafo se descarga SIN simplificar y se simplifica después conservando los
    nodos etiquetados (node_attrs_include=["highway"]). La simplificación por
    defecto disuelve los nodos de semáforo que están a mitad de cuadra, antes de
    la línea de parada, y por eso aparecían solo 6.
  * El emparejamiento cámara->nodo se hace sobre el grafo YA PROYECTADO. Así las
    distancias salen en metros y no hace falta scikit-learn.
  * Se generan dos conjuntos candidatos: los semáforos de OSM y, como respaldo,
    las intersecciones reales de la red.

Salidas:
  resultados/grafo_santiago.graphml          grafo proyectado
  datos/camaras_con_nodo.csv                 cada cámara con su nodo y distancia de ajuste
  datos/candidatas_semaforos.csv             conjunto F segun OSM
  datos/candidatas_intersecciones.csv        conjunto F de respaldo (intersecciones reales)
  resultados/fig_paso1_verificacion.png      mapa de verificación
  resultados/paso1_resumen.txt               resumen numérico
"""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import osmnx as ox

BASE = Path(__file__).resolve().parent.parent
CAMARAS = BASE / "datos" / "camaras_santiago.csv"
LUGAR = "Santiago, Provincia de Santiago, Región Metropolitana, Chile"
MARGEN_GRADOS = 0.005
SNAP_SOSPECHOSO_M = 100

lineas = []
def log(msg=""):
    print(msg)
    lineas.append(str(msg))

log("=" * 70)
log("PASO 1 — Grafo vial del sector piloto y georreferenciación de cámaras")
log("=" * 70)

# ----------------------------------------------------------------- cámaras
if not CAMARAS.exists():
    sys.exit(f"No encuentro {CAMARAS}. Corre antes scripts/paso0_preparar_camaras.py")
cam = pd.read_csv(CAMARAS)
log(f"Cámaras cargadas: {len(cam)}  ({int(cam['en_linea'].sum())} en línea)")

# ----------------------------------------------------------------- grafo
log("\nDescargando la red vial desde OpenStreetMap (sin simplificar)...")
try:
    G_raw = ox.graph_from_place(LUGAR, network_type="drive", simplify=False)
    log(f"  Grafo obtenido por nombre de lugar: {LUGAR}")
except Exception as e:
    log(f"  No se pudo resolver el nombre del lugar ({type(e).__name__}). Plan B: caja delimitadora.")
    G_raw = ox.graph_from_bbox(
        (cam["lon"].min() - MARGEN_GRADOS, cam["lat"].min() - MARGEN_GRADOS,
         cam["lon"].max() + MARGEN_GRADOS, cam["lat"].max() + MARGEN_GRADOS),
        network_type="drive", simplify=False)

sem_raw = [n for n, d in G_raw.nodes(data=True) if d.get("highway") == "traffic_signals"]
log(f"  Sin simplificar : {G_raw.number_of_nodes():,} nodos | semáforos etiquetados: {len(sem_raw)}")

G = ox.simplify_graph(G_raw, node_attrs_include=["highway"])
semaforos = [n for n, d in G.nodes(data=True) if d.get("highway") == "traffic_signals"]
log(f"  Simplificado    : {G.number_of_nodes():,} nodos | {G.number_of_edges():,} arcos | "
    f"semáforos conservados: {len(semaforos)}")

# ----------------------------------------------------------------- conjuntos candidatos
conteo_calles = ox.stats.count_streets_per_node(G)
intersecciones = [n for n, c in conteo_calles.items() if c >= 3]
log(f"\nConjuntos candidatos para ubicar cámaras:")
log(f"  F1 — semáforos etiquetados en OSM      : {len(semaforos)}")
log(f"  F2 — intersecciones reales (>=3 calles): {len(intersecciones)}")
if len(semaforos) < 0.2 * len(intersecciones):
    log("  OBSERVACIÓN: OSM tiene muy pocos semáforos mapeados para este sector en")
    log("  relación con el número de intersecciones. El supuesto S2 del informe no se")
    log("  puede operacionalizar solo con datos abiertos: hay que pedirle a la UOCT el")
    log("  catastro de intersecciones semaforizadas. Mientras tanto se trabaja con F2,")
    log("  dejándolo declarado como aproximación.")

# --------------------------------------------- ¿cuántos cruces semaforizados son?
# OSM suele etiquetar un nodo de semáforo por cada acceso a la intersección, de modo
# que un mismo cruce puede aparecer 2, 3 o 4 veces. Se agrupan los nodos cercanos
# para estimar cuántas intersecciones semaforizadas distintas hay realmente.
UMBRAL_CRUCE_M = 40.0

def agrupar_cercanos(xs, ys, umbral):
    """Union-find simple sobre distancias euclidianas en metros."""
    n = len(xs)
    padre = list(range(n))
    def raiz(a):
        while padre[a] != a:
            padre[a] = padre[padre[a]]
            a = padre[a]
        return a
    d = np.hypot(np.array(xs)[None, :] - np.array(xs)[:, None],
                 np.array(ys)[None, :] - np.array(ys)[:, None])
    for i, j in zip(*np.where(np.triu(d < umbral, k=1))):
        ri, rj = raiz(int(i)), raiz(int(j))
        if ri != rj:
            padre[ri] = rj
    return len({raiz(i) for i in range(n)})

if semaforos:
    sem_pts = gpd.GeoSeries(
        gpd.points_from_xy([G.nodes[n]["x"] for n in semaforos],
                           [G.nodes[n]["y"] for n in semaforos]),
        crs="EPSG:4326").to_crs(32719)
    cruces = agrupar_cercanos(sem_pts.x.values, sem_pts.y.values, UMBRAL_CRUCE_M)
    log(f"\n  Nodos de semáforo en OSM: {len(semaforos)}")
    log(f"  Cruces semaforizados distintos (agrupando a menos de {UMBRAL_CRUCE_M:.0f} m): {cruces}")
    log(f"  Razón nodos por cruce: {len(semaforos)/cruces:.2f}")
    log("  Este es el número a contrastar con el catastro de la UOCT: si ellos reportan")
    log("  una cantidad parecida de cruces semaforizados para la comuna, OSM sirve como")
    log("  fuente de F; si difiere mucho, hay que pedirles el catastro.")

# ----------------------------------------------------------------- proyección
log("\nProyectando el grafo a coordenadas métricas...")
Gp = ox.project_graph(G)
crs = Gp.graph["crs"]
log(f"  Sistema de referencia: {crs}")
log("  (se espera UTM 19S / EPSG:32719 para la latitud de Santiago)")

# ----------------------------------------------------------------- snap sobre el grafo proyectado
log("\nAsociando cada cámara a su nodo más cercano (sobre el grafo proyectado)...")
pts = gpd.GeoSeries(gpd.points_from_xy(cam["lon"], cam["lat"]), crs="EPSG:4326").to_crs(crs)
try:
    nodo, dist = ox.distance.nearest_nodes(Gp, X=pts.x.values, Y=pts.y.values, return_dist=True)
except ImportError:
    # Plan B sin scipy: fuerza bruta con numpy. Son 58 x ~6.500 distancias, es instantáneo.
    log("  (scipy no está instalado; se usa el cálculo directo con numpy)")
    ids = list(Gp.nodes)
    nx_ = np.array([Gp.nodes[n]["x"] for n in ids])
    ny_ = np.array([Gp.nodes[n]["y"] for n in ids])
    d = np.hypot(nx_[None, :] - pts.x.values[:, None], ny_[None, :] - pts.y.values[:, None])
    k = d.argmin(axis=1)
    nodo = [ids[i] for i in k]
    dist = d[np.arange(len(k)), k]
cam["nodo"] = nodo
cam["dist_snap_m"] = [round(float(d_), 1) for d_ in dist]

log(f"  Distancia cámara->nodo: mediana {cam['dist_snap_m'].median():.1f} m | "
    f"máxima {cam['dist_snap_m'].max():.1f} m")
lejanas = cam[cam["dist_snap_m"] > SNAP_SOSPECHOSO_M]
if len(lejanas):
    log(f"  Cámaras a más de {SNAP_SOSPECHOSO_M} m de cualquier nodo (revisar su coordenada):")
    for _, r in lejanas.iterrows():
        log(f"    {r['id']}  {str(r['nombre'])[:38]:40} {r['dist_snap_m']:7.1f} m")

dup = cam[cam["nodo"].duplicated(keep=False)].sort_values("nodo")
log(f"\n  Cámaras que comparten nodo con otra: {len(dup)}")
if len(dup):
    log("  (redundancia medida sobre la red, no por distancia en línea recta)")
    for nodo_id, g in dup.groupby("nodo"):
        nombres = " | ".join(str(x)[:30] for x in g["nombre"])
        log(f"    nodo {nodo_id}: {len(g)} cámaras -> {nombres}")

log(f"\n  Cámaras sobre un nodo con semáforo etiquetado: {int(cam['nodo'].isin(semaforos).sum())} de {len(cam)}")
log(f"  Cámaras sobre una intersección real          : {int(cam['nodo'].isin(intersecciones).sum())} de {len(cam)}")

# ----------------------------------------------------------------- salidas
(BASE / "resultados").mkdir(exist_ok=True)
ox.save_graphml(Gp, filepath=BASE / "resultados" / "grafo_santiago.graphml")
cam.to_csv(BASE / "datos" / "camaras_con_nodo.csv", index=False, encoding="utf-8-sig")

def guardar_nodos(nodos, archivo):
    pd.DataFrame({
        "nodo": nodos,
        "lat": [G.nodes[n]["y"] for n in nodos],
        "lon": [G.nodes[n]["x"] for n in nodos],
        "calles": [conteo_calles.get(n, 0) for n in nodos],
    }).to_csv(BASE / "datos" / archivo, index=False, encoding="utf-8-sig")

guardar_nodos(semaforos, "candidatas_semaforos.csv")
guardar_nodos(intersecciones, "candidatas_intersecciones.csv")

# ----------------------------------------------------------------- figura
fig, ax = ox.plot_graph(Gp, node_size=0, edge_linewidth=0.3, edge_color="#c3c2b7",
                        bgcolor="#fcfcfb", show=False, close=False, figsize=(9, 9))
if semaforos:
    sp = gpd.GeoSeries(gpd.points_from_xy([G.nodes[n]["x"] for n in semaforos],
                                          [G.nodes[n]["y"] for n in semaforos]),
                       crs="EPSG:4326").to_crs(crs)
    ax.scatter(sp.x, sp.y, s=10, c="#eda100", label=f"Semáforos en OSM (n={len(semaforos)})", zorder=3)
ax.scatter(pts.x, pts.y, s=30, c="#2a78d6", edgecolors="#fcfcfb", linewidths=0.6,
           label=f"Cámaras UOCT (n={len(cam)})", zorder=4)
ax.legend(frameon=False, fontsize=9, labelcolor="#52514e", loc="upper left")
ax.set_title("Paso 1: red vial, semáforos y cámaras del sector piloto",
             color="#0b0b0b", fontsize=12, loc="left")
fig.savefig(BASE / "resultados" / "fig_paso1_verificacion.png", dpi=180, bbox_inches="tight")

(BASE / "resultados" / "paso1_resumen.txt").write_text("\n".join(lineas), encoding="utf-8")

log("\n" + "=" * 70)
log("Listo. Revisa resultados/fig_paso1_verificacion.png: los puntos azules deben")
log("caer sobre calles reales. Uno en medio de una manzana significa coordenada mala.")
log("=" * 70)
