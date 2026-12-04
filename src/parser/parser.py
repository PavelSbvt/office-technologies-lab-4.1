"""Разбор TSV-лога «умного» зарядного устройства: секции, Data, рабочие циклы.

Лог состоит из секций вида ==Items==, ==Data==, ==End==, ==Error==.
Внутри секции значения разделены пробелами/табуляцией в любом количестве.
"""

import re
from collections import Counter

SECTION_RE = re.compile(r"^==(.+)==$")
"""Шаблон заголовка секции: ==Section Title=="""

NUMERIC_RE = re.compile(r"^(-?\d+(?:\.\d+)?)([a-zA-Z°%]*)$")
"""Числовой параметр формата ValueUnits, например '1000mA' или '4180mV'."""

REST_MAX_CURRENT = 50.0
"""Порог тока (мА): если во всём куске |Iout| не выше — это состояние покоя."""


def parse_log_file(filepath: str) -> dict:
    """Читает лог-файл и разбивает его на секции.

    :param filepath: путь к TSV-файлу лога
    :return: словарь {название секции: [строки секции]}
    """
    sections: dict = {}
    current = None
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            m = SECTION_RE.match(stripped)
            if m:
                current = m.group(1).strip()
                sections.setdefault(current, [])
                continue
            if current is not None:
                sections[current].append(stripped)
    return sections


def parse_items(lines: list) -> list:
    """Разбирает секцию Items (или End) в список параметров.

    Числовой параметр ValueUnits даёт value: float и units: строку,
    текстовый (например Type:LiPo, Cells:2S) — value: строку и units: ''.
    """
    items = []
    for line in lines:
        for part in re.split(r"[\s]+", line):
            if not part or ":" not in part:
                continue
            key, rest = part.split(":", 1)
            m = NUMERIC_RE.match(rest)
            if m:
                items.append({"key": key, "value": float(m.group(1)),
                              "units": m.group(2)})
            else:
                items.append({"key": key, "value": rest, "units": ""})
    return items


def parse_int_res(lines: list) -> list:
    """Извлекает значения IntRes из секции End (строка целиком, несколько чисел)."""
    for line in lines:
        if line.split(":", 1)[0].strip() == "IntRes":
            _, rest = line.split(":", 1)
            return [float(x) for x in re.split(r"[\s]+", rest) if x]
    return []


def parse_data(lines: list) -> tuple:
    """Разбирает секцию Data. Возвращает (заголовок, список строк-словарей).

    Строки с числом полей, не совпадающим с заголовком, пропускаются —
    это часть «проверки корректности данных».
    """
    if not lines:
        return [], []
    header = re.split(r"[\s]+", lines[0])
    rows = []
    for line in lines[1:]:
        values = re.split(r"[\s]+", line)
        if len(values) != len(header):
            continue
        rows.append(dict(zip(header, values)))
    return header, rows


def time_to_seconds(t: str) -> int:
    """Переводит отметку h:m:s (без ведущих нулей) в секунды."""
    parts = t.split(":")
    if len(parts) != 3:
        raise ValueError(f"Неожиданный формат времени: {t!r}")
    h, m, s = (int(p) for p in parts)
    return h * 3600 + m * 60 + s


def detect_dt(rows: list) -> int:
    """Шаг записи (сек): самый частый положительный интервал по ВСЕМУ файлу.

    Раньше сканировались только первые 200 строк — на длинных логах
    это могло дать неверный шаг.
    """
    diffs: Counter = Counter()
    prev = None
    for r in rows:
        t = time_to_seconds(r["Time(h/m/s)"])
        if prev is not None and t > prev:
            diffs[t - prev] += 1
        prev = t
    return diffs.most_common(1)[0][0] if diffs else 1


def is_active_cycle(cycle: list, threshold: float = REST_MAX_CURRENT) -> bool:
    """Кусок данных — рабочий цикл, а не состояние покоя?

    Покой определяется по току: во всём куске |Iout| не превышает порог.
    Проверка по максимуму, а не по среднему, чтобы не терять «хвосты»
    цикла (стадию CV заряда, где ток затухает).
    """
    if not cycle or len(cycle) < 2:
        return False
    return max(abs(float(r["Iout(mA)"])) for r in cycle) > threshold


def _raw_chunks(rows: list, dt: int, gap_factor: int = 2) -> list:
    """Первичное деление потока строк на куски по границам времени.

    Граница куска: строка с t=0 (сброс времени = начало нового цикла),
    откат времени назад или скачок вперёд больше gap_factor*dt.
    """
    chunks = []
    current = [rows[0]]
    prev_t = time_to_seconds(rows[0]["Time(h/m/s)"])
    for row in rows[1:]:
        t = time_to_seconds(row["Time(h/m/s)"])
        if t == 0 or t < prev_t or (t - prev_t) > dt * gap_factor:
            chunks.append(current)
            current = [row]
        else:
            current.append(row)
        prev_t = t
    chunks.append(current)
    return chunks


def split_cycles(rows: list, dt: int, threshold: float = REST_MAX_CURRENT) -> list:
    """Выделяет из секции Data рабочие циклы заряда/разряда АКБ.

    По ТЗ рабочий цикл всегда начинается с отметки 0:0:0, а между циклами
    бывают состояния покоя (начинаются с произвольной отметки времени) и
    «баг прошивки»: время в начале покоя может прыгать в обе стороны.
    Алгоритм:
      1) поток режется на куски по границам времени (_raw_chunks);
      2) куски с нулевым током (покой) отбрасываются;
      3) активный кусок, начавшийся с ненулевой отметки, приклеивается к
         текущему циклу — так переживаются пропуски записей внутри цикла;
      4) новый цикл открывает кусок, начинающийся с 0:0:0.
    """
    if not rows:
        return []
    cycles = []
    current = None
    for chunk in _raw_chunks(rows, dt):
        starts_at_zero = time_to_seconds(chunk[0]["Time(h/m/s)"]) == 0
        active = is_active_cycle(chunk, threshold)
        if starts_at_zero:
            if current is not None:
                cycles.append(current)
            current = list(chunk) if active else None
        elif active and current is not None:
            current.extend(chunk)
        # прочие куски — покой или данные до начала первого цикла
    if current is not None:
        cycles.append(current)
    return cycles


def diagnose(rows: list) -> None:
    """Диагностика шкалы времени: распределение интервалов и скачков.

    Запускается отдельно: python -m parser.parser resources/file.tsv
    """
    diffs: Counter = Counter()
    neg = zero = 0
    prev = None
    for r in rows:
        t = time_to_seconds(r["Time(h/m/s)"])
        if prev is not None:
            d = t - prev
            if d < 0:
                neg += 1
            elif d == 0:
                zero += 1
            else:
                diffs[d] += 1
        prev = t
    print(f"строк Data: {len(rows)}")
    print(f"откатов времени назад: {neg}, повторов времени: {zero}")
    print("топ-10 интервалов:", diffs.most_common(10))
    print("начал циклов (t=0:0:0):",
          sum(1 for r in rows if time_to_seconds(r["Time(h/m/s)"]) == 0))


if __name__ == "__main__":
    import sys

    from parser.parser import parse_log_file as _plf  # noqa: E402

    _sections = _plf(sys.argv[1])
    _h, _r = parse_data(_sections.get("Data", []))
    diagnose(_r)
