# HC4 U-Boot/FIP source-build record

## Status

Build preparation completed; **not deployed, not hardware-validated**. Original and spare media unchanged. Source-built U-Boot, ARM64 GRUB image and logs live entirely in this workspace except temporary RAM-backed GRUB construction on the running board.

Pinned inputs:

- U-Boot https://github.com/u-boot/u-boot.git, tag `v2026.07`, commit `ece349ade2973e220f524ce59e59711cc919263f`.
- FIP https://github.com/LibreELEC/amlogic-boot-fip.git, commit `c592f26d9927719ec68096538dc19b1cf4d031c2`.
- Private kernel.org GCC 13.2.0 nolibc AArch64 toolchain, binutils 2.41. URL `https://mirrors.edge.kernel.org/pub/tools/crosstool/files/bin/x86_64/13.2.0/x86_64-gcc-13.2.0-nolibc-aarch64-linux.tar.xz`, SHA256 `6efd7ac6c40c9cc2edc871ec99ef27746cbf658265a3334e448d63ac711740c4`.
- ARM64 GRUB Ubuntu packages 2.12-1ubuntu7.3 and efivar/efiboot dependencies 38-3.1build1, privately extracted, not installed. Archive hashes in `evidence/build-manifest.json`.

## Source/configuration changes

No upstream source patches. Config delta in `evidence/defconfig.diff`, resolved config in `evidence/resolved.config`, minimal defconfig in `evidence/hc4_defconfig`:

- `CONFIG_IDENT_STRING=" hc4-encrypted-test"` identifies our build.
- `CONFIG_LOCALVERSION_AUTO` disabled for controlled versioning.
- `CONFIG_TOOLS_MKEFICAPSULE` disabled: EFI capsule-update construction is not part of SD boot and would add a build dependency. EFI loader/bootefi support remains enabled.

Resolved checks: EFI_LOADER, CMD_BOOTEFI, CMD_BOOTEFI_BINARY, USB_KEYBOARD, VIDEO_MESON, CMD_FAT, CMD_EXT4 and boot-standard/distro support are enabled.

## Rebuild BL33

Run unprivileged, with the pinned repositories already cloned and private toolchain extracted. Use NEW output directories for another clean-build verification; do not overwrite the recorded deployment candidates without retaining hashes.

```sh
cd /home/adeliktas/hc4-build
TC=$PWD/toolchains/gcc-13.2.0-nolibc/aarch64-linux/bin/aarch64-linux-
export SOURCE_DATE_EPOCH=$(git -C src/u-boot show -s --format=%ct HEAD)
export KBUILD_BUILD_USER=hc4builder KBUILD_BUILD_HOST=isolated
make -C src/u-boot O=$PWD/out-a CROSS_COMPILE="$TC" odroid-hc4_defconfig
src/u-boot/scripts/config --file out-a/.config \
  --set-str IDENT_STRING ' hc4-encrypted-test' \
  --disable LOCALVERSION_AUTO --disable TOOLS_MKEFICAPSULE
make -C src/u-boot O=$PWD/out-a CROSS_COMPILE="$TC" olddefconfig
make -C src/u-boot O=$PWD/out-a CROSS_COMPILE="$TC" -j4
```

Repeat independently into `out-b`. Two clean builds completed without compiler warnings. Their configs and raw `u-boot.bin` are identical:

`ab1bb79725ee724ad3e0e5aa0a361177f3170fdc0be49f52925a3a98f06c4b4d`

Raw BL33 size: 976584 bytes. ELF `out-a/u-boot` identifies ARM AArch64. Generic `file` misidentifies the raw binary as PCX; raw binary identification is not ELF validation.

## Package HC4 FIP

HC4 FIP inputs include proprietary Amlogic BL2/BL30/BL31, DDR firmware and a static x86-64 packing executable. Input hashes in `fip-inputs.sha256`; repository LICENSE imposes restrictive proprietary terms. Public availability is not permission to redistribute a bundled firmware package. Do not publish these inputs or generated firmware artifacts without resolving applicable rights. No claim of blob-free firmware or source-built early stages.

Packaging was run unprivileged in a network-isolated bubblewrap sandbox. Host filesystem read-only; only this build workspace writable; private /tmp and /dev:

```sh
cd /home/adeliktas/hc4-build
mkdir -p fip-a tmp-fip-a
bwrap --unshare-all --die-with-parent --ro-bind / / \
  --bind "$PWD" "$PWD" --tmpfs /tmp --proc /proc --dev /dev \
  --chdir "$PWD/src/amlogic-boot-fip" \
  ./build-fip.sh odroid-hc4 "$PWD/out-a/u-boot.bin" \
  "$PWD/fip-a" "$PWD/tmp-fip-a"
```

Repeat with out-b/fip-b/tmp-fip-b. Both packaging runs succeeded.

