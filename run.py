"""Todo el prototipo con un comando:  python run.py  (o  python run.py --descargar  para volver a bajar OSM).
Escribe out/tablas, out/figuras y out/mapa.html, y contrasta con el Estado del proyecto.
Caso base: R_BASE, peso por jerarquía, distancia aguas arriba (dirigida) y sin cobertura externa."""
import argparse
import json
import os
import platform
import subprocess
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
from uoct import datos, figuras_informe, georef, grafo, modelo, salidas, transicion, validacion
from uoct import observabilidad as obs
from uoct import siniestros as sn

RAIZ = Path(__file__).parent
DATA, OUT = RAIZ / "data", RAIZ / "out"
INVENTARIO = DATA / "Inventario_CCTV_RM_Actualizado_31-08-2026.xlsx"
# Siniestros de CONASET (no van al repo): se bajan con  python preprocesamiento/descargar_siniestros.py.
# Si el archivo no está, run.py lo dice en una línea y sigue sin las tablas de siniestros.
SINIESTROS = DATA / "externos" / "conaset_siniestros_2020_2025_bbox_santiago.geojson"
ANIO_RECIENTE = 2024                    # el último año cuyo informe anual de CONASET se consultó (para contrastar)
MAX_M = 50                              # m: un siniestro o una cámara externa va a su cruce de F si está a ≤ MAX_M
RADIOS = [0, 50, 100, 150, 200, 250, 300, 400]   # m, por la red (50–100: el alcance visual de Boldt et al., 2026)
R_BASE = 300                            # m: el que usan Dell'Olmo et al. (2014) y Wheeler (2026); ver el informe
SENTIDOS = {"aguas arriba": True, "sin sentido": False}   # distancia dirigida (caso base) o sin sentidos
DELTAS = [0, 0.25, 0.5, 1.0]            # ganancia neta mínima para trasladar, en % de la cobertura total
B_PLAN = 10                             # traslados del plan que se dibuja aparte (el codo de la curva)
LIMITE = 3600                           # s: tope de HiGHS por MILP; si llega antes, es el óptimo con gap 0
ALFAS = [1.0, 0.99, 0.95, 0.85]         # cobertura exigida en la 2.ª fase lexicográfica: f ≥ α·f*
PHIS = [0.5, 1.0]                       # fracción del peso de un cruce que cubre una cámara municipal
ETAPAS = [0.5, 0.25]                    # aporte mínimo (puntos, valores de DELTAS) de las etapas uno y dos
SORTEOS, SEMILLA = 5000, 1              # línea base al azar: configuraciones de p cruces de F sorteados
CRUCE_FISICO_M = 30                     # m: nodos de F a esta distancia o menos son un mismo cruce físico
ESTADO = {"F (cruces semaforizados)": 527, "C (cámaras)": 56, "C en línea": 43,
          "Cruces con cámara": 54, "Cámaras a < 30 m de un cruce (%)": 93}
TIEMPOS = []                            # una fila por procedimiento medido


def maquina_cpu():
    """Nombre comercial del procesador, núcleos y memoria RAM en GB. En Windows se leen con CIM; si no se
    puede, quedan el nombre que da platform y los procesadores lógicos de os.cpu_count()."""
    if platform.system() == "Windows":
        ps = ("$p = Get-CimInstance Win32_Processor | Select-Object -First 1; "
              "$m = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory; "
              "\"$($p.Name.Trim())|$($p.NumberOfCores)|$($p.NumberOfLogicalProcessors)|$m\"")
        try:
            salida = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                                    timeout=60).stdout.strip()
            nombre, fisicos, logicos, memoria = salida.split("|")
            return nombre, f"{fisicos} físicos, {logicos} lógicos", f"{int(memoria) / 2**30:.0f}"
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return platform.processor(), f"{os.cpu_count()} lógicos", "no disponible"


def columnas_latex(primera_cm, n, ancho_cm):
    """Columnas de LaTeX para una tabla ancha del informe: la primera de texto y n numéricas de ancho fijo,
    para que los encabezados largos se partan en vez de salirse de la página."""
    return (rf">{{\raggedright\arraybackslash}}p{{{primera_cm}cm}}"
            + rf">{{\raggedleft\arraybackslash}}p{{{ancho_cm}cm}}" * n)


def coma(x):
    return f"{x:g}".replace(".", ",")


def medir(procedimiento, configuracion, fn, *args, **kw):
    """Corre fn y anota sus segundos en la tabla de tiempos."""
    t0 = time.perf_counter()
    out = fn(*args, **kw)
    TIEMPOS.append({"procedimiento": procedimiento, "configuración": configuracion, "MILP": 0,
                    "segundos": time.perf_counter() - t0, "máx. por MILP (s)": "",     # sin MILP: sin gap
                    "gap %": "", "óptimo": ""})
    return out


def anotar(procedimiento, configuracion, info):
    """Anota uno o varios MILP con lo que informó HiGHS: cuántos, segundos (en total y el del más lento),
    gap y si probó el óptimo."""
    TIEMPOS.append({"procedimiento": procedimiento, "configuración": configuracion, "MILP": info.get("n", 1),
                    "segundos": info["segundos"], "máx. por MILP (s)": info.get("max", info["segundos"]),
                    "gap %": 100 * info["gap"], "óptimo": "sí" if info["optimo"] else "no"})


def juntar(infos):
    """Varios MILP en una fila: cuántos, los segundos sumados y el del más lento, el mayor gap y si todos
    son óptimos."""
    return {"n": sum(i.get("n", 1) for i in infos), "segundos": sum(i["segundos"] for i in infos),
            "max": max(i.get("max", i["segundos"]) for i in infos),
            "gap": max(i["gap"] for i in infos), "optimo": all(i["optimo"] for i in infos)}


