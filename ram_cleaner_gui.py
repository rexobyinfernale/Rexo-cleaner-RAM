#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""RAM Cleaner - interface graphique PySide6.

Lancement : python ram_cleaner_gui.py
"""

from __future__ import annotations

import os
import sys
from collections import deque
from datetime import datetime

from PySide6.QtCore import (
    QAbstractTableModel,
    QEasingCurve,
    QModelIndex,
    QRectF,
    QSettings,
    QSize,
    QSortFilterProxyModel,
    Qt,
    QThread,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QConicalGradient,
    QFont,
    QFontDatabase,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QStatusBar,
    QStyle,
    QSystemTrayIcon,
    QTabWidget,
    QTableView,
    QVBoxLayout,
    QWidget,
)

import ram_core as core

APP_NAME = "RAM Cleaner"
APP_VERSION = "2.0"
APP_DISPLAY = f"{APP_NAME} {APP_VERSION}"
ORGANISATION = "LylianTools"

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------

BG = "#0a0e13"
BG2 = "#0d131b"
CARD = "#121a24"
CARD_HI = "#16202c"
BORDER = "#1e2a38"
TEXT = "#e7eef6"
MUTED = "#8496a8"
ACCENT = "#4f8cff"
ACCENT_2 = "#22d3a7"
WARN = "#f5a524"
DANGER = "#f2555a"

VERDICT_COLOR = {core.SUR: ACCENT_2, core.INCONNU: WARN, core.PROTEGE: MUTED}
VERDICT_TEXT = {core.SUR: "Inutile", core.INCONNU: "Inconnu", core.PROTEGE: "Protégé"}

SORT_ROLE = Qt.UserRole + 1
PATH_ROLE = Qt.UserRole + 2


# ---------------------------------------------------------------------------
# Icone dessinee a la main (aucune ressource externe)
# ---------------------------------------------------------------------------

def paint_app_icon(painter: QPainter, size: int) -> None:
    painter.setRenderHint(QPainter.Antialiasing, True)
    s = float(size)
    rect = QRectF(0, 0, s, s)
    grad = QLinearGradient(0, 0, s, s)
    grad.setColorAt(0.0, QColor("#4f8cff"))
    grad.setColorAt(1.0, QColor("#22d3a7"))
    path = QPainterPath()
    path.addRoundedRect(rect, s * 0.24, s * 0.24)
    painter.fillPath(path, QBrush(grad))

    # puce memoire
    pad = s * 0.26
    body = QRectF(pad, pad, s - 2 * pad, s - 2 * pad)
    pen = QPen(QColor(255, 255, 255, 235), max(1.4, s * 0.055))
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    r = s * 0.06
    painter.drawRoundedRect(body, r, r)

    # broches
    pin = s * 0.09
    inset = (s - 2 * pad) * 0.26
    for i in range(3):
        off = pad + inset * (i + 1)
        painter.drawLine(QRectF(off, pad, 0, 0).topLeft(),
                         QRectF(off, pad - pin, 0, 0).topLeft())
        painter.drawLine(QRectF(off, s - pad, 0, 0).topLeft(),
                         QRectF(off, s - pad + pin, 0, 0).topLeft())


def check_asset() -> str:
    """Genere une coche blanche et renvoie son chemin (pour le QSS)."""
    from PySide6.QtCore import QStandardPaths

    folder = QStandardPaths.writableLocation(QStandardPaths.TempLocation) or os.environ.get(
        "TEMP", "."
    )
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError:
        pass
    path = os.path.join(folder, "ramcleaner_check.png")
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor("#0b1117"), 4.6)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    trace = QPainterPath()
    trace.moveTo(8, 17)
    trace.lineTo(13.5, 22.5)
    trace.lineTo(24, 10)
    p.drawPath(trace)
    p.end()
    pm.save(path, "PNG")
    return path.replace("\\", "/")


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        paint_app_icon(p, size)
        p.end()
        icon.addPixmap(pm)
    return icon


# ---------------------------------------------------------------------------
# Widgets maison
# ---------------------------------------------------------------------------

class Card(QFrame):
    """Carte arrondie avec titre, valeur et sous-titre."""

    def __init__(self, title: str, value: str = "—", hint: str = "",
                 accent: str = ACCENT, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumHeight(92)

        self._accent = QFrame()
        self._accent.setFixedWidth(3)
        self._accent.setStyleSheet(
            f"background:{accent}; border-radius:1px; border:none;"
        )

        self.title = QLabel(title.upper())
        self.title.setObjectName("cardTitle")
        self.value = QLabel(value)
        self.value.setObjectName("cardValue")
        self.value.setStyleSheet(f"color:{accent};")
        self.hint = QLabel(hint)
        self.hint.setObjectName("cardHint")

        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        col.addWidget(self.title)
        col.addWidget(self.value)
        col.addWidget(self.hint)

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 12, 16, 12)
        row.setSpacing(12)
        row.addWidget(self._accent)
        row.addLayout(col)

    def set(self, value: str | None = None, hint: str | None = None) -> None:
        if value is not None:
            self.value.setText(value)
        if hint is not None:
            self.hint.setText(hint)


class Gauge(QWidget):
    """Jauge circulaire animée."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._pct = 0.0
        self._used = 0
        self._total = 0
        self.setMinimumSize(220, 220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(650)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, value) -> None:
        self._pct = float(value)
        self.update()

    def set_data(self, pct: float, used: int, total: int, animate: bool = True) -> None:
        pct = max(0.0, min(100.0, float(pct)))
        self._used, self._total = used, total
        if animate and abs(pct - self._pct) > 0.2:
            self._anim.stop()
            self._anim.setStartValue(self._pct)
            self._anim.setEndValue(pct)
            self._anim.start()
        else:
            self._pct = pct
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        side = min(self.width(), self.height()) - 26
        if side <= 10:
            return
        cx, cy = self.width() / 2, self.height() / 2
        rect = QRectF(cx - side / 2, cy - side / 2, side, side)
        thickness = max(9.0, side * 0.085)

        track = QPen(QColor("#1b2735"), thickness)
        track.setCapStyle(Qt.RoundCap)
        p.setPen(track)
        p.drawArc(rect, 225 * 16, -270 * 16)

        if self._pct > 0:
            color = QColor(ACCENT_2)
            if self._pct >= 90:
                color = QColor(DANGER)
            elif self._pct >= 75:
                color = QColor(WARN)
            grad = QConicalGradient(cx, cy, 225)
            grad.setColorAt(0.0, color)
            grad.setColorAt(0.5, QColor(ACCENT))
            grad.setColorAt(1.0, color)
            pen = QPen(QBrush(grad), thickness)
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawArc(rect, 225 * 16, int(-270 * 16 * self._pct / 100.0))

        p.setPen(QColor(TEXT))
        f = QFont(self.font())
        f.setPixelSize(int(side * 0.22))
        f.setWeight(QFont.DemiBold)
        p.setFont(f)
        p.drawText(
            QRectF(0, cy - side * 0.30, self.width(), side * 0.38),
            Qt.AlignCenter,
            f"{self._pct:.0f} %",
        )

        f2 = QFont(self.font())
        f2.setPixelSize(max(10, int(side * 0.062)))
        p.setFont(f2)
        p.setPen(QColor(MUTED))
        p.drawText(
            QRectF(0, cy + side * 0.10, self.width(), side * 0.16),
            Qt.AlignCenter,
            "mémoire utilisée",
        )
        p.setPen(QColor(TEXT))
        p.drawText(
            QRectF(0, cy + side * 0.20, self.width(), side * 0.18),
            Qt.AlignCenter,
            f"{core.human_short(self._used)} / {core.human_short(self._total)}",
        )
        p.end()


