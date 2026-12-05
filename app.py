"""App del proyecto UOCT: ¿dónde deberían estar las cámaras de la UOCT en la comuna de Santiago y cómo
se llega ahí desde donde están hoy?   streamlit run app.py
La app solo dibuja: cada escenario lo calcula uoct.caso.resolver con los datos de data/ (no baja nada)."""
import subprocess
from pathlib import Path

import streamlit as st
from streamlit_folium import st_folium

from uoct import caso as cs
from uoct.mapa import mapa_folium

RAIZ = Path(__file__).parent
DATA = RAIZ / "data"
INVENTARIO = DATA / "Inventario_CCTV_RM_Actualizado_31-08-2026.xlsx"
REPO = "github.com/RicketyMajor/uoct"
COLORES = {"Cruce semaforizado": "gray", "Cruce ya visto por cámaras municipales": "orange",
           "Cámara que se queda": "green", "Cámara que se mueve": "red", "Ubicación nueva": "blue"}
SIN_LIMITE = "sin límite"

st.set_page_config(page_title="Cámaras de la UOCT en Santiago", layout="wide")


@st.cache_resource(show_spinner="Cargando la red vial, los cruces semaforizados y las cámaras…")
def caso():
    return cs.cargar(DATA, INVENTARIO)


@st.cache_data(show_spinner="Resolviendo el modelo…", max_entries=64)
def resolver(solo_en_linea, R, dirigida, alfa, escenario, phi, B, limite):
    return cs.resolver(caso(), solo_en_linea, R, dirigida, alfa, escenario, phi, B, limite)


def commit():
    """El commit que está corriendo: el zip de la entrega lleva el mismo en su nombre."""
    try:
        sha = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=RAIZ, text=True).strip()
        cambios = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"],
                                          cwd=RAIZ, text=True).strip()
        return sha + (" (con cambios sin commit)" if cambios else "")
    except (OSError, subprocess.CalledProcessError):
        return "desconocido"


def coma(x, decimales=1):
    return f"{x:.{decimales}f}".replace(".", ",")


with st.sidebar:
    st.header("Escenario")
    camaras = st.radio("Cámaras de la UOCT en la comuna", ["56 (todas)", "43 (solo las en línea)"], key="camaras")
    st.caption("Con 43, el modelo solo reubica las cámaras que hoy transmiten.")
    R = st.select_slider("Radio de cobertura (m, por las calles)", [100, 150, 200, 250, 300, 400], value=300, key="R")
    st.caption("Una cámara cubre los cruces semaforizados que están a esa distancia o menos, medida por la red vial.")
    sentido = st.radio("Sentido de la distancia", ["Aguas arriba (caso base)", "Sin sentido"], key="sentido")
    st.caption("Aguas arriba: la cámara cubre los cruces desde donde se llega a ella respetando el sentido de "
               "las calles. Sin sentido: como si todas fueran de doble sentido.")
    B = st.select_slider("Traslados permitidos (B)", [0, 5, 10, 15, 20, 30, 40, SIN_LIMITE], value=SIN_LIMITE, key="B")
    st.caption("Con un límite, la mejor cobertura que se alcanza moviendo a lo más B cámaras.")
    alfa = st.select_slider("Cobertura exigida (α)", [0.85, 0.95, 0.99, 1.0], value=1.0, key="alfa",
                            format_func=lambda a: coma(a, 2), disabled=B != SIN_LIMITE)
    st.caption("α: se exige al menos α × la cobertura máxima y, entre esas configuraciones, se elige la que mueve "
               "menos cámaras. Con α = 1, la cobertura máxima. No se usa si hay un límite de traslados.")
    escenario = st.selectbox("Cámaras municipales que la UOCT ya ve",
                             ["ninguno", "vías estratégicas"] + (["ubicaciones reales"] if cs.MUNICIPALES.exists() else []),
                             key="escenario")
    st.caption("No hay un listado de sus ubicaciones: «vías estratégicas» supone una cámara municipal en cada "
               "cruce semaforizado de una vía troncal o primaria.")
    phi = st.select_slider("Aporte de una cámara municipal (φ)", [0.25, 0.5, 0.75, 1.0], value=0.5, key="phi",
                           format_func=lambda p: coma(p, 2), disabled=escenario == "ninguno")
    st.caption("φ: fracción del peso de un cruce que cubre una cámara municipal; la UOCT la ve, pero no la "
               "controla. Con φ = 1 vale lo mismo que una cámara propia.")
    limite = st.number_input("Tope de tiempo del solver (s)", 5, 600, 60, key="limite")
    st.caption("Si HiGHS no prueba el óptimo antes del tope, se muestra la mejor solución que encontró y su gap.")

