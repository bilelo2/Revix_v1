import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legacy.security.store import password_hash, password_matches

class PasswordPolicyTests(unittest.TestCase):
    def test_four_characters_accepted(self):
        self.assertTrue(password_matches('1234', password_hash('1234')))
    def test_three_characters_rejected(self):
        with self.assertRaisesRegex(ValueError, '4 e 256'):
            password_hash('123')
    def test_maximum_length(self):
        self.assertTrue(password_matches('x'*256, password_hash('x'*256)))
        with self.assertRaises(ValueError):
            password_hash('x'*257)
