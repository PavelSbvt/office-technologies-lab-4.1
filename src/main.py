import sys
from pathlib import Path

from core.calculations import build_totals
from core.fonts import setup_fonts
from core.report import build_pdf
from parser.parser import (
    detect_dt, is_active_cycle, parse_data, parse_int_res, parse_items,
    parse_log_file, split_cycles,
)
from utils.output_rich import Rich


def process_file(filepath):
    """Полный цикл обработки одного файла: парсинг, расчёт, PDF."""
    Rich.simple_log(f"Обработка файла {filepath}")
    sections = parse_log_file(filepath)

    items = parse_items(sections.get("Items", []))
    header, rows = parse_data(sections.get("Data", []))
    int_res = parse_int_res(sections.get("End", []))

    if not rows:
        raise ValueError("В секции Data нет данных")
    if int_res:
        items.append({"key": "IntRes", "value": int_res, "units": ""})

    dt = detect_dt(rows)
    Rich.debug_log(f"Колонок в Data: {len(header)}, строк: {len(rows)}, dt={dt} с")

    all_chunks = split_cycles(rows, dt)
    active = [c for c in all_chunks if is_active_cycle(c)]
    Rich.simple_log(f"Всего кусков: {len(all_chunks)}, рабочих циклов: {len(active)}")

    totals = build_totals(active, items, dt, rows)
    setup_fonts()
    Rich.print_table(
        "Итоги",
        ["Показатель", "Значение"],
        [
            ["Зарядная ёмкость", f"{totals['cap_chg_avg_mah']:.0f} mAh"],
            ["Разрядная ёмкость", f"{totals['cap_dsc_avg_mah']:.0f} mAh"],
            ["Зарядная энергия", f"{totals['ene_chg_avg_mwh']:.0f} mWh"],
            ["Разрядная энергия", f"{totals['ene_dsc_avg_mwh']:.0f} mWh"],
            ["Циклов заряда", f"{totals['cyc_chg']} (полных {totals['cyc_chg_full']})"],
            ["Циклов разряда", f"{totals['cyc_dsc']} (полных {totals['cyc_dsc_full']})"],
            ["Общее время", f"{totals['time_total']:.0f} с"],
        ],
    )

    base = Path(filepath).with_suffix("")
    plots_dir = base.parent / "plots"
    pdf_path = base.parent / f"{base.name}_report.pdf"
    build_pdf(items, rows, active, dt, totals, str(pdf_path), str(plots_dir))
    Rich.success_log(f"PDF сохранён: {pdf_path}")
    return pdf_path


def main():
    default = Path("../resources/2024-09-16_21-23-32.tsv")
    try:
        from gui.gui import run_gui
    except ImportError:
        Rich.simple_log("PyQt6 недоступен, обрабатываем файл из консоли")
        try:
            process_file(str(default))
        except Exception as exc:
            Rich.log_error("Ошибка обработки", str(exc))
        return

    run_gui(process_file)


if __name__ == "__main__":
    main()
