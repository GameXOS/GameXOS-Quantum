#!/usr/bin/env bash
set -euo pipefail
src=$(realpath "${1:?Input ISO}")
out=$(realpath -m "${2:?Output ISO}")
expected=${3:?Expected upstream SHA256}
[[ $expected =~ ^[a-fA-F0-9]{64}$ && "$src" != "$out" && ! -e "$out" ]]
printf '%s  %s\n' "$expected" "$src" | sha256sum -c -
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
xorriso -indev "$src" -find / -type f -exec echo -- > "$work/layout.txt"
cat "$work/layout.txt"
mapfile -t candidates < <(sed "s/^'//;s/'$//" "$work/layout.txt" | grep -E '/system\.(sfs|img)
[[ -f "$img" ]] || { echo 'Unsupported system.sfs layout'; exit 1; }
[[ $(blkid -p -s TYPE -o value "$img") == ext4 ]] || { echo 'Only ext4 system images supported'; exit 1; }
# Refuse AVB footer or vbmeta-bearing images; never disable verified boot.
python3 - "$img" <<'PY'
import sys
with open(sys.argv[1], 'rb') as f:
    f.seek(-64,2)
    if f.read(4)==b'AVBf':
        raise SystemExit('AVB protected image: unsupported')
PY
if xorriso -indev "$src" -find / -name '*vbmeta*' -exec echo -- 2>/dev/null | grep -qi vbmeta; then
  echo 'vbmeta present: unsupported'; exit 1
fi
e2fsck -fn "$img"
# Add a project metadata file without changing existing system properties.
dir=/etc
if debugfs -R 'stat /system/etc' "$img" 2>/dev/null | grep -q 'Type: directory'; then dir=/system/etc; fi
debugfs -R "stat $dir" "$img" 2>/dev/null | grep -q 'Type: directory'
printf 'QuantumXOS Android Edition\nDevelopment preview\n' > "$work/quantum-release"
debugfs -w -R "write $work/quantum-release $dir/quantum-release" "$img"
debugfs -R "cat $dir/quantum-release" "$img" 2>/dev/null | cmp - "$work/quantum-release"
e2fsck -fn "$img"
replacement="$img"
if [[ "$system_path" == *.sfs ]]; then
  mksquashfs "$work/root" "$work/new.sfs" -noappend -comp xz -processors 2
  replacement="$work/new.sfs"
fi
xorriso -indev "$src" -outdev "$out" -map "$replacement" "$system_path" -boot_image any replay
xorriso -indev "$out" -report_el_torito plain | tee "$out.boot.txt"
grep -q 'El Torito boot img' "$out.boot.txt"
sha256sum "$out" > "$out.sha256"
 || true)
[[ ${#candidates[@]} == 1 ]] || { echo 'No unique supported system image; inspect layout above'; exit 1; }
system_path=${candidates[0]}
mkdir "$work/root"
if [[ "$system_path" == *.sfs ]]; then
  xorriso -osirrox on -indev "$src" -extract "$system_path" "$work/system.sfs"
  unsquashfs -d "$work/root" "$work/system.sfs"
else
  xorriso -osirrox on -indev "$src" -extract "$system_path" "$work/root/system.img"
fi
img="$work/root/system.img"
[[ -f "$img" ]] || { echo 'Unsupported system.sfs layout'; exit 1; }
[[ $(blkid -p -s TYPE -o value "$img") == ext4 ]] || { echo 'Only ext4 system images supported'; exit 1; }
# Refuse AVB footer or vbmeta-bearing images; never disable verified boot.
python3 - "$img" <<'PY'
import sys
with open(sys.argv[1], 'rb') as f:
    f.seek(-64,2)
    if f.read(4)==b'AVBf':
        raise SystemExit('AVB protected image: unsupported')
PY
if xorriso -indev "$src" -find / -name '*vbmeta*' -exec echo -- 2>/dev/null | grep -qi vbmeta; then
  echo 'vbmeta present: unsupported'; exit 1
fi
e2fsck -fn "$img"
# Add a project metadata file without changing existing system properties.
dir=/etc
if debugfs -R 'stat /system/etc' "$img" 2>/dev/null | grep -q 'Type: directory'; then dir=/system/etc; fi
debugfs -R "stat $dir" "$img" 2>/dev/null | grep -q 'Type: directory'
printf 'QuantumXOS Android Edition\nDevelopment preview\n' > "$work/quantum-release"
debugfs -w -R "write $work/quantum-release $dir/quantum-release" "$img"
debugfs -R "cat $dir/quantum-release" "$img" 2>/dev/null | cmp - "$work/quantum-release"
e2fsck -fn "$img"
mksquashfs "$work/root" "$work/new.sfs" -noappend -comp xz -processors 2
xorriso -indev "$src" -outdev "$out" -map "$work/new.sfs" /system.sfs -boot_image any replay
xorriso -indev "$out" -report_el_torito plain | tee "$out.boot.txt"
grep -q 'El Torito boot img' "$out.boot.txt"
sha256sum "$out" > "$out.sha256"
