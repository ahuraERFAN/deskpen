import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import DeskPen as d
import numpy as np
import cv2 as cv
from types import SimpleNamespace

corners = [(120, 35), (530, 45), (610, 328), (44, 321)]
m = d.transform(corners)
img = np.full((360, 640, 3), 245, np.uint8)
assert d.locate(img, 120, m, None) == (None, None)
for i in range(1, 20):
    q = np.float32([i / 20, 0.5])
    r = cv.perspectiveTransform(q.reshape(1, 1, 2), np.linalg.inv(m))[0, 0]
    f = img.copy()
    cv.circle(f, tuple(np.int32(r)), 7, (255, 0, 0), -1)
    cv.circle(f, (20, 20), 18, (255, 0, 0), -1)
    _, actual = d.locate(f, 120, m, None)
    assert np.linalg.norm(actual - q) < 0.01
d.windows = lambda: []
d.sources = lambda: []
app = d.QApplication([])
p = d.Panel()
p.show()
p.frame = f
for x, y in corners + [tuple(r)]:
    p.pick(SimpleNamespace(position=lambda: d.QPointF(float(x), float(y))))
assert p.hue == 120
p.cam = SimpleNamespace(last=(d.time.monotonic(), f), error=False, poll=lambda: None)
p.active = True
p.follow = lambda: True
d.api = SimpleNamespace(GetAsyncKeyState=lambda key: 32768 if key == 16 else 0)
p.tick()
assert len(p.ink.lines) == 1
p.cam.last = (d.time.monotonic(), img)
p.tick()
assert not p.drawing
p.cam.last = (d.time.monotonic(), f)
p.tick()
assert len(p.ink.lines) == 2
p.undo()
assert len(p.ink.lines) == 1
p.clear()
assert not p.ink.lines
print("OK")
