"""
Extract the 23 vector-sharp Thai Paipong card faces from คู่มือเล่น-ไพ่ผ่องไทย-2024.pdf
after removing the full-page watermark XObject (/X1664 Do),
normalize them to 120x360 px in paipong_cards/, and rebuild _preview_all_30.png.
"""

import os
import re
import numpy as np
import pymupdf

PDF_PATH = r"c:/dsd4/GamePaipong/คู่มือเล่น-ไพ่ผ่องไทย-2024.pdf"
OUT_DIR = r"c:/dsd4/GamePaipong/paipong_cards"
TARGET_W = 100
TARGET_H = 440
PADDING = 4

# Regions: (page_index, (x0, y0, x1, y1), list_of_11_card_names)
PDF_REGIONS = [
    (
        0,
        (20, 603, 300, 690),
        ["สี่นม", "สี่มะเขือ", "สี่นม", "สององคต", "สององคต", "สองตาโต", "เอี่ยวพญา", "เอี่ยวพญา", "เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก"],
    ),
    (
        0,
        (315, 185, 600, 281),
        ["ห้าคณฑ์", "ห้าคณฑ์", "ห้าคณฑ์", "ห้านก", "ห้าแตงโม", "แปดละเอียด", "แปดละเอียด", "แปดตาโต", "สามนก", "สามนก", "สามนก"],
    ),
    (
        0,
        (315, 594, 600, 691),
        ["สามคณฑ์", "สามตาโต", "สามนก", "สี่คณฑ์", "สี่มะเขือ", "สี่นม", "แปดคณฑ์", "แปดตาโต", "แปดละเอียด", "เอี่ยวนาง", "เอี่ยวหนู"],
    ),
    (
        0,
        (615, 175, 900, 272),
        ["สองคณฑ์", "สองคณฑ์", "สองคณฑ์", "สี่นม", "สี่นม", "สี่มะเขือ", "สี่มะเขือ", "สี่มะเขือ", "เก้าแดง", "เก้าแดง", "เก้าแดง"],
    ),
    (
        0,
        (615, 604, 900, 701),
        ["สองตาโต", "สองตาโต", "สองคณฑ์", "สี่นม", "สี่นม", "สี่คณฑ์", "ห้านก", "ห้านก", "เอี่ยวชี", "เอี่ยวชี", "เอี่ยวชี"],
    ),
    (
        0,
        (915, 452, 1190, 549),
        ["เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก", "เก้าจัน", "เก้าจัน", "เก้าจัน", "แปดตาโต", "แปดตาโต", "แปดตาโต", "สี่นม", "สี่นม"],
    ),
    (
        1,
        (20, 184, 300, 281),
        ["เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวเกือก", "เอี่ยวยาว", "เอี่ยวยาว", "เอี่ยวนาง", "เอี่ยวหนู", "เอี่ยวพญา", "เอี่ยวชี", "เอี่ยวชี", "เอี่ยวชี"],
    ),
]

ALL_30_ORDER = [
    "เอี่ยวพญา", "เอี่ยวนาง", "เอี่ยวหนู", "เอี่ยวชี", "เอี่ยวยาว", "เอี่ยวเกือก",
    "สององคต", "สองตาโต", "สองคณฑ์", "สามนก", "สามตาโต", "สามคณฑ์",
    "สี่นม", "สี่มะเขือ", "สี่คณฑ์", "ห้านก", "ห้าแตงโม", "ห้าคณฑ์",
    "หกละเอียด", "หกตาโต", "หกคณฑ์", "เจ็ดนก", "เจ็ดพัด", "เจ็ดคณฑ์",
    "แปดละเอียด", "แปดตาโต", "แปดคณฑ์", "เก้าจัน", "เก้าแดง", "เก้าคณฑ์",
]


def find_spans(mask_1d: np.ndarray, min_len: int, merge_gap: int = 3):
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
    merged = []
    for sp in spans:
        if merged and sp[0] - merged[-1][1] <= merge_gap:
            merged[-1][1] = sp[1]
        else:
            merged.append(sp)
    return [(s, e) for s, e in merged]


def bicubic_resize_rgb(img: np.ndarray, new_h: int, new_w: int) -> np.ndarray:
    h, w, c = img.shape
    y = np.linspace(0, h - 1, new_h)
    x = np.linspace(0, w - 1, new_w)

    def weights(t):
        a = -0.5
        abs_t = np.abs(t)
        wt = np.zeros_like(abs_t)
        m1 = abs_t <= 1.0
        m2 = (abs_t > 1.0) & (abs_t < 2.0)
        wt[m1] = (a + 2) * abs_t[m1] ** 3 - (a + 3) * abs_t[m1] ** 2 + 1
        wt[m2] = a * abs_t[m2] ** 3 - 5 * a * abs_t[m2] ** 2 + 8 * a * abs_t[m2] - 4 * a
        return wt

    y0 = np.floor(y).astype(int)
    x0 = np.floor(x).astype(int)
    dy = y - y0
    dx = x - x0

    out_channels = []
    for ch in range(c):
        plane = img[:, :, ch].astype(np.float32)
        tmp = np.zeros((h, new_w), dtype=np.float32)
        for k in (-1, 0, 1, 2):
            xk = np.clip(x0 + k, 0, w - 1)
            wk = weights(k - dx)[None, :]
            tmp += plane[:, xk] * wk
        out = np.zeros((new_h, new_w), dtype=np.float32)
        for k in (-1, 0, 1, 2):
            yk = np.clip(y0 + k, 0, h - 1)
            wk = weights(k - dy)[:, None]
            out += tmp[yk, :] * wk
        out_channels.append(np.clip(out, 0, 255).astype(np.uint8))

    return np.stack(out_channels, axis=2)


