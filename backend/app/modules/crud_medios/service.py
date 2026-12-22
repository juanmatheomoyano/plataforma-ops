"""
CRUD Medios de Pago — service layer.
Migrado desde crud_medios_de_pago_v6.py con lógica de filtros y fechas preservada.
"""
import asyncio
import logging
import uuid
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.eventos.models import Evento
from app.modules.sellers.models import Seller
from app.modules.sellers.service import get_decrypted_credentials

from . import vtex_client
from .models import CrudOperation, CrudOperationRow
from .schemas import (
    AcreateRequest,
    CrudRequest,
    CrudResponse,
    CrudRowOut,
    EventoConfig,
    EventoValidateRequest,
    EventoValidateResponse,
    FiltrosRequest,
    GrupoDashboard,
    SellerDashboard,
    SellerEventoResult,
    UpdateRequest,
)

logger = logging.getLogger(__name__)

# Argentina = UTC-3
AR_TZ = timezone(timedelta(hours=-3))

PAYMENT_SYSTEMS_MAP = {
    "visa":       {"id": 2,  "name": "Visa"},
    "mastercard": {"id": 4,  "name": "Mastercard"},
    "electron":   {"id": 10, "name": "Visa Electron"},
}

# Samsung sellers usan la cuenta baproar pero con condition y affiliationId propios.
# seller_id en la DB → config de cómo llamar a la API de VTEX.
_SAMSUNG_CONFIG: dict[str, dict] = {
    "samsungar": {
        "vtex_account": "baproar",
        "condition_id": "2",
        "aff_id": "e6ddbbea-dda9-4382-ba0e-b991ae315d80",
        "antifraud_aff_id": "d31729c1-6cac-4dc2-aa45-f7f4cff36e92",
        "antifraud_impl": "Vtex.PaymentGateway.Antifraud.Provider.AntifraudProviderConnector_Koin-Antifraud",
        "conn_impl": "Vtex.PaymentGateway.Connectors.PaymentProvider.PaymentProviderConnector_paywaypartnerar-payway-v0",
    },
    "samsungarvisuar": {
        "vtex_account": "baproar",
        "condition_id": "3",
        "aff_id": "4e36541e-f893-430b-b067-81be2756769d",
        "antifraud_aff_id": "d31729c1-6cac-4dc2-aa45-f7f4cff36e92",
        "antifraud_impl": "Vtex.PaymentGateway.Antifraud.Provider.AntifraudProviderConnector_Koin-Antifraud",
        "conn_impl": "Vtex.PaymentGateway.Connectors.PaymentProvider.PaymentProviderConnector_paywaypartnerar-payway-v0",
    },
}


# ── Date/time normalization ────────────────────────────────────────────────────

def _normalize_to_ar(dt_str: str | None) -> datetime | None:
    """
    Convierte strings de fecha VTEX a datetime en hora Argentina.
    Preserva la lógica crítica del script:
      - T00:00:00 sin Z → hora local AR (medianoche AR)
      - T03:00:00Z con Z → UTC → equivale a medianoche AR
    """
    if not dt_str:
        return None
    try:
        s = dt_str.strip()
        if s.endswith("Z"):
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        elif "+" in s[10:] or (s.count("-") > 2):
            dt = datetime.fromisoformat(s)
        else:
            dt = datetime.fromisoformat(s).replace(tzinfo=AR_TZ)
        return dt.astimezone(AR_TZ)
    except (ValueError, TypeError):
        return None


def _parse_date(date_str: str | None) -> datetime | None:
    """YYYY-MM-DD → medianoche AR."""
    if not date_str:
        return None
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d")
        return d.replace(tzinfo=AR_TZ)
    except ValueError:
        return None


def _parse_time(t_str: str | None) -> time | None:
    if not t_str:
        return None
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            return datetime.strptime(t_str.strip(), fmt).time()
        except ValueError:
            continue
    return None


def _rule_time(rule: dict, field: str) -> time | None:
    val = rule.get(field)
    if not val:
        return None
    return _parse_time(str(val))


def _compare_time(rule_t: time | None, filter_t: time | None, mode: str) -> bool:
    if filter_t is None:
        return True
    if rule_t is None:
        return False
    if mode == "exclude":
        return rule_t != filter_t
    # "include" and default = exact match
    return rule_t == filter_t


def _build_installments(cuotas: list[int]) -> list[dict]:
    return [
        {"quantity": q, "value": 0.0, "interestRate": 0.0, "interestTax": 0.0}
        for q in sorted(cuotas)
    ]


def _extract_connector(rules: list[dict]) -> tuple[str | None, str | None, str | None]:
    """
    Extrae connector.implementation, connector.affiliationId e issuer.name
    de la primera regla del seller que tenga ambos campos completos.
    Replica la lógica de extract_connector del script v6.
    """
    for r in rules:
        conn = r.get("connector") or {}
        if conn.get("implementation") and conn.get("affiliationId"):
            issuer = (r.get("issuer") or {}).get(
                "name", "banco de la provincia de buenos aires"
            )
            return conn["implementation"], conn["affiliationId"], issuer
    return None, None, None


# ── Payment validation constants ─────────────────────────────────────────────

# Maps short connector key (lowercase) → canonical short name
CONNECTOR_ALIASES: dict[str, str] = {
    "paymentprovider_paywaypartnerar-payway-v0": "payway",
}

VALID_CONNECTORS = {"payway", "promissory"}
REQUIRED_FIRMAS = {"2": "Visa", "4": "Mastercard"}

_L1 = frozenset({"electron", "business", "corporate t", "premier", "purchasing"})
_LC = frozenset({"classic", "gold", "gold/prem", "platinum", "black", "signature"})

# Solo las cuotas permanentes. Las de 9 a 24 son acciones puntuales: se validan con un evento.
CUOTA_CONFIGS: list[tuple[str, frozenset, frozenset]] = [
    ("Tarjetas en 1 pago",    _L1, frozenset({1})),
    ("Tarjetas en 6 cuotas",  _LC, frozenset({1, 3, 6})),
]


def _parse_connector_short(impl: str) -> str:
    if not impl:
        return ""
    parts = impl.split(".")
    name = parts[-1].replace("Connector", "") if parts else impl
    return name.strip()


def _normalize_connector(conn: str) -> str:
    if not conn:
        return conn
    return CONNECTOR_ALIASES.get(conn.lower().strip(), conn.lower().strip())


VIGENTE = "Sí"
PROGRAMADA = "No (no comenzó)"


def _is_vigente(begin_date: str | None, end_date: str | None) -> str:
    ahora = datetime.now(AR_TZ)
    inicio = _normalize_to_ar(begin_date)
    fin = _normalize_to_ar(end_date)
    if (begin_date and inicio is None) or (end_date and fin is None):
        return "Sin fecha"
    if inicio and ahora < inicio:
        return PROGRAMADA
    if fin and ahora > fin:
        return "No (vencida)"
    return VIGENTE


def parse_rule_enriched(seller_id: str, seller_name: str, rule: dict) -> dict:
    """
    Convierte una regla VTEX raw en un dict enriquecido con todos los campos
    necesarios para validación y exportación. Fiel al parse_rule del script v3.5.
    """
    installment_opts = rule.get("installmentOptions") or {}
    installments = installment_opts.get("installments") or []
    quantities = sorted([i.get("quantity", 0) for i in installments if i.get("quantity")])
    max_cuotas = max(quantities) if quantities else None
    cuotas_lista = ",".join(str(q) for q in quantities) if quantities else None
    tiene_interes = any(
        (i.get("interestRate") or 0) > 0 or (i.get("interestTax") or 0) > 0
        for i in installments
    )
    canales = rule.get("salesChannels") or []
    sc_ids = ",".join(str(sc.get("id", "")) for sc in canales)
    impl = (rule.get("connector") or {}).get("implementation") or ""
    begin_date = rule.get("beginDate") or ""
    end_date = rule.get("endDate") or ""
    af_impl = (rule.get("antifraud") or {}).get("implementation") or ""
    # Extraer nombre corto del antifraud, e.g. "Koin-Antifraud" de "...Connector_Koin-Antifraud"
    antifraud_nombre = af_impl.split("_")[-1] if af_impl else "No"

    _habilitada = bool(rule.get("enabled"))
    _vigente_raw = _is_vigente(begin_date or None, end_date or None)
    # Una regla deshabilitada nunca cuenta como vigente aunque esté en rango de fechas
    _vigente_hoy = _vigente_raw if _habilitada else (
        "No (deshabilitada)" if _vigente_raw == "Sí" else _vigente_raw
    )

    return {
        "vendedor":               seller_name,
        "cuenta":                 seller_id,
        "id_regla":               str(rule.get("id", "")),
        "nombre_regla":           rule.get("name", ""),
        "id_sistema_pago":        str((rule.get("paymentSystem") or {}).get("id", "")),
        "sistema_pago":           (rule.get("paymentSystem") or {}).get("name", "") or "",
        "nivel_tarjeta":          (rule.get("cardLevel") or {}).get("name", "") or "",
        "cobrand":                (rule.get("cobrand") or {}).get("name", "") or "",
        "emisor":                 (rule.get("issuer") or {}).get("name", "") or "",
        "conector":               _normalize_connector(_parse_connector_short(impl)),
        "conector_completo":      impl,
        "id_afiliacion":          (rule.get("connector") or {}).get("affiliationId", "") or "",
        "habilitada":             "Sí" if _habilitada else "No",
        "es_default":             str(rule.get("isDefault", "")),
        "vigente_hoy":            _vigente_hoy,
        "max_cuotas":             max_cuotas,
        "cuotas_disponibles":     cuotas_lista,
        "tiene_interes":          "Sí" if tiene_interes else "No",
        "valor_minimo_cuota":     str(installment_opts.get("minimumInstallmentValue", "") or ""),
        "fecha_inicio":           begin_date,
        "fecha_fin":              end_date,
        "es_self_autorizado":     str(rule.get("isSelfAuthorized", "")),
        "requiere_autenticacion": str(rule.get("requiresAuthentication", "")),
        "servicio_cuotas":        str(rule.get("installmentsService", "")),
        "interes_externo":        str(rule.get("externalInterest", "")),
        "valor_minimo":           str(rule.get("minimumValue", "") or ""),
        "canales_venta":          sc_ids,
        "pais":                   (rule.get("country") or {}).get("isoCode", "") or "",
        "antifraude":             antifraud_nombre,
    }


