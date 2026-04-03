# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

USB Port Controller CLI - a Python interactive command-line tool for controlling a 6-port USB hub via serial communication. The UI and all user-facing strings are in Chinese (中文).

## Running

```bash
python main.py
# or
chmod +x main.py && ./main.py
```

Dependency: `pyserial` (`import serial`)

## Architecture

The app is a simple REPL with four modules:

- **main.py** - Entry point. Runs the REPL loop (`input()` → `handle_command()`).
- **command_handler.py** - Maps user commands (help, connect, on, off, status, etc.) to handler methods. Owns the `CommandHandler` class which coordinates between `SerialController` and `ConfigManager`.
- **serial_controller.py** - Handles all serial communication with the USB hub device. Implements a custom binary protocol:
  - Frame format: `0xAA | length | cmd | data... | checksum`
  - Commands: single/all port control (0x01/0x02), read status (0x03), read serial (0x04), read version (0x05), set serial (0x06)
  - Checksum: sum of bytes from length to end of data, masked to 0xFF
  - Default: 115200 baud, 8N1, 1s timeout, 3 retries
- **config_manager.py** - Persists port name mappings to `~/.usb_controller_config.json`.
- **utils.py** - Helpers: hex formatting, int parsing, port validation (ports 1-6).

## Key Design Details

- Ports are numbered 1-6. Port status is a bitmask in the device response.
- All command handlers return `True` to continue the REPL, `False` to exit.
- `send_command()` has retry logic (default 3 attempts with 0.5s delay) and verbose hex logging of sent/received packets.
- Commands have short aliases: `con`/`dis`/`stat`/`cls`/`quit`/`?`.
- Compatible with both Python 2 (`raw_input`) and Python 3 (`input`).
