# ASCII Eyes Animation (Python)

Convert any video into a scatter-to-eyes ASCII art animation (` .:-=+*#%@`) — no `pygame` required. Works smoothly on Python 3.12–3.14.

Includes two modes:
- **`live_ascii_window.py`** — Opens an always-on-top floating ASCII popup window over VS Code (great for recording coding Reels) with scatter intro + live audio playback on Windows (`winsound`).
- **`make_ascii_video.py`** — Renders a 1080×1920 vertical H.264 MP4 (`ascii_eyes_final.mp4`) directly with original audio merged via `imageio-ffmpeg`.

## Requirements

```bash
pip install -r requirements.txt
```

Or install manually:

```bash
pip install opencv-python numpy pillow imageio-ffmpeg
```

> **Windows tip:** If `python` opens the Microsoft Store shortcut, replace `python` / `pip` with `py` / `py -m pip`.

## Setup

1. Put your own input video in the same folder as the scripts and name it **`eyes.mp4`** (or `video_1.mp4`, or change `VIDEO_PATH` near the top of either script).
2. Run either script from that folder.

## Usage

### 1. Live Floating Window (over VS Code)
```bash
py live_ascii_window.py
```
- Press **`ESC`** or **`Q`** to close.
- Set `PLAY_AUDIO = False` if you want to mute laptop audio.
- Adjust `WIN_POS_X`, `WIN_POS_Y`, or `COLS` to position the window next to your code.
- *(Note: Live audio uses `winsound` on Windows; on macOS/Linux the visual animation runs silently.)*

### 2. Export Full HD 9:16 MP4 with Audio
```bash
py make_ascii_video.py
```
- Outputs **`ascii_eyes_final.mp4`** in the same folder.

## Customization

- **Characters:** Edit `ASCII_CHARS = " .:-=+*#%@"`
- **Detail/Width:** Change `COLS` (higher = sharper detail, slower rendering)
- **Intro animation length:** Change `INTRO_DURATION` (in seconds)
- **Black bar auto-crop:** Toggle `AUTO_CROP_BARS`

Made by **Adarsh Raj** (`@houseofadarsh_`)
