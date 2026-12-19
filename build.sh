#!/bin/bash
set -euo pipefail
lb config --distribution trixie --architectures amd64 --binary-images iso-hybrid --archive-areas 'main contrib non-free non-free-firmware' --bootappend-live 'boot=live components quiet splash' --debian-installer live
lb build
test -s live-image-amd64.hybrid.iso
xorriso -indev live-image-amd64.hybrid.iso -report_el_torito plain | tee boot-report.txt
mv live-image-amd64.hybrid.iso GameXOS-Quantum.iso
sha256sum GameXOS-Quantum.iso > GameXOS-Quantum.iso.sha256