# Las fases de la tabla resumida de tiempos (P4, K15): cada procedimiento de TIEMPOS va a la fase cuyo
# prefijo calza con su nombre.
FASES = [("Datos, red y distancias", ("Carga del caso", "Distancias por la red", "Siniestros (lectura")),
         ("Cobertura máxima, exacto y voraz", ("Lexicográfica, 1.ª fase", "MCLP exacto (una fase)", "MCLP voraz")),
         ("Transición, 2.ª fase lexicográfica con α", ("Lexicográfica, 2.ª fase",)),
         ("Curva y plan con tope de traslados B", ("Curva f*(B)", "MCLP con a lo más B")),
         ("Asignación húngara y voraz de intercambio", ("Asignación húngara", "Voraz de intercambio")),
         ("Sensibilidad y escenarios (radio, sentido, peso, φ, siniestros)",
          ("MCLP exacto y lexicográfica (sensibilidad)", "Lexicográfica con cobertura previa",
           "MCLP con peso = siniestros")),
         ("Validación del plan (azar, robustez y reinstalación)",
          ("Línea base al azar", "Robustez del plan", "Reinstalar las cámaras fuera de línea")),
         ("Observabilidad, voraz perezoso", ("Voraz de observabilidad",)),
         ("Figuras del informe", ("Figuras del informe",))]


def por_fase(tiempos, total):
    """La tabla de tiempos resumida por fase: MILP resueltos, segundos, gap máximo y si todos son óptimos.
    La última fila es run.py completo, con su tiempo total medido desde el inicio de main (sin las importaciones)."""
    fase = [next((f for f, prefijos in FASES if p.startswith(prefijos)), None) for p in tiempos["procedimiento"]]
    assert None not in fase, f"procedimiento sin fase: {tiempos['procedimiento'][fase.index(None)]}"
    filas = []
    for f, _ in FASES:
        t = tiempos[[x == f for x in fase]]
        milp = t[t["MILP"] > 0]
        if t.empty:
            continue
        filas.append({"fase": f, "MILP resueltos": int(t["MILP"].sum()), "segundos": float(t["segundos"].sum()),
                      "gap máximo %": float(milp["gap %"].max()) if len(milp) else "",
                      "óptimo probado": ("sí" if (milp["óptimo"] == "sí").all() else "no") if len(milp) else ""})
    # Lo que no se mide por procedimiento (escribir tablas y mapas, armar la red de observabilidad, …):
    # la diferencia con el total, para que la columna sume.
    filas.append({"fase": "Escritura de tablas y mapas, y pasos sin medir", "MILP resueltos": 0,
                  "segundos": total - float(tiempos["segundos"].sum()), "gap máximo %": "", "óptimo probado": ""})
    filas.append({"fase": "Total de run.py", "MILP resueltos": int(tiempos["MILP"].sum()), "segundos": total,
                  "gap máximo %": float(tiempos.loc[tiempos["MILP"] > 0, "gap %"].max()),
                  "óptimo probado": "sí" if (tiempos.loc[tiempos["MILP"] > 0, "óptimo"] == "sí").all() else "no"})
    return pd.DataFrame(filas)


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


def tablas_siniestros(c, N, total, configs, tablas):
    """Siniestros de CONASET (comentarios A5 y A8 del ayudante): qué fracción ocurre en cruces que las
    cámaras ven, hoy y en la configuración óptima, y si el peso por jerarquía de cada cruce se ordena como
    sus siniestros. Criterio y sensibilidad en uoct/siniestros.py."""
    def leer_y_asignar():
        s = sn.leer(SINIESTROS, c.pol, c.G.graph["crs"])
        return s, sn.a_cruces(c.G, c.F, s, MAX_M)

    s, cruce = medir("Siniestros (lectura, recorte con la comuna y asignación a cruces)",
                     f"cruce de F más cercano a ≤ {MAX_M} m", leer_y_asignar)
    reciente, en_F = s["anio"] == ANIO_RECIENTE, cruce.notna()
    # Referencia: el MCLP con el número de siniestros de cada cruce como peso, con las mismas cámaras.
    i_ref = {}
    X_ref, _ = modelo.exacto(N, sn.por_cruce(cruce, c.F), c.F, len(c.C), limite=LIMITE, info=i_ref)
    anotar("MCLP con peso = siniestros de cada cruce (referencia)", f"{len(c.C)} cámaras", i_ref)
    configs = {**configs, f"Referencia (peso = siniestros), {len(c.C)} cámaras": X_ref}
    filas = []
    for nombre, X in configs.items():
        cub, red = sn.cubiertos(cruce, N, X), sn.cubiertos_red(c.G, s, X, R_BASE)
        filas.append({"configuración": nombre, "cobertura %": 100 * cob.cobertura(X, N, c.w) / total,
                      "siniestros cubiertos": int(cub.sum()), "% de la comuna": 100 * cub.mean(),
                      "% de los asignados a F": 100 * cub[en_F].mean(), f"% de la comuna, {ANIO_RECIENTE}": 100 * cub[reciente].mean(),
                      "% de la comuna, por la red": 100 * red.mean()})
    salidas.tabla(pd.DataFrame(filas), tablas, "siniestros", formato=columnas_latex(3.0, 6, 1.85))
    # Dónde ocurren los siniestros respecto de la configuración de hoy (la consecuencia operacional, A5).
    cub_hoy = sn.cubiertos(cruce, N, c.C)
    hoy = {f"En cruces cubiertos por las {len(c.C)} cámaras": int(cub_hoy.sum()),
           "En cruces semaforizados sin cobertura": int((en_F & ~cub_hoy).sum()),
           f"A más de {MAX_M} m de un cruce semaforizado": int((~en_F).sum()),
           "Total en la comuna": len(s)}
    salidas.tabla(pd.DataFrame({"lugar": list(hoy), "siniestros": list(hoy.values()),
                                "% de la comuna": [100 * v / len(s) for v in hoy.values()]}),
                  tablas, "siniestros_hoy", formato=columnas_latex(7.0, 2, 2.2))

    filas_r = []
    for nombre, sel in [("todos, 2020 a 2025", s.index == s.index), (f"todos, {ANIO_RECIENTE}", reciente),
                        ("con lesionados o fallecidos, 2020 a 2025", s["con_victimas"])]:
        conteo = sn.por_cruce(cruce[sel], c.F)
        rho, p = sn.spearman(c.w, conteo)
        filas_r.append({"siniestros": nombre, "en cruces de F": int(cruce[sel].notna().sum()), "cruces": len(c.F),
                        "cruces con alguno": sum(v > 0 for v in conteo.values()), "ρ de Spearman": rho,
                        "p-valor": sn.texto_p(p)})
    salidas.tabla(pd.DataFrame(filas_r), tablas, "siniestros_correlacion", decimales=2,
                  formato=columnas_latex(4.2, 5, 1.7))

    consulta = SINIESTROS.parent / "conaset_siniestros_consulta.json"
    meta = json.loads(consulta.read_text(encoding="utf-8")) if consulta.exists() else {}
    conteo = sn.por_cruce(cruce, c.F)
    datos_s = {"Fecha de consulta": meta.get("fecha", "sin registro"),
               "Registros descargados (envolvente de la comuna)": meta.get("registros", "sin registro"),
               "Siniestros dentro de la comuna, 2020 a 2025": len(s),
               "Año que se separa (el último con informe anual de CONASET consultado)": str(ANIO_RECIENTE),
               f"De ellos, en {ANIO_RECIENTE}": int(reciente.sum()),
               "Con lesionados o fallecidos": int(s["con_victimas"].sum()),
               f"Asignados a un cruce de F (a ≤ {MAX_M} m)": int(en_F.sum()),
               "Asignados a un cruce de F (%)": 100 * float(en_F.mean()),
               "Anotados por CONASET en un cruce con semáforo funcionando": int(s["semaforo"].sum()),
               "De los anotados en un cruce con semáforo, asignados a F (%)":
                   100 * float((s["semaforo"] & en_F).sum() / s["semaforo"].sum()),
               "De los asignados a F, anotados en un cruce con semáforo (%)":
                   100 * float((s["semaforo"] & en_F).sum() / en_F.sum()),
               "Cruces de F con al menos un siniestro": sum(v > 0 for v in conteo.values()),
               "Máximo de siniestros en un cruce": max(conteo.values())}
    salidas.tabla(pd.DataFrame({"indicador": list(datos_s), "valor": pd.Series(list(datos_s.values()), dtype=object)}),
                  tablas, "siniestros_datos")
    conteo_r = sn.por_cruce(cruce[reciente], c.F)
    pd.DataFrame({"nodo": c.F, "peso_jerarquia": [c.w[i] for i in c.F], "siniestros": [conteo[i] for i in c.F],
                  f"siniestros_{ANIO_RECIENTE}": [conteo_r[i] for i in c.F]}
                 ).to_csv(tablas / "siniestros_por_cruce.csv", index=False)      # para la figura de dispersión
    return pd.DataFrame(filas), pd.DataFrame(filas_r), conteo