class Sparkline(QWidget):
    """Historique de la RAM."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.values: deque[float] = deque(maxlen=80)
        self.setFixedHeight(46)
        self.setMinimumWidth(120)

    def push(self, value: float) -> None:
        self.values.append(float(value))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        if len(self.values) < 10:
            pen = QPen(QColor("#1a2634"), 1)
            pen.setStyle(Qt.DotLine)
            p.setPen(pen)
            for frac in (0.25, 0.5, 0.75):
                y = h * frac
                p.drawLine(0, int(y), w, int(y))
            p.setPen(QColor(MUTED))
            f = QFont(self.font())
            f.setPixelSize(10)
            p.setFont(f)
            p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter,
                       "historique de la RAM…")
            p.end()
            return
        n = len(self.values)
        peaks = list(self.values)
        lo, hi = 0.0, 100.0
        span = (hi - lo) or 1.0
        path = QPainterPath()
        for i, v in enumerate(peaks):
            x = i * (w - 1) / (n - 1)
            y = h - 2 - (v - lo) / span * (h - 6)
            if i == 0:
                path.moveTo(x, y)
            else:
                path.lineTo(x, y)

        area = QPainterPath(path)
        area.lineTo(w, h)
        area.lineTo(0, h)
        area.closeSubpath()
        grad = QLinearGradient(0, 0, 0, h)
        grad.setColorAt(0.0, QColor(79, 140, 255, 90))
        grad.setColorAt(1.0, QColor(79, 140, 255, 0))
        p.fillPath(area, QBrush(grad))

        pen = QPen(QColor(ACCENT), 1.8)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.drawPath(path)
        p.end()


# ---------------------------------------------------------------------------
# Modeles de tableaux
# ---------------------------------------------------------------------------

class Column:
    __slots__ = ("key", "title", "width", "numeric")

    def __init__(self, key: str, title: str, width: int = 100, numeric: bool = False):
        self.key = key
        self.title = title
        self.width = width
        self.numeric = numeric


CLEAN_COLUMNS = [
    Column("checked", "", 34),
    Column("name", "Processus", 250),
    Column("ram", "RAM", 90, True),
    Column("reason", "Pourquoi", 240),
    Column("pid", "PID", 70, True),
]

ALL_COLUMNS = [
    Column("name", "Processus", 230),
    Column("verdict", "Statut", 92),
    Column("ram", "RAM", 88, True),
    Column("private", "Privé", 88, True),
    Column("pid", "PID", 70, True),
    Column("session", "Sess.", 56, True),
    Column("age", "Âge", 80, True),
    Column("path", "Chemin", 320),
]


class ProcessModel(QAbstractTableModel):
    def __init__(self, columns: list[Column], checkable: bool = False,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.columns = columns
        self.checkable = checkable
        self._rows: list[core.Proc] = []
        self._checked: set[int] = set()

    # --- API -----------------------------------------------------------
    def set_procs(self, procs: list[core.Proc]) -> None:
        self.beginResetModel()
        self._rows = list(procs)
        self._checked = {p.pid for p in self._rows} if self.checkable else set()
        self.endResetModel()

    def proc_at(self, row: int) -> core.Proc | None:
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None

    def checked_procs(self) -> list[core.Proc]:
        return [p for p in self._rows if p.pid in self._checked]

    def set_all_checked(self, state: bool) -> None:
        self.beginResetModel()
        self._checked = {p.pid for p in self._rows} if state else set()
        self.endResetModel()

    # --- Qt ------------------------------------------------------------
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section: int, orientation, role=Qt.DisplayRole):  # noqa: N802
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return self.columns[section].title
        if orientation == Qt.Horizontal and role == Qt.TextAlignmentRole:
            col = self.columns[section]
            return int(Qt.AlignVCenter | (Qt.AlignRight if col.numeric else Qt.AlignLeft))
        return None

    def flags(self, index: QModelIndex):
        base = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if not index.isValid():
            return Qt.NoItemFlags
        if self.checkable and self.columns[index.column()].key == "checked":
            return base | Qt.ItemIsUserCheckable
        return base

    def setData(self, index: QModelIndex, value, role=Qt.EditRole) -> bool:  # noqa: N802
        if not index.isValid() or role != Qt.CheckStateRole:
            return False
        if not (self.checkable and self.columns[index.column()].key == "checked"):
            return False
        p = self.proc_at(index.row())
        if p is None:
            return False
        if Qt.CheckState(value) == Qt.Checked:
            self._checked.add(p.pid)
        else:
            self._checked.discard(p.pid)
        self.dataChanged.emit(index, index, [Qt.CheckStateRole])
        return True

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        p = self.proc_at(index.row())
        if p is None:
            return None
        key = self.columns[index.column()].key

        if role == Qt.CheckStateRole:
            if self.checkable and key == "checked":
                return Qt.Checked if p.pid in self._checked else Qt.Unchecked
            return None

        if role == PATH_ROLE:
            return p.path

        if role == Qt.ToolTipRole:
            cols = [
                f"<b>{p.name}</b>",
                f"PID {p.pid}",
                core.VERDICT_TEXT.get(p.verdict, p.verdict),
                p.reason,
                f"RAM {core.human(p.working_set)} · privé {core.human(p.private)}",
                f"Démarré il y a {core.human_age(p.age_minutes)}",
                f"<span style='color:#8496a8'>{p.path or 'chemin masqué'}</span>",
            ]
            return "<br>".join(cols)

        if role == Qt.TextAlignmentRole:
            if key in ("ram", "private", "pid", "session", "age"):
                return int(Qt.AlignVCenter | Qt.AlignRight)
            if key == "verdict":
                return int(Qt.AlignVCenter | Qt.AlignLeft)
            return int(Qt.AlignVCenter | Qt.AlignLeft)

        if role == Qt.ForegroundRole:
            if key == "verdict":
                return QBrush(QColor(VERDICT_COLOR.get(p.verdict, TEXT)))
            if key == "ram":
                return QBrush(QColor(TEXT if p.verdict != core.PROTEGE else "#aab8c6"))
            if key in ("path", "age", "session", "private", "pid", "reason"):
                return QBrush(QColor(MUTED))
            return QBrush(QColor(TEXT))

        if role == Qt.FontRole and key == "name":
            f = QFont(QApplication.font())
            f.setWeight(QFont.DemiBold if p.verdict != core.PROTEGE else QFont.Normal)
            return f

        if role == SORT_ROLE:
            if key in ("ram", "private"):
                return p.working_set if key == "ram" else p.private
            if key in ("pid", "session"):
                return p.pid if key == "pid" else p.session
            if key == "age":
                return p.age_minutes
            if key == "verdict":
                return {core.SUR: 0, core.INCONNU: 1, core.PROTEGE: 2}.get(p.verdict, 3)
            if key == "name":
                return p.name.lower()
            return ""

        if role == Qt.DisplayRole:
            if key == "checked":
                return ""
            if key == "name":
                return p.name
            if key == "verdict":
                return VERDICT_TEXT.get(p.verdict, p.verdict)
            if key == "ram":
                return core.human(p.working_set)
            if key == "private":
                return core.human(p.private)
            if key == "pid":
                return str(p.pid)
            if key == "session":
                return str(p.session)
            if key == "age":
                return core.human_age(p.age_minutes)
            if key == "path":
                return p.path or "—"
            if key == "reason":
                return p.reason
        return None


class ProcFilter(QSortFilterProxyModel):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setSortRole(SORT_ROLE)
        self._text = ""
        self._verdict: str | None = None

    def set_text(self, text: str) -> None:
        self._text = (text or "").strip().lower()
        self.invalidateFilter()

    def set_verdict(self, verdict: str | None) -> None:
        self._verdict = verdict or None
        self.invalidateFilter()

    def filterAcceptsRow(self, row: int, parent: QModelIndex) -> bool:  # noqa: N802
        model = self.sourceModel()
        if not isinstance(model, ProcessModel):
            return True
        p = model.proc_at(row)
        if p is None:
            return False
        if self._verdict and p.verdict != self._verdict:
            return False
        if self._text:
            haystack = f"{p.name} {p.path} {p.reason}".lower()
            if self._text not in haystack:
                return False
        return True


# ---------------------------------------------------------------------------
# Threads de travail
# ---------------------------------------------------------------------------

class ScanWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, rules: core.Rules, parent: QWidget | None = None):
        super().__init__(parent)
        self.rules = rules

    def run(self) -> None:
        try:
            self.done.emit(core.scan(self.rules))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class TrimWorker(QThread):
    progress = Signal(str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, procs, min_mb: int, parent: QWidget | None = None):
        super().__init__(parent)
        self.procs = procs
        self.min_mb = min_mb

    def run(self) -> None:
        try:
            self.done.emit(core.trim(self.procs, self.min_mb, progress=self.progress.emit))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class KillWorker(QThread):
    step = Signal(str, bool, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, procs, parent: QWidget | None = None):
        super().__init__(parent)
        self.procs = procs

    def run(self) -> None:
        try:
            self.done.emit(core.kill_all(self.procs, progress=self.step.emit))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


# ---------------------------------------------------------------------------
# Boite de dialogue de details
# ---------------------------------------------------------------------------

class DetailDialog(QDialog):
    kill_requested = Signal(object)

    def __init__(self, proc: core.Proc, can_kill: bool, parent: QWidget | None = None):
        super().__init__(parent)
        self.proc = proc
        self.setWindowTitle(f"{proc.name} — PID {proc.pid}")
        self.setMinimumWidth(560)
        self.setObjectName("dialog")

        title = QLabel(proc.name)
        title.setObjectName("dialogTitle")
        badge = QLabel(VERDICT_TEXT.get(proc.verdict, proc.verdict))
        badge.setObjectName("badge")
        badge.setStyleSheet(
            f"background: rgba(255,255,255,0.06); color:{VERDICT_COLOR.get(proc.verdict, TEXT)};"
            "border-radius:9px; padding:4px 10px; font-weight:600;"
        )

        head = QHBoxLayout()
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(badge)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(10)
        rows = [
            ("PID", str(proc.pid)),
            ("Mémoire (working set)", core.human(proc.working_set)),
            ("Mémoire privée", core.human(proc.private)),
            ("Démarré il y a", core.human_age(proc.age_minutes)),
            ("Session", str(proc.session)),
            ("Raison du classement", proc.reason),
        ]
        for i, (k, v) in enumerate(rows):
            lab = QLabel(k)
            lab.setObjectName("muted")
            val = QLabel(v)
            grid.addWidget(lab, i, 0)
            grid.addWidget(val, i, 1)

        path_lab = QLabel("Chemin")
        path_lab.setObjectName("muted")
        path = QLineEdit(proc.path or "(chemin masqué)")
        path.setReadOnly(True)
        path.setCursorPosition(0)

        buttons = QHBoxLayout()
        copy_btn = QPushButton("Copier le chemin")
        copy_btn.clicked.connect(self._copy)
        folder_btn = QPushButton("Ouvrir le dossier")
        folder_btn.setEnabled(bool(proc.path))
        folder_btn.clicked.connect(self._open_folder)
        buttons.addWidget(copy_btn)
        buttons.addWidget(folder_btn)
        buttons.addStretch(1)
        close_btn = QPushButton("Fermer")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        if can_kill:
            kill_btn = QPushButton("Terminer")
            kill_btn.setObjectName("danger")
            kill_btn.clicked.connect(self._kill)
            buttons.addWidget(kill_btn)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(14)
        lay.addLayout(head)
        lay.addLayout(grid)
        lay.addWidget(path_lab)
        lay.addWidget(path)
        lay.addLayout(buttons)

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.proc.path or "")
        self._toast("Chemin copié")

    def _open_folder(self) -> None:
        import subprocess

        try:
            subprocess.Popen(["explorer", "/select,", self.proc.path])
        except Exception:
            pass

    def _kill(self) -> None:
        self.kill_requested.emit(self.proc)
        self.accept()

    def _toast(self, msg: str) -> None:
        QMessageBox.information(self, APP_NAME, msg)


# ---------------------------------------------------------------------------
# Fenetre principale
# ---------------------------------------------------------------------------

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(ORGANISATION, "RAMCleaner")
        self.setWindowTitle(APP_DISPLAY)
        self.setWindowIcon(app_icon())
        self.resize(1180, 830)
        self.setMinimumSize(980, 720)

        self.rules = core.Rules.load()
        self.procs: list[core.Proc] = []
        self._scan_worker: ScanWorker | None = None
        self._trim_worker: TrimWorker | None = None
        self._kill_worker: KillWorker | None = None
        self._busy = False
        self._last_free = 0
        self._pending_trim = False

        try:
            self.min_mb = int(self.settings.value("min_mb", 40))
        except (TypeError, ValueError):
            self.min_mb = 40
        if not 10 <= self.min_mb <= 400:
            self.min_mb = 40
        self.expert = bool(self.settings.value("expert", False))

        self._build_ui()
        self._build_tray()
        self._wire()

        self.mem_timer = QTimer(self)
        self.mem_timer.setInterval(1500)
        self.mem_timer.timeout.connect(self.refresh_memory)
        self.mem_timer.start()
        self.refresh_memory()

        QTimer.singleShot(150, self.start_scan)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 16, 18, 6)
        outer.setSpacing(14)

        outer.addLayout(self._build_header())

        body = QHBoxLayout()
        body.setSpacing(14)
        body.addWidget(self._build_gauge_card(), 3)
        body.addLayout(self._build_cards(), 5)
        outer.addLayout(body)

        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_clean_tab(), "Nettoyage")
        self.tabs.addTab(self._build_process_tab(), "Processus")
        self.tabs.addTab(self._build_log_tab(), "Journal")
        outer.addWidget(self.tabs, 1)

        bar = QStatusBar()
        bar.setSizeGripEnabled(False)
        self.setStatusBar(bar)
        self.progress = QProgressBar()
        self.progress.setFixedWidth(170)
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        bar.addPermanentWidget(self.progress)
        self.status = bar

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(14)

        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(42, 42))
        title = QLabel(APP_NAME)
        title.setObjectName("h1")
        subtitle = QLabel("Libère la mémoire et les tâches de fond inutiles")
        subtitle.setObjectName("muted")
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(title)
        titles.addWidget(subtitle)

        self.badge_admin = QLabel("Administrateur" if core.is_admin() else "Mode standard")
        self.badge_admin.setObjectName("badge")
        self.badge_admin.setStyleSheet(
            f"background: rgba(34,211,167,0.12); color:{ACCENT_2}; border-radius:10px;"
            "padding:5px 12px; font-weight:600;"
            if core.is_admin()
            else "background: rgba(245,165,36,0.12); color:#f5a524; border-radius:10px;"
            "padding:5px 12px; font-weight:600;"
        )
        self.badge_admin.setToolTip(
            "Clique pour relancer en administrateur" if not core.is_admin() else ""
        )
        self.badge_admin.mousePressEvent = self._maybe_elevate  # type: ignore[method-assign]

        self.btn_refresh = QPushButton("Analyser")
        self.btn_refresh.setObjectName("ghost")
        self.btn_refresh.setToolTip("Rescanner les processus (F5)")

        self.btn_full = QPushButton("Nettoyage complet")
        self.btn_full.setObjectName("primary")
        self.btn_full.setToolTip("Nettoie les bloatwares puis libère la mémoire (Ctrl+Entrée)")

        row.addWidget(logo)
        row.addLayout(titles)
        row.addStretch(1)
        row.addWidget(self.badge_admin)
        row.addWidget(self.btn_refresh)
        row.addWidget(self.btn_full)
        return row

    def _build_gauge_card(self) -> QWidget:
        card = QFrame()
        card.setObjectName("card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(10)

        top = QHBoxLayout()
        lab = QLabel("MÉMOIRE EN DIRECT")
        lab.setObjectName("cardTitle")
        self.live = QLabel("")
        self.live.setObjectName("muted")
        top.addWidget(lab)
        top.addStretch(1)
        top.addWidget(self.live)

        self.gauge = Gauge()

        self.spark = Sparkline()

        self.slider_label = QLabel(f"Seuil d'optimisation : {self.min_mb} Mo")
        self.slider_label.setObjectName("muted")
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(10, 400)
        self.slider.setSingleStep(10)
        self.slider.setValue(self.min_mb)
        self.slider.setToolTip(
            "Les processus utilisant moins que ce seuil sont ignorés par l'optimisation"
        )

        self.btn_trim = QPushButton("Libérer la mémoire")
        self.btn_trim.setObjectName("success")
        self.btn_trim.setToolTip("Vide les working sets sans terminer aucun processus (Ctrl+L)")

        lay.addLayout(top)
        lay.addWidget(self.gauge, 1)
        lay.addWidget(self.spark)
        lay.addWidget(self.slider_label)
        lay.addWidget(self.slider)
        lay.addWidget(self.btn_trim)
        return card

    def _build_cards(self) -> QVBoxLayout:
        col = QVBoxLayout()
        col.setSpacing(14)

        self.card_bloat = Card("Tâches inutiles", "—", "aucune pour l'instant", ACCENT_2)
        self.card_recover = Card("RAM récupérable", "—", "en terminant ces tâches", ACCENT)
        self.card_trim = Card("RAM optimisable", "—", "libérable sans rien tuer", "#a78bfa")
        self.card_count = Card("Processus actifs", "—", "protection active", MUTED)

        grid = QGridLayout()
        grid.setSpacing(14)
        grid.addWidget(self.card_bloat, 0, 0)
        grid.addWidget(self.card_recover, 0, 1)
        grid.addWidget(self.card_trim, 1, 0)
        grid.addWidget(self.card_count, 1, 1)

        tip = QLabel(
            "Les processus système, les applis installées et tout programme avec une fenêtre "
            "ouverte sont protégés — ils ne peuvent pas être terminés par erreur."
        )
        tip.setObjectName("muted")
        tip.setWordWrap(True)

        col.addLayout(grid)
        col.addWidget(tip)
        col.addStretch(1)
        return col

    def _build_clean_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)

        head = QHBoxLayout()
        info = QLabel(
            "Tâches de fond sans fenêtre, connues pour ne rien apporter "
            "(updaters, télémétrie, widgets…)."
        )
        info.setObjectName("muted")
        info.setWordWrap(True)
        self.btn_all = QPushButton("Tout cocher")
        self.btn_all.setObjectName("ghost")
        self.btn_clean_sel = QPushButton("Nettoyer la sélection")
        self.btn_clean_sel.setObjectName("primary")
        head.addWidget(info, 1)
        head.addWidget(self.btn_all)
        head.addWidget(self.btn_clean_sel)
        lay.addLayout(head)

        self.clean_model = ProcessModel(CLEAN_COLUMNS, checkable=True)
        self.clean_proxy = ProcFilter()
        self.clean_proxy.setSourceModel(self.clean_model)
        self.clean_table = self._make_table(self.clean_proxy, CLEAN_COLUMNS)
        self.clean_table.setSelectionMode(QAbstractItemView.NoSelection)
        lay.addWidget(self.clean_table, 1)

        self.clean_empty = QLabel(
            "✔  Aucune tâche inutile détectée pour le moment.\n"
            "   Tu peux lancer une analyse avec F5."
        )
        self.clean_empty.setObjectName("empty")
        self.clean_empty.setAlignment(Qt.AlignCenter)
        self.clean_empty.setVisible(False)
        lay.addWidget(self.clean_empty, 1)
        return page

    def _build_process_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Rechercher un processus, un chemin…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(340)

        self.verdict_filter = QComboBox()
        self.verdict_filter.addItem("Tous les statuts", None)
        self.verdict_filter.addItem("Inutiles", core.SUR)
        self.verdict_filter.addItem("Inconnus", core.INCONNU)
        self.verdict_filter.addItem("Protégés", core.PROTEGE)
        self.verdict_filter.setMinimumWidth(150)

        self.chk_expert = QCheckBox("Mode expert")
        self.chk_expert.setChecked(self.expert)
        self.chk_expert.setToolTip(
            "Débloque la terminaison des processus inconnus (à tes risques)"
        )

        self.btn_kill = QPushButton("Terminer la sélection")
        self.btn_kill.setObjectName("danger")
        self.btn_kill.setEnabled(False)

        head.addWidget(self.search, 1)
        head.addWidget(self.verdict_filter)
        head.addWidget(self.chk_expert)
        head.addWidget(self.btn_kill)
        lay.addLayout(head)

        self.proc_model = ProcessModel(ALL_COLUMNS)
        self.proc_proxy = ProcFilter()
        self.proc_proxy.setSourceModel(self.proc_model)
        self.proc_table = self._make_table(self.proc_proxy, ALL_COLUMNS)
        self.proc_table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.proc_table.setContextMenuPolicy(Qt.CustomContextMenu)
        lay.addWidget(self.proc_table, 1)

        self.proc_count = QLabel("")
        self.proc_count.setObjectName("muted")
        lay.addWidget(self.proc_count)
        return page

    def _build_log_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)

        head = QHBoxLayout()
        info = QLabel("Historique des actions effectuées sur cette machine.")
        info.setObjectName("muted")
        btn_reload = QPushButton("Actualiser")
        btn_reload.setObjectName("ghost")
        btn_folder = QPushButton("Ouvrir le dossier")
        btn_folder.setObjectName("ghost")
        head.addWidget(info, 1)
        head.addWidget(btn_reload)
        head.addWidget(btn_folder)
        lay.addLayout(head)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setObjectName("log")
        self.log_view.setPlaceholderText("Aucune action enregistrée.")
        lay.addWidget(self.log_view, 1)

        btn_reload.clicked.connect(self.reload_log)
        btn_folder.clicked.connect(self.open_app_folder)
        return page

    def _make_table(self, proxy: ProcFilter, columns: list[Column]) -> QTableView:
        table = QTableView()
        table.setModel(proxy)
        table.setSortingEnabled(True)
        table.sortByColumn(2 if len(columns) > 2 else 0, Qt.DescendingOrder)
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(30)
        table.setAlternatingRowColors(True)
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setFocusPolicy(Qt.StrongFocus)
        header = table.horizontalHeader()
        header.setHighlightSections(False)
        header.setStretchLastSection(True)
        for i, col in enumerate(columns):
            if col.key in ("checked", "pid", "session", "verdict", "age"):
                header.setSectionResizeMode(i, QHeaderView.Fixed)
                table.setColumnWidth(i, col.width)
            elif col.key == "ram":
                header.setSectionResizeMode(i, QHeaderView.Fixed)
                table.setColumnWidth(i, col.width)
            else:
                header.setSectionResizeMode(i, QHeaderView.Interactive)
                table.setColumnWidth(i, col.width)
        return table

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        act_show = QAction("Afficher", self)
        act_show.triggered.connect(self.show_window)
        act_trim = QAction("Libérer la mémoire", self)
        act_trim.triggered.connect(self.start_trim)
        act_clean = QAction("Nettoyage complet", self)
        act_clean.triggered.connect(self.full_clean)
        act_quit = QAction("Quitter", self)
        act_quit.triggered.connect(self.quit_app)
        menu.addAction(act_show)
        menu.addSeparator()
        menu.addAction(act_trim)
        menu.addAction(act_clean)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: self.show_window()
            if reason == QSystemTrayIcon.Trigger
            else None
        )
        self.tray.show()

    def _wire(self) -> None:
        self.btn_refresh.clicked.connect(self.start_scan)
        self.btn_full.clicked.connect(self.full_clean)
        self.btn_trim.clicked.connect(self.start_trim)
        self.btn_clean_sel.clicked.connect(self.clean_selection)
        self.btn_all.clicked.connect(self.toggle_all)
        self.search.textChanged.connect(self._on_filter)
        self.verdict_filter.currentIndexChanged.connect(self._on_filter)
        self.chk_expert.toggled.connect(self._on_expert)
        self.btn_kill.clicked.connect(self.kill_selection)
        self.proc_table.selectionModel().selectionChanged.connect(self._update_kill_button)
        self.proc_table.doubleClicked.connect(self._show_details)
        self.proc_table.customContextMenuRequested.connect(self._context_menu)
        self.slider.valueChanged.connect(self._on_slider)
        self.clean_model.dataChanged.connect(lambda *_: self._update_clean_button())

        for text, seq, slot in (
            ("Analyser", "F5", self.start_scan),
            ("Libérer la mémoire", "Ctrl+L", self.start_trim),
            ("Nettoyage complet", "Ctrl+Return", self.full_clean),
        ):
            act = QAction(text, self)
            act.setShortcut(seq)
            act.triggered.connect(slot)
            self.addAction(act)

    # -------------------------------------------------------------- actions
    def _maybe_elevate(self, event) -> None:
        if core.is_admin():
            return
        box = QMessageBox(self)
        box.setWindowTitle("Administrateur")
        box.setText("Relancer RAM Cleaner en administrateur ?")
        box.setInformativeText(
            "Permet de voir et nettoyer les processus de tous les comptes, "
            "et d'optimiser davantage de processus."
        )
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        if box.exec() != QMessageBox.Yes:
            return
        import subprocess

        exe = sys.executable
        params = [] if getattr(sys, "frozen", False) else [os.path.abspath(__file__)]
        try:
            import ctypes

            params_str = " ".join(f'"{p}"' for p in params)
            if ctypes.windll.shell32.ShellExecuteW(
                None, "runas", exe, params_str, None, 1
            ) > 32:
                self.quit_app()
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, APP_NAME, f"Élévation impossible : {exc}")

    def _set_busy(self, busy: bool, message: str = "") -> None:
        self._busy = busy
        self.progress.setVisible(busy)
        for w in (self.btn_refresh, self.btn_full, self.btn_trim,
                  self.btn_clean_sel, self.btn_kill, self.btn_all):
            w.setEnabled(not busy)
        if not busy:
            self._update_kill_button()
            self._update_clean_button()
        if message:
            self.status.showMessage(message)

    def start_scan(self) -> None:
        if self._busy:
            return
        self._set_busy(True, "Analyse des processus…")
        self._scan_worker = ScanWorker(self.rules, self)
        self._scan_worker.done.connect(self._on_scan)
        self._scan_worker.failed.connect(self._on_error)
        self._scan_worker.finished.connect(lambda: self._set_busy(False))
        self._scan_worker.start()

    def _on_scan(self, procs: list[core.Proc]) -> None:
        self.procs = procs
        s = core.summarize(procs, self.min_mb)

        self.clean_model.set_procs(s.bloat)
        self.proc_model.set_procs(procs)

        self.clean_table.setVisible(bool(s.bloat))
        self.clean_empty.setVisible(not s.bloat)

        self.card_bloat.set(
            str(s.bloat_count),
            "tâche inutile" if s.bloat_count == 1 else "tâches inutiles",
        )
        self.card_recover.set(
            core.human_short(s.bloat_bytes), "si tu les termines"
        )
        self.card_trim.set(
            core.human_short(s.trim_bytes),
            f"{s.trim_count} processus > {self.min_mb} Mo",
        )
        self.card_count.set(
            str(s.total_procs),
            f"{s.protected_count} protégés · {len(s.unknown)} inconnus",
        )
        self.proc_count.setText(
            f"{len(procs)} processus · {s.protected_count} protégés · "
            f"{s.bloat_count} inutiles · {len(s.unknown)} inconnus"
        )
        self._update_clean_button()
        self._update_kill_button()
        self.btn_all.setText("Tout décocher")
        self.reload_log()

        total = sum(p.working_set for p in procs)
        self.status.showMessage(
            f"Analyse terminée — {len(procs)} processus, {core.human(total)} de mémoire résidente",
            6000,
        )
        if self._pending_trim:
            self._pending_trim = False
            QTimer.singleShot(200, self.start_trim)

    def _on_error(self, message: str) -> None:
        self._set_busy(False)
        QMessageBox.critical(self, APP_NAME, f"Erreur :\n{message}")

    def refresh_memory(self) -> None:
        try:
            state = core.memory()
        except Exception:
            return
        self.gauge.set_data(state["percent"], state["used"], state["total"])
        self.spark.push(state["percent"])
        self._last_free = state["free"]
        self.live.setText(f"{core.human(state['free'])} libres")

    def start_trim(self) -> None:
        if self._busy:
            return
        if not self.procs:
            self.start_scan()
            return
        self._set_busy(True, "Libération de la mémoire…")
        self._trim_worker = TrimWorker(self.procs, self.min_mb, self)
        self._trim_worker.progress.connect(lambda s: self.status.showMessage(s))
        self._trim_worker.done.connect(self._on_trim)
        self._trim_worker.failed.connect(self._on_error)
        self._trim_worker.finished.connect(lambda: self._set_busy(False))
        self._trim_worker.start()

    def _on_trim(self, items: list[core.TrimItem]) -> None:
        self._set_busy(False)
        freed = sum(i.freed for i in items)
        ok = sum(1 for i in items if i.ok)
        if not items:
            self.status.showMessage("Rien à optimiser au-dessus du seuil.", 6000)
            return
        self.append_log(
            f"TRIM {ok}/{len(items)} processus, {core.human(freed)} libérés"
        )
        self.refresh_memory()
        QMessageBox.information(
            self, APP_NAME,
            f"{ok} processus optimisés\n"
            f"{core.human(freed)} de mémoire libérés\n\n"
            f"RAM disponible : {core.human(self._last_free)}",
        )
        QTimer.singleShot(400, self.start_scan)

    def full_clean(self) -> None:
        if self._busy:
            return
        bloat = [p for p in self.procs if p.verdict == core.SUR]
        if not bloat:
            self.start_trim()
            return
        if not self._confirm(bloat, "Nettoyage complet"):
            return
        self._do_kill(bloat, then_trim=True)

    def clean_selection(self) -> None:
        if self._busy:
            return
        selected = self.clean_model.checked_procs()
        if not selected:
            self.status.showMessage("Aucune tâche cochée.", 5000)
            return
        if not self._confirm(selected, "Nettoyer la sélection"):
            return
        self._do_kill(selected)

    def kill_selection(self) -> None:
        if self._busy:
            return
        procs = self._selected_procs(self.proc_table, self.proc_proxy)
        if not procs:
            return
        blocked = [p for p in procs if p.verdict == core.PROTEGE]
        if blocked:
            QMessageBox.warning(
                self, APP_NAME,
                "Impossible : ces processus sont protégés.\n\n"
                + "\n".join(f"• {p.name} ({p.reason})" for p in blocked[:8]),
            )
            return
        if not self._confirm(procs, "Terminer la sélection"):
            return
        self._do_kill(procs)

    def _do_kill(self, procs: list[core.Proc], then_trim: bool = False) -> None:
        self._set_busy(True, "Terminaison des processus…")
        self._kill_worker = KillWorker(procs, self)
        self._kill_worker.step.connect(self._on_kill_step)
        self._kill_worker.done.connect(
            lambda results: self._on_kill_done(results, then_trim)
        )
        self._kill_worker.failed.connect(self._on_error)
        self._kill_worker.finished.connect(lambda: self._set_busy(False))
        self._kill_worker.start()

    def _on_kill_step(self, name: str, ok: bool, msg: str) -> None:
        self.status.showMessage(f"{'Terminé' if ok else 'Échec'} : {name} ({msg})")

    def _on_kill_done(self, results: list[core.KillResult], then_trim: bool) -> None:
        self._set_busy(False)
        ok = [r for r in results if r.ok]
        ko = [r for r in results if not r.ok]
        freed = sum(r.proc.working_set for r in ok)
        self.append_log(
            f"CLEAN {len(ok)}/{len(results)} processus, {core.human(freed)} libérés"
        )
        for r in ok:
            self.append_log(f"  terminé  {r.proc.name} (PID {r.proc.pid}) "
                            f"{core.human(r.proc.working_set)}")
        for r in ko:
            self.append_log(f"  échec    {r.proc.name} (PID {r.proc.pid}) : {r.message}")

        msg = f"{len(ok)} processus terminés, {core.human(freed)} libérés."
        if ko:
            msg += f"\n{len(ko)} échec(s) — voir le journal."
        self.status.showMessage(msg.replace("\n", " "), 8000)
        self.refresh_memory()

        if then_trim:
            self._pending_trim = True
            QTimer.singleShot(400, self.start_scan)
        else:
            QTimer.singleShot(500, self.start_scan)

    # ------------------------------------------------------------- helpers
    def _confirm(self, procs: list[core.Proc], title: str) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setIcon(QMessageBox.Warning)
        total = sum(p.working_set for p in procs)
        box.setText(f"Terminer {len(procs)} processus ?")
        lines = [f"• {p.name} — {core.human(p.working_set)}" for p in procs[:10]]
        if len(procs) > 10:
            lines.append(f"… et {len(procs) - 10} autres")
        box.setInformativeText(
            "\n".join(lines)
            + f"\n\nEnviron {core.human(total)} de RAM seront libérés.\n"
            "Les processus protégés ne sont pas concernés."
        )
        ok_btn = box.addButton("Terminer", QMessageBox.AcceptRole)
        box.addButton("Annuler", QMessageBox.RejectRole)
        box.setDefaultButton(ok_btn)
        box.exec()
        return box.clickedButton() is ok_btn

    def _selected_procs(self, table: QTableView, proxy: ProcFilter) -> list[core.Proc]:
        procs = []
        for index in table.selectionModel().selectedRows():
            src = proxy.mapToSource(index)
            p = self.proc_model.proc_at(src.row())
            if p:
                procs.append(p)
        return procs

    def _on_filter(self) -> None:
        self.proc_proxy.set_text(self.search.text())
        self.proc_proxy.set_verdict(self.verdict_filter.currentData())

    def _on_expert(self, enabled: bool) -> None:
        self.expert = enabled
        self.settings.setValue("expert", enabled)
        self._update_kill_button()
        if enabled:
            box = QMessageBox(self)
            box.setWindowTitle("Mode expert")
            box.setIcon(QMessageBox.Warning)
            box.setText("Terminer des processus inconnus ?")
            box.setInformativeText(
                "Ils ne sont pas reconnus comme inutiles : il peut s'agir d'une "
                "appli minimisée, d'un jeu ou d'un service tiers.\n\n"
                "Tout processus système, protégé ou rattaché à Windows restera "
                "impossible à terminer."
            )
            box.setStandardButtons(QMessageBox.Ok)
            box.exec()

    def _on_slider(self, value: int) -> None:
        self.min_mb = value
        self.settings.setValue("min_mb", value)
        self.slider_label.setText(f"Seuil d'optimisation : {value} Mo")
        if self.procs:
            s = core.summarize(self.procs, value)
            self.card_trim.set(
                core.human_short(s.trim_bytes), f"{s.trim_count} processus > {value} Mo"
            )

    def _update_kill_button(self) -> None:
        try:
            procs = self._selected_procs(self.proc_table, self.proc_proxy)
        except RuntimeError:
            return
        allowed = bool(procs) and all(
            p.verdict == core.SUR or (self.expert and p.verdict == core.INCONNU)
            for p in procs
        )
        self.btn_kill.setEnabled(allowed and not self._busy)

    def _update_clean_button(self) -> None:
        n = len(self.clean_model.checked_procs())
        total = sum(p.working_set for p in self.clean_model.checked_procs())
        self.btn_clean_sel.setText(
            f"Nettoyer la sélection ({n})" if n else "Nettoyer la sélection"
        )
        self.btn_clean_sel.setEnabled(n > 0 and not self._busy)
        self.btn_clean_sel.setToolTip(f"{core.human(total)} récupérables")

    def toggle_all(self) -> None:
        all_checked = len(self.clean_model.checked_procs()) == self.clean_model.rowCount()
        self.clean_model.set_all_checked(not all_checked)
        self.btn_all.setText("Tout décocher" if not all_checked else "Tout cocher")
        self._update_clean_button()

    def _show_details(self, index: QModelIndex) -> None:
        src = self.proc_proxy.mapToSource(index)
        p = self.proc_model.proc_at(src.row())
        if not p:
            return
        can_kill = p.verdict == core.SUR or (self.expert and p.verdict == core.INCONNU)
        dlg = DetailDialog(p, can_kill, self)
        dlg.kill_requested.connect(lambda proc: self._do_kill([proc]))
        dlg.exec()

    def _context_menu(self, pos) -> None:
        index = self.proc_table.indexAt(pos)
        if not index.isValid():
            return
        src = self.proc_proxy.mapToSource(index)
        p = self.proc_model.proc_at(src.row())
        if not p:
            return
        menu = QMenu(self)
        act_details = menu.addAction("Détails…")
        act_copy = menu.addAction("Copier le chemin")
        act_pid = menu.addAction("Copier le PID")
        act_folder = menu.addAction("Ouvrir le dossier")
        menu.addSeparator()
        act_kill = menu.addAction("Terminer ce processus")
        act_kill.setEnabled(p.verdict == core.SUR or (self.expert and p.verdict == core.INCONNU))
        chosen = menu.exec(self.proc_table.viewport().mapToGlobal(pos))
        if chosen == act_details:
            self._show_details(index)
        elif chosen == act_copy:
            QApplication.clipboard().setText(p.path or "")
        elif chosen == act_pid:
            QApplication.clipboard().setText(str(p.pid))
        elif chosen == act_folder and p.path:
            import subprocess

            subprocess.Popen(["explorer", "/select,", p.path])
        elif chosen == act_kill:
            if self._confirm([p], "Terminer le processus"):
                self._do_kill([p])

    # --------------------------------------------------------------- log
    def append_log(self, text: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"{stamp}  {text}")

    def reload_log(self) -> None:
        content = core.read_log(300)
        self.log_view.setPlainText(content)

    def open_app_folder(self) -> None:
        import subprocess

        subprocess.Popen(["explorer", str(core.app_dir())])

    # -------------------------------------------------------------- window
    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self) -> None:
        self.settings.setValue("geometry", self.saveGeometry())
        self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.settings.value("close_to_tray", False, bool) and self.tray.isVisible():
            event.ignore()
            self.hide()
            self.tray.showMessage(
                APP_NAME,
                "Toujours actif dans la barre système.",
                QSystemTrayIcon.Information,
                2500,
            )
            return
        self.settings.setValue("geometry", self.saveGeometry())
        self.tray.hide()
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------

STYLE = f"""
QWidget {{
    color: {TEXT};
    font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}}
