"""Генерация PDF-отчёта по результатам анализа лога зарядного устройства.

Используемые сторонние библиотеки:
- matplotlib — построение графиков (сохраняются в PNG и вставляются в PDF);
- reportlab (platypus) — вёрстка PDF-документа, таблицы, стили;
- core.fonts — регистрация кириллического TTF-шрифта (иначе русский текст
  в PDF отображается битыми символами, т.к. встроенные шрифты Helvetica не
  содержат кириллицу).
"""

import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from core.calculations import build_totals
from core.fonts import FONT_BOLD, FONT_NAME, setup_fonts
from parser.parser import time_to_seconds


def _fmt_hms(seconds):
    """Форматирует длительность в виде ч:мм:сс."""
    seconds = int(round(seconds))
    return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def _series(rows, dt):
    """Готовит числовые ряды для графиков, нормализуя время и корректно считая энергию."""

    # 1. Нормализуем время, чтобы убрать баги с прыжками в логе
    t = [idx * dt for idx in range(len(rows))]

    v = [float(r["Vout(mv)"]) / 1000.0 for r in rows]

    # Для графиков тока и мощности используем модуль (как требует ТЗ)
    i_abs = [abs(float(r["Iout(mA)"])) / 1000.0 for r in rows]
    p_abs = [vi * ii for vi, ii in zip(v, i_abs)]

    # Для интеграла энергии используем реальный ток (со знаком минус при разряде)
    i_signed = [float(r["Iout(mA)"]) / 1000.0 for r in rows]
    p_signed = [vi * ii for vi, ii in zip(v, i_signed)]

    cap = [float(r["Capa(mah)"]) / 1000.0 for r in rows]

    # Интеграл мощности по времени (метод трапеций), Вт·ч (теперь энергия будет расти и падать)
    energy = [0.0]
    for a, b in zip(p_signed, p_signed[1:]):
        energy.append(energy[-1] + (a + b) / 2.0 * dt / 3600.0)

    exttmp = [float(r["exttmp(C)"]) for r in rows]
    intmp = [float(r["inTmp(C)"]) for r in rows]
    vin = [float(r["Vin(mv)"]) / 1000.0 for r in rows]
    iin = [abs(float(r["Iin(mA)"])) / 1000.0 for r in rows]

    import re
    cell_keys = sorted(
        (k for k in rows[0] if re.fullmatch(r"B\d+\(mv\)", k)),
        key=lambda k: int(re.search(r"\d+", k).group()),
    )

    cells = {k: [float(r[k]) / 1000.0 for r in rows] for k in cell_keys}

    # Обрати внимание: ключ "i" теперь содержит модуль (для графиков),
    # а энергия считается по реальному току.
    return {"t": t, "v": v, "i": i_abs, "p": p_abs, "cap": cap, "energy": energy,
            "exttmp": exttmp, "intmp": intmp, "vin": vin, "iin": iin,
            "cells": cells}


def _save(fig, out_dir, name, paths):
    """Сохраняет фигуру в PNG и закрывает её; путь добавляет в список paths."""
    path = os.path.join(out_dir, name)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    paths.append(path)


def _plot_vi(s, title, out_dir, name, paths):
    """График: напряжение (левая Y) и модуль тока (правая Y) от времени."""
    fig, ax1 = plt.subplots(figsize=(10, 4))
    ax1.plot(s["t"], s["v"], "b-")
    ax1.set_xlabel("Время, с")
    ax1.set_ylabel("Напряжение, В", color="b")
    ax1.tick_params(axis="y", labelcolor="b")
    ax2 = ax1.twinx()
    ax2.plot(s["t"], s["i"], "r-")
    ax2.set_ylabel("Ток, А", color="r")
    ax2.tick_params(axis="y", labelcolor="r")
    ax1.set_title(title)
    fig.tight_layout()
    _save(fig, out_dir, name, paths)


