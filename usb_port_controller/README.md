# usb-port-controller

Python API and CLI for controlling a 6-port USB hub via serial communication.

Control USB port power programmatically from your Python scripts, or interactively from the command line. Designed for test automation scenarios like power-cycling Android devices, USB peripherals, and other equipment.

## Installation

```bash
# From GitHub
pip install git+https://github.com/seen0722/usb-port-controller.git

# Local development
git clone https://github.com/seen0722/usb-port-controller.git
cd usb-port-controller
pip install -e ".[dev]"
```

**Requires:** Python 3.8+, [pyserial](https://pypi.org/project/pyserial/)

## Quick Start

### Python API

```python
from usb_port_controller import UsbPortController

# Auto-discover by device serial number (recommended for automation)
# No need to know the serial port path — works regardless of which USB port you plug into
with UsbPortController.find(serial="UHB-07") as ctrl:
    ctrl.port_on(3)                          # Turn on port 3
    ctrl.port_off(3)                         # Turn off port 3
    ctrl.power_cycle(3, off_duration=5.0)    # Off → wait 5s → on

    status = ctrl.get_status()               # {1: True, 2: False, 3: True, ...}
    print(status)

    ctrl.all_on()                            # Turn on all ports
    ctrl.all_off()                           # Turn off all ports
```

```python
# Explicit serial port path
with UsbPortController("/dev/cu.usbserial-111240") as ctrl:
    ctrl.port_on(1)

# Manual lifecycle — for long-running processes
ctrl = UsbPortController("/dev/cu.usbserial-111240")
ctrl.connect()
ctrl.port_on(1)
ctrl.disconnect()
```

### Interactive CLI

```bash
usb-port-controller
```

```
============================================================
USB端口控制器 - 命令行交互模式
============================================================

[未连接]> list
可用串口:
  1. /dev/cu.usbserial-111240 - USB Serial

[未连接]> connect /dev/cu.usbserial-111240
✓ 已连接到 /dev/cu.usbserial-111240

[/dev/cu.usbserial-111240]> status
--- 端口状态 ---
  端口1: 开启
  端口2: 关闭
  端口3: 开启

[/dev/cu.usbserial-111240]> off 3
✓ 端口3 已关闭

[/dev/cu.usbserial-111240]> on 3
✓ 端口3 已开启
```

## API Reference

### `UsbPortController(port, baudrate=115200, timeout=1.0, retries=3)`

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `port` | `str` | — | Serial port path (e.g., `/dev/cu.usbserial-111240`) |
| `baudrate` | `int` | `115200` | Serial baud rate |
| `timeout` | `float` | `1.0` | Serial read timeout in seconds |
| `retries` | `int` | `3` | Number of retry attempts per command |

### `UsbPortController.find(serial=None, vid=None, pid=None)`

Auto-discover and connect to a USB hub controller. Scans USB serial ports by VID:PID (default: CH340 `1A86:7523`), then optionally matches by device serial number.

```python
# Find by device serial number — plug into any USB port, always works
ctrl = UsbPortController.find(serial="UHB-07")

# Find first CH340 device (when only one controller is connected)
ctrl = UsbPortController.find()

# Find by custom VID:PID
ctrl = UsbPortController.find(vid=0x1234, pid=0x5678)
```

### Methods

| Method | Description |
|--------|-------------|
| `connect()` | Open serial connection and turn on all ports. Raises `ConnectionError` on failure |
| `disconnect()` | Close serial connection |
| `is_connected` | Property: `True` if connected |
| `port_on(port)` | Turn on a single port (1-6) |
| `port_off(port)` | Turn off a single port (1-6) |
| `all_on()` | Turn on all ports |
| `all_off()` | Turn off all ports |
| `power_cycle(port, off_duration=3.0)` | Turn off, wait, turn on |
| `get_status()` | Returns `dict[int, bool]` — `{1: True, 2: False, ...}` (software-tracked) |
| `get_device_info()` | Returns `dict` — `{"version": "v1.2", "port_count": 6, "serial": "SN123"}` |
| `set_serial_number(serial)` | Set device serial (max 16 ASCII chars) |

> **Note:** `get_status()` returns software-tracked state. On `connect()`, all ports are turned on to establish a known initial state. Each `port_on()`/`port_off()`/`all_on()`/`all_off()` updates the tracked state. This works around a firmware bug where the hardware status register reports incorrect values after single-port operations.

### Exceptions

| Exception | When |
|-----------|------|
| `ConnectionError` | Serial port can't open, device disconnected, write failed |
| `ValueError` | Invalid port number (not 1-6) or invalid serial number |
| `CommandError` | Device returned error or no response after retries |

```python
from usb_port_controller import UsbPortController, CommandError

try:
    with UsbPortController("/dev/cu.usbserial-111240") as ctrl:
        ctrl.port_on(3)
except ConnectionError as e:
    print(f"Connection failed: {e}")
except CommandError as e:
    print(f"Command failed: {e}")
```

## CLI Commands

| Command | Alias | Description |
|---------|-------|-------------|
| `help` | `?` | Show help |
| `list` | | List available serial ports |
| `connect <port>` | `con` | Connect to device |
| `disconnect` | `dis` | Disconnect |
| `info` | | Show device info (firmware version, serial number) |
| `status` | `stat` | Show all port statuses |
| `on [port]` | | Turn on port (or all if no port specified) |
| `off [port]` | | Turn off port (or all if no port specified) |
| `name <port> <name>` | | Set friendly name for a port |
| `serial <sn>` | | Set device serial number |
| `clear` | `cls` | Clear screen |
| `exit` | `quit` | Exit |

## Integration with smoke-test-ai

This package integrates with [smoke-test-ai](https://github.com/seen0722/smoke-test-ai) as an alternative USB power control backend for Android device testing.

### Install

```bash
cd /path/to/smoke-test-ai
pip install -e ".[serial-hub]"
```

### Device Config

```yaml
# config/devices/your_device.yaml
device:
  usb_power:
    backend: "serial"
    serial_port: "/dev/cu.usbserial-111240"
    port: 3
    off_duration: 20.0
```

The serial backend provides the same `power_off()` / `power_on()` / `power_cycle()` interface as the uhubctl backend, so all existing plugins (charging detection, suspend/deep sleep) work without changes.

## Hardware Protocol

The controller communicates via a custom binary protocol over serial (115200 baud, 8N1):

```
Frame: 0xAA | length | cmd | data... | checksum

Commands:
  0x01  Control single port    data: [port, on/off]
  0x02  Control all ports      data: [on/off]
  0x03  Read port status       data: [0xFF]
  0x04  Read serial number
  0x05  Read firmware version
  0x06  Set serial number      data: [len, ascii...]

Checksum: (sum of bytes from length to end of data) & 0xFF
```

## Development

```bash
git clone https://github.com/seen0722/usb-port-controller.git
cd usb-port-controller
pip install -e ".[dev]"

# Run tests
pytest tests/ -v
```

## License

MIT
