import base64
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from openbao_recovery import RecoveryError, extract, recipient_arguments, run_tool, write_new

SCRIPT = Path(__file__).with_name("openbao_recovery.py").resolve()
TAGGED = SCRIPT.parent / "fixtures/openbao-test-recipient.txt"
SEAL = base64.b64encode(bytes(range(32))).decode()
RECOVERY = "cafe" * 16
PASSWORD = "disposable kopia password"


@unittest.skipUnless(
    all(shutil.which(tool) for tool in ("age", "age-keygen", "sops")),
    "age, age-keygen and sops are required",
)
class RecoveryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="openbao-recovery-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.private = self.root / "offline"
        self.private.mkdir(mode=0o700)
        self.kit = self.root / "recovery.age"
        self.recipients = self.root / "recipients.txt"
        self.sops_config = self.root / "sops-config.yaml"
        self.sops_config.write_text("creation_rules: [{}]\n")
        self.cli = self.root / "tools/scripts/openbao_recovery.py"
        self.cli.parent.mkdir(parents=True)
        shutil.copyfile(SCRIPT, self.cli)
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("SOPS_")}
        self.env.update(XDG_CONFIG_HOME=str(self.root), SOPS_AGE_KEY_FILE=str(self.root / "source.key"))
        self.source_recipient = self.generate_key(Path(self.env["SOPS_AGE_KEY_FILE"]))
        self.paper = self.root / "paper.key"
        self.paper_recipient = self.generate_key(self.paper)
        self.recipients.write_text(f"# paper\n\n{self.paper_recipient}\n{TAGGED.read_text()}")

        self.server = self.root / "flux/bastille/apps/openbao/server/app"
        self.seal = self.server / "seal.sops.yaml"
        self.kopia = self.root / "flux/bastille/components/volsync/secret.sops.yaml"
        self.recovery = self.private / "bastille-openbao-recovery.sops.yaml"
        self.encrypt(self.seal, {"data": {"key": SEAL}, "marker": "before"})
        self.encrypt(self.kopia, {"stringData": {"KOPIA_PASSWORD": PASSWORD, "unrelated": "exclude"}})
        self.encrypt(self.recovery, {"data": {"recovery_key": RECOVERY}})
        (self.server / "server.hcl").write_text('seal "static" {\n  current_key_id = "fixture-1"\n}\n')

    def tool(self, command, payload=None):
        return subprocess.run(
            command, input=payload, env=self.env, cwd=self.root, capture_output=True, check=True
        ).stdout

    def generate_key(self, path, pq=True):
        self.tool(["age-keygen", f"-pq={str(pq).lower()}", "-o", str(path)])
        return self.tool(["age-keygen", "-y", str(path)]).decode().strip()

    def encrypt(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        ciphertext = self.tool(
            [
                "sops", "--config", str(self.sops_config), "encrypt",
                "--encrypted-regex", "^(data|stringData)$", "--age", self.source_recipient,
                "--input-type", "json", "--output-type", "yaml", "--filename-override", str(path),
            ],
            json.dumps(data).encode(),
        )
        path.write_bytes(ciphertext)

    def run_cli(self, *args):
        result = subprocess.run(
            [sys.executable, str(self.cli), *map(str, args)],
            env=self.env, cwd=self.root, stdin=subprocess.DEVNULL, capture_output=True, text=True
        )
        for secret in (SEAL, PASSWORD, RECOVERY):
            self.assertNotIn(secret, result.stdout + result.stderr)
        return result

    def pack(self):
        return self.run_cli(
            "pack", "--recipients", self.recipients, "--output", self.kit,
            "--private-dir", self.private,
        )

    def verify(self, identity=None, *args):
        return self.run_cli("verify", "--kit", self.kit, "--identity", identity or self.paper, *args)

    def test_round_trip_and_offline_verify(self):
        result = self.pack()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stat.S_IMODE(self.kit.stat().st_mode), 0o600)
        plaintext = self.tool(["age", "--decrypt", "-i", str(self.paper), str(self.kit)])
        self.assertEqual(
            json.loads(plaintext),
            dict(version=1, seal_key_id="fixture-1", seal_key_b64=SEAL,
                 kopia_password=PASSWORD, recovery_key=RECOVERY),
        )
        result = self.verify(None, "--compare", "--private-dir", self.private)
        self.assertEqual(result.returncode, 0, result.stderr)
        (self.server / "server.hcl").write_text('current_key_id = "fixture-2"\n')
        self.assertIn(
            "does not match", self.verify(None, "--compare", "--private-dir", self.private).stderr,
        )
        for path in (self.seal, self.kopia, self.recovery, Path(self.env["SOPS_AGE_KEY_FILE"])):
            path.unlink()
        with tempfile.TemporaryDirectory(prefix="openbao-offline-test-") as directory:
            offline = Path(directory)
            self.cli = offline / SCRIPT.name
            shutil.copyfile(SCRIPT, self.cli)
            self.root = offline
            result = self.verify()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("verified offline", result.stdout)

    def test_extract_from_paper_prompt(self):
        self.assertEqual(self.pack().returncode, 0)
        output = self.private / "kit.json"
        key = next(line for line in self.paper.read_bytes().splitlines() if line.startswith(b"AGE-"))
        args = Namespace(kit=self.kit, identity=Path("-"), output=output)
        self.assertIn("requires a terminal", self.run_cli(
            "extract", "--kit", self.kit, "--identity", "-", "--output", output,
        ).stderr)
        with (
            patch("openbao_recovery.on_tmpfs", return_value=True),
            patch("sys.stdin.isatty", return_value=True),
            patch("getpass.getpass", return_value=key.decode()) as prompt,
            contextlib.redirect_stdout(io.StringIO()) as stdout,
            contextlib.redirect_stderr(io.StringIO()) as stderr,
        ):
            extract(args)
        prompt.assert_called_once_with("paper key (hidden): ")
        self.assertEqual(stdout.getvalue().strip(), "recovery kit extracted")
        self.assertEqual(stderr.getvalue(), "")
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
        self.assertEqual(json.loads(output.read_bytes()), {
            "version": 1, "seal_key_id": "fixture-1", "seal_key_b64": SEAL,
            "kopia_password": PASSWORD, "recovery_key": RECOVERY,
        })

    def test_extract_failure_keeps_destination_untouched(self):
        self.assertEqual(self.pack().returncode, 0)
        output = self.private / "result"

        def run_extract():
            return self.run_cli("extract", "--kit", self.kit, "--identity", self.paper, "--output", output)

        output.write_text("keep")
        with patch("openbao_recovery.on_tmpfs", return_value=True):
            with self.assertRaisesRegex(RecoveryError, "output already exists"):
                extract(Namespace(kit=self.kit, identity=self.paper, output=output))
        self.assertEqual(output.read_text(), "keep")
        output.unlink()
        self.private.chmod(0o755)
        self.assertIn("mode 0700", run_extract().stderr)
        self.assertFalse(output.exists())
        self.private.chmod(0o700)
        self.kit.write_bytes(self.kit.read_bytes()[:-1])
        self.assertIn("authenticate", run_extract().stderr)
        self.assertFalse(output.exists())
        self.kit.write_bytes(self.tool(["age", "-r", self.paper_recipient], b'{"version":1}'))
        self.assertIn("invalid recovery kit payload", run_extract().stderr)
        self.assertFalse(output.exists())

    def test_refuses_overwrite_and_handles_bad_ciphertext(self):
        self.assertEqual(self.pack().returncode, 0)
        original = self.kit.read_bytes()
        self.assertIn("output already exists", self.pack().stderr)
        self.assertEqual(self.kit.read_bytes(), original)
        wrong = self.root / "wrong.key"
        self.generate_key(wrong)
        self.assertIn("requires a terminal", self.verify("-").stderr)
        self.assertIn("authenticate", self.verify(wrong).stderr)
        wrong.write_bytes(wrong.read_bytes() + self.paper.read_bytes())
        self.assertIn("expected one", self.verify(wrong).stderr)
        self.kit.write_bytes(original[:-1])
        self.assertIn("authenticate", self.verify().stderr)
        self.kit.unlink()
        self.assertIn("authenticate", self.verify().stderr)

    def test_mac_failure_and_missing_input_leave_no_output(self):
        self.seal.write_bytes(self.seal.read_bytes().replace(b"marker: before", b"marker: after"))
        self.assertIn("authenticate seal.sops.yaml", self.pack().stderr)
        self.assertFalse(self.kit.exists())
        self.encrypt(self.seal, {"data": {"key": SEAL}})
        self.encrypt(self.recovery, {"data": {"recovery_key": "z" * 64}})
        self.assertIn("invalid recovery kit payload", self.pack().stderr)
        self.assertFalse(self.kit.exists())
        self.recovery.unlink()
        self.assertIn("authenticate bastille-openbao-recovery.sops.yaml", self.pack().stderr)
        self.assertFalse(self.kit.exists())

    def test_rejects_classic_recipient_and_malformed_kit(self):
        self.recipients.write_text(self.paper_recipient)
        self.assertIn("expected one", self.pack().stderr)
        self.assertFalse(self.kit.exists())
        classic = self.generate_key(self.root / "classic.key", pq=False)
        self.recipients.write_text(f"{classic}\n")
        self.assertIn("recipients must use", self.pack().stderr)
        self.assertFalse(self.kit.exists())
        self.kit.write_bytes(self.tool(["age", "-r", self.paper_recipient], b'{"version":1}'))
        self.assertIn("invalid recovery kit payload", self.verify().stderr)


