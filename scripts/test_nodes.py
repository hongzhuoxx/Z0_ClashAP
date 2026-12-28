import sys
sys.path.insert(0, "/workspace/cardputer-clash-ap")
from clashap import nodes

block = """
mixed-port: 7890
proxies:
  - name: "香港 01"
    type: ss
    server: 1.1.1.1
    port: 443
  - name: 日本 02
    type: vmess
proxy-groups:
  - name: 节点选择
    type: select
    proxies:
      - 自动选择
      - "香港 01"
      - 日本 02
      - DIRECT
  - name: 自动选择
    type: url-test
    proxies:
      - 香港 01
      - 日本 02
    url: http://www.gstatic.com/generate_204
rules:
  - MATCH,节点选择
"""
flow = """
proxies:
  - {name: HK01, type: ss, server: 1.2.3.4, port: 443, cipher: aes-128-gcm, password: abc}
  - {name: 'JP, 02', type: ss, server: 1.2.3.5, port: 443}
proxy-groups:
  - {name: PROXY, type: select, proxies: [HK01, 'JP, 02', DIRECT]}
rules:
  - MATCH,PROXY
"""
for label, text in (("block", block), ("flow", flow)):
    simple = nodes._parse_simple_yaml(text)
    g = nodes.parse_config_groups(text)
    print(label, "simple proxies:", [p.get("name") for p in simple["proxies"]])
    print(label, "groups:", [(x["name"], x["type"], [n["name"] for n in x["nodes"]]) for x in g])

# live API shaping
class FakeAPI:
    def _request(self, method, path, payload=None, timeout=2.0):
        if path == "/providers/proxies":
            return {"providers": {}}
        return {"proxies": {
            "DIRECT": {"type": "Direct"},
            "HK": {"type": "Shadowsocks", "history": [{"delay": 55}]},
            "JP": {"type": "Vmess", "history": []},
            "节点选择": {"type": "Selector", "now": "HK", "all": ["自动", "HK", "JP", "DIRECT"]},
            "自动": {"type": "URLTest", "now": "HK", "all": ["HK", "JP"]},
            "GLOBAL": {"type": "Selector", "now": "节点选择", "all": ["节点选择", "HK", "JP"]},
        }}
gs = nodes.groups_from_api(FakeAPI())
print("live:", [(g["name"], g["type"], g["selectable"], len(g["nodes"])) for g in gs])
assert [g["name"] for g in gs] == ["节点选择", "自动", "GLOBAL"]
assert gs[0]["nodes"][1]["delay"] == 55

class OnlyGlobal(FakeAPI):
    def _request(self, method, path, payload=None, timeout=2.0):
        d = super()._request(method, path)
        if path == "/proxies":
            d["proxies"].pop("节点选择"); d["proxies"].pop("自动")
        return d
gs2 = nodes.groups_from_api(OnlyGlobal())
print("only global:", [g["name"] for g in gs2])
assert [g["name"] for g in gs2] == ["GLOBAL"]
print("nodes tests done")