QWidget#root {{
    background: qlineargradient(x1:0, y1:0, x2:0.6, y2:1,
                                stop:0 #0a0e13, stop:0.55 #0b1017, stop:1 #0a1119);
}}
QMainWindow {{ background: {BG}; }}

QLabel#h1 {{ font-size: 22px; font-weight: 700; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#cardTitle {{ color: {MUTED}; font-size: 10px; font-weight: 700; }}
QLabel#cardValue {{ font-size: 26px; font-weight: 700; }}
QLabel#cardHint {{ color: {MUTED}; font-size: 11px; }}
QLabel#empty {{ color: {MUTED}; font-size: 14px; line-height: 150%; }}
QLabel#dialogTitle {{ font-size: 18px; font-weight: 700; }}

QFrame#card {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 {CARD}, stop:1 #101821);
    border: 1px solid {BORDER};
    border-radius: 16px;
}}

QTabWidget::pane {{ border: none; }}
QTabBar::tab {{
    background: transparent; color: {MUTED};
    padding: 8px 18px; margin-right: 4px;
    border-radius: 9px; font-weight: 600;
}}
QTabBar::tab:hover {{ color: #c6d3e1; background: #121a24; }}
QTabBar::tab:selected {{ background: #18222e; color: {TEXT}; }}

QPushButton {{
    background: {CARD_HI}; color: {TEXT};
    border: 1px solid {BORDER};
    border-radius: 10px; padding: 9px 16px; font-weight: 600;
}}
QPushButton:hover {{ background: #1d2937; border-color: #2c3d51; }}
QPushButton:pressed {{ background: #131c26; }}
QPushButton:disabled {{ color: #566472; background: #101822; border-color: #182230; }}

QPushButton#primary {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #4f8cff, stop:1 #3d74e8);
    border: none; color: white;
}}
QPushButton#primary:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #6aa0ff, stop:1 #4d84f5);
}}
QPushButton#primary:disabled {{ background: #1b2836; color: #5c6b7a; }}

QPushButton#success {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #24e0b0, stop:1 #14b892);
    border: none; color: #04241c;
}}
QPushButton#success:hover {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #3ef0c2, stop:1 #1ecba3);
}}
QPushButton#success:disabled {{ background: #142620; color: #46635a; }}

QPushButton#danger {{
    background: rgba(242,85,90,0.14); color: #ff8d92;
    border: 1px solid rgba(242,85,90,0.35);
}}
QPushButton#danger:hover {{ background: rgba(242,85,90,0.24); }}
QPushButton#danger:disabled {{ color: #5c4648; background: #141b22; border-color: #1b232c; }}

