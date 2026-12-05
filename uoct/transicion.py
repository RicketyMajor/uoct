"""La transición: qué cámara va a dónde (húngaro) y el voraz de a una cámara."""
from collections import Counter

import networkx as nx
import numpy as np
from scipy.optimize import linear_sum_assignment

from .cobertura import cobertura, cubre_desde


def por_mover(nodos_camaras, X):
    """Cámaras que pueden moverse (por su nodo actual): las que quedan fuera de X y,
    si un cruce de X tiene varias, todas menos una."""
    vistos, salen = set(), []
    for n in nodos_camaras:
        if n in X and n not in vistos:
            vistos.add(n)
        else:
            salen.append(n)
    return salen


def por_mover_indices(nodos_camaras, X):
    """Lo mismo que por_mover, pero con la posición de cada cámara en nodos_camaras (para su nombre
    en el inventario): en un cruce de X con varias, se queda la primera."""
    vistos, salen = set(), []
    for a, n in enumerate(nodos_camaras):
        if n in X and n not in vistos:
            vistos.add(n)
        else:
            salen.append(a)
    return salen


def indices_plan(origenes, plan):
    """La posición en `origenes` de la cámara de cada traslado del húngaro. Dos cámaras en un mismo
    nodo tienen el mismo costo: se toma la primera que no se ha usado."""
    usados, idx = set(), []
    for o, *_ in plan:
        a = next(a for a, n in enumerate(origenes) if n == o and a not in usados)
        usados.add(a)
        idx.append(a)
    return idx


def aplicar(nodos_camaras, plan):
    """Los nodos de las cámaras después de los traslados (o, d, …) del plan: uno por cámara."""
    X = list(nodos_camaras)
    for o, d, *_ in plan:
        X[X.index(o)] = d
    return X


def metros(G, o, d):
    """Distancia por la red entre dos nodos, sin sentido de tránsito, como en el húngaro."""
    return float(nx.shortest_path_length(G.to_undirected(as_view=True), o, d, weight="length"))


def hungaro(G, origenes, destinos):
    """Asignación de costo mínimo (Kuhn, 1955) entre cámaras por mover y ubicaciones nuevas.
    Con un costo fijo por traslado, el número de traslados no depende de la asignación:
    la distancia por la red solo decide qué cámara va a cada lugar."""
    H = G.to_undirected(as_view=True)
    filas = []
    for o in origenes:
        lon = nx.single_source_dijkstra_path_length(H, o, weight="length")
        filas.append([lon.get(d, 1e9) for d in destinos])
    c = np.array(filas)
    r, k = linear_sum_assignment(c)                    # rectangular: elige las cámaras más cercanas
    return [(origenes[a], destinos[b], float(c[a, b])) for a, b in zip(r, k)]


def voraz_intercambio(N, w, F, nodos_camaras, delta=0.0):
    """Coaching ▶ 18:34–20:19: sacar la cámara que menos aporta y ponerla donde más aporta,
    si la ganancia neta es ≥ delta y positiva. Cada paso es un traslado."""
    cubre = cubre_desde(N)
    X = list(nodos_camaras)                            # una entrada por cámara
    cnt = Counter(i for j in X for i in cubre.get(j, ()))
    f = cobertura(X, N, w)
    pasos = [(0, None, None, f)]
    while len(pasos) <= len(X):
        perdida = {a: sum(w[i] for i in cubre.get(X[a], ()) if cnt[i] == 1) for a in range(len(X))}
        a = min(perdida, key=perdida.get)
        sale = X[a]
        for i in cubre.get(sale, ()):
            cnt[i] -= 1
        ocupados = set(X[:a] + X[a + 1:])
        ganancia = {l: sum(w[i] for i in cubre.get(l, ()) if cnt[i] == 0) for l in F if l not in ocupados}
        entra = max(ganancia, key=ganancia.get)
        neto = ganancia[entra] - perdida[a]
        if neto <= 0 or neto < delta:
            for i in cubre.get(sale, ()):
                cnt[i] += 1
            break
        for i in cubre.get(entra, ()):
            cnt[i] += 1
        X[a] = entra
        f += neto
        pasos.append((len(pasos), sale, entra, f))
    return pasos


def camaras_de_pasos(nodos_camaras, pasos):
    """Qué cámara (su posición en nodos_camaras) mueve cada paso del voraz de intercambio. Las cámaras
    de un mismo nodo pierden lo mismo y el voraz saca la primera, así que se reconstruye sin tocarlo."""
    X, idx = list(nodos_camaras), []
    for _, sale, entra, _ in pasos[1:]:
        a = X.index(sale)
        X[a] = entra
        idx.append(a)
    return idx


def etapas_hungaro(G, nodos_camaras, pasos, fin):
    """El plan por etapas con el húngaro: el voraz de intercambio decide qué sitios se vacían y cuáles se
    ocupan en cada etapa (los pasos 1 a fin[0], fin[0] + 1 a fin[1], …) y el húngaro, qué cámara va a cada
    destino con el menor recorrido por la red. Cada etapa se asigna aparte, sin tocar las anteriores, y
    termina con los mismos sitios ocupados que el voraz, así que su cobertura no cambia.
    Devuelve una fila por traslado: (etapa, paso del voraz que abre el destino, posición de la cámara en
    nodos_camaras, origen, destino, metros), por etapa y, dentro de ella, en el orden del voraz."""
    idx = camaras_de_pasos(nodos_camaras, pasos)
    filas, ini = [], 0
    for e, n in enumerate(fin, start=1):
        tramo = range(ini, n)                          # posiciones en pasos[1:]
        if not tramo:                                  # etapa vacía: el voraz ya se detuvo
            continue
        origenes = [pasos[k + 1][1] for k in tramo]
        destinos = [pasos[k + 1][2] for k in tramo]
        assert not set(origenes) & set(destinos), "una cámara se mueve dos veces en la misma etapa"
        plan = hungaro(G, origenes, destinos)
        paso = {d: k + 1 for k, d in zip(tramo, destinos)}
        filas += sorted((e, paso[d], idx[tramo[p]], o, d, m) for p, (o, d, m) in zip(indices_plan(origenes, plan), plan))
        ini = n
    return filas
