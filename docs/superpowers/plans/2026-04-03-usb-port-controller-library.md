# USB Port Controller Library Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor USBPortController_py_cli into an installable Python package with programmatic API, then integrate as serial backend in smoke-test-ai.

**Architecture:** Two-layer package: `serial_protocol.py` handles frame build/parse/retry, `controller.py` provides the public API (`UsbPortController`). CLI preserved in `cli/repl.py`. smoke-test-ai gets a thin adapter (`usb_power_serial.py`) with lazy connection and backend selection in orchestrator + CLI.

**Tech Stack:** Python 3.8+, pyserial, pyproject.toml (hatchling)

---

## Task 1: Package scaffold and serial protocol layer

**Files:**
- Create: `usb_port_controller/pyproject.toml`
- Create: `usb_port_controller/usb_port_controller/__init__.py`
- Create: `usb_port_controller/usb_port_controller/exceptions.py`
- Create: `usb_port_controller/usb_port_controller/serial_protocol.py`
- Create: `usb_port_controller/tests/test_serial_protocol.py`

- [ ] **Step 1: Create package directory structure**

```bash
cd "/Users/chenzeming/linux_python源码/USBPortController_py_cli"
mkdir -p usb_port_controller/usb_port_controller/cli
mkdir -p usb_port_controller/tests
```

- [ ] **Step 2: Create pyproject.toml**

Create `usb_port_controller/pyproject.toml`:

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "usb-port-controller"
version = "0.1.0"
description = "Python API and CLI for serial USB hub port controller"
requires-python = ">=3.8"
dependencies = ["pyserial>=3.5"]

[project.scripts]
usb-port-controller = "usb_port_controller.cli:main"

[project.optional-dependencies]
dev = ["pytest>=7.0"]
```

- [ ] **Step 3: Create exceptions module**

Create `usb_port_controller/usb_port_controller/exceptions.py`:

```python
class CommandError(Exception):
    """Device returned error status or response timed out after retries."""
    pass
```

- [ ] **Step 4: Write failing tests for serial protocol**

Create `usb_port_controller/tests/test_serial_protocol.py`:

```python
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
        # Use data that forces checksum overflow
        packet = build_packet(0xFF, bytearray([0xFF]))
        # length=2, checksum = (2 + 0xFF + 0xFF) & 0xFF = 0x200 & 0xFF = 0x00
        assert packet[-1] == 0x00


class TestParseResponse:
    def test_valid_status_response(self):
        # Simplified: AA 03 03 00 3F checksum
        # 3F = 0b00111111 = ports 1-6 all on
        data = bytearray([0xAA, 0x03, 0x03, 0x00, 0x3F])
        checksum = (0x03 + 0x03 + 0x00 + 0x3F) & 0xFF
        data.append(checksum)
        result = parse_response(data)
        assert result["cmd"] == 0x03
        assert result["status"] == 0x00
        assert result["data"] == bytearray([0x3F])

    def test_error_status(self):
        # status = 0x01 (parameter error)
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
        data = bytearray([0xAA, 0x02, 0x03, 0x00, 0xFF])  # wrong checksum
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
```

- [ ] **Step 5: Run tests to verify they fail**

```bash
cd "/Users/chenzeming/linux_python源码/USBPortController_py_cli/usb_port_controller"
pip install -e ".[dev]"
pytest tests/test_serial_protocol.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'usb_port_controller.serial_protocol'`

- [ ] **Step 6: Implement serial_protocol.py**

Create `usb_port_controller/usb_port_controller/serial_protocol.py`:

```python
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

    # Command constants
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
```

- [ ] **Step 7: Create __init__.py with empty export placeholder**

Create `usb_port_controller/usb_port_controller/__init__.py`:

```python
from .controller import UsbPortController
from .exceptions import CommandError

__all__ = ["UsbPortController", "CommandError"]
```

This will fail until Task 2 creates `controller.py`, but `serial_protocol` tests import directly and won't hit this.

- [ ] **Step 8: Run tests to verify they pass**

```bash
cd "/Users/chenzeming/linux_python源码/USBPortController_py_cli/usb_port_controller"
pytest tests/test_serial_protocol.py -v
```

Expected: All 11 tests PASS.

- [ ] **Step 9: Commit**

```bash
git add usb_port_controller/
git commit -m "feat: add usb-port-controller package scaffold and serial protocol layer

