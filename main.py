# -*- coding: utf-8 -*-
"""MC 角色桌面宠物：GIF 动画版。"""

import json
import os
import random
import sys
import time
from collections import deque

from PySide6.QtCore import QPoint, QRect, QUrl, Qt, QTimer
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtGui import (
    QAction,
    QImage,
    QIcon,
    QImageReader,
    QMovie,
    QPixmap,
    QRegion,
    QTransform,
)
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
    QMenu,
    QSystemTrayIcon,
    QWidget,
)

BASE = os.path.dirname(os.path.abspath(__file__))
def _find_icon():
    for cand in (os.path.join(BASE, "icon.ico"),
                 os.path.join(getattr(sys, "_MEIPASS", ""), "icon.ico")):
        if cand and os.path.isfile(cand):
            return cand
    return os.path.join(BASE, "icon.ico")


ICON_PATH = _find_icon()
CHAR_ROOT = os.path.join(BASE, "assets", "character")
SETTINGS_PATH = os.path.join(BASE, "settings.json")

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

COLLIDE = True
COLLIDE_TOL = 12

LOOP_ACTIONS = {"idle"}
REACTIONS = [
    "happy", "nod", "wave", "laugh", "shock", "bow", "head_shake", "jump", "joy"
]


def load_settings() -> dict:
    data = dict(DEFAULTS)
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            got = json.load(f)
        if isinstance(got, dict):
            for k in DEFAULTS:
                if k in got:
                    data[k] = got[k]
    except Exception:
        pass
    return data


def save_settings(data: dict) -> None:
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def list_characters():
    if not os.path.isdir(CHAR_ROOT):
        return []
    return sorted(
        d for d in os.listdir(CHAR_ROOT) if os.path.isdir(os.path.join(CHAR_ROOT, d))
    )


def find_action(movies, *candidates):
    for n in candidates:
        if n in movies:
            return n
    for key in candidates:
        for n in movies:
            if key in n:
                return n
    return ""


def action_label(name: str) -> str:
    return {
        "idle": "待机",
        "walk": "走路",
        "diag_walk": "走路",
        "joy": "喜悦",
        "sleep": "睡觉",
        "wave": "挥手",
        "happy": "开心",
        "laugh": "大笑",
        "nod": "点头",
        "shock": "震惊",
        "bow": "鞠躬",
        "jump": "跳",
        "turn": "转身",
        "head_shake": "摇头",
    }.get(name, name)


_PETS = []
_ALL_PETS = []
_click_times = deque()
_friend_playing = False
_player = None
_audio_out = None
_friend_timer = None
_friend_frames = 1
_friend_delay = 40
_friend_frame = 0
MUSIC_PATH = os.path.join(BASE, "assets", "music", "friend_beer.mp3")
_HITBOX_CACHE = {}
_collision_timer = None


