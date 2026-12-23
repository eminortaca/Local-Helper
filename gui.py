"""
Jarvis Masaüstü Arayüzü — Konsolsuz Yüzen Logo + Sistem Tepsisi + Akıllı Sessiz Mod.

Özellikler:
- Tek örnek kilidi (QLocalServer): aynı anda yalnızca 1 Jarvis simgesi çalışır
- Dairesel maskeli + Windows yerel sürüklemeli (startSystemMove) akıcı yüzen logo
- Sürüklediğin son konumu hatırlar
- Sistem tepsisinde (System Tray) simge ve sağ tık menüsü
- Sadece gerektiğinde cevap gösterme (uygulama/site açma, dosya taşıma gibi işler
  başarılı olunca pencereyi sessizce kapatır ve simgede kısa yeşil onay halkası yakar)
"""

from __future__ import annotations

import json
import sys
import threading
from typing import Any

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QRegion
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from agent import AgentResponse, JarvisAgent
from config import MODEL_NAME, PROJECT_DIR

ASSETS_DIR = PROJECT_DIR / "assets"
ICON_PNG = ASSETS_DIR / "jarvis.png"
ICON_ICO = ASSETS_DIR / "jarvis.ico"
STATE_FILE = PROJECT_DIR / ".jarvis_ui_state.json"
INSTANCE_SERVER_NAME = "LocalHelperJarvisSingletonV1"


class AgentWorker(QThread):
    """Ollama çağrılarını arayüzü dondurmadan arka planda yürüten iş parçacığı."""

    finished_response = Signal(object)  # AgentResponse
    confirmation_needed = Signal(str, dict, str)  # tool_name, args, prompt_text
    error_occurred = Signal(str)

    def __init__(self, agent: JarvisAgent, user_text: str, silent_mode: bool) -> None:
        super().__init__()
        self.agent = agent
        self.user_text = user_text
        self.silent_mode = silent_mode
        self._confirm_event = threading.Event()
        self._confirm_result = False

    def set_confirmation(self, approved: bool) -> None:
        """Ana UI iş parçacığından kullanıcının Onayla/İptal kararını alır."""
        self._confirm_result = approved
        self._confirm_event.set()

    def _confirm_callback(self, tool_name: str, args: dict[str, Any], prompt_text: str) -> bool:
        self._confirm_event.clear()
        self.confirmation_needed.emit(tool_name, args, prompt_text)
        self._confirm_event.wait()
        return self._confirm_result

    def run(self) -> None:
        try:
            response = self.agent.handle_message_structured(
                user_text=self.user_text,
                confirm_callback=self._confirm_callback,
                silent_mode=self.silent_mode,
            )
            self.finished_response.emit(response)
        except Exception as exc:  # noqa: BLE001
            self.error_occurred.emit(f"Bağlantı veya çalışma hatası: {exc}")


