"""Configuration and runtime status persistence for cpz-extkb."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

CONFIG_PATH = Path(os.environ.get("CPZ_EXTKB_CONFIG", "/etc/cpz-extkb/config.json"))
STATUS_PATH = Path(os.environ.get("CPZ_EXTKB_STATUS", "/run/cpz-extkb/status.json"))

DEFAULT_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "layout": "jp",
    "grab": True,
}

VALID_LAYOUTS = ("jp", "us")


def normalize_config(raw: Dict[str, Any] | None) -> Dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    if isinstance(raw, dict):
        if isinstance(raw.get("enabled"), bool):
            cfg["enabled"] = raw["enabled"]
        layout = str(raw.get("layout", cfg["layout"])).lower()
        if layout in VALID_LAYOUTS:
            cfg["layout"] = layout
        if isinstance(raw.get("grab"), bool):
            cfg["grab"] = raw["grab"]
    return cfg


def load_config(path: Path = CONFIG_PATH) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return normalize_config(data)
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_CONFIG)


def save_config(cfg: Dict[str, Any], path: Path = CONFIG_PATH) -> Dict[str, Any]:
    normalized = normalize_config(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(normalized, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o664)
    os.replace(tmp, path)
    return normalized


def write_status(status: Dict[str, Any], path: Path = STATUS_PATH) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except OSError:
        pass


def load_status(path: Path = STATUS_PATH) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}
