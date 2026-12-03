"""Живые обои: картинка / GIF / видео за иконками рабочего стола — для каждого монитора свои."""
import os
import time

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QGuiApplication, QImage, QImageReader, QMovie, QPainter
from PySide6.QtWidgets import QWidget

from core import win32
from core.i18n import T

VIDEO_EXT = {".mp4", ".webm", ".mkv", ".avi", ".mov", ".wmv", ".m4v"}
GIF_EXT = {".gif"}


def media_filter():
    return T("Обои", "Wallpapers") + " (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.mp4 *.webm *.mkv *.avi *.mov *.wmv *.m4v)"


def kind_of(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext in GIF_EXT:
        return "gif"
    return "image"


def first_frame(path):
    """Первый кадр картинки/GIF для превью (для видео — None)."""
    if not path or not os.path.isfile(path) or kind_of(path) == "video":
        return None
    img = QImageReader(path).read()
    return None if img.isNull() else img


def cover_source(img_w, img_h, tw, th):
    """Какую часть картинки взять, чтобы заполнить прямоугольник без искажений."""
    if img_w <= 0 or img_h <= 0 or tw <= 0 or th <= 0:
        return QRectF(0, 0, img_w, img_h)
    target_ratio = tw / th
    if img_w / img_h > target_ratio:
        w = img_h * target_ratio
        return QRectF((img_w - w) / 2, 0, w, img_h)
    h = img_w / target_ratio
    return QRectF(0, (img_h - h) / 2, img_w, h)


class MonitorWallpaper(QWidget):
    """Одно окно обоев на один монитор."""

    def __init__(self, path, monitor):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_NativeWindow)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.path = path
        self.monitor = monitor
        self.kind = kind_of(path)
        self.frame = None
        self.movie = None
        self.player = None
        self.sink = None
        self.host = None
        self._last_video = 0.0

        if self.kind == "gif":
            self.movie = QMovie(path)
            self.movie.setCacheMode(QMovie.CacheAll)
            self.movie.frameChanged.connect(self._on_movie)
        elif self.kind == "video":
            from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
            self.player = QMediaPlayer(self)
            self.sink = QVideoSink(self)
            self.player.setVideoSink(self.sink)          # без звука
            self.sink.videoFrameChanged.connect(self._on_video)
            self.player.setSource(QUrl.fromLocalFile(path))
            self.player.setLoops(-1)
        else:
            self.frame = QImage(path)

    def _rect(self):
        m = self.monitor
        return m["rx"], m["ry"], m["w"], m["h"]

    def start(self):
        self.show()
        self.host = win32.attach_to_desktop(int(self.winId()), self._rect())
        if self.movie:
            self.movie.start()
        if self.player:
            self.player.play()
        self.update()
        return self.host is not None

    def set_paused(self, paused):
        if self.movie:
            self.movie.setPaused(paused)
        if self.player:
            self.player.pause() if paused else self.player.play()

    def stop(self):
        if self.movie:
            self.movie.stop()
        if self.player:
            self.player.stop()
        self.hide()
        self.deleteLater()

    def _on_movie(self, _n):
        self.frame = self.movie.currentImage()
        self.update()

    def _on_video(self, vframe):
        now = time.monotonic()
        if now - self._last_video < 1 / 40:
            return
        self._last_video = now
        if vframe.isValid():
            self.frame = vframe.toImage()
            self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), Qt.black)
        img = self.frame
        if img is None or img.isNull():
            return
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect())
        p.drawImage(r, img, cover_source(img.width(), img.height(), r.width(), r.height()))


class WallpaperController(QObject):
    """Решает, что показывать на каждом мониторе, и следит за окнами обоев."""
    status = Signal(str)

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.windows = {}          # имя монитора -> MonitorWallpaper
        self.paused = set()
        self._watch = QTimer(self, interval=2000, timeout=self._tick)
        app = QGuiApplication.instance()
        app.screenAdded.connect(lambda *_: QTimer.singleShot(1200, self.reload))
        app.screenRemoved.connect(lambda *_: QTimer.singleShot(1200, self.reload))

    @property
    def running(self):
        return bool(self.windows)

    def plan(self):
        """{монитор: файл} — что показывать нашими окнами.
        Картинка для «всех мониторов» ставится обычными обоями Windows, без окна."""
        targets = self.cfg["wallpaper"]["targets"]
        all_path = targets.get("ALL", "")
        all_ok = bool(all_path) and os.path.isfile(all_path) and kind_of(all_path) != "image"
        out = {}
        for m in win32.monitors():
            p = targets.get(m["name"], "")
            if p and os.path.isfile(p):
                out[m["name"]] = (p, m)
            elif all_ok:
                out[m["name"]] = (all_path, m)
        return out

    def reload(self):
        self.stop(refresh=False)
        plan = self.plan()
        if not plan:
            win32.refresh_wallpaper()
            return
        ok_all = True
        for name, (path, mon) in plan.items():
            w = MonitorWallpaper(path, mon)
            ok_all &= w.start()
            self.windows[name] = w
        self._watch.start()
        self.status.emit(T("Обои применены", "Wallpaper applied") if ok_all else
                         T("Не удалось встроиться в рабочий стол", "Could not attach to the desktop"))

    def stop(self, refresh=True):
        self._watch.stop()
        for w in self.windows.values():
            w.stop()
        self.windows.clear()
        self.paused.clear()
        if refresh:
            win32.refresh_wallpaper()

    def _tick(self):
        if not self.windows:
            return
        if any(not win32.is_window(w.host) for w in self.windows.values()):
            # проводник перезапустился — пересоздаём окна
            for w in self.windows.values():
                w.deleteLater()
            self.windows.clear()
            QTimer.singleShot(1500, self.reload)
            return
        if self.cfg["wallpaper"].get("pause_fullscreen", True):
            fs = win32.fullscreen_monitor()
            for name, w in self.windows.items():
                should = (name == fs)
                if should != (name in self.paused):
                    w.set_paused(should)
                    (self.paused.add if should else self.paused.discard)(name)
