import contextlib
import io
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).with_name('provision-passphrase.py')


class PrivateProvisioning(unittest.TestCase):
    def run_script(self, directory, answers):
        with patch('getpass.getpass', side_effect=answers), patch('os.geteuid', return_value=0), patch('socket.gethostname', return_value='adelpc'), patch('sys.argv', [str(SCRIPT), str(directory)]), contextlib.redirect_stdout(io.StringIO()):
            return runpy.run_path(str(SCRIPT), run_name='__main__')

    def test_exact_bytes_and_restricted_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / 'private'
            self.run_script(target, ['disposable test phrase', 'disposable test phrase'])
            self.assertEqual((target / 'boot-passphrase').read_bytes(), b'disposable test phrase')
            self.assertEqual(target.stat().st_mode & 0o777, 0o700)
            self.assertEqual((target / 'boot-passphrase').stat().st_mode & 0o777, 0o600)

    def test_mismatch_and_empty_never_store(self):
        for answers in [('', ''), ('first', 'different')]:
            with tempfile.TemporaryDirectory() as d:
                target = Path(d) / 'private'
                with self.assertRaises(SystemExit):
                    self.run_script(target, answers)
                self.assertFalse((target / 'boot-passphrase').exists())

    def test_existing_directory_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / 'private'
            target.mkdir()
            (target / 'boot-passphrase').write_bytes(b'keep')
            with self.assertRaises(FileExistsError):
                self.run_script(target, ['replacement', 'replacement'])
            self.assertEqual((target / 'boot-passphrase').read_bytes(), b'keep')


if __name__ == '__main__':
    unittest.main()
