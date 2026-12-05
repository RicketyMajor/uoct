"""uoct/validacion.py: línea base al azar, cruces físicos, traslados efectivos y ganancia capturada."""
import math

import networkx as nx
import pytest

from uoct import siniestros as sn
from uoct import validacion as v
from uoct.cobertura import cobertura


def puntos(xy):
    """Una red sin arcos con un nodo por punto (x, y), en metros."""
    G = nx.MultiDiGraph(crs="EPSG:32719")
    for n, (x, y) in xy.items():
        G.add_node(n, x=x, y=y)
    return G


def test_azar_es_reproducible_y_queda_entre_el_minimo_y_el_maximo():
    F = list(range(6))
    N = {i: {i} for i in F}                          # cada cámara cubre solo su cruce
    w = {0: 1, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6}
    a, b = v.azar(N, w, F, 2, 200, semilla=7), v.azar(N, w, F, 2, 200, semilla=7)
    assert a == b and len(a) == 200
    assert min(a) >= 1 + 2 and max(a) <= 5 + 6       # dos cruces distintos: entre los dos más livianos y los dos más pesados
    r = v.resumen_azar(a, actual=cobertura([4, 5], N, w))
    assert r["p5"] <= r["media"] <= r["p95"]
    assert r["superados"] == sum(x < 11 for x in a) and r["superados"] < 200    # el máximo no supera a sus empates


def test_grupos_une_los_nodos_cercanos_tambien_encadenados():
    G = puntos({10: (0, 0), 11: (25, 0), 12: (50, 0), 20: (200, 0), 30: (400, 0), 31: (400, 30)})
    g = v.grupos(G, [10, 11, 12, 20, 30, 31], metros=30)
    assert g == {10: 10, 11: 10, 12: 10, 20: 20, 30: 30, 31: 30}    # 10–12 por encadenamiento; a 30 m justos, juntos
    assert v.grupos(G, [30, 31], metros=29) == {30: 30, 31: 31}


def test_mismo_cruce_y_traslados_efectivos():
    grupo = {1: 1, 2: 1, 3: 3, 4: 4, 5: 5}           # 1 y 2 son el mismo cruce físico
    antes = [1, 3, 4]
    plan = [(1, 2, 20.0), (3, 5, 300.0)]             # el primero no cambia de cruce físico
    despues = [2, 5, 4]
    assert v.mismo_cruce(plan, grupo) == 1
    assert v.efectivos(antes, despues, grupo) == 1
    # Una cadena 3 → 1 y 1 → 5: la cámara que llega a 1 reemplaza a la que sale, y cambia solo una de cruce.
    assert v.efectivos([1, 3], [5, 1], grupo) == 1
    assert v.efectivos([1, 1, 3], [1, 2, 3], grupo) == 0


def test_por_grupo_y_spearman_con_nodos_agrupados():
    grupo = {1: 1, 2: 1, 3: 3, 4: 4}
    w = {1: 10, 2: 30, 3: 20, 4: 5}
    s = {1: 2, 2: 1, 3: 2, 4: 0}
    assert v.por_grupo(w, grupo, max) == {1: 30, 3: 20, 4: 5}
    assert v.por_grupo(s, grupo, sum) == {1: 3, 3: 2, 4: 0}
    rho, _ = sn.spearman(v.por_grupo(w, grupo, max), v.por_grupo(s, grupo, sum))
    assert rho == pytest.approx(1.0)                 # agrupados se ordenan igual; por nodo, no
    assert sn.spearman(w, s)[0] < 1


def test_captura():
    assert v.captura(40.0, 60.0, 80.0) == pytest.approx(0.5)
    assert v.captura(40.0, 80.0, 80.0) == pytest.approx(1.0)
    assert math.isnan(v.captura(40.0, 40.0, 40.0))
