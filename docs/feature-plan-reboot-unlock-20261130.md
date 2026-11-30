# Feature: unattended reboot unlock — design, today's fix, and remaining plan

Status: **implemented and hardware-verified 2026-11-30 22:27** (reboot → self-staged →
silent boot, changed boot id, staged key consumed). Remaining hardening/verification
listed in §5.

## 1. Requirements (from approved design)

- Reboot from a running Armbian must unlock unattended, exactly once.
- Poweroff must NOT arm anything: next power-on behaves like a cold boot (prompt/SSH unlock).
- The staged credential must be plaintext-only on p1, 0600, consumed+deleted by the
  next early boot, and stale copies cleared defensively at normal boot.
- No production passphrase may ever land on unencrypted storage outside that window.

## 2. How it works now

Boot side (unchanged since candidate-9, sha256 256cf58a… on p1):
- `hc4-bootstrap-premount` + `unlock-functions`: a valid `/hc4/early/reboot.key`
  unlocks boot silently, file is deleted before cryptsetup runs, and the staged
  path never brings up Ethernet (dwmac module never loaded) → kexec handoff keeps
  the external PHY in firmware-fresh state (mandatory on this board).
- An interactive unlock instead writes `reboot.key` from the RAM copy and reboots
  (no kexec after PHY use).

Guest side (fixed today):
- `/usr/local/sbin/hc4-reboot-key` (sha256 1c735be0…) — actions `stage`, `clear`,
  `stage-if-reboot`. Guards: hostname, p1 UUID identity via findmnt, source key
  file checks, atomic write (.new + rename + syncs). Every action leaves durable
  traces: `/bootstrap/reboot-key.log` + kmsg, or `/var/hc4-reboot-key.trace` when
  p1 was unavailable (e.g. ro-remounted during shutdown).
- `hc4-reboot-stop.service` (sha256 96b3f0cb…, enabled): Type=oneshot
  RemainAfterExit, `ExecStop=/usr/local/sbin/hc4-reboot-key stage-if-reboot`,
  `After=local-fs.target` so its stop is ordered BEFORE the /bootstrap unmount.
  `stage-if-reboot` inspects `systemctl list-jobs` and stages only when a
  `reboot.target`/`kexec.target` start job is in flight → poweroff/halt/plain
  service restart never arm.
- `hc4-clean-staging.service` (unchanged): clears stale material at every normal boot.
- Retired: `hc4-reboot-stage.service` (WantedBy=reboot.target, DefaultDependencies=no).
  Journal evidence of a full shutdown shows its start job never ran on this system;
  kept on guest as `/usr/local/sbin/hc4-reboot-stage.service.retired` for reference.

Offline tests: `encryption/test_stage.py` 9/9 (byte-exact stage, mode 0600,
identity/host guards, idempotent clear, stage-if-reboot arms on reboot+kexec,
skips poweroff and plain restart).

## 3. Why the previous design failed (root cause, evidence-based)

`journalctl --directory /var/log.hdd/journal -b -1` of a real reboot shows the
complete orderly shutdown (umount.target → final.target → systemd-reboot) with
zero start records for the reboot.target-wanted unit, and none for its stop
either. `systemctl show` dependencies looked correct (WantedBy/Before/After
present), so this is a pattern-level failure on this Armbian/systemd combination,
not a typo. The stop-phase pattern (ExecStop) is the canonical reliable hook:
stop jobs for active units are guaranteed by systemd's shutdown transaction.
First retest after deploying the stop-unit still prompted for a mundane reason:
the unit had never started in that boot (installed after boot), so it had no stop
job. Once started (next boot), it worked first try.

## 4. Verification performed today (hardware)

- `reboot` at 22:27:12 → p1 trace: `stage-if-reboot: reboot detected`, `staged ok`
  at 22:27:14 → no unlock prompt, Armbian reachable T+60s, boot id
  43455396-3637-4287-8fc4-e8f62e63bb5e ≠ previous.
- `/bootstrap/reboot.key` gone after boot (consumed by bootstrap; clean-staging
  `clear` logged at 22:28:27 as belt-and-braces).
- Earlier reproductions (pre-fix) recorded in `/bootstrap/reboot-key.log` and in
  `history-attempts-20261130.md` Phase 9.

## 5. Remaining plan (in order)

1. **Poweroff re-prompt test (hardware, needs you):** clean `poweroff`; after full
   shutdown, power on → must prompt/SSH-unlock (no staged key may exist:
   `stage-if-reboot` skipped, trace will show `skipped (not a reboot)`). Then run
   the cold-boot SSH unlock once to return to normal. This closes the last
   contract line for `hardware-verification`.
2. **Credential-failure audit (partly observed):** wrong passphrase over SSH
   already failed cleanly and allowed retry (scripted RC=1 case; interactive wrong
   passphrase tested in qemu sandbox). Optional: wrong *staged* file test — plant
   a bogus 0600 `/bootstrap/reboot.key` (p1 mounted on adelpc), boot must delete
   it, fall back to SSH unlock, and never kexec with it.
3. **Update-integration live test:** user already survived `apt full-upgrade` +
   reboots. To fully close: intentionally run
   `/etc/kernel/postinst.d/zz-hc4-boot-publish` path via a real kernel package
   reinstall, verify `/mnt/sdg2/hc4/kernel-version` bumps and the next staged
   boot uses the new kernel (initramfs post-update `99-uboot` untouched).
4. **Hardening (optional, smallest-first):**
   - p1 integrity: consider sha256 manifest of bootstrap files checked by the
     guest at boot (detects offline tampering; cannot prevent boot — accepted).
   - dropbear idle/lockout: one bad unlock currently allows unlimited retries
     while the bootstrap prompt is up; consider `dropbear -B`-style lockout or
     a small retry counter on the forced command.
   - journal: Storage=persistent now; keep zram size in mind (root partition
     usage grew; monitor `df /`).
   - watchdog line in shutdown journal ("watchdog did not stop") is the Meson
     WDT kept alive by systemd-shutdown; harmless.
5. **Later, separate goal:** Gentoo rootfs migration reusing this exact bootstrap
   contract (p1 layout + hc4/config UUIDs + published `/hc4/{kernel,initrd,normal.dtb}`
   + keyscript/staging interface unchanged). Handoff material:
   `/mnt/k/k/downloads2026/odroid-hc4-gentoo-encrypted-boot-handoff.md` + this doc set.

## 6. File inventory (guest ↔ adelpc source of truth)

| artifact | guest path | repo path (adelpc) |
|---|---|---|
| staging tool | /usr/local/sbin/hc4-reboot-key | encryption/hc4-reboot-key |
| stop-phase unit | /etc/systemd/system/hc4-reboot-stop.service | encryption/hc4-reboot-stop.service |
| cleanup unit | /etc/systemd/system/hc4-clean-staging.service | encryption/hc4-clean-staging.service |
| eth recovery | /usr/local/sbin/hc4-eth-recover | encryption/hc4-eth-recover |
| bootstrap scripts | inside p1 uInitrd (candidate-9) | encryption/hc4-bootstrap-premount, unlock-functions, lan-functions, hc4-ssh-unlock, hc4-prepare-dtb |
| boot publisher | /usr/local/sbin/hc4-boot-publish | encryption/hc4-boot-publish |
| tests | — | encryption/test_stage.py, test_unlock.py, test_eth_recover.py, test_lan_unlock.py |
