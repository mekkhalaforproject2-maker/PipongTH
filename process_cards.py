"""
Crop, upscale, sharpen, and normalize all 30 Thai Paipong card images
from the two uploaded reference sheets.
"""

import os
import numpy as np
import pymupdf

IMG1_PATH = r"C:/Users/SMekkhala/.gemini/antigravity/brain/64ef67d2-460e-4957-987d-5d0fbbbc0339/.user_uploaded/media_1795766129517_9a70e401.jpg"
IMG2_PATH = r"C:/Users/SMekkhala/.gemini/antigravity/brain/64ef67d2-460e-4957-987d-5d0fbbbc0339/.user_uploaded/media_1795766138383_0fd19b46.jpg"
OUT_DIR = r"c:/dsd4/GamePaipong/paipong_cards"

IMG1_ROWS = [
    ["เอี่ยวพญา", "เอี่ยวนาง", "เอี่ยวหนู", "เอี่ยวชี", "เอี่ยวยาว", "เอี่ยวเกือก"],
    ["สององคต", "สองตาโต", "สองคณฑ์", "สามนก", "สามตาโต", "สามคณฑ์"],
]

IMG2_ROWS = [
    ["สี่นม", "สี่มะเขือ", "สี่คณฑ์", "ห้านก", "ห้าแตงโม", "ห้าคณฑ์"],
    ["หกละเอียด", "หกตาโต", "หกคณฑ์", "เจ็ดนก", "เจ็ดพัด", "เจ็ดคณฑ์"],
    ["แปดละเอียด", "แปดตาโต", "แปดคณฑ์", "เก้าจัน", "เก้าแดง", "เก้าคณฑ์"],
]

RED_CARDS = {"เอี่ยวพญา", "เอี่ยวนาง", "เก้าแดง"}

TARGET_W = 100
TARGET_H = 440
PADDING = 4


def load_gray(path: str) -> np.ndarray:
    pm = pymupdf.Pixmap(path)
    arr = np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width, pm.n)
    # Luminance
    gray = (0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]).astype(np.float32)
    return gray


def find_spans(mask_1d: np.ndarray, min_len: int, merge_gap: int = 2):
    """Find contiguous True spans in a 1D boolean array."""
    spans = []
    in_span = False
    start = 0
    for i, val in enumerate(mask_1d):
        if val and not in_span:
            in_span = True
            start = i
        elif not val and in_span:
            in_span = False
            if i - start >= min_len:
                spans.append([start, i])
    if in_span and len(mask_1d) - start >= min_len:
        spans.append([start, len(mask_1d)])

    # Merge close spans
    merged = []
    for sp in spans:
        if merged and sp[0] - merged[-1][1] <= merge_gap:
            merged[-1][1] = sp[1]
        else:
            merged.append(sp)
    return [(s, e) for s, e in merged]


def bicubic_resize(img: np.ndarray, new_h: int, new_w: int) -> np.ndarray:
    """Pure-numpy Catmull-Rom bicubic interpolation."""
    h, w = img.shape
    y = np.linspace(0, h - 1, new_h)
    x = np.linspace(0, w - 1, new_w)

    def weights(t):
        # Catmull-Rom (a = -0.5)
        a = -0.5
        abs_t = np.abs(t)
        w = np.zeros_like(abs_t)
        m1 = abs_t <= 1.0
        m2 = (abs_t > 1.0) & (abs_t < 2.0)
        w[m1] = (a + 2) * abs_t[m1] ** 3 - (a + 3) * abs_t[m1] ** 2 + 1
        w[m2] = a * abs_t[m2] ** 3 - 5 * a * abs_t[m2] ** 2 + 8 * a * abs_t[m2] - 4 * a
        return w

    y0 = np.floor(y).astype(int)
    x0 = np.floor(x).astype(int)
    dy = y - y0
    dx = x - x0

    # Separable 1D passes: first horizontal, then vertical
    tmp = np.zeros((h, new_w), dtype=np.float32)
    for k in (-1, 0, 1, 2):
        xk = np.clip(x0 + k, 0, w - 1)
        wk = weights(k - dx)[None, :]
        tmp += img[:, xk] * wk

    out = np.zeros((new_h, new_w), dtype=np.float32)
    for k in (-1, 0, 1, 2):
        yk = np.clip(y0 + k, 0, h - 1)
        wk = weights(k - dy)[:, None]
        out += tmp[yk, :] * wk

    return np.clip(out, 0, 255)


def box_blur(img: np.ndarray, radius: int) -> np.ndarray:
    """Fast separable box blur using cumulative sums."""
    k = 2 * radius + 1
    padded = np.pad(img, radius, mode="edge")
    cs = np.cumsum(padded, axis=0)
    v = (cs[k:, :] - cs[:-k, :]) / k
    # Adjust height back
    cs2 = np.cumsum(np.pad(v, ((0, 0), (radius, radius)), mode="edge"), axis=1)
    # Wait: simpler to pad before each axis
    p_y = np.pad(img, ((radius, radius), (0, 0)), mode="edge")
    cs_y = np.pad(np.cumsum(p_y, axis=0), ((1, 0), (0, 0)), mode="constant")
    blur_y = (cs_y[k:, :] - cs_y[:-k, :]) / k

    p_x = np.pad(blur_y, ((0, 0), (radius, radius)), mode="edge")
    cs_x = np.pad(np.cumsum(p_x, axis=1), ((0, 0), (1, 0)), mode="constant")
    blur_xy = (cs_x[:, k:] - cs_x[:, :-k]) / k
    return blur_xy


