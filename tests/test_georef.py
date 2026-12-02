import networkx as nx
import pandas as pd

from uoct.georef import calles, corregir


def red_chica():
    G = nx.MultiDiGraph(crs="EPSG:32719")
    pos = {1: (0, 0), 2: (100, 0), 3: (200, 0), 4: (100, 100), 5: (200, 100)}
    for n, (x, y) in pos.items():
        G.add_node(n, x=x, y=y)
    for u, v, nom in [(1, 2, "Avenida Libertador Bernardo O'Higgins"), (2, 3, "Avenida Libertador Bernardo O'Higgins"),
                      (2, 4, "Avenida Vicuña Mackenna"), (3, 5, "Santa Rosa")]:
        G.add_edge(u, v, name=nom, length=100)
        G.add_edge(v, u, name=nom, length=100)
    return G


def test_calles_normaliza_y_traduce_la_alameda():
    assert calles("Alameda - Vicuña Mackenna") == ("libertador bernardo o higgins", "vicuna mackenna")
    assert calles("santa isabel- portugal") == ("santa isabel", "portugal")
    assert calles("Costanera Norte") is None


def test_corregir_mueve_la_camara_al_cruce_de_sus_calles():
    G = red_chica()
    cams = pd.DataFrame({"nombre": ["Alameda - Vicuña Mackenna", "Alameda - Santa Rosa", "Sin Nombre - Otra"],
                         "nodo": [3, 3, 1], "x": [190.0, 190.0, 0.0], "y": [0.0, 0.0, 0.0]})
    out = corregir(G, F=[1, 2, 3, 4, 5], cams=cams)
    assert list(out["estado"]) == ["corregida", "coincide", "sin calce"]
    assert list(out["nodo"]) == [2, 3, 1]


def test_corregir_prueba_el_siguiente_candidato_si_el_mas_cercano_no_llega_a_F():
    G = red_chica()                     # avenida de doble calzada: el cruce tiene dos nodos, 3 y 6
    G.add_node(6, x=200, y=-70)
    G.add_node(7, x=100, y=-70)
    for u, v, nom in [(3, 6, "Santa Rosa"), (6, 7, "Avenida Libertador Bernardo O'Higgins")]:
        G.add_edge(u, v, name=nom, length=70)
        G.add_edge(v, u, name=nom, length=70)
    cams = pd.DataFrame({"nombre": ["Alameda - Santa Rosa"], "nodo": [3], "x": [200.0], "y": [-80.0]})
    out = corregir(G, F=[1, 2, 3, 4, 5], cams=cams)      # 6 está a 10 m, pero fuera de F y a 70 m de 3
    assert list(out["estado"]) == ["coincide"] and list(out["nodo"]) == [3]
