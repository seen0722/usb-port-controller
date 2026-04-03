#!/usr/bin/env python3
# -*- coding: utf-8 -*-


def format_hex(data):
    """格式化十六进制显示"""
    if isinstance(data, (bytes, bytearray)):
        return ' '.join([f"{b:02X}" for b in data])
    return ""


def parse_int(value, default=None):
    """安全地解析整数"""
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


def validate_port(port):
    """验证端口号"""
    if port is None:
        return False, "端口号不能为空"
    try:
        p = int(port)
        if 1 <= p <= 6:
            return True, p
        return False, "端口号必须在1-6之间"
    except ValueError:
        return False, "端口号必须是数字"