Extract binary protocol (build_packet, parse_response, SerialConnection)
from existing serial_controller.py into a proper package structure with
full test coverage."
```

---

## Task 2: UsbPortController public API

**Files:**
- Create: `usb_port_controller/usb_port_controller/controller.py`
- Create: `usb_port_controller/tests/test_controller.py`

- [ ] **Step 1: Write failing tests for controller**

Create `usb_port_controller/tests/test_controller.py`:

```python
import pytest
from unittest.mock import MagicMock, patch
from usb_port_controller import UsbPortController, CommandError


class TestUsbPortControllerConnect:
    def test_connect_opens_serial(self):
        with patch("usb_port_controller.controller.SerialConnection") as MockConn:
            ctrl = UsbPortController("/dev/ttyUSB0")
            ctrl.connect()
            MockConn.assert_called_once_with(
                port="/dev/ttyUSB0", baudrate=115200, timeout=1.0, retries=3
            )
            MockConn.return_value.open.assert_called_once()

    def test_disconnect_closes_serial(self):
        with patch("usb_port_controller.controller.SerialConnection") as MockConn:
            ctrl = UsbPortController("/dev/ttyUSB0")
            ctrl.connect()
            ctrl.disconnect()
            MockConn.return_value.close.assert_called_once()

    def test_disconnect_when_not_connected(self):
        ctrl = UsbPortController("/dev/ttyUSB0")
        ctrl.disconnect()  # should not raise

    def test_is_connected(self):
        with patch("usb_port_controller.controller.SerialConnection") as MockConn:
            ctrl = UsbPortController("/dev/ttyUSB0")
            assert ctrl.is_connected is False
            ctrl.connect()
            MockConn.return_value.is_open = True
            assert ctrl.is_connected is True

    def test_context_manager(self):
        with patch("usb_port_controller.controller.SerialConnection") as MockConn:
            MockConn.return_value.is_open = True
            with UsbPortController("/dev/ttyUSB0") as ctrl:
                assert ctrl.is_connected is True
            MockConn.return_value.close.assert_called_once()


class TestUsbPortControllerPorts:
    @pytest.fixture
    def ctrl(self):
        with patch("usb_port_controller.controller.SerialConnection") as MockConn:
            mock_conn = MockConn.return_value
            mock_conn.is_open = True
            mock_conn.send_command.return_value = {"cmd": 0x01, "status": 0x00, "data": bytearray()}
            c = UsbPortController("/dev/ttyUSB0")
            c.connect()
            yield c, mock_conn

    def test_port_on(self, ctrl):
        c, mock_conn = ctrl
        c.port_on(3)
        mock_conn.send_command.assert_called_with(0x01, bytearray([0x03, 0x01]))

    def test_port_off(self, ctrl):
        c, mock_conn = ctrl
        c.port_off(3)
        mock_conn.send_command.assert_called_with(0x01, bytearray([0x03, 0x00]))

    def test_invalid_port_raises(self, ctrl):
        c, _ = ctrl
        with pytest.raises(ValueError, match="1-6"):
            c.port_on(0)
        with pytest.raises(ValueError, match="1-6"):
            c.port_off(7)

    def test_all_on(self, ctrl):
        c, mock_conn = ctrl
        c.all_on()
        mock_conn.send_command.assert_called_with(0x02, bytearray([0x01]))

    def test_all_off(self, ctrl):
        c, mock_conn = ctrl
        c.all_off()
        mock_conn.send_command.assert_called_with(0x02, bytearray([0x00]))

    def test_not_connected_raises(self):
        ctrl = UsbPortController("/dev/ttyUSB0")
        with pytest.raises(ConnectionError):
            ctrl.port_on(1)

    def test_get_status(self, ctrl):
        c, mock_conn = ctrl
        # 0x3F = 0b00111111 = ports 1-6 all on, + 7 padding bytes
        mock_conn.send_command.return_value = {
            "cmd": 0x03, "status": 0x00,
            "data": bytearray([0x3F, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]),
        }
        status = c.get_status()
        assert status == {1: True, 2: True, 3: True, 4: True, 5: True, 6: True}

    def test_get_status_mixed(self, ctrl):
        c, mock_conn = ctrl
        # 0x15 = 0b00010101 = ports 1,3,5 on; 2,4,6 off
        mock_conn.send_command.return_value = {
            "cmd": 0x03, "status": 0x00,
            "data": bytearray([0x15, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]),
        }
        status = c.get_status()
        assert status == {1: True, 2: False, 3: True, 4: False, 5: True, 6: False}


