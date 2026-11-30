#!/bin/bash
# Build only; never mounts or writes a physical device.
set -euo pipefail
umask 077
[ "$(hostname)" = adelpc ] && [ "$EUID" = 0 ] || exit 99
B=$(cd "$(dirname "$0")/.." && pwd)
E=$B/encryption
INPUT=$B/kexec-test/hardware-verified/initrd.img
SOURCE=/mnt/k/k/linux_dateien/odroid_hc4-repaired-20261129-verified/rootfs
CONFIG=${1:?config file required}
HOSTKEY=${2:?dedicated Dropbear host key required}
OUTPUT=${3:?output directory required}
[ ! -e "$OUTPUT" ] || exit 98
[ "$(sha256sum "$INPUT" | cut -d' ' -f1)" = 26c7823bf7bfa22703813bfa7de2890d34112f923f6d6992ea65f8908f5ea982 ] || exit 97
[ -s "$CONFIG" ] && [ -s "$HOSTKEY" ]
mkdir -m 700 "$OUTPUT"
W=$(mktemp -d "$E/lan-build.XXXXXX")
trap 'rm -rf "$W"' EXIT
R=$W/root
mkdir "$R"
zstd -dc "$INPUT" | (cd "$R"; cpio --no-absolute-filenames -idm --quiet)
# Remove all disposable fixture inputs while retaining the verified kexec binary.
find "$R/hc4" -mindepth 1 -maxdepth 1 ! -name kexec -exec rm -rf -- {} +
find "$R/scripts" -type f -name 'hc4-*' -delete
awk '!/hc4-/' "$R/scripts/local-premount/ORDER" > "$W/ORDER"
install -m 755 "$E/hc4-bootstrap-premount" "$R/scripts/local-premount/hc4-bootstrap-premount"
cp "$W/ORDER" "$R/scripts/local-premount/ORDER"
printf '%s\n' '/scripts/local-premount/hc4-bootstrap-premount "$@"' >> "$R/scripts/local-premount/ORDER"
install -m 600 "$CONFIG" "$R/hc4/config"
install -m 600 "$HOSTKEY" "$R/hc4/ssh-host-key"
install -m 755 "$E/unlock-functions" "$R/hc4/unlock-functions"
install -m 755 "$E/lan-functions" "$R/hc4/lan-functions"
install -m 755 "$E/hc4-ssh-unlock" "$R/hc4/ssh-unlock"
install -m 755 "$E/hc4-prepare-dtb" "$R/hc4/prepare-dtb"
for tool in fdtget fdtput; do install -m 755 "$SOURCE/usr/bin/$tool" "$R/usr/bin/$tool"; done
cp -a "$SOURCE/usr/lib/aarch64-linux-gnu/"libfdt* "$R/usr/lib/aarch64-linux-gnu/"
install -m 755 "$E/packages/lan-root/usr/sbin/dropbear" "$R/usr/sbin/dropbear"
cp -a "$E/packages/lan-root/usr/lib/aarch64-linux-gnu/"*.so* "$R/usr/lib/aarch64-linux-gnu/"
cp -a "$SOURCE/usr/lib/aarch64-linux-gnu/"libcrypt.so* "$R/usr/lib/aarch64-linux-gnu/"
install -m 755 "$SOURCE/usr/bin/dash" "$R/usr/bin/dash"
ln -sfn dash "$R/usr/bin/sh"
mkdir -p "$R/root/.ssh" "$R/tmp" "$R/proc" "$R/dev" "$R/sys" "$R/run"
chmod 700 "$R/root" "$R/root/.ssh"
printf 'root:*:0:0::/root:/bin/sh\n' > "$R/etc/passwd"
printf 'root:x:0:\n' > "$R/etc/group"
printf 'passwd: files\ngroup: files\n' > "$R/etc/nsswitch.conf"
printf 'no-agent-forwarding,no-port-forwarding,no-X11-forwarding,command="/hc4/ssh-unlock" ' > "$R/root/.ssh/authorized_keys"
awk '{print $1" "$2}' /home/adeliktas/.ssh/pi_adelpc_ed25519.pub >> "$R/root/.ssh/authorized_keys"
chmod 600 "$R/root/.ssh/authorized_keys"
# Both compressed payload and wrapper stay OUTSIDE the archive source.
(cd "$R"; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet) | zstd -T0 -10 -o "$OUTPUT/initrd.img"
mkimage -A arm64 -O linux -T ramdisk -C none -n 'HC4 LAN encrypted boot unlock' -d "$OUTPUT/initrd.img" "$OUTPUT/uInitrd" > "$OUTPUT/uimage.txt"
(cd "$R"; find . -printf '%P\n' | LC_ALL=C sort) > "$OUTPUT/files.txt"
sha256sum "$INPUT" "$E/hc4-bootstrap-premount" "$E/unlock-functions" "$E/lan-functions" "$E/hc4-ssh-unlock" "$R/usr/bin/dash" "$R/usr/sbin/dropbear" "$OUTPUT/initrd.img" "$OUTPUT/uInitrd" > "$OUTPUT/manifest.sha256"
# Runtime-linker check in isolation, not cross-architecture host ldd.
bwrap --unshare-all --die-with-parent --ro-bind "$R" / --tmpfs /tmp --ro-bind /usr/bin/qemu-aarch64 /tmp/qemu --dev /dev --proc /proc /tmp/qemu /usr/bin/dash -c 'set -e; /usr/sbin/cryptsetup --version >/dev/null; /usr/bin/fdtget -V >/dev/null; /usr/bin/fdtput -V >/dev/null; /bin/sh -n /hc4/ssh-unlock; /bin/sh -n /hc4/lan-functions; /bin/sh -n /scripts/local-premount/hc4-bootstrap-premount; [ "$(grep -c "^/scripts/local-premount/hc4-bootstrap-premount " /scripts/local-premount/ORDER)" = 1 ]'
[ "$(grep -c '^/scripts/local-premount/hc4-bootstrap-premount ' "$R/scripts/local-premount/ORDER")" = 1 ]
! grep -E '(payload\.zst|testbin|testlib|testkeys|hc4-encrypted-fixture|hc4-kexec|reboot\.key|root\.key|boot\.key|reboot-passphrase)' "$OUTPUT/files.txt"
printf 'LAN_BOOTSTRAP_BUILT\n'
