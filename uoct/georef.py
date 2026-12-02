"""Georreferencia de las cámaras por los nombres de las calles de su cruce (KS, K5):
el inventario trae «Calle A - Calle B»; se busca el nodo donde llegan las dos."""
import math
import re
import unicodedata

ALIAS = {"alameda": "libertador bernardo o higgins",
         "m rodriguez": "manuel rodriguez",                      # «M.Rodriguez - Toesca» en el inventario
         # En OSM el puente que une Cardenal Caro con Loreto se llama «Puente Ronald Wood Gwiazdon».
         "puente loreto": "puente ronald wood gwiazdon"}
VACIAS = {"avenida", "av", "calle", "pasaje", "de", "del", "la", "las", "los", "el"}


def normalizar(texto):
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    t = " ".join(x for x in re.sub(r"[^a-z0-9 ]", " ", t).split() if x not in VACIAS)
    return ALIAS.get(t, t)


def calles(nombre):
    """«Calle A - Calle B» → (calle a, calle b) normalizadas; None si no son dos calles."""
    partes = [normalizar(p) for p in re.split(r"\s*-\s*|\s*/\s*|\s+con\s+", str(nombre)) if p.strip()]
    return tuple(partes) if len(partes) == 2 and all(partes) else None


def _calza(calle, nombre_osm):
    return set(calle.split()) <= set(normalizar(nombre_osm).split())


def nombres_por_nodo(G):
    """Nombres de OSM de las calles que llegan a cada nodo."""
    out = {}
    for u, v, d in G.edges(data=True):
        noms = d.get("name")
        for n in noms if isinstance(noms, list) else [noms]:
            if n:
                out.setdefault(u, set()).add(n)
                out.setdefault(v, set()).add(n)
    return out


def _metros(G, a, b):
    return math.hypot(G.nodes[a]["x"] - G.nodes[b]["x"], G.nodes[a]["y"] - G.nodes[b]["y"])


def corregir(G, F, cams, radio_m=400, a_F_m=50):
    """Lleva cada cámara al nodo donde se cruzan las dos calles de su nombre, el más cercano a su
    coordenada y a ≤ radio_m de ella. Si ese nodo no está en F, el nodo de F más cercano a él, si está
    a ≤ a_F_m; si tampoco, prueba el siguiente nodo con las dos calles. Devuelve `cams` con `nodo_gps` (el nodo por la coordenada), `nodo` (el corregido
    o el mismo), `estado` («coincide», «corregida» o «sin calce») y `metros_correccion`."""
    nombres, Fs = nombres_por_nodo(G), set(F)
    xs = cams.geometry.x if "geometry" in cams else cams["x"]
    ys = cams.geometry.y if "geometry" in cams else cams["y"]
    out = cams.copy()
    out["nodo_gps"] = cams["nodo"]
    nuevos, estados, metros = [], [], []
    for nom, nodo, x, y in zip(cams["nombre"], cams["nodo"], xs, ys):
        par = calles(nom)
        cand = [] if par is None else sorted(
            (math.hypot(G.nodes[n]["x"] - x, G.nodes[n]["y"] - y), n) for n, ns in nombres.items()
            if any(_calza(par[0], m) for m in ns) and any(_calza(par[1], m) for m in ns))
        nuevo = None
        for d, n in cand:   # un cruce de avenidas de doble calzada tiene varios nodos: el primero que llegue a F
            if d > radio_m or nuevo is not None:
                break
            if n in Fs:
                nuevo = n
            else:  # el cruce de las calles no está en F: el nodo de F más cercano a él, si está a ≤ a_F_m
                dF, j = min((_metros(G, j, n), j) for j in Fs)
                nuevo = j if dF <= a_F_m else None
        if nuevo is None:
            nuevos.append(nodo)
            estados.append("sin calce")
            metros.append(0.0)
        else:
            nuevos.append(nuevo)
            estados.append("coincide" if nuevo == nodo else "corregida")
            metros.append(_metros(G, nuevo, nodo))
    out["nodo"], out["estado"], out["metros_correccion"] = nuevos, estados, metros
    return out
