"""Offline tests for bws-kit: a fake bws (tests/fakebin) stands in for Bitwarden."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLI = os.path.join(ROOT, "bws-kit")
loader = importlib.machinery.SourceFileLoader("bws_kit", CLI)
spec = importlib.util.spec_from_loader("bws_kit", loader)
kit = importlib.util.module_from_spec(spec)
loader.exec_module(kit)

P1 = "11111111-1111-1111-1111-111111111111"
P2 = "22222222-2222-2222-2222-222222222222"


class FakeBitwarden(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state.json")
        self.save({"token": "tok", "projects": [{"id": P1, "name": "one"}, {"id": P2, "name": "two"}],
                   "secrets": [{"id": "s1", "key": "A", "value": "a1", "projectId": P1},
                               {"id": "s2", "key": "B", "value": "b2", "projectId": P2}]})
        self.env = {"PATH": os.path.join(ROOT, "tests", "fakebin") + os.pathsep + os.environ["PATH"],
                    "FAKE_BWS_STATE": self.state, "HOME": self.tmp.name, "BWS_KIT_STORE": "file",
                    "BWS_ACCESS_TOKEN": "tok", "BWS_PROJECT_ID": P1}

    def tearDown(self):
        self.tmp.cleanup()

    def save(self, st):
        with open(self.state, "w") as f:
            json.dump(st, f)

    def load(self):
        with open(self.state) as f:
            return json.load(f)

    def cli(self, *args, ok=True, stdin=None):
        r = subprocess.run([sys.executable, "-I", CLI, *args], env=self.env, input=stdin,
                           capture_output=True, text=True)
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_run_merges_projects_by_name_or_id(self):
        r = self.cli("run", "-p", "one", "-p", P2, "--", "sh", "-c", 'printf "%s %s" "$A" "$B"')
        self.assertEqual(r.stdout, "a1 b2")

    def test_run_keeps_arguments_intact(self):
        r = self.cli("run", "--", sys.executable, "-c", "import sys; print(sys.argv[1:])", "it's", "a b")
        self.assertEqual(r.stdout.strip(), repr(["it's", "a b"]))

    def test_get_and_keys(self):
        self.assertEqual(self.cli("get", "A").stdout, "a1\n")
        self.assertEqual(self.cli("keys", "-p", "two").stdout, "B\n")
        self.assertEqual(self.cli("get", "NOPE", ok=False).returncode, 3)

    def test_ensure_never_overwrites(self):
        self.assertIn("exists", self.cli("ensure", "A", "--generate", "strong").stdout)
        self.cli("ensure", "C", "--generate", "words:3", "--note", "n")
        c = [s for s in self.load()["secrets"] if s["key"] == "C"][0]
        self.assertEqual((len(c["value"].split("-")), c["note"], c["projectId"]), (3, "n", P1))
        self.assertIn("exists", self.cli("ensure", "C", "--generate", "strong").stdout)

    def test_ensure_command_sees_project_secrets(self):
        self.cli("ensure", "D", "--command", 'printf "x%s" "$A"')
        self.assertEqual(self.cli("get", "D").stdout, "xa1\n")

    def test_ensure_works_in_empty_project(self):
        st = self.load()
        st["projects"].append({"id": "33333333-3333-3333-3333-333333333333", "name": "empty"})
        self.save(st)
        self.cli("ensure", "-p", "empty", "E", "--generate", "strong")
        self.assertEqual(self.cli("keys", "-p", "empty").stdout, "E\n")

    def test_put_replaces(self):
        self.cli("put", "A", "--stdin", stdin="new\n")
        self.assertEqual(self.cli("get", "A").stdout, "new\n")

    def test_refused_token_says_what_to_do(self):
        self.env["BWS_ACCESS_TOKEN"] = "old"
        r = self.cli("keys", ok=False)
        self.assertIn("bws-kit token", r.stderr)

    def test_project_creates_once(self):
        pid = self.cli("project", "new").stdout.strip()
        self.assertEqual(self.cli("project", "new").stdout.strip(), pid)

    def test_creds_file_store(self):
        del self.env["BWS_PROJECT_ID"]
        self.cli("creds", "set", "BWS_PROJECT_ID", P2)
        path = os.path.join(self.tmp.name, ".config", "bws-kit", "bws.env")
        self.assertEqual(oct(os.stat(path).st_mode & 0o777), "0o600")
        self.assertEqual(self.cli("keys").stdout, "B\n")

    def test_doctor(self):
        self.assertIn("1 secrets readable", self.cli("doctor").stdout)


class Generators(unittest.TestCase):
    def test_words(self):
        parts = kit.gen_words(4).split("-")
        self.assertEqual(len(parts), 4)
        self.assertTrue(all(p.isalpha() and p.islower() for p in parts))
        self.assertEqual(len(set(kit.wordlist())), 7772)

    def test_env_file_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x", "bws.env")
            kit.write_env_file(p, "BWS_ACCESS_TOKEN", "t1")
            kit.write_env_file(p, "BWS_PROJECT_ID", "p")
            kit.write_env_file(p, "BWS_ACCESS_TOKEN", "t2")
            self.assertEqual(kit.read_env_file(p), {"BWS_ACCESS_TOKEN": "t2", "BWS_PROJECT_ID": "p"})


CFG = {"marker": "demo", "folder": "Homelab",
       "logins": [{"name": "App ({user})", "username": "{user}", "secret": "app/pw", "uris": ["http://app.home.arpa"]}],
       "notes": [{"name": "demo recovery keys", "text": "Keep these.", "keys": ["K1", "K2"]}]}
VALUES = {"app/pw": "pw", "K1": "v1", "K2": "v2"}


class VaultSync(unittest.TestCase):
    def cfg(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(CFG, f)
        try:
            return kit.load_sync_config(f.name, {"user": "me"})
        finally:
            os.unlink(f.name)

    def test_placeholders_filled(self):
        c = self.cfg()
        self.assertEqual((c["logins"][0]["name"], c["logins"][0]["username"]), ("App (me)", "me"))

    def test_new_items(self):
        wanted, missing = kit.wanted_items(self.cfg(), VALUES)
        self.assertEqual(missing, [])
        login = kit.desired_item(*wanted[0], VALUES, "demo", "f")
        self.assertEqual((login["type"], login["login"]["password"], kit.field(login, "source")),
                         (1, "pw", "Secrets Manager: app/pw"))
        note = kit.desired_item(*wanted[1], VALUES, "demo", "f")
        self.assertEqual(note["type"], 2)
        self.assertEqual({f["name"]: f["value"] for f in note["fields"] if f["type"] == 1}, {"K1": "v1", "K2": "v2"})

    def test_update_keeps_user_parts(self):
        wanted, _ = kit.wanted_items(self.cfg(), VALUES)
        cur = kit.desired_item(*wanted[0], VALUES, "demo", "f")
        cur["id"] = "i"
        cur["login"]["totp"] = "otpauth://x"
        cur["fields"].append({"name": "mine", "value": "keep", "type": 0})
        self.assertEqual(kit.changes(cur, kit.desired_item(*wanted[0], VALUES, "demo", "f", cur)), [])
        new = dict(VALUES, **{"app/pw": "pw2"})
        want = kit.desired_item(*kit.wanted_items(self.cfg(), new)[0][0], new, "demo", "f", cur)
        self.assertEqual(kit.changes(cur, want), ["password"])
        self.assertEqual((want["login"]["totp"], want["id"]), ("otpauth://x", "i"))
        self.assertIn({"name": "mine", "value": "keep", "type": 0}, want["fields"])

    def test_find_managed_and_adopt(self):
        wanted, _ = kit.wanted_items(self.cfg(), VALUES)
        mine = kit.desired_item(*wanted[0], VALUES, "demo", "f")
        self.assertIs(kit.find_managed([{"name": "x", "type": 1}, mine], "demo", *wanted[0]), mine)
        hand = {"name": "App (me)", "type": 1}
        self.assertIs(kit.find_managed([hand], "demo", *wanted[0]), hand)
        self.assertIsNone(kit.find_managed([{"name": "App (me)", "type": 2}], "demo", *wanted[0]))

    def test_missing_secret_skipped(self):
        wanted, missing = kit.wanted_items(self.cfg(), {"app/pw": "pw"})
        self.assertEqual((len(wanted), sorted(missing)), (1, ["K1", "K2"]))

    def test_fingerprint_follows_values(self):
        c = self.cfg()
        self.assertNotEqual(kit.fingerprint(c, VALUES), kit.fingerprint(c, dict(VALUES, K2="x")))
        self.assertEqual(kit.fingerprint(c, VALUES), kit.fingerprint(c, dict(VALUES, unrelated="y")))


if __name__ == "__main__":
    unittest.main()