def _parse_cuotas_set_str(s: str | None) -> frozenset:
    if not s or str(s).strip() in ("", "None"):
        return frozenset()
    try:
        return frozenset(int(x.strip()) for x in str(s).split(",") if x.strip().isdigit())
    except Exception:
        return frozenset()


def _is_interes_externo_val(v) -> bool:
    if v is None:
        return False
    return str(v).strip().lower() not in ("", "none", "false", "0")


def _valor_min_invalido_val(v) -> bool:
    s = str(v).strip()
    if s in ("", "none", "nan"):
        return False
    try:
        return float(s) != 1.0
    except ValueError:
        return True


def _inicio_programado(rules: list[dict]) -> str:
    """Texto con el primer inicio de un conjunto de reglas programadas."""
    inicios = [d for r in rules if (d := _normalize_to_ar(r.get("fecha_inicio")))]
    if not inicios:
        return "programada, todavía no vigente"
    return f"programada, todavía no vigente (inicia {min(inicios).strftime('%d/%m/%Y %H:%M')})"


def check_1pago_group(rules: list[dict]) -> tuple[str, list[str]]:
    """
    Validación específica para "Tarjetas en 1 pago" (nuevo manual VTEX).

    Las reglas deshabilitadas o vencidas se tratan como si no existieran.

    OK si el seller cumple:
      1) Tiene las 3 reglas habilitadas y vigentes:
         - Visa (PS 2) con cuotas={1} y sin cardLevel
         - Mastercard (PS 4) con cuotas={1} y sin cardLevel
         - Visa Electron (PS 10) — no informa cuotas ni level, solo tiene que existir
      2) NO conviven reglas obsoletas de 1 cuota con level
         (Visa o Master con cuotas={1} y cardLevel no vacío deben eliminarse
          porque el nuevo manual manda 1 pago sin level).
    """
    def _ps(r: dict) -> str:
        return str(r.get("id_sistema_pago", "")).strip()

    def _level(r: dict) -> str:
        return (r.get("nivel_tarjeta") or "").strip()

    def _cuotas_1(r: dict) -> bool:
        return _parse_cuotas_set_str(r.get("cuotas_disponibles")) == frozenset({1})

    enabled = [r for r in rules if r.get("habilitada") == "Sí" and _ps(r) in {"2", "4", "10"}]
    vigentes = [r for r in enabled if r.get("vigente_hoy") == VIGENTE]
    programadas = [r for r in enabled if r.get("vigente_hoy") == PROGRAMADA]
    if not vigentes and not programadas:
        return "No configurado", []

    def _es_1pago(r: dict, ps: str) -> bool:
        return _ps(r) == ps and (ps == "10" or (not _level(r) and _cuotas_1(r)))

    motivos: list[str] = []
    for ps, falta in (
        ("2", "Visa: falta regla habilitada con cuota 1 y sin level"),
        ("4", "Mastercard: falta regla habilitada con cuota 1 y sin level"),
        ("10", "Visa Electron: falta regla habilitada"),
    ):
        if any(_es_1pago(r, ps) for r in vigentes):
            continue
        futuras = [r for r in programadas if _es_1pago(r, ps)]
        motivos.append(f"{falta.split(':')[0]}: {_inicio_programado(futuras)}" if futuras else falta)

    for ps, nombre in REQUIRED_FIRMAS.items():
        obsoletas = sorted({_level(r) for r in vigentes if _ps(r) == ps and _level(r) and _cuotas_1(r)})
        if obsoletas:
            motivos.append(f"{nombre}: reglas obsoletas de 1 cuota con level (eliminar): {obsoletas}")

    return ("A corregir", motivos) if motivos else ("Ok (vigente)", [])


def check_cuota_group(
    rules: list[dict],
    target_levels: frozenset,
    expected: frozenset,
    col_name: str,
) -> tuple[str, list[str]]:
    """
    Evalúa el estado del grupo de cuotas para un seller a partir de TODAS sus reglas.

    - Deshabilitadas o vencidas: no cuentan, como si no existieran.
    - Solo programadas a futuro: "A corregir" (estas cuotas deben estar siempre vigentes).
    - "Ok (vigente)" es el único Ok. El valor se mantiene por las apps ya instaladas.
    """
    habilitadas = [
        r for r in rules
        if r.get("nivel_tarjeta", "").lower().strip() in target_levels
        and r.get("habilitada") == "Sí"
        and _parse_cuotas_set_str(r.get("cuotas_disponibles")) == expected
    ]
    vigentes = [r for r in habilitadas if r.get("vigente_hoy") == VIGENTE]
    if not vigentes:
        programadas = [r for r in habilitadas if r.get("vigente_hoy") == PROGRAMADA]
        if programadas:
            return "A corregir", [f"[{col_name}] {_inicio_programado(programadas)}"]
        return "No configurado", []

    motivos: list[str] = []

    for firma_id, firma_name in REQUIRED_FIRMAS.items():
        covered = {
            r.get("nivel_tarjeta", "").lower().strip() for r in vigentes
            if str(r.get("id_sistema_pago", "")).strip() == firma_id
        }
        if not covered:
            motivos.append(f"falta firma {firma_name} (id {firma_id})")
        elif missing := target_levels - covered:
            motivos.append(f"{firma_name}: levels faltantes: {sorted(missing)}")

    bad_conn = [r for r in vigentes if r.get("conector", "").lower().strip() not in VALID_CONNECTORS]
    if bad_conn:
        bad_names = sorted({r.get("conector", "") for r in bad_conn if r.get("conector")})
        motivos.append(f"conector inválido: {bad_names if bad_names else ['(vacío)']}")

    if any(_is_interes_externo_val(r.get("interes_externo")) for r in vigentes):
        motivos.append("interes_externo debe ser False")

    bad_min = [r for r in vigentes if _valor_min_invalido_val(r.get("valor_minimo_cuota"))]
    if bad_min:
        vals = sorted({str(r.get("valor_minimo_cuota", "")) for r in bad_min if r.get("valor_minimo_cuota")})
        motivos.append(f"valor_minimo_cuota debe ser 1 (encontrado: {vals})")

    if motivos:
        return "A corregir", [f"[{col_name}] {m}" for m in motivos]
    return "Ok (vigente)", []


def build_seller_dashboard(
    seller_id: str, seller_name: str, rules_enriched: list[dict]
) -> SellerDashboard:
    """
    Construye el dashboard de validación para un seller a partir de sus reglas enriquecidas.
    Fiel a build_dashboard del script v3.5.
    """
    active = [r for r in rules_enriched if r.get("habilitada") == "Sí"]
    activas = len(active)
    inactivas = len(rules_enriched) - activas
    vigentes = sum(1 for r in rules_enriched if r.get("vigente_hoy") == "Sí" and r.get("habilitada") == "Sí")

    sistemas = sorted({r["sistema_pago"] for r in rules_enriched if r.get("sistema_pago")})
    conectores = sorted({r["conector"] for r in rules_enriched if r.get("conector")})
    emisores = sorted({r["emisor"] for r in rules_enriched if r.get("emisor")})

    vigentes_active = [r for r in active if r.get("vigente_hoy") == "Sí"]
    max_c_vals = [r["max_cuotas"] for r in vigentes_active if r.get("max_cuotas") is not None]
    max_cuotas_activas = int(max(max_c_vals)) if max_c_vals else 0

    grupos: dict[str, GrupoDashboard] = {}
    all_motivos: list[str] = []
    for col_name, target_levels, expected in CUOTA_CONFIGS:
        # "Tarjetas en 1 pago" tiene reglas específicas del nuevo manual VTEX
        # (Visa/Master 1 cuota sin level + Visa Electron debito)
        if col_name == "Tarjetas en 1 pago":
            estado, motivos = check_1pago_group(rules_enriched)
        else:
            estado, motivos = check_cuota_group(rules_enriched, target_levels, expected, col_name)
        grupos[col_name] = GrupoDashboard(estado=estado, motivos=motivos)
        all_motivos.extend(motivos)

    return SellerDashboard(
        seller_id=seller_id,
        seller_name=seller_name,
        totales=len(rules_enriched),
        activas=activas,
        inactivas=inactivas,
        vigentes_hoy=vigentes,
        firmas=sistemas,
        max_cuotas_activas=max_cuotas_activas,
        conectores=conectores,
        emisores=emisores,
        grupos=grupos,
        motivos_all=" | ".join(all_motivos),
    )


