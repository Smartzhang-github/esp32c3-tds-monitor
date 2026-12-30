# -*- coding: utf-8 -*-
"""WiFi icon dot-matrix (15x12): two rounded arcs + base dot, matches reference.

level: -1=dot(always on), 0=inner arc, 1=outer arc, -9=empty
bars 0..2: light if level < bars or level == -1 (2=full, 1=one arc, 0=dot).
Preview and ESPHome firmware share this matrix.
"""
import math

W, H = 15, 12

def make_matrix():
    # 均匀扇形: 外弧 / 内弧 / 底点三层在中轴上等间距(各 2 行空白)。
    # 中轴占用 y1-2(外弧) y5(内弧) y8-9(底点) -> 间隔 y3-4 与 y6-7 均为 2 行。
    # 顶部 y0 留 1 行白; 底点 y9 到 y12 分隔线留 2 行; 绘制 x=112 使右侧留 1 列。
    cx, cy = 7.0, 11.5
    def in_arc(x, y, r, hw, a0, a1):
        dx, dy = x - cx, cy - y
        dist = math.hypot(dx, dy)
        ang = math.degrees(math.atan2(dy, dx)) % 360
        return abs(dist - r) <= hw and a0 <= ang <= a1
    m = [[-9] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            if in_arc(x, y, 10.0, 0.8, 45, 135):
                m[y][x] = 1
            elif in_arc(x, y, 6.5, 0.55, 45, 135):
                m[y][x] = 0
            elif 6 <= x <= 8 and 8 <= y <= 9:
                m[y][x] = -1
    return m

MATRIX = make_matrix()

def draw(draw, x, y, bars, color=255, scale=1):
    for ry, row in enumerate(MATRIX):
        for rx, lvl in enumerate(row):
            if lvl == -9:
                continue
            if lvl == -1 or lvl < bars:
                draw.rectangle(
                    [x + rx * scale, y + ry * scale,
                     x + (rx + 1) * scale - 1, y + (ry + 1) * scale - 1],
                    fill=color)

def as_cpp():
    rows = []
    for row in MATRIX:
        rows.append("  {" + ",".join(f"{v:2d}" for v in row) + "},")
    return "\n".join(rows)

if __name__ == "__main__":
    print(f"// WiFi icon {W}x{H}")
    print(as_cpp())
