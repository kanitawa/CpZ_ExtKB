"""Configuration and runtime status persistence for cpz-extkb."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

from .keymaps import canonical_key_spec, parse_custom_map

CONFIG_PATH = Path(os.environ.get("CPZ_EXTKB_CONFIG", "/etc/cpz-extkb/config.json"))
STATUS_PATH = Path(os.environ.get("CPZ_EXTKB_STATUS", "/run/cpz-extkb/status.json"))
LAST_KEY_PATH = Path(os.environ.get("CPZ_EXTKB_LAST_KEY", "/run/cpz-extkb/last_key.json"))

DEFAULT_CONFIG: Dict[str, Any] = {
    "enabled": False,
    "layout": "jp",
    "grab": True,
    "custom_map_enabled": True,
    "custom_map": {},
}

VALID_LAYOUTS = ("jp", "us")


def normalize_custom_map(raw: Any) -> Dict[str, str | None]:
    parsed = parse_custom_map(raw)
    return {
        canonical_key_spec(src): (None if dst is None else canonical_key_spec(dst))
        for src, dst in sorted(parsed.items())
    }


def normalize_config(raw: Dict[str, Any] | None) -> Dict[str, Any]:
    cfg: Dict[str, Any] = {
        "enabled": DEFAULT_CONFIG["enabled"],
        "layout": DEFAULT_CONFIG["layout"],
        "grab": DEFAULT_CONFIG["grab"],
        "custom_map_enabled": DEFAULT_CONFIG["custom_map_enabled"],
        "custom_map": {},
    }
    if isinstance(raw, dict):
        if isinstance(raw.get("enabled"), bool):
            cfg["enabled"] = raw["enabled"]
        layout = str(raw.get("layout", cfg["layout"])).lower()
        if layout in VALID_LAYOUTS:
            cfg["layout"] = layout
        if isinstance(raw.get("grab"), bool):
            cfg["grab"] = raw["grab"]
        if isinstance(raw.get("custom_map_enabled"), bool):
            cfg["custom_map_enabled"] = raw["custom_map_enabled"]
        if isinstance(raw.get("custom_map"), dict):
            cfg["custom_map"] = normalize_custom_map(raw["custom_map"])
    return cfg


def load_config(path: Path = CONFIG_PATH) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return normalize_config(data)
    except (OSError, json.JSONDecodeError):
        return normalize_config(None)


def save_config(cfg: Dict[str, Any], path: Path = CONFIG_PATH) -> Dict[str, Any]:
    normalized = normalize_config(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(normalized, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o664)
    os.replace(tmp, path)
    return normalized


def _write_runtime_json(payload: Dict[str, Any], path: Path) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except OSError:
        pass


def _load_runtime_json(path: Path) -> Dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def write_status(status: Dict[str, Any], path: Path = STATUS_PATH) -> None:
    _write_runtime_json(status, path)


def load_status(path: Path = STATUS_PATH) -> Dict[str, Any]:
    return _load_runtime_json(path)


def write_last_key(info: Dict[str, Any], path: Path = LAST_KEY_PATH) -> None:
    _write_runtime_json(info, path)


def load_last_key(path: Path = LAST_KEY_PATH) -> Dict[str, Any]:
    return _load_runtime_json(path)
