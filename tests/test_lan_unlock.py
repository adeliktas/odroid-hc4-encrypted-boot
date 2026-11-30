from pathlib import Path
import os
import subprocess
import tempfile
import unittest

HERE = Path(__file__).parent

class LanUnlock(unittest.TestCase):
    def test_command_rejects_shell_requests_before_reading_secret(self):
        r = subprocess.run(['sh', str(HERE/'hc4-ssh-unlock')],
                           env=dict(os.environ, SSH_ORIGINAL_COMMAND='sh'),
                           input=b'not-a-real-secret\n', capture_output=True, timeout=3)
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn(b'not-a-real-secret', r.stdout+r.stderr)

    def test_only_network_path_replaces_manual_prompt(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            command = f'''. '{HERE/'unlock-functions'}'
remote_unlock() {{ echo "$1 $2"; return 0; }}
ask_secret() {{ exit 88; }}
STAGE='{p}/absent'
unlock_boot expected-device hc4_boot
'''
            r=subprocess.run(['sh','-c',command],capture_output=True,timeout=3)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(r.stdout,b'expected-device hc4_boot\n')

    def test_shutdown_keeps_phy_awake_through_kexec(self):
        # phy_detach() suspends the PHY (BMCR power-down); a suspended RTL8211F
        # does not answer the second kernel's MDIO scan (-ENODEV at phy attach).
        s=(HERE/'lan-functions').read_text()
        stop=s.index('stop_unlock_network() {')
        body=s[stop:s.index('remote_unlock() {')]
        self.assertNotIn('ip link set', body)
        self.assertNotIn('modprobe -r', body)
        self.assertIn('ip addr del 192.168.101.20/24', body)
        self.assertNotIn('modprobe -r realtek dwmac-meson8b', s)

    def test_static_address_and_service_restrictions(self):
        s=(HERE/'lan-functions').read_text()
        for value in ['192.168.101.20/24','192.168.101.1','-s','-j','-k',
                      '-c /hc4/ssh-unlock','192.168.101.20:2222']:
            self.assertIn(value,s)
        self.assertNotIn('udhcpc',s)

if __name__=='__main__':
    unittest.main()
