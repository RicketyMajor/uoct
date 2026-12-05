"""Lleva los resultados de run.py al informe en LaTeX.

    python informe/sincronizar.py "<ruta a informe_final>"

Copia out/tablas/*.tex a <informe>/tablas/, out/figuras/*.png a <informe>/figuras/ y escribe
<informe>/cifras.tex con una macro por cifra (\\cobHoy, \\traslados, ...). Así ninguna cifra del
texto se escribe a mano: si run.py cambia, se vuelve a correr este script y se recompila.

Para agregar o cambiar una cifra, solo se toca CIFRAS. Cada entrada es
    nombre de la macro: (archivo CSV, filtro de filas, columna, decimales[, operación])
- archivo: un CSV de out/tablas/, o «procesados/<x>.csv» para data/procesados/ (también lo escribe run.py).
- filtro: {columna: valor} elige las filas cuyo valor es igual (o calza con re.compile(...));
  None toma todas las filas.
- operación: "celda" (por omisión: el filtro debe dejar una sola fila), "suma", "km" (suma / 1000),
  "maximo", "minimo", "filas" (cuántas filas calzan), "texto" (la celda tal cual, sin decimales) o
  "resta": el filtro es un par (fila 1, fila 2) y la columna, una o un par (columna 1, columna 2);
  da celda 1 − celda 2.
Los números van con coma decimal y punto de miles, redondeados a los decimales declarados.
"""
import csv
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
OUT = RAIZ / "out"

UNO = re.compile(r"56 cámaras|43 en línea")      # los MILP individuales del caso base
CASO_56 = {"configuración": "56 cámaras"}
R300 = {"R": "300", "peso": "jerarquía", "distancia": "aguas arriba"}     # caso base en sensibilidad.csv