class TestPowerCycle:
    @patch("usb_port_controller.controller.time")
    def test_power_cycle(self, mock_time):
        with patch("usb_port_controller.controller.SerialConnection") as MockConn:
            mock_conn = MockConn.return_value
            mock_conn.is_open = True
            mock_conn.send_command.return_value = {"cmd": 0x01, "status": 0x00, "data": bytearray()}
            c = UsbPortController("/dev/ttyUSB0")
            c.connect()
            c.power_cycle(3, off_duration=5.0)
            calls = mock_conn.send_command.call_args_list
            assert calls[0].args == (0x01, bytearray([0x03, 0x00]))  # off
            assert calls[1].args == (0x01, bytearray([0x03, 0x01]))  # on
            mock_time.sleep.assert_called_once_with(5.0)
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd "/Users/chenzeming/linux_python源码/USBPortController_py_cli/usb_port_controller"
pytest tests/test_controller.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'usb_port_controller.controller'`

- [ ] **Step 3: Implement controller.py**

Create `usb_port_controller/usb_port_controller/controller.py`:

```python
import time
from .serial_protocol import SerialConnection


class UsbPortController:
    """Programmatic API for serial USB hub port controller.

    Usage:
        # Context manager
        with UsbPortController("/dev/cu.usbserial-111240") as ctrl:
            ctrl.port_on(3)

        # Manual lifecycle
        ctrl = UsbPortController("/dev/cu.usbserial-111240")
        ctrl.connect()
        ctrl.port_on(3)
        ctrl.disconnect()
    """

    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 1.0, retries: int = 3):
        self._port = port
        self._baudrate = baudrate
        self._timeout = timeout
        self._retries = retries
        self._conn: SerialConnection | None = None

    def connect(self) -> None:
        """Open serial connection. Raises ConnectionError on failure."""
        self._conn = SerialConnection(
            port=self._port,
            baudrate=self._baudrate,
            timeout=self._timeout,
            retries=self._retries,
        )
        self._conn.open()

    def disconnect(self) -> None:
        """Close serial connection."""
        if self._conn:
            self._conn.close()
            self._conn = None

    @property
    def is_connected(self) -> bool:
        return self._conn is not None and self._conn.is_open

    def __enter__(self) -> "UsbPortController":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.disconnect()

    def _require_connection(self) -> SerialConnection:
        if not self.is_connected:
            raise ConnectionError("Not connected. Call connect() first.")
        return self._conn

    @staticmethod
    def _validate_port(port: int) -> None:
        if not (1 <= port <= 6):
            raise ValueError(f"Port must be 1-6, got {port}")

    def port_on(self, port: int) -> None:
        """Turn on a single port (1-6)."""
        self._validate_port(port)
        conn = self._require_connection()
        conn.send_command(SerialConnection.CMD_CONTROL_SINGLE, bytearray([port, 0x01]))

    def port_off(self, port: int) -> None:
        """Turn off a single port (1-6)."""
        self._validate_port(port)
        conn = self._require_connection()
        conn.send_command(SerialConnection.CMD_CONTROL_SINGLE, bytearray([port, 0x00]))

    def all_on(self) -> None:
        """Turn on all ports."""
        conn = self._require_connection()
        conn.send_command(SerialConnection.CMD_CONTROL_ALL, bytearray([0x01]))

    def all_off(self) -> None:
        """Turn off all ports."""
        conn = self._require_connection()
        conn.send_command(SerialConnection.CMD_CONTROL_ALL, bytearray([0x00]))

    def power_cycle(self, port: int, off_duration: float = 3.0) -> None:
        """Turn off a port, wait, then turn it back on."""
        self.port_off(port)
        time.sleep(off_duration)
        self.port_on(port)

    def get_status(self) -> dict[int, bool]:
        """Get all port statuses. Returns {1: True/False, 2: ..., ..., 6: ...}."""
        conn = self._require_connection()
        result = conn.send_command(SerialConnection.CMD_READ_STATUS, bytearray([0xFF]))
        bitmask = result["data"][0]
        return {i: bool((bitmask >> (i - 1)) & 0x01) for i in range(1, 7)}

    def get_device_info(self) -> dict:
        """Get device info: version, port_count, serial number."""
        conn = self._require_connection()
        info = {}

        result = conn.send_command(SerialConnection.CMD_READ_VERSION)
        if len(result["data"]) >= 3:
            info["version"] = f"v{result['data'][0]}.{result['data'][1]}"
            info["port_count"] = result["data"][2]

        result = conn.send_command(SerialConnection.CMD_READ_SERIAL)
        if result["data"]:
            info["serial"] = result["data"].decode("ascii", errors="ignore")

        return info

    def set_serial_number(self, serial: str) -> None:
        """Set device serial number (max 16 printable ASCII chars)."""
        if not serial or len(serial) > 16:
            raise ValueError("Serial must be 1-16 characters")
        for ch in serial:
            if ord(ch) < 32 or ord(ch) > 126:
                raise ValueError("Serial must contain only printable ASCII")
        conn = self._require_connection()
        data = bytearray([len(serial)])
        data.extend(serial.encode("ascii"))
        conn.send_command(SerialConnection.CMD_SET_SERIAL, data)
