import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak,
)
from reportlab.lib import colors

from parser.parser import time_to_seconds
from core.calculations import build_totals


def _series(cycle, dt):
    """Готовит числовые ряды для построения графиков одного цикла."""
    t0 = time_to_seconds(cycle[0]["Time(h/m/s)"])
    t = [time_to_seconds(r["Time(h/m/s)"]) - t0 for r in cycle]
    v = [float(r["Vout(mv)"]) / 1000.0 for r in cycle]
    i = [abs(float(r["Iout(mA)"])) / 1000.0 for r in cycle]
    p = [vi * ii for vi, ii in zip(v, i)]
    cap = [float(r["Capa(mah)"]) / 1000.0 for r in cycle]
    energy = []
    e = 0.0
    for vi, ii in zip(v, i):
        e += vi * ii * dt / 3600.0
        energy.append(e)
    return t, v, i, p, cap, energy


def save_cycle_plots(cycle, index, dt, out_dir):
    """Сохраняет набор графиков для одного цикла и возвращает список путей."""
    os.makedirs(out_dir, exist_ok=True)
    t, v, i, p, cap, energy = _series(cycle, dt)
    paths = []

    fig, ax1 = plt.subplots(figsize=(10, 4))
    ax1.plot(t, v, "b-", label="V")
    ax1.set_xlabel("Время, с")
    ax1.set_ylabel("Напряжение, В", color="b")
    ax2 = ax1.twinx()
    ax2.plot(t, i, "r-", label="|I|")
    ax2.set_ylabel("Ток, А", color="r")
    ax1.set_title(f"Цикл {index}: напряжение и ток")
    fig.tight_layout()
    path = f"{out_dir}/cycle_{index}_vi.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(t, p, "k-")
    ax.set_xlabel("Время, с")
    ax.set_ylabel("Мощность, Вт")
    ax.set_title(f"Цикл {index}: мощность")
    fig.tight_layout()
    path = f"{out_dir}/cycle_{index}_p.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    fig, ax1 = plt.subplots(figsize=(10, 4))
    ax1.plot(t, cap, "g-")
    ax1.set_xlabel("Время, с")
    ax1.set_ylabel("Ёмкость, А·ч", color="g")
    ax2 = ax1.twinx()
    ax2.plot(t, energy, "m-")
    ax2.set_ylabel("Энергия, Вт·ч", color="m")
    ax1.set_title(f"Цикл {index}: ёмкость и энергия")
    fig.tight_layout()
    path = f"{out_dir}/cycle_{index}_ce.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    exttmp = [float(r["exttmp(C)"]) for r in cycle]
    if max(exttmp) > 0:
        fig, ax = plt.subplots(figsize=(10, 4))
        ax.plot(t, exttmp, "orange")
        ax.set_xlabel("Время, с")
        ax.set_ylabel("Температура батареи, °C")
        ax.set_title(f"Цикл {index}: температура")
        fig.tight_layout()
        path = f"{out_dir}/cycle_{index}_tmp.png"
        fig.savefig(path)
        plt.close(fig)
        paths.append(path)

    cell_keys = [k for k in cycle[0] if k.startswith("B") and k.endswith("(mv)")]
    has_cells = any(float(r[k]) > 0 for r in cycle for k in cell_keys)
    if has_cells:
        fig, ax = plt.subplots(figsize=(10, 4))
        for k in cell_keys:
            ax.plot(t, [float(r[k]) / 1000.0 for r in cycle], label=k)
        ax.set_xlabel("Время, с")
        ax.set_ylabel("Напряжение ячейки, В")
        ax.set_title(f"Цикл {index}: ячейки")
        ax.legend(fontsize=6)
        fig.tight_layout()
        path = f"{out_dir}/cycle_{index}_cells.png"
        fig.savefig(path)
        plt.close(fig)
        paths.append(path)

    return paths


