"""Verify subscription DNS fields survive runtime config generation."""
import os, sys, tempfile
from pathlib import Path

tmp = tempfile.mkdtemp()
os.environ["CLASHAP_CONFIG_DIR"] = tmp
os.environ["CLASHAP_MIHOMO_HOME"] = tmp
sys.path.insert(0, "/workspace/cardputer-clash-ap")
from clashap import config

sub = """
dns:
  enable: false
  ipv6: true
  use-hosts: true
  enhanced-mode: fake-ip
  fake-ip-range: 198.18.0.1/16
  listen: 127.0.0.1:53
  default-nameserver: [223.5.5.5]
  proxy-server-nameserver:
    - https://dns.example.invalid/dns-query/a
    - https://dns.example.invalid/dns-query/b
  nameserver:
    - https://dns.example.invalid/dns-query
  fallback:
    - https://fallback.example.invalid/dns-query
  fallback-filter:
    geoip: true
    geoip-code: CN
  nameserver-policy:
    '+.example.invalid': https://dns.example.invalid/dns-query
  fake-ip-filter:
    - '*.lan'
  direct-nameserver:
    - 1.2.4.8
proxies:
  - {name: N1, type: ss, server: n.example.invalid, port: 1, cipher: aes-128-gcm, password: x}
proxy-groups:
  - {name: G, type: select, proxies: [N1]}
rules:
  - MATCH,G
"""
config.write_user_config(sub)
p = config.generate_runtime_config()
text = Path(p).read_text()

try:
    import yaml
except ImportError:
    yaml = None

if yaml is not None:
    d = yaml.safe_load(text)
    dns = d["dns"]
    assert len(dns["proxy-server-nameserver"]) == 2, dns
    assert dns["use-hosts"] is True
    assert dns["ipv6"] is True
    assert dns["fallback-filter"]["geoip-code"] == "CN"
    assert dns["direct-nameserver"] == ["1.2.4.8"]
    assert dns["nameserver"] == ["https://dns.example.invalid/dns-query"]
    assert dns["fallback"] == ["https://fallback.example.invalid/dns-query"]
    assert dns["default-nameserver"] == ["223.5.5.5"]
    assert "*.lan" in dns["fake-ip-filter"]
    assert dns["enable"] is True and dns["listen"] == "0.0.0.0:1053"
    assert d["tun"]["enable"] is True
    print("PyYAML path: subscription DNS fields preserved")
else:
    for needle in ("proxy-server-nameserver", "use-hosts", "fallback-filter", "direct-nameserver", "listen: 0.0.0.0:1053"):
        assert needle in text, needle
    assert "listen: 127.0.0.1:53" not in text
    print("fallback path: subscription DNS fields preserved")

# no user dns -> defaults applied
config.write_user_config("proxies: []\nrules: [MATCH,DIRECT]\n")
d2text = Path(config.generate_runtime_config()).read_text()
assert "doh.pub" in d2text
print("DNS merge tests PASSED")