class Pet(QWidget):
    def __init__(self, tray=True, char=None, offset=0):
        super().__init__()
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.settings = load_settings()
        self.char = char or self.settings.get("char") or (list_characters() or [""])[0]
        self._offset = offset

        if os.path.isfile(ICON_PATH):
            self.setWindowIcon(QIcon(ICON_PATH))
            QApplication.setWindowIcon(QIcon(ICON_PATH))

        self.label = QLabel(self)
        self.label.setScaledContents(False)
        self.label.setAlignment(Qt.AlignCenter)

        self.movies = {}
        self.current_name = ""
        self._oneshot = False
        self._oneshot_running = False

        self._press_pos = QPoint()
        self._dragging = False
        self._samples = []
        self._throw_vx = 0.0
        self._throw_vy = 0.0
        self._throw_timer = QTimer(self)
        self._throw_timer.setInterval(16)
        self._throw_timer.timeout.connect(self._throw_tick)

        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(max(10, int(self.settings.get("idle_show", 45))) * 1000)
        self._idle_timer.timeout.connect(self._random_action)

        self.facing = 1
        self._walk_ms = 0
        self._walk_dir = 1
        self._walk_timer = QTimer(self)
        self._walk_timer.setInterval(30)
        self._walk_timer.timeout.connect(self._walk_tick)
        self._next_walk = QTimer(self)
        self._next_walk.setSingleShot(True)
        self._next_walk.timeout.connect(self._start_walk)

        self._sleep_timer = QTimer(self)
        self._sleep_timer.setSingleShot(True)
        self._sleep_timer.timeout.connect(self._fall_asleep)
        self._sleep_timer.start(max(30, int(self.settings.get("sleep_after", 180))) * 1000)

        self._load_movies()
        self._hit_box = self._compute_hit_box()
        self._apply_size(self._base_size())

        if tray:
            self._make_tray()
        self.play("idle")
        self._schedule_walk()
        self._place_bottom_right()
        if self._offset:
            self.move(self.x() - self._offset, self.y() - self._offset)

    # ---------- 素材 ----------
    def char_dir(self):
        return os.path.join(CHAR_ROOT, self.char)

    def _base_size(self):
        movie = self.movies.get("idle") or next(iter(self.movies.values()), None)
        if movie is None:
            return 512, 512
        return movie.currentPixmap().width() or 512, movie.currentPixmap().height() or 512

    def _load_movies(self):
        for m in self.movies.values():
            m.stop()
        self.movies = {}
        folder = self.char_dir()
        if not os.path.isdir(folder):
            return
        for fn in sorted(os.listdir(folder)):
            if not fn.lower().endswith(".gif"):
                continue
            name = os.path.splitext(fn)[0]
            movie = QMovie(os.path.join(folder, fn))
            if not movie.isValid():
                continue
            movie.setCacheMode(QMovie.CacheAll)
            movie.frameChanged.connect(lambda f, n=name: self._on_frame(n, f))
            self.movies[name] = movie

    def _compute_hit_box(self):
        key = (self.char, getattr(self, "_base_w", 512))
        cached = _HITBOX_CACHE.get(key)
        if cached is not None and cached.width() > 8:
            return QRect(cached)
        movie = self.movies.get("idle") or next(iter(self.movies.values()), None)
        base_w = max(1, getattr(self, "_base_w", 512))
        base_h = max(1, getattr(self, "_base_h", 512))
        rect = QRect(0, 0, base_w, base_h)
        if movie is not None:
            pm = movie.currentPixmap()
            if pm.isNull():
                movie.jumpToFrame(0)
                pm = movie.currentPixmap()
            if not pm.isNull():
                img = pm.toImage().convertToFormat(QImage.Format_ARGB32)
                w, h = img.width(), img.height()
                stride = img.bytesPerLine()
                data = bytes(img.constBits())
                left, top, right, bottom = w, h, -1, -1
                for y in range(h):
                    row = data[y * stride:(y + 1) * stride]
                    for x in range(0, w):
                        if row[x * 4 + 3] > 96:
                            if x < left:
                                left = x
                            if x > right:
                                right = x
                            if y < top:
                                top = y
                            if y > bottom:
                                bottom = y
                if right >= left and bottom >= top:
                    rect = QRect(left, top, right - left + 1, bottom - top + 1)
                    pad_x = max(1, rect.width() * 6 // 100)
                    pad_y = max(1, rect.height() * 6 // 100)
                    rect = rect.adjusted(pad_x, pad_y, -pad_x, -pad_y)
                    if rect.width() < 8 or rect.height() < 8:
                        rect = QRect(left, top, right - left + 1, bottom - top + 1)
        if rect.width() < base_w - 2 or rect.height() < base_h - 2:
            _HITBOX_CACHE[key] = QRect(rect)
        return rect

    def _hit_rect(self):
        box = getattr(self, "_hit_box", None)
        base = max(1, getattr(self, "_base_w", 512))
        full = box is not None and box.width() >= base - 2
        if box is None or box.width() < 8 or (full and (self.char, base) not in _HITBOX_CACHE):
            self._hit_box = self._compute_hit_box()
            box = self._hit_box
        if box is None or box.isEmpty():
            return self.geometry()
        sx = self.width() / max(1, self._base_w)
        sy = self.height() / max(1, self._base_h)
        return QRect(
            self.x() + int(box.x() * sx),
            self.y() + int(box.y() * sy),
            max(1, int(box.width() * sx)),
            max(1, int(box.height() * sy)),
        )

    def _clamp_pos(self, x, y):
        area = self.screen().availableGeometry()
        x = max(area.left(), min(int(x), area.right() - self.width()))
        y = max(area.top(), min(int(y), area.bottom() - self.height()))
        return x, y

    def _apply_size(self, size):
        w, h = size
        scale = float(self.settings.get("scale", 0.5))
        self._base_w, self._base_h = max(1, w), max(1, h)
        self.setFixedSize(max(1, int(w * scale)), max(1, int(h * scale)))
        self.label.setFixedSize(self.width(), self.height())

    # ---------- 播放 ----------
    def play(self, name: str, oneshot: bool = False):
        movie = self.movies.get(name)
        if movie is None:
            return
        if self._oneshot_running and oneshot:
            return
        if self.current_name:
            old = self.movies.get(self.current_name)
            if old is not None:
                old.stop()
        self.current_name = name
        self._oneshot = oneshot
        self._oneshot_running = oneshot
        movie.jumpToFrame(0)
        movie.start()
        self._render()
        self._idle_timer.start()
        if name not in ("sleep",):
            self._sleep_timer.start(
                max(30, int(self.settings.get("sleep_after", 180))) * 1000
            )

    def _render(self):
        if getattr(self, "_closed", False):
            return
        movie = self.movies.get(self.current_name)
        if movie is None:
            return
        pm = movie.currentPixmap()
        if pm.isNull():
            return
        if self.facing < 0:
            pm = pm.transformed(QTransform().scale(-1, 1))
        self.label.setPixmap(
            pm.scaled(
                self.label.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation
            )
        )

    def _on_frame(self, name, frame):
        if getattr(self, "_closed", False):
            return
        if name == self.current_name:
            self._render()
        if name != getattr(self, "current_name", "") or not getattr(self, "_oneshot", False):
            return
        movie = self.movies.get(name)
        if movie is None:
            return
        if movie.frameCount() > 0 and frame >= movie.frameCount() - 1:
            QTimer.singleShot(80, lambda: self._finish_oneshot(name))

    def _finish_oneshot(self, name):
        if not self._oneshot or self.current_name != name:
            return
        self._oneshot = False
        self._oneshot_running = False
        self.play("idle")
        self._schedule_walk()

    def _random_action(self):
        if _friend_playing:
            return
        if self.current_name != "idle" or self._dragging or self._oneshot:
            return
        skip = {self._sleep_name(), self._walk_name()}
        pool = [
            n
            for n in self.movies
            if n not in LOOP_ACTIONS and n not in skip
        ]
        if pool:
            self.play(random.choice(pool), oneshot=True)

    def _walk_name(self):
        return find_action(self.movies, "walk", "diag_walk")

    def _sleep_name(self):
        return find_action(self.movies, "sleep")

    # ---------- 随机行走 ----------
    def _schedule_walk(self):
        if not self.settings.get("walk", True):
            return
        lo = max(3, int(self.settings.get("walk_min", 8)))
        hi = max(lo + 1, int(self.settings.get("walk_max", 20)))
        self._next_walk.start(random.randint(lo, hi) * 1000)

    def _start_walk(self):
        if _friend_playing:
            return
        if not self.settings.get("walk", True):
            return
        if self.current_name != "idle" or self._dragging or self._oneshot:
            self._schedule_walk()
            return
        walk_name = self._walk_name()
        if not walk_name:
            self._schedule_walk()
            return
        self.facing = random.choice((-1, 1))
        self._walk_dir = self.facing
        self._walk_ms = random.randint(2000, 5000)
        self._walk_blocks = 0
        self._walk_x = float(self.x())
        self.play(walk_name)
        self._walk_timer.start()

    def _overlaps_other(self, x, y):
        box = getattr(self, "_hit_box", None)
        if box is None:
            return False
        sx = self.width() / max(1, getattr(self, "_base_w", 512))
        sy = self.height() / max(1, getattr(self, "_base_h", 512))
        rect = QRect(
            int(x + box.x() * sx),
            int(y + box.y() * sy),
            max(1, int(box.width() * sx)),
            max(1, int(box.height() * sy)),
        )
        for p in _ALL_PETS:
            if p is self or not p.isVisible():
                continue
            if rect.intersects(p._hit_rect()):
                return True
        return False

    def _walk_tick(self):
        if self.current_name != self._walk_name():
            self._walk_timer.stop()
            self._schedule_walk()
            return
        self._walk_ms -= 30
        if self._walk_ms <= 0:
            self._stop_walk()
            return
        area = self.screen().availableGeometry()
        speed = float(self.settings.get("walk_speed", 130))
        self._walk_x += speed * float(self.settings.get("scale", 0.5)) * self._walk_dir * 0.03
        nx = int(self._walk_x)
        left, right = area.left(), area.right() - self.width()
        if nx <= left or nx >= right:
            nx = max(left, min(nx, right))
            self._walk_dir *= -1
            self.facing = self._walk_dir
            self._render()
        if self._overlaps_other(nx, self.y()):
            self._walk_blocks = getattr(self, "_walk_blocks", 0) + 1
            if self._walk_blocks >= 2:
                self._stop_walk()
                return
            self._walk_dir *= -1
            self.facing = self._walk_dir
            self._render()
            return
        self._walk_blocks = 0
        self._walk_x = float(nx)
        self.move(nx, self.y())

    def _stop_walk(self):
        self._walk_timer.stop()
        if self.current_name == self._walk_name():
            self.play("idle")
        self._schedule_walk()

    # ---------- 睡觉 ----------
    def _fall_asleep(self):
        if _friend_playing:
            return
        if not self.settings.get("sleep", True):
            return
        sleep_name = self._sleep_name()
        if not sleep_name:
            return
        if self.current_name != "idle" or self._dragging or self._oneshot:
            return
        self.play(sleep_name)
        self._walk_timer.stop()
        self._next_walk.stop()

    # ---------- 窗口 ----------
    def _place_bottom_right(self):
        screen = self.screen().availableGeometry()
        self.move(
            screen.right() - self.width() - 20,
            screen.bottom() - self.height() - 20,
        )

    def _clamp(self, x, y):
        area = self.screen().availableGeometry()
        x = max(area.left(), min(int(x), area.right() - self.width()))
        y = max(area.top(), min(int(y), area.bottom() - self.height()))
        return x, y

    # ---------- 鼠标 ----------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            _register_click()
            if _friend_playing:
                event.accept()
                return
            self._walk_timer.stop()
            self._next_walk.stop()
            self._press_pos = event.globalPosition().toPoint()
            self._samples = [(time.perf_counter(), self._press_pos)]
            self._dragging = False
            self._throw_timer.stop()
            self._idle_timer.start()
            event.accept()

    def mouseMoveEvent(self, event):
        if not (event.buttons() & Qt.LeftButton):
            return
        pos = event.globalPosition().toPoint()
        if not self._dragging and (pos - self._press_pos).manhattanLength() > 6:
            self._dragging = True
            if not _friend_playing and self._walk_name():
                self.play(self._walk_name())
        if self._dragging:
            delta = pos - self._press_pos
            nx, ny = self._clamp(self.x() + delta.x(), self.y() + delta.y())
            self.move(nx, ny)
            self._press_pos = pos
            self._samples.append((time.perf_counter(), pos))
            if len(self._samples) > 6:
                self._samples.pop(0)
            event.accept()

    def mouseReleaseEvent(self, event):
        was_drag = self._dragging
        self._dragging = False
        if event.button() == Qt.LeftButton:
            if self.current_name == self._sleep_name():
                self.play("idle")
                self._schedule_walk()
                event.accept()
                return
            if was_drag:
                if not _friend_playing:
                    self.play("idle")
                self._start_throw()
            else:
                self._react()
        event.accept()

    def _react(self):
        if _friend_playing:
            return
        pool = [n for n in REACTIONS if n in self.movies]
        if pool:
            self.play(random.choice(pool), oneshot=True)

    # ---------- 缩放 ----------
    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if not delta:
            return
        geo = self.frameGeometry()
        cx, bottom = geo.center().x(), geo.bottom()
        scale = float(self.settings.get("scale", 0.5)) + (0.05 if delta > 0 else -0.05)
        scale = max(0.2, min(1.5, round(scale, 2)))
        self.settings["scale"] = scale
        save_settings(self.settings)
        w = max(1, int(self._base_w * scale))
        h = max(1, int(self._base_h * scale))
        self.setFixedSize(w, h)
        self.label.setFixedSize(w, h)
        self.move(cx - w // 2, bottom - h + 1)
        event.accept()

    # ---------- 抛掷 ----------
    def _start_throw(self):
        if len(self._samples) < 2:
            return
        t0, p0 = self._samples[0]
        t1, p1 = self._samples[-1]
        dt = max(0.001, t1 - t0)
        vx = (p1.x() - p0.x()) / dt
        vy = (p1.y() - p0.y()) / dt
        speed = (vx * vx + vy * vy) ** 0.5
        if speed < 350:
            return
        cap = float(self.settings.get("speed", 2600))
        if speed > cap:
            vx *= cap / speed
            vy *= cap / speed
        self._throw_vx, self._throw_vy = vx, vy
        self._throw_x = float(self.x())
        self._throw_y = float(self.y())
        self._throw_timer.start()

    def _throw_tick(self):
        if self._dragging:
            self._throw_timer.stop()
            return
        dt = 0.016
        area = self.screen().availableGeometry()
        minx, maxx = area.left(), area.right() - self.width()
        miny, maxy = area.top(), area.bottom() - self.height()

        self._throw_vy = min(4000.0, self._throw_vy + float(self.settings.get("gravity", 1400)) * dt)
        self._throw_x += self._throw_vx * dt
        self._throw_y += self._throw_vy * dt

        grounded = False
        if self._throw_x < minx:
            self._throw_x = float(minx)
            self._throw_vx = abs(self._throw_vx) * 0.5
        elif self._throw_x > maxx:
            self._throw_x = float(maxx)
            self._throw_vx = -abs(self._throw_vx) * 0.5
        if self._throw_y < miny:
            self._throw_y = float(miny)
            self._throw_vy = abs(self._throw_vy) * 0.5
        elif self._throw_y > maxy:
            self._throw_y = float(maxy)
            if self._throw_vy > 200:
                self._throw_vy = -self._throw_vy * 0.30
            else:
                self._throw_vy = 0.0
                grounded = True
            self._throw_vx *= 0.85

        self._throw_vx *= float(self.settings.get("decay", 0.90)) ** dt
        self.move(int(round(self._throw_x)), int(round(self._throw_y)))

        if (grounded or abs(self._throw_vy) < 5) and abs(self._throw_vx) < 25:
            self._throw_timer.stop()

    # ---------- 菜单 ----------
    def _idle_icon(self):
        movie = self.movies.get("idle")
        if movie is not None:
            pm = movie.currentPixmap()
            if not pm.isNull():
                return QIcon(pm)
        path = os.path.join(self.char_dir(), "idle.gif")
        if os.path.isfile(path):
            reader = QImageReader(path)
            img = reader.read()
            if not img.isNull():
                return QIcon(QPixmap.fromImage(img))
        return QIcon()

    def _make_tray(self):
        icon = QIcon(ICON_PATH) if os.path.isfile(ICON_PATH) else self._idle_icon()
        self.tray = QSystemTrayIcon(icon, self)
        menu = QMenu()
        act_show = QAction("显示 / 隐藏", self)
        act_show.triggered.connect(lambda: self.setVisible(not self.isVisible()))
        act_reset = QAction("回到右下角", self)
        act_reset.triggered.connect(self._place_bottom_right)
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(QApplication.quit)
        menu.addAction(act_show)
        menu.addAction(act_reset)
        act_new = QAction("新建一只桌宠", self)
        act_new.triggered.connect(self._spawn_pet)
        menu.addAction(act_new)
        act_close = QAction("关闭这一只", self)
        act_close.triggered.connect(self._close_this)
        menu.addAction(act_close)
        act_stop = QAction("停止彩蛋", self)
        act_stop.triggered.connect(end_friend_mode)
        menu.addAction(act_stop)
        act_settings = QAction("设置…", self)
        act_settings.triggered.connect(self._open_settings)
        menu.addAction(act_settings)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip(f"MC 桌宠 · {self.char}")
        self.tray.show()

    def contextMenuEvent(self, event):
        menu = QMenu(self)

        chars = list_characters()
        if len(chars) > 1:
            sub = menu.addMenu("更换角色")
            for c in chars:
                act = QAction(c + (" ✓" if c == self.char else ""), self)
                act.triggered.connect(lambda _=False, n=c: self.switch_char(n))
                sub.addAction(act)

        action_menu = menu.addMenu("动作")
        for name in sorted(self.movies):
            act = QAction(
                action_label(name) + (" ✓" if name == self.current_name else ""), self
            )
            act.triggered.connect(
                lambda _=False, n=name: self.play(n, oneshot=(n not in LOOP_ACTIONS))
            )
            action_menu.addAction(act)

        menu.addSeparator()
        act_new = QAction("新建一只桌宠", self)
        act_new.triggered.connect(self._spawn_pet)
        menu.addAction(act_new)
        act_close = QAction("关闭这一只", self)
        act_close.triggered.connect(self._close_this)
        menu.addAction(act_close)
        act_stop = QAction("停止彩蛋", self)
        act_stop.triggered.connect(end_friend_mode)
        menu.addAction(act_stop)
        act_settings = QAction("设置…", self)
        act_settings.triggered.connect(self._open_settings)
        menu.addAction(act_settings)
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(QApplication.quit)
        menu.addAction(act_quit)
        menu.exec(event.globalPos())

    def _close_this(self):
        self._closed = True
        for m in list(self.movies.values()):
            try:
                m.frameChanged.disconnect()
            except Exception:
                pass
            m.stop()
        self.movies.clear()
        if self in _ALL_PETS:
            _ALL_PETS.remove(self)
        if self in _PETS:
            _PETS.remove(self)
        if getattr(self, "tray", None):
            self.tray.hide()
            self.tray = None
            for p in _ALL_PETS:
                if getattr(p, "tray", None) is None and p.isVisible():
                    p._make_tray()
                    break
        if not _ALL_PETS:
            QApplication.quit()
            return
        self.close()
        self.deleteLater()

    def _spawn_pet(self):
        pet = Pet(tray=False, char=self.char, offset=24 * (len(_PETS) + 1))
        pet.show()
        _PETS.append(pet)
        _ALL_PETS.append(pet)

    def _open_settings(self):
        import settings_ui
        dlg = getattr(self, "_settings_dlg", None)
        if dlg is not None and dlg.isVisible():
            dlg.raise_()
            dlg.activateWindow()
            return
        self._settings_dlg = settings_ui.SettingsDialog(
            self, self.settings, self._apply_settings, list_characters()
        )
        self._settings_dlg.show()

    def _apply_settings(self, data: dict):
        import settings_ui
        global COLLIDE
        self.settings.update(data)
        save_settings(self.settings)
        if "collide" in data:
            COLLIDE = bool(data["collide"])
            for p in _ALL_PETS:
                p.settings["collide"] = COLLIDE
        if "collide_tol" in data:
            global COLLIDE_TOL
            COLLIDE_TOL = int(data["collide_tol"])
        scale = float(self.settings.get("scale", 0.5))
        w = max(1, int(self._base_w * scale))
        h = max(1, int(self._base_h * scale))
        self.setFixedSize(w, h)
        self.label.setFixedSize(w, h)
        self._idle_timer.setInterval(
            max(5, int(self.settings.get("idle_show", 45))) * 1000
        )
        if self.settings.get("walk", True):
            self._schedule_walk()
        else:
            self._next_walk.stop()
            self._walk_timer.stop()
            if self.current_name == self._walk_name():
                self.play("idle")
        if self.settings.get("sleep", True):
            self._sleep_timer.start(
                max(30, int(self.settings.get("sleep_after", 180))) * 1000
            )
        else:
            self._sleep_timer.stop()
            if self.current_name == self._sleep_name():
                self.play("idle")
        new_char = self.settings.get("char") or ""
        if new_char and new_char != self.char:
            self.switch_char(new_char)

    def switch_char(self, name: str):
        if name == self.char:
            return
        self.char = name
        self.settings["char"] = name
        save_settings(self.settings)
        self._load_movies()
        self._hit_box = self._compute_hit_box()
        self._apply_size(self._base_size())
        self.play("idle")
        self.tray.setToolTip(f"MC 桌宠 · {self.char}")


def _register_click():
    if _friend_playing:
        return
    now = time.perf_counter()
    _click_times.append(now)
    while _click_times and now - _click_times[0] > 5.0:
        _click_times.popleft()
    if len(_click_times) >= 10:
        _click_times.clear()
        start_friend_mode()


def start_friend_mode():
    global _friend_playing, _player, _audio_out
    if _friend_playing or not os.path.isfile(MUSIC_PATH):
        return False
    global _friend_timer, _friend_frames, _friend_delay, _friend_frame
    _friend_playing = True
    _friend_frame = 0
    delays = []
    counts = []
    for p in _ALL_PETS:
        p._walk_timer.stop()
        p._next_walk.stop()
        p._sleep_timer.stop()
        p.play("friend")
        movie = p.movies.get("friend")
        if movie is not None:
            movie.setPaused(True)
            delays.append(max(20, movie.nextFrameDelay() or 40))
            counts.append(max(1, movie.frameCount()))
    _friend_delay = delays[0] if delays else 40
    _friend_frames = min(counts) if counts else 1
    if _friend_timer is None:
        _friend_timer = QTimer()
        _friend_timer.timeout.connect(_friend_tick)
    _friend_timer.start(_friend_delay)
    _audio_out = QAudioOutput()
    _player = QMediaPlayer()
    _player.setAudioOutput(_audio_out)
    _player.setSource(QUrl.fromLocalFile(MUSIC_PATH))
    _player.mediaStatusChanged.connect(_on_media_status)
    _player.errorOccurred.connect(lambda *_: end_friend_mode())
    _player.play()
    QTimer.singleShot(200000, end_friend_mode)
    return True


def end_friend_mode():
    global _friend_playing, _friend_timer
    if not _friend_playing:
        return
    _friend_playing = False
    if _friend_timer is not None:
        _friend_timer.stop()
    if _player is not None:
        _player.stop()
    for p in _ALL_PETS:
        p.play("idle")
        p._schedule_walk()
        if p.settings.get("sleep", True):
            p._sleep_timer.start(
                max(30, int(p.settings.get("sleep_after", 180))) * 1000
            )


def _friend_tick():
    global _friend_frame
    _friend_frame = (_friend_frame + 1) % max(1, _friend_frames)
    for p in _ALL_PETS:
        movie = p.movies.get("friend")
        if movie is None:
            continue
        movie.jumpToFrame(_friend_frame)
        p._render()


def _on_media_status(status):
    if status in (QMediaPlayer.EndOfMedia, QMediaPlayer.InvalidMedia):
        end_friend_mode()


def resolve_collisions():
    if not COLLIDE:
        return
    pets = [p for p in _ALL_PETS if p.isVisible()]
    for i in range(len(pets)):
        for j in range(i + 1, len(pets)):
            a, b = pets[i], pets[j]
            ra, rb = a._hit_rect(), b._hit_rect()
            if not ra.intersects(rb):
                continue
            inter = ra.intersected(rb)
            if inter.width() <= 0 or inter.height() <= 0:
                continue
            if inter.width() < inter.height():
                tol = max(2, int(min(ra.width(), rb.width()) * COLLIDE_TOL / 100.0))
                want = (inter.width() - tol + 1) // 2
                if want <= 0:
                    continue
                sign = 1 if ra.center().x() <= rb.center().x() else -1
                if not a._dragging:
                    nx, ny = a._clamp_pos(a.x() - sign * want, a.y())
                    a.move(nx, ny)
                if not b._dragging:
                    nx, ny = b._clamp_pos(b.x() + sign * want, b.y())
                    b.move(nx, ny)
            else:
                tol = max(2, int(min(ra.height(), rb.height()) * COLLIDE_TOL / 100.0))
                want = (inter.height() - tol + 1) // 2
                if want <= 0:
                    continue
                sign = 1 if ra.center().y() <= rb.center().y() else -1
                if not a._dragging:
                    nx, ny = a._clamp_pos(a.x(), a.y() - sign * want)
                    a.move(nx, ny)
                if not b._dragging:
                    nx, ny = b._clamp_pos(b.x(), b.y() + sign * want)
                    b.move(nx, ny)
            a._throw_x = float(a.x())
            a._throw_y = float(a.y())
            b._throw_x = float(b.x())
            b._throw_y = float(b.y())


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    pet = Pet()
    pet.show()
    _ALL_PETS.append(pet)
    global _collision_timer
    _collision_timer = QTimer()
    _collision_timer.setInterval(30)
    _collision_timer.timeout.connect(resolve_collisions)
    _collision_timer.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
