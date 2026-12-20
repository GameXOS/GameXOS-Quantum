#!/usr/bin/python3
"""Quantum Control Center: user-session front end for existing tools."""
import tkinter as tk
from tkinter import ttk
import subprocess
import threading
import queue

ACTIONS = {
    "Hardware": ("quantum-hardware",),
    "CPU status": ("quantum-cpu", "status"),
    "CPU monitor": ("quantum-cpu", "monitor"),
    "Balanced": ("quantum-cpu", "balanced"),
    "Power saver": ("quantum-cpu", "power-saver"),
    "Performance": ("quantum-cpu", "performance"),
    "GPU monitor": ("quantum-gpu", "monitor"),
    "Graphics status": ("quantum-desktop-profile", "status"),
    "High": ("quantum-desktop-profile", "high"),
    "Ultra": ("quantum-desktop-profile", "ultra"),
    "Extreme": ("quantum-desktop-profile", "extreme"),
    "Display modes": ("quantum-display", "modes"),
    "VRR": ("quantum-display", "vrr"),
    "Refresh recommendation": ("quantum-display", "recommend"),
    "Update check": ("quantum-update", "check"),
}

def execute(action):
    try:
        result = subprocess.run(ACTIONS[action], capture_output=True, text=True,
                                timeout=30, check=False)
        return f"Exit status: {result.returncode}\n{result.stdout}\n{result.stderr}"
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"Command failed: {exc}"

def main():
    root = tk.Tk()
    root.title("QuantumXOS Control Center")
    root.geometry("900x600")
    frame = ttk.Frame(root, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="QuantumXOS Control Center", font=("Sans", 20)).pack(anchor="w")
    controls = ttk.Frame(frame)
    controls.pack(fill="x", pady=12)
    output = tk.Text(frame, wrap="word", state="disabled")
    output.pack(fill="both", expand=True)
    results = queue.Queue()
    buttons = []
    def show(value):
        output.configure(state="normal")
        output.delete("1.0", "end")
        output.insert("end", value)
        output.configure(state="disabled")
    def start(action):
        for button in buttons:
            button.configure(state="disabled")
        show("Running " + action + "...")
        threading.Thread(target=lambda: results.put(execute(action)), daemon=True).start()
    def poll():
        try:
            show(results.get_nowait())
            for button in buttons:
                button.configure(state="normal")
        except queue.Empty:
            pass
        root.after(100, poll)
    for i, action in enumerate(ACTIONS):
        button = ttk.Button(controls, text=action, command=lambda a=action: start(a))
        button.grid(row=i//3, column=i%3, sticky="ew", padx=3, pady=3)
        buttons.append(button)
    for i in range(3):
        controls.columnconfigure(i, weight=1)
    root.after(100, poll)
    root.mainloop()

if __name__ == "__main__":
    main()
