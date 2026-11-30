# HC4 candidate-9 hardware verification checklist

Run top-to-bottom after each physical boot. Record outputs; "it booted" alone is not evidence.

## A. Cold boot (interactive) — one power cycle
1. Power on from cold. Expect HDMI/tty1: passphrase prompt OR
   `HC4: SSH unlock available at 192.168.101.20 port 2222`.
2. From adelpc:
   `ssh -t -i ~/.ssh/pi_adelpc_ed25519 -p 2222 -o UserKnownHostsFile=~/.ssh/hc4-bootstrap-known-hosts -o StrictHostKeyChecking=yes root@192.168.101.20`
   - key auth only; forced command; trailing `unlock` optional
   - wrong passphrase → "Unlock failed; reconnect to retry" (reconnect must work)
3. Correct passphrase → "Encrypted boot unlocked; continuing boot." → tty1 shows
   `HC4: credential staged; rebooting without kexec` → board reboots itself.
4. Second boot: NO unlock prompt (staged key consumed) → Armbian starts.

## B. Normal OS attached
- Ping/SSH the HC4 (usual address via adelcloud). Hostname `odroidhc4`(?),
  `cat /proc/sys/kernel/random/boot_id` twice (before/after any reboot) — must change.
- `dmesg | grep -iE 'mdio|attach|end0'` → NO "MDIO device at address 0 is missing",
  NO "cannot attach to PHY"; `/sys/class/net/end0/phydev` exists.
- `/mnt` bootstrap log `eth-recover.log`: no new failure entries.

## C. Reboot path (must be single-boot, unattended)
- `ssh hc4 'sudo systemctl reboot'` (or `reboot`); SSH must drop; within ~2 min
  SSH returns with CHANGED boot ID. No SSH-unlock prompt involved.
- After boot: `/bootstrap/reboot.key` must be ABSENT on p1 (staged→consumed;
  consumer wipes it; clean-staging service clears stale copies).

## D. Poweroff path (must NOT arm staging)
- Clean `poweroff`; wait for full shutdown; power on → board must prompt/unlock
  like a cold boot (section A). Verify NO reboot.key appeared before unlock.

## E. Failure fallbacks
- Wrong-keyed staged file (advanced, optional): write a bogus `reboot.key` to p1
  on adelpc → boot must consume/delete it, then fall back to SSH unlock.
- Unplug Ethernet during second boot → third boot still unlocks via SSH (tty1
  prompt is the last resort, requires HDMI display).

## F. Update integration (after A–D pass)
- In guest: `apt-get install --reinstall linux-image-...` or `update-initramfs -u`
  → `hc4-boot-publish` refreshes `/hc4`-published kernel/initrd/DTB on p2 and p1
  copies; then reboot path (C) must still work with the regenerated artifacts.

## Rollback anchors
- bootstrap uInitrd: `evidence/lan-deploy-9/uInitrd.before` → p1 `/uInitrd` + `/boot/uInitrd`
- recovery script: p1 `rollback/` copies
- LUKS headers: `/root/hc4-spare-headers/` + `/mnt/k/k/linux_dateien/hc4-encrypted-spare-headers-20261130/`
- Full original card: untouched; file backup at `.../odroid_hc4-repaired-20261129-verified/`.