QPushButton#ghost {{ background: transparent; border: 1px solid {BORDER}; }}
QPushButton#ghost:hover {{ background: #141d27; }}

QTableView {{
    background: #0d141c;
    alternate-background-color: #101822;
    border: 1px solid {BORDER};
    border-radius: 12px;
    gridline-color: transparent;
    selection-background-color: #1b2b3f;
    selection-color: #ffffff;
    outline: 0;
}}
QTableView::item {{ padding: 4px 8px; border: none; }}
QTableView::indicator {{ width: 15px; height: 15px; }}
QHeaderView::section {{
    background: #111a24; color: {MUTED};
    border: none; border-bottom: 1px solid {BORDER};
    padding: 8px 8px; font-weight: 700; font-size: 11px;
}}
QHeaderView::section:hover {{ color: #c6d3e1; }}

QLineEdit, QComboBox {{
    background: #0f1720; border: 1px solid {BORDER};
    border-radius: 9px; padding: 7px 10px; color: {TEXT};
    selection-background-color: #2b4a75;
}}
QComboBox {{ padding-right: 26px; }}
QLineEdit:focus, QComboBox:focus {{ border-color: #35507a; }}
QLineEdit[readOnly="true"] {{ color: {MUTED}; }}
QComboBox QAbstractItemView {{
    background: #121b25; border: 1px solid {BORDER};
    selection-background-color: #1d2b3d; outline: 0;
    padding: 4px;
}}

QCheckBox {{ spacing: 8px; color: {TEXT}; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid #33465c; background: #0f1720;
}}
QCheckBox::indicator:hover {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{
    background: {ACCENT}; border-color: {ACCENT}; image: url(__CHECK__);
}}
QTableView::indicator {{
    width: 16px; height: 16px; border-radius: 5px;
    border: 1px solid #33465c; background: #0f1720;
}}
QTableView::indicator:checked {{
    background: {ACCENT}; border-color: {ACCENT}; image: url(__CHECK__);
}}

QSlider::groove:horizontal {{
    height: 4px; background: #1b2836; border-radius: 2px;
}}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 14px; height: 14px; margin: -6px 0;
    border-radius: 7px; background: #e7eef6; border: 2px solid {ACCENT};
}}
QSlider::handle:horizontal:hover {{ background: white; }}

QPlainTextEdit#log {{
    background: #0c131a; border: 1px solid {BORDER};
    border-radius: 12px; padding: 10px;
    font-family: "Cascadia Mono", "Consolas", monospace; font-size: 12px;
    color: #b6c6d6;
}}

