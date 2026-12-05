"""Mapas interactivos de cruces, cámaras y traslados (folium). Sin matplotlib ni contextily, para que la app
no los cargue.
- mapa_folium: el de out/mapa.html (run.py), con capas de color libre y su LayerControl.
- mapa_plan y leyenda: el de la app, con la paleta de las láminas (clara u oscura, según el tema), un fondo
  apagado, una flecha por traslado y una vista a la vez (Traslados, Hoy o Plan)."""
import html
import math

import folium
from branca.element import Element

CENTRO = [-33.45, -70.65]   # comuna de Santiago

# Paleta de las láminas. En el mapa hay un solo color fuerte, el de la respuesta (la ubicación nueva y su
# traslado); lo demás se distingue por forma y relleno. «anillo» es el fondo de la página: separa los discos
# de las líneas.
COLORES = {
    "light": {"nueva": "#257DE0", "tinta": "#191919", "anillo": "#FFFFFF", "cruce": "#8A8A8A",
              "municipal": "#F2A600", "municipal_borde": "#8A5D00",
              "fondo": "#FAFAF8", "superficie": "#FFFFFF", "borde": "#D0D0D0", "tinta_2": "#666666"},
    "dark": {"nueva": "#4B9BF2", "tinta": "#EFEFEF", "anillo": "#191919", "cruce": "#7A7A7A",
             "municipal": "#D28E05", "municipal_borde": "#191919",
             "fondo": "#262626", "superficie": "#1E1E1E", "borde": "#444444", "tinta_2": "#9C9C9C"},
}
# Fondo apagado: OpenStreetMap con un filtro CSS sobre las teselas, gris en claro e invertido en oscuro
# (CARTO Positron y Dark Matter responden «API KEY REQUIRED»).
OSM = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
FILTRO = {"light": "grayscale(1) contrast(.5) brightness(1.24)",
          "dark": "grayscale(1) invert(1) contrast(.5) brightness(.62)"}

# Capas de uoct.caso.resolver → clave corta; rótulos en el orden de la leyenda.
CLAVE = {"Cruce semaforizado": "cruce", "Cruce ya visto por cámaras municipales": "municipal",
         "Cámara que se queda": "queda", "Cámara que se mueve": "mueve", "Ubicación nueva": "nueva"}
ROTULO = {"nueva": "Ubicación nueva", "lineas": "Traslado, en el sentido de la flecha",
          "queda": "Cámara que se queda", "mueve": "Cámara que se mueve (sale de aquí)",
          "municipal": "Cruce ya visto por cámaras municipales", "cruce": "Cruce semaforizado"}
VISTAS = {"Traslados": ("cruce", "municipal", "lineas", "mueve", "queda", "nueva"),
          "Hoy": ("cruce", "municipal", "mueve", "queda"),
          "Plan": ("cruce", "municipal", "queda", "nueva")}
SIN_PUNTA_M = 150   # un traslado más corto (en línea recta) no lleva punta: taparía sus dos puntos
MUNICIPAL_OPACIDAD = .7   # el relleno ámbar municipal deja ver lo que tiene debajo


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


def _estilo(tema):
    """CSS dentro del iframe del mapa: teselas apagadas y tooltips y controles con los colores del tema.
    El prefijo html (y .leaflet-container donde leaflet.css lo usa) gana a leaflet.css sin !important."""
    c = COLORES[tema]
    return ("<style>"
            f"html .leaflet-tile-pane{{filter:{FILTRO[tema]}}}"
            f"html .leaflet-container{{background:{c['fondo']};"
            "font-family:'Source Sans 3','Source Sans Pro',system-ui,sans-serif}"
            f"html .leaflet-tooltip{{font-family:inherit;font-size:13px;line-height:1.4;color:{c['tinta']};"
            f"background:{c['superficie']};border:1px solid {c['borde']};border-radius:6px;"
            "box-shadow:0 4px 14px rgba(0,0,0,.16);padding:6px 8px;width:max-content;max-width:22rem;"
            "white-space:normal}"
            "html .leaflet-tooltip b{font-size:15px}"
            "html .leaflet-tooltip:before{display:none}"
            f"html .leaflet-bar a,html .leaflet-bar a:hover{{background:{c['superficie']};color:{c['tinta']};"
            f"border-color:{c['borde']}}}"
            f"html .leaflet-bar{{border:1px solid {c['borde']};box-shadow:none}}"
            f"html .leaflet-container .leaflet-control-attribution{{background:{c['superficie']}cc;"
            f"color:{c['tinta_2']};font-size:11px}}"
            f"html .leaflet-container .leaflet-control-attribution a{{color:{c['tinta_2']}}}"
            "</style>")


