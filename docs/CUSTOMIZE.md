# 二次开发指南

本项目的可变部分集中在 `esphome/tds-monitor.yaml` 和 `esphome/components/tds_uart/`。以下按常见目标给出修改位置与约束。

## 1. 修改引脚与硬件参数

**引脚**：全部在 `tds-monitor.yaml` 顶部 `substitutions`，改板型只需修改此处：

```yaml
substitutions:
  tds_tx_pin: GPIO21   # ESP32 TX -> 模块 RX
  tds_rx_pin: GPIO20   # ESP32 RX <- 模块 TX
  spi_clk_pin: GPIO4
  spi_mosi_pin: GPIO6
  oled_dc_pin: GPIO3
  oled_cs_pin: GPIO7
  oled_rst_pin: GPIO10
  key_pin: GPIO9
  led_pin: GPIO8
```

**OLED 型号**：在 `display` 段调整 `model`、`spi_mode`、`data_rate`。本项目 SSD1306 屏必须为 `MODE0` / `1MHz`；若换用 I2C 屏，将 `platform: ssd1306_spi` 改为 `ssd1306_i2c` 并相应改 `spi:` 为 `i2c:`。

**WiFi 功率**：`wifi.output_power: 8.5dB`（发射功率，非 RSSI 门槛）。

**日志级别**：默认 `logger.level: NONE`，USB 口应用期零输出。调试时需临时改为 `INFO`，并在 `tds_uart.cpp` 中自行添加 `ESP_LOGI` 打印帧内容；调试完毕请恢复 `NONE`，以免干扰十六进制抓包。

## 2. 修改 OLED 界面

**页面结构**：`display` 的 `lambda` 中 `switch (id(page_no))` 共 5 个 `case`：

| `page_no` | 页面 | 主要函数/变量 |
| --- | --- | --- |
| `0` | CH1/CH2 双列主页 | `bx = col == 0 ? 1 : 66`，列分隔线 `it.line(64, 13, 64, 63)` |
| `1` | CH1 详情 | `sx = (128 - (nw + 2 + uw)) / 2` 实现数值+单位整体居中 |
| `2` | CH2 详情 | 同上，`ch1 = false` |
| `3` | 校准信息 | `chip_cal_tds_1/2`、`chip_cal_temp_1/2` |
| `4` | WiFi 信息 | `wifi_ssid`、`wifi_rssi`、`wifi_ip` |

新增页面时：在 `switch` 增加 `case 5:`，并把 `binary_sensor.on_release` 与长按 interval 中的页数 `% 5` 改为 `% 6`。

**通用绘制辅助**（均在 display lambda 顶部）：

- `n1(float)`：无数据（`NAN`）返回 `--.-`，否则保留 1 位小数。
- `draw_celsius(x, y)`：用 4 个像素画小圆圈 + `C` 字，替代标准 `°C` 字形。
- `draw_header(title)`：标题 + 15×12 扇形 WiFi 图标（固定在 `x=112`）+ `y=12` 分隔线。
- `WIFI_ICON[12][15]`：点阵矩阵，`-1` 为底点常亮，`0` 内弧，`1` 外弧，`-9` 空；档位由 `bars` 控制（RSSI ≥ -60 为 2 档，≥ -70 为 1 档）。

**刷新周期**：`display.update_interval: 1000ms`，与 4 次平均后的 1s 发布节奏一致。

**点阵字体**：`esphome/fonts/case6x8.bdf`（6×8）与 `case8x16.bdf`（8×16），列优先、bit7 为最左像素，已做 MSB 对齐。若需换字体：

1. 用 `tools/build_case_font.py <LQ12864.c>` 从厂商例程重新提取 BDF（脚本会同时生成预览图；需 Pillow）。
2. 或修改 `font:` 段指向任意 ESPHome 兼容 BDF/TTF 字体，并同步调整 `it.printf()` 中的坐标与字符宽度估算（`6` / `8` 像素）。

**离线预览**：`tools/preview_layout.py` 与固件 display lambda 布局保持一致，可先用它生成 1:1 或 8 倍像素图核对坐标，再烧录验证：

```bash
python tools/preview_layout.py
```

> 修改固件 UI 坐标时，建议同步更新 `preview_layout.py`，避免预览与实际显示脱节。

## 3. 调整采样、平均与上传节奏

