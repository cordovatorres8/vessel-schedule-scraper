"""Genera un sitio web de ejemplo con itinerarios de buques que llegan al Callao.

El sitio es ficticio ("Naviera Demo") y se guarda como HTML estático en
``sitio_demo/``. Se crean dos "fotos" del mismo portal:

* ``sitio_demo/2026-12-29``: lo que mostraba el portal ayer.
* ``sitio_demo/2026-12-30``: lo que muestra hoy (con atrasos, adelantos,
  cut-off movidos, un viaje omitido y viajes nuevos).

Así el scraper puede recorrer el mismo portal en dos días distintos y
comparar qué cambió, sin depender de una web real.

Uso:
    python src/generar_sitio.py
"""

from __future__ import annotations

import random
from datetime import datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SALIDA = RAIZ / "sitio_demo"
SEMILLA = 42
FILAS_POR_PAGINA = 15

MESES = ["ene", "feb", "mar", "abr", "may", "jun",
         "jul", "ago", "sep", "oct", "nov", "dic"]

BUQUES = [
    "Huascarán", "Paracas", "Nazca", "Titicaca", "Misti", "Ampato",
    "Salkantay", "Colca", "Vilcanota", "Caral", "Chavín", "Sipán",
    "Kuélap", "Pachacámac", "Moray", "Ollantay", "Marañón", "Ucayali",
    "Huallaga", "Mantaro", "Rímac", "Chicama", "Tumbes", "Máncora",
    "Paita", "Ilo", "Pisco", "Chimbote", "Supe", "Huarmey",
    "Lobitos", "Sechura", "Yauri", "Cotahuasi", "Alpamayo", "Yerupajá",
]
SERVICIOS = {
    "Asia Andes Express": ["Shanghái", "Ningbo", "Busan"],
    "Pacífico Sur": ["Valparaíso", "San Antonio", "Arica"],
    "Puente Panamá": ["Manzanillo (PA)", "Balboa", "Cartagena"],
    "Norte Directo": ["Long Beach", "Lázaro Cárdenas", "Guayaquil"],
}


def fecha_es(fecha: datetime) -> str:
    """Formato del portal para ETA y ETB: 30-dic-2026 14:00."""
    return f"{fecha.day:02d}-{MESES[fecha.month - 1]}-{fecha.year} {fecha:%H:%M}"


def fecha_barra(fecha: datetime) -> str:
    """Formato del portal para el cut-off documental: 29/12/2026 18:00."""
    return f"{fecha:%d/%m/%Y %H:%M}"


def crear_itinerario_ayer(rng: random.Random) -> list[dict]:
    """Itinerario visto el 29 de diciembre de 2026."""
    inicio = datetime(2026, 12, 30, 6, 0)
    filas = []
    for i in range(36):
        servicio = list(SERVICIOS)[i % len(SERVICIOS)]
        buque = BUQUES[i]
        viaje = f"{(i * 7) % 90 + 10:02d}{'NS'[i % 2]}"
        eta = inicio + timedelta(hours=rng.randint(0, 21 * 24))
        eta = eta.replace(minute=rng.choice([0, 30]))
        etb = eta + timedelta(hours=rng.choice([4, 6, 8, 12]))
        # Cut-off: 2 o 3 días antes del arribo, a las 18:00.
        cutoff = (eta - timedelta(days=rng.choice([2, 3]))).replace(hour=18, minute=0)
        filas.append({
            "buque": f"MV {buque}",
            "viaje": viaje,
            "servicio": servicio,
            "origen": rng.choice(SERVICIOS[servicio]),
            "eta": eta,
            "etb": etb,
            "cutoff": cutoff,
            "estado": "Confirmado",
        })
    # Un viaje todavía sin fecha confirmada.
    filas[20]["eta"] = None
    filas[20]["etb"] = None
    filas[20]["estado"] = "Por confirmar"
    return filas


