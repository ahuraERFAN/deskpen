import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import DeskPen as d

app = d.QApplication([])
app.setStyle("Fusion")
d.windows = lambda: []
d.sources = lambda: [("گوشی مستقیم • ساده", "simple", None)]
panel = d.Panel("en")
panel.present()
panel.demo()
for phase in [0.05, 0.25, 0.45, 0.6, 0.8, 0.95]:
    panel.cam.poll(phase)
    panel.tick()
    if panel.prev is None:
        panel.cam.poll(phase)
        panel.tick()
    assert d.np.linalg.norm(panel.tracker.pos - panel.cam.tip) < 4
panel.change_language()
panel = app.panel
assert panel.fa and panel.cam.kind == "demo"
assert panel.layoutDirection() == d.Qt.RightToLeft
panel.direction.setCurrentIndex(2)
assert not panel.points and panel.hue is None
panel.close()
print("UI switch and marker alignment OK")
