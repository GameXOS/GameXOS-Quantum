# QuantumXOS Recovery

Boot the Quantum live USB and select the live system, not the installer. Open QuantumXOS Recovery from the application menu or run `python3 /usr/local/lib/quantum-recovery.py` in a terminal. The report lists disks, mounts, failed services and current boot errors; it never mounts, formats or repairs disks. Some journal entries may require administrator access. Back up files before repairs. The report can contain private paths; review before sharing.

If Plasma cannot start, the existing live boot entry can be edited for that boot to append `systemd.unit=multi-user.target` to the kernel command line. This starts a text-mode session; it does not modify the installed OS. A dedicated firmware boot-menu recovery entry and automatic repair are not implemented by this module.