# ── Core filter ───────────────────────────────────────────────────────────────

def matches_filters(rule: dict, filtros: FiltrosRequest) -> bool:  # noqa: C901
    """
    Migración directa de matches_filters del script v6.
    Preserva: normalización AR, exclusión por fecha nula, modes include/exclude.
    """
    # ── estado ─────────────────────────────────────────────────────────────
    if filtros.estado != "todos":
        rule_enabled = rule.get("enabled", rule.get("status") in ("Active", "active", True))
        if isinstance(rule_enabled, str):
            rule_enabled = rule_enabled.lower() in ("active", "true", "1", "enabled")
        want_active = filtros.estado == "activo"
        if bool(rule_enabled) != want_active:
            return False

    # ── nombre ─────────────────────────────────────────────────────────────
    if filtros.nombre:
        if filtros.nombre.lower() not in (rule.get("name") or "").lower():
            return False

    # ── connector ──────────────────────────────────────────────────────────
    if filtros.connector:
        conn_impl = ((rule.get("connector") or {}).get("implementation") or "").lower()
        if filtros.connector.lower() not in conn_impl:
            return False

    # ── brands — match por paymentSystem.id (alineado con script v6) ───────
    if filtros.brands:
        ps_id = (rule.get("paymentSystem") or {}).get("id")
        ids = [
            PAYMENT_SYSTEMS_MAP[b.lower()]["id"]
            for b in filtros.brands
            if b.lower() in PAYMENT_SYSTEMS_MAP
        ]
        if ps_id not in ids:
            return False

    # ── levels — match por cardLevel.name (string, alineado con script v6) ─
    # Sentinel "__no_level__" representa reglas sin cardLevel (o cardLevel vacío).
    if filtros.levels:
        card_level = rule.get("cardLevel")
        rule_lv = (card_level.get("name") or "").strip().lower() if isinstance(card_level, dict) else ""
        filter_set = {lv.strip().lower() for lv in filtros.levels}
        if rule_lv == "":
            in_list = "__no_level__" in filter_set
        else:
            in_list = rule_lv in filter_set
        if filtros.levels_mode == "include" and not in_list:
            return False
        if filtros.levels_mode == "exclude" and in_list:
            return False

    # ── cuotas — usa installmentOptions.installments[].quantity ───────────
    if filtros.cuotas:
        inst_opts = rule.get("installmentOptions") or {}
        inst_list = inst_opts.get("installments") or []
        if inst_list:
            rule_set = {
                int(i["quantity"])
                for i in inst_list
                if isinstance(i, dict) and i.get("quantity") is not None
            }
        else:
            raw = rule.get("installments")
            if isinstance(raw, list):
                rule_set = {int(i["count"]) if isinstance(i, dict) else int(i) for i in raw if i is not None}
            elif raw is not None:
                rule_set = {int(raw)}
            else:
                rule_set = set()

        filtro_set = set(filtros.cuotas)
        if filtros.cuotas_mode == "exacta":
            if rule_set != filtro_set:
                return False
        else:  # contiene
            if not (rule_set & filtro_set):
                return False

    # ── fechas ─────────────────────────────────────────────────────────────
    date_filter_active = filtros.fecha_mode != "todos"

    if filtros.fecha_mode == "sin_fecha":
        if rule.get("beginDate") or rule.get("endDate"):
            return False
        return True

    if date_filter_active:
        rule_begin = _normalize_to_ar(rule.get("beginDate"))
        rule_end = _normalize_to_ar(rule.get("endDate"))

        if rule_begin is None and rule_end is None:
            return False

        if filtros.fecha_mode == "entre":
            ini = _parse_date(filtros.fecha_ini_date) or _normalize_to_ar(filtros.fecha_ini)
            fin = _parse_date(filtros.fecha_fin_date) or _normalize_to_ar(filtros.fecha_fin)
            # fecha_fin como fecha sola llega como medianoche; extender al final del día
            if fin and filtros.fecha_fin_date:
                fin = fin.replace(hour=23, minute=59, second=59)
            # fecha_ini filtra por beginDate >= ini; fecha_fin filtra por endDate <= fin
            if ini and (not rule_begin or rule_begin < ini):
                return False
            if fin and (not rule_end or rule_end > fin):
                return False

    # ── horarios ───────────────────────────────────────────────────────────
    if filtros.horario_ini:
        t_filter = _parse_time(filtros.horario_ini)
        t_rule = _rule_time(rule, "beginTime")
        if not _compare_time(t_rule, t_filter, filtros.horario_ini_mode):
            return False

    if filtros.horario_fin:
        t_filter = _parse_time(filtros.horario_fin)
        t_rule = _rule_time(rule, "endTime")
        if not _compare_time(t_rule, t_filter, filtros.horario_fin_mode):
            return False

    # ── interés ────────────────────────────────────────────────────────────
    if filtros.tiene_interes != "todos":
        inst_opts = rule.get("installmentOptions") or {}
        insts = inst_opts.get("installments") or []
        has_int = any(
            (i.get("interestRate") or 0) > 0 or (i.get("interestTax") or 0) > 0
            for i in insts
        )
        if filtros.tiene_interes == "sin" and has_int:
            return False
        if filtros.tiene_interes == "con" and not has_int:
            return False

    # ── interés externo ────────────────────────────────────────────────────
    if filtros.interes_externo != "todos":
        is_ext = _is_interes_externo_val(rule.get("externalInterest"))
        if filtros.interes_externo == "false" and is_ext:
            return False
        if filtros.interes_externo == "true" and not is_ext:
            return False

    # ── default ────────────────────────────────────────────────────────────
    if filtros.es_default != "todos":
        is_def = bool(rule.get("isDefault"))
        if filtros.es_default == "no" and is_def:
            return False
        if filtros.es_default == "si" and not is_def:
            return False

    # ── emisor ─────────────────────────────────────────────────────────────
    if filtros.emisor != "todos":
        em = (rule.get("issuer") or {}).get("name", "").lower().strip()
        is_prov = "provincia" in em
        if filtros.emisor == "provincia" and not is_prov:
            return False
        if filtros.emisor == "otro" and is_prov:
            return False

    return True


# ── Fetch ─────────────────────────────────────────────────────────────────────

async def fetch_seller_rules(
    seller: Seller, app_key: str, app_token: str
) -> dict:
    try:
        samsung = _SAMSUNG_CONFIG.get(seller.seller_id)
        account = samsung["vtex_account"] if samsung else seller.seller_id
        rules = await vtex_client.get_rules(account, app_key, app_token)
        if samsung:
            cid = samsung["condition_id"]
            rules = [r for r in rules if str((r.get("condition") or {}).get("id", "")) == cid]
        return {"seller": seller, "rules": rules, "error": None}
    except Exception as e:
        logger.error("fetch_seller_rules %s: %s", seller.seller_id, e)
        return {"seller": seller, "rules": [], "error": str(e)}


async def _noop_progress(_n: int) -> None:
    return None


async def fetch_all_sellers_parallel(
    sellers_creds: list[tuple[Seller, str, str]],
    max_concurrent: int = 20,
) -> list[dict]:
    sem = asyncio.Semaphore(max_concurrent)

    async def _one(entry):
        seller, app_key, app_token = entry
        async with sem:
            return await fetch_seller_rules(seller, app_key, app_token)

    return list(await asyncio.gather(*[_one(e) for e in sellers_creds]))


# ── Filter + build rows ────────────────────────────────────────────────────────

def _rule_brands(rule: dict) -> str:
    ps = rule.get("paymentSystem")
    if isinstance(ps, dict) and ps.get("name"):
        return ps["name"]
    brands = rule.get("brands") or []
    return ", ".join(str(b) for b in brands)


def _rule_level(rule: dict) -> str:
    cl = rule.get("cardLevel")
    if isinstance(cl, dict) and cl.get("name"):
        return cl["name"]
    level = rule.get("level") or rule.get("paymentSystemLevel")
    return str(level) if level is not None else ""


