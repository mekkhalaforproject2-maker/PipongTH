"""
Synthesize the 7 cards missing from คู่มือเล่น-ไพ่ผ่องไทย-2024.pdf
(`หกละเอียด`, `หกตาโต`, `หกคณฑ์`, `เจ็ดนก`, `เจ็ดพัด`, `เจ็ดคณฑ์`, `เก้าคณฑ์`)
by combining the PDF's own vector-rendered card bodies with crisp vector-drawn
heads (หัวหก, หัวเจ็ด, หัวเก้า), Thai numerals (๖, ๗, ๙), and เจ็ดพัด motifs.
"""

import os
import numpy as np
import pymupdf

OUT_DIR = r"c:/dsd4/GamePaipong/paipong_cards"
TARGET_W = 100
TARGET_H = 440

ALL_30_ORDER = [
    "เอี่ยวพญา", "เอี่ยวนาง", "เอี่ยวหนู", "เอี่ยวชี", "เอี่ยวยาว", "เอี่ยวเกือก",
    "สององคต", "สองตาโต", "สองคณฑ์", "สามนก", "สามตาโต", "สามคณฑ์",
    "สี่นม", "สี่มะเขือ", "สี่คณฑ์", "ห้านก", "ห้าแตงโม", "ห้าคณฑ์",
    "หกละเอียด", "หกตาโต", "หกคณฑ์", "เจ็ดนก", "เจ็ดพัด", "เจ็ดคณฑ์",
    "แปดละเอียด", "แปดตาโต", "แปดคณฑ์", "เก้าจัน", "เก้าแดง", "เก้าคณฑ์",
]

BLACK = (0.08, 0.08, 0.08)
WHITE = (1.0, 1.0, 1.0)


def load_card(face: str) -> np.ndarray:
    pm = pymupdf.Pixmap(os.path.join(OUT_DIR, f"{face}.png"))
    return np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width, pm.n)[:, :, :3].copy()


def save_card(face: str, rgb: np.ndarray) -> None:
    pm = pymupdf.Pixmap(pymupdf.csRGB, TARGET_W, TARGET_H, rgb.tobytes(), False)
    pm.save(os.path.join(OUT_DIR, f"{face}.png"))


def render_vector_overlay(draw_fn) -> np.ndarray:
    """Renders a 100x440 vector drawing using PyMuPDF's vector engine."""
    doc = pymupdf.open()
    page = doc.new_page(width=TARGET_W, height=TARGET_H)
    shape = page.new_shape()
    draw_fn(shape)
    shape.commit()
    pm = page.get_pixmap(alpha=False)
    arr = np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width, pm.n)[:, :, :3].copy()
    doc.close()
    return arr


def find_card_bounds(rgb: np.ndarray):
    """Finds (x0, y0, x1, y1) of the dark card rectangle inside the 100x440 canvas."""
    non_white = np.any(rgb < 220, axis=2)
    ys = np.where(non_white.any(axis=1))[0]
    xs = np.where(non_white.any(axis=0))[0]
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def draw_head_6(shape, x0, y0, x1, y1):
    """หัวหก: 2 parallel white stripes on top-right & bottom-left."""
    h_bar = 22
    # Top black bar
    shape.draw_rect(pymupdf.Rect(x0, y0, x1, y0 + h_bar))
    shape.finish(fill=BLACK, color=None)
    # 2 white L-stripes at top-right (vertical gaps + top horizontal)
    shape.draw_rect(pymupdf.Rect(x1 - 12, y0 + 2, x1 - 9, y0 + h_bar))
    shape.finish(fill=WHITE, color=None)
    shape.draw_rect(pymupdf.Rect(x1 - 6, y0 + 2, x1 - 3, y0 + h_bar))
    shape.finish(fill=WHITE, color=None)
    shape.draw_rect(pymupdf.Rect(x0 + 18, y0 + 2, x1 - 9, y0 + 5))
    shape.finish(fill=WHITE, color=None)

    # Bottom black bar (180 deg rotated)
    shape.draw_rect(pymupdf.Rect(x0, y1 - h_bar, x1, y1))
    shape.finish(fill=BLACK, color=None)
    shape.draw_rect(pymupdf.Rect(x0 + 9, y1 - h_bar, x0 + 12, y1 - 2))
    shape.finish(fill=WHITE, color=None)
    shape.draw_rect(pymupdf.Rect(x0 + 3, y1 - h_bar, x0 + 6, y1 - 2))
    shape.finish(fill=WHITE, color=None)
    shape.draw_rect(pymupdf.Rect(x0 + 9, y1 - 5, x1 - 18, y1 - 2))
    shape.finish(fill=WHITE, color=None)


