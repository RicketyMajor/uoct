"""Descarga los siniestros de tránsito georreferenciados de CONASET a data/externos/.

    python preprocesamiento/descargar_siniestros.py

Capa «Siniestros individuales» (2020–2025) del portal de datos abiertos de CONASET
(https://mapas-conaset.opendata.arcgis.com/), servicio Base_SINIESTROS_2020_2025. Se piden los
siniestros de una envolvente de la comuna de Santiago, en WGS 84 y de 2.000 en 2.000; run.py los
recorta con el polígono de la comuna. El portal no declara licencia y advierte que la información es
«REFERENCIAL», por eso los datos no van al repositorio (data/externos/ está en .gitignore).

Escribe el GeoJSON y, al lado, un JSON con la fecha de consulta, el número de registros y el md5.
"""
import datetime
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

SERVICIO = ("https://services3.arcgis.com/vaJl1B5HEzZj7154/arcgis/rest/services/"
            "Base_SINIESTROS_2020_2025/FeatureServer/0/query")
ENVOLVENTE = "-70.72,-33.50,-70.60,-33.40"      # lon mín, lat mín, lon máx, lat máx: cubre la comuna
POR_PAGINA = 2000
DESTINO = Path(__file__).resolve().parents[1] / "data" / "externos"
ARCHIVO = "conaset_siniestros_2020_2025_bbox_santiago.geojson"
CONSULTA = "conaset_siniestros_consulta.json"


def pagina(desde):
    parametros = {"where": "1=1", "outFields": "*", "outSR": 4326, "f": "geojson", "orderByFields": "FID",
                  "resultOffset": desde, "resultRecordCount": POR_PAGINA, "geometry": ENVOLVENTE,
                  "geometryType": "esriGeometryEnvelope", "inSR": 4326, "spatialRel": "esriSpatialRelIntersects"}
    pedido = urllib.request.Request(SERVICIO + "?" + urllib.parse.urlencode(parametros),
                                    headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(pedido, timeout=180) as r:
        return json.load(r)


def descargar(destino=DESTINO):
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    siniestros = []
    while True:
        d = pagina(len(siniestros))
        nuevos = d.get("features", [])
        siniestros += nuevos
        if len(nuevos) < POR_PAGINA and not d.get("properties", {}).get("exceededTransferLimit"):
            break
        time.sleep(0.5)
    fids = [s["properties"]["FID"] for s in siniestros]
    assert len(fids) == len(set(fids)), "la paginación repitió registros"
    ruta = destino / ARCHIVO
    with open(ruta, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"type": "FeatureCollection", "features": siniestros}, f, ensure_ascii=False)
    consulta = {"fuente": "CONASET, «Siniestros individuales» 2020–2025 (portal de datos abiertos)",
                "servicio": SERVICIO, "envolvente": ENVOLVENTE, "fecha": datetime.date.today().isoformat(),
                "registros": len(siniestros), "md5": hashlib.md5(ruta.read_bytes()).hexdigest()}
    (destino / CONSULTA).write_text(json.dumps(consulta, ensure_ascii=False, indent=1), encoding="utf-8")
    return consulta


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    c = descargar()
    print(f"{c['registros']} siniestros en {DESTINO / ARCHIVO} (md5 {c['md5']}, consulta del {c['fecha']})")
