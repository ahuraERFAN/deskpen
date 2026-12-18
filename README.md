# DeskPen

**Draw over a Windows app with a phone camera and a colored pen.**<br>
[راهنمای فارسی](README.fa.md) · [Quick start](#quick-start) · [Camera setup](#camera-setup) · [Troubleshooting](#troubleshooting)

DeskPen follows a colored marker on paper and maps its position to a transparent drawing layer over one selected window. Sketch a formula during a lesson, circle a detail in a browser, or annotate a PDF while presenting.

**v0.6 preview** · Windows x64 · Python 3.11–3.13 · English and Persian

![DeskPen in English showing the four paper corners and a tracked blue marker](docs/deskpen-en.png)

*The running Qt interface in demo mode. The illustrated paper, sine curve and moving pen are synthetic inputs. The green ring is the tracker output.*

## Quick start

1. Install [64-bit Python for Windows](https://www.python.org/downloads/windows/). Python 3.12 is a good starting point.
2. Download the repository using **Code → Download ZIP** and extract it to a writable folder.
3. Run **Start-EN.cmd** or **Start-FA.cmd**. Both launch the same app. Use the language button to switch at runtime.
4. Click **Try demo** to check the tracker without a phone. To test drawing, open a spare window, refresh **Target window**, select it, click **Start drawing** and hold **Shift**. Press **F8** to return.

The launcher creates a local `.venv` and downloads dependencies from the [Runflare Iran mirror](https://runflare.com/mirrors/pypi-mirror/) on first use. It does not change global pip settings. To use PyPI instead, run this in PowerShell before the first installation.

```powershell
$env:DESKPEN_SOURCE = "pypi"
.\Start-EN.cmd
```

## Camera setup

| Source | How to connect |
| --- | --- |
| Android over USB | Follow the [DroidCam USB guide](https://droidcam.app/help/). Use a data cable, authorize USB debugging only on your own PC, and add the USB device in DroidCam Client. Once you see video, select **DroidCam Video • Direct** in DeskPen. No IP is needed. Disable debugging when finished. |
| Phone over Wi-Fi | Close the Windows client. Keep [DroidCam](https://droidcam.app/) open on the phone. On a trusted local network, choose **Phone • Simple**, enter the actual phone IP and port, then click **Connect**. Try **Phone • Parallel** to separate receiving and decoding. |
| Webcam | Click **Refresh** under Camera, choose the Windows camera by name, then **Connect**. |
| Client window | If a virtual camera fails, select **DroidCam Client window**. Keep the client visible and at the same size. Only calibrate the paper inside the video. |

Direct Wi-Fi reads an unencrypted MJPEG stream at `/video/640x480`. The default port is 4747. Use a private network. DeskPen processes frames locally and does not record them. External camera software has its own settings.

## Calibrate and draw

1. Fix the camera above a light sheet. Wrap a small, saturated band of tape near the pen tip. Keep similar colors outside the writing area.
2. Move the pen right and down. Correct **Orientation** before calibrating. Changing orientation resets calibration.
3. Click the paper corners clockwise from **top left**, then top right, bottom right and bottom left. Click the colored band. Check that the green ring follows it.
4. Choose a target, ink color and width. Move a browser tab into its own window to target it separately.
5. Click **Start drawing**. Hold **Shift** for each stroke and release it before moving to the next. Continuous mode draws whenever the marker is visible.

| Control | Action |
| --- | --- |
| Shift | Hold to draw in manual mode |
| F8 | Pause, hide ink and return to the panel |
| F9 | Undo the most recent stroke while the target is active |
| Reset | Recalibrate the paper and marker |
| Clear all | Erase all temporary strokes |

**Ink is temporary.** It stays relative to the window while the document scrolls. Switching targets clears it. Capture a screenshot before closing or changing targets. The overlay hides when focus changes and pauses when the title changes. DeskPen does not detect pressure or physical pen lift. Shortcut keys may also reach the active app.

## Troubleshooting

| Symptom | Try |
| --- | --- |
| Low FPS | Wait five seconds. Compare input, decoded and processed rates. Low input suggests checking the camera or transport first. Compare both phone modes and USB. FPS does not measure end-to-end latency. |
| Reversed motion | Select a mirror or rotation option, then calibrate again. |
| Ring jumps or disappears | Increase even lighting, remove matching objects and click the colored band again. Try Fast before Smooth or experimental Predictive tracking. |
| Ring moves but ink is missing | Focus the selected window and hold Shift. Refresh the list if the title changed. |
| No phone video | Check the IP, port and network. Close other clients using the stream. For USB, verify the live preview in DroidCam Client first. |

## Development

From the repository root after installation, run the isolated checks with PowerShell.

```powershell
.\.venv\Scripts\python.exe tests\run.py
```

The tests cover synthetic motion, orientation, marker recovery, Qt input, a local MJPEG server, stroke caching and language switching. Real camera latency, Windows focus handling and USB drivers need hardware checks. To regenerate screenshots, set `$env:PYTHONPATH = "."` and run `.\.venv\Scripts\python.exe tests\screenshots.py`.

Built with [OpenCV](https://opencv.org/), [Qt for Python](https://doc.qt.io/qtforpython-6/), [PyAV](https://pyav.org/) and Windows APIs. DroidCam is a separate application.
