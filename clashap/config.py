"""Configuration management and Clash Meta (mihomo) YAML merging for ClashAP."""

from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path
from typing import Any

try:
    import yaml  # type: ignore
except ImportError:
    yaml = None

CONFIG_DIR = Path(os.environ.get("CLASHAP_CONFIG_DIR", "/etc/clashap"))
SETTINGS_PATH = CONFIG_DIR / "settings.json"
USER_CONFIG_PATH = CONFIG_DIR / "user_config.yaml"
RUNTIME_CONFIG_PATH = CONFIG_DIR / "runtime_config.yaml"
MIHOMO_HOME_DIR = Path(os.environ.get("CLASHAP_MIHOMO_HOME", "/var/lib/clashap"))

DEFAULT_SETTINGS: dict[str, Any] = {
    "ap_ssid": "CardputerAP",
    "ap_password": "cardputer",
    "ap_interface": "wlan0",
    "ap_con_name": "ClashAP",
    "ap_ip": "10.42.0.1",
    "sub_url": "",
    "sub_updated_at": "",
    "api_host": "127.0.0.1",
    "api_port": 9090,
    "api_secret": "",
    "web_port": 8088,
    "mixed_port": 7890,
    "mode": "rule",
}

FALLBACK_USER_YAML = """# ClashAP default fallback config (no subscription imported yet)
proxies: []
proxy-groups:
  - name: PROXY
    type: select
    proxies:
      - DIRECT
rules:
  - MATCH,DIRECT
"""

MANAGED_TOP_KEYS = {
    "mixed-port",
    "port",
    "socks-port",
    "redir-port",
    "tproxy-port",
    "allow-lan",
    "bind-address",
    "mode",
    "log-level",
    "ipv6",
    "external-controller",
    "secret",
    "dns",
    "tun",
}


def ensure_dirs() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    MIHOMO_HOME_DIR.mkdir(parents=True, exist_ok=True)


def load_settings() -> dict[str, Any]:
    data = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        try:
            loaded = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data.update(loaded)
        except Exception:
            pass
    return data


def save_settings(settings: dict[str, Any]) -> dict[str, Any]:
    ensure_dirs()
    merged = load_settings()
    merged.update(settings)
    pwd = str(merged.get("ap_password", "")).strip()
    if len(pwd) < 8:
        merged["ap_password"] = DEFAULT_SETTINGS["ap_password"]
    ssid = str(merged.get("ap_ssid", "")).strip()
    if not ssid:
        merged["ap_ssid"] = DEFAULT_SETTINGS["ap_ssid"]
    tmp = SETTINGS_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o640)
    tmp.replace(SETTINGS_PATH)
    return merged


def has_user_config() -> bool:
    if not USER_CONFIG_PATH.exists():
        return False
    text = USER_CONFIG_PATH.read_text(encoding="utf-8", errors="ignore").strip()
    if not text:
        return False
    if "no subscription imported yet" in text:
        return False
    return ("proxies:" in text or "proxy-providers:" in text)


def read_user_config() -> str:
    if USER_CONFIG_PATH.exists():
        return USER_CONFIG_PATH.read_text(encoding="utf-8", errors="ignore")
    return FALLBACK_USER_YAML


def write_user_config(yaml_text: str) -> None:
    ensure_dirs()
    text = yaml_text.strip()
    if not text:
        raise ValueError("配置内容不能为空")
    if yaml is not None:
        parsed = yaml.safe_load(text)
        if not isinstance(parsed, dict):
            raise ValueError("YAML 根节点必须是键值映射 (dict)")
    tmp = USER_CONFIG_PATH.with_suffix(".yaml.tmp")
    tmp.write_text(text + "\n", encoding="utf-8")
    os.chmod(tmp, 0o640)
    tmp.replace(USER_CONFIG_PATH)


def build_managed_overrides(settings: dict[str, Any]) -> dict[str, Any]:
    api_port = int(settings.get("api_port", 9090))
    mixed_port = int(settings.get("mixed_port", 7890))
    mode = str(settings.get("mode", "rule")).lower()
    if mode not in ("rule", "global", "direct"):
        mode = "rule"
    overrides: dict[str, Any] = {
        "mixed-port": mixed_port,
        "allow-lan": True,
        "bind-address": "*",
        "mode": mode,
        "log-level": "info",
        "ipv6": False,
        "external-controller": f"0.0.0.0:{api_port}",
        "dns": {
            "enable": True,
            "listen": "0.0.0.0:1053",
            "enhanced-mode": "fake-ip",
            "fake-ip-range": "198.18.0.1/16",
            "default-nameserver": ["223.5.5.5", "119.29.29.29"],
            "nameserver": [
                "https://doh.pub/dns-query",
                "https://dns.alidns.com/dns-query",
            ],
            "fallback": [
                "https://1.1.1.1/dns-query",
                "https://8.8.8.8/dns-query",
            ],
        },
        "tun": {
            "enable": True,
            "stack": "system",
            "auto-route": True,
            "auto-detect-interface": True,
            "dns-hijack": ["any:53", "tcp://any:53"],
        },
    }
    secret = str(settings.get("api_secret", "")).strip()
    if secret:
        overrides["secret"] = secret
    return overrides


