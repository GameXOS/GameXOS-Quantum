#!/usr/bin/python3
"""QuantumXOS installation welcome screen; delegate disk writes to Calamares."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tkinter as tk
from tkinter import ttk, messagebox

def live_session():
    return "boot=live" in Path("/proc/cmdline").read_text().split() and Path("/run/live/medium").exists()

def disks():
    result = subprocess.run(["lsblk", "-J", "-d", "-o", "NAME,SIZE,MODEL,TRAN,TYPE,RO"],
                            capture_output=True, text=True, check=True, timeout=10)
    payload = json.loads(result.stdout)
    if not isinstance(payload, dict) or not isinstance(payload.get("blockdevices"), list):
        raise ValueError("Invalid lsblk device list")
    return [d for d in payload["blockdevices"]
            if isinstance(d, dict) and d.get("type") == "disk"
            and isinstance(d.get("name"), str) and d["name"]]

def main():
    root = tk.Tk()
    root.title("QuantumXOS Setup")
    root.geometry("760x500")
    frame = ttk.Frame(root, padding=24)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Welcome to QuantumXOS", font=("Sans", 24)).pack(anchor="w")
    ttk.Label(frame, text="Review your drives before opening the installation wizard.").pack(anchor="w", pady=12)
    tree = ttk.Treeview(frame, columns=("size", "model", "transport"), show="tree headings", height=8)
    tree.heading("#0", text="Drive")
    for key in ("size", "model", "transport"):
        tree.heading(key, text=key.title())
        tree.column(key, width=150)
    tree.column("#0", width=100)
    tree.pack(fill="both", expand=True)
    status = tk.StringVar(value="No disk is selected for installation by this screen.")
    try:
        for d in disks():
            tree.insert("", "end", text=d["name"], values=(d.get("size") or "Unknown", d.get("model") or "Unknown", d.get("tran") or "Unknown"))
        allowed = live_session() and os.geteuid() != 0 and bool(shutil.which("calamares")) and bool(shutil.which("pkexec"))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        allowed = False
        status.set(f"Preflight failed: {exc}")
    ttk.Label(frame, textvariable=status, wraplength=680).pack(anchor="w", pady=10)
    def launch():
        if not messagebox.askyesno("Continue to installer", "Back up important files first. Select the target disk and review all changes inside Calamares. Continue?"):
            return
        try:
            subprocess.Popen(["pkexec", "/usr/bin/calamares"])
        except OSError as exc:
            messagebox.showerror("Installer unavailable", str(exc))
    ttk.Button(frame, text="Open installation wizard", command=launch, state="normal" if allowed else "disabled").pack(side="right")
    ttk.Button(frame, text="Cancel", command=root.destroy).pack(side="right", padx=8)
    if not allowed:
        status.set(status.get() + " Installer requires an unprivileged live desktop session and Calamares.")
    root.mainloop()

if __name__ == "__main__":
    main()
