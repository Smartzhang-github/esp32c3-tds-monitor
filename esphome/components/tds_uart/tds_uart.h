#pragma once

#include <cstdint>
#include <string>

#include "esphome/core/component.h"
#include "esphome/components/number/number.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/text_sensor/text_sensor.h"
#include "esphome/components/uart/uart.h"

namespace esphome {
namespace tds_uart {

/*
 * Holtek TDS 水质监测模块协议 (TDS Workshop User Guide Rev1.60, P31~P33)
 *
 * 通用帧: 55 Length Command Data... Checksum
 *   Length   = 1(Length)+1(Command)+L(Data)+1(Checksum)
 *   Data     = 先高字节, 后低字节
 *   Checksum = 从帧头累加到 Data 最后一个字节 (低 8 位)
 *
 * 主机命令 (Length=0x07, 数据 4 字节):
 *   0x00 获取产品信息
 *   0x01 读取 TDS 校准信息,  D0=通道(1/2)
 *   0x02 读取 NTC 校准信息,  D0=通道(1/2)
 *   0x03 进入 TDS 校准模式, D0=通道, D1=模式(bit7=0单点,bit6..0=校准点), D2/D3=标准液浓度(uS/cm x10,大端)
 *        例 500ppm=1000uS/cm -> 10000=0x2710 -> 55 07 03 01 01 27 10 SUM
 *   0x04 进入 NTC 校准模式, D0=通道, D1/D2=标准液温度(0.1C,大端), D3=0
 *   0x05 获取电导率与温度,  D0=通道(1/2)  -> 回 0x85
 *   0x06 进入休眠模式
 *
 * 从机回包 (Length=0x0A, 数据 7 字节, 共 11 字节):
 *   0x80 产品信息
 *   0x81 TDS 校准信息: Byte4(rx3)=0未校/1已校, Byte5(rx4)=通道, Byte6(rx5)=模式与点,
 *        Byte7~8(rx6,rx7)=标准液浓度(uS/cm x10,大端), Byte9~10(rx8,rx9)=校准溶液温度(0.1C,大端)
 *   0x82 NTC 校准信息: Byte4(rx3)=0未校/1已校, Byte5(rx4)=通道,
 *        Byte6~7(rx5,rx6)=校准溶液温度(0.1C,大端)
 *   0x83/0x84 校准应答信号: Byte4~10 仅为 Data, 协议未定义通道字节, 不校验通道
 *   0x85 电导率与温度: Byte4(rx3)=通道, Byte5~6(rx4,rx5)=电导率(uS/cm x10,大端),
 *        Byte7~8(rx6,rx7)=温度(0.1C,大端)
 *
 * 会话规则: 严格半双工请求-应答。任一时刻最多只有一条指令在途,
 *   必须收到对应应答(cmd + 通道)或 500ms 超时后, 才允许发送下一条指令。
 *   每通道 250ms 采样一次(CH1/CH2 交替, 总线约 125ms 一帧),
 *   每通道累计 4 次有效样本求平均后发布, 即 1s 刷新一次显示。
 */
class TDSUARTComponent : public Component, public uart::UARTDevice {
 public:
  void set_tds_sensor_1(sensor::Sensor *sensor) { this->tds_sensor_1_ = sensor; }
  void set_tds_sensor_2(sensor::Sensor *sensor) { this->tds_sensor_2_ = sensor; }
  void set_temp_sensor_1(sensor::Sensor *sensor) { this->temp_sensor_1_ = sensor; }
  void set_temp_sensor_2(sensor::Sensor *sensor) { this->temp_sensor_2_ = sensor; }
  void set_status_text_sensor(text_sensor::TextSensor *sensor) { this->status_text_ = sensor; }
  // 芯片内校准信息 -> HA 传感器
  void set_cal_tds_1(sensor::Sensor *sensor) { this->cal_tds_1_ = sensor; }
  void set_cal_tds_2(sensor::Sensor *sensor) { this->cal_tds_2_ = sensor; }
  void set_cal_temp_1(sensor::Sensor *sensor) { this->cal_temp_1_ = sensor; }
  void set_cal_temp_2(sensor::Sensor *sensor) { this->cal_temp_2_ = sensor; }
  void set_cal_state_text_sensor(text_sensor::TextSensor *sensor) { this->cal_state_text_ = sensor; }