def _translucido(color, alfa):
    """#RRGGBB → rgba(r, g, b, alfa), para la marca de la leyenda."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alfa})"


def _rumbo(lat0, lon0, lat1, lon1):
    """Ángulo del tramo en pantalla (grados, horario desde el este), medido en Mercator."""
    def y(lat):
        return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
    return math.degrees(math.atan2(-(y(lat1) - y(lat0)), math.radians(lon1 - lon0)))


def _metros_recta(lat0, lon0, lat1, lon1):
    """Distancia en línea recta (aproximación equirrectangular, de sobra para una comuna)."""
    dy = math.radians(lat1 - lat0)
    dx = math.radians(lon1 - lon0) * math.cos(math.radians((lat0 + lat1) / 2))
    return 6_371_000 * math.hypot(dx, dy)


def _punta(lat0, lon0, lat1, lon1, c):
    """Punta de flecha a 55 % del tramo, rotada según su rumbo en pantalla."""
    svg = (f'<svg viewBox="-6 -6 12 12" width="12" height="12" style="display:block;'
           f'transform:rotate({_rumbo(lat0, lon0, lat1, lon1):.1f}deg)"><path d="M-4 -4.5 L5 0 L-4 4.5 Z" '
           f'fill="{c["nueva"]}" stroke="{c["anillo"]}" stroke-width=".8"/></svg>')
    return folium.Marker([lat0 + .55 * (lat1 - lat0), lon0 + .55 * (lon1 - lon0)], interactive=False,
                         keyboard=False, icon=folium.DivIcon(html=svg, icon_size=(12, 12), icon_anchor=(6, 6),
                                                             class_name="flecha"))


def mapa_plan(puntos, traslados, tema="light", vista="Traslados", destacado=None):
    """El mapa de la app.
    puntos: [(capa, lat, lon, calles)], con las capas de uoct.caso.resolver;
    traslados: [(n, lat0, lon0, lat1, lon1, metros, desde, hasta)], con n el N.º de la tabla;
    tema: "light" o "dark"; vista: una de VISTAS; destacado: el n del traslado que se destaca, o None."""
    c, ver = COLORES[tema], VISTAS[vista]
    lats, lons = [p[1] for p in puntos], [p[2] for p in puntos]
    s, n, w, e = min(lats), max(lats), min(lons), max(lons)
    m = folium.Map(location=[(s + n) / 2, (w + e) / 2], zoom_start=14, tiles=None,
                   max_bounds=True, min_lat=s - .01, max_lat=n + .01, min_lon=w - .01, max_lon=e + .01,
                   scroll_wheel_zoom=False, zoom_snap=0.25, zoom_delta=0.5)
    # con tiles=None, el min_zoom de folium.Map no llega a Leaflet: va en la capa de teselas, que lo impone al mapa
    folium.TileLayer(OSM, attr="© OpenStreetMap", control=False, min_zoom=13).add_to(m)
    m.get_root().header.add_child(Element(_estilo(tema)))
    m.fit_bounds([[s, w], [n, e]], padding=(14, 14))

    estilos = {"cruce": dict(radius=2.5, stroke=False, fill_color=c["cruce"]),
               "municipal": dict(radius=3, color=c["municipal_borde"], weight=1, fill_color=c["municipal"],
                                 fill_opacity=MUNICIPAL_OPACIDAD),
               "mueve": dict(radius=4.5, color=c["tinta"], weight=2, fill_color=c["anillo"]),
               "queda": dict(radius=6, color=c["anillo"], weight=1.5, fill_color=c["tinta"]),
               "nueva": dict(radius=6, color=c["anillo"], weight=1.5, fill_color=c["nueva"])}

    def capa(k):
        if k not in ver:
            return
        for nombre, lat, lon, calles in puntos:
            if CLAVE[nombre] == k:
                folium.CircleMarker([lat, lon], fill=True, **{"fill_opacity": 1, **estilos[k]},
                                    tooltip=f"<b>{ROTULO[k]}</b><br>{html.escape(calles)}").add_to(m)

    def linea(t, foco):
        num, lat0, lon0, lat1, lon1, metros, desde, hasta = t
        tramo = [[lat0, lon0], [lat1, lon1]]
        opacidad = 1 if foco else .6 if destacado is None else .14
        folium.PolyLine(tramo, color=c["nueva"], weight=4.5 if foco else 2, opacity=opacidad,
                        line_cap="round").add_to(m)
        texto = (f"<b>Traslado {num} · {metros:.0f}&nbsp;m por la red</b><br>"
                 f"{html.escape(desde)}<br>→ {html.escape(hasta)}")
        # zona sensible ancha y transparente: una línea de 2 px no se alcanza con el mouse
        folium.PolyLine(tramo, weight=14, opacity=0, tooltip=folium.Tooltip(texto, sticky=True)).add_to(m)

    lineas = "lineas" in ver
    foco = [t for t in traslados if t[0] == destacado] if lineas else []
    # orden de dibujo: cruces, municipales, traslados, se mueven, se quedan, nuevas y, arriba, el destacado
    capa("cruce")
    capa("municipal")
    if lineas:
        for t in traslados:
            if t[0] != destacado:
                linea(t, False)
    for k in ("mueve", "queda", "nueva"):
        capa(k)
    for t in foco:
        linea(t, True)
    # puntas: todas (salvo las de los traslados cortos) o, con uno destacado, solo la suya
    for num, lat0, lon0, lat1, lon1, *_ in (foco if destacado is not None else traslados) if lineas else []:
        if num == destacado or _metros_recta(lat0, lon0, lat1, lon1) >= SIN_PUNTA_M:
            _punta(lat0, lon0, lat1, lon1, c).add_to(m)
    return m


def leyenda(tema, presentes, vista):
    """La leyenda fija sobre el mapa, en HTML para st.html: una marca por capa con los colores del tema. Solo
    van las capas presentes; las que la vista no muestra quedan al 35 %. El texto hereda el color del tema.
    Las marcas son <span> con estilo en línea y no SVG: st.html limpia el HTML con el perfil «html» de
    DOMPurify, que quita los <svg>."""
    c = COLORES[tema]
    caja = 'aria-hidden="true" style="position:relative;display:inline-flex;align-items:center;justify-content:center;'

    def disco(r, relleno, borde="transparent", ancho=0):
        # como un <circle r> con trazo centrado en el borde: diámetro 2r + ancho
        d = 2 * r + ancho
        return (f'<span {caja}width:16px;height:16px"><span style="display:block;box-sizing:border-box;'
                f'width:{d}px;height:{d}px;border-radius:50%;background:{relleno};'
                f'border:{ancho}px solid {borde}"></span></span>')

    dibujo = {"nueva": disco(6, c["nueva"], c["anillo"], 1.5),
              "lineas": (f'<span {caja}width:30px;height:12px">'
                         f'<span style="position:absolute;left:1px;right:1px;top:5px;height:2px;'
                         f'background:{c["nueva"]};opacity:.75"></span>'
                         f'<span style="position:absolute;left:11px;top:1.5px;width:0;height:0;'
                         f'border-top:4.5px solid transparent;border-bottom:4.5px solid transparent;'
                         f'border-left:9px solid {c["nueva"]}"></span></span>'),
              "queda": disco(6, c["tinta"], c["anillo"], 1.5),
              "mueve": disco(5, c["anillo"], c["tinta"], 2),
              "municipal": disco(3, _translucido(c["municipal"], MUNICIPAL_OPACIDAD), c["municipal_borde"], 1),
              "cruce": disco(2.5, c["cruce"])}
    items = "".join(
        f'<li style="display:inline-flex;align-items:center;gap:.4rem;margin:0;padding:0;'
        f'opacity:{1 if k in VISTAS[vista] else .35}">{dibujo[k]}{ROTULO[k]}</li>'
        for k in ROTULO if k in presentes)
    return ('<ul aria-label="Leyenda del mapa" style="display:flex;flex-wrap:wrap;align-items:center;'
            'gap:.375rem 1.25rem;margin:0;padding:0;list-style:none;font-size:.875rem;line-height:1.5;'
            f'color:inherit">{items}</ul>')
