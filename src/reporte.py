"""Excel, resumen en Markdown y gráficos a partir de los cambios detectados."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from openpyxl.styles import Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

# Colores (paleta validada para daltonismo): atraso rojo, adelanto azul.
ROJO, AZUL, NARANJA = "#ec4647", "#257de0", "#f47230"
TEXTO, TEXTO_2, GRILLA = "#191919", "#666666", "#e6e6e6"
RELLENO_PRIORIDAD = {"Alta": "FDE2E2", "Media": "FFF1D6", "Baja": "EEF4FB"}
FORMATO_FECHA = "dd/mm/yyyy hh:mm"

MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun",
                "jul", "ago", "sep", "oct", "nov", "dic"]


def _estilo_base() -> None:
    plt.rcParams.update({
        "font.size": 10, "axes.edgecolor": GRILLA, "axes.labelcolor": TEXTO_2,
        "xtick.color": TEXTO_2, "ytick.color": TEXTO, "axes.titlecolor": TEXTO,
        "axes.spines.top": False, "axes.spines.right": False,
        "figure.facecolor": "white", "axes.facecolor": "white",
    })


def grafico_cambio_eta(cambios: pd.DataFrame, ruta: Path) -> None:
    """Barras horizontales: cuántas horas se movió la ETA de cada viaje."""
    _estilo_base()
    eta = cambios[cambios["cambio"].isin(["Atraso", "Adelanto"])].copy()
    eta = eta.sort_values("diferencia_h")
    etiquetas = eta["buque"] + " " + eta["viaje"]
    colores = [ROJO if h > 0 else AZUL for h in eta["diferencia_h"]]

    fig, ax = plt.subplots(figsize=(8, 0.45 * len(eta) + 1.6))
    ax.barh(etiquetas, eta["diferencia_h"], color=colores, height=0.6,
            edgecolor="white", linewidth=2)
    ax.axvline(0, color=TEXTO_2, linewidth=1)
    ax.axvline(24, color=TEXTO_2, linewidth=1, linestyle="--")
    ax.text(24.8, len(eta) - 0.5, "umbral de alerta: 24 h", color=TEXTO_2,
            fontsize=9, va="center")
    for y, h in enumerate(eta["diferencia_h"]):
        ax.text(h + (1 if h > 0 else -1), y, f"{h:+.0f} h", va="center",
                ha="left" if h > 0 else "right", color=TEXTO, fontsize=9)
    minimo = min(eta["diferencia_h"].min(), 0)
    ax.set_xlim(minimo - 10, eta["diferencia_h"].max() + 14)
    ax.set_xlabel("Cambio de ETA en horas (negativo = llega antes, positivo = llega después)")
    ax.grid(axis="x", color=GRILLA, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(axis="y", length=0)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=ROJO, label="Atraso"), Patch(color=AZUL, label="Adelanto")],
              loc="lower right", frameon=False)
    ax.set_title("Viajes con ETA movida entre ayer y hoy", loc="left", fontsize=12)
    fig.tight_layout()
    fig.savefig(ruta, dpi=150)
    plt.close(fig)


def grafico_arribos_por_dia(ayer: pd.DataFrame, hoy: pd.DataFrame, ruta: Path) -> None:
    """Arribos por día en el Callao según la foto de ayer y la de hoy."""
    _estilo_base()
    conteo = pd.DataFrame({
        "ayer": ayer["eta"].dt.normalize().value_counts(),
        "hoy": hoy["eta"].dt.normalize().value_counts(),
    }).fillna(0)
    dias = pd.date_range(conteo.index.min(), conteo.index.max(), freq="D")
    conteo = conteo.reindex(dias, fill_value=0)

    fig, ax = plt.subplots(figsize=(10, 4))
    x = range(len(dias))
    ancho = 0.4
    ax.bar([i - ancho / 2 for i in x], conteo["ayer"], width=ancho, color=NARANJA,
           edgecolor="white", linewidth=2, label="Según el portal ayer (29-dic)")
    ax.bar([i + ancho / 2 for i in x], conteo["hoy"], width=ancho, color=AZUL,
           edgecolor="white", linewidth=2, label="Según el portal hoy (30-dic)")
    ax.set_xticks(list(x))
    ax.set_xticklabels([f"{d.day} {MESES_CORTOS[d.month - 1]}" for d in dias],
                       rotation=90, fontsize=8, color=TEXTO_2)
    ax.set_ylabel("Buques que arriban")
    ax.yaxis.get_major_locator().set_params(integer=True)
    ax.grid(axis="y", color=GRILLA, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_ylim(0, conteo.to_numpy().max() + 1)
    ax.legend(frameon=False, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=2)
    ax.set_title("Arribos por día en el Callao: ayer vs hoy", loc="left", fontsize=12,
                 pad=28)
    fig.tight_layout()
    fig.savefig(ruta, dpi=150)
    plt.close(fig)


def _ajustar_hoja(hoja, columnas_fecha: list[str]) -> None:
    encabezados = [c.value for c in hoja[1]]
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    hoja.freeze_panes = "A2"
    for i, nombre in enumerate(encabezados, start=1):
        letra = get_column_letter(i)
        largo = max(len(str(c.value)) if c.value is not None else 0 for c in hoja[letra])
        hoja.column_dimensions[letra].width = min(max(largo, len(str(nombre))) + 2, 60)
        if nombre in columnas_fecha:
            for celda in hoja[letra][1:]:
                celda.number_format = FORMATO_FECHA
                hoja.column_dimensions[letra].width = 18


def escribir_excel(hoy: pd.DataFrame, cambios: pd.DataFrame, ruta: Path) -> None:
    resumen = (cambios.groupby(["prioridad", "cambio"]).size()
               .rename("viajes").reset_index())
    resumen["_o"] = resumen["prioridad"].map({"Alta": 0, "Media": 1, "Baja": 2})
    resumen = resumen.sort_values(["_o", "cambio"]).drop(columns="_o")
    with pd.ExcelWriter(ruta, engine="openpyxl") as escritor:
        resumen.to_excel(escritor, sheet_name="Resumen", index=False)
        cambios.to_excel(escritor, sheet_name="Cambios", index=False)
        hoy.sort_values("eta").to_excel(escritor, sheet_name="Itinerario hoy", index=False)
        _ajustar_hoja(escritor.sheets["Resumen"], [])
        _ajustar_hoja(escritor.sheets["Cambios"], ["antes", "ahora"])
        _ajustar_hoja(escritor.sheets["Itinerario hoy"], ["eta", "etb", "cutoff"])
        hoja = escritor.sheets["Cambios"]
        col_prioridad = list(cambios.columns).index("prioridad") + 1
        for fila in hoja.iter_rows(min_row=2):
            color = RELLENO_PRIORIDAD.get(fila[col_prioridad - 1].value)
            if color:
                for celda in fila:
                    celda.fill = PatternFill("solid", fgColor=color)


def _fecha(valor) -> str:
    return "sin fecha" if pd.isna(valor) else pd.Timestamp(valor).strftime("%d/%m %H:%M")


def escribir_resumen(cambios: pd.DataFrame, total_hoy: int, fecha: str, ruta: Path) -> str:
    """Resumen corto listo para pegar en un correo o chat."""
    altas = cambios[cambios["prioridad"] == "Alta"]
    lineas = [
        f"# Cambios en el itinerario del Callao ({fecha})",
        "",
        f"- Viajes en el portal hoy: {total_hoy}",
        f"- Cambios detectados: {len(cambios)} "
        f"({len(altas)} de prioridad alta, "
        f"{(cambios['prioridad'] == 'Media').sum()} media, "
        f"{(cambios['prioridad'] == 'Baja').sum()} baja)",
        "",
        "## Prioridad alta",
        "",
        "| Buque | Viaje | Cambio | Antes | Ahora | Acción |",
        "|---|---|---|---|---|---|",
    ]
    for _, f in altas.iterrows():
        cambio = f["cambio"]
        if pd.notna(f["diferencia_h"]):
            cambio += f" ({f['diferencia_h']:+.0f} h)"
        lineas.append(f"| {f['buque']} | {f['viaje']} | {cambio} | {_fecha(f['antes'])} "
                      f"| {_fecha(f['ahora'])} | {f['accion']} |")
    texto = "\n".join(lineas) + "\n"
    ruta.write_text(texto, encoding="utf-8")
    return texto
