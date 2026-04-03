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
        conn.send_command(0x01, bytearray([port, 0x01]))

    def port_off(self, port: int) -> None:
        """Turn off a single port (1-6)."""
        self._validate_port(port)
        conn = self._require_connection()
        conn.send_command(0x01, bytearray([port, 0x00]))

    def all_on(self) -> None:
        """Turn on all ports."""
        conn = self._require_connection()
        conn.send_command(0x02, bytearray([0x01]))

    def all_off(self) -> None:
        """Turn off all ports."""
        conn = self._require_connection()
        conn.send_command(0x02, bytearray([0x00]))

    def power_cycle(self, port: int, off_duration: float = 3.0) -> None:
        """Turn off a port, wait, then turn it back on."""
        self.port_off(port)
        time.sleep(off_duration)
        self.port_on(port)

    def get_status(self) -> dict[int, bool]:
        """Get all port statuses. Returns {1: True/False, 2: ..., ..., 6: ...}."""
        conn = self._require_connection()
        result = conn.send_command(0x03, bytearray([0xFF]))
        bitmask = result["data"][0]
        return {i: bool((bitmask >> (i - 1)) & 0x01) for i in range(1, 7)}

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
