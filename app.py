"""App del proyecto UOCT: ¿dónde deberían estar las cámaras de la UOCT en la comuna de Santiago y cómo
se llega ahí desde donde están hoy?   streamlit run app.py
La app solo dibuja: cada escenario lo calcula uoct.caso.resolver con los datos de data/ (no baja nada).
El tema (claro u oscuro) sigue al sistema y se cambia en ⋮ → Settings; los colores están en
.streamlit/config.toml y, los del mapa, en uoct/mapa.py."""
import subprocess
import zlib
from pathlib import Path

import pandas as pd
import streamlit as st
from streamlit_folium import st_folium

from uoct import caso as cs
from uoct.mapa import CLAVE, VISTAS, leyenda, mapa_plan

RAIZ = Path(__file__).parent
DATA = RAIZ / "data"
INVENTARIO = DATA / "Inventario_CCTV_RM_Actualizado_31-08-2026.xlsx"
REPO = "github.com/RicketyMajor/uoct"
SIN_LIMITE = "sin límite"
NB = "\u00a0"   # espacio no separable entre una cifra y su unidad: «46,0 %» no se parte en dos líneas
CAMARAS = ["56 (todas)", "43 (solo las en línea)"]
SENTIDOS = ["Respetarlo (aguas arriba, caso base)", "Ignorarlo (doble vía)"]
MUNICIPALES = ["ninguno", "vías estratégicas"] + (["ubicaciones reales"] if cs.MUNICIPALES.exists() else [])
# El caso base y los 4 escenarios de la demo: un botón escribe sus valores en st.session_state.
BASE = {"camaras": CAMARAS[0], "R": 300, "sentido": SENTIDOS[0], "B": SIN_LIMITE, "alfa": 1.0,
        "escenario": "ninguno", "phi": 0.5, "limite": 60}
ESCENARIOS = {"Caso base": {},
              f"10 traslados (B{NB}={NB}10)": {"B": 10},
              "Solo las 43 en línea": {"camaras": CAMARAS[1]},
              f"Con municipales (φ{NB}={NB}0,5)": {"escenario": "vías estratégicas", "phi": 0.5}}
INTRO = ("Cada cruce semaforizado de la comuna pesa según el tránsito diario típico de las calles que llegan a él, "
         "y la **cobertura** es la fracción de ese peso que ve al menos una cámara. El modelo de cobertura máxima "
         "(MCLP, resuelto con HiGHS) elige dónde poner las cámaras y, entre las configuraciones igual de buenas, "
         "la que conserva más ubicaciones de hoy; la asignación húngara decide qué cámara va a cada lugar nuevo "
         "con el menor recorrido.")
AYUDA = {
    "camaras": "Con 43, el modelo solo reubica las cámaras que hoy transmiten. Las 56 cámaras están en "
               "54 ubicaciones: hay cruces con más de una.",
    "R": "Una cámara cubre los cruces semaforizados que están a esa distancia o menos, medida por la red vial.",
    "sentido": "Respetarlo: la cámara cubre los cruces desde donde se llega a ella respetando el sentido de las "
               "calles (aguas arriba). Ignorarlo: como si todas fueran de doble vía.",
    "B": "Con un límite, la mejor cobertura que se alcanza moviendo a lo más B cámaras.",
    "alfa": "α: se exige al menos α × la cobertura máxima y, entre esas configuraciones, se elige la que mueve "
            "menos cámaras. Con α = 1, la cobertura máxima. No se usa si hay un límite de traslados.",
    "escenario": "No hay un listado de sus ubicaciones: «vías estratégicas» supone una cámara municipal en cada "
                 "cruce semaforizado de una vía troncal o primaria.",
    "phi": "φ: fracción del peso de un cruce que cubre una cámara municipal; la UOCT la ve, pero no la controla. "
           "Con φ = 1 vale lo mismo que una cámara propia.",
    "limite": "Si HiGHS no prueba el óptimo antes del tope, se muestra la mejor solución que encontró y su gap. "
              "Entre 5 y 120 s.",
    "gap": "Distancia relativa entre la mejor solución encontrada y la cota del solver; 0 % es el óptimo.",
}
# Encabezados de la tabla y su «?» (versión 3 de la maqueta).
COLUMNAS = {"N.º": "Número del traslado en el mapa, del más largo al más corto.",
            "Desde": "Calles del cruce donde está hoy la cámara que se traslada.",
            "Hasta": "Calles del cruce de su ubicación nueva.",
            "Metros": "Metros por la red vial entre los dos cruces, sin sentido de tránsito."}
