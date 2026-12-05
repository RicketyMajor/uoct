import socket
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
LOCALES = ("127.0.0.1", "::1", "localhost")
# Caso base de run.py (out/tablas/escenario_43.csv, fila «56 cámaras»): R = 300 m aguas arriba, sin cobertura externa.
CASO_BASE = {"Cobertura hoy": "46,0 %", "Cobertura óptima": "71,1 %", "Traslados": "51"}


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


def test_la_app_arranca_sin_red_y_resuelve_el_caso_base(sin_red):
    at = AppTest.from_file(APP, default_timeout=300).run()
    assert not at.exception
    valores = {m.label: m.value for m in at.metric}
    assert "Cobertura hoy" in valores and "Cobertura óptima" in valores
    assert {k: valores[k] for k in CASO_BASE} == CASO_BASE
    assert len(at.dataframe) == 1 and len(at.dataframe[0].value) == 51


def test_con_un_limite_de_traslados_el_plan_lo_respeta():
    at = AppTest.from_file(APP, default_timeout=300).run()
    at.select_slider(key="B").set_value(10).run()
    assert not at.exception
    valores = {m.label: m.value for m in at.metric}
    assert int(valores["Traslados"]) <= 10
    assert "Cobertura del plan" in valores
    assert at.select_slider(key="alfa").disabled
