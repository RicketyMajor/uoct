# -*- coding: utf-8 -*-
"""
PASO 0 — Preparar el set de cámaras del sector piloto (comuna de Santiago).

Lee el inventario crudo de la UOCT, aplica la limpieza documentada en la propuesta
y deja un CSV listo para el paso 1 (construcción del grafo).

Salida: datos/camaras_santiago.csv
"""
import re
import pandas as pd
import numpy as np
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ORIGEN = BASE.parent / "data" / "Inventario_CCTV_RM_Actualizado_31-08-2026.xlsx"
SALIDA = BASE / "datos" / "camaras_santiago.csv"

df = pd.read_excel(ORIGEN, sheet_name="RM", header=1)
df["fila_original"] = df.index + 3

def a_float(v):
    try:
        return float(v)
    except Exception:
        return np.nan

def decimales(v):
    s = str(v).strip()
    return len(s.split(".")[1]) if "." in s and s.replace("-", "").replace(".", "").isdigit() else 0

df["lat"] = df["LATITUD"].apply(a_float)
df["lon"] = df["LONGITUD"].apply(a_float)

# --- limpieza general (igual que en la propuesta) ---
total = len(df)
con_coords = df.dropna(subset=["lat", "lon"]).copy()
en_rango = con_coords[(con_coords["lat"].between(-34.8, -32)) &
                      (con_coords["lon"].between(-71.5, -69.8))].copy()
fuera_rango = len(con_coords) - len(en_rango)
en_rango = en_rango.drop_duplicates(subset=["NOMBRE / UBICACIÓN", "lat", "lon"], keep="first")

# --- sector piloto ---
st = en_rango[en_rango["COMUNA"].astype(str).str.strip().str.upper() == "SANTIAGO"].copy()

# --- precisión posicional implícita en los decimales ---
st["dec_lat"] = st["LATITUD"].apply(decimales)
st["dec_lon"] = st["LONGITUD"].apply(decimales)
M_POR_GRADO_LAT = 111_133.0
M_POR_GRADO_LON = 92_887.0          # en la latitud de Santiago
st["incert_lat_m"] = 10.0 ** (-st["dec_lat"]) * M_POR_GRADO_LAT
st["incert_lon_m"] = 10.0 ** (-st["dec_lon"]) * M_POR_GRADO_LON
st["incert_m"] = st[["incert_lat_m", "incert_lon_m"]].max(axis=1).round(0)

st["en_linea"] = ~st["ESTADO"].astype(str).str.strip().str.lower().str.startswith("fuera")

# Se marca, no se elimina: la decisión queda visible y documentada.
UMBRAL_INCERT = 500.0
st["revisar_precision"] = st["incert_m"] > UMBRAL_INCERT

st = st.sort_values("NOMBRE / UBICACIÓN").reset_index(drop=True)
st.insert(0, "id", ["C%03d" % (i + 1) for i in range(len(st))])

cols = ["id", "NOMBRE / UBICACIÓN", "ESTADO", "en_linea", "lat", "lon",
        "dec_lat", "dec_lon", "incert_m", "revisar_precision", "fila_original"]
out = st[cols].rename(columns={"NOMBRE / UBICACIÓN": "nombre", "ESTADO": "estado"})
SALIDA.parent.mkdir(parents=True, exist_ok=True)
out.to_csv(SALIDA, index=False, encoding="utf-8-sig")

print("=" * 64)
print("PASO 0 — Preparación de cámaras del sector piloto")
print("=" * 64)
print(f"Registros en el inventario original      : {total}")
print(f"Con coordenadas numéricas                : {len(con_coords)}")
print(f"Descartados por coordenada fuera de rango: {fuera_rango}")
print(f"Cámaras en la comuna de Santiago         : {len(st)}")
print(f"  en línea                               : {int(st['en_linea'].sum())}")
print(f"  fuera de línea                         : {int((~st['en_linea']).sum())}")
print()
print("Precisión posicional (incertidumbre implícita en los decimales):")
for lim, etq in [(15, "<= 15 m  (4+ decimales)"), (150, "16-150 m (3 decimales)"), (10_000, "> 150 m  (2 decimales)")]:
    n = int(((st["incert_m"] <= lim) & (st["incert_m"] > (0 if lim == 15 else (15 if lim == 150 else 150)))).sum())
    print(f"  {etq:26}: {n}")
print()
if st["revisar_precision"].any():
    print(f"Cámaras marcadas para revisar (incertidumbre > {UMBRAL_INCERT:.0f} m):")
    for _, r in out[out["revisar_precision"]].iterrows():
        print(f"  {r['id']}  {str(r['nombre'])[:40]:42} ~{r['incert_m']:.0f} m")
print()
print(f"Archivo generado: {SALIDA}")
