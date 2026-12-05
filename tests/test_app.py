import re
import socket
from pathlib import Path

import pytest
import streamlit as st
from streamlit.proto.Dataframe_pb2 import Dataframe
from streamlit.testing.v1 import AppTest

from uoct import caso as cs
from uoct.mapa import mapa_plan

APP = str(Path(__file__).resolve().parent.parent / "app.py")
LOCALES = ("127.0.0.1", "::1", "localhost")
ESPERA = 300   # segundos: la primera corrida carga la red vial
NB = "\u00a0"   # la app separa cifra y unidad con un espacio no separable
# Caso base de run.py (out/tablas/escenario_43.csv, fila «56 cámaras»): R = 300 m aguas arriba, sin cobertura externa.
CASO_BASE = {"Cobertura hoy": f"46,0{NB}%", "Cobertura óptima": f"71,1{NB}%", "Traslados": "51"}
FRASE_BASE = f"Moviendo **51** de las 56 cámaras, la cobertura sube de **46,0{NB}%** a **71,1{NB}%**."
CHECK = ":material/check:"
DESTACADO = re.compile(r"opacity\W+0\.14\b")   # con un traslado destacado, los demás quedan al 14 %


@pytest.fixture
def sin_red(monkeypatch):
    """Falla si algo intenta salir a internet: la app tiene que arrancar con los datos del repo."""
    conectar, resolver_dns = socket.socket.connect, socket.getaddrinfo

    def connect(self, direccion):
        if isinstance(direccion, tuple) and direccion[0] not in LOCALES:
            raise OSError(f"conexión a {direccion} durante la prueba")
        return conectar(self, direccion)

    def getaddrinfo(host, *args, **kw):
        if host not in LOCALES and host is not None:
            raise OSError(f"DNS de {host} durante la prueba")
        return resolver_dns(host, *args, **kw)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


def cifras(at):
    return {m.label: m.value for m in at.metric}


def activos(at):
    """Los botones de escenario que llevan el check."""
    return [i for i in range(4) if CHECK in at.button(key=f"esc-{i}").label]


def mapa(at):
    """El HTML y el JS del mapa, tal como los recibe el componente de streamlit-folium."""
    def recorrer(nodo):
        for hijo in getattr(nodo, "children", {}).values():
            yield hijo
            yield from recorrer(hijo)
    return next(str(e.proto) for e in recorrer(at._tree) if type(e).__name__ == "UnknownElement"
                and "leaflet" in str(e.proto))


def test_la_app_arranca_sin_red_y_resuelve_el_caso_base(sin_red):
    at = AppTest.from_file(APP, default_timeout=ESPERA).run()
    assert not at.exception
    valores = cifras(at)
    assert {k: valores.get(k) for k in CASO_BASE} == CASO_BASE
    assert FRASE_BASE in [m.value for m in at.markdown]
    assert f":blue-badge[:material/arrow_upward: +25,1{NB}puntos]" in [m.value for m in at.markdown]
    tabla = at.dataframe[0].value
    assert len(at.dataframe) == 1 and len(tabla) == 51
    assert list(tabla.columns) == ["N.º", "Desde", "Hasta", "Metros"]
    assert tabla["Metros"].dtype.kind == "i" and tabla["Metros"].is_monotonic_decreasing   # numérica: ordena bien
    assert activos(at) == [0]   # el caso base es el escenario activo


@pytest.mark.parametrize("boton, comprobar", [
    ("esc-0", lambda at, v: {k: v.get(k) for k in CASO_BASE} == CASO_BASE),
    ("esc-1", lambda at, v: int(v["Traslados"]) <= 10 and "Cobertura del plan" in v
     and at.select_slider(key="alfa").disabled),
    ("esc-2", lambda at, v: at.radio(key="camaras").value.startswith("43") and int(v["Traslados"]) <= 43),
    ("esc-3", lambda at, v: "Cobertura hoy (con municipales)" in v
     and at.selectbox(key="escenario").value == "vías estratégicas"),
], ids=["caso base", "B = 10", "43 en línea", "municipales"])
def test_cada_boton_de_escenario_corre_y_queda_activo(boton, comprobar):
    at = AppTest.from_file(APP, default_timeout=ESPERA).run()
    at.button(key="esc-1" if boton == "esc-0" else "esc-0").click().run()   # el caso base, desde otro escenario
    at.button(key=boton).click().run()
    assert not at.exception
    assert comprobar(at, cifras(at))
    assert activos(at) == [int(boton[-1])]


