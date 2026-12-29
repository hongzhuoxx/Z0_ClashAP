
import base64, json, sys
sys.path.insert(0, ".")
from clashap.config import normalize_subscription, _dump_yaml_simple

yaml_sub = "proxies:\n  - {name: A, type: ss, server: 1.1.1.1, port: 1, cipher: aes-128-gcm, password: x}\n"
assert normalize_subscription(yaml_sub) == yaml_sub.strip()
b64yaml = base64.b64encode(yaml_sub.encode()).decode()
assert normalize_subscription(b64yaml).startswith("proxies:")

links = "\n".join([
  "ss://" + base64.urlsafe_b64encode(b"aes-128-gcm:pw").decode().rstrip("=") + "@1.2.3.4:8388#HK%2001",
  "ss://" + base64.b64encode(b"aes-256-gcm:pw@example.com:443").decode() + "#JP",
  "vmess://" + base64.b64encode(json.dumps({"v":"2","ps":"US VMess","add":"a.example.com","port":"443","id":"uuid-1","aid":"0","net":"ws","tls":"tls","path":"/x","host":"a.example.com"}).encode()).decode(),
  "trojan://pass@t.example.com:443?security=tls&sni=t.example.com#TW",
  "vless://uuid-2@v.example.com:443?encryption=none&security=reality&sni=www.microsoft.com&fp=chrome&pbk=abc&sid=01&type=tcp&flow=xtls-rprx-vision#SG",
  "hysteria2://pw@h.example.com:443?sni=h.example.com#HY2",
])
b64links = base64.b64encode(links.encode()).decode()
out = normalize_subscription(b64links)
print(out)
try:
    import yaml
    d = yaml.safe_load(out)
except ImportError:
    d = None
    print("no pyyaml on box; checking structure textually")
if d is not None:
    types = [p["type"] for p in d["proxies"]]
    assert types == ["ss", "ss", "vmess", "trojan", "vless", "hysteria2"]
else:
    assert out.count(chr(34)+"ss"+chr(34)) == 2
    assert chr(34)+"vmess"+chr(34) in out and chr(34)+"trojan"+chr(34) in out and chr(34)+"vless"+chr(34) in out and chr(34)+"hysteria2"+chr(34) in out
assert "HK 01" in out
plain = normalize_subscription(links)
assert "节点选择" in plain
try:
    normalize_subscription("<html><body>login</body></html>")
    raise SystemExit("should fail")
except ValueError as e:
    print("html rejected:", e)
print("subscription normalization tests PASSED")
