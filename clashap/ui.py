"""Polished 320x170 native LCD UI for Z0_ClashAP on M5Stack Cardputer Zero."""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .api import MihomoAPI, format_speed
from .config import load_settings, save_settings
from .fb import Framebuffer
from . import i18n
from .i18n import get_lang, tr, translate
from .input import KeyboardInput
from .nodes import get_groups
from .system import (
    get_status,
    short_mac,
    reload_vpn,
    start_ap,
    start_vpn,
    stop_ap,
    stop_vpn,
    update_subscription,
)

W, H = 320, 170

# High-contrast dark palette optimized for 1.9" 320x170 ST7789v3 LCD
BG = (11, 17, 32)
HEADER_BG = (15, 23, 42)
TAB_BG = (17, 25, 45)
ROW_BG = (20, 30, 52)
ROW_SEL = (30, 48, 82)
BORDER = (38, 54, 86)
ACCENT = (56, 189, 248)     # Sky blue
INDIGO = (129, 140, 248)    # Title indigo
GREEN = (16, 185, 129)      # Emerald ON
GREEN_BG = (12, 58, 46)
BLUE_BG = (14, 52, 78)
AMBER = (245, 158, 11)
RED = (239, 68, 68)
SLATE_BG = (38, 48, 68)
TEXT = (241, 245, 249)
MUTED = (148, 163, 184)
DIM = (100, 116, 139)

MODE_LABELS = {
    "rule": "规则 (Rule)",
    "global": "全局 (Global)",
    "direct": "直连 (Direct)",
}
MODES_CYCLE = ["rule", "global", "direct"]


def find_cjk_font() -> str | None:
    repo_root = Path(__file__).resolve().parent.parent
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/clashap/fonts/DroidSansFallbackFull.ttf",
        str(repo_root / "assets" / "fonts" / "DroidSansFallbackFull.ttf"),
        "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return None


class FontPack:
    def __init__(self) -> None:
        path = find_cjk_font()
        if path:
            self.title = ImageFont.truetype(path, 13)
            self.body = ImageFont.truetype(path, 12)
            self.small = ImageFont.truetype(path, 11)
            self.tiny = ImageFont.truetype(path, 10)
        else:
            d = ImageFont.load_default()
            self.title = d
            self.body = d
            self.small = d
            self.tiny = d


def truncate_text(draw: ImageDraw.ImageDraw, text: str, font: Any, max_w: int) -> str:
    if draw.textlength(text, font=font) <= max_w:
        return text
    ell = "…"
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if draw.textlength(text[:mid] + ell, font=font) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + ell


def draw_pill(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: Any,
    bg: tuple[int, int, int],
    fg: tuple[int, int, int],
    pad_x: int = 5,
    h: int = 15,
) -> int:
    tw = int(draw.textlength(text, font=font))
    w = tw + pad_x * 2
    draw.rounded_rectangle((x, y, x + w, y + h), radius=4, fill=bg)
    draw.text((x + pad_x, y + 1), text, font=font, fill=fg)
    return w