class RecoveryPolicyTest(unittest.TestCase):
    def test_plaintext_requires_matching_tmpfs_mount(self):
        fdinfo = b"pos: 0\nmnt_id:\t14\n"
        tmpfs = b"14 12 0:21 / /dev/shm rw - tmpfs shm rw\n"
        for info, mounts in (
            (fdinfo, tmpfs.replace(b"- tmpfs", b"- ext4")),
            (fdinfo, tmpfs.replace(b"14 ", b"114 ")),
            (b"", tmpfs),
            (fdinfo + fdinfo, tmpfs),
            (fdinfo, tmpfs + tmpfs),
            (fdinfo, b"14 malformed"),
            (OSError(), tmpfs),
        ):
            with self.subTest(info=info, mounts=mounts), tempfile.TemporaryDirectory() as folder:
                with patch("sys.platform", "linux"), patch.object(
                    Path, "read_bytes", side_effect=[info, mounts]
                ), patch("os.urandom", side_effect=AssertionError("started output")):
                    with self.assertRaisesRegex(RecoveryError, "linux tmpfs"):
                        write_new(Path(folder) / "kit", b"fixture", private=True)
                self.assertEqual(list(Path(folder).iterdir()), [])
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "kit"
            with patch("sys.platform", "linux"), patch.object(
                Path, "read_bytes", side_effect=[fdinfo, tmpfs]
            ):
                write_new(output, b"fixture", private=True)
            self.assertEqual(output.read_bytes(), b"fixture")

    def test_prompt_child_environment_omits_protocol_tracing(self):
        with patch.dict(os.environ, AGEDEBUG="plugin"), patch("sys.stderr.isatty", return_value=True):
            output = run_tool(
                [sys.executable, "-c", "import os; print('AGEDEBUG' in os.environ)"],
                "child failed", prompt=True,
            )
        self.assertEqual(output.strip(), b"False")

    def test_directory_sync_failure_reports_output_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result"
            sync = os.fsync

            def fail_on_directory(fd):
                if stat.S_ISDIR(os.fstat(fd).st_mode):
                    self.assertEqual(list(path.parent.iterdir()), [path])
                    raise OSError("sync failed")
                sync(fd)

            with patch("os.fsync", side_effect=fail_on_directory):
                with self.assertRaisesRegex(RecoveryError, "output created but directory sync failed"):
                    write_new(path, b"candidate")
            self.assertEqual(path.read_bytes(), b"candidate")

    def test_recipient_policy(self):
        with tempfile.TemporaryDirectory(prefix="openbao-recovery-test-") as root:
            path = Path(root) / "recipients.txt"
            paper = "age1pq1q"
            tagged = "age1tagpq1q"
            path.write_text(f"{paper}\n{tagged}\nage1tagpq1p\n")
            self.assertEqual(
                recipient_arguments(path), ["-r", paper, "-r", tagged, "-r", "age1tagpq1p"]
            )
            for lines in (
                [paper], [tagged], [paper, paper, tagged], [paper, tagged, tagged],
                [paper, tagged, "age1tag1q"], [paper, tagged, "age1yubikey1q"],
            ):
                with self.subTest(lines=lines):
                    path.write_text("\n".join(lines))
                    with self.assertRaises(RecoveryError):
                        recipient_arguments(path)

    def test_publish_does_not_replace_existing_file(self):
        with tempfile.TemporaryDirectory(prefix="openbao-recovery-test-") as root:
            path = Path(root) / "recovery.age"
            path.write_bytes(b"existing")
            with self.assertRaisesRegex(RecoveryError, "output already exists"):
                write_new(path, b"candidate")
            self.assertEqual(path.read_bytes(), b"existing")
            self.assertEqual(list(Path(root).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
