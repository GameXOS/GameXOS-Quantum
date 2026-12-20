#!/usr/bin/python3
"""Read-only recovery diagnostics, usable from a live or installed system."""
import subprocess
import argparse

COMMANDS = (
    ("Disks and filesystems", ("lsblk", "-o", "NAME,SIZE,TYPE,FSTYPE,RO,MOUNTPOINTS")),
    ("Mounted filesystems", ("findmnt", "-o", "TARGET,SOURCE,FSTYPE,OPTIONS")),
    ("Failed services", ("systemctl", "--failed", "--no-pager")),
    ("Boot errors", ("journalctl", "-b", "-p", "err", "--no-pager", "-n", "100")),
)

def collect(commands=COMMANDS):
    sections = []
    for title, command in commands:
        try:
            result = subprocess.run(command, capture_output=True, text=True,
                                    errors="replace", timeout=15, check=False)
            body = result.stdout + result.stderr
            sections.append(f"=== {title} (exit {result.returncode}) ===\n{body}")
        except (OSError, subprocess.TimeoutExpired) as exc:
            sections.append(f"=== {title} (unavailable) ===\n{exc}")
    return "\n".join(sections)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    print("QuantumXOS Recovery — diagnostics only; no disks or boot settings changed.")
    print(collect())
    print("Use the live USB to back up important files before attempting repairs.")

if __name__ == "__main__":
    main()
