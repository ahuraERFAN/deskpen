import direct
import sys, threading, time
import cv2 as cv
import numpy as np
from PySide6.QtCore import Qt, QPointF, QTimer
from PySide6.QtGui import QImage, QPixmap, QPainter, QPen, QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QVBoxLayout,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QComboBox,
    QSpinBox,
    QCheckBox,
)

if sys.platform == "win32":
    import win32gui as win, win32api as api, win32process as proc
    import psutil


def transform(points):
    a = np.float32(points)
    if not cv.isContourConvex(a) or cv.contourArea(a, oriented=True) < 4000:
        raise ValueError
    return cv.getPerspectiveTransform(a, np.float32([[0, 0], [1, 0], [1, 1], [0, 1]]))


def orient(frame, mode):
    if mode == 0:
        return frame
    if mode <= 3:
        return cv.flip(frame, (1, 0, -1)[mode - 1])
    return cv.resize(
        cv.rotate(
            frame,
            cv.ROTATE_90_CLOCKWISE if mode == 4 else cv.ROTATE_90_COUNTERCLOCKWISE,
        ),
        (640, 360),
    )


def candidates(img, hue, matrix, x=0, y=0):
    hsv = cv.cvtColor(img, cv.COLOR_BGR2HSV)
    lo, hi = int(hue) - 10, int(hue) + 10
    mask = cv.inRange(hsv, (max(0, lo), 75, 42), (min(179, hi), 255, 255))
    if lo < 0:
        mask |= cv.inRange(hsv, (180 + lo, 75, 42), (179, 255, 255))
    if hi >= 180:
        mask |= cv.inRange(hsv, (0, 75, 42), (hi - 180, 255, 255))
    mask = cv.morphologyEx(mask, cv.MORPH_OPEN, None)
    for c in cv.findContours(mask, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)[0]:
        area = cv.contourArea(c)
        if not 9 <= area <= 5000:
            continue
        m = cv.moments(c)
        p = (m["m10"] / area + x, m["m01"] / area + y)
        q = cv.perspectiveTransform(np.float32([[p]]), matrix)[0, 0]
        if 0 <= q[0] <= 1 and 0 <= q[1] <= 1:
            yield p, q, area


def locate(frame, hue, matrix, prev):
    def score(t):
        return (
            t[2] ** 0.5 / (1 + 35 * np.linalg.norm(t[1] - prev))
            if prev is not None
            else t[2]
        )

    return max(candidates(frame, hue, matrix), key=score, default=(None, None, 0))[:2]


class Tracker:
    def __init__(self, frame, hue, matrix, anchor):
        self.hue = hue
        self.matrix = matrix
        self.pos = np.float32(anchor)
        self.vel = np.zeros(2)
        self.miss = 0
        self.area = None
        for p, q, a in candidates(frame, hue, matrix):
            if np.linalg.norm(self.pos - p) < max(12, a**0.5):
                self.area = a
                break

    def find(self, frame):
        center = self.pos + self.vel
        x, y = np.int32(center)
        r = 85 if not self.miss else 700
        left, top = max(0, x - r), max(0, y - r)
        tile = frame[top : y + r, left : x + r]
        best = None
        cost = float("inf")
        for p, q, a in candidates(tile, self.hue, self.matrix, left, top):
            ratio = (a / self.area) if self.area else 1
            if not 0.20 < ratio < 5:
                continue
            distance = np.linalg.norm(center - p)
            penalty = distance + 18 * abs(np.log(ratio))
            if penalty < cost:
                best = p, q, a
                cost = penalty
        if best is not None and not self.miss:
            bx, by = best[0]
            pad = max(16, best[2] ** 0.5)
            if abs(bx - x) > r - pad or abs(by - y) > r - pad:
                self.miss = 1
                return self.find(frame)
        if best is None:
            self.miss += 1
            self.vel *= 0
            return None, None
        p, q, a = best
        v = np.float32(p) - self.pos
        self.vel = v * 0.52 if not self.miss else np.zeros(2)
        self.pos = np.float32(p)
        self.area = 0.95 * self.area + 0.05 * a if self.area else a
        self.miss = 0
        return p, q


from PySide6.QtMultimedia import (
    QMediaDevices,
    QWindowCapture,
    QCamera,
    QMediaCaptureSession,
    QVideoSink,
)
from PySide6.QtCore import QObject, Slot, Signal, QRect


