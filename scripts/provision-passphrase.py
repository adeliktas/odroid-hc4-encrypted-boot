#!/usr/bin/env python3
"""Collect an independent HC4 passphrase privately into root-only temporary storage."""
import getpass
import os
from pathlib import Path
import socket
import sys
import warnings

# Refuse getpass's echoed-input fallback if no private terminal is available.
warnings.simplefilter('error', getpass.GetPassWarning)

if socket.gethostname() != 'adelpc' or os.geteuid() != 0:
    raise SystemExit('Run on adelpc as root.')
path = Path(sys.argv[1] if len(sys.argv) > 1 else '/run/hc4-provision')
if path.exists():
    raise FileExistsError('Provisioning directory already exists; refusing to overwrite.')
first = getpass.getpass('New HC4 passphrase (not your PC password): ')
second = getpass.getpass('Repeat HC4 passphrase: ')
if not first or first != second or any(c in first for c in '\x00\r\n'):
    raise SystemExit('Empty, mismatched or unsupported passphrase; nothing saved.')
path.mkdir(mode=0o700)
fd = os.open(path / 'boot-passphrase', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'wb') as stream:
    stream.write(first.encode('utf-8'))
print('HC4 passphrase saved privately for provisioning. Do not reboot adelpc yet.')