```

- [ ] **Step 4: Run all tests**

```bash
cd "/Users/chenzeming/linux_python源码/USBPortController_py_cli/usb_port_controller"
pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 5: Commit**

```bash
git add usb_port_controller/usb_port_controller/controller.py usb_port_controller/tests/test_controller.py
git commit -m "feat: add UsbPortController public API with context manager support

Provides port_on/off, all_on/off, power_cycle, get_status, get_device_info.
Supports both context manager and manual connect/disconnect lifecycle."
```

---

## Task 3: Migrate interactive CLI into package

**Files:**
- Create: `usb_port_controller/usb_port_controller/config.py`
- Create: `usb_port_controller/usb_port_controller/cli/__init__.py`
- Create: `usb_port_controller/usb_port_controller/cli/repl.py`

- [ ] **Step 1: Create config.py (port name persistence)**

Create `usb_port_controller/usb_port_controller/config.py`:

```python
import os
import json

CONFIG_FILE = os.path.expanduser("~/.usb_controller_config.json")


class ConfigManager:
    """Persists port name mappings to JSON file."""

    def __init__(self):
        self.port_names: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    config = json.load(f)
                    self.port_names = config.get("port_names", {})
            except Exception:
                pass

    def _save(self) -> None:
        config = {"port_names": self.port_names}
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)

    def get_port_name(self, port: int) -> str:
        return self.port_names.get(str(port), f"端口{port}")

    def set_port_name(self, port: int, name: str) -> None:
        if not (1 <= port <= 6):
            raise ValueError(f"Port must be 1-6, got {port}")
        if not name:
            raise ValueError("Name cannot be empty")
        self.port_names[str(port)] = name
        self._save()
```

- [ ] **Step 2: Create CLI entry point**

Create `usb_port_controller/usb_port_controller/cli/__init__.py`:

```python
from .repl import main

__all__ = ["main"]
```

- [ ] **Step 3: Create REPL module**

Create `usb_port_controller/usb_port_controller/cli/repl.py`:

```python
import subprocess
import sys
import serial.tools.list_ports
from ..controller import UsbPortController
from ..config import ConfigManager
from ..exceptions import CommandError


class CommandHandler:
    """Interactive CLI for USB port controller."""

    def __init__(self):
        self.ctrl = UsbPortController.__new__(UsbPortController)
        self.ctrl._port = None
        self.ctrl._baudrate = 115200
        self.ctrl._timeout = 1.0
        self.ctrl._retries = 3
        self.ctrl._conn = None
        self.config = ConfigManager()
        self.running = True
        self.commands = {
            "help": self.cmd_help, "?": self.cmd_help,
            "list": self.cmd_list,
            "connect": self.cmd_connect, "con": self.cmd_connect,
            "disconnect": self.cmd_disconnect, "dis": self.cmd_disconnect,
            "info": self.cmd_info,
            "status": self.cmd_status, "stat": self.cmd_status,
            "on": self.cmd_on,
            "off": self.cmd_off,
            "name": self.cmd_name,
            "serial": self.cmd_serial,
            "clear": self.cmd_clear, "cls": self.cmd_clear,
            "exit": self.cmd_exit, "quit": self.cmd_exit,
        }
        self.help_text = {
            "help": "显示帮助信息",
            "list": "列出可用串口",
            "connect": "connect <串口名> - 连接到设备",
            "disconnect": "断开当前连接",
            "info": "显示设备信息",
            "status": "查看所有端口状态",
            "on": "on [端口号] - 开启端口，不指定端口则开启所有",
            "off": "off [端口号] - 关闭端口，不指定端口则关闭所有",
            "name": "name <端口号> <名称> - 设置端口名称",
            "serial": "serial <序列号> - 设置设备序列号",
            "clear": "清屏",
            "exit": "退出程序",
        }

    def get_prompt(self) -> str:
        if self.ctrl.is_connected:
            return f"\n[{self.ctrl._port}]> "
        return "\n[未连接]> "

    def handle_command(self, cmd_line: str) -> None:
        if not cmd_line or not cmd_line.strip():
            return
        parts = cmd_line.strip().split()
        cmd = parts[0].lower()
        args = parts[1:]
        if cmd in self.commands:
            self.commands[cmd](args)
        else:
            print(f"未知命令: {cmd}")
            print("输入 'help' 查看可用命令")

    def cmd_help(self, args):
        if args and args[0] in self.help_text:
            print(f"\n{args[0]}: {self.help_text[args[0]]}")
        else:
            print("\n可用命令:")
            for cmd, desc in sorted(self.help_text.items()):
                print(f"  {cmd:<12} - {desc}")

    def cmd_list(self, args):
        ports = serial.tools.list_ports.comports()
        if not ports:
            print("未找到可用串口")
            return
        print("\n可用串口:")
        for i, port in enumerate(ports):
            desc = f" - {port.description}" if port.description else ""
            print(f"  {i+1}. {port.device}{desc}")

    def cmd_connect(self, args):
        if len(args) < 1:
            print("用法: connect <串口名>")
            print("例如: connect /dev/ttyUSB0")
            return
        port = args[0]
        try:
            self.ctrl._port = port
            self.ctrl.connect()
            print(f"✓ 已连接到 {port}")
            self.cmd_info([])
        except ConnectionError as e:
            print(f"✗ 连接失败: {e}")

    def cmd_disconnect(self, args):
        if self.ctrl.is_connected:
            self.ctrl.disconnect()
            print("✓ 已断开连接")
        else:
            print("! 当前未连接")

    def cmd_info(self, args):
        if not self.ctrl.is_connected:
            print("! 请先连接设备")
            return
        print("\n--- 获取设备信息 ---")
        try:
            info = self.ctrl.get_device_info()
            if "version" in info:
                print(f"固件版本: {info['version']}")
            if "port_count" in info:
                print(f"端口数量: {info['port_count']}")
            if "serial" in info:
                print(f"序列号: {info['serial']}")
            status = self.ctrl.get_status()
            self._display_status(status)
        except (ConnectionError, CommandError) as e:
            print(f"✗ 获取信息失败: {e}")

    def cmd_status(self, args):
        if not self.ctrl.is_connected:
            print("! 请先连接设备")
            return
        try:
            status = self.ctrl.get_status()
            self._display_status(status)
        except (ConnectionError, CommandError) as e:
            print(f"✗ 获取状态失败: {e}")

    def _display_status(self, status: dict[int, bool]) -> None:
        print("\n--- 端口状态 ---")
        for i in range(1, 7):
            if i in status:
                name = self.config.get_port_name(i)
                state = "开启" if status[i] else "关闭"
                print(f"  {name}: {state}")

    def cmd_on(self, args):
        if not self.ctrl.is_connected:
            print("! 请先连接设备")
            return
        try:
            if not args:
                self.ctrl.all_on()
                print("✓ 所有端口已开启")
            else:
                port = int(args[0])
                self.ctrl.port_on(port)
                print(f"✓ {self.config.get_port_name(port)} 已开启")
        except ValueError as e:
            print(f"✗ {e}")
        except (ConnectionError, CommandError) as e:
            print(f"✗ 操作失败: {e}")

    def cmd_off(self, args):
        if not self.ctrl.is_connected:
            print("! 请先连接设备")
            return
        try:
            if not args:
                self.ctrl.all_off()
                print("✓ 所有端口已关闭")
            else:
                port = int(args[0])
                self.ctrl.port_off(port)
                print(f"✓ {self.config.get_port_name(port)} 已关闭")
        except ValueError as e:
            print(f"✗ {e}")
        except (ConnectionError, CommandError) as e:
            print(f"✗ 操作失败: {e}")

    def cmd_name(self, args):
        if len(args) < 2:
            print("用法: name <端口号> <名称>")
            print("例如: name 1 摄像头")
            return
        try:
            port = int(args[0])
            name = " ".join(args[1:])
            self.config.set_port_name(port, name)
            print(f"✓ 端口{port} 名称已设置为: {name}")
        except ValueError as e:
            print(f"✗ {e}")

    def cmd_serial(self, args):
        if not self.ctrl.is_connected:
            print("! 请先连接设备")
            return
        if len(args) < 1:
            print("用法: serial <序列号>")
            print("例如: serial SN12345678")
            return
        try:
            new_serial = " ".join(args)
            self.ctrl.set_serial_number(new_serial)
            print(f"✓ 序列号已设置为: {new_serial}")
        except (ValueError, ConnectionError, CommandError) as e:
            print(f"✗ 设置失败: {e}")

    def cmd_clear(self, args):
        subprocess.run(["clear" if sys.platform != "win32" else "cls"], shell=True)
        _show_banner()

    def cmd_exit(self, args):
        if self.ctrl.is_connected:
            self.ctrl.disconnect()
        print("再见！")
        self.running = False


def _show_banner():
    print("=" * 60)
    print("USB端口控制器 - 命令行交互模式")
    print("=" * 60)
    print("输入 'help' 查看可用命令")
    print("输入 'exit' 退出程序")
    print("=" * 60)


def main():
    handler = CommandHandler()
    _show_banner()
    while handler.running:
        try:
            cmd_line = input(handler.get_prompt()).strip()
            handler.handle_command(cmd_line)
        except KeyboardInterrupt:
            print("\n\n使用 'exit' 命令退出程序")
        except EOFError:
            print("\n")
            handler.cmd_exit([])
        except Exception as e:
            print(f"错误: {e}")
    sys.exit(0)
```

