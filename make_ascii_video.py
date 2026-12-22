import os
import random
import subprocess
import sys

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# --- Configuration ---
VIDEO_PATH = "eyes.mp4" if os.path.exists("eyes.mp4") else "video_1.mp4"
TEMP_VIDEO = "temp_ascii_silent.mp4"   # Temporary file (auto-removed)
OUTPUT_PATH = "ascii_eyes_final.mp4"   # Final H.264 MP4 output with audio

COLS = 135              # 135 * 8 = 1080 px (Full HD width)
CELL_W = 8
CELL_H = 12
FONT_SIZE = 12
OUT_W = 1080
OUT_H = 1920            # 9:16 vertical format for Reels/Shorts
INTRO_DURATION = 2.5    # Seconds for scatter-to-eyes intro
AUTO_CROP_BARS = True   # Removes top/bottom black bars to sharpen details

# Dark-to-bright ASCII characters
ASCII_CHARS = " .:-=+*#%@"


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


def build_char_assets(font):
    """Creates RGB tiles (main loop) and RGBA sprites (intro scatter) per character."""
    rgb_tiles = []
    rgba_sprites = []
    for ch in ASCII_CHARS:
        tile = Image.new("RGB", (CELL_W, CELL_H), (5, 5, 5))
        ImageDraw.Draw(tile).text((0, 0), ch, font=font, fill=(240, 240, 240))
        rgb_tiles.append(tile)

        sprite = Image.new("RGBA", (CELL_W, CELL_H), (0, 0, 0, 0))
        ImageDraw.Draw(sprite).text((0, 0), ch, font=font, fill=(240, 240, 240, 255))
        rgba_sprites.append(sprite)
    return rgb_tiles, rgba_sprites


def main():
    print("1/3 Analyzing video and loading frames...")
    crop_bounds = detect_vertical_crop(VIDEO_PATH) if AUTO_CROP_BARS else (0, 0)
    ascii_frames, rows, src_fps = load_video_frames(VIDEO_PATH, COLS, crop_bounds)

    ascii_w = COLS * CELL_W
    ascii_h = rows * CELL_H

    # Even dimensions required for libx264 (yuv420p)
    canvas_w = max(OUT_W, ascii_w)
    canvas_h = max(OUT_H, ascii_h)
    canvas_w += canvas_w % 2
    canvas_h += canvas_h % 2

    offset_x = (canvas_w - ascii_w) // 2
    offset_y = (canvas_h - ascii_h) // 2

    font = load_mono_font(FONT_SIZE)
    rgb_tiles, rgba_sprites = build_char_assets(font)

    first_frame = ascii_frames[0]
    particles = []
    for r in range(rows):
        for c in range(COLS):
            char_idx = int(first_frame[r, c])
            if char_idx == 0:
                continue
            tx = offset_x + c * CELL_W
            ty = offset_y + r * CELL_H
            sx = random.randint(-50, canvas_w + 50)
            sy = random.randint(-50, canvas_h + 50)
            particles.append((sx, sy, tx, ty, char_idx))

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(TEMP_VIDEO, fourcc, src_fps, (canvas_w, canvas_h))
    if not writer.isOpened():
        print("Error: Could not create temporary video file.")
        sys.exit(1)

    intro_frames = int(INTRO_DURATION * src_fps)
    total_frames = len(ascii_frames)
    print(f"2/3 Rendering frames ({total_frames} frames @ {src_fps:.2f} FPS)...")

    try:
        for frame_idx, grid in enumerate(ascii_frames):
            canvas = Image.new("RGB", (canvas_w, canvas_h), (5, 5, 5))

            if frame_idx < intro_frames:
                t = frame_idx / max(1, intro_frames)
                ease = 1 - (1 - t) ** 3
                for sx, sy, tx, ty, char_idx in particles:
                    x = int(sx + (tx - sx) * ease)
                    y = int(sy + (ty - sy) * ease)
                    sprite = rgba_sprites[char_idx]
                    canvas.paste(sprite, (x, y), sprite)
            else:
                for r in range(rows):
                    y = offset_y + r * CELL_H
                    row_data = grid[r]
                    for c in range(COLS):
                        char_idx = int(row_data[c])
                        if char_idx > 0:
                            canvas.paste(rgb_tiles[char_idx], (offset_x + c * CELL_W, y))

            frame_rgb = np.array(canvas)
            frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
            writer.write(frame_bgr)

            if (frame_idx + 1) % 60 == 0 or frame_idx + 1 == total_frames:
                print(f"    Progress: {frame_idx + 1}/{total_frames}")

        writer.release()

        print("3/3 Merging original audio and encoding H.264 MP4...")
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg, "-y",
            "-i", TEMP_VIDEO,
            "-i", VIDEO_PATH,
            "-map", "0:v:0",
            "-map", "1:a:0?",
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-shortest",
            OUTPUT_PATH,
        ]
        subprocess.run(cmd, check=True)
        print(f"\nDone! Final video saved as: {OUTPUT_PATH}")
    finally:
        writer.release()
        if os.path.exists(TEMP_VIDEO):
            try:
                os.remove(TEMP_VIDEO)
            except OSError:
                pass


if __name__ == "__main__":
    main()
