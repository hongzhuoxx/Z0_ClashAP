"""Unit tests for ClashAP IP / dnsmasq lease / neighbour / station parsers."""
from clashap.system import (
    classify_iface,
    merge_ap_clients,
    parse_dnsmasq_leases,
    parse_ip_addr,
    parse_ip_neigh,
    parse_iw_stations,
)

LEASES = """1798444800 a4:83:e7:12:9b:c1 10.42.0.34 iPhone 01:a4:83:e7:12:9b:c1
1798444800 3c:22:fb:08:4d:e2 10.42.0.57 MacBook-Air *
1798444700 dc:a6:32:77:a1:b3 10.42.0.91 * *
1798444600 00:11:22:33:44:55 10.42.0.200 OldPhone *
garbage line
"""
NEIGH = """10.42.0.34 dev wlan0 lladdr a4:83:e7:12:9b:c1 REACHABLE
10.42.0.57 dev wlan0 lladdr 3c:22:fb:08:4d:e2 STALE
10.42.0.108 dev wlan0 lladdr f0:18:98:55:20:7c DELAY
10.42.0.200 dev wlan0 lladdr 00:11:22:33:44:55 FAILED
10.42.0.201 dev wlan0  INCOMPLETE
"""
IW = """Station a4:83:e7:12:9b:c1 (on wlan0)
	inactive time:	120 ms
Station dc:a6:32:77:a1:b3 (on wlan0)
	inactive time:	900 ms
Station f0:18:98:55:20:7c (on wlan0)
	inactive time:	10 ms
Station 3c:22:fb:08:4d:e2 (on wlan0)
"""
ADDR = """1: lo    inet 127.0.0.1/8 scope host lo\\       valid_lft forever preferred_lft forever
2: eth0    inet 192.168.1.88/24 brd 192.168.1.255 scope global dynamic eth0\\       valid_lft 80000sec
3: wlan0    inet 10.42.0.1/24 brd 10.42.0.255 scope global noprefixroute wlan0\\       valid_lft forever
4: Meta    inet 198.18.0.1/30 scope global Meta\\       valid_lft forever
5: usb0    inet 192.168.137.2/24 brd 192.168.137.255 scope global usb0
"""

leases = parse_dnsmasq_leases(LEASES)
assert [l["ip"] for l in leases] == ["10.42.0.34", "10.42.0.57", "10.42.0.91", "10.42.0.200"], leases
assert leases[0]["hostname"] == "iPhone" and leases[2]["hostname"] == ""

neigh = parse_ip_neigh(NEIGH)
assert len(neigh) == 5 and neigh[3]["state"] == "FAILED" and neigh[4]["mac"] == ""

stations = parse_iw_stations(IW)
assert len(stations) == 4

# With iw: only associated stations; lease gives hostname; neigh fills missing IP; sorted by IP
merged = merge_ap_clients(leases, neigh, stations)
assert [c["ip"] for c in merged] == ["10.42.0.34", "10.42.0.57", "10.42.0.91", "10.42.0.108"], merged
assert merged[3]["hostname"] == "" and merged[3]["mac"] == "f0:18:98:55:20:7c"
assert all(c["mac"] != "00:11:22:33:44:55" for c in merged)

# Without iw: leases + good neighbours, FAILED lease dropped
merged2 = merge_ap_clients(leases, neigh, None)
ips2 = [c["ip"] for c in merged2]
assert "10.42.0.200" not in ips2 and "10.42.0.108" in ips2 and "10.42.0.34" in ips2, merged2

addrs = parse_ip_addr(ADDR)
assert [(a["iface"], a["ip"]) for a in addrs] == [
    ("eth0", "192.168.1.88"), ("wlan0", "10.42.0.1"), ("usb0", "192.168.137.2")
], addrs
assert classify_iface("eth0") == ("ethernet", "网口")
assert classify_iface("enx00e04c") == ("ethernet", "网口")
assert classify_iface("wlan0", "wlan0", True) == ("ap", "热点")
assert classify_iface("wlan0", "wlan0", False) == ("wifi", "Wi-Fi")
print("IP / lease / neigh parser tests PASSED")
