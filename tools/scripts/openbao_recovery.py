#!/usr/bin/env python3
import argparse
import base64
import getpass
import json
import os
import re
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

KIT_FIELDS = {"version", "seal_key_id", "seal_key_b64", "kopia_password", "recovery_key"}
RECIPIENT = re.compile(r"age1(pq|tagpq)1[023456789acdefghjklmnpqrstuvwxyz]+")


class RecoveryError(Exception):
    pass


def run_tool(command, failure, payload=None, *, prompt=False):
    try:
        result = subprocess.run(
            command,
            input=payload,
            stdin=subprocess.DEVNULL if payload is None else None,
            stdout=subprocess.PIPE,
            stderr=None if prompt and sys.stderr.isatty() else subprocess.DEVNULL,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        raise RecoveryError(failure) from None
    return result.stdout


def json_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate json key")
    return result


def decode_base64(value):
    decoded = base64.b64decode(value, validate=True)
    if not decoded or base64.b64encode(decoded).decode("ascii") != value:
        raise ValueError("invalid base64")
    return decoded


def validate_kit(payload):
    try:
        kit = json.loads(payload, object_pairs_hook=json_object)
        if (
            not isinstance(kit, dict)
            or kit.keys() != KIT_FIELDS
            or type(kit["version"]) is not int
            or kit["version"] != 1
            or any(
                not isinstance(kit[field], str) or not kit[field].strip()
                for field in KIT_FIELDS - {"version"}
            )
        ):
            raise ValueError("invalid fields")
        if len(decode_base64(kit["seal_key_b64"])) != 32:
            raise ValueError("invalid seal key length")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", kit["recovery_key"]):
            raise ValueError("invalid recovery key")
    except (ValueError, RecursionError):
        raise RecoveryError("invalid recovery kit payload") from None
    return kit


def read_secret(path, section, field):
    failure = f"could not decrypt and authenticate {path.name} with sops"
    output = run_tool(
        ["sops", "decrypt", "--input-type", "yaml", "--output-type", "json", str(path.absolute())],
        failure,
    )
    try:
        value = json.loads(output, object_pairs_hook=json_object)[section][field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError("invalid secret field")
    except (KeyError, TypeError, ValueError, RecursionError):
        raise RecoveryError(f"missing or invalid {section}.{field} in {path.name}") from None
    return value


def current_payload(private_dir):
    root = Path(__file__).resolve().parent.parent.parent
    server = root / "flux/bastille/apps/openbao/server/app"
    kopia = root / "flux/bastille/components/volsync/secret.sops.yaml"
    if private_dir is None:
        private_dir = root / ".private"
    try:
        server_config = (server / "server.hcl").read_text(encoding="utf-8")
    except (OSError, ValueError):
        raise RecoveryError("could not read server.hcl") from None
    key_ids = re.findall(r'^\s*current_key_id\s*=\s*"([^"\r\n]+)"\s*$', server_config, re.M)
    if len(key_ids) != 1:
        raise RecoveryError("expected one current_key_id in server.hcl")

    seal_key_b64 = read_secret(server / "seal.sops.yaml", "data", "key")
    kopia_password = read_secret(kopia, "stringData", "KOPIA_PASSWORD")
    recovery_key = read_secret(
        private_dir / "bastille-openbao-recovery.sops.yaml", "data", "recovery_key"
    )
    payload = json.dumps(
        {
            "version": 1,
            "seal_key_id": key_ids[0],
            "seal_key_b64": seal_key_b64,
            "kopia_password": kopia_password,
            "recovery_key": recovery_key,
        }
    ).encode("utf-8")
    validate_kit(payload)
    return payload


def recipient_arguments(path, stage):
    try:
        lines = path.read_text(encoding="ascii").splitlines()
    except (OSError, ValueError):
        raise RecoveryError("could not read recipients file") from None
    recipients = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
    formats = [RECIPIENT.fullmatch(recipient) for recipient in recipients]
    if not all(formats):
        raise RecoveryError("recipients must use age1pq1 or age1tagpq1")
    if len(recipients) != len(set(recipients)):
        raise RecoveryError("recipients must be distinct")
    native = sum(match.group(1) == "pq" for match in formats)
    tagged = len(formats) - native
    if stage:
        if len(recipients) != 1:
            raise RecoveryError("staging requires exactly one recipient")
    elif native != 1 or tagged not in (1, 2):
        raise RecoveryError("expected one age1pq1 and one or two age1tagpq1 recipients")

    arguments = []
    for recipient in recipients:
        arguments.extend(["-r", recipient])
    return arguments


def write_kit(path, ciphertext):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            os.fchmod(output.fileno(), 0o600)
            output.write(ciphertext)
            output.flush()
            os.fsync(output.fileno())
        os.link(temporary, path)
    except FileExistsError:
        raise RecoveryError("output already exists") from None
    except OSError:
        raise RecoveryError("could not write recovery kit") from None
    finally:
        if temporary is not None:
            temporary.unlink()


def pack(args):
    recipients = recipient_arguments(args.recipients, args.stage)
    if os.path.lexists(args.output):
        raise RecoveryError("output already exists")
    ciphertext = run_tool(
        ["age", "--encrypt", *recipients],
        "age could not encrypt the recovery kit",
        current_payload(args.private_dir),
    )
    write_kit(args.output, ciphertext)
    print("single-recipient staging kit written" if args.stage else "recovery kit written")


def verify(args):
    try:
        if args.identity == Path("-"):
            if not sys.stdin.isatty():
                raise RecoveryError("paper key entry requires a terminal")
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                paper = getpass.getpass("paper key (hidden): ").replace(" ", "").upper()
            identity = paper.encode("ascii") + b"\n"
        else:
            identity = args.identity.read_bytes()
    except (OSError, EOFError, UnicodeError, getpass.GetPassWarning):
        raise RecoveryError("could not read identity privately") from None
    entries = [line for line in identity.splitlines() if line and not line.startswith(b"#")]
    if len(entries) != 1 or not entries[0].startswith(
        (b"AGE-SECRET-KEY-PQ-1", b"AGE-PLUGIN-YUBIKEY-1")
    ):
        raise RecoveryError("expected one native pq or yubikey identity in the identity file")
    payload = run_tool(
        ["age", "--decrypt", "-i", "-", str(args.kit.absolute())],
        "age could not decrypt and authenticate the recovery kit",
        identity,
        prompt=entries[0].startswith(b"AGE-PLUGIN-YUBIKEY-1"),
    )
    kit = validate_kit(payload)
    if args.compare:
        if kit != validate_kit(current_payload(args.private_dir)):
            raise RecoveryError("recovery kit does not match current inputs")
        print("recovery kit verified against current inputs")
    else:
        print("recovery kit verified offline")


def main():
    parser = argparse.ArgumentParser(description="pack or verify an offline openbao recovery kit")
    commands = parser.add_subparsers(dest="command", required=True)
    pack_parser = commands.add_parser("pack")
    pack_parser.add_argument("--recipients", type=Path, required=True)
    pack_parser.add_argument("--output", type=Path, required=True)
    pack_parser.add_argument(
        "--stage", action="store_true", help="stage a kit for one recipient"
    )
    verify_parser = commands.add_parser("verify")
    verify_parser.add_argument("--kit", type=Path, required=True)
    verify_parser.add_argument(
        "--identity", type=Path, required=True, help="identity file or - for hidden paper key entry"
    )
    verify_parser.add_argument("--compare", action="store_true")
    for command in (pack_parser, verify_parser):
        command.add_argument("--private-dir", type=Path)

    args = parser.parse_args()
    try:
        if args.command == "pack":
            pack(args)
        else:
            verify(args)
    except RecoveryError as error:
        parser.exit(1, f"error: {error}\n")
    except KeyboardInterrupt:
        parser.exit(130, "interrupted\n")


if __name__ == "__main__":
    main()