CIFRAS = {
    # Situación actual e inventario
    "camaras": ("control.csv", {"indicador": "C (cámaras)"}, "este prototipo", 0),
    "camarasEnLinea": ("control.csv", {"indicador": "C en línea"}, "este prototipo", 0),
    "camarasFueraDeLinea": ("control.csv", ({"indicador": "C (cámaras)"}, {"indicador": "C en línea"}),
                            "este prototipo", 0, "resta"),
    "crucesDobles": ("control.csv", ({"indicador": "C (cámaras)"}, {"indicador": "Cruces con cámara"}),
                     "este prototipo", 0, "resta"),     # 56 cámaras en 54 cruces: 2 cruces con dos cámaras
    "paresCercanos": ("red.csv", {"indicador": "Pares de nodos de F a menos de 30 m entre sí"}, "valor", 0),
    "largoMedianoTramo": ("red.csv", {"indicador": "Largo mediano de esas calles (m)"}, "valor", 0),
    "excluidasAutopista": ("procesados/camaras_excluidas.csv", {"motivo": re.compile(r".*autopista.*"), "comuna": ""},
                           "nombre", 0, "filas"),
    "excluidasVecinas": ("procesados/camaras_excluidas.csv", {"motivo": re.compile(r".*autopista.*"),
                                                              "comuna": re.compile(r".+")}, "nombre", 0, "filas"),
    "metrosBellavista": ("georreferencia_corregidas.csv", {"nombre": "Bellavista - Purísima"}, "metros GPS-nodo", 0),
    "cruces": ("control.csv", {"indicador": "F (cruces semaforizados)"}, "este prototipo", 0),
    "crucesConsolidados": ("control.csv", {"indicador": "F (cruces semaforizados)"}, "Estado del proyecto", 0),
    "crucesConCamara": ("control.csv", {"indicador": "Cruces con cámara"}, "este prototipo", 0),
    "nodosRed": ("red.csv", {"indicador": "Nodos (con 500 m de margen)"}, "valor", 0),
    "arcosRed": ("red.csv", {"indicador": "Arcos dirigidos (con margen)"}, "valor", 0),
    "camarasLejos": ("red.csv", {"indicador": "Cámaras a más de 30 m de su cruce"}, "valor", 0),
    "distanciaMaximaCamara": ("red.csv", {"indicador": "Distancia máxima cámara-cruce (m)"}, "valor", 0),
    "camarasSinRotulo": ("red.csv", {"indicador": "Cámaras dentro de la comuna sin rótulo «Santiago» (no se usan)"},
                         "valor", 0),
    # Georreferencia por los nombres de las calles
    "georCoincide": ("georreferencia.csv", {"estado": "coincide"}, "cámaras", 0),
    "georCorregida": ("georreferencia.csv", {"estado": "corregida"}, "cámaras", 0),
    "georSinCalce": ("georreferencia.csv", {"estado": "sin calce"}, "cámaras", 0),
    "georCoincideEnLinea": ("georreferencia.csv", {"estado": "coincide"}, "en línea", 0),
    "georCorregidaEnLinea": ("georreferencia.csv", {"estado": "corregida"}, "en línea", 0),
    "georSinCalceEnLinea": ("georreferencia.csv", {"estado": "sin calce"}, "en línea", 0),
    "correccionMinima": ("georreferencia_corregidas.csv", {"estado": "corregida"}, "metros corrección", 0, "minimo"),
    "correccionMaxima": ("georreferencia_corregidas.csv", {"estado": "corregida"}, "metros corrección", 0, "maximo"),
    "metrosDuplicada": ("georreferencia_corregidas.csv", {"nombre": "Compañía - San Martin"}, "metros GPS-nodo", 0),
    # Caso base: 56 cámaras y 43 en línea (R = 300 m aguas arriba, peso por jerarquía)
    "cobHoy": ("escenario_43.csv", {"configuración": "56 cámaras"}, "f(actual) %", 1),
    "cobVoraz": ("escenario_43.csv", {"configuración": "56 cámaras"}, "voraz %", 1),
    "cobOptima": ("escenario_43.csv", {"configuración": "56 cámaras"}, "óptimo %", 1),
    "traslados": ("escenario_43.csv", {"configuración": "56 cámaras"}, "traslados", 0),
    "cobHoyCuarentaYTres": ("escenario_43.csv", {"configuración": "43 en línea"}, "f(actual) %", 1),
    "cobVorazCuarentaYTres": ("escenario_43.csv", {"configuración": "43 en línea"}, "voraz %", 1),
    "cobOptimaCuarentaYTres": ("escenario_43.csv", {"configuración": "43 en línea"}, "óptimo %", 1),
    "trasladosCuarentaYTres": ("escenario_43.csv", {"configuración": "43 en línea"}, "traslados", 0),
    "kmTraslados": ("traslados.csv", None, "metros", 1, "km"),
    "brechaHoy": ("escenario_43.csv", (CASO_56, CASO_56), ("óptimo %", "f(actual) %"), 0, "resta"),
    "cobHoyDoscientos": ("sensibilidad.csv", {**R300, "R": "200"}, "f(C) %", 1),
    "cobHoyCuatrocientos": ("sensibilidad.csv", {**R300, "R": "400"}, "f(C) %", 1),
    "cobHoyUniforme": ("sensibilidad.csv", {**R300, "peso": "uniforme"}, "f(C) %", 1),
    "seQuedan": ("alfa.csv", {"cámaras": "56 cámaras", "α": "1"}, "se quedan", 0),
    # Sensibilidad α: f ≥ α·f* en la 2.ª fase
    "cobAlfaNoventaYNueve": ("alfa.csv", {"cámaras": "56 cámaras", "α": "0,99"}, "f %", 1),
    "trasladosAlfaNoventaYNueve": ("alfa.csv", {"cámaras": "56 cámaras", "α": "0,99"}, "traslados", 0),
    "seQuedanAlfaNoventaYNueve": ("alfa.csv", {"cámaras": "56 cámaras", "α": "0,99"}, "se quedan", 0),
    "cesionAlfaNoventaYNueve": ("alfa.csv", ({"cámaras": "56 cámaras", "α": "1"},
                                             {"cámaras": "56 cámaras", "α": "0,99"}), "f %", 1, "resta"),
    "ahorroAlfaNoventaYNueve": ("alfa.csv", ({"cámaras": "56 cámaras", "α": "1"},
                                             {"cámaras": "56 cámaras", "α": "0,99"}), "traslados", 0, "resta"),
    "cobAlfaNoventaYCinco": ("alfa.csv", {"cámaras": "56 cámaras", "α": "0,95"}, "f %", 1),
    "trasladosAlfaNoventaYCinco": ("alfa.csv", {"cámaras": "56 cámaras", "α": "0,95"}, "traslados", 0),
    "cobAlfaOchentaYCinco": ("alfa.csv", {"cámaras": "56 cámaras", "α": "0,85"}, "f %", 1),
    "trasladosAlfaOchentaYCinco": ("alfa.csv", {"cámaras": "56 cámaras", "α": "0,85"}, "traslados", 0),
    "cobCuarentaYTresAlfaNoventaYNueve": ("alfa.csv", {"cámaras": "43 en línea", "α": "0,99"}, "f %", 1),
    "trasladosCuarentaYTresAlfaNoventaYNueve": ("alfa.csv", {"cámaras": "43 en línea", "α": "0,99"}, "traslados", 0),
    "cobCuarentaYTresAlfaNoventaYCinco": ("alfa.csv", {"cámaras": "43 en línea", "α": "0,95"}, "f %", 1),
    "trasladosCuarentaYTresAlfaNoventaYCinco": ("alfa.csv", {"cámaras": "43 en línea", "α": "0,95"}, "traslados", 0),
    "cobCuarentaYTresAlfaOchentaYCinco": ("alfa.csv", {"cámaras": "43 en línea", "α": "0,85"}, "f %", 1),
    "trasladosCuarentaYTresAlfaOchentaYCinco": ("alfa.csv", {"cámaras": "43 en línea", "α": "0,85"}, "traslados", 0),
    # Plan con a lo más B = 10 traslados, intercambio y recuperación
    "cobBDiez": ("curva.csv", {"B": "10"}, "f*(B) %", 1),
    "kmTrasladosBDiez": ("traslados_B10.csv", None, "metros", 1, "km"),
    "trasladosIntercambio": ("intercambio.csv", {"delta %": "0"}, "traslados", 0),
    "cobIntercambio": ("intercambio.csv", {"delta %": "0"}, "f %", 1),
    "recuperacionLexicografica": ("recuperacion.csv", {"plan": "Lexicográfica"}, "solo trasladadas %", 1),
    "recuperacionBDiez": ("recuperacion.csv", {"plan": "Óptimo con B = 10"}, "solo trasladadas %", 1),
    # Cobertura previa de las cámaras municipales (escenario «vías estratégicas», cota superior)
    "previosCruces": ("previos.csv", {"escenario": "vías estratégicas", "φ": "0,5"}, "cruces ya cubiertos", 0),
    "cobExternaMedio": ("previos.csv", {"escenario": "vías estratégicas", "φ": "0,5"}, "cobertura externa %", 1),
    "cobHoyMedio": ("previos.csv", {"escenario": "vías estratégicas", "φ": "0,5"}, "f(actual) %", 1),
    "cobOptimaMedio": ("previos.csv", {"escenario": "vías estratégicas", "φ": "0,5"}, "óptimo %", 1),
    "trasladosMedio": ("previos.csv", {"escenario": "vías estratégicas", "φ": "0,5"}, "traslados", 0),
    "cobExternaUno": ("previos.csv", {"escenario": "vías estratégicas", "φ": "1"}, "cobertura externa %", 1),
    "cobHoyUno": ("previos.csv", {"escenario": "vías estratégicas", "φ": "1"}, "f(actual) %", 1),
    "cobOptimaUno": ("previos.csv", {"escenario": "vías estratégicas", "φ": "1"}, "óptimo %", 1),
    "trasladosUno": ("previos.csv", {"escenario": "vías estratégicas", "φ": "1"}, "traslados", 0),
    # Sensibilidad: sin sentido de tránsito y cruces consolidados
    "cobHoySinSentido": ("sensibilidad.csv", {"R": "300", "peso": "jerarquía", "distancia": "sin sentido"},
                         "f(C) %", 1),
    "cobOptimaSinSentido": ("sensibilidad.csv", {"R": "300", "peso": "jerarquía", "distancia": "sin sentido"},
                            "exacto %", 1),
    "trasladosSinSentido": ("sensibilidad.csv", {"R": "300", "peso": "jerarquía", "distancia": "sin sentido"},
                            "traslados lexicográfica", 0),
    "cobHoyConsolidados": ("sensibilidad_F.csv", {"F": "527 cruces consolidados", "peso": "jerarquía"}, "actual %", 1),
    "cobOptimaConsolidados": ("sensibilidad_F.csv", {"F": "527 cruces consolidados", "peso": "jerarquía"},
                              "óptimo %", 1),
    "trasladosConsolidados": ("sensibilidad_F.csv", {"F": "527 cruces consolidados", "peso": "jerarquía"},
                              "traslados", 0),
    # Observabilidad de flujos (rango de las mediciones, toda la comuna)
    "rangoActual": ("observabilidad.csv", {"conservación": "toda la comuna", "configuración": "Actual"}, "rango %", 1),
    "rangoTodos": ("observabilidad.csv", {"conservación": "toda la comuna", "configuración": "Todos los cruces F (531)"},
                   "rango %", 1),
    # Tiempos y gaps (HiGHS)
    "milpMasLento": ("tiempos.csv", {"configuración": UNO, "óptimo": "sí"}, "segundos", 2, "maximo"),
    "gapMaximo": ("tiempos.csv", {"óptimo": "sí"}, "gap %", 2, "maximo"),
    "milpsNoOptimos": ("tiempos.csv", {"óptimo": "no"}, "segundos", 0, "filas"),
    "tiempoCarga": ("tiempos.csv", {"procedimiento": "Carga del caso: red, F, cámaras y georreferencia por calles"},
                    "segundos", 1),
    "tiempoSensibilidad": ("tiempos.csv", {"procedimiento": "MCLP exacto y lexicográfica (sensibilidad)"},
                           "segundos", 1),
    "tiempoCurvaB": ("tiempos.csv", {"procedimiento": "Curva f*(B): un MCLP con a lo más B traslados por cada B"},
                     "segundos", 1),
    "tiempoHungaro": ("tiempos.csv", {"procedimiento": "Asignación húngara (qué cámara va a dónde)",
                                      "configuración": "51 traslados de la lexicográfica"}, "segundos", 1),
    "tiempoProcedimientos": ("tiempos.csv", None, "segundos", 0, "suma"),
    "topeTiempo": ("tiempos_maquina.csv", {"dato": "tope de tiempo por MILP (s)"}, "valor", 0),
    "versionHighs": ("tiempos_maquina.csv", {"dato": "HiGHS (highspy)"}, "valor", 0, "texto"),
    "versionPyomo": ("tiempos_maquina.csv", {"dato": "Pyomo"}, "valor", 0, "texto"),
    "versionPython": ("tiempos_maquina.csv", {"dato": "Python"}, "valor", 0, "texto"),
}