def draw_head_7(shape, x0, y0, x1, y1):
    """หัวเจ็ด: 4 white diagonal notches along top and bottom edges."""
    h_bar = 22
    shape.draw_rect(pymupdf.Rect(x0, y0, x1, y0 + h_bar))
    shape.finish(fill=BLACK, color=None)
    shape.draw_rect(pymupdf.Rect(x0, y1 - h_bar, x1, y1))
    shape.finish(fill=BLACK, color=None)

    w = x1 - x0
    for i in range(4):
        sx = x0 + 10 + i * (w - 22) / 3.0
        # Top diagonal slash
        p1 = pymupdf.Point(sx, y0)
        p2 = pymupdf.Point(sx + 6, y0)
        p3 = pymupdf.Point(sx - 2, y0 + 14)
        p4 = pymupdf.Point(sx - 8, y0 + 14)
        shape.draw_polyline([p1, p2, p3, p4])
        shape.finish(fill=WHITE, color=None, closePath=True)

        # Bottom diagonal slash
        bx = x1 - 10 - i * (w - 22) / 3.0
        q1 = pymupdf.Point(bx, y1)
        q2 = pymupdf.Point(bx - 6, y1)
        q3 = pymupdf.Point(bx + 2, y1 - 14)
        q4 = pymupdf.Point(bx + 8, y1 - 14)
        shape.draw_polyline([q1, q2, q3, q4])
        shape.finish(fill=WHITE, color=None, closePath=True)


def draw_head_9(shape, x0, y0, x1, y1):
    """หัวเก้า: 1 white stripe on top-right & bottom-left (matching เก้าจัน)."""
    h_bar = 22
    shape.draw_rect(pymupdf.Rect(x0, y0, x1, y0 + h_bar))
    shape.finish(fill=BLACK, color=None)
    shape.draw_rect(pymupdf.Rect(x1 - 7, y0 + 2, x1 - 4, y0 + h_bar))
    shape.finish(fill=WHITE, color=None)

    shape.draw_rect(pymupdf.Rect(x0, y1 - h_bar, x1, y1))
    shape.finish(fill=BLACK, color=None)
    shape.draw_rect(pymupdf.Rect(x0 + 4, y1 - h_bar, x0 + 7, y1 - 2))
    shape.finish(fill=WHITE, color=None)


