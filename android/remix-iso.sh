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
  inner="$work/erofs-root/system.img"
  sudo test -f "$inner"
  if sudo test -L "$inner"; then echo "Unexpected inner image symlink"; exit 1; fi
  echo "Inner image metadata:"
  sudo cat "$work/erofs-root/system_image_info.txt"
  inner_type=$(sudo blkid -p -s TYPE -o value "$inner")
  echo "Inner filesystem: $inner_type"
  [[ "$inner_type" == ext4 ]] || { echo "Unsupported inner filesystem"; exit 1; }
  sudo python3 - "$inner" <<'PY'
import sys
with open(sys.argv[1], 'rb') as f:
    f.seek(-64, 2)
    if f.read(4) == b'AVBf':
        raise SystemExit('Inner AVB protected image: unsupported')
PY
  sudo python3 - "$work/erofs-root/system_image_info.txt" <<'PY'
import sys
from pathlib import Path
info = dict(line.split('=', 1) for line in Path(sys.argv[1]).read_text().splitlines() if '=' in line)
if info.get('avb_system_hashtree_enable') != 'false':
    raise SystemExit('Unknown or enabled hashtree configuration')
if info.get('avb_system_add_hashtree_footer_args', ''):
    raise SystemExit('Hashtree footer arguments require review')
for key, value in info.items():
    if key in ('avb_avbtool', 'avb_system_hashtree_enable', 'avb_system_add_hashtree_footer_args'):
        continue
    if any(word in key.lower() for word in ('avb', 'verity', 'hash', 'digest', 'signature')) and value:
        raise SystemExit('Unreviewed integrity metadata: ' + key)
PY
  sudo e2fsck -fn "$inner"
  dir=/etc
  if sudo debugfs -R 'stat /system/etc' "$inner" 2>/dev/null | grep -q 'Type: directory'; then dir=/system/etc; fi
  sudo debugfs -R "stat $dir" "$inner" 2>/dev/null | grep -q 'Type: directory'
  sudo debugfs -w -R "write $work/quantum-release $dir/quantum-release" "$inner"
  sudo debugfs -w -R "ea_set $dir/quantum-release security.selinux u:object_r:system_file:s0" "$inner"
  sudo debugfs -R "ea_list $dir/quantum-release" "$inner" 2>/dev/null | grep -q "security.selinux"
  sudo debugfs -R "cat $dir/quantum-release" "$inner" 2>/dev/null | cmp - "$work/quantum-release"
  sudo e2fsck -fn "$inner"
  echo "Rebuilding outer EROFS"
  sudo mkfs.erofs -zlz4hc "$work/new.erofs" "$work/erofs-root"
  sudo fsck.erofs "$work/new.erofs"
  sudo fsck.erofs --extract="$work/verify-root" "$work/new.erofs"
  sudo cmp "$inner" "$work/verify-root/system.img"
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
# Build a fresh hybrid layout instead of replaying overlapping GPT entries.
xorriso -indev "$src" -report_el_torito plain
xorriso -indev "$src" -report_system_area plain
tree="$work/iso-tree"
xorriso -osirrox on -indev "$src" -extract / "$tree"
test -f "$tree/boot/grub/i386-pc/eltorito.img"
test -f "$tree/efi.img"
dd if="$src" of="$work/grub-mbr.bin" bs=512 count=1 status=none
cp "$replacement" "$tree$system_path"
xorriso -as mkisofs -R -J -V BLISS_26338 \
  -o "$out" --grub2-mbr "$work/grub-mbr.bin" \
  -partition_offset 16 -append_partition 2 0xef "$tree/efi.img" \
  -appended_part_as_gpt -iso_mbr_part_type 0x00 \
  -c boot/grub/quantum-boot.cat -b boot/grub/i386-pc/eltorito.img \
  -no-emul-boot -boot-load-size 4 -boot-info-table --grub2-boot-info \
  -eltorito-alt-boot -e '--interval:appended_partition_2:all::' -no-emul-boot "$tree"
xorriso -indev "$out" -report_el_torito plain | tee "$out.boot.txt"
grep -E 'El Torito boot img.*BIOS' "$out.boot.txt"
grep -E 'El Torito boot img.*UEFI' "$out.boot.txt"
xorriso -indev "$out" -report_system_area plain
xorriso -osirrox on -indev "$out" -extract "$system_path" "$work/output-system"
cmp "$replacement" "$work/output-system"
sha256sum "$out" > "$out.sha256"
