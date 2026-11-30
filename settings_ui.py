# -*- coding: utf-8 -*-
"""MC 桌宠设置面板（深色、自动保存）。"""

import json

from PySide6.QtCore import Property, QRectF, Qt, QPropertyAnimation, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QScrollArea,
    QSizeGrip,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

DEFAULTS = {
    "scale": 0.5,
    "char": "",
    "gravity": 1400,
    "decay": 0.90,
    "speed": 2600,
    "idle_show": 45,
    "walk": True,
    "walk_min": 8,
    "walk_max": 20,
    "walk_speed": 130,
    "sleep": True,
    "sleep_after": 180,
    "collide": True,
    "collide_tol": 12,
}

VERSION = "v0.1.0"

ON_COLOR = QColor(223, 105, 49)
OFF_COLOR = QColor(58, 59, 67)
KNOB_COLOR = QColor(255, 255, 255)

STYLE = """
QDialog { background: #1c1c1c; border: 1px solid #2b2c32; }
QWidget { color: #e6e6ea; font-family: "Microsoft YaHei"; font-size: 13px; }
QWidget#titlebar { background: #17181c; }
QLabel#winTitle { font-size: 14px; font-weight: bold; color: #f0f0f3; }
QPushButton#closeBtn { background: transparent; border: none; color: #b9bac1; font-size: 15px; }
QPushButton#closeBtn:hover { background: #3a2630; border-radius: 6px; color: #ff6b8a; }
QListWidget { background: #1c1c1c; border: none; outline: none; }
QListWidget::item { padding: 9px 14px; border-radius: 8px; color: #b9bac1; }
QListWidget::item:selected { background: #2a2b32; color: #ffffff; }
QListWidget::item:hover { background: #24252b; }
QLabel#pageTitle { font-size: 20px; font-weight: bold; color: #ffffff; }
QLabel#sectionTitle { font-size: 15px; font-weight: bold; color: #ffffff; padding-top: 6px; }
QLabel#rowTitle { font-size: 13px; color: #ececf0; }
QLabel#rowDesc { color: #8f9099; font-size: 12px; }
QLabel#hint { color: #8f9099; font-size: 12px; }
QFrame#card { background: #232429; border-radius: 10px; }
QSpinBox, QDoubleSpinBox {
    background: #2c2d34; border: 1px solid #3a3b43; border-radius: 6px;
    padding: 4px 8px; color: #ffffff; min-width: 90px;
}
QComboBox {
    background: #2c2d34; border: 1px solid #3a3b43; border-radius: 6px;
    padding: 4px 8px; color: #ffffff; min-width: 180px;
}
QPushButton#resetBtn {
    background: transparent; border: none; border-radius: 8px;
    padding: 8px 12px; color: #b9bac1; text-align: left;
}
QPushButton#resetBtn:hover { background: #24252b; }
QScrollArea { border: none; background: #1c1c1c; }
QScrollArea > QWidget > QWidget { background: #1c1c1c; }
QStackedWidget { background: #1c1c1c; }
"""


def load(path: str) -> dict:
    data = dict(DEFAULTS)
    try:
        with open(path, "r", encoding="utf-8") as f:
            got = json.load(f)
        if isinstance(got, dict):
            for k in DEFAULTS:
                if k in got:
                    data[k] = got[k]
    except Exception:
        pass
    return data


def save(path: str, data: dict) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


class ToggleSwitch(QCheckBox):
    W = 44
    H = 24

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(self.W, self.H)
        self._offset = 1.0 if self.isChecked() else 0.0
        self._anim = QPropertyAnimation(self, b"offset", self)
        self._anim.setDuration(140)
        self.toggled.connect(self._animate)

    def _get_offset(self):
        return self._offset

    def _set_offset(self, value):
        self._offset = float(value)
        self.update()

    offset = Property(float, _get_offset, _set_offset)

    def _animate(self, checked):
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setChecked(not self.isChecked())
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = self.H / 2.0
        p.setBrush(ON_COLOR if self.isChecked() else OFF_COLOR)
        p.drawRoundedRect(QRectF(0, 0, self.W, self.H), r, r)
        d = self.H - 6
        x = 3 + self._offset * (self.W - d - 6)
        p.setBrush(KNOB_COLOR)
        p.drawEllipse(QRectF(x, 3, d, d))