def sources():
    out = [
        ("گوشی مستقیم • ساده", "simple", None),
        ("گوشی مستقیم • موازی", "wifi", None),
        ("DroidCam Video  •  مستقیم", "named", None),
    ]
    for w in QWindowCapture.capturableWindows():
        if w.description().strip().lower().startswith("droidcam client"):
            out.append(("پنجرهٔ DroidCam Client", "window", w))
    for dev in QMediaDevices.videoInputs():
        out.append((dev.description() + "  •  Windows", "camera", dev))
    return out


def to_frame(image):
    image = image.scaled(
        640, 360, Qt.IgnoreAspectRatio, Qt.FastTransformation
    ).convertToFormat(QImage.Format_BGR888)
    return (
        np.frombuffer(image.constBits(), np.uint8)
        .reshape(360, image.bytesPerLine())[:, :1920]
        .reshape(360, 640, 3)
        .copy()
    )


class Camera(QObject):

    def __init__(self, source):
        super().__init__()
        self.kind, self.device = source
        self.last = None
        self.error = False
        self.closed = False
        self.input = None
        self.started = time.monotonic()
        self.received = 0
        self.converted = 0
        self.packet = None
        self.decoded = None
        self.wake = threading.Event()

    def network(self):
        try:
            for packet in direct.stream(self.device, lambda: self.closed):
                self.received += 1
                if self.kind == "simple":
                    self.unpack(packet)
                    continue
                self.packet = packet
                self.wake.set()
        except Exception as e:
            if not self.closed:
                self.fail(e)
        self.error = True

    def decode_latest(self):
        while not self.closed:
            self.wake.wait(0.25)
            if self.closed or self.error:
                return
            self.wake.clear()
            pkt = self.packet
            if pkt is None or pkt[0] == self.decoded:
                continue
            self.decoded = pkt[0]
            self.unpack(pkt)

    def unpack(self, pkt):
        try:
            im = cv.imdecode(np.frombuffer(pkt[1], np.uint8), cv.IMREAD_COLOR)
            if im is None:
                return
            result = cv.resize(im, (640, 360))
            self.converted += 1
            self.last = (pkt[0], result)
        except cv.error:
            return

    def start(self):
        if self.kind == "simple":
            threading.Thread(target=self.network, daemon=True).start()
            return
        if self.kind == "wifi":
            threading.Thread(target=self.decode_latest, daemon=True).start()
            threading.Thread(target=self.network, daemon=True).start()
            return
        if self.kind == "named":
            threading.Thread(target=self.receive, daemon=True).start()
            return
        self.session = QMediaCaptureSession(self)
        self.sink = QVideoSink(self)
        self.session.setVideoSink(self.sink)
        if self.kind == "window":
            self.input = QWindowCapture(self)
            self.input.setWindow(self.device)
            self.session.setWindowCapture(self.input)
        else:
            self.input = QCamera(self.device, self)
            self.session.setCamera(self.input)
        self.input.errorOccurred.connect(self.fail)
        self.input.start()

    def fail(self, *args):
        print("Input:", *args, flush=True)
        self.error = True

    def poll(self):
        if self.input is None or self.closed:
            return
        frame = self.sink.videoFrame()
        if frame.isValid() and frame != getattr(self, "seen", None):
            self.seen = frame
            self.received += 1
            image = frame.toImage()
            if not image.isNull():
                self.converted += 1
                self.last = (time.monotonic(), to_frame(image))

    def receive(self):
        try:
            import av

            with av.open(
                "video=DroidCam Video", format="dshow", options={"rtbufsize": "16M"}
            ) as stream:
                for frame in stream.decode(video=0):
                    if self.closed:
                        return
                    self.received += 1
                    f = frame.reformat(
                        width=640, height=360, format="bgr24"
                    ).to_ndarray()
                    self.converted += 1
                    self.last = (time.monotonic(), np.ascontiguousarray(f))
        except Exception as exc:
            if not self.closed:
                self.fail(exc)
        self.error = True

    def close(self):
        self.closed = True
        self.wake.set()
        if self.input:
            self.input.stop()
        self.deleteLater()


