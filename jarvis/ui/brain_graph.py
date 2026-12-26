"""
Jarvis 2. Beyin — Obsidian Tarzı Etkileşimli Ağ Grafiği (Graph View).

Özellikler:
- Canlı force-directed (yay + itme) fizik motoru (60 FPS, yerleşince otomatik uyur)
- Düğümleri fareyle sürükleme, boş alanı sürükleyerek kaydırma, tekerlekle yakınlaştırma
- Üzerine gelince bağlantılı düğüm ve ortak konu çizgilerini vurgulama (Obsidian spotlight)
- Canlı arama, anlık yeni anı ekleme/silme ve tek tıkla Obsidian Vault (.md) dışa aktarma
"""

from __future__ import annotations

import math
import os
import random
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from jarvis.config import ASSETS_DIR, normalize_turkish_key
from jarvis.core import memory as memory_module
from jarvis.core.graph_builder import (
    CATEGORY_COLORS,
    BrainGraphData,
    GraphEdge,
    GraphNode,
    build_brain_graph,
    export_to_obsidian_vault,
)
from jarvis.core.memory import VALID_CATEGORIES

ICON_ICO = ASSETS_DIR / "jarvis.ico"


@dataclass
class _SimNode:
    """Fizik simülasyonundaki tek bir düğümün konum ve hız durumu."""

    data: GraphNode
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    radius: float = 10.0
    degree: int = 0


