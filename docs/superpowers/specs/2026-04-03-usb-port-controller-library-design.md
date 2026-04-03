# USB Port Controller Library Design

## Goal

Refactor `USBPortController_py_cli` into an installable Python package (`usb-port-controller`) with a clean programmatic API, then integrate it into `smoke-test-ai` as an alternative USB power control backend alongside the existing `uhubctl` backend.

## Context

- `smoke-test-ai` is an Android automation testing framework that uses USB power cycling for charging/suspend tests
- Current USB power control uses `uhubctl` (CLI tool for hubs with per-port power switching)
- The serial USB hub controller communicates via a custom binary protocol over serial port (115200 baud, 8N1)
- Hardware: 6-port USB hub, typically 3 ports in use per controller
- Protocol frame: `0xAA | length | cmd | data... | checksum`

## Part 1: Standalone Package `usb-port-controller`

### Package Structure

```
usb_port_controller/
├── pyproject.toml
├── usb_port_controller/
│   ├── __init__.py              # Exports UsbPortController
│   ├── controller.py            # Main API class
│   ├── serial_protocol.py       # Serial protocol (frame build/parse, send/retry)
│   ├── config.py                # Port name persistence (~/.usb_controller_config.json)
│   └── cli/
│       ├── __init__.py
│       └── repl.py              # Interactive CLI (existing REPL functionality)
```

### Public API: `UsbPortController`

```python
from usb_port_controller import UsbPortController

# Context manager (auto connect/disconnect)
with UsbPortController("/dev/cu.usbserial-111240") as ctrl:
    ctrl.port_on(3)
    ctrl.port_off(3)
    ctrl.power_cycle(3, off_duration=5.0)
    status = ctrl.get_status()       # {1: True, 2: False, 3: True, 4: False, 5: True, 6: False}
    ctrl.all_on()
    ctrl.all_off()
    info = ctrl.get_device_info()    # {"version": "v1.2", "port_count": 6, "serial": "SN123"}

# Manual lifecycle
ctrl = UsbPortController("/dev/cu.usbserial-111240")
ctrl.connect()
ctrl.port_on(3)
ctrl.disconnect()

# Custom serial params
ctrl = UsbPortController("/dev/cu.usbserial-111240", baudrate=115200, timeout=1, retries=3)
```

### API Method Signatures

```python
class UsbPortController:
    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 1.0, retries: int = 3): ...
    def connect(self) -> None: ...                                    # Raises ConnectionError on failure
    def disconnect(self) -> None: ...
    def __enter__(self) -> "UsbPortController": ...
    def __exit__(self, *exc) -> None: ...

    @property
    def is_connected(self) -> bool: ...

    def port_on(self, port: int) -> None: ...                         # Raises ValueError (bad port), ConnectionError, CommandError
    def port_off(self, port: int) -> None: ...
    def power_cycle(self, port: int, off_duration: float = 3.0) -> None: ...
    def all_on(self) -> None: ...
    def all_off(self) -> None: ...
    def get_status(self) -> dict[int, bool]: ...                      # {1: True, 2: False, ...}
    def get_device_info(self) -> dict: ...                            # version, port_count, serial
    def set_serial_number(self, serial: str) -> None: ...
```

### Error Handling

- `ConnectionError`: serial port issues (open fail, device not configured, write fail)
- `ValueError`: invalid port number (not 1-6)
- `CommandError` (custom exception): device returned error status or response timeout after retries

### `serial_protocol.py` Responsibilities

Extracted from existing `serial_controller.py`:
- `build_packet(cmd, data) -> bytes`: frame construction (0xAA header + length + cmd + data + checksum)
- `parse_response(data) -> dict`: frame parsing with checksum validation
- `SerialConnection` class: wraps `pyserial`, handles send with retry logic and verbose logging (optional)

### CLI Entry Point

```toml
# pyproject.toml
[project.scripts]
usb-port-controller = "usb_port_controller.cli:main"
```

Running `usb-port-controller` launches the existing interactive REPL. All existing commands preserved.

### Installation

```bash
# From git (team use)
pip install git+https://github.com/<user>/usb-port-controller.git

# Local development
pip install -e /path/to/usb_port_controller
```

### Dependencies

- `pyserial >= 3.5`
- Python >= 3.8 (drop Python 2 compat from existing code)

## Part 2: smoke-test-ai Integration

### New File: `smoke_test_ai/drivers/usb_power_serial.py`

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

### Device Config Extension

```yaml
# config/devices/product_a.yaml
usb_power:
  backend: "serial"                        # "uhubctl" (default) or "serial"
  # uhubctl backend fields:
  # hub_location: "1-1"
  # serial backend fields:
  serial_port: "/dev/cu.usbserial-111240"
  # common fields:
  port: 3
  off_duration: 20.0
```

### Orchestrator Change

In `orchestrator.py`, where `UsbPowerController` is instantiated, add backend selection:

```python
usb_cfg = device_config.get("usb_power", {})
backend = usb_cfg.get("backend", "uhubctl")

if backend == "serial":
    from smoke_test_ai.drivers.usb_power_serial import SerialUsbPowerController
    usb_power = SerialUsbPowerController(
        serial_port=usb_cfg["serial_port"],
        port=usb_cfg["port"],
        off_duration=usb_cfg.get("off_duration", 3.0),
    )
elif backend == "uhubctl":
    from smoke_test_ai.drivers.usb_power import UsbPowerController
    usb_power = UsbPowerController(
        hub_location=usb_cfg["hub_location"],
        port=usb_cfg["port"],
        off_duration=usb_cfg.get("off_duration", 3.0),
    )
```

### Impact on Existing Code

- **Charging plugin**: No change. Uses `context.usb_power.power_off()` / `power_on()` — interface identical.
- **Suspend plugin**: No change. Same reason.
- **Other plugins**: No change. They don't touch USB power.
- **uhubctl users**: No change. `backend` defaults to `"uhubctl"` when omitted.

### smoke-test-ai Dependency Addition

```toml
# pyproject.toml (optional dependency)
[project.optional-dependencies]
serial-hub = ["usb-port-controller @ git+https://github.com/<user>/usb-port-controller.git"]
```

Install with: `pip install -e ".[serial-hub]"`

## Implementation Order

1. Create `usb-port-controller` package with API + tests
2. Migrate existing CLI into the package
3. Add `usb_power_serial.py` to smoke-test-ai
4. Update orchestrator backend selection logic
5. Add device config example with `backend: "serial"`
