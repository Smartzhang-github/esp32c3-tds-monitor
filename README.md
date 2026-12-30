# ESP32-C3 双路 TDS / 温度监测器（ESPHome）

基于 ESP32-C3 与 Holtek 双通道 TDS 模块的开源水质监测方案，使用自定义 ESPHome 组件通过 UART 解析模块协议，驱动 128×64 SPI OLED 显示，并接入 Home Assistant（HA）。项目不含任何预置 WiFi 密码或云依赖，适合作为二次开发基座。

## 主要功能

- **双通道采集**：CH1 / CH2 电导率换算 TDS（ppm）与 NTC 温度（°C），支持切换显示 EC（µS/cm）。
- **自定义 UART 组件** `tds_uart`：严格半双工请求—应答状态机、单帧在途、500ms 应答超时、半帧重同步、指令队列与通道校验。
- **采样与节流**：每通道 250ms 采样一次，4 次有效样本求平均后 1s 刷新 OLED；HA 每 5s 检查一次，仅数值（0.1 精度）变化时上传。
- **OLED 5 页 UI**：双列主页、CH1 详情、CH2 详情、芯片校准信息、WiFi 信息；自研 BDF 点阵字体与扇形 WiFi 图标；无数据显示 `--.-`。
- **按键交互**：BOOT 单键短按翻页；主页与详情页长按 3s 即时切换 ppm / µS/cm；WiFi 页长按 5s 即时清空 WiFi 并重启。
- **配网与接入**：无预置密码，支持 BLE Improv 配网与 `TDS-Monitor AP` 热点配网；HA 原生 API 集成，实体名称为中文。
- **校准能力**：HA 可下发 CH1/CH2 的 TDS 与温度标准值并执行校准，也可读取芯片内已保存的校准信息。

## 目录结构

```
esp32c3-tds-monitor/              # 仓库根目录
├── LICENSE                        # MIT 许可
├── README.md                      # 本文件
├── docs/
│   ├── HARDWARE.md                # 硬件清单、接线、引脚定义
│   ├── PROTOCOL.md                # 模块 UART 协议与校准流程
│   ├── CUSTOMIZE.md               # 二次开发指南（改引脚/UI/采样/实体/编译）
│   └── preview/                   # 1:1 真实像素 OLED 页面预览图
├── esphome/
│   ├── tds-monitor.yaml           # ESPHome 主配置（入口）
│   ├── components/tds_uart/       # 自定义 UART 组件（Python + C++）
│   ├── fonts/                     # 6x8 / 8x16 BDF 点阵字体
│   └── tools/protocol_selftest.py # 纯 Python 协议帧自检
└── tools/                         # 离线辅助工具（可选，需 Pillow）
    ├── preview_layout.py          # 按固件布局渲染 1:1 / 8x 像素预览
    ├── wifi_icon.py               # 15x12 WiFi 扇形图标点阵
    └── build_case_font.py         # 从厂商例程 LQ12864.c 提取并生成 BDF
```

## 快速开始

### 1. 环境要求

- ESPHome **2026.10+**（`improv_ble` 组件要求；本项目在 **2026.12.1** 上编译验证）。
- ESP32-C3 开发板（原生 USB CDC，如 C3 SuperMini）。
- Python 3 + `esptool`（用于串口烧录）；离线预览工具另需 `Pillow`。

### 2. 编译与烧录

```bash
# 校验配置
esphome config esphome/tds-monitor.yaml

# 编译 factory 固件
esphome compile esphome/tds-monitor.yaml

# 通过 USB 串口烧录（把 <PORT> 替换为实际端口，如 Windows 的 COM3 或 Linux 的 /dev/ttyACM0）
esphome upload esphome/tds-monitor.yaml --device <PORT>

# 或使用 esptool 直接烧录 factory.bin
python -m esptool --port <PORT> --baud 460800 write_flash 0x0 \
  esphome/.esphome/build/tds-monitor/build/firmware.factory.bin
```

若使用 Docker：

```bash
docker run --rm -v "$PWD":/config ghcr.io/esphome/esphome \
  compile esphome/tds-monitor.yaml
```

### 3. 配网与 HA 接入