st.title("¿Dónde deberían estar las cámaras de la UOCT en Santiago?")
st.markdown("Cada cruce semaforizado de la comuna pesa según el tránsito diario típico de las calles que llegan a él, "
            "y la **cobertura** es la fracción de ese peso que ve al menos una cámara. El modelo de cobertura máxima "
            "(MCLP, resuelto con HiGHS) elige dónde poner las cámaras y, entre las configuraciones igual de buenas, "
            "la que conserva más ubicaciones de hoy; la asignación húngara decide qué cámara va a cada lugar nuevo "
            "con el menor recorrido.")

r = resolver(camaras.startswith("43"), R, sentido.startswith("Aguas"), alfa, escenario,
             phi if escenario != "ninguno" else 0.0, None if B == SIN_LIMITE else B, limite)
col = st.columns(5)
col[0].metric("Cobertura hoy", f"{coma(r['cobertura_hoy'])} %")
col[1].metric("Cobertura óptima" if alfa == 1.0 and B == SIN_LIMITE else "Cobertura del plan",
              f"{coma(r['cobertura_plan'])} %")
col[2].metric("Traslados", r["traslados"])
col[3].metric("Tiempo del solver", f"{coma(r['segundos'])} s")
col[4].metric("Gap", f"{coma(100 * r['gap'], 2)} %",
              help="Distancia relativa entre la mejor solución encontrada y la cota del solver; 0 % es el óptimo.")
st.caption(f"Se quedan {r['se_quedan']} de las {r['ubicaciones']} ubicaciones de hoy ({r['camaras']} cámaras); "
           f"los traslados suman {coma(r['km'])} km por la red. "
           + ("HiGHS probó que la solución es la óptima." if r["optimo"] else
              "HiGHS llegó al tope de tiempo sin probar el óptimo: es la mejor solución que encontró.")
           + (f" Las cámaras municipales aportan {coma(r['cobertura_externa'])} % de cobertura, incluido en las "
              "dos cifras." if escenario != "ninguno" else ""))

capas = [(capa, list(zip(g["lat"], g["lon"], g["calles"])), COLORES[capa])
         for capa, g in r["puntos"].groupby("capa", sort=False)]
st_folium(mapa_folium(capas, list(r["flechas"].itertuples(index=False, name=None))),
          height=600, use_container_width=True, returned_objects=[])
st.caption("Líneas rojas: cada traslado, desde la cámara que se mueve hasta su ubicación nueva. "
           "Al pasar el mouse sobre un punto se ven las calles del cruce.")

st.subheader("Qué cámara va a dónde")
if r["plan"].empty:
    st.info("Esta configuración no mueve ninguna cámara.")
else:
    st.dataframe(r["plan"].rename(columns={"desde": "Desde (calles del cruce)", "hasta": "Hasta (calles del cruce)",
                                           "metros": "Metros por la red"}),
                 hide_index=True,
                 column_config={"Desde (calles del cruce)": st.column_config.TextColumn(width="large"),
                                "Hasta (calles del cruce)": st.column_config.TextColumn(width="large"),
                                "Metros por la red": st.column_config.NumberColumn(format="%.0f", width="small")})

st.caption(f"Código: {REPO} · commit {commit()} · Datos: inventario CCTV de la UOCT al 31-08-2026 y "
           "OpenStreetMap (descarga del 2026-10-11).")
