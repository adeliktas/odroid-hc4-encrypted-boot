# Odroid HC4 encrypted boot + encrypted root (Hardkernel ODROID-HC4, Amlogic S905X3)

A complete, reproducible setup for running **Armbian on an Odroid HC4 with an encrypted
`/boot` and an encrypted root filesystem**, featuring:

- **Network unlock at early boot** — the board has no reliable keyboard; a tiny
  initramfs unlocker brings up Ethernet (static `192.168.101.20/24`) and a
  key-only Dropbear on port 2222 whose *forced command* accepts exactly one
  thing: the passphrase. No shell, no SFTP, no forwarding.
- **Unattended reboot unlock, cold-boot prompting** — reboots of a running system
  unlock themselves (a credential is staged on the plaintext bootstrap partition
  *only* when a reboot transaction is detected, consumed and deleted during the
  next early boot). Poweroffs never arm anything: after a power cycle the board
  prompts again.
- **Reproducible pinned bootloader** — source-built U-Boot 2026.07
  (`ece349ade2973e220f524ce59e59711cc919263f`) + Amlogic FIP packaging, build
  steps, hashes and limitations documented.
- **A hard-won hardware lesson, documented with evidence**: on this board a
  `kexec`'d kernel can *never* re-attach the external RTL8211F Ethernet PHY once
  the first kernel used it (driver rebind and a GPIOZ_15 hardware reset pulse
  both fail). This project therefore **never kexecs after Ethernet use** — see
  `research/` and `docs/`.

## Boot flow

**Cold boot (power button):**
1. SD bootROM → FIP → U-Boot 2026.07 (source-built, pinned) → bootstrap kernel +
   initramfs from the plaintext bootstrap partition (p1).
2. Bootstrap asks for the passphrase (HDMI/console prompt **or** SSH to
   `192.168.101.20:2222`, key-auth + forced unlock command).
3. On success it stages the (reboot-only) credential and **reboots** instead of
   kexec'ing (see PHY lesson).
4. Second bootstrap boot: consumes/deletes the staged credential, never touches
   Ethernet, then `kexec`s the normal kernel → Armbian with healthy network.

**Reboot from Armbian:**
- A stop-phase systemd unit detects an actual reboot/kexec transaction
  (`systemctl list-jobs`) and stages the credential while `/bootstrap` is still
  writable; poweroff/halt/service-restart never arm it. The bootstrap consumes
  it silently: **zero interaction, ~60 s from `reboot` to SSH**.

## Layout

| partition | content |
|---|---|
| p1 (512 MiB, ext4, plaintext) | bootstrap kernel/initramfs/DTB, staged `reboot.key` (0600, short-lived), durable logs (`eth-recover.log`, `reboot-key.log`), `rollback/` copies |
| p2 (2 GiB, LUKS2 Argon2id, AES-XTS-plain64, 4 KiB sectors) | normal kernel/initramfs/DTB published by `hc4-boot-publish` |
| p3 (rest, same crypto) | the Armbian root filesystem |

Accepted limitations (read `docs/` before copying the design): p1 is unauthenticated
(evil-maid with card access can swap the unlocker), and both volume keys are
reachable by whoever holds the boot credential. LUKS header backups complete the
recovery story.

## Repository layout

```
scripts/    initramfs unlocker + guest-side staging/recovery tools (POSIX sh)
services/   systemd units (stop-phase staging, stale-credential cleanup, PHY diagnostics)
tests/      offline unit tests (no hardware needed): python3 -m unittest discover -s tests
docs/       BUILD.md (reproducible U-Boot/FIP), RECOVERY-AND-MIGRATION.md,
            HARDWARE-TEST-CHECKLIST.md, and dated status/history/feature docs
research/   verified kernel-source findings about the MDIO/PHY kexec failure
```

## Status

Hardware-verified end to end (2026-11-30): cold-boot SSH unlock, self-reboot
handoff, unattended reboot with changed boot ID and credential consumption,
`apt full-upgrade` survival, encrypted-volume header backups + hashes,
update-integration hooks audited. See `docs/encrypted-boot-status-20261130.md`.

## Sanitization

This repository intentionally contains **no secrets**: no passphrases, no private
keys, no keyfiles, no card images, no initramfs builds. It does contain the real
partition/LUKS **UUIDs** of the author's card — UUIDs are not secret in this threat
model (they are read by the unauthenticated bootstrap anyway), but regenerate your
own rather than reusing them. All build/deploy scripts are guarded so they refuse
to run against the wrong disk, and every card write keeps rollback copies.
