import os
import json

CONFIG_FILE = os.path.expanduser("~/.usb_controller_config.json")


class ConfigManager:
    """Persists port name mappings to JSON file."""

    def __init__(self):
        self.port_names: dict[str, str] = {}
        self._load()

    def _load(self) -> None:
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r") as f:
                    config = json.load(f)
                    self.port_names = config.get("port_names", {})
            except Exception:
                pass

    def _save(self) -> None:
        config = {"port_names": self.port_names}
        with open(CONFIG_FILE, "w") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)

    def get_port_name(self, port: int) -> str:
        return self.port_names.get(str(port), f"端口{port}")

    def set_port_name(self, port: int, name: str) -> None:
        if not (1 <= port <= 6):
            raise ValueError(f"Port must be 1-6, got {port}")
        if not name:
            raise ValueError("Name cannot be empty")
        self.port_names[str(port)] = name
        self._save()
