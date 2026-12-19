import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from cl_rut_validation_claim_audit.audit import audit, claims, evidence, prose


class AuditTests(unittest.TestCase):
    def test_claims(self):
        for subject in ('Chilean RUT', 'Chile RUT', 'Rol Único Tributario', 'Chilean national tax number', 'CL RUT'):
            with self.subTest(subject=subject):
                self.assertEqual(claims('We validate ' + subject), (True, False))
                self.assertEqual(claims(subject + ' is verified'), (True, False))
                self.assertEqual(claims('We do not check ' + subject), (False, True))
        for text in ('We validate RUT', 'We validate a number', 'Chilean RUT support'):
            self.assertEqual(claims(text), (False, False))
        self.assertEqual(claims(prose('```\nvalidate CL RUT\n```\n~~~\ncheck Chile RUT\n~~~')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.cl.rut\nstdnum.cl.rut.validate(x)', 'import stdnum.cl.rut as c\nc.is_valid(x)', 'from stdnum.cl import rut\nrut.validate(x)', 'from stdnum.cl import rut as c\nc.validate(x)', 'from stdnum.cl.rut import validate as v\nv(x)', 'validate_cl_rut(x)', 'is_valid_cl_rut(x)', 'check_cl_rut(x)', 'verify_cl_rut(x)', 'validate_chilean_rut(x)', 'validate_chile_rut(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.cl.rut import validate\nvalidate = other\nvalidate(x)', 'from stdnum.cl import rut as c\nc = other\nc.validate(x)', 'import stdnum.ch.vat\nstdnum.ch.vat.validate(x)', 'import stdnum.ch.uid as c\nc.validate(x)', 'import stdnum.cn.uscc as c\nc.validate(x)', 'from stdnum.ch.vat import validate as validate_cl_rut\nvalidate_cl_rut(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate Chilean RUT.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.cl.rut import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'cl_rut_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-cl-rut-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'README.md').write_text('It does not validate Chilean RUT.\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            (root / 'app.py').write_text('from stdnum.cl.rut import is_valid\nis_valid(x)\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-cl-rut-validation-claim-false')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'HIGH')
            (root / 'README.md').write_text('We check CL RUT.\n')
            self.assertFalse(audit(root)['findings'])
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(subprocess.run(cmd[:-1] + [str(root / 'missing')], env=env, capture_output=True).returncode, 1)

    def test_self_audit_and_version(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONDONTWRITEBYTECODE='1')
        result = subprocess.run([sys.executable, '-m', 'cl_rut_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_interface(self):
        from stdnum.cl import rut as m
        for name in ('validate', 'is_valid', 'compact', 'format', 'calc_check_digit'):
            self.assertTrue(callable(getattr(m, name)))
        for name in ('calc_check_digits', 'checksum', 'info', 'split', 'mask'):
            self.assertFalse(hasattr(m, name))

    def test_valid_compact_and_format(self):
        from stdnum.cl import rut as m
        cases = {'76086428-5': '760864285', '76.086.428-5': '760864285', 'CL 12531909-2': '125319092', 'cl12531909-2': '125319092', '12.531.909-2': '125319092', '12 531 909 2': '125319092', '12–531–909–2': '125319092', '12—531—909—2': '125319092', '１２５３１９０９-２': '125319092', '1234567-4': '12345674', '1000005-K': '1000005K', '1000005-k': '1000005K', '00000000-0': '000000000', '0000000-0': '00000000'}
        for value, expected in cases.items():
            with self.subTest(value=value):
                self.assertEqual(m.validate(value), expected)
                self.assertTrue(m.is_valid(value))
        for value, expected in (('abc', 'ABC'), ('', ''), ('12/3', '12/3'), ('12_3', '12_3'), ('12=3', '12=3'), ('12\\3', '12\\3')):
            self.assertEqual(m.compact(value), expected)
        for value, expected in (('125319092', '12.531.909-2'), ('12345674', '1.234.567-4'), ('abc', '..AB-C'), ('123', '..12-3'), ('125319093', '12.531.909-3')):
            self.assertEqual(m.format(value), expected)
        with self.assertRaises(IndexError):
            m.format('')
        for value, expected in (('76086428', '5'), ('12531909', '2'), ('1234567', '4'), ('1000005', 'K'), ('', '0')):
            self.assertEqual(m.calc_check_digit(value), expected)
        with self.assertRaises(ValueError):
            m.calc_check_digit('abc')

    def test_errors(self):
        from stdnum.cl import rut as m
        from stdnum.exceptions import InvalidChecksum, InvalidFormat, InvalidLength
        cases = ((InvalidChecksum, ('12531909-3', '12531909-K')), (InvalidFormat, ('76086A28-5', 'abcdefghi')), (InvalidLength, ('', '12345-6', '123456-7', '123456789-0', '12/531/909/2', '12_531_909_2', '12=531=909=2', '12\\531\\909\\2')))
        for exc, values in cases:
            for value in values:
                with self.subTest(value=value):
                    with self.assertRaises(exc):
                        m.validate(value)
                    self.assertFalse(m.is_valid(value))
