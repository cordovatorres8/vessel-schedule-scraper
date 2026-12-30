"""Compara dos fotos del itinerario y arma la lista de cambios con prioridad."""

from __future__ import annotations

import pandas as pd

UMBRAL_ATRASO_H = 24  # Un atraso de 24 h o más se marca como prioridad alta.

ORDEN_PRIORIDAD = {"Alta": 0, "Media": 1, "Baja": 2}

ACCIONES = {
    "Omitido": "Reprogramar la carga en otro buque y avisar al cliente",
    "Cut-off adelantado": "Enviar documentos antes de la nueva hora",
    "Atraso": "Avisar al cliente y revisar almacenaje y transporte",
    "Adelanto": "Adelantar el transporte y la cita de retiro",
    "Cut-off retrasado": "Hay más tiempo para documentos",
    "ETA confirmada": "Programar la operación con la fecha nueva",
    "Nuevo": "Ofrecer espacio a clientes con carga pendiente",
}


def _horas(delta: pd.Timedelta) -> float:
    return round(delta.total_seconds() / 3600, 1)


def comparar(ayer: pd.DataFrame, hoy: pd.DataFrame) -> pd.DataFrame:
    """Devuelve una fila por cada cambio entre ``ayer`` y ``hoy``.

    La llave de un viaje es buque + viaje. Se revisan la ETA y el cut-off
    documental, que son las fechas que mueven la operación.
    """
    llave = ["buque", "viaje"]
    for df in (ayer, hoy):
        if df.duplicated(llave).any():
            raise ValueError("Hay viajes repetidos en una foto: revisa la llave buque + viaje")

    unido = ayer.merge(hoy, on=llave, how="outer", suffixes=("_antes", "_ahora"),
                       indicator=True)
    cambios = []

    def agregar(fila, cambio, antes, ahora, diferencia, prioridad):
        servicio = fila["servicio_ahora"] if pd.notna(fila["servicio_ahora"]) else fila["servicio_antes"]
        cambios.append({
            "buque": fila["buque"], "viaje": fila["viaje"], "servicio": servicio,
            "cambio": cambio, "antes": antes, "ahora": ahora,
            "diferencia_h": diferencia, "prioridad": prioridad,
            "accion": ACCIONES[cambio],
        })

    for _, fila in unido.iterrows():
        if fila["_merge"] == "left_only":
            agregar(fila, "Omitido", fila["eta_antes"], pd.NaT, None, "Alta")
            continue
        if fila["_merge"] == "right_only":
            agregar(fila, "Nuevo", pd.NaT, fila["eta_ahora"], None, "Baja")
            continue

        eta_a, eta_h = fila["eta_antes"], fila["eta_ahora"]
        if pd.isna(eta_a) and pd.notna(eta_h):
            agregar(fila, "ETA confirmada", eta_a, eta_h, None, "Baja")
        elif pd.notna(eta_a) and pd.notna(eta_h) and eta_a != eta_h:
            horas = _horas(eta_h - eta_a)
            if horas > 0:
                prioridad = "Alta" if horas >= UMBRAL_ATRASO_H else "Media"
                agregar(fila, "Atraso", eta_a, eta_h, horas, prioridad)
            else:
                agregar(fila, "Adelanto", eta_a, eta_h, horas, "Media")

        cut_a, cut_h = fila["cutoff_antes"], fila["cutoff_ahora"]
        if pd.notna(cut_a) and pd.notna(cut_h) and cut_a != cut_h:
            horas = _horas(cut_h - cut_a)
            if horas < 0:
                agregar(fila, "Cut-off adelantado", cut_a, cut_h, horas, "Alta")
            else:
                agregar(fila, "Cut-off retrasado", cut_a, cut_h, horas, "Baja")

    columnas = ["buque", "viaje", "servicio", "cambio", "antes", "ahora",
                "diferencia_h", "prioridad", "accion"]
    resultado = pd.DataFrame(cambios, columns=columnas)
    if resultado.empty:
        return resultado
    resultado["_orden"] = resultado["prioridad"].map(ORDEN_PRIORIDAD)
    resultado["_magnitud"] = resultado["diferencia_h"].abs().fillna(0)
    return (resultado.sort_values(["_orden", "cambio", "_magnitud", "buque"],
                                  ascending=[True, True, False, True])
            .drop(columns=["_orden", "_magnitud"]).reset_index(drop=True))
