"""Unit tests for pure logic. No Telegram login, no network, no secrets."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from userbot.config import load_config, parse_env_file, parse_sudo_ids  # noqa: E402
from userbot.core_logic import get_version, is_authorized, love_percent, safe_calc  # noqa: E402
from userbot.db import Database  # noqa: E402
from userbot.errors import redact  # noqa: E402


class TestConfig(unittest.TestCase):
    def test_parse_sudo_ids(self):
        self.assertEqual(parse_sudo_ids("111, 222 333"), {111, 222, 333})
        self.assertEqual(parse_sudo_ids(""), set())
        self.assertEqual(parse_sudo_ids(None), set())
        self.assertEqual(parse_sudo_ids("abc,42"), {42})

    def test_env_file_parsing(self):
        with tempfile.NamedTemporaryFile("w", suffix=".env", delete=False) as f:
            f.write("# comment\nAPI_ID=999\nPREFIX=!\nSUDO_IDS=1,2\nEMPTY=\n")
            path = f.name
        try:
            values = parse_env_file(path)
            self.assertEqual(values["API_ID"], "999")
            cfg = load_config(path)
            self.assertEqual(cfg.api_id, 999)
            self.assertEqual(cfg.prefix, "!")
            self.assertEqual(cfg.sudo_ids, {1, 2})
            self.assertFalse(cfg.auto_update_install)  # never on by default
        finally:
            os.unlink(path)


class TestSudo(unittest.TestCase):
    def test_authorized(self):
        sudo = {111}
        self.assertTrue(is_authorized(outgoing=True, sender_id=999, sudo_ids=sudo))
        self.assertTrue(is_authorized(outgoing=False, sender_id=111, sudo_ids=sudo))
        self.assertFalse(is_authorized(outgoing=False, sender_id=222, sudo_ids=sudo))
        self.assertFalse(is_authorized(outgoing=False, sender_id=None, sudo_ids=sudo))


class TestLove(unittest.TestCase):
    def test_dc_sarah_always_100(self):
        self.assertEqual(love_percent("Dc", "Sarah"), 100)
        self.assertEqual(love_percent("sarah", "dc"), 100)
        self.assertEqual(love_percent("Debjyoti", "Sarah"), 100)

    def test_other_pairs_stable(self):
        self.assertEqual(love_percent("A", "B"), love_percent("B", "A"))
        self.assertTrue(0 <= love_percent("X", "Y") <= 100)


class TestCalc(unittest.TestCase):
    def test_basic_maths(self):
        self.assertEqual(safe_calc("2*(3+4)"), 14)
        self.assertEqual(safe_calc("10/4"), 2.5)
        self.assertEqual(safe_calc("-3+2**3"), 5)

    def test_rejects_code(self):
        for bad in ["__import__('os')", "open('x')", "a+1", "1;2", "[1][0]",
                    "().__class__", "9**99"]:
            with self.assertRaises(ValueError, msg=bad):
                safe_calc(bad)

    def test_division_by_zero(self):
        with self.assertRaises(ValueError):
            safe_calc("1/0")


class TestRedaction(unittest.TestCase):
    def test_redacts_secrets(self):
        secret = "super-secret-session-value"
        text = f"failed with {secret} and token 123456789:AAEabcdefghijklmnopqrstuvwxyz012345"
        out = redact(text, [secret])
        self.assertNotIn(secret, out)
        self.assertNotIn("AAEabcdefghijklmnopqrstuvwxyz012345", out)

    def test_redacts_hash_and_phone(self):
        out = redact("hash " + "a" * 32 + " phone +91 98765 43210")
        self.assertNotIn("a" * 32, out)
        self.assertNotIn("98765", out)


class TestDatabase(unittest.TestCase):
    def test_afk_and_pm_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(os.path.join(tmp, "test.db"))
            self.assertIsNone(db.get_afk())
            db.set_afk("sleeping")
            self.assertEqual(db.get_afk()[0], "sleeping")
            self.assertTrue(db.clear_afk())

            self.assertFalse(db.is_approved(42))
            db.approve(42)
            self.assertTrue(db.is_approved(42))
            db.disapprove(42)
            self.assertFalse(db.is_approved(42))

            self.assertEqual(db.record_error("abc123", ".ban", "ValueError: x"), 1)
            self.assertEqual(db.record_error("abc123", ".ban", "ValueError: x"), 2)
            rows = db.recent_errors()
            self.assertEqual(rows[0][3], 2)


class TestVersion(unittest.TestCase):
    def test_version_file(self):
        self.assertRegex(get_version(), r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
