"""Non-root control daemon for Z0_ClashAP.

Runs as the dedicated system user clashap inside clashap-mihomo.service with
CAP_NET_ADMIN / CAP_NET_RAW / CAP_NET_BIND_SERVICE. It owns the mihomo child
process (which inherits those ambient capabilities, so TUN, auto-route and the
fake-ip DNS listener keep working) and performs the NetworkManager hotspot
actions that the polkit rule installed for this user allows.

The on-device UI (APPLaunch, desktop user), the web UI and clashap-ctl send one
JSON request per connection over the Unix socket /run/clashap/control.sock.
Clients are authorised with SO_PEERCRED: root, the clashap service user, the
desktop user (uid 1000) and members of the sudo / clashap groups are accepted.
"""

from __future__ import annotations

import grp
import json
import os
import pwd
import signal
import socket
import struct
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from .config import MIHOMO_HOME_DIR, RUNTIME_CONFIG_PATH, generate_runtime_config, load_settings

RUNTIME_DIR = Path(os.environ.get("CLASHAP_RUNTIME_DIR", "/run/clashap"))
SOCKET_PATH = RUNTIME_DIR / "control.sock"
WANTED_PATH = MIHOMO_HOME_DIR / "vpn-wanted"
MIHOMO_BIN = Path(os.environ.get("CLASHAP_MIHOMO_BIN", "/usr/lib/clashap/mihomo"))
SERVICE_USER = "clashap"
DESKTOP_UID = 1000

_PEERCRED = struct.Struct("3i")


def peer_allowed(uid: int, pid: int) -> bool:
    if uid == 0 or uid == DESKTOP_UID:
        return True
    try:
        if pwd.getpwuid(uid).pw_name == SERVICE_USER:
            return True
    except KeyError:
        pass
    groups: set[int] = set()
    try:
        groups.add(pwd.getpwuid(uid).pw_gid)
    except KeyError:
        pass
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("Groups:"):
                groups.update(int(x) for x in line.split()[1:])
    except Exception:
        pass
    for name in ("sudo", SERVICE_USER):
        try:
            if grp.getgrnam(name).gr_gid in groups:
                return True
        except KeyError:
            pass
    return False


