"""Todo el prototipo con un comando:  python run.py  (o  python run.py --descargar  para volver a bajar OSM).
Escribe out/tablas, out/figuras y out/mapa.html, y contrasta con el Estado del proyecto.
Caso base: R_BASE, peso por jerarquía, distancia aguas arriba (dirigida) y sin cobertura externa."""
import argparse
import platform
import sys
import time
from importlib.metadata import version
from pathlib import Path

import geopandas as gpd
import pandas as pd
from scipy.spatial import cKDTree
from shapely.geometry import Point

from uoct import caso as cs
from uoct import cobertura as cob
from uoct import datos, grafo, modelo, salidas, transicion
from uoct import observabilidad as obs

RAIZ = Path(__file__).parent
DATA, OUT = RAIZ / "data", RAIZ / "out"
INVENTARIO = DATA / "Inventario_CCTV_RM_Actualizado_31-08-2026.xlsx"
RADIOS = [0, 50, 100, 150, 200, 250, 300, 400]   # m, por la red (50–100: el alcance visual de Boldt et al., 2026)
R_BASE = 300                            # m: el que usan Dell'Olmo et al. (2014) y Wheeler (2026); ver el informe
SENTIDOS = {"aguas arriba": True, "sin sentido": False}   # distancia dirigida (caso base) o sin sentidos
DELTAS = [0, 0.25, 0.5, 1.0]            # ganancia neta mínima para trasladar, en % de la cobertura total
B_PLAN = 10                             # traslados del plan que se dibuja aparte (el codo de la curva)
LIMITE = 3600                           # s: tope de HiGHS por MILP; si llega antes, es el óptimo con gap 0
ALFAS = [1.0, 0.99, 0.95, 0.85]         # cobertura exigida en la 2.ª fase lexicográfica: f ≥ α·f*
PHIS = [0.5, 1.0]                       # fracción del peso de un cruce que cubre una cámara municipal
ESTADO = {"F (cruces semaforizados)": 527, "C (cámaras)": 56, "C en línea": 43,
          "Cruces con cámara": 54, "Cámaras a < 30 m de un cruce (%)": 93}
TIEMPOS = []                            # una fila por procedimiento medido


def coma(x):
    return f"{x:g}".replace(".", ",")


def medir(procedimiento, configuracion, fn, *args, **kw):
    """Corre fn y anota sus segundos en la tabla de tiempos."""
    t0 = time.perf_counter()
    out = fn(*args, **kw)
    TIEMPOS.append({"procedimiento": procedimiento, "configuración": configuracion,
                    "segundos": time.perf_counter() - t0, "gap %": "—", "óptimo": "—"})
    return out


def anotar(procedimiento, configuracion, info):
    """Anota un MILP con lo que informó HiGHS: segundos, gap y si probó el óptimo."""
    TIEMPOS.append({"procedimiento": procedimiento, "configuración": configuracion, "segundos": info["segundos"],
                    "gap %": 100 * info["gap"], "óptimo": "sí" if info["optimo"] else "no"})


def juntar(infos):
    """Varios MILP en una fila: los segundos sumados, el mayor gap y si todos son óptimos."""
    return {"segundos": sum(i["segundos"] for i in infos), "gap": max(i["gap"] for i in infos),
            "optimo": all(i["optimo"] for i in infos)}