- [ ] **Step 4: Verify CLI entry point works**

```bash
cd "/Users/chenzeming/linux_python源码/USBPortController_py_cli/usb_port_controller"
pip install -e .
usb-port-controller
```

Type `help` then `exit` to verify REPL works.

- [ ] **Step 5: Run full test suite**

```bash
cd "/Users/chenzeming/linux_python源码/USBPortController_py_cli/usb_port_controller"
pytest tests/ -v
```

Expected: All tests PASS.

- [ ] **Step 6: Commit**

```bash
git add usb_port_controller/usb_port_controller/config.py usb_port_controller/usb_port_controller/cli/
git commit -m "feat: migrate interactive CLI into usb-port-controller package

Preserves all existing REPL commands (help, list, connect, on, off,
status, name, serial, etc.) using the new UsbPortController API."
```

---

## Task 4: smoke-test-ai serial backend integration

**Files:**
- Create: `/Users/chenzeming/dev/smoke-test-ai/smoke_test_ai/drivers/usb_power_serial.py`
- Create: `/Users/chenzeming/dev/smoke-test-ai/tests/test_usb_power_serial.py`

- [ ] **Step 1: Write failing tests for serial backend**

Create `/Users/chenzeming/dev/smoke-test-ai/tests/test_usb_power_serial.py`:

```python
import pytest
from unittest.mock import patch, MagicMock


class TestSerialUsbPowerController:
    @pytest.fixture
    def controller(self):
        with patch("smoke_test_ai.drivers.usb_power_serial.UsbPortController") as MockCtrl:
            mock_instance = MockCtrl.return_value
            mock_instance.is_connected = True
            from smoke_test_ai.drivers.usb_power_serial import SerialUsbPowerController
            ctrl = SerialUsbPowerController(
                serial_port="/dev/ttyUSB0", port=3, off_duration=2.0
            )
            yield ctrl, mock_instance

    def test_power_off(self, controller):
        ctrl, mock = controller
        assert ctrl.power_off() is True
        mock.connect.assert_called_once()
        mock.port_off.assert_called_once_with(3)

    def test_power_on(self, controller):
        ctrl, mock = controller
        assert ctrl.power_on() is True
        mock.connect.assert_called_once()
        mock.port_on.assert_called_once_with(3)

    @patch("smoke_test_ai.drivers.usb_power_serial.time")
    def test_power_cycle(self, mock_time, controller):
        ctrl, mock = controller
        assert ctrl.power_cycle() is True
        mock.port_off.assert_called_once_with(3)
        mock_time.sleep.assert_called_once_with(2.0)
        mock.port_on.assert_called_once_with(3)

    @patch("smoke_test_ai.drivers.usb_power_serial.time")
    def test_power_cycle_custom_duration(self, mock_time, controller):
        ctrl, mock = controller
        assert ctrl.power_cycle(off_duration=10.0) is True
        mock_time.sleep.assert_called_once_with(10.0)

    def test_power_off_handles_error(self, controller):
        ctrl, mock = controller
        mock.port_off.side_effect = Exception("device disconnected")
        assert ctrl.power_off() is False

    def test_close(self, controller):
        ctrl, mock = controller
        ctrl._ensure_connected()
        ctrl.close()
        mock.disconnect.assert_called_once()

    def test_lazy_connect(self, controller):
        ctrl, mock = controller
        mock.is_connected = False
        ctrl.power_on()
        # Should have called connect since is_connected was False
        assert mock.connect.call_count >= 1
```