def save_cycle_plots(cycle, index, dt, out_dir):
    """Сохраняет набор графиков для одного цикла; возвращает список путей."""
    os.makedirs(out_dir, exist_ok=True)
    s = _series(cycle, dt)
    paths = []
    tag = f"cycle_{index}"

    _plot_vi(s, f"Цикл {index}: напряжение и ток батареи", out_dir,
             f"{tag}_vi.png", paths)

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(s["t"], s["p"], "k-")
    ax.set_xlabel("Время, с")
    ax.set_ylabel("Мощность, Вт")
    ax.set_title(f"Цикл {index}: мощность на батарее")
    fig.tight_layout()
    _save(fig, out_dir, f"{tag}_p.png", paths)

    fig, ax1 = plt.subplots(figsize=(10, 4))
    ax1.plot(s["t"], s["cap"], "g-")
    ax1.set_xlabel("Время, с")
    ax1.set_ylabel("Ёмкость, А·ч", color="g")
    ax1.tick_params(axis="y", labelcolor="g")
    ax2 = ax1.twinx()
    ax2.plot(s["t"], s["energy"], "m-")
    ax2.set_ylabel("Энергия, Вт·ч", color="m")
    ax2.tick_params(axis="y", labelcolor="m")
    ax1.set_title(f"Цикл {index}: ёмкость и энергия")
    fig.tight_layout()
    _save(fig, out_dir, f"{tag}_ce.png", paths)

    # Температура батареи — только если поднималась выше нуля
    # (отрицательная температура = внешний датчик не подключён)
    if max(s["exttmp"]) > 0:
        fig, ax = plt.subplots(figsize=(10, 4))
        ax.plot(s["t"], s["exttmp"], color="tab:orange")
        ax.set_xlabel("Время, с")
        ax.set_ylabel("Температура, °C")
        ax.set_title(f"Цикл {index}: температура батареи")
        fig.tight_layout()
        _save(fig, out_dir, f"{tag}_tmp.png", paths)

    # Напряжения ячеек — только если хотя бы одна ячейка показывала > 0
    if any(max(vals) > 0 for vals in s["cells"].values()):
        fig, ax = plt.subplots(figsize=(10, 4))
        for k, vals in s["cells"].items():
            if max(vals) > 0:
                ax.plot(s["t"], vals, label=k[:-5])
        ax.set_xlabel("Время, с")
        ax.set_ylabel("Напряжение ячейки, В")
        ax.set_title(f"Цикл {index}: напряжения ячеек")
        ax.legend(fontsize=8)
        fig.tight_layout()
        _save(fig, out_dir, f"{tag}_cells.png", paths)

    return paths


