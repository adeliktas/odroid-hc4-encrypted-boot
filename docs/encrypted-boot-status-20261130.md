# HC4 encrypted boot + root — operational status (2026-11-30, verified on hardware)

Companion docs: `history-attempts-20261130.md` (everything attempted, what happened, why),
`feature-plan-reboot-unlock-20261130.md` (design of the reboot-unlock feature as fixed today
+ remaining verification plan). Working material/evidence lives on adelpc under
`/home/adeliktas/hc4-build/` (evidence/ has before/after hashes for every card write).

## Current state — what provably works (hardware evidence, not claims)

- Source-built, pinned U-Boot 2026.07 (`ece349ad`) + FIP runs on the HC4 and boots
  Linux, EFI/GRUB, and initramfs-kexec paths (evidence/hardware-baseline/).
- Encrypted layout on the spare card boots: LUKS2/Argon2id/AES-XTS encrypted `/boot`
  (p2) and root (p3); plaintext 512 MiB bootstrap (p1) holds only kernel/initrd/DTB
  for the unlocker (deliberate, accepted: p1 is unauthenticated).
- Cold boot: SSH unlock at `192.168.101.20:2222`, key-only auth, forced command
  (no shell/SFTP/forwarding). Host key `SHA256:xdriaS4ZQTXIBRh/OEgu+ZMPHHASkk7Lg6FPzl7SDjc`,
  pinned in `~/.ssh/hc4-bootstrap-known-hosts` on adelpc. Console prompt on tty1/HDMI
  remains as fallback. Proven many times on 2026-11-30, including scripted unlock.
- After an interactive unlock the bootstrap stages the credential and **reboots**
  (never kexecs over a used Ethernet PHY); second boot consumes the key silently.
- Reboot from Armbian is unattended and single-boot (fixed + verified today, 22:27,
  boot id changed, staged key consumed, no prompt — see feature plan §"verified").
- `apt update && apt full-upgrade` + reboots survived (user-tested 2026-11-30).
- Normal Armbian networking/SSH works on staged boots (PHY untouched handoff).

## Card identities (re-verify before ANY write; names like /dev/sdg are not identities)

| item | value |
|---|---|
| spare size | 256355860480 bytes |
| p1 bootstrap FS UUID | 82863b22-7f8c-416f-a5b0-62171d94300e |
| p2 LUKS UUID | ececf1b4-ad87-4db4-87fd-828a75218eb6 (FS UUID 6565c749-d839-4ba4-ae5d-b864ac7f1d2e) |
| p3 LUKS UUID | 40b63392-1f24-4532-8018-7b5a7bd6a1c2 (FS UUID 188cb2a7-f681-43a4-b3bf-0715c3c4e011) |
| original repaired card | ~62.5 GB, root UUID 41cdf6b7-12d2-43e7-9685-227732642383 — NEVER write; untouched |
| fresh file backup of original | /mnt/k/k/linux_dateien/odroid_hc4-repaired-20261129-verified/ |
| spare LUKS header backups | /root/hc4-spare-headers/ + /mnt/k/k/linux_dateien/hc4-encrypted-spare-headers-20261130/ (sha256 in evidence/spare-luks-headers-20261130.txt) |

## Current on-card artifact hashes

- bootstrap uInitrd (both /mnt/sdg1/uInitrd and /boot/uInitrd):
  `256cf58aec49c57c288a6ab413410080bcc8aee58a4fd9f43636d7500a383b2b` (candidate-9)
  rollback: previous candidate-8 `f32a7d4a9bff9f0728d02434b0e0ff4c78709cd9564d4c6c07d6eaa47ed4f959`
  in `/home/adeliktas/hc4-build/evidence/lan-deploy-9/`
- `/usr/local/sbin/hc4-eth-recover` v6: `b90de1d8e72a74b187d201caacf83824c5775210f42257217f8fc0e4455fe4ce`
- `/usr/local/sbin/hc4-reboot-key` (traced + stage-if-reboot): `1c735be026adcbdbc2be895bd68117d7413491dbd186c7170d014fbf2a4a370c`
- `/etc/systemd/system/hc4-reboot-stop.service`: `96b3f0cb1780e2fb03a2198a212c9084e6c082892cef84787396207299586ab6`
  enabled via multi-user.target.wants; retired `hc4-reboot-stage.service` (never ran on this
  systemd; kept as `/usr/local/sbin/hc4-reboot-stage.service.retired`)

## Operator quick reference

Unlock cold boot (from adelpc, box at 192.168.101.20 during bootstrap):
```
ssh -t -i ~/.ssh/pi_adelpc_ed25519 -p 2222 \
  -o UserKnownHostsFile=~/.ssh/hc4-bootstrap-known-hosts \
  -o StrictHostKeyChecking=yes root@192.168.101.20
```
Trailing `unlock` arg optional; passphrase is the only thing the forced command accepts.
Post-unlock sequence: "Encrypted boot unlocked" → self-reboot → silent second boot →
Armbian up in ~2 min total. Normal reboots: nothing to do, never prompts (fixed today).

Guest forensics channels (journal is zram-backed and kexec/`reboot -f` skip its disk-sync;
persistent since 22:12 today under /var/log.hdd/journal):
- `/bootstrap/reboot-key.log` — every stage/clear with timestamps
- `/var/hc4-reboot-key.trace` — staging failures when /bootstrap was unavailable
- `/bootstrap/eth-recover.log` — MDIO/PHY topology dumps (only written when recovery fired)
- `sudo journalctl --directory /var/log.hdd/journal -b -1` — prior-boot journal incl. shutdown

## Known accepted limitations

- p1 is plaintext and unauthenticated: an attacker with card access can replace the
  unlocker (evil-maid reads the passphrase). Accepted in the approved design; staged
  `reboot.key` lives there for seconds-to-minutes only, 0600, consumed+deleted on use.
- Boot volume key and root key both protect data reachable after one unlock; volumes
  are not independently secret against the boot-credential holder.
- kexec is only used after a staged (network-untouched) bootstrap boot — see history doc
  for why kexec-after-Ethernet-use is banned on this SoC (external PHY cannot be
  revived by the second kernel; proven with rebind + GPIOZ_15 hardware reset).
- Poweroff→cold-boot re-prompt behavior is by design but its dedicated hardware test
  is still pending (see feature plan).