class BrainGraphCanvas(QWidget):
    """Obsidian benzeri etkileşimli 2D ağ grafiği tuvali."""

    node_selected = Signal(object)  # GraphNode | None

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(580, 480)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

        self.nodes: dict[str, _SimNode] = {}
        self.edges: list[GraphEdge] = []
        self.adjacency: dict[str, set[str]] = {}

        # Kamera (pan + zoom)
        self.zoom = 1.0
        self.pan = QPointF(0.0, 0.0)

        # Etkileşim durumları
        self.hovered_id: str | None = None
        self.selected_id: str | None = None
        self.dragged_id: str | None = None
        self._panning = False
        self._last_mouse = QPointF()
        self.search_query = ""
        self._matched_ids: set[str] = set()

        # 60 FPS fizik zamanlayıcısı
        self._sim_timer = QTimer(self)
        self._sim_timer.setInterval(16)
        self._sim_timer.timeout.connect(self._step_physics)
        self._energy = 0.0

    def load_graph(self, graph: BrainGraphData) -> None:
        """Yeni graf verisini yükler ve estetik eşmerkezli başlangıç yerleşimi kurar."""
        old_positions = {nid: (n.x, n.y) for nid, n in self.nodes.items()}
        self.nodes.clear()
        self.edges = list(graph.edges)
        self.adjacency = {n.node_id: set() for n in graph.nodes}

        degree_count: dict[str, int] = {n.node_id: 0 for n in graph.nodes}
        for edge in self.edges:
            if edge.source in degree_count and edge.target in degree_count:
                degree_count[edge.source] += 1
                degree_count[edge.target] += 1
                self.adjacency[edge.source].add(edge.target)
                self.adjacency[edge.target].add(edge.source)

        cat_nodes = [n for n in graph.nodes if n.node_type == "category"]
        cat_angles: dict[str, float] = {}
        for idx, cnode in enumerate(cat_nodes):
            cat_angles[cnode.category] = (2 * math.pi * idx) / max(1, len(cat_nodes))

        cat_child_index: dict[str, int] = {}

        for node in graph.nodes:
            deg = degree_count.get(node.node_id, 0)
            if node.node_type == "hub":
                radius = 18.0
                x, y = 0.0, 0.0
            elif node.node_type == "category":
                radius = 13.0 + min(4.0, deg * 0.4)
                angle = cat_angles.get(node.category, 0.0)
                x, y = math.cos(angle) * 125.0, math.sin(angle) * 125.0
            else:
                radius = 7.5 + min(6.5, deg * 0.9)
                base_angle = cat_angles.get(node.category, 0.0)
                idx_in_cat = cat_child_index.get(node.category, 0)
                cat_child_index[node.category] = idx_in_cat + 1
                spread = ((idx_in_cat % 2) * 2 - 1) * (0.28 * ((idx_in_cat + 1) // 2))
                angle = base_angle + spread + random.uniform(-0.08, 0.08)
                dist = 215.0 + (idx_in_cat // 5) * 42.0
                x, y = math.cos(angle) * dist, math.sin(angle) * dist

            if node.node_id in old_positions:
                x, y = old_positions[node.node_id]

            self.nodes[node.node_id] = _SimNode(data=node, x=x, y=y, radius=radius, degree=deg)

        if self.selected_id not in self.nodes:
            self.selected_id = None
            self.node_selected.emit(None)
        else:
            self.node_selected.emit(self.nodes[self.selected_id].data)

        self.set_search_query(self.search_query)
        self.reheat()

    def set_search_query(self, query: str) -> None:
        self.search_query = query.strip()
        self._matched_ids.clear()
        if self.search_query:
            needle = normalize_turkish_key(self.search_query)
            for nid, sim_node in self.nodes.items():
                haystack = normalize_turkish_key(
                    f"{sim_node.data.label} {sim_node.data.full_text} {sim_node.data.category}"
                )
                if needle in haystack:
                    self._matched_ids.add(nid)
        self.update()

    def reheat(self) -> None:
        """Fizik motorunu canlandırır (yeni düğüm veya yeniden yerleşim sonrası)."""
        self._energy = 1.0
        if self.nodes and not self._sim_timer.isActive():
            self._sim_timer.start()
        self.update()

    def reset_view(self) -> None:
        self.zoom = 1.0
        self.pan = QPointF(0.0, 0.0)
        self.update()

    def select_node_by_id(self, node_id: str) -> None:
        if node_id in self.nodes:
            self.selected_id = node_id
            self.node_selected.emit(self.nodes[node_id].data)
            self.update()

    # --- Koordinat dönüşümleri ---

    def _world_to_screen(self, wx: float, wy: float) -> QPointF:
        cx = self.width() / 2.0 + self.pan.x()
        cy = self.height() / 2.0 + self.pan.y()
        return QPointF(cx + wx * self.zoom, cy + wy * self.zoom)

    def _screen_to_world(self, pos: QPointF) -> QPointF:
        cx = self.width() / 2.0 + self.pan.x()
        cy = self.height() / 2.0 + self.pan.y()
        return QPointF((pos.x() - cx) / self.zoom, (pos.y() - cy) / self.zoom)

    def _hit_test(self, screen_pos: QPointF) -> str | None:
        world = self._screen_to_world(screen_pos)
        hit_id: str | None = None
        best_dist = float("inf")
        for nid, node in self.nodes.items():
            dx = world.x() - node.x
            dy = world.y() - node.y
            dist = math.hypot(dx, dy)
            hit_radius = max(node.radius + 6.0, 14.0 / max(0.5, self.zoom))
            if dist <= hit_radius and dist < best_dist:
                best_dist = dist
                hit_id = nid
        return hit_id

    # --- Force-Directed Fizik Motoru ---

    def _step_physics(self) -> None:
        sim_list = list(self.nodes.values())
        n_count = len(sim_list)
        if n_count == 0:
            self._sim_timer.stop()
            return

        forces: dict[str, list[float]] = {n.data.node_id: [0.0, 0.0] for n in sim_list}

        # 1) Düğümler arası itme kuvveti (çakışmayı önler)
        repel_strength = 4800.0
        for i in range(n_count):
            a = sim_list[i]
            aid = a.data.node_id
            for j in range(i + 1, n_count):
                b = sim_list[j]
                bid = b.data.node_id
                dx = b.x - a.x
                dy = b.y - a.y
                dist_sq = dx * dx + dy * dy + 25.0
                dist = math.sqrt(dist_sq)
                force = repel_strength / dist_sq
                fx = (dx / dist) * force
                fy = (dy / dist) * force
                forces[aid][0] -= fx
                forces[aid][1] -= fy
                forces[bid][0] += fx
                forces[bid][1] += fy

        # 2) Kenarlar boyunca yay çekim kuvveti
        for edge in self.edges:
            a = self.nodes.get(edge.source)
            b = self.nodes.get(edge.target)
            if a is None or b is None:
                continue
            dx = b.x - a.x
            dy = b.y - a.y
            dist = math.hypot(dx, dy) + 0.01
            rest_len = 110.0 if edge.edge_type == "hierarchy" else 155.0
            k_spring = 0.036 if edge.edge_type == "hierarchy" else 0.016
            displacement = dist - rest_len
            fx = (dx / dist) * displacement * k_spring
            fy = (dy / dist) * displacement * k_spring
            forces[edge.source][0] += fx
            forces[edge.source][1] += fy
            forces[edge.target][0] -= fx
            forces[edge.target][1] -= fy

        # 3) Hafif merkez çekimi ve hız entegrasyonu
        total_motion = 0.0
        damping = 0.80
        max_speed = 18.0

        for node in sim_list:
            nid = node.data.node_id
            if nid == self.dragged_id:
                node.vx = 0.0
                node.vy = 0.0
                continue

            gravity = 0.025 if node.data.node_type == "hub" else 0.0045
            fx = forces[nid][0] - node.x * gravity
            fy = forces[nid][1] - node.y * gravity

            node.vx = (node.vx + fx) * damping
            node.vy = (node.vy + fy) * damping

            speed = math.hypot(node.vx, node.vy)
            if speed > max_speed:
                scale = max_speed / speed
                node.vx *= scale
                node.vy *= scale
                speed = max_speed

            node.x += node.vx
            node.y += node.vy
            total_motion += speed

        self.update()

        # Graf sakinleşince CPU harcamamak için zamanlayıcıyı durdur
        if self.dragged_id is None and total_motion < 0.35:
            self._sim_timer.stop()

    # --- Fare Etkileşimleri ---

    def wheelEvent(self, event) -> None:  # noqa: N802
        delta = event.angleDelta().y()
        if delta == 0:
            return
        factor = 1.12 if delta > 0 else (1.0 / 1.12)
        new_zoom = max(0.35, min(2.6, self.zoom * factor))
        mouse_pos = event.position()
        before = self._screen_to_world(mouse_pos)
        self.zoom = new_zoom
        after = self._screen_to_world(mouse_pos)
        self.pan += QPointF((after.x() - before.x()) * self.zoom, (after.y() - before.y()) * self.zoom)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        self._last_mouse = pos
        hit = self._hit_test(pos)
        if hit is not None:
            self.dragged_id = hit
            self.selected_id = hit
            self.node_selected.emit(self.nodes[hit].data)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.reheat()
        else:
            self._panning = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        pos = event.position()
        if self.dragged_id is not None and self.dragged_id in self.nodes:
            world = self._screen_to_world(pos)
            node = self.nodes[self.dragged_id]
            node.x = world.x()
            node.y = world.y()
            self.reheat()
            return

        if self._panning:
            delta = pos - self._last_mouse
            self._last_mouse = pos
            self.pan += delta
            self.update()
            return

        hit = self._hit_test(pos)
        if hit != self.hovered_id:
            self.hovered_id = hit
            self.setCursor(Qt.CursorShape.PointingHandCursor if hit else Qt.CursorShape.OpenHandCursor)
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragged_id = None
            self._panning = False
            hit = self._hit_test(event.position())
            self.setCursor(Qt.CursorShape.PointingHandCursor if hit else Qt.CursorShape.OpenHandCursor)
            self.update()

    # --- Obsidian Tarzı Çizim ---

    def paintEvent(self, _event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        # 1. Derin gece arka planı + ince nokta ızgara
        painter.fillRect(self.rect(), QColor(9, 14, 26))
        grid_step = max(18.0, 30.0 * self.zoom)
        offset_x = (self.width() / 2.0 + self.pan.x()) % grid_step
        offset_y = (self.height() / 2.0 + self.pan.y()) % grid_step
        painter.setPen(QPen(QColor(30, 41, 59, 120), 1.4))
        x = offset_x
        while x < self.width():
            y = offset_y
            while y < self.height():
                painter.drawPoint(QPointF(x, y))
                y += grid_step
            x += grid_step

        if not self.nodes:
            painter.setPen(QColor(148, 163, 184))
            painter.setFont(QFont("Segoe UI", 12))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "2. Beyinde henüz kayıtlı anı yok.\n\n"
                "Yukarıdan yeni bir anı ekle veya Jarvis'e\n"
                "\"Adımın Emin olduğunu aklında tut\" diye yaz!",
            )
            return

        focus_id = self.hovered_id or self.selected_id
        focus_neighbors = self.adjacency.get(focus_id, set()) if focus_id else set()
        has_search = bool(self.search_query)

        # 2. Kenarları (bağlantıları) çiz
        label_font = QFont("Segoe UI", 8)
        for edge in self.edges:
            a = self.nodes.get(edge.source)
            b = self.nodes.get(edge.target)
            if a is None or b is None:
                continue

            pa = self._world_to_screen(a.x, a.y)
            pb = self._world_to_screen(b.x, b.y)

            is_focus_edge = focus_id is not None and (edge.source == focus_id or edge.target == focus_id)
            if edge.edge_type == "topic":
                alpha = 220 if is_focus_edge else (28 if focus_id else 95)
                pen = QPen(QColor(192, 132, 252, alpha), 1.8 if is_focus_edge else 1.1, Qt.PenStyle.DashLine)
            else:
                alpha = 210 if is_focus_edge else (24 if focus_id else 80)
                pen = QPen(QColor(100, 116, 139, alpha), 1.7 if is_focus_edge else 1.0)

            painter.setPen(pen)
            painter.drawLine(pa, pb)

            # Odaklanılan çapraz konu bağlantısının ortasında ortak kelime etiketi göster
            if edge.edge_type == "topic" and edge.label and is_focus_edge:
                mid = QPointF((pa.x() + pb.x()) / 2.0, (pa.y() + pb.y()) / 2.0)
                painter.setFont(label_font)
                fm = painter.fontMetrics()
                tw = fm.horizontalAdvance(edge.label) + 10
                th = fm.height() + 4
                pill = QRectF(mid.x() - tw / 2.0, mid.y() - th / 2.0, tw, th)
                painter.setBrush(QColor(30, 27, 75, 225))
                painter.setPen(QPen(QColor(192, 132, 252, 180), 1.0))
                painter.drawRoundedRect(pill, 6, 6)
                painter.setPen(QColor(233, 213, 255))
                painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, edge.label)

        # 3. Düğümleri ve etiketlerini çiz
        for nid, node in self.nodes.items():
            pos = self._world_to_screen(node.x, node.y)
            r = max(4.5, node.radius * self.zoom)

            is_focused = nid == focus_id
            is_neighbor = nid in focus_neighbors
            is_match = nid in self._matched_ids

            dimmed = False
            if has_search and not is_match:
                dimmed = True
            elif focus_id is not None and not (is_focused or is_neighbor):
                dimmed = True

            base_color = QColor(node.data.color)
            alpha = 55 if dimmed else 255

            # Parlak hale (glow)
            if not dimmed and (node.data.node_type != "memory" or is_focused or is_match):
                glow_r = r * (2.5 if (is_focused or is_match) else 1.9)
                grad = QRadialGradient(pos, glow_r)
                glow_c = QColor("#fbbf24") if is_match else QColor(base_color)
                glow_c.setAlpha(110 if (is_focused or is_match) else 65)
                grad.setColorAt(0.0, glow_c)
                glow_c.setAlpha(0)
                grad.setColorAt(1.0, glow_c)
                painter.setBrush(QBrush(grad))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(pos, glow_r, glow_r)

            # Düğüm dairesi
            fill_c = QColor(base_color)
            fill_c.setAlpha(alpha)
            painter.setBrush(fill_c)
            if is_focused or nid == self.selected_id:
                painter.setPen(QPen(QColor(248, 250, 252), 2.2))
            elif is_match:
                painter.setPen(QPen(QColor(251, 191, 36), 2.2))
            else:
                painter.setPen(QPen(QColor(15, 23, 42, alpha), 1.2))
            painter.drawEllipse(pos, r, r)

            # Etiket (çok uzaklaşılmadıysa veya düğüm odaktaysa göster)
            show_label = (
                node.data.node_type != "memory"
                or self.zoom >= 0.72
                or is_focused
                or is_neighbor
                or is_match
            )
            if show_label:
                font_size = 10 if node.data.node_type == "hub" else (9 if node.data.node_type == "category" else 8.5)
                font = QFont("Segoe UI", int(font_size))
                font.setBold(node.data.node_type != "memory" or is_focused)
                painter.setFont(font)
                text_color = QColor(241, 245, 249, 60 if dimmed else 235)
                painter.setPen(text_color)
                text_rect = QRectF(pos.x() - 105, pos.y() + r + 3, 210, 22)
                painter.drawText(
                    text_rect,
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                    node.data.label,
                )


class BrainGraphDialog(QDialog):
    """Obsidian tarzı 2. Beyin Grafiği + Detay İnceleyici + Dışa Aktarma penceresi."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Jarvis — 2. Beyin Grafiği (Obsidian Görünümü)")
        self.resize(980, 650)
        if ICON_ICO.exists():
            self.setWindowIcon(QIcon(str(ICON_ICO)))

        self.current_node: GraphNode | None = None

        self.setStyleSheet(
            """
            QDialog {
                background-color: #090e1a;
                color: #e2e8f0;
                font-family: "Segoe UI";
            }
            QFrame#toolbar, QFrame#inspector {
                background-color: #0f172a;
                border: 1px solid #1e293b;
                border-radius: 12px;
            }
            QLineEdit, QComboBox {
                background-color: #17243d;
                color: #f0f9ff;
                border: 1px solid #2c5282;
                border-radius: 8px;
                padding: 6px 10px;
                font-size: 12px;
            }
            QLineEdit:focus { border: 1px solid #38bdf8; }
            QPushButton {
                background-color: #1e293b;
                color: #e2e8f0;
                border: 1px solid #334155;
                border-radius: 8px;
                padding: 6px 11px;
                font-size: 12px;
            }
            QPushButton:hover { background-color: #334155; color: white; }
            QPushButton#primaryBtn {
                background-color: #0284c7;
                border: none;
                color: white;
                font-weight: 600;
            }
            QPushButton#primaryBtn:hover { background-color: #0ea5e9; }
            QPushButton#obsidianBtn {
                background-color: #6d28d9;
                border: none;
                color: white;
                font-weight: 600;
            }
            QPushButton#obsidianBtn:hover { background-color: #7c3aed; }
            QPushButton#dangerBtn:hover { background-color: #dc2626; border-color: #dc2626; color: white; }
            QListWidget {
                background-color: #090e1a;
                color: #cbd5e1;
                border: 1px solid #1e293b;
                border-radius: 8px;
                padding: 4px;
                font-size: 11.5px;
            }
            QListWidget::item { padding: 4px 6px; border-radius: 5px; }
            QListWidget::item:selected { background-color: #0284c7; color: white; }
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # Üst araç çubuğu
        toolbar = QFrame()
        toolbar.setObjectName("toolbar")
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(10, 8, 10, 8)
        tb_layout.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Beyinde ara...")
        self.search_input.setFixedWidth(180)
        self.search_input.textChanged.connect(self._on_search_changed)

        self.cat_combo = QComboBox()
        self.cat_combo.addItems(list(VALID_CATEGORIES))
        self.cat_combo.setFixedWidth(105)

        self.quick_add_input = QLineEdit()
        self.quick_add_input.setPlaceholderText("Yeni anı ekle ve grafiğe yerleştir...")
        self.quick_add_input.returnPressed.connect(self._add_memory)

        self.add_btn = QPushButton("+ Ekle")
        self.add_btn.setObjectName("primaryBtn")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self._add_memory)

        self.reset_btn = QPushButton("Sıfırla")
        self.reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_btn.clicked.connect(self._reset_view)

        self.export_btn = QPushButton("Obsidian'a Aktar (.md)")
        self.export_btn.setObjectName("obsidianBtn")
        self.export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_btn.clicked.connect(self._export_obsidian)

        tb_layout.addWidget(self.search_input)
        tb_layout.addWidget(self.cat_combo)
        tb_layout.addWidget(self.quick_add_input, 1)
        tb_layout.addWidget(self.add_btn)
        tb_layout.addWidget(self.reset_btn)
        tb_layout.addWidget(self.export_btn)
        root.addWidget(toolbar)

        # Orta alan: Sol grafik tuvali + Sağ detay inceleyici
        body = QHBoxLayout()
        body.setSpacing(10)

        self.canvas = BrainGraphCanvas()
        self.canvas.node_selected.connect(self._on_node_selected)
        body.addWidget(self.canvas, 1)

        inspector = QFrame()
        inspector.setObjectName("inspector")
        inspector.setFixedWidth(265)
        insp_layout = QVBoxLayout(inspector)
        insp_layout.setContentsMargins(12, 12, 12, 12)
        insp_layout.setSpacing(8)

        self.insp_title = QLabel("Düğüm Detayı")
        self.insp_title.setWordWrap(True)
        self.insp_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #f8fafc;")
        insp_layout.addWidget(self.insp_title)

        self.insp_badge = QLabel("Bir düğüme tıkla")
        self.insp_badge.setWordWrap(True)
        self.insp_badge.setStyleSheet("font-size: 11px; color: #7dd3fc;")
        insp_layout.addWidget(self.insp_badge)

        self.insp_body = QLabel(
            "Düğümleri sürükleyerek hareket ettirebilir, fare tekerleğiyle yakınlaştırabilir "
            "ve bir düğümün üstüne gelerek ortak konu bağlantılarını görebilirsin."
        )
        self.insp_body.setWordWrap(True)
        self.insp_body.setStyleSheet(
            "background-color: #090e1a; border: 1px solid #1e293b; "
            "border-radius: 8px; padding: 8px; color: #cbd5e1; font-size: 12px;"
        )
        insp_layout.addWidget(self.insp_body)

        self.insp_links_label = QLabel("Bağlantılı Düğümler:")
        self.insp_links_label.setStyleSheet("font-size: 11.5px; color: #94a3b8; margin-top: 4px;")
        insp_layout.addWidget(self.insp_links_label)

        self.links_list = QListWidget()
        self.links_list.itemClicked.connect(self._on_neighbor_clicked)
        insp_layout.addWidget(self.links_list, 1)

        self.delete_btn = QPushButton("Seçili Anıyı Sil")
        self.delete_btn.setObjectName("dangerBtn")
        self.delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.delete_btn.clicked.connect(self._delete_selected)
        self.delete_btn.hide()
        insp_layout.addWidget(self.delete_btn)

        # Alt istatistik + kategori renk açıklaması
        self.stats_label = QLabel("")
        self.stats_label.setStyleSheet("font-size: 11px; color: #94a3b8;")
        self.stats_label.setWordWrap(True)
        insp_layout.addWidget(self.stats_label)

        legend_html = "  ".join(
            f"<span style='color:{color};'>●</span> {cat}"
            for cat, color in CATEGORY_COLORS.items()
        )
        legend = QLabel(legend_html)
        legend.setWordWrap(True)
        legend.setStyleSheet("font-size: 11px; color: #cbd5e1;")
        insp_layout.addWidget(legend)

        body.addWidget(inspector)
        root.addLayout(body, 1)

        self.refresh_graph()

    def refresh_graph(self) -> None:
        graph = build_brain_graph(memory_module.memory_store)
        self.canvas.load_graph(graph)
        mem_count = sum(1 for n in graph.nodes if n.node_type == "memory")
        topic_links = sum(1 for e in graph.edges if e.edge_type == "topic")
        self.stats_label.setText(f"Toplam {mem_count} anı  •  {topic_links} otomatik konu bağlantısı")

    def _on_search_changed(self, text: str) -> None:
        self.canvas.set_search_query(text)

    def _reset_view(self) -> None:
        self.canvas.reset_view()
        self.canvas.reheat()

    def _add_memory(self) -> None:
        text = self.quick_add_input.text().strip()
        if not text:
            return
        item, _ = memory_module.memory_store.add(text, category=self.cat_combo.currentText())
        self.quick_add_input.clear()
        self.refresh_graph()
        self.canvas.select_node_by_id(f"mem:{item.id}")

    def _delete_selected(self) -> None:
        if self.current_node is None or self.current_node.memory_id is None:
            return
        memory_module.memory_store.delete_by_id(self.current_node.memory_id)
        self.current_node = None
        self.refresh_graph()

    def _on_node_selected(self, node: GraphNode | None) -> None:
        self.current_node = node
        self.links_list.clear()

        if node is None:
            self.insp_title.setText("Düğüm Detayı")
            self.insp_badge.setText("Bir düğüme tıkla")
            self.insp_body.setText(
                "Düğümleri sürükleyerek hareket ettirebilir, fare tekerleğiyle yakınlaştırabilir "
                "ve üstüne gelerek bağlantıları görebilirsin."
            )
            self.delete_btn.hide()
            return

        self.insp_title.setText(node.label)
        if node.node_type == "memory":
            date_part = node.created_at.split("T")[0] if node.created_at else ""
            kw_part = f" • #{', #'.join(node.keywords[:3])}" if node.keywords else ""
            self.insp_badge.setText(f"Anı #{node.memory_id} • {node.category} • {date_part}{kw_part}")
            self.delete_btn.show()
        elif node.node_type == "category":
            self.insp_badge.setText(f"Kategori Düğümü • {node.category}")
            self.delete_btn.hide()
        else:
            self.insp_badge.setText("Merkez Çekirdek")
            self.delete_btn.hide()

        self.insp_body.setText(node.full_text or node.label)

        # Komşu düğümleri listele
        neighbors = self.canvas.adjacency.get(node.node_id, set())
        for nb_id in sorted(neighbors):
            sim_nb = self.canvas.nodes.get(nb_id)
            if sim_nb is None:
                continue
            item = QListWidgetItem(f"• {sim_nb.data.label}")
            item.setData(Qt.ItemDataRole.UserRole, nb_id)
            self.links_list.addItem(item)

    def _on_neighbor_clicked(self, item: QListWidgetItem) -> None:
        nid = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(nid, str):
            self.canvas.select_node_by_id(nid)

    def _export_obsidian(self) -> None:
        vault_dir, count = export_to_obsidian_vault(memory_module.memory_store)
        self.stats_label.setText(f"Obsidian Vault aktarıldı ({count} not): {vault_dir.name}/")
        try:
            os.startfile(str(vault_dir))  # type: ignore[attr-defined]
        except OSError:
            pass
