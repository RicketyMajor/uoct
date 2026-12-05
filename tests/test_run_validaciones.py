"""La secuencia de run.py sobre un caso chico: reinstalar las fuera de línea, el plan por etapas desde la
configuración reinstalada y las validaciones (cruces cubiertos, peso y siniestros medios con y sin cámara, y la
tabla de robustez con el plan base y la secuencia)."""
import math

import pandas as pd
import pytest
from shapely.geometry import box

import run
from uoct import cobertura as cob
from uoct import georef, modelo, salidas, transicion
from uoct.caso import Caso, vecindad

from .test_georef import red_chica

# La red chica: 1 – 2 – 3 en línea, 4 sobre 2 y 5 sobre 3, a 100 m. Con R = 100 m, una cámara en 1 ve 1 y 2;
# en 2, 1 a 4; en 3, 2, 3 y 5; en 4, 2 y 4, y en 5, 3 y 5. El cruce 4 es el que más pesa.
PESOS = {1: 1, 2: 1, 3: 1, 4: 5, 5: 1}
SINIESTROS = {1: 4, 2: 0, 3: 1, 4: 2, 5: 0}


def correr(tmp_path, monkeypatch, conteo):
    monkeypatch.setattr(salidas.cx, "add_basemap", lambda *a, **k: None)   # sin teselas (sin red)
    cams = pd.DataFrame({"nombre": ["Uno - En línea", "Cinco - Fuera de línea"], "en_linea": [True, False]})
    c = Caso(G=red_chica(), pol=box(-50, -50, 900, 600), F=[1, 2, 3, 4, 5], cams=cams, C=[1, 5], C_ef=[1], w=PESOS)
    N = vecindad(c, 100)
    total = sum(c.w.values())
    d = {s: cob.distancias(c.G, c.F, max(run.RADIOS), dirigida=dg) for s, dg in run.SENTIDOS.items()}
    Xl, _, _ = modelo.lexicografico(N, c.w, c.F, len(c.C), set(c.C))
    plan = transicion.hungaro(c.G, transicion.por_mover(c.C, Xl), sorted(Xl - set(c.C)))
    nombres = georef.nombres_por_nodo(c.G)
    rein = run.reinstalar(c, N, total, nombres, tmp_path)
    pasos, fin, km = run.plan_por_etapas(c, N, total, rein, nombres, tmp_path, tmp_path)
    salida = run.validaciones(c, N, total, d, Xl, plan, rein, pasos, fin, km, conteo, nombres, tmp_path)
    return {"Xl": Xl, "rein": rein, "fin": fin, "km": km, "salida": salida}


def test_reinstalar_deja_fija_la_en_linea_y_lleva_la_otra_donde_mas_aporta(tmp_path, monkeypatch):
    r = correr(tmp_path, monkeypatch, SINIESTROS)
    # Con la de 1 fija, la de 5 rinde más en 2 (ve 3 y 4): 8 de 9; en 4 serían 7 y en 3, 4.
    assert r["rein"]["camaras"] == [1, 2] and r["rein"]["f"] == pytest.approx(8)
    reinst = pd.read_csv(tmp_path / "reinstalar.csv")
    assert reinst[["N.º", "cámara", "desde (nodo)", "hasta (nodo)", "metros"]].to_dict("records") == [
        {"N.º": "R1", "cámara": "Cinco - Fuera de línea", "desde (nodo)": 5, "hasta (nodo)": 2, "metros": 200.0}]
    assert (tmp_path / "etapas.png").stat().st_size > 0


def test_el_plan_tiene_dos_etapas_con_umbrales_de_medio_y_un_cuarto_de_punto():
    assert run.ETAPAS == [0.5, 0.25] and set(run.ETAPAS) <= set(run.DELTAS)
    assert len(run.NOMBRES_ETAPAS) == len(run.COLORES_ETAPAS) == len(run.ETAPAS)


def test_las_etapas_parten_de_la_configuracion_reinstalada(tmp_path, monkeypatch):
    r = correr(tmp_path, monkeypatch, SINIESTROS)
    # Desde 1 y 2, la cámara de 1 no aporta (2 ya ve 1 y 2) y va a 3, que suma el cruce 5: 9 de 9. Después nada
    # aporta, así que la etapa dos queda vacía.
    assert r["fin"] == [1, 1] and r["km"] == pytest.approx([0.2, 0.2])
    etapas = pd.read_csv(tmp_path / "etapas.csv")
    assert etapas[["N.º", "etapa", "cámara", "desde (nodo)", "hasta (nodo)", "metros"]].to_dict("records") == [
        {"N.º": 1, "etapa": 1, "cámara": "Uno - En línea", "desde (nodo)": 1, "hasta (nodo)": 3, "metros": 200.0}]
    assert etapas["cobertura al cerrar la etapa %"].tolist() == pytest.approx([100.0])
    inter = pd.read_csv(tmp_path / "intercambio_reinstalada.csv")
    assert inter["traslados"].tolist() == [1, 1, 1, 1] and inter["f %"].tolist() == pytest.approx([100.0] * 4)
    assert r"\midrule" not in (tmp_path / "etapas.tex").read_text(encoding="utf-8").split(r"\midrule", 1)[1]


