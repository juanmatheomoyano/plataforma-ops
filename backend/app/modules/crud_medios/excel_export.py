"""
Excel export para CRUD Medios — fiel al formato del script vtex_payment_extractor_3.5.
Sheets: RESUMEN, DASHBOARD_VENDEDORES, PAGOS_CONSOLIDADO, ERRORES
"""
import io
from datetime import datetime

import openpyxl
from openpyxl.chart import PieChart, Reference
from openpyxl.chart.series import DataPoint
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .schemas import SellerDashboard
from .service import AR_TZ, CUOTA_CONFIGS, _normalize_to_ar

# ── Estilos ───────────────────────────────────────────────────────────────────

_BORDE = Border(
    left=Side(style="thin"), right=Side(style="thin"),
    top=Side(style="thin"), bottom=Side(style="thin"),
)

C = {
    "azul":       PatternFill("solid", start_color="1F4E79"),
    "rojo":       PatternFill("solid", start_color="C00000"),
    "verde_h":    PatternFill("solid", start_color="375623"),
    "naranja":    PatternFill("solid", start_color="BF5700"),
    "fila_par":   PatternFill("solid", start_color="D6E4F0"),
    "fila_error": PatternFill("solid", start_color="FFE0E0"),
    "h_blanco":   Font(bold=True, color="FFFFFF", name="Arial", size=10),
    "celda":      Font(name="Arial", size=9),
    "centro":     Alignment(horizontal="center", vertical="center"),
    "izquierda":  Alignment(horizontal="left", vertical="center"),
}

VALIDATION_FILLS = {
    "Ok":              PatternFill("solid", start_color="E2EFDA"),
    "A corregir":      PatternFill("solid", start_color="FFE0E0"),
    "No configurado":  PatternFill("solid", start_color="FFFFFF"),
}
VALIDATION_FONTS = {
    "Ok":              Font(name="Arial", size=9, bold=True, color="375623"),
    "A corregir":      Font(name="Arial", size=9, bold=True, color="C00000"),
    "No configurado":  Font(name="Arial", size=9, color="AAAAAA"),
}

VALIDATION_COLS = {cfg[0] for cfg in CUOTA_CONFIGS}

EVENTO_FILLS = {
    "Ok":             PatternFill("solid", start_color="E2EFDA"),
    "A corregir":     PatternFill("solid", start_color="FFE0E0"),
    "No configurado": PatternFill("solid", start_color="FFFFFF"),
    "Error":          PatternFill("solid", start_color="FFF0CC"),
}
EVENTO_FONTS = {
    "Ok":             Font(name="Arial", size=9, bold=True, color="375623"),
    "A corregir":     Font(name="Arial", size=9, bold=True, color="C00000"),
    "No configurado": Font(name="Arial", size=9, color="AAAAAA"),
    "Error":          Font(name="Arial", size=9, bold=True, color="BF5700"),
}

COL_WIDTHS = {
    "vendedor": 24, "cuenta": 24, "id_regla": 38, "nombre_regla": 35,
    "id_sistema_pago": 18, "sistema_pago": 18, "nivel_tarjeta": 18,
    "cobrand": 14, "emisor": 38, "conector": 18, "conector_completo": 58,
    "id_afiliacion": 38, "habilitada": 12, "es_default": 12,
    "vigente_hoy": 18, "max_cuotas": 14, "cuotas_disponibles": 30,
    "tiene_interes": 14, "valor_minimo_cuota": 20, "fecha_inicio": 22,
    "fecha_fin": 22, "es_self_autorizado": 20, "requiere_autenticacion": 22,
    "servicio_cuotas": 18, "interes_externo": 16, "valor_minimo": 16,
    "canales_venta": 16, "pais": 8, "antifraude": 22,
    "Seller": 26, "Seller ID": 26,
    "Tarjetas totales": 18, "Tarjetas activas": 18, "Tarjetas inactivas": 18,
    "Vigentes hoy": 16, "Firmas": 32, "Max cuotas activas": 20,
    "Conectores": 28, "Emisores": 44,
    "Tarjetas en 1 pago": 22, "Tarjetas en 6 cuotas": 22,
    "Motivos generales": 80, "Motivos eventos": 80,
    # Evento
    "Estado evento": 22, "Motivos evento": 80, "Reglas evento": 16,
}

