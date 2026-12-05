"""Figuras del informe que se dibujan desde las tablas de run.py (out/tablas/*.csv), nunca desde constantes:
la curva α, los escenarios de 56 y 43 cámaras, la cobertura previa con φ y los siniestros.

Estilo común: líneas de 2 px, marcadores con anillo blanco, barras delgadas con su valor en la punta,
grilla horizontal fina y gris, texto en tinta negra o gris (nunca del color de la serie). Colores por
entidad, los mismos en todas: 56 cámaras en azul y 43 en línea en naranjo; «hoy» en gris cuando es el
contexto de la óptima. Cada figura devuelve los números que dibujó, para el test."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

AZUL, NARANJO = "#257de0", "#f47230"       # categóricos 1 y 2 (validados para daltonismo)
TINTA, TINTA_2, GRILLA, EJE, GRIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#9c9c9c"
COLOR = {"56 cámaras": AZUL, "43 en línea": NARANJO}
ESTILO = {"font.size": 9, "axes.titlesize": 9, "axes.labelsize": 9, "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
          "legend.fontsize": 8.5, "text.color": TINTA, "axes.labelcolor": TINTA_2, "xtick.color": TINTA_2,
          "ytick.color": TINTA_2, "axes.edgecolor": EJE, "axes.linewidth": 0.8, "savefig.dpi": 300}
# Ejes más grandes y oscuros en las figuras que van a media página (curva α, escenarios y φ).
LETRA_EJES = 10.5
ESTILO_EJES = {**ESTILO, "axes.labelsize": LETRA_EJES, "xtick.labelsize": 9.5, "ytick.labelsize": 9.5,
               "axes.labelcolor": TINTA, "xtick.color": TINTA, "ytick.color": TINTA}
ESCENARIOS_PHI = {"vías estratégicas": "Cámaras municipales en las vías\ntroncales y primarias",
                  "autopistas": "Cámaras de autopista\ndentro de la comuna"}


def _leer(tablas, nombre):
    return pd.read_csv(Path(tablas) / f"{nombre}.csv")


def _numero(texto):
    """'0,99' → 0.99; '—' (sin cobertura externa) → 0."""
    texto = str(texto).strip()
    return 0.0 if texto in ("—", "") else float(texto.replace(",", "."))


def _coma(x, decimales=1):
    return f"{x:.{decimales}f}".replace(".", ",")


def _ejes(ax, eje_y=True):
    """Solo el eje inferior y una grilla horizontal fina detrás de los datos."""
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", color=EJE)
    if eje_y:
        ax.grid(axis="y", color=GRILLA, linewidth=0.8)
    ax.set_axisbelow(True)


def _leyenda(ax, **kw):
    ax.legend(frameon=False, handlelength=1.6, borderaxespad=0.2, **kw)


def _barras(ax, categorias, series, ancho=0.34):
    """Columnas agrupadas: una por serie en cada categoría, separadas por un hueco blanco y con su valor
    encima. series: {nombre: [valor o None por categoría]}."""
    x = np.arange(len(categorias))
    for k, (nombre, valores) in enumerate(series.items()):
        pos = x + (k - (len(series) - 1) / 2) * ancho
        hay = [v is not None for v in valores]
        alto = [v for v in valores if v is not None]
        ax.bar(pos[hay], alto, width=ancho, color=COLOR[nombre], edgecolor="white", linewidth=1.2, label=nombre)
        for p, v in zip(pos[hay], alto):
            ax.text(p, v + 1, _coma(v), ha="center", va="bottom", fontsize=8, color=TINTA)
    ax.set_xticks(x, categorias)
    _ejes(ax)


def curva_alfa(tablas, ruta):
    """(a) Cobertura óptima frente a traslados mínimos al exigir f ≥ α·f*, para 56 y 43 cámaras."""
    df = _leer(tablas, "alfa")
    datos = {}
    with plt.rc_context(ESTILO_EJES):
        fig, ax = plt.subplots(figsize=(6.0, 3.3))
        for grupo, g in df.groupby("cámaras", sort=False):
            puntos = sorted((int(t), float(f), _numero(a)) for t, f, a in zip(g["traslados"], g["f %"], g["α"]))
            datos[grupo] = puntos
            t, f, a = zip(*puntos)
            ax.plot(t, f, "-o", color=COLOR[grupo], lw=2, ms=7, mec="white", mew=1.5, label=grupo,
                    solid_capstyle="round")
            for ti, fi, ai in puntos:            # α junto a cada punto: es el parámetro de la curva
                ax.annotate(f"α = {_coma(ai, 2).rstrip('0').rstrip(',')}", (ti, fi), xytext=(0, 7),
                            textcoords="offset points", ha="center", fontsize=7.5, color=TINTA_2)
        ax.set_xlabel("Traslados mínimos")
        ax.set_ylabel("Cobertura (% del peso total de los cruces)")
        ax.set_ylim(min(df["f %"]) - 6, max(df["f %"]) + 5)
        ax.set_xlim(0, max(df["traslados"]) + 4)
        _ejes(ax)
        _leyenda(ax, loc="lower right")
        fig.savefig(ruta, bbox_inches="tight")
        plt.close(fig)
    return datos


def escenarios(tablas, ruta):
    """(b) Cobertura de hoy, del voraz y óptima, con las 56 cámaras y con solo las 43 en línea."""
    df = _leer(tablas, "escenario_43").set_index("configuración")
    datos = {g: [float(df.loc[g, c]) for c in ("f(actual) %", "voraz %", "óptimo %")] for g in df.index}
    with plt.rc_context(ESTILO_EJES):
        fig, ax = plt.subplots(figsize=(5.2, 3.0))
        _barras(ax, ["Hoy", "Voraz", "Óptima"], datos)
        ax.set_ylabel("Cobertura (% del peso total de los cruces)")
        ax.set_ylim(0, max(max(v) for v in datos.values()) * 1.18)
        _leyenda(ax, loc="upper left", ncol=2)
        fig.savefig(ruta, bbox_inches="tight")
        plt.close(fig)
    return datos


def previos(tablas, ruta):
    """(c) Cobertura de hoy y óptima según φ, un panel por escenario de cámaras externas. φ = 0 es el caso
    base (fila «ninguno»); con φ > 0 es una cota superior, porque la UOCT ve esas cámaras pero no las dirige."""
    df = _leer(tablas, "previos")
    base = df[df["escenario"] == "ninguno"].iloc[0]
    datos = {}
    for esc in [e for e in ESCENARIOS_PHI if e in set(df["escenario"])]:
        g = df[df["escenario"] == esc].assign(phi=lambda d: d["φ"].map(_numero)).sort_values("phi")
        datos[esc] = {"φ": [0.0, *g["phi"]], "hoy": [float(base["f(actual) %"]), *map(float, g["f(actual) %"])],
                      "óptima": [float(base["óptimo %"]), *map(float, g["óptimo %"])]}
    with plt.rc_context(ESTILO_EJES):
        fig, axes = plt.subplots(1, len(datos), figsize=(6.4, 3.0), sharey=True, squeeze=False)
        for ax, (esc, d) in zip(axes[0], datos.items()):
            ax.plot(d["φ"], d["hoy"], "-o", color=GRIS, lw=2, ms=6, mec="white", mew=1.5, label="Hoy")
            ax.plot(d["φ"], d["óptima"], "-o", color=AZUL, lw=2, ms=7, mec="white", mew=1.5, label="Óptima")
            for serie in ("hoy", "óptima"):                 # el valor en el extremo de cada línea
                ax.annotate(_coma(d[serie][-1]), (d["φ"][-1], d[serie][-1]), xytext=(5, 0),
                            textcoords="offset points", va="center", fontsize=8, color=TINTA)
            ax.set_title(ESCENARIOS_PHI[esc], color=TINTA, loc="left")
            ax.set_xticks(d["φ"], ["0\n(caso base)" if p == 0 else _coma(p, 2).rstrip("0").rstrip(",")
                                   for p in d["φ"]])
            ax.set_xlim(-0.08, 1.2)
            _ejes(ax)
        axes[0][0].set_ylabel("Cobertura (% del peso total de los cruces)")
        axes[0][0].set_ylim(0, 105)
        _leyenda(axes[0][0], loc="lower right")
        fig.supxlabel("φ: fracción del peso de un cruce que cubre una cámara externa (φ > 0: cota superior)",
                      fontsize=LETRA_EJES, color=TINTA, y=-0.06)
        fig.savefig(ruta, bbox_inches="tight")
        plt.close(fig)
    return datos


def siniestros(tablas, ruta):
    """(d) Izquierda: siniestros de la comuna en cruces cubiertos, hoy, en la configuración óptima y en la de
    referencia (el MCLP con los siniestros como peso). Derecha: siniestros de cada cruce frente a su peso por
    jerarquía, con el ρ de Spearman de la tabla."""
    df = _leer(tablas, "siniestros")
    partes = df["configuración"].str.rsplit(", ", n=1, expand=True)
    df["tipo"], df["grupo"] = partes[0].str.split(" (", regex=False).str[0], partes[1]
    tipos = {"Hoy": "Hoy", "Óptima": "Óptima", "Referencia": "Referencia\n(peso = siniestros)"}
    barras = {g: [float(df.loc[(df["grupo"] == g) & (df["tipo"] == t), "% de la comuna"].iloc[0])
                  if ((df["grupo"] == g) & (df["tipo"] == t)).any() else None for t in tipos]
              for g in COLOR if g in set(df["grupo"])}
    cruces = _leer(tablas, "siniestros_por_cruce")
    corr = _leer(tablas, "siniestros_correlacion").iloc[0]
    rho = float(corr["ρ de Spearman"])
    with plt.rc_context(ESTILO):
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 3.1), gridspec_kw={"width_ratios": [1.15, 1]})
        _barras(ax1, list(tipos.values()), barras)
        ax1.set_ylabel("Siniestros en cruces cubiertos\n(% de los de la comuna)")
        ax1.set_ylim(0, max(v for vs in barras.values() for v in vs if v is not None) * 1.2)
        _leyenda(ax1, loc="upper left")
        rng = np.random.default_rng(0)            # dispersión horizontal leve: muchos cruces comparten peso
        x = cruces["peso_jerarquia"] / 1000 + rng.uniform(-0.25, 0.25, len(cruces))
        ax2.scatter(x, cruces["siniestros"], s=10, color=AZUL, alpha=0.45, linewidths=0)
        ax2.set_xlabel("Peso por jerarquía del cruce (miles de veh/día)")
        ax2.set_ylabel("Siniestros en el cruce, 2020 a 2025")
        ax2.set_title(f"ρ de Spearman = {_coma(rho, 2)} ({int(corr['cruces'])} cruces)", color=TINTA, loc="left")
        ax2.set_ylim(bottom=-1)
        ax2.set_xlim(left=0)
        _ejes(ax2)
        ax2.grid(axis="x", color=GRILLA, linewidth=0.8)
        fig.tight_layout(w_pad=2.5)
        fig.savefig(ruta, bbox_inches="tight")
        plt.close(fig)
    return {"barras": barras, "rho": rho, "puntos": len(cruces)}


TIPOS_CAJA = {"datos": ("#f0f0f0", GRIS, "Datos"), "codigo": ("#dcebfc", AZUL, "Código del repositorio"),
              "salida": ("#fde3d3", NARANJO, "Salidas y entregables")}
# Cajas del diagrama: nombre, tipo, columna y fila (en pulgadas desde abajo a la izquierda, centro de la caja).
CAJAS = {"inventario": ("Inventario CCTV", "datos", 0, 0.0), "osm": ("OpenStreetMap", "datos", 0, 1.0),
         "conaset": ("Siniestros CONASET", "datos", 0, 2.0), "caso": ("Caso de estudio", "codigo", 1, 0.5),
         "modelos": ("Modelos (HiGHS)", "codigo", 1, 1.5), "run": ("run.py", "codigo", 1, 2.5),
         "app": ("Aplicación web", "salida", 2, 1.5), "tablas": ("Tablas y figuras", "salida", 2, 2.5),
         "sincronizar": ("sincronizar.py", "codigo", 2, 3.5), "informe": ("Informe", "salida", 1, 3.5)}
FLECHAS = [("inventario", "caso"), ("osm", "caso"), ("caso", "modelos"), ("modelos", "run"), ("conaset", "run"),
           ("modelos", "app"), ("run", "tablas"), ("tablas", "sincronizar"), ("sincronizar", "informe")]


def arquitectura(ruta, letra=9):
    """El diagrama de la arquitectura para el informe: solo el nombre de cada pieza, para que se lea impreso
    a unos 14 cm de ancho (figura de 5,8 × 2,6 pulgadas, letra de 9 pt). No sale de los datos."""
    ancho, alto, x0, dx, y0, dy = 1.75, 0.34, 0.92, 1.95, 2.4, 0.6
    centro = {k: (x0 + dx * c, y0 - dy * f) for k, (_, _, c, f) in CAJAS.items()}
    with plt.rc_context(ESTILO):
        fig, ax = plt.subplots(figsize=(5.8, 2.6))
        ax.set_xlim(0, 5.8)
        ax.set_ylim(0, 2.6)
        ax.set_axis_off()
        for k, (texto, tipo, _, _) in CAJAS.items():
            x, y = centro[k]
            relleno, borde, _ = TIPOS_CAJA[tipo]
            ax.add_patch(matplotlib.patches.FancyBboxPatch((x - ancho / 2, y - alto / 2), ancho, alto,
                                                           boxstyle="round,pad=0.02,rounding_size=0.05",
                                                           facecolor=relleno, edgecolor=borde, linewidth=1))
            ax.text(x, y, texto, ha="center", va="center", fontsize=letra, color=TINTA)
        for a, b in FLECHAS:
            (xa, ya), (xb, yb) = centro[a], centro[b]
            if abs(ya - yb) < 1e-9:                       # misma fila: de borde lateral a borde lateral
                inicio = (xa + np.sign(xb - xa) * ancho / 2, ya)
                fin = (xb - np.sign(xb - xa) * ancho / 2, yb)
            elif abs(xa - xb) < 1e-9:                     # misma columna: de borde inferior a superior
                inicio, fin = (xa, ya - alto / 2), (xb, yb + alto / 2)
            else:                                         # de una columna a la siguiente, en diagonal corta
                inicio = (xa + ancho / 2, ya)
                fin = (xb - ancho / 2, yb + np.sign(ya - yb) * alto / 4)
            ax.annotate("", xy=fin, xytext=inicio,
                        arrowprops=dict(arrowstyle="-|>", color=TINTA_2, lw=1, shrinkA=1, shrinkB=1))
        xl = x0 + 2 * dx - ancho / 2                       # la leyenda, arriba a la derecha (columna vacía)
        for i, (relleno, borde, nombre) in enumerate(TIPOS_CAJA.values()):
            ax.add_patch(matplotlib.patches.Rectangle((xl, y0 + 0.1 - 0.24 * i), 0.18, 0.13, facecolor=relleno,
                                                      edgecolor=borde, linewidth=1))
            ax.text(xl + 0.27, y0 + 0.165 - 0.24 * i, nombre, va="center", fontsize=letra, color=TINTA_2)
        fig.savefig(ruta, bbox_inches="tight")
        plt.close(fig)
    return {"cajas": [t for t, *_ in CAJAS.values()], "letra_minima": letra}


def todas(tablas, figuras):
    """Las figuras de este módulo en `figuras`; la de siniestros, solo si run.py escribió su tabla."""
    figuras = Path(figuras)
    figuras.mkdir(parents=True, exist_ok=True)
    hechas = [(lambda _, ruta: arquitectura(ruta), "arquitectura.png"), (curva_alfa, "curva_alfa.png"),
              (escenarios, "escenarios.png"), (previos, "previos_phi.png")]
    if (Path(tablas) / "siniestros.csv").exists():
        hechas.append((siniestros, "siniestros.png"))
    for fn, nombre in hechas:
        fn(tablas, figuras / nombre)
    return [figuras / nombre for _, nombre in hechas]
