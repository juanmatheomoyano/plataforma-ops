"""Estados de cuotas, eventos superpuestos y formato del Excel (acuerdos de la mesa de trabajo)."""
import io
from datetime import datetime

import openpyxl
import pytest

from app.modules.crud_medios import service
from app.modules.crud_medios.excel_export import build_excel
from app.modules.crud_medios.schemas import EventoConfig
from app.modules.crud_medios.service import (
    _LC,
    AR_TZ,
    _is_vigente,
    build_seller_dashboard,
    check_1pago_group,
    check_cuota_group,
    completar_motivos_eventos,
    evaluate_evento_seller,
)

SEIS = frozenset({1, 3, 6})
PROG = "No (no comenzó)"


def regla(ps="2", level="classic", cuotas="1,3,6", **kw):
    return {
        "nombre_regla": f"{ps}-{level}", "id_sistema_pago": ps, "nivel_tarjeta": level,
        "cuotas_disponibles": cuotas, "habilitada": "Sí", "vigente_hoy": "Sí",
        "conector": "payway", "interes_externo": "False", "valor_minimo_cuota": "1",
        "fecha_inicio": "", "fecha_fin": "", **kw,
    }


def grupo(**kw):
    return [regla(ps, level, **kw) for ps in ("2", "4") for level in _LC]


def seis(rules):
    return check_cuota_group(rules, _LC, SEIS, "6c")


# ── 6 cuotas ─────────────────────────────────────────────────────────────────

def test_seis_vigentes_ok():
    assert seis(grupo()) == ("Ok (vigente)", [])


def test_seis_programadas_a_corregir_con_fecha():
    estado, motivos = seis(grupo(vigente_hoy=PROG, fecha_inicio="2026-12-20T03:00:00Z"))
    assert estado == "A corregir"
    assert "20/12/2026 00:00" in motivos[0]


@pytest.mark.parametrize("kw", [
    {"habilitada": "No", "vigente_hoy": "No (deshabilitada)"},
    {"vigente_hoy": "No (vencida)"},
])
def test_seis_inactivas_o_vencidas_no_configurado(kw):
    assert seis(grupo(**kw)) == ("No configurado", [])


def test_seis_level_inactivo_cuenta_como_faltante():
    rules = grupo()
    for r in rules:
        if r["nivel_tarjeta"] == "gold":
            r.update(habilitada="No", vigente_hoy="No (deshabilitada)")
    estado, motivos = seis(rules)
    assert estado == "A corregir"
    assert all("gold" in m for m in motivos) and len(motivos) == 2


# ── 1 pago ───────────────────────────────────────────────────────────────────

def un_pago(**kw):
    return [regla("2", "", "1", **kw), regla("4", "", "1", **kw), regla("10", "", None, **kw)]


def test_1pago_ok():
    assert check_1pago_group(un_pago()) == ("Ok (vigente)", [])


def test_1pago_inactivas_no_configurado():
    assert check_1pago_group(un_pago(habilitada="No"))[0] == "No configurado"


def test_1pago_programadas_a_corregir():
    estado, motivos = check_1pago_group(un_pago(vigente_hoy=PROG))
    assert estado == "A corregir"
    assert len(motivos) == 3 and all("programada" in m for m in motivos)


def test_1pago_obsoletas_con_level():
    estado, motivos = check_1pago_group(un_pago() + [regla("2", "gold", "1")])
    assert estado == "A corregir" and "obsoletas" in motivos[0]


# ── Vigencia en hora argentina ───────────────────────────────────────────────

@pytest.mark.parametrize("ahora,esperado", [
    (datetime(2026, 11, 27, 22, 0, tzinfo=AR_TZ), "Sí"),   # en UTC ya es 28/11
    (datetime(2026, 11, 26, 22, 0, tzinfo=AR_TZ), PROG),    # en UTC ya es 27/11
    (datetime(2026, 11, 28, 0, 0, tzinfo=AR_TZ), "No (vencida)"),
])
def test_vigencia_usa_hora_argentina(monkeypatch, ahora, esperado):
    class _Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            return ahora.astimezone(tz)

    monkeypatch.setattr(service, "datetime", _Reloj)
    assert _is_vigente("2026-11-27T03:00:00Z", "2026-11-28T02:59:00Z") == esperado


# ── Eventos superpuestos ─────────────────────────────────────────────────────

INI = "2026-11-27T00:00:00"
FIN_BF = "2026-11-27T23:59:00"
FIN_EXT = "2026-11-30T23:59:00"


def evento(fin, max_cuota=24):
    cuotas = [c for c in (9, 12, 18, 24) if c <= max_cuota]
    return EventoConfig(
        nombre="E", cuotas_requeridas=cuotas, max_cuota=max_cuota, fecha_ini_art=INI, fecha_fin_art=fin
    )


def ventana(ini, fin):
    return tuple(datetime.fromisoformat(d).replace(tzinfo=AR_TZ) for d in (ini, fin))


def reglas_evento(fin, ini=INI, cuotas="9,12,18,24"):
    return grupo(fecha_inicio=ini, fecha_fin=fin, cuotas=cuotas)


def evaluar(rules):
    """Estados en (Black Friday, Black Friday extendido)."""
    bf, ext = ventana(INI, FIN_BF), ventana(INI, FIN_EXT)
    return (
        evaluate_evento_seller(rules, evento(FIN_BF), [ext])[0],
        evaluate_evento_seller(rules, evento(FIN_EXT), [bf])[0],
    )