  void send_tds_cal(uint8_t channel, float ppm);
  void send_temp_cal(uint8_t channel, float celsius);
  void read_calibration();  // 读取两通道的 TDS/NTC 校准信息
  const std::string &get_status() const { return this->status_; }

  void setup() override;
  void loop() override;
  void dump_config() override;

 protected:
  struct Command {
    uint8_t cmd{0};
    uint8_t d0{0};
    uint8_t d1{0};
    uint8_t d2{0};
    uint8_t d3{0};
    uint8_t ch{0};  // 期望应答通道, 0=不校验
  };

  void transmit_(const Command &c);
  bool enqueue_(const Command &c);
  bool pop_(Command *c);
  void clear_queue_();
  uint8_t expect_reply_(uint8_t cmd);
  void send_query_(uint8_t channel);
  void feed_byte_(uint8_t byte);
  void handle_frame_();
  void set_status_(const std::string &status);
  void publish_cal_state_(const std::string &state);
  void finish_cal_read_();
  void on_cal_ack_();

  sensor::Sensor *tds_sensor_1_{nullptr};
  sensor::Sensor *tds_sensor_2_{nullptr};
  sensor::Sensor *temp_sensor_1_{nullptr};
  sensor::Sensor *temp_sensor_2_{nullptr};
  text_sensor::TextSensor *status_text_{nullptr};

  sensor::Sensor *cal_tds_1_{nullptr};
  sensor::Sensor *cal_tds_2_{nullptr};
  sensor::Sensor *cal_temp_1_{nullptr};
  sensor::Sensor *cal_temp_2_{nullptr};
  text_sensor::TextSensor *cal_state_text_{nullptr};

  uint8_t rx_buffer_[11]{};
  uint8_t rx_index_{0};
  uint32_t rx_last_byte_ms_{0};

  // 严格串行请求-应答引擎
  static const uint8_t CMD_QUEUE_SIZE = 8;
  Command cmd_queue_[CMD_QUEUE_SIZE]{};
  uint8_t cmd_head_{0};
  uint8_t cmd_tail_{0};
  uint8_t inflight_cmd_{0};     // 当前在途指令, 0=空闲(可发下一条)
  uint8_t inflight_ch_{0};      // 当前在途指令期望的应答通道
  uint32_t inflight_tx_ms_{0};  // 发送时刻, 用于 500ms 超时判定
  uint32_t last_sample_ms_[2]{0, 0};  // 各通道最近一次发 0x05 的时刻 (250ms 周期)
  uint8_t next_channel_{1};     // 0x05 轮询交替通道

  // 4 次平均 -> 1s 刷新显示
  static const uint8_t SAMPLES_PER_AVG = 4;
  float sample_sum_tds_[2]{0.0f, 0.0f};
  float sample_sum_temp_[2]{0.0f, 0.0f};
  uint8_t sample_cnt_[2]{0, 0};

  std::string status_{"空闲"};
  bool cal_wait_reply_{false};       // 在途指令为 0x03/0x04 校准指令
  uint8_t cal_pending_channel_{0};   // 校准指令通道, 用于状态文案
  uint32_t cal_post_read_ms_{0};     // 校准应答后延迟复核时间
  uint32_t cal_ack_window_ms_{0};    // 校准应答迟到接收窗口(超时后仍接受 0x83/0x84)
  uint8_t cal_verify_channel_{0};    // 待复核通道, 0=无
  uint8_t cal_verify_kind_{0};       // 待复核类型: 1=TDS(0x81), 2=温度(0x82)
  bool cal_verify_ok_{false};        // 复核结果: 芯片已校准标志

  // 校准读取: 0x01 CH1 -> 0x01 CH2 -> 0x02 CH1 -> 0x02 CH2
  bool cal_read_active_{false};
  uint8_t cal_read_ok_{0};
  uint8_t cal_read_sent_{0};
  bool cal_auto_done_{false};  // 模块就绪后是否已自动读取过一次
};

}  // namespace tds_uart
}  // namespace esphome