PAGOS_COLS = [
    "vendedor", "cuenta", "id_regla", "nombre_regla",
    "id_sistema_pago", "sistema_pago", "nivel_tarjeta",
    "cobrand", "emisor", "conector", "conector_completo",
    "id_afiliacion", "habilitada", "es_default",
    "vigente_hoy", "max_cuotas", "cuotas_disponibles",
    "tiene_interes", "valor_minimo_cuota", "fecha_inicio",
    "fecha_fin", "es_self_autorizado", "requiere_autenticacion",
    "servicio_cuotas", "interes_externo", "valor_minimo",
    "canales_venta", "pais", "antifraude",
]

# Fechas de vigencia: VTEX las manda en UTC, en el Excel van en hora argentina (GMT-3)
FECHA_COLS = ("fecha_inicio", "fecha_fin")
FORMATO_FECHA = "dd/mm/yyyy hh:mm:ss"

ERRORES_COLS = ["vendedor", "cuenta", "error", "fecha"]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sc(ws, ref, value, bold=False, size=10, color="000000",
        bg=None, align="left", italic=False):
    cell = ws[ref]
    cell.value = value
    cell.font = Font(bold=bold, size=size, color=color, name="Arial", italic=italic)
    if bg:
        cell.fill = PatternFill("solid", start_color=bg)
    cell.alignment = Alignment(horizontal=align, vertical="center")
    cell.border = _BORDE
    return cell


def _fecha_ar_excel(valor: str | None) -> datetime | str:
    """
    Fecha VTEX → datetime en hora argentina, sin tzinfo porque Excel no lo soporta.
    Si no se puede interpretar, devuelve el texto original para no perder el dato.
    """
    dt = _normalize_to_ar(valor)
    if dt is None:
        return valor or ""
    # Sin fracciones: Excel redondea 23:59:59.999 a las 00:00 del día siguiente
    return dt.replace(tzinfo=None, microsecond=0)


def _write_header_row(ws, columns: list[str], header_fill):
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 22
    for col_idx, header in enumerate(columns, 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.fill = header_fill
        cell.font = C["h_blanco"]
        cell.alignment = C["centro"]
        cell.border = _BORDE
        ws.column_dimensions[get_column_letter(col_idx)].width = COL_WIDTHS.get(
            header, max(len(header) + 4, 14)
        )


def _write_data_rows(ws, columns: list[str], rows: list[dict],
                     validation_cols: set | None = None,
                     evento_cols: set | None = None):
    vc = VALIDATION_COLS if validation_cols is None else validation_cols
    ec = evento_cols or set()
    for r_idx, row_dict in enumerate(rows, 2):
        base_fill = C["fila_par"] if r_idx % 2 == 0 else None
        for c_idx, col_name in enumerate(columns, 1):
            val = row_dict.get(col_name, "")
            # Los números se escriben como número para poder sumarlos y filtrarlos en Excel
            if val is None:
                val = ""
            elif not isinstance(val, (int, float, datetime)) or isinstance(val, bool):
                val = str(val)
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.border = _BORDE
            if isinstance(val, datetime):
                cell.number_format = FORMATO_FECHA
            if col_name in vc:
                cell.fill = VALIDATION_FILLS.get(val, PatternFill())
                cell.font = VALIDATION_FONTS.get(val, C["celda"])
                cell.alignment = C["centro"]
            elif col_name in ec:
                cell.fill = EVENTO_FILLS.get(val, PatternFill())
                cell.font = EVENTO_FONTS.get(val, C["celda"])
                cell.alignment = C["centro"]
            else:
                cell.font = C["celda"]
                cell.alignment = C["izquierda"]
                if base_fill:
                    cell.fill = base_fill
    if len(rows) > 0:
        ws.auto_filter.ref = ws.dimensions


# ── Sheet writers ─────────────────────────────────────────────────────────────

def _write_pagos_sheet(wb, all_rows: list[dict]):
    ws = wb.create_sheet("PAGOS_CONSOLIDADO")
    _write_header_row(ws, PAGOS_COLS, C["azul"])
    # Se convierte sobre una copia: la validación usa las fechas originales con su zona horaria
    rows = [{**r, **{c: _fecha_ar_excel(r.get(c)) for c in FECHA_COLS}} for r in all_rows]
    _write_data_rows(ws, PAGOS_COLS, rows)


def _write_dashboard_sheet(wb, dashboards: list[SellerDashboard],
                           grupos_seleccionados: list[str] | None = None,
                           evento_resultados: list[dict] | None = None):
    # Ignora grupos que ya no existen: las apps sin actualizar todavía envían 9/12/18/24 cuotas
    grupos_cols = [
        cfg[0] for cfg in CUOTA_CONFIGS
        if grupos_seleccionados is None or cfg[0] in grupos_seleccionados
    ]
    evento_names = [e["nombre"] for e in (evento_resultados or [])]
    evento_maps  = {e["nombre"]: e.get("result_map", {}) for e in (evento_resultados or [])}
    evento_motivos_maps = {e["nombre"]: e.get("motivos_map", {}) for e in (evento_resultados or [])}

    dynamic_cols = (
        ["Seller", "Seller ID",
         "Tarjetas totales", "Tarjetas activas", "Tarjetas inactivas",
         "Vigentes hoy", "Firmas", "Max cuotas activas", "Conectores", "Emisores"]
        + grupos_cols
        + evento_names
        + ["Motivos generales"]
        + (["Motivos eventos"] if evento_names else [])
    )

    ws = wb.create_sheet("DASHBOARD_VENDEDORES")
    _write_header_row(ws, dynamic_cols, C["naranja"])

    rows: list[dict] = []
    for d in sorted(dashboards, key=lambda x: x.seller_name):
        row: dict = {
            "Seller":             d.seller_name,
            "Seller ID":          d.seller_id,
            "Tarjetas totales":   d.totales,
            "Tarjetas activas":   d.activas,
            "Tarjetas inactivas": d.inactivas,
            "Vigentes hoy":       d.vigentes_hoy,
            "Firmas":             ", ".join(d.firmas),
            "Max cuotas activas": d.max_cuotas_activas,
            "Conectores":         ", ".join(d.conectores),
            "Emisores":           ", ".join(d.emisores),
            "Motivos generales":  " | ".join(
                m for g in grupos_cols if g in d.grupos for m in d.grupos[g].motivos
            ),
        }
        for col_name in grupos_cols:
            grupo = d.grupos.get(col_name)
            estado = grupo.estado if grupo else "No configurado"
            row[col_name] = "Ok" if estado == "Ok (vigente)" else estado
        for nombre in evento_names:
            row[nombre] = evento_maps[nombre].get(d.seller_id, "No configurado")
        row["Motivos eventos"] = " | ".join(
            f"[{nombre}] {m}"
            for nombre in evento_names
            for m in evento_motivos_maps[nombre].get(d.seller_id, [])
        )
        rows.append(row)

    _write_data_rows(ws, dynamic_cols, rows,
                     validation_cols=set(grupos_cols),
                     evento_cols=set(evento_names))


def _write_errores_sheet(wb, error_rows: list[dict]):
    ws = wb.create_sheet("ERRORES")
    _write_header_row(ws, ERRORES_COLS, C["rojo"])
    _write_data_rows(ws, ERRORES_COLS, error_rows)


def _write_resumen_sheet(wb, all_rows: list[dict], error_rows: list[dict],
                          elapsed: float, zero_rules: int):
    ws = wb.create_sheet("RESUMEN", 0)
    ws.sheet_view.showGridLines = False

    ok_sellers = len({r["vendedor"] for r in all_rows}) if all_rows else 0
    err_sellers = len(error_rows)
    total_rows = len(all_rows)

    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 40
    ws.column_dimensions["C"].width = 20

    ws.merge_cells("B2:C2")
    _sc(ws, "B2", "VTEX Payment Extractor — Reporte de Ejecución",
        bold=True, size=14, color="1F4E79", align="left")
    ws.row_dimensions[2].height = 26

    ws.merge_cells("B3:C3")
    _sc(ws, "B3", f"Generado: {datetime.now(AR_TZ).strftime('%Y-%m-%d %H:%M:%S')}",
        size=9, color="888888", italic=True, align="left")
    ws.row_dimensions[3].height = 14
    ws.row_dimensions[4].height = 8

    ws.merge_cells("B5:C5")
    _sc(ws, "B5", "Resumen de Ejecución", bold=True, size=11,
        color="FFFFFF", bg="2E75B6", align="center")
    ws.row_dimensions[5].height = 22

    kpis = [
        ("Sellers procesados correctamente", ok_sellers,  "375623" if ok_sellers else None),
        ("Sellers procesados con error",     err_sellers, "C00000" if err_sellers else None),
        ("Sellers sin reglas configuradas",  zero_rules,  None),
        ("Total reglas extraídas",           total_rows,  None),
        ("Tiempo de ejecución",              f"{round(elapsed, 1)}s", None),
    ]
    for i, (label, value, val_color) in enumerate(kpis, 6):
        alt = "D6E4F0" if i % 2 == 0 else "FFFFFF"
        _sc(ws, f"B{i}", label, size=10, bg=alt)
        _sc(ws, f"C{i}", value, bold=True, size=10,
            color=val_color or "000000", bg=alt, align="center")
        ws.row_dimensions[i].height = 18

    # Pie chart
    AUX = 20
    ws[f"H{AUX}"].value = "Estado"
    ws[f"I{AUX}"].value = "Cantidad"
    ws[f"H{AUX+1}"].value = "Correctamente"
    ws[f"I{AUX+1}"].value = ok_sellers
    ws[f"H{AUX+2}"].value = "Con error"
    ws[f"I{AUX+2}"].value = err_sellers

    total = ok_sellers + err_sellers
    if total > 0:
        pie = PieChart()
        pie.title = "Sellers procesados"
        pie.style = 10
        pie.width = 13
        pie.height = 9
        pie_data = Reference(ws, min_col=9, min_row=AUX + 1, max_row=AUX + 2)
        pie_labels = Reference(ws, min_col=8, min_row=AUX + 1, max_row=AUX + 2)
        pie.add_data(pie_data)
        pie.set_categories(pie_labels)
        dp_ok = DataPoint(idx=0)
        dp_ok.graphicalProperties.solidFill = "375623"
        dp_err = DataPoint(idx=1)
        dp_err.graphicalProperties.solidFill = "C00000"
        pie.series[0].dPt.extend([dp_ok, dp_err])
        ws.add_chart(pie, "E5")


# ── Main export ───────────────────────────────────────────────────────────────

def build_excel(
    all_rows: list[dict],
    dashboards: list[SellerDashboard],
    error_rows: list[dict],
    elapsed: float,
    zero_rules: int = 0,
    grupos_seleccionados: list[str] | None = None,
    evento_resultados: list[dict] | None = None,
) -> bytes:
    """
    Genera el Excel en memoria y retorna los bytes.
    Sheets en orden: RESUMEN, DASHBOARD_VENDEDORES, PAGOS_CONSOLIDADO, ERRORES
    """
    wb = openpyxl.Workbook()
    del wb[wb.sheetnames[0]]

    if all_rows:
        _write_pagos_sheet(wb, all_rows)

    if dashboards:
        _write_dashboard_sheet(wb, dashboards,
                               grupos_seleccionados=grupos_seleccionados,
                               evento_resultados=evento_resultados)

    if error_rows:
        _write_errores_sheet(wb, error_rows)

    _write_resumen_sheet(wb, all_rows, error_rows, elapsed, zero_rules)

    # Reorder sheets
    order = ["RESUMEN", "DASHBOARD_VENDEDORES", "PAGOS_CONSOLIDADO", "ERRORES"]
    existing = [s for s in order if s in wb.sheetnames]
    for target_idx, name in enumerate(existing):
        current_idx = wb.sheetnames.index(name)
        wb.move_sheet(name, offset=target_idx - current_idx)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


EVENTO_COLS = ["Seller", "Seller ID", "Estado evento", "Reglas evento", "Motivos evento"]
COL_WIDTHS.update({
    "Seller": 26, "Seller ID": 26,
    "Estado evento": 22, "Reglas evento": 16, "Motivos evento": 90,
})


def _write_validacion_evento_sheet(wb, results_by_seller: list[dict]):
    ws = wb.create_sheet("VALIDACION_EVENTO")
    _write_header_row(ws, EVENTO_COLS, C["azul"])

    rows: list[dict] = []
    for r in results_by_seller:
        rows.append({
            "Seller":         r.get("seller_name", ""),
            "Seller ID":      r.get("seller_id", ""),
            "Estado evento":  r.get("estado_general", ""),
            "Reglas evento":  r.get("total_rules_evento") or 0,
            "Motivos evento": " | ".join(r.get("motivos") or []),
        })

    for r_idx, row_dict in enumerate(rows, 2):
        base_fill = C["fila_par"] if r_idx % 2 == 0 else None
        for c_idx, col_name in enumerate(EVENTO_COLS, 1):
            val = row_dict.get(col_name, "")
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.border = _BORDE
            if col_name == "Estado evento":
                cell.fill = EVENTO_FILLS.get(val, PatternFill())
                cell.font = EVENTO_FONTS.get(val, C["celda"])
                cell.alignment = C["centro"]
            else:
                cell.font = C["celda"]
                cell.alignment = C["izquierda"]
                if base_fill:
                    cell.fill = base_fill

    if rows:
        ws.auto_filter.ref = ws.dimensions


def _write_resumen_evento_sheet(wb, results_by_seller: list[dict],
                                 all_rows: list[dict], error_rows: list[dict],
                                 evento_nombre: str, elapsed: float):
    ws = wb.create_sheet("RESUMEN")
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 42
    ws.column_dimensions["C"].width = 20

    ws.merge_cells("B2:C2")
    _sc(ws, "B2", f"Validación de Evento: {evento_nombre}",
        bold=True, size=14, color="1F4E79", align="left")
    ws.row_dimensions[2].height = 26
    ws.merge_cells("B3:C3")
    _sc(ws, "B3", f"Generado: {datetime.now(AR_TZ).strftime('%Y-%m-%d %H:%M:%S')}",
        size=9, color="888888", italic=True, align="left")
    ws.row_dimensions[3].height = 14
    ws.row_dimensions[4].height = 8

    ws.merge_cells("B5:C5")
    _sc(ws, "B5", "Resumen de Ejecución", bold=True, size=11,
        color="FFFFFF", bg="2E75B6", align="center")
    ws.row_dimensions[5].height = 22

    ok = sum(1 for r in results_by_seller if r.get("estado_general") == "Ok")
    a_corregir = sum(1 for r in results_by_seller if r.get("estado_general") == "A corregir")
    no_config = sum(1 for r in results_by_seller if r.get("estado_general") == "No configurado")
    total_sellers = len(results_by_seller)

    kpis = [
        ("Sellers OK",                   ok,                    "375623" if ok else None),
        ("Sellers a corregir",           a_corregir,            "C00000" if a_corregir else None),
        ("Sellers no configurados",      no_config,             None),
        ("Sellers con error de API",     len(error_rows),       "BF5700" if error_rows else None),
        ("Total sellers procesados",     total_sellers,         None),
        ("Total reglas extraídas",       len(all_rows),         None),
        ("Tiempo de ejecución",          f"{round(elapsed, 1)}s", None),
    ]
    for i, (label, value, val_color) in enumerate(kpis, 6):
        alt = "D6E4F0" if i % 2 == 0 else "FFFFFF"
        _sc(ws, f"B{i}", label, size=10, bg=alt)
        _sc(ws, f"C{i}", value, bold=True, size=10,
            color=val_color or "000000", bg=alt, align="center")
        ws.row_dimensions[i].height = 18

    # Pie chart
    AUX = 20
    ws[f"H{AUX}"].value = "Estado"
    ws[f"I{AUX}"].value = "Cantidad"
    ws[f"H{AUX+1}"].value = "OK"
    ws[f"I{AUX+1}"].value = ok
    ws[f"H{AUX+2}"].value = "A corregir"
    ws[f"I{AUX+2}"].value = a_corregir
    ws[f"H{AUX+3}"].value = "No configurado"
    ws[f"I{AUX+3}"].value = no_config

    total = ok + a_corregir + no_config
    if total > 0:
        pie = PieChart()
        pie.title = "Estado de sellers"
        pie.style = 10
        pie.width = 14
        pie.height = 10
        pie_data = Reference(ws, min_col=9, min_row=AUX + 1, max_row=AUX + 3)
        pie_labels = Reference(ws, min_col=8, min_row=AUX + 1, max_row=AUX + 3)
        pie.add_data(pie_data)
        pie.set_categories(pie_labels)
        dp_ok = DataPoint(idx=0); dp_ok.graphicalProperties.solidFill = "375623"
        dp_err = DataPoint(idx=1); dp_err.graphicalProperties.solidFill = "C00000"
        dp_nc = DataPoint(idx=2); dp_nc.graphicalProperties.solidFill = "AAAAAA"
        pie.series[0].dPt.extend([dp_ok, dp_err, dp_nc])
        ws.add_chart(pie, "E5")


def build_excel_evento(
    results_by_seller: list[dict],
    evento_nombre: str,
    elapsed: float,
    all_rows: list[dict] | None = None,
    error_rows: list[dict] | None = None,
) -> bytes:
    """
    Excel de validación de evento:
    RESUMEN, VALIDACION_EVENTO, PAGOS_CONSOLIDADO, ERRORES
    """
    all_rows = all_rows or []
    error_rows = error_rows or []

    wb = openpyxl.Workbook()
    del wb[wb.sheetnames[0]]

    _write_validacion_evento_sheet(wb, results_by_seller)

    if all_rows:
        _write_pagos_sheet(wb, all_rows)

    if error_rows:
        _write_errores_sheet(wb, error_rows)

    _write_resumen_evento_sheet(wb, results_by_seller, all_rows, error_rows, evento_nombre, elapsed)

    order = ["RESUMEN", "VALIDACION_EVENTO", "PAGOS_CONSOLIDADO", "ERRORES"]
    existing = [s for s in order if s in wb.sheetnames]
    for target_idx, name in enumerate(existing):
        current_idx = wb.sheetnames.index(name)
        wb.move_sheet(name, offset=target_idx - current_idx)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