def reinstalar(c, N, total, nombres, tablas):
    """Reinstalar las cámaras fuera de línea donde más aportan: las en línea quedan en su sitio y las fuera de
    línea van a las ubicaciones del MCLP exacto con a lo más tantas ubicaciones fuera de las en línea como
    cámaras fuera de línea; el húngaro dice cuál va a cada una. Escribe reinstalar.csv/.tex (N.º R1, R2, …, como
    en el mapa) y devuelve el nodo de cada cámara después de reinstalar (en el orden de c.C), los traslados
    (origen, destino, metros) en el orden del inventario y la cobertura."""
    G, F, C, C_ef, cams, w = c.G, c.F, c.C, c.C_ef, c.cams, c.w
    fuera = [a for a in range(len(C)) if not cams.iloc[a]["en_linea"]]
    ir = {}
    Xr, fr = modelo.exacto(N, w, F, len(C), set(C_ef), len(fuera), limite=LIMITE, info=ir)
    anotar("Reinstalar las cámaras fuera de línea (MCLP con las en línea fijas)",
           f"{len(C_ef)} en línea fijas, {len(fuera)} por ubicar", ir)
    nuevas = sorted(Xr - set(C_ef))
    # Dejar fijas las en línea no cambia el óptimo: el MILP puede omitir una que no aporta, pero sumarla no baja f.
    assert abs(cob.cobertura(set(C_ef) | set(nuevas), N, w) - fr) <= 1e-9 * fr
    origenes = [C[a] for a in fuera]
    plan_r = transicion.hungaro(G, origenes, nuevas)
    traslados = sorted(zip([fuera[i] for i in transicion.indices_plan(origenes, plan_r)], plan_r))
    despues = list(C)
    for a, (_, dd, _) in traslados:
        despues[a] = dd                          # cada cámara fuera de línea, en su sitio nuevo
    assert abs(cob.cobertura(despues, N, w) - fr) <= 1e-9 * fr
    reinst = pd.DataFrame([{"N.º": f"R{k}", "cámara": cams.iloc[a]["nombre"], "desde (nodo)": o, "hasta (nodo)": dd,
                            "desde (calles del cruce)": cs.calles(nombres, o),
                            "hasta (calles del cruce)": cs.calles(nombres, dd), "metros": m}
                           for k, (a, (o, dd, m)) in enumerate(traslados, start=1)],
                          columns=["N.º", "cámara", "desde (nodo)", "hasta (nodo)", "desde (calles del cruce)",
                                   "hasta (calles del cruce)", "metros"])
    salidas.tabla(reinst, tablas, "reinstalar", decimales=0,
                  formato=r"@{}l>{\raggedright\arraybackslash}p{2.8cm}>{\raggedright\arraybackslash}p{4.5cm}"
                          r">{\raggedright\arraybackslash}p{4.5cm}r@{}",
                  encabezados={"cámara": "Cámara", "desde (calles del cruce)": "Desde",
                               "hasta (calles del cruce)": "Hasta", "metros": "Metros"},
                  solo_csv=["desde (nodo)", "hasta (nodo)"])
    return {"camaras": despues, "plan": [t for _, t in traslados], "f": fr}


NOMBRES_ETAPAS = ("uno", "dos")             # una por umbral de ETAPAS
COLORES_ETAPAS = ("tab:red", "tab:blue")
COLUMNAS_ETAPAS = ["N.º", "etapa", "cámara", "en línea", "desde (nodo)", "hasta (nodo)", "desde (calles del cruce)",
                   "hasta (calles del cruce)", "metros", "aporte del paso del voraz (puntos)",
                   "cobertura al cerrar la etapa %"]


