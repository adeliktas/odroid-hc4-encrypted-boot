# HC4 repaired Armbian recovery and migration checkpoint

## Media and source of truth

- Original rollback card: 62,534,975,488 bytes; ext4 UUID `41cdf6b7-12d2-43e7-9685-227732642383`. Last seen `/dev/sdg` on adelpc. Device names are not permanent identities. Keep it unchanged.
- Disposable migration target: 256,355,860,480 bytes; current root UUID `d4124a65-5121-4dde-ab17-3a2cc6154d37`, label `hc4_baseline`, MBR ID `0x6c344252`. Currently running in HC4 as `/dev/mmcblk0`. Do not repartition a running root.
- Fresh offline file backup: `/mnt/k/k/linux_dateien/odroid_hc4-repaired-20261129-verified/`. Root-only directory, sensitive plaintext. `meta/BACKUP-VERIFIED.txt`, empty `meta/rsync-verify.diff` and `meta/rsync-verify.err`, native ACL/xattr dumps and critical hashes establish completed backup checks. Old backups remain unchanged.
- Full restoration validation uses `restore-validation.ext4`, a disposable 40 GiB regular file, never either physical card. Only `meta/RESTORE-VERIFIED.txt` plus successful process result establishes completion; starting the script is not proof.

## Immediate rollback

Cleanly power off the HC4, observe completed shutdown on its console (SSH loss alone is insufficient), disconnect power, replace the spare with the unchanged original, and power on. Verify correct hostname, original root UUID and working services. Do not attach both copies with duplicate root identities to a running board.

## File-level recovery

The primary recovery source is `rootfs/`, not a full-card raw image. On a separately identified and explicitly approved disposable target:

1. Inspect target capacity, UUIDs, mounts and partition geometry. Reject the original UUID. Never execute recovery based on `/dev/sdg` alone.
2. For a legacy single-root rollback clone, use the saved DOS partition geometry only on compatible-capacity media. The supplementary 4 MiB raw backup includes an original MBR/table; never write it wholesale over a different final encrypted partition table. Preserve sector-zero table bytes when placing an approved FIP.
3. Create an ext4 filesystem with compatible features and sufficient capacity. Use a new UUID unless replacing an absent original and deliberately preserving its references. Mount with nodev/nosuid/noexec during restoration.
4. Restore with `rsync -aHAXSx --numeric-ids rootfs/ TARGET/`; no guest execution and no following absolute guest symlinks. Do not blindly invoke historical restore scripts: they contain old default paths and single-root assumptions.
5. Run a complete `rsync -aHAXSxnci --numeric-ids --delete rootfs/ TARGET/` comparison before intentional configuration changes. Require empty differences/errors. Check critical-file hashes and filesystem consistency after clean unmount. A directory named `verified` is not evidence.
6. Native `meta/permissions.acl` and `meta/xattrs.txt` contain relative filenames. If separately applying attributes, validate paths, never follow symlinks outside the restored tree, apply ownership before permissions/special bits and capabilities. Standard rsync preservation is primary; do not apply metadata from the older damaged-card backup.
7. Adapt fstab, crypttab, root references and boot manifests for the actual new layout. Validate each intentional difference. Preserve CLI/manual GNOME, Xorg IR workaround, networking, ordered ext4 journaling, disabled OLED, fan/RTC/I2C and 1080p.

## Approved destructive migration — spare only

User explicitly confirmed: “I approve erasing and repartitioning only the spare SD card; keep the original untouched.” Active goal policy restored afterward. Approval covers the previously presented layout below, not the original card, SPI or unrelated disks. Fresh backup/full restore evidence is recorded in `evidence/repaired-backup-verified.txt` and `evidence/repaired-restore-cleanup.txt` (both successful).

Only the 256,355,860,480-byte spare is authorized. Reverified over guarded SSH: current root UUID `d4124a65-5121-4dde-ab17-3a2cc6154d37`, MBR ID `0x6c344252`, first partition sector 8192. Pre-migration raw 4 MiB and current native script/config saved under `evidence/spare-pre-migration/`. The 62,534,975,488-byte original remains unchanged and unmounted on adelpc. Re-identify the spare again after physical transfer before any write.

