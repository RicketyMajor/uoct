"""informe/sincronizar.py: cada cifra del informe sale de una celda (o de una suma) de out/tablas/*.csv."""
import csv
import re
from pathlib import Path

import pytest

from informe import sincronizar as s

RAIZ = Path(__file__).resolve().parents[1]
OUT = RAIZ / "out"
hay_out = pytest.mark.skipif(not (OUT / "tablas" / "siniestros.csv").is_file(),
                             reason="falta out/ completo: bajar los siniestros (preprocesamiento/) y correr run.py")


def leer_macros(ruta):
    texto = ruta.read_text(encoding="utf-8")
    return dict(re.findall(r"\\newcommand\{\\([A-Za-z]+)\}\{((?:[^{}]|\{[^{}]*\})*)\}", texto))


def numero(texto):
    """'3.804' → 3804.0; '46,0' → 46.0 (punto de miles y coma decimal)."""
    return float(texto.replace(".", "").replace(",", "."))


def calza(fila, filtro):
    return all(v.fullmatch(fila[k]) if isinstance(v, re.Pattern) else fila[k] == v
               for k, v in (filtro or {}).items())


def ruta_csv(archivo):
    """out/tablas/<archivo>, o data/procesados/<x> si el archivo es «procesados/<x>»."""
    if archivo.startswith("procesados/"):
        return RAIZ / "data" / archivo
    return OUT / "tablas" / archivo


def una_celda(archivo, filtro, columna):
    with open(ruta_csv(archivo), encoding="utf-8-sig", newline="") as f:
        filas = [r for r in csv.DictReader(f) if calza(r, filtro)]
    assert len(filas) == 1, f"{archivo}: el filtro {filtro} debe dar una sola fila"
    return float(filas[0][columna].replace(",", "."))


def esperado(archivo, filtro, columna, operacion):
    """Lo que la macro debe valer, calculado aquí sin usar sincronizar."""
    if operacion == "resta":
        (f1, f2), (c1, c2) = filtro, (columna if isinstance(columna, tuple) else (columna, columna))
        return una_celda(archivo, f1, c1) - una_celda(archivo, f2, c2)
    with open(ruta_csv(archivo), encoding="utf-8-sig", newline="") as f:
        filas = [r for r in csv.DictReader(f) if calza(r, filtro)]
    if operacion == "filas":
        return len(filas)
    if operacion == "texto":
        assert len(filas) == 1
        return filas[0][columna]
    if operacion == "fecha":
        assert len(filas) == 1
        anio, mes, dia = filas[0][columna].split("-")
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                 "octubre", "noviembre", "diciembre"]
        return f"{int(dia)} de {meses[int(mes) - 1]} de {anio}"
    valores = [float(r[columna].replace(",", ".")) for r in filas]
    if operacion == "celda":
        assert len(valores) == 1, f"{archivo}: el filtro {filtro} debe dar una sola fila"
        return valores[0]
    return {"suma": sum(valores), "km": sum(valores) / 1000, "minutos": sum(valores) / 60, "maximo": max(valores),
            "minimo": min(valores)}[operacion]


def test_formato_con_coma_decimal_y_punto_de_miles():
    assert s.formato(45.97239448954634, 1) == "46,0"
    assert s.formato(39.15044546835977, 1) == "39,2"
    assert s.formato(51.0, 0) == "51"
    assert s.formato(3804, 0) == "3.804"
    assert s.formato(0.3466, 2) == "0,35"
    assert s.formato(1.3e-14, 2) == "0,00"


def test_resta_entre_dos_celdas_de_filas_o_columnas_distintas(tmp_path):
    ruta = tmp_path / "a.csv"
    ruta.write_text("plan,f %,g %\nx,71.06,45.97\ny,70.38,1\n", encoding="utf-8")
    tablas = {"a.csv": s.leer(ruta)}
    assert s.valor(tablas, "brecha", ("a.csv", ({"plan": "x"}, {"plan": "x"}), ("f %", "g %"), 0, "resta")) == "25"
    assert s.valor(tablas, "cesion", ("a.csv", ({"plan": "x"}, {"plan": "y"}), "f %", 1, "resta")) == "0,7"


def test_minutos_y_texto_con_signo_menor(tmp_path):
    ruta = tmp_path / "b.csv"
    ruta.write_text('dato,valor,p\nt,162,"< 0,001"\n', encoding="utf-8")
    tablas = {"b.csv": s.leer(ruta)}
    assert s.valor(tablas, "t", ("b.csv", {"dato": "t"}, "valor", 1, "minutos")) == "2,7"
    assert s.valor(tablas, "p", ("b.csv", {"dato": "t"}, "p", 0, "texto")) == r"\textless{} 0,001"
    assert s.fecha("2026-12-04") == "4 de diciembre de 2026"