class Core:
    """Owns the mihomo child process."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen[bytes] | None = None
        self.lock = threading.RLock()

    def running(self) -> bool:
        with self.lock:
            return self.proc is not None and self.proc.poll() is None

    def start(self) -> tuple[bool, str]:
        with self.lock:
            if self.running():
                return True, "Clash Meta 已在运行"
            try:
                generate_runtime_config(load_settings())
            except Exception as exc:  # noqa: BLE001
                return False, f"生成运行配置失败: {exc}"
            if not MIHOMO_BIN.exists():
                return False, "未找到 mihomo 核心"
            try:
                self.proc = subprocess.Popen(
                    [str(MIHOMO_BIN), "-d", str(MIHOMO_HOME_DIR), "-f", str(RUNTIME_CONFIG_PATH)],
                    stdin=subprocess.DEVNULL,
                )
            except Exception as exc:  # noqa: BLE001
                return False, f"启动 mihomo 失败: {exc}"
            try:
                WANTED_PATH.write_text("1\n", encoding="utf-8")
            except OSError:
                pass
            time.sleep(1.2)
            if self.proc.poll() is not None:
                code = self.proc.returncode
                self.proc = None
                return False, f"mihomo 启动后退出 (code {code})，详见 journalctl -u clashap-mihomo"
            return True, "Clash Meta 已启动"

    def stop(self, clear_wanted: bool = True) -> tuple[bool, str]:
        with self.lock:
            if clear_wanted:
                try:
                    WANTED_PATH.unlink()
                except OSError:
                    pass
            if self.proc is None or self.proc.poll() is not None:
                self.proc = None
                return True, "Clash Meta 已关闭"
            self.proc.terminate()
            try:
                self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    pass
            self.proc = None
            return True, "Clash Meta 已关闭"

    def restart(self) -> tuple[bool, str]:
        with self.lock:
            self.stop(clear_wanted=False)
            return self.start()

    def restore_if_wanted(self) -> None:
        if WANTED_PATH.exists():
            ok, msg = self.start()
            print(f"clashap supervisor: restore vpn -> {ok} {msg}", flush=True)

    def watch(self, stop_evt: threading.Event) -> None:
        delay = 3.0
        while not stop_evt.wait(2.0):
            with self.lock:
                dead = self.proc is not None and self.proc.poll() is not None
                if dead:
                    code = self.proc.returncode if self.proc else None
                    self.proc = None
                    wanted = WANTED_PATH.exists()
                else:
                    if self.proc is not None:
                        delay = 3.0
                    continue
            if wanted:
                print(f"clashap supervisor: mihomo exited (code {code}), restarting", flush=True)
                time.sleep(delay)
                delay = min(delay * 2, 60.0)
                self.start()


def handle(core: Core, req: dict[str, Any]) -> dict[str, Any]:
    from . import system

    cmd = str(req.get("cmd", ""))
    if cmd == "ping":
        return {"ok": True, "message": "pong"}
    if cmd == "vpn_status":
        return {"ok": True, "running": core.running()}
    if cmd == "vpn_on":
        ok, msg = core.start()
    elif cmd == "vpn_off":
        ok, msg = core.stop()
    elif cmd == "vpn_restart":
        ok, msg = core.restart()
    elif cmd == "vpn_reload":
        try:
            generate_runtime_config(load_settings())
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "message": f"生成运行配置失败: {exc}"}
        if not core.running():
            return {"ok": True, "message": "配置已生成（代理当前未启动）"}
        settings = load_settings()
        from .api import MihomoAPI

        api = MihomoAPI(
            host=str(settings.get("api_host", "127.0.0.1")),
            port=int(settings.get("api_port", 9090)),
            secret=str(settings.get("api_secret", "")),
        )
        if api.reload_config(str(RUNTIME_CONFIG_PATH)):
            return {"ok": True, "message": "Clash Meta 配置已热重载"}
        ok, msg = core.restart()
        return {"ok": ok, "message": msg, "running": core.running()}
    elif cmd == "ap_on":
        ok, msg = system._start_ap_direct()
    elif cmd == "ap_off":
        ok, msg = system._stop_ap_direct()
    else:
        return {"ok": False, "message": f"未知命令: {cmd}"}
    return {"ok": ok, "message": msg, "running": core.running()}


def serve() -> int:
    core = Core()
    stop_evt = threading.Event()

    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    try:
        SOCKET_PATH.unlink()
    except FileNotFoundError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(SOCKET_PATH))
    os.chmod(SOCKET_PATH, 0o666)
    srv.listen(16)
    srv.settimeout(1.0)

    def _term(signum: int, frame: Any) -> None:  # noqa: ARG001
        stop_evt.set()

    signal.signal(signal.SIGTERM, _term)
    signal.signal(signal.SIGINT, _term)

    core.restore_if_wanted()
    threading.Thread(target=core.watch, args=(stop_evt,), daemon=True).start()
    print(f"clashap supervisor: listening on {SOCKET_PATH} as uid {os.geteuid()}", flush=True)

    def _client(conn: socket.socket) -> None:
        with conn:
            try:
                conn.settimeout(60)
                pid, uid, _gid = _PEERCRED.unpack(
                    conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, _PEERCRED.size)
                )
                if not peer_allowed(uid, pid):
                    conn.sendall(json.dumps({"ok": False, "message": "没有权限控制 Z0_ClashAP"}).encode() + b"\n")
                    return
                buf = b""
                while b"\n" not in buf and len(buf) < 65536:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buf += chunk
                try:
                    req = json.loads(buf.decode("utf-8", "replace").strip() or "{}")
                    if not isinstance(req, dict):
                        req = {}
                except Exception:  # noqa: BLE001
                    req = {}
                resp = handle(core, req)
                conn.sendall(json.dumps(resp, ensure_ascii=False).encode("utf-8") + b"\n")
            except Exception as exc:  # noqa: BLE001
                try:
                    conn.sendall(json.dumps({"ok": False, "message": str(exc)}).encode() + b"\n")
                except Exception:  # noqa: BLE001
                    pass

    while not stop_evt.is_set():
        try:
            conn, _ = srv.accept()
        except socket.timeout:
            continue
        except OSError:
            break
        threading.Thread(target=_client, args=(conn,), daemon=True).start()

    core.stop(clear_wanted=False)
    srv.close()
    try:
        SOCKET_PATH.unlink()
    except FileNotFoundError:
        pass
    return 0


def request(cmd: str, timeout: float = 45.0) -> dict[str, Any] | None:
    """Send a command to the supervisor. Returns None when it is unreachable."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as c:
            c.settimeout(timeout)
            c.connect(str(SOCKET_PATH))
            c.sendall(json.dumps({"cmd": cmd}).encode() + b"\n")
            buf = b""
            while b"\n" not in buf:
                chunk = c.recv(4096)
                if not chunk:
                    break
                buf += chunk
        data = json.loads(buf.decode("utf-8", "replace").strip() or "{}")
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None
