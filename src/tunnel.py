#!/usr/bin/env python3
"""Seestar Telescope Network tunnel.

Resolve credentials (env, else prompt on a TTY), pick the telescope, allocate a
P2P session with the user's own ZWO account, run the qemu tunnel, and release
the session on exit. Runs as the container entrypoint.
"""

from __future__ import annotations

import getpass
import os
import signal
import subprocess
import sys

sys.path.insert(0, "/work")
import seestar_status as cloud

QEMU = os.environ.get("QEMU", "qemu-arm")


def prompt(var: str, label: str, secret: bool = False) -> str:
    val = os.environ.get(var)
    if val:
        return val
    if not sys.stdin.isatty():
        sys.exit(
            f"error: {var} is not set and there is no interactive terminal.\n"
            "       put it in .env / the environment, or run interactively:\n"
            "         docker compose run --service-ports --rm seestar"
        )
    return getpass.getpass(f"{label}: ") if secret else input(f"{label}: ")


def device_label(d: dict) -> str:
    st = cloud.DEVICE_STATUS.get(d.get("deviceStatus"), "?")
    return f"{d.get('deviceModel', '?')} {d.get('deviceSn', '?')} [{st}]"


def pick_device(devices: list[dict]) -> str:
    sn = os.environ.get("SEESTAR_SN")
    if sn:
        return sn
    if not devices:
        sys.exit("error: no telescopes on this account.")
    if len(devices) == 1:
        print(f"[*] using the only device: {device_label(devices[0])}", file=sys.stderr)
        return devices[0]["deviceSn"]
    if not sys.stdin.isatty():
        listing = "\n".join("        " + device_label(d) for d in devices)
        sys.exit(f"error: account has several devices; set SEESTAR_SN to one of:\n{listing}")
    print("Multiple telescopes on this account:", file=sys.stderr)
    for i, d in enumerate(devices, 1):
        print(f"  {i}) {device_label(d)}", file=sys.stderr)
    while True:
        try:
            idx = int(input(f"Select [1-{len(devices)}]: ")) - 1
        except ValueError:
            continue  # not a number, ask again
        except (EOFError, KeyboardInterrupt):
            sys.exit("\nno selection made")  # Ctrl-D / Ctrl-C: give up
        if 0 <= idx < len(devices):
            return devices[idx]["deviceSn"]


def main() -> int:
    # Log in and fetch the account's telescopes.
    user = prompt("SEESTAR_USER", "ZWO account email")
    password = prompt("SEESTAR_PASSWORD", "Password", secret=True)
    try:
        token = cloud.login(user, password)
        devices = cloud.list_devices(token)
    except cloud.ApiError as exc:
        sys.exit(f"error: {exc}")

    # Choose the telescope and allocate a P2P session for it.
    sn = pick_device(devices)
    dev = next((d for d in devices if d.get("deviceSn") == sn), None)
    if dev is None:
        sys.exit(f"error: device {sn} is not on this account")

    print(f"[*] requesting P2P session for {sn}...", file=sys.stderr)
    status, body = cloud.online_link(token, sn, dev.get("deviceModel", ""), cloud.source_id())

    # Map the online-link response into the env the tunnel binary expects.
    data = body.get("data") or {}
    fields = {
        "TUTK_UID": "deviceUid",
        "TUTK_SDK_LICENSE": "sdkLicenseKey",
        "TUTK_USERNAME": "username",
        "TUTK_PASSWORD": "password",
    }
    if not all(data.get(k) for k in fields.values()) or not data.get("conId"):
        sys.exit(f"error: online-link failed (HTTP {status}): {body}")
    con_id = data["conId"]

    # Run the tunnel under qemu-arm, credentials passed only via the environment.
    env = {**os.environ, **{e: data[k] for e, k in fields.items()},
           "LD_LIBRARY_PATH": "/opt/lib"}
    proc = subprocess.Popen(
        [QEMU, "-L", "/bionic", "-E", "LD_PRELOAD=/work/libdnshook.so", "/work/tunnel"],
        env=env,
    )

    # Forward Ctrl-C / docker stop to the tunnel so it tears down cleanly.
    signal.signal(signal.SIGINT, lambda *_: proc.send_signal(signal.SIGINT))
    signal.signal(signal.SIGTERM, lambda *_: proc.send_signal(signal.SIGINT))
    try:
        proc.wait()
    finally:
        # Release the backend session so the device leaves OCCUPIED.
        try:
            cloud.stop_p2p(token, con_id)
        except cloud.ApiError:
            pass
    return proc.returncode or 0


if __name__ == "__main__":
    sys.exit(main())
