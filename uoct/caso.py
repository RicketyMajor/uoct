"""El caso de estudio (comuna de Santiago) armado una vez: lo comparten run.py y la app."""
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from . import cobertura as cob
from . import datos, georef, grafo

# Ubicaciones de las cámaras municipales que ve la UOCT, si algún día se obtienen (columnas lat, lon).
MUNICIPALES = Path(__file__).resolve().parent.parent / "data" / "procesados" / "camaras_municipales.csv"
ESCENARIOS = ("ninguno", "vías estratégicas", "ubicaciones reales")


@dataclass
class Caso:
    G: object          # red proyectada a UTM 19S
    pol: object        # polígono de la comuna
    F: list            # cruces semaforizados
    cams: object       # GeoDataFrame de las 56 cámaras, con la georreferencia corregida
    C: list            # nodo de cada cámara (con repetidos)
    C_ef: list         # nodo de cada cámara en línea
    w: dict            # peso por jerarquía de cada cruce de F


def cargar(data, inventario):
    """Red, F, las cámaras de la comuna (cada una en su cruce, corregido por los nombres de sus
    calles) y los pesos por jerarquía."""
    G, pol, sem = grafo.cargar(data)
    F = grafo.cruces_F(G, sem, pol)
    cams = grafo.asignar_camaras(G, F, datos.camaras_comuna(datos.leer_inventario(inventario)), pol)
    cams = georef.corregir(G, F, cams)
    return Caso(G=G, pol=pol, F=F, cams=cams, C=list(cams["nodo"]), C_ef=list(cams.loc[cams["en_linea"], "nodo"]),
                w=cob.pesos_jerarquia(G, F))


def vecindad(caso, R, dirigida=True):
    """N para el radio R (m, por la red). Dirigida: una cámara cubre los cruces aguas arriba
    de ella (el caso base); no dirigida: sin sentidos de tránsito (sensibilidad)."""
    return cob.vecinos(cob.distancias(caso.G, caso.F, R, dirigida=dirigida), R)


def municipales(caso, ruta=MUNICIPALES, max_m=50):
    """Cada cámara municipal del CSV a su cruce de F más cercano, si está a ≤ max_m."""
    ruta = Path(ruta)
    if not ruta.exists():
        raise ValueError(f"No existe {ruta.name}: el escenario «ubicaciones reales» necesita "
                         f"ese CSV con columnas lat y lon en {ruta.parent}")
    df = pd.read_csv(ruta)
    xy = gpd.GeoSeries(gpd.points_from_xy(df["lon"], df["lat"]), crs=4326).to_crs(caso.G.graph["crs"])
    d, k = cKDTree([(caso.G.nodes[j]["x"], caso.G.nodes[j]["y"]) for j in caso.F]).query(np.c_[xy.x, xy.y])
    return {caso.F[a] for a, m in zip(k, d) if m <= max_m}


def previos(caso, N, escenario, ruta=MUNICIPALES):
    """Cruces que la UOCT ya ve por las cámaras municipales (KS, K4). Una cámara municipal cubre
    como cualquier cámara del modelo: los cruces a ≤ R de ella.
    «ninguno»: sin cobertura externa (el caso base). «vías estratégicas»: una cámara en cada cruce
    de F sobre una vía troncal o primaria, como dice el Oficio 38989/2026. «ubicaciones reales»:
    las del CSV de las cámaras municipales."""
    if escenario == "ninguno":
        return set()
    if escenario == "vías estratégicas":
        return cob.cubiertos_por(N, cob.troncales(caso.G, caso.F))
    if escenario == "ubicaciones reales":
        return cob.cubiertos_por(N, municipales(caso, ruta))
    raise ValueError(f"Escenario desconocido: {escenario!r}; los posibles son {', '.join(ESCENARIOS)}")