1. 上电后未连 WiFi 时，板载蓝灯 200ms 快闪；连上后熄灭。
2. 手机可通过蓝牙发现 `TDS-Monitor` 并使用 Improv 配网，或连接 `TDS-Monitor AP` 热点完成 captive portal 配网（无密码）。
3. 在 Home Assistant 中通过 ESPHome 集成添加设备（API 自动发现或手动填写设备 IP），即可看到中文命名的实体。

### 4. 协议自检（无需硬件）

```bash
python esphome/tools/protocol_selftest.py
```

该脚本核对查询帧、TDS / NTC 校准帧、校准信息读取帧及 `0x85` 数据解析与单位换算。

## 按键与页面

| 页面 | 内容 | 短按 | 长按（到时即动作） |
| --- | --- | --- | --- |
| 1 | CH1 / CH2 双列 TDS 与温度 | 翻到下一页 | 3s 切换 ppm / µS/cm |
| 2 | CH1 详情（大字数值居中） | 翻到下一页 | 3s 切换 ppm / µS/cm |
| 3 | CH2 详情（大字数值居中） | 翻到下一页 | 3s 切换 ppm / µS/cm |
| 4 | 芯片内 TDS / 温度校准信息 | 翻到下一页 | 无（进入本页自动读取） |
| 5 | WiFi SSID / RSSI / IP | 翻回第 1 页 | 5s 清空 WiFi 并重启 |

1:1 真实像素预览见 `docs/preview/`（含 ppm 与 EC 两种单位状态）。

## 数据流

```
TDS 模块 ──UART 9600 8N1──> tds_uart 组件
                              ├─ 每通道 250ms 发 0x05（CH1/CH2 交替）
                              ├─ 严格单帧在途；500ms 无应答则超时放行
                              ├─ 每通道累计 4 次有效 0x85 求平均
                              └─ 1s 发布到 disp_* 内部实体
                                   ├─> OLED（update_interval: 1000ms）
                                   └─> 5s interval 比较 0.1 精度
                                         └─> 变化时 publish 到 HA 实体
```

USB 口仅用于烧录与调试，配置为 `logger.level: NONE`，应用运行期间不输出日志，避免干扰抓包；TDS 总线仅发送纯十六进制指令帧。

## 二次开发

按目标快速定位：

- 更换 ESP32 引脚或 OLED 型号 → [`docs/HARDWARE.md`](docs/HARDWARE.md)、[`docs/CUSTOMIZE.md#1-修改引脚与硬件参数`](docs/CUSTOMIZE.md)
- 调整页面布局、字体、WiFi 图标、摄氏度符号 → [`docs/CUSTOMIZE.md#2-修改-oled-界面`](docs/CUSTOMIZE.md)
- 修改采样频率、平均次数、HA 上传节流 → [`docs/CUSTOMIZE.md#3-调整采样平均与上传节奏`](docs/CUSTOMIZE.md)
- 扩展协议指令、新增 HA 实体或校准逻辑 → [`docs/CUSTOMIZE.md#4-扩展-tds_uart-组件`](docs/CUSTOMIZE.md)
- 校准操作与协议细节 → [`docs/PROTOCOL.md`](docs/PROTOCOL.md)
- 离线预览 UI → [`tools/README.md`](tools/README.md)

## 已知事项

- 校准信息回包 `0x81` / `0x82` 的字段编号在协议文档正文与示例之间存在差异；当前实现按 Rev1.60 正文字段解析（详见 `docs/PROTOCOL.md`），不同批次模块建议实机抓包确认后再用于生产校准。
- ESPHome 2026.12.1 不支持在实体上自定义 `object_id`；修改中文 `name` 会导致 HA 的 `entity_id` 重新生成，已有仪表盘或自动化需同步更新。
- OLED 的 SPI 模式须为 `MODE0` / `1MHz`（龙丘 LQ12864 类 SSD1306 模块）；若使用其他屏，请按模块资料调整 `spi_mode` 与 `data_rate`。

## 许可

[MIT](LICENSE) — 允许商用、修改与再分发，需保留版权声明。硬件原理图与厂商协议文档版权归各自所有者所有，本仓库不包含第三方 PDF 或字模源文件。
