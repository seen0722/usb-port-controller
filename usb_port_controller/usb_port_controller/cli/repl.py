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