class Ink(QWidget):
    def __init__(self):
        super().__init__(
            None,
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.lines = []
        self.dot = None
        self.cache = None
        self.done = 0
        self.length = 0

    def paintEvent(self, event):
        if (
            self.cache is None
            or self.cache.size() != self.size()
            or self.done > len(self.lines)
        ):
            self.cache = QPixmap(self.size())
            self.cache.fill(Qt.transparent)
            self.done = self.length = 0

        def pos(q):
            return QPointF(q[0] * self.width(), q[1] * self.height())

        if self.lines and (
            self.done != len(self.lines) or self.length != len(self.lines[-1][2])
        ):
            layer = QPainter(self.cache)
            layer.setRenderHint(QPainter.Antialiasing)
            for i in range(max(0, self.done - 1), len(self.lines)):
                color, size, pts = self.lines[i]
                start = max(0, self.length - 1) if i == self.done - 1 else 0
                layer.setPen(
                    QPen(QColor(color), size, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
                )
                if len(pts) == 1:
                    layer.drawPoint(pos(pts[0]))
                else:
                    layer.drawPolyline([pos(q) for q in pts[start:]])
            layer.end()
            self.done = len(self.lines)
            self.length = len(self.lines[-1][2])
        p = QPainter(self)
        p.drawPixmap(0, 0, self.cache)
        p.setRenderHint(QPainter.Antialiasing)
        if self.dot is not None:
            p.setPen(QPen(QColor("#00bca4"), 2))
            p.drawEllipse(pos(self.dot), 7, 7)
        p.end()


def windows():
    if sys.platform != "win32":
        return []
    out = []

    def visit(h, _):
        try:
            title = win.GetWindowText(h)
            if not title or not win.IsWindowVisible(h):
                return
            pid = proc.GetWindowThreadProcessId(h)[1]
            if pid == api.GetCurrentProcessId():
                return
            name = psutil.Process(pid).name()
            if win.GetClientRect(h)[2] > 100:
                out.append(
                    (
                        name.lower() != "chrome.exe",
                        f"{name}  |  {h:X}  |  {title}",
                        (h, pid, title),
                    )
                )
        except Exception:
            pass

    win.EnumWindows(visit, None)
    return sorted(out)


from PySide6.QtWidgets import QFrame, QScrollArea
from PySide6.QtGui import QIcon


def logo():
    image = QPixmap(40, 40)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#007c70"))
    painter.drawRoundedRect(0, 0, 40, 40, 11, 11)
    painter.setPen(QPen(QColor("white"), 5, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(14, 24, 27, 11)
    painter.setPen(QPen(QColor("#99f6d6"), 4, Qt.SolidLine, Qt.RoundCap))
    painter.drawPoint(10, 29)
    painter.drawLine(18, 29, 30, 29)
    painter.end()
    return image


class Panel(QWidget):
    def __init__(self, lang="fa"):
        super().__init__()
        self.fa = lang == "fa"
        t = self.t
        self.setWindowTitle("DeskPen 0.6  /  " + t("Camera pen", "قلم دوربینی"))
        self.setLayoutDirection(Qt.RightToLeft if self.fa else Qt.LeftToRight)
        self.setStyleSheet("""
        QWidget{color:#193349;font:14px "Segoe UI","Vazirmatn","DejaVu Sans";background:#eef3f5}
        QFrame#card{background:white;border:1px solid #d6e1e6;border-radius:16px}
        QLabel,QCheckBox{background:transparent}
        QLabel#brand{font-size:27px;font-weight:800; color:#103343}
        QLabel#sub{color:#526c7c;font-size:13px}
        QLabel#section{font-size:17px;font-weight:700}
        QLabel#badge{background:#dbf4eb;color:#006552;padding:5px 11px;border-radius:10px;font-weight:600}
        QLabel#hint{color:#006d62;font-weight:600}
        QPushButton,QSpinBox,QLineEdit,QComboBox{background:#f6f9fa;border:1px solid #d3e0e5;border-radius:8px;padding:6px 9px;min-height:20px}
        QComboBox QAbstractItemView{background:white;selection-background-color:#00766b;selection-color:white}
        QPushButton{font-weight:600;background:#edf3f6}
        QPushButton:hover,QComboBox:hover{border-color:#148f82;background:#e1f4ef}
        QPushButton#primary{background:#007c70;color:white;border:none;font-weight:700}
        QPushButton#primary:hover{background:#006158}
        QPushButton#dark{background:#19364a;color:white;border:none}
        QPushButton#dark:hover{background:#28536c}
        QCheckBox::indicator{width:16px;height:16px;border:1px solid #8ca3b4;border-radius:5px;background:white}
        QCheckBox::indicator:checked{background:#007c70;border:2px solid #80d5c0}
        QComboBox::drop-down{border:0;width:24px}
        QComboBox::down-arrow{image:url(assets/arrow.svg);width:12px;height:8px}
        """)
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 12, 20, 12)
        box.setSpacing(12)

        def label(text, style="sub"):
            x = QLabel(text)
            x.setObjectName(style)
            return x

        def btn(text, fn, style=""):
            b = QPushButton(text)
            b.setObjectName(style)
            b.clicked.connect(fn)
            b.setCursor(Qt.PointingHandCursor)
            return b

        def row(parent, *items):
            r = QHBoxLayout()
            r.setSpacing(8)
            for x in items:
                if x is None:
                    r.addStretch()
                elif isinstance(x, tuple):
                    r.addWidget(*x)
                else:
                    r.addWidget(x)
            parent.addLayout(r)

        def combo(names=()):
            c = QComboBox()
            c.addItems(names)
            c.setMinimumContentsLength(5)
            c.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            return c

        def card():
            frame = QFrame()
            frame.setObjectName("card")
            col = QVBoxLayout(frame)
            col.setContentsMargins(16, 14, 16, 14)
            col.setSpacing(10)
            return frame, col

        mark = label("")
        mark.setPixmap(logo())
        self.setWindowIcon(QIcon(mark.pixmap()))
        row(
            box,
            mark,
            label("DeskPen", "brand"),
            label("v0.6"),
            None,
            btn(t("Try demo", "نسخهٔ نمایشی"), self.demo),
            btn(t("فارسی", "English"), self.change_language),
        )
        left, l = card()
        right, r = card()
        right.setFixedWidth(358)
        row(box, left, right)
        self.cam = None
        self.ink = Ink()
        self.target = None
        self.active = False
        self.last = 0
        self.frame = None
        self.index = combo()
        self.state = label(t("Choose a camera", "دوربین را انتخاب کن"), "badge")
        row(
            l,
            label(t("Camera preview", "پیش‌نمایش دوربین"), "section"),
            None,
            self.state,
        )
        self.preview = QLabel(
            t(
                "Connect a camera or try the demo",
                "دوربین را وصل کن یا نسخهٔ نمایشی را امتحان کن",
            )
        )
        self.preview.setFixedSize(640, 360)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet(
            "background:#152d3e;color:#dbeded;border-radius:10px"
        )
        self.preview.setCursor(Qt.CrossCursor)
        self.preview.mousePressEvent = self.pick
        l.addWidget(self.preview)
        self.hint = label("", "hint")
        row(l, self.hint, None, btn(t("Reset", "تنظیم دوباره"), self.reset))
        self.direction = combo(
            t(
                [
                    "Normal",
                    "Mirror horizontally",
                    "Flip vertically",
                    "Rotate 180°",
                    "90° right",
                    "90° left",
                ],
                [
                    "عادی",
                    "جابه‌جایی چپ و راست",
                    "جابه‌جایی بالا و پایین",
                    "چرخش ۱۸۰ درجه",
                    "۹۰ درجه راست",
                    "۹۰ درجه چپ",
                ],
            )
        )
        self.direction.currentIndexChanged.connect(self.reorient)
        self.response = combo(
            t(
                ["Fast", "Smooth", "Predictive (beta)"],
                ["سریع", "نرم", "پیش‌بینی آزمایشی"],
            )
        )
        row(
            l,
            label(t("Orientation", "جهت تصویر")),
            (self.direction, 1),
            label(t("Tracking", "حرکت قلم")),
            (self.response, 1),
        )
        self.rate = label("— FPS")
        self.sample = None
        self.count = 0
        l.addWidget(self.rate)
        row(
            r,
            label(t("01   Camera", "۱   دوربین"), "section"),
            None,
            btn(t("Refresh", "تازه‌سازی"), self.scan),
        )
        r.addWidget(self.index)
        self.address = QLineEdit()
        self.address.setPlaceholderText("192.168.1.10:4747")
        self.address.setLayoutDirection(Qt.LeftToRight)
        self.address.setToolTip(
            t("DroidCam phone IP and port", "آی‌پی و پورت گوشی در DroidCam")
        )
        row(r, (self.address, 1), btn(t("Connect", "اتصال"), self.connect_cam, "dark"))
        self.index.currentIndexChanged.connect(self.source_changed)
        self.scan()
        r.addSpacing(4)
        self.combo = combo()
        self.combo.setPlaceholderText(t("Select a window", "انتخاب پنجره"))
        self.combo.setLayoutDirection(Qt.LeftToRight)
        row(
            r,
            label(t("02   Target window", "۲   پنجرهٔ مقصد"), "section"),
            None,
            btn(t("Refresh", "تازه‌سازی"), self.refresh),
        )
        r.addWidget(self.combo)
        r.addSpacing(4)
        r.addWidget(label(t("03   Ink", "۳   قلم"), "section"))
        self.colors = combo()
        self.colors.setLayoutDirection(Qt.LeftToRight)
        for color, name in zip(
            ["#2563eb", "#ed2845", "#101623", "#00936a", "#ffffff"],
            t(
                ["Blue", "Red", "Black", "Green", "White"],
                ["آبی", "قرمز", "مشکی", "سبز", "سفید"],
            ),
        ):
            icon = QPixmap(16, 16)
            icon.fill(QColor(color))
            self.colors.addItem(QIcon(icon), name, color)
        self.sizebox = QSpinBox()
        self.sizebox.setRange(1, 18)
        self.sizebox.setValue(4)
        self.sizebox.setSuffix(t(" px", " پیکسل"))
        row(r, (self.colors, 1), label(t("Width", "ضخامت")), self.sizebox)
        self.auto = QCheckBox(
            t("Draw continuously without Shift", "رسم پیوسته بدون نگه داشتن Shift")
        )
        r.addWidget(self.auto)
        row(
            r,
            (btn(t("Undo", "برگشت"), self.undo), 1),
            (btn(t("Clear all", "پاک کردن همه"), self.clear), 1),
        )
        r.addStretch()
        self.go = btn(t("Start drawing", "شروع نوشتن"), self.start, "primary")
        self.go.setMinimumHeight(34)
        r.addWidget(self.go)
        row(
            box,
            label(
                t(
                    "Hold Shift to draw     /     F8  Pause     /     F9  Undo",
                    "نگه داشتن Shift برای رسم     /     F8 توقف     /     F9 برگشت",
                )
            ),
            None,
            label(
                t(
                    "Temporary ink on the active window",
                    "نوشته‌های موقت روی پنجرهٔ فعال",
                )
            ),
        )
        self.reset()
        self.refresh()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.start(8)
        self.f9 = False
        self.setFixedSize(self.sizeHint())
        self.wrapper = None

    def present(self):
        rect = self.screen().availableGeometry()
        if self.width() > rect.width() - 20 or self.height() > rect.height() - 60:
            self.wrapper = QScrollArea()
            self.wrapper.setWindowTitle(self.windowTitle())
            self.wrapper.setWindowIcon(self.windowIcon())
            self.wrapper.setWidget(self)
            self.wrapper.resize(
                min(self.width() + 24, rect.width() - 12),
                min(self.height() + 24, rect.height() - 48),
            )
            self.wrapper.show()
        else:
            self.show()

    def t(self, en, fa):
        return fa if self.fa else en

    def source_changed(self, i):
        self.address.setEnabled(i >= 0 and self.devices[i][1] in ("simple", "wifi"))

    def change_language(self):
        self.pause()
        other = Panel(self.t("fa", "en"))
        other.address.setText(self.address.text())
        other.index.setCurrentIndex(self.index.currentIndex())
        other.colors.setCurrentIndex(self.colors.currentIndex())
        other.sizebox.setValue(self.sizebox.value())
        other.direction.setCurrentIndex(self.direction.currentIndex())
        other.response.setCurrentIndex(self.response.currentIndex())
        other.auto.setChecked(self.auto.isChecked())
        other.ink.lines = self.ink.lines
        other.target = self.target
        other.combo.setCurrentText(self.combo.currentText())
        if self.cam:
            other.cam = self.cam
            self.cam = None
            other.points = self.points
            other.hue = self.hue
            other.matrix = self.matrix
            if self.hue is not None:
                other.tracker = self.tracker
                other.hint.setText(other.t("Marker selected", "نشانگر انتخاب شد"))
            elif other.points:
                other.reset()
        QApplication.instance().panel = other
        other.present()
        self.close()
        if self.wrapper:
            self.wrapper.close()
            self.wrapper.deleteLater()
        else:
            self.deleteLater()

    def demo(self):
        from demo import Demo, CORNERS

        if self.cam:
            self.cam.close()
        self.reset()
        self.direction.setCurrentIndex(0)
        self.cam = Demo()
        self.rate.setText(self.t("Simulated input", "ورودی آزمایشی"))
        self.cam.poll(0.68)
        self.sample = None
        self.count = 0
        self.points = list(CORNERS)
        self.matrix = transform(self.points)
        self.hue = 112
        self.tracker = Tracker(self.cam.last[1], 112, self.matrix, self.cam.tip)
        self.hint.setText(
            self.t(
                "Demo marker selected. Connect your camera when ready.",
                "قلم آزمایشی انتخاب شد. برای تمرین دوربین را وصل کن.",
            )
        )
        self.tick()

    def refresh(self):
        self.combo.clear()
        for _, s, data in windows():
            self.combo.addItem(s, data)
        if self.combo.count():
            self.combo.setCurrentIndex(0)

    def pause(self):
        self.active = False
        self.ink.hide()
        self.lost()
        if self.window().isMinimized():
            self.window().showNormal()

    def lost(self):
        self.prev = None
        self.drawing = False
        self.ink.dot = None

    def reorient(self, *args):
        self.reset()
        self.frame = None
        self.preview.setText(self.t("Waiting for camera", "در انتظار تصویر"))

    def reset(self):
        self.pause()
        self.points = []
        self.matrix = None
        self.hue = None
        self.hint.setText(
            self.t(
                "Click the top-left corner of the paper",
                "روی گوشهٔ بالا چپ کاغذ در تصویر کلیک کن",
            )
        )

    def scan(self):
        self.index.clear()
        self.devices = sources()
        for label, kind, _ in self.devices:
            names = {
                "simple": "Phone • Simple",
                "wifi": "Phone • Parallel",
                "named": "DroidCam Video • Direct",
                "window": "DroidCam Client window",
            }
            self.index.addItem(self.t(names.get(kind, label), label))
        self.source_changed(self.index.currentIndex())

    def connect_cam(self):
        if self.index.currentIndex() < 0:
            return
        kind, device = self.devices[self.index.currentIndex()][1:]
        if kind in ("wifi", "simple"):
            try:
                device = direct.endpoint(self.address.text())
            except ValueError:
                self.state.setText(
                    self.t("Enter the local phone IP", "آی‌پی محلی گوشی را وارد کن")
                )
                return
        if self.cam:
            self.cam.close()
        self.sample = None
        self.count = 0
        self.rate.setText("— FPS")
        self.reset()
        self.frame = None
        self.preview.setText(self.t("Waiting for camera", "در انتظار تصویر"))
        self.state.setText(self.t("Connecting…", "در حال اتصال…"))
        self.cam = Camera((kind, device))

        try:
            self.cam.start()
        except Exception as exc:
            self.cam.fail(exc)

    def pick(self, e):
        if self.frame is None or self.active:
            return
        x, y = int(e.position().x()), int(e.position().y())
        if len(self.points) < 4:
            self.points.append((x, y))
            if len(self.points) < 4:
                self.hint.setText(
                    self.t(
                        [
                            "",
                            "Click the top-right corner",
                            "Click the bottom-right corner",
                            "Click the bottom-left corner",
                        ][len(self.points)],
                        "حالا گوشهٔ "
                        + ["", "بالا راست", "پایین راست", "پایین چپ"][len(self.points)]
                        + " را انتخاب کن",
                    )
                )
            else:
                try:
                    self.matrix = transform(self.points)
                except ValueError:
                    self.reset()
                    self.hint.setText(
                        self.t(
                            "Invalid corners. Start at the top left.",
                            "ترتیب اشتباه یا محدوده کوچک است. از بالا چپ شروع کن",
                        )
                    )
                    return
                self.hint.setText(
                    self.t(
                        "Click the colored band near the pen tip",
                        "روی نوار رنگی نزدیک نوک خودکار کلیک کن",
                    )
                )
        else:
            patch = self.frame[max(0, y - 2) : y + 3, max(0, x - 2) : x + 3]
            hsv = cv.cvtColor(patch, cv.COLOR_BGR2HSV)
            valid = hsv[(hsv[:, :, 1] > 85) & (hsv[:, :, 2] > 50)]
            if len(valid) < 5:
                self.hint.setText(
                    self.t(
                        "Select a brighter part of the marker",
                        "رنگ کم‌جان است. روی بخش پررنگ نوار کلیک کن",
                    )
                )
                return
            self.hue = (
                round(
                    np.angle(np.mean(np.exp(1j * valid[:, 0] * np.pi / 90)))
                    * 90
                    / np.pi
                )
                % 180
            )
            self.tracker = Tracker(self.frame, self.hue, self.matrix, (x, y))
            self.lost()
            self.hint.setText(
                self.t(
                    "Check the ring, then choose a window",
                    "حرکت حلقه را امتحان کن، سپس پنجره را انتخاب کن",
                )
            )

    def clear(self):
        self.ink.lines.clear()
        self.drawing = False
        self.ink.cache = None
        self.ink.update()

    def undo(self):
        if self.ink.lines:
            self.ink.lines.pop()
        self.drawing = False
        self.ink.cache = None
        self.ink.update()

    def start(self):
        t = self.combo.currentData()
        if self.hue is None or not t:
            self.hint.setText(
                self.t(
                    "Calibrate and select a target",
                    "تنظیم دوربین و انتخاب پنجره لازم است",
                )
            )
            return
        if not self.cam.last or time.monotonic() - self.cam.last[0] > 0.5:
            self.state.setText(self.t("No live image", "تصویر زنده نیست"))
            return
        try:
            h, pid, title = t
            if (
                win.GetWindowText(h) != title
                or proc.GetWindowThreadProcessId(h)[1] != pid
            ):
                raise ValueError
            if win.IsIconic(h):
                win.ShowWindow(h, 9)
            win.SetForegroundWindow(h)
        except Exception:
            self.hint.setText(
                self.t("Open the target and refresh", "پنجره را باز و فهرست را تازه کن")
            )
            return
        if t != self.target:
            self.clear()
        self.target = t
        self.active = True
        self.lost()
        self.window().showMinimized()

    def follow(self):
        h, pid, title = self.target
        try:
            if (
                not win.IsWindow(h)
                or win.GetWindowText(h) != title
                or proc.GetWindowThreadProcessId(h)[1] != pid
            ):
                self.pause()
                self.hint.setText(
                    self.t(
                        "Title changed. Refresh the list",
                        "عنوان تغییر کرد. فهرست را تازه کن",
                    )
                )
                return False
            if win.GetForegroundWindow() != h or win.IsIconic(h):
                self.ink.hide()
                self.lost()
                return False
            x, y = win.ClientToScreen(h, (0, 0))
            _, _, w, b = win.GetClientRect(h)
            rect = (x, y, w, b)
            if not self.ink.isVisible() or rect != getattr(self, "rect_last", None):
                self.ink.show()
                win.SetWindowPos(int(self.ink.winId()), -1, x, y, w, b, 0x0010)
                self.rect_last = rect
            return True
        except Exception:
            self.pause()
            return False

    def measure(self, now):
        c = self.cam
        values = (getattr(c, "received", 0), getattr(c, "converted", 0), self.count)
        if self.sample is None:
            if values[0]:
                self.sample = (now, values)
                self.rate.setText(self.t("Measuring…", "در حال اندازه‌گیری…"))
            return
        start, base = self.sample
        if now - start < 2:
            return
        rx, dec, ui = [round((x - y) / (now - start)) for x, y in zip(values, base)]
        self.sample = (now, values)
        hint = ""
        if rx < 8:
            hint = self.t("Slow input", "ورودی کند است")
        elif dec < rx * 0.65:
            hint = self.t("Slow decoding", "تبدیل تصویر کند است")
        elif ui < dec * 0.65:
            hint = self.t("Slow tracking", "پردازش برنامه کند است")
        self.rate.setText(
            self.t(
                f"Input {rx}    /    Decoded {dec}    /    Processed {ui} FPS    {hint}",
                f"دریافت {rx}   |   تبدیل {dec}   |   پردازش {ui}   فریم در ثانیه     {hint}",
            )
        )

    @Slot()
    def tick(self):
        visible = False
        if self.active:
            if api.GetAsyncKeyState(0x77) & 0x8000:
                self.pause()
                return
            visible = self.follow()
            key = bool(api.GetAsyncKeyState(0x78) & 0x8000)
            if key and not self.f9 and visible:
                self.undo()
            self.f9 = key
        if not self.cam:
            return
        self.cam.poll()
        self.measure(time.monotonic())
        current = self.cam.last
        if (
            self.cam.error
            or (not current and time.monotonic() - self.cam.started > 8)
            or (current and time.monotonic() - current[0] > 1.2)
        ):
            if self.active:
                self.pause()
            if not current and not self.sample:
                self.rate.setText(
                    self.t("Waiting for frames", "هنوز تصویری دریافت نشده")
                )
            self.state.setText(
                self.t(
                    "Check IP, network and Windows client",
                    "آی‌پی، شبکه و بسته بودن کلاینت ویندوز را بررسی کن",
                )
                if self.cam.kind in ("wifi", "simple")
                else self.t(
                    "No video. Try another source",
                    "تصویر نرسید. منبع دیگری را امتحان کن",
                )
            )
            self.preview.setText(self.t("Waiting for camera", "در انتظار تصویر"))
            self.frame = None
            self.lost()
            return
        if current and time.monotonic() - current[0] > 0.25:
            if self.ink.dot is not None:
                self.lost()
                self.ink.update()
            return
        if not current or current[0] == self.last:
            return
        if current[0] - self.last > 0.16:
            self.lost()
        self.last, raw = current
        self.frame = orient(raw, self.direction.currentIndex())
        self.count += 1
        img = None
        if not self.window().isMinimized():
            img = self.frame.copy()
            if self.matrix is not None:
                cv.polylines(
                    img, [np.int32(self.points)], True, (134, 158, 1), 1, cv.LINE_AA
                )
            for i, pt in enumerate(self.points):
                cv.circle(img, pt, 11, (62, 55, 15), -1, cv.LINE_AA)
                cv.putText(
                    img,
                    str(i + 1),
                    (pt[0] - 5, pt[1] + 5),
                    0,
                    0.44,
                    (255, 255, 255),
                    1,
                    cv.LINE_AA,
                )

        self.state.setText(
            self.t("Demo • simulated", "نمایش آزمایشی")
            if getattr(self.cam, "kind", "") == "demo"
            else self.t("Live", "تصویر زنده")
        )
        if self.hue is not None:
            old = self.ink.dot
            p, q = self.tracker.find(self.frame)
            if p is None:
                self.lost()
                self.state.setText(self.t("Marker lost", "نشانگر دیده نمی‌شود"))
            else:
                if img is not None:
                    cv.circle(img, tuple(map(int, p)), 12, (30, 250, 120), 2)
                raw_q = q
                if self.prev is None or np.linalg.norm(q - self.prev) > 0.16:
                    self.drawing = False
                    self.velocity = np.zeros(2)
                else:
                    delta = q - self.prev
                    speed = np.linalg.norm(delta)
                    mode = self.response.currentIndex()
                    if mode == 1:
                        q = 0.62 * q + 0.38 * self.prev
                    elif (
                        mode == 2 and np.dot(delta, self.velocity) > 0 and speed > 0.004
                    ):
                        q = np.clip(q + delta * min(0.45, 0.012 / speed), 0, 1)
                    elif speed < 0.004:
                        q = 0.55 * q + 0.45 * self.prev
                    self.velocity = delta
                self.prev = q if self.response.currentIndex() != 2 else raw_q
                if visible:
                    self.ink.dot = q
                    if self.auto.isChecked() or api.GetAsyncKeyState(16) & 0x8000:
                        if not self.drawing:
                            self.ink.lines.append(
                                (self.colors.currentData(), self.sizebox.value(), [q])
                            )
                        elif np.linalg.norm(q - self.ink.lines[-1][2][-1]) > 0.001:
                            self.ink.lines[-1][2].append(q)
                        self.drawing = True
                    else:
                        self.drawing = False
            if visible:
                region = QRect()
                for pt in (old, self.ink.dot):
                    if pt is not None:
                        region = region.united(
                            QRect(
                                int(pt[0] * self.ink.width()) - 15,
                                int(pt[1] * self.ink.height()) - 15,
                                31,
                                31,
                            )
                        )
                if not region.isEmpty():
                    self.ink.update(region)
        if img is not None:
            self.preview.setPixmap(
                QPixmap.fromImage(
                    QImage(img.data, 640, 360, img.strides[0], QImage.Format_BGR888)
                )
            )

    def closeEvent(self, event):
        self.timer.stop()
        if self.cam:
            self.cam.close()
        self.ink.close()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    panel = Panel("fa" if "--fa" in sys.argv else "en")
    app.panel = panel
    panel.present()
    if "--demo" in sys.argv:
        panel.demo()
    sys.exit(app.exec())
