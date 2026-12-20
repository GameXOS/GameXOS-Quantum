#!/bin/bash
set -euo pipefail
# Never validate or publish leftovers from a previous build.
rm -f -- live-image-amd64.hybrid.iso GameXOS-Quantum.iso GameXOS-Quantum.iso.sha256 boot-report.txt
lb config --distribution trixie --architectures amd64 --binary-images iso-hybrid --archive-areas 'main contrib non-free non-free-firmware' --bootappend-live 'boot=live components quiet splash' --bootappend-live-failsafe 'boot=live components systemd.unit=multi-user.target quantum.recovery=1' --debian-installer live
lb build
test -s live-image-amd64.hybrid.iso
xorriso -indev live-image-amd64.hybrid.iso -report_el_torito plain | tee boot-report.txt
# Require bootable El Torito entries for both supported firmware types.
for platform in BIOS UEFI; do
    if ! grep -Eq "^El Torito boot img[[:space:]]*:[[:space:]]*[0-9]+[[:space:]]+${platform}[[:space:]]+y[[:space:]]" boot-report.txt; then
        echo "Missing bootable El Torito entry: $platform" >&2
        exit 1
    fi
done
mv live-image-amd64.hybrid.iso GameXOS-Quantum.iso
sha256sum GameXOS-Quantum.iso > GameXOS-Quantum.iso.sha256
