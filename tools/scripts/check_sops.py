#!/usr/bin/env python3
"""check recipient policy for sops files introduced or edited between two commits."""

import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import PurePosixPath

CONFIG = ".sops.yaml"
PROTECTED = "^(username|password|user|pass|secret|token|ca|data|stringData|members)$"
PATTERNS = {
    r"^flux/bastille/(apps|components)/.+\.sops\.ya?ml$": "yaml",
    r"^flux/bastille/(apps|components)/.+\.sops\.conf$": "binary",
}
SUFFIXES = {".sops.yaml": "yaml", ".sops.yml": "yaml", ".sops.conf": "binary"}
ZERO = "0" * 40
METADATA = {
    "age", "lastmodified", "mac", "version", "mac_only_encrypted",
    "encrypted_regex",
}
RULE_FIELDS = {"path_regex", "key_groups", "encrypted_regex"}
RFC3339 = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]+)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


class Invalid(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Invalid(message)


def run(*args, data=None):
    try:
        return subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        raise Invalid(f"{args[0]} could not process the input") from None


def unique_keys(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "duplicate mapping key")
    return result


def documents(blob):
    lines = run("yq", "-p=yaml", "-o=json", "-I=0", ".", "-", data=blob).splitlines()
    try:
        return [json.loads(line, object_pairs_hook=unique_keys) for line in lines]
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        raise Invalid("invalid document") from None


def binary_document(blob):
    try:
        doc = json.loads(blob.decode(), object_pairs_hook=unique_keys)
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        raise Invalid("invalid binary sops json") from None
    require(isinstance(doc, dict) and doc.keys() == {"data", "sops"} and isinstance(doc["data"], str),
            "expected a binary sops object with scalar data")
    return doc


def creation_rules(blob):
    docs = documents(blob)
    require(len(docs) == 1 and isinstance(docs[0], dict), "expected one configuration document")
    rules = docs[0].get("creation_rules")
    require(isinstance(rules, list) and len(rules) == 2, "expected yaml and binary creation rules")
    result = {}
    recipients = set()
    for rule in rules:
        require(isinstance(rule, dict) and set(rule) <= RULE_FIELDS, "unsupported creation rule")
        groups = rule.get("key_groups")
        require(isinstance(groups, list) and len(groups) == 1 and isinstance(groups[0], dict)
                and groups[0].keys() == {"age"}, "expected one age key group")
        keys = groups[0]["age"]
        require(isinstance(keys, list) and len(keys) == 1 and isinstance(keys[0], str)
                and keys[0].startswith("age1pq1"), "expected a native post-quantum recipient")
        pattern = rule.get("path_regex")
        require(isinstance(pattern, str) and pattern in PATTERNS, "unsupported reader scope")
        kind = PATTERNS[pattern]
        require(kind not in result, "expected yaml and binary rules")
        if kind == "yaml":
            require(rule.get("encrypted_regex") == PROTECTED, "unexpected protected fields")
        result[kind] = re.compile(pattern)
        recipients.add(keys[0])
    require(len(recipients) == 1, "yaml and binary rules must share the flux recipient")
    recipient = recipients.pop()
    run("age", "--encrypt", "-r", recipient, data=b"")
    return recipient, result


def check_values(value, protected=False):
    if isinstance(value, dict):
        return sum(check_values(v, protected or bool(re.fullmatch(PROTECTED, k)))
                   for k, v in value.items())
    if isinstance(value, list):
        return sum(check_values(item, protected) for item in value)
    if not protected:
        return 0
    require(isinstance(value, str) and value.startswith("ENC[AES256_GCM,") and value.endswith("]"),
            "expected encrypted values in protected fields")
    return 1


def check_metadata(document, recipient):
    metadata = document.get("sops") if isinstance(document, dict) else None
    require(isinstance(metadata, dict) and set(metadata) <= METADATA,
            "missing sops metadata or unsupported key provider")
    require(isinstance(metadata.get("version"), str) and isinstance(metadata.get("mac"), str)
            and metadata["mac"].startswith("ENC["), "invalid sops metadata")
    require(isinstance(metadata.get("mac_only_encrypted", False), bool)
            and isinstance(metadata.get("encrypted_regex", ""), str), "invalid sops encryption options")
    timestamp = metadata.get("lastmodified")
    require(isinstance(timestamp, str) and RFC3339.fullmatch(timestamp), "invalid sops lastmodified")
    try:
        datetime.fromisoformat(timestamp)
    except ValueError:
        raise Invalid("invalid sops lastmodified") from None
    require(check_values({k: v for k, v in document.items() if k != "sops"}),
            "missing protected values")
    keys = metadata.get("age")
    require(isinstance(keys, list) and len(keys) == 1 and isinstance(keys[0], dict)
            and keys[0].get("recipient") == recipient, "expected exactly the configured flux recipient")
    entry = keys[0]
    require(entry.keys() == {"recipient", "enc"} and isinstance(entry["enc"], str),
            "invalid age entry")
    header = json.loads(run("age-inspect", "--json", data=entry["enc"].encode()))
    require(header.get("stanza_types") == ["mlkem768x25519"], "expected one native pq age stanza")


def changed_paths(base, head):
    require(all(re.fullmatch("[0-9a-f]{40}", ref) for ref in (base, head)), "expected commit shas")
    if base == ZERO:
        names = run("git", "ls-tree", "-rz", "--name-only", head)
        return [("A", os.fsdecode(path)) for path in names.split(b"\0") if path]
    changes = run("git", "diff", "--no-renames", "--name-status", "-z", base, head, "--")
    fields = os.fsdecode(changes).split("\0")[:-1]
    return list(zip(fields[::2], fields[1::2], strict=True))


def encrypted_paths(head):
    """find sops ciphertext even if the file was renamed without its suffix."""
    result = subprocess.run(
        ["git", "grep", "-lzI", "-E", r"ENC\[AES256_GCM,data:[^]]*,iv:", head, "--"],
        capture_output=True,
    )
    require(result.returncode in (0, 1), "could not scan tracked ciphertext")
    return {os.fsdecode(entry).partition(":")[2] for entry in result.stdout.split(b"\0") if entry}


def check(base, head):
    paths = changed_paths(base, head)
    recipient, rules = creation_rules(run("git", "cat-file", "blob", f"{head}:{CONFIG}"))
    updating_rules = base != ZERO and any(path == CONFIG for _, path in paths)
    encrypted = encrypted_paths(head)
    for status, path in paths:
        try:
            if path == CONFIG:
                continue
            if PurePosixPath(path).name in {CONFIG, ".sops.yml"}:
                raise Invalid("this reader scope requires separate approval")
            kind = next((kind for suffix, kind in SUFFIXES.items() if path.endswith(suffix)), None)
            if status == "D":
                require(not (kind and path.startswith("flux/bastille/talos/")),
                        "leave talos secrets unchanged")
                continue
            if not kind:
                require(".sops." not in path and path not in encrypted,
                        "use a supported sops filename")
                continue
            require(not updating_rules, "review creation rules separately from encrypted values")
            require(rules[kind].fullmatch(path), "unsupported reader scope")
            blob = run("git", "cat-file", "blob", f"{head}:{path}")
            docs = [binary_document(blob)] if kind == "binary" else documents(blob)
            require(docs, "expected an encrypted document")
            for doc in docs:
                check_metadata(doc, recipient)
        except Invalid as error:
            raise Invalid(f"{ascii(path)}: {error}") from None


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: check_sops.py BASE_SHA HEAD_SHA")
    try:
        check(*sys.argv[1:])
    except Invalid as error:
        sys.exit(f"sops policy: {error}")
