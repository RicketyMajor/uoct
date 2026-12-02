import geopandas as gpd
import pandas as pd
import pytest

from uoct.caso import Caso, previos, vecindad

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
