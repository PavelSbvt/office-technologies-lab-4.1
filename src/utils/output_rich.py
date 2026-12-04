"""Форматированный вывод логов в консоль с помощью библиотеки rich."""

import inspect
import os

from rich.console import Console
from rich.panel import Panel
from rich.table import Table


_console = Console()


class Rich:
    """Класс с методами вывода логов в консоль с использованием библиотеки Rich."""

    @staticmethod
    def log_error(message: str, details: str = "") -> None:
        """Вывод панели с текстом ошибки и деталями (если есть).

        :param message: текст сообщения об ошибке
        :param details: детали ошибки
        """

        def get_caller_info() -> str:
            """Возвращает 'файл:строка' места вызова функции."""
            try:
                frame = inspect.currentframe().f_back.f_back
                filename = os.path.basename(frame.f_code.co_filename)
                line = frame.f_lineno
                return f"{filename}:{line}"
            except (AttributeError, KeyError, ValueError, TypeError):
                return "Неизвестно:?"

        caller = get_caller_info()
        content = f"[bold white on red]ERROR[/bold white on red]\n\n{message}"
        if details:
            content += f"\n\n[dim]{details}[/dim]"
        content += f"\n\n[dim]Вызов из: {caller}[/dim]"
        _console.print(Panel(content, title="[red]Ошибка[/red]",
                             border_style="red", padding=(1, 2)))

    @staticmethod
    def success_log(message: str) -> None:
        """Лог об успешном выполнении операции.

        :param message: текст сообщения
        """
        _console.log(f"[green][SUCCESS] {message}[/green]")

    @staticmethod
    def simple_log(message: str) -> None:
        """Обычное информационное сообщение.

        :param message: текст сообщения
        """
        _console.log(f"[cyan][INFO] {message}[/cyan]")

    @staticmethod
    def debug_log(message: str) -> None:
        """Отладочное сообщение (приглушённый стиль).

        :param message: текст сообщения
        """
        _console.log(f"[dim][DEBUG] {message}[/dim]")

    @staticmethod
    def enter_log(name: str) -> None:
        """Сообщение о входе в функцию/блок.

        :param name: имя функции или блока
        """
        _console.log(f"[blue][ENTER] {name}[/blue]")

    @staticmethod
    def exit_log(name: str) -> None:
        """Сообщение о выходе из функции/блока.

        :param name: имя функции или блока
        """
        _console.log(f"[blue][EXIT] {name}[/blue]")

    @staticmethod
    def print_table(title: str, headers, rows) -> None:
        """Выводит таблицу в консоль через rich.table.Table.

        :param title: заголовок таблицы
        :param headers: список названий столбцов
        :param rows: список строк (каждая — список ячеек)
        """
        table = Table(title=title)
        for h in headers:
            table.add_column(str(h))
        for row in rows:
            table.add_row(*[str(c) for c in row])
        _console.print(table)
