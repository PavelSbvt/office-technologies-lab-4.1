from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QPushButton, QLabel,
    QFileDialog, QLineEdit, QMessageBox,
)

from utils.output_rich import Rich


class MainWindow(QWidget):
    """Окно выбора лог-файла и запуска генерации PDF."""

    def __init__(self, on_process):
        super().__init__()
        self.on_process = on_process
        self.setWindowTitle("Анализ лога зарядного устройства")
        self.resize(500, 200)

        layout = QVBoxLayout()
        self.input_edit = QLineEdit()
        self.input_edit.setPlaceholderText("Путь к лог-файлу (.atsv)")
        layout.addWidget(self.input_edit)

        select_btn = QPushButton("Выбрать файл")
        select_btn.clicked.connect(self.choose_file)
        layout.addWidget(select_btn)

        run_btn = QPushButton("Сформировать отчёт")
        run_btn.clicked.connect(self.run_process)
        layout.addWidget(run_btn)

        layout.addWidget(QLabel("Отчёт сохраняется рядом с лог-файлом."))
        self.setLayout(layout)

    def choose_file(self):
        """Открывает диалог выбора файла и пишет путь в поле ввода."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Открыть лог", "", "TSV (*.tsv);;Все файлы (*)",
        )
        if path:
            self.input_edit.setText(path)

    def run_process(self):
        """Запускает обработку выбранного файла с обработкой ошибок."""
        path = self.input_edit.text().strip()
        if not path or not Path(path).exists():
            Rich.log_error("Не выбран корректный файл", path or "Путь пустой")
            QMessageBox.warning(self, "Ошибка", "Выберите существующий файл.")
            return
        try:
            self.on_process(path)
            Rich.success_log("Отчёт сформирован")
            QMessageBox.information(self, "Готово", "PDF-отчёт сохранён.")
        except Exception as exc:
            Rich.log_error("Не удалось сформировать отчёт", str(exc))
            QMessageBox.critical(self, "Ошибка", str(exc))


def run_gui(on_process):
    """Точка входа в GUI."""
    Rich.enter_log("Главное окно")
    app = QApplication([])
    window = MainWindow(on_process)
    window.show()
    app.exec()
    Rich.exit_log("Главное окно")