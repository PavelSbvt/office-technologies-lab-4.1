"""Регистрация кириллических шрифтов для PDF (ReportLab) и графиков (matplotlib).

Проблема: стандартные встроенные шрифты PDF (Helvetica/Times/Courier) не
содержат кириллицу, поэтому русский текст в отчёте отображается "битыми"
символами. Решение: зарегистрировать TTF-шрифт с поддержкой Unicode
(DejaVu Sans / Liberation Sans) и использовать его во всех стилях документа;
для matplotlib задать тот же шрифт через rcParams, чтобы подписи на графиках
тоже были читаемы.
"""

import glob

import matplotlib

matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_NAME = "Cyrillic"      # имя зарегистрированного обычного шрифта
FONT_BOLD = "Cyrillic-Bold" # имя зарегистрированного жирного шрифта

# Кандидаты на кириллические шрифты в типичных местах Linux
_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/Library/Fonts/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
]
_FONT_CANDIDATES_BOLD = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/Library/Fonts/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]

_registered = False


def _find_font(candidates):
    """Возвращает первый существующий путь к TTF-файлу из списка кандидатов."""
    for path in candidates:
        if glob.glob(path):
            return path
    return None


def setup_fonts():
    """Регистрирует TTF-шрифт в ReportLab и включает его в matplotlib.

    Вызывается один раз перед построением PDF и графиков. Идемпотентна.

    :return: пара имён шрифтов (обычный, жирный), зарегистрированных в ReportLab
    """
    global _registered
    if _registered:
        return FONT_NAME, FONT_BOLD

    regular = _find_font(_FONT_CANDIDATES)
    bold = _find_font(_FONT_CANDIDATES_BOLD)

    if regular:
        pdfmetrics.registerFont(TTFont(FONT_NAME, regular))
    else:  # если кириллического TTF нет — остаёмся на Helvetica (латиница)
        pdfmetrics.registerFontFamily("Helvetica")
    if bold:
        pdfmetrics.registerFont(TTFont(FONT_BOLD, bold))
    if regular and bold:
        pdfmetrics.registerFontFamily(
            FONT_NAME, normal=FONT_NAME, bold=FONT_BOLD,
            italic=FONT_NAME, boldItalic=FONT_BOLD,
        )

    # Матplotlib: кириллица в подписях осей и заголовках графиков
    added = []
    for path in (regular, bold):
        if path:
            fm.fontManager.addfont(path)
            added.append(fm.FontProperties(fname=path).get_name())
    if added:
        plt.rcParams["font.family"] = added[0]
    plt.rcParams["axes.unicode_minus"] = False  # минус как обычный символ

    _registered = True
    return FONT_NAME, FONT_BOLD
