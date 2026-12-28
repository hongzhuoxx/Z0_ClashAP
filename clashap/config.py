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
    # Always manage the API secret (empty by default) so a secret baked into a
    # subscription cannot lock ClashAP's own UI / Web UI out of 127.0.0.1:9090.
    overrides["secret"] = str(settings.get("api_secret", "") or "").strip()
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


def _format_overrides_yaml(overrides: dict[str, Any], user_dns_text: str = "") -> str:
    secret_line = f'secret: "{overrides["secret"]}"\n' if overrides.get("secret") else ""
    text = f"""# Auto-generated by ClashAP for Cardputer Zero (mihomo TUN + AP router)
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
{{USER_DNS_EXTRA}}tun:
  enable: true
  stack: system
  auto-route: true
  auto-detect-interface: true
  dns-hijack:
    - any:53
    - tcp://any:53
"""
    return text.replace("{USER_DNS_EXTRA}", _dns_extra_lines(user_dns_text))


def _extract_top_level_block(raw: str, key: str) -> str:
    """Return the body lines of a top-level YAML mapping key (fallback path without PyYAML)."""
    lines = raw.splitlines()
    body: list[str] = []
    inside = False
    for line in lines:
        if not inside:
            if re.match(r"^" + re.escape(key) + r"\s*:\s*$", line):
                inside = True
            continue
        if line.strip() and not line[0].isspace():
            break
        body.append(line)
    return "\n".join(body)


def _dns_extra_lines(user_dns_text: str) -> str:
    """User dns sub-keys except enable/listen, for the no-PyYAML fallback."""
    out: list[str] = []
    skip = False
    for line in user_dns_text.splitlines():
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= 2:
            k = line.strip().split(":", 1)[0].strip()
            skip = k in ("enable", "listen")
        if not skip:
            out.append(line.rstrip())
    return ("\n".join(out) + "\n") if out else ""


def merge_dns(user_dns: Any, managed_dns: dict[str, Any]) -> dict[str, Any]:
    """Keep every user/subscription DNS field, overlaying only ClashAP requirements.

    Subscriptions often ship dns.proxy-server-nameserver (custom DoH used to resolve
    proxy node domains). Dropping it makes every node time out with
    'dns resolve failed', so user fields always win except for the keys we must own.
    """
    import copy

    merged: dict[str, Any] = copy.deepcopy(user_dns) if isinstance(user_dns, dict) else {}
    # Defaults only when the subscription does not provide them
    for key in ("enhanced-mode", "fake-ip-range", "default-nameserver", "nameserver", "fallback"):
        if key in managed_dns and not merged.get(key):
            merged[key] = copy.deepcopy(managed_dns[key])
    # Union fake-ip-filter (user entries first)
    user_filter = merged.get("fake-ip-filter") or []
    if not isinstance(user_filter, list):
        user_filter = [user_filter]
    extra_filter = managed_dns.get("fake-ip-filter") or []
    combined = list(user_filter) + [x for x in extra_filter if x not in user_filter]
    if combined:
        merged["fake-ip-filter"] = combined
    # ClashAP-owned keys
    merged["enable"] = True
    merged["listen"] = managed_dns.get("listen", "0.0.0.0:1053")
    return merged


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
        overrides["dns"] = merge_dns(parsed.get("dns"), overrides["dns"])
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
        user_dns_text = _extract_top_level_block(raw_user, "dns")
        rendered = _format_overrides_yaml(overrides, user_dns_text) + "\n" + cleaned + "\n"

    tmp = RUNTIME_CONFIG_PATH.with_suffix(".yaml.tmp")
    tmp.write_text(rendered, encoding="utf-8")
    os.chmod(tmp, 0o640)
    tmp.replace(RUNTIME_CONFIG_PATH)
    return RUNTIME_CONFIG_PATH


SUBSCRIPTION_USER_AGENTS = (
    "clash.meta/v1.19.36",
    "clash-meta",
    "ClashMeta/1.19.36 mihomo",
    "ClashforWindows/0.20.39",
)


def _try_b64_decode(text: str) -> str | None:
    import base64

    compact = "".join(text.split())
    if not compact or len(compact) < 8:
        return None
    if not re.fullmatch(r"[A-Za-z0-9+/=_-]+", compact):
        return None
    compact = compact.replace("-", "+").replace("_", "/")
    compact += "=" * (-len(compact) % 4)
    try:
        raw = base64.b64decode(compact, validate=False)
        return raw.decode("utf-8", errors="strict")
    except Exception:
        return None


SHARE_LINK_SCHEMES = (
    "ss://", "ssr://", "vmess://", "vless://", "trojan://", "hysteria://", "hysteria2://",
    "hy2://", "tuic://", "wireguard://", "wg://", "socks5://", "http://", "https://", "anytls://",
)


def _b64_str(data: str) -> str:
    import base64

    data = data.strip().replace("-", "+").replace("_", "/")
    data += "=" * (-len(data) % 4)
    return base64.b64decode(data).decode("utf-8", errors="replace")


