#!/usr/bin/env python3
"""Check maintainer scripts and simulate installation without changing the host."""
import importlib.util
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_store", ROOT / "scripts/check-store.py")
check_store = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_store)


def simulate(upgrade, removal):
    nonroot = (ROOT / "packaging/49-clashap.rules").exists()
    with tempfile.TemporaryDirectory(prefix="clashap-store-") as td:
        base = Path(td)
        bindir = base / "fakebin"
        bindir.mkdir()
        for d in ("etc/clashap", "var/lib/clashap", "usr/share/clashap/geodata",
                  "etc/polkit-1/rules.d", "run/systemd/system", "lib/systemd/system", "usr/lib/systemd/system"):
            (base / d).mkdir(parents=True, exist_ok=True)
        polkit = base / "etc/polkit-1/rules.d/49-clashap.rules"
        if nonroot:
            shutil.copy(ROOT / "packaging/49-clashap.rules", base / "usr/share/clashap/49-clashap.rules")
        settings = base / "etc/clashap/settings.json"
        settings.write_text("demo settings\n")
        language = base / "etc/clashap/language.json"
        if upgrade:
            language.write_text('{"language":"en"}\n')
            language.chmod(0o660)
            os.chmod(base / "etc/clashap", 0o755)
            if nonroot:
                polkit.write_text("// old\n")
                polkit.chmod(0o600)
        else:
            os.chmod(base / "etc/clashap", 0o755)

        demo = pwd.getpwuid(os.getuid()).pw_name if shutil.which("setfacl") else "demo"
        if upgrade and nonroot and shutil.which("setfacl"):
            directory = base / "etc/clashap"
            subprocess.run(["setfacl", "-d", "-m", f"u::rwx,u:{demo}:rwx,g::rwx,m::rwx,o::---", str(directory)], check=True)
            language.unlink()
            language.write_text('{"language":"en"}\n')
            language.chmod(0o660)
            subprocess.run(["setfacl", "-k", str(directory)], check=True)
            os.chmod(directory, 0o755)

        log = base / "commands.log"
        fake = {
            "getent": 'if [ "$1" = passwd ] && [ "$2" = 1000 ]; then echo USERNAME:x:1000:1000::/tmp:/bin/sh; fi\nexit 0'.replace("USERNAME", demo),
            "systemctl": 'echo "systemctl $*" >> "$TEST_LOG"\nexit 0',
            "pgrep": "exit 1",
        }
        for name in ("addgroup", "groupadd", "adduser", "useradd", "chown", "usermod"):
            fake[name] = "exit 0"
        if not shutil.which("setfacl"):
            fake["setfacl"] = "exit 0"
        for name, body in fake.items():
            p = bindir / name
            p.write_text("#!/bin/sh\n" + body + "\n")
            p.chmod(0o755)
        ctl = base / "usr/bin/clashap-ctl"
        ctl.parent.mkdir(parents=True)
        ctl.write_text('#!/bin/sh\ntouch "$TEST_BASE/etc/clashap/runtime_config.yaml"\n')
        ctl.chmod(0o755)

        def run(name, *args):
            text = (ROOT / "packaging/DEBIAN" / name).read_text()
            text = re.sub(r"(?<![\w./-])/(?:etc|usr|var|lib|run)(?=/|\s|$)",
                          lambda m: str(base) + m.group(0), text)
            # Every rewritten absolute system path must stay inside the sandbox.
            cleaned = text.replace(str(base), "sandbox")
            for line in cleaned.splitlines():
                if not line.lstrip().startswith("#"):
                    assert not re.search(r"(?<![\w./-])/(?:etc|usr|var|lib|run)(?=/|\s|$)", line), line
            script = base / (name + ".sh")
            script.write_text(text)
            env = dict(os.environ)
            env.update(PATH=str(bindir) + os.pathsep + env.get("PATH", ""),
                       TEST_LOG=str(log), TEST_BASE=str(base))
            result = subprocess.run(["/bin/sh", "-c", 'umask 077; exec /bin/sh "$@"', "sh", str(script), *args],
                                    env=env, text=True, capture_output=True)
            assert result.returncode == 0, (name, result.stdout, result.stderr)

        if upgrade:
            if (ROOT / "packaging/DEBIAN/preinst").exists():
                run("preinst", "upgrade")
            run("prerm", "upgrade")
        run("postinst", "configure")
        expected = 0o2770 if nonroot else 0o750
        for d in ("etc/clashap", "var/lib/clashap"):
            actual = (base / d).stat().st_mode & 0o7777
            assert actual == expected, (d, oct(actual), oct(expected))
        assert settings.read_text() == "demo settings\n"
        if upgrade and nonroot:
            assert language.stat().st_mode & 0o777 == 0o660, oct(language.stat().st_mode)
        if upgrade:
            assert language.read_text() == '{"language":"en"}\n'
        else:
            assert not language.exists()
        if nonroot:
            assert polkit.read_bytes() == (ROOT / "packaging/49-clashap.rules").read_bytes()
            assert polkit.stat().st_mode & 0o777 == 0o644
        assert "systemctl enable clashap-web.service" in log.read_text()
        run("postrm", "upgrade")
        if nonroot:
            assert polkit.exists()
        run("prerm", "remove")
        run("postrm", removal)
        if nonroot:
            assert not polkit.exists()


def main():
    nonroot = (ROOT / "packaging/49-clashap.rules").exists()
    for name in check_store.MAINTAINER_SCRIPTS:
        p = ROOT / "packaging/DEBIAN" / name
        if p.exists():
            subprocess.run(["sh", "-n", str(p)], check=True)
            findings = check_store.check_script(name, p.read_text())
            if nonroot:
                bad = [x for x in findings if x[0] in ("warn", "danger")]
                assert not bad, bad
    for upgrade in (False, True):
        for removal in ("remove", "purge"):
            simulate(upgrade, removal)
    print("store packaging tests passed")


if __name__ == "__main__":
    main()
