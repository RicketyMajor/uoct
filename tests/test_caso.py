import geopandas as gpd
import pandas as pd
import pytest

from uoct.caso import Caso, en_cruces, leer_autopistas, previos, resolver, vecindad

from .test_georef import red_chica


def caso_chico():
    """La red chica de test_georef, trasladada a coordenadas UTM de Santiago."""
    G = red_chica()
    for n in G.nodes:
        G.nodes[n]["x"] += 347000
        G.nodes[n]["y"] += 6297000
    F = [1, 2, 3, 4, 5]
    return Caso(G=G, pol=None, F=F, cams=None, C=[3], C_ef=[3], w={i: 1 for i in F})


def test_previos_ninguno_y_escenario_desconocido():
    c = caso_chico()
    N = vecindad(c, 100)
    assert previos(c, N, "ninguno") == set()
    assert previos(c, N, "vías estratégicas") == set()           # la red chica no tiene vías troncales
    with pytest.raises(ValueError):
        previos(c, N, "otro")


def test_previos_con_ubicaciones_reales(tmp_path):
    c = caso_chico()
    N = vecindad(c, 100)
    with pytest.raises(ValueError, match="camaras_municipales"):
        previos(c, N, "ubicaciones reales", ruta=tmp_path / "camaras_municipales.csv")
    xy = gpd.GeoSeries(gpd.points_from_xy([347105.0, 347000.0], [6297005.0, 6297500.0]), crs=32719).to_crs(4326)
    ruta = tmp_path / "camaras_municipales.csv"
    pd.DataFrame({"lat": xy.y, "lon": xy.x}).to_csv(ruta, index=False)
    # la primera cae a 7 m del nodo 2, que cubre a los que están a ≤ 100 m; la segunda, a más de 400 m de F
    assert previos(c, N, "ubicaciones reales", ruta=ruta) == {1, 2, 3, 4}


def test_previos_autopistas_solo_las_camaras_sin_rotulo_de_comuna(tmp_path):
    c = caso_chico()
    N = vecindad(c, 100)
    xy = gpd.GeoSeries(gpd.points_from_xy([347105.0, 347000.0, 347200.0, 347000.0],
                                          [6297005.0, 6297500.0, 6297100.0, 6297000.0]), crs=32719).to_crs(4326)
    autopista = "dentro de la comuna sin el rótulo Santiago (autopista o vecina; S6)"
    ruta = tmp_path / "camaras_excluidas.csv"
    pd.DataFrame({"nombre": ["206- R5 TRINCHERA", "321 - TUNEL COSTANERA", "General Velásquez - Portales",
                             "Bellavista - Arzobispo"],
                  "comuna": [None, None, "Estacion Central", "Santiago"], "en_linea": [True, True, True, False],
                  "lat": xy.y, "lon": xy.x,
                  "motivo": [autopista, autopista, autopista, "rotulada Santiago, a más de 300 m de la comuna"]}
                 ).to_csv(ruta, index=False, encoding="utf-8-sig")
    au = leer_autopistas(ruta)
    assert list(au["nombre"]) == ["206- R5 TRINCHERA", "321 - TUNEL COSTANERA"]   # ni la vecina ni la rotulada
    nodos, metros = en_cruces(c, au)
    assert nodos == [2, None] and metros[0] == pytest.approx(7.07, abs=0.01) and metros[1] > 400
    # la primera, a 7 m del nodo 2, ve los cruces 1 a 4; la segunda está a más de 50 m de F
    assert previos(c, N, "autopistas", ruta=ruta) == {1, 2, 3, 4}


def test_resolver_da_coberturas_plan_con_calles_y_mapa():
    c = caso_chico()   # a ≤ 100 m, la cámara en 2 ve los cruces 1, 2, 3 y 4; la de hoy, en 3, ve 2, 3 y 5
    r = resolver(c, R=100)
    assert r["cobertura_hoy"] == pytest.approx(60) and r["cobertura_plan"] == pytest.approx(80)
    assert r["traslados"] == 1 and r["se_quedan"] == 0 and r["optimo"] and r["gap"] <= 1e-9
    assert r["plan"].to_dict("records") == [{"desde": "Avenida Libertador Bernardo O'Higgins / Santa Rosa",
                                             "hasta": "Avenida Libertador Bernardo O'Higgins / Avenida Vicuña Mackenna",
                                             "metros": 100.0}]
    capas = r["puntos"].groupby("capa").size().to_dict()
    assert capas == {"Cruce semaforizado": 5, "Cámara que se mueve": 1, "Ubicación nueva": 1}
    assert r["puntos"]["lat"].between(-34, -33).all() and r["puntos"]["lon"].between(-71, -70).all()
    assert len(r["flechas"]) == 1


def test_resolver_con_limite_de_traslados_y_cobertura_previa():
    c = caso_chico()
    r = resolver(c, R=100, B=0)
    assert r["traslados"] == 0 and r["cobertura_plan"] == pytest.approx(60) and r["plan"].empty
    c.G.edges[3, 5, 0]["highway"] = "primary"            # los cruces 3 y 5 pasan a ser troncales
    r = resolver(c, R=100, escenario="vías estratégicas", phi=1.0)
    assert r["cobertura_externa"] == pytest.approx(60)   # una cámara municipal en 3 y otra en 5 ven 2, 3 y 5
    assert r["cobertura_plan"] == pytest.approx(100)     # la de la UOCT se va a 2 y ve 1 y 4, los que faltan
    assert set(r["puntos"]["capa"]) >= {"Cruce ya visto por cámaras municipales"}