def test_con_un_limite_de_traslados_el_plan_lo_respeta():
    at = AppTest.from_file(APP, default_timeout=ESPERA).run()
    at.select_slider(key="B").set_value(10).run()
    assert not at.exception
    valores = cifras(at)
    assert int(valores["Traslados"]) <= 10
    assert "Cobertura del plan" in valores
    assert at.select_slider(key="alfa").disabled
    assert activos(at) == [1]   # B = 10 a mano es el escenario del botón
    at.select_slider(key="R").set_value(200).run()
    assert not at.exception
    assert activos(at) == []   # y con otro radio, uno propio
    assert ":gray-badge[Escenario propio]" in [m.value for m in at.markdown]


def test_un_parametro_que_no_se_usa_no_cambia_el_escenario_activo():
    """φ no cuenta sin cámaras municipales, ni α con un límite de traslados."""
    at = AppTest.from_file(APP, default_timeout=ESPERA).run()
    at.button(key="esc-3").click().run()
    at.select_slider(key="phi").set_value(0.75).run()
    assert activos(at) == []   # con municipales, φ = 0,75 ya no es el botón
    at.selectbox(key="escenario").set_value("ninguno").run()
    assert not at.exception
    assert activos(at) == [0] and {k: cifras(at).get(k) for k in CASO_BASE} == CASO_BASE
    at.select_slider(key="alfa").set_value(0.95).run()
    assert activos(at) == []   # sin límite de traslados, α = 0,95 sí cuenta
    at.select_slider(key="B").set_value(10).run()
    assert activos(at) == [1]   # con B = 10, α ya no se usa


def test_un_clic_en_una_celda_destaca_su_traslado_en_el_mapa():
    at = AppTest.from_file(APP, default_timeout=ESPERA).run()
    tabla = at.dataframe[0]
    assert list(tabla.proto.selection_mode) == [Dataframe.SelectionMode.SINGLE_CELL]
    assert not DESTACADO.search(mapa(at))
    clave = re.search(r"(tabla-[0-9a-f]{8})$", tabla.proto.id).group(1)
    at.session_state[clave] = {"selection": {"rows": [], "columns": [], "cells": [(2, "Desde")]}}
    at.run()
    assert not at.exception
    assert DESTACADO.search(mapa(at))


def test_si_el_plan_baja_la_cobertura_la_mejora_lleva_su_signo(monkeypatch):
    """Sin arranque en caliente, un tope bajo podría dar un plan peor que hoy: la insignia no escribe «+-1,0»."""
    original = cs.resolver

    def peor(*args, **kw):
        r = original(*args, **kw)
        r["cobertura_plan"] = r["cobertura_hoy"] - 1
        return r

    monkeypatch.setattr(cs, "resolver", peor)
    st.cache_data.clear()
    try:
        at = AppTest.from_file(APP, default_timeout=ESPERA).run()
        assert not at.exception
        assert [m.value for m in at.markdown if "puntos" in m.value] == \
            [f":blue-badge[:material/arrow_downward: -1,0{NB}puntos]"]
    finally:
        st.cache_data.clear()


@pytest.mark.parametrize("vista", ["Hoy", "Plan", "Traslados"])
def test_cada_vista_del_mapa_corre(vista):
    at = AppTest.from_file(APP, default_timeout=ESPERA).run()
    at.button_group(key="vista").set_value(vista).run()
    assert not at.exception


PUNTOS = [("Cruce semaforizado", -33.44, -70.66, "A / B"), ("Cámara que se mueve", -33.45, -70.65, "C / D"),
          ("Ubicación nueva", -33.46, -70.64, "E / F")]
TRASLADOS = [(1, -33.45, -70.65, -33.46, -70.64, 1500.0, "C / D", "E / F")]


def test_el_mapa_sigue_al_tema_y_no_hace_zoom_con_la_rueda():
    claro = mapa_plan(PUNTOS, TRASLADOS, "light").get_root().render()
    oscuro = mapa_plan(PUNTOS, TRASLADOS, "dark").get_root().render()
    assert "grayscale(1) contrast(.5)" in claro and "invert(1)" not in claro
    assert "invert(1)" in oscuro and "#4B9BF2" in oscuro
    assert '"scrollWheelZoom": false' in claro and '"zoomSnap": 0.25' in claro
    assert "Traslado 1 · 1500&nbsp;m por la red" in claro   # como en la tabla: sin punto de miles


def test_la_vista_hoy_no_dibuja_traslados_ni_ubicaciones_nuevas():
    hoy = mapa_plan(PUNTOS, TRASLADOS, "light", "Hoy").get_root().render()
    assert "Traslado 1" not in hoy and "Ubicación nueva" not in hoy and "Cámara que se mueve" in hoy
