#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import json

CONFIG_FILE = os.path.expanduser("~/.usb_controller_config.json")


class ConfigManager:
    """配置管理器"""
    
    def __init__(self):
        self.port_names = {}  # 端口名称映射
        self.load()
    
    def load(self):
        """加载配置"""
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, 'r') as f:
                    config = json.load(f)
                    self.port_names = config.get('port_names', {})
                return True, "配置加载成功"
            except Exception as e:
                return False, "配置加载失败: {}".format(e)
        return False, "配置文件不存在"
    
    def save(self):
        """保存配置"""
        try:
            config = {
                'port_names': self.port_names
            }
            with open(CONFIG_FILE, 'w') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
            return True, "配置保存成功"
        except Exception as e:
            return False, "配置保存失败: {}".format(e)
    
    def get_port_name(self, port):
        """获取端口名称"""
        return self.port_names.get(str(port), "端口{}".format(port))
    
    def set_port_name(self, port, name):
        """设置端口名称"""
        if port < 1 or port > 6:
            return False, "端口号无效: {}".format(port)
        
        if not name:
            return False, "名称不能为空"
        
        self.port_names[str(port)] = name
        return self.save()
    
    def get_all_port_names(self):
        """获取所有端口名称"""
        return self.port_names
