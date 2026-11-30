from pathlib import Path
import os
import subprocess
import tempfile
import unittest

HERE = Path(__file__).parent


class RebootStaging(unittest.TestCase):
    def case(self, action, hostname='odroidhc4', mounted=True):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d/'early').mkdir()
            (d/'secret').write_text('disposable secret')
            (d/'bin').mkdir()
            for name, body in {
                'hostname': f'echo {hostname}',
                'findmnt': f'echo {"bootstrap-test" if mounted else "wrong-filesystem"}',
                'sync': 'exit 0',
            }.items():
                p = d/'bin'/name
                p.write_text('#!/bin/sh\n'+body+'\n')
                p.chmod(0o700)
            (d/'config').write_text(
                f"BOOTSTRAP_UUID=bootstrap-test\nEARLY='{d}/early'\nSOURCE='{d}/secret'\n")
            source = (HERE/'hc4-reboot-key').read_text().replace(
                '/etc/hc4-unlock/config', str(d/'config'))
            script = d/'script'
            script.write_text(source)
            env = dict(os.environ, PATH=f'{d}/bin:'+os.environ['PATH'])
            r = subprocess.run(['sh', str(script), action], env=env, capture_output=True, timeout=5)
            stage = d/'early/reboot.key'
            return r.returncode, stage.read_bytes() if stage.exists() else None, stage.stat().st_mode & 0o777 if stage.exists() else None

    def test_stage_preserves_bytes_and_mode(self):
        self.assertEqual(self.case('stage'), (0, b'disposable secret', 0o600))

    def test_poweroff_action_never_stages(self):
        self.assertNotEqual(self.case('poweroff')[0], 0)
        self.assertIsNone(self.case('poweroff')[1])

    def test_wrong_host_rejected(self):
        self.assertEqual(self.case('stage', hostname='adelpc')[0], 99)

    def case_jobs(self, jobs_out):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d/'early').mkdir()
            (d/'secret').write_text('disposable secret')
            (d/'bin').mkdir()
            for name, body in {
                'hostname': 'echo odroidhc4',
                'findmnt': 'echo bootstrap-test',
                'sync': 'exit 0',
                'systemctl': f'echo "{jobs_out}"',
            }.items():
                p = d/'bin'/name
                p.write_text('#!/bin/sh\n'+body+'\n')
                p.chmod(0o700)
            (d/'config').write_text(
                f"BOOTSTRAP_UUID=bootstrap-test\nEARLY='{d}/early'\nSOURCE='{d}/secret'\n")
            source = (HERE/'hc4-reboot-key').read_text().replace(
                '/etc/hc4-unlock/config', str(d/'config'))
            script = d/'script'
            script.write_text(source)
            script.chmod(0o700)
            r = subprocess.run([str(script), 'stage-if-reboot'],
                               env=dict(os.environ, PATH=f"{d}/bin:"+os.environ['PATH']),
                               capture_output=True, timeout=5)
            staged = (d/'early'/'reboot.key').exists()
            return r.returncode, staged

    def test_stage_if_reboot_arms_on_reboot(self):
        rc, staged = self.case_jobs('reboot.target start wait')
        self.assertEqual((rc, staged), (0, True))

    def test_stage_if_reboot_arms_on_kexec(self):
        rc, staged = self.case_jobs('kexec.target start wait')
        self.assertEqual((rc, staged), (0, True))

    def test_stage_if_reboot_skips_poweroff(self):
        rc, staged = self.case_jobs('poweroff.target start wait')
        self.assertEqual((rc, staged), (0, False))

    def test_stage_if_reboot_skips_plain_restart(self):
        rc, staged = self.case_jobs('')
        self.assertEqual((rc, staged), (0, False))

    def test_wrong_mount_rejected(self):
        result = self.case('stage', mounted=False)
        self.assertNotEqual(result[0], 0)
        self.assertIsNone(result[1])

    def test_cleanup_idempotent(self):
        self.assertEqual(self.case('clear'), (0, None, None))


if __name__ == '__main__':
    unittest.main()
