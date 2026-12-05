import itertools

import networkx as nx
from uoct.cobertura import cobertura
from uoct.transicion import (aplicar, camaras_de_pasos, etapas_hungaro, hungaro, indices_plan, metros, por_mover,
                             por_mover_indices, voraz_intercambio)


def linea():
    G = nx.MultiDiGraph(crs="EPSG:32719")
    for i in range(5):
        G.add_node(i, x=100.0 * i, y=0.0)
    for u in range(4):
        G.add_edge(u, u + 1, length=100.0)
        G.add_edge(u + 1, u, length=100.0)
    return G


def test_por_mover_incluye_las_repetidas_y_las_que_salen():
    assert sorted(por_mover([0, 0, 1, 4], X={0, 2, 3})) == [0, 1, 4]


def test_hungaro_iguala_a_la_fuerza_bruta():
    G, orig, dest = linea(), [0, 4, 1], [2, 3]
    plan = hungaro(G, orig, dest)
    costo = sum(m for *_, m in plan)
    bruto = min(sum(abs(o - d) * 100 for o, d in zip(sel, dest))
                for sel in itertools.permutations(orig, len(dest)))
    assert costo == bruto and len(plan) == 2


def test_voraz_intercambio_nunca_baja_y_mueve_de_a_una():
    F = list(range(6))
    N = {0: {0}, 1: {1}, 2: {2}, 3: {3, 4}, 4: {4}, 5: {5}}
    w = {0: 1, 1: 1, 2: 5, 3: 1, 4: 5, 5: 1}
    pasos = voraz_intercambio(N, w, F, [0, 0, 1])     # dos cámaras en el mismo cruce
    valores = [f for *_, f in pasos]
    assert valores[0] == cobertura([0, 1], N, w)
    assert all(a < b for a, b in zip(valores, valores[1:]))
    assert pasos[1][1] == 0                             # primero sale la repetida (aporta 0)


def test_por_mover_indices_es_por_mover_con_la_posicion_de_cada_camara():
    nodos = [0, 0, 1, 4]
    idx = por_mover_indices(nodos, X={0, 2, 3})
    assert idx == [1, 2, 3] and [nodos[a] for a in idx] == por_mover(nodos, X={0, 2, 3})


def test_camaras_de_pasos_y_aplicar_siguen_al_voraz():
    F = list(range(6))
    N = {0: {0}, 1: {1}, 2: {2}, 3: {3, 4}, 4: {4}, 5: {5}}
    w = {0: 1, 1: 1, 2: 5, 3: 1, 4: 5, 5: 1}
    camaras = [1, 0, 0]                                 # la 2.ª y la 3.ª en el mismo cruce
    pasos = voraz_intercambio(N, w, F, camaras)
    idx = camaras_de_pasos(camaras, pasos)
    assert idx == [1, 0]                                # sale la primera de las dos repetidas, después la del cruce 1
    final = aplicar(camaras, [(s, e) for _, s, e, _ in pasos[1:]])
    assert cobertura(final, N, w) == pasos[-1][-1]


def test_indices_plan_y_metros_por_la_red():
    G = linea()
    origenes = [4, 1, 1]                                # las dos del nodo 1 están más cerca de 0 y de 2
    plan = hungaro(G, origenes, [0, 2])
    idx = indices_plan(origenes, plan)
    assert sorted(idx) == [1, 2] and [origenes[a] for a in idx] == [o for o, *_ in plan]
    assert metros(G, 0, 3) == 300.0 and metros(G, 3, 0) == 300.0


def test_etapas_hungaro_misma_cobertura_y_no_mas_metros():
    G = linea()                                         # nodos 0 a 4 en línea, a 100 m
    camaras = [0, 3, 2]
    # El voraz vacía 0 y ocupa 4, y después vacía 3 y ocupa 1: 400 + 200 m emparejados así.
    pasos = [(0, None, None, 0.0), (1, 0, 4, 1.0), (2, 3, 1, 2.0)]
    N = {i: {i} for i in range(5)}
    w = {0: 1, 1: 2, 2: 3, 3: 4, 4: 5}
    for fin in ([2], [1, 2]):                           # una etapa con los dos pasos, o una etapa por paso
        filas = etapas_hungaro(G, camaras, pasos, fin)
        assert [paso for _, paso, *_ in filas] == [1, 2]                # en el orden del voraz de los destinos
        for e in range(1, len(fin) + 1):
            hasta = [(o, d) for etapa, _, _, o, d, _ in filas if etapa <= e]
            voraz = [(s, t) for _, s, t, _ in pasos[1:fin[e - 1] + 1]]
            assert cobertura(aplicar(camaras, hasta), N, w) == cobertura(aplicar(camaras, voraz), N, w)
            assert sum(m for etapa, *_, m in filas if etapa <= e) <= sum(metros(G, s, t) for s, t in voraz)
    filas = etapas_hungaro(G, camaras, pasos, [2])
    assert filas == [(1, 1, 1, 3, 4, 100.0), (1, 2, 0, 0, 1, 100.0)]   # 200 m en vez de 600
    assert etapas_hungaro(G, camaras, pasos, [1, 2]) == [(1, 1, 0, 0, 4, 400.0), (2, 2, 1, 3, 1, 200.0)]
