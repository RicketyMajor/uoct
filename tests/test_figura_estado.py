"""salidas.figura_estado: la figura 1 del informe (cámaras de hoy sobre los cruces semaforizados)."""
import pandas as pd
from shapely.geometry import box

from uoct import salidas

from .test_georef import red_chica


def test_tabla_con_coma_decimal_y_formato_de_columnas(tmp_path):
    df = pd.DataFrame({"configuración": ["Hoy"], "% de la comuna": [30.84], "cruces": [531]})
    salidas.tabla(df, tmp_path, "t")
    assert r"\begin{tabular}{lll}" in (tmp_path / "t.tex").read_text(encoding="utf-8")
    salidas.tabla(df, tmp_path, "t", formato="p{3cm}rr")
    tex = (tmp_path / "t.tex").read_text(encoding="utf-8")
    assert r"\begin{tabular}{p{3cm}rr}" in tex and r"Hoy & 30,8 & 531" in tex and r"\% de la comuna" in tex


def test_tabla_con_punto_de_miles_salvo_en_los_nodos_y_si_no():
    assert [salidas.numero(v) for v in (2948, 33970.0, 1234.56, 0.5, True, False, "2024")] == \
        ["2.948", "33.970,0", "1.234,6", "0,5", "sí", "no", "2024"]


def test_tabla_no_separa_los_identificadores_de_nodo(tmp_path):
    df = pd.DataFrame({"desde (nodo)": [7005397329], "nodo por GPS": [253251122], "metros GPS-nodo": [115.1278],
                       "siniestros": [2948], "en línea": [True]})
    salidas.tabla(df, tmp_path, "t")
    assert "7005397329 & 253251122 & 115,1 & 2.948 & sí" in (tmp_path / "t.tex").read_text(encoding="utf-8")


def test_figura_estado_sin_titulo_con_conteos_escala_y_cruces_dobles(tmp_path, monkeypatch):
    monkeypatch.setattr(salidas.cx, "add_basemap", lambda *a, **k: None)   # sin teselas (sin red)
    G = red_chica()
    pol = box(-50, -50, 900, 600)
    cams = pd.DataFrame({"nodo": [2, 2, 3, 5], "en_linea": [True, False, True, False]})
    ruta = tmp_path / "estado.png"

    info = salidas.figura_estado(G, pol, [1, 2, 3, 4, 5], cams, ruta)

    assert ruta.stat().st_size > 0
    assert info["titulo"] == ""
    assert info["leyenda"] == ["Cruce semaforizado", "Cámara en línea (2)", "Cámara fuera de línea (2)",
                               "Cruce con dos cámaras (1)"]
    assert info["escala"] == "500 m"
    assert info["letra_minima"] >= 9


def test_tabla_con_decimales_por_columna_columnas_solo_csv_y_reglas(tmp_path):
    df = pd.DataFrame({"N.º": [1, 2, 3], "etapa": [1, 1, 2], "metros": [116.3, 1698.0, 202.7],
                       "aporte (puntos)": [1.981, 1.584, 0.4]})
    salidas.tabla(df, tmp_path, "t", decimales={"metros": 0, "aporte (puntos)": 2}, solo_csv=["etapa"], reglas=[2])
    assert list(pd.read_csv(tmp_path / "t.csv").columns) == ["N.º", "etapa", "metros", "aporte (puntos)"]
    filas = (tmp_path / "t.tex").read_text(encoding="utf-8").splitlines()
    assert "etapa" not in filas[2]
    assert filas[4:8] == [r"1 & 116 & 1,98 \\", r"2 & 1.698 & 1,58 \\", r"\midrule", r"3 & 203 & 0,40 \\"]


def test_mapa_con_el_numero_de_cada_traslado(tmp_path, monkeypatch):
    monkeypatch.setattr(salidas.cx, "add_basemap", lambda *a, **k: None)   # sin teselas (sin red)
    textos = []
    original = salidas.plt.Axes.annotate
    monkeypatch.setattr(salidas.plt.Axes, "annotate",
                        lambda self, texto, *a, **k: textos.append(texto) or original(self, texto, *a, **k))
    G = red_chica()
    ruta = tmp_path / "etapas.png"
    salidas.mapa(G, box(-50, -50, 900, 600), [([3], dict(color="tab:red", label="Cámara que se mueve"))], ruta, "",
                 flechas=[(3, 2), (5, 4, "tab:orange")], etiquetas=[(2, "1"), (4, "R1")],
                 leyenda=dict(loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=2))
    assert ruta.stat().st_size > 0 and textos == ["", "", "1", "R1"]
