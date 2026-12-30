"""Scraper educado del itinerario de buques.

Buenas prácticas que muestra este archivo:

1. Leer ``robots.txt`` y no visitar rutas prohibidas.
2. Identificarse con un User-Agent claro.
3. Esperar entre peticiones (no saturar el sitio).
4. Reintentar con espera creciente cuando el servidor falla (5xx o 429).
5. Seguir la paginación por el enlace ``rel="next"`` y cortar si hay bucles.
6. Validar que la tabla tenga las columnas esperadas: si el sitio cambia,
   el script avisa en vez de guardar datos equivocados.
"""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

LOG = logging.getLogger("scraper")

USER_AGENT = "vessel-schedule-scraper/1.0 (proyecto educativo)"

# Encabezado del portal -> nombre de columna en nuestros datos.
COLUMNAS = {
    "Buque": "buque",
    "Viaje": "viaje",
    "Servicio": "servicio",
    "Puerto de origen": "origen",
    "ETA Callao": "eta",
    "ETB": "etb",
    "Cut-off documental": "cutoff",
    "Estado": "estado",
}

MESES = {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
         "jul": 7, "ago": 8, "sep": 9, "set": 9, "oct": 10, "nov": 11, "dic": 12}

PATRON_ES = re.compile(r"^(\d{1,2})-([a-záéíóú]{3})-(\d{4})\s+(\d{1,2}):(\d{2})$")
PATRON_BARRA = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{2})$")
SIN_FECHA = {"", "por confirmar", "tbc", "tba", "-"}


class SitioCambioError(RuntimeError):
    """La página ya no tiene la estructura que el scraper espera."""


def normalizar_fecha(texto: str) -> datetime | None:
    """Convierte las fechas del portal a ``datetime``.

    Acepta ``30-dic-2026 14:00`` y ``29/12/2026 18:00`` (día/mes/año).
    Devuelve ``None`` si la fecha está por confirmar.
    """
    limpio = " ".join(texto.strip().lower().split())
    if limpio in SIN_FECHA:
        return None
    if m := PATRON_ES.match(limpio):
        dia, mes, anio, hora, minuto = m.groups()
        if mes not in MESES:
            raise ValueError(f"Mes desconocido: {texto!r}")
        return datetime(int(anio), MESES[mes], int(dia), int(hora), int(minuto))
    if m := PATRON_BARRA.match(limpio):
        dia, mes, anio, hora, minuto = map(int, m.groups())
        return datetime(anio, mes, dia, hora, minuto)
    raise ValueError(f"Formato de fecha no reconocido: {texto!r}")


def parsear_tabla(html: str) -> tuple[list[dict], str | None]:
    """Lee la tabla ``#itinerario`` y devuelve (filas, enlace a la página siguiente)."""
    sopa = BeautifulSoup(html, "html.parser")
    tabla = sopa.find("table", id="itinerario")
    if tabla is None:
        raise SitioCambioError("No se encontró la tabla #itinerario")
    encabezados = [th.get_text(strip=True) for th in tabla.select("thead th")]
    faltan = [c for c in COLUMNAS if c not in encabezados]
    if faltan:
        raise SitioCambioError(f"Faltan columnas en la tabla: {faltan}")

    filas = []
    for tr in tabla.select("tbody tr"):
        celdas = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(celdas) != len(encabezados):
            raise SitioCambioError(f"Fila con {len(celdas)} celdas: {celdas}")
        crudo = dict(zip(encabezados, celdas))
        fila = {COLUMNAS[k]: crudo[k] for k in COLUMNAS}
        for campo in ("eta", "etb", "cutoff"):
            fila[campo] = normalizar_fecha(fila[campo])
        filas.append(fila)

    siguiente = sopa.find("a", rel="next")
    return filas, (siguiente["href"] if siguiente else None)


