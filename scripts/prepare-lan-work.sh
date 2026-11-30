#!/bin/bash
set -euo pipefail
umask 077
[ "$(hostname)" = adelpc ] && [ "$EUID" = 0 ] || exit 99
B=/home/adeliktas/hc4-build
W=$B/encryption/lan-work
[ ! -e "$W" ] || exit 98
mkdir -m 700 "$W" "$W/root"
zstd -dc "$B/kexec-test/hardware-verified/initrd.img" | (cd "$W/root"; cpio --no-absolute-filenames -idm --quiet)
cp -a "$B/encryption/packages/lan-root/usr/sbin/dropbear" "$W/root/usr/sbin/"
cp -a "$B/encryption/packages/lan-root/usr/bin/dropbearkey" "$W/root/usr/bin/"
cp -a "$B/encryption/packages/lan-root/usr/lib/aarch64-linux-gnu/"*.so* "$W/root/usr/lib/aarch64-linux-gnu/"
# Keep execution isolated; use QEMU explicitly for ARM executables.
cat > "$W/probe.sh" <<'PROBE'
#!/bin/sh
set -e
/usr/bin/dropbearkey -t ed25519 -f /hc4/ssh-host-key
/usr/sbin/dropbear -h 2>&1 || true
/bin/busybox --list | grep -E 'stty|ip|sleep|killall|timeout'
PROBE
chmod 755 "$W/probe.sh"
bwrap --unshare-all --die-with-parent --bind "$W/root" / --ro-bind /usr/bin/qemu-aarch64 /qemu --ro-bind "$W/probe.sh" /probe --dev /dev --proc /proc --tmpfs /tmp /qemu /bin/sh /probe
printf '\n=== kernel Ethernet config ===\n'
R=/mnt/k/k/linux_dateien/odroid_hc4-repaired-20261129-verified/rootfs
grep -E '^CONFIG_(STMMAC|DWMAC|MDIO|REALTEK|PHYLIB|MESON).*=' "$R/boot/config-6.18.44-current-meson64"
printf '\n=== module dependencies ===\n'
grep -E '(dwmac-meson|mdio-mux-meson|realtek.ko):' "$W/root/lib/modules/6.18.44-current-meson64/modules.dep" || true