def _rule_estado(rule: dict) -> str:
    enabled = rule.get("enabled", rule.get("status"))
    if isinstance(enabled, bool):
        return "activo" if enabled else "inactivo"
    if isinstance(enabled, str):
        return "activo" if enabled.lower() in ("active", "true", "enabled") else "inactivo"
    return "desconocido"


def build_matched_rules(
    seller_data: dict, filtros: FiltrosRequest
) -> list[dict]:
    seller = seller_data["seller"]
    matched = []
    for rule in seller_data.get("rules", []):
        if matches_filters(rule, filtros):
            matched.append({"seller": seller, "rule": rule})
    return matched


# ── Execute operations ─────────────────────────────────────────────────────────

def execute_read(matched: list[dict]) -> list[CrudRowOut]:
    rows = []
    for m in matched:
        s = m["seller"]
        r = m["rule"]
        enriched = parse_rule_enriched(s.seller_id, s.seller_name, r)
        rows.append(CrudRowOut(
            seller_id=s.seller_id,
            id_ecommerce=getattr(s, "id_ecommerce", None),
            rule_id=enriched["id_regla"],
            rule_name=enriched["nombre_regla"],
            brand=enriched["sistema_pago"],
            level=enriched["nivel_tarjeta"],
            estado="activo" if r.get("enabled") else "inactivo",
            detalle=(
                f"vigente: {enriched['vigente_hoy']} | "
                f"cuotas: {enriched['cuotas_disponibles'] or '-'} | "
                f"conector: {enriched['conector'] or '-'}"
            ),
        ))
    return rows


async def execute_create(
    sellers_creds: list[tuple[Seller, str, str]],
    accion: AcreateRequest,
    dry_run: bool,
    raw_data: list[dict] | None = None,
    on_progress=None,
    concurrency: int = 16,
) -> list[CrudRowOut]:
    # Build connector lookup from pre-fetched rules (seller_id → connector tuple)
    connector_map: dict[str, tuple[str, str, str]] = {}
    if raw_data:
        for sd in raw_data:
            sid = sd["seller"].seller_id
            conn_impl, aff_id, issuer = _extract_connector(sd.get("rules") or [])
            if conn_impl:
                connector_map[sid] = (conn_impl, aff_id, issuer)
            else:
                logger.warning("execute_create [%s]: no se encontró connector en las reglas existentes", sid)

    # Build all brand × level combinations.
    # Sentinel "__no_level__" (o levels vacío) → regla sin cardLevel
    # (regla VTEX: reglas de 1 pago aplican a cualquier nivel).
    combinations = []
    levels_iter = accion.levels if accion.levels else [None]
    for ps_key in accion.ps_names:
        ps = PAYMENT_SYSTEMS_MAP.get(ps_key.lower())
        if not ps:
            logger.warning("execute_create: brand desconocida '%s', ignorada", ps_key)
            continue
        for level in levels_iter:
            effective_level = None if (level is None or level == "__no_level__") else level
            ps_prefix = ps_key.upper()
            max_c = max(accion.cuotas) if accion.cuotas else 0
            parts = []
            if accion.rule_name_prefix:
                parts.append(accion.rule_name_prefix)
            parts.append(ps_prefix)
            if effective_level:
                parts.append(effective_level.upper().replace("/", "_").replace(" ", "_"))
            if max_c:
                parts.append(str(max_c))
            rule_name = "_".join(parts)
            combinations.append((ps, effective_level, rule_name))

    installments = _build_installments(accion.cuotas) if accion.cuotas else []
    sem = asyncio.Semaphore(concurrency)
    progress_lock = asyncio.Lock()
    processed = {"n": 0}

    async def _one_seller(seller: Seller, app_key: str, app_token: str) -> list[CrudRowOut]:
        rows_local: list[CrudRowOut] = []
        samsung = _SAMSUNG_CONFIG.get(seller.seller_id)
        vtex_account = samsung["vtex_account"] if samsung else seller.seller_id
        conn_tuple = connector_map.get(seller.seller_id)
        conn_impl, aff_id, issuer = conn_tuple if conn_tuple else (None, None, None)
        if samsung:
            conn_impl = samsung["conn_impl"]
            aff_id = samsung["aff_id"]

        async with sem:
            if not dry_run and not conn_impl:
                for ps, level, rule_name in combinations:
                    rows_local.append(CrudRowOut(
                        seller_id=seller.seller_id,
                        id_ecommerce=getattr(seller, "id_ecommerce", None),
                        rule_id=None,
                        rule_name=rule_name,
                        brand=ps["name"],
                        level=level,
                        estado=None,
                        detalle="error: no se encontró connector en las reglas existentes del seller",
                    ))
            else:
                for ps, level, rule_name in combinations:
                    if dry_run:
                        rows_local.append(CrudRowOut(
                            seller_id=seller.seller_id,
                            id_ecommerce=getattr(seller, "id_ecommerce", None),
                            rule_id=None,
                            rule_name=rule_name,
                            brand=ps["name"],
                            level=level,
                            estado="activo" if accion.enabled else "inactivo",
                            detalle="dry_run — no ejecutado",
                        ))
                        continue

                    sales_channels = (
                        [{"id": ":ALL:"}] if samsung
                        else [{"Id": 1, "Name": "Main", "IsActive": True}]
                    )
                    antifraud = (
                        {"implementation": samsung["antifraud_impl"], "affiliationId": samsung["antifraud_aff_id"]}
                        if samsung else None
                    )
                    condition = (
                        {"id": samsung["condition_id"], "pullRate": 0.0}
                        if samsung else None
                    )
                    body = {
                        "name": rule_name,
                        "salesChannels": sales_channels,
                        "paymentSystem": {"id": ps["id"], "name": ps["name"], "implementation": None},
                        "connector": {"implementation": conn_impl, "affiliationId": aff_id},
                        "issuer": {"name": issuer},
                        "antifraud": antifraud,
                        "condition": condition,
                        "installmentOptions": {
                            "dueDateType": 0,
                            "interestRateMethod": 0,
                            "minimumInstallmentValue": 1.0,
                            "installments": installments,
                        } if installments else None,
                        "enabled": accion.enabled,
                        "installmentsService": False,
                        "multiMerchantList": None,
                        "country": {"isoCode": "ar", "name": None},
                        "beginDate": accion.begin_date or None,
                        "endDate": accion.end_date or None,
                        "dateIntervals": None,
                        "externalInterest": False,
                        "minimumValue": None,
                        "deadlines": [],
                        "cobrand": {"name": None},
                        "cardLevel": {"name": level} if level else None,
                    }

                    try:
                        created = await vtex_client.create_rule(vtex_account, app_key, app_token, body)
                        rows_local.append(CrudRowOut(
                            seller_id=seller.seller_id,
                            id_ecommerce=getattr(seller, "id_ecommerce", None),
                            rule_id=str(created.get("id", "")),
                            rule_name=rule_name,
                            brand=ps["name"],
                            level=level,
                            estado="activo" if accion.enabled else "inactivo",
                            detalle="creado",
                        ))
                    except Exception as e:
                        rows_local.append(CrudRowOut(
                            seller_id=seller.seller_id,
                            id_ecommerce=getattr(seller, "id_ecommerce", None),
                            rule_id=None,
                            rule_name=rule_name,
                            brand=ps["name"],
                            level=level,
                            estado=None,
                            detalle=f"error: {e}",
                        ))

        async with progress_lock:
            processed["n"] += 1
            if on_progress:
                try:
                    await on_progress(processed["n"])
                except Exception as e:
                    logger.warning("execute_create on_progress falló (no fatal): %s", e)
        return rows_local

    results = await asyncio.gather(
        *(_one_seller(s, k, t) for (s, k, t) in sellers_creds),
        return_exceptions=False,
    )
    rows: list[CrudRowOut] = []
    for chunk in results:
        rows.extend(chunk)
    return rows