def crear_itinerario_hoy(ayer: list[dict], rng: random.Random) -> list[dict]:
    """Itinerario del 30 de diciembre: mismo portal con cambios realistas."""
    hoy = [dict(fila) for fila in ayer]
    # Atrasos por congestión o mal tiempo (horas).
    for idx, horas in [(2, 36), (5, 30), (9, 12), (14, 52), (22, 26), (27, 6)]:
        hoy[idx]["eta"] += timedelta(hours=horas)
        hoy[idx]["etb"] += timedelta(hours=horas)
    # Adelantos.
    for idx, horas in [(7, -18), (18, -8)]:
        hoy[idx]["eta"] += timedelta(hours=horas)
        hoy[idx]["etb"] += timedelta(hours=horas)
    # Cut-off documental movido: uno se adelanta (urgente), otro se retrasa.
    hoy[11]["cutoff"] -= timedelta(hours=24)
    hoy[30]["cutoff"] += timedelta(hours=12)
    # El viaje que estaba por confirmar ya tiene fecha.
    hoy[20]["eta"] = datetime(2027, 1, 12, 10, 0)
    hoy[20]["etb"] = datetime(2027, 1, 12, 18, 0)
    hoy[20]["estado"] = "Confirmado"
    # Un viaje omite el Callao (blank sailing) y deja de aparecer.
    del hoy[25]
    # Dos viajes nuevos.
    for buque, viaje, servicio, eta in [
        ("MV Inambari", "41S", "Pacífico Sur", datetime(2027, 1, 15, 8, 0)),
        ("MV Urubamba", "63N", "Asia Andes Express", datetime(2027, 1, 18, 14, 30)),
    ]:
        hoy.append({
            "buque": buque, "viaje": viaje, "servicio": servicio,
            "origen": rng.choice(SERVICIOS[servicio]),
            "eta": eta, "etb": eta + timedelta(hours=6),
            "cutoff": (eta - timedelta(days=3)).replace(hour=18, minute=0),
            "estado": "Confirmado",
        })
    return hoy


def celda_fecha(valor: datetime | None, formato) -> str:
    return "Por confirmar" if valor is None else formato(valor)


def pagina_html(filas: list[dict], numero: int, total: int, fecha_foto: str) -> str:
    """Arma una página HTML parecida a la de un portal de navieras."""
    cuerpo = []
    for f in filas:
        cuerpo.append(
            "      <tr>"
            f"<td class='buque'>{f['buque']}</td>"
            f"<td>{f['viaje']}</td>"
            f"<td>{f['servicio']}</td>"
            f"<td>{f['origen']}</td>"
            f"<td>{celda_fecha(f['eta'], fecha_es)}</td>"
            f"<td>{celda_fecha(f['etb'], fecha_es)}</td>"
            f"<td>{fecha_barra(f['cutoff'])}</td>"
            f"<td><span class='estado'>{f['estado']}</span></td>"
            "</tr>"
        )
    enlaces = []
    if numero > 1:
        enlaces.append(f'<a rel="prev" href="pagina-{numero - 1}.html">Anterior</a>')
    if numero < total:
        enlaces.append(f'<a rel="next" href="pagina-{numero + 1}.html">Siguiente</a>')
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <title>Naviera Demo - Itinerario Callao (página {numero})</title>
</head>
<body>
  <header>
    <h1>Itinerario de arribos al Callao</h1>
    <p>Actualizado: <time datetime="{fecha_foto}">{fecha_foto}</time> · Página {numero} de {total}</p>
  </header>
  <table id="itinerario">
    <thead>
      <tr><th>Buque</th><th>Viaje</th><th>Servicio</th><th>Puerto de origen</th>
          <th>ETA Callao</th><th>ETB</th><th>Cut-off documental</th><th>Estado</th></tr>
    </thead>
    <tbody>
{chr(10).join(cuerpo)}
    </tbody>
  </table>
  <nav class="paginacion">{' '.join(enlaces)}</nav>
  <footer>Sitio ficticio para practicar web scraping. Datos sintéticos.</footer>
</body>
</html>
"""


def escribir_foto(filas: list[dict], fecha_foto: str) -> None:
    carpeta = SALIDA / fecha_foto
    (carpeta / "itinerarios").mkdir(parents=True, exist_ok=True)
    (carpeta / "robots.txt").write_text(
        "User-agent: *\nDisallow: /admin/\nCrawl-delay: 1\n", encoding="utf-8"
    )
    (carpeta / "index.html").write_text(
        '<!DOCTYPE html><html lang="es"><meta charset="utf-8"><title>Naviera Demo</title>'
        '<body><a href="itinerarios/pagina-1.html">Ver itinerario</a></body></html>\n',
        encoding="utf-8",
    )
    # El portal ordena por buque, como muchos portales reales (no por fecha).
    ordenadas = sorted(filas, key=lambda f: (f["buque"], f["viaje"]))
    paginas = [ordenadas[i:i + FILAS_POR_PAGINA]
               for i in range(0, len(ordenadas), FILAS_POR_PAGINA)]
    for numero, grupo in enumerate(paginas, start=1):
        html = pagina_html(grupo, numero, len(paginas), fecha_foto)
        (carpeta / "itinerarios" / f"pagina-{numero}.html").write_text(html, encoding="utf-8")
    print(f"{fecha_foto}: {len(filas)} viajes en {len(paginas)} páginas")


def main() -> None:
    rng = random.Random(SEMILLA)
    ayer = crear_itinerario_ayer(rng)
    hoy = crear_itinerario_hoy(ayer, rng)
    escribir_foto(ayer, "2026-12-29")
    escribir_foto(hoy, "2026-12-30")


if __name__ == "__main__":
    main()