class ScraperItinerario:
    """Descarga todas las páginas del itinerario de un portal."""

    def __init__(self, url_base: str, pausa: float = 1.0, intentos: int = 3,
                 espera_inicial: float = 0.5, timeout: float = 10.0,
                 max_paginas: int = 50, sesion: requests.Session | None = None):
        self.url_base = url_base.rstrip("/") + "/"
        self.pausa = pausa
        self.intentos = intentos
        self.espera_inicial = espera_inicial
        self.timeout = timeout
        self.max_paginas = max_paginas
        self.sesion = sesion or requests.Session()
        self.sesion.headers["User-Agent"] = USER_AGENT
        self._ultima_peticion = 0.0
        self.peticiones = 0
        self.robots = self._leer_robots()

    # --- Cortesía con el sitio -------------------------------------------
    def _leer_robots(self) -> RobotFileParser:
        robots = RobotFileParser()
        url = urljoin(self.url_base, "robots.txt")
        try:
            respuesta = self._get(url)
            robots.parse(respuesta.text.splitlines())
        except requests.HTTPError as error:
            codigo = error.response.status_code if error.response is not None else None
            robots.parse([])
            if codigo is not None and 400 <= codigo < 500:
                LOG.info("El sitio no tiene robots.txt (HTTP %s): todo permitido", codigo)
            else:
                # Si robots.txt no responde, lo prudente es no visitar nada (RFC 9309).
                LOG.warning("robots.txt no respondió: no se visitará ninguna página")
                robots.disallow_all = True
        demora = robots.crawl_delay(USER_AGENT)
        if demora and float(demora) > self.pausa:
            LOG.info("robots.txt pide %s s entre peticiones", demora)
            self.pausa = float(demora)
        return robots

    def permitido(self, url: str) -> bool:
        return self.robots.can_fetch(USER_AGENT, url)

    def _esperar_turno(self) -> None:
        transcurrido = time.monotonic() - self._ultima_peticion
        if transcurrido < self.pausa:
            time.sleep(self.pausa - transcurrido)

    def _get(self, url: str) -> requests.Response:
        """GET con pausa entre peticiones y reintentos con espera creciente."""
        for intento in range(1, self.intentos + 1):
            self._esperar_turno()
            self._ultima_peticion = time.monotonic()
            self.peticiones += 1
            try:
                respuesta = self.sesion.get(url, timeout=self.timeout)
            except requests.ConnectionError as error:
                motivo = f"error de conexión ({error.__class__.__name__})"
            else:
                if respuesta.status_code < 400:
                    respuesta.encoding = "utf-8"
                    return respuesta
                if respuesta.status_code not in (429, 500, 502, 503, 504):
                    respuesta.raise_for_status()  # 404, 403...: no tiene sentido reintentar
                motivo = f"HTTP {respuesta.status_code}"
            if intento == self.intentos:
                raise requests.HTTPError(f"{url} falló {intento} veces: {motivo}")
            espera = self.espera_inicial * 2 ** (intento - 1)
            LOG.warning("%s en %s, reintento %d en %.1f s",
                        motivo, urlparse(url).path, intento, espera)
            time.sleep(espera)
        raise AssertionError("inalcanzable")

    # --- Recorrido ---------------------------------------------------------
    def recorrer(self, ruta_inicio: str = "itinerarios/pagina-1.html") -> list[dict]:
        url = urljoin(self.url_base, ruta_inicio)
        visitadas: set[str] = set()
        todas: list[dict] = []
        while url and len(visitadas) < self.max_paginas:
            if url in visitadas:
                LOG.warning("Bucle de paginación en %s, se detiene", url)
                break
            if not self.permitido(url):
                LOG.warning("robots.txt no permite %s, se omite", url)
                break
            visitadas.add(url)
            filas, siguiente = parsear_tabla(self._get(url).text)
            LOG.info("%s: %d filas", urlparse(url).path, len(filas))
            todas.extend(filas)
            url = urljoin(url, siguiente) if siguiente else None
        return todas
