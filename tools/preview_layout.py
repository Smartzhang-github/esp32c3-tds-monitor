# -*- coding: utf-8 -*-
"""按用户图示渲染新版 5 页 OLED 真实像素预览（含 Celsius 自定义符号）。

布局与 tds-monitor.yaml 的 display lambda 保持一致。
"""
import pathlib
from PIL import BdfFontFile, Image, ImageDraw

TOOLS = pathlib.Path(__file__).resolve().parent
FONT_DIR = TOOLS.parent / "esphome" / "fonts"
OUT = TOOLS / "preview"
OUT.mkdir(exist_ok=True)

f6font = BdfFontFile.BdfFontFile(open(FONT_DIR / "case6x8.bdf", "rb"))
f8font = BdfFontFile.BdfFontFile(open(FONT_DIR / "case8x16.bdf", "rb"))
S = 8  # 像素放大倍数


def glyph_mask(font, code, cw, ch):
    """返回 (cw,ch) 的 0/1 矩阵, [y][x]"""
    im = font[code][3]
    return [[1 if im.getpixel((x, y)) else 0 for x in range(cw)] for y in range(ch)] if False else [
        [1 if im.getpixel((x, y)) else 0 for x in range(cw)] for y in range(ch)
    ]


def text(d, x, y, s, font, cw, ch, color=255):
    for i, c in enumerate(s):
        code = ord(c)
        try:
            im = font[code][3]
        except (KeyError, IndexError):
            continue
        for ry in range(ch):
            for rx in range(cw):
                if im.getpixel((rx, ry)):
                    px, py = x + i * cw + rx, y + ry
                    d.rectangle([px * S, py * S, (px + 1) * S - 1, (py + 1) * S - 1], fill=color)


def celsius(d, x, y, color=255, big=False):
    """自定义摄氏度符号: 小圆圈(degree) + C。x,y 为字符左上角(6x8 网格)。"""
    # 小圆圈: 3x3 空心环, 位置在 x,y 顶部
    ring = [(1, 0), (0, 1), (2, 1), (1, 2)]
    for rx, ry in ring:
        px, py = x + rx, y + ry
        d.rectangle([px * S, py * S, (px + 1) * S - 1, (py + 1) * S - 1], fill=color)
    # C 用 6x8 字体, 紧跟圆圈右侧
    text(d, x + 3, y, "C", f6font, 6, 8, color)


def wifi(d, x, y, bars, color=255):
    import wifi_icon
    wifi_icon.draw(d, x * S, y * S, bars, color=color, scale=S)


def new():
    im = Image.new("L", (128 * S, 64 * S), 0)
    return im, ImageDraw.Draw(im)


def hline(d, y, x0=0, x1=127):
    """真实像素水平线: 1 物理像素高, 放大后为 S 像素粗的实心带。"""
    d.rectangle([x0 * S, y * S, (x1 + 1) * S - 1, (y + 1) * S - 1], fill=255)


def vline(d, x, y0=0, y1=63):
    """真实像素垂直线: 1 物理像素宽。"""
    d.rectangle([x * S, y0 * S, (x + 1) * S - 1, (y1 + 1) * S - 1], fill=255)


def header(d, title, bars=2):
    text(d, 0, 2, title, f6font, 6, 8)
    wifi(d, 112, 0, bars)
    hline(d, 12)


def fmt1(v):
    return "--.-" if v is None else f"{v:.1f}"


def page1(ppm=True):
    """双列: 用用户手改图的精确绝对坐标。"""
    im, d = new()
    header(d, "TDS MONITOR" if ppm else "EC MONITOR", 2)
    vline(d, 64, 13, 63)
    unit = "PPM" if ppm else "us/cm"
    v, t = 2486.6, 26.5
    shown = fmt1(v) if ppm else fmt1(v * 2)
    # 左列 / 右列精确坐标 (来自用户手改图像素匹配)
    for col, chx, bigx, tempx, cx in [
        (1, 1, 6, 10, 37),
        (2, 66, 71, 75, 102),   # 用户图此处误写 CH1, 修正为 CH2
    ]:
        text(d, chx, 15, f"CH{col}", f6font, 6, 8)
        ux = (chx - 1) + 64 - len(unit) * 6 - 3
        text(d, ux, 15, unit, f6font, 6, 8)
        text(d, bigx, 27, shown, f8font, 8, 16)
        text(d, tempx, 50, fmt1(t), f6font, 6, 8)
        celsius(d, cx, 50)
    return im


def page_single(ch, ppm=True, v=None):
    """单列: 数值+单位整体水平居中(中心固定), 温度仍在45,46。"""
    im, d = new()
    header(d, f"TDS MONITOR  CH{ch}", 2)
    if v is None:
        v = 2486.6
    t = 26.5
    shown = fmt1(v) if ppm else fmt1(v * 2)
    unit = "PPM" if ppm else "us/cm"
    nw = len(shown) * 8
    uw = len(unit) * 6
    sx = (128 - (nw + 2 + uw)) // 2  # 数值+单位整体居中
    text(d, sx, 24, shown, f8font, 8, 16)
    text(d, sx + nw + 2, 31, unit, f6font, 6, 8)
    text(d, 45, 46, fmt1(t), f6font, 6, 8)
    celsius(d, 72, 46)
    return im


def page4():
    """用户手改精确坐标 (X=3, ℃@62,43)。"""
    im, d = new()
    header(d, "CALIBRATION", 2)
    X = 2
    text(d, X, 16, "TDS CAL (PPM)", f6font, 6, 8)
    text(d, X, 27, "CH1:224.0  CH2:224.5", f6font, 6, 8)
    text(d, X, 43, "TEMP CAL (", f6font, 6, 8)
    celsius(d, X + 60, 43)
    text(d, X + 10 * 6 + 12, 43, ")", f6font, 6, 8)
    text(d, X, 54, "CH1:26.5  CH2:25.6", f6font, 6, 8)
    return im


def page5():
    """整体下移 1px (含分隔线) (用户手调)。"""
    im, d = new()
    header(d, "WIFI INFO", 2)
    text(d, 1, 16, "SSID: MM", f6font, 6, 8)
    text(d, 1, 27, "RSSI: -44 dBm", f6font, 6, 8)
    text(d, 1, 38, "IP: 192.168.3.26", f6font, 6, 8)
    hline(d, 51)
    text(d, 1, 54, "Hold 5s -> reset WiFi", f6font, 6, 8)
    return im


pages = [
    ("page1_ppm", page1(True)),
    ("page1_ec", page1(False)),
    ("page2_ch1_ppm", page_single(1, True)),
    ("page2_ch1_ec", page_single(1, False)),
    ("page3_ch2_ppm", page_single(2, True)),
    ("page3_ch2_ec", page_single(2, False)),
    ("page4_cal", page4()),
    ("page5_wifi", page5()),
]

for name, im in pages:
    im.save(OUT / f"new_{name}.png")

cols = 2
rows = (len(pages) + cols - 1) // cols
sheet = Image.new("L", (128 * S * cols + 16, 64 * S * rows + 8 * rows), 0)
for i, (_, im) in enumerate(pages):
    sheet.paste(im, ((i % cols) * (128 * S + 16), (i // cols) * (64 * S + 8)))
sheet.save(OUT / "new_layout_all.png")
print("saved", OUT / "new_layout_all.png")
