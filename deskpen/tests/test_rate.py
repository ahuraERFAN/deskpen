import os, time, threading

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import DeskPen as d

data = d.cv.imencode(".jpg", d.np.full((480, 640, 3), 190, d.np.uint8))[1].tobytes()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        time.sleep(1.3)
        t = time.monotonic()
        for i in range(78):
            try:
                self.wfile.write(
                    b"--test\r\nContent-Type: image/jpeg\r\n\r\n" + data + b"\r\n"
                )
            except OSError:
                break
            time.sleep(max(0, t + (i + 1) / 30 - time.monotonic()))


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
app = d.QApplication([])
d.windows = lambda: []
d.sources = lambda: []
panels = []
for mode in ["wifi", "simple"]:
    p = d.Panel()
    p.show()
    p.cam = d.Camera((mode, server.server_address))
    p.cam.start()
    panels.append(p)
d.QTimer.singleShot(3650, app.quit)
app.exec()
for p in panels:
    print(p.cam.kind, p.rate.text())
    assert p.count > 49 and "دریافت" in p.rate.text()
    p.sample = (0, (0, 0, 0))
    p.cam.received = p.cam.converted = p.count = 2
    p.measure(2)
    assert "دریافت 1 " in p.rate.text()
server.shutdown()