def _parse_share_link(link: str) -> dict[str, Any] | None:
    """Convert a share link (ss/vmess/vless/trojan/hysteria2/tuic) into a mihomo proxy dict."""
    from urllib.parse import parse_qs, unquote, urlsplit

    link = link.strip()
    try:
        if link.startswith("vmess://"):
            import json as _json

            info = _json.loads(_b64_str(link[len("vmess://"):]))
            name = str(info.get("ps") or info.get("name") or info.get("add"))
            proxy: dict[str, Any] = {
                "name": name,
                "type": "vmess",
                "server": str(info.get("add")),
                "port": int(info.get("port")),
                "uuid": str(info.get("id")),
                "alterId": int(info.get("aid") or 0),
                "cipher": str(info.get("scy") or "auto"),
                "udp": True,
            }
            net = str(info.get("net") or "tcp")
            if net and net != "tcp":
                proxy["network"] = net
            if str(info.get("tls") or "").lower() in ("tls", "true", "1"):
                proxy["tls"] = True
                if info.get("sni"):
                    proxy["servername"] = str(info["sni"])
            if net == "ws":
                ws: dict[str, Any] = {}
                if info.get("path"):
                    ws["path"] = str(info["path"])
                if info.get("host"):
                    ws["headers"] = {"Host": str(info["host"])}
                proxy["ws-opts"] = ws
            elif net == "grpc" and info.get("path"):
                proxy["grpc-opts"] = {"grpc-service-name": str(info["path"])}
            return proxy

        if link.startswith("ss://"):
            body = link[len("ss://"):]
            name = ""
            if "#" in body:
                body, frag = body.split("#", 1)
                name = unquote(frag)
            plugin = ""
            if "?" in body:
                body, query = body.split("?", 1)
                plugin = parse_qs(query).get("plugin", [""])[0]
            if "@" in body:
                userinfo, hostport = body.rsplit("@", 1)
                if ":" not in unquote(userinfo):
                    userinfo = _b64_str(userinfo)
                else:
                    userinfo = unquote(userinfo)
            else:
                decoded = _b64_str(body)
                userinfo, hostport = decoded.rsplit("@", 1)
            method, password = userinfo.split(":", 1)
            hostport = hostport.rstrip("/")
            host, port = hostport.rsplit(":", 1)
            host = host.strip("[]")
            proxy = {
                "name": name or f"{host}:{port}",
                "type": "ss",
                "server": host,
                "port": int(port),
                "cipher": method,
                "password": password,
                "udp": True,
            }
            if plugin:
                pname, _, popts = plugin.partition(";")
                if pname in ("obfs-local", "simple-obfs", "obfs"):
                    proxy["plugin"] = "obfs"
                    opts: dict[str, Any] = {}
                    for kv in popts.split(";"):
                        k, _, v = kv.partition("=")
                        if k == "obfs":
                            opts["mode"] = v
                        elif k == "obfs-host":
                            opts["host"] = v
                    proxy["plugin-opts"] = opts
            return proxy

        if link.startswith(("vless://", "trojan://", "hysteria2://", "hy2://", "tuic://")):
            u = urlsplit(link)
            scheme = u.scheme
            name = unquote(u.fragment) if u.fragment else f"{u.hostname}:{u.port}"
            q = {k: v[-1] for k, v in parse_qs(u.query).items()}
            host = u.hostname or ""
            port = int(u.port or 443)
            user = unquote(u.username or "")
            if scheme == "trojan":
                proxy = {"name": name, "type": "trojan", "server": host, "port": port, "password": user, "udp": True}
                if q.get("sni"):
                    proxy["sni"] = q["sni"]
            elif scheme == "vless":
                proxy = {"name": name, "type": "vless", "server": host, "port": port, "uuid": user, "udp": True}
                if q.get("flow"):
                    proxy["flow"] = q["flow"]
                sec = q.get("security", "")
                if sec in ("tls", "reality"):
                    proxy["tls"] = True
                    if q.get("sni"):
                        proxy["servername"] = q["sni"]
                if sec == "reality":
                    ro: dict[str, Any] = {}
                    if q.get("pbk"):
                        ro["public-key"] = q["pbk"]
                    if q.get("sid"):
                        ro["short-id"] = q["sid"]
                    proxy["reality-opts"] = ro
                if q.get("fp"):
                    proxy["client-fingerprint"] = q["fp"]
            elif scheme in ("hysteria2", "hy2"):
                proxy = {"name": name, "type": "hysteria2", "server": host, "port": port, "password": user}
                if q.get("sni"):
                    proxy["sni"] = q["sni"]
            else:  # tuic
                proxy = {"name": name, "type": "tuic", "server": host, "port": port, "uuid": user,
                         "password": unquote(u.password or "")}
                if q.get("sni"):
                    proxy["sni"] = q["sni"]
            if q.get("insecure", q.get("allowInsecure", "0")) in ("1", "true"):
                proxy["skip-cert-verify"] = True
            net = q.get("type", "")
            if net and net not in ("tcp", "") and scheme in ("trojan", "vless"):
                proxy["network"] = net
                if net == "ws":
                    ws = {}
                    if q.get("path"):
                        ws["path"] = q["path"]
                    if q.get("host"):
                        ws["headers"] = {"Host": q["host"]}
                    proxy["ws-opts"] = ws
                elif net == "grpc" and q.get("serviceName"):
                    proxy["grpc-opts"] = {"grpc-service-name": q["serviceName"]}
            return proxy
    except Exception:
        return None
    return None