ESPECIALES = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_",
              "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}


def formato(x, decimales):
    """Coma decimal y punto de miles: 3804 → '3.804'; 45.97 con 1 decimal → '46,0'."""
    texto = f"{x:,.{decimales}f}".replace(",", " ").replace(".", ",").replace(" ", ".")
    return texto.lstrip("-") if float(f"{x:.{decimales}f}") == 0 else texto


def escapar(texto):
    return "".join(ESPECIALES.get(c, c) for c in texto)


def calza(fila, filtro):
    return all(v.fullmatch(fila[k]) if isinstance(v, re.Pattern) else fila[k] == v
               for k, v in (filtro or {}).items())


def leer(ruta):
    with open(ruta, encoding="utf-8-sig", newline="") as f:      # -sig: los CSV de data/procesados traen BOM
        return list(csv.DictReader(f))


def ruta_csv(origen, archivo):
    """out/tablas/<archivo>, o data/procesados/<x> (junto a out/) si el archivo es «procesados/<x>»."""
    if archivo.startswith("procesados/"):
        return origen.parent / "data" / archivo
    return origen / "tablas" / archivo


def una_celda(tablas, nombre, archivo, filtro, columna):
    filas = [f for f in tablas[archivo] if calza(f, filtro)]
    if len(filas) != 1:
        raise ValueError(f"\\{nombre}: {len(filas)} filas de {archivo} calzan con {filtro}; debe ser una")
    return float(filas[0][columna].replace(",", "."))