CHECK = ":red[:material/check:]"   # el check del escenario activo, en el botón y en la línea de escenario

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


def coma(x, decimales=1, signo=False):
    return f"{x:{'+' if signo else ''}.{decimales}f}".replace(".", ",")


def efectivos(d):
    """Los parámetros que de verdad entran en resolver(): φ solo con cámaras municipales y α solo sin límite
    de traslados; el tope del solver no define el escenario."""
    return {k: v for k, v in d.items()
            if k != "limite" and not (k == "phi" and d["escenario"] == "ninguno")
            and not (k == "alfa" and d["B"] != SIN_LIMITE)}


def aplicar(nombre):
    st.session_state.update({**BASE, **ESCENARIOS[nombre]})


for k, v in BASE.items():
    st.session_state.setdefault(k, v)
actuales = efectivos({k: st.session_state[k] for k in BASE})
activo = next((n for n, d in ESCENARIOS.items() if efectivos({**BASE, **d}) == actuales), None)
tema = st.context.theme.type or "light"   # None en la primera carga: claro
TINTA = {"light": "#191919", "dark": "#EFEFEF"}[tema]   # textColor de config.toml

# CSS: casi todo sobre las clases st-key-<key> que Streamlit documenta. Los selectores con data-testid
# (stMetricValue, stSliderTickBar) son frágiles: si fallan, solo se pierde un tamaño o una visibilidad.
inactivos = [i for i, n in enumerate(ESCENARIOS) if n != activo]
st.html("<style>"
        # títulos sin el relleno de Streamlit: el de la barra y el del área principal, a la misma altura
        ".st-key-cabecera h1, .st-key-lateral-titulo h2 { padding-top: 0; padding-bottom: 0; }"
        ".st-key-cabecera h1 { padding-bottom: .5rem; }"
        ".st-key-grupo-camaras h3, .st-key-grupo-traslados h3, .st-key-mapa h2 { padding-top: 0; }"
        ".st-key-respuesta p { font-size: 1.375rem; line-height: 1.4; }"
        ".st-key-chip { border: 1px solid #FF4B4B; border-radius: .375rem; background: rgba(255, 75, 75, .1); "
        "padding: 0 .5rem; }"
        ".st-key-chip p { font-size: .875rem; }"
        ".st-key-cifra-tras { border-left: 1px solid rgba(128, 128, 128, .3); padding-left: 1.5rem; }"
        ".st-key-flecha { padding-bottom: .5rem; }"   # a media altura de «46,0 %»
        + "".join(f".st-key-esc-{i} button > div {{ justify-content: flex-start; }}" for i in range(len(ESCENARIOS)))
        # el hueco del check en los botones inactivos: el texto no salta al activarse
        + "".join(f".st-key-esc-{i} button p {{ padding-left: 1.2em; }}" for i in inactivos)
        + (f".st-key-esc-{list(ESCENARIOS).index(activo)} button {{ background: rgba(255, 75, 75, .1); "
           "border-color: #FF4B4B; }" if activo else "")
        + ".st-key-grupo-camaras, .st-key-grupo-traslados { border-top: 1px solid rgba(128, 128, 128, .3); "
        "padding-top: .75rem; }"
        # el segmento elegido en tinta y negrita (el rojo sobre rosa no llegaba a 4,5:1); aria-checked es el
        # estado del role="radio" que Streamlit 1.67 pone en cada botón del control
        ".st-key-vista button[aria-checked='true'], .st-key-vista button[aria-checked='true'] p "
        f"{{ color: {TINTA}; font-weight: 600; }}"
        ".st-key-cifra-hoy [data-testid='stMetricValue'] { opacity: .72; }"
        ".st-key-cifra-plan [data-testid='stMetricValue'] { font-size: 3.25rem; font-weight: 700; }"
        "[data-testid='stSidebar'] [data-testid='stSliderTickBar'] { opacity: 1; }"
        "</style>")