- [ ] **Step 2: Run tests to verify they fail**

```bash
cd /Users/chenzeming/dev/smoke-test-ai
python -m pytest tests/test_usb_power_serial.py -v
```

Expected: FAIL with `ModuleNotFoundError: No module named 'smoke_test_ai.drivers.usb_power_serial'`

- [ ] **Step 3: Implement usb_power_serial.py**

Create `/Users/chenzeming/dev/smoke-test-ai/smoke_test_ai/drivers/usb_power_serial.py`:

```python
import time
from usb_port_controller import UsbPortController
from smoke_test_ai.utils.logger import get_logger

logger = get_logger(__name__)


class SerialUsbPowerController:
    """USB power control via serial hub controller.

    Same interface as UsbPowerController (uhubctl) so plugins work unchanged.
    """

    def __init__(self, serial_port: str, port: int, off_duration: float = 3.0):
        self.serial_port = serial_port
        self.port = port
        self.off_duration = off_duration
        self._ctrl: UsbPortController | None = None

    def _ensure_connected(self) -> UsbPortController:
        if self._ctrl is None or not self._ctrl.is_connected:
            self._ctrl = UsbPortController(self.serial_port)
            self._ctrl.connect()
        return self._ctrl

    def power_off(self) -> bool:
        try:
            self._ensure_connected().port_off(self.port)
            logger.info(f"Serial USB port {self.port} OFF")
            return True
        except Exception as e:
            logger.warning(f"Serial USB power_off failed: {e}")
            return False

    def power_on(self) -> bool:
        try:
            self._ensure_connected().port_on(self.port)
            logger.info(f"Serial USB port {self.port} ON")
            return True
        except Exception as e:
            logger.warning(f"Serial USB power_on failed: {e}")
            return False

    def power_cycle(self, off_duration: float | None = None) -> bool:
        duration = off_duration if off_duration is not None else self.off_duration
        if not self.power_off():
            return False
        time.sleep(duration)
        return self.power_on()

    def close(self):
        if self._ctrl:
            self._ctrl.disconnect()
            self._ctrl = None
```

- [ ] **Step 4: Run tests to verify they pass**

```bash
cd /Users/chenzeming/dev/smoke-test-ai
python -m pytest tests/test_usb_power_serial.py -v
```

Expected: All 7 tests PASS.

- [ ] **Step 5: Commit in smoke-test-ai**

```bash
cd /Users/chenzeming/dev/smoke-test-ai
git add smoke_test_ai/drivers/usb_power_serial.py tests/test_usb_power_serial.py
git commit -m "feat: add serial USB hub backend for power control

SerialUsbPowerController wraps usb-port-controller package with the same
interface as UsbPowerController (uhubctl) for drop-in compatibility."
```

---

## Task 5: Backend selection in orchestrator and CLI

**Files:**
- Modify: `/Users/chenzeming/dev/smoke-test-ai/smoke_test_ai/core/orchestrator.py:368-374`
- Modify: `/Users/chenzeming/dev/smoke-test-ai/cli.py:122-129`

- [ ] **Step 1: Update orchestrator.py backend selection**

In `/Users/chenzeming/dev/smoke-test-ai/smoke_test_ai/core/orchestrator.py`, replace lines 368-374:

Old:
```python
        # Initialize USB power controller if configured
        usb_power_cfg = self.device_config.get("usb_power")
        usb_power = UsbPowerController(
            hub_location=usb_power_cfg["hub_location"],
            port=usb_power_cfg["port"],
            off_duration=usb_power_cfg.get("off_duration", 3.0),
        ) if usb_power_cfg else None
```

