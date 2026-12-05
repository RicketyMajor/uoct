"""salidas.figura_estado: la figura 1 del informe (cámaras de hoy sobre los cruces semaforizados)."""
import pandas as pd
from shapely.geometry import box

from uoct import salidas

from .test_georef import red_chica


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
