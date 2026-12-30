# vessel-schedule-scraper

Scraper en Python que recorre el itinerario de buques de un portal de navieras, guarda una foto diaria y avisa qué cambió de un día a otro: atrasos y adelantos de ETA, cut-off documental movido, viajes que omiten el Callao y viajes nuevos. El resultado es un Excel con prioridades, un resumen listo para pegar en un correo y dos gráficos.

Es un proyecto de **Automatización** pensado para quien empieza con web scraping y trabaja (o quiere trabajar) en comercio exterior: operaciones, customer service de una naviera o agente de carga, o un importador que sigue sus embarques.

> El portal "Naviera Demo" es **ficticio** y los datos son **sintéticos**. El proyecto levanta su propio servidor web local, así que se puede practicar sin tocar ningún sitio real.

## Objetivo

Todos los días alguien entra al portal de la naviera, revisa página por página y compara a mano con el Excel de ayer para ver si su buque se atrasó. Este proyecto automatiza esa rutina:

1. Descarga todas las páginas del itinerario con buenas prácticas de scraping.
2. Convierte las fechas del portal (`30-dic-2026 14:00`, `29/12/2026 18:00`, `Por confirmar`) a fechas reales.
3. Guarda la foto del día en `data/snapshots/AAAA-MM-DD.csv`.
4. Compara con la foto anterior y clasifica cada cambio con una prioridad y una acción sugerida.
5. Genera el Excel, el resumen en Markdown y los gráficos.

## Flujo

```mermaid
flowchart LR
    A["Portal de la naviera<br/>(sitio_demo)"] --> B["robots.txt<br/>¿qué se puede visitar?"]
    B --> C["Descarga página por página<br/>pausa + reintentos"]
    C --> D["BeautifulSoup<br/>tabla #itinerario"]
    D --> E["Normaliza fechas<br/>y valida columnas"]
    E --> F[("Foto del día<br/>data/snapshots/*.csv")]
    F --> G{"Compara con<br/>la foto de ayer"}
    G --> H["Excel con prioridades"]
    G --> I["resumen.md"]
    G --> J["Gráficos PNG"]
```

## Estructura

```
vessel-schedule-scraper/
├── src/
│   ├── generar_sitio.py   # crea el portal de ejemplo (dos días: 29 y 30 de diciembre)
│   ├── servidor_demo.py   # servidor web local; simula una caída 503 en la página 2
│   ├── scraper.py         # robots.txt, pausa, reintentos, paginación y parseo
│   ├── comparar.py        # detecta cambios entre dos fotos y asigna prioridad
│   ├── reporte.py         # Excel, resumen.md y gráficos
│   └── main.py            # flujo completo
├── sitio_demo/            # HTML del portal ficticio (lo genera generar_sitio.py)
├── data/snapshots/        # fotos diarias en CSV (las genera main.py)
├── outputs/               # Excel, CSV de cambios y resumen.md
├── img/                   # gráficos PNG
└── tests/                 # 8 pruebas con pytest
```

## Cómo replicarlo

Necesitas Python 3.10 o superior.

```bash
git clone https://github.com/cordovatorres8/vessel-schedule-scraper.git
cd vessel-schedule-scraper

python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate

pip install -r requirements.txt

python src/generar_sitio.py   # 1. crea el portal de ejemplo
python src/main.py            # 2. scrapea los dos días, compara y genera el reporte
python -m pytest -q           # 3. corre las pruebas
```

`main.py` tarda unos 10 segundos, porque respeta la pausa de 1 segundo entre peticiones que pide el `robots.txt` del portal. La salida se ve así:

```text
INFO /itinerarios/pagina-1.html: 15 filas
WARNING HTTP 503 en /itinerarios/pagina-2.html, reintento 1 en 0.5 s
INFO /itinerarios/pagina-2.html: 15 filas
INFO /itinerarios/pagina-3.html: 6 filas
INFO Foto 2026-12-29: 36 viajes, 5 peticiones -> data/snapshots/2026-12-29.csv
INFO /itinerarios/pagina-1.html: 15 filas
WARNING HTTP 503 en /itinerarios/pagina-2.html, reintento 1 en 0.5 s
INFO /itinerarios/pagina-2.html: 15 filas
INFO /itinerarios/pagina-3.html: 7 filas
INFO Foto 2026-12-30: 37 viajes, 5 peticiones -> data/snapshots/2026-12-30.csv
```

Si quieres ver el portal en el navegador:

```bash
python src/servidor_demo.py sitio_demo/2026-12-30 --puerto 8000
# abre http://127.0.0.1:8000/itinerarios/pagina-1.html
```

## Buenas prácticas de scraping que aplica

| Práctica | Dónde está | Por qué importa |
|---|---|---|
| Leer `robots.txt` y su `Crawl-delay` | `ScraperItinerario._leer_robots` | No entrar a rutas prohibidas y respetar el ritmo que pide el sitio. Si `robots.txt` no existe (404) todo está permitido; si no responde (5xx), no se visita nada |
| User-Agent propio | `USER_AGENT` en `scraper.py` | El administrador del sitio sabe quién lo visita |
| Pausa entre peticiones | `_esperar_turno` | No saturar el servidor |
| Reintentos con espera creciente | `_get` | Un 503 o 429 pasajero no tumba todo el proceso |
| No reintentar un 404 o 403 | `_get` | Si la página no existe, insistir no sirve |
| Seguir `rel="next"` con tope y control de bucles | `recorrer` | Recorrer todas las páginas sin quedar atrapado |
| Validar columnas | `parsear_tabla` | Si el portal cambia su diseño, el script falla con un mensaje claro en vez de guardar datos equivocados |

