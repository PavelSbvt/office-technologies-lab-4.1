"""Расчёт итоговых показателей тестирования АКБ по выделенным циклам."""

from parser.parser import time_to_seconds


def cycle_kind(cycle):
    """Определяет тип цикла (charge/discharge) по знаку среднего тока.

    Ток заряда положительный, ток разряда — отрицательный.
    """
    avg = sum(float(r["Iout(mA)"]) for r in cycle) / len(cycle)
    return "charge" if avg > 0 else "discharge"


def cycle_duration(cycle, dt):
    """Длительность цикла в секундах.

    Считается как (N-1)*dt, где N — число записей: интервал записи постоянен,
    а «сырое» время в логе может сбрасываться/прыгать, поэтому разница
    последней и первой отметок времени ненадёжна.
    """
    return max(len(cycle) - 1, 0) * dt


def cycle_energy_wh(cycle, dt):
    """Энергия цикла в ватт-часах (алгебраическая сумма)."""
    # Берем реальный ток со знаком (без abs)
    p = [float(r["Vout(mv)"]) / 1000.0 * float(r["Iout(mA)"]) / 1000.0 for r in cycle]
    energy_ws = 0.0
    for a, b in zip(p, p[1:]):
        energy_ws += (a + b) / 2.0 * dt
    # Приводим к модулю только для вывода в отчете, но считаем алгебраически
    return abs(energy_ws) / 3600.0


def cycle_capacity_ah(cycle):
    """Ёмкость цикла в ампер-часах."""
    cap0 = float(cycle[0]["Capa(mah)"])
    cap1 = float(cycle[-1]["Capa(mah)"])
    return abs(cap1 - cap0) / 1000.0


def cycle_summary(cycle, dt):
    """Сводка по одному циклу: тип, длительность, ёмкость, энергия, границы V."""
    return {
        "kind": cycle_kind(cycle),
        "duration_s": cycle_duration(cycle, dt),
        "cap_ah": cycle_capacity_ah(cycle),
        "energy_wh": cycle_energy_wh(cycle, dt),
        "v_start": float(cycle[0]["Vout(mv)"]) / 1000.0,
        "v_end": float(cycle[-1]["Vout(mv)"]) / 1000.0,
    }


def is_full_cycle(cycle, items, kind):
    """Проверяет полноту цикла."""
    params = {it["key"]: it for it in items}
    if "DV" not in params or "CV" not in params or "Cells" not in params:
        return False
    try:
        cells = int(str(params["Cells"]["value"]).replace("S", ""))
        v_min = float(params["DV"]["value"]) / 1000.0 * cells
        v_max = float(params["CV"]["value"]) / 1000.0 * cells
    except ValueError:
        return False

    v_start = float(cycle[0]["Vout(mv)"]) / 1000.0
    v_end = float(cycle[-1]["Vout(mv)"]) / 1000.0

    if kind == "charge":
        start_ok = abs(v_start - v_min) <= v_min * 0.10
        end_ok = abs(v_end - v_max) <= v_max * 0.02
    else:
        start_ok = abs(v_start - v_max) <= v_max * 0.10
        end_ok = abs(v_end - v_min) <= v_min * 0.02
    return start_ok and end_ok


def spread_percent(values):
    """Разброс в процентах: (max-min)/mean*100. 0, если значений меньше двух."""
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    if mean == 0:
        return 0.0
    return (max(values) - min(values)) / mean * 100.0


def average(values):
    """Среднее арифметическое; 0 для пустого списка."""
    return sum(values) / len(values) if values else 0.0


def total_testing_time(rows, dt):
    """Общая продолжительность тестирования с нормализованной шкалой времени.

    Разрывы между кусками (состояния покоя) считаются равными одному шагу
    записи dt — допущение из ТЗ. Итого: (N-1)*dt для N строк секции Data.
    """
    return max(len(rows) - 1, 0) * dt


def build_totals(cycles, items, dt, rows=None):
    """Считает итоговую статистику по всем рабочим циклам.

    Возвращает словарь со средними, разбросами и счётчиками циклов.
    Ёмкость/энергия усредняются по всем фактическим циклам соответствующего
    типа; длительность — только по полным циклам (согласно ТЗ).
    """
    summaries = [cycle_summary(c, dt) for c in cycles]

    charges = [s for s in summaries if s["kind"] == "charge"]
    discharges = [s for s in summaries if s["kind"] == "discharge"]

    full_charges = [
        s for s, c in zip(summaries, cycles)
        if s["kind"] == "charge" and is_full_cycle(c, items, "charge")
    ]
    full_discharges = [
        s for s, c in zip(summaries, cycles)
        if s["kind"] == "discharge" and is_full_cycle(c, items, "discharge")
    ]

    time_total = total_testing_time(rows, dt) if rows else sum(
        s["duration_s"] for s in summaries)

    return {
        "summaries": summaries,
        "charges": charges,
        "discharges": discharges,
        "full_charges": full_charges,
        "full_discharges": full_discharges,
        # Емкости в mAh (как требует ТЗ) и их разбросы
        "cap_chg_avg_mah": average([s["cap_ah"] for s in charges]) * 1000.0,
        "cap_chg_spread": spread_percent([s["cap_ah"] for s in charges]),
        "cap_dsc_avg_mah": average([s["cap_ah"] for s in discharges]) * 1000.0,
        "cap_dsc_spread": spread_percent([s["cap_ah"] for s in discharges]),
        # Энергии в mWh (как требует ТЗ) и их разбросы
        "ene_chg_avg_mwh": average([s["energy_wh"] for s in charges]) * 1000.0,
        "ene_chg_spread": spread_percent([s["energy_wh"] for s in charges]),
        "ene_dsc_avg_mwh": average([s["energy_wh"] for s in discharges]) * 1000.0,
        "ene_dsc_spread": spread_percent([s["energy_wh"] for s in discharges]),
        # Длительности полных циклов
        "time_chg_avg": average([s["duration_s"] for s in full_charges]),
        "time_chg_spread": spread_percent([s["duration_s"] for s in full_charges]),
        "time_dsc_avg": average([s["duration_s"] for s in full_discharges]),
        "time_dsc_spread": spread_percent([s["duration_s"] for s in full_discharges]),
        "cyc_chg": len(charges),
        "cyc_chg_full": len(full_charges),
        "cyc_dsc": len(discharges),
        "cyc_dsc_full": len(full_discharges),
        "time_total": time_total,
    }