def draw_blocky_numeral(shape, digit: int, cx: float, cy: float, rotated: bool = False):
    """
    Draws blocky geometric white Thai numerals (๖, ๗, ๙) with side ticks,
    matching the PDF's คณฑ์ cards.
    """
    # Define strokes in normalized box [-18..18, -28..28]
    def pt(x, y):
        if rotated:
            return pymupdf.Point(cx - x, cy - y)
        return pymupdf.Point(cx + x, cy + y)

    def rect(x0, y0, x1, y1):
        pts = [pt(x0, y0), pt(x1, y0), pt(x1, y1), pt(x0, y1)]
        shape.draw_polyline(pts)
        shape.finish(fill=WHITE, color=None, closePath=True)

    # Black background box for numeral zone
    rect_bg = [pt(-22, -36), pt(22, -36), pt(22, 36), pt(-22, 36)]
    shape.draw_polyline(rect_bg)
    shape.finish(fill=BLACK, color=None, closePath=True)

    # Two small ':' ticks on the left
    for ty in (-16, 10):
        rect(-17, ty - 4, -12, ty + 4)
        rect(-19, ty - 4, -10, ty - 2)
        rect(-19, ty + 2, -10, ty + 4)

    if digit == 6:
        # Blocky ๖: loop at bottom-left + sweeping top arch
        rect(-4, -24, 15, -18)   # top bar
        rect(9, -24, 15, 22)     # right vertical
        rect(-4, 16, 15, 22)     # bottom bar
        rect(-4, -4, 1, 22)      # inner left vertical
        rect(-4, -4, 7, 2)       # mid bar
        rect(-4, -24, 1, -12)    # top-left hook
    elif digit == 7:
        # Blocky ๗: M-like top arches + tail down right
        rect(-6, -24, 16, -18)   # top bar
        rect(-6, -24, 0, 22)     # left leg
        rect(2, -18, 8, 12)      # middle leg
        rect(10, -24, 16, 22)    # right leg
        rect(10, 16, 18, 22)     # bottom-right foot
    elif digit == 9:
        # Blocky ๙: bottom-left loop + top zig-zag arch
        rect(-6, -24, 14, -18)   # top bar
        rect(-6, -24, 0, 2)      # top-left
        rect(-6, -4, 8, 2)       # middle bar
        rect(8, -24, 14, 22)     # right vertical
        rect(-6, 16, 14, 22)     # bottom bar
        rect(-6, 8, 0, 22)       # bottom-left loop


def replace_head(base_rgb: np.ndarray, head_fn) -> np.ndarray:
    x0, y0, x1, y1 = find_card_bounds(base_rgb)
    overlay = render_vector_overlay(lambda sh: head_fn(sh, x0, y0, x1, y1))
    out = base_rgb.copy()
    # Copy top 22px and bottom 22px of the card bounding box from overlay
    out[y0:y0 + 22, x0:x1] = overlay[y0:y0 + 22, x0:x1]
    out[y1 - 22:y1, x0:x1] = overlay[y1 - 22:y1, x0:x1]
    return out


def make_khon_card(base_8_khon: np.ndarray, digit: int, head_fn) -> np.ndarray:
    out = replace_head(base_8_khon, head_fn)
    x0, y0, x1, y1 = find_card_bounds(out)
    cx = (x0 + x1) / 2.0
    top_cy = y0 + 76
    bot_cy = y1 - 76

    def draw_nums(sh):
        draw_blocky_numeral(sh, digit, cx, top_cy, rotated=False)
        draw_blocky_numeral(sh, digit, cx, bot_cy, rotated=True)

    overlay = render_vector_overlay(draw_nums)
    # Blit numeral boxes
    lx0, lx1 = int(cx - 22), int(cx + 22)
    out[int(top_cy - 36):int(top_cy + 36), lx0:lx1] = overlay[int(top_cy - 36):int(top_cy + 36), lx0:lx1]
    out[int(bot_cy - 36):int(bot_cy + 36), lx0:lx1] = overlay[int(bot_cy - 36):int(bot_cy + 36), lx0:lx1]
    return out