| 目标 | 位置 | 默认值 |
| --- | --- | --- |
| 每通道采样间隔 | `tds_uart.cpp` `QUERY_PER_CHANNEL_MS` | `250`（ms） |
| 平均样本数 | `tds_uart.h` `SAMPLES_PER_AVG` | `4` |
| 应答超时 | `tds_uart.cpp` `REPLY_TIMEOUT_MS` | `500`（ms） |
| 半帧重同步 | `tds_uart.cpp` `RX_STALE_TIMEOUT_MS` | `80`（ms） |
| OLED 刷新 | `tds-monitor.yaml` `display.update_interval` | `1000ms` |
| HA 上传间隔 | `tds-monitor.yaml` 5s `interval` | `5s` |
| 变化判定精度 | 同上 lambda 中 `q()` 的 `10.0f` | 0.1（四舍五入到 1 位小数） |

**数据流约束**：`tds_uart` 只发布到 `internal: true` 的 `disp_tds_1/2`、`disp_temp_1/2`；HA 实体 `tds_1/2`、`temp_1/2` 仅由 5s interval 在数值变化时 `publish_state()`。若希望 OLED 与 HA 使用同一节奏，可直接把 `tds_uart:` 的 `tds_sensor_*` 指回 HA 实体并删除 5s interval。

**注意**：总线为单帧在途的 CH1/CH2 交替查询，因此每通道采样间隔 `T` 对应总线约 `T/2` 一帧；若平均次数 `N`，则显示刷新周期约为 `T × N`（无超时丢帧时）。

## 4. 扩展 `tds_uart` 组件

组件由三个文件构成：

- `esphome/components/tds_uart/__init__.py`：ESPHome 配置 schema 与 C++ setter 绑定。
- `tds_uart.h`：命令结构 `Command{cmd,d0..d3,ch}`、8 槽队列、采样累计状态、传感器指针。
- `tds_uart.cpp`：帧收发、应答匹配、平均发布、校准指令构造。

新增一条自定义指令的步骤：

1. 在 `expect_reply_()` 中登记 `CMD → 期望应答 CMD` 映射。
2. 在 `handle_frame_()` 中按协议解析新应答的 Byte 字段；注意通道位置的差异：`0x85/0x83/0x84` 通道在 `rx[3]`，`0x81/0x82` 通道在 `rx[4]`。
3. 参考 `send_query_()` / `send_tds_cal()` 构造 `Command` 并通过 `enqueue_()` 入队，不要绕过单帧在途锁直接 `write_array()`。
4. 如需对外暴露实体：在 `__init__.py` 的 `CONFIG_SCHEMA` 增加 `cv.Optional(...)`，在 `_ENTITY_SETTERS` 增加 setter 名，并在 `tds_uart.h` 增加成员与 `set_*()` 方法；随后在 `tds-monitor.yaml` 的 `tds_uart:` 段绑定实体 ID。

## 5. HA 实体与按键行为

**中文实体名**：本配置所有实体 `name` 为中文。ESPHome 2026.12.1 不支持自定义 `object_id`，因此修改 `name` 会改变 HA 的 `entity_id`；调整名称后需同步更新 HA 仪表盘与自动化。

**按键逻辑**：

- `binary_sensor.boot_key`：GPIO9 输入，`delayed_on/off: 20ms` 去抖。
- `on_press`：记录 `key_down_ms`，清零 `long_press_fired`。
- `50ms interval`：按住期间达到阈值立即动作（page1~3 满 3s 切单位，page5 满 5s 触发 `factory_reset.press()`），动作后置 `long_press_fired = true`，一次按下只触发一次。
- `on_release`：仅当 `long_press_fired == false` 且 `held < 3000` 时短按翻页；进入第 4 页时自动调用 `read_calibration()`。

修改长按时间只需改 `50ms interval` 中的 `3000` / `5000`（毫秒）以及 `on_release` 的 `3000`。

## 6. 编译、烧录与调试

```bash
esphome config esphome/tds-monitor.yaml
esphome compile esphome/tds-monitor.yaml
esphome upload esphome/tds-monitor.yaml --device <PORT>
```

OTA 更新：设备连上 HA 后，可在 ESPHome 面板直接 OTA 上传 `firmware.ota.bin`。

调试建议：

1. 先运行 `python esphome/tools/protocol_selftest.py` 验证帧构造逻辑。
2. 抓包时保持 `logger.level: NONE`，只观察总线上的纯十六进制帧。
3. 校准回包字段若与预期不符，先在 `tds_uart.cpp` 中临时打印 `rx_buffer_[0..10]` 的十六进制内容，确认 `0x81`/`0x82` 字节布局后再固化解析。
