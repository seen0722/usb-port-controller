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
        mock_conn.send_command.return_value = {
            "cmd": 0x03, "status": 0x00,
            "data": bytearray([0x3F, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00]),
        }
        status = c.get_status()
        assert status == {1: True, 2: True, 3: True, 4: True, 5: True, 6: True}

    def test_get_status_mixed(self, ctrl):
        c, mock_conn = ctrl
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
