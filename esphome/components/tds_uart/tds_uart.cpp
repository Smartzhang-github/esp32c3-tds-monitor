#include "tds_uart.h"

#include <algorithm>
#include <cmath>

#include "esphome/core/hal.h"

namespace esphome {
namespace tds_uart {

static const uint32_t REPLY_TIMEOUT_MS = 500;        // 每条指令等待对应应答的超时
static const uint32_t QUERY_PER_CHANNEL_MS = 250;    // 每通道采样间隔 (CH1/CH2 交替)
static const uint32_t RX_STALE_TIMEOUT_MS = 80;      // 半帧超时, 重新同步 0x55 (11字节@9600约11.5ms)
static const uint32_t CAL_POST_READ_MS = 300;        // 校准应答后延迟复核时间

void TDSUARTComponent::setup() {
  this->set_status_("等待测量数据");
  const uint32_t now = millis();
  this->last_sample_ms_[0] = now - QUERY_PER_CHANNEL_MS;
  this->last_sample_ms_[1] = now - QUERY_PER_CHANNEL_MS;
  this->cal_auto_done_ = false;
  this->publish_cal_state_("等待模块就绪");
}

void TDSUARTComponent::dump_config() {}

void TDSUARTComponent::set_status_(const std::string &status) {
  this->status_ = status;
  if (this->status_text_ != nullptr)
    this->status_text_->publish_state(status);
}

void TDSUARTComponent::publish_cal_state_(const std::string &state) {
  if (this->cal_state_text_ != nullptr)
    this->cal_state_text_->publish_state(state);
}

uint8_t TDSUARTComponent::expect_reply_(uint8_t cmd) {
  switch (cmd) {
    case 0x00:
      return 0x80;
    case 0x01:
      return 0x81;
    case 0x02:
      return 0x82;
    case 0x03:
      return 0x83;
    case 0x04:
      return 0x84;
    case 0x05:
      return 0x85;
    default:
      return 0;
  }
}

bool TDSUARTComponent::enqueue_(const Command &c) {
  if (static_cast<uint8_t>(this->cmd_tail_ + 1) == this->cmd_head_)
    return false;  // 队列满
  this->cmd_queue_[this->cmd_tail_] = c;
  this->cmd_tail_++;
  return true;
}

bool TDSUARTComponent::pop_(Command *c) {
  if (this->cmd_head_ == this->cmd_tail_)
    return false;
  *c = this->cmd_queue_[this->cmd_head_];
  this->cmd_head_++;
  return true;
}

void TDSUARTComponent::clear_queue_() {
  this->cmd_head_ = 0;
  this->cmd_tail_ = 0;
}

void TDSUARTComponent::transmit_(const Command &c) {
  uint8_t frame[8] = {0x55, 0x07, c.cmd, c.d0, c.d1, c.d2, c.d3, 0x00};
  uint8_t sum = 0;
  for (uint8_t i = 0; i < 7; i++)
    sum = static_cast<uint8_t>(sum + frame[i]);
  frame[7] = sum;

  const uint32_t now = millis();
  this->inflight_cmd_ = c.cmd;
  this->inflight_ch_ = c.ch;
  this->inflight_tx_ms_ = now;
  this->rx_index_ = 0;  // 丢弃可能残留的半帧

  if (c.cmd == 0x03 || c.cmd == 0x04) {
    this->cal_wait_reply_ = true;
    this->cal_pending_channel_ = c.ch;
  }

  this->write_array(frame, sizeof(frame));
}

void TDSUARTComponent::send_query_(uint8_t channel) {
  Command c{0x05, channel, 0x00, 0x00, 0x00, channel};
  this->transmit_(c);
}

void TDSUARTComponent::send_tds_cal(uint8_t channel, float ppm) {
  if (channel != 1 && channel != 2)
    return;
  ppm = std::max(0.0f, std::min(ppm, 3000.0f));
  // 协议: 标准液浓度 = uS/cm x10, 500ppm = 1000uS/cm -> 10000 = 0x2710
  // ppm -> uS/cm 乘 2, 再乘 10 => ppm * 20
  const uint16_t value = static_cast<uint16_t>(ppm * 20.0f + 0.5f);
  // D1 = 0x01: bit7=0 单点模式, bit6..0=1 校准点
  Command c{0x03, channel, 0x01, static_cast<uint8_t>(value >> 8), static_cast<uint8_t>(value & 0xFF), channel};
  this->clear_queue_();
  this->cal_read_active_ = false;
  this->cal_wait_reply_ = false;
  this->cal_post_read_ms_ = 0;
  this->cal_ack_window_ms_ = 0;
  this->cal_verify_channel_ = channel;
  this->cal_verify_kind_ = 1;
  this->cal_verify_ok_ = false;
  this->enqueue_(c);  // 若当前有在途帧, 等其应答/超时后再发
  this->set_status_("CH" + std::to_string(channel) + " TDS 校准已发送");
}

void TDSUARTComponent::send_temp_cal(uint8_t channel, float celsius) {
  if (channel != 1 && channel != 2)
    return;
  celsius = std::max(0.0f, std::min(celsius, 99.0f));
  const uint16_t value = static_cast<uint16_t>(celsius * 10.0f + 0.5f);
  // 55 07 04 CH T_H T_L 00 SUM   (D1/D2 = 标准液温度 x10, 大端)
  Command c{0x04, channel, static_cast<uint8_t>(value >> 8), static_cast<uint8_t>(value & 0xFF), 0x00, channel};
  this->clear_queue_();
  this->cal_read_active_ = false;
  this->cal_wait_reply_ = false;
  this->cal_post_read_ms_ = 0;
  this->cal_ack_window_ms_ = 0;
  this->cal_verify_channel_ = channel;
  this->cal_verify_kind_ = 2;
  this->cal_verify_ok_ = false;
  this->enqueue_(c);  // 若当前有在途帧, 等其应答/超时后再发
  this->set_status_("CH" + std::to_string(channel) + " 温度校准已发送");
}

void TDSUARTComponent::read_calibration() {
  // 严格串行: 0x01 CH1 -> 0x01 CH2 -> 0x02 CH1 -> 0x02 CH2
  // 每条必须等到对应 cmd+channel 的应答或 500ms 超时后, 才发下一条
  this->cal_auto_done_ = true;
  this->cal_post_read_ms_ = 0;
  this->cal_wait_reply_ = false;
  this->clear_queue_();
  this->cal_read_active_ = true;
  this->cal_read_ok_ = 0;
  this->enqueue_(Command{0x01, 1, 0x00, 0x00, 0x00, 1});
  this->enqueue_(Command{0x01, 2, 0x00, 0x00, 0x00, 2});
  this->enqueue_(Command{0x02, 1, 0x00, 0x00, 0x00, 1});
  this->enqueue_(Command{0x02, 2, 0x00, 0x00, 0x00, 2});
  this->publish_cal_state_("读取中 0/4");
}

void TDSUARTComponent::finish_cal_read_() {
  this->cal_read_active_ = false;
  const char *msg = this->cal_read_ok_ == 4 ? "读取完成 4/4" : "读取部分完成";
  this->publish_cal_state_(std::string(msg) + " (" + std::to_string(this->cal_read_ok_) + "/4)");

  if (this->cal_verify_channel_ != 0) {
    const std::string ch = "CH" + std::to_string(this->cal_verify_channel_);
    const std::string kind = this->cal_verify_kind_ == 1 ? " TDS" : " 温度";
    this->set_status_(ch + kind + (this->cal_verify_ok_ ? " 校准成功" : " 校准未完成"));
    this->cal_verify_channel_ = 0;
    this->cal_verify_kind_ = 0;
    this->cal_verify_ok_ = false;
  }
}

void TDSUARTComponent::on_cal_ack_() {
  this->cal_wait_reply_ = false;
  this->cal_ack_window_ms_ = 0;
  this->set_status_("CH" + std::to_string(this->cal_pending_channel_) + " 校准完成, 复核中...");
  if (this->cal_post_read_ms_ == 0)
    this->cal_post_read_ms_ = millis() + CAL_POST_READ_MS;
}

void TDSUARTComponent::feed_byte_(uint8_t byte) {
  if (this->rx_index_ == 0) {
    if (byte != 0x55)
      return;
  }
  this->rx_last_byte_ms_ = millis();
  if (this->rx_index_ < 11)
    this->rx_buffer_[this->rx_index_++] = byte;
  if (this->rx_index_ >= 11) {
    this->handle_frame_();
    this->rx_index_ = 0;
  }
}

void TDSUARTComponent::handle_frame_() {
  uint8_t sum = 0;
  for (uint8_t i = 0; i < 10; i++)
    sum = static_cast<uint8_t>(sum + this->rx_buffer_[i]);
  if (this->rx_buffer_[0] != 0x55 || this->rx_buffer_[1] != 0x0A || sum != this->rx_buffer_[10])
    return;

  const uint8_t cmd = this->rx_buffer_[2];
  const uint32_t now = millis();

  // 迟到的 0x83/0x84 校准应答: 500ms 超时后 1200ms 内仍接受, 不解除当前在途帧
  if ((cmd == 0x83 || cmd == 0x84) && this->cal_ack_window_ms_ != 0 &&
      now <= this->cal_ack_window_ms_) {
    this->on_cal_ack_();
    return;
  }

  const uint8_t expect = this->inflight_cmd_ != 0 ? this->expect_reply_(this->inflight_cmd_) : 0;
  bool match = (expect != 0 && cmd == expect);

  // 校验应答通道: 0x85 在 Byte4(rx3), 0x81/0x82 在 Byte5(rx4);
  // 0x83/0x84 协议未定义通道字节, 不做通道校验
  uint8_t rx_ch = 0;
  bool check_ch = false;
  if (cmd == 0x85) {
    rx_ch = this->rx_buffer_[3];
    check_ch = true;
  } else if (cmd == 0x81 || cmd == 0x82) {
    rx_ch = this->rx_buffer_[4];
    check_ch = true;
  }
  if (match && check_ch && this->inflight_ch_ != 0 && rx_ch != this->inflight_ch_)
    match = false;

  if (!match)
    return;

  // 应答匹配: 解除在途锁定, 允许发下一条指令
  this->inflight_cmd_ = 0;
  this->inflight_ch_ = 0;

  if (cmd == 0x85) {
    // Rev1.60 P33: Byte4=通道, Byte5~6=电导率(uS/cm x10,大端), Byte7~8=温度(0.1C,大端)
    if (rx_ch != 1 && rx_ch != 2)
      return;
    const uint16_t ec_raw = static_cast<uint16_t>(this->rx_buffer_[4]) << 8 | this->rx_buffer_[5];
    const uint16_t t_raw = static_cast<uint16_t>(this->rx_buffer_[6]) << 8 | this->rx_buffer_[7];
    const float ppm = std::max(0.0f, std::min(ec_raw / 20.0f, 3000.0f));
    const float temp = std::max(0.0f, std::min(t_raw / 10.0f, 99.0f));

    // 每通道累计 4 次有效样本求平均 (250ms x 4 = 1s 刷新显示)
    const uint8_t idx = rx_ch - 1;
    this->sample_sum_tds_[idx] += ppm;
    this->sample_sum_temp_[idx] += temp;
    this->sample_cnt_[idx]++;
    if (this->sample_cnt_[idx] >= SAMPLES_PER_AVG) {
      const float avg_tds = this->sample_sum_tds_[idx] / this->sample_cnt_[idx];
      const float avg_temp = this->sample_sum_temp_[idx] / this->sample_cnt_[idx];
      this->sample_sum_tds_[idx] = 0.0f;
      this->sample_sum_temp_[idx] = 0.0f;
      this->sample_cnt_[idx] = 0;
      sensor::Sensor *tds = rx_ch == 1 ? this->tds_sensor_1_ : this->tds_sensor_2_;
      sensor::Sensor *ntc = rx_ch == 1 ? this->temp_sensor_1_ : this->temp_sensor_2_;
      if (tds != nullptr)
        tds->publish_state(avg_tds);
      if (ntc != nullptr)
        ntc->publish_state(avg_temp);
    }
    // 模块已就绪: 开机后自动读取一次校准信息
    if (!this->cal_auto_done_) {
      this->cal_auto_done_ = true;
      this->read_calibration();
    }
  } else if (cmd == 0x81 || cmd == 0x82) {
    // Rev1.60 P32: Byte4=是否已校准(0/1), Byte5=通道
    const uint8_t calibrated = this->rx_buffer_[3];
    if (cmd == 0x81) {
      // Byte6=模式与校准点, Byte7~8=标准液浓度(uS/cm x10,大端), Byte9~10=校准溶液温度(0.1C,大端)
      const uint16_t ec_raw = static_cast<uint16_t>(this->rx_buffer_[6]) << 8 | this->rx_buffer_[7];
      const float ppm = ec_raw / 20.0f;
      sensor::Sensor *s = rx_ch == 1 ? this->cal_tds_1_ : this->cal_tds_2_;
      if (s != nullptr)
        s->publish_state(calibrated == 1 ? ppm : NAN);
    } else {
      // Byte6~7=校准溶液温度(0.1C,大端)
      const uint16_t t_raw = static_cast<uint16_t>(this->rx_buffer_[5]) << 8 | this->rx_buffer_[6];
      sensor::Sensor *s = rx_ch == 1 ? this->cal_temp_1_ : this->cal_temp_2_;
      if (s != nullptr)
        s->publish_state(calibrated == 1 ? t_raw / 10.0f : NAN);
    }

    if (this->cal_verify_channel_ == rx_ch &&
        ((this->cal_verify_kind_ == 1 && cmd == 0x81) ||
         (this->cal_verify_kind_ == 2 && cmd == 0x82)) &&
        calibrated == 1) {
      this->cal_verify_ok_ = true;
    }

    if (this->cal_read_active_) {
      this->cal_read_ok_++;
      this->publish_cal_state_("读取中 " + std::to_string(this->cal_read_ok_) + "/4");
    }
  } else if (cmd == 0x83 || cmd == 0x84) {
    // 校准应答信号: 协议未定义通道字节, 仅凭 cmd 匹配并启动 300ms 后复核
    this->on_cal_ack_();
  }
}

void TDSUARTComponent::loop() {
  const uint32_t now = millis();

  // 半帧超时重同步: 丢弃残缺字节, 重新从 0x55 找帧头
  if (this->rx_index_ > 0 && now - this->rx_last_byte_ms_ > RX_STALE_TIMEOUT_MS)
    this->rx_index_ = 0;

  const size_t count = this->available();
  for (size_t i = 0; i < count; i++) {
    uint8_t byte = 0;
    if (this->read_byte(&byte))
      this->feed_byte_(byte);
  }

  // 500ms 应答超时: 只有在超时后才允许发送下一条指令
  if (this->inflight_cmd_ != 0 && now - this->inflight_tx_ms_ >= REPLY_TIMEOUT_MS) {
    this->inflight_cmd_ = 0;
    this->inflight_ch_ = 0;
    if (this->cal_wait_reply_) {
      this->cal_wait_reply_ = false;
      // 校准可能已执行但应答迟到/丢失: 保留 1200ms 迟到窗口并立即启动复核
      this->cal_ack_window_ms_ = now + 1200;
      this->set_status_("CH" + std::to_string(this->cal_pending_channel_) + " 校准指令已发送, 复核中...");
      this->cal_post_read_ms_ = now + CAL_POST_READ_MS;
    }
  }
  if (this->cal_ack_window_ms_ != 0 && now > this->cal_ack_window_ms_)
    this->cal_ack_window_ms_ = 0;

  if (this->cal_post_read_ms_ != 0 && now >= this->cal_post_read_ms_) {
    this->cal_post_read_ms_ = 0;
    this->read_calibration();
  }

  // 在途期间绝不发新指令
  if (this->inflight_cmd_ != 0)
    return;

  // 队列中的指令优先 (主动校准 / 校准信息读取), 逐条串行发送
  Command next{};
  if (this->pop_(&next)) {
    this->transmit_(next);
    return;
  }

  if (this->cal_read_active_)
    this->finish_cal_read_();

  // 常规测量轮询: 每通道 250ms 采样一次, 严格等上一条应答(或超时)后再发下一条
  if (this->cal_post_read_ms_ == 0) {
    const uint8_t ch = this->next_channel_;
    const uint8_t idx = ch - 1;
    if (now - this->last_sample_ms_[idx] >= QUERY_PER_CHANNEL_MS) {
      this->last_sample_ms_[idx] = now;
      this->send_query_(ch);
      this->next_channel_ = ch == 1 ? 2 : 1;
    }
  }
}

}  // namespace tds_uart
}  // namespace esphome