New:
```python
        # Initialize USB power controller if configured
        usb_power_cfg = self.device_config.get("usb_power")
        usb_power = None
        if usb_power_cfg:
            backend = usb_power_cfg.get("backend", "uhubctl")
            if backend == "serial":
                from smoke_test_ai.drivers.usb_power_serial import SerialUsbPowerController
                usb_power = SerialUsbPowerController(
                    serial_port=usb_power_cfg["serial_port"],
                    port=usb_power_cfg["port"],
                    off_duration=usb_power_cfg.get("off_duration", 3.0),
                )
            else:
                usb_power = UsbPowerController(
                    hub_location=usb_power_cfg["hub_location"],
                    port=usb_power_cfg["port"],
                    off_duration=usb_power_cfg.get("off_duration", 3.0),
                )
```

- [ ] **Step 2: Update cli.py backend selection**

In `/Users/chenzeming/dev/smoke-test-ai/cli.py`, replace lines 122-129:

Old:
```python
    usb_power_cfg = device_config.get("device", {}).get("usb_power")
    if usb_power_cfg:
        from smoke_test_ai.drivers.usb_power import UsbPowerController
        usb_power = UsbPowerController(
            hub_location=usb_power_cfg["hub_location"],
            port=usb_power_cfg["port"],
            off_duration=usb_power_cfg.get("off_duration", 3.0),
        )
```

New:
```python
    usb_power_cfg = device_config.get("device", {}).get("usb_power")
    if usb_power_cfg:
        backend = usb_power_cfg.get("backend", "uhubctl")
        if backend == "serial":
            from smoke_test_ai.drivers.usb_power_serial import SerialUsbPowerController
            usb_power = SerialUsbPowerController(
                serial_port=usb_power_cfg["serial_port"],
                port=usb_power_cfg["port"],
                off_duration=usb_power_cfg.get("off_duration", 3.0),
            )
        else:
            from smoke_test_ai.drivers.usb_power import UsbPowerController
            usb_power = UsbPowerController(
                hub_location=usb_power_cfg["hub_location"],
                port=usb_power_cfg["port"],
                off_duration=usb_power_cfg.get("off_duration", 3.0),
            )
```

- [ ] **Step 3: Verify existing tests still pass**

```bash
cd /Users/chenzeming/dev/smoke-test-ai
python -m pytest tests/test_orchestrator.py tests/test_usb_power.py tests/test_usb_power_serial.py -v
```

Expected: All tests PASS. Existing uhubctl tests should not be affected.

- [ ] **Step 4: Commit**

```bash
cd /Users/chenzeming/dev/smoke-test-ai
git add smoke_test_ai/core/orchestrator.py cli.py
git commit -m "feat: add backend selection for USB power control

Device config 'usb_power.backend' selects 'uhubctl' (default) or 'serial'.
Backwards compatible — existing configs without backend field use uhubctl."
```

---

## Task 6: Device config example and dependency

**Files:**
- Modify: `/Users/chenzeming/dev/smoke-test-ai/pyproject.toml`
- Modify: `/Users/chenzeming/dev/smoke-test-ai/config/devices/product_a.yaml`

- [ ] **Step 1: Add optional dependency to pyproject.toml**

In `/Users/chenzeming/dev/smoke-test-ai/pyproject.toml`, add to `[project.optional-dependencies]`:

```toml
serial-hub = ["usb-port-controller"]
```

Note: The actual git URL will be filled in when the repo is created. For now local install works: `pip install -e /path/to/usb_port_controller`

- [ ] **Step 2: Add serial backend example to device config**

In the device config YAML (e.g., `config/devices/product_a.yaml`), add or update the `usb_power` section. If the file currently has a uhubctl config, add a comment showing the serial alternative:

```yaml
  usb_power:
    # backend: "uhubctl"           # Default: uhubctl (requires brew install uhubctl)
    # hub_location: "1-1"          # uhubctl hub location
    backend: "serial"              # Alternative: serial USB hub controller
    serial_port: "/dev/cu.usbserial-111240"
    port: 3
    off_duration: 20.0
    reset_delay: 3
```

- [ ] **Step 3: Commit**

```bash
cd /Users/chenzeming/dev/smoke-test-ai
git add pyproject.toml config/devices/product_a.yaml
git commit -m "feat: add serial-hub optional dependency and config example

Install with: pip install -e '.[serial-hub]'
Set usb_power.backend to 'serial' in device config to use serial hub."
```
