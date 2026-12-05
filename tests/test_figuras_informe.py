"""uoct/figuras_informe.py: cada figura escribe su PNG y dibuja lo que dicen los CSV de out/tablas/."""
import pandas as pd
import pytest

from uoct import figuras_informe as fi


def tablas_de_juguete(carpeta, con_siniestros=True):
    """Los CSV que run.py escribe, con las mismas columnas y valores inventados."""
    carpeta.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({"cámaras": ["56 cámaras"] * 4 + ["43 en línea"] * 4, "α": ["1", "0,99", "0,95", "0,85"] * 2,
                  "f %": [70.0, 69.0, 66.0, 60.0, 60.0, 59.0, 57.0, 51.0], "traslados": [50, 40, 30, 10, 40, 30, 20, 8],
                  "se quedan": 0, "segundos 2.ª fase": 0.1, "gap 2.ª fase %": 0.0, "óptimo 2.ª fase": "sí"}
                 ).to_csv(carpeta / "alfa.csv", index=False)
    pd.DataFrame({"configuración": ["56 cámaras", "43 en línea"], "cámaras": [56, 43], "f(actual) %": [45.0, 38.0],
                  "voraz %": [69.0, 60.0], "óptimo %": [70.0, 60.0], "traslados": [50, 40], "segundos": 0.3,
                  "gap %": 0.0, "óptimo probado": "sí"}).to_csv(carpeta / "escenario_43.csv", index=False)
    pd.DataFrame({"escenario": ["ninguno", "vías estratégicas", "vías estratégicas", "autopistas", "autopistas"],
                  "φ": ["—", "0,5", "1", "0,5", "1"], "cruces ya cubiertos": [0, 360, 360, 40, 40],
                  "cobertura externa %": [0.0, 38.0, 77.0, 4.0, 8.0],
                  "f(actual) %": [45.0, 63.0, 81.0, 47.0, 49.0], "óptimo %": [70.0, 79.0, 99.0, 72.0, 74.0],
                  "traslados": [50, 49, 51, 50, 50], "cámaras en cruces ya vistos": 0, "de esas, se trasladan": 0}
                 ).to_csv(carpeta / "previos.csv", index=False)
    if con_siniestros:
        pd.DataFrame({"configuración": ["Hoy, 56 cámaras", "Hoy, 43 en línea", "Óptima, 56 cámaras",
                                        "Óptima, 43 en línea", "Referencia (peso = siniestros), 56 cámaras"],
                      "cobertura %": [45.0, 38.0, 70.0, 60.0, 50.0], "siniestros cubiertos": [900, 700, 1500, 1200, 2500],
                      "% de la comuna": [9.0, 7.0, 15.0, 12.0, 25.0], "% de los asignados a F": [16.0, 12.0, 27.0, 22.0, 45.0],
                      "% de la comuna, 2024": [9.5, 7.5, 15.5, 12.5, 25.5], "% de la comuna, por la red": [20.0, 16.0, 30.0, 25.0, 40.0]}
                     ).to_csv(carpeta / "siniestros.csv", index=False)
        pd.DataFrame({"nodo": [1, 2, 3, 4], "peso_jerarquia": [1000.0, 5000.0, 9000.0, 20000.0],
                      "siniestros": [0, 3, 10, 7], "siniestros_2024": [0, 1, 2, 1]}
                     ).to_csv(carpeta / "siniestros_por_cruce.csv", index=False)
        pd.DataFrame({"siniestros": ["todos, 2020 a 2025", "todos, 2024", "con lesionados o fallecidos, 2020 a 2025"],
                      "en cruces de F": [20, 4, 9], "cruces": 4, "cruces con alguno": [3, 3, 2],
                      "ρ de Spearman": [0.8, 0.6, 0.4], "p-valor": ["0,200", "0,400", "0,600"]}
                     ).to_csv(carpeta / "siniestros_correlacion.csv", index=False)
    return carpeta


def test_curva_alfa_dibuja_traslados_y_cobertura_de_cada_alfa(tmp_path):
    tablas = tablas_de_juguete(tmp_path / "tablas")
    datos = fi.curva_alfa(tablas, tmp_path / "curva_alfa.png")
    assert (tmp_path / "curva_alfa.png").stat().st_size > 0
    assert datos["56 cámaras"] == [(10, 60.0, 0.85), (30, 66.0, 0.95), (40, 69.0, 0.99), (50, 70.0, 1.0)]
    assert datos["43 en línea"][0] == (8, 51.0, 0.85)


def test_escenarios_hoy_voraz_y_optima_para_56_y_43(tmp_path):
    tablas = tablas_de_juguete(tmp_path / "tablas")
    datos = fi.escenarios(tablas, tmp_path / "escenarios.png")
    assert (tmp_path / "escenarios.png").stat().st_size > 0
    assert datos == {"56 cámaras": [45.0, 69.0, 70.0], "43 en línea": [38.0, 60.0, 60.0]}


def test_previos_un_panel_por_escenario_con_phi_cero_del_caso_base(tmp_path):
    tablas = tablas_de_juguete(tmp_path / "tablas")
    datos = fi.previos(tablas, tmp_path / "previos.png")
    assert (tmp_path / "previos.png").stat().st_size > 0
    assert datos["vías estratégicas"] == {"φ": [0.0, 0.5, 1.0], "hoy": [45.0, 63.0, 81.0], "óptima": [70.0, 79.0, 99.0]}
    assert datos["autopistas"]["óptima"] == [70.0, 72.0, 74.0]


def test_siniestros_barras_y_dispersion_con_el_rho_de_la_tabla(tmp_path):
    tablas = tablas_de_juguete(tmp_path / "tablas")
    datos = fi.siniestros(tablas, tmp_path / "siniestros.png")
    assert (tmp_path / "siniestros.png").stat().st_size > 0
    assert datos["barras"] == {"56 cámaras": [9.0, 15.0, 25.0], "43 en línea": [7.0, 12.0, None]}
    assert datos["rho"] == pytest.approx(0.8)
    assert datos["puntos"] == 4


def test_arquitectura_solo_nombres_y_letra_legible(tmp_path):
    datos = fi.arquitectura(tmp_path / "arquitectura.png")
    assert (tmp_path / "arquitectura.png").stat().st_size > 0
    assert len(datos["cajas"]) == 10 and "run.py" in datos["cajas"] and "Aplicación web" in datos["cajas"]
    assert datos["letra_minima"] >= 9          # impresa a unos 14 cm de ancho queda sobre 8 pt


def test_todas_salta_siniestros_si_no_hay_tabla(tmp_path):
    tablas = tablas_de_juguete(tmp_path / "tablas", con_siniestros=False)
    escritas = fi.todas(tablas, tmp_path / "figuras")
    assert sorted(p.name for p in escritas) == ["arquitectura.png", "curva_alfa.png", "escenarios.png",
                                                "previos_phi.png"]
    tablas_de_juguete(tmp_path / "tablas")
    assert "siniestros.png" in [p.name for p in fi.todas(tablas, tmp_path / "figuras")]


def test_curva_alfa_escenarios_y_phi_con_ejes_mas_grandes_y_oscuros():
    assert fi.ESTILO_EJES["axes.labelsize"] > fi.ESTILO["axes.labelsize"]
    assert fi.ESTILO_EJES["xtick.labelsize"] > fi.ESTILO["xtick.labelsize"]
    assert fi.ESTILO_EJES["axes.labelcolor"] == fi.ESTILO_EJES["ytick.color"] == fi.TINTA
