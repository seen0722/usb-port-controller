import pytest
from usb_port_controller.serial_protocol import build_packet, parse_response
from usb_port_controller.exceptions import CommandError


class TestBuildPacket:
    def test_single_port_on(self):
        # CMD_CONTROL_SINGLE=0x01, port=3, on=0x01
        packet = build_packet(0x01, bytearray([0x03, 0x01]))
        assert packet[0] == 0xAA  # header
        assert packet[1] == 3     # length = 1 (cmd) + 2 (data)
        assert packet[2] == 0x01  # cmd
        assert packet[3] == 0x03  # port
        assert packet[4] == 0x01  # on
        # checksum = 3 + 1 + 3 + 1 = 8
        assert packet[5] == 0x08

    def test_all_ports_off(self):
        # CMD_CONTROL_ALL=0x02, off=0x00
        packet = build_packet(0x02, bytearray([0x00]))
        assert packet[0] == 0xAA
        assert packet[1] == 2     # length = 1 (cmd) + 1 (data)
        assert packet[2] == 0x02  # cmd
        assert packet[3] == 0x00  # off
        # checksum = 2 + 2 + 0 = 4
        assert packet[4] == 0x04

    def test_read_status(self):
        packet = build_packet(0x03, bytearray([0xFF]))
        assert packet[0] == 0xAA
        assert packet[1] == 2
        assert packet[2] == 0x03
        assert packet[3] == 0xFF
        # checksum = (2 + 3 + 255) & 0xFF = 260 & 0xFF = 4
        assert packet[4] == 0x04

    def test_no_data(self):
        packet = build_packet(0x05, bytearray())
        assert packet[0] == 0xAA
        assert packet[1] == 1     # length = 1 (cmd only)
        assert packet[2] == 0x05
        # checksum = 1 + 5 = 6
        assert packet[3] == 0x06

    def test_checksum_wraps_at_0xff(self):
        packet = build_packet(0xFF, bytearray([0xFF]))
        # length=2, checksum = (2 + 0xFF + 0xFF) & 0xFF = 0x200 & 0xFF = 0x00
        assert packet[-1] == 0x00


class TestParseResponse:
    def test_valid_status_response(self):
        data = bytearray([0xAA, 0x03, 0x03, 0x00, 0x3F])
        checksum = (0x03 + 0x03 + 0x00 + 0x3F) & 0xFF
        data.append(checksum)
        result = parse_response(data)
        assert result["cmd"] == 0x03
        assert result["status"] == 0x00
        assert result["data"] == bytearray([0x3F])

    def test_error_status(self):
        data = bytearray([0xAA, 0x02, 0x01, 0x01])
        checksum = (0x02 + 0x01 + 0x01) & 0xFF
        data.append(checksum)
        with pytest.raises(CommandError, match="参数错误"):
            parse_response(data)

    def test_invalid_header(self):
        data = bytearray([0xBB, 0x02, 0x03, 0x00, 0x05])
        with pytest.raises(CommandError, match="帧头"):
            parse_response(data)

    def test_bad_checksum(self):
        data = bytearray([0xAA, 0x02, 0x03, 0x00, 0xFF])
        with pytest.raises(CommandError, match="校验和"):
            parse_response(data)

    def test_too_short(self):
        data = bytearray([0xAA, 0x01, 0x03])
        with pytest.raises(CommandError, match="太短"):
            parse_response(data)

    def test_unknown_error_code(self):
        data = bytearray([0xAA, 0x02, 0x01, 0x10])
        checksum = (0x02 + 0x01 + 0x10) & 0xFF
        data.append(checksum)
        with pytest.raises(CommandError, match="0x10"):
            parse_response(data)