def plan_por_etapas(c, N, total, rein, nombres, tablas, figuras):
    """El plan por etapas, después de reinstalar las fuera de línea (`rein`, de reinstalar): desde esa
    configuración, con las cámaras operando en sus sitios, el voraz de intercambio decide qué sitios se vacían y
    cuáles se ocupan, hasta el último paso de la última etapa, y el húngaro, dentro de cada etapa, qué cámara va a
    cada destino con el menor recorrido por la red (transicion.etapas_hungaro). Cualquiera de las cámaras puede
    moverse. Cada etapa termina donde se detiene el voraz con su umbral (ETAPAS), así que su cobertura coincide
    con intercambio_reinstalada.csv; si el primer paso de una etapa ya aporta menos que su umbral, la etapa queda
    vacía. Escribe etapas.csv/.tex (por etapa y, dentro de ella, en el orden del voraz de los destinos, con una
    regla entre etapas) y el mapa de la reinstalación y de las etapas. Devuelve los pasos, el último paso
    de cada etapa y los km de las etapas acumulados al cerrar cada una (sin los de la reinstalación)."""
    G, C, cams = c.G, rein["camaras"], c.cams
    inter = medir("Voraz de intercambio", f"δ ∈ {{{'; '.join(coma(x) for x in DELTAS)}}} %, "
                  "desde la configuración con las fuera de línea reinstaladas",
                  lambda: {u: transicion.voraz_intercambio(N, c.w, c.F, C, u / 100 * total) for u in DELTAS})
    salidas.tabla(pd.DataFrame([{"delta %": coma(k), "traslados": len(v) - 1, "f %": 100 * v[-1][-1] / total}
                                for k, v in inter.items()]), tablas, "intercambio_reinstalada")
    pasos = inter[0]
    # Con un umbral el voraz es el mismo hasta que se detiene: cada corrida es un prefijo de la de umbral 0.
    assert all(v == pasos[:len(v)] for v in inter.values()), "el voraz con umbral no es un prefijo del de umbral 0"
    fin = [len(inter[u]) - 1 for u in ETAPAS]
    filas = []
    for e, paso, a, o, d, m in transicion.etapas_hungaro(G, C, pasos, fin):
        cierra = paso == fin[e - 1]
        filas.append({"N.º": paso, "etapa": e, "cámara": cams.iloc[a]["nombre"], "en línea": bool(cams.iloc[a]["en_linea"]),
                      "desde (nodo)": o, "hasta (nodo)": d, "desde (calles del cruce)": cs.calles(nombres, o),
                      "hasta (calles del cruce)": cs.calles(nombres, d), "metros": m,
                      # el aporte es el del paso del voraz que abre el destino (el sitio que vacía puede ser otro)
                      "aporte del paso del voraz (puntos)": 100 * (pasos[paso][3] - pasos[paso - 1][3]) / total,
                      "cobertura al cerrar la etapa %": 100 * pasos[paso][3] / total if cierra else ""})
    etapas = pd.DataFrame(filas, columns=COLUMNAS_ETAPAS)
    assert list(etapas["N.º"]) == list(range(1, fin[-1] + 1))
    km, km_voraz = [], []
    for e, (u, n) in enumerate(zip(ETAPAS, fin), start=1):
        hasta = etapas[etapas["etapa"] <= e]
        # Los mismos sitios ocupados que el voraz (la misma cobertura) y, con el húngaro, no más metros.
        X = transicion.aplicar(C, list(zip(hasta["desde (nodo)"], hasta["hasta (nodo)"])))
        assert abs(cob.cobertura(X, N, c.w) - inter[u][-1][-1]) <= 1e-9 * total
        if n > (fin[e - 2] if e > 1 else 0):          # la etapa tiene traslados: su última fila la cierra
            assert abs(100 * inter[u][-1][-1] / total - hasta["cobertura al cerrar la etapa %"].iloc[-1]) < 1e-9
        km.append(hasta["metros"].sum() / 1000)
        km_voraz.append(sum(transicion.metros(G, s, t) for _, s, t, _ in pasos[1:n + 1]) / 1000)
        assert km[-1] <= km_voraz[-1] + 1e-9
    texto = r">{\raggedright\arraybackslash}p{%scm}"
    salidas.tabla(etapas, tablas, "etapas", decimales={"metros": 0, "cobertura al cerrar la etapa %": 1},
                  formato="@{}r" + texto % 2.3 + texto % 3.8 + texto % 3.8 + "r"
                          + r">{\raggedleft\arraybackslash}p{1.6cm}@{}",
                  encabezados={"cámara": "Cámara", "desde (calles del cruce)": "Desde", "hasta (calles del cruce)": "Hasta",
                               "metros": "Metros", "cobertura al cerrar la etapa %": "Cobertura al cerrar la etapa (%)"},
                  solo_csv=["etapa", "en línea", "desde (nodo)", "hasta (nodo)", "aporte del paso del voraz (puntos)"],
                  reglas=sorted({n for n in fin[:-1] if 0 < n < fin[-1]}))
    # Solo en el .tex, «Avenida» → «Av.», para que Desde y Hasta quepan en una o dos líneas en el ancho de la
    # página; el CSV conserva los nombres completos de OpenStreetMap.
    tex = tablas / "etapas.tex"
    tex.write_text(tex.read_text(encoding="utf-8").replace("Avenida ", "Av. "), encoding="utf-8")
    # El mapa: la reinstalación en naranjo (R1, R2, …, como en reinstalar.tex) y cada etapa en su color, con el
    # N.º de etapas.tex. Un punto es el sitio que deja una cámara y un triángulo, el sitio al que llega.
    rein_tras = [(o, dd) for o, dd, _ in rein["plan"]]
    quedan = list(C)
    for o in etapas["desde (nodo)"]:
        quedan.remove(o)                      # cada traslado de las etapas saca una cámara de su origen
    capas = [(set(quedan) - {dd for _, dd in rein_tras},
              dict(color="tab:green", markersize=22, label="Cámara que se queda")),
             ({o for o, _ in rein_tras}, dict(color="tab:orange", marker="x", markersize=30, linewidth=1.4,
                                              label="Reinstalación: cámara fuera de línea")),
             ({dd for _, dd in rein_tras}, dict(color="tab:orange", marker="s", markersize=22,
                                                label="Reinstalación: lugar nuevo"))]
    flechas = [(o, dd, "tab:orange") for o, dd in rein_tras]
    for e, color in zip(range(1, len(ETAPAS) + 1), COLORES_ETAPAS):
        tramo = etapas[etapas["etapa"] == e]
        nombre = f"Etapa {NOMBRES_ETAPAS[e - 1]}"
        capas += [(set(tramo["desde (nodo)"]), dict(color=color, markersize=22, label=f"{nombre}: cámara que sale")),
                  (set(tramo["hasta (nodo)"]), dict(color=color, markersize=34, marker="^",
                                                    label=f"{nombre}: lugar nuevo"))]
        flechas += [(o, dd, color) for o, dd in zip(tramo["desde (nodo)"], tramo["hasta (nodo)"])]
    salidas.mapa(G, c.pol, capas, figuras / "etapas.png",
                 "Reinstalación de las cámaras fuera de línea y etapas del plan", flechas=flechas,
                 leyenda=dict(loc="upper center", bbox_to_anchor=(0.5, 0.0), ncol=2, fontsize=9, frameon=False),
                 etiquetas=[(dd, f"R{k}") for k, (_, dd) in enumerate(rein_tras, start=1)]
                 + [(dd, str(k)) for k, dd in zip(etapas["N.º"], etapas["hasta (nodo)"])])
    print("Plan por etapas desde la configuración reinstalada, km por la red (húngaro / emparejamiento del voraz): "
          + "; ".join(f"etapa {e}: {a:.1f} / {b:.1f}" for e, (a, b) in enumerate(zip(km, km_voraz), start=1)))
    return pasos, fin, km


