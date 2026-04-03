import pytest
from unittest.mock import MagicMock, patch, call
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

    def test_get_status_returns_shadow_state(self, ctrl):
        c, mock_conn = ctrl
        # After connect, all ports are on (shadow state)
        status = c.get_status()
        assert status == {1: True, 2: True, 3: True, 4: True, 5: True, 6: True}

    def test_get_status_tracks_changes(self, ctrl):
        c, mock_conn = ctrl
        c.port_off(2)
        c.port_off(4)
        c.port_off(6)
        status = c.get_status()
        assert status == {1: True, 2: False, 3: True, 4: False, 5: True, 6: False}

    def test_get_status_after_all_off(self, ctrl):
        c, mock_conn = ctrl
        c.all_off()
        assert c.get_status() == {1: False, 2: False, 3: False, 4: False, 5: False, 6: False}
        c.port_on(3)
        assert c.get_status()[3] is True
        assert c.get_status()[1] is False


class TestFind:
    @patch("usb_port_controller.controller.list_serial_ports")
    @patch("usb_port_controller.controller.SerialConnection")
    def test_find_no_serial_uses_first_match(self, MockConn, mock_comports):
        """find() without serial= returns first VID:PID match."""
        port_info = MagicMock()
        port_info.device = "/dev/ttyUSB0"
        port_info.vid = 0x1A86
        port_info.pid = 0x7523
        mock_comports.return_value = [port_info]
        MockConn.return_value.is_open = True

        ctrl = UsbPortController.find()
        assert ctrl._port == "/dev/ttyUSB0"
        MockConn.return_value.open.assert_called_once()

    @patch("usb_port_controller.controller.list_serial_ports")
    @patch("usb_port_controller.controller.SerialConnection")
    def test_find_by_serial(self, MockConn, mock_comports):
        """find(serial=...) tries candidates until serial matches."""
        port1 = MagicMock(device="/dev/ttyUSB0", vid=0x1A86, pid=0x7523)
        port2 = MagicMock(device="/dev/ttyUSB1", vid=0x1A86, pid=0x7523)
        mock_comports.return_value = [port1, port2]

        mock_conn = MockConn.return_value
        mock_conn.is_open = True
        # Each connect() sends all_on first, then get_device_info reads version+serial
        mock_conn.send_command.side_effect = [
            {"cmd": 0x02, "status": 0x00, "data": bytearray()},          # all_on (connect)
            {"cmd": 0x05, "status": 0x00, "data": bytearray([1, 0, 3])},  # version
            {"cmd": 0x04, "status": 0x00, "data": bytearray(b"UHB-01")},  # serial - no match
            {"cmd": 0x02, "status": 0x00, "data": bytearray()},          # all_on (connect)
            {"cmd": 0x05, "status": 0x00, "data": bytearray([1, 0, 3])},  # version
            {"cmd": 0x04, "status": 0x00, "data": bytearray(b"UHB-07")},  # serial - match!
        ]

        ctrl = UsbPortController.find(serial="UHB-07")
        assert ctrl._port == "/dev/ttyUSB1"

    @patch("usb_port_controller.controller.list_serial_ports")
    def test_find_no_devices(self, mock_comports):
        """find() raises ConnectionError when no matching USB devices."""
        mock_comports.return_value = []
        with pytest.raises(ConnectionError, match="No USB serial device found"):
            UsbPortController.find()

    @patch("usb_port_controller.controller.list_serial_ports")
    @patch("usb_port_controller.controller.SerialConnection")
    def test_find_serial_not_found(self, MockConn, mock_comports):
        """find(serial=...) raises ConnectionError when no match."""
        port1 = MagicMock(device="/dev/ttyUSB0", vid=0x1A86, pid=0x7523)
        mock_comports.return_value = [port1]

        mock_conn = MockConn.return_value
        mock_conn.is_open = True
        mock_conn.send_command.side_effect = [
            {"cmd": 0x02, "status": 0x00, "data": bytearray()},          # all_on (connect)
            {"cmd": 0x05, "status": 0x00, "data": bytearray([1, 0, 3])},
            {"cmd": 0x04, "status": 0x00, "data": bytearray(b"UHB-01")},
        ]

        with pytest.raises(ConnectionError, match="UHB-99"):
            UsbPortController.find(serial="UHB-99")

    @patch("usb_port_controller.controller.list_serial_ports")
    @patch("usb_port_controller.controller.SerialConnection")
    def test_find_custom_vid_pid(self, MockConn, mock_comports):
        """find(vid=..., pid=...) filters by custom VID:PID."""
        port1 = MagicMock(device="/dev/ttyUSB0", vid=0x1234, pid=0x5678)
        mock_comports.return_value = [port1]
        MockConn.return_value.is_open = True

        ctrl = UsbPortController.find(vid=0x1234, pid=0x5678)
        assert ctrl._port == "/dev/ttyUSB0"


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
            # calls[0] is all_on from connect(), calls[1] is port_off, calls[2] is port_on
            assert calls[1].args == (0x01, bytearray([0x03, 0x00]))  # off
            assert calls[2].args == (0x01, bytearray([0x03, 0x01]))  # on
            mock_time.sleep.assert_called_once_with(5.0)
