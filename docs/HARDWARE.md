# 硬件与接线

## 物料清单（BOM）

| 器件 | 说明 |
| --- | --- |
| ESP32-C3 开发板 | 原生 USB CDC（如 C3 SuperMini），4MB Flash |
| TDS 水质检测模块 | Holtek 双通道 TDS/NTC 模块，UART 9600 8N1，5V 供电 |
| OLED 显示屏 | SSD1306 128×64，SPI 接口（龙丘 LQ12864 / XS128 系列） |
| 连接线 | 杜邦线，TDS 与 ESP32 必须共地 |

## 引脚定义

所有引脚集中在 `esphome/tds-monitor.yaml` 的 `substitutions` 中，改板型时只需修改这一处。

| 信号 | ESP32-C3 GPIO | 对端 | 配置项 |
| --- | --- | --- | --- |
| TDS 模块 UART TX | **GPIO20**（ESP32 RX） | 模块 TX | `tds_rx_pin` |
| TDS 模块 UART RX | **GPIO21**（ESP32 TX） | 模块 RX | `tds_tx_pin` |
| OLED SCL / SCK | GPIO4 | OLED SCL | `spi_clk_pin` |
| OLED SDA / MOSI | GPIO6 | OLED SDA | `spi_mosi_pin` |
| OLED DC | GPIO3 | OLED DC | `oled_dc_pin` |
| OLED CS | GPIO7 | OLED CS | `oled_cs_pin` |
| OLED RST | GPIO10 | OLED RST | `oled_rst_pin` |
| BOOT 按键 | GPIO9（板载，按下为低） | GND | `key_pin` |
| 板载蓝灯 | GPIO8 | — | `led_pin` |

### 接线要点

1. **UART 必须交叉**：`ESP32 GPIO21(TX) → 模块 RX`，`ESP32 GPIO20(RX) ← 模块 TX`。若误接 TX↔TX、RX↔RX，会表现为 ESP32 持续发帧但 RX 零字节。
2. **共地与供电**：模块 GND 与 ESP32 GND 必须直连；模块 5V 接 5V（勿接 3.3V，以免欠压导致无回包）。
3. **OLED SPI 参数**：本项目所用 SSD1306 屏为 `MODE0` + `1MHz`。ESPHome 默认 `MODE3` + `8MHz` 会导致屏幕不亮，配置中已显式覆盖。
4. **CS 引脚**：若屏幕模块已将 CS 硬接地，可忽略 `oled_cs_pin`；若悬空则保留 GPIO7。
5. **Strapping 引脚**：GPIO8 / GPIO9 为 ESP32-C3 启动相关引脚，编译时会给出 Warning，属正常提示；外接上拉/下拉需谨慎，避免影响启动模式。

## 日志口与烧录口

- ESP32-C3 原生 USB 即 logging/烧录口，配置 `logger.hardware_uart: USB_CDC` 与 `level: NONE`，不占用 GPIO20/21 的 TDS 串口。
- 芯片 ROM 上电时自报的 `ESP-ROM:esp32c3-api1...` 由 Bootloader 固化输出，无法通过应用配置关闭；应用启动后的 USB 口保持零输出。

## 硬件侧排查清单

当 OLED 显示 `--.-` 或模块无响应时，按以下顺序排查：

| 现象 | 常见原因 | 处理 |
| --- | --- | --- |
| OLED 完全不亮 | SPI 模式/速率错误、CS/RST 接错 | 确认 `MODE0` / `1MHz`，核对 CS、RST |
| TX 有波形、RX 零字节 | 模块锁死、供电不足、交叉线断路、未共地 | 仅给 TDS 模块断电 ≥10s 再上电；用万用表核对 GPIO21↔模块RX、GPIO20↔模块TX 与 GND |
| 数值跳变剧烈 | 探头未浸稳、供电纹波大 | 等待稳定，使用 4 次平均窗口 |
|  calibrate 后数值异常 | 标准液浓度/温度输入错误、未单点校准 | 参照 `PROTOCOL.md` 重新下发标准值与温度校准 |

> 协议中 `0x06` 为休眠指令且无软件唤醒命令。若模块疑似进入休眠或校准态锁死，只能断电重启恢复。
