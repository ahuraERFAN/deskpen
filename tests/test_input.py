import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import DeskPen as d
import av
from unittest.mock import patch
from PySide6.QtMultimedia import QVideoFrame

app = d.QApplication([])
cam = d.Camera(("camera", None))
cam.input = True
cam.sink = d.QVideoSink()
im = d.QImage(900, 400, d.QImage.Format_ARGB32)
im.fill(d.QColor("red"))
cam.sink.setVideoFrame(QVideoFrame(im))
cam.poll()
assert list(cam.last[1][10, 10]) == [0, 0, 255]
last = cam.last
cam.poll()
assert last is cam.last
a = d.Camera(("named", None))
with patch("av.open") as op:
    op.return_value.__enter__.return_value.decode.return_value = [
        av.VideoFrame.from_ndarray(last[1], format="bgr24")
    ]
    a.receive()
    assert list(a.last[1][10, 10]) == [0, 0, 255]
print("input tests passed")
