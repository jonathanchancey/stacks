import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from check_sops import CONFIG, PROTECTED, ZERO

SCRIPT = Path(__file__).with_name("check_sops.py").resolve()
APP = "flux/bastille/apps/media/feed/app/runtime.sops.yaml"
BINARY = "flux/bastille/components/example/file.sops.conf"
TALOS = "flux/bastille/talos/"


def fixture_tool(command, payload=None):
    return subprocess.run(command, input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True).stdout


def public_key(*options):
    key = fixture_tool(["age-keygen", *options])
    return fixture_tool(["age-keygen", "-y"], key).decode().strip()


def policy(recipient):
    rules = []
    for suffix in (r"\.sops\.ya?ml$", r"\.sops\.conf$"):
        rules.append({"key_groups": [{"age": [recipient]}],
                      "path_regex": r"^flux/bastille/(apps|components)/.+" + suffix})
    rules[0]["encrypted_regex"] = PROTECTED
    return {"creation_rules": rules}


def encrypted(kind, recipient, binary=False):
    data = b"binary\0fixture" if binary else json.dumps({
        "apiVersion": "v1", "kind": kind, "metadata": {"name": "test"},
        **({"stringData": {"fixture": "test"}} if kind == "Secret" else {"members": ["test"]}),
    }).encode()
    return json.loads(fixture_tool([
        "sops", "--config", os.devnull, "encrypt", "--age", recipient,
        *([] if binary else ["--encrypted-regex", "^(stringData|members)$"]),
        "--input-type", "binary" if binary else "json",
        "--output-type", "binary" if binary else "json", "/dev/stdin",
    ], data))


class PolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pq = public_key("-pq")
        cls.other = public_key("-pq")
        cls.classic = public_key("-pq=false")
        cls.legacy = encrypted("Secret", cls.classic)
        cls.secret = encrypted("Secret", cls.pq)
        cls.group = encrypted("KanidmGroup", cls.pq)
        cls.binary = encrypted("", cls.pq, binary=True)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "user.name", "fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.write(CONFIG, policy(self.pq))
        self.write(TALOS + CONFIG, {"creation_rules": [{"age": self.classic}]})
        self.write(APP, self.legacy)
        self.base = self.commit()

    def git(self, *args):
        return fixture_tool(["git", "-C", str(self.root), *args]).decode().strip()

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data))

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def assert_policy(self, allowed, *, base=None, head=None):
        result = subprocess.run([sys.executable, SCRIPT, base or self.base, head or self.commit()],
                                cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, allowed, result.stderr)
        self.assertNotIn("BEGIN AGE ENCRYPTED FILE", result.stderr)
        self.assertNotIn(self.pq, result.stderr)

    def test_untouched_legacy_and_git_head(self):
        self.write("notes.md", "readme")
        head = self.commit()
        self.write(CONFIG, policy(self.classic))
        self.assert_policy(True, head=head)

    def test_yaml_stream_and_binary(self):
        self.write(APP, json.dumps(self.secret) + "\n---\n" + json.dumps(self.group))
        self.write(BINARY, self.binary)
        self.assert_policy(True)
        self.write(APP, json.dumps(self.group) + "\n---\n" + json.dumps(self.legacy))
        self.assert_policy(False)

    def test_shipped_rules_encrypt_both_formats(self):
        config = (SCRIPT.parents[2] / CONFIG).read_text()
        config, count = re.subn(r"age1pq1[a-z0-9]+", self.pq, config)
        self.assertEqual(count, 1)
        self.write(CONFIG, config)
        self.base = self.commit()
        env = {"PATH": os.environ["PATH"], "HOME": str(self.root), "XDG_CONFIG_HOME": str(self.root)}
        self.write(APP, "kind: Secret\nstringData: {password: fixture}\n")
        binary = self.root / BINARY
        binary.parent.mkdir(parents=True)
        binary.write_bytes(b"fixture\x00\xff")
        for path in (APP, BINARY):
            subprocess.run(["sops", "encrypt", "--in-place", path], cwd=self.root, env=env,
                           check=True, capture_output=True)
        self.assert_policy(True)

    def test_requires_readable_timestamp(self):
        for timestamp in (None, "invalid", "2025-02-31T12:30:00Z", "2025-01-01T12:30:00"):
            with self.subTest(timestamp=timestamp):
                fields = self.secret["sops"].copy()
                if timestamp is None:
                    fields.pop("lastmodified")
                else:
                    fields["lastmodified"] = timestamp
                self.write(APP, dict(self.secret, sops=fields))
                self.assert_policy(False)

    def test_binary_envelope_requires_json_object_with_scalar_data(self):
        raw = json.dumps(self.binary)
        yaml = fixture_tool(["yq", "-p=json", "-o=yaml", ".", "-"], raw.encode()).decode()
        for malformed in (yaml, raw + raw, raw.replace('{"data":', '{"data":"duplicate","data":', 1),
                          dict(self.binary, extra=1), dict(self.binary, data=[self.binary["data"]])):
            with self.subTest():
                self.write(BINARY, malformed)
                self.assert_policy(False)

    def test_rejects_invalid_optional_metadata(self):
        for change in ({"mac_only_encrypted": float("nan")}, {"mac_only_encrypted": []},
                       {"encrypted_regex": float("inf")}, {"encrypted_regex": []}):
            with self.subTest(change=change):
                self.write(BINARY, dict(self.binary, sops=dict(self.binary["sops"], **change)))
                self.assert_policy(False)

    def test_ignored_rule_fields_are_refused(self):
        for field, value in (("input_type", "yaml"), ("mac-only-encrypted", True)):
            with self.subTest(field=field):
                rules = policy(self.pq)
                rules["creation_rules"][0][field] = value
                self.write(CONFIG, rules)
                self.assert_policy(False)

    def test_rule_format_follows_path_regex(self):
        rules = policy(self.pq)
        rules["creation_rules"].reverse()
        self.write(CONFIG, rules)
        self.assert_policy(True)

    def test_requires_exact_recipient_and_provider(self):
        for change in [
            {"age": []},
            {"age": self.secret["sops"]["age"] + self.legacy["sops"]["age"]},
            {"age": [dict(self.secret["sops"]["age"][0], recipient=self.other)]},
            {"age": [dict(self.legacy["sops"]["age"][0], recipient=self.pq)]},
            {"pgp": [{"fp": "unapproved"}]},
            {"key_groups": [{"age": self.secret["sops"]["age"]}]},
        ]:
            with self.subTest(fields=list(change)):
                self.write(APP, dict(self.group, sops=dict(self.group["sops"], **change)))
                self.assert_policy(False)

    def test_refuses_plaintext_or_invalid_documents(self):
        for data in ["kind: Secret\n", "kind: [", "---\n", json.dumps(self.secret) + "\n---\n[]"]:
            with self.subTest():
                self.write(APP, data)
                self.assert_policy(False)

    def test_move_into_scope_and_out_of_scope(self):
        self.git("mv", APP, APP.replace("runtime.", "renamed."))
        self.assert_policy(False)
        self.git("mv", APP.replace("runtime.", "renamed."), APP.replace(".sops.", "."))
        self.assert_policy(False)

    def test_renamed_legacy_ciphertext_with_arbitrary_suffix(self):
        self.git("mv", APP, "new.txt")
        self.assert_policy(False)

    def test_blocks_plaintext_with_copied_metadata(self):
        self.write(APP, dict(self.secret, stringData={"token": "example"}))
        self.assert_policy(False)

    def test_new_classic_group(self):
        self.write(APP.replace("runtime.", "group."), encrypted("KanidmGroup", self.classic))
        self.assert_policy(False)

    def test_rejects_replacing_rules_and_recipients_together(self):
        self.write(CONFIG, policy(self.other))
        self.write(APP, encrypted("Secret", self.other))
        self.assert_policy(False)

    def test_refuses_changes_in_unproven_scope(self):
        self.write(TALOS + "new.sops.yaml", self.secret)
        self.assert_policy(False)

    def test_unsupported_configuration_and_deletions(self):
        (self.root / APP).unlink()
        self.assert_policy(True)
        (self.root / TALOS / CONFIG).unlink()
        self.assert_policy(False)

    def test_blocks_talos_removal(self):
        path = TALOS + "secrets.sops.yaml"
        self.write(path, self.legacy)
        self.base = self.commit()
        (self.root / path).unlink()
        self.assert_policy(False)

    def test_rule_scope_is_frozen(self):
        bad = policy(self.pq)
        bad["creation_rules"][0]["path_regex"] = r".*"
        self.write(CONFIG, bad)
        self.assert_policy(False)

    def test_rejects_invalid_approved_rules(self):
        for bad in (policy(self.classic), policy("age1pq1invalid"), {"creation_rules": []},
                    {"creation_rules": policy(self.pq)["creation_rules"][:1]
                     + policy(self.other)["creation_rules"][1:]}):
            with self.subTest():
                self.write(CONFIG, bad)
                self.assert_policy(False)

    def test_initial_push_checks_entire_tree(self):
        (self.root / TALOS / CONFIG).unlink()
        self.write(APP, self.secret)
        self.assert_policy(True, base=ZERO)
        self.write(APP, self.legacy)
        self.assert_policy(False, base=ZERO)


if __name__ == "__main__":
    unittest.main()
