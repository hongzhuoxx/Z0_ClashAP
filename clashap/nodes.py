"""Proxy group / node discovery for ClashAP.

Works in two modes:
- live: reads mihomo REST API (/proxies, /providers/proxies) while Clash Meta runs;
- offline: parses /etc/clashap/user_config.yaml so nodes are visible even when
  Clash Meta is stopped (read-only, with a hint to start it).
"""

from __future__ import annotations

import re
from typing import Any

from .api import MihomoAPI
from .config import has_user_config, read_user_config

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover
    yaml = None

BUILTIN = {"DIRECT", "REJECT", "REJECT-DROP", "PASS", "COMPATIBLE"}
GROUP_TYPES = {"Selector", "URLTest", "Fallback", "LoadBalance", "Relay", "Smart"}
SELECTABLE_TYPES = {"Selector"}


def _delay_from_history(hist: Any) -> int | None:
    if isinstance(hist, list) and hist:
        last = hist[-1]
        if isinstance(last, dict):
            try:
                return int(last.get("delay", 0))
            except Exception:
                return None
    return None


def groups_from_api(api: MihomoAPI) -> list[dict[str, Any]]:
    """All proxy groups from a running mihomo, including GLOBAL as a fallback."""
    try:
        data = api._request("GET", "/proxies", timeout=2.0)
    except Exception:
        return []
    proxies = data.get("proxies", {}) if isinstance(data, dict) else {}
    if not isinstance(proxies, dict):
        return []

    provider_delay: dict[str, int | None] = {}
    try:
        pdata = api._request("GET", "/providers/proxies", timeout=2.0)
        provs = pdata.get("providers", {}) if isinstance(pdata, dict) else {}
        for pname, pinfo in (provs or {}).items():
            if not isinstance(pinfo, dict) or pname == "default":
                continue
            for n in pinfo.get("proxies", []) or []:
                if isinstance(n, dict) and n.get("name") and n["name"] not in proxies:
                    proxies[n["name"]] = n
    except Exception:
        pass

    groups: list[dict[str, Any]] = []
    for name, info in proxies.items():
        if not isinstance(info, dict):
            continue
        gtype = str(info.get("type", ""))
        if gtype not in GROUP_TYPES and not isinstance(info.get("all"), list):
            continue
        nodes = []
        for node_name in info.get("all", []) or []:
            ninfo = proxies.get(node_name, {})
            if not isinstance(ninfo, dict):
                ninfo = {}
            delay = _delay_from_history(ninfo.get("history"))
            if delay is None:
                delay = _delay_from_history(provider_delay.get(node_name))
            nodes.append({"name": node_name, "type": str(ninfo.get("type", "")), "delay": delay})
        groups.append(
            {
                "name": name,
                "type": gtype,
                "now": str(info.get("now", "")),
                "selectable": gtype in SELECTABLE_TYPES,
                "nodes": nodes,
            }
        )

    non_global = [g for g in groups if g["name"] != "GLOBAL"]
    # If the subscription defines no groups of its own, GLOBAL is the only way to pick a node.
    if not non_global:
        return [g for g in groups if g["name"] == "GLOBAL"]

    def sort_key(g: dict[str, Any]) -> tuple[int, int, str]:
        pri = ("节点选择", "PROXY", "Proxy", "proxy", "🚀 节点选择", "Select", "手动切换", "国外流量")
        return (0 if g["selectable"] else 1, 0 if g["name"] in pri else 1, g["name"])

    non_global.sort(key=sort_key)
    glob = [g for g in groups if g["name"] == "GLOBAL"]
    return non_global + glob


# ---------------- offline YAML parsing ----------------

def _unquote(v: str) -> str:
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        return v[1:-1]
    return v


def _split_flow_items(s: str) -> list[str]:
    items, buf, q, depth = [], "", "", 0
    for ch in s:
        if q:
            buf += ch
            if ch == q:
                q = ""
        elif ch in "'\"":
            q = ch
            buf += ch
        elif ch in "[{":
            depth += 1
            buf += ch
        elif ch in "]}":
            depth -= 1
            buf += ch
        elif ch == "," and depth == 0:
            items.append(buf)
            buf = ""
        else:
            buf += ch
    if buf.strip():
        items.append(buf)
    return [i.strip() for i in items if i.strip()]


