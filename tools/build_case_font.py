# -*- coding: utf-8 -*-
"""Extract the OLED case-study dot-matrix fonts (F6x8 / F8X16) from LQ12864.c,
emit BDF bitmap fonts for ESPHome, and render a real-pixel preview.

The case font is column-major: each byte is ONE column, bit7 = top row.
- F6x8 : 6 columns x 8 rows  (small text)
- F8X16: 8 columns x 16 rows, stored as 8 upper bytes + 8 lower bytes (big text)
"""
"""用法: python tools/build_case_font.py <LQ12864.c 路径>
若省略参数，则读取环境变量 LQ12864_C。字模源需来自 OLED 模块厂商例程
（含 F6x8[][6] 与 F8X16[] 两张表，列优先、bit0 为页内顶行）。
"""
import os, re, pathlib, sys

SRC = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("LQ12864_C", ""))
TOOLS = pathlib.Path(__file__).resolve().parent
ROOT = TOOLS.parent
FONT_DIR = ROOT / "esphome" / "fonts"
PREVIEW_DIR = TOOLS / "preview"
FONT_DIR.mkdir(parents=True, exist_ok=True)
PREVIEW_DIR.mkdir(parents=True, exist_ok=True)


def extract():
    src = SRC.read_text(encoding="gbk", errors="replace")
    m = re.search(r"F6x8\[\]\[6\]\s*=\s*\{(.*?)\n\};", src, re.S)
    body = re.sub(r"//[^\n]*", "", m.group(1))
    f6bytes = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", body)]
    f6 = {32 + i: f6bytes[i * 6:(i + 1) * 6] for i in range(len(f6bytes) // 6)}

    m = re.search(r"F8X16\[\]\s*=\s*\{(.*?)\n\};", src, re.S)
    body = re.sub(r"//[^\n]*", "", m.group(1))
    f8bytes = [int(x, 16) for x in re.findall(r"0x([0-9a-fA-F]{2})", body)]
    f8 = {}
    for i in range(len(f8bytes) // 16):
        blk = f8bytes[i * 16:(i + 1) * 16]
        f8[32 + i] = blk[:8] + blk[8:]  # upper cols + lower cols
    return f6, f8


def glyph_rows(cols, char_w, rows):
    """Return list of row bitmasks (MSB = leftmost pixel).
    cols = per-column bytes. If len(cols)==char_w  -> each column covers all `rows` rows (F6x8).
    If len(cols)==char_w*2 -> first char_w bytes are upper half, next char_w are lower half (F8X16).
    """
    out = []
    split = len(cols) == char_w * 2
    half = rows // 2
    for y in range(rows):
        mask = 0
        for x in range(char_w):
            if split:
                col = cols[x] if y < half else cols[char_w + x]
                bit = (col >> (y % half)) & 1   # bit0 = top row (SSD1306 page addressing)
            else:
                bit = (cols[x] >> y) & 1
            if bit:
                mask |= 1 << (char_w - 1 - x)
        out.append(mask)
    return out


def write_bdf(path, glyphs, char_w, rows, name):
    def hexbits(mask):
        # BDF BITMAP rows are byte-aligned and the glyph's leftmost pixel is the
        # MSB of that byte. A 6px-wide glyph must therefore be shifted LEFT into
        # bits 7..2; leaving it in bits 5..0 makes ESPHome render every glyph
        # 2px too far right and clip its right two columns.
        nhex = (char_w + 3) // 4
        nbits = nhex * 4
        return f"{mask << (nbits - char_w):0{nhex}X}"
    lines = [
        "STARTFONT 2.1",
        f"FONT -ZCC-CaseStudy-Medium-R-Normal--{rows}-{rows*10}-75-75-C-{char_w*10}-ISO10646-1",
        f"SIZE {rows} 75 75",
        f"FONTBOUNDINGBOX {char_w} {rows} 0 0",
        f"STARTPROPERTIES 3",
        f"FONT_NAME \"{name}\"",
        "PIXEL_SIZE 1",
        "SPACING \"M\"",
        "ENDPROPERTIES",
        f"CHARS {len(glyphs)}",
    ]
    for code in sorted(glyphs):
        rows_mask = glyph_rows(glyphs[code], char_w, rows)
        lines += [
            f"STARTCHAR u{code:04X}",
            f"ENCODING {code}",
            f"SWIDTH {char_w*100} 0",
            f"DWIDTH {char_w} 0",
            f"BBX {char_w} {rows} 0 0",
            "BITMAP",
        ] + [hexbits(m) for m in rows_mask] + ["ENDCHAR"]
    lines.append("ENDFONT")
    path.write_text("\n".join(lines) + "\n", encoding="ascii")
    return len(glyphs)


def render_preview(f6, f8):
    from PIL import Image, ImageDraw
    S = 8  # upscale

    def text(d, x, y, s, glyphs, cw, ch, color=255):
        for i, chx in enumerate(s):
            code = ord(chx)
            if code not in glyphs:
                continue
            for ry, mask in enumerate(glyph_rows(glyphs[code], cw, ch)):
                for rx in range(cw):
                    if mask & (1 << (cw - 1 - rx)):
                        d.rectangle([(x + i * cw + rx) * S, (y + ry) * S,
                                     (x + i * cw + rx + 1) * S - 1, (y + ry + 1) * S - 1],
                                    fill=color)

    def wifi(d, x, y, bars, color=255):
        # reuse reference double-arc icon matrix (15x12)
        import wifi_icon
        wifi_icon.draw(d, x * S, y * S, bars, color=color, scale=S)

    def new():
        im = Image.new("L", (128 * S, 64 * S), 0)
        return im, ImageDraw.Draw(im)

    def header(d, title, bars):
        text(d, 0, 2, title, f6, 6, 8)
        wifi(d, 112, 0, bars)
        d.line([0, 12 * S, 127 * S, 12 * S], fill=255)

    pages = []

    # page 1 home
    im, d = new(); header(d, "TDS MONITOR", 2)
    d.line([64 * S, 13 * S, 64 * S, 63 * S], fill=255)
    text(d, 1, 14, "CH1", f6, 6, 8); text(d, 65, 14, "CH2", f6, 6, 8)
    text(d, 0, 23, "512.0", f8, 8, 16); text(d, 64, 23, "498.0", f8, 8, 16)
    text(d, 1, 41, "25.3C ppm", f6, 6, 8); text(d, 65, 41, "25.1C ppm", f6, 6, 8)
    text(d, 1, 51, "TDS 1024uS", f6, 6, 8); text(d, 65, 51, "TDS 996uS", f6, 6, 8)
    pages.append(("case_page_1", im))

    # page 2 CH1 detail (temperature big)
    im, d = new(); header(d, "CH1 DETAIL", 2)
    text(d, 1, 14, "TEMP", f6, 6, 8); text(d, 90, 14, "C", f6, 6, 8)
    text(d, 0, 23, "25.3C", f8, 8, 16)
    d.line([0, 40 * S, 127 * S, 40 * S], fill=255)
    text(d, 1, 43, "TDS 512.0ppm", f6, 6, 8)
    text(d, 1, 53, "EC 1024uS/cm", f6, 6, 8)
    pages.append(("case_page_2", im))

    # page 3 CH2 detail
    im, d = new(); header(d, "CH2 DETAIL", 1)
    text(d, 1, 14, "TEMP", f6, 6, 8); text(d, 90, 14, "C", f6, 6, 8)
    text(d, 0, 23, "25.1C", f8, 8, 16)
    d.line([0, 40 * S, 127 * S, 40 * S], fill=255)
    text(d, 1, 43, "TDS 498.0ppm", f6, 6, 8)
    text(d, 1, 53, "EC 996uS/cm", f6, 6, 8)
    pages.append(("case_page_3", im))

    # page 4 compare
    im, d = new(); header(d, "COMPARE", 0)
    d.line([64 * S, 13 * S, 64 * S, 50 * S], fill=255)
    text(d, 1, 14, "CH1", f6, 6, 8); text(d, 65, 14, "CH2", f6, 6, 8)
    text(d, 0, 23, "25.3C", f8, 8, 16); text(d, 64, 23, "25.1C", f8, 8, 16)
    text(d, 1, 41, "512.0ppm", f6, 6, 8); text(d, 65, 41, "498.0ppm", f6, 6, 8)
    d.line([0, 50 * S, 127 * S, 50 * S], fill=255)
    text(d, 1, 52, "dT 0.2C dTDS 14.0", f6, 6, 8)
    pages.append(("case_page_4", im))

    # page 5 wifi
    im, d = new(); header(d, "WIFI INFO", 2)
    text(d, 1, 15, "SSID:MyHome", f6, 6, 8)
    text(d, 1, 26, "RSSI:-45 dBm", f6, 6, 8)
    text(d, 1, 37, "IP:192.168.1.50", f6, 6, 8)
    d.line([0, 50 * S, 127 * S, 50 * S], fill=255)
    text(d, 1, 53, "5 clicks ->reset WiFi", f6, 6, 8)
    pages.append(("case_page_5", im))

    # page 6 calibration
    im, d = new(); header(d, "CALIBRATION", 1)
    text(d, 1, 15, "TDS CAL (ppm)", f6, 6, 8)
    text(d, 1, 26, "CH1:500.0 CH2:500.0", f6, 6, 8)
    d.line([0, 40 * S, 127 * S, 40 * S], fill=255)
    text(d, 1, 43, "TEMP CAL (C)", f6, 6, 8)
    text(d, 1, 54, "CH1:25.0 CH2:25.0", f6, 6, 8)
    pages.append(("case_page_6", im))

    # page 7 no-data state (WiFi icon shows dot only, RSSI "--")
    im, d = new(); header(d, "TDS MONITOR", 0)
    d.line([64 * S, 13 * S, 64 * S, 63 * S], fill=255)
    text(d, 1, 14, "CH1", f6, 6, 8); text(d, 65, 14, "CH2", f6, 6, 8)
    text(d, 0, 23, "--.-", f8, 8, 16); text(d, 64, 23, "--.-", f8, 8, 16)
    text(d, 1, 41, "--.-C ppm", f6, 6, 8); text(d, 65, 41, "--.-C ppm", f6, 6, 8)
    text(d, 1, 51, "TDS ---", f6, 6, 8); text(d, 65, 51, "TDS ---", f6, 6, 8)
    pages.append(("case_page_nodata", im))

    for name, im in pages:
        im.save(PREVIEW_DIR / f"{name}.png")

    # combined sheet
    cols = 2
    rows = (len(pages) + cols - 1) // cols
    sheet = Image.new("L", (128 * S * cols + 16, 64 * S * rows + 8 * rows), 0)
    for i, (_, im) in enumerate(pages):
        xx = (i % cols) * (128 * S + 16)
        yy = (i // cols) * (64 * S + 8)
        sheet.paste(im, (xx, yy))
    sheet.save(PREVIEW_DIR / "case_font_all_x8.png")
    print("preview saved:", PREVIEW_DIR / "case_font_all_x8.png")


if __name__ == "__main__":
    if not str(SRC) or not SRC.is_file():
        raise SystemExit("请指定 LQ12864.c 路径: python tools/build_case_font.py <LQ12864.c>")
    f6, f8 = extract()
    print(f"F6x8 glyphs: {len(f6)}, F8X16 glyphs: {len(f8)}")
    n6 = write_bdf(FONT_DIR / "case6x8.bdf", f6, 6, 8, "Case6x8")
    n8 = write_bdf(FONT_DIR / "case8x16.bdf", f8, 8, 16, "Case8x16")
    print(f"BDF written: case6x8.bdf ({n6} chars), case8x16.bdf ({n8} chars)")
    render_preview(f6, f8)
