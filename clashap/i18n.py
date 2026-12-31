"""Chinese/English translations and persisted language setting for Z0_ClashAP.

The language is shared by the on-device UI and the Web UI. Chinese is the default.
User data such as node names, SSIDs and passwords is passed as arguments and is
not translated.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from typing import Any

from . import config

LANGS = ("zh", "en")

EN: dict[str, str] = {
    "0 台": "0 devices",
    "规则 (Rule)": "Rule",
    "全局 (Global)": "Global",
    "直连 (Direct)": "Direct",
    "错误: {0}": "Error: {0}",
    "正在刷新状态...": "Refreshing status...",
    "状态已刷新": "Status refreshed",
    "正在关闭 Clash Meta...": "Stopping Clash Meta...",
    "正在启动 Clash Meta...": "Starting Clash Meta...",
    "正在关闭 Wi-Fi 热点...": "Stopping Wi-Fi hotspot...",
    "正在开启 Wi-Fi 热点...": "Starting Wi-Fi hotspot...",
    "模式已切为 {0}": "Mode changed to {0}",
    "切换代理模式...": "Changing proxy mode...",
    "浏览器打开 http://{0}:{1}": "Open http://{0}:{1} in a browser",
    "{0} 为自动组，按 G 切到手动选择组": "{0} is automatic. Press G for a manual group",
    "已切换: {0}": "Switched to: {0}",
    "切换节点失败": "Failed to switch node",
    "切换 {0}...": "Switching to {0}...",
    "{0}: 超时": "{0}: timeout",
    "测速 {0}...": "Testing {0}...",
    "正在重载 Clash 配置...": "Reloading Clash config...",
    "正在拉取订阅更新...": "Updating subscription...",
    "1 总览": "1 Home",
    "2 节点": "2 Nodes",
    "3 设备": "3 Devices",
    "4 配置": "4 Config",
    "Z/C:切页 F/X:上下 Enter:选节点 T:测速 G:切组 Esc:退": "Z/C:Tab F/X:Move Enter:Select T:Test G:Group Esc:Exit",
    "Z/C:切页 F/X:上下 Enter:启动代理 G:切组 Esc:退": "Z/C:Tab F/X:Move Enter:Start G:Group Esc:Exit",
    "Z/C:切页  F/X:滚动已连设备  R:刷新  Esc:退出": "Z/C:Tab F/X:Move R:Refresh Esc:Exit",
    "Z/C:切页  F/X:上下  Enter:切换/确认  R:刷新  Esc:退出": "Z/C:Tab F/X:Move Enter:OK R:Refresh Esc:Exit",
    "Clash Meta 代理": "Clash Meta Proxy",
    "点击启动": "Press Enter to start",
    "已开启": "On",
    "已关闭": "Off",
    "Wi-Fi 热点 (AP)": "Wi-Fi Hotspot (AP)",
    "代理模式": "Proxy Mode",
    "Web 管理页": "Web UI",
    "运行": "Running",
    "停止": "Stopped",
    "本机": "Local",
    "已连 {0}台": "Clients: {0}",
    "无网络 IP": "No network IP",
    "网口": "LAN",
    "热点": "AP",
    "尚未导入订阅": "No subscription imported",
    "浏览器访问 http://{0}:{1} 导入订阅": "Open http://{0}:{1} to import a subscription",
    "Clash Meta 未启动": "Clash Meta is not running",
    "按 Enter 启动代理后显示节点": "Press Enter to start the proxy and show nodes",
    "订阅中没有可用节点": "No nodes available in subscription",
    "请在网页管理页检查订阅内容或重新更新": "Check or update the subscription in the Web UI",
    "代理未启动 · 配置中 {0} 个节点 · Enter 启动": "Proxy stopped · {0} nodes in config · Enter to start",
    " 自动": " Auto",
    "组: {0}{1}  ({2}/{3})": "Group: {0}{1}  ({2}/{3})",
    "G 切组 {0}/{1}": "G Group {0}/{1}",
    "超时": "Timeout",
    "本机 IP": "Local IP",
    "暂无网络连接（未获取到 IP）": "No network connection (no IP address)",
    "已连设备 ({0})": "Connected devices ({0})",
    "已连设备 (热点未开启)": "Connected devices (hotspot off)",
    "开启 Wi-Fi 热点后，这里显示已连接设备的 IP": "Start the Wi-Fi hotspot to see connected devices",
    "暂无设备连接热点": "No devices connected to the hotspot",
    "未分配 IP": "No IP assigned",
    "热点: {0}": "SSID: {0}",
    "密码: {0}": "Password: {0}",
    "AP IP: {0} ({1}台)": "AP IP: {0} ({1} dev)",
    "上行: {0}": "Uplink: {0}",
    "管理页: http://{0}:{1}": "Web: http://{0}:{1}",
    "已导入订阅": "Subscription imported",
    "未导入订阅": "No subscription",
    "重载 Clash 运行配置": "Reload Clash config",
    "重新生成 TUN 配置并热重载": "Regenerate and apply",
    "更新订阅链接": "Update subscription",
    "上次: {0}": "Last: {0}",
    "请先在 Web 页填写订阅 URL": "Set URL in Web UI",
    "语言": "Language: 中文",
    "Enter 切换到 English": "Enter: switch to 中文",
    "语言已切换为中文": "Language changed to Chinese",
    "语言已切换为 English": "Language changed to English",
    "保存语言设置失败: {0}": "Failed to save language: {0}",
    "配置内容不能为空": "Configuration cannot be empty",
    "YAML 根节点必须是键值映射 (dict)": "YAML root must be a key-value mapping (dict)",
    "订阅返回的是网页而不是配置，请确认订阅链接是否正确或已过期": "The subscription returned a web page, not a config. Check that the link is correct and has not expired",
    "无法识别订阅内容（既不是 Clash YAML，也不是节点链接列表）": "Unrecognized subscription content (neither Clash YAML nor a list of node links)",
    "订阅链接必须以 http:// 或 https:// 开头": "Subscription URL must start with http:// or https://",
    "订阅返回内容为空": "The subscription returned empty content",
    "下载订阅失败: {0}": "Failed to download subscription: {0}",
    "Clash Meta 已在运行": "Clash Meta is already running",
    "生成运行配置失败: {0}": "Failed to generate runtime config: {0}",
    "未找到 mihomo 核心": "mihomo core not found",
    "启动 mihomo 失败: {0}": "Failed to start mihomo: {0}",
    "mihomo 启动后退出 (code {0})，详见 journalctl -u clashap-mihomo": "mihomo exited after starting (code {0}). See journalctl -u clashap-mihomo",
    "Clash Meta 已启动": "Clash Meta started",
    "Clash Meta 已关闭": "Clash Meta stopped",
    "配置已生成（代理当前未启动）": "Config generated (proxy is currently stopped)",
    "Clash Meta 配置已热重载": "Clash Meta config reloaded",
    "未知命令: {0}": "Unknown command: {0}",
    "没有权限控制 Z0_ClashAP": "Permission denied to control Z0_ClashAP",
    "后台控制服务未运行，请执行 sudo systemctl restart clashap-mihomo": "Control service is not running. Run sudo systemctl restart clashap-mihomo",
    "启动 mihomo 服务失败": "Failed to start mihomo service",
    "停止 mihomo 服务失败": "Failed to stop mihomo service",
    "系统未安装 NetworkManager (nmcli)": "NetworkManager (nmcli) is not installed",
    "热点密码至少需要 8 位字符": "Hotspot password must be at least 8 characters",
    "开启 Wi-Fi 热点失败": "Failed to start Wi-Fi hotspot",
    "热点 {0} 已开启": "Hotspot {0} started",
    "关闭热点失败": "Failed to stop hotspot",
    "Wi-Fi 热点已关闭": "Wi-Fi hotspot stopped",
    "未配置订阅链接，请在 Web 管理页填写": "No subscription URL configured. Set one in the Web UI",
    "订阅已保存但重载失败: {0}": "Subscription saved, but reload failed: {0}",
    "订阅更新成功（{0}）": "Subscription updated ({0})",
    "更新订阅失败: {0}": "Failed to update subscription: {0}",
    "Z0_ClashAP · Cardputer Zero 软路由管理": "Z0_ClashAP · Cardputer Zero Router",
    "VPN 关闭": "VPN Off",
    "AP 关闭": "AP Off",
    "当前模式": "Current mode",
    "订阅状态": "Subscription",
    "开启代理": "Enable proxy",
    "关闭": "Disable",
    "重载配置": "Reload config",
    "规则 Rule": "Rule",
    "全局 Global": "Global",
    "直连 Direct": "Direct",
    "热点名称": "Hotspot name",
    "热点 IP / 上行": "Hotspot IP / uplink",
    "已连接设备": "Connected devices",
    "开启热点": "Enable hotspot",
    "关闭热点": "Disable hotspot",
    "本机 IP 与已连接热点设备": "Local IPs and connected hotspot devices",
    "已连接热点设备": "Connected hotspot devices",
    "订阅链接导入": "Import subscription",
    "Clash Meta / mihomo 订阅链接 (URL)": "Clash Meta / mihomo subscription URL",
    "下载并应用订阅": "Download and apply subscription",
    "节点选择与测速": "Select and test nodes",
    "测试本组延迟": "Test group latency",
    "启动 Clash Meta": "Start Clash Meta",
    "Wi-Fi 热点设置": "Wi-Fi hotspot settings",
    "热点名称 (SSID)": "Hotspot name (SSID)",
    "热点密码 (WPA2，至少 8 位)": "Hotspot password (WPA2, at least 8 characters)",
    "保存热点设置": "Save hotspot settings",
    "手动粘贴 / 编辑 user_config.yaml": "Paste / edit user_config.yaml",
    "直接粘贴 Clash Meta YAML 配置...": "Paste Clash Meta YAML configuration here...",
    "保存并应用 YAML": "Save and apply YAML",
    "读取当前配置": "Load current config",
    "处理中...": "Processing...",
    "操作成功": "Operation successful",
    "操作失败": "Operation failed",
    "请求失败: {0}": "Request failed: {0}",
    "请先输入订阅链接": "Enter a subscription URL first",
    "密码至少需要 8 位字符": "Password must be at least 8 characters",
    "已加载当前配置": "Current config loaded",
    "请先启动 Clash Meta 再切换节点": "Start Clash Meta before switching nodes",
    "该组为自动选择组，请切换到手动选择组": "This is an automatic group. Switch to a manual selection group",
    "实时": "Live",
    "来自订阅配置": "From subscription config",
    "订阅中没有解析到节点，请检查订阅内容后重新更新": "No nodes found in the subscription. Check its content and update again",
    "尚未导入订阅，请先在上方填写订阅链接": "No subscription imported. Enter a subscription URL above",
    "Clash Meta 未启动：以下为订阅配置中的节点，启动后即可切换与测速": "Clash Meta is not running. Nodes below are from the subscription; start it to switch and test them",
    " [自动]": " [Auto]",
    "请先启动 Clash Meta 再测速": "Start Clash Meta before testing latency",
    "正在测试 {0} 个节点...": "Testing {0} nodes...",
    "测速完成": "Latency test completed",
    "测速失败: {0}": "Latency test failed: {0}",
    "VPN 运行中": "VPN On",
    "AP 运行中": "AP On",
    "已导入本地配置": "Local config imported",
    "{0} 台": "{0} devices",
    "热点未开启": "Hotspot off",
    "未知设备": "Unknown device",
    "无效模式": "Invalid mode",
    "代理模式已切换为 {0}": "Proxy mode changed to {0}",
    "热点名称不能为空": "Hotspot name cannot be empty",
    "热点密码至少 8 位": "Hotspot password must be at least 8 characters",
    "设置已保存；{0}": "Settings saved; {0}",
    "热点设置已保存": "Hotspot settings saved",
    "YAML 已保存；{0}": "YAML saved; {0}",
    "YAML 无效: {0}": "Invalid YAML: {0}",
    "已切换到 {0}": "Switched to {0}",
    "无效语言": "Invalid language"
}


# Captured messages that may themselves be backend messages.
NESTED = {
    "错误: {0}",
    "模式已切为 {0}",
    "下载订阅失败: {0}",
    "生成运行配置失败: {0}",
    "启动 mihomo 失败: {0}",
    "订阅已保存但重载失败: {0}",
    "更新订阅失败: {0}",
    "设置已保存；{0}",
    "YAML 已保存；{0}",
    "YAML 无效: {0}",
}


def _compile() -> list[tuple[str, re.Pattern[str], list[int]]]:
    compiled = []
    for key in EN:
        if not re.search(r"\{\d+\}", key):
            continue
        parts = re.split(r"(\{\d+\})", key)
        pattern = ""
        indices = []
        for part in parts:
            m = re.fullmatch(r"\{(\d+)\}", part)
            if m:
                pattern += "(.*?)"
                indices.append(int(m.group(1)))
            else:
                pattern += re.escape(part)
        compiled.append((key, re.compile(pattern, re.S), indices))
    # Prefer templates with more fixed text.
    compiled.sort(key=lambda item: len(re.sub(r"\{\d+\}", "", item[0])), reverse=True)
    return compiled


_PATTERNS = _compile()
_preview_lang: str | None = None


def language_path():
    return config.CONFIG_DIR / "language.json"


def has_saved_lang() -> bool:
    """An existing language file means the user has already chosen a language."""
    try:
        language_path().lstat()
        return True
    except FileNotFoundError:
        return False


def get_lang() -> str:
    if _preview_lang in LANGS:
        return str(_preview_lang)
    try:
        data = json.loads(language_path().read_text(encoding="utf-8"))
        lang = data.get("language") if isinstance(data, dict) else None
        if lang in LANGS:
            return str(lang)
    except (OSError, ValueError):
        pass
    return "zh"


def save_lang(lang: str) -> str:
    if lang not in LANGS:
        raise ValueError("无效语言")
    if _preview_lang is not None:
        set_preview_lang(lang)
        return lang
    path = language_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".language-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"language": lang}, f)
            f.write("\n")
        os.chmod(tmp, 0o660)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return lang


def set_preview_lang(lang: str = "zh") -> None:
    """Use an in-memory language when rendering previews."""
    global _preview_lang
    _preview_lang = lang if lang in LANGS else "zh"


def toggle_lang() -> str:
    return save_lang("en" if get_lang() == "zh" else "zh")


def _format(template: str, args: tuple[Any, ...] | list[Any]) -> str:
    return re.sub(r"\{(\d+)\}", lambda m: str(args[int(m.group(1))]), template)


def tr(text: Any, *args: Any, lang: str | None = None) -> Any:
    """Translate a known template and fill in its arguments."""
    if not isinstance(text, str):
        return text
    current = lang or get_lang()
    selected = EN.get(text, text) if current == "en" else text
    if args:
        return _format(selected, args)
    return selected


def translate(text: Any, lang: str | None = None, _depth: int = 0) -> Any:
    """Translate an already formatted UI or backend message."""
    if not isinstance(text, str) or not text:
        return text
    current = lang or get_lang()
    if current != "en":
        return text
    if text in EN:
        return EN[text]
    if _depth > 4:
        return text
    for key, pattern, indices in _PATTERNS:
        m = pattern.fullmatch(text)
        if not m:
            continue
        args: list[Any] = [""] * (max(indices) + 1)
        for idx, value in zip(indices, m.groups()):
            args[idx] = translate(value, current, _depth + 1) if key in NESTED else value
        return _format(EN[key], args)
    return text


def web_catalog() -> dict[str, Any]:
    return {
        "en": EN,
        "nested": sorted(NESTED),
        "patterns": [
            {"key": key, "source": pattern.pattern, "indices": indices}
            for key, pattern, indices in _PATTERNS
        ],
    }
