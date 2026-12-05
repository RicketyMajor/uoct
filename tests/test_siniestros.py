"""uoct/siniestros.py: los siniestros de CONASET contra la cobertura del modelo, sobre la red chica."""
import geopandas as gpd
import pytest
from shapely.geometry import box

from uoct import siniestros as sn
from uoct.caso import vecindad

from .test_caso import caso_chico

X0, Y0 = 347000, 6297000          # el origen de la red chica en UTM 19S (caso_chico)


def geojson(tmp_path, puntos):
    """Un GeoJSON como el de CONASET (WGS 84) con los campos que se usan; puntos en metros de la red chica."""
    g = gpd.GeoDataFrame({"AÑO": [p[2] for p in puntos], "UBICACION": [p[3] for p in puntos],
                          "FALLECIDOS": [p[4] for p in puntos], "TOTAL_LESI": [p[5] for p in puntos],
                          "Calle_Uno": "X"},
                         geometry=gpd.points_from_xy([X0 + p[0] for p in puntos], [Y0 + p[1] for p in puntos]),
                         crs=32719).to_crs(4326)
    ruta = tmp_path / "siniestros.geojson"
    g.to_file(ruta, driver="GeoJSON")
    return ruta


SEM = "CRUCE CON SEMAFORO FUNCIONANDO"
PUNTOS = [(5, 3, 2020, SEM, 0, 0),                          # junto al cruce 1
          (102, 0, 2024, f"{SEM}; {SEM}", 0, 2),            # junto al 2, con lesionados
          (100, 40, 2021, "TRAMO DE VIA RECTA", 1, 0),      # a 40 m del 2 y 60 m del 4: va al 2
          (160, 0, 2024, "TRAMO DE VIA RECTA", 0, 0),       # a 40 m del 3
          (100, 200, 2024, "CRUCE CON SEÑAL PARE", 0, 0),   # a 100 m del 4: ningún cruce de F a ≤ 50 m
          (5000, 5000, 2024, SEM, 0, 0)]                    # fuera de la comuna


def caso_y_siniestros(tmp_path):
    c = caso_chico()
    pol = box(X0 - 50, Y0 - 50, X0 + 400, Y0 + 400)
    return c, sn.leer(geojson(tmp_path, PUNTOS), pol, c.G.graph["crs"])


def test_leer_recorta_con_el_poligono_y_marca_victimas_y_semaforo(tmp_path):
    _, s = caso_y_siniestros(tmp_path)
    assert len(s) == 5
    assert list(s["anio"]) == [2020, 2024, 2021, 2024, 2024]
    assert list(s["con_victimas"]) == [False, True, True, False, False]
    assert list(s["semaforo"]) == [True, True, False, False, False]
    assert s.crs == "EPSG:32719"


def test_a_cruces_lleva_cada_siniestro_al_cruce_de_F_mas_cercano_a_50_m_o_menos(tmp_path):
    c, s = caso_y_siniestros(tmp_path)
    cruce = sn.a_cruces(c.G, c.F, s)
    assert list(cruce) == [1, 2, 2, 3, None]
    assert sn.por_cruce(cruce, c.F) == {1: 1, 2: 2, 3: 1, 4: 0, 5: 0}
    assert list(sn.a_cruces(c.G, c.F, s, max_m=120)) == [1, 2, 2, 3, 4]


def test_cubiertos_usa_la_regla_del_modelo_y_por_la_red_alcanza_los_que_no_estan_en_F(tmp_path):
    c, s = caso_y_siniestros(tmp_path)
    cruce = sn.a_cruces(c.G, c.F, s)
    N = vecindad(c, 100)                 # una cámara en 2 ve los cruces 1, 2, 3 y 4 (a ≤ 100 m)
    assert list(sn.cubiertos(cruce, N, {3})) == [False, True, True, True, False]
    assert list(sn.cubiertos(cruce, N, {2})) == [True, True, True, True, False]
    # por la red, el quinto queda en el nodo 4, a 100 m de la cámara en 2: cubierto
    assert list(sn.cubiertos_red(c.G, s, {2}, 100)) == [True, True, True, True, True]
    assert list(sn.cubiertos_red(c.G, s, {3}, 100)) == [False, True, True, True, False]


def test_spearman_entre_el_peso_y_los_siniestros_de_cada_cruce():
    conteo = {1: 0, 2: 3, 3: 1, 4: 2, 5: 4}
    assert sn.spearman({1: 1.0, 2: 40.0, 3: 2.0, 4: 3.0, 5: 50.0}, conteo)[0] == pytest.approx(1.0)
    assert sn.spearman({1: 9.0, 2: 2.0, 3: 8.0, 4: 5.0, 5: 1.0}, conteo)[0] == pytest.approx(-1.0)
    rho, p = sn.spearman({1: 1.0, 2: 1.0, 3: 2.0, 4: 2.0, 5: 3.0}, conteo)
    assert -1 <= rho <= 1 and 0 <= p <= 1


def test_p_valor_en_texto():
    assert sn.texto_p(0.0000078) == "< 0,001"
    assert sn.texto_p(0.0342) == "0,034"
