from pathlib import Path
import os
import subprocess
import tempfile
import unittest

HERE = Path(__file__).parent
SCRIPT = HERE / 'hc4-eth-recover'

DWMAC_DRV = 'meson8b-dwmac'
MUX_DRV = 'g12a-mdio_mux'
MUX_PLATFORM = 'ff600000.bus:mdio-multiplexer@4c000'  # real prefixed sysfs name


class EthRecover(unittest.TestCase):
    def build_fake_sysfs(self, root: Path):
        s = root / 'sys'
        (s / 'class/net/end0').mkdir(parents=True)
        chip = s / 'class/gpio/gpiochip512'
        (chip / 'device').mkdir(parents=True)
        (s / 'of/pinctrl@40').mkdir(parents=True)
        (chip / 'device/of_node').symlink_to(s / 'of/pinctrl@40')
        (chip / 'label').write_text('periphs-pinctrl\n')
        (s / 'class/gpio/export').write_text('')
        (s / 'class/gpio/unexport').write_text('')
        gpio = s / 'class/gpio/gpio527'
        gpio.mkdir()
        (gpio / 'direction').write_text('in')
        (gpio / 'value').write_text('1')

        # Platform devices live under prefixed paths like the real board.
        dwmac = s / 'devices/platform/ff600000.bus/ff3f0000.ethernet'
        mux = s / 'devices/platform/ff600000.bus' / MUX_PLATFORM
        mux_node = s / 'of/mdio-multiplexer@4c000'
        mux_node.mkdir(parents=True)
        for drv, name, dev in [(DWMAC_DRV, 'ff3f0000.ethernet', dwmac),
                               (MUX_DRV, MUX_PLATFORM, mux)]:
            d = s / 'bus/platform/drivers' / drv
            d.mkdir(parents=True)
            (d / 'bind').write_text('')
            (d / 'unbind').write_text('')
            dev.mkdir(parents=True)
            (dev / 'driver').symlink_to(d)
            (dev / 'of_node').symlink_to(mux_node if drv == MUX_DRV
                                         else s / 'of/ethernet@ff3f0000')
            if drv == DWMAC_DRV:
                (s / 'of/ethernet@ff3f0000').mkdir()
            (d / name).symlink_to(dev)
            plink = s / 'bus/platform/devices' / name
            plink.parent.mkdir(parents=True, exist_ok=True)
            plink.symlink_to(dev)
        (s / 'bus/mdio_bus/devices').mkdir(parents=True)
        return s

    def run_main(self, root: Path, counts, phy_states):
        (root / 'counts.txt').write_text('\n'.join(map(str, counts)) + '\n')
        (root / 'phy-states.txt').write_text('\n'.join(map(str, phy_states)) + '\n')
        env = dict(os.environ, SYSFS=str(root / 'sys'),
                   HC4_ETH_RECOVER_NO_MAIN='1',
                   HC4_ETH_RECOVER_LOG=str(root / 'recover.log'))
        command = (
            f". '{SCRIPT}'\n"
            f"missing_count() {{ cat '{root}/counts.txt'; }}\n"
            f"phy_present() {{\n"
            f"  i=$(( $(cat '{root}/phy-cnt' 2>/dev/null || echo 0) + 1 ))\n"
            f"  echo $i > '{root}/phy-cnt'\n"
            f"  awk -v n=$i 'NR==n' '{root}/phy-states.txt' | grep -qx 1\n"
            f"}}\n"
            "unbind_one() { d=$(driver_dir \"$1\"); [ -e \"$d/$2\" ] || return 0;\n"
            "  echo \"$2\" > \"$d/unbind\"; rm -f \"$d/$2\"; }\n"
            f"main\n"
        )
        return subprocess.run(['sh', '-c', command], env=env,
                              capture_output=True, timeout=60)

    def assert_bound(self, root: Path, drv: str, bound: bool):
        d = root / 'sys/bus/platform/drivers' / drv / 'bind'
        self.assertEqual(d.read_text() != '', bound, drv)

    def test_resolves_prefixed_devices_from_driver_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            s = self.build_fake_sysfs(root)
            command = f""". '{{SCRIPT}}'
                discover_devices || exit 97
                test "$DWMAC_NAME" = ff3f0000.ethernet || exit 98
                test "$MUX_NAME" = '{MUX_PLATFORM}' || exit 99
            """.replace('{SCRIPT}', str(SCRIPT))
            env = dict(os.environ, SYSFS=str(s), HC4_ETH_RECOVER_NO_MAIN='1')
            r = subprocess.run(['sh', '-c', command], env=env,
                               capture_output=True, timeout=15)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_healthy_boot_takes_no_action(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.build_fake_sysfs(root)
            r = self.run_main(root, [0], [])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assert_bound(root, DWMAC_DRV, False)
            self.assert_bound(root, MUX_DRV, False)

    def test_missing_phy_recovered_by_rebind(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.build_fake_sysfs(root)
            r = self.run_main(root, [1], [1])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(b'Ethernet recovered by driver rebind', r.stderr)
            self.assert_bound(root, DWMAC_DRV, True)
            self.assert_bound(root, MUX_DRV, True)
            self.assertEqual((root / 'sys/class/gpio/export').read_text(), '',
                             'must not touch GPIO when rebind suffices')

    def test_rebind_insufficient_triggers_phy_reset(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            s = self.build_fake_sysfs(root)
            r = self.run_main(root, [1], [0, 1])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual((s / 'class/gpio/export').read_text().strip(), '527')
            self.assertEqual((s / 'class/gpio/gpio527/value').read_text().strip(), '1')
            self.assertEqual((s / 'class/gpio/unexport').read_text().strip(), '527')

    def test_all_recovery_attempts_fail_reports_error(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.build_fake_sysfs(root)
            r = self.run_main(root, [1], [0, 0])
            self.assertEqual(r.returncode, 1)
            self.assertIn(b'still failing', r.stderr)


if __name__ == '__main__':
    unittest.main()
