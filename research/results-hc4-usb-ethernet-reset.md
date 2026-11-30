# Results: HC4 Ethernet/USB reset & kexec handoff (Camoufox web research, 2026-11-30)

Method: headless Camoufox REST backend (same browser as the camofox MCP; the MCP tool
objects were not registered in the parent session, so the REST server on 127.0.0.1:8788
was driven directly). All quotes checked live on 2026-11-30.

## Verified findings (primary sources)

### V1 — The recovery script used the wrong sysfs driver names. THE ORIGINAL NAMES WERE RIGHT.
- `drivers/net/mdio/mdio-mux-meson-g12a.c` (v6.18, Elixir):
  `static struct platform_driver g12a_mdio_mux_driver = { ... .driver = { .name = "g12a-mdio_mux", ...`
  → sysfs dir is `/sys/bus/platform/drivers/g12a-mdio_mux`.
  URL: https://elixir.bootlin.com/linux/v6.18/source/drivers/net/mdio/mdio-mux-meson-g12a.c  [verified]
- `drivers/net/ethernet/stmicro/stmmac/dwmac-meson8b.c` (v6.18, Elixir):
  `static struct platform_driver meson8b_dwmac_driver = { ... .name = "meson8b-dwmac", ...`
  → sysfs dir is `/sys/bus/platform/drivers/meson8b-dwmac`.
  URL: https://elixir.bootlin.com/linux/v6.18/source/drivers/net/ethernet/stmicro/stmmac/dwmac-meson8b.c  [verified]
- The module *file* names (`dwmac-meson8b.ko`, built `mdio-mux-meson-g12a` builtin) are NOT
  the sysfs platform-driver directory names. The "driver-name fix" deployed as
  `c4b28c96…/3ab0d5cf…/7ce8bb0f…` therefore looked up directories that cannot exist,
  which is exactly the persistent `driver resolution failed` card-log line.
  Implication: every hardware retest since that change tested a script that could not run.

### V2 — Failure-message mechanics
- `drivers/net/mdio/of_mdio.c` (v6.18): `of_mdiobus_register_device()` returning -ENODEV
  triggers `dev_err("MDIO device at address %d is missing.")` and the bus register CONTINUES.
  So the mux itself binds fine; only the PHY device is never created, hence later
  `cannot attach to PHY (-ENODEV)` when stmmac opens.  [verified]
  URL: https://elixir.bootlin.com/linux/v6.18/source/drivers/net/mdio/of_mdio.c
- `drivers/net/phy/phy_device.c` (v6.18): `genphy_suspend()` = `phy_set_bits(MII_BMCR, BMCR_PDOWN)`;
  `phy_detach()` suspends when `mdio_bus_phy_may_suspend()`. So any interface
  close/detach/unload in the first kernel sets the Realtek PDOWN bit.  [verified]

### V3 — What the board evidence rules in/out (from /mnt/sdg1/eth-recover.log + ledgers)
- Bootstrap kernel booted via the FIRMWARE chain brings Ethernet up fine (hardware-proven
  SSH unlock at 192.168.101.20). Normal kernel booted via FIRMWARE chain (original card)
  works fine. Only the SECOND kernel via kexec fails. [hardware-verified]
- Candidate-7 (unloaded eth drivers before kexec ⇒ phy_detach ⇒ BMCR_PDOWN set): failed.
- Candidate-8 (kept drivers+link alive through kexec ⇒ no suspend call): also failed.
  ⇒ A software-side-only theory (PHY suspend) does NOT explain candidate-8. The residual
  cause is some hardware state the kexec handoff does not reset (reset line, mux/ETH-PLL
  register state, or MDIO pad state). Exact register unknown; NOT resolvable by reading
  code — needs runtime capture on the board.

## Research leads (secondary, not independently confirmed)
- Google AI summary + forum fragments (Level1Techs, lists.infradead.org) echo: after kexec,
  PHY may sit in reset/abnormal state (reset lines, clocks, regulators, PHY registers)
  differing from cold boot; reset-gpio placement matters. [likely/inferred — treat as lead only]
