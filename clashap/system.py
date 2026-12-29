"""System control for mihomo systemd service, NetworkManager AP hotspot, and network info."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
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


def _direct() -> bool:
    """True inside the control daemon (or when explicitly requested)."""
    return os.environ.get("CLASHAP_DIRECT") == "1"


def _call(cmd: str, fallback: str) -> tuple[bool, str]:
    from .supervisor import request

    resp = request(cmd)
    if resp is None:
        return False, fallback
    return bool(resp.get("ok")), str(resp.get("message", ""))


_NO_DAEMON = "后台控制服务未运行，请执行 sudo systemctl restart clashap-mihomo"


def is_vpn_running() -> bool:
    if _direct():
        return _mihomo_process_running()
    from .supervisor import request

    resp = request("vpn_status", timeout=5)
    if resp is not None and "running" in resp:
        return bool(resp.get("running"))
    # Daemon unreachable: fall back to looking for our own mihomo process.
    return _mihomo_process_running()


def _mihomo_process_running() -> bool:
    rc, out, _ = _run(["pgrep", "-f", "^/usr/lib/clashap/mihomo"], timeout=4)
    return rc == 0 and bool(out.strip())


def is_web_running() -> bool:
    return _systemctl_active(WEB_SERVICE)


def start_vpn() -> tuple[bool, str]:
    if not _direct():
        return _call("vpn_on", _NO_DAEMON)
    return _start_vpn_direct()


def _start_vpn_direct() -> tuple[bool, str]:
    settings = load_settings()
    generate_runtime_config(settings)
    rc, _, err = _run(["systemctl", "restart", MIHOMO_SERVICE], timeout=20)
    if rc != 0:
        return False, err or "启动 mihomo 服务失败"
    return True, "Clash Meta 已启动"


def stop_vpn() -> tuple[bool, str]:
    if not _direct():
        return _call("vpn_off", _NO_DAEMON)
    rc, _, err = _run(["systemctl", "stop", MIHOMO_SERVICE], timeout=15)
    if rc != 0:
        return False, err or "停止 mihomo 服务失败"
    return True, "Clash Meta 已关闭"


def reload_vpn() -> tuple[bool, str]:
    if not _direct():
        return _call("vpn_reload", _NO_DAEMON)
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
    return _start_vpn_direct()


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
    if not _direct():
        return _call("ap_on", _NO_DAEMON)
    return _start_ap_direct()


def _start_ap_direct() -> tuple[bool, str]:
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
    if not _direct():
        return _call("ap_off", _NO_DAEMON)
    return _stop_ap_direct()


def _stop_ap_direct() -> tuple[bool, str]:
    settings = load_settings()
    con_name = str(settings.get("ap_con_name", "ClashAP"))
    rc, _, err = _run(["nmcli", "connection", "down", con_name], timeout=12)
    if rc != 0 and is_ap_running():
        return False, err or "关闭热点失败"
    return True, "Wi-Fi 热点已关闭"


LEASE_GLOBS = (
    "/var/lib/NetworkManager/dnsmasq-*.leases",
    "/run/NetworkManager/dnsmasq-*.leases",
    "/var/lib/misc/dnsmasq.leases",
)
GOOD_NEIGH_STATES = ("REACHABLE", "STALE", "DELAY", "PROBE", "PERMANENT")
_MAC_RE = re.compile(r"^[0-9a-f]{2}(?::[0-9a-f]{2}){5}$")
_IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def parse_dnsmasq_leases(text: str) -> list[dict[str, str]]:
    """Parse dnsmasq lease lines: '<expiry> <mac> <ip> <hostname> <client-id>'."""
    out: list[dict[str, str]] = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        mac = parts[1].lower()
        ip = parts[2]
        if not _MAC_RE.match(mac) or not _IPV4_RE.match(ip):
            continue
        host = parts[3]
        if host == "*":
            host = ""
        out.append({"ip": ip, "mac": mac, "hostname": host})
    return out


def parse_ip_neigh(text: str) -> list[dict[str, str]]:
    """Parse 'ip -4 neigh show' lines -> [{ip, mac, state}] (skips entries without lladdr)."""
    out: list[dict[str, str]] = []
    for line in text.splitlines():
        parts = line.split()
        if not parts or not _IPV4_RE.match(parts[0]):
            continue
        mac = ""
        if "lladdr" in parts:
            i = parts.index("lladdr")
            if i + 1 < len(parts):
                mac = parts[i + 1].lower()
        state = parts[-1].upper() if len(parts) > 1 else ""
        out.append({"ip": parts[0], "mac": mac, "state": state})
    return out


def parse_iw_stations(text: str) -> list[str]:
    """Parse 'iw dev wlan0 station dump' -> list of associated station MACs."""
    return [m.lower() for m in re.findall(r"^Station\s+([0-9a-fA-F:]{17})", text, flags=re.MULTILINE)]


def _ip_sort_key(ip: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in ip.split("."))
    except Exception:
        return (999, 999, 999, 999)


def short_mac(mac: str) -> str:
    parts = mac.split(":")
    return ":".join(parts[-3:]) if len(parts) == 6 else mac


def merge_ap_clients(
    leases: list[dict[str, str]],
    neigh: list[dict[str, str]],
    stations: list[str] | None,
) -> list[dict[str, str]]:
    """Merge lease / neighbour / associated-station data into [{ip, mac, hostname}]."""
    by_mac: dict[str, dict[str, str]] = {}
    no_mac: list[dict[str, str]] = []

    for l in leases:
        by_mac[l["mac"]] = {"ip": l["ip"], "mac": l["mac"], "hostname": l.get("hostname", "")}

    for n in neigh:
        good = n["state"] in GOOD_NEIGH_STATES
        mac = n["mac"]
        if not mac:
            continue
        if mac in by_mac:
            if not by_mac[mac]["ip"]:
                by_mac[mac]["ip"] = n["ip"]
        elif good:
            by_mac[mac] = {"ip": n["ip"], "mac": mac, "hostname": ""}

    if stations is not None:
        assoc = set(stations)
        # Keep only currently associated stations; add associated ones we know nothing else about
        by_mac = {m: c for m, c in by_mac.items() if m in assoc}
        for m in assoc:
            by_mac.setdefault(m, {"ip": "", "mac": m, "hostname": ""})
    else:
        # Without iw: drop lease entries whose neighbour state is FAILED/INCOMPLETE and nothing else
        bad = {n["mac"] for n in neigh if n["state"] in ("FAILED", "INCOMPLETE") and n["mac"]}
        good_macs = {n["mac"] for n in neigh if n["state"] in GOOD_NEIGH_STATES and n["mac"]}
        by_mac = {m: c for m, c in by_mac.items() if not (m in bad and m not in good_macs)}

    result = list(by_mac.values()) + no_mac
    result.sort(key=lambda c: (_ip_sort_key(c["ip"]) if c["ip"] else (998, 0, 0, 0), c["mac"]))
    return result


def _read_lease_files(iface: str) -> list[dict[str, str]]:
    import glob as _glob

    paths: list[str] = []
    for pattern in LEASE_GLOBS:
        paths.extend(sorted(_glob.glob(pattern)))
    # Prefer the lease file for this interface when several exist
    specific = [p for p in paths if iface in os.path.basename(p)]
    chosen = specific or paths
    leases: list[dict[str, str]] = []
    for p in chosen:
        try:
            leases.extend(parse_dnsmasq_leases(Path(p).read_text(encoding="utf-8", errors="ignore")))
        except Exception:
            continue
    return leases


def get_ap_client_list(iface: str = "wlan0") -> list[dict[str, str]]:
    """Connected Wi-Fi AP clients: [{ip, mac, hostname}], sorted by IP."""
    leases = _read_lease_files(iface)
    rc, out, _ = _run(["ip", "-4", "neigh", "show", "dev", iface], timeout=4)
    neigh = parse_ip_neigh(out) if rc == 0 else []
    stations: list[str] | None = None
    if shutil.which("iw"):
        rc2, out2, _ = _run(["iw", "dev", iface, "station", "dump"], timeout=4)
        if rc2 == 0:
            stations = parse_iw_stations(out2)
    return merge_ap_clients(leases, neigh, stations)


def get_ap_clients(iface: str = "wlan0") -> int:
    return len(get_ap_client_list(iface))


def parse_ip_addr(text: str) -> list[dict[str, str]]:
    """Parse 'ip -4 -o addr show' -> [{iface, ip}] for non-loopback, non-TUN interfaces."""
    out: list[dict[str, str]] = []
    for line in text.splitlines():
        m = re.match(r"^\d+:\s+(\S+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)", line)
        if not m:
            continue
        iface = m.group(1).split("@", 1)[0]
        ip = m.group(2)
        if iface == "lo" or ip.startswith("127."):
            continue
        if iface in ("Meta",) or iface.startswith(("tun", "utun", "Meta", "clash", "mihomo", "docker", "veth", "br-")):
            continue
        out.append({"iface": iface, "ip": ip})
    return out


def classify_iface(iface: str, ap_iface: str = "wlan0", ap_on: bool = False) -> tuple[str, str]:
    """Return (kind, Chinese label) for an interface."""
    if iface.startswith(("eth", "en", "usb")):
        return "ethernet", "网口"
    if iface.startswith(("wlan", "wlp", "wl")):
        if ap_on and iface == ap_iface:
            return "ap", "热点"
        return "wifi", "Wi-Fi"
    return "other", iface


def get_local_ipv4_addresses(ap_on: bool | None = None) -> list[dict[str, str]]:
    """Current device IPv4 addresses: [{iface, ip, kind, label}], ethernet first."""
    settings = load_settings()
    ap_iface = str(settings.get("ap_interface", "wlan0"))
    if ap_on is None:
        ap_on = is_ap_running()
    rc, out, _ = _run(["ip", "-4", "-o", "addr", "show"], timeout=4)
    items = parse_ip_addr(out) if rc == 0 else []
    result: list[dict[str, str]] = []
    for it in items:
        kind, label = classify_iface(it["iface"], ap_iface, bool(ap_on))
        result.append({"iface": it["iface"], "ip": it["ip"], "kind": kind, "label": label})
    order = {"ethernet": 0, "wifi": 1, "ap": 2, "other": 3}
    result.sort(key=lambda r: (order.get(r["kind"], 9), r["iface"]))
    return result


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
    client_list = get_ap_client_list(ap_iface) if ap_on else []
    clients = len(client_list)
    upstream = get_upstream_interface()
    primary_ip = get_primary_ip()
    local_ips = get_local_ipv4_addresses(ap_on)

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
        "ap_client_list": client_list,
        "local_ips": local_ips,
        "upstream": upstream,
        "primary_ip": primary_ip,
        "web_port": int(settings.get("web_port", 8088)),
        "has_user_config": has_user_config(),
        "sub_url": str(settings.get("sub_url", "")),
        "sub_updated_at": str(settings.get("sub_updated_at", "")),
        "runtime_config": str(RUNTIME_CONFIG_PATH),
    }