def _row(title: str, desc: str, control: QWidget) -> QFrame:
    card = QFrame()
    card.setObjectName("card")
    lay = QHBoxLayout(card)
    lay.setContentsMargins(14, 10, 14, 10)
    text = QVBoxLayout()
    text.setSpacing(2)
    t = QLabel(title)
    t.setObjectName("rowTitle")
    d = QLabel(desc)
    d.setObjectName("rowDesc")
    d.setWordWrap(True)
    text.addWidget(t)
    text.addWidget(d)
    lay.addLayout(text, 1)
    lay.addWidget(control, 0, Qt.AlignVCenter)
    return card


def _page(title: str):
    page = QWidget()
    page.setStyleSheet("background: #1c1c1c;")
    outer = QVBoxLayout(page)
    outer.setContentsMargins(24, 18, 24, 18)
    outer.setSpacing(10)
    h = QLabel(title)
    h.setObjectName("pageTitle")
    outer.addWidget(h)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setStyleSheet("background: #1c1c1c; border: none;")
    inner = QWidget()
    inner.setStyleSheet("background: #1c1c1c;")
    v = QVBoxLayout(inner)
    v.setContentsMargins(0, 6, 0, 6)
    v.setSpacing(8)
    scroll.setWidget(inner)
    outer.addWidget(scroll, 1)
    return page, v


