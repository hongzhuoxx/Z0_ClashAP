"""Quick smoke tests for ClashAP config generation and web/UI imports."""
import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    os.environ["CLASHAP_CONFIG_DIR"] = tmp
    os.environ["CLASHAP_MIHOMO_HOME"] = tmp
    from clashap.config import generate_runtime_config, save_settings, write_user_config
    from clashap.api import format_speed

    save_settings({"ap_ssid": "TestAP", "ap_password": "password123", "mode": "rule"})
    sample = (
        "proxies:\n"
        "  - {name: HK01, type: ss, server: 1.2.3.4, port: 443, cipher: aes-128-gcm, password: abc}\n"
        "proxy-groups:\n"
        "  - {name: PROXY, type: select, proxies: [HK01, DIRECT]}\n"
        "rules:\n"
        "  - MATCH,PROXY\n"
    )
    write_user_config(sample)
    p = generate_runtime_config()
    txt = Path(p).read_text(encoding="utf-8")
    assert "external-controller: 0.0.0.0:9090" in txt
    assert "listen: 0.0.0.0:1053" in txt
    assert "enable: true" in txt and "stack: system" in txt
    assert "HK01" in txt
    assert format_speed(1536 * 1024) == "1.5M"
    print("Smoke tests PASSED! runtime_config bytes:", len(txt))