def save_overall_plots(rows, dt, out_dir):
    """Строит общие графики за всё время тестирования с устранением разрывов."""
    os.makedirs(out_dir, exist_ok=True)

    # Нормализованное время: накапливаем интервалы, разрывы считаем шагом dt.
    norm_t = [0]
    for i in range(1, len(rows)):
        t_prev = time_to_seconds(rows[i - 1]["Time(h/m/s)"])
        t_cur = time_to_seconds(rows[i]["Time(h/m/s)"])
        delta = t_cur - t_prev
        if delta <= 0 or delta > dt * 2:
            delta = dt
        norm_t.append(norm_t[-1] + delta)

    v = [float(r["Vout(mv)"]) / 1000.0 for r in rows]
    i = [abs(float(r["Iout(mA)"])) / 1000.0 for r in rows]
    p = [vi * ii for vi, ii in zip(v, i)]
    cap = [float(r["Capa(mah)"]) / 1000.0 for r in rows]
    energy = []
    e = 0.0
    for vi, ii in zip(v, i):
        e += vi * ii * dt / 3600.0
        energy.append(e)

    paths = []

    fig, ax1 = plt.subplots(figsize=(12, 4))
    ax1.plot(norm_t, v, "b-")
    ax1.set_ylabel("Напряжение, В", color="b")
    ax2 = ax1.twinx()
    ax2.plot(norm_t, i, "r-")
    ax2.set_ylabel("Ток, А", color="r")
    ax1.set_title("Общий график: напряжение и ток")
    fig.tight_layout()
    path = f"{out_dir}/overall_vi.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(norm_t, p, "k-")
    ax.set_ylabel("Мощность, Вт")
    ax.set_title("Общий график: мощность")
    fig.tight_layout()
    path = f"{out_dir}/overall_p.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    fig, ax1 = plt.subplots(figsize=(12, 4))
    ax1.plot(norm_t, cap, "g-")
    ax1.set_ylabel("Ёмкость, А·ч", color="g")
    ax2 = ax1.twinx()
    ax2.plot(norm_t, energy, "m-")
    ax2.set_ylabel("Энергия, Вт·ч", color="m")
    ax1.set_title("Общий график: ёмкость и энергия")
    fig.tight_layout()
    path = f"{out_dir}/overall_ce.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    cell_keys = [k for k in rows[0] if k.startswith("B") and k.endswith("(mv)")]
    if any(float(r[k]) > 0 for r in rows for k in cell_keys):
        fig, ax = plt.subplots(figsize=(12, 4))
        for k in cell_keys:
            ax.plot(norm_t, [float(r[k]) / 1000.0 for r in rows], label=k)
        ax.set_ylabel("Напряжение ячейки, В")
        ax.set_title("Общий график: ячейки")
        ax.legend(fontsize=6)
        fig.tight_layout()
        path = f"{out_dir}/overall_cells.png"
        fig.savefig(path)
        plt.close(fig)
        paths.append(path)

    exttmp = [float(r["exttmp(C)"]) for r in rows]
    intmp = [float(r["inTmp(C)"]) for r in rows]
    fig, ax = plt.subplots(figsize=(12, 4))
    if max(exttmp) > 0:
        ax.plot(norm_t, exttmp, "orange", label="Батарея")
    ax.plot(norm_t, intmp, "purple", label="Зарядное устройство")
    ax.set_ylabel("Температура, °C")
    ax.set_title("Общий график: температуры")
    ax.legend(fontsize=8)
    fig.tight_layout()
    path = f"{out_dir}/overall_tmp.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    vin = [float(r["Vin(mv)"]) / 1000.0 for r in rows]
    iin = [abs(float(r["Iin(mA)"])) / 1000.0 for r in rows]
    fig, ax1 = plt.subplots(figsize=(12, 4))
    ax1.plot(norm_t, vin, "b-")
    ax1.set_ylabel("Напряжение входа, В", color="b")
    ax2 = ax1.twinx()
    ax2.plot(norm_t, iin, "r-")
    ax2.set_ylabel("Ток входа, А", color="r")
    ax1.set_title("Общий график: вход")
    fig.tight_layout()
    path = f"{out_dir}/overall_in.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(norm_t, [vi * ii for vi, ii in zip(vin, iin)], "k-")
    ax.set_ylabel("Мощность входа, Вт")
    ax.set_title("Общий график: мощность входа")
    fig.tight_layout()
    path = f"{out_dir}/overall_pin.png"
    fig.savefig(path)
    plt.close(fig)
    paths.append(path)

    return paths