@hay_out
def test_cada_macro_coincide_con_su_celda(tmp_path):
    s.main(tmp_path, OUT)
    macros = leer_macros(tmp_path / "cifras.tex")
    assert set(macros) == set(s.CIFRAS)
    for nombre, regla in s.CIFRAS.items():
        archivo, filtro, columna, decimales, *resto = regla
        operacion = resto[0] if resto else "celda"
        valor = esperado(archivo, filtro, columna, operacion)
        if operacion in ("texto", "fecha"):
            assert macros[nombre].replace(r"\textless{}", "<") == valor, nombre
            continue
        if decimales:
            assert re.fullmatch(r"[\d.]+,\d{%d}" % decimales, macros[nombre]), (nombre, macros[nombre])
        else:
            assert re.fullmatch(r"\d{1,3}(\.\d{3})*", macros[nombre]), (nombre, macros[nombre])
        assert abs(numero(macros[nombre]) - valor) <= 0.5 * 10 ** -decimales + 1e-9, (nombre, macros[nombre], valor)


def test_estan_las_macros_nuevas_del_informe_final():
    """Los nombres de las macros que usa el texto del informe final: no se renombran."""
    nuevas = {"trasladosEtapaUno", "cobEtapaUno", "kmEtapaUno", "trasladosEtapaDos", "cobEtapaDos", "kmEtapaDos",
              "crucesCubiertosEtapaUno", "sorteosAzar", "cobAzarMedia", "cobAzarInferior",
              "cobAzarSuperior", "sorteosSuperados", "pesoMedioConCamara", "pesoMedioSinCamara",
              "siniestrosMedioConCamara", "siniestrosMedioSinCamara", "criteriosRobustez", "capturaMinima",
              "capturaMaxima", "cobReinstalar", "crucesCubiertosHoy", "crucesCubiertosOptima",
              "trasladosMismoCruce", "trasladosEfectivos", "rhoSiniestrosAgrupado", "camarasRegion", "camarasConCoordenadas", "camarasRotuladas", "brechaVorazPuntos",
              "cobHoyCero", "cobOptimaCero", "trasladosReinstalar", "kmReinstalar", "crucesCubiertosReinstalar",
              "capturaMinimaSecuencia", "capturaMaximaSecuencia"}
    assert nuevas <= set(s.CIFRAS)
    # El plan tiene dos etapas (umbrales 0,5 y 0,25): las macros de una tercera ya no existen.
    assert not {"trasladosEtapaTres", "cobEtapaTres", "kmEtapaTres", "crucesCubiertosEtapaDos"} & set(s.CIFRAS)


@hay_out
def test_las_etapas_coinciden_con_el_voraz_de_intercambio():
    """Cada etapa de etapas.csv termina donde se detiene el voraz con su umbral, que parte de la configuración
    reinstalada (intercambio_reinstalada.csv), con la misma cobertura aunque el húngaro reasigne qué cámara va a
    cada destino; y planes.csv da esa misma cobertura a la secuencia."""
    with open(OUT / "tablas" / "etapas.csv", encoding="utf-8", newline="") as f:
        etapas = list(csv.DictReader(f))
    with open(OUT / "tablas" / "intercambio_reinstalada.csv", encoding="utf-8", newline="") as f:
        inter = {r["delta %"]: r for r in csv.DictReader(f)}
    with open(OUT / "tablas" / "planes.csv", encoding="utf-8", newline="") as f:
        planes = {r["configuración"]: r for r in csv.DictReader(f)}
    assert [int(r["N.º"]) for r in etapas] == list(range(1, len(etapas) + 1))
    assert {r["etapa"] for r in etapas} <= {"1", "2"} and "Reinstalar y etapa tres" not in planes
    for etapa, delta, nombre in (("1", "0,5", "uno"), ("2", "0,25", "dos")):
        hasta = [r for r in etapas if int(r["etapa"]) <= int(etapa)]
        assert len(hasta) == int(inter[delta]["traslados"])
        assert float(planes[f"Reinstalar y etapa {nombre}"]["cobertura %"]) == pytest.approx(float(inter[delta]["f %"]))
        if any(r["etapa"] == etapa for r in hasta):     # una etapa vacía no tiene fila que la cierre
            assert float(hasta[-1]["cobertura al cerrar la etapa %"]) == pytest.approx(float(inter[delta]["f %"]))
        assert all(r["cobertura al cerrar la etapa %"] == "" for r in hasta[:-1] if r["etapa"] == etapa)
        assert all(float(r["aporte del paso del voraz (puntos)"]) >= float(delta.replace(",", ".")) for r in hasta
                   if r["etapa"] == etapa)


@hay_out
def test_copia_las_tablas_y_las_figuras(tmp_path):
    s.main(tmp_path, OUT)
    for sub, patron in (("tablas", "*.tex"), ("figuras", "*.png")):
        origen = sorted((OUT / sub).glob(patron))
        assert origen, f"out/{sub} vacío"
        for f in origen:
            assert (tmp_path / sub / f.name).read_bytes() == f.read_bytes(), f.name


def test_falla_si_falta_un_csv_y_no_escribe_nada(tmp_path):
    origen = tmp_path / "out"
    (origen / "tablas").mkdir(parents=True)
    destino = tmp_path / "informe"
    destino.mkdir()
    with pytest.raises(FileNotFoundError, match=r"\.csv"):
        s.main(destino, origen)
    assert not (destino / "cifras.tex").exists()
