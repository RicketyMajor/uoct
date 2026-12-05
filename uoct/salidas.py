"""Tablas (csv y LaTeX) y figuras del informe."""
import re
from pathlib import Path

import contextily as cx
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import patheffects  # noqa: E402
import osmnx as ox  # noqa: E402
from shapely.geometry import Point  # noqa: E402

from .mapa import mapa_folium  # noqa: E402


def numero(v, decimales=1):
    """Una celda para el informe, como las cifras de la prosa: punto de miles y coma decimal
    (2948 → «2.948»; 45,97 → «46,0» con un decimal); sí/no en vez de True/False; el resto, tal cual."""
    if isinstance(v, (bool, np.bool_)):
        return "sí" if v else "no"
    if isinstance(v, (int, np.integer)):
        return f"{v:,}".replace(",", ".")
    if isinstance(v, (float, np.floating)):
        return f"{v:,.{decimales}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return str(v)


def tabla(df, carpeta, nombre, decimales=1, formato=None, encabezados=None, solo_csv=(), reglas=()):
    """CSV y .tex de una tabla. `formato` es la especificación de columnas de LaTeX (p. ej. con p{…}
    para que los encabezados largos se partan); por omisión, una «l» por columna. `encabezados`
    renombra columnas solo en el .tex (el CSV conserva los nombres que leen sincronizar.py y las
    figuras). En el .tex los números van con punto de miles y coma decimal, salvo en las columnas de
    nodos de OSM (identificadores). `decimales` es un número o {columna: decimales} (las demás, 1).
    Las columnas de `solo_csv` no van al .tex, y `reglas` pone un \\midrule después de esas filas
    (contadas desde 1)."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    df.to_csv(carpeta / f"{nombre}.csv", index=False)
    # Todo a texto a mano: el `decimal` de pandas falla con columnas de enteros.
    es_nodo = re.compile(r"^nodo(?!s)|\(nodo\)")        # «nodo», «nodo por GPS», «desde (nodo)»; no «nodos (…)» ni «metros GPS-nodo»

    def texto(col):
        if es_nodo.search(str(col.name)):
            return col.map(str)
        d = decimales.get(col.name, 1) if isinstance(decimales, dict) else decimales
        return col.map(lambda v: numero(v, d))

    tex = df.drop(columns=list(solo_csv)).apply(texto).rename(columns=encabezados or {})
    latex = tex.to_latex(index=False, escape=True, column_format=formato)
    if reglas:
        lineas = latex.splitlines()
        primera = lineas.index(r"\midrule") + 1           # la primera fila de datos
        for k in sorted(reglas, reverse=True):
            if 0 < k < len(df):
                lineas.insert(primera + k, r"\midrule")
        latex = "\n".join(lineas) + "\n"
    (carpeta / f"{nombre}.tex").write_text(latex, encoding="utf-8")


def puntos(G, nodos):
    return gpd.GeoDataFrame(geometry=[Point(G.nodes[n]["x"], G.nodes[n]["y"]) for n in nodos], crs=G.graph["crs"])


def mapa(G, poligono, capas, ruta, titulo, flechas=(), etiquetas=(), leyenda=None):
    """capas: [(nodos, estilo de GeoDataFrame.plot con label)]; flechas: [(origen, destino[, color])];
    etiquetas: [(nodo, texto)], p. ej. el número de cada traslado junto a su destino; leyenda: argumentos de
    ax.legend (por omisión, abajo a la izquierda, dentro del mapa)."""
    fig, ax = plt.subplots(figsize=(8, 8))
    ox.plot_graph(G, ax=ax, node_size=0, edge_color="#9a9a9a", edge_linewidth=0.4,
                  bgcolor="white", show=False, close=False)
    gpd.GeoSeries([poligono], crs=G.graph["crs"]).boundary.plot(ax=ax, color="black", linewidth=0.8)
    for nodos, estilo in capas:
        puntos(G, nodos).plot(ax=ax, **estilo)
    for o, d, *color in flechas:                 # (origen, destino) o (origen, destino, color)
        ax.annotate("", xy=(G.nodes[d]["x"], G.nodes[d]["y"]), xytext=(G.nodes[o]["x"], G.nodes[o]["y"]),
                    arrowprops=dict(arrowstyle="->", color=color[0] if color else "tab:red", lw=1))
    for n, texto in etiquetas:
        ax.annotate(texto, (G.nodes[n]["x"], G.nodes[n]["y"]), xytext=(4, 4), textcoords="offset points",
                    fontsize=9, fontweight="bold", color="black",
                    path_effects=[patheffects.withStroke(linewidth=2.5, foreground="white")])
    x0, y0, x1, y1 = poligono.bounds
    ax.set_xlim(x0 - 150, x1 + 150)
    ax.set_ylim(y0 - 150, y1 + 150)
    cx.add_basemap(ax, crs=G.graph["crs"], source=cx.providers.Esri.WorldGrayCanvas, attribution_size=6)  # OSM y CARTO bloquean a los scripts
    ax.set_axis_off()
    ax.set_title(titulo)
    ax.legend(**(leyenda or dict(loc="lower left", fontsize=8)))
    fig.savefig(ruta, dpi=200, bbox_inches="tight")
    plt.close(fig)


def figura_estado(G, poligono, F, cams, ruta, letra=9.5):
    """Figura 1 del informe: los cruces semaforizados y cada cámara de hoy en su cruce asignado.
    Sin título (lo da la leyenda del informe), con el conteo de cada estado, un anillo en los cruces
    que tienen dos cámaras (sus marcas se superponen) y una barra de escala de 500 m.
    Se dibuja en 4,4 pulgadas para que la letra quede legible a unos 10 cm de ancho en la página."""
    en_linea, fuera = cams[cams["en_linea"]], cams[~cams["en_linea"]]
    dobles = [n for n, k in cams["nodo"].value_counts().items() if k > 1]
    fig, ax = plt.subplots(figsize=(4.4, 4.4))
    ox.plot_graph(G, ax=ax, node_size=0, edge_color="#9a9a9a", edge_linewidth=0.3,
                  bgcolor="white", show=False, close=False)
    if poligono is not None:
        gpd.GeoSeries([poligono], crs=G.graph["crs"]).boundary.plot(ax=ax, color="black", linewidth=0.7)
    puntos(G, F).plot(ax=ax, color="#a8a8a8", markersize=5, label="Cruce semaforizado")
    puntos(G, en_linea["nodo"]).plot(ax=ax, color="tab:green", markersize=24,
                                     label=f"Cámara en línea ({len(en_linea)})")
    puntos(G, fuera["nodo"]).plot(ax=ax, color="tab:red", marker="x", markersize=30, linewidth=1.4,
                                  label=f"Cámara fuera de línea ({len(fuera)})")
    if dobles:
        puntos(G, dobles).plot(ax=ax, marker="o", facecolor="none", edgecolor="black", markersize=110,
                               linewidth=0.9, label=f"Cruce con dos cámaras ({len(dobles)})")
    x0, y0, x1, y1 = poligono.bounds if poligono is not None else ax.dataLim.bounds
    ax.set_xlim(x0 - 150, x1 + 150)
    ax.set_ylim(y0 - 150, y1 + 150)
    cx.add_basemap(ax, crs=G.graph["crs"], source=cx.providers.Esri.WorldGrayCanvas, attribution_size=6)
    xb, yb = x1 - 600, y0 - 60                      # barra de escala abajo a la derecha
    ax.plot([xb, xb + 500], [yb, yb], color="black", linewidth=2.5, solid_capstyle="butt")
    escala = ax.text(xb + 250, yb + 40, "500 m", ha="center", va="bottom", fontsize=letra)
    ax.set_axis_off()
    leyenda = ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=2, fontsize=letra, frameon=False,
                        handletextpad=0.2, columnspacing=1.0)   # bajo el mapa: no tapa cruces ni cámaras
    fig.savefig(ruta, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return {"titulo": ax.get_title(), "leyenda": [t.get_text() for t in leyenda.get_texts()],
            "escala": escala.get_text(),
            "letra_minima": min([t.get_fontsize() for t in leyenda.get_texts()] + [escala.get_fontsize()])}


def figura_curva(exacta, intercambio, total, ruta):
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot([b for b, _ in exacta], [100 * f / total for _, f in exacta], "o-", label="Óptimo con a lo más B traslados")
    ax.plot([k for k, *_ in intercambio], [100 * p[-1] / total for p in intercambio], "s--", label="Voraz de intercambio")
    ax.set_xlabel("Traslados")
    ax.set_ylabel("Cobertura ponderada (%)")
    ax.grid(alpha=0.3)
    ax.legend()
    fig.savefig(ruta, dpi=200, bbox_inches="tight")
    plt.close(fig)


def figura_sensibilidad(df, ruta, distancia="aguas arriba"):
    """Cobertura actual y óptima según el radio, en el sentido del caso base."""
    fig, ax = plt.subplots(figsize=(6, 4))
    for (peso, g), color in zip(df[df["distancia"] == distancia].groupby("peso"), ["tab:blue", "tab:orange"]):
        ax.plot(g["R"], g["f(C) %"], "o--", color=color, label=f"Actual (peso {peso})")
        ax.plot(g["R"], g["exacto %"], "o-", color=color, label=f"Óptimo (peso {peso})")
    ax.set_xlabel(f"Radio de cobertura R (m, por la red, {distancia})")
    ax.set_ylabel("Cobertura (%)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.savefig(ruta, dpi=200, bbox_inches="tight")
    plt.close(fig)


def mapa_html(G, capas, ruta, flechas=()):
    """capas: [(nombre, nodos, color)]; flechas: [(origen, destino)]. El mapa es el mismo de la app."""
    def latlon(nodos):
        return [(p.y, p.x) for p in puntos(G, nodos).to_crs(4326).geometry]

    mapa_folium([(nombre, [(*q, None) for q in latlon(nodos)], color) for nombre, nodos, color in capas],
                [(*a, *b) for a, b in (latlon([o, d]) for o, d in flechas)]).save(str(ruta))


def figura_curva_obs(curva, rango_completo, p, ruta):
    """Rango alcanzado por el voraz de observabilidad contra el número de cámaras."""
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.plot(range(1, len(curva) + 1), [100 * rk / rango_completo for _, rk in curva], "-", color="tab:blue")
    ax.axvline(p, color="gray", ls="--", lw=1)
    ax.text(p + 5, 3, f"{p} cámaras", color="gray", fontsize=8)
    ax.set_xlabel("Cámaras (voraz de observabilidad, sobre los cruces semaforizados)")
    ax.set_ylabel("Flujos independientes conocidos (% del rango completo)")
    ax.grid(alpha=0.3)
    fig.savefig(ruta, dpi=200, bbox_inches="tight")
    plt.close(fig)


def mapa_tramos(G, poligono, r, X, ruta, titulo):
    """Tramos medidos por las cámaras de X, deducidos por conservación y ciegos."""
    from matplotlib.lines import Line2D

    from .observabilidad import identificables, medidos
    M = medidos(r, X)
    deducidos = identificables(r, M) - M
    aristas = ox.graph_to_gdfs(G, nodes=False).loc[list(zip(r.u, r.v, r.clave))].reset_index(drop=True)
    estado = ["medido" if t in M else "deducido" if t in deducidos else "ciego" for t in range(len(r.u))]
    estilos = {"ciego": ("#c8c8c8", 0.5), "deducido": ("tab:blue", 1.8), "medido": ("tab:green", 1.8)}
    fig, ax = plt.subplots(figsize=(8, 8))
    for e, (color, ancho) in estilos.items():
        aristas[[s == e for s in estado]].plot(ax=ax, color=color, linewidth=ancho)
    gpd.GeoSeries([poligono], crs=G.graph["crs"]).boundary.plot(ax=ax, color="black", linewidth=0.8)
    puntos(G, set(X)).plot(ax=ax, color="black", markersize=10)
    x0, y0, x1, y1 = poligono.bounds
    ax.set_xlim(x0 - 150, x1 + 150)
    ax.set_ylim(y0 - 150, y1 + 150)
    cx.add_basemap(ax, crs=G.graph["crs"], source=cx.providers.Esri.WorldGrayCanvas, attribution_size=6)
    ax.set_axis_off()
    ax.set_title(titulo)
    n = {e: estado.count(e) for e in estilos}
    ax.legend(handles=[Line2D([], [], color="tab:green", lw=2, label=f"Medido por una cámara ({n['medido']})"),
                       Line2D([], [], color="tab:blue", lw=2, label=f"Deducido por conservación ({n['deducido']})"),
                       Line2D([], [], color="#c8c8c8", lw=2, label=f"Sin información ({n['ciego']})"),
                       Line2D([], [], color="black", marker="o", lw=0, label="Cámara")],
              loc="lower left", fontsize=8)
    fig.savefig(ruta, dpi=200, bbox_inches="tight")
    plt.close(fig)
