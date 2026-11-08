# -*- coding: utf-8 -*-
"""Figura de estado con los números ya consolidados: 527 cruces y 56 cámaras."""
from pathlib import Path
import networkx as nx, pandas as pd, numpy as np
from pyproj import Transformer
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE = Path(__file__).resolve().parent.parent
AZUL, NARANJO = "#2a78d6", "#eb6834"
INK, SEC, MUTED, GRID, SURF = "#0b0b0b", "#52514e", "#898781", "#e1e0d9", "#fcfcfb"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9,
                     "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF})

G = nx.read_graphml(BASE / "resultados" / "grafo_santiago.graphml")
pos = {n: (float(d["x"]), float(d["y"])) for n, d in G.nodes(data=True)}
segs = [(pos[u], pos[v]) for u, v in G.edges() if u in pos and v in pos]

tr = Transformer.from_crs("EPSG:4326", "EPSG:32719", always_xy=True)
cru = pd.read_csv(BASE / "datos" / "cruces_semaforizados.csv")
cam = pd.read_csv(BASE / "datos" / "configuracion_actual.csv")
cru_x, cru_y = tr.transform(cru["lon"].values, cru["lat"].values)
cam_x, cam_y = tr.transform(cam["lon"].values, cam["lat"].values)
on = cam["en_linea"].values.astype(bool)

from matplotlib.collections import LineCollection
fig, ax = plt.subplots(figsize=(7.2, 7.2), dpi=190)
ax.add_collection(LineCollection(segs, colors=GRID, linewidths=0.35, zorder=1))
ax.scatter(cru_x, cru_y, s=7, c="#eda100", alpha=0.85, zorder=2,
           label=f"Cruces semaforizados (n={len(cru)})")
ax.scatter(np.array(cam_x)[on], np.array(cam_y)[on], s=34, c=AZUL, marker="o",
           edgecolors=SURF, linewidths=0.7, zorder=4, label=f"Cámara en línea (n={int(on.sum())})")
ax.scatter(np.array(cam_x)[~on], np.array(cam_y)[~on], s=46, c=NARANJO, marker="X",
           edgecolors=SURF, linewidths=0.7, zorder=4, label=f"Cámara fuera de línea (n={int((~on).sum())})")
ax.set_aspect("equal"); ax.autoscale_view(); ax.axis("off")
ax.legend(frameon=False, fontsize=8.5, labelcolor=SEC, loc="upper left",
          scatterpoints=1, handletextpad=0.4)
ax.set_title("Cobertura actual: 54 de 527 cruces semaforizados tienen cámara (10,2 %)",
             fontsize=10.5, color=INK, loc="left", pad=8)
fig.text(0.01, 0.01, "Comuna de Santiago · elaboración propia sobre OpenStreetMap e inventario CCTV de la UOCT (31-08-2026).",
         fontsize=7, color=MUTED)
fig.savefig(BASE / "resultados" / "fig_estado_coaching.png", bbox_inches="tight")
print("figura lista:", (BASE / "resultados" / "fig_estado_coaching.png"))