**Important reproducibility limit:** raw BL33 and the wrapped BL33 component are byte-identical. Full SD images differ in vendor-generated BL2/BL30 wrapper bytes and associated assembled output. A repeated BL2-only probe also changed the first 16 bytes while retaining the remaining header structure. The opaque vendor executable contains random/time-related code, but the exact source of nondeterminism has not been established. Do not assert deterministic full FIP or strip/normalize these bytes. Keep exact deployment-image hashes and preserve the selected image.

Candidate A `fip-a/u-boot.bin.sd.bin`: 1705328 bytes, SHA256
`de6445e9d1d6dee287003bdd1fa256b2c157b5cb787c5237f61c8a9247d9aee2`.

Candidate B: same size, SHA256
`8a87281e2ab6809dc60fb9eb7f20eda7a715554b83ffa7871db374d29c84467f`.

Both fit within the proposed 16 MiB raw gap. `out-*/u-boot.bin` is raw BL33, `fip-*/u-boot.bin.sd.bin` is the SD deployment format, and `fip-*/u-boot.bin` is a different assembled format. No deployment commands have been run or approved.

## GRUB smoke image

Exact Ubuntu ARM64 GRUB tools/modules were extracted privately. Their native `grub-mkstandalone` was run on odroidhc4 from `/tmp/hc4-grub-preparation` with private efivar libraries. No packages or boot files installed/modified. Source `grub-smoke.cfg` contains no secrets and no storage writes. The image bundles LUKS2, cryptodisk, PBKDF2, cipher/hash, filesystem, console and Linux modules.

Construction command from the board scratch directory:

```sh
LD_LIBRARY_PATH=$PWD/usr/lib/aarch64-linux-gnu \
./usr/bin/grub-mkstandalone -O arm64-efi \
  -d "$PWD/usr/lib/grub/arm64-efi" --locales="" --fonts="" \
  --modules="part_msdos fat ext2 normal configfile search search_fs_uuid cryptodisk luks2 pbkdf2 gcry_rijndael gcry_sha256 gcry_sha512 linux echo sleep test" \
  -o BOOTAA64-smoke.EFI "boot/grub/grub.cfg=$PWD/grub-smoke.cfg"
```

Artifact `BOOTAA64-smoke.EFI` is ARM64 PE32+ EFI, SHA256
`837a39809fa4d63c9d83e009061e78ec1c00798d3dfeb3af54947a3bdb6dc858`.

A regular-file FAT test image was constructed with mtools, without loop devices/mounts or block-device writes. QEMU `virt` + Cortex-A55 + existing EDK2 firmware successfully ran this image, printed the unique HC4 smoke message and reached a GRUB console. Log: `logs/qemu-grub-smoke.log`. QEMU was deliberately terminated by timeout (124), not a crash. Firmware logged some optional platform-service failures before successfully launching GRUB; this is not a clean HC4 platform test.

This does not establish HC4 U-Boot EFI compatibility, console input, DT handoff, LUKS unlock, kernel boot, or unattended reboot behavior. Those tests remain necessary.

## Disposable LUKS/GRUB test evidence

A regular-file-only LUKS2/PBKDF2 ext4 fixture (`qemu-test/luks2-test.img`) was created with a disposable test passphrase. No real credential was used. The exact ARM64 GRUB image was exercised under QEMU ARM64 + EDK2 with the encrypted fixture attached:

- Correct staged file: GRUB read the FAT key file and opened the encrypted payload without an interactive prompt.
- Wrong staged file: GRUB rejected it, then manual passphrase input opened the same payload.
- No staged file: manual passphrase input opened the payload.

Each successful case printed `HC4_ENCRYPTED_BOOT_PAYLOAD_OK` and `HC4_LUKS_TEST_FINISHED`; the wrong-key case also printed `HC4_STAGED_UNLOCK_FAILED` and then completed via manual fallback. The standalone cold-manual rerun passed after the combined harness's transient first-run failure. Logs are `logs/qemu-unlock-*.log`; harness is `qemu-test/test_grub_unlock.py`.

This validates the proposed byte-level GRUB key-file/manual-fallback behavior in a disposable virtual platform. It does not validate U-Boot on HC4, HC4 EFI console/input, Amlogic DT handoff, kernel/initramfs boot, or the reboot staging/cleanup hooks.

## HC4 hardware boot-chain and Linux unlocker evidence

The prepared spare (root UUID `d4124a65-5121-4dde-ab17-3a2cc6154d37`) was tested on the real HC4 without changing the repaired original card:

