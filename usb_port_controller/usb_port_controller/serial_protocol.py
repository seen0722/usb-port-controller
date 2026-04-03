import time
import serial
from .exceptions import CommandError


def build_packet(cmd: int, data: bytearray) -> bytearray:
    """Build a command packet: 0xAA | length | cmd | data... | checksum"""
    packet = bytearray()
    packet.append(0xAA)
    length = 1 + len(data)
    packet.append(length)
    packet.append(cmd)
    packet.extend(data)

    checksum = length + cmd
    for b in data:
        checksum += b
    packet.append(checksum & 0xFF)
    return packet


def parse_response(data: bytearray) -> dict:
    """Parse a response packet. Returns dict with cmd, status, data.
    Raises CommandError on any protocol error or device error status.
    """
    if len(data) < 5:
        raise CommandError("响应数据太短")

    if data[0] != 0xAA:
        raise CommandError("无效的帧头")

    checksum = 0
    for i in range(1, len(data) - 1):
        checksum += data[i]
    if data[-1] != (checksum & 0xFF):
        raise CommandError("校验和错误")

    cmd = data[2]
    status = data[3]

    if status != 0x00:
        error_map = {
            0x01: "参数错误",
            0x02: "执行失败",
            0xFF: "未知命令",
        }
        error_msg = error_map.get(status, "未知错误(0x{:02X})".format(status))
        raise CommandError("命令执行失败: {}".format(error_msg))

    return {
        "cmd": cmd,
        "status": status,
        "data": data[4:-1],
    }


class SerialConnection:
    """Wraps pyserial with retry logic for the USB hub protocol."""

    CMD_CONTROL_SINGLE = 0x01
    CMD_CONTROL_ALL = 0x02
    CMD_READ_STATUS = 0x03
    CMD_READ_SERIAL = 0x04
    CMD_READ_VERSION = 0x05
    CMD_SET_SERIAL = 0x06

    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 1.0, retries: int = 3):
        self.port = port
        self.baudrate = baudrate
        self.timeout = timeout
        self.retries = retries
        self._serial: serial.Serial | None = None

    @property
    def is_open(self) -> bool:
        return self._serial is not None and self._serial.is_open

    def open(self) -> None:
        try:
            self._serial = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self.timeout,
            )
        except serial.SerialException as e:
            raise ConnectionError(f"Cannot open {self.port}: {e}") from e

    def close(self) -> None:
        if self._serial and self._serial.is_open:
            self._serial.close()
        self._serial = None

    def send_command(self, cmd: int, data: bytearray | None = None) -> dict:
        """Send command with retry. Returns parsed response dict.
        Raises ConnectionError or CommandError.
        """
        if not self.is_open:
            raise ConnectionError("Serial port not open")

        if data is None:
            data = bytearray()

        packet = build_packet(cmd, data)
        last_error: Exception | None = None

        for attempt in range(self.retries):
            try:
                self._serial.write(packet)
                self._serial.flush()
                time.sleep(0.2)
                response = self._serial.read(1024)

                if not response:
                    last_error = CommandError("无响应")
                    if attempt < self.retries - 1:
                        time.sleep(0.5)
                    continue

                return parse_response(bytearray(response))
            except serial.SerialException as e:
                raise ConnectionError(f"Serial write failed: {e}") from e
            except CommandError as e:
                last_error = e
                if attempt < self.retries - 1:
                    time.sleep(0.5)

        raise last_error or CommandError("响应超时")