def _parse_simple_yaml(text: str) -> dict[str, Any]:
    """Tiny parser for the subset used by Clash configs (lists of maps / scalars)."""
    result: dict[str, Any] = {"proxies": [], "proxy-groups": []}
    section = None
    current: dict[str, Any] | None = None
    sublist_key: str | None = None
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        line = raw.strip()
        if indent == 0:
            m = re.match(r"^([A-Za-z0-9_-]+)\s*:(.*)$", line)
            section = m.group(1) if m else None
            current = None
            sublist_key = None
            continue
        if section not in ("proxies", "proxy-groups"):
            continue
        if line.startswith("- "):
            item = line[2:].strip()
            if sublist_key and current is not None and indent >= 4 and not item.startswith("{"):
                # list item under a group key (proxies / use)
                if ":" not in item or item.startswith(("'", '"')):
                    current.setdefault(sublist_key, []).append(_unquote(item))
                    continue
            current = {}
            result[section].append(current)
            sublist_key = None
            if item.startswith("{"):
                inner = item.strip("{} ")
                for part in _split_flow_items(inner):
                    k, _, v = part.partition(":")
                    k = k.strip()
                    v = v.strip()
                    if v.startswith("["):
                        current[k] = [_unquote(x) for x in _split_flow_items(v.strip("[] "))]
                    else:
                        current[k] = _unquote(v)
                continue
            if ":" in item:
                k, _, v = item.partition(":")
                current[k.strip()] = _unquote(v)
            continue
        if current is None:
            continue
        m = re.match(r"^([A-Za-z0-9_-]+)\s*:(.*)$", line)
        if not m:
            continue
        k, v = m.group(1), m.group(2).strip()
        if v == "":
            sublist_key = k
            current.setdefault(k, [])
        elif v.startswith("["):
            current[k] = [_unquote(x) for x in _split_flow_items(v.strip("[] "))]
            sublist_key = None
        else:
            current[k] = _unquote(v)
            sublist_key = None
    return result


def parse_config_groups(text: str) -> list[dict[str, Any]]:
    """Offline view of groups/nodes from a Clash YAML config."""
    parsed: Any = None
    if yaml is not None:
        try:
            parsed = yaml.safe_load(text)
        except Exception:
            parsed = None
    if not isinstance(parsed, dict):
        parsed = _parse_simple_yaml(text)

    proxy_names: list[str] = []
    for p in parsed.get("proxies") or []:
        if isinstance(p, dict) and p.get("name"):
            proxy_names.append(str(p["name"]))
        elif isinstance(p, str):
            proxy_names.append(p)

    groups: list[dict[str, Any]] = []
    for g in parsed.get("proxy-groups") or []:
        if not isinstance(g, dict) or not g.get("name"):
            continue
        members = [str(x) for x in (g.get("proxies") or []) if isinstance(x, (str, int))]
        uses = g.get("use") or []
        gtype_raw = str(g.get("type", "select")).lower()
        gtype = {"select": "Selector", "url-test": "URLTest", "fallback": "Fallback",
                 "load-balance": "LoadBalance", "relay": "Relay"}.get(gtype_raw, gtype_raw)
        nodes = [{"name": m, "type": "", "delay": None} for m in members]
        for u in uses if isinstance(uses, list) else []:
            nodes.append({"name": f"[provider] {u}", "type": "Provider", "delay": None})
        groups.append({
            "name": str(g["name"]),
            "type": gtype,
            "now": "",
            "selectable": gtype == "Selector",
            "nodes": nodes,
        })

    if proxy_names:
        groups.append({
            "name": "全部节点",
            "type": "Selector",
            "now": "",
            "selectable": False,
            "nodes": [{"name": n, "type": "", "delay": None} for n in proxy_names],
        })
    return groups


def get_groups(api: MihomoAPI, vpn_on: bool) -> dict[str, Any]:
    """Return {source: live|config|none, groups: [...]}."""
    if vpn_on:
        groups = groups_from_api(api)
        if groups:
            return {"source": "live", "groups": groups}
    if has_user_config():
        groups = parse_config_groups(read_user_config())
        if groups:
            return {"source": "config", "groups": groups}
    return {"source": "none", "groups": []}