Approved operations:

- Cleanly stop the HC4, transfer the spare to adelpc and re-identify it by capacity, current UUID and geometry; host device name may change.
- Save its current table, raw boot gap and known-good native boot files for test rollback.
- Replace its single-root partition table with DOS/MBR partitions: 16 MiB reserved firmware gap; 512 MiB plaintext bootstrap; 2 GiB encrypted normal-OS `/boot`; remaining space encrypted root. Use fresh filesystem/container UUIDs. Confirm exact sector arithmetic on the attached target.
- Preserve the tested source-built SD FIP, with table-safe installation/readback only if needed. No SPI or eFuse changes.
- Bootstrap holds Linux unlocker kernel/initramfs/DTB and script. Normal OS kernel/initramfs and root key live inside encrypted boot. Separate encrypted root retains repaired Armbian. Bootstrap is explicitly not encrypted or authenticated.
- Provision independent HC4 credentials privately; no production secret in chat, shell history, arguments or plaintext bootstrap. Boot unlock grants access to root's embedded key; separate volumes do not provide independent secrecy.
- Persist the approved reboot-passphrase source only inside encrypted root. Stage plaintext only for deliberate reboot, consume/remove during bootstrap, and defensively clear stale staging in normal startup. Poweroff must not arm bypass.
- Save protected LUKS headers and test independent recovery. Retained headers can preserve old keyslots; deletion from flash is not secure erasure. Interrupted staging/boot may expose a credential.

## Current boot/unlock flow (candidate-9, hardware-test pending)

- Cold boot: bootstrap kernel + initramfs on the plaintext 512 MiB p1 bring up
  `end0` at static 192.168.101.20/24 and a key-only Dropbear on port 2222 with
  forced command `/hc4/ssh-unlock` (no shell, no forwarding, no SFTP). Host key
  fingerprint `SHA256:xdriaS4ZQTXIBRh/OEgu+ZMPHHASkk7Lg6FPzl7SDjc`, pinned in
  `~/.ssh/hc4-bootstrap-known-hosts` on adelpc. Console passphrase prompt on
  tty1/HDMI remains as fallback input path.
- An interactive unlock STAGES the credential to `/bootstrap/reboot.key` (0600)
  and warm-reboots; it never kexecs after the Ethernet PHY has been used
  (hardware-proven: a kexec'd kernel cannot re-attach the external RTL8211F,
  not even after driver rebind plus a GPIOZ_15 reset pulse). The staged boot
  consumes/removes `reboot.key`, never loads `dwmac-meson8b`, and kexecs the
  normal kernel with a firmware-fresh PHY.
- Normal reboots stay single-boot (staging service in the guest arms the key).
  Poweroff never arms it.
- Safety net inside the normal OS: `hc4-eth-recover.service` (v6, sha256
  `b90de1d8…`) logs full sysfs/MDIO/GPIO topology to `/bootstrap/eth-recover.log`
  and attempts one rebind + PHY-reset if the MDIO scan failed.
- Bootstrap rollback: previous uInitrd copies in `evidence/lan-deploy-*/`;
  restore to both `/mnt/sdg1/uInitrd` and `/mnt/sdg1/boot/uInitrd` (p1 UUID
  `82863b22-7f8c-416f-a5b0-62171d94300e`), then verify sha256. Recovery-script
  rollback lives on p1 under `rollback/`.
- Candidate-9 uInitrd sha256 `256cf58aec49c57c288a6ab413410080bcc8aee58a4fd9f43636d7500a383b2b`.
  Build: `encryption/build-lan-bootstrap.sh <config> <hostkey> <outdir>` as root
  on adelpc; inputs pinned (`kexec-test/hardware-verified/initrd.img`, ARM64
  Dropbear package, candidate-8 config extracted from its own built image).

Final cold/reboot/poweroff/update tests are still pending against candidate-9.
