"""Mapa interactivo de cruces, cámaras y traslados (folium): lo usan out/mapa.html (run.py) y la app.
Sin matplotlib ni contextily, para que la app no los cargue."""
import folium

CENTRO = [-33.45, -70.65]   # comuna de Santiago


def mapa_folium(capas, flechas=()):
    """capas: [(nombre, puntos, color)], con puntos [(lat, lon, texto al pasar el mouse o None)];
    flechas: [(lat0, lon0, lat1, lon1)], una por traslado."""
    m = folium.Map(location=CENTRO, zoom_start=14, tiles="OpenStreetMap")
    for nombre, puntos, color in capas:
        grupo = folium.FeatureGroup(name=nombre)
        for lat, lon, texto in puntos:
            folium.CircleMarker([lat, lon], radius=4, color=color, fill=True, fill_opacity=0.8,
                                tooltip=texto).add_to(grupo)
        grupo.add_to(m)
    if len(flechas):
        grupo = folium.FeatureGroup(name="Traslados")
        for lat0, lon0, lat1, lon1 in flechas:
            folium.PolyLine([[lat0, lon0], [lat1, lon1]], color="red", weight=2).add_to(grupo)
        grupo.add_to(m)
    folium.LayerControl().add_to(m)
    return m
