import re


def parse_log_file(filepath):
    """Читает лог-файл и разбивает его на секции.

    Возвращает словарь вида {название секции: [строки секции]}.
    """
    sections = {}
    current = None
    with open(filepath, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            m = re.match(r"^==(.+)==$", stripped)
            if m:
                current = m.group(1).strip()
                sections[current] = []
                continue
            if current is not None:
                sections[current].append(line.rstrip("\n"))
    return sections


def parse_items(lines):
    """Разбирает секцию Items (или End) в список параметров.

    Каждый параметр — словарь с ключами key, value, units.
    """
    items = []
    for line in lines:
        for part in re.split(r"[\s\t]+", line.strip()):
            if not part or ":" not in part:
                continue
            key, rest = part.split(":", 1)
            m = re.match(r"^([\d.]+)([a-zA-Z]*)$", rest)
            if m:
                items.append({"key": key, "value": float(m.group(1)), "units": m.group(2)})
            else:
                items.append({"key": key, "value": rest, "units": ""})
    return items


def parse_int_res(lines):
    """Извлекает значения параметра IntRes из секции End.

    IntRes занимает строку целиком и содержит несколько чисел.
    """
    for line in lines:
        if "IntRes" not in line:
            continue
        _, rest = line.split(":", 1)
        return [float(x) for x in re.split(r"[\s\t]+", rest.strip()) if x]
    return []


def parse_data(lines):
    """Разбирает секцию Data.

    Возвращает (заголовок, список строк-словарей).
    """
    if not lines:
        return [], []
    header = re.split(r"[\s\t]+", lines[0].strip())
    rows = []
    for line in lines[1:]:
        values = re.split(r"[\s\t]+", line.strip())
        if len(values) != len(header):
            continue
        rows.append(dict(zip(header, values)))
    return header, rows


def time_to_seconds(t):
    """Переводит время вида h:m:s в секунды."""
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def detect_dt(rows):
    """Определяет шаг дискретизации (в секундах) по первым строкам Data."""
    diffs = []
    for i in range(1, min(200, len(rows))):
        t1 = time_to_seconds(rows[i]["Time(h/m/s)"])
        t0 = time_to_seconds(rows[i - 1]["Time(h/m/s)"])
        if 0 < t1 - t0 < 60:
            diffs.append(t1 - t0)
    if not diffs:
        return 1
    return max(set(diffs), key=diffs.count)


def split_cycles(rows, dt):
    """Делит строки Data на куски по разрывам времени.

    Разрыв — это откат времени назад или пауза больше двух шагов.
    """
    if not rows:
        return []
    cycles, current = [], [rows[0]]
    prev_t = time_to_seconds(rows[0]["Time(h/m/s)"])
    for row in rows[1:]:
        t = time_to_seconds(row["Time(h/m/s)"])
        if t < prev_t or (t - prev_t) > dt * 2:
            cycles.append(current)
            current = [row]
        else:
            current.append(row)
        prev_t = t
    cycles.append(current)
    return cycles


def is_active_cycle(cycle, threshold=50):
    """Проверяет, что кусок данных — рабочий цикл, а не состояние покоя."""
    if not cycle:
        return False
    avg = sum(abs(float(r["Iout(mA)"])) for r in cycle) / len(cycle)
    return avg > threshold
