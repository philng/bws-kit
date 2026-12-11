"""Offline tests for scripts/check_public_safe.py."""
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import check_public_safe as c  # noqa: E402


class Guard(unittest.TestCase):
    def test_placeholders_pass(self):
        self.assertEqual(c.problems_in("README.md", 'MAC aa:bb:cc:00:11:22, password = "<PASSWORD>"', None), [])

    def test_catches_secrets_and_macs(self):
        # Built at run time so this file doesn't trip the guard itself.
        token = "0." + "-".join(["11111111", "2222", "3333", "4444", "555555555555"]) + "." + "a" * 22
        mac = ":".join(["12", "34", "56", "78", "9a", "bc"])
        text = f'x = "{token}"\nmac {mac}\nsecret GOCSPX-' + "a" * 24 + "\n"
        self.assertEqual(len(c.problems_in("f", text, None)), 3)

    def test_private_names(self):
        rx = re.compile(r"(?<![A-Za-z0-9])(MyNet)(?![A-Za-z0-9])", re.I)
        self.assertEqual(len(c.problems_in("f", "ssid mynet here", rx)), 1)
        self.assertEqual(c.problems_in("wordlists/x.txt", "mynet", rx), [])

    def test_forbidden_files(self):
        for f in (".env", "x/bws.env", "a.tfstate", "rclone.conf", ".public-safe-names"):
            self.assertTrue(c.FORBIDDEN_FILES.search(f), f)
        self.assertFalse(c.FORBIDDEN_FILES.search(".env.example"))
        self.assertTrue(c.FORBIDDEN_FILES.search(".env.local"))


if __name__ == "__main__":
    unittest.main()