class CommandPopup(QWidget):
    """Simgeye tıklandığında açılan kompakt koyu-cam komut ve cevap kartı."""

    command_submitted = Signal(str)
    confirmation_decided = Signal(bool)
    size_changed = Signal()

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setFixedWidth(390)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.card = QFrame()
        self.card.setObjectName("card")
        self.card.setStyleSheet(
            """
            QFrame#card {
                background-color: #0d1526;
                border: 1.5px solid #2b6cb0;
                border-radius: 14px;
            }
            QLineEdit {
                background-color: #17243d;
                color: #f0f9ff;
                border: 1px solid #2c5282;
                border-radius: 9px;
                padding: 8px 11px;
                font-family: "Segoe UI";
                font-size: 13px;
                selection-background-color: #0284c7;
            }
            QLineEdit:focus {
                border: 1px solid #38bdf8;
            }
            QPushButton#sendBtn {
                background-color: #0284c7;
                color: white;
                border: none;
                border-radius: 9px;
                padding: 8px 13px;
                font-family: "Segoe UI";
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton#sendBtn:hover {
                background-color: #0ea5e9;
            }
            QPushButton#sendBtn:disabled {
                background-color: #334155;
                color: #94a3b8;
            }
            QPushButton#closeBtn {
                background-color: transparent;
                color: #94a3b8;
                border: none;
                font-size: 16px;
                font-weight: bold;
                padding: 4px 6px;
            }
            QPushButton#closeBtn:hover {
                color: #f8fafc;
            }
            QLabel#statusLabel {
                color: #7dd3fc;
                font-family: "Segoe UI";
                font-size: 11px;
                padding-left: 2px;
            }
            QFrame#confirmBox {
                background-color: #1e293b;
                border: 1px solid #eab308;
                border-radius: 10px;
            }
            QLabel#confirmText {
                color: #fef08a;
                font-family: "Segoe UI";
                font-size: 12px;
            }
            QPushButton#approveBtn {
                background-color: #16a34a;
                color: white;
                border: none;
                border-radius: 8px;
                padding: 5px 12px;
                font-size: 12px;
                font-weight: 600;
            }
            QPushButton#approveBtn:hover { background-color: #22c55e; }
            QPushButton#cancelBtn {
                background-color: #475569;
                color: #f1f5f9;
                border: none;
                border-radius: 8px;
                padding: 5px 12px;
                font-size: 12px;
            }
            QPushButton#cancelBtn:hover { background-color: #dc2626; color: white; }
            QPushButton#miniBtn {
                background-color: #334155;
                color: #cbd5e1;
                border: none;
                border-radius: 6px;
                padding: 3px 9px;
                font-size: 11px;
            }
            QPushButton#miniBtn:hover {
                background-color: #475569;
                color: white;
            }
            """
        )

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(12, 10, 12, 10)
        card_layout.setSpacing(8)

        input_row = QHBoxLayout()
        input_row.setSpacing(6)

        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Jarvis'e komut yaz... (Esc ile gizle)")
        self.input_field.returnPressed.connect(self._on_submit)

        self.send_btn = QPushButton("Gönder")
        self.send_btn.setObjectName("sendBtn")
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.clicked.connect(self._on_submit)

        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("closeBtn")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(self.hide)

        input_row.addWidget(self.input_field, 1)
        input_row.addWidget(self.send_btn)
        input_row.addWidget(self.close_btn)
        card_layout.addLayout(input_row)

        self.status_label = QLabel("")
        self.status_label.setObjectName("statusLabel")
        self.status_label.hide()
        card_layout.addWidget(self.status_label)

        self.confirm_box = QFrame()
        self.confirm_box.setObjectName("confirmBox")
        confirm_layout = QVBoxLayout(self.confirm_box)
        confirm_layout.setContentsMargins(10, 8, 10, 8)
        confirm_layout.setSpacing(6)

        self.confirm_label = QLabel("")
        self.confirm_label.setObjectName("confirmText")
        self.confirm_label.setWordWrap(True)
        confirm_layout.addWidget(self.confirm_label)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        self.cancel_btn = QPushButton("İptal")
        self.cancel_btn.setObjectName("cancelBtn")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(lambda: self._resolve_confirm(False))

        self.approve_btn = QPushButton("Onayla")
        self.approve_btn.setObjectName("approveBtn")
        self.approve_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.approve_btn.clicked.connect(lambda: self._resolve_confirm(True))

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.approve_btn)
        confirm_layout.addLayout(btn_row)
        self.confirm_box.hide()
        card_layout.addWidget(self.confirm_box)

        self.response_container = QWidget()
        resp_layout = QVBoxLayout(self.response_container)
        resp_layout.setContentsMargins(0, 0, 0, 0)
        resp_layout.setSpacing(6)

        self.response_box = QTextEdit()
        self.response_box.setReadOnly(True)
        self.response_box.setMinimumHeight(60)
        self.response_box.setMaximumHeight(260)
        resp_layout.addWidget(self.response_box)

        resp_actions = QHBoxLayout()
        resp_actions.addStretch(1)
        self.copy_btn = QPushButton("Kopyala")
        self.copy_btn.setObjectName("miniBtn")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_response)

        self.hide_resp_btn = QPushButton("Temizle")
        self.hide_resp_btn.setObjectName("miniBtn")
        self.hide_resp_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide_resp_btn.clicked.connect(self.clear_response)

        resp_actions.addWidget(self.copy_btn)
        resp_actions.addWidget(self.hide_resp_btn)
        resp_layout.addLayout(resp_actions)

        self.response_container.hide()
        card_layout.addWidget(self.response_container)

        root.addWidget(self.card)
        self._fit_height()

    def _fit_height(self) -> None:
        """İçerik eklendiğinde veya temizlendiğinde pencereyi tam yüksekliğine boyutlandırır."""
        if self.card.layout() is not None:
            self.card.layout().invalidate()
            self.card.layout().activate()
        if self.layout() is not None:
            self.layout().invalidate()
            self.layout().activate()
        target_h = max(48, self.layout().sizeHint().height())
        self.setFixedSize(self.width(), target_h)
        self._update_rounded_mask()
        self.size_changed.emit()

    def _update_rounded_mask(self) -> None:
        """Şeffaf katman kullanmadan pürüzsüz yuvarlatılmış pencere köşeleri uygular."""
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 14.0, 14.0)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._update_rounded_mask()

    def _on_submit(self) -> None:
        text = self.input_field.text().strip()
        if not text:
            return
        self.input_field.clear()
        self.command_submitted.emit(text)

    def _resolve_confirm(self, approved: bool) -> None:
        self.confirm_box.hide()
        self._fit_height()
        self.confirmation_decided.emit(approved)

    def _copy_response(self) -> None:
        QApplication.clipboard().setText(self.response_box.toPlainText())
        self.copy_btn.setText("Kopyalandı")
        QTimer.singleShot(1200, lambda: self.copy_btn.setText("Kopyala"))

    def set_busy(self, busy: bool, message: str = "Jarvis düşünüyor...") -> None:
        self.input_field.setEnabled(not busy)
        self.send_btn.setEnabled(not busy)
        if busy:
            self.status_label.setText(message)
            self.status_label.show()
        else:
            self.status_label.hide()
            self.input_field.setFocus()
        self._fit_height()

    def show_confirmation(self, prompt_text: str) -> None:
        self.confirm_label.setText(f"Onay Gerekli:\n{prompt_text}")
        self.confirm_box.show()
        self._fit_height()
        self.show()
        self.raise_()
        self.activateWindow()

    def show_response(self, text: str, is_error: bool = False) -> None:
        border = "#f87171" if is_error else "#334155"
        color = "#fecaca" if is_error else "#e2e8f0"
        self.response_box.setStyleSheet(
            f"background-color: #0f172a; color: {color}; "
            f"border: 1px solid {border}; border-radius: 10px; padding: 8px; "
            f'font-family: "Segoe UI"; font-size: 12.5px;'
        )
        self.response_box.setPlainText(text)
        self.response_box.document().setTextWidth(self.width() - 44)
        doc_height = int(self.response_box.document().size().height()) + 28
        self.response_box.setFixedHeight(max(64, min(260, doc_height)))
        self.response_container.show()
        self._fit_height()

    def clear_response(self) -> None:
        self.response_box.clear()
        self.response_box.setFixedHeight(0)
        self.response_container.hide()
        self._fit_height()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            return
        super().keyPressEvent(event)