1. Source-built U-Boot 2026.07 booted the existing Armbian kernel/root; SSH returned with a changed boot ID.
2. Source-built U-Boot -> EFI GRUB -> ordinary Armbian kernel/root booted; Linux reported EFI active and the test marker `hc4_efi_test=1`.
3. Native U-Boot -> Linux initramfs -> legacy ARM64 `kexec_load` -> second Linux kernel succeeded on HC4. SSH returned with changed boot ID `48f1eff6-398a-4c9c-99c0-f41028aaa3ed` and command-line marker `hc4_kexec_stage=2`. The source kernel has `CONFIG_KEXEC=y`; kexec-tools used the live `/sys/firmware/fdt` and the live root's kernel/initramfs.
4. Linux initramfs -> loop device -> LUKS2/PBKDF2 disposable fixture -> decrypted kernel/initramfs -> legacy ARM64 kexec also succeeded on HC4. SSH returned with changed boot ID `3ff7fb06-64e3-4def-81d8-fa944be086db` and markers `hc4_kexec_stage=2 hc4_encrypted_fixture=1`. The fixture UUID was `54c581a6-1f34-44ae-85db-f839aeea6421`; its passphrase was disposable and not a production credential.

Hardware evidence is in `evidence/hardware-baseline/source-uboot-reboot.txt`, `efi-grub-reboot.txt`, `kexec-diagnostic-reboot.txt`, `encrypted-fixture-success.txt`, and `encrypted-loopfix-reboot.txt`. The reproducible test/initramfs sources are under `kexec-test/`; QEMU also reached `HC4_QEMU_KEXEC_STAGE2_OK` before the HC4 test. The early test had a BusyBox `losetup --find --show` incompatibility; the corrected `losetup -f` plus `losetup "$loop" "$image"` path is the one that passed.

This proves the source-built U-Boot, native Linux handoff, legacy ARM64 kexec, and Linux-side disposable LUKS unlocker on actual HC4 hardware. It does not yet prove the final separate encrypted `/boot` and encrypted root layout, production credential staging/cleanup, cold interactive unlock, controlled poweroff re-prompt, or update integration. The disposable fixture and test credentials must not be treated as the final migration.

## Authentication limitations

The toolchain archive SHA256 matched the HTTPS upstream manifest. Its public-key signature has not been authenticated. The U-Boot annotated tag is signed, but `verify-tag` reported an unavailable public key; commit pinning and transport do not replace signing-key validation. Ubuntu artifact hashes matched the board's APT metadata; this workspace has not independently revalidated its Release signature chain. Resolve provenance/signature requirements before deployment as practical; no unsupported claims of signature verification.

## Next gates

1. Disposable encrypted-boot offline test of the exact GRUB binary and staged-passphrase byte handling; test wrong/missing credentials and real root key flow.
2. Finalize physical cold-unlock/recovery input and exact spare-card deployment plan, then request explicit erase/write approval for reidentified spare.
3. Source-built U-Boot + EFI/GRUB hardware test before migration. Keep original card untouched.
4. Fresh consistent repaired-Armbian backup, restoration/attribute checks, separate migration approval and actual boot/reboot/poweroff/update verification.

## Encrypted-bootstrap lineage (candidates 1-9, current state 2026-11-30)

- Reproducible build: `encryption/build-lan-bootstrap.sh CONFIG HOSTKEY OUTDIR`
  (root on adelpc only; refuses other hosts). Pinned input initrd
  `kexec-test/hardware-verified/initrd.img` sha256
  `26c7823bf7bfa22703813bfa7de2890d34112f923f6d6992ea65f8908f5ea982`;
  ARM64 Dropbear from authenticated Ubuntu packages; dedicated bootstrap host
  key in `encryption/lan-fp/` (root-only); every candidate carries
  `manifest.sha256`, `files.txt` and passed bwrap/qemu runtime checks.
- Candidate-8 (`f32a7d4a9bff9f0728d02434b0e0ff4c78709cd9564d4c6c07d6eaa47ed4f959`)
  was the last kexec-after-unlock build. Hardware verdict: unlock works, but the
  kexec'd kernel can never re-attach the external PHY (rebind and GPIOZ_15
  reset-pulse recovery both failed on real hardware; see
  `evidence/candidate-9-stage-reboot.txt`).
- Candidate-9 (`256cf58aec49c57c288a6ab413410080bcc8aee58a4fd9f43636d7500a383b2b`,
  deployed) replaces post-unlock kexec with stage-and-reboot: the interactive
  bootstrap writes `/bootstrap/reboot.key` and warm-reboots; the staged bootstrap
  boot consumes it without touching Ethernet and kexecs the normal kernel from a
  firmware-fresh PHY state. Offline tests 16/16 (`test_unlock.py`, `test_stage.py`,
  `test_eth_recover.py`).
- Guest safety net `hc4-eth-recover` v6 (sha256 `b90de1d8e72a74b187d201caacf83824c5775210f42257217f8fc0e4455fe4ce`):
  verified sysfs driver names (`meson8b-dwmac`, `g12a-mdio_mux`), runtime device
  discovery, always-on topology dump to `/bootstrap/eth-recover.log`, one rebind
  attempt plus one PHY-reset attempt, success judged by PHY appearance on the
  child MDIO bus.
- Deployment writers are UUID-guarded per partition and keep before/after hashes
  under `evidence/lan-deploy-N/`. Rollback = copy `uInitrd.before` back to
  `/mnt/sdg1/uInitrd` and `/mnt/sdg1/boot/uInitrd` after re-identifying p1.
