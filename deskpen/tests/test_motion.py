import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import DeskPen as d
import cv2 as cv, numpy as np

m = d.transform([(0, 0), (639, 0), (639, 359), (0, 359)])


def scene(x, y):
    f = np.full((360, 640, 3), 220, np.uint8)
    cv.circle(f, (x, y), 7, (255, 0, 0), -1)
    return f


for mode, (x, y) in enumerate(
    [(100, 90), (539, 90), (100, 269), (539, 269), (478, 56), (160, 303)]
):
    p, q = d.locate(d.orient(scene(100, 90), mode), 120, m, None)
    assert np.linalg.norm(np.array(p) - (x, y)) < 3, (mode, p)
frames = [
    scene(250 + int(120 * np.sin(i * 0.12)), 160 + int(50 * np.cos(i * 0.12)))
    for i in range(80)
]
t = d.Tracker(frames[0], 120, m, (250, 210))
for f in frames:
    cv.circle(f, (500, 200), 25, (255, 0, 0), -1)
    p, q = t.find(f)
    assert p[0] < 400
assert t.find(np.zeros_like(f)) == (None, None)
assert t.find(frames[0])[0] is not None
print("orientation, tracking, recovery OK")
