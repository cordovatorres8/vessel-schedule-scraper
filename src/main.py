"""Flujo completo: scrapear dos días del portal, comparar y reportar.

Uso:
    python src/generar_sitio.py   # crea el sitio de ejemplo (una vez)
    python src/main.py            # scrapea, compara y genera el reporte
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

import pandas as pd

from comparar import comparar
from reporte import (escribir_excel, escribir_resumen, grafico_arribos_por_dia,
                     grafico_cambio_eta)
from scraper import ScraperItinerario
from servidor_demo import servir

RAIZ = Path(__file__).resolve().parents[1]
FECHAS_FOTO = ["2026-12-29", "2026-12-30"]  # ayer y hoy en el ejemplo
COLUMNAS_FECHA = ["eta", "etb", "cutoff"]


def scrapear_foto(fecha: str, pausa: float) -> pd.DataFrame:
    """Levanta el portal de ese día, lo recorre y guarda la foto en CSV."""
    carpeta = RAIZ / "sitio_demo" / fecha
    if not carpeta.exists():
        raise SystemExit("Falta el sitio de ejemplo: corre primero python src/generar_sitio.py")
    with servir(carpeta) as url:
        scraper = ScraperItinerario(url, pausa=pausa)
        filas = scraper.recorrer()
    df = pd.DataFrame(filas)
    destino = RAIZ / "data" / "snapshots" / f"{fecha}.csv"
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino, index=False, date_format="%Y-%m-%d %H:%M")
    logging.info("Foto %s: %d viajes, %d peticiones -> %s", fecha, len(df),
                 scraper.peticiones, destino.relative_to(RAIZ))
    return df


def leer_foto(fecha: str) -> pd.DataFrame:
    ruta = RAIZ / "data" / "snapshots" / f"{fecha}.csv"
    return pd.read_csv(ruta, parse_dates=COLUMNAS_FECHA, dtype={"viaje": str})


def main() -> None:
    parser = argparse.ArgumentParser(description="Scraper de itinerarios de buques")
    parser.add_argument("--pausa", type=float, default=1.0,
                        help="segundos mínimos entre peticiones (robots.txt puede pedir más)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    inicio = time.monotonic()
    for fecha in FECHAS_FOTO:
        scrapear_foto(fecha, args.pausa)

    # Se compara con lo guardado en disco, igual que en el uso diario real.
    ayer, hoy = (leer_foto(f) for f in FECHAS_FOTO)
    cambios = comparar(ayer, hoy)

    salidas = RAIZ / "outputs"
    imagenes = RAIZ / "img"
    salidas.mkdir(exist_ok=True)
    imagenes.mkdir(exist_ok=True)
    fecha_hoy = FECHAS_FOTO[-1]
    cambios.to_csv(salidas / f"cambios_{fecha_hoy}.csv", index=False,
                   date_format="%Y-%m-%d %H:%M")
    escribir_excel(hoy, cambios, salidas / f"itinerario_{fecha_hoy}.xlsx")
    grafico_cambio_eta(cambios, imagenes / "cambio_eta.png")
    grafico_arribos_por_dia(ayer, hoy, imagenes / "arribos_por_dia.png")
    texto = escribir_resumen(cambios, len(hoy), fecha_hoy, salidas / "resumen.md")

    print()
    print(texto)
    logging.info("Listo en %.1f s. Revisa outputs/ e img/", time.monotonic() - inicio)


if __name__ == "__main__":
    main()
