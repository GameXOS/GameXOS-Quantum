#!/usr/bin/env bash
set -Eeuo pipefail
trap 'echo "Failed at line $LINENO: $BASH_COMMAND" >&2' ERR
src=$(realpath "${1:?Input ISO}")
out=$(realpath -m "${2:?Output ISO}")
expected=${3:?Expected upstream SHA256}
[[ $expected =~ ^[a-fA-F0-9]{64}$ && "$src" != "$out" && ! -e "$out" ]]
printf '%s  %s\n' "$expected" "$src" | sha256sum -c -
work=$(mktemp -d)
trap 'sudo rm -rf -- "$work"' EXIT
xorriso -indev "$src" -find / -type f -exec echo -- > "$work/layout.txt"
cat "$work/layout.txt"
mapfile -t candidates < <(tr -d "'" < "$work/layout.txt" | grep -E '/system\.(sfs|img|efs)$' || true)
[[ ${#candidates[@]} == 1 ]] || { echo "No unique supported system image; inspect layout above"; exit 1; }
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
fs_type=$(blkid -p -s TYPE -o value "$img")
echo "Detected system filesystem: $fs_type"
[[ "$fs_type" == ext4 || "$fs_type" == erofs ]] || { echo "Unsupported filesystem: $fs_type"; exit 1; }
# Refuse AVB footer or vbmeta-bearing images; never disable verified boot.
python3 - "$img" <<'PY'
import sys
with open(sys.argv[1], 'rb') as f:
    f.seek(-64,2)
    if f.read(4)==b'AVBf':
        raise SystemExit('AVB protected image: unsupported')
PY
if grep -qi vbmeta "$work/layout.txt"; then
  echo 'vbmeta present: unsupported'; exit 1
fi
printf 'QuantumXOS Android Edition\nDevelopment preview\n' > "$work/quantum-release"
if [[ "$fs_type" == erofs ]]; then
  command -v mkfs.erofs
  command -v fsck.erofs
  echo "Checking original EROFS"
  sudo fsck.erofs "$img"
  echo "Extracting EROFS tree"
  sudo fsck.erofs --extract="$work/erofs-root" "$img"
  sudo ls -la "$work/erofs-root"
  sudo find "$work/erofs-root" -maxdepth 2 -type d -name etc -print
  dir="$work/erofs-root/etc"
  if sudo test -d "$work/erofs-root/system/etc" && ! sudo test -L "$work/erofs-root/system"; then dir="$work/erofs-root/system/etc"; fi
  echo "Selected metadata directory: $dir"
  sudo test -d "$dir"
  if sudo test -L "$dir" || sudo test -e "$dir/quantum-release"; then echo "Unsafe or existing metadata destination"; exit 1; fi
  sudo install -o 0 -g 0 -m 0644 "$work/quantum-release" "$dir/quantum-release"
  echo "Rebuilding EROFS"
  sudo mkfs.erofs -zlz4hc "$work/new.erofs" "$work/erofs-root"
  sudo fsck.erofs "$work/new.erofs"
  sudo fsck.erofs --extract="$work/verify-root" "$work/new.erofs"
  sudo cmp "$work/quantum-release" "$work/verify-root/${dir#"$work/erofs-root/"}/quantum-release"
  sudo mv "$work/new.erofs" "$img"
else
  e2fsck -fn "$img"
  dir=/etc
  if debugfs -R 'stat /system/etc' "$img" 2>/dev/null | grep -q 'Type: directory'; then dir=/system/etc; fi
  debugfs -R "stat $dir" "$img" 2>/dev/null | grep -q 'Type: directory'
  debugfs -w -R "write $work/quantum-release $dir/quantum-release" "$img"
  debugfs -R "cat $dir/quantum-release" "$img" 2>/dev/null | cmp - "$work/quantum-release"
  e2fsck -fn "$img"
fi
replacement="$img"
if [[ "$system_path" == *.sfs ]]; then
  mksquashfs "$work/root" "$work/new.sfs" -noappend -comp xz -processors 2
  replacement="$work/new.sfs"
fi
xorriso -indev "$src" -outdev "$out" -map "$replacement" "$system_path" -boot_image any replay
xorriso -indev "$out" -report_el_torito plain | tee "$out.boot.txt"
grep -q 'El Torito boot img' "$out.boot.txt"
sha256sum "$out" > "$out.sha256"
