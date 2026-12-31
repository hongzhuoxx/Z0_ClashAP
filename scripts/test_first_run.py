#!/usr/bin/env python3
"""Test the first-launch language picker without writing user configuration."""
import json
import os
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP = tempfile.TemporaryDirectory(prefix="clashap-first-run-")
os.environ["CLASHAP_CONFIG_DIR"] = TMP.name
os.environ["CLASHAP_MIHOMO_HOME"] = TMP.name
sys.path.insert(0, str(ROOT))

from http.server import ThreadingHTTPServer
from clashap import i18n, ui, web


class FB:
    def __init__(self):
        self.frames = []
    def blit_pil(self, image):
        self.frames.append(image.copy())


class Keys:
    def __init__(self, keys):
        self.keys = list(keys)
    def read_key(self, timeout=0.25):
        if not self.keys:
            raise AssertionError("Picker requested unexpected additional input")
        key = self.keys.pop(0)
        if callable(key):
            return key()
        return key


def reset():
    try:
        i18n.language_path().unlink()
    except FileNotFoundError:
        pass


def run(keys):
    fb = FB()
    result = ui.ClashAPUI().choose_initial_language(fb, Keys(keys))
    return result, fb


def main():
    reset()
    assert not i18n.has_saved_lang()

    for keys, expected in [
        (["ENTER"], "zh"),
        (["DOWN", "ENTER"], "en"),
        (["RIGHT", "ENTER"], "en"),
        (["UP", "ENTER"], "en"),
        (["LEFT", "ENTER"], "en"),
        (["RIGHT", "LEFT", "SPACE"], "zh"),
    ]:
        reset()
        ok, fb = run(keys)
        assert ok and fb.frames[0].size == (320, 170)
        assert i18n.has_saved_lang()
        assert json.loads(i18n.language_path().read_text())["language"] == expected
        before = i18n.language_path().read_bytes()
        ok, fb = run([])
        assert ok and not fb.frames, "Saved language must skip the picker"
        assert i18n.language_path().read_bytes() == before

    reset()
    ok, _ = run(["ESC"])
    assert ok and not i18n.has_saved_lang() and i18n.get_lang() == "zh"
    ok, _ = run(["QUIT"])
    assert not ok and not i18n.has_saved_lang()

    def choose_elsewhere():
        i18n.save_lang("en")
        return None
    ok, fb = run([choose_elsewhere])
    assert ok and len(fb.frames) == 1 and i18n.get_lang() == "en"

    reset()
    preview = ui.ClashAPUI(preview=True)
    fb = FB()
    assert preview.choose_initial_language(fb, Keys([])) and not fb.frames
    i18n._preview_lang = None

    server = ThreadingHTTPServer(("127.0.0.1", 0), web.ClashAPWebHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        def get(path):
            with urllib.request.urlopen(base + path, timeout=5) as r:
                return r.read().decode()
        assert json.loads(get("/api/language"))["chosen"] is False
        assert '"chosen": false' in get("/")
        assert not i18n.has_saved_lang()
        req = urllib.request.Request(base + "/api/language",
              data=json.dumps({"language": "zh"}).encode(),
              headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=5) as r:
            assert json.load(r)["ok"]
        assert json.loads(get("/api/language")) == {"ok": True, "language": "zh", "chosen": True}
        assert '"chosen": true' in get("/")
    finally:
        server.shutdown()
        server.server_close()

    for p in (ROOT / "packaging").rglob("*"):
        if p.is_file():
            assert b"language.json" not in p.read_bytes(), f"Packaging must not create or remove language settings: {p}"
    print("first-run language tests passed")


if __name__ == "__main__":
    try:
        main()
    finally:
        TMP.cleanup()
