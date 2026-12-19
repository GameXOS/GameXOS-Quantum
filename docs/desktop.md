# Quantum Modern 3D

Set the current user's KWin effects preset from a Plasma session with
`quantum-desktop-profile high`, `ultra`, or `extreme`. Use
`quantum-desktop-profile status` to read the stored effect settings.
High enables blur and contrast. Ultra adds translucency. Extreme also enables
wobbly windows. These are visual effects presets, not GPU performance tiers.
KWin stores settings in the user's `kwinrc`. If the running window manager
does not reload immediately, sign out and back in.

Run these commands inside the Plasma session.

- `quantum-display status` shows KScreen's native report, including adaptive sync / VRR when reported. Missing VRR information leaves support unknown.
- `quantum-display modes` groups advertised refresh rates by connected output and resolution. An asterisk marks the active mode. Available rates alone do not establish VRR support.
- `quantum-display settings` opens Plasma Display Configuration for manual changes. Plasma handles confirmation and rollback.

KDE Plasma is the sole desktop. Older hardware retains the same visual identity with reduced effects where necessary. No separate legacy session. Target 64-bit Pentium and newer; physical compatibility remains unverified.
