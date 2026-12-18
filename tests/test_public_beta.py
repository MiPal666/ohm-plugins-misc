"""Run packaging guards against isolated fixtures; never touch system OHM."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACKAGING = ROOT / 'packaging/public-beta'
STOCK = b'test stock library\n'
PATCH = b'test patched library\n'
STOCK_SHA = 'a23c26de00dd7eee34d71df79e669e41c79809f4fbc88fa4335fbbc68fda878f'
PATCH_SHA = '919d91e09354b70db8e2ab770ffb72a6f140c8944d4c52eede0ea049afb439b0'


class PublicBetaGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='felis-rpm-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.active = self.root / 'active.so'
        self.payload = self.root / 'payload.so'
        self.state = self.root / 'state'
        self.version_state = self.state / '1.13.0-1.13.1.jolla'
        self.backup = self.version_state / 'libohm_accessories.so.original'
        self.release = self.root / 'os-release'
        self.active.write_bytes(STOCK)
        self.payload.write_bytes(PATCH)
        self.release.write_text('ID=sailfishos\nVERSION_ID=5.2.0.23\n')
        bindir = self.root / 'bin'
        bindir.mkdir()
        mocks = {
            'uname': '#!/bin/sh\nprintf "%s\\n" "${TEST_ARCH:-aarch64}"\n',
            'rpm': '#!/bin/sh\nprintf "%s" "${TEST_NATIVE:-1.13.0-1.13.1.jolla}"\n',
            'systemctl': '#!/bin/sh\n[ "${TEST_RESTART_FAIL:-0}" != 1 ]\n',
            'install': '#!/usr/bin/python3\nimport os,sys\na=sys.argv[1:]; out=[]\nwhile a:\n x=a.pop(0)\n if x in ("-o","-g"): a.pop(0)\n else: out.append(x)\nos.execv("/usr/bin/install",["install"]+out)\n',
        }
        for name, content in mocks.items():
            p = bindir / name
            p.write_text(content)
            p.chmod(0o755)
        self.env = dict(os.environ, PATH=f'{bindir}:/usr/bin:/bin')
        helper = (PACKAGING / 'felis-ohm-control.sh').read_text()
        spec = (PACKAGING / 'felis-ohm-a2dp-fix.spec').read_text()
        pre = spec.split('\n%pre\n', 1)[1].split('\n%post\n', 1)[0].replace('%%', '%')
        replacements = {
            '/etc/os-release': str(self.release),
            '/usr/lib64/ohm/libohm_accessories.so': str(self.active),
            '/usr/share/felis-ohm-a2dp-fix/libohm_accessories.so': str(self.payload),
            '/var/lib/felis-ohm-a2dp-fix': str(self.state),
            STOCK_SHA: hashlib.sha256(STOCK).hexdigest(),
            PATCH_SHA: hashlib.sha256(PATCH).hexdigest(),
        }
        for old, new in replacements.items():
            helper = helper.replace(old, new)
            pre = pre.replace(old, new)
        self.helper = self.root / 'helper.sh'
        self.pre = self.root / 'pre.sh'
        self.helper.write_text(helper)
        self.pre.write_text(pre)

    def run_script(self, script, arg, ok=True):
        result = subprocess.run(['sh', str(script), arg], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def test_install_restore_supported_release(self):
        for version in ('5.2.0.23',):
            with self.subTest(version=version):
                self.release.write_text(f'ID=sailfishos\nVERSION_ID={version}\n')
                self.run_script(self.pre, '1')
                self.run_script(self.helper, 'activate')
                self.assertEqual(self.active.read_bytes(), PATCH)
                self.assertEqual(self.backup.read_bytes(), STOCK)
                self.run_script(self.helper, 'restore')
                self.assertEqual(self.active.read_bytes(), STOCK)
                self.assertEqual(self.backup.read_bytes(), STOCK)

    def test_unsupported_os_rejected_for_install_and_restore(self):
        for release in ('ID=sailfishos\nVERSION_ID=5.2.0.20\n', 'ID=sailfishos\nVERSION_ID=5.2.0.22\n', 'ID=sailfishos\nVERSION_ID=5.2.0.24\n', 'ID=other\nVERSION_ID=5.2.0.23\n'):
            self.release.write_text(release)
            self.run_script(self.pre, '1', ok=False)
            self.run_script(self.helper, 'activate', ok=False)
            self.run_script(self.helper, 'restore', ok=False)
            self.assertEqual(self.active.read_bytes(), STOCK)

    def test_wrong_arch_rejected(self):
        self.env['TEST_ARCH'] = 'x86_64'
        self.run_script(self.pre, '1', ok=False)
        self.run_script(self.helper, 'activate', ok=False)

    def test_wrong_native_package_rejected(self):
        self.env['TEST_NATIVE'] = '1.12.0-1'
        self.run_script(self.pre, '1', ok=False)
        self.run_script(self.helper, 'activate', ok=False)
        self.run_script(self.helper, 'restore', ok=False)

    def test_upgrade_rejected(self):
        self.run_script(self.pre, '2', ok=False)

    def test_modified_active_rejected(self):
        self.active.write_bytes(b'unknown library')
        self.run_script(self.pre, '1', ok=False)
        self.run_script(self.helper, 'activate', ok=False)
        self.assertEqual(self.active.read_bytes(), b'unknown library')

    def test_symlink_active_rejected(self):
        self.active.unlink()
        self.active.symlink_to(self.payload)
        self.run_script(self.pre, '1', ok=False)
        self.run_script(self.helper, 'activate', ok=False)

    def test_corrupt_backup_rejected(self):
        self.version_state.mkdir(parents=True)
        self.backup.write_bytes(b'bad backup')
        self.run_script(self.pre, '1', ok=False)
        self.run_script(self.helper, 'activate', ok=False)
        self.assertEqual(self.active.read_bytes(), STOCK)

    def test_corrupt_payload_rejected(self):
        self.payload.write_bytes(b'bad payload')
        self.run_script(self.helper, 'activate', ok=False)
        self.assertEqual(self.active.read_bytes(), STOCK)

    def test_restart_failure_restores_stock(self):
        self.env['TEST_RESTART_FAIL'] = '1'
        self.run_script(self.helper, 'activate', ok=False)
        self.assertEqual(self.active.read_bytes(), STOCK)
        self.assertEqual(self.backup.read_bytes(), STOCK)

    def test_restore_does_not_overwrite_unknown_library(self):
        self.run_script(self.helper, 'activate')
        self.active.write_bytes(b'new vendor library')
        self.run_script(self.helper, 'restore', ok=False)
        self.assertEqual(self.active.read_bytes(), b'new vendor library')

    def test_restore_refuses_corrupt_backup(self):
        self.run_script(self.helper, 'activate')
        self.backup.write_bytes(b'bad backup')
        self.run_script(self.helper, 'restore', ok=False)
        self.assertEqual(self.active.read_bytes(), PATCH)


    def test_legacy_backup_preserved(self):
        self.state.mkdir()
        legacy = self.state / 'libohm_accessories.so.original'
        legacy.write_bytes(b'old stock bytes')
        self.run_script(self.pre, '1')
        self.run_script(self.helper, 'activate')
        self.run_script(self.helper, 'restore')
        self.assertEqual(legacy.read_bytes(), b'old stock bytes')
        self.assertEqual(self.backup.read_bytes(), STOCK)

    def test_dangling_backup_symlink_rejected(self):
        self.version_state.mkdir(parents=True)
        self.backup.symlink_to(self.root / 'missing')
        self.run_script(self.pre, '1', ok=False)
        self.run_script(self.helper, 'activate', ok=False)
        self.assertEqual(self.active.read_bytes(), STOCK)
        self.assertTrue(self.backup.is_symlink())

    def test_symlink_backup_directory_rejected(self):
        self.state.mkdir()
        other = self.root / 'other'
        other.mkdir()
        self.version_state.symlink_to(other, target_is_directory=True)
        self.run_script(self.pre, '1', ok=False)
        self.run_script(self.helper, 'activate', ok=False)
        self.assertEqual(self.active.read_bytes(), STOCK)
        self.assertEqual(list(other.iterdir()), [])

    def test_symlink_state_root_rejected(self):
        other = self.root / 'other'
        other.mkdir()
        self.state.symlink_to(other, target_is_directory=True)
        self.run_script(self.pre, '1', ok=False)
        self.run_script(self.helper, 'activate', ok=False)
        self.assertEqual(self.active.read_bytes(), STOCK)
        self.assertEqual(list(other.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
