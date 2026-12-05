"""run.validaciones sobre un caso chico: reinstalar las fuera de línea, la tabla de robustez, el peso y los
siniestros medios con y sin cámara, y los cruces cubiertos de cada plan."""
import math

import pandas as pd
import pytest

import run
from uoct import cobertura as cob
from uoct import georef, modelo, transicion
from uoct.caso import Caso, vecindad

from .test_georef import red_chica

# La red chica: 1 – 2 – 3 en línea, 4 sobre 2 y 5 sobre 3, a 100 m. Con R = 100 m, una cámara en 1 ve 1 y 2;
# en 2, 1 a 4; en 3, 2, 3 y 5; en 4, 2 y 4, y en 5, 3 y 5. El cruce 4 es el que más pesa.
PESOS = {1: 1, 2: 1, 3: 1, 4: 5, 5: 1}
SINIESTROS = {1: 4, 2: 0, 3: 1, 4: 2, 5: 0}


def correr(tmp_path, conteo):
    cams = pd.DataFrame({"nombre": ["Uno - En línea", "Cinco - Fuera de línea"], "en_linea": [True, False]})
    c = Caso(G=red_chica(), pol=None, F=[1, 2, 3, 4, 5], cams=cams, C=[1, 5], C_ef=[1], w=PESOS)
    N = vecindad(c, 100)
    d = {s: cob.distancias(c.G, c.F, max(run.RADIOS), dirigida=dg) for s, dg in run.SENTIDOS.items()}
    Xl, _, _ = modelo.lexicografico(N, c.w, c.F, len(c.C), set(c.C))
    plan = transicion.hungaro(c.G, transicion.por_mover(c.C, Xl), sorted(Xl - set(c.C)))
    pasos = transicion.voraz_intercambio(N, c.w, c.F, c.C)
    salida = run.validaciones(c, N, sum(c.w.values()), d, Xl, plan, pasos, [len(pasos) - 1], [0.1], conteo,
                              georef.nombres_por_nodo(c.G), tmp_path)
    return Xl, salida


def test_reinstalar_deja_fija_la_en_linea_y_lleva_la_otra_donde_mas_aporta(tmp_path):
    _, (planes, *_) = correr(tmp_path, SINIESTROS)
    reinst = pd.read_csv(tmp_path / "reinstalar.csv")
    # Con la de 1 fija, la de 5 rinde más en 2 (ve 3 y 4): 8 de 9; en 4 serían 7 y en 3, 4.
    assert reinst[["cámara", "desde (nodo)", "hasta (nodo)", "metros"]].to_dict("records") == [
        {"cámara": "Cinco - Fuera de línea", "desde (nodo)": 5, "hasta (nodo)": 2, "metros": 200.0}]
    fila = planes.set_index("configuración").loc["Reinstalar las 1 fuera de línea"]
    assert fila["cobertura %"] == pytest.approx(100 * 8 / 9) and fila["cruces cubiertos"] == 4


def test_cruces_cubiertos_de_cada_plan(tmp_path):
    Xl, (planes, *_) = correr(tmp_path, SINIESTROS)
    assert Xl == {2, 5}                                  # la óptima conserva la cámara de 5
    p = planes.set_index("configuración")
    assert list(p.index) == ["Hoy", "Etapa uno", "Reinstalar las 1 fuera de línea", "Óptima (lexicográfica)"]
    assert list(p["cruces cubiertos"]) == [4, 5, 4, 5]   # hoy, 1 y 5 ven 1, 2, 3 y 5; con una en 2 se ven los cinco
    assert p.loc["Hoy", "% de F"] == pytest.approx(80) and p.loc["Hoy", "cobertura %"] == pytest.approx(100 * 4 / 9)


def test_peso_y_siniestros_medios_con_y_sin_camara(tmp_path):
    correr(tmp_path, SINIESTROS)
    t = pd.read_csv(tmp_path / "con_camara.csv").set_index("cruces de F")
    assert t.loc["con cámara hoy", "cruces"] == 2 and t.loc["sin cámara", "cruces"] == 3
    assert t.loc["con cámara hoy", "peso medio (veh/día)"] == pytest.approx(1.0)          # 1 y 5
    assert t.loc["sin cámara", "peso medio (veh/día)"] == pytest.approx(7 / 3)            # 2, 3 y 4
    assert t.loc["con cámara hoy", "siniestros medios por cruce, 2020 a 2025"] == pytest.approx(2.0)
    assert t.loc["sin cámara", "siniestros medios por cruce, 2020 a 2025"] == pytest.approx(1.0)


def test_robustez_una_fila_por_criterio_y_la_ganancia_capturada(tmp_path):
    _, (_, robustez, *_) = correr(tmp_path, SINIESTROS)
    r = robustez.set_index("criterio")
    assert list(r.index) == ["Pesos iguales", "Siniestros como peso (% de los asignados a F)", "R = 200 m", "R = 400 m",
                             "Sin sentido de tránsito", "Cámaras municipales en las vías troncales y primarias, φ = 0,5"]
    # Pesos iguales: hoy 4 de 5 cruces, el plan (2 y 5) y el óptimo, los cinco.
    assert list(r.loc["Pesos iguales"]) == pytest.approx([80, 100, 100, 100])
    # Siniestros como peso: hoy 5 de los 7 (los de 1 y 3).
    assert r.loc["Siniestros como peso (% de los asignados a F)", "actual %"] == pytest.approx(100 * 5 / 7)
    for _, f in r.iterrows():
        assert f["actual %"] <= f["óptimo del criterio %"] + 1e-9 and f["plan base %"] <= f["óptimo del criterio %"] + 1e-9
        if f["óptimo del criterio %"] > f["actual %"]:
            esperado = 100 * (f["plan base %"] - f["actual %"]) / (f["óptimo del criterio %"] - f["actual %"])
            assert f["ganancia capturada %"] == pytest.approx(esperado)
        else:                                             # con 200 m o más, hoy ya se ve todo: no hay ganancia
            assert math.isnan(f["ganancia capturada %"])


def test_sin_siniestros_se_omiten_sus_partes(tmp_path):
    _, (_, robustez, _, agrupados) = correr(tmp_path, None)
    assert agrupados is None and len(robustez) == 5
    assert "siniestros medios por cruce, 2020 a 2025" not in pd.read_csv(tmp_path / "con_camara.csv").columns