def fila(R, peso, distancia, N, w, F, C, C_ef, infos=None):
    total = sum(w.values())
    Xv = modelo.voraz(N, w, F, len(C))
    ie, il = {}, {}
    _, fe = modelo.exacto(N, w, F, len(C), limite=LIMITE, info=ie)
    Xl, _, _ = modelo.lexicografico(N, w, F, len(C), set(C), limite=LIMITE, info=il)
    if infos is not None:
        infos += [ie, il["fase1"], il["fase2"]]
    fv = cob.cobertura(Xv, N, w)
    return {"R": R, "peso": peso, "distancia": distancia,
            "f(C) %": 100 * cob.cobertura(C, N, w) / total, "f(C en línea) %": 100 * cob.cobertura(C_ef, N, w) / total,
            "voraz %": 100 * fv / total, "exacto %": 100 * fe / total,
            "brecha voraz %": 100 * (fe - fv) / fe if fe else 0.0,
            "traslados lexicográfica": len(Xl - set(C))}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--descargar", action="store_true", help="vuelve a bajar la red y los semáforos de OSM")
    if ap.parse_args().descargar:
        grafo.descargar(DATA)

    c = medir("Carga del caso: red, F, cámaras y georreferencia por calles", "comuna de Santiago",
              cs.cargar, DATA, INVENTARIO)
    G, pol, F, cams, C, C_ef = c.G, c.pol, c.F, c.cams, c.C, c.C_ef
    tablas, figuras = OUT / "tablas", OUT / "figuras"
    figuras.mkdir(parents=True, exist_ok=True)

    medido = {"F (cruces semaforizados)": len(F), "C (cámaras)": len(cams), "C en línea": len(C_ef),
              "Cruces con cámara": len(set(C)),
              "Cámaras a < 30 m de un cruce (%)": round(100 * (cams["metros"] < 30).mean(), 1)}
    control = pd.DataFrame({"indicador": list(ESTADO), "Estado del proyecto": list(ESTADO.values()),
                            "este prototipo": pd.Series([medido[k] for k in ESTADO], dtype=object)})
    salidas.tabla(control, tablas, "control")
    tramos = [d["length"] for u, v, d in G.to_undirected().edges(data=True)
              if pol.contains(Point(G.nodes[u]["x"], G.nodes[u]["y"])) and pol.contains(Point(G.nodes[v]["x"], G.nodes[v]["y"]))]
    inv = datos.leer_inventario(INVENTARIO).dropna(subset=["lat", "lon"])
    dentro_pol = gpd.GeoSeries(gpd.points_from_xy(inv["lon"], inv["lat"]), crs=4326).to_crs(G.graph["crs"]).within(pol)
    ajenas = int((dentro_pol.to_numpy() & (inv["comuna"].fillna("") != "Santiago").to_numpy()).sum())
    pares_F = len(cKDTree([(G.nodes[j]["x"], G.nodes[j]["y"]) for j in F]).query_pairs(30))
    red = pd.DataFrame({"indicador": ["Nodos (con 500 m de margen)", "Arcos dirigidos (con margen)",
                                      "Calles dentro de la comuna (sin sentido, los dos extremos dentro)",
                                      "Largo mediano de esas calles (m)",
                                      "Pares de nodos de F a menos de 30 m entre sí",
                                      "Cámaras a más de 30 m de su cruce", "Distancia máxima cámara-cruce (m)",
                                      "Cámaras dentro de la comuna sin rótulo «Santiago» (no se usan)"],
                        "valor": pd.Series([G.number_of_nodes(), G.number_of_edges(), len(tramos),
                                            round(float(pd.Series(tramos).median()), 1), pares_F,
                                            int((cams["metros"] > 30).sum()), round(float(cams["metros"].max()), 1),
                                            ajenas], dtype=object)})
    salidas.tabla(red, tablas, "red")

    # Georreferencia por los nombres de las calles (uoct/georef.py): cuántas cámaras cambian de cruce.
    estados = ["coincide", "corregida", "sin calce"]
    salidas.tabla(pd.DataFrame({"estado": estados,
                                "cámaras": [int((cams["estado"] == e).sum()) for e in estados],
                                "en línea": [int(((cams["estado"] == e) & cams["en_linea"]).sum()) for e in estados]}),
                  tablas, "georreferencia")
    salidas.tabla(cams.loc[cams["estado"] != "coincide", ["nombre", "estado", "en_linea", "nodo_gps", "nodo",
                                                          "metros", "metros_correccion"]]
                  .rename(columns={"en_linea": "en línea", "nodo_gps": "nodo por GPS", "nodo": "nodo corregido",
                                   "metros": "metros GPS-nodo", "metros_correccion": "metros corrección"}),
                  tablas, "georreferencia_corregidas")

    pesos = {"jerarquía": c.w, "uniforme": {i: 1 for i in F}}
    d = {s: medir("Distancias por la red (Dijkstra con corte)", f"{s}, R ≤ {max(RADIOS)} m, desde los {len(F)} cruces",
                  cob.distancias, G, F, max(RADIOS), dirigida=dirigida) for s, dirigida in SENTIDOS.items()}
    infos_sens = []
    filas = [fila(R, nombre, s, cob.vecinos(d[s], R), w, F, C, C_ef, infos_sens)
             for R in RADIOS for s in SENTIDOS for nombre, w in pesos.items()]
    anotar("MCLP exacto y lexicográfica (sensibilidad)", f"{len(filas)} combinaciones de R, sentido y peso",
           juntar(infos_sens))
    sens = pd.DataFrame(filas)
    salidas.tabla(sens, tablas, "sensibilidad")

    # Datos procesados (versionados en data/procesados/): lo que el modelo usa, sin correr OSM.
    proc = DATA / "procesados"
    proc.mkdir(exist_ok=True)
    cams.drop(columns="geometry").round({"metros": 1, "metros_correccion": 1}).to_csv(
        proc / "camaras_piloto.csv", index=False, encoding="utf-8-sig")
    ll = salidas.puntos(G, F).to_crs(4326).geometry
    n_cam, n_lin = pd.Series(C).value_counts(), pd.Series(C_ef).value_counts()
    pd.DataFrame({"nodo": F, "x": [round(G.nodes[j]["x"], 1) for j in F], "y": [round(G.nodes[j]["y"], 1) for j in F],
                  "lat": ll.y.to_numpy(), "lon": ll.x.to_numpy(), "peso_jerarquia": [pesos["jerarquía"][j] for j in F],
                  "camaras": [int(n_cam.get(j, 0)) for j in F], "camaras_en_linea": [int(n_lin.get(j, 0)) for j in F]}
                 ).to_csv(proc / "cruces_F.csv", index=False, encoding="utf-8-sig")
    rotuladas = datos.camaras_comuna(datos.leer_inventario(INVENTARIO))
    pd.concat([rotuladas[rotuladas.distance(pol) > 300].drop(columns="geometry").assign(motivo="rotulada Santiago, a más de 300 m de la comuna"),
               inv[dentro_pol.to_numpy() & (inv["comuna"].fillna("") != "Santiago").to_numpy()]
               .assign(motivo="dentro de la comuna sin el rótulo Santiago (autopista o vecina; S6)")]
              ).to_csv(proc / "camaras_excluidas.csv", index=False, encoding="utf-8-sig")

    # Sensibilidad al conjunto F: los 527 cruces consolidados de Martín (preprocesamiento/, paso 2),
    # cada centroide en su nodo más cercano de esta red, frente a los 531 nodos del caso base.
    pre = RAIZ / "preprocesamiento" / "datos"
    cru, camc = pd.read_csv(pre / "cruces_semaforizados.csv"), pd.read_csv(pre / "configuracion_actual.csv")
    xy = gpd.GeoSeries(gpd.points_from_xy(cru["lon"], cru["lat"]), crs=4326).to_crs(G.graph["crs"])
    cru["x"], cru["y"] = xy.x.to_numpy(), xy.y.to_numpy()
    F2, C2, m2 = grafo.desde_centroides(G, cru, camc)
    en_linea2 = camc["en_linea"].astype(str).str.strip().str.lower().map({"true": True, "false": False})
    assert en_linea2.notna().all(), "en_linea con valores desconocidos"
    C2_ef = [j for j, e in zip(C2, en_linea2) if e]
    d2, w2 = cob.distancias(G, F2, R_BASE, dirigida=True), {"jerarquía": cob.pesos_jerarquia(G, F2), "uniforme": {i: 1 for i in F2}}
    filas_F = []
    for nombre_F, FF, CC, CE, dd, ww, extra in [
            (f"{len(F)} nodos de OSM (caso base)", F, C, C_ef, d["aguas arriba"], pesos,
             dict.fromkeys(["centroides en un nodo ya usado", "mapeo mediana m", "mapeo máx. m",
                            "centroides a más de 50 m"], "—")),
            (f"{len(cru)} cruces consolidados", F2, C2, C2_ef, d2, w2,
             {"centroides en un nodo ya usado": len(cru) - len(F2), "mapeo mediana m": float(m2.median()),
              "mapeo máx. m": float(m2.max()), "centroides a más de 50 m": int((m2 > 50).sum())})]:
        for nombre_w in ("jerarquía", "uniforme"):
            filas_F.append({"F": nombre_F, "|F|": len(FF), "cruces con cámara": len(set(CC)),
                            **fila(R_BASE, nombre_w, "aguas arriba", cob.vecinos(dd, R_BASE), ww[nombre_w], FF, CC, CE),
                            **extra})
    sens_F = pd.DataFrame(filas_F).drop(columns=["R", "distancia"])
    sens_F.to_csv(tablas / "sensibilidad_F_completa.csv", index=False)   # con la brecha y el mapeo
    salidas.tabla(sens_F[["F", "|F|", "cruces con cámara", "peso", "f(C) %", "voraz %", "exacto %", "traslados lexicográfica"]]
                  .rename(columns={"f(C) %": "actual %", "exacto %": "óptimo %", "traslados lexicográfica": "traslados"}),
                  tablas, "sensibilidad_F")

    # Caso base: R_BASE, peso por jerarquía, distancia aguas arriba, sin cobertura externa
    N = medir("Distancias por la red (Dijkstra con corte)", f"aguas arriba, R = {R_BASE} m (caso base)",
              cs.vecindad, c, R_BASE, dirigida=True)
    w = c.w
    total = sum(w.values())
    grupos = {f"{len(C)} cámaras": C, f"{len(C_ef)} en línea": C_ef}

    # Lexicográfica con f ≥ α·f* (KS): cuántos traslados se ahorran cediendo cobertura, para 56 y 43 cámaras.
    lex, filas_a = {}, []
    for nombre, CC in grupos.items():
        for alfa in ALFAS:
            info = {}
            X, f, quedan = modelo.lexicografico(N, w, F, len(CC), set(CC), alfa=alfa, limite=LIMITE, info=info)
            lex[nombre, alfa] = (X, f, quedan, info)
            if alfa == 1.0:
                anotar("Lexicográfica, 1.ª fase: MCLP exacto (f*)", nombre, info["fase1"])
            anotar(f"Lexicográfica, 2.ª fase con α = {coma(alfa)}", nombre, info["fase2"])
            filas_a.append({"cámaras": nombre, "α": coma(alfa), "f %": 100 * f / total, "traslados": len(X - set(CC)),
                            "se quedan": quedan, "segundos 2.ª fase": info["fase2"]["segundos"],
                            "gap 2.ª fase %": 100 * info["fase2"]["gap"],
                            "óptimo 2.ª fase": "sí" if info["fase2"]["optimo"] else "no"})
    salidas.tabla(pd.DataFrame(filas_a), tablas, "alfa", decimales=2)

    # Escenario de 43 cámaras (KS): solo las en línea, p = 43, frente a las 56.
    filas_43 = []
    for nombre, CC in grupos.items():
        Xv = medir("MCLP voraz", nombre, modelo.voraz, N, w, F, len(CC))
        X, f, quedan, info = lex[nombre, 1.0]
        i = juntar([info["fase1"], info["fase2"]])
        filas_43.append({"configuración": nombre, "cámaras": len(CC),
                         "f(actual) %": 100 * cob.cobertura(CC, N, w) / total,
                         "voraz %": 100 * cob.cobertura(Xv, N, w) / total, "óptimo %": 100 * f / total,
                         "traslados": len(X - set(CC)), "segundos": i["segundos"], "gap %": 100 * i["gap"],
                         "óptimo probado": "sí" if i["optimo"] else "no"})
    esc43 = pd.DataFrame(filas_43)
    salidas.tabla(esc43, tablas, "escenario_43", decimales=2)

    Xl, fl, quedan, _ = lex[f"{len(C)} cámaras", 1.0]
    ie = {}
    Xe, fe = modelo.exacto(N, w, F, len(C), limite=LIMITE, info=ie)
    anotar("MCLP exacto (una fase)", f"{len(C)} cámaras", ie)
    ic = {}
    curva = modelo.curva_B(N, w, F, len(C), set(C), len(Xl - set(C)), limite=LIMITE, info=ic)
    anotar("Curva f*(B): un MCLP con a lo más B traslados por cada B", f"B = 0 a {len(Xl - set(C))}, {len(C)} cámaras", ic)
    salidas.tabla(pd.DataFrame([(B, 100 * f / total) for B, f in curva], columns=["B", "f*(B) %"]), tablas, "curva")
    plan = medir("Asignación húngara (qué cámara va a dónde)", f"{len(Xl - set(C))} traslados de la lexicográfica",
                 transicion.hungaro, G, transicion.por_mover(C, Xl), sorted(Xl - set(C)))
    salidas.tabla(pd.DataFrame(plan, columns=["desde (nodo)", "hasta (nodo)", "metros"]), tablas, "traslados")
    inter = medir("Voraz de intercambio", f"δ ∈ {{{'; '.join(coma(x) for x in DELTAS)}}} %, {len(C)} cámaras",
                  lambda: {pct: transicion.voraz_intercambio(N, w, F, C, pct / 100 * total) for pct in DELTAS})
    salidas.tabla(pd.DataFrame([{"delta %": coma(k), "traslados": len(v) - 1, "f %": 100 * v[-1][-1] / total}
                                for k, v in inter.items()]), tablas, "intercambio")

    fuera = set(cams.loc[~cams["en_linea"], "nodo"])
    salidas.mapa(G, pol, [(F, dict(color="#bbbbbb", markersize=6, label=f"Cruces semaforizados (F = {len(F)})")),
                          (set(C_ef), dict(color="tab:green", markersize=22, label="Cámara en línea")),
                          (fuera, dict(color="tab:red", markersize=22, marker="x", label="Cámara fuera de línea"))],
                 figuras / "estado.png", "Situación actual")
    salidas.mapa(G, pol, [(set(C) - Xl, dict(color="tab:red", markersize=22, label="Cámara que se mueve")),
                          (set(C) & Xl, dict(color="tab:green", markersize=22, label="Cámara que se queda")),
                          (Xl - set(C), dict(color="tab:blue", markersize=22, marker="^", label="Ubicación nueva"))],
                 figuras / "transicion.png", f"Transición lexicográfica, R = {R_BASE} m aguas arriba",
                 flechas=[(o, dd) for o, dd, _ in plan])
    ib = {}
    Xb, fb = modelo.exacto(N, w, F, len(C), set(C), B_PLAN, limite=LIMITE, info=ib)
    anotar(f"MCLP con a lo más B = {B_PLAN} traslados", f"{len(C)} cámaras", ib)
    plan_b = medir("Asignación húngara (qué cámara va a dónde)", f"{len(Xb - set(C))} traslados del plan con B = {B_PLAN}",
                   transicion.hungaro, G, transicion.por_mover(C, Xb), sorted(Xb - set(C)))
    salidas.tabla(pd.DataFrame(plan_b, columns=["desde (nodo)", "hasta (nodo)", "metros"]), tablas, f"traslados_B{B_PLAN}")
    # Supuesto S5 al revés: solo vuelven a operar las cámaras trasladadas; un sitio que se queda cubre
    # si tiene una cámara en línea (con dos cámaras, se queda la que está en línea).
    rec = []
    for nombre, X, fX in [(f"Óptimo con B = {B_PLAN}", Xb, fb), ("Lexicográfica", Xl, fl)]:
        sitios_q = X & set(C)
        f_rec = cob.cobertura((X - set(C)) | (sitios_q & set(C_ef)), N, w)
        assert f_rec <= fX
        # La 2.ª fase no penaliza una ubicación nueva sin aporte si la cobertura se satura: ninguna debe sobrar.
        assert all(cob.cobertura(X - {j}, N, w) < fX - 1e-9 for j in X - set(C)), f"{nombre}: traslado sin aporte"
        rec.append({"plan": nombre, "traslados": len(X - set(C)),
                    "sin cámara en línea": len(sitios_q - set(C_ef)),
                    "56 operativas %": 100 * fX / total, "solo trasladadas %": 100 * f_rec / total})
    salidas.tabla(pd.DataFrame(rec), tablas, "recuperacion")
    salidas.mapa(G, pol, [(set(C) - Xb, dict(color="tab:red", markersize=22, label="Cámara que se mueve")),
                          (set(C) & Xb, dict(color="tab:green", markersize=22, label="Cámara que se queda")),
                          (Xb - set(C), dict(color="tab:blue", markersize=22, marker="^", label="Ubicación nueva"))],
                 figuras / f"transicion_B{B_PLAN}.png",
                 f"Plan con {B_PLAN} traslados, R = {R_BASE} m aguas arriba: {100 * fb / total:.1f} % de cobertura".replace(".", ","),
                 flechas=[(o, dd) for o, dd, _ in plan_b])
    salidas.figura_curva(curva, inter[0], total, figuras / "curva.png")
    salidas.figura_sensibilidad(sens, figuras / "sensibilidad.png")
    salidas.mapa_html(G, [("Cruces semaforizados", F, "gray"), ("Cámaras hoy", set(C), "green"),
                          ("Configuración objetivo", Xl, "blue")], OUT / "mapa.html",
                      flechas=[(o, dd) for o, dd, _ in plan])

    # Cobertura previa (KS): cruces que la UOCT ya ve por las cámaras municipales. Sin ubicaciones,
    # el escenario «vías estratégicas» (Oficio 38989/2026) pone una en cada cruce troncal o primario.
    escenarios = [("ninguno", 0.0)] + [("vías estratégicas", phi) for phi in PHIS]
    if cs.MUNICIPALES.exists():
        escenarios += [("ubicaciones reales", phi) for phi in PHIS]
    filas_p, infos_p, liberadas = [], [], []
    for esc, phi in escenarios:
        prev = cs.previos(c, N, esc)
        wp, ext = cob.descontar(w, prev, phi)
        info = {}
        X, fp, _ = modelo.lexicografico(N, wp, F, len(C), set(C), limite=LIMITE, info=info)
        infos_p += [info["fase1"], info["fase2"]]
        mov = [o for o, _, _ in transicion.hungaro(G, transicion.por_mover(C, X), sorted(X - set(C)))]
        sale = [o for o in mov if o in prev]
        liberadas += [{"escenario": esc, "φ": coma(phi), "nodo": o,
                       "cámaras en el cruce": " / ".join(cams.loc[cams["nodo"] == o, "nombre"])} for o in sorted(set(sale))]
        filas_p.append({"escenario": esc, "φ": coma(phi) if esc != "ninguno" else "—", "cruces ya cubiertos": len(prev),
                        "cobertura externa %": 100 * ext / total,
                        "f(actual) %": 100 * (cob.cobertura(C, N, wp) + ext) / total,
                        "óptimo %": 100 * (fp + ext) / total, "traslados": len(X - set(C)),
                        "cámaras en cruces ya vistos": sum(n in prev for n in C),
                        "de esas, se trasladan": len(sale)})
    anotar("Lexicográfica con cobertura previa (las dos fases)", f"{len(escenarios)} escenarios, {len(C)} cámaras",
           juntar(infos_p))
    prev_df = pd.DataFrame(filas_p)
    salidas.tabla(prev_df, tablas, "previos")
    pd.DataFrame(liberadas, columns=["escenario", "φ", "nodo", "cámaras en el cruce"]).to_csv(
        tablas / "previos_camaras.csv", index=False)

    # Observabilidad: cuántos flujos de tramo se deducen con las cámaras (supuestos en uoct/observabilidad.py)
    dentro = {x for x, dat in G.nodes(data=True) if pol.contains(Point(dat["x"], dat["y"]))}
    redes = {"toda la comuna": obs.red(G, dentro, dentro), "solo F (centroides)": obs.red(G, dentro, set(F) & dentro)}
    base = redes["toda la comuna"]
    curva_o = medir("Voraz de observabilidad (perezoso)", f"toda la comuna, hasta {len(F)} cámaras",
                    obs.voraz, base, F, len(F))
    Xo = [j for j, _ in curva_o[:len(C)]]
    configs = {"Actual": C, "Actual en línea": C_ef, "MCLP exacto": Xe, "MCLP lexicográfica": Xl,
               "Voraz de observabilidad": Xo, f"Todos los cruces F ({len(F)})": F}
    observ = pd.DataFrame([{"conservación": nr, "configuración": nc, **obs.resumen(r, X),
                            "cobertura %": 100 * cob.cobertura(X, N, w) / total}
                           for nr, r in redes.items() for nc, X in configs.items()])
    salidas.tabla(pd.DataFrame([{"conservación": nr, "tramos (arcos con un extremo en la comuna)": len(r.u),
                                 "nodos (con el virtual)": r.n, "rango completo": obs.rango_completo(r)}
                                for nr, r in redes.items()]), tablas, "red_observabilidad")
    observ.to_csv(tablas / "observabilidad_completa.csv", index=False)   # con km y tránsito identificables
    salidas.tabla(observ.drop(columns=["km identificables %", "tránsito identificable %"])
                  .rename(columns={"cámaras": "cruces", "tramos medidos": "medidos",
                                   "tramos deducidos": "deducidos", "tramos identificables %": "tramos %"}),
                  tablas, "observabilidad")   # encabezados cortos: la tabla tiene que caber en el informe
    rc = obs.rango_completo(base)
    marcas = sorted(set(range(10, len(curva_o) + 1, 10)) | {len(C), len(curva_o)})
    salidas.tabla(pd.DataFrame([(b, 100 * curva_o[b - 1][1] / rc) for b in marcas], columns=["cámaras", "rango %"]),
                  tablas, "curva_observabilidad")
    salidas.figura_curva_obs(curva_o, rc, len(C), figuras / "curva_observabilidad.png")
    salidas.mapa_tramos(G, pol, base, C, figuras / "observabilidad_actual.png", "Flujos de tramo con las cámaras actuales")
    salidas.mapa_tramos(G, pol, base, Xo, figuras / "observabilidad_voraz.png",
                        f"Flujos de tramo con {len(Xo)} cámaras del voraz de observabilidad")

    # Tiempos y gaps de todos los procedimientos (KS), con la máquina y las versiones.
    tiempos = pd.DataFrame(TIEMPOS)
    salidas.tabla(tiempos, tablas, "tiempos", decimales=2)
    maquina = pd.DataFrame({"dato": ["procesador", "sistema", "Python", "HiGHS (highspy)", "Pyomo",
                                     "tope de tiempo por MILP (s)", "gap exigido"],
                            "valor": [platform.processor(), platform.platform(), platform.python_version(),
                                      version("highspy"), version("pyomo"), str(LIMITE), "0"]})
    salidas.tabla(maquina, tablas, "tiempos_maquina")

    pd.set_option("display.width", 250)
    print(control.to_string(index=False))
    print(cams["estado"].value_counts().to_string())
    print(sens.round(1).to_string(index=False))
    print(sens_F.to_string(index=False))
    print(f"Caso base R = {R_BASE} m aguas arriba: f(C) = {100 * cob.cobertura(C, N, w) / total:.1f} %, "
          f"f* = {100 * fl / total:.1f} %, {len(plan)} traslados, {sum(m for *_, m in plan) / 1000:.1f} km; "
          f"se quedan {quedan} de {len(set(C))} ubicaciones")
    print(esc43.round(2).to_string(index=False))
    print(pd.DataFrame(filas_a).round(2).to_string(index=False))
    print(prev_df.round(1).to_string(index=False))
    print(observ.round(1).to_string(index=False))
    print(f"Voraz de observabilidad: {len(curva_o)} cámaras llegan al {100 * curva_o[-1][1] / rc:.1f} % del rango "
          f"({rc} flujos independientes en {len(base.u)} tramos)")
    print(tiempos.round(2).to_string(index=False))
    print(maquina.to_string(index=False))


if __name__ == "__main__":
    main()
