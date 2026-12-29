"""CLI controller (clashap-ctl) for Z0_ClashAP."""

from __future__ import annotations

import argparse
import json
import sys

from .api import MihomoAPI
from .config import generate_runtime_config, load_settings, save_settings
from .system import (
    get_ap_client_list,
    get_local_ipv4_addresses,
    get_status,
    is_ap_running,
    is_vpn_running,
    reload_vpn,
    start_ap,
    start_vpn,
    stop_ap,
    stop_vpn,
    update_subscription,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clashap-ctl", description="Z0_ClashAP CLI controller")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_vpn = sub.add_parser("vpn", help="Control Clash Meta (mihomo) service")
    p_vpn.add_argument("action", choices=["on", "off", "toggle", "reload", "status"])

    p_ap = sub.add_parser("ap", help="Control Wi-Fi AP Hotspot")
    p_ap.add_argument("action", choices=["on", "off", "toggle", "status"])

    p_mode = sub.add_parser("mode", help="Set Clash proxy mode")
    p_mode.add_argument("value", choices=["rule", "global", "direct"])

    p_sub = sub.add_parser("sub", help="Manage Clash subscription")
    p_sub.add_argument("action", choices=["update"])
    p_sub.add_argument("url", nargs="?", default=None)

    sub.add_parser("supervise", help="Run the non-root control daemon (clashap-mihomo.service)")

    p_cfg = sub.add_parser("config", help="Generate runtime config")
    p_cfg.add_argument("action", choices=["gen"])

    p_st = sub.add_parser("status", help="Show overall status")
    sub.add_parser("ips", help="Show local IPs and connected AP clients")
    sub.add_parser("nodes", help="List proxy groups and node counts")
    p_st.add_argument("--json", action="store_true", dest="as_json")

    args = parser.parse_args(argv)

    if args.cmd == "supervise":
        import os
        os.environ["CLASHAP_DIRECT"] = "1"
        from .supervisor import serve
        return serve()

    if args.cmd == "vpn":
        if args.action == "status":
            print("on" if is_vpn_running() else "off")
            return 0
        if args.action == "toggle":
            ok, msg = stop_vpn() if is_vpn_running() else start_vpn()
        elif args.action == "on":
            ok, msg = start_vpn()
        elif args.action == "off":
            ok, msg = stop_vpn()
        else:
            ok, msg = reload_vpn()
        print(msg)
        return 0 if ok else 1

    if args.cmd == "ap":
        if args.action == "status":
            print("on" if is_ap_running() else "off")
            return 0
        if args.action == "toggle":
            ok, msg = stop_ap() if is_ap_running() else start_ap()
        elif args.action == "on":
            ok, msg = start_ap()
        else:
            ok, msg = stop_ap()
        print(msg)
        return 0 if ok else 1

    if args.cmd == "mode":
        settings = save_settings({"mode": args.value})
        api = MihomoAPI(
            host=str(settings.get("api_host", "127.0.0.1")),
            port=int(settings.get("api_port", 9090)),
            secret=str(settings.get("api_secret", "")),
        )
        if is_vpn_running():
            api.set_mode(args.value)
        print(f"代理模式已切换为 {args.value}")
        return 0

    if args.cmd == "sub":
        ok, msg = update_subscription(args.url)
        print(msg)
        return 0 if ok else 1

    if args.cmd == "config":
        path = generate_runtime_config()
        print(f"已生成运行配置: {path}")
        return 0

    if args.cmd == "ips":
        from .system import is_ap_running
        ap_on = is_ap_running()
        print("本机 IP:")
        ips = get_local_ipv4_addresses(ap_on)
        if not ips:
            print("  (无)")
        for it in ips:
            print(f"  {it['label']} ({it['iface']}): {it['ip']}")
        iface = str(load_settings().get("ap_interface", "wlan0"))
        clients = get_ap_client_list(iface) if ap_on else []
        print(f"已连设备 ({len(clients)})" + ("" if ap_on else " - 热点未开启") + ":")
        for c in clients:
            name = c.get("hostname") or "-"
            print(f"  {c.get('ip') or '-':<15}  {name:<20}  {c.get('mac', '')}")
        return 0

    if args.cmd == "nodes":
        from .nodes import get_groups
        from .system import is_vpn_running
        settings = load_settings()
        api = MihomoAPI(
            host=str(settings.get("api_host", "127.0.0.1")),
            port=int(settings.get("api_port", 9090)),
            secret=str(settings.get("api_secret", "")),
        )
        res = get_groups(api, is_vpn_running())
        print(f"source: {res['source']}  vpn: {'on' if is_vpn_running() else 'off'}  groups: {len(res['groups'])}")
        for g in res["groups"]:
            print(f"  [{g.get('type', '')}] {g['name']}: {len(g['nodes'])} nodes, now={g.get('now', '')}")
        return 0

    if args.cmd == "status":
        st = get_status()
        if args.as_json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
        else:
            print(f"VPN: {'ON' if st['vpn_on'] else 'OFF'} ({st['mode']})")
            print(f"AP : {'ON' if st['ap_on'] else 'OFF'} ({st['ap_ssid']}, {st['ap_clients']} clients)")
            print(f"Web: http://{st['primary_ip']}:{st['web_port']} ({'ON' if st['web_on'] else 'OFF'})")
            for it in st.get("local_ips", []):
                print(f"IP : {it['label']} ({it['iface']}) {it['ip']}")
            for c in st.get("ap_client_list", []):
                print(f"CLI: {c.get('ip') or '-'} {c.get('hostname') or '-'} {c.get('mac', '')}")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
