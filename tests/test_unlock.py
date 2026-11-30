from pathlib import Path
import os
import subprocess
import tempfile
import unittest

HERE = Path(__file__).parent


class UnlockLifecycle(unittest.TestCase):
    def run_case(self, stage=None, remote=False):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            stagepath, ram = d / 'reboot.key', d / 'ram.key'
            if stage is not None:
                stagepath.write_text(stage)
            crypt = d / 'cryptsetup'
            crypt.write_text('#!/bin/sh\n[ ! -e "$STAGE" ] || exit 90\n'
                             '[ "$(cat "$RAM")" = correct ]\n')
            crypt.chmod(0o700)
            sync = d / 'sync'
            sync.write_text('#!/bin/sh\nexit 0\n')
            sync.chmod(0o700)
            remote_def = (
                "remote_unlock() { printf correct > \"$RAM\"; "
                "echo remote >> \"$EVENTS\"; }\n" if remote else '')
            command = f'''. '{HERE / 'unlock-functions'}'
{remote_def}ask_secret() {{ printf correct > "$RAM"; echo manual >> "$EVENTS"; }}
unlock_boot fake_device hc4_boot || exit 95
echo "mode=$UNLOCK_MODE" >> "$EVENTS"
if [ "$UNLOCK_MODE" = interactive ]; then
    stage_and_reboot; echo "stage_rc=$?" >> "$EVENTS"
fi
'''
            env = dict(os.environ, PATH=f'{d}:' + os.environ['PATH'],
                       STAGE=str(stagepath), RAM=str(ram), EVENTS=str(d/'events'))
            result = subprocess.run(['sh', '-c', command], env=env,
                                    capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            # Capture everything before the temp dir is removed.
            return {
                'events': (d/'events').read_text() if (d/'events').exists() else '',
                'ram': ram.read_text() if ram.exists() else None,
                'stage': stagepath.read_text() if stagepath.exists() else None,
            }

    def test_correct_stage_consumed_silently(self):
        r = self.run_case('correct')
        self.assertEqual(r['events'], 'mode=staged\n')
        self.assertIsNone(r['ram'], 'staged path must wipe RAM copy')
        self.assertIsNone(r['stage'])

    def test_wrong_stage_consumed_then_manual_then_staged(self):
        r = self.run_case('wrong')
        self.assertEqual(r['events'], 'manual\nmode=interactive\nstage_rc=0\n')
        self.assertIsNone(r['ram'], 'staging must wipe RAM copy')
        self.assertEqual(r['stage'], 'correct')

    def test_missing_stage_prompts_and_stages(self):
        r = self.run_case()
        self.assertEqual(r['events'], 'manual\nmode=interactive\nstage_rc=0\n')
        self.assertEqual(r['stage'], 'correct')

    def test_empty_stage_prompts(self):
        r = self.run_case('')
        self.assertEqual(r['events'], 'manual\nmode=interactive\nstage_rc=0\n')

    def test_remote_unlock_is_interactive_and_staged(self):
        r = self.run_case(remote=True)
        self.assertEqual(r['events'], 'remote\nmode=interactive\nstage_rc=0\n')
        self.assertEqual(r['stage'], 'correct')

    def test_stage_and_reboot_refuses_empty_ram(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            command = f'''. '{HERE / 'unlock-functions'}'
stage_and_reboot
'''
            env = dict(os.environ, STAGE=str(d/'reboot.key'),
                       RAM=str(d/'missing.key'))
            result = subprocess.run(['sh', '-c', command], env=env,
                                    capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 1)
            self.assertFalse((d/'reboot.key').exists())


if __name__ == '__main__':
    unittest.main()
