#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import serial
import serial.tools.list_ports
import time


class SerialController:
    """串口通信控制器"""
    
    # 命令常量
    CMD_CONTROL_SINGLE = 0x01
    CMD_CONTROL_ALL = 0x02
    CMD_READ_STATUS = 0x03
    CMD_READ_SERIAL = 0x04
    CMD_READ_VERSION = 0x05
    CMD_SET_SERIAL = 0x06
    
    def __init__(self, baudrate=115200, timeout=1):
        self.serial = None
        self.port = None
        self.baudrate = baudrate
        self.timeout = timeout
        self.connected = False
        
        # 设备信息
        self.device_port_count = 0
        self.firmware_version = ""
        self.device_serial = ""
    
    def list_ports(self):
        """列出所有可用串口"""
        ports = serial.tools.list_ports.comports()
        return ports
    
    def connect(self, port):
        """连接到指定串口"""
        try:
            self.serial = serial.Serial(
                port=port,
                baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self.timeout
            )
            
            if self.serial.is_open:
                self.port = port
                self.connected = True
                return True, "已连接到 {}".format(port)
            else:
                return False, "连接失败"
        except Exception as e:
            return False, str(e)
    
    def disconnect(self):
        """断开连接"""
        if self.serial and self.serial.is_open:
            self.serial.close()
            self.connected = False
            self.port = None
            return True, "已断开连接"
        return False, "当前未连接"
    
    def send_command(self, cmd, data=None, wait_response=True, retry=3, verbose=True):
        """发送命令并等待响应"""
        if not self.serial or not self.serial.is_open:
            return None, "未连接到设备"
        
        if data is None:
            data = bytearray()
        
        for attempt in range(retry):
            # 构建命令包
            packet = self._build_packet(cmd, data)
            
            # 发送命令
            if verbose:
                hex_str = ' '.join(["{:02X}".format(b) for b in packet])
                print("→ 发送: [{}]".format(hex_str))
            
            self.serial.write(packet)
            self.serial.flush()
            
            if not wait_response:
                return True, None
            
            # 等待响应
            time.sleep(0.2)
            response = self.serial.read(1024)
            
            if response:
                if verbose:
                    hex_str = ' '.join(["{:02X}".format(b) for b in response])
                    print("← 接收: [{}]".format(hex_str))
                
                result, error = self._parse_response(response)
                if result:
                    return result, None
            
            if attempt < retry - 1:
                if verbose:
                    print("! 第{}次尝试失败，重试中...".format(attempt+1))
                time.sleep(0.5)
        
        return None, "响应超时"
    
    def _build_packet(self, cmd, data):
        """构建命令包"""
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
    
    def _parse_response(self, data):
        """解析响应数据"""
        if len(data) < 5:
            return None, "响应数据太短"
        
        if data[0] != 0xAA:
            return None, "无效的帧头"
        
        # 验证校验和
        checksum = 0
        for i in range(1, len(data) - 1):
            checksum += data[i]
        
        if data[-1] != (checksum & 0xFF):
            return None, "校验和错误"
        
        cmd = data[2]
        status = data[3]
        
        if status != 0x00:
            error_map = {
                0x01: "参数错误",
                0x02: "执行失败",
                0xFF: "未知命令"
            }
            error_msg = error_map.get(status, "未知错误(0x{:02X})".format(status))
            return None, "命令执行失败: {}".format(error_msg)
        
        return {
            'cmd': cmd,
            'status': status,
            'data': data[4:-1]
        }, None
    
    def get_device_info(self, verbose=True):
        """获取设备信息"""
        info = {}
        
        # 读取固件版本和端口数量
        response, error = self.send_command(self.CMD_READ_VERSION, verbose=verbose)
        if response and len(response['data']) >= 3:
            major = response['data'][0]
            minor = response['data'][1]
            self.device_port_count = response['data'][2]
            self.firmware_version = "v{}.{}".format(major, minor)
            info['version'] = self.firmware_version
            info['port_count'] = self.device_port_count
        
        # 读取序列号
        response, error = self.send_command(self.CMD_READ_SERIAL, verbose=verbose)
        if response and response['data']:
            try:
                self.device_serial = response['data'].decode('ascii', errors='ignore')
                info['serial'] = self.device_serial
            except:
                info['serial'] = "解码失败"
        
        # 读取端口状态
        status, error = self.get_port_status(verbose=verbose)
        if status:
            info['port_status'] = status
        
        return info
    
    def get_port_status(self, verbose=True):
        """获取所有端口状态"""
        response, error = self.send_command(self.CMD_READ_STATUS, bytearray([0xFF]), verbose=verbose)
        if response and len(response['data']) >= 8:
            bitmask = response['data'][0]
            status = {}
            for i in range(1, 7):
                status[str(i)] = bool((bitmask >> (i-1)) & 0x01)
            return status, None
        return None, error
    
    def control_single_port(self, port, turn_on, verbose=True):
        """控制单个端口"""
        if port < 1 or port > 6:
            return False, "端口号无效: {}".format(port)
        
        data = bytearray([port, 0x01 if turn_on else 0x00])
        response, error = self.send_command(self.CMD_CONTROL_SINGLE, data, verbose=verbose)
        
        if response:
            return True, None
        return False, error
    
    def control_all_ports(self, turn_on, verbose=True):
        """控制所有端口"""
        data = bytearray([0x01 if turn_on else 0x00])
        response, error = self.send_command(self.CMD_CONTROL_ALL, data, verbose=verbose)
        
        if response:
            return True, None
        return False, error
    
    def set_serial_number(self, new_serial, verbose=True):
        """设置序列号"""
        if not new_serial:
            return False, "序列号不能为空"
        
        if len(new_serial) > 16:
            return False, "序列号长度不能超过16位"
        
        # 检查ASCII字符
        for ch in new_serial:
            if ord(ch) < 32 or ord(ch) > 126:
                return False, "序列号只能包含可打印ASCII字符"
        
        data = bytearray([len(new_serial)])
        data.extend(new_serial.encode('ascii'))
        response, error = self.send_command(self.CMD_SET_SERIAL, data, verbose=verbose)
        
        if response:
            self.device_serial = new_serial
            return True, None
        return False, error
