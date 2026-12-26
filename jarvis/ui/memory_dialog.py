"""Jarvis 2. Beyin (Kalıcı Hafıza) Yönetim Penceresi."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvis.config import ASSETS_DIR
from jarvis.core import memory as memory_module
from jarvis.core.memory import VALID_CATEGORIES

ICON_ICO = ASSETS_DIR / "jarvis.ico"


class MemoryDialog(QDialog):
    """SQLite kalıcı hafızasını görüntüleme, manuel ekleme ve silme penceresi."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Jarvis — Kalıcı Hafıza Yönetimi (2. Beyin)")
        self.setMinimumSize(500, 380)
        if ICON_ICO.exists():
            self.setWindowIcon(QIcon(str(ICON_ICO)))

        self.setStyleSheet(
            """
            QDialog {
                background-color: #0d1526;
                color: #e2e8f0;
                font-family: "Segoe UI";
            }
            QLabel { color: #cbd5e1; font-size: 12.5px; }
            QListWidget {
                background-color: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 10px;
                padding: 6px;
                font-size: 12.5px;
            }
            QListWidget::item { padding: 6px 8px; border-radius: 6px; }
            QListWidget::item:selected { background-color: #0284c7; color: white; }
            QLineEdit, QComboBox {
                background-color: #17243d;
                color: #f0f9ff;
                border: 1px solid #2c5282;
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 12.5px;
            }
            QPushButton {
                background-color: #334155;
                color: #f1f5f9;
                border: none;
                border-radius: 8px;
                padding: 6px 12px;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #475569; }
            QPushButton#addBtn { background-color: #0284c7; color: white; font-weight: 600; }
            QPushButton#addBtn:hover { background-color: #0ea5e9; }
            QPushButton#graphBtn { background-color: #6d28d9; color: white; font-weight: 600; }
            QPushButton#graphBtn:hover { background-color: #7c3aed; }
            QPushButton#dangerBtn:hover { background-color: #dc2626; color: white; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        header = QLabel(
            "Jarvis bu bilgileri her konuşmada hatırlar. Konuşarak ekletebilir veya buradan düzenleyebilirsin:"
        )
        header.setWordWrap(True)
        layout.addWidget(header)

        self.list_widget = QListWidget()
        layout.addWidget(self.list_widget, 1)

        add_row = QHBoxLayout()
        add_row.setSpacing(6)
        self.cat_combo = QComboBox()
        self.cat_combo.addItems(list(VALID_CATEGORIES))
        self.cat_combo.setFixedWidth(110)

        self.new_input = QLineEdit()
        self.new_input.setPlaceholderText("Yeni hafıza ekle (örn. Her akşam 21:00'de kod çalışıyorum)")
        self.new_input.returnPressed.connect(self._add_item)

        self.add_btn = QPushButton("Ekle")
        self.add_btn.setObjectName("addBtn")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self._add_item)

        add_row.addWidget(self.cat_combo)
        add_row.addWidget(self.new_input, 1)
        add_row.addWidget(self.add_btn)
        layout.addLayout(add_row)

        btn_row = QHBoxLayout()
        self.delete_btn = QPushButton("Seçiliyi Sil")
        self.delete_btn.setObjectName("dangerBtn")
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self._delete_selected)

        self.clear_btn = QPushButton("Tümünü Sil")
        self.clear_btn.setObjectName("dangerBtn")
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self._clear_all)

        self.graph_btn = QPushButton("Grafikte Gör")
        self.graph_btn.setObjectName("graphBtn")
        self.graph_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.graph_btn.clicked.connect(self._open_graph)

        self.close_btn = QPushButton("Kapat")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.close)

        btn_row.addWidget(self.delete_btn)
        btn_row.addWidget(self.clear_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.graph_btn)
        btn_row.addWidget(self.close_btn)
        layout.addLayout(btn_row)

        self.refresh()

    def refresh(self) -> None:
        self.list_widget.clear()
        items = memory_module.memory_store.list_all(limit=100)
        if not items:
            empty = QListWidgetItem("Henüz kayıtlı bir kalıcı hafıza yok.")
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list_widget.addItem(empty)
            return
        for item in items:
            date_str = item.created_at.split("T")[0]
            row = QListWidgetItem(f"[#{item.id} | {item.category}] {item.content}   ({date_str})")
            row.setData(Qt.ItemDataRole.UserRole, item.id)
            self.list_widget.addItem(row)

    def _add_item(self) -> None:
        text = self.new_input.text().strip()
        if not text:
            return
        memory_module.memory_store.add(text, category=self.cat_combo.currentText())
        self.new_input.clear()
        self.refresh()

    def _delete_selected(self) -> None:
        current = self.list_widget.currentItem()
        if current is None:
            return
        memory_id = current.data(Qt.ItemDataRole.UserRole)
        if isinstance(memory_id, int):
            memory_module.memory_store.delete_by_id(memory_id)
            self.refresh()

    def _clear_all(self) -> None:
        memory_module.memory_store.clear_all()
        self.refresh()

    def _open_graph(self) -> None:
        from jarvis.ui.brain_graph import BrainGraphDialog

        BrainGraphDialog(self).exec()
        self.refresh()