async def execute_update(
    matched: list[dict],
    cambios: UpdateRequest,
    dry_run: bool,
    on_progress=None,
    concurrency: int = 16,
) -> list[CrudRowOut]:
    patch = {}
    if cambios.begin_date: patch["begin_date"] = cambios.begin_date
    if cambios.end_date: patch["end_date"] = cambios.end_date
    if cambios.cuotas: patch["cuotas"] = cambios.cuotas
    if cambios.level is not None:
        patch["level"] = "" if cambios.level == "__no_level__" else cambios.level
    if cambios.enabled is not None: patch["enabled"] = cambios.enabled
    if cambios.zero_interes: patch["zero_interes"] = True
    if cambios.fix_interes_externo: patch["fix_interes_externo"] = True
    if cambios.fix_emisor: patch["fix_emisor"] = True

    sem = asyncio.Semaphore(concurrency)
    progress_lock = asyncio.Lock()
    processed = {"n": 0}

    async def _one(m: dict) -> CrudRowOut | None:
        seller = m["seller"]
        rule = m["rule"]
        rule_id = rule.get("id")
        if rule_id is None:
            return None

        async with sem:
            if dry_run:
                row = CrudRowOut(
                    seller_id=seller.seller_id,
                    id_ecommerce=getattr(seller, "id_ecommerce", None),
                    rule_id=str(rule_id),
                    rule_name=rule.get("name"),
                    brand=_rule_brands(rule),
                    level=_rule_level(rule),
                    estado=_rule_estado(rule),
                    detalle=f"dry_run — cambios: {list(patch.keys())}",
                )
            else:
                try:
                    app_key, app_token = get_decrypted_credentials(seller)
                    updated_body = {**rule}
                    if "begin_date" in patch:
                        updated_body["beginDate"] = patch["begin_date"]
                    if "end_date" in patch:
                        updated_body["endDate"] = patch["end_date"]
                    if "enabled" in patch:
                        updated_body["enabled"] = patch["enabled"]
                    if "cuotas" in patch:
                        inst = _build_installments(patch["cuotas"])
                        if updated_body.get("installmentOptions"):
                            updated_body["installmentOptions"]["installments"] = inst
                        else:
                            updated_body["installmentOptions"] = {
                                "dueDateType": 0,
                                "interestRateMethod": 0,
                                "minimumInstallmentValue": 1.0,
                                "installments": inst,
                            }
                    if "level" in patch:
                        updated_body["cardLevel"] = {"name": patch["level"]} if patch["level"] else None
                    if "zero_interes" in patch:
                        inst_opts = updated_body.get("installmentOptions") or {}
                        for inst in inst_opts.get("installments") or []:
                            inst["interestRate"] = 0.0
                            inst["interestTax"] = 0.0
                    if "fix_interes_externo" in patch:
                        updated_body["externalInterest"] = False
                    if "fix_emisor" in patch:
                        updated_body["issuer"] = {"name": "banco de la provincia de buenos aires"}

                    _sam = _SAMSUNG_CONFIG.get(seller.seller_id)
                    _vtex_acct = _sam["vtex_account"] if _sam else seller.seller_id
                    await vtex_client.update_rule(
                        _vtex_acct, app_key, app_token, rule_id, updated_body
                    )
                    row = CrudRowOut(
                        seller_id=seller.seller_id,
                        id_ecommerce=getattr(seller, "id_ecommerce", None),
                        rule_id=str(rule_id),
                        rule_name=rule.get("name"),
                        brand=_rule_brands(rule),
                        level=_rule_level(rule),
                        estado=_rule_estado(rule),
                        detalle=f"actualizado: {list(patch.keys())}",
                    )
                except Exception as e:
                    row = CrudRowOut(
                        seller_id=seller.seller_id,
                        id_ecommerce=getattr(seller, "id_ecommerce", None),
                        rule_id=str(rule_id),
                        rule_name=rule.get("name"),
                        brand=_rule_brands(rule),
                        level=None,
                        estado=None,
                        detalle=f"error: {e}",
                    )

        async with progress_lock:
            processed["n"] += 1
            if on_progress:
                try:
                    await on_progress(processed["n"])
                except Exception as e:
                    logger.warning("execute_update on_progress falló (no fatal): %s", e)
        return row

    results = await asyncio.gather(*(_one(m) for m in matched), return_exceptions=False)
    return [r for r in results if r is not None]


async def execute_delete(
    matched: list[dict],
    dry_run: bool,
    on_progress=None,
    concurrency: int = 16,
) -> list[CrudRowOut]:
    sem = asyncio.Semaphore(concurrency)
    progress_lock = asyncio.Lock()
    processed = {"n": 0}

    async def _one(m: dict) -> CrudRowOut | None:
        seller = m["seller"]
        rule = m["rule"]
        rule_id = rule.get("id")
        if rule_id is None:
            return None

        async with sem:
            if dry_run:
                row = CrudRowOut(
                    seller_id=seller.seller_id,
                    id_ecommerce=getattr(seller, "id_ecommerce", None),
                    rule_id=str(rule_id),
                    rule_name=rule.get("name"),
                    brand=_rule_brands(rule),
                    level=_rule_level(rule),
                    estado=_rule_estado(rule),
                    detalle="dry_run — no eliminado",
                )
            else:
                try:
                    app_key, app_token = get_decrypted_credentials(seller)
                    _sam = _SAMSUNG_CONFIG.get(seller.seller_id)
                    _vtex_acct = _sam["vtex_account"] if _sam else seller.seller_id
                    if rule.get("antifraud"):
                        # VTEX rechaza PUT si endDate está en el pasado y hay cuotas.
                        # Como el objetivo es solo quitar antifraud para poder borrar,
                        # limpiamos endDate (la regla se borra inmediatamente después).
                        no_af = {**rule, "antifraud": None, "endDate": None}
                        await vtex_client.update_rule(_vtex_acct, app_key, app_token, rule_id, no_af)
                    await vtex_client.delete_rule(
                        _vtex_acct, app_key, app_token, rule_id
                    )
                    row = CrudRowOut(
                        seller_id=seller.seller_id,
                        id_ecommerce=getattr(seller, "id_ecommerce", None),
                        rule_id=str(rule_id),
                        rule_name=rule.get("name"),
                        brand=_rule_brands(rule),
                        level=_rule_level(rule),
                        estado="eliminado",
                        detalle="eliminado",
                    )
                except Exception as e:
                    row = CrudRowOut(
                        seller_id=seller.seller_id,
                        id_ecommerce=getattr(seller, "id_ecommerce", None),
                        rule_id=str(rule_id),
                        rule_name=rule.get("name"),
                        brand=_rule_brands(rule),
                        level=None,
                        estado=None,
                        detalle=f"error: {e}",
                    )

        async with progress_lock:
            processed["n"] += 1
            if on_progress:
                try:
                    await on_progress(processed["n"])
                except Exception as e:
                    logger.warning("execute_delete on_progress falló (no fatal): %s", e)
        return row

    results = await asyncio.gather(*(_one(m) for m in matched), return_exceptions=False)
    return [r for r in results if r is not None]


# ── Persistence ───────────────────────────────────────────────────────────────

async def save_operation_log(
    db: AsyncSession,
    user_id: uuid.UUID,
    request: CrudRequest,
    rows: list[CrudRowOut],
    duration: float,
    sellers_scope: list[str],
    started_at: datetime,
) -> CrudOperation:
    success = sum(1 for r in rows if r.detalle and "error" not in r.detalle.lower())
    errors = sum(1 for r in rows if r.detalle and "error" in r.detalle.lower())

    op = CrudOperation(
        user_id=user_id,
        operacion=request.operacion,
        dry_run=request.dry_run,
        sellers_scope=sellers_scope,
        filtros_usados=request.filtros.model_dump(),
        total_matched=len(rows),
        total_success=success,
        total_errors=errors,
        duration_secs=round(duration, 3),
        started_at=started_at,
        finished_at=datetime.now(timezone.utc),
    )
    db.add(op)
    await db.flush()

    for row in rows:
        db.add(CrudOperationRow(
            operation_id=op.id,
            seller_id=row.seller_id,
            rule_id=row.rule_id,
            rule_name=row.rule_name,
            brand=row.brand,
            level=row.level,
            estado=row.estado,
            detalle=row.detalle,
        ))

    await db.commit()
    await db.refresh(op)
    return op


# ── Orchestrator ──────────────────────────────────────────────────────────────

async def get_active_sellers(
    db: AsyncSession, seller_ids: list[str] | None = None
) -> list[Seller]:
    q = select(Seller).where(
        Seller.is_active.is_(True),
    )
    if seller_ids:
        q = q.where(Seller.seller_id.in_(seller_ids))
    result = await db.execute(q)
    return list(result.scalars().all())


