#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sys
from command_handler import CommandHandler


def main():
    """主程序入口"""
    handler = CommandHandler()
    handler._show_banner()
    
    while handler.running:
        try:
            cmd_line = raw_input(handler.get_prompt()).strip() if sys.version_info[0] < 3 else input(handler.get_prompt()).strip()
            handler.handle_command(cmd_line)
        except KeyboardInterrupt:
            print("\n\n使用 'exit' 命令退出程序")
        except EOFError:
            print("\n")
            handler.cmd_exit([])
        except Exception as e:
            print("错误: {}".format(e))
    
    sys.exit(0)


if __name__ == "__main__":
    main()
