"""Fechas de PAGOS_CONSOLIDADO: siempre en hora argentina (GMT-3)."""
import io
from datetime import datetime, timezone

import openpyxl
import pytest

from app.modules.crud_medios import excel_export
from app.modules.crud_medios.excel_export import PAGOS_COLS, _write_pagos_sheet


def _exportar(fila: dict):
    wb = openpyxl.Workbook()
    _write_pagos_sheet(wb, [fila])
    buf = io.BytesIO()
    wb.save(buf)
    ws = openpyxl.load_workbook(io.BytesIO(buf.getvalue()))["PAGOS_CONSOLIDADO"]
    return [ws.cell(row=2, column=PAGOS_COLS.index(c) + 1) for c in ("fecha_inicio", "fecha_fin")]


@pytest.mark.parametrize("cruda, esperada", [
    ("2026-12-01T03:00:00Z", datetime(2026, 12, 1, 0, 0)),
    ("2026-12-01T00:00:00Z", datetime(2026, 11, 30, 21, 0)),
    ("2026-12-01T02:59:59+00:00", datetime(2026, 11, 30, 23, 59, 59)),
    ("2026-12-01T02:59:59.999Z", datetime(2026, 11, 30, 23, 59, 59)),
    ("2026-12-01T00:00:00-03:00", datetime(2026, 12, 1, 0, 0)),
    ("2026-12-01T00:00:00", datetime(2026, 12, 1, 0, 0)),  # sin zona: ya es hora argentina
])
def test_fechas_en_hora_argentina(cruda, esperada):
    fila = {"fecha_inicio": cruda, "fecha_fin": cruda}
    for celda in _exportar(fila):
        assert celda.value == esperada
        assert celda.number_format == "dd/mm/yyyy hh:mm:ss"
    assert fila == {"fecha_inicio": cruda, "fecha_fin": cruda}


def test_sin_fecha_vacio_y_fecha_invalida_conserva_el_texto():
    inicio, fin = _exportar({"fecha_inicio": "", "fecha_fin": "sin-formato"})
    assert inicio.value is None
    assert fin.value == "sin-formato"


def test_generado_del_resumen_en_hora_argentina(monkeypatch):
    class RelojFijo(datetime):
        @classmethod
        def now(cls, tz=None):
            ahora = datetime(2026, 12, 2, 1, 30, tzinfo=timezone.utc)
            return ahora.astimezone(tz) if tz else ahora.replace(tzinfo=None)

    monkeypatch.setattr(excel_export, "datetime", RelojFijo)
    for escribir, args in (
        (excel_export._write_resumen_sheet, ([], [], 1.0, 0)),
        (excel_export._write_resumen_evento_sheet, ({}, [], [], "Evento", 1.0)),
    ):
        wb = openpyxl.Workbook()
        escribir(wb, *args)
        assert "2026-12-01 22:30:00" in wb["RESUMEN"]["B3"].value