with st.sidebar:
    st.container(key="lateral-titulo").header("Escenario")
    with st.container(key="escenarios", gap="xxsmall"):
        for i, nombre in enumerate(ESCENARIOS):
            st.button(f"{CHECK} **{nombre}**" if nombre == activo else nombre, key=f"esc-{i}",
                      on_click=aplicar, args=(nombre,), width="stretch")
    with st.container(key="grupo-camaras", gap="xsmall"):
        st.subheader("Cámaras y cobertura")
        camaras = st.radio("Cámaras de la UOCT en la comuna", CAMARAS, key="camaras", help=AYUDA["camaras"])
        R = st.select_slider("Radio de cobertura (m, por las calles)", [100, 150, 200, 250, 300, 400], key="R",
                             help=AYUDA["R"])
        sentido = st.radio("Sentido de las calles", SENTIDOS, key="sentido", help=AYUDA["sentido"])
    with st.container(key="grupo-traslados", gap="xsmall"):
        st.subheader("Traslados")
        B = st.select_slider("Traslados permitidos (B)", [0, 5, 10, 15, 20, 30, 40, SIN_LIMITE], key="B",
                             help=AYUDA["B"])
        alfa = st.select_slider("Cobertura exigida (α)", [0.85, 0.95, 0.99, 1.0], key="alfa",
                                format_func=lambda a: coma(a, 2), disabled=B != SIN_LIMITE, help=AYUDA["alfa"])
    with st.container(gap="xsmall"):
        with st.expander("Cámaras municipales"):
            escenario = st.selectbox("Cámaras municipales que la UOCT ya ve", MUNICIPALES, key="escenario",
                                     format_func=lambda e: "Ninguna" if e == "ninguno" else e.capitalize(),
                                     help=AYUDA["escenario"])
            phi = st.select_slider("Aporte de una cámara municipal (φ)", [0.25, 0.5, 0.75, 1.0], key="phi",
                                   format_func=lambda p: coma(p, 2), disabled=escenario == "ninguno",
                                   help=AYUDA["phi"])
        with st.expander("Opciones avanzadas"):
            limite = st.number_input("Tope de tiempo del solver (s)", 5, 120, key="limite", help=AYUDA["limite"])

dirigida = sentido == SENTIDOS[0]
args = (camaras == CAMARAS[1], R, dirigida, alfa, escenario, phi if escenario != "ninguno" else 0.0,
        None if B == SIN_LIMITE else B, limite)
r = resolver(*args)
cob_hoy, cob_plan = r["cobertura_hoy"], r["cobertura_plan"]

# Traslados del más largo al más corto: N.º es el mismo en la tabla y en el mapa (el plan no cambia).
orden = r["plan"]["metros"].sort_values(ascending=False, kind="stable").index
tabla_plan = r["plan"].loc[orden].reset_index(drop=True)
traslados = [(k + 1, *f, p.metros, p.desde, p.hasta) for k, (f, p) in
             enumerate(zip(r["flechas"].loc[orden].itertuples(index=False, name=None),
                           tabla_plan.itertuples(index=False)))]
# La celda elegida en la tabla (del rerun anterior) destaca el traslado de su fila. La clave cambia con el
# escenario, así que una selección no pasa a otro plan.
clave_tabla = f"tabla-{zlib.crc32(repr(args).encode()):08x}"
celdas = (st.session_state.get(clave_tabla) or {}).get("selection", {}).get("cells", [])
destacado = celdas[0][0] + 1 if celdas and celdas[0][0] < len(traslados) else None

with st.container(key="cabecera", gap="xxsmall"):
    st.title("¿Dónde deberían estar las cámaras de la UOCT en la comuna de Santiago?")
    with st.container(key="respuesta"):
        st.markdown(f"Moviendo **{r['traslados']}** de las {r['camaras']} cámaras, la cobertura sube de "
                    f"**{coma(cob_hoy)}{NB}%** a **{coma(cob_plan)}{NB}%**." if r["traslados"] else
                    "Esta configuración no mueve ninguna cámara.")
    partes = [f"{r['camaras']} cámaras" + (", solo las en línea" if camaras == CAMARAS[1] else ""),
              f"radio de {R}{NB}m por las calles", "aguas arriba" if dirigida else "doble vía",
              "traslados sin límite" if B == SIN_LIMITE else f"hasta {B} traslados"]
    partes += [f"α = {coma(alfa, 2)}"] if B == SIN_LIMITE else []
    partes += ["sin cámaras municipales" if escenario == "ninguno" else
               f"cámaras municipales en {escenario}, φ = {coma(phi, 2)}"]
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        if activo:   # tinta en negrita sobre el tinte, con su check: el rojo sobre rosa no llegaba a 4,5:1
            st.container(key="chip", width="content").markdown(f"{CHECK} **{activo}**")
        else:
            st.badge("Escenario propio", color="gray")
        st.caption(" · ".join(partes))