def save_overall_plots(rows, dt, out_dir):
    """Общие графики за всё тестирование с нормализованной шкалой времени.

    Разрывы устраняются: шаг между соседними записями всегда считается
    равным dt (допущение из ТЗ), поэтому шкала — просто индекс*N*dt.
    """
    os.makedirs(out_dir, exist_ok=True)
    s = _series(rows, dt)
    s["t"] = [idx * dt for idx in range(len(rows))]  # нормализованное время
    paths = []

    _plot_vi(s, "Напряжение и ток батареи (весь лог)", out_dir,
             "overall_vi.png", paths)

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(s["t"], s["p"], "k-")
    ax.set_xlabel("Время, с")
    ax.set_ylabel("Мощность, Вт")
    ax.set_title("Мощность на батарее (весь лог)")
    fig.tight_layout()
    _save(fig, out_dir, "overall_p.png", paths)

    fig, ax1 = plt.subplots(figsize=(12, 4))
    ax1.plot(s["t"], s["cap"], "g-")
    ax1.set_xlabel("Время, с")
    ax1.set_ylabel("Ёмкость, А·ч", color="g")
    ax1.tick_params(axis="y", labelcolor="g")
    ax2 = ax1.twinx()
    ax2.plot(s["t"], s["energy"], "m-")
    ax2.set_ylabel("Энергия, Вт·ч", color="m")
    ax2.tick_params(axis="y", labelcolor="m")
    ax1.set_title("Ёмкость и энергия батареи (весь лог)")
    fig.tight_layout()
    _save(fig, out_dir, "overall_ce.png", paths)

    if any(max(vals) > 0 for vals in s["cells"].values()):
        fig, ax = plt.subplots(figsize=(12, 4))
        for k, vals in s["cells"].items():
            if max(vals) > 0:
                ax.plot(s["t"], vals, label=k[:-5])
        ax.set_xlabel("Время, с")
        ax.set_ylabel("Напряжение ячейки, В")
        ax.set_title("Напряжения ячеек (весь лог)")
        ax.legend(fontsize=8)
        fig.tight_layout()
        _save(fig, out_dir, "overall_cells.png", paths)

    # Температуры: батарея — только если поднималась выше нуля; ЗУ — всегда
    fig, ax = plt.subplots(figsize=(12, 4))
    if max(s["exttmp"]) > 0:
        ax.plot(s["t"], s["exttmp"], color="tab:orange", label="Батарея")
    ax.plot(s["t"], s["intmp"], color="tab:purple", label="Зарядное устройство")
    ax.set_xlabel("Время, с")
    ax.set_ylabel("Температура, °C")
    ax.set_title("Температуры (весь лог)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    _save(fig, out_dir, "overall_tmp.png", paths)

    fig, ax1 = plt.subplots(figsize=(12, 4))
    ax1.plot(s["t"], s["vin"], "b-")
    ax1.set_xlabel("Время, с")
    ax1.set_ylabel("Напряжение входа, В", color="b")
    ax1.tick_params(axis="y", labelcolor="b")
    ax2 = ax1.twinx()
    ax2.plot(s["t"], s["iin"], "r-")
    ax2.set_ylabel("Ток входа, А", color="r")
    ax2.tick_params(axis="y", labelcolor="r")
    ax1.set_title("Напряжение и ток на входе (весь лог)")
    fig.tight_layout()
    _save(fig, out_dir, "overall_in.png", paths)

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(s["t"], [vi * ii for vi, ii in zip(s["vin"], s["iin"])], "k-")
    ax.set_xlabel("Время, с")
    ax.set_ylabel("Мощность, Вт")
    ax.set_title("Мощность на входе (весь лог)")
    fig.tight_layout()
    _save(fig, out_dir, "overall_pin.png", paths)

    return paths


def _format_value(item):
    """Форматирует значение параметра Items: пробел перед единицами измерения.

    Для числовых параметров вставляет пробел между значением и единицей;
    списки (IntRes) печатает через запятую; текстовые — как есть.
    """
    value, units = item["value"], item["units"]
    if isinstance(value, list):
        text = ", ".join(f"{x:g}" for x in value)
    elif isinstance(value, float):
        text = f"{value:g}"
    else:
        text = str(value)
    if units:
        text += f" {units}"
    return text


def _items_table(items):
    """Готовит таблицу параметров Items в 4 столбца: парам, знач, парам, знач."""
    pairs = [[it["key"], _format_value(it)] for it in items]
    rows = []
    for i in range(0, len(pairs), 2):
        left = pairs[i]
        right = pairs[i + 1] if i + 1 < len(pairs) else ["", ""]
        rows.append(left + right)
    return rows


def _make_styles():
    """Стили абзацев на базе кириллического TTF-шрифта."""
    base = getSampleStyleSheet()
    styles = {}
    styles["Title"] = ParagraphStyle(
        "RptTitle", parent=base["Title"], fontName=FONT_BOLD, fontSize=18)
    styles["Heading2"] = ParagraphStyle(
        "RptH2", parent=base["Heading2"], fontName=FONT_BOLD, fontSize=14,
        spaceBefore=10, spaceAfter=6)
    styles["Body"] = ParagraphStyle(
        "RptBody", parent=base["BodyText"], fontName=FONT_NAME, fontSize=9)
    return styles


def _styled_table(data, col_widths, header=True):
    """Таблица с сеткой и кириллическим шрифтом во всех ячейках."""
    table = Table(data, colWidths=col_widths)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTNAME", (0, 0), (-1, -1), FONT_NAME),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0 if header else -1), colors.whitesmoke),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    if header:
        style.append(("FONTNAME", (0, 0), (-1, 0), FONT_BOLD))
    table.setStyle(TableStyle(style))
    return table


def build_pdf(items, rows, cycles, dt, totals, pdf_path, plots_dir):
    """Собирает PDF-отчёт по результатам анализа лога.

    :param items: параметры секции Items (+IntRes из End)
    :param rows: все строки секции Data
    :param cycles: список рабочих циклов (кусков строк)
    :param dt: шаг записи, с
    :param totals: итоговая статистика из core.calculations.build_totals
    :param pdf_path: путь итогового PDF
    :param plots_dir: каталог для PNG-графиков
    """
    font, font_bold = setup_fonts()
    styles = _make_styles()

    doc = SimpleDocTemplate(pdf_path, pagesize=A4,
                            leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    story = []

    story.append(Paragraph("Отчёт по тестированию аккумулятора", styles["Title"]))
    story.append(Spacer(1, 10))

    # --- Секция Items -------------------------------------------------------
    story.append(Paragraph("Параметры тестирования (Items)", styles["Heading2"]))
    items_rows = _items_table(items)
    story.append(_styled_table(items_rows, [4.5 * cm] * 4, header=False))
    story.append(Spacer(1, 10))

    # --- Итоговые показатели ------------------------------------------------
    story.append(Paragraph("Итоговые показатели", styles["Heading2"]))
    spread_note = lambda sp: (f", разброс {sp:.1f}%" if sp > 0 else "")
    summary_rows = [
        ["Параметр", "Значение"],
        ["Разрядная ёмкость CapDsc (среднее)",
         f"{totals['cap_dsc_avg_mah']:.0f} mAh{spread_note(totals['cap_dsc_spread'])}"],
        ["Зарядная ёмкость CapChg (среднее)",
         f"{totals['cap_chg_avg_mah']:.0f} mAh{spread_note(totals['cap_chg_spread'])}"],
        ["Разрядная энергия EneDsc (среднее)",
         f"{totals['ene_dsc_avg_mwh']:.0f} mWh{spread_note(totals['ene_dsc_spread'])}"],
        ["Зарядная энергия EneChg (среднее)",
         f"{totals['ene_chg_avg_mwh']:.0f} mWh{spread_note(totals['ene_chg_spread'])}"],
        ["Длительность полного цикла заряда TimeChg",
         f"{_fmt_hms(totals['time_chg_avg'])} (с){spread_note(totals['time_chg_spread'])}"],
        ["Длительность полного цикла разряда TimeDsc",
         f"{_fmt_hms(totals['time_dsc_avg'])} (с){spread_note(totals['time_dsc_spread'])}"],
        ["Циклов заряда CycChg (факт / полных)",
         f"{totals['cyc_chg']} / {totals['cyc_chg_full']}"],
        ["Циклов разряда CycDsc (факт / полных)",
         f"{totals['cyc_dsc']} / {totals['cyc_dsc_full']}"],
        ["Общая продолжительность TimeTotal",
         f"{_fmt_hms(totals['time_total'])} (с)"],
    ]
    story.append(_styled_table(summary_rows, [9 * cm, 9 * cm]))
    story.append(PageBreak())

    # --- Циклы: сводные таблицы + графики -----------------------------------
    kind_ru = {"charge": "заряд", "discharge": "разряд"}
    for idx, cycle in enumerate(cycles, start=1):
        info = totals["summaries"][idx - 1]
        story.append(Paragraph(
            f"Цикл {idx} ({kind_ru[info['kind']]})", styles["Heading2"]))
        cycle_rows = [
            ["Показатель", "Значение"],
            ["Длительность цикла",
             f"{_fmt_hms(info['duration_s'])} (с)"],
            ["Начальное напряжение на батарее", f"{info['v_start']:.3f} В"],
            ["Конечное напряжение на батарее", f"{info['v_end']:.3f} В"],
            ["Принятая (отданная) ёмкость", f"{info['cap_ah']:.3f} А·ч"],
            ["Принятая (отданная) энергия", f"{info['energy_wh']:.3f} Вт·ч"],
        ]
        story.append(_styled_table(cycle_rows, [9 * cm, 9 * cm]))
        story.append(Spacer(1, 6))
        for path in save_cycle_plots(cycle, idx, dt, plots_dir):
            story.append(Image(path, width=17 * cm, height=6.8 * cm))
            story.append(Spacer(1, 4))
        story.append(PageBreak())

    # --- Общие графики --------------------------------------------------------
    story.append(Paragraph("Общие графики за всё время тестирования",
                           styles["Heading2"]))
    for path in save_overall_plots(rows, dt, plots_dir):
        story.append(Image(path, width=17 * cm, height=6.4 * cm))
        story.append(Spacer(1, 4))

    doc.build(story)
    return pdf_path
