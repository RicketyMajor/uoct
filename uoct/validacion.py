"""Validaciones del plan: la línea base al azar, los cruces físicos (nodos de F que son un mismo cruce),
cuántos traslados cambian de verdad de cruce y la parte de la ganancia que un plan captura con otro criterio."""
import random
from collections import Counter

import networkx as nx
import numpy as np
from scipy.spatial import cKDTree

from .cobertura import cobertura


def azar(N, w, F, p, sorteos, semilla):
    """Cobertura de `sorteos` configuraciones de p cruces distintos de F elegidos al azar, con semilla fija:
    la referencia de una ubicación sin criterio."""
    rnd = random.Random(semilla)
    return [cobertura(rnd.sample(F, p), N, w) for _ in range(sorteos)]


def resumen_azar(valores, actual):
    """Media, percentiles 5 y 95 y cuántos sorteos quedan por debajo de la cobertura `actual`."""
    p5, p95 = np.percentile(valores, [5, 95])
    return {"media": float(np.mean(valores)), "p5": float(p5), "p95": float(p95),
            "superados": int(sum(v < actual for v in valores))}


def grupos(G, F, metros=30):
    """Cruces físicos: los nodos de F a ≤ `metros` en línea recta quedan en el mismo grupo, también por
    encadenamiento (OpenStreetMap parte un cruce ancho en varios nodos). Devuelve {nodo: grupo}, con el
    menor nodo de cada grupo como su nombre."""
    xy = [(G.nodes[j]["x"], G.nodes[j]["y"]) for j in F]
    H = nx.Graph()
    H.add_nodes_from(range(len(F)))
    H.add_edges_from(cKDTree(xy).query_pairs(metros))
    grupo = {}
    for comp in nx.connected_components(H):
        nombre = min(F[k] for k in comp)
        grupo.update({F[k]: nombre for k in comp})
    return grupo


def mismo_cruce(plan, grupo):
    """Traslados (origen, destino, …) cuyos dos extremos son el mismo cruce físico."""
    return sum(grupo[o] == grupo[d] for o, d, *_ in plan)


def efectivos(antes, despues, grupo):
    """Cámaras que tienen que cambiar de cruce físico para pasar de `antes` a `despues` (un nodo por
    cámara): las cámaras menos Σ_g min(cámaras de antes en g, cámaras de después en g)."""
    a, b = Counter(grupo[n] for n in antes), Counter(grupo[n] for n in despues)
    return len(antes) - sum(min(k, b[g]) for g, k in a.items())


def por_grupo(valores, grupo, agregar):
    """{grupo: agregar(valores de sus nodos)}; p. ej. max para el peso y sum para los siniestros."""
    juntos = {}
    for n, v in valores.items():
        juntos.setdefault(grupo[n], []).append(v)
    return {g: agregar(v) for g, v in juntos.items()}


def captura(actual, plan, optimo):
    """Parte de la ganancia alcanzable con un criterio que captura un plan: (plan − actual) / (óptimo − actual)."""
    return (plan - actual) / (optimo - actual) if optimo != actual else float("nan")