QProgressBar {{
    background: #121a24; border: 1px solid {BORDER};
    border-radius: 7px; height: 8px; text-align: center;
}}
QProgressBar::chunk {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 {ACCENT}, stop:1 {ACCENT_2});
    border-radius: 6px;
}}

QStatusBar {{ background: transparent; color: {MUTED}; }}
QStatusBar::item {{ border: none; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{
    background: #26374a; border-radius: 4px; min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: #33485f; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: #26374a; border-radius: 4px; }}

QToolTip {{
    background: #121b25; color: {TEXT};
    border: 1px solid {BORDER}; border-radius: 8px; padding: 6px 8px;
}}
QMessageBox {{ background: {BG2}; }}
QMessageBox QLabel {{ color: {TEXT}; }}
QMenu {{
    background: #121b25; border: 1px solid {BORDER};
    border-radius: 10px; padding: 6px;
}}
QMenu::item {{ padding: 7px 18px; border-radius: 7px; }}
QMenu::item:selected {{ background: #1d2b3d; }}
"""


# ---------------------------------------------------------------------------
# Entree
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    screenshot = None
    tab_index = None
    if "--tab" in argv:
        j = argv.index("--tab")
        if j + 1 < len(argv):
            tab_index = int(argv[j + 1])
    if "--selftest" in argv:
        i = argv.index("--selftest")
        if i + 1 < len(argv) and not argv[i + 1].startswith("-"):
            screenshot = argv[i + 1]

    QApplication.setAttribute(Qt.AA_DontShowIconsInMenus, False)
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_DISPLAY)
    app.setOrganizationName(ORGANISATION)
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon())
    app.setStyleSheet(STYLE.replace("__CHECK__", check_asset()))

    font = QFont("Segoe UI Variable Text")
    font.setPointSizeF(9.75)
    if not QFontDatabase.hasFamily("Segoe UI Variable Text"):
        font = QFont("Segoe UI")
        font.setPointSizeF(9.5)
    app.setFont(font)

    win = MainWindow()
    geometry = win.settings.value("geometry")
    if geometry and not screenshot:
        win.restoreGeometry(geometry)
    win.show()
    if tab_index is not None:
        win.tabs.setCurrentIndex(tab_index)

    if screenshot:
        win.move(-4000, -3000)

        def capture() -> None:
            win.grab().save(screenshot)
            app.quit()

        QTimer.singleShot(3200, capture)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