def share_links_to_clash_yaml(text: str) -> str | None:
    """Build a minimal Clash config from a newline-separated share-link list."""
    proxies: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or "://" not in line:
            continue
        p = _parse_share_link(line)
        if not p or not p.get("server"):
            continue
        base = str(p["name"]).strip() or p["server"]
        name = base
        i = 2
        while name in seen:
            name = f"{base} {i}"
            i += 1
        p["name"] = name
        seen.add(name)
        proxies.append(p)
    if not proxies:
        return None
    names = [p["name"] for p in proxies]
    cfg = {
        "proxies": proxies,
        "proxy-groups": [
            {"name": "节点选择", "type": "select", "proxies": ["自动选择"] + names + ["DIRECT"]},
            {"name": "自动选择", "type": "url-test", "proxies": names,
             "url": "http://www.gstatic.com/generate_204", "interval": 300},
        ],
        "rules": ["MATCH,节点选择"],
    }
    if yaml is not None:
        return "# Converted by ClashAP from share-link subscription\n" + yaml.safe_dump(
            cfg, allow_unicode=True, sort_keys=False
        )
    return "# Converted by ClashAP from share-link subscription\n" + _dump_yaml_simple(cfg)


def _dump_yaml_simple(obj: Any, indent: int = 0) -> str:
    """Minimal YAML emitter (block style) used when PyYAML is unavailable."""
    import json as _json

    pad = "  " * indent

    def key_str(k: Any) -> str:
        ks = str(k)
        return ks if re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", ks) else _json.dumps(ks, ensure_ascii=False)

    lines: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (dict, list)) and v:
                lines.append(f"{pad}{key_str(k)}:")
                lines.append(_dump_yaml_simple(v, indent + 1))
            elif isinstance(v, dict):
                lines.append(f"{pad}{key_str(k)}: {{}}")
            elif isinstance(v, list):
                lines.append(f"{pad}{key_str(k)}: []")
            else:
                lines.append(f"{pad}{key_str(k)}: {_json.dumps(v, ensure_ascii=False)}")
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, dict) and item:
                sub = _dump_yaml_simple(item, indent + 1).splitlines()
                lines.append(f"{pad}- {sub[0].strip()}")
                lines.extend(sub[1:])
            elif isinstance(item, list):
                lines.append(f"{pad}-")
                lines.append(_dump_yaml_simple(item, indent + 1))
            else:
                lines.append(f"{pad}- {_json.dumps(item, ensure_ascii=False)}")
    return "\n".join(lines)


def looks_like_clash_yaml(text: str) -> bool:
    return bool(re.search(r"^(proxies|proxy-providers|proxy-groups)\s*:", text, flags=re.MULTILINE))


def normalize_subscription(text: str) -> str:
    """Return Clash YAML from raw subscription content (YAML, base64 YAML, or base64/plain share links)."""
    text = text.lstrip("\ufeff").strip()
    if looks_like_clash_yaml(text):
        return text
    decoded = _try_b64_decode(text)
    if decoded:
        decoded = decoded.lstrip("\ufeff").strip()
        if looks_like_clash_yaml(decoded):
            return decoded
        conv = share_links_to_clash_yaml(decoded)
        if conv:
            return conv
    conv = share_links_to_clash_yaml(text)
    if conv:
        return conv
    low = text[:500].lower()
    if "<html" in low or "<!doctype" in low:
        raise ValueError("订阅返回的是网页而不是配置，请确认订阅链接是否正确或已过期")
    raise ValueError("无法识别订阅内容（既不是 Clash YAML，也不是节点链接列表）")


def fetch_subscription(url: str, timeout: int = 25) -> str:
    clean_url = url.strip()
    if not clean_url.startswith(("http://", "https://")):
        raise ValueError("订阅链接必须以 http:// 或 https:// 开头")
    last_err: Exception | None = None
    last_text = ""
    for ua in SUBSCRIPTION_USER_AGENTS:
        req = urllib.request.Request(clean_url, headers={"User-Agent": ua, "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
        except Exception as exc:
            last_err = exc
            continue
        text = raw.decode("utf-8", errors="replace").strip()
        if not text:
            last_err = ValueError("订阅返回内容为空")
            continue
        last_text = text
        try:
            return normalize_subscription(text)
        except ValueError as exc:
            last_err = exc
            continue
    if last_text:
        # Raise the most informative normalization error
        return normalize_subscription(last_text)
    raise ValueError(f"下载订阅失败: {last_err}")