class JarvisDesktopWidget(QWidget):
    """Masaüstünde yüzen küçük Jarvis logosu ve uygulamanın ana denetleyicisi."""

    ORB_SIZE = 62

    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.setFixedSize(self.ORB_SIZE, self.ORB_SIZE)
        # Şeffaf layered window yerine gerçek dairesel pencere maskesi:
        # Windows'ta sürüklerken hayalet/kopya izi oluşmasını tamamen engeller.
        self.setMask(QRegion(0, 0, self.ORB_SIZE, self.ORB_SIZE, QRegion.RegionType.Ellipse))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Jarvis — Tıkla: komut ver | Sürükle: taşı | Sağ tık: menü")

        self.agent = JarvisAgent(model=MODEL_NAME)
        self.silent_mode = True
        self.always_on_top = True
        self.worker: AgentWorker | None = None

        self.visual_state = "idle"
        self._hovered = False
        self._anim_angle = 0.0
        self._drag_origin: QPoint | None = None
        self._was_dragged = False

        # Logo görselini yükle ve merkez daireye tam oturacak şekilde hazırla
        self.logo_pixmap = self._load_cropped_logo()

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(30)
        self._anim_timer.timeout.connect(self._tick_animation)

        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._reset_to_idle)

        # Konum kaydetme için gecikmeli zamanlayıcı
        self._save_pos_timer = QTimer(self)
        self._save_pos_timer.setSingleShot(True)
        self._save_pos_timer.setInterval(400)
        self._save_pos_timer.timeout.connect(self._save_position)

        self.popup = CommandPopup()
        self.popup.command_submitted.connect(self.run_command)
        self.popup.confirmation_decided.connect(self._on_confirmation_decided)
        self.popup.size_changed.connect(self._position_popup)

        self._setup_tray()
        self._restore_or_place_default()

        QTimer.singleShot(400, self._check_ollama_startup)

    def _load_cropped_logo(self) -> QPixmap:
        if not ICON_PNG.exists():
            return QPixmap()
        raw = QPixmap(str(ICON_PNG))
        if raw.isNull():
            return QPixmap()
        # Dış şeffaf boşluğu kırpıp dairesel amblemi tam çerçeveye oturt
        margin = int(raw.width() * 0.11)
        cropped = raw.copy(
            QRect(margin, margin, raw.width() - 2 * margin, raw.height() - 2 * margin)
        )
        return cropped.scaled(
            QSize(self.ORB_SIZE - 4, self.ORB_SIZE - 4),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    def _restore_or_place_default(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()

        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                x = int(data["x"])
                y = int(data["y"])
                # Kaydedilen konum ekran sınırları içinde kalsın
                x = max(avail.left(), min(x, avail.right() - self.width()))
                y = max(avail.top(), min(y, avail.bottom() - self.height()))
                self.move(x, y)
                return
            except Exception:  # noqa: BLE001
                pass

        x = avail.right() - self.width() - 22
        y = avail.bottom() - self.height() - 22
        self.move(x, y)

    def _save_position(self) -> None:
        try:
            STATE_FILE.write_text(
                json.dumps({"x": self.x(), "y": self.y()}),
                encoding="utf-8",
            )
        except OSError:
            pass

    def _position_popup(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        avail = screen.availableGeometry()
        orb_geo = self.geometry()

        pw = self.popup.width()
        ph = self.popup.height()

        px = orb_geo.right() - pw
        py = orb_geo.top() - ph - 10
        if py < avail.top() + 8:
            py = orb_geo.bottom() + 10

        px = max(avail.left() + 8, min(px, avail.right() - pw - 8))
        py = max(avail.top() + 8, min(py, avail.bottom() - ph - 8))
        self.popup.move(px, py)

    def _setup_tray(self) -> None:
        icon_path = ICON_ICO if ICON_ICO.exists() else ICON_PNG
        tray_icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()

        self.tray = QSystemTrayIcon(tray_icon, self)
        self.tray.setToolTip("Jarvis — Yerel Masaüstü Asistanı")
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.setContextMenu(self._build_context_menu())
        self.tray.show()

    def _build_context_menu(self) -> QMenu:
        menu = QMenu()
        menu.setStyleSheet(
            """
            QMenu {
                background-color: #0f172a;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 4px;
                font-family: "Segoe UI";
                font-size: 12px;
            }
            QMenu::item {
                padding: 6px 18px;
                border-radius: 5px;
            }
            QMenu::item:selected {
                background-color: #0284c7;
                color: white;
            }
            """
        )

        act_open = QAction("Komut Penceresini Aç", menu)
        act_open.triggered.connect(self.open_popup)
        menu.addAction(act_open)

        act_toggle_orb = QAction("Masaüstü Simgesini Gizle / Göster", menu)
        act_toggle_orb.triggered.connect(self.toggle_orb_visibility)
        menu.addAction(act_toggle_orb)

        menu.addSeparator()

        act_silent = QAction("Sessiz Mod (Sadece gerektiğinde cevap ver)", menu)
        act_silent.setCheckable(True)
        act_silent.setChecked(self.silent_mode)
        act_silent.triggered.connect(self._set_silent_mode)
        menu.addAction(act_silent)

        act_top = QAction("Sürekli Üstte Tut", menu)
        act_top.setCheckable(True)
        act_top.setChecked(self.always_on_top)
        act_top.triggered.connect(self._set_always_on_top)
        menu.addAction(act_top)

        act_clear = QAction("Sohbet Hafızasını Temizle", menu)
        act_clear.triggered.connect(self._clear_memory)
        menu.addAction(act_clear)

        menu.addSeparator()

        act_quit = QAction("Çıkış", menu)
        act_quit.triggered.connect(self._quit_app)
        menu.addAction(act_quit)

        return menu

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            if not self.isVisible():
                self.show()
            self.open_popup()

    def _set_silent_mode(self, checked: bool) -> None:
        self.silent_mode = checked
        self.tray.setContextMenu(self._build_context_menu())

    def _set_always_on_top(self, checked: bool) -> None:
        self.always_on_top = checked
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if checked:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        self.setMask(QRegion(0, 0, self.ORB_SIZE, self.ORB_SIZE, QRegion.RegionType.Ellipse))
        if was_visible:
            self.show()
        self.tray.setContextMenu(self._build_context_menu())

    def _clear_memory(self) -> None:
        self.agent.reset_history()
        self.popup.clear_response()
        self._flash_state("success", 700)

    def toggle_orb_visibility(self) -> None:
        if self.isVisible():
            self.hide()
            self.popup.hide()
        else:
            self.show()
            self.raise_()

    def open_popup(self) -> None:
        if not self.isVisible():
            self.show()
        self._position_popup()
        self.popup.show()
        self.popup.raise_()
        self.popup.activateWindow()
        self.popup.input_field.setFocus()

    def toggle_popup(self) -> None:
        if self.popup.isVisible():
            self.popup.hide()
        else:
            self.open_popup()

    def _check_ollama_startup(self) -> None:
        ok, msg = self.agent.check_connection()
        if not ok:
            self._flash_state("error", 2500)
            self.popup.show_response(msg, is_error=True)
            self.open_popup()

    def _tick_animation(self) -> None:
        self._anim_angle = (self._anim_angle + 8.0) % 360.0
        self.update()

    def _reset_to_idle(self) -> None:
        self.visual_state = "idle"
        self.update()

    def _flash_state(self, state: str, duration_ms: int = 1400) -> None:
        self._anim_timer.stop()
        self.visual_state = state
        self.update()
        self._flash_timer.start(duration_ms)

    def run_command(self, user_text: str) -> None:
        if self.worker is not None and self.worker.isRunning():
            return

        self.popup.clear_response()
        self.popup.set_busy(True, "Jarvis düşünüyor...")
        self._position_popup()

        self._flash_timer.stop()
        self.visual_state = "thinking"
        self._anim_timer.start()
        self.update()

        self.worker = AgentWorker(self.agent, user_text, silent_mode=self.silent_mode)
        self.worker.confirmation_needed.connect(self._on_confirmation_needed)
        self.worker.finished_response.connect(self._on_agent_finished)
        self.worker.error_occurred.connect(self._on_agent_error)
        self.worker.start()

    def _on_confirmation_needed(self, _tool_name: str, _args: dict, prompt_text: str) -> None:
        self.popup.set_busy(False)
        self.popup.show_confirmation(prompt_text)
        self._position_popup()

    def _on_confirmation_decided(self, approved: bool) -> None:
        if self.worker is not None:
            if approved:
                self.popup.set_busy(True, "İşlem uygulanıyor...")
            self.worker.set_confirmation(approved)

    def _on_agent_finished(self, resp: AgentResponse) -> None:
        self._anim_timer.stop()
        self.popup.set_busy(False)

        if not resp.should_display and resp.status == "silent_ok":
            self.popup.hide()
            self._flash_state("success", 1400)
            return

        if not resp.should_display and resp.status == "cancelled":
            self.popup.hide()
            self._flash_state("cancelled", 900)
            return

        is_error = resp.status in {"error", "blocked"}
        self._flash_state("error" if is_error else "success", 1500)
        if resp.text:
            self.popup.show_response(resp.text, is_error=is_error)
            self._position_popup()
            self.popup.show()
            self.popup.raise_()

    def _on_agent_error(self, message: str) -> None:
        self._anim_timer.stop()
        self.popup.set_busy(False)
        self._flash_state("error", 2200)
        self.popup.show_response(message, is_error=True)
        self._position_popup()
        self.popup.show()
        self.popup.raise_()

    def _quit_app(self) -> None:
        self._save_position()
        self.tray.hide()
        self.popup.close()
        QApplication.quit()

    # --- Fare, sürükleme ve çizim olayları ---

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        self._save_pos_timer.start()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
            self._was_dragged = False
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            menu = self._build_context_menu()
            menu.exec(event.globalPosition().toPoint())
            event.accept()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if (
            self._drag_origin is not None
            and (event.buttons() & Qt.MouseButton.LeftButton)
        ):
            delta = event.globalPosition().toPoint() - self._drag_origin
            if delta.manhattanLength() >= 5:
                self._was_dragged = True
                self._drag_origin = None
                if self.popup.isVisible():
                    self.popup.hide()
                # Windows'un kendi yerel pencere sürükleme mekanizması:
                # kopya/hayalet izi olmadan ve DPI hatasız akıcı taşır.
                handle = self.windowHandle()
                if handle is not None and handle.startSystemMove():
                    event.accept()
                    return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            if not self._was_dragged and self._drag_origin is not None:
                self.toggle_popup()
            self._drag_origin = None
            self._was_dragged = False
            event.accept()

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        w, h = self.width(), self.height()

        # Tam opak koyu arka plan (dairesel QRegion maskesiyle temiz kesilir)
        painter.fillRect(self.rect(), QColor(11, 18, 32))

        if not self.logo_pixmap.isNull():
            x = (w - self.logo_pixmap.width()) // 2
            y = (h - self.logo_pixmap.height()) // 2
            painter.drawPixmap(x, y, self.logo_pixmap)

        ring_color = QColor(56, 189, 248, 220 if self._hovered else 150)
        if self.visual_state == "success":
            ring_color = QColor(34, 197, 94)
        elif self.visual_state == "cancelled":
            ring_color = QColor(250, 204, 21)
        elif self.visual_state == "error":
            ring_color = QColor(248, 113, 113)
        elif self.visual_state == "thinking":
            ring_color = QColor(34, 211, 238)

        ring_rect = QRectF(2.0, 2.0, w - 4.0, h - 4.0)
        if self.visual_state == "thinking":
            pen = QPen(ring_color, 3.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            start_angle = int(-self._anim_angle * 16)
            painter.drawArc(ring_rect, start_angle, 130 * 16)
            painter.drawArc(ring_rect, start_angle + 180 * 16, 80 * 16)
        else:
            pen_width = 3.2 if self.visual_state != "idle" else (2.4 if self._hovered else 1.8)
            painter.setPen(QPen(ring_color, pen_width))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(ring_rect)


def _notify_existing_instance() -> bool:
    """Halihazırda çalışan bir Jarvis varsa ona 'SHOW' sinyali gönderir."""
    socket = QLocalSocket()
    socket.connectToServer(INSTANCE_SERVER_NAME)
    if socket.waitForConnected(250):
        socket.write(b"SHOW")
        socket.flush()
        socket.waitForBytesWritten(250)
        socket.disconnectFromServer()
        return True
    return False


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Jarvis")

    # Tek örnek kontrolü: ikinci kez açılırsa mevcut Jarvis'i öne getirip çık
    if _notify_existing_instance():
        return 0

    if ICON_ICO.exists():
        app.setWindowIcon(QIcon(str(ICON_ICO)))

    widget = JarvisDesktopWidget()

    # Tek örnek sunucusunu dinle
    QLocalServer.removeServer(INSTANCE_SERVER_NAME)
    server = QLocalServer(app)

    def _on_second_launch() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.readyRead.connect(lambda: (conn.readAll(), conn.close()))
            widget.open_popup()

    server.newConnection.connect(_on_second_launch)
    server.listen(INSTANCE_SERVER_NAME)

    widget.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