def test_evento_solo_uno_configurado():
    assert evaluar(reglas_evento(FIN_BF)) == ("Ok", "No configurado")
    assert evaluar(reglas_evento(FIN_EXT)) == ("No configurado", "Ok")


def test_evento_ambos_y_ninguno():
    assert evaluar(reglas_evento(FIN_BF) + reglas_evento(FIN_EXT)) == ("Ok", "Ok")
    assert evaluar(grupo()) == ("No configurado", "No configurado")


def test_evento_un_minuto_tarde_es_error_solo_en_el_suyo():
    assert evaluar(reglas_evento(FIN_BF, ini="2026-11-27T00:01:00")) == ("A corregir", "No configurado")


def test_evento_regla_de_mes_entero_no_genera_falso_nivel():
    mes = regla("2", "electron-x", "9,12,18,24", fecha_inicio="2026-11-01T00:00:00", fecha_fin=FIN_EXT)
    mes["nivel_tarjeta"] = "gold"
    mes["conector"] = "otro"
    solo_classic = [r for r in reglas_evento(FIN_BF) if r["nivel_tarjeta"] == "classic"]
    assert evaluate_evento_seller(solo_classic + [mes], evento(FIN_BF))[0] == "Ok"


def test_evento_promo_larga_que_vence_cerca_no_es_error():
    # Promo larga (desde el 01/10) que vence 2 días después del evento, como la de diciembre
    promo = reglas_evento("2026-11-29T23:59:00", ini="2026-10-01T00:00:00")
    assert evaluate_evento_seller(reglas_evento(FIN_BF) + promo, evento(FIN_BF))[0] == "Ok"
    assert evaluate_evento_seller(promo, evento(FIN_BF))[0] == "No configurado"


def test_evento_regla_que_arranca_cerca_sigue_siendo_error():
    tarde = reglas_evento("2026-11-28T23:59:00", ini="2026-11-25T00:00:00")
    estado, motivos, _ = evaluate_evento_seller(tarde, evento(FIN_BF))
    assert estado == "A corregir" and "inicio incorrecto" in motivos[0]


def test_evento_solo_con_cuotas_de_mas_es_a_corregir():
    solo_24 = reglas_evento(FIN_BF, cuotas="24")
    estado, motivos, _ = evaluate_evento_seller(solo_24, evento(FIN_BF, 18))
    assert estado == "A corregir" and "máximo" in motivos[0]


def test_evento_regla_sin_level_avisa_que_falta_declararlo():
    rules = [r for r in reglas_evento(FIN_BF) if r["id_sistema_pago"] == "2"]
    sin_level = dict(rules[0], id_sistema_pago="4", nivel_tarjeta="")
    estado, motivos, _ = evaluate_evento_seller(rules + [sin_level], evento(FIN_BF))
    assert estado == "A corregir" and "no tienen level declarado" in motivos[0]


def test_evento_supera_maximo():
    estado, motivos, _ = evaluate_evento_seller(reglas_evento(FIN_BF), evento(FIN_BF, 12))
    assert estado == "A corregir" and "máximo" in motivos[0]


def test_export_completa_motivos_que_la_app_vieja_no_manda():
    tarde = reglas_evento(FIN_BF, ini="2026-11-27T00:01:00")
    resultados = [{
        "nombre": "E",
        "result_map": {"s1": "A corregir", "s2": "A corregir", "s3": "Ok"},
        "motivos_map": {"s2": ["motivo que mandó la app"]},
    }]
    reglas = {"s1": tarde, "s2": tarde, "s3": reglas_evento(FIN_BF)}
    n = completar_motivos_eventos(resultados, reglas, {"E": (evento(FIN_BF), [])})
    motivos = resultados[0]["motivos_map"]
    assert n == 1
    assert "inicio incorrecto" in motivos["s1"][0]
    assert motivos["s2"] == ["motivo que mandó la app"]
    assert "s3" not in motivos


def test_export_sin_evento_en_la_base_no_inventa_motivos():
    resultados = [{"nombre": "Borrado", "result_map": {"s1": "A corregir"}}]
    assert completar_motivos_eventos(resultados, {"s1": grupo()}, {}) == 0
    assert resultados[0].get("motivos_map", {}) == {}


# ── Excel ────────────────────────────────────────────────────────────────────

def test_excel_numeros_y_motivos_separados():
    rules = [
        {**r, "sistema_pago": "Visa", "emisor": "x", "max_cuotas": 6, "vendedor": "S"}
        for r in grupo(conector="otro")
    ]
    xlsx = build_excel(
        rules, [build_seller_dashboard("s1", "Seller", rules)], [], 1.0,
        grupos_seleccionados=["Tarjetas en 6 cuotas", "Tarjetas en 24 cuotas"],
        evento_resultados=[{"nombre": "BF", "result_map": {"s1": "A corregir"}, "motivos_map": {"s1": ["fecha"]}}],
    )
    ws = openpyxl.load_workbook(io.BytesIO(xlsx))["DASHBOARD_VENDEDORES"]
    fila = dict(zip(*[[c.value for c in row] for row in ws.iter_rows()], strict=True))
    assert fila["Tarjetas totales"] == 12 and fila["Max cuotas activas"] == 6
    assert fila["Motivos eventos"] == "[BF] fecha"
    assert "conector" in fila["Motivos generales"] and "[BF]" not in fila["Motivos generales"]
    assert "Tarjetas en 24 cuotas" not in fila and "Motivo" not in fila
