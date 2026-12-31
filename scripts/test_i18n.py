#!/usr/bin/env python3
"""Test persisted Chinese/English switching in the device and web interfaces."""
from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.TemporaryDirectory(prefix="clashap-i18n-")
os.environ["CLASHAP_CONFIG_DIR"] = TMP.name
os.environ["CLASHAP_MIHOMO_HOME"] = str(Path(TMP.name) / "data")
sys.path.insert(0, str(ROOT))

from PIL import ImageDraw
from http.server import ThreadingHTTPServer
from clashap import i18n, input as keyinput, ui, web
from clashap.config import load_settings, save_settings

CJK = re.compile(r"[\u3400-\u9fff]")


def main() -> None:
    assert i18n.get_lang() == "zh"
    save_settings({"ap_ssid": "热点测试", "sub_url": "https://sub.example.com/demo"})
    original = (Path(TMP.name) / "settings.json").read_bytes()

    app = ui.ClashAPUI()
    app.load_sample_data()
    assert keyinput.KEY_MAP[keyinput.KEY_L] == "LANG"

    drawn = []
    original_text = ImageDraw.ImageDraw.text

    def capture(self, xy, text, *args, **kwargs):
        if xy[0] < 0 or xy[1] < 0 or xy[1] >= ui.H:
            raise AssertionError((xy, text))
        drawn.append(str(text))
        return original_text(self, xy, text, *args, **kwargs)

    def render_all(lang):
        result = []
        for state in ("normal", "empty", "off", "no-config"):
            a = ui.ClashAPUI()
            a.load_sample_data()
            a.groups[0]["name"] = "Proxy"
            a.groups[1]["name"] = "Auto"
            for g in a.groups:
                g["now"] = "Node 1"
                for i, n in enumerate(g["nodes"]):
                    n["name"] = f"Node {i+1}"
            if state == "empty":
                a.groups = []
                a.status["ap_client_list"] = []
                a.status["local_ips"] = []
            elif state == "off":
                a.status["vpn_on"] = False
                a.status["ap_on"] = False
            elif state == "no-config":
                a.groups = []
                a.status["vpn_on"] = False
                a.status["has_user_config"] = False
            for tab in range(4):
                a.tab = tab
                a.set_toast("订阅已保存但重载失败: 配置内容不能为空")
                drawn.clear()
                ImageDraw.ImageDraw.text = capture
                try:
                    im = a.render()
                finally:
                    ImageDraw.ImageDraw.text = original_text
                assert im.size == (320, 170)
                result.extend(drawn)
        if lang == "en":
            allowed = {"Language: 中文", "L:中文", "Enter: switch to 中文"}
            leftovers = [t for t in result if CJK.search(t) and t not in allowed]
            assert not leftovers, leftovers
            assert "1 Home" in result, result
        else:
            assert "1 总览" in result
        return result

    render_all("zh")
    assert app.handle_key("LANG")
    assert i18n.get_lang() == "en"
    assert ui.ClashAPUI() is not None and i18n.get_lang() == "en"
    render_all("en")
    assert (Path(TMP.name) / "settings.json").read_bytes() == original

    # User-provided names must remain unchanged.
    drawn.clear()
    app.toast_until = 0
    app.tab = 1
    ImageDraw.ImageDraw.text = capture
    try:
        app.render()
    finally:
        ImageDraw.ImageDraw.text = original_text
    assert any("节点选择" in t for t in drawn), drawn
    assert any("香港 IEPL 01" in t for t in drawn), drawn
    assert i18n.translate("已切换: 网口") == "Switched to: 网口"

    app.tab = 3
    app.cfg_idx = 2
    assert app.handle_key("ENTER")
    assert i18n.get_lang() == "zh"

    # All Chinese UI literals should be covered.
    missing = set()
    for name in ("ui.py", "system.py", "supervisor.py", "config.py", "web.py"):
        path = ROOT / "clashap" / name
        if not path.exists():
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr":
                if node.args and isinstance(node.args[0], ast.Constant):
                    value = node.args[0].value
                    if isinstance(value, str) and CJK.search(value) and value not in i18n.EN:
                        missing.add(value)
    assert not missing, missing

    # Persistence across separate processes.
    i18n.save_lang("en")
    out = subprocess.check_output(
        [sys.executable, "-c", "from clashap.i18n import get_lang; print(get_lang())"],
        cwd=ROOT, env=os.environ.copy(), text=True,
    )
    assert out.strip() == "en"
    i18n.save_lang("zh")

    sample = ui.ClashAPUI()
    sample.load_sample_data()
    web.get_status = lambda: dict(sample.status)
    web.get_groups = lambda *args: {"groups": sample.groups, "source": "live"}
    web.is_vpn_running = lambda: True

    server = ThreadingHTTPServer(("127.0.0.1", 0), web.ClashAPWebHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def request(path, data=None):
        req = urllib.request.Request(base + path)
        if data is not None:
            req = urllib.request.Request(base + path, data=json.dumps(data).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.read().decode("utf-8")

    try:
        html = request("/")
        assert 'id="langBtn"' in html and "__CLASHAP_I18N__" not in html
        # The initial picker is intentionally bilingual; exclude it from this check.
        static_html = html
        start = static_html.index('<div id="languagePicker"')
        end = static_html.index("<script>", start)
        static_html = static_html[:start] + static_html[end:]
        snippets = re.findall(r">([^<>]+)<", static_html.split("<style>")[0] + static_html.split("</style>")[1].split("<script>")[0])
        for snippet in snippets:
            text = snippet.strip()
            if CJK.search(text) and text != "中文 / English":
                assert text in i18n.EN, text
        assert json.loads(request("/api/language"))["language"] == "zh"
        assert json.loads(request("/api/language", {"language": "en"}))["language"] == "en"
        assert i18n.get_lang() == "en"
        try:
            request("/api/language", {"language": "fr"})
            raise AssertionError("invalid language accepted")
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
        assert i18n.get_lang() == "en"

        node = shutil.which("node")
        if node:
            scripts = re.findall(r"<script>(.*?)<\/script>", html, re.S)
            # Exercise the translation functions served to the browser.
            first = scripts[0].split("(function collectStaticText()")[0]
            check = first + """
const assert = require('assert');
currentLang = 'en';
assert.strictEqual(tr('{0} 台', 3), '3 devices');
assert.strictEqual(translate('订阅已保存但重载失败: 配置内容不能为空'),
  'Subscription saved, but reload failed: Configuration cannot be empty');
assert.strictEqual(translate('热点 测试 已开启'), 'Hotspot 测试 started');
currentLang = 'zh';
assert.strictEqual(tr('{0} 台', 3), '3 台');
"""
            subprocess.run([node, "--input-type=commonjs"], input=check, text=True, check=True)
            for script in scripts:
                subprocess.run([node, "--check", "-"], input=script, text=True, check=True)

        app.handle_key("LANG")
        assert json.loads(request("/api/language"))["language"] == "zh"
    finally:
        server.shutdown()
        server.server_close()

    i18n.language_path().write_text("invalid", encoding="utf-8")
    assert i18n.get_lang() == "zh"
    assert load_settings()["ap_ssid"] == "热点测试"
    print("i18n tests passed")


if __name__ == "__main__":
    try:
        main()
    finally:
        TMP.cleanup()
