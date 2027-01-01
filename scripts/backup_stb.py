#!/usr/bin/env python3
"""Full ADB backup of a Jio STB before unlocking/wiping/modifying a new device.

Examples:
    python scripts/backup_stb.py
    python scripts/backup_stb.py --serial 192.168.50.2:5555
    python scripts/backup_stb.py --connect 192.168.137.25:5555
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ADB = REPO_ROOT / "adb.exe"
if not ADB.exists():
    ADB = Path(shutil.which("adb") or "adb")

# Files/dirs on the device that hold user/app configuration worth preserving.
PULL_TARGETS = [
    "/sdcard/Android/data/com.gathin.tvhome",
    "/sdcard/Android/data/com.home.tv",
    "/sdcard/Android/data/dev.dedsec.micbridge",
    "/sdcard/Android/data/com.klevico.monet",
    "/sdcard/Android/data/com.projectivy.plugin.launcher",
    "/sdcard/Android/data/com.jio.media.stb.jiostore",
    "/sdcard/Android/data/com.jio.stb",
    "/sdcard/Download",
]

# Shell commands whose text output is saved verbatim.
SHELL_DUMPS = {
    "getprop.txt": ["getprop"],
    "uname.txt": ["uname", "-a"],
    "date_uptime.txt": ["sh", "-c", "date; uptime"],
    "pm_list_packages_f.txt": ["pm", "list", "packages", "-f"],
    "pm_list_packages_enabled.txt": ["pm", "list", "packages", "-e"],
    "pm_list_packages_disabled.txt": ["pm", "list", "packages", "-d"],
    "pm_list_packages_uninstalled.txt": ["pm", "list", "packages", "-u"],
    "pm_list_packages_thirdparty.txt": ["pm", "list", "packages", "-3"],
    "pm_list_packages_system.txt": ["pm", "list", "packages", "-s"],
    "settings_global.txt": ["settings", "list", "global"],
    "settings_secure.txt": ["settings", "list", "secure"],
    "settings_system.txt": ["settings", "list", "system"],
    "uimode.txt": ["cmd", "uimode", "night"],
    "wm_size.txt": ["wm", "size"],
    "wm_density.txt": ["wm", "density"],
    "accessibility.txt": ["shell_dummy"],  # handled specially below
    "home_activity.txt": ["shell_dummy"],
    "df.txt": ["df", "-h"],
    "mounts.txt": ["mount"],
    "cpuinfo.txt": ["cat", "/proc/cpuinfo"],
    "meminfo.txt": ["cat", "/proc/meminfo"],
    "dumpsys_package.txt": ["dumpsys", "package"],
    "dumpsys_display.txt": ["dumpsys", "display"],
    "dumpsys_wifi.txt": ["dumpsys", "wifi"],
    "dumpsys_account.txt": ["dumpsys", "account"],
    "dumpsys_activity_top.txt": ["sh", "-c", "dumpsys activity activities | grep -E 'mResumedActivity|mFocusedActivity'"],
}


def run(cmd, timeout=120, binary=False):
    """Run a host command, returning (returncode, stdout, stderr)."""
    try:
        proc = subprocess.run(
            [str(c) for c in cmd],
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 124, b"" if binary else "", "TIMEOUT"
    except FileNotFoundError as exc:
        return 127, b"" if binary else "", str(exc)
    if binary:
        return proc.returncode, proc.stdout, proc.stderr.decode("utf-8", "replace")
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def adb(args, serial=None, timeout=120, binary=False):
    cmd = [ADB]
    if serial:
        cmd += ["-s", serial]
    cmd += args
    return run(cmd, timeout=timeout, binary=binary)


def list_devices():
    rc, out, _ = adb(["devices", "-l"])
    devices = []
    for line in out.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    return devices, out


def resolve_serial(requested=None, connect=None):
    if connect:
        rc, out, err = adb(["connect", connect], timeout=15)
        print(f"[*] adb connect {connect}: {out.strip() or err.strip()}")
        time.sleep(1)
    devices, raw = list_devices()
    if requested:
        # Allow matching a full serial or a tcp host:port prefix.
        matches = [d for d in devices if d == requested or d.startswith(requested)]
        if not matches:
            print(f"[!] Device '{requested}' is not attached.\n{raw}")
            return None
        return matches[0]
    if not devices:
        print(f"[!] No ADB device connected.\n{raw}")
        return None
    if len(devices) > 1:
        print(f"[!] Multiple devices connected, pick one with --serial: {devices}")
        return None
    return devices[0]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save_text(path, content):
    path.write_text(content, encoding="utf-8", errors="replace")


def dump_shell(serial, out_dir, filename, shell_args):
    rc, out, err = adb(["shell", *shell_args], serial=serial, timeout=180)
    text = out
    if err.strip():
        text += f"\n--- stderr (rc={rc}) ---\n{err}"
    save_text(out_dir / filename, text)
    return rc == 0


def dump_special(serial, out_dir, base):
    # Accessibility services + enabled flag
    lines = []
    for key in ("enabled_accessibility_services", "accessibility_enabled"):
        rc, out, err = adb(["shell", "settings", "get", "secure", key], serial=serial)
        lines.append(f"{key} = {out.strip() or err.strip()}")
    save_text(base / "accessibility.txt", "\n".join(lines) + "\n")

    # Current home activity resolution
    lines = []
    for cmd in (
        ["cmd", "package", "resolve-activity", "--brief", "-c", "android.intent.category.HOME"],
        ["settings", "get", "secure", "user_setup_complete"],
    ):
        rc, out, err = adb(["shell", *cmd], serial=serial)
        lines.append(f"$ {' '.join(cmd)}\n{out.strip()}{(' | ' + err.strip()) if err.strip() else ''}")
    save_text(base / "home_activity.txt", "\n\n".join(lines) + "\n")


def pull_target(serial, out_dir, remote, summary):
    dest = out_dir / "sdcard" / remote.lstrip("/").replace(":", "_")
    dest.parent.mkdir(parents=True, exist_ok=True)
    rc, out, err = adb(["pull", remote, str(dest)], serial=serial, timeout=300)
    ok = rc == 0 and dest.exists()
    msg = (out or err).strip().splitlines()
    if ok:
        summary["pulled"].append(remote)
        print(f"  [+] pulled {remote}")
    else:
        summary["skipped"].append((remote, msg[-1] if msg else "failed"))
        print(f"  [-] skipped {remote}: {msg[-1] if msg else 'not present/denied'}")
    return ok


def pull_third_party_apks(serial, out_dir, summary):
    rc, out, err = adb(["shell", "pm", "list", "packages", "-3"], serial=serial)
    if rc != 0:
        summary["skipped"].append(("third-party APKs", err.strip() or "pm failed"))
        return
    packages = [line.split(":", 1)[1].strip() for line in out.splitlines() if line.startswith("package:")]
    apk_root = out_dir / "apks"
    apk_root.mkdir(exist_ok=True)
    print(f"[*] Pulling APKs for {len(packages)} third-party packages...")
    for pkg in packages:
        rc, out, err = adb(["shell", "pm", "path", pkg], serial=serial)
        paths = [l.strip()[5:] for l in out.splitlines() if l.strip().startswith("package:")]
        if not paths:
            summary["skipped"].append((f"apk:{pkg}", "pm path empty"))
            continue
        pkg_dir = apk_root / pkg
        pkg_dir.mkdir(parents=True, exist_ok=True)
        for idx, remote in enumerate(paths):
            name = Path(remote).name
            if len(paths) > 1 and idx > 0 and not name.lower().endswith(".apk"):
                name = f"{idx}_{name}"
            dest = pkg_dir / name
            rc, out, err = adb(["pull", remote, str(dest)], serial=serial, timeout=300)
            if rc == 0 and dest.exists():
                summary["apks"].append(str(dest.relative_to(out_dir)))
            else:
                summary["skipped"].append((f"apk:{remote}", (err or out).strip().splitlines()[-1] if (err or out).strip() else "pull failed"))
    print(f"  [+] pulled {len(summary['apks'])} APK files")


def screenshot(serial, out_dir):
    rc, data, err = adb(["exec-out", "screencap", "-p"], serial=serial, timeout=60, binary=True)
    if rc == 0 and data.startswith(b"\x89PNG"):
        path = out_dir / "screenshot.png"
        path.write_bytes(data)
        print(f"  [+] screenshot -> {path.name}")
        return True
    return False


def main():
    parser = argparse.ArgumentParser(description="Full ADB backup of a Jio STB")
    parser.add_argument("--serial", help="ADB serial or IP:5555 (auto-detected if only one device)")
    parser.add_argument("--connect", help="Run 'adb connect <ip:5555>' first")
    parser.add_argument("--out", help="Output directory (default backups/<serial>_<timestamp>)")
    parser.add_argument("--skip-apks", action="store_true", help="Do not pull third-party APKs")
    parser.add_argument("--skip-dumps", action="store_true", help="Do not run dumpsys commands")
    args = parser.parse_args()

    serial = resolve_serial(args.serial, args.connect)
    if not serial:
        return 1

    _, model_out, _ = adb(["shell", "getprop", "ro.product.model"], serial=serial)
    model = model_out.strip() or "unknown"
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    safe_serial = serial.replace(":", "_")
    out_dir = Path(args.out) if args.out else REPO_ROOT / "backups" / f"{safe_serial}_{model}_{stamp}"
    out_dir.mkdir(parents=True, exist_ok=True)
    dumps_dir = out_dir / "dumps"
    dumps_dir.mkdir(exist_ok=True)
    summary = {"pulled": [], "skipped": [], "apks": []}

    print(f"[*] Backing up device {serial} (model {model}) -> {out_dir}")

    # 1. Text dumps
    print("[*] Collecting device state dumps...")
    for filename, shell_args in SHELL_DUMPS.items():
        if shell_args == ["shell_dummy"]:
            dump_special(serial, dumps_dir, dumps_dir)
            continue
        if args.skip_dumps and filename.startswith("dumpsys_"):
            continue
        dump_shell(serial, dumps_dir, filename, shell_args)
    print(f"  [+] {len(list(dumps_dir.iterdir()))} dump files written")

    # 2. Screenshot
    screenshot(serial, out_dir)

    # 3. App config directories on /sdcard
    print("[*] Pulling /sdcard app configuration directories...")
    for remote in PULL_TARGETS:
        pull_target(serial, out_dir, remote, summary)

    # 4. Third-party APKs
    if not args.skip_apks:
        pull_third_party_apks(serial, out_dir, summary)

    # 5. Repo-side credential snapshot, if present
    cred = REPO_ROOT / "device_credentials.json"
    if cred.exists():
        shutil.copy2(cred, out_dir / "device_credentials.json")
        print("  [+] copied local device_credentials.json")

    # 6. Manifest with checksums
    manifest = out_dir / "MANIFEST.txt"
    lines = [
        "Jio STB Backup Manifest",
        f"Timestamp (local): {datetime.now().isoformat(timespec='seconds')}",
        f"ADB serial: {serial}",
        f"Model: {model}",
        f"ADB version: {run([ADB, 'version'])[1].splitlines()[0] if run([ADB, 'version'])[1] else 'unknown'}",
        "",
        "Files:",
    ]
    for p in sorted(out_dir.rglob("*")):
        if p.is_file() and p != manifest:
            rel = p.relative_to(out_dir)
            lines.append(f"{sha256_file(p)}  {p.stat().st_size:>10}  {rel}")
    lines += ["", "Skipped targets:"]
    lines += [f"  {t}: {why}" for t, why in summary["skipped"]]
    save_text(manifest, "\n".join(lines) + "\n")

    total_files = sum(1 for p in out_dir.rglob("*") if p.is_file())
    total_bytes = sum(p.stat().st_size for p in out_dir.rglob("*") if p.is_file())
    print("\n[+] Backup complete")
    print(f"    Directory : {out_dir}")
    print(f"    Files     : {total_files} ({total_bytes / (1024 * 1024):.2f} MB)")
    print(f"    APKs      : {len(summary['apks'])}")
    print(f"    Skipped   : {len(summary['skipped'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
