import time
from serial.tools.list_ports import comports as list_serial_ports
from .serial_protocol import SerialConnection
from .exceptions import CommandError


# CH340 USB-to-serial chip (used by the USB hub controller)
_DEFAULT_VID = 0x1A86
_DEFAULT_PID = 0x7523


class UsbPortController:
    """Programmatic API for serial USB hub port controller.

    Usage:
        # Auto-discover by device serial number (recommended for automation)
        with UsbPortController.find(serial="UHB-07") as ctrl:
            ctrl.port_on(3)

        # Context manager with explicit port
        with UsbPortController("/dev/cu.usbserial-111240") as ctrl:
            ctrl.port_on(3)

        # Manual lifecycle
        ctrl = UsbPortController("/dev/cu.usbserial-111240")
        ctrl.connect()
        ctrl.port_on(3)
        ctrl.disconnect()
    """

    @classmethod
    def find(
        cls,
        serial: str | None = None,
        vid: int | None = None,
        pid: int | None = None,
        **kwargs,
    ) -> "UsbPortController":
        """Auto-discover and connect to a USB hub controller.

        Args:
            serial: Device serial number (e.g., "UHB-07"). Connects to each
                    candidate port and reads the device serial to match.
            vid: USB vendor ID to filter by (default: 0x1A86 for CH340).
            pid: USB product ID to filter by (default: 0x7523 for CH340).
            **kwargs: Passed to UsbPortController.__init__ (baudrate, timeout, retries).

        Returns:
            A connected UsbPortController instance.

        Raises:
            ConnectionError: No matching device found.
        """
        filter_vid = vid if vid is not None else _DEFAULT_VID
        filter_pid = pid if pid is not None else _DEFAULT_PID

        candidates = [
            p.device for p in list_serial_ports()
            if p.vid == filter_vid and p.pid == filter_pid
        ]

        if not candidates:
            raise ConnectionError(
                f"No USB serial device found with VID:PID={filter_vid:04X}:{filter_pid:04X}"
            )

        # No serial specified — just use the first match
        if serial is None:
            ctrl = cls(candidates[0], **kwargs)
            ctrl.connect()
            return ctrl

        # Try each candidate, read device serial to match
        for port_path in candidates:
            ctrl = cls(port_path, **kwargs)
            try:
                ctrl.connect()
                info = ctrl.get_device_info()
                if info.get("serial") == serial:
                    return ctrl
                ctrl.disconnect()
            except (ConnectionError, CommandError):
                try:
                    ctrl.disconnect()
                except Exception:
                    pass

        raise ConnectionError(
            f"No USB hub controller with serial '{serial}' found "
            f"(scanned {len(candidates)} port(s))"
        )

    def __init__(self, port: str, baudrate: int = 115200, timeout: float = 1.0, retries: int = 3):
        self._port = port
        self._baudrate = baudrate
        self._timeout = timeout
        self._retries = retries
        self._conn: SerialConnection | None = None
        # Shadow state: hardware defaults to all ports on after power-up
        self._port_state: dict[int, bool] = {i: True for i in range(1, 7)}

    def connect(self) -> None:
        """Open serial connection. Raises ConnectionError on failure."""
        self._conn = SerialConnection(
            port=self._port,
            baudrate=self._baudrate,
            timeout=self._timeout,
            retries=self._retries,
        )
        self._conn.open()
        # Ensure all ports are on and shadow state is in sync
        self._conn.send_command(0x02, bytearray([0x01]))
        self._port_state = {i: True for i in range(1, 7)}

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
        conn.send_command(0x01, bytearray([port, 0x01]))
        self._port_state[port] = True

    def port_off(self, port: int) -> None:
        """Turn off a single port (1-6)."""
        self._validate_port(port)
        conn = self._require_connection()
        conn.send_command(0x01, bytearray([port, 0x00]))
        self._port_state[port] = False

    def all_on(self) -> None:
        """Turn on all ports."""
        conn = self._require_connection()
        conn.send_command(0x02, bytearray([0x01]))
        for i in self._port_state:
            self._port_state[i] = True

    def all_off(self) -> None:
        """Turn off all ports."""
        conn = self._require_connection()
        conn.send_command(0x02, bytearray([0x00]))
        for i in self._port_state:
            self._port_state[i] = False

    def power_cycle(self, port: int, off_duration: float = 3.0) -> None:
        """Turn off a port, wait, then turn it back on."""
        self.port_off(port)
        time.sleep(off_duration)
        self.port_on(port)

    def get_status(self) -> dict[int, bool]:
        """Get all port statuses from shadow state.

        Returns software-tracked state rather than reading from firmware,
        as the hardware status register has a known reporting bug after
        single-port operations.
        """
        return dict(self._port_state)

    def get_device_info(self) -> dict:
        """Get device info: version, port_count, serial number."""
        conn = self._require_connection()
        info = {}

        result = conn.send_command(0x05)
        if len(result["data"]) >= 3:
            info["version"] = f"v{result['data'][0]}.{result['data'][1]}"
            info["port_count"] = result["data"][2]

        result = conn.send_command(0x04)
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
        conn.send_command(0x06, data)
