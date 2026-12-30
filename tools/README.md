# 离线辅助工具（可选）

这些工具不参与固件编译，仅用于 UI 预览和字模制作。依赖 Python 3 与 `Pillow`：

```bash
pip install pillow
```

## preview_layout.py — 真实像素 OLED 预览

按 `esphome/tds-monitor.yaml` 的 display lambda 布局，使用项目自带 BDF 字体渲染 5 页（含 ppm / EC 两种单位共 8 张图），输出到 `tools/preview/`（1× 真实像素与 8× 放大图）。

```bash
python tools/preview_layout.py
```

该脚本同时包含 15×12 WiFi 扇形图标的绘制逻辑（与 `wifi_icon.py` 共用矩阵）。修改固件页面坐标时建议同步修改此脚本，以保持预览与实机一致。

## wifi_icon.py — WiFi 图标点阵

独立生成 15×12 扇形 WiFi 图标矩阵，`bars` 取 0~2 对应信号档位；固件 `WIFI_ICON` 数组与预览共用同一份点阵定义。

```bash
python tools/wifi_icon.py
```

## build_case_font.py — 从厂商例程生成 BDF

从 OLED 模块厂商例程 `LQ12864.c` 提取 `F6x8[][6]` 与 `F8X16[]` 字模，生成 ESPHome 可用的 `case6x8.bdf` / `case8x16.bdf` 并输出字模预览图。

```bash
python tools/build_case_font.py <路径/LQ12864.c>
# 或设置环境变量 LQ12864_C
```

字模格式要求：列优先，每字节为一列，bit0 为该页顶行；生成的 BDF 已做 MSB 左对齐（6px 字形左移至 bits 7..2，避免右移裁切）。仓库已包含生成好的 BDF 文件，无需重新运行本脚本即可编译固件。
