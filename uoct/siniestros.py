"""Siniestros de tránsito de CONASET contra la cobertura del modelo.

Fuente: CONASET, «Siniestros individuales» 2020–2025 (preprocesamiento/descargar_siniestros.py). Cada
siniestro trae un punto, que CONASET obtiene de la dirección o del cruce informado. Sirven para contrastar
la regla de pesos con un dato operacional: cuántos siniestros caen en cruces que las cámaras ven y si el
peso por jerarquía de cada cruce se ordena como sus siniestros (Spearman).

Asignación (el criterio principal): cada siniestro va a su cruce de F más cercano en línea recta si está a
≤ 50 m, la misma regla con que se ubican las cámaras externas; está cubierto si su cruce lo está, con la
regla del modelo. Sensibilidad: el siniestro en su nodo más cercano de la red, cubierto si una cámara está
a ≤ R por la red (aguas arriba), como los cruces. La columna UBICACION («CRUCE CON SEMAFORO FUNCIONANDO»,
…) solo describe el lugar; no se usa para asignar."""
import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.stats import spearmanr

from .cobertura import cubiertos_por

CAMPOS = {"AÑO": "anio", "UBICACION": "ubicacion", "FALLECIDOS": "fallecidos", "TOTAL_LESI": "lesionados"}
SEMAFORO = "CRUCE CON SEMAFORO FUNCIONANDO"


def leer(ruta, poligono, crs):
    """Los siniestros del GeoJSON de CONASET que caen dentro del polígono (dado en crs), con su año, el
    tipo de lugar, si hubo lesionados o fallecidos y si CONASET lo anota en un cruce con semáforo."""
    s = gpd.read_file(ruta)[[*CAMPOS, "geometry"]].rename(columns=CAMPOS).to_crs(crs)
    s = s[s.within(poligono)].reset_index(drop=True)
    s["anio"] = s["anio"].astype(int)
    s["con_victimas"] = (s["fallecidos"].fillna(0) + s["lesionados"].fillna(0)) > 0
    s["semaforo"] = s["ubicacion"].fillna("").str.contains(SEMAFORO, regex=False)
    return s


def _xy(G, nodos):
    return [(G.nodes[n]["x"], G.nodes[n]["y"]) for n in nodos]


def a_cruces(G, F, s, max_m=50):
    """El cruce de F más cercano a cada siniestro, en línea recta; None si está a más de max_m."""
    d, k = cKDTree(_xy(G, F)).query(np.c_[s.geometry.x, s.geometry.y])
    return pd.Series([F[a] if m <= max_m else None for a, m in zip(k, d)], index=s.index, dtype=object)


def por_cruce(cruce, F):
    """Siniestros asignados a cada cruce de F (0 si ninguno)."""
    n = cruce.dropna().value_counts()
    return {i: int(n.get(i, 0)) for i in F}


def cubiertos(cruce, N, X):
    """True si el siniestro está en un cruce que alguna cámara de X ve (la regla del modelo)."""
    vistos = cubiertos_por(N, X)
    return cruce.map(lambda i: i in vistos).astype(bool)


def cubiertos_red(G, s, X, R, dirigida=True):
    """Sensibilidad: True si el nodo de la red más cercano al siniestro está a ≤ R por la red de una
    cámara de X (dirigida: desde el siniestro hacia la cámara, como los cruces aguas arriba)."""
    nodos = list(G.nodes)
    _, k = cKDTree(_xy(G, nodos)).query(np.c_[s.geometry.x, s.geometry.y])
    H = G.reverse(copy=False) if dirigida else G.to_undirected(as_view=True)
    vistos = set()
    for j in set(X):
        vistos |= set(nx.single_source_dijkstra_path_length(H, j, cutoff=R, weight="length"))
    return pd.Series([nodos[a] in vistos for a in k], index=s.index)


def spearman(w, conteo):
    """ρ de Spearman (y su p-valor) entre el peso de cada cruce de w y sus siniestros."""
    F = list(w)
    r = spearmanr([w[i] for i in F], [conteo[i] for i in F])
    return float(r.statistic), float(r.pvalue)


def texto_p(p):
    """El p-valor para una tabla: «< 0,001» o con tres decimales y coma."""
    return "< 0,001" if p < 0.001 else f"{p:.3f}".replace(".", ",")
