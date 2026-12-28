"""Clash Meta (mihomo) local REST API client (127.0.0.1:9090)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class MihomoAPI:
    def __init__(self, host: str = "127.0.0.1", port: int = 9090, secret: str = "") -> None:
        self.base_url = f"http://{host}:{port}"
        self.secret = secret

    def _headers(self) -> dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self.secret:
            h["Authorization"] = f"Bearer {self.secret}"
        return h

    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        timeout: float = 2.0,
    ) -> Any:
        url = self.base_url + path
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, headers=self._headers(), method=method)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace").strip()
            if not body:
                return {}
            try:
                return json.loads(body)
            except json.JSONDecodeError:
                return {"raw": body}

    def is_alive(self) -> bool:
        try:
            res = self._request("GET", "/version", timeout=0.8)
            return isinstance(res, dict) and "version" in res
        except Exception:
            return False

    def get_version(self) -> str:
        try:
            res = self._request("GET", "/version", timeout=1.0)
            return str(res.get("version", ""))
        except Exception:
            return ""

    def get_configs(self) -> dict[str, Any]:
        try:
            res = self._request("GET", "/configs", timeout=1.0)
            return res if isinstance(res, dict) else {}
        except Exception:
            return {}

    def set_mode(self, mode: str) -> bool:
        m = mode.lower()
        if m not in ("rule", "global", "direct"):
            return False
        try:
            self._request("PATCH", "/configs", {"mode": m}, timeout=1.5)
            return True
        except Exception:
            return False

    def reload_config(self, path: str) -> bool:
        try:
            self._request("PUT", "/configs?force=true", {"path": path}, timeout=4.0)
            return True
        except Exception:
            return False

    def get_traffic_snapshot(self, timeout: float = 1.2) -> tuple[int, int]:
        """Read one JSON line from /traffic streaming endpoint -> (up_bps, down_bps)."""
        url = self.base_url + "/traffic"
        req = urllib.request.Request(url, headers=self._headers(), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                line = resp.readline().decode("utf-8", errors="ignore").strip()
                if line:
                    d = json.loads(line)
                    return int(d.get("up", 0)), int(d.get("down", 0))
        except Exception:
            pass
        return 0, 0

    def get_selector_groups(self) -> list[dict[str, Any]]:
        """Return list of Selector proxy groups with node names, active node, and latest delays."""
        try:
            data = self._request("GET", "/proxies", timeout=1.5)
        except Exception:
            return []
        proxies = data.get("proxies", {}) if isinstance(data, dict) else {}
        groups: list[dict[str, Any]] = []
        for name, info in proxies.items():
            if not isinstance(info, dict):
                continue
            if info.get("type") != "Selector":
                continue
            if name == "GLOBAL":
                continue
            nodes = []
            for node_name in info.get("all", []):
                ninfo = proxies.get(node_name, {})
                delay = None
                hist = ninfo.get("history") if isinstance(ninfo, dict) else None
                if isinstance(hist, list) and hist:
                    last = hist[-1]
                    if isinstance(last, dict):
                        delay = int(last.get("delay", 0))
                nodes.append(
                    {
                        "name": node_name,
                        "type": ninfo.get("type", "") if isinstance(ninfo, dict) else "",
                        "delay": delay,
                    }
                )
            groups.append(
                {
                    "name": name,
                    "now": info.get("now", ""),
                    "nodes": nodes,
                }
            )
        priority = ("PROXY", "节点选择", "Select", "Auto", "手动切换")
        groups.sort(key=lambda g: (0 if g["name"] in priority else 1, g["name"]))
        return groups

    def select_proxy(self, group: str, proxy_name: str) -> bool:
        try:
            q = urllib.parse.quote(group, safe="")
            self._request("PUT", f"/proxies/{q}", {"name": proxy_name}, timeout=2.0)
            return True
        except Exception:
            return False

    def test_delay(
        self,
        proxy_name: str,
        test_url: str = "http://www.gstatic.com/generate_204",
        timeout_ms: int = 3500,
    ) -> int:
        """Returns latency in ms, or 0 on timeout/error."""
        try:
            q = urllib.parse.quote(proxy_name, safe="")
            qs = urllib.parse.urlencode({"url": test_url, "timeout": str(timeout_ms)})
            res = self._request("GET", f"/proxies/{q}/delay?{qs}", timeout=(timeout_ms / 1000.0) + 1.5)
            if isinstance(res, dict) and "delay" in res:
                return int(res["delay"])
        except Exception:
            pass
        return 0


def format_speed(bps: int) -> str:
    if bps < 1024:
        return f"{bps}B"
    if bps < 1024 * 1024:
        return f"{bps / 1024:.0f}K"
    return f"{bps / (1024 * 1024):.1f}M"