def _strip_managed_yaml_blocks(raw: str) -> str:
    """Fallback pure-Python top-level YAML block stripper when PyYAML is absent."""
    out_lines: list[str] = []
    skipping = False
    for line in raw.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            if not skipping:
                out_lines.append(line)
            continue
        is_top_level = not line[0].isspace() and not line.startswith("-")
        if is_top_level:
            m = re.match(r"^([A-Za-z0-9_-]+)\s*:", line)
            if m and m.group(1) in MANAGED_TOP_KEYS:
                skipping = True
                continue
            skipping = False
        if not skipping:
            out_lines.append(line)
    return "\n".join(out_lines).strip()


def _format_overrides_yaml(overrides: dict[str, Any]) -> str:
    secret_line = f'secret: "{overrides["secret"]}"\n' if overrides.get("secret") else ""
    return f"""# Auto-generated by ClashAP for Cardputer Zero (mihomo TUN + AP router)
mixed-port: {overrides["mixed-port"]}
allow-lan: true
bind-address: "*"
mode: {overrides["mode"]}
log-level: info
ipv6: false
external-controller: {overrides["external-controller"]}
{secret_line}dns:
  enable: true
  listen: 0.0.0.0:1053
  enhanced-mode: fake-ip
  fake-ip-range: 198.18.0.1/16
  default-nameserver:
    - 223.5.5.5
    - 119.29.29.29
  nameserver:
    - https://doh.pub/dns-query
    - https://dns.alidns.com/dns-query
  fallback:
    - https://1.1.1.1/dns-query
    - https://8.8.8.8/dns-query
tun:
  enable: true
  stack: system
  auto-route: true
  auto-detect-interface: true
  dns-hijack:
    - any:53
    - tcp://any:53
"""


def generate_runtime_config(settings: dict[str, Any] | None = None) -> Path:
    ensure_dirs()
    cfg = settings if settings is not None else load_settings()
    raw_user = read_user_config()
    overrides = build_managed_overrides(cfg)

    if yaml is not None:
        parsed = yaml.safe_load(raw_user)
        if not isinstance(parsed, dict):
            parsed = yaml.safe_load(FALLBACK_USER_YAML)
        for k in ("port", "socks-port", "redir-port", "tproxy-port"):
            parsed.pop(k, None)
        user_dns = parsed.get("dns")
        if isinstance(user_dns, dict):
            merged_dns = dict(overrides["dns"])
            for keep_key in ("nameserver-policy", "fake-ip-filter", "direct-nameserver"):
                if keep_key in user_dns:
                    merged_dns[keep_key] = user_dns[keep_key]
            overrides["dns"] = merged_dns
        parsed.update(overrides)
        rendered = "# Auto-generated by ClashAP for Cardputer Zero\n" + yaml.safe_dump(
            parsed,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        )
    else:
        cleaned = _strip_managed_yaml_blocks(raw_user)
        if not cleaned:
            cleaned = FALLBACK_USER_YAML
        rendered = _format_overrides_yaml(overrides) + "\n" + cleaned + "\n"

    tmp = RUNTIME_CONFIG_PATH.with_suffix(".yaml.tmp")
    tmp.write_text(rendered, encoding="utf-8")
    os.chmod(tmp, 0o640)
    tmp.replace(RUNTIME_CONFIG_PATH)
    return RUNTIME_CONFIG_PATH


def fetch_subscription(url: str, timeout: int = 25) -> str:
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        raise ValueError("订阅链接必须以 http:// 或 https:// 开头")
    req = urllib.request.Request(
        clean_url,
        headers={
            "User-Agent": "clash.meta/1.19.36 mihomo/1.19.36",
            "Accept": "*/*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        raise ValueError("订阅返回内容为空")
    if "proxies:" not in text and "proxy-providers:" not in text:
        raise ValueError("返回内容不是有效的 Clash/mihomo YAML 配置（缺少 proxies 字段）")
    return text
