import os
import random
import subprocess
import sys
import time

try:
    import winsound
except ImportError:
    winsound = None

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# --- Configuration ---
VIDEO_PATH = "eyes.mp4" if os.path.exists("eyes.mp4") else "video_1.mp4"
WINDOW_NAME = "ASCII Eyes"
TEMP_AUDIO = "temp_live_audio.wav"

COLS = 115              # Width in characters (115 * 8 = 920 px)
CELL_W = 8
CELL_H = 12
FONT_SIZE = 12
INTRO_DURATION = 2.5    # Seconds for scatter-to-eyes animation
AUTO_CROP_BARS = True   # Removes top/bottom black bars to sharpen details
PLAY_AUDIO = True       # Plays audio natively on Windows via winsound

BG_COLOR = (5, 5, 5)        # Near-black background (BGR)
FG_COLOR = (240, 240, 240)  # Off-white ASCII characters (RGB)
ASCII_CHARS = " .:-=+*#%@"

# Floating window position (shifted right so VS Code stays visible on the left)
WIN_POS_X = 320
WIN_POS_Y = 90


def load_mono_font(size):
    candidates = [
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\courbd.ttf",
        r"C:\Windows\Fonts\cour.ttf",
        "/System/Library/Fonts/Menlo.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_glyph_bank(font):
    """Pre-renders each ASCII character as a BGR pixel tile."""
    bank = []
    bg_rgb = (BG_COLOR[2], BG_COLOR[1], BG_COLOR[0])
    for ch in ASCII_CHARS:
        tile = Image.new("RGB", (CELL_W, CELL_H), bg_rgb)
        ImageDraw.Draw(tile).text((0, 0), ch, font=font, fill=FG_COLOR)
        arr_bgr = cv2.cvtColor(np.array(tile, dtype=np.uint8), cv2.COLOR_RGB2BGR)
        bank.append(arr_bgr)
    return np.stack(bank, axis=0)


def detect_vertical_crop(path):
    """Detects top and bottom black bars and returns active row bounds."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print(f"Error: Could not open video '{path}'. Put your video in this folder as 'eyes.mp4'.")
        sys.exit(1)

    row_max = None
    idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if idx % 15 == 0:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            row_mean = gray.mean(axis=1)
            row_max = row_mean if row_max is None else np.maximum(row_max, row_mean)
        idx += 1
    cap.release()

    if row_max is None:
        print("Error: No frames found in video.")
        sys.exit(1)

    active = np.where(row_max > 15)[0]
    if len(active) < 50:
        return 0, len(row_max)
    return int(active[0]), int(active[-1]) + 1


def load_video_frames(path, cols, crop_bounds):
    """Loads video frames and maps grayscale intensity to ASCII indices."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        print(f"Error: Could not open video '{path}'. Put your video in this folder as 'eyes.mp4'.")
        sys.exit(1)

    src_fps = cap.get(cv2.CAP_PROP_FPS)
    if not src_fps or src_fps <= 0:
        src_fps = 30.0

    y1, y2 = crop_bounds
    raw_frames = []
    rows = None

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if AUTO_CROP_BARS:
            gray = gray[y1:y2, :]

        if rows is None:
            h, w = gray.shape
            aspect_ratio = h / w
            rows = max(1, int(aspect_ratio * cols * (CELL_W / CELL_H)))

        small = cv2.resize(gray, (cols, rows), interpolation=cv2.INTER_AREA)
        raw_frames.append(small.astype(np.float32))

    cap.release()

    if not raw_frames:
        print("Error: No valid frames found in video.")
        sys.exit(1)

    # Fixed global contrast across the whole video to avoid flickering
    stack = np.stack(raw_frames, axis=0)
    lo, hi = np.percentile(stack, 5), np.percentile(stack, 95)
    if hi - lo < 1e-5:
        hi = lo + 1.0

    num_chars = len(ASCII_CHARS) - 1
    ascii_frames = []
    for frame in raw_frames:
        normalized = np.clip((frame - lo) / (hi - lo), 0.0, 1.0)
        ascii_frames.append((normalized * num_chars).astype(np.int32))

    return ascii_frames, rows, src_fps


def extract_audio_wav(video_path, wav_path):
    """Extracts a temporary mono WAV file for playback with winsound."""
    try:
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg, "-y", "-loglevel", "error",
            "-i", video_path,
            "-vn", "-ac", "1", "-ar", "44100",
            "-c:a", "pcm_s16le",
            wav_path,
        ]
        subprocess.run(cmd, check=True)
        return os.path.exists(wav_path)
    except Exception:
        return False


