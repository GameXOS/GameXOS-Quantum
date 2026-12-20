#!/usr/bin/python3
import subprocess
import sys

def main():
    while True:
        print("\nQuantumXOS Recovery Mode\n1. Diagnostics\n2. Repair pending packages\n3. Exit to console")
        try:
            choice = input("Select: ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if choice == "1":
            subprocess.run([sys.executable, "/usr/local/lib/quantum-recovery.py"], check=False)
        elif choice == "2":
            subprocess.run([sys.executable, "/usr/local/lib/quantum-repair.py"], check=False)
            if input("Type REPAIR to approve changes to installed packages: ") == "REPAIR":
                subprocess.run(["sudo", sys.executable, "/usr/local/lib/quantum-repair.py", "--apply"], check=False)
        elif choice == "3":
            return

if __name__ == "__main__":
    main()
