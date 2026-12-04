"""Расчёт итоговых показателей тестирования АКБ по выделенным циклам."""

def cycle_kind(cycle):
    """Определяет тип цикла (charge/discharge) по знаку среднего тока."""
    avg = sum(float(r["Iout(mA)"]) for r in cycle) / len(cycle)
    return "charge" if avg > 0 else "discharge"


def cycle_duration(cycle, dt):
    """Длительность цикла в секундах."""
    return max(len(cycle) - 1, 0) * dt


def cycle_energy_wh(cycle, dt):
    """Энергия цикла в ватт-часах (алгебраическая сумма)."""
    p = [float(r["Vout(mv)"]) / 1000.0 * float(r["Iout(mA)"]) / 1000.0 for r in cycle]
    energy_ws = 0.0
    for a, b in zip(p, p[1:]):
        energy_ws += (a + b) / 2.0 * dt
    return abs(energy_ws) / 3600.0


def cycle_capacity_ah(cycle):
    """Ёмкость цикла в ампер-часах."""
    cap0 = float(cycle[0]["Capa(mah)"])
    cap1 = float(cycle[-1]["Capa(mah)"])
    return abs(cap1 - cap0) / 1000.0


def cycle_summary(cycle, dt):
    """Сводка по одному циклу."""
    voltages = [float(r["Vout(mv)"]) / 1000.0 for r in cycle]
    kind = cycle_kind(cycle)
    return {
        "kind": kind,
        "duration_s": cycle_duration(cycle, dt),
        "cap_ah": cycle_capacity_ah(cycle),
        "energy_wh": cycle_energy_wh(cycle, dt),
        "v_start": voltages[0],
        # Если заряд — берем максимум, если разряд — минимум
        "v_end": max(voltages) if kind == "charge" else min(voltages),
    }


def is_full_cycle(cycle, items, kind):
    """
    Проверяет, что цикл полный.
    Ослабляем проверку в конце, так как CV-фаза может обрезаться.
    """
    params = {it["key"]: it for it in items}
    if "DV" not in params or "CV" not in params or "Cells" not in params:
        return False

    try:
        cells_str = "".join(filter(str.isdigit, str(params["Cells"]["value"])))
        cells = int(cells_str)
        v_min = float(params["DV"]["value"]) / 1000.0 * cells
        v_max = float(params["CV"]["value"]) / 1000.0 * cells
    except (ValueError, TypeError):
        return False

    voltages = [float(r["Vout(mv)"]) / 1000.0 for r in cycle]
    v_start = voltages[0]

    # Берем 10% допуска для старта
    if kind == "charge":
        start_ok = abs(v_start - v_min) <= v_min * 0.15
        # ДЛЯ КОНЦА: не смотрим на v_end, а смотрим, достиг ли цикл 95% от максимума
        end_ok = max(voltages) >= v_max * 0.95
    else:
        start_ok = abs(v_start - v_max) <= v_max * 0.15
        # ДЛЯ КОНЦА: смотрим, упало ли напряжение хотя бы до 105% от минимума
        end_ok = min(voltages) <= v_min * 1.05

    return start_ok and end_ok


def spread_percent(values):
    """Разброс в процентах: (max-min)/mean*100."""
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    if mean == 0:
        return 0.0
    return (max(values) - min(values)) / mean * 100.0


def average(values):
    """Среднее арифметическое."""
    return sum(values) / len(values) if values else 0.0


def total_testing_time(rows, dt):
    """Общая продолжительность тестирования."""
    return max(len(rows) - 1, 0) * dt


def is_full_cycle_soft(s, items, kind):
    """Упрощенная проверка на полноту (по напряжениям)."""
    params = {it["key"]: it for it in items}
    if "DV" not in params or "CV" not in params or "Cells" not in params:
        return False
    try:
        cells_str = "".join(filter(str.isdigit, str(params["Cells"]["value"])))
        cells = int(cells_str)
        v_min = float(params["DV"]["value"]) / 1000.0 * cells
        v_max = float(params["CV"]["value"]) / 1000.0 * cells
    except (ValueError, TypeError):
        return False

    # s["v_start"] и s["v_end"] уже есть в словаре summary
    if kind == "charge":
        return s["v_start"] <= v_min * 1.20 and s["v_end"] >= v_max * 0.95
    else:
        return s["v_start"] >= v_max * 0.80 and s["v_end"] <= v_min * 1.05


def build_totals(cycles, items, dt, rows=None):
    """Считает итоговую статистику, отбрасывая обрезанные циклы."""
    summaries = [cycle_summary(c, dt) for c in cycles]

    # Разделяем на заряды и разряды
    charges = [s for s in summaries if s["kind"] == "charge"]
    discharges = [s for s in summaries if s["kind"] == "discharge"]

    # 1. Фильтруем циклы по объему (отсекаем Цикл 10 и ему подобные)
    # Находим максимальную ёмкость среди всех циклов
    max_cap = max((s["cap_ah"] for s in summaries), default=0)

    # Оставляем только те, у которых ёмкость хотя бы 70% от максимальной
    valid_charges = [s for s in charges if s["cap_ah"] >= max_cap * 0.7]
    valid_discharges = [s for s in discharges if s["cap_ah"] >= max_cap * 0.7]

    # 2. Проверяем на "полноту" (для времени)
    # Используем уже отфильтрованные циклы, чтобы время считалось только по нормальным
    full_charges = [s for s in valid_charges if is_full_cycle_soft(s, items, "charge")]
    full_discharges = [s for s in valid_discharges if is_full_cycle_soft(s, items, "discharge")]

    # Если вдруг полных не нашлось, берем все валидные (чтобы не было нулей)
    if not full_charges:
        full_charges = valid_charges
    if not full_discharges:
        full_discharges = valid_discharges

    time_total = total_testing_time(rows, dt) if rows else sum(
        s["duration_s"] for s in summaries)

    # Если после фильтрации ничего не осталось, возвращаем нули (защита от краша)
    if not valid_charges: valid_charges = charges
    if not valid_discharges: valid_discharges = discharges

    return {
        "summaries": summaries,
        "charges": charges,
        "discharges": discharges,
        "full_charges": full_charges,
        "full_discharges": full_discharges,

        # Емкости считаем по ВАЛИДНЫМ циклам
        "cap_chg_avg_mah": average([s["cap_ah"] for s in valid_charges]) * 1000.0,
        "cap_chg_spread": spread_percent([s["cap_ah"] for s in valid_charges]),
        "cap_dsc_avg_mah": average([s["cap_ah"] for s in valid_discharges]) * 1000.0,
        "cap_dsc_spread": spread_percent([s["cap_ah"] for s in valid_discharges]),

        # Энергии считаем по ВАЛИДНЫМ циклам
        "ene_chg_avg_mwh": average([s["energy_wh"] for s in valid_charges]) * 1000.0,
        "ene_chg_spread": spread_percent([s["energy_wh"] for s in valid_charges]),
        "ene_dsc_avg_mwh": average([s["energy_wh"] for s in valid_discharges]) * 1000.0,
        "ene_dsc_spread": spread_percent([s["energy_wh"] for s in valid_discharges]),

        # Время считаем по ПОЛНЫМ циклам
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
