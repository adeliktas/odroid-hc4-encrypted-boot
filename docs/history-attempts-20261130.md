# HC4 encrypted-boot project — complete attempt & result history (2026-11-28 → 2026-11-30)

All paths relative to `/home/adeliktas/hc4-build/` on adelpc unless absolute.
Operational state: see `encrypted-boot-status-20261130.md`. Feature design+fix:
`feature-plan-reboot-unlock-20261130.md`.

## Phase 1 — repair the original card (pre-goal, context)

Repaired Armbian install (packages/dpkg DB, kernel+modules, X/GDM, 1080p HDMI,
fan/RTC/I2C preserved, ext4 data=ordered). Fresh verified backup:
`/mnt/k/k/linux_dateien/odroid_hc4-repaired-20261129-verified/` incl. restore
validation (`meta/RESTORE-VERIFIED.txt`), ACL/xattr dumps, raw boot-area, LUKS-
none applicable at that time. Original card (~62.5 GB, root UUID 41cdf6b7-…)
remains untouched and is the ultimate rollback.

## Phase 2 — evidence-first discovery

- Live U-Boot identified over guarded SSH from live DT: `2025.04-armbian-…R448a`
  running, vs packaged `2026.07` installed — package ≠ executed firmware.
- adelpc reference flows documented (`hc4-encryption-findings.md`,
  `hc4-encryption-discovery.json`).

## Phase 3 — reproducible source U-Boot + FIP

- u-boot pinned at `ece349ade2973e220f524ce59e59711cc919263f` (v2026.07),
  amlogic-boot-fip pinned; gcc-13.2.0-nolibc toolchain (archive SHA256 matched
  upstream manifest; signature NOT verified — documented limitation).
- Two clean BL33 builds byte-identical; BL33 sha256 `ab1bb797…`; FIP candidate A
  `de6445e9…`. Full manifest: `BUILD.md`, `evidence/build-manifest.json`.
- QEMU virt/EDK2 smoke + LUKS/GRUB fixture tests passed (disposable images only).
- Deployed FIP to spare SD only (table-safe, readback verified). No SPI/eFuse.

## Phase 4 — hardware boot-chain validation (spare card, real HC4)

Proved on hardware before any migration (evidence/hardware-baseline/):
1. source U-Boot → Armbian, SSH return w/ changed boot id
2. U-Boot → EFI GRUB → Armbian (EFI active, marker ok)
3. Linux→Linux legacy ARM64 kexec (boot id 48f1eff6-…, marker stage2)
4. initramfs → loop LUKS2 fixture → decrypted kernel/initrd → kexec (3ff7fb06-…)

## Phase 5 — encrypted migration of the spare (approved spare-only)

- Erased/repartitioned spare (explicit approval): p1 512 MiB plaintext bootstrap,
  p2 2 GiB LUKS2 boot, p3 rest LUKS2 root; Argon2id (m=64M,t=…), AES-XTS-plain64,
  512-bit keys, 4096B sectors.
- Restored repaired rootfs into encrypted root; fstab/crypttab/keyscript,
  boot-publish infra (`hc4-boot-publish`, postinst hook `zz-hc4-boot-publish`),
  staging/cleanup services, passphrase provisioning via `provision-passphrase.py`
  (secrets in /run/hc4-provision, keys added: boot.key, root.key per volume).
- Verified read-only on-card afterwards: hooks/services/crypttab/fstab all present,
  syntax-clean (evidence/update-integration-audit.txt).

## Phase 6 — the bootstrap iteration saga (LAN unlock)

USB input unreliable → added initramfs Dropbear unlock (static 192.168.101.20/24,
gw .1, port 2222, root, key-only, forced command, no forwarding). ARM64 dropbear
from authenticated Ubuntu packages; sandbox tests (qemu+bwrap) covered wrong-key/
arbitrary-cmd/forwarding/wrong+right passphrase/shutdown — all pass.
- candidates 1–5: packaging/format fixes (uImage RAMDisk wrapper, stale fixture
  hooks, /bootstrap paths, DT memory/MAC fixups in hc4-prepare-dtb)
- candidate-6/7/8: first real unlocks worked (user entered passphrase over SSH,
  boot continued) **but** the kexec'd Armbian kernel never got Ethernet.

## Phase 7 — the wall: kexec poisons the external PHY (hardware-proven, root-caused)