with st.container(gap="xsmall"):   # la tarjeta y su «Cómo se calcula», juntas
    with st.container(border=True, key="resultado", gap="xsmall"):
        c = st.columns([1, .15, 1.9, 1.3], vertical_alignment="bottom")
        with c[0].container(key="cifra-hoy"):
            st.metric("Cobertura hoy" + (" (con municipales)" if escenario != "ninguno" else ""),
                      f"{coma(cob_hoy)}{NB}%")
        c[1].container(key="flecha").markdown(":material/arrow_forward:")
        with c[2].container(key="cifra-plan", horizontal=True, vertical_alignment="bottom", gap="small"):
            st.metric("Cobertura óptima" if alfa == 1.0 and B == SIN_LIMITE else "Cobertura del plan",
                      f"{coma(cob_plan)}{NB}%", width="content")
            if r["traslados"]:
                mejora = cob_plan - cob_hoy
                st.badge(f"{coma(mejora, signo=True)}{NB}puntos", color="blue",
                         icon=":material/arrow_upward:" if mejora >= 0 else ":material/arrow_downward:")
        with c[3].container(key="cifra-tras", gap="xxsmall"):
            st.metric("Traslados", r["traslados"], delta=f"{coma(r['km'])}{NB}km por la red", delta_color="off",
                      delta_arrow="off",
                      help=f"Las {r['camaras']} cámaras están en {r['ubicaciones']} ubicaciones: hay cruces con más "
                           "de una cámara. Cada traslado mueve una cámara.")
            st.caption(f"Se quedan {r['se_quedan']} de {r['ubicaciones']} ubicaciones")
        st.caption(":material/check_circle: "
                   + ("HiGHS probó que la solución es la óptima" if r["optimo"] else
                      "HiGHS llegó al tope de tiempo sin probar el óptimo: es la mejor solución que encontró")
                   + (f" · Las cámaras municipales aportan {coma(r['cobertura_externa'])}{NB}% de cobertura, "
                      "incluido en las dos cifras" if escenario != "ninguno" else "")
                   + f" · Tiempo del solver **{coma(r['segundos'])}{NB}s** · Gap **{coma(100 * r['gap'], 2)}{NB}%**",
                   help=AYUDA["gap"])

    with st.expander("Cómo se calcula"):
        st.container(width=720).markdown(INTRO)

with st.container(key="mapa", gap="xsmall"):
    a, b = st.columns([3, 2], vertical_alignment="center")
    a.header("El plan en el mapa")
    vista = b.container(horizontal_alignment="right").segmented_control(
        "Qué mostrar en el mapa", list(VISTAS), default="Traslados", required=True, key="vista",
        label_visibility="collapsed")
    presentes = {CLAVE[k] for k in r["puntos"]["capa"].unique()} | ({"lineas"} if traslados else set())
    st.html(leyenda(tema, presentes, vista))
    st_folium(mapa_plan(list(r["puntos"].itertuples(index=False, name=None)), traslados, tema, vista,
                        destacado),
              height=560, use_container_width=True, returned_objects=[], key=f"mapa-{tema}")
    st.caption("Al pasar el mouse sobre un punto se ve qué es y las calles del cruce; sobre una línea, el número "
               "del traslado, sus metros por la red y sus dos cruces. La rueda del mouse baja la página; el zoom "
               "va con + y −.")

st.header("Qué cámara va a dónde")
if tabla_plan.empty:
    st.info("Esta configuración no mueve ninguna cámara.")
else:
    st.caption("N.º es el número del traslado en el mapa; van del más largo al más corto. Al hacer clic en una "
               "fila, ese traslado se destaca en el mapa.")
    # Metros como número entero, sin punto de miles («1174 m», como escribe la RAE las cifras de 4 dígitos):
    # así la columna ordena bien al hacer clic en su encabezado.
    tabla = pd.DataFrame({"N.º": range(1, len(tabla_plan) + 1), "Desde": tabla_plan["desde"],
                          "Hasta": tabla_plan["hasta"], "Metros": tabla_plan["metros"].round().astype(int)})
    st.dataframe(tabla, hide_index=True, row_height=36, height=36 * (min(len(tabla), 15) + 1) + 2,
                 key=clave_tabla, on_select="rerun", selection_mode="single-cell",
                 column_config={"N.º": st.column_config.NumberColumn(width=60, help=COLUMNAS["N.º"]),
                                "Desde": st.column_config.TextColumn(width="large", help=COLUMNAS["Desde"]),
                                "Hasta": st.column_config.TextColumn(width="large", help=COLUMNAS["Hasta"]),
                                "Metros": st.column_config.NumberColumn(width="small", format=f"%d{NB}m",
                                                                        help=COLUMNAS["Metros"])})

st.caption(f"Código: {REPO} · commit {commit()} · Datos: inventario CCTV de la UOCT al 31-08-2026 y "
           "OpenStreetMap (descarga del 2026-10-11).")