async def run_crud_operation(
    db: AsyncSession,
    user_id: uuid.UUID,
    request: CrudRequest,
    progress_cb=None,
) -> CrudResponse:
    """
    Ejecuta la operación sincrónicamente y persiste una CrudOperation nueva.
    Si progress_cb es async callable, se llama con (processed, total) durante execute_*.
    """
    started_at = datetime.now(timezone.utc)

    # 1. Resolve sellers
    scope_ids = request.scope.seller_ids or []
    sellers = await get_active_sellers(db, scope_ids if scope_ids else None)
    sellers_scope = [s.seller_id for s in sellers]

    # 2. Decrypt credentials
    sellers_creds: list[tuple[Seller, str, str]] = []
    for s in sellers:
        if s.app_key_enc and s.app_token_enc:
            app_key, app_token = get_decrypted_credentials(s)
            sellers_creds.append((s, app_key, app_token))

    rows: list[CrudRowOut] = []
    dashboards: list[SellerDashboard] = []

    if request.operacion == "R":
        raw_data = await fetch_all_sellers_parallel(sellers_creds)
        for sd in raw_data:
            seller = sd["seller"]
            if sd["error"]:
                rows.append(CrudRowOut(
                    seller_id=seller.seller_id,
                    rule_id=None, rule_name=None, brand=None, level=None,
                    estado="error",
                    detalle=sd["error"],
                ))
                continue
            all_enriched = [
                parse_rule_enriched(seller.seller_id, seller.seller_name, r)
                for r in sd.get("rules", [])
            ]
            if all_enriched:
                dashboards.append(
                    build_seller_dashboard(seller.seller_id, seller.seller_name, all_enriched)
                )
            matched = build_matched_rules(sd, request.filtros)
            rows.extend(execute_read(matched))

    elif request.operacion == "C":
        if not request.accion_create:
            raise ValueError("accion_create es requerido para operacion C")
        raw_data = await fetch_all_sellers_parallel(sellers_creds)
        total_units = len(sellers_creds)
        cb = (lambda n: progress_cb(n, total_units)) if progress_cb else None
        rows = await execute_create(
            sellers_creds, request.accion_create, request.dry_run, raw_data, on_progress=cb
        )

    elif request.operacion == "U":
        if not request.accion_update:
            raise ValueError("accion_update es requerido para operacion U")
        raw_data = await fetch_all_sellers_parallel(sellers_creds)
        all_matched = []
        for sd in raw_data:
            if not sd["error"]:
                all_matched.extend(build_matched_rules(sd, request.filtros))
        total_units = len(all_matched)
        cb = (lambda n: progress_cb(n, total_units)) if progress_cb else None
        rows = await execute_update(
            all_matched, request.accion_update, request.dry_run, on_progress=cb
        )

    elif request.operacion == "D":
        raw_data = await fetch_all_sellers_parallel(sellers_creds)
        all_matched = []
        for sd in raw_data:
            if not sd["error"]:
                all_matched.extend(build_matched_rules(sd, request.filtros))
        total_units = len(all_matched)
        cb = (lambda n: progress_cb(n, total_units)) if progress_cb else None
        rows = await execute_delete(all_matched, request.dry_run, on_progress=cb)

    duration = (datetime.now(timezone.utc) - started_at).total_seconds()

    # 3. Persist
    op = await save_operation_log(
        db, user_id, request, rows, duration, sellers_scope, started_at
    )

    success = sum(1 for r in rows if r.detalle and "error" not in r.detalle.lower())
    errors = len(rows) - success

    return CrudResponse(
        operation_id=op.id,
        operacion=request.operacion,
        dry_run=request.dry_run,
        total_sellers=len(sellers),
        total_matched=len(rows),
        total_success=success,
        total_errors=errors,
        duration_secs=round(duration, 3),
        rows=rows,
        dashboard=dashboards,
    )


# ── Async job (para operaciones write largas > timeout de Railway) ────────────

async def start_crud_operation_async(
    db: AsyncSession,
    user_id: uuid.UUID,
    request: CrudRequest,
) -> uuid.UUID:
    """
    Crea un stub CrudOperation en status='pending' y arranca la ejecución
    en background (asyncio.create_task). Retorna el operation_id inmediatamente
    para que el frontend haga polling contra /operations/{id}.
    """
    scope_ids = request.scope.seller_ids or []
    sellers = await get_active_sellers(db, scope_ids if scope_ids else None)

    op = CrudOperation(
        user_id=user_id,
        operacion=request.operacion,
        dry_run=request.dry_run,
        sellers_scope=[s.seller_id for s in sellers],
        filtros_usados=request.filtros.model_dump(),
        started_at=datetime.now(timezone.utc),
        status="pending",
        total_units=len(sellers),
        processed_units=0,
    )
    db.add(op)
    await db.commit()
    await db.refresh(op)
    op_id = op.id

    asyncio.create_task(_run_crud_background(op_id, user_id, request))
    return op_id


async def _run_crud_background(
    op_id: uuid.UUID,
    user_id: uuid.UUID,
    request: CrudRequest,
) -> None:
    """
    Corre run_crud_operation en background con su propia sesión de BD.
    Actualiza status/progress en la BD; el frontend hace polling.
    Nunca deja el stub sin cerrar (siempre marca done o error).
    """
    from app.core.database import AsyncSessionLocal

    started_at = datetime.now(timezone.utc)

    # Progress callback: escribe processed_units en la BD en su propia sesión.
    # Throttled a cada 3 unidades para no saturar la BD.
    async def _persist_progress(processed: int, total: int) -> None:
        if total > 20 and processed % 3 != 0 and processed != total:
            return
        try:
            async with AsyncSessionLocal() as db_p:
                await db_p.execute(
                    update(CrudOperation)
                    .where(CrudOperation.id == op_id)
                    .values(processed_units=processed, total_units=total)
                )
                await db_p.commit()
        except Exception as e:
            logger.warning("progress update op=%s falló (no fatal): %s", op_id, e)

    async with AsyncSessionLocal() as db_work:
        # Marcar como running
        try:
            await db_work.execute(
                update(CrudOperation).where(CrudOperation.id == op_id).values(status="running")
            )
            await db_work.commit()
        except Exception as e:
            logger.error("no se pudo marcar op=%s como running: %s", op_id, e)
            return

        try:
            # Resolver sellers + credenciales
            scope_ids = request.scope.seller_ids or []
            sellers = await get_active_sellers(db_work, scope_ids if scope_ids else None)
            sellers_creds: list[tuple[Seller, str, str]] = []
            for s in sellers:
                if s.app_key_enc and s.app_token_enc:
                    app_key, app_token = get_decrypted_credentials(s)
                    sellers_creds.append((s, app_key, app_token))

            rows: list[CrudRowOut] = []

            if request.operacion == "C":
                if not request.accion_create:
                    raise ValueError("accion_create es requerido para operacion C")
                raw_data = await fetch_all_sellers_parallel(sellers_creds)
                total = len(sellers_creds)
                cb = (lambda n: _persist_progress(n, total))
                rows = await execute_create(
                    sellers_creds, request.accion_create, request.dry_run, raw_data, on_progress=cb
                )
            elif request.operacion == "U":
                if not request.accion_update:
                    raise ValueError("accion_update es requerido para operacion U")
                raw_data = await fetch_all_sellers_parallel(sellers_creds)
                all_matched = []
                for sd in raw_data:
                    if not sd["error"]:
                        all_matched.extend(build_matched_rules(sd, request.filtros))
                total = len(all_matched)
                cb = (lambda n: _persist_progress(n, total))
                rows = await execute_update(all_matched, request.accion_update, request.dry_run, on_progress=cb)
            elif request.operacion == "D":
                raw_data = await fetch_all_sellers_parallel(sellers_creds)
                all_matched = []
                for sd in raw_data:
                    if not sd["error"]:
                        all_matched.extend(build_matched_rules(sd, request.filtros))
                total = len(all_matched)
                cb = (lambda n: _persist_progress(n, total))
                rows = await execute_delete(all_matched, request.dry_run, on_progress=cb)
            else:
                raise ValueError(f"operacion async no soportada: {request.operacion}")

            duration = (datetime.now(timezone.utc) - started_at).total_seconds()
            success = sum(1 for r in rows if r.detalle and "error" not in r.detalle.lower())
            errors = len(rows) - success

            # Actualizar la op existente + persistir filas
            await db_work.execute(
                update(CrudOperation).where(CrudOperation.id == op_id).values(
                    total_matched=len(rows),
                    total_success=success,
                    total_errors=errors,
                    duration_secs=round(duration, 3),
                    finished_at=datetime.now(timezone.utc),
                    status="done",
                    processed_units=len(rows) if request.operacion != "C" else len(sellers_creds),
                )
            )
            for r in rows:
                db_work.add(CrudOperationRow(
                    operation_id=op_id,
                    seller_id=r.seller_id,
                    rule_id=r.rule_id,
                    rule_name=r.rule_name,
                    brand=r.brand,
                    level=r.level,
                    estado=r.estado,
                    detalle=r.detalle,
                ))
            await db_work.commit()
            logger.info("crud async op=%s finalizada (rows=%d, errors=%d, dur=%.1fs)",
                        op_id, len(rows), errors, duration)
        except Exception as e:
            logger.exception("crud async op=%s falló", op_id)
            try:
                await db_work.execute(
                    update(CrudOperation).where(CrudOperation.id == op_id).values(
                        status="error",
                        error_message=str(e)[:500],
                        finished_at=datetime.now(timezone.utc),
                    )
                )
                await db_work.commit()
            except Exception as e2:
                logger.error("no se pudo marcar op=%s como error: %s", op_id, e2)


