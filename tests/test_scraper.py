from datetime import datetime

import pandas as pd
import pytest
import requests

from comparar import comparar
from scraper import ScraperItinerario, SitioCambioError, normalizar_fecha, parsear_tabla
from servidor_demo import servir


def test_normalizar_fechas_del_portal():
    assert normalizar_fecha("30-dic-2026 14:00") == datetime(2026, 12, 30, 14, 0)
    assert normalizar_fecha("05/01/2027 18:30") == datetime(2027, 1, 5, 18, 30)
    assert normalizar_fecha("  08-Ene-2027   06:30 ") == datetime(2027, 1, 8, 6, 30)
    assert normalizar_fecha("Por confirmar") is None
    with pytest.raises(ValueError):
        normalizar_fecha("2027-01-05")


HTML_BASE = """<table id="itinerario"><thead><tr>{th}</tr></thead>
<tbody><tr>{td}</tr></tbody></table><a rel="next" href="pagina-2.html">Siguiente</a>"""
TH = "".join(f"<th>{c}</th>" for c in ["Buque", "Viaje", "Servicio", "Puerto de origen",
                                         "ETA Callao", "ETB", "Cut-off documental", "Estado"])
TD = "".join(f"<td>{c}</td>" for c in ["MV Prueba", "01N", "Pacífico Sur", "Arica",
                                         "02-ene-2027 10:00", "02-ene-2027 16:00",
                                         "30/12/2026 18:00", "Confirmado"])


def test_parsear_tabla_y_enlace_siguiente():
    filas, siguiente = parsear_tabla(HTML_BASE.format(th=TH, td=TD))
    assert siguiente == "pagina-2.html"
    assert filas[0]["buque"] == "MV Prueba"
    assert filas[0]["eta"] == datetime(2027, 1, 2, 10, 0)


def test_avisa_si_el_sitio_cambia_de_columnas():
    th_cambiado = TH.replace("ETA Callao", "Llegada estimada")
    with pytest.raises(SitioCambioError):
        parsear_tabla(HTML_BASE.format(th=th_cambiado, td=TD))


def test_recorre_paginas_reintenta_y_respeta_robots(tmp_path):
    carpeta = tmp_path / "sitio"
    (carpeta / "itinerarios").mkdir(parents=True)
    (carpeta / "robots.txt").write_text("User-agent: *\nDisallow: /itinerarios/pagina-3.html\n")
    pagina1 = HTML_BASE.format(th=TH, td=TD)
    pagina2 = pagina1.replace("01N", "02N").replace("pagina-2", "pagina-3")
    (carpeta / "itinerarios" / "pagina-1.html").write_text(pagina1, encoding="utf-8")
    (carpeta / "itinerarios" / "pagina-2.html").write_text(pagina2, encoding="utf-8")
    with servir(carpeta, fallas={"/itinerarios/pagina-2.html": 2}) as url:
        scraper = ScraperItinerario(url, pausa=0, espera_inicial=0.01)
        filas = scraper.recorrer()
    # Página 3 está prohibida en robots.txt; página 2 falló 2 veces y luego respondió.
    assert [f["viaje"] for f in filas] == ["01N", "02N"]
    assert scraper.peticiones == 1 + 1 + 3  # robots + página 1 + 3 intentos de página 2


def test_no_reintenta_un_404(tmp_path):
    (tmp_path / "robots.txt").write_text("")
    with servir(tmp_path, fallas={}) as url:
        scraper = ScraperItinerario(url, pausa=0, espera_inicial=0.01)
        with pytest.raises(requests.HTTPError):
            scraper.recorrer("no-existe.html")
        assert scraper.peticiones == 2  # robots + un solo intento


def _foto(filas):
    return pd.DataFrame(filas, columns=["buque", "viaje", "servicio", "eta", "cutoff"])


def test_comparar_clasifica_cambios():
    t = pd.Timestamp
    ayer = _foto([
        ["A", "1", "S", t("2027-01-05 10:00"), t("2027-01-03 18:00")],
        ["B", "2", "S", t("2027-01-06 10:00"), t("2027-01-04 18:00")],
        ["C", "3", "S", t("2027-01-07 10:00"), t("2027-01-05 18:00")],
        ["D", "4", "S", pd.NaT, t("2027-01-06 18:00")],
    ])
    hoy = _foto([
        ["A", "1", "S", t("2027-01-06 12:00"), t("2027-01-03 18:00")],  # +26 h
        ["B", "2", "S", t("2027-01-06 04:00"), t("2027-01-03 18:00")],  # -6 h, cut-off -24 h
        ["D", "4", "S", t("2027-01-08 10:00"), t("2027-01-06 18:00")],  # ETA confirmada
        ["E", "5", "S", t("2027-01-09 10:00"), t("2027-01-07 18:00")],  # nuevo
    ])
    cambios = comparar(ayer, hoy)
    por_tipo = dict(zip(cambios["buque"] + ":" + cambios["cambio"], cambios["prioridad"]))
    assert por_tipo == {
        "A:Atraso": "Alta", "B:Cut-off adelantado": "Alta", "C:Omitido": "Alta",
        "B:Adelanto": "Media", "D:ETA confirmada": "Baja", "E:Nuevo": "Baja",
    }
    assert cambios.loc[cambios["cambio"] == "Atraso", "diferencia_h"].item() == 26.0
    assert list(cambios["prioridad"]) == sorted(cambios["prioridad"],
                                                key={"Alta": 0, "Media": 1, "Baja": 2}.get)


def test_comparar_rechaza_llaves_repetidas():
    t = pd.Timestamp("2027-01-05 10:00")
    doble = _foto([["A", "1", "S", t, t], ["A", "1", "S", t, t]])
    with pytest.raises(ValueError):
        comparar(doble, doble)


def test_si_robots_no_responde_no_visita_nada(tmp_path):
    (tmp_path / "robots.txt").write_text("")
    (tmp_path / "pagina-1.html").write_text(HTML_BASE.format(th=TH, td=TD), encoding="utf-8")
    with servir(tmp_path, fallas={"/robots.txt": 3}) as url:
        scraper = ScraperItinerario(url, pausa=0, espera_inicial=0.01)
        assert scraper.recorrer("pagina-1.html") == []
        assert scraper.peticiones == 3  # solo los 3 intentos de robots.txt