def validaciones(c, N, total, d, Xl, plan, rein, pasos, fin, km_etapas, conteo, nombres, tablas):
    """Las validaciones del plan: línea base al azar, peso y siniestros de los cruces con y sin cámara, los
    cruces cubiertos de cada plan (hoy, la reinstalación, la secuencia de reinstalar y cada etapa, y la óptima),
    la robustez del plan base y de la secuencia recomendada (reinstalar y la etapa uno) con otros criterios, los
    traslados entre nodos de un mismo cruce físico y la correlación con los nodos agrupados. `rein` es el
    resultado de reinstalar, y `pasos` y `fin`, los del plan por etapas que parte de ella. `conteo` (siniestros
    por cruce) es None sin los datos de CONASET: entonces se omiten las partes que los usan. Devuelve las tablas
    para imprimir."""
    G, F, C, w = c.G, c.F, c.C, c.w
    pct = lambda f, t=total: 100 * f / t    # noqa: E731
    f_hoy = cob.cobertura(C, N, w)

    # Línea base al azar: p cruces de F sin criterio, con semilla fija.
    vals = medir("Línea base al azar (cobertura de cruces sorteados)",
                 f"{SORTEOS} sorteos de {len(C)} cruces de F, semilla {SEMILLA}",
                 validacion.azar, N, w, F, len(C), SORTEOS, SEMILLA)
    ra = validacion.resumen_azar(vals, f_hoy)
    salidas.tabla(pd.DataFrame({"indicador": ["Sorteos", "Cruces de F por sorteo", "Semilla",
                                              "Cobertura media (%)", "Percentil 5 (%)", "Percentil 95 (%)",
                                              "Cobertura de la configuración actual (%)",
                                              "Sorteos con menos cobertura que la actual"],
                                "valor": pd.Series([SORTEOS, len(C), SEMILLA, pct(ra["media"]), pct(ra["p5"]),
                                                    pct(ra["p95"]), pct(f_hoy), ra["superados"]], dtype=object)}),
                  tablas, "azar")
    con = sorted(set(C))
    sin = [i for i in F if i not in set(C)]
    filas = []
    for nombre, nodos in (("con cámara hoy", con), ("sin cámara", sin)):
        fila_g = {"cruces de F": nombre, "cruces": len(nodos),
                  "peso medio (veh/día)": sum(w[i] for i in nodos) / len(nodos)}
        if conteo is not None:
            fila_g["siniestros medios por cruce, 2020 a 2025"] = sum(conteo[i] for i in nodos) / len(nodos)
        filas.append(fila_g)
    salidas.tabla(pd.DataFrame(filas), tablas, "con_camara", decimales={"peso medio (veh/día)": 0})

    # Cada plan en traslados y km acumulados desde hoy, cruces cubiertos (en número) y cobertura. La secuencia
    # recomendada es reinstalar y después las etapas, que parten de la configuración reinstalada.
    pasos_de = lambda n: [(s, e) for _, s, e, _ in pasos[1:n + 1]]    # noqa: E731
    km_r = sum(m for *_, m in rein["plan"]) / 1000
    n_r = len(rein["plan"])
    configs = [("Hoy", C, 0, 0.0), (f"Reinstalar las {n_r} fuera de línea", rein["camaras"], n_r, km_r)]
    configs += [(f"Reinstalar y etapa {nombre}", transicion.aplicar(rein["camaras"], pasos_de(n)), n_r + n, km_r + k)
                for nombre, n, k in zip(NOMBRES_ETAPAS, fin, km_etapas)]
    configs += [("Óptima (lexicográfica)", Xl, len(plan), sum(m for *_, m in plan) / 1000)]
    planes = pd.DataFrame([{"configuración": nombre, "traslados": t, "km por la red": k,
                            "cruces cubiertos": len(cob.cubiertos_por(N, X)),
                            "% de F": pct(len(cob.cubiertos_por(N, X)), len(F)), "cobertura %": pct(cob.cobertura(X, N, w))}
                           for nombre, X, t, k in configs])
    assert abs(planes["cobertura %"].iloc[1] - pct(rein["f"])) < 1e-9
    salidas.tabla(planes, tablas, "planes")

    # Robustez: el plan base y la secuencia recomendada medidos con otros criterios, frente a lo actual y al
    # óptimo de cada uno.
    secuencia = transicion.aplicar(rein["camaras"], pasos_de(fin[0]))      # reinstalar y la etapa uno
    prev = cs.previos(c, N, "vías estratégicas", max_m=MAX_M)
    w_phi, ext = cob.descontar(w, prev, 0.5)
    criterios = [("Pesos iguales", N, {i: 1.0 for i in F}, 0.0)]
    if conteo is not None:
        criterios.append(("Siniestros como peso (% de los asignados a F)", N, {i: float(conteo[i]) for i in F}, 0.0))
    criterios += [(f"R = {R} m", cob.vecinos(d["aguas arriba"], R), w, 0.0) for R in (200, 400)]
    criterios += [("Sin sentido de tránsito", cob.vecinos(d["sin sentido"], R_BASE), w, 0.0),
                  ("Cámaras municipales en las vías troncales y primarias, φ = 0,5", N, w_phi, ext)]
    filas, infos = [], []
    for nombre, Na, wa, base in criterios:
        infos.append({})
        _, fa = modelo.exacto(Na, wa, F, len(C), limite=LIMITE, info=infos[-1])
        t = sum(wa.values()) + base
        hoy, plan_a, sec = (pct(cob.cobertura(X, Na, wa) + base, t) for X in (C, Xl, secuencia))
        opt = pct(fa + base, t)
        filas.append({"criterio": nombre, "actual %": hoy, "plan base %": plan_a, "secuencia %": sec,
                      "óptimo del criterio %": opt, "ganancia capturada %": 100 * validacion.captura(hoy, plan_a, opt),
                      "ganancia capturada por la secuencia %": 100 * validacion.captura(hoy, sec, opt)})
    anotar("Robustez del plan: el óptimo de cada criterio", f"{len(criterios)} criterios, {len(C)} cámaras",
           juntar(infos))
    robustez = pd.DataFrame(filas)
    salidas.tabla(robustez, tablas, "robustez", formato=columnas_latex(3.6, 6, 1.55),
                  encabezados={"criterio": "Criterio", "actual %": "Actual (%)", "plan base %": "Plan base (%)",
                               "secuencia %": "Secuencia (%)", "óptimo del criterio %": "Óptimo del criterio (%)",
                               "ganancia capturada %": "Ganancia capturada por el plan base (%)",
                               "ganancia capturada por la secuencia %": "Ganancia capturada por la secuencia (%)"})

    # Traslados entre nodos de un mismo cruce físico: nodos de F a ≤ CRUCE_FISICO_M m, encadenados.
    grupo = validacion.grupos(G, F, CRUCE_FISICO_M)
    despues = transicion.aplicar(C, plan)
    assert set(despues) == Xl
    fisicos = pd.DataFrame({"indicador": [f"Cruces físicos (nodos de F a ≤ {CRUCE_FISICO_M} m, encadenados)",
                                          "Cruces físicos con más de un nodo", "Traslados del plan base",
                                          "Traslados con origen y destino en el mismo cruce físico",
                                          "Cámaras que cambian de cruce físico (traslados efectivos)"],
                            "valor": [len(set(grupo.values())),
                                      sum(k > 1 for k in pd.Series(list(grupo.values())).value_counts()),
                                      len(plan), validacion.mismo_cruce(plan, grupo),
                                      validacion.efectivos(C, despues, grupo)]})
    salidas.tabla(fisicos, tablas, "cruces_fisicos")

    # ρ de Spearman con los nodos agrupados: peso máximo y siniestros sumados de cada cruce físico.
    agrupados = None
    if conteo is not None:
        filas = []
        for unidad, pesos_u, sin_u in [("nodo de F", {i: w[i] for i in F}, conteo),
                                       (f"cruce físico (nodos a ≤ {CRUCE_FISICO_M} m), peso máximo del grupo",
                                        validacion.por_grupo({i: w[i] for i in F}, grupo, max),
                                        validacion.por_grupo(conteo, grupo, sum))]:
            rho, p = sn.spearman(pesos_u, sin_u)
            filas.append({"unidad": unidad, "unidades": len(pesos_u), "con algún siniestro": sum(v > 0 for v in sin_u.values()),
                          "ρ de Spearman": rho, "p-valor": sn.texto_p(p)})
        agrupados = pd.DataFrame(filas)
        salidas.tabla(agrupados, tablas, "siniestros_agrupados", decimales=2, formato=columnas_latex(6.0, 4, 1.8))
    return planes, robustez, fisicos, agrupados


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser()
    ap.add_argument("--descargar", action="store_true", help="vuelve a bajar la red y los semáforos de OSM")
    if ap.parse_args().descargar:
        grafo.descargar(DATA)

    c = medir("Carga del caso (red, F, cámaras y georreferencia por calles)", "comuna de Santiago",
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
    calles_dentro = [d for u, v, d in G.to_undirected().edges(data=True)
                     if pol.contains(Point(G.nodes[u]["x"], G.nodes[u]["y"]))
                     and pol.contains(Point(G.nodes[v]["x"], G.nodes[v]["y"]))]
    tramos = [d["length"] for d in calles_dentro]
    # Los valores q(c) del peso por jerarquía (ec. 1 del informe): cuatro niveles y cuántos tramos de la comuna
    # caen en cada uno.
    por_q = {}
    for clase, q in cob.FLUJO_CLASE.items():
        por_q.setdefault(q, []).append(clase)
    n_q = pd.Series([cob.flujo_clase(d.get("highway")) for d in calles_dentro]).value_counts()
    salidas.tabla(pd.DataFrame([{"clases de OpenStreetMap (y sus enlaces _link)": ", ".join(cl), "veh/día": q,
                                 "tramos de la comuna": int(n_q.get(q, 0))} for q, cl in por_q.items()]
                               + [{"clases de OpenStreetMap (y sus enlaces _link)": "las demás (residential, "
                                   "unclassified, service y otras)", "veh/día": cob.FLUJO_RESTO,
                                   "tramos de la comuna": int(n_q.get(cob.FLUJO_RESTO, 0))}]),
                  tablas, "pesos_clase")
    inv = datos.leer_inventario(INVENTARIO).dropna(subset=["lat", "lon"])
    # El inventario completo: cuántas cámaras tiene la UOCT en la región y cuántas traen coordenadas.
    salidas.tabla(pd.DataFrame({"indicador": ["Registros de la hoja «RM» (cámaras de la UOCT en la Región Metropolitana)",
                                              "De ellos, con coordenadas",
                                              "Rotuladas con la comuna de Santiago (con coordenadas, antes del filtro de 300 m)"],
                                "valor": [len(datos.registros(INVENTARIO)), len(inv), len(datos.camaras_comuna(inv))]}),
                  tablas, "inventario")
    dentro_pol = gpd.GeoSeries(gpd.points_from_xy(inv["lon"], inv["lat"]), crs=4326).to_crs(G.graph["crs"]).within(pol)
    ajenas = int((dentro_pol.to_numpy() & (inv["comuna"].fillna("") != "Santiago").to_numpy()).sum())
    pares_F = len(cKDTree([(G.nodes[j]["x"], G.nodes[j]["y"]) for j in F]).query_pairs(30))
    red = pd.DataFrame({"indicador": ["Nodos (con 500 m de margen)", "Arcos dirigidos (con margen)",
                                      "Tramos dentro de la comuna (sin sentido, los dos extremos dentro)",
                                      "Largo mediano de esos tramos (m)",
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
    salidas.tabla(sens, tablas, "sensibilidad", formato="rll" + r">{\raggedleft\arraybackslash}p{1.45cm}" * 6,
                  encabezados={"f(C) %": "actual %", "f(C en línea) %": "actual en línea %", "exacto %": "óptima %",
                               "brecha voraz %": "brecha del voraz %", "traslados lexicográfica": "traslados"})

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
                  tablas, "sensibilidad_F", encabezados={"óptimo %": "óptima %"})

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
                anotar("Lexicográfica, 1.ª fase (MCLP exacto, f*)", nombre, info["fase1"])
            anotar(f"Lexicográfica, 2.ª fase con α = {coma(alfa)}", nombre, info["fase2"])
            filas_a.append({"cámaras": nombre, "α": coma(alfa), "f %": 100 * f / total, "traslados": len(X - set(CC)),
                            "se quedan": quedan, "segundos 2.ª fase": info["fase2"]["segundos"],
                            "gap 2.ª fase %": 100 * info["fase2"]["gap"],
                            "óptimo 2.ª fase": "sí" if info["fase2"]["optimo"] else "no"})
    salidas.tabla(pd.DataFrame(filas_a), tablas, "alfa", decimales=2, formato=columnas_latex(2.2, 7, 1.6),
                  encabezados={"f %": "cobertura %", "gap 2.ª fase %": "brecha 2.ª fase %"})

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
    salidas.tabla(esc43, tablas, "escenario_43", decimales=2, formato=columnas_latex(2.2, 8, 1.4),
                  encabezados={"f(actual) %": "actual %", "óptimo %": "óptima %", "gap %": "brecha %"})

    Xl, fl, quedan, _ = lex[f"{len(C)} cámaras", 1.0]
    ie = {}
    Xe, fe = modelo.exacto(N, w, F, len(C), limite=LIMITE, info=ie)
    anotar("MCLP exacto (una fase)", f"{len(C)} cámaras", ie)
    ic = {}
    curva = modelo.curva_B(N, w, F, len(C), set(C), len(Xl - set(C)), limite=LIMITE, info=ic)
    anotar("Curva f*(B), un MCLP con a lo más B traslados por cada B", f"B = 0 a {len(Xl - set(C))}, {len(C)} cámaras", ic)
    salidas.tabla(pd.DataFrame([(B, 100 * f / total) for B, f in curva], columns=["B", "f*(B) %"]), tablas, "curva")
    plan = medir("Asignación húngara (qué cámara va a dónde)", f"{len(Xl - set(C))} traslados de la lexicográfica",
                 transicion.hungaro, G, transicion.por_mover(C, Xl), sorted(Xl - set(C)))
    salidas.tabla(pd.DataFrame(plan, columns=["desde (nodo)", "hasta (nodo)", "metros"]), tablas, "traslados")
    # El mismo plan con las calles de cada cruce, como en la app: es la tabla del informe (Anexo C).
    nombres = georef.nombres_por_nodo(G)
    # Con el número de cada traslado y el nombre de la cámara en el inventario (las del mismo cruce se distinguen).
    mover = transicion.por_mover_indices(C, Xl)
    cam_plan = [mover[i] for i in transicion.indices_plan([C[a] for a in mover], plan)]
    salidas.tabla(pd.DataFrame([(k, cams.iloc[a]["nombre"], cs.calles(nombres, o), cs.calles(nombres, d), m)
                                for k, (a, (o, d, m)) in enumerate(zip(cam_plan, plan), start=1)],
                               columns=["N.º", "cámara", "desde (calles del cruce)", "hasta (calles del cruce)", "metros"]),
                  tablas, "traslados_calles", decimales=0,
                  formato="r" + r">{\raggedright\arraybackslash}p{2.8cm}" + r">{\raggedright\arraybackslash}p{4.8cm}" * 2 + "r")
    inter = medir("Voraz de intercambio", f"δ ∈ {{{'; '.join(coma(x) for x in DELTAS)}}} %, {len(C)} cámaras",
                  lambda: {pct: transicion.voraz_intercambio(N, w, F, C, pct / 100 * total) for pct in DELTAS})
    salidas.tabla(pd.DataFrame([{"delta %": coma(k), "traslados": len(v) - 1, "f %": 100 * v[-1][-1] / total}
                                for k, v in inter.items()]), tablas, "intercambio")
    # La secuencia recomendada: reinstalar las fuera de línea y, desde ahí, el plan por etapas.
    rein = reinstalar(c, N, total, nombres, tablas)
    pasos, fin, km_etapas = plan_por_etapas(c, N, total, rein, nombres, tablas, figuras)

    salidas.figura_estado(G, pol, F, cams, figuras / "estado.png")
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

    # Cobertura previa (KS, K4): cruces que la UOCT ya ve por cámaras que no son suyas. Sin ubicaciones,
    # el escenario «vías estratégicas» (Oficio 38989/2026) pone una cámara municipal en cada cruce troncal
    # o primario; «autopistas», las de las concesionarias dentro de la comuna (en el inventario, sin
    # rótulo de comuna), cada una en su cruce de F a ≤ MAX_M m. Las dos son cotas superiores.
    escenarios = [("ninguno", 0.0)] + [(e, phi) for e in ("vías estratégicas", "autopistas") for phi in PHIS]
    au = cs.leer_autopistas()
    nodos_au, metros_au = cs.en_cruces(c, au, MAX_M)
    salidas.tabla(pd.DataFrame({"indicador": ["Cámaras de autopista dentro de la comuna (sin rótulo de comuna)",
                                              "De ellas, en línea", f"A ≤ {MAX_M} m de un cruce de F",
                                              "Cruces de F donde quedan",
                                              "Distancia mediana al cruce de F más cercano (m)"],
                                "valor": pd.Series([len(au), int(au["en_linea"].sum()),
                                                    sum(n is not None for n in nodos_au),
                                                    len({n for n in nodos_au if n is not None}),
                                                    round(float(pd.Series(metros_au).median()), 1)], dtype=object)}),
                  tablas, "autopistas")
    if cs.MUNICIPALES.exists():
        escenarios += [("ubicaciones reales", phi) for phi in PHIS]
    filas_p, infos_p, liberadas = [], [], []
    for esc, phi in escenarios:
        prev = cs.previos(c, N, esc, max_m=MAX_M)
        wp, ext = cob.descontar(w, prev, phi)
        info = {}
        X, fp, _ = modelo.lexicografico(N, wp, F, len(C), set(C), limite=LIMITE, info=info)
        infos_p += [info["fase1"], info["fase2"]]
        mov = [o for o, _, _ in transicion.hungaro(G, transicion.por_mover(C, X), sorted(X - set(C)))]
        sale = [o for o in mov if o in prev]
        liberadas += [{"escenario": esc, "φ": coma(phi), "nodo": o,
                       "cámaras en el cruce": " / ".join(cams.loc[cams["nodo"] == o, "nombre"])} for o in sorted(set(sale))]
        filas_p.append({"escenario": esc, "φ": coma(phi), "cruces ya cubiertos": len(prev),
                        "cobertura externa %": 100 * ext / total,
                        "f(actual) %": 100 * (cob.cobertura(C, N, wp) + ext) / total,
                        "óptimo %": 100 * (fp + ext) / total, "traslados": len(X - set(C)),
                        "cámaras en cruces ya vistos": sum(n in prev for n in C),
                        "de esas, se trasladan": len(sale)})
    anotar("Lexicográfica con cobertura previa (las dos fases)", f"{len(escenarios)} escenarios, {len(C)} cámaras",
           juntar(infos_p))
    prev_df = pd.DataFrame(filas_p)
    salidas.tabla(prev_df, tablas, "previos", formato=columnas_latex(2.6, 8, 1.4),
                  encabezados={"f(actual) %": "actual %", "óptimo %": "óptima %"})
    pd.DataFrame(liberadas, columns=["escenario", "φ", "nodo", "cámaras en el cruce"]).to_csv(
        tablas / "previos_camaras.csv", index=False)

    n56, n43 = grupos
    tab_s = None
    if SINIESTROS.exists():
        tab_s = tablas_siniestros(c, N, total, {f"Hoy, {n56}": C, f"Hoy, {n43}": C_ef, f"Óptima, {n56}": Xl,
                                                f"Óptima, {n43}": lex[n43, 1.0][0]}, tablas)
    else:
        print(f"Sin siniestros: falta {SINIESTROS.relative_to(RAIZ).as_posix()} "
              "(se baja con python preprocesamiento/descargar_siniestros.py); se sigue sin esas tablas")
    valid = validaciones(c, N, total, d, Xl, plan, rein, pasos, fin, km_etapas, tab_s[2] if tab_s is not None else None, nombres, tablas)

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

    # Figuras del informe: las que se dibujan desde las tablas ya escritas (out/tablas/*.csv) y el diagrama
    # de la arquitectura (el interactivo, para presentar, está en informe/arquitectura/).
    medir("Figuras del informe (arquitectura, curva α, escenarios, cobertura previa y siniestros)",
          "desde out/tablas", figuras_informe.todas, tablas, figuras)

    # Tiempos y gaps de todos los procedimientos (KS), con la máquina, las versiones y el total de run.py.
    tiempos = pd.DataFrame(TIEMPOS)
    salidas.tabla(tiempos, tablas, "tiempos", decimales=2, encabezados={"gap %": "brecha %"},
                  formato=r">{\raggedright\arraybackslash}p{4.2cm}>{\raggedright\arraybackslash}p{3.6cm}rrrrl")
    total_run = time.perf_counter() - t0
    salidas.tabla(por_fase(tiempos, total_run), tablas, "tiempos_fases", decimales=2,
                  formato=columnas_latex(6.4, 4, 2.0), encabezados={"gap máximo %": "brecha máxima %"})
    cpu, nucleos, memoria = maquina_cpu()
    maquina = pd.DataFrame({"dato": ["procesador", "núcleos", "memoria RAM (GB)", "sistema", "Python",
                                     "HiGHS (highspy)", "Pyomo",
                                     "tope de tiempo por MILP (s)", "gap exigido", "tiempo total de run.py (s)",
                                     "MILP del caso base: variables binarias x",
                                     "MILP del caso base: variables continuas y",
                                     "MILP del caso base: restricciones"],
                            "valor": [cpu, nucleos, memoria, platform.platform(), platform.python_version(),
                                      version("highspy"), version("pyomo"), str(LIMITE), "0", salidas.numero(total_run, 1),
                                      str(len(F)), str(len(N)), str(len(N) + 1)]})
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
    if tab_s is not None:
        print(tab_s[0].round(1).to_string(index=False))
        print(tab_s[1].round(2).to_string(index=False))
    for t in valid:
        if t is not None:
            print(t.round(2).to_string(index=False))
    print(observ.round(1).to_string(index=False))
    print(f"Voraz de observabilidad: {len(curva_o)} cámaras llegan al {100 * curva_o[-1][1] / rc:.1f} % del rango "
          f"({rc} flujos independientes en {len(base.u)} tramos)")
    print(tiempos.round(2).to_string(index=False))
    print(maquina.to_string(index=False))


if __name__ == "__main__":
    main()