def _items_table(items):
    """Готовит таблицу параметров Items в 4 столбца."""
    cells = []
    for it in items:
        value = it["value"]
        if isinstance(value, float):
            value_str = f"{value:g} {it['units']}".strip()
        else:
            value_str = f"{value} {it['units']}".strip()
        cells.append([it["key"], value_str])
    rows = []
    for i in range(0, len(cells), 2):
        left = cells[i]
        right = cells[i + 1] if i + 1 < len(cells) else ["", ""]
        rows.append(left + right)
    return rows


def build_pdf(items, rows, cycles, dt, totals, pdf_path, plots_dir):
    """Собирает PDF-отчёт по результатам анализа лога."""
    doc = SimpleDocTemplate(pdf_path, pagesize=A4,
                            leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("Отчёт по тестированию аккумулятора", styles["Title"]))
    story.append(Spacer(1, 10))

    story.append(Paragraph("Параметры тестирования (Items)", styles["Heading2"]))
    items_rows = _items_table(items)
    table = Table(items_rows, colWidths=[4.5 * cm, 4.5 * cm, 4.5 * cm, 4.5 * cm])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, -1), colors.whitesmoke),
    ]))
    story.append(table)
    story.append(Spacer(1, 10))

    story.append(Paragraph("Итоговые показатели", styles["Heading2"]))
    summary_rows = [
        ["Параметр", "Значение"],
        ["Разрядная ёмкость (среднее)", f"{totals['cap_dsc_avg']:.3f} А·ч (разброс {totals['cap_dsc_spread']:.1f}%)"],
        ["Зарядная ёмкость (среднее)", f"{totals['cap_chg_avg']:.3f} А·ч (разброс {totals['cap_chg_spread']:.1f}%)"],
        ["Разрядная энергия (среднее)", f"{totals['ene_dsc_avg']:.3f} Вт·ч (разброс {totals['ene_dsc_spread']:.1f}%)"],
        ["Зарядная энергия (среднее)", f"{totals['ene_chg_avg']:.3f} Вт·ч (разброс {totals['ene_chg_spread']:.1f}%)"],
        ["Длительность полного заряда", f"{totals['time_chg_avg']:.0f} с (разброс {totals['time_chg_spread']:.1f}%)"],
        ["Длительность полного разряда", f"{totals['time_dsc_avg']:.0f} с (разброс {totals['time_dsc_spread']:.1f}%)"],
        ["Циклов заряда (всего / полных)", f"{totals['cyc_chg']} / {totals['cyc_chg_full']}"],
        ["Циклов разряда (всего / полных)", f"{totals['cyc_dsc']} / {totals['cyc_dsc_full']}"],
        ["Общая длительность тестирования", f"{totals['time_total']:.0f} с"],
    ]
    table = Table(summary_rows, colWidths=[9 * cm, 9 * cm])
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
    ]))
    story.append(table)
    story.append(PageBreak())

    for idx, cycle in enumerate(cycles):
        info = totals["summaries"][idx]
        story.append(Paragraph(
            f"Цикл {idx + 1} ({info['kind']})",
            styles["Heading2"],
        ))
        cycle_rows = [
            ["Показатель", "Значение"],
            ["Длительность", f"{info['duration_s']} с"],
            ["Начальное напряжение", f"{info['v_start']:.3f} В"],
            ["Конечное напряжение", f"{info['v_end']:.3f} В"],
            ["Ёмкость", f"{info['cap_ah']:.3f} А·ч"],
            ["Энергия", f"{info['energy_wh']:.3f} Вт·ч"],
        ]
        table = Table(cycle_rows, colWidths=[9 * cm, 9 * cm])
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ]))
        story.append(table)
        story.append(Spacer(1, 6))

        for path in save_cycle_plots(cycle, idx, dt, plots_dir):
            story.append(Image(path, width=17 * cm, height=7 * cm))
            story.append(Spacer(1, 4))
        story.append(PageBreak())

    story.append(Paragraph("Общие графики", styles["Heading2"]))
    for path in save_overall_plots(rows, dt, plots_dir):
        story.append(Image(path, width=17 * cm, height=6 * cm))
        story.append(Spacer(1, 4))

    doc.build(story)
    return pdf_path
