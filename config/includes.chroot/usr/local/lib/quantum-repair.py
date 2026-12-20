#!/usr/bin/python3
"""Explicitly approved package recovery on the running installed Quantum system."""
import argparse
import os
from pathlib import Path
import subprocess

def eligible(cmdline, version, live):
    return not live and "boot=live" not in cmdline.split() and bool(version.strip())

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apply", action="store_true", help="Configure pending packages and check dependencies")
    args = p.parse_args()
    if not args.apply:
        print("Plan: dpkg --audit; dpkg --configure -a; apt-get check. No disk or bootloader repair.")
        return 0
    if os.geteuid() != 0:
        print("Administrator privileges required.")
        return 1
    if not eligible(Path("/proc/cmdline").read_text(), Path("/etc/gamexos-version").read_text(), Path("/run/live/medium").exists()):
        print("Refusing repair outside the installed Quantum system.")
        return 1
    for command in (("dpkg", "--audit"), ("dpkg", "--configure", "-a"), ("apt-get", "check")):
        print("Running:", *command, flush=True)
        result = subprocess.run(command, check=False)
        if result.returncode:
            print("Repair incomplete; inspect the error above.")
            return result.returncode
    print("Package configuration and dependency check completed. Boot repair not verified.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