async def fetch_enriched_for_export(
    db: AsyncSession,
    scope_ids: list[str] | None,
    filtros: FiltrosRequest | None = None,
    reglas_por_seller: dict[str, list[dict]] | None = None,
) -> tuple[list[dict], list[SellerDashboard], list[dict]]:
    """
    Devuelve (all_enriched_rows, dashboards, error_rows) para generación de Excel.
    Si filtros tiene valores activos, solo se incluyen las reglas que los cumplen.
    Si se pasa reglas_por_seller, se llena con todas las reglas de cada seller, sin filtrar.
    """
    sellers = await get_active_sellers(db, scope_ids if scope_ids else None)

    sellers_creds: list[tuple] = []
    for s in sellers:
        if s.app_key_enc and s.app_token_enc:
            app_key, app_token = get_decrypted_credentials(s)
            sellers_creds.append((s, app_key, app_token))

    raw_data = await fetch_all_sellers_parallel(sellers_creds)

    all_enriched: list[dict] = []
    dashboards: list[SellerDashboard] = []
    error_rows: list[dict] = []

    for sd in raw_data:
        seller = sd["seller"]
        if sd["error"]:
            error_rows.append({
                "vendedor": seller.seller_name,
                "cuenta":   seller.seller_id,
                "error":    sd["error"],
                "fecha":    datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            })
            continue
        all_rules = sd.get("rules", [])
        # Dashboard siempre sobre todas las reglas del seller (igual que la operación R)
        all_enriched_seller = [
            parse_rule_enriched(seller.seller_id, seller.seller_name, r)
            for r in all_rules
        ]
        if reglas_por_seller is not None:
            reglas_por_seller[seller.seller_id] = all_enriched_seller
        if all_enriched_seller:
            dashboards.append(
                build_seller_dashboard(seller.seller_id, seller.seller_name, all_enriched_seller)
            )
        # El contenido del Excel solo incluye las reglas que pasan los filtros
        filtered_rules = [r for r in all_rules if matches_filters(r, filtros)] if filtros else all_rules
        enriched = [
            parse_rule_enriched(seller.seller_id, seller.seller_name, r)
            for r in filtered_rules
        ]
        all_enriched.extend(enriched)

    return all_enriched, dashboards, error_rows


def _parse_art_dt(dt_str: str | None) -> datetime | None:
    """Parsea un string de fecha ART (sin tz asume UTC-3) a datetime aware."""
    if not dt_str:
        return None
    try:
        dt = datetime.fromisoformat(dt_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=AR_TZ)
        return dt
    except Exception:
        return None


def _overlaps_event(
    r: dict, event_ini: datetime | None, event_fin: datetime | None
) -> bool:
    """
    True si la regla tiene vigencia que se superpone con la ventana del evento.
    Reglas sin fechas = siempre activas = solapan con cualquier evento.
    Lógica de overlap: rule_begin <= event_fin AND rule_end >= event_ini
    """
    begin_str = r.get("fecha_inicio") or ""
    end_str = r.get("fecha_fin") or ""

    if not begin_str and not end_str:
        return True  # sin fechas = siempre activa

    try:
        rule_begin = _normalize_to_ar(begin_str) if begin_str else None
        rule_end = _normalize_to_ar(end_str) if end_str else None
    except Exception:
        return True

    # regla empieza después de que termina el evento
    if event_fin and rule_begin and rule_begin > event_fin:
        return False
    # regla termina antes de que empieza el evento
    if event_ini and rule_end and rule_end < event_ini:
        return False

    return True


_UPPER_CUOTAS = {9, 12, 18, 24}
_MARGEN_EVENTO = timedelta(days=2)

Ventana = tuple[datetime, datetime]


def _distancias(r: dict, ventana: Ventana) -> tuple[timedelta, timedelta] | None:
    """Distancia del inicio y fin de la regla a los del evento. None si le falta una fecha."""
    begin = _normalize_to_ar(r.get("fecha_inicio"))
    end = _normalize_to_ar(r.get("fecha_fin"))
    if begin is None or end is None:
        return None
    return abs(begin - ventana[0]), abs(end - ventana[1])


def _es_de_otro_evento(r: dict, propia: Ventana, otras: list[Ventana]) -> bool:
    """
    True si la regla corresponde a otro evento superpuesto (ej. Black Friday vs. extendido):
    sus dos fechas caen junto a las del otro y está más cerca de ese que del propio.
    """
    d_propia = _distancias(r, propia)
    if d_propia is None:
        return False
    for otra in otras:
        d_otra = _distancias(r, otra)
        if max(d_otra) <= _MARGEN_EVENTO and sum(d_otra, timedelta()) < sum(d_propia, timedelta()):
            return True
    return False


