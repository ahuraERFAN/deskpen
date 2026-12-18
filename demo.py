"""Local camera substitute for testing tracking without a phone."""

import time
import cv2 as cv
import numpy as np

CORNERS = [(66, 36), (551, 33), (581, 319), (54, 330)]


def sheet():
    img = np.full((360, 640, 3), (65, 55, 42), np.uint8)
    for y in range(0, 360, 16):
        for x in range(0, 640, 16):
            img[y, x] = (94, 83, 65)
    paper = np.int32(CORNERS)
    cv.fillConvexPoly(img, paper + (5, 7), (45, 35, 24), cv.LINE_AA)
    cv.fillConvexPoly(img, paper, (242, 249, 251), cv.LINE_AA)
    for y in range(55, 315, 13):
        for x in range(77, 548, 13):
            cv.circle(img, (x, y), 1, (219, 222, 216), -1)
    for y in range(58, 318, 22):
        cv.circle(img, (73, y), 4, (94, 87, 71), -1, cv.LINE_AA)
        cv.line(img, (45, y), (73, y), (155, 164, 171), 3, cv.LINE_AA)
    cv.putText(
        img,
        "y = sin(x)",
        (106, 94),
        cv.FONT_HERSHEY_SCRIPT_SIMPLEX,
        1,
        (103, 71, 36),
        2,
        cv.LINE_AA,
    )
    for a, b in [((104, 198), (520, 198)), ((154, 276), (154, 112))]:
        cv.arrowedLine(img, a, b, (140, 124, 108), 1, cv.LINE_AA, tipLength=0.035)
    return img


class Demo:
    kind = "demo"
    error = False
    last = None
    received = converted = 0

    def __init__(self):
        self.started = time.monotonic()
        self.page = sheet()

    def poll(self, phase=None):
        now = time.monotonic()
        if phase is None and self.last and now - self.last[0] < 0.03:
            return
        u = (
            phase
            if phase is not None
            else 0.5 + 0.43 * np.sin((now - self.started) * 1.15)
        )
        img = self.page.copy()
        x = int(154 + 345 * u)
        xs = np.arange(154, x + 1)
        pts = np.column_stack((xs, 198 - 58 * np.sin((xs - 154) * np.pi / 130))).astype(
            "int32"
        )
        cv.polylines(img, [pts], False, (153, 135, 20), 3, cv.LINE_AA)
        y = int(pts[-1, 1])
        for a, b, w, c in [
            (12, 230, 20, (200, 207, 207)),
            (10, 225, 16, (69, 64, 61)),
            (22, 218, 4, (153, 150, 146)),
            (10, 24, 16, (250, 75, 15)),
            (0, 6, 4, (60, 55, 51)),
        ]:
            cv.line(img, (x + a, y - a // 2), (x + b, y - b // 2), c, w, cv.LINE_AA)
        self.received += 1
        self.converted += 1
        self.last = (now, img)
        self.tip = (x + 17, y - 8)

    def close(self):
        pass