def valor(tablas, nombre, regla):
    archivo, filtro, columna, decimales, *resto = regla
    operacion = resto[0] if resto else "celda"
    if operacion == "resta":
        (f1, f2), (c1, c2) = filtro, (columna if isinstance(columna, tuple) else (columna, columna))
        return formato(una_celda(tablas, nombre, archivo, f1, c1) - una_celda(tablas, nombre, archivo, f2, c2),
                       decimales)
    filas = [f for f in tablas[archivo] if calza(f, filtro)]
    if operacion == "filas":
        return formato(len(filas), 0)
    if not filas:
        raise ValueError(f"\\{nombre}: ninguna fila de {archivo} calza con {filtro}")
    if operacion in ("celda", "texto") and len(filas) != 1:
        raise ValueError(f"\\{nombre}: {len(filas)} filas de {archivo} calzan con {filtro}; debe ser una")
    if operacion == "texto":
        return escapar(filas[0][columna])
    numeros = [float(f[columna].replace(",", ".")) for f in filas]
    x = {"celda": lambda v: v[0], "suma": sum, "km": lambda v: sum(v) / 1000,
         "maximo": max, "minimo": min}[operacion](numeros)
    return formato(x, decimales)


def escribir(ruta, datos):
    """Escribe en el mismo archivo si ya existe (Google Drive borra lo que se reemplaza por renombrado)."""
    if ruta.exists():
        with open(ruta, "r+b") as f:
            f.write(datos)
            f.truncate()
    else:
        ruta.write_bytes(datos)