def evaluate_evento_seller(
    enriched: list[dict],
    evento: EventoConfig,
    otras_ventanas: list[Ventana] | None = None,
) -> tuple[str, list[str], int]:
    """
    Evalúa las reglas de un seller contra un evento.
    Retorna (estado, motivos, cantidad de reglas consideradas).
    """
    expected = frozenset(evento.cuotas_requeridas)
    event_ini = _parse_art_dt(evento.fecha_ini_art)
    event_fin = _parse_art_dt(evento.fecha_fin_art)

    # Always-on (sin fecha) y reglas con solo 1,3,6 son base — no cuentan para eventos.
    activas = [
        r for r in enriched
        if r.get("nivel_tarjeta", "").lower().strip() in _LC
        and r.get("habilitada") == "Sí"
        and (r.get("fecha_inicio") or r.get("fecha_fin"))
        and _overlaps_event(r, event_ini, event_fin)
        and _parse_cuotas_set_str(r.get("cuotas_disponibles")) & _UPPER_CUOTAS
    ]
    if event_ini and event_fin:
        propia = (event_ini, event_fin)
        activas = [r for r in activas if not _es_de_otro_evento(r, propia, otras_ventanas or [])]

    union_cuotas = frozenset().union(
        *(_parse_cuotas_set_str(r.get("cuotas_disponibles")) for r in activas)
    )
    over_limit = sorted(c for c in union_cuotas if c > evento.max_cuota)
    if not activas or not expected.issubset(union_cuotas):
        if over_limit:
            # No arma el evento, pero ofrece más cuotas que el máximo durante el evento
            return "A corregir", [
                f"Cuotas por encima del máximo del evento ({evento.max_cuota}): {over_limit}"
            ], len(activas)
        return "No configurado", [], len(activas)

    # Candidata al evento: ventana exacta, o bien ≥50% de las cuotas requeridas
    # y al menos una fecha a ≤2 días. Deja afuera reglas de mes entero y las que
    # empezaron más de 2 días antes del evento: son promos generales que siguen
    # corriendo (ej. 01/12 al 31/12), no la configuración del evento.
    half_expected = max(1, len(expected) // 2)

    def _is_candidate(r: dict) -> bool:
        begin = _normalize_to_ar(r.get("fecha_inicio"))
        end = _normalize_to_ar(r.get("fecha_fin"))
        if begin == event_ini and end == event_fin:
            return True
        if begin and event_ini and begin < event_ini - _MARGEN_EVENTO:
            return False
        if len(_parse_cuotas_set_str(r.get("cuotas_disponibles")) & expected) < half_expected:
            return False
        ini_close = event_ini and begin and abs(begin - event_ini) <= _MARGEN_EVENTO
        fin_close = event_fin and end and abs(end - event_fin) <= _MARGEN_EVENTO
        return bool(ini_close or fin_close)

    candidatas = [r for r in activas if _is_candidate(r)] if (event_ini or event_fin) else activas
    if not candidatas:
        return "No configurado", [], len(activas)

    motivos: list[str] = []

    if over_limit:
        motivos.append(f"Cuotas por encima del máximo del evento ({evento.max_cuota}): {over_limit}")

    bad_conn = [r for r in candidatas if r.get("conector", "").lower() not in VALID_CONNECTORS]
    if bad_conn:
        bad_names = sorted({r.get("conector", "") or "(vacío)" for r in bad_conn})
        motivos.append(f"Conector inválido en tarjetas del evento: {bad_names}")

    wrong_ini: list[str] = []
    wrong_fin: list[str] = []
    for r in candidatas:
        begin = _normalize_to_ar(r.get("fecha_inicio"))
        end = _normalize_to_ar(r.get("fecha_fin"))
        nombre = r.get("nombre_regla") or r.get("id_regla") or "?"
        if event_ini and begin != event_ini:
            if begin is None:
                wrong_ini.append(f"{nombre} (sin fecha de inicio)")
            else:
                tag = "tarde" if begin > event_ini else "temprano"
                wrong_ini.append(f"{nombre} (inicia {tag}: {begin.strftime('%d/%m %H:%M')})")
        if event_fin and end != event_fin:
            if end is None:
                wrong_fin.append(f"{nombre} (sin fecha de fin)")
            else:
                tag = "tarde" if end > event_fin else "temprano"
                wrong_fin.append(f"{nombre} (vence {tag}: {end.strftime('%d/%m %H:%M')})")
    if wrong_ini:
        motivos.append(
            f"Fecha/horario de inicio incorrecto — el evento abre "
            f"{event_ini.strftime('%d/%m/%Y %H:%M')}: {', '.join(wrong_ini)}"
        )
    if wrong_fin:
        motivos.append(
            f"Fecha/horario de cierre incorrecto — el evento cierra "
            f"{event_fin.strftime('%d/%m/%Y %H:%M')}: {', '.join(wrong_fin)}"
        )

    levels = {r.get("nivel_tarjeta", "").lower().strip() for r in candidatas}
    for firma_id, firma_name in REQUIRED_FIRMAS.items():
        covered = {
            r.get("nivel_tarjeta", "").lower().strip() for r in candidatas
            if str(r.get("id_sistema_pago", "")).strip() == firma_id
        }
        if not covered:
            sin_level = any(
                str(r.get("id_sistema_pago", "")).strip() == firma_id
                and not (r.get("nivel_tarjeta") or "").strip()
                and r.get("habilitada") == "Sí"
                and _overlaps_event(r, event_ini, event_fin)
                and _parse_cuotas_set_str(r.get("cuotas_disponibles")) & _UPPER_CUOTAS
                for r in enriched
            )
            if sin_level:
                motivos.append(
                    f"{firma_name}: las reglas del evento no tienen level declarado "
                    f"(solo 1 pago puede ir sin level; cargar una regla por level)"
                )
            else:
                motivos.append(f"Falta {firma_name} en las tarjetas configuradas para el evento")
        elif missing := levels - covered:
            motivos.append(f"{firma_name}: no cubre todos los niveles ({sorted(missing)})")

    return ("A corregir" if motivos else "Ok"), motivos, len(candidatas)


async def _get_ventanas_superpuestas(db: AsyncSession, evento: EventoConfig) -> list[Ventana]:
    """Ventanas de los otros eventos activos que se superponen con este."""
    ini = _parse_art_dt(evento.fecha_ini_art)
    fin = _parse_art_dt(evento.fecha_fin_art)
    if not ini or not fin:
        return []
    result = await db.execute(
        select(Evento.fecha_ini, Evento.fecha_fin).where(
            Evento.is_active.is_(True), Evento.fecha_ini <= fin, Evento.fecha_fin >= ini
        )
    )
    return [(i, f) for i, f in result.all() if (i, f) != (ini, fin)]


def completar_motivos_eventos(
    evento_resultados: list[dict],
    reglas_por_seller: dict[str, list[dict]],
    eventos: dict[str, tuple[EventoConfig, list[Ventana]]],
) -> int:
    """
    Completa los motivos de los sellers "A corregir" que llegaron sin motivo.
    Las apps 2.1.8 o anteriores mandan solo el estado del evento, y sin esto
    la columna "Motivos eventos" del Excel queda vacía. Devuelve cuántos completó.
    """
    completados = 0
    for e in evento_resultados:
        config = eventos.get(e["nombre"])
        if not config:
            continue
        evento, otras = config
        motivos_map = e.setdefault("motivos_map", {})
        for seller_id, estado in e.get("result_map", {}).items():
            if estado != "A corregir" or motivos_map.get(seller_id):
                continue
            reglas = reglas_por_seller.get(seller_id)
            if not reglas:
                continue
            _, motivos, _ = evaluate_evento_seller(reglas, evento, otras)
            if motivos:
                motivos_map[seller_id] = motivos
                completados += 1
    return completados


def _to_art_str(dt: datetime) -> str:
    return dt.astimezone(AR_TZ).strftime("%Y-%m-%dT%H:%M:%S")


async def cargar_eventos_para_export(
    db: AsyncSession, nombres: list[str]
) -> dict[str, tuple[EventoConfig, list[Ventana]]]:
    """Busca los eventos activos por nombre y arma su configuración de validación."""
    if not nombres:
        return {}
    result = await db.execute(
        select(Evento)
        .where(Evento.is_active.is_(True), Evento.nombre.in_(nombres))
        .order_by(Evento.created_at.desc())
    )
    eventos: dict[str, tuple[EventoConfig, list[Ventana]]] = {}
    for ev in result.scalars().all():
        if ev.nombre in eventos:
            continue  # si hay dos con el mismo nombre, vale el más nuevo
        config = EventoConfig(
            nombre=ev.nombre,
            cuotas_requeridas=list(ev.cuotas_requeridas or []),
            max_cuota=ev.max_cuota,
            fecha_ini_art=_to_art_str(ev.fecha_ini),
            fecha_fin_art=_to_art_str(ev.fecha_fin),
        )
        eventos[ev.nombre] = (config, await _get_ventanas_superpuestas(db, config))
    return eventos


async def _run_evento_core(
    db: AsyncSession,
    request: EventoValidateRequest,
) -> tuple["EventoValidateResponse", list[dict], list[dict]]:
    """
    Núcleo de la validación de evento.
    Retorna (EventoValidateResponse, all_enriched_rows, error_rows_export).
    all_enriched_rows contiene TODAS las reglas de TODOS los sellers (para PAGOS_CONSOLIDADO).
    error_rows_export contiene los sellers que fallaron (para hoja ERRORES).
    """
    started_at = datetime.now(timezone.utc)

    scope_ids = request.scope.seller_ids or []
    sellers = await get_active_sellers(db, scope_ids if scope_ids else None)

    sellers_creds: list[tuple] = []
    for s in sellers:
        if s.app_key_enc and s.app_token_enc:
            app_key, app_token = get_decrypted_credentials(s)
            sellers_creds.append((s, app_key, app_token))

    raw_data = await fetch_all_sellers_parallel(sellers_creds)

    evento = request.evento
    otras_ventanas = await _get_ventanas_superpuestas(db, evento)

    results: list[SellerEventoResult] = []
    all_enriched_flat: list[dict] = []
    error_rows_export: list[dict] = []
    sellers_ok = 0
    sellers_a_corregir = 0
    sellers_no_config = 0
    sellers_error = 0

    for sd in raw_data:
        seller = sd["seller"]
        if sd["error"]:
            results.append(SellerEventoResult(
                seller_id=seller.seller_id,
                seller_name=seller.seller_name,
                estado_general="Error",
                motivos=[sd["error"]],
            ))
            error_rows_export.append({
                "vendedor": seller.seller_name,
                "cuenta": seller.seller_id,
                "error": sd["error"],
                "fecha": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            })
            sellers_error += 1
            continue

        enriched = [
            parse_rule_enriched(seller.seller_id, seller.seller_name, r)
            for r in sd.get("rules", [])
        ]
        all_enriched_flat.extend(enriched)

        estado_general, motivos, n_reglas = evaluate_evento_seller(enriched, evento, otras_ventanas)
        if estado_general == "Ok":
            sellers_ok += 1
        elif estado_general == "A corregir":
            sellers_a_corregir += 1
        else:
            sellers_no_config += 1

        results.append(SellerEventoResult(
            seller_id=seller.seller_id,
            seller_name=seller.seller_name,
            estado_general=estado_general,
            motivos=motivos,
            total_rules_evento=n_reglas,
        ))

    duration = (datetime.now(timezone.utc) - started_at).total_seconds()

    response = EventoValidateResponse(
        evento_nombre=evento.nombre,
        total_sellers=len(sellers),
        sellers_ok=sellers_ok,
        sellers_a_corregir=sellers_a_corregir,
        sellers_no_configurado=sellers_no_config,
        sellers_error=sellers_error,
        duration_secs=round(duration, 3),
        results=results,
    )
    return response, all_enriched_flat, error_rows_export


async def run_evento_validation(
    db: AsyncSession,
    request: EventoValidateRequest,
) -> EventoValidateResponse:
    response, _, _ = await _run_evento_core(db, request)
    return response


async def run_evento_export(
    db: AsyncSession,
    request: EventoValidateRequest,
) -> tuple["EventoValidateResponse", list[dict], list[dict]]:
    """Para el endpoint de export: devuelve (response, all_enriched_rows, error_rows)."""
    return await _run_evento_core(db, request)


async def cleanup_old_operations(db: AsyncSession, days: int = 30) -> int:
    """Borra operaciones y sus filas de detalle con más de `days` días.

    Usa bulk DELETE directo en lugar de ORM row-by-row para no cargar
    cientos de miles de filas en memoria (crud_operation_rows puede crecer
    rápido — ~5K filas/día con uso normal de 464 sellers).
    """
    from sqlalchemy import delete as sa_delete
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    # Primero las filas de detalle (FK hacia crud_operations)
    rows_result = await db.execute(
        sa_delete(CrudOperationRow).where(
            CrudOperationRow.operation_id.in_(
                select(CrudOperation.id).where(CrudOperation.started_at < cutoff)
            )
        )
    )
    rows_deleted = rows_result.rowcount

    # Luego los encabezados
    ops_result = await db.execute(
        sa_delete(CrudOperation).where(CrudOperation.started_at < cutoff)
    )
    ops_deleted = ops_result.rowcount

    if ops_deleted:
        await db.commit()

    logger.info(
        "Cleanup: %d operaciones y %d filas de detalle eliminadas (> %d días)",
        ops_deleted, rows_deleted, days,
    )
    return ops_deleted