class SettingsDialog(QDialog):
    def __init__(self, parent, values: dict, on_apply, characters=None):
        super().__init__(parent)
        self.setWindowTitle("桌宠设置")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setMinimumSize(720, 520)
        self.resize(860, 640)
        self.setStyleSheet(STYLE)
        self._on_apply = on_apply
        self._chars = characters or []
        self._drag = None
        self._title_h = 44
        self._ready = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        titlebar = QWidget()
        titlebar.setObjectName("titlebar")
        titlebar.setFixedHeight(self._title_h)
        tb = QHBoxLayout(titlebar)
        tb.setContentsMargins(16, 0, 10, 0)
        win_title = QLabel("桌宠设置")
        win_title.setObjectName("winTitle")
        btn_close = QPushButton("✕")
        btn_close.setObjectName("closeBtn")
        btn_close.setFixedSize(28, 28)
        btn_close.clicked.connect(self.close)
        tb.addWidget(win_title)
        tb.addStretch(1)
        tb.addWidget(btn_close)
        outer.addWidget(titlebar)

        content = QWidget()
        root = QHBoxLayout(content)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        outer.addWidget(content, 1)

        left = QWidget()
        left.setFixedWidth(200)
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(14, 16, 14, 14)
        left_lay.setSpacing(8)
        self.nav = QListWidget()
        for name in ("常规", "动作", "关于"):
            self.nav.addItem(name)
        left_lay.addWidget(self.nav, 1)

        self.save_hint = QLabel("已自动保存")
        self.save_hint.setObjectName("hint")
        self.save_hint.setAlignment(Qt.AlignCenter)
        left_lay.addWidget(self.save_hint)

        btn_reset = QPushButton("恢复默认")
        btn_reset.setObjectName("resetBtn")
        btn_reset.clicked.connect(self._reset)
        left_lay.addWidget(btn_reset)

        ver = QLabel(VERSION)
        ver.setObjectName("hint")
        ver.setAlignment(Qt.AlignCenter)
        left_lay.addWidget(ver)
        root.addWidget(left)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        # 常规
        page, v = _page("常规")
        sec = QLabel("外观")
        sec.setObjectName("sectionTitle")
        v.addWidget(sec)

        self.scale = QDoubleSpinBox()
        self.scale.setRange(0.2, 1.5)
        self.scale.setSingleStep(0.05)
        self.scale.setValue(float(values.get("scale", 0.5)))
        v.addWidget(_row("窗口缩放", "桌宠显示大小，1.0 为原始尺寸。", self.scale))

        self.char_combo = QComboBox()
        for c in self._chars:
            self.char_combo.addItem(c, c)
        idx = self.char_combo.findData(values.get("char", ""))
        if idx >= 0:
            self.char_combo.setCurrentIndex(idx)
        v.addWidget(_row("初始角色", "启动时显示哪个角色。", self.char_combo))

        self.idle_show = QSpinBox()
        self.idle_show.setRange(5, 600)
        self.idle_show.setSuffix(" 秒")
        self.idle_show.setValue(int(values.get("idle_show", 45)))
        v.addWidget(_row("随机表演间隔", "待机多久随便做个动作。", self.idle_show))

        v.addStretch(1)
        self.stack.addWidget(page)

        # 动作
        page, v = _page("动作")
        sec = QLabel("行走")
        sec.setObjectName("sectionTitle")
        v.addWidget(sec)

        walk_box = QWidget()
        wh = QHBoxLayout(walk_box)
        wh.setContentsMargins(0, 0, 0, 0)
        wh.addStretch(1)
        self.walk = ToggleSwitch()
        self.walk.setChecked(bool(values.get("walk", True)))
        wh.addWidget(self.walk)
        v.addWidget(_row("随机行走", "隔一段时间自己在屏幕上走两步。", walk_box))

        self.walk_min = QSpinBox()
        self.walk_min.setRange(3, 120)
        self.walk_min.setSuffix(" 秒")
        self.walk_min.setValue(int(values.get("walk_min", 8)))
        v.addWidget(_row("最短间隔", "两次行走之间至少隔多久。", self.walk_min))

        self.walk_max = QSpinBox()
        self.walk_max.setRange(4, 300)
        self.walk_max.setSuffix(" 秒")
        self.walk_max.setValue(int(values.get("walk_max", 20)))
        v.addWidget(_row("最长间隔", "两次行走之间最多隔多久。", self.walk_max))

        self.walk_speed = QSpinBox()
        self.walk_speed.setRange(30, 600)
        self.walk_speed.setSuffix(" px/s")
        self.walk_speed.setValue(int(values.get("walk_speed", 130)))
        v.addWidget(_row("行走速度", "数值越大走得越快。", self.walk_speed))

        sec2 = QLabel("睡觉")
        sec2.setObjectName("sectionTitle")
        v.addWidget(sec2)

        sleep_box = QWidget()
        sh = QHBoxLayout(sleep_box)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.addStretch(1)
        self.sleep = ToggleSwitch()
        self.sleep.setChecked(bool(values.get("sleep", True)))
        sh.addWidget(self.sleep)
        v.addWidget(_row("自动睡觉", "长时间没互动就睡，点一下会醒。", sleep_box))

        self.sleep_after = QSpinBox()
        self.sleep_after.setRange(30, 3600)
        self.sleep_after.setSingleStep(30)
        self.sleep_after.setSuffix(" 秒")
        self.sleep_after.setValue(int(values.get("sleep_after", 180)))
        v.addWidget(_row("多久后睡觉", "多久没有互动后入睡。", self.sleep_after))

        sec3 = QLabel("抛掷")
        sec3.setObjectName("sectionTitle")
        v.addWidget(sec3)

        self.gravity = QSpinBox()
        self.gravity.setRange(0, 5000)
        self.gravity.setSingleStep(100)
        self.gravity.setSuffix(" px/s²")
        self.gravity.setValue(int(values.get("gravity", 1400)))
        v.addWidget(_row("抛掷重力", "甩出去后下坠强度；0 为直线飞。", self.gravity))

        self.decay = QDoubleSpinBox()
        self.decay.setRange(0.50, 1.00)
        self.decay.setSingleStep(0.01)
        self.decay.setDecimals(2)
        self.decay.setValue(float(values.get("decay", 0.90)))
        v.addWidget(_row("速度衰减", "水平方向每秒保留多少速度（0.9 ≈ 每秒减 10%），不影响下坠。", self.decay))

        self.speed = QSpinBox()
        self.speed.setRange(300, 6000)
        self.speed.setSingleStep(100)
        self.speed.setSuffix(" px/s")
        self.speed.setValue(int(values.get("speed", 2600)))
        v.addWidget(_row("抛掷力度", "甩得再快，速度也最多这么大。", self.speed))

        col_box = QWidget()
        ch = QHBoxLayout(col_box)
        ch.setContentsMargins(0, 0, 0, 0)
        ch.addStretch(1)
        self.collide = ToggleSwitch()
        self.collide.setChecked(bool(values.get("collide", True)))
        ch.addWidget(self.collide)
        v.addWidget(_row("多开碰撞", "多只桌宠之间会互相碰撞、推开。", col_box))

        self.collide_tol = QSpinBox()
        self.collide_tol.setRange(0, 40)
        self.collide_tol.setSuffix(" %")
        self.collide_tol.setValue(int(values.get("collide_tol", 12)))
        v.addWidget(_row("碰撞容差", "允许角色互相重叠的百分比，越小贴得越紧。", self.collide_tol))

        v.addStretch(1)
        self.stack.addWidget(page)

        # 关于
        page, v = _page("关于")
        about = QLabel(
            "MC 角色桌面宠物\n\n"
            "GIF 动作素材，透明置顶，可拖拽、抛掷、随机行走。\n"
            "角色与素材版权归原作者所有，仅供个人使用。"
        )
        about.setWordWrap(True)
        v.addWidget(about)
        v.addStretch(1)
        self.stack.addWidget(page)

        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, 0, 0, 0)
        grip_row.addStretch(1)
        grip_row.addWidget(QSizeGrip(self))
        outer.addLayout(grip_row)

        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(700)
        self._save_timer.timeout.connect(self._auto_save)
        for w in self.findChildren(QSpinBox) + self.findChildren(QDoubleSpinBox):
            w.valueChanged.connect(lambda *_: self._queue_save())
        for w in (self.walk, self.sleep, self.collide):
            w.toggled.connect(lambda *_: self._queue_save())
        self.char_combo.currentIndexChanged.connect(lambda *_: self._queue_save())
        self._ready = True

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and event.position().y() < self._title_h:
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag = None
        super().mouseReleaseEvent(event)

    def _collect(self) -> dict:
        return {
            "scale": round(self.scale.value(), 2),
            "char": self.char_combo.currentData() or "",
            "gravity": self.gravity.value(),
            "decay": round(self.decay.value(), 2),
            "speed": self.speed.value(),
            "idle_show": self.idle_show.value(),
            "walk": self.walk.isChecked(),
            "walk_min": self.walk_min.value(),
            "walk_max": self.walk_max.value(),
            "walk_speed": self.walk_speed.value(),
            "sleep": self.sleep.isChecked(),
            "sleep_after": self.sleep_after.value(),
            "collide": self.collide.isChecked(),
            "collide_tol": self.collide_tol.value(),
        }

    def _queue_save(self):
        if not self._ready:
            return
        self.save_hint.setText("保存中…")
        self._save_timer.start()

    def _auto_save(self):
        self._on_apply(self._collect())
        self.save_hint.setText("已自动保存")

    def _reset(self):
        d = DEFAULTS
        self.scale.setValue(d["scale"])
        self.gravity.setValue(d["gravity"])
        self.decay.setValue(d["decay"])
        self.speed.setValue(d["speed"])
        self.idle_show.setValue(d["idle_show"])
        self.walk.setChecked(d["walk"])
        self.walk_min.setValue(d["walk_min"])
        self.walk_max.setValue(d["walk_max"])
        self.walk_speed.setValue(d["walk_speed"])
        self.sleep.setChecked(d["sleep"])
        self.sleep_after.setValue(d["sleep_after"])
        self.collide.setChecked(d["collide"])
        self.collide_tol.setValue(d["collide_tol"])