def main():
    doc = pymupdf.open(PDF_PATH)
    for pno in (0, 1):
        p = doc[pno]
        for c in p.get_contents():
            s = doc.xref_stream(c)
            doc.update_stream(c, re.sub(rb"/X1664\s+Do\b", b"", s))

    extracted = {}
    zoom = 6.0
    mat = pymupdf.Matrix(zoom, zoom)

    for pno, (x0, y0, x1, y1), names in PDF_REGIONS:
        page = doc[pno]
        pm = page.get_pixmap(matrix=mat, clip=pymupdf.Rect(x0, y0, x1, y1))
        arr = np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width, pm.n)[:, :, :3]
        # Dark ink pixels (ignoring light background tint)
        gray = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        non_white = gray < 175
        col_counts = non_white.sum(axis=0)
        col_spans = find_spans(col_counts > pm.height * 0.12, min_len=int(10 * zoom), merge_gap=4)
        assert len(col_spans) == len(names), f"Page {pno+1} ({x0},{y0}) expected {len(names)}, got {len(col_spans)}: {col_spans}"

        for (c0, c1), face_name in zip(col_spans, names):
            if face_name in extracted:
                continue
            sub_nw = non_white[:, c0:c1]
            ys = np.where(sub_nw.sum(axis=1) > 2)[0]
            xs = np.where(sub_nw.sum(axis=0) > 2)[0]
            ry0, ry1 = max(0, int(ys[0]) - 2), min(pm.height, int(ys[-1]) + 3)
            rx0, rx1 = max(0, c0 + int(xs[0]) - 2), min(pm.width, c0 + int(xs[-1]) + 3)

            crop = arr[ry0:ry1, rx0:rx1]
            ch, cw = crop.shape[:2]
            # Standard card aspect ratio in the PDF is ~4.45:1 (h:w).
            # Cards with an open white edge (e.g. สามนก, เก้าจัน, เอี่ยวชี) have smaller cw;
            # pad them to std_w on white so they aren't stretched horizontally ("อ้วน").
            std_w = max(cw, int(round(ch / 4.45)))
            if cw < std_w:
                padded = np.ones((ch, std_w, 3), dtype=np.uint8) * 255
                pad_left = (std_w - cw) // 2
                padded[:, pad_left:pad_left + cw] = crop
                crop = padded

            inner_w = TARGET_W - 2 * PADDING
            inner_h = TARGET_H - 2 * PADDING
            resized = bicubic_resize_rgb(crop, inner_h, inner_w)

            canvas = np.ones((TARGET_H, TARGET_W, 3), dtype=np.uint8) * 255
            canvas[PADDING:PADDING + inner_h, PADDING:PADDING + inner_w] = resized

            out_path = os.path.join(OUT_DIR, f"{face_name}.png")
            out_pm = pymupdf.Pixmap(pymupdf.csRGB, TARGET_W, TARGET_H, canvas.tobytes(), False)
            out_pm.save(out_path)
            extracted[face_name] = canvas

    print(f"Extracted {len(extracted)} vector-sharp cards from PDF.")

    # Rebuild _preview_all_30.png using all 30 files in paipong_cards/
    cols, rows = 6, 5
    gap = 12
    sheet_w = cols * TARGET_W + (cols + 1) * gap
    sheet_h = rows * TARGET_H + (rows + 1) * gap
    sheet = np.ones((sheet_h, sheet_w, 3), dtype=np.uint8) * 230
    for idx, face_name in enumerate(ALL_30_ORDER):
        p = os.path.join(OUT_DIR, f"{face_name}.png")
        pm = pymupdf.Pixmap(p)
        rgb = np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width, pm.n)[:, :, :3]
        r = idx // cols
        c = idx % cols
        y = gap + r * (TARGET_H + gap)
        x = gap + c * (TARGET_W + gap)
        sheet[y:y + TARGET_H, x:x + TARGET_W] = rgb

    preview_path = os.path.join(OUT_DIR, "_preview_all_30.png")
    pymupdf.Pixmap(pymupdf.csRGB, sheet_w, sheet_h, sheet.tobytes(), False).save(preview_path)
    print(f"Updated preview at {preview_path}")


if __name__ == "__main__":
    main()