def make_7_phat(base_8_khon: np.ndarray) -> np.ndarray:
    """Synthesizes เจ็ดพัด cleanly with vector circles, arcs, and PDF center medallion."""
    x0, y0, x1, y1 = find_card_bounds(base_8_khon)
    cx = (x0 + x1) / 2.0
    cy = (y0 + y1) / 2.0

    def draw_phat(sh):
        # Outer black card
        sh.draw_rect(pymupdf.Rect(x0, y0, x1, y1))
        sh.finish(fill=BLACK, color=None)
        # Inner white frame
        sh.draw_rect(pymupdf.Rect(x0 + 10, y0 + 28, x1 - 10, y1 - 28))
        sh.finish(fill=WHITE, color=None)
        sh.draw_rect(pymupdf.Rect(x0 + 14, y0 + 32, x1 - 14, y1 - 32))
        sh.finish(fill=WHITE, color=BLACK, width=2.0)

        # Bullseye circles at top & bottom
        for c_y in (y0 + 72, y1 - 72):
            sh.draw_circle(pymupdf.Point(cx, c_y), 19)
            sh.finish(fill=WHITE, color=BLACK, width=3.5)
            sh.draw_circle(pymupdf.Point(cx, c_y), 9)
            sh.finish(fill=WHITE, color=BLACK, width=2.5)
            sh.draw_circle(pymupdf.Point(cx, c_y), 3)
            sh.finish(fill=BLACK, color=None)

        # Fan arcs toward center
        for sign in (-1, 1):
            sh.draw_polyline([
                pymupdf.Point(x0 + 15, cy + sign * 82),
                pymupdf.Point(cx - 4, cy + sign * 28),
                pymupdf.Point(cx + 4, cy + sign * 28),
                pymupdf.Point(x1 - 15, cy + sign * 82),
            ])
            sh.finish(color=BLACK, width=2.8)

        # Side U-brackets near middle
        for side_x, d in ((x0 + 15, 1), (x1 - 15, -1)):
            for sy in (cy - 44, cy + 44):
                sh.draw_polyline([
                    pymupdf.Point(side_x, sy - 14),
                    pymupdf.Point(side_x + d * 10, sy - 14),
                    pymupdf.Point(side_x + d * 10, sy + 14),
                    pymupdf.Point(side_x, sy + 14),
                ])
                sh.finish(color=BLACK, width=2.5)

        draw_head_7(sh, x0, y0, x1, y1)

    out = render_vector_overlay(draw_phat)
    # Copy the crisp center medallion from base_8_khon
    med_h = 34
    med_w = 24
    y_s, y_e = int(cy - med_h), int(cy + med_h)
    x_s, x_e = int(cx - med_w), int(cx + med_w)
    out[y_s:y_e, x_s:x_e] = base_8_khon[y_s:y_e, x_s:x_e]
    return out


def main():
    card_8_detail = load_card("แปดละเอียด")
    card_8_eye = load_card("แปดตาโต")
    card_8_khon = load_card("แปดคณฑ์")
    card_5_nok = load_card("ห้านก")

    # 1. หกละเอียด & หกตาโต & หกคณฑ์
    save_card("หกละเอียด", replace_head(card_8_detail, draw_head_6))
    save_card("หกตาโต", replace_head(card_8_eye, draw_head_6))
    save_card("หกคณฑ์", make_khon_card(card_8_khon, 6, draw_head_6))

    # 2. เจ็ดนก & เจ็ดพัด & เจ็ดคณฑ์
    save_card("เจ็ดนก", replace_head(card_5_nok, draw_head_7))
    save_card("เจ็ดพัด", make_7_phat(card_8_khon))
    save_card("เจ็ดคณฑ์", make_khon_card(card_8_khon, 7, draw_head_7))

    # 3. เก้าคณฑ์
    save_card("เก้าคณฑ์", make_khon_card(card_8_khon, 9, draw_head_9))

    print("Synthesized all 7 missing cards at vector sharpness!")

    # Rebuild _preview_all_30.png
    cols, rows = 6, 5
    gap = 12
    sheet_w = cols * TARGET_W + (cols + 1) * gap
    sheet_h = rows * TARGET_H + (rows + 1) * gap
    sheet = np.ones((sheet_h, sheet_w, 3), dtype=np.uint8) * 230
    for idx, face_name in enumerate(ALL_30_ORDER):
        rgb = load_card(face_name)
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