def main(destino, origen=OUT):
    destino, origen = Path(destino), Path(origen)
    archivos = sorted({regla[0] for regla in CIFRAS.values()})
    faltan = [str(ruta_csv(origen, a)) for a in archivos if not ruta_csv(origen, a).is_file()]
    if faltan:
        raise FileNotFoundError(f"faltan: {', '.join(faltan)} (correr run.py)")
    tablas = {a: leer(ruta_csv(origen, a)) for a in archivos}
    lineas = ["% Generado por informe/sincronizar.py desde out/tablas/ y data/procesados/: no editar a mano.", ""]
    lineas += [f"\\newcommand{{\\{n}}}{{{valor(tablas, n, r)}}}" for n, r in CIFRAS.items()]

    for sub, patron in (("tablas", "*.tex"), ("figuras", "*.png")):
        (destino / sub).mkdir(parents=True, exist_ok=True)
        for f in sorted((origen / sub).glob(patron)):
            escribir(destino / sub / f.name, f.read_bytes())
    escribir(destino / "cifras.tex", ("\n".join(lineas) + "\n").encode("utf-8"))
    return len(CIFRAS)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    n = main(sys.argv[1])
    print(f"{n} cifras en {Path(sys.argv[1]) / 'cifras.tex'}; tablas y figuras copiadas")
