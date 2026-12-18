"""Render the live Qt panel with synthetic input and no user window titles."""

import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import DeskPen as d
from PySide6.QtGui import QFontDatabase

app = d.QApplication([])
app.setStyle("Fusion")
if os.getenv("DESKPEN_FONT"):
    QFontDatabase.addApplicationFont(os.environ["DESKPEN_FONT"])
d.windows = lambda: []
d.sources = lambda: [("گوشی مستقیم • ساده", "simple", None)]
for lang in ["en", "fa"]:
    panel = d.Panel(lang)
    panel.show()
    panel.timer.stop()
    panel.demo()
    panel.rate.setText(
        panel.t(
            "Sample input   /   Camera disconnected",
            "ورودی آزمایشی   /   دوربین متصل نیست",
        )
    )
    panel.combo.setPlaceholderText(panel.t("Select a window", "انتخاب پنجره"))
    app.processEvents()
    print(panel.size(), panel.state.text())
    assert panel.prev is not None
    assert panel.grab().save(f"docs/deskpen-{lang}.png")
    panel.close()