- "Odroid kernel cannot kexec mainline kernel" reported by users (Level1Techs thread, 2024).
  [anecdotal]

## Architectural fact from the pinned source tree (decisive)
- The pinned source-built U-Boot (`hc4-build/src/u-boot`, v2026.07, `ece349ad`):
  `cmd/` contains NO cryptsetup command (`grep -r cryptsetup cmd/ lib/` → nothing;
  `# CONFIG_CRYPTSETUP` absent from both build configs).
  ⇒ U-Boot-level LUKS unlock is NOT available in our firmware. The bootstrap-Linux
  unlocker design is therefore correct and must stay. [verified locally]

## Recommended design change (answers "maybe another method than kexec")
Kexec is only *provably* safe when the booting kernel's peripherals were never touched.
- Session 1 (cold boot): bootstrap uses Ethernet for SSH unlock ⇒ peripherals touched ⇒
  after unlock, stage key to bootstrap partition and do a REAL reboot (firmware re-init)
  instead of kexec. Firmware reboot is hardware-proven healthy (unlock itself worked).
- Session 2 (staged key): bootstrap must NOT load/bring up dwmac at all (it is a MODULE,
  `CONFIG_DWMAC_MESON=m` — the initramfs simply doesn't load it) ⇒ PHY state stays
  firmware-fresh ⇒ kexec the normal kernel; its probe then sees a clean PHY.
  This is a testable hypothesis; if session-2 kexec still fails, the guest-side
  recovery service (fixed, below) is the fallback.

## Fixed recovery plan (guest fallback), all names verified in V1
Correct sequence, derived from driver-model dependencies:
1. capture diagnostics to /bootstrap BEFORE touching anything;
2. unbind mux, then dwmac (children first);
3. pulse PHY reset GPIO (GPIOZ_15, per DT `reset-gpios <&gpio 15 0x07>`,
   `reset-assert-us=<10000>`, `reset-deassert-us=<80000>`) via legacy sysfs export of the
   periphs gpiochip (of_node `pinctrl@40`), logging the chosen chip/number;
4. rebind dwmac (provides parent mdio0), then mux (probe re-scans; PHY must answer now);
5. success ONLY if a PHY device appears on the child mdio bus
   (`/sys/bus/mdio_bus/devices/*:00`), not by dmesg counting;
6. one attempt only per boot, full post-mortem either way.

## Open questions requiring board evidence
- Actual `/sys` topology on the failed board (driver dirs, gpiochip base/label,
  mdio_bus device list) — the new diagnostic dump answers this on the next boot,
  passively, before any action.
- Whether GPIOZ_15 pulse revives the PHY (the candidate-8 failure means it may not;
  the mux/PLL-register alternative remains possible).

## Sources
- https://elixir.bootlin.com/linux/v6.18/source/drivers/net/mdio/mdio-mux-meson-g12a.c
- https://elixir.bootlin.com/linux/v6.18/source/drivers/net/ethernet/stmicro/stmmac/dwmac-meson8b.c
- https://elixir.bootlin.com/linux/v6.18/source/drivers/net/mdio/of_mdio.c
- https://elixir.bootlin.com/linux/v6.18/source/drivers/net/phy/phy_device.c
- https://www.google.com/search?q=%22cannot+attach+to+PHY%22+kexec+OR+%22MDIO+device+at+address%22
- https://www.google.com/search?q=odroid+hc4+kexec+ethernet+OR+%22attach+to+PHY%22+armbian
- Local pinned trees: /home/adeliktas/hc4-build/src/u-boot (v2026.07), card DTB
  /mnt/sdg2/dtb-6.18.44-current-meson64/amlogic/meson-sm1-odroid-hc4.dtb (read-only)
Accessed 2026-11-30, all quotes captured via headless Camofox.