Symptom on every kexec'd kernel: `mdio_bus mdio_mux-0.0: MDIO device at address 0
is missing.` → `cannot attach to PHY (-ENODEV)`; NetworkManager can't touch end0.
Experiments (all on real hardware):
- candidate-7 unloaded dwmac/realtek before kexec (⇒ phy_detach ⇒ BMCR_PDOWN set): fail
- candidate-8 kept driver+link alive through kexec (no suspend): fail ⇒ not (only) PDOWN
- guest recovery v1–v5 (systemd, pre-NM): failed at "driver resolution failed" —
  my driver-name "fix" was itself wrong (used module names). Web-researched Linux
  v6.18 source (Bootlin via Camoufox REST): sysfs platform-driver names are the
  `platform_driver.driver.name` = `meson8b-dwmac`, `g12a-mdio_mux`. Original names
  had been right; v3–v5 never executed a single action.
- v6 (correct names, runtime discovery, always-dump topology, rebind + GPIOZ_15
  reset pulse, success = PHY appears on child MDIO bus): hardware run showed
  discovery+rebind machinery works (internal e-PHY re-registers `mdio_mux-2.1:08`),
  PHY reset pulse executed on the right chip (periphs-banks, gpio 527) —
  external PHY stayed deaf. **Verdict: second kernel cannot recover it; kexec after
  any Ethernet/PHY use is unusable on this board.** U-Boot-side unlock also dead
  end: pinned v2026.07 has no cryptsetup command at all (grep-verified).
- research writeup: `hc4-build/research/results-hc4-usb-ethernet-reset.md` (all
  quotes captured 2026-11-30 via headless Camoufox REST 127.0.0.1:8788).

## Phase 8 — candidate-9: stage-and-reboot instead of post-unlock kexec (works)

Interactive unlock → stage credential to p1 `reboot.key` (0600) → `busybox reboot -f`
→ bootstrap #2 consumes key WITHOUT ever loading dwmac-meson8b → kexec with
firmware-fresh PHY → normal OS network healthy. Reboot path stays single-boot.
Deployed `256cf58a…` (rollback candidate-8 `f32a7d4a…`). First user hardware run:
cold unlock → auto reboot → silent boot → **Armbian with working network/SSH**.
User then ran `apt update && apt full-upgrade` + several reboots: "works".

## Phase 9 — reboot re-prompt bug: found, root-caused, fixed, verified (today)

Reported: `reboot` asked passphrase again. Timeline of the debug (all evidence kept):
1. Staging unit `hc4-reboot-stage.service` was enabled for `WantedBy=reboot.target`
   (DefaultDependencies=no). Journal of a full shutdown (finally captured from the
   disk-backed journal `/var/log.hdd/journal` — see gotcha below) shows it NEVER
   started during reboot; dry-run/`systemctl show` deps looked right — pattern
   simply does not fire on this Armbian/systemd-255 box.
2. Tool instrumentation blind on first attempt: trace went to files on filesystems
   that shutdown remounts ro — added rootfs fallback trace + kmsg.
3. Replaced pattern with stop-phase staging: `hc4-reboot-stop.service`
   (Type=oneshot, RemainAfterExit, ExecStop=`hc4-reboot-key stage-if-reboot`,
   After=local-fs.target so its stop precedes /bootstrap's unmount). Guard uses
   `systemctl list-jobs` to arm ONLY for reboot/kexec transactions (never
   poweroff/halt, never on `systemctl restart`). Offline tests extended to 9/9.
4. First retest still prompted — because the unit had been installed after that
   boot started (ExecStop only runs for units that had started). Unit active since
   22:24; corrected retest at 22:27:12: trace shows `stage-if-reboot: reboot
   detected` → `staged ok`, bootstrap consumed silently, Armbian up T+60s,
   changed boot id, no prompt. **Feature verified on hardware.**
5. Housekeeping: dead `hc4-reboot-stage.service` disabled/retired on guest.

## Journal gotcha (memorize for next time)

Armbian: `/var/log` = zram (RAM!), `/var/log/journal` → symlink to `/var/log.hdd/journal`.
Our bootstrap `reboot -f` and kexec skip Armbian's log-sync, and volatile journald
loses everything anyway. Fixed: `Storage=persistent` + `/var/log/journal` symlink +
armbian-log rsync at normal shutdown keeps boots readable:
`sudo journalctl --directory /var/log.hdd/journal -b -1`. For code running in the
shutdown window, still prefer plaintext logs on p1 (`/bootstrap/reboot-key.log`)
or kmsg (survives only into the *next* kernel via nothing — pstore/ramoops is empty
on this board, efi_pstore has no records).

## Rollback anchors

- bootstrap: `evidence/lan-deploy-9/uInitrd.before` → restore to p1 `/uInitrd` +
  `/boot/uInitrd` after re-identifying UUID 82863b22-…
- recovery script + staging tools: `/mnt/sdg1/rollback/…`, `/usr/local/sbin/*.retired|*.rollback-instrument`
- LUKS headers: /root/hc4-spare-headers/ (+ mirror under /mnt/k, sha256 checked)
- Original card + full file backup (phase 1) — unchanged, ultimate fallback.
