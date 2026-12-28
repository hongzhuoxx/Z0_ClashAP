"""System control for mihomo systemd service, NetworkManager AP hotspot, and network info."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime
from typing import Any

from .api import MihomoAPI
from .config import (
    RUNTIME_CONFIG_PATH,
    fetch_subscription,
    generate_runtime_config,
    has_user_config,
    load_settings,
    save_settings,
    write_user_config,
)

MIHOMO_SERVICE = "clashap-mihomo.service"
WEB_SERVICE = "clashap-web.service"


def _run(cmd: list[str], timeout: int = 15) -> tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except Exception as exc:
        return 1, "", str(exc)


def _systemctl_active(service: str) -> bool:
    rc, out, _ = _run(["systemctl", "is-active", service], timeout=5)
    return rc == 0 and out == "active"


def is_vpn_running() -> bool:
    return _systemctl_active(MIHOMO_SERVICE)


def is_web_running() -> bool:
    return _systemctl_active(WEB_SERVICE)


def start_vpn() -> tuple[bool, str]:
    settings = load_settings()
    generate_runtime_config(settings)
    rc, _, err = _run(["systemctl", "restart", MIHOMO_SERVICE], timeout=20)
    if rc != 0:
        return False, err or "启动 mihomo 服务失败"
    return True, "Clash Meta 已启动"


def stop_vpn() -> tuple[bool, str]:
    rc, _, err = _run(["systemctl", "stop", MIHOMO_SERVICE], timeout=15)
    if rc != 0:
        return False, err or "停止 mihomo 服务失败"
    return True, "Clash Meta 已关闭"


def reload_vpn() -> tuple[bool, str]:
    settings = load_settings()
    cfg_path = generate_runtime_config(settings)
    if not is_vpn_running():
        return True, "配置已生成（代理当前未启动）"
    api = MihomoAPI(
        host=str(settings.get("api_host", "127.0.0.1")),
        port=int(settings.get("api_port", 9090)),
        secret=str(settings.get("api_secret", "")),
    )
    if api.reload_config(str(cfg_path)):
        return True, "Clash Meta 配置已热重载"
    return start_vpn()


def is_ap_running() -> bool:
    settings = load_settings()
    con_name = str(settings.get("ap_con_name", "ClashAP"))
    rc, out, _ = _run(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"], timeout=5)
    if rc != 0:
        return False
    for line in out.splitlines():
        name = line.split(":", 1)[0]
        if name == con_name:
            return True
    return False


def _ensure_ap_forwarding(ap_iface: str) -> None:
    _run(["sysctl", "-w", "net.ipv4.ip_forward=1"], timeout=5)
    if shutil.which("iptables"):
        rc, _, _ = _run(["iptables", "-C", "FORWARD", "-i", ap_iface, "-j", "ACCEPT"], timeout=5)
        if rc != 0:
            _run(["iptables", "-I", "FORWARD", "1", "-i", ap_iface, "-j", "ACCEPT"], timeout=5)
        rc2, _, _ = _run(
            ["iptables", "-C", "FORWARD", "-o", ap_iface, "-m", "state", "--state", "RELATED,ESTABLISHED", "-j", "ACCEPT"],
            timeout=5,
        )
        if rc2 != 0:
            _run(
                ["iptables", "-I", "FORWARD", "1", "-o", ap_iface, "-m", "state", "--state", "RELATED,ESTABLISHED", "-j", "ACCEPT"],
                timeout=5,
            )


def start_ap() -> tuple[bool, str]:
    if not shutil.which("nmcli"):
        return False, "系统未安装 NetworkManager (nmcli)"
    settings = load_settings()
    ssid = str(settings.get("ap_ssid", "CardputerAP"))
    password = str(settings.get("ap_password", "cardputer"))
    iface = str(settings.get("ap_interface", "wlan0"))
    con_name = str(settings.get("ap_con_name", "ClashAP"))

    if len(password) < 8:
        return False, "热点密码至少需要 8 位字符"

    _run(["nmcli", "connection", "down", con_name], timeout=8)
    _run(["nmcli", "connection", "delete", con_name], timeout=8)

    rc, _, err = _run(
        [
            "nmcli",
            "device",
            "wifi",
            "hotspot",
            "ifname",
            iface,
            "con-name",
            con_name,
            "ssid",
            ssid,
            "password",
            password,
        ],
        timeout=25,
    )
    if rc != 0:
        return False, err or "开启 Wi-Fi 热点失败"

    _ensure_ap_forwarding(iface)
    return True, f"热点 {ssid} 已开启"


def stop_ap() -> tuple[bool, str]:
    settings = load_settings()
    con_name = str(settings.get("ap_con_name", "ClashAP"))
    rc, _, err = _run(["nmcli", "connection", "down", con_name], timeout=12)
    if rc != 0 and is_ap_running():
        return False, err or "关闭热点失败"
    return True, "Wi-Fi 热点已关闭"


def get_ap_clients(iface: str = "wlan0") -> int:
    # Prefer 'iw dev wlan0 station dump' for exact Wi-Fi associated stations
    if shutil.which("iw"):
        rc, out, _ = _run(["iw", "dev", iface, "station", "dump"], timeout=4)
        if rc == 0:
            return len(re.findall(r"^Station\s+", out, flags=re.MULTILINE))
    rc, out, _ = _run(["ip", "neigh", "show", "dev", iface], timeout=4)
    if rc == 0:
        count = 0
        for line in out.splitlines():
            if any(st in line for st in ("REACHABLE", "STALE", "DELAY")):
                count += 1
        return count
    return 0


def get_interface_ip(iface: str) -> str:
    rc, out, _ = _run(["ip", "-4", "-o", "addr", "show", "dev", iface], timeout=4)
    if rc != 0:
        return ""
    m = re.search(r"inet\s+(\d+\.\d+\.\d+\.\d+)", out)
    return m.group(1) if m else ""


def get_upstream_interface() -> str:
    rc, out, _ = _run(["ip", "route", "show", "default"], timeout=4)
    if rc == 0:
        for line in out.splitlines():
            m = re.search(r"\bdev\s+(\S+)", line)
            if m:
                dev = m.group(1)
                if dev not in ("Meta", "utun", "tun0"):
                    return dev
    for cand in ("eth0", "end0", "enp1s0", "usb0", "wlan0"):
        if get_interface_ip(cand):
            return cand
    return "none"


def get_primary_ip() -> str:
    for cand in ("eth0", "end0", "usb0"):
        ip = get_interface_ip(cand)
        if ip:
            return ip
    if is_ap_running():
        ip = get_interface_ip(str(load_settings().get("ap_interface", "wlan0")))
        return ip or str(load_settings().get("ap_ip", "10.42.0.1"))
    ip = get_interface_ip("wlan0")
    if ip:
        return ip
    return "127.0.0.1"


def update_subscription(url: str | None = None) -> tuple[bool, str]:
    settings = load_settings()
    target_url = (url or settings.get("sub_url") or "").strip()
    if not target_url:
        return False, "未配置订阅链接，请在 Web 管理页填写"
    try:
        yaml_text = fetch_subscription(target_url)
        write_user_config(yaml_text)
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        save_settings({"sub_url": target_url, "sub_updated_at": now})
        ok, msg = reload_vpn()
        return ok, f"订阅更新成功（{now}）" if ok else f"订阅已保存但重载失败: {msg}"
    except Exception as exc:
        return False, f"更新订阅失败: {exc}"


def get_status() -> dict[str, Any]:
    settings = load_settings()
    vpn_on = is_vpn_running()
    ap_on = is_ap_running()
    web_on = is_web_running()
    api = MihomoAPI(
        host=str(settings.get("api_host", "127.0.0.1")),
        port=int(settings.get("api_port", 9090)),
        secret=str(settings.get("api_secret", "")),
    )
    mode = str(settings.get("mode", "rule"))
    up_bps, down_bps = 0, 0
    mihomo_ver = ""
    if vpn_on:
        cfgs = api.get_configs()
        if cfgs.get("mode"):
            mode = str(cfgs["mode"]).lower()
        up_bps, down_bps = api.get_traffic_snapshot(timeout=0.9)
        mihomo_ver = api.get_version()

    ap_iface = str(settings.get("ap_interface", "wlan0"))
    ap_ip = get_interface_ip(ap_iface) if ap_on else str(settings.get("ap_ip", "10.42.0.1"))
    clients = get_ap_clients(ap_iface) if ap_on else 0
    upstream = get_upstream_interface()
    primary_ip = get_primary_ip()

    return {
        "vpn_on": vpn_on,
        "ap_on": ap_on,
        "web_on": web_on,
        "mode": mode,
        "up_bps": up_bps,
        "down_bps": down_bps,
        "mihomo_version": mihomo_ver,
        "ap_ssid": str(settings.get("ap_ssid", "CardputerAP")),
        "ap_password": str(settings.get("ap_password", "cardputer")),
        "ap_ip": ap_ip or "10.42.0.1",
        "ap_clients": clients,
        "upstream": upstream,
        "primary_ip": primary_ip,
        "web_port": int(settings.get("web_port", 8088)),
        "has_user_config": has_user_config(),
        "sub_url": str(settings.get("sub_url", "")),
        "sub_updated_at": str(settings.get("sub_updated_at", "")),
        "runtime_config": str(RUNTIME_CONFIG_PATH),
    }