def enhance_card(crop: np.ndarray, is_red: bool) -> np.ndarray:
    """Upscale, sharpen, clean background, and normalize to TARGET_W x TARGET_H RGB."""
    inner_w = TARGET_W - 2 * PADDING
    inner_h = TARGET_H - 2 * PADDING

    # Upscale crop to inner size
    up = bicubic_resize(crop, inner_h, inner_w)

    # Unsharp mask for crisp edges
    blurred = box_blur(up, radius=2)
    sharp = np.clip(up + 1.8 * (up - blurred), 0, 255)

    # Contrast stretch + soft-threshold cleanup so paper grain -> 255, ink -> 0
    # Use 15th and 85th percentiles per card for robust normalization
    p_low = np.percentile(sharp, 12)
    p_high = np.percentile(sharp, 88)
    if p_high <= p_low + 10:
        p_low, p_high = 40.0, 210.0

    norm = np.clip((sharp - p_low) / (p_high - p_low), 0.0, 1.0)
    # S-curve contrast boost
    s_curve = np.clip((norm - 0.48) * 2.8 + 0.5, 0.0, 1.0)

    # Place on pure white canvas
    canvas = np.ones((TARGET_H, TARGET_W, 3), dtype=np.uint8) * 255
    if is_red:
        # Ink (s_curve=0) -> #B71C1C (183, 28, 28), Paper (s_curve=1) -> #FFFFFF
        r = (183 + (255 - 183) * s_curve).astype(np.uint8)
        g = (28 + (255 - 28) * s_curve).astype(np.uint8)
        b = (28 + (255 - 28) * s_curve).astype(np.uint8)
    else:
        # Ink -> #141414 (20, 20, 20), Paper -> #FFFFFF
        v = (20 + (255 - 20) * s_curve).astype(np.uint8)
        r = g = b = v

    canvas[PADDING:PADDING + inner_h, PADDING:PADDING + inner_w, 0] = r
    canvas[PADDING:PADDING + inner_h, PADDING:PADDING + inner_w, 1] = g
    canvas[PADDING:PADDING + inner_h, PADDING:PADDING + inner_w, 2] = b
    return canvas


def extract_sheet(img_path: str, row_names: list[list[str]]):
    gray = load_gray(img_path)
    # Dark pixels (cards) are < 170
    dark = gray < 170
    # Row projection: rows with significant dark pixels (cards are ~35px wide * 6 = ~210px, vs label text ~50px)
    row_counts = dark.sum(axis=1)
    row_spans = find_spans(row_counts > gray.shape[1] * 0.30, min_len=60, merge_gap=4)
    assert len(row_spans) == len(row_names), f"Expected {len(row_names)} rows, got {len(row_spans)}: {row_spans}"

    saved = []
    for (r0, r1), names in zip(row_spans, row_names):
        row_dark = dark[r0:r1, :]
        col_counts = row_dark.sum(axis=0)
        col_spans = find_spans(col_counts > (r1 - r0) * 0.14, min_len=14, merge_gap=2)
        assert len(col_spans) == len(names), f"Row {r0}:{r1} expected {len(names)} cols, got {len(col_spans)}: {col_spans}"

        for (c0, c1), face_name in zip(col_spans, names):
            # Tighten vertical & horizontal bounds inside (r0:r1, c0:c1)
            sub_dark = dark[r0:r1, c0:c1]
            ys = np.where(sub_dark.sum(axis=1) > (c1 - c0) * 0.15)[0]
            xs = np.where(sub_dark.sum(axis=0) > (r1 - r0) * 0.15)[0]
            y0, y1 = r0 + int(ys[0]), r0 + int(ys[-1]) + 1
            x0, x1 = c0 + int(xs[0]), c0 + int(xs[-1]) + 1

            crop = gray[y0:y1, x0:x1]
            rgb = enhance_card(crop, is_red=(face_name in RED_CARDS))

            out_path = os.path.join(OUT_DIR, f"{face_name}.png")
            pm = pymupdf.Pixmap(pymupdf.csRGB, TARGET_W, TARGET_H, rgb.tobytes(), False)
            pm.save(out_path)
            saved.append((face_name, rgb))
    return saved


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    cards1 = extract_sheet(IMG1_PATH, IMG1_ROWS)
    cards2 = extract_sheet(IMG2_PATH, IMG2_ROWS)
    all_cards = cards1 + cards2
    print(f"Saved {len(all_cards)} cards ({TARGET_W}x{TARGET_H} px) to {OUT_DIR}")

    # Build a 6x5 preview contact sheet
    cols, rows = 6, 5
    gap = 12
    sheet_w = cols * TARGET_W + (cols + 1) * gap
    sheet_h = rows * TARGET_H + (rows + 1) * gap
    sheet = np.ones((sheet_h, sheet_w, 3), dtype=np.uint8) * 230
    for idx, (_, rgb) in enumerate(all_cards):
        r = idx // cols
        c = idx % cols
        y = gap + r * (TARGET_H + gap)
        x = gap + c * (TARGET_W + gap)
        sheet[y:y + TARGET_H, x:x + TARGET_W] = rgb

    preview_path = os.path.join(OUT_DIR, "_preview_all_30.png")
    pm = pymupdf.Pixmap(pymupdf.csRGB, sheet_w, sheet_h, sheet.tobytes(), False)
    pm.save(preview_path)
    print(f"Saved preview to {preview_path}")


if __name__ == "__main__":
    main()