def main():
    print("Loading and processing video frames...")
    crop_bounds = detect_vertical_crop(VIDEO_PATH) if AUTO_CROP_BARS else (0, 0)
    ascii_frames, rows, src_fps = load_video_frames(VIDEO_PATH, COLS, crop_bounds)
    total_frames = len(ascii_frames)

    win_w = COLS * CELL_W
    win_h = rows * CELL_H

    # Cap window height so it fits comfortably on laptop displays
    disp_w, disp_h = win_w, win_h
    if disp_h > 620:
        scale = 620 / disp_h
        disp_w = int(win_w * scale)
        disp_h = 620

    font = load_mono_font(FONT_SIZE)
    glyph_bank = build_glyph_bank(font)

    # Prepare random starting positions for the scatter-to-eyes intro
    first_frame = ascii_frames[0]
    particles = []
    for r in range(rows):
        for c in range(COLS):
            c_idx = int(first_frame[r, c])
            if c_idx == 0:
                continue
            tx = c * CELL_W
            ty = r * CELL_H
            sx = random.randint(-50, win_w + 50)
            sy = random.randint(-50, win_h + 50)
            particles.append((sx, sy, tx, ty, c_idx))

    audio_ready = PLAY_AUDIO and (winsound is not None) and extract_audio_wav(VIDEO_PATH, TEMP_AUDIO)

    print("Running live window... (Press ESC or Q to quit)")
    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WINDOW_NAME, disp_w, disp_h)
    cv2.moveWindow(WINDOW_NAME, WIN_POS_X, WIN_POS_Y)
    try:
        cv2.setWindowProperty(WINDOW_NAME, cv2.WND_PROP_TOPMOST, 1)
    except cv2.error:
        pass

    if audio_ready:
        winsound.PlaySound(
            TEMP_AUDIO,
            winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP,
        )

    try:
        start_time = time.perf_counter()
        while True:
            t_frame_start = time.perf_counter()
            elapsed = t_frame_start - start_time

            if elapsed < INTRO_DURATION:
                canvas = np.empty((win_h, win_w, 3), dtype=np.uint8)
                canvas[:] = BG_COLOR
                t = min(elapsed / INTRO_DURATION, 1.0)
                ease = 1.0 - (1.0 - t) ** 3

                for sx, sy, tx, ty, c_idx in particles:
                    x = int(sx + (tx - sx) * ease)
                    y = int(sy + (ty - sy) * ease)
                    x1 = max(0, x)
                    y1 = max(0, y)
                    x2 = min(win_w, x + CELL_W)
                    y2 = min(win_h, y + CELL_H)
                    if x1 < x2 and y1 < y2:
                        gx1 = x1 - x
                        gy1 = y1 - y
                        gx2 = gx1 + (x2 - x1)
                        gy2 = gy1 + (y2 - y1)
                        patch = glyph_bank[c_idx, gy1:gy2, gx1:gx2]
                        dest = canvas[y1:y2, x1:x2]
                        np.maximum(dest, patch, out=dest)
            else:
                frame_idx = int((elapsed - INTRO_DURATION) * src_fps) % total_frames
                grid = ascii_frames[frame_idx]
                canvas = glyph_bank[grid].transpose(0, 2, 1, 3, 4).reshape(win_h, win_w, 3)

            cv2.imshow(WINDOW_NAME, canvas)

            render_ms = (time.perf_counter() - t_frame_start) * 1000.0
            wait_ms = max(1, int((1000.0 / src_fps) - render_ms))
            key = cv2.waitKey(wait_ms) & 0xFF
            if key in (27, ord("q")):
                break

            try:
                if cv2.getWindowProperty(WINDOW_NAME, cv2.WND_PROP_VISIBLE) < 1:
                    break
            except cv2.error:
                break
    finally:
        if audio_ready and winsound is not None:
            winsound.PlaySound(None, 0)
        if os.path.exists(TEMP_AUDIO):
            try:
                os.remove(TEMP_AUDIO)
            except OSError:
                pass
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
