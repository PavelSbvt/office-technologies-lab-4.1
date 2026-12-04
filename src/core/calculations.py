from parser.parser import time_to_seconds


def cycle_kind(cycle):
    """Определяет тип цикла (charge/discharge) по среднему току."""
    avg = sum(float(r["Iout(mA)"]) for r in cycle) / len(cycle)
    return "charge" if avg > 0 else "discharge"


def cycle_duration(cycle):
    """Длительность цикла в секундах."""
    t0 = time_to_seconds(cycle[0]["Time(h/m/s)"])
    t1 = time_to_seconds(cycle[-1]["Time(h/m/s)"])
    return t1 - t0


def cycle_capacity_ah(cycle):
    """Ёмкость цикла в ампер-часах (по разнице Capa)."""
    cap0 = float(cycle[0]["Capa(mah)"])
    cap1 = float(cycle[-1]["Capa(mah)"])
    return abs(cap1 - cap0) / 1000.0


def cycle_energy_wh(cycle, dt):
    """Энергия цикла в ватт-часах как интеграл мощности по времени."""
    energy = 0.0
    for row in cycle:
        v = float(row["Vout(mv)"]) / 1000.0
        i = abs(float(row["Iout(mA)"])) / 1000.0
        energy += v * i * dt / 3600.0
    return energy


def cycle_summary(cycle, dt):
    """Сводка по одному циклу."""
    return {
        "kind": cycle_kind(cycle),
        "duration_s": cycle_duration(cycle),
        "cap_ah": cycle_capacity_ah(cycle),
        "energy_wh": cycle_energy_wh(cycle, dt),
        "v_start": float(cycle[0]["Vout(mv)"]) / 1000.0,
        "v_end": float(cycle[-1]["Vout(mv)"]) / 1000.0,
    }


def is_full_cycle(cycle, items, kind):
    """Проверяет, что цикл полный по критерию напряжения из ТЗ.

    Для заряда: старт около минимального напряжения, конец — около максимального.
    Для разряда — наоборот. Допуски: 10% на старт, 2% на конец.
    """
    params = {it["key"]: it for it in items}
    if "DV" not in params or "CV" not in params or "Cells" not in params:
        return False

    cells = params["Cells"]["value"]
    v_min = params["DV"]["value"] / 1000.0 * cells
    v_max = params["CV"]["value"] / 1000.0 * cells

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


def build_totals(cycles, items, dt):
    """Считает итоговую статистику по всем рабочим циклам.

    Возвращает словарь со средними, разбросами и счётчиками циклов.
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

    total_time = sum(s["duration_s"] for s in summaries)

    return {
        "summaries": summaries,
        "charges": charges,
        "discharges": discharges,
        "full_charges": full_charges,
        "full_discharges": full_discharges,
        "cap_chg_avg": average([s["cap_ah"] for s in charges]),
        "cap_chg_spread": spread_percent([s["cap_ah"] for s in charges]),
        "cap_dsc_avg": average([s["cap_ah"] for s in discharges]),
        "cap_dsc_spread": spread_percent([s["cap_ah"] for s in discharges]),
        "ene_chg_avg": average([s["energy_wh"] for s in charges]),
        "ene_chg_spread": spread_percent([s["energy_wh"] for s in charges]),
        "ene_dsc_avg": average([s["energy_wh"] for s in discharges]),
        "ene_dsc_spread": spread_percent([s["energy_wh"] for s in discharges]),
        "time_chg_avg": average([s["duration_s"] for s in full_charges]),
        "time_chg_spread": spread_percent([s["duration_s"] for s in full_charges]),
        "time_dsc_avg": average([s["duration_s"] for s in full_discharges]),
        "time_dsc_spread": spread_percent([s["duration_s"] for s in full_discharges]),
        "cyc_chg": len(charges),
        "cyc_chg_full": len(full_charges),
        "cyc_dsc": len(discharges),
        "cyc_dsc_full": len(full_discharges),
        "time_total": total_time,
    }
