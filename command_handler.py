#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import sys
from serial_controller import SerialController
from config_manager import ConfigManager


class CommandHandler:
    """命令处理器"""
    
    def __init__(self):
        self.serial_ctrl = SerialController()
        self.config = ConfigManager()
        self.running = True
        
        # 命令映射
        self.commands = {
            'help': self.cmd_help,
            '?': self.cmd_help,
            'list': self.cmd_list,
            'connect': self.cmd_connect,
            'con': self.cmd_connect,
            'disconnect': self.cmd_disconnect,
            'dis': self.cmd_disconnect,
            'info': self.cmd_info,
            'status': self.cmd_status,
            'stat': self.cmd_status,
            'on': self.cmd_on,
            'off': self.cmd_off,
            'name': self.cmd_name,
            'serial': self.cmd_serial,
            'clear': self.cmd_clear,
            'cls': self.cmd_clear,
            'exit': self.cmd_exit,
            'quit': self.cmd_exit,
        }
        
        # 命令帮助信息
        self.help_text = {
            'help': '显示帮助信息',
            'list': '列出可用串口',
            'connect': 'connect <串口名> - 连接到设备',
            'disconnect': '断开当前连接',
            'info': '显示设备信息',
            'status': '查看所有端口状态',
            'on': 'on [端口号] - 开启端口，不指定端口则开启所有',
            'off': 'off [端口号] - 关闭端口，不指定端口则关闭所有',
            'name': 'name <端口号> <名称> - 设置端口名称',
            'serial': 'serial <序列号> - 设置设备序列号',
            'clear': '清屏',
            'exit': '退出程序'
        }
    
    def get_prompt(self):
        """获取命令行提示符"""
        if self.serial_ctrl.connected:
            return "\n[{}]> ".format(self.serial_ctrl.port)
        else:
            return "\n[未连接]> "
    
    def handle_command(self, cmd_line):
        """处理命令"""
        if not cmd_line or not cmd_line.strip():
            return True
        
        parts = cmd_line.strip().split()
        cmd = parts[0].lower()
        args = parts[1:]
        
        if cmd in self.commands:
            return self.commands[cmd](args)
        else:
            print("未知命令: {}".format(cmd))
            print("输入 'help' 查看可用命令")
            return True
    
    def cmd_help(self, args):
        """帮助命令"""
        if args and args[0] in self.help_text:
            cmd = args[0]
            print("\n{}: {}".format(cmd, self.help_text[cmd]))
        else:
            print("\n可用命令:")
            for cmd, desc in sorted(self.help_text.items()):
                print("  {:<12} - {}".format(cmd, desc))
        return True
    
    def cmd_list(self, args):
        """列出串口命令"""
        ports = self.serial_ctrl.list_ports()
        
        if not ports:
            print("未找到可用串口")
            return True
        
        print("\n可用串口:")
        for i, port in enumerate(ports):
            desc = " - {}".format(port.description) if port.description else ""
            print("  {}. {}{}".format(i+1, port.device, desc))
        return True
    
    def cmd_connect(self, args):
        """连接命令"""
        if len(args) < 1:
            print("用法: connect <串口名>")
            print("例如: connect /dev/ttyUSB0")
            return True
        
        port = args[0]
        success, message = self.serial_ctrl.connect(port)
        
        if success:
            print("✓ {}".format(message))
            # 连接后自动获取设备信息
            self.cmd_info([])
        else:
            print("✗ 连接失败: {}".format(message))
        
        return True
    
    def cmd_disconnect(self, args):
        """断开连接命令"""
        success, message = self.serial_ctrl.disconnect()
        if success:
            print("✓ {}".format(message))
        else:
            print("! {}".format(message))
        return True
    
    def cmd_info(self, args):
        """显示设备信息命令"""
        if not self.serial_ctrl.connected:
            print("! 请先连接设备")
            return True
        
        print("\n--- 获取设备信息 ---")
        info = self.serial_ctrl.get_device_info()
        
        if 'version' in info:
            print("固件版本: {}".format(info['version']))
        if 'port_count' in info:
            print("端口数量: {}".format(info['port_count']))
        if 'serial' in info:
            print("序列号: {}".format(info['serial']))
        
        # 显示端口状态
        self._display_port_status(info.get('port_status', {}))
        
        return True
    
    def cmd_status(self, args):
        """查看端口状态命令"""
        if not self.serial_ctrl.connected:
            print("! 请先连接设备")
            return True
        
        status, error = self.serial_ctrl.get_port_status()
        if status:
            self._display_port_status(status)
        else:
            print("✗ 获取状态失败: {}".format(error))
        
        return True
    
    def _display_port_status(self, status):
        """显示端口状态"""
        if not status:
            return
        
        print("\n--- 端口状态 ---")
        for i in range(1, 7):
            if str(i) in status:
                state = status[str(i)]
                name = self.config.get_port_name(i)
                status_str = "开启" if state else "关闭"
                print("  {}: {}".format(name, status_str))
    
    def cmd_on(self, args):
        """开启端口命令"""
        if not self.serial_ctrl.connected:
            print("! 请先连接设备")
            return True
        
        if len(args) == 0:
            # 开启所有端口
            success, error = self.serial_ctrl.control_all_ports(True)
            if success:
                print("✓ 所有端口已开启")
            else:
                print("✗ 操作失败: {}".format(error))
        else:
            try:
                port = int(args[0])
                success, error = self.serial_ctrl.control_single_port(port, True)
                if success:
                    name = self.config.get_port_name(port)
                    print("✓ {} 已开启".format(name))
                else:
                    print("✗ 操作失败: {}".format(error))
            except ValueError:
                print("✗ 端口号必须是数字")
        
        return True
    
    def cmd_off(self, args):
        """关闭端口命令"""
        if not self.serial_ctrl.connected:
            print("! 请先连接设备")
            return True
        
        if len(args) == 0:
            # 关闭所有端口
            success, error = self.serial_ctrl.control_all_ports(False)
            if success:
                print("✓ 所有端口已关闭")
            else:
                print("✗ 操作失败: {}".format(error))
        else:
            try:
                port = int(args[0])
                success, error = self.serial_ctrl.control_single_port(port, False)
                if success:
                    name = self.config.get_port_name(port)
                    print("✓ {} 已关闭".format(name))
                else:
                    print("✗ 操作失败: {}".format(error))
            except ValueError:
                print("✗ 端口号必须是数字")
        
        return True
    
    def cmd_name(self, args):
        """设置端口名称命令"""
        if len(args) < 2:
            print("用法: name <端口号> <名称>")
            print("例如: name 1 摄像头")
            return True
        
        try:
            port = int(args[0])
            name = ' '.join(args[1:])
            
            success, message = self.config.set_port_name(port, name)
            if success:
                print("✓ 端口{} 名称已设置为: {}".format(port, name))
                print("✓ {}".format(message))
            else:
                print("✗ {}".format(message))
        except ValueError:
            print("✗ 端口号必须是数字")
        
        return True
    
    def cmd_serial(self, args):
        """设置序列号命令"""
        if not self.serial_ctrl.connected:
            print("! 请先连接设备")
            return True
        
        if len(args) < 1:
            print("用法: serial <序列号>")
            print("例如: serial SN12345678")
            return True
        
        new_serial = ' '.join(args)
        success, error = self.serial_ctrl.set_serial_number(new_serial)
        
        if success:
            print("✓ 序列号已设置为: {}".format(new_serial))
        else:
            print("✗ 设置失败: {}".format(error))
        
        return True
    
    def cmd_clear(self, args):
        """清屏命令"""
        os.system('clear' if os.name == 'posix' else 'cls')
        self._show_banner()
        return True
    
    def cmd_exit(self, args):
        """退出命令"""
        if self.serial_ctrl.connected:
            self.serial_ctrl.disconnect()
        print("再见！")
        self.running = False
        return False
    
    def _show_banner(self):
        """显示欢迎信息"""
        print("="*60)
        print("USB端口控制器 - 命令行交互模式")
        print("="*60)
        print("输入 'help' 查看可用命令")
        print("输入 'exit' 退出程序")
        print("="*60)
