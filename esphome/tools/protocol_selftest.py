"""纯 Python 自检：按 TDS_DISP-3195 参考工程核对 ESPHome 组件生成的报文。

运行: python tools/protocol_selftest.py
"""

HEADER = 0x55
TX_LEN = 0x07
RX_LEN = 0x0A


def tx_frame(cmd, d0, d1, d2, d3):
    frame = [HEADER, TX_LEN, cmd, d0, d1, d2, d3]
    frame.append(sum(frame) & 0xFF)
    return frame


def parse_rx(frame):
    assert frame[0] == HEADER and frame[1] == RX_LEN
    assert sum(frame[:10]) & 0xFF == frame[10]
    cmd, ch = frame[2], frame[3]
    if cmd == 0x85:
        ec = frame[4] << 8 | frame[5]
        temp = frame[6] << 8 | frame[7]
        return cmd, ch, min(3000.0, max(0.0, ec / 20.0)), min(99.0, max(0.0, temp / 10.0))
    return cmd, ch, None, None


# 查询: 55 07 05 CH 00 00 00 SUM
query1 = tx_frame(0x05, 1, 0, 0, 0)
assert query1[:7] == [0x55, 0x07, 0x05, 0x01, 0x00, 0x00, 0x00]
assert query1[7] == 0x62

# TDS 校准 500ppm: 按协议截图 0x81 = uS/cm x10, 500ppm=1000uS/cm -> 10000(0x2710)
# 帧: 55 07 03 01 01 27 10 SUM
v = 500 * 2 * 10
cal_tds = tx_frame(0x03, 1, 0x01, v >> 8, v & 0xFF)
assert cal_tds == [0x55, 0x07, 0x03, 0x01, 0x01, 0x27, 0x10, 0x98], cal_tds

# NTC 温度校准 25.7℃: 25.7*10=257=0x0101 -> 55 07 04 CH 01 01 00 SUM
v = int(25.7 * 10 + 0.5)
cal_temp = tx_frame(0x04, 1, v >> 8, v & 0xFF, 0x00)
assert cal_temp == [0x55, 0x07, 0x04, 0x01, 0x01, 0x01, 0x00, 0x63], cal_temp

# 回包: CH1 EC 原始 2468(=123.4ppm), 温度原始 253(=25.3℃)
payload = [HEADER, RX_LEN, 0x85, 0x01, 2468 >> 8, 2468 & 0xFF, 253 >> 8, 253 & 0xFF, 0, 0]
payload.append(sum(payload) & 0xFF)
cmd, ch, ppm, temp = parse_rx(payload)
assert (cmd, ch, ppm, temp) == (0x85, 1, 123.4, 25.3), (cmd, ch, ppm, temp)

# 实机回包样本(交叉接线修复后抓到): 温度 Byte7-8 双字节, EC=0
sample = [0x55, 0x0A, 0x85, 0x01, 0x00, 0x00, 0x00, 0xB4, 0x00, 0x00]
assert sum(sample) & 0xFF == 0x99
_, _, s_ppm, s_temp = parse_rx(sample + [0x99])
assert (s_ppm, s_temp) == (0.0, 18.0), (s_ppm, s_temp)

# 校准信息读取帧: 0x01=读TDS校准, 0x02=读NTC校准
read_tds = tx_frame(0x01, 1, 0, 0, 0)
assert read_tds == [0x55, 0x07, 0x01, 0x01, 0x00, 0x00, 0x00, 0x5E], read_tds
read_ntc = tx_frame(0x02, 2, 0, 0, 0)
assert read_ntc == [0x55, 0x07, 0x02, 0x02, 0x00, 0x00, 0x00, 0x60], read_ntc

# 官方协议 V1.60 P32 校准回包字段(索引从0计):
#   Byte4(idx3)=已校准, Byte5(idx4)=通道, Byte6(idx5)=模式;
#   0x81: Byte7-8(idx6,7)=浓度(uS/cm x10), Byte9-10(idx8,9)=溶液温度
#   0x82: Byte6-7(idx5,6)=校准温度(C x10)  <-- 注意不是 idx6,7
# 0x81 CH2: 已校=1, 通道=2, 浓度=0x2710=10000 -> 500ppm, 溶液温度=0x0101=25.7C
r81 = [0x55, 0x0A, 0x81, 0x01, 0x02, 0x01, 0x27, 0x10, 0x01, 0x01]
r81.append(sum(r81) & 0xFF)
assert len(r81) == 11 and r81[4] == 2  # 通道在 Byte5
assert (r81[6] << 8 | r81[7]) / 20.0 == 500.0
assert (r81[8] << 8 | r81[9]) / 10.0 == 25.7
# 0x82 CH2: 温度=0x0101=25.7C 在 Byte6-7(idx5,6)
r82 = [0x55, 0x0A, 0x82, 0x01, 0x02, 0x01, 0x01, 0x00, 0x00, 0x00]
r82.append(sum(r82) & 0xFF)
assert len(r82) == 11 and r82[4] == 2
assert (r82[5] << 8 | r82[6]) / 10.0 == 25.7

# 单位换算: 1ppm = 2uS/cm
assert abs(ppm * 2 - 246.8) < 1e-6

print("协议自检通过：查询帧 / TDS 校准帧 / NTC 校准帧 / 校准信息读取帧 / 数据解析 / ppm-uS 换算")