def test_cruces_cubiertos_traslados_y_km_de_la_secuencia(tmp_path, monkeypatch):
    r = correr(tmp_path, monkeypatch, SINIESTROS)
    assert r["Xl"] == {2, 5}                             # la óptima conserva la cámara de 5
    p = r["salida"][0].set_index("configuración")
    assert list(p.index) == ["Hoy", "Reinstalar las 1 fuera de línea", "Reinstalar y etapa uno",
                             "Reinstalar y etapa dos", "Óptima (lexicográfica)"]
    assert list(p["cruces cubiertos"]) == [4, 4, 5, 5, 5]
    assert list(p["traslados"]) == [0, 1, 2, 2, 1]      # acumulados desde hoy: la reinstalación y cada etapa
    assert list(p["km por la red"]) == pytest.approx([0, 0.2, 0.4, 0.4, 0.1])
    assert list(p["cobertura %"]) == pytest.approx([100 * 4 / 9, 100 * 8 / 9, 100, 100, 100])


def test_peso_y_siniestros_medios_con_y_sin_camara(tmp_path, monkeypatch):
    correr(tmp_path, monkeypatch, SINIESTROS)
    t = pd.read_csv(tmp_path / "con_camara.csv").set_index("cruces de F")
    assert t.loc["con cámara hoy", "cruces"] == 2 and t.loc["sin cámara", "cruces"] == 3
    assert t.loc["con cámara hoy", "peso medio (veh/día)"] == pytest.approx(1.0)          # 1 y 5
    assert t.loc["sin cámara", "peso medio (veh/día)"] == pytest.approx(7 / 3)            # 2, 3 y 4
    assert t.loc["con cámara hoy", "siniestros medios por cruce, 2020 a 2025"] == pytest.approx(2.0)
    assert t.loc["sin cámara", "siniestros medios por cruce, 2020 a 2025"] == pytest.approx(1.0)


def test_robustez_del_plan_base_y_de_la_secuencia(tmp_path, monkeypatch):
    r = correr(tmp_path, monkeypatch, SINIESTROS)
    rob = r["salida"][1].set_index("criterio")
    assert list(rob.index) == ["Pesos iguales", "Siniestros como peso (% de los asignados a F)", "R = 200 m",
                               "R = 400 m", "Sin sentido de tránsito",
                               "Cámaras municipales en las vías troncales y primarias, φ = 0,5"]
    # Pesos iguales: hoy 4 de 5 cruces; el plan base (2 y 5), la secuencia (reinstalar y la etapa uno: 3 y 2) y
    # el óptimo, los cinco.
    assert list(rob.loc["Pesos iguales"]) == pytest.approx([80, 100, 100, 100, 100, 100])
    assert rob.loc["Siniestros como peso (% de los asignados a F)", "actual %"] == pytest.approx(100 * 5 / 7)
    for _, f in rob.iterrows():
        for plan, captura in (("plan base %", "ganancia capturada %"),
                              ("secuencia %", "ganancia capturada por la secuencia %")):
            assert f["actual %"] <= f["óptimo del criterio %"] + 1e-9 and f[plan] <= f["óptimo del criterio %"] + 1e-9
            if f["óptimo del criterio %"] > f["actual %"]:
                esperado = 100 * (f[plan] - f["actual %"]) / (f["óptimo del criterio %"] - f["actual %"])
                assert f[captura] == pytest.approx(esperado)
            else:                                         # con 200 m o más, hoy ya se ve todo: no hay ganancia
                assert math.isnan(f[captura])


def test_sin_siniestros_se_omiten_sus_partes(tmp_path, monkeypatch):
    planes, robustez, _, agrupados = correr(tmp_path, monkeypatch, None)["salida"]
    assert agrupados is None and len(robustez) == 5
    assert "siniestros medios por cruce, 2020 a 2025" not in pd.read_csv(tmp_path / "con_camara.csv").columns
