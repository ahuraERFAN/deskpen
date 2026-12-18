import os, time, threading, io

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from http.server import BaseHTTPRequestHandler, HTTPServer
import DeskPen as d
import direct

assert direct.endpoint("192.168.1.4") == ("192.168.1.4", 4747)


def jpg(n):
    return d.cv.imencode(".jpg", d.np.full((480, 640, 3), n, d.np.uint8))[1].tobytes()


data = [jpg(35), jpg(145), jpg(215)]
assert list(direct.frames(io.BytesIO(b"".join(data)), lambda: False))[-1][1] == data[-1]
stop = threading.Event()


class Server(BaseHTTPRequestHandler):
    def do_GET(self):
        assert self.path == "/video/640x480"
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=test")
        self.end_headers()
        for frame in data:
            self.wfile.write(
                b"--test\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            )
            time.sleep(0.03)
        stop.wait(2)


server = HTTPServer(("127.0.0.1", 0), Server)
threading.Thread(target=server.handle_request, daemon=True).start()
app = d.QApplication([])
cam = d.Camera(("wifi", server.server_address))
cam.start()
for _ in range(100):
    if cam.last and cam.last[1][0, 0, 0] == 215:
        break
    time.sleep(0.01)
cam.poll()
assert cam.last[1].shape == (360, 640, 3) and cam.last[1][0, 0, 0] == 215
cam.close()
stop.set()
ink = d.Ink()
ink.resize(500, 250)
ink.lines = [("#ff0000", 4, [(0.1, 0.1), (0.3, 0.3)])]
ink.grab()
ink.lines[-1][2].append((0.5, 0.5))
ink.grab()
assert ink.cache.toImage().pixelColor(200, 100).red() == 255
print("Wi-Fi simulation and ink cache passed")