class ClashAPUI:
    def __init__(self, preview: bool = False) -> None:
        self.fonts = FontPack()
        self.preview = preview
        self.tab = 0  # 0: 总览, 1: 节点, 2: 设备, 3: 配置
        self.dev_idx = 0
        self.dev_scroll = 0
        self.dash_idx = 0
        self.node_idx = 0
        self.node_scroll = 0
        self.group_idx = 0
        self.cfg_idx = 0
        self.toast_msg = ""
        self.toast_until = 0.0
        self.busy = False

        self.status: dict[str, Any] = {
            "vpn_on": False,
            "ap_on": False,
            "web_on": False,
            "mode": "rule",
            "up_bps": 0,
            "down_bps": 0,
            "ap_ssid": "CardputerAP",
            "ap_password": "cardputer",
            "ap_ip": "10.42.0.1",
            "ap_clients": 0,
            "upstream": "eth0",
            "primary_ip": "10.42.0.1",
            "web_port": 8088,
            "has_user_config": False,
            "sub_url": "",
            "sub_updated_at": "",
            "local_ips": [],
            "ap_client_list": [],
        }
        self.groups: list[dict[str, Any]] = []
        self.groups_source = "none"
        self._lock = threading.Lock()
        self._stop = False
        if preview:
            i18n.set_preview_lang("zh")

    def set_toast(self, msg: str, duration: float = 2.4) -> None:
        self.toast_msg = msg
        self.toast_until = time.monotonic() + duration

    def load_sample_data(self) -> None:
        self.status = {
            "vpn_on": True,
            "ap_on": True,
            "web_on": True,
            "mode": "rule",
            "up_bps": 28 * 1024,
            "down_bps": 1420 * 1024,
            "ap_ssid": "CardputerAP",
            "ap_password": "cardputer",
            "ap_ip": "10.42.0.1",
            "ap_clients": 2,
            "upstream": "eth0",
            "primary_ip": "192.168.1.88",
            "web_port": 8088,
            "has_user_config": True,
            "sub_url": "https://sub.example.com/clash?token=demo",
            "sub_updated_at": "12-28 15:30",
            "local_ips": [
                {"iface": "eth0", "ip": "192.168.1.88", "kind": "ethernet", "label": "网口"},
                {"iface": "wlan0", "ip": "10.42.0.1", "kind": "ap", "label": "热点"},
            ],
            "ap_client_list": [
                {"ip": "10.42.0.34", "mac": "a4:83:e7:12:9b:c1", "hostname": "iPhone"},
                {"ip": "10.42.0.57", "mac": "3c:22:fb:08:4d:e2", "hostname": "MacBook-Air"},
                {"ip": "10.42.0.91", "mac": "dc:a6:32:77:a1:b3", "hostname": ""},
                {"ip": "10.42.0.108", "mac": "f0:18:98:55:20:7c", "hostname": "iPad-Pro"},
            ],
        }
        self.groups_source = "live"
        self.groups = [
            {
                "name": "节点选择",
                "type": "Selector",
                "selectable": True,
                "now": "香港 IEPL 01",
                "nodes": [
                    {"name": "香港 IEPL 01", "type": "VMess", "delay": 42},
                    {"name": "新加坡 BGP 02", "type": "Trojan", "delay": 68},
                    {"name": "日本 东京 03", "type": "Shadowsocks", "delay": 95},
                    {"name": "美国 洛杉矶 01", "type": "VMess", "delay": 188},
                    {"name": "英国 伦敦 01", "type": "Trojan", "delay": 0},
                ],
            },
            {
                "name": "自动选择",
                "now": "香港 IEPL 01",
                "nodes": [
                    {"name": "香港 IEPL 01", "type": "VMess", "delay": 42},
                ],
            },
        ]

    def refresh_data(self) -> None:
        try:
            st = get_status()
            settings = load_settings()
            api = MihomoAPI(
                host=str(settings.get("api_host", "127.0.0.1")),
                port=int(settings.get("api_port", 9090)),
                secret=str(settings.get("api_secret", "")),
            )
            res = get_groups(api, bool(st.get("vpn_on")))
            groups = list(res.get("groups") or [])
            with self._lock:
                self.status = st
                self.groups = groups
                self.groups_source = str(res.get("source", "none"))
                if self.group_idx >= len(self.groups):
                    self.group_idx = 0
                if self.groups:
                    nlen = len(self.groups[self.group_idx]["nodes"])
                    if self.node_idx >= nlen:
                        self.node_idx = max(0, nlen - 1)
        except Exception:
            pass

    def _run_async(self, label: str, fn: Any) -> None:
        if self.busy:
            return
        self.busy = True
        self.set_toast(label, 8.0)

        def worker() -> None:
            try:
                ok, msg = fn()
                self.set_toast(msg, 2.6 if ok else 3.5)
            except Exception as exc:
                self.set_toast(tr('错误: {0}', exc), 3.5)
            finally:
                self.refresh_data()
                self.busy = False

        threading.Thread(target=worker, daemon=True).start()

    def toggle_language(self) -> None:
        try:
            lang = i18n.toggle_lang()
        except OSError as exc:
            self.set_toast(f"保存语言设置失败: {exc}", 3.5)
            return
        self.set_toast("Language changed to English" if lang == "en" else "语言已切换为中文", 1.8)

    def handle_key(self, key: str) -> bool:
        """Return False when user requests exit."""
        if key in ("ESC", "QUIT"):
            return False
        if key == "LANG":
            self.toggle_language()
            return True
        if key == "TAB1":
            self.tab = 0
            return True
        if key == "TAB2":
            self.tab = 1
            return True
        if key == "TAB3":
            self.tab = 2
            return True
        if key == "TAB4":
            self.tab = 3
            return True
        if key in ("LEFT",):
            self.tab = (self.tab - 1) % 4
            return True
        if key in ("RIGHT", "TAB"):
            self.tab = (self.tab + 1) % 4
            return True
        if key == "REFRESH":
            self._run_async(tr('正在刷新状态...'), lambda: (True, tr('状态已刷新')))
            return True

        with self._lock:
            st = dict(self.status)
            groups = list(self.groups)

        if self.tab == 0:
            if key == "UP":
                self.dash_idx = (self.dash_idx - 1) % 4
            elif key == "DOWN":
                self.dash_idx = (self.dash_idx + 1) % 4
            elif key in ("ENTER", "SPACE"):
                if self.dash_idx == 0:
                    if st["vpn_on"]:
                        self._run_async(tr('正在关闭 Clash Meta...'), stop_vpn)
                    else:
                        self._run_async(tr('正在启动 Clash Meta...'), start_vpn)
                elif self.dash_idx == 1:
                    if st["ap_on"]:
                        self._run_async(tr('正在关闭 Wi-Fi 热点...'), stop_ap)
                    else:
                        self._run_async(tr('正在开启 Wi-Fi 热点...'), start_ap)
                elif self.dash_idx == 2:
                    cur = str(st.get("mode", "rule")).lower()
                    nxt = MODES_CYCLE[(MODES_CYCLE.index(cur) + 1) % len(MODES_CYCLE)] if cur in MODES_CYCLE else "rule"

                    def _switch_mode() -> tuple[bool, str]:
                        settings = save_settings({"mode": nxt})
                        if st["vpn_on"]:
                            api = MihomoAPI(
                                host=str(settings.get("api_host", "127.0.0.1")),
                                port=int(settings.get("api_port", 9090)),
                                secret=str(settings.get("api_secret", "")),
                            )
                            api.set_mode(nxt)
                        return True, tr('模式已切为 {0}', tr(MODE_LABELS.get(nxt, nxt)))

                    self._run_async(tr('切换代理模式...'), _switch_mode)
                elif self.dash_idx == 3:
                    self.set_toast(tr('浏览器打开 http://{0}:{1}', st['primary_ip'], st['web_port']), 3.2)

        elif self.tab == 1:
            source = self.groups_source
            if not st.get("vpn_on"):
                # Proxy stopped: Enter starts Clash Meta so nodes become switchable
                if key == "ENTER":
                    self._run_async(tr('正在启动 Clash Meta...'), start_vpn)
                elif groups:
                    cur_g = groups[self.group_idx]
                    nodes = cur_g["nodes"]
                    if key == "GROUP" and len(groups) > 1:
                        self.group_idx = (self.group_idx + 1) % len(groups)
                        self.node_idx = 0
                        self.node_scroll = 0
                    elif key == "UP" and nodes:
                        self.node_idx = (self.node_idx - 1) % len(nodes)
                    elif key == "DOWN" and nodes:
                        self.node_idx = (self.node_idx + 1) % len(nodes)
                return True
            if not groups:
                return True
            cur_g = groups[self.group_idx]
            nodes = cur_g["nodes"]
            if key == "GROUP" and len(groups) > 1:
                self.group_idx = (self.group_idx + 1) % len(groups)
                self.node_idx = 0
                self.node_scroll = 0
            elif key == "UP" and nodes:
                self.node_idx = (self.node_idx - 1) % len(nodes)
            elif key == "DOWN" and nodes:
                self.node_idx = (self.node_idx + 1) % len(nodes)
            elif key == "ENTER" and nodes:
                target = nodes[self.node_idx]["name"]
                gname = cur_g["name"]
                if not cur_g.get("selectable", True):
                    self.set_toast(tr('{0} 为自动组，按 G 切到手动选择组', gname), 3.0)
                    return True
                if target.startswith("[provider]"):
                    return True

                def _sel() -> tuple[bool, str]:
                    settings = load_settings()
                    api = MihomoAPI(
                        host=str(settings.get("api_host", "127.0.0.1")),
                        port=int(settings.get("api_port", 9090)),
                        secret=str(settings.get("api_secret", "")),
                    )
                    ok = api.select_proxy(gname, target)
                    return ok, tr('已切换: {0}', target) if ok else tr('切换节点失败')

                self._run_async(tr('切换 {0}...', target), _sel)
            elif key in ("TEST", "SPACE") and nodes:
                target = nodes[self.node_idx]["name"]
                if target.startswith("[provider]"):
                    return True

                def _test() -> tuple[bool, str]:
                    settings = load_settings()
                    api = MihomoAPI(
                        host=str(settings.get("api_host", "127.0.0.1")),
                        port=int(settings.get("api_port", 9090)),
                        secret=str(settings.get("api_secret", "")),
                    )
                    ms = api.test_delay(target)
                    return (ms > 0), (f"{target}: {ms}ms" if ms > 0 else tr('{0}: 超时', target))

                self._run_async(tr('测速 {0}...', target), _test)

        elif self.tab == 2:
            clients = list(st.get("ap_client_list") or [])
            if clients:
                if key == "UP":
                    self.dev_idx = (self.dev_idx - 1) % len(clients)
                elif key == "DOWN":
                    self.dev_idx = (self.dev_idx + 1) % len(clients)

        elif self.tab == 3:
            if key == "UP":
                self.cfg_idx = (self.cfg_idx - 1) % 3
            elif key == "DOWN":
                self.cfg_idx = (self.cfg_idx + 1) % 3
            elif key in ("ENTER", "SPACE"):
                if self.cfg_idx == 0:
                    self._run_async(tr('正在重载 Clash 配置...'), reload_vpn)
                elif self.cfg_idx == 1:
                    self._run_async(tr('正在拉取订阅更新...'), update_subscription)
                else:
                    self.toggle_language()

        return True

    def render(self) -> Image.Image:
        img = Image.new("RGB", (W, H), BG)
        draw = ImageDraw.Draw(img)

        with self._lock:
            st = dict(self.status)
            groups = list(self.groups)

        # --- Top Header Bar (0..24) ---
        draw.rectangle((0, 0, W, 24), fill=HEADER_BG)
        draw.line((0, 24, W, 24), fill=BORDER)
        draw.text((8, 4), "Z0_ClashAP", font=self.fonts.title, fill=ACCENT)

        px = 8 + int(draw.textlength("Z0_ClashAP", font=self.fonts.title) + 0.999) + 8
        vpn_on = bool(st.get("vpn_on"))
        ap_on = bool(st.get("ap_on"))
        px += draw_pill(
            draw, px, 4, "VPN", self.fonts.tiny,
            GREEN_BG if vpn_on else SLATE_BG,
            GREEN if vpn_on else MUTED,
        ) + 5
        px += draw_pill(
            draw, px, 4, "AP", self.fonts.tiny,
            BLUE_BG if ap_on else SLATE_BG,
            ACCENT if ap_on else MUTED,
        ) + 6

        net_badge = f"{st.get('upstream', 'none')} · {st.get('primary_ip', '')}"
        net_badge = truncate_text(draw, net_badge, self.fonts.tiny, W - px - 6)
        nw = int(draw.textlength(net_badge, font=self.fonts.tiny))
        draw.text((W - nw - 7, 5), net_badge, font=self.fonts.tiny, fill=MUTED)

        # --- Tab Bar (25..44) ---
        draw.rectangle((0, 25, W, 44), fill=TAB_BG)
        draw.line((0, 44, W, 44), fill=BORDER)
        tabs = [tr('1 总览'), tr('2 节点'), tr('3 设备'), tr('4 配置')]
        tab_w = W // 4
        for i, label in enumerate(tabs):
            x0 = i * tab_w
            x1 = (i + 1) * tab_w if i < 3 else W
            if i == self.tab:
                draw.rectangle((x0 + 2, 26, x1 - 2, 43), fill=ROW_SEL)
                draw.rectangle((x0 + 2, 42, x1 - 2, 44), fill=ACCENT)
                fg = TEXT
            else:
                fg = MUTED
            tw = int(draw.textlength(label, font=self.fonts.small))
            draw.text((x0 + (x1 - x0 - tw) // 2, 28), label, font=self.fonts.small, fill=fg)

        # --- Main Content (46..151) ---
        if self.tab == 0:
            self._render_dashboard(draw, st)
        elif self.tab == 1:
            self._render_nodes(draw, st, groups)
        elif self.tab == 2:
            self._render_devices(draw, st)
        else:
            self._render_config(draw, st)

        # --- Toast Overlay ---
        if self.toast_msg and time.monotonic() < self.toast_until:
            msg = truncate_text(draw, translate(self.toast_msg), self.fonts.small, W - 28)
            tw = int(draw.textlength(msg, font=self.fonts.small))
            bw = tw + 18
            bx = (W - bw) // 2
            draw.rounded_rectangle((bx, 128, bx + bw, 148), radius=6, fill=(15, 23, 42), outline=ACCENT, width=1)
            draw.text((bx + 9, 131), msg, font=self.fonts.small, fill=TEXT)

        # --- Bottom Keybind Hint Bar (153..170) ---
        draw.rectangle((0, 153, W, H), fill=HEADER_BG)
        draw.line((0, 153, W, 153), fill=BORDER)
        lang_hint = "L:中文" if get_lang() == "en" else "L:EN"
        lang_w = int(draw.textlength(lang_hint, font=self.fonts.tiny))
        lang_x = W - lang_w - 7
        draw.text((lang_x, 155), lang_hint, font=self.fonts.tiny, fill=ACCENT)
        available = lang_x - 13
        if self.tab == 1:
            if get_lang() == "en":
                hint = "Z/C:Tab  F/X:Move  Enter:Select  T:Test  G:Group  Esc:Exit" if st.get("vpn_on") else "Z/C:Tab  F/X:Move  Enter:Start  G:Group  Esc:Exit"
                if draw.textlength(hint, font=self.fonts.tiny) > available:
                    hint = hint.replace("  ", " ")
            else:
                hint = "Z/C:切页 F/X:上下 Enter:选节点 T:测速 G:切组 Esc:退" if st.get("vpn_on") else "Z/C:切页 F/X:上下 Enter:启动代理 G:切组 Esc:退"
        elif self.tab == 2:
            hint = "Z/C:Tab  F/X:Move  R:Refresh  Esc:Exit" if get_lang() == "en" else "Z/C:切页  F/X:滚动已连设备  R:刷新  Esc:退出"
        else:
            hint = "Z/C:Tab  F/X:Move  Enter:OK  R:Refresh  Esc:Exit" if get_lang() == "en" else "Z/C:切页  F/X:上下  Enter:切换/确认  R:刷新  Esc:退出"
        if draw.textlength(hint, font=self.fonts.tiny) > available:
            hint = hint.replace("  ", " ")
        if draw.textlength(hint, font=self.fonts.tiny) > available and self.tab == 1:
            hint = hint.replace(" Esc:Exit", "").replace(" Esc:退", "")
        if draw.textlength(hint, font=self.fonts.tiny) > available:
            if get_lang() == "en":
                hint = "Z/C:Tab F/X:Move Enter:OK R:Refresh Esc:Exit"
            else:
                hint = "Z/C:切页 F/X:上下 Enter:确认 R:刷新 Esc:退出"
        hint = truncate_text(draw, hint, self.fonts.tiny, available)
        draw.text((7, 155), hint, font=self.fonts.tiny, fill=MUTED)

        return img

    def _render_dashboard(self, draw: ImageDraw.ImageDraw, st: dict[str, Any]) -> None:
        vpn_on = bool(st.get("vpn_on"))
        ap_on = bool(st.get("ap_on"))
        web_on = bool(st.get("web_on"))
        mode_key = str(st.get("mode", "rule")).lower()
        mode_txt = tr(MODE_LABELS.get(mode_key, mode_key))
        spd = f"↑{format_speed(int(st.get('up_bps', 0)))} ↓{format_speed(int(st.get('down_bps', 0)))}"

        rows = [
            (
                tr('Clash Meta 代理'),
                spd if vpn_on else tr('点击启动'),
                tr('已开启') if vpn_on else tr('已关闭'),
                GREEN if vpn_on else MUTED,
                GREEN_BG if vpn_on else SLATE_BG,
            ),
            (
                tr('Wi-Fi 热点 (AP)'),
                (str(st.get('ap_ssid', 'CardputerAP')) + " (" + str(st.get('ap_clients', 0)) + (" dev)" if get_lang() == "en" else "台)")) if ap_on else str(st.get("ap_ssid", "CardputerAP")),
                tr('已开启') if ap_on else tr('已关闭'),
                ACCENT if ap_on else MUTED,
                BLUE_BG if ap_on else SLATE_BG,
            ),
            (
                tr('代理模式'),
                "",
                mode_txt,
                AMBER if mode_key == "global" else (GREEN if mode_key == "rule" else MUTED),
                SLATE_BG,
            ),
            (
                tr('Web 管理页'),
                f"{st.get('primary_ip', '10.42.0.1')}:{st.get('web_port', 8088)}",
                tr('运行') if web_on else tr('停止'),
                GREEN if web_on else RED,
                GREEN_BG if web_on else SLATE_BG,
            ),
        ]

        y = 47
        row_h = 21
        for idx, (label, sub, pill_txt, pill_fg, pill_bg) in enumerate(rows):
            sel = idx == self.dash_idx
            draw.rounded_rectangle(
                (6, y, W - 6, y + row_h - 2),
                radius=5,
                fill=ROW_SEL if sel else ROW_BG,
                outline=ACCENT if sel else BORDER,
                width=1,
            )
            if sel:
                draw.rectangle((6, y + 3, 9, y + row_h - 5), fill=ACCENT)
            draw.text((14, y + 2), label, font=self.fonts.body, fill=TEXT)

            # Right pill
            pw = int(draw.textlength(pill_txt, font=self.fonts.tiny)) + 10
            px = W - 12 - pw
            draw_pill(draw, px, y + 2, pill_txt, self.fonts.tiny, pill_bg, pill_fg, pad_x=5, h=15)

            if sub:
                label_end = 14 + int(draw.textlength(label, font=self.fonts.body)) + 6
                max_sw = px - max(122, label_end + 6)
                if max_sw > 24:
                    sub_t = truncate_text(draw, sub, self.fonts.tiny, max_sw)
                    sw = int(draw.textlength(sub_t, font=self.fonts.tiny))
                    draw.text((px - sw - 6, y + 3), sub_t, font=self.fonts.tiny, fill=MUTED)
            y += row_h + 1

        # Bottom strip: 本机 IP(s) + connected client count
        draw.rounded_rectangle((6, 134, W - 6, 151), radius=4, fill=HEADER_BG, outline=BORDER, width=1)
        ips = list(st.get("local_ips") or [])
        x = 11
        draw.text((x, 136), tr('本机'), font=self.fonts.tiny, fill=MUTED)
        x += int(draw.textlength(tr('本机'), font=self.fonts.tiny)) + 6
        clients_txt = tr('已连 {0}台', len(st.get('ap_client_list') or []) if ap_on else 0)
        cw = int(draw.textlength(clients_txt, font=self.fonts.tiny))
        right_limit = W - 12 - cw - 8
        if not ips:
            draw.text((x, 136), tr('无网络 IP'), font=self.fonts.tiny, fill=DIM)
        for it in ips:
            seg_label = tr(str(it.get("label", it.get("iface", ""))))
            seg_ip = str(it.get("ip", ""))
            lw = int(draw.textlength(seg_label, font=self.fonts.tiny))
            iw = int(draw.textlength(seg_ip, font=self.fonts.tiny))
            if x + lw + 4 + iw > right_limit:
                break
            lab_col = ACCENT if it.get("kind") == "ap" else (GREEN if it.get("kind") == "ethernet" else MUTED)
            draw.text((x, 136), seg_label, font=self.fonts.tiny, fill=lab_col)
            draw.text((x + lw + 4, 136), seg_ip, font=self.fonts.tiny, fill=TEXT)
            x += lw + 4 + iw + 10
        draw.text((W - 12 - cw, 136), clients_txt, font=self.fonts.tiny, fill=ACCENT if ap_on else DIM)

    def _render_nodes(self, draw: ImageDraw.ImageDraw, st: dict[str, Any], groups: list[dict[str, Any]]) -> None:
        vpn_on = bool(st.get("vpn_on"))
        if not groups:
            if not st.get("has_user_config"):
                self._render_empty_box(draw, tr('尚未导入订阅'), tr('浏览器访问 http://{0}:{1} 导入订阅', st.get('primary_ip'), st.get('web_port')))
            elif not vpn_on:
                self._render_empty_box(draw, tr('Clash Meta 未启动'), tr('按 Enter 启动代理后显示节点'))
            else:
                self._render_empty_box(draw, tr('订阅中没有可用节点'), tr('请在网页管理页检查订阅内容或重新更新'))
            return
        if self.group_idx >= len(groups):
            self.group_idx = 0

        g = groups[self.group_idx]
        nodes = g["nodes"]
        now_name = g["now"]

        # Group header (y: 47..63)
        if not vpn_on:
            gtitle = tr('代理未启动 · 配置中 {0} 个节点 · Enter 启动', len(nodes))
            draw.text((8, 47), truncate_text(draw, gtitle, self.fonts.small, 304), font=self.fonts.small, fill=AMBER)
        else:
            gtype = str(g.get("type", ""))
            auto = "" if g.get("selectable", True) else tr(' 自动')
            gtitle = tr('组: {0}{1}  ({2}/{3})', g['name'], auto, min(self.node_idx + 1, max(1, len(nodes))), len(nodes))
            right = tr('G 切组 {0}/{1}', self.group_idx + 1, len(groups)) if len(groups) > 1 else gtype
            rw = int(draw.textlength(right, font=self.fonts.tiny))
            draw.text((W - rw - 8, 48), right, font=self.fonts.tiny, fill=MUTED)
            draw.text((8, 47), truncate_text(draw, gtitle, self.fonts.small, W - rw - 24), font=self.fonts.small, fill=ACCENT)

        # Scroll window (4 visible rows)
        visible = 4
        if self.node_idx < self.node_scroll:
            self.node_scroll = self.node_idx
        elif self.node_idx >= self.node_scroll + visible:
            self.node_scroll = self.node_idx - visible + 1

        y = 65
        row_h = 20
        for row_i in range(self.node_scroll, min(len(nodes), self.node_scroll + visible)):
            n = nodes[row_i]
            sel = row_i == self.node_idx
            active = n["name"] == now_name
            draw.rounded_rectangle(
                (6, y, W - 6, y + row_h - 1),
                radius=4,
                fill=ROW_SEL if sel else ROW_BG,
                outline=ACCENT if sel else BORDER,
                width=1,
            )
            # Active dot
            dot_col = GREEN if active else DIM
            draw.ellipse((12, y + 6, 18, y + 12), fill=dot_col)

            # Delay badge on right
            delay = n.get("delay")
            if delay is None:
                d_txt, d_col = "--", DIM
            elif delay == 0:
                d_txt, d_col = tr('超时'), RED
            elif delay < 120:
                d_txt, d_col = f"{delay}ms", GREEN
            elif delay < 260:
                d_txt, d_col = f"{delay}ms", AMBER
            else:
                d_txt, d_col = f"{delay}ms", RED

            dw = int(draw.textlength(d_txt, font=self.fonts.tiny))
            draw.text((W - dw - 12, y + 4), d_txt, font=self.fonts.tiny, fill=d_col)

            name_max = W - 12 - dw - 28
            nt = truncate_text(draw, n["name"], self.fonts.small, name_max)
            draw.text((23, y + 3), nt, font=self.fonts.small, fill=TEXT if (sel or active) else MUTED)
            y += row_h + 1

    def _render_devices(self, draw: ImageDraw.ImageDraw, st: dict[str, Any]) -> None:
        ap_on = bool(st.get("ap_on"))
        ips = list(st.get("local_ips") or [])
        clients = list(st.get("ap_client_list") or [])

        # --- 本机 IP block (y 47..84) ---
        draw.rounded_rectangle((6, 47, W - 6, 84), radius=5, fill=ROW_BG, outline=BORDER, width=1)
        draw.text((12, 48), tr('本机 IP'), font=self.fonts.tiny, fill=ACCENT)
        if not ips:
            draw.text((12, 64), tr('暂无网络连接（未获取到 IP）'), font=self.fonts.small, fill=DIM)
        else:
            shown = ips[:2]
            col_w = (W - 24) // max(1, len(shown))
            for i, it in enumerate(shown):
                cx = 12 + i * col_w
                label = f"{tr(it.get('label', ''))} {it.get('iface', '')}"
                lab_col = ACCENT if it.get("kind") == "ap" else (GREEN if it.get("kind") == "ethernet" else MUTED)
                draw.text((cx, 60), truncate_text(draw, label, self.fonts.tiny, col_w - 6), font=self.fonts.tiny, fill=lab_col)
                draw.text((cx, 70), str(it.get("ip", "")), font=self.fonts.body, fill=TEXT)
            if len(ips) > 2:
                more = f"+{len(ips) - 2}"
                mw = int(draw.textlength(more, font=self.fonts.tiny))
                draw.text((W - mw - 12, 48), more, font=self.fonts.tiny, fill=MUTED)

        # --- 已连设备 header (y 87..100) ---
        if self.dev_idx >= len(clients):
            self.dev_idx = max(0, len(clients) - 1)
        title = tr('已连设备 ({0})', len(clients)) if ap_on else tr('已连设备 (热点未开启)')
        draw.text((8, 87), title, font=self.fonts.small, fill=ACCENT if ap_on else MUTED)
        if clients:
            pos = f"{self.dev_idx + 1}/{len(clients)}"
            pw = int(draw.textlength(pos, font=self.fonts.tiny))
            draw.text((W - pw - 8, 88), pos, font=self.fonts.tiny, fill=MUTED)

        if not ap_on:
            draw.text((12, 112), tr('开启 Wi-Fi 热点后，这里显示已连接设备的 IP'), font=self.fonts.tiny, fill=DIM)
            return
        if not clients:
            draw.text((12, 112), tr('暂无设备连接热点'), font=self.fonts.small, fill=DIM)
            return

        visible = 3
        if self.dev_idx < self.dev_scroll:
            self.dev_scroll = self.dev_idx
        elif self.dev_idx >= self.dev_scroll + visible:
            self.dev_scroll = self.dev_idx - visible + 1
        self.dev_scroll = max(0, min(self.dev_scroll, max(0, len(clients) - visible)))

        y = 103
        row_h = 16
        for row_i in range(self.dev_scroll, min(len(clients), self.dev_scroll + visible)):
            c = clients[row_i]
            sel = row_i == self.dev_idx
            draw.rounded_rectangle(
                (6, y, W - 6, y + row_h - 1),
                radius=3,
                fill=ROW_SEL if sel else ROW_BG,
                outline=ACCENT if sel else BORDER,
                width=1,
            )
            ip = c.get("ip") or tr('未分配 IP')
            draw.text((12, y + 1), ip, font=self.fonts.small, fill=TEXT if c.get("ip") else AMBER)
            host = c.get("hostname") or ""
            mac = c.get("mac") or ""
            right = host if host else (f"MAC {short_mac(mac)}" if mac else "")
            if right:
                rt = truncate_text(draw, right, self.fonts.tiny, 150)
                rw = int(draw.textlength(rt, font=self.fonts.tiny))
                draw.text((W - rw - 12, y + 2), rt, font=self.fonts.tiny, fill=TEXT if host else MUTED)
            y += row_h + 1

        # scrollbar indicator when more than visible
        if len(clients) > visible:
            track_top, track_bot = 103, 103 + visible * (row_h + 1) - 2
            draw.line((W - 3, track_top, W - 3, track_bot), fill=BORDER)
            span = track_bot - track_top
            th = max(6, span * visible // len(clients))
            ty = track_top + (span - th) * self.dev_scroll // max(1, len(clients) - visible)
            draw.line((W - 3, ty, W - 3, ty + th), fill=ACCENT)

    def _render_config(self, draw: ImageDraw.ImageDraw, st: dict[str, Any]) -> None:
        # Info panel (y: 48..104)
        draw.rounded_rectangle((6, 47, W - 6, 91), radius=5, fill=ROW_BG, outline=BORDER, width=1)
        lines = [
            (tr('热点: {0}', st.get('ap_ssid', 'CardputerAP')), tr('密码: {0}', st.get('ap_password', 'cardputer'))),
            (tr('AP IP: {0} ({1}台)', st.get('ap_ip', '10.42.0.1'), st.get('ap_clients', 0)), tr('上行: {0}', st.get('upstream', 'none'))),
            (
                tr('管理页: http://{0}:{1}', st.get('primary_ip', '10.42.0.1'), st.get('web_port', 8088)),
                tr('已导入订阅') if st.get("has_user_config") else tr('未导入订阅'),
            ),
        ]
        y = 49
        for left, right in lines:
            rw = int(draw.textlength(right, font=self.fonts.tiny))
            left_w = min(185, W - rw - 12 - 12 - 6) if get_lang() == "en" else 185
            draw.text((12, y), truncate_text(draw, left, self.fonts.tiny, left_w), font=self.fonts.tiny, fill=TEXT)
            rcol = GREEN if right == tr("已导入订阅") else (AMBER if right == tr("未导入订阅") else MUTED)
            draw.text((W - rw - 12, y), right, font=self.fonts.tiny, fill=rcol)
            y += 14

        # Action buttons (y: 110..150)
        actions = [
            (tr('重载 Clash 运行配置'), tr('重新生成 TUN 配置并热重载')),
            (
                tr('更新订阅链接'),
                tr('上次: {0}', st.get('sub_updated_at')) if st.get("sub_updated_at") else tr('请先在 Web 页填写订阅 URL'),
            ),
        ]
        actions.append((tr("语言"), tr("Enter 切换到 English")))
        y = 94
        for idx, (title, desc) in enumerate(actions):
            sel = idx == self.cfg_idx
            draw.rounded_rectangle(
                (6, y, W - 6, y + 17),
                radius=4,
                fill=ROW_SEL if sel else ROW_BG,
                outline=ACCENT if sel else BORDER,
                width=1,
            )
            if sel:
                draw.rectangle((6, y + 2, 9, y + 15), fill=ACCENT)
            draw.text((14, y + 1), title, font=self.fonts.small, fill=TEXT)
            dt = truncate_text(draw, desc, self.fonts.tiny, 165)
            dw = int(draw.textlength(dt, font=self.fonts.tiny))
            draw.text((W - dw - 12, y + 2), dt, font=self.fonts.tiny, fill=MUTED)
            y += 19

    def _render_empty_box(self, draw: ImageDraw.ImageDraw, title: str, sub: str) -> None:
        draw.rounded_rectangle((12, 62, W - 12, 134), radius=6, fill=ROW_BG, outline=BORDER, width=1)
        tw = int(draw.textlength(title, font=self.fonts.title))
        draw.text(((W - tw) // 2, 76), title, font=self.fonts.title, fill=TEXT)
        sub_t = truncate_text(draw, sub, self.fonts.tiny, W - 36)
        sw = int(draw.textlength(sub_t, font=self.fonts.tiny))
        draw.text(((W - sw) // 2, 102), sub_t, font=self.fonts.tiny, fill=MUTED)

    def render_language_picker(self, selected: int, error: str = "") -> Image.Image:
        img = Image.new("RGB", (W, H), BG)
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, W, 24), fill=HEADER_BG)
        draw.line((0, 24, W, 24), fill=BORDER)
        draw.text((8, 4), "Z0_ClashAP", font=self.fonts.title, fill=ACCENT)

        def center(y: int, text: str, font: Any, fill: Any) -> None:
            text = truncate_text(draw, text, font, W - 16)
            tw = int(draw.textlength(text, font=font))
            draw.text(((W - tw) // 2, y), text, font=font, fill=fill)

        center(32, "选择语言 / Choose language", self.fonts.title, TEXT)
        for i, (label, sub) in enumerate((("中文", "Chinese"), ("English", "英文"))):
            x0 = 14 + i * 150
            x1 = x0 + 142
            sel = i == selected
            draw.rounded_rectangle(
                (x0, 57, x1, 130), radius=7,
                fill=ROW_SEL if sel else ROW_BG,
                outline=ACCENT if sel else BORDER,
                width=2 if sel else 1,
            )
            for y, text, font, fill in (
                (75, label, self.fonts.title, TEXT if sel else MUTED),
                (99, sub, self.fonts.small, ACCENT if sel else DIM),
            ):
                tw = int(draw.textlength(text, font=font))
                draw.text((x0 + (x1 - x0 - tw) // 2, y), text, font=font, fill=fill)

        center(135, error or "之后可按 L 切换 / Press L later to change", self.fonts.tiny, RED if error else MUTED)
        draw.rectangle((0, 153, W, H), fill=HEADER_BG)
        draw.line((0, 153, W, 153), fill=BORDER)
        hint = "F/X/Z/C:选择 Select  Enter:确认 OK  Esc:中文"
        center(155, hint, self.fonts.tiny, MUTED)
        return img

    def choose_initial_language(self, fb: Any, kbd: Any) -> bool:
        """Return False if the user exits before choosing."""
        if self.preview or i18n.has_saved_lang():
            return True
        selected = 0
        error = ""
        while True:
            # The web UI may have saved a choice while this screen was open.
            if i18n.has_saved_lang():
                return True
            fb.blit_pil(self.render_language_picker(selected, error))
            key = kbd.read_key(timeout=0.25)
            if not key:
                continue
            if key == "QUIT":
                return False
            if key == "ESC":
                # Continue in Chinese for this session without saving a choice.
                return True
            if key in ("UP", "LEFT"):
                selected = (selected - 1) % 2
                error = ""
            elif key in ("DOWN", "RIGHT", "TAB", "LANG"):
                selected = (selected + 1) % 2
                error = ""
            elif key in ("TAB1", "TAB2"):
                selected = 0 if key == "TAB1" else 1
                error = ""
            elif key in ("ENTER", "SPACE"):
                try:
                    i18n.save_lang("zh" if selected == 0 else "en")
                    return True
                except OSError as exc:
                    error = f"保存失败 / Save failed: {exc}"

    def run(self) -> int:
        fb = Framebuffer("/dev/fb0")
        kbd = KeyboardInput()
        try:
            proceed = self.choose_initial_language(fb, kbd)
        except KeyboardInterrupt:
            proceed = False
        except Exception:
            kbd.close()
            fb.close()
            raise
        if not proceed:
            self._stop = True
            kbd.close()
            fb.close()
            return 0
        self.refresh_data()
        last_poll = time.monotonic()

        def bg_poller() -> None:
            nonlocal last_poll
            while not self._stop:
                time.sleep(0.5)
                if not self.busy and (time.monotonic() - last_poll) >= 2.5:
                    self.refresh_data()
                    last_poll = time.monotonic()

        threading.Thread(target=bg_poller, daemon=True).start()

        try:
            running = True
            while running:
                frame = self.render()
                fb.blit_pil(frame)
                key = kbd.read_key(timeout=0.25)
                if key:
                    running = self.handle_key(key)
        except KeyboardInterrupt:
            pass
        finally:
            self._stop = True
            kbd.close()
            fb.close()
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clashap-ui", description="Z0_ClashAP 320x170 LCD UI")
    parser.add_argument("--preview", metavar="PNG_PATH", help="Render Dashboard preview to PNG and exit")
    parser.add_argument("--preview-tab", type=int, default=0, choices=[0, 1, 2, 3], help="Tab index for --preview")
    parser.add_argument("--preview-all", metavar="DIR", help="Render all 4 tab previews into DIR")
    parser.add_argument("--lang", choices=["zh", "en"], help="Language for preview rendering (does not save)")
    args = parser.parse_args(argv)

    if args.preview or args.preview_all:
        app = ClashAPUI(preview=True)
        if args.lang:
            i18n.set_preview_lang(args.lang)
        app.load_sample_data()
        if args.preview_all:
            out_dir = Path(args.preview_all)
            out_dir.mkdir(parents=True, exist_ok=True)
            names = ["preview_dashboard.png", "preview_nodes.png", "preview_devices.png", "preview_config.png"]
            for idx, fname in enumerate(names):
                app.tab = idx
                app.render().save(out_dir / fname)
            print(f"Saved {len(names)} preview PNGs to {out_dir}")
            return 0
        app.tab = args.preview_tab
        app.render().save(args.preview)
        print(f"Saved preview to {args.preview}")
        return 0

    app = ClashAPUI(preview=False)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