La espera antes del reintento número $n$ crece al doble cada vez:

$$
t_n = t_0 \cdot 2^{\,n-1}
$$

Con $t_0 = 0.5$ s y 3 intentos en total (`intentos=3`), espera 0.5 s antes del segundo intento y 1 s antes del tercero.

## Reglas de prioridad

Se compara cada viaje por su llave **buque + viaje** entre la foto de ayer y la de hoy.

| Cambio | Prioridad | Acción sugerida |
|---|---|---|
| Viaje omitido (ya no aparece en el portal) | Alta | Reprogramar la carga en otro buque y avisar al cliente |
| Cut-off documental adelantado | Alta | Enviar documentos antes de la nueva hora |
| Atraso de ETA de 24 h o más | Alta | Avisar al cliente y revisar almacenaje y transporte |
| Atraso de ETA menor a 24 h | Media | Avisar al cliente y revisar almacenaje y transporte |
| Adelanto de ETA | Media | Adelantar el transporte y la cita de retiro |
| Cut-off documental retrasado | Baja | Hay más tiempo para documentos |
| ETA que pasó de "Por confirmar" a una fecha | Baja | Programar la operación con la fecha nueva |
| Viaje nuevo | Baja | Ofrecer espacio a clientes con carga pendiente |

El umbral de 24 h está en `UMBRAL_ATRASO_H` dentro de `comparar.py`, para que lo ajustes a tu operación.

## Resultados del ejemplo

Entre la foto del 29 y la del 30 de diciembre de 2026 el script encuentra **14 cambios** en 37 viajes: 6 de prioridad alta, 4 de prioridad media y 4 de prioridad baja.

| Cambio | Viajes |
|---|---|
| Atraso | 6 (4 de 24 h o más) |
| Adelanto | 2 |
| Cut-off adelantado | 1 |
| Cut-off retrasado | 1 |
| Omitido | 1 |
| ETA confirmada | 1 |
| Nuevo | 2 |

Los 6 de prioridad alta, tal como quedan en [`outputs/resumen.md`](outputs/resumen.md):

| Buque | Viaje | Cambio | Antes | Ahora | Acción |
|---|---|---|---|---|---|
| MV Moray | 18N | Atraso (+52 h) | 14/01 19:00 | 16/01 23:00 | Avisar al cliente y revisar almacenaje y transporte |
| MV Nazca | 24N | Atraso (+36 h) | 08/01 06:00 | 09/01 18:00 | Avisar al cliente y revisar almacenaje y transporte |
| MV Ampato | 45S | Atraso (+30 h) | 08/01 06:30 | 09/01 12:30 | Avisar al cliente y revisar almacenaje y transporte |
| MV Tumbes | 74N | Atraso (+26 h) | 12/01 15:00 | 13/01 17:00 | Avisar al cliente y revisar almacenaje y transporte |
| MV Sipán | 87S | Cut-off adelantado (-24 h) | 14/01 18:00 | 13/01 18:00 | Enviar documentos antes de la nueva hora |
| MV Ilo | 95S | Omitido | 05/01 12:30 | sin fecha | Reprogramar la carga en otro buque y avisar al cliente |

### Cuánto se movió cada ETA

![Cambio de ETA por viaje](img/cambio_eta.png)

Cuatro viajes pasan la línea de 24 h y quedan como prioridad alta. Los dos adelantos (MV Colca y MV Huallaga) son de prioridad media: el buque llega antes y hay que mover el transporte.

### Arribos por día, ayer vs hoy

![Arribos por día en el Callao](img/arribos_por_dia.png)

Los atrasos cambian la carga de trabajo por día: según el portal de ayer, el 8 de enero llegaban 4 buques; con el portal de hoy llegan 2, y el 9 de enero pasa de 2 a 4.

### El Excel

`outputs/itinerario_2026-12-30.xlsx` tiene tres hojas:

- **Resumen**: cuántos viajes hay por prioridad y tipo de cambio.
- **Cambios**: un cambio por fila, coloreado por prioridad, con fecha anterior, fecha nueva, diferencia en horas y acción.
- **Itinerario hoy**: el itinerario completo del día ordenado por ETA.

## Cómo adaptarlo a un portal real

1. Revisa los términos de uso del portal. Si la naviera ofrece una API o un archivo descargable, úsalo en lugar de scrapear.
2. Cambia la URL base en `main.py` y quita el servidor demo (`servir`).
3. Ajusta el diccionario `COLUMNAS` en `scraper.py` a los encabezados reales de la tabla.
4. Si el portal usa otro formato de fecha, agrega su patrón en `normalizar_fecha` y una prueba en `tests/`.
5. Si la página carga la tabla con JavaScript, `requests` no la verá: busca en la pestaña *Network* del navegador la petición que trae los datos (a veces es un JSON) o usa una herramienta como Playwright.
6. Programa `main.py` una vez al día (Programador de tareas de Windows o `cron`) para que la foto de ayer siempre exista.

## Licencia

MIT
