import os
import re
import shutil
import stat
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile


SECTIONS = ("archive", "completed", "decisions", "docs", "drafts", "milestones", "tasks")
PREFIXES = {
    "completed": "task", "decisions": "decision", "docs": "doc",
    "drafts": "draft", "milestones": "m", "tasks": "task",
}
ID_BODY = r"[a-z0-9]+(?:[._-][a-z0-9]+)*"
HEADER = re.compile(r"\A---[^\r\n]*\r?\n(.*?)^---\s*$", re.M | re.S)
HEADER_ID = re.compile(
    rf'''^(?:id|'id'|"id"):[ \t]*(['"]?)((?:[a-z]+-)?{ID_BODY})\1[ \t]*(?:#[^\r\n]*)?\r?$''',
    re.I | re.M,
)
FILENAME_ID = re.compile(rf"^([a-z]+-{ID_BODY})(?: - |\.md$)", re.I)
UNSAFE_NAME = re.compile(r'[<>:"\\|?*\x00-\x1f\x7f\ud800-\udfff]')


class BoardError(RuntimeError):
    pass


def _safe_name(name):
    return bool(name) and not name.startswith(".") and not UNSAFE_NAME.search(name)


def _record_ids(files):
    ids = Counter()
    for path, content in files.items():
        header = HEADER.match(content.decode("utf-8-sig", errors="replace"))
        field = HEADER_ID.search(header[1]) if header else None
        filename = FILENAME_ID.match(path[-1])
        if field:
            identity = field[2].lower()
        elif filename:
            identity = filename[1].lower()
        else:
            continue
        prefix, separator, body = identity.partition("-")
        if not separator:
            section = path[2] if path[1] == "archive" and len(path) > 3 else path[1]
            prefix, body = PREFIXES.get(section, "task"), prefix
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", body):
            body = ".".join(part.lstrip("0") or "0" for part in body.split("."))
        ids[prefix, body] += 1
    return ids


class Board:
    def __init__(self, remote, root, repo):
        self.remote = remote
        self.root = Path(root).absolute()
        self.repo = Path(repo).absolute()
        self.revision = ""
        self._files = {}
        self._modes = {}
        ssh_variables = {"GIT_SSH", "GIT_SSH_COMMAND", "GIT_SSH_VARIANT"}
        self._env = {
            name: value for name, value in os.environ.items()
            if not name.startswith("GIT_") or name in ssh_variables
        }
        self._env.update(
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_ATTR_NOSYSTEM="1",
            GIT_TERMINAL_PROMPT="0",
            GIT_ALLOW_PROTOCOL="ssh:file",
            GIT_AUTHOR_NAME="backlog web",
            GIT_AUTHOR_EMAIL="backlog-web@users.noreply.github.com",
            GIT_COMMITTER_NAME="backlog web",
            GIT_COMMITTER_EMAIL="backlog-web@users.noreply.github.com",
        )
        try:
            self.repo.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise BoardError("cannot create private git directory") from error
        self._git("init", "--template=")
        self.refresh()

    def _git(self, *args, data=None):
        try:
            result = subprocess.run(
                ("git", "-c", f"core.hooksPath={os.devnull}", *args),
                cwd=self.repo, env=self._env, input=data,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=True,
            )
        except OSError as error:
            raise BoardError("cannot run git") from error
        except subprocess.SubprocessError as error:
            raise BoardError(f"git {args[0]} failed") from error
        return result.stdout

    def _snapshot(self, revision):
        files, modes = {}, {}
        listing = self._git("ls-tree", "-rtz", "--full-tree", revision, "--", "backlog")
        for entry in listing.split(b"\0")[:-1]:
            metadata, name = entry.split(b"\t", 1)
            mode, _, blob = metadata.decode("ascii").split()
            parts = name.split(b"/")
            if len(parts) > 1 and os.fsdecode(parts[1]) not in SECTIONS:
                continue
            path = tuple(map(os.fsdecode, parts))
            if not all(map(_safe_name, path)) or mode not in {"040000", "100644", "100755"}:
                raise BoardError("unsafe entry in remote board")
            if mode == "040000":
                continue
            if len(path) < 3:
                raise BoardError("remote board directory is a file")
            if path[-1].endswith(".md"):
                files[path] = self._git("cat-file", "blob", blob)
                modes[path] = mode
        return files, modes

    def _scan(self, repair=False):
        files = {}

        def visit(directory, prefix):
            for child in directory.iterdir():
                name = child.name
                path = (*prefix, name)
                mode = child.lstat().st_mode
                if stat.S_ISDIR(mode) and _safe_name(name):
                    visit(child, path)
                elif stat.S_ISREG(mode) and _safe_name(name) and name.endswith(".md"):
                    files[path] = child.read_bytes()
                elif repair:
                    if stat.S_ISDIR(mode):
                        shutil.rmtree(child)
                    else:
                        child.unlink()
                elif not stat.S_ISREG(mode) or (name.endswith(".md") and not _safe_name(name)):
                    raise BoardError("unsafe entry in web board")

        try:
            for base in (self.root, self.root / "backlog"):
                if base.is_symlink() or (base.exists() and not base.is_dir()):
                    raise BoardError("unsafe web board directory")
                base.mkdir(exist_ok=True)
            for section in SECTIONS:
                base = self.root / "backlog" / section
                if base.is_symlink() or (base.exists() and not base.is_dir()):
                    if not repair:
                        raise BoardError("unsafe web board directory")
                    base.unlink()
                if base.exists():
                    visit(base, ("backlog", section))
        except OSError as error:
            raise BoardError("cannot read web board") from error
        return files

    def _project(self, files):
        local = self._scan(repair=True)
        try:
            for path in local.keys() - files.keys():
                self.root.joinpath(*path).unlink()
            for section in SECTIONS:
                (self.root / "backlog" / section).mkdir(exist_ok=True)
            for path, content in files.items():
                if local.get(path) == content:
                    continue
                target = self.root.joinpath(*path)
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.is_dir():
                    self._remove_empty_tree(target)
                with NamedTemporaryFile(dir=target.parent, prefix=".board-", suffix=".tmp", delete=False) as tmp:
                    temp_path = Path(tmp.name)
                    try:
                        tmp.write(content)
                        tmp.close()
                        temp_path.replace(target)
                    finally:
                        temp_path.unlink(missing_ok=True)
        except OSError as error:
            raise BoardError("cannot project web board") from error

    def _remove_empty_tree(self, directory):
        # a tree can become a markdown file after its stale records are removed.
        for child in directory.iterdir():
            self._remove_empty_tree(child)
        directory.rmdir()

    def refresh(self):
        self._git(
            "fetch", "--no-tags", "--no-recurse-submodules", "--no-auto-maintenance",
            "--", self.remote, "refs/heads/main",
        )
        revision = self._git("rev-parse", "FETCH_HEAD").decode("ascii").strip()
        if revision != self.revision:
            files, modes = self._snapshot(revision)
            self._project(files)
            self.revision, self._files, self._modes = revision, files, modes

    def publish(self):
        files = self._scan()
        if files == self._files:
            return
        before_ids = _record_ids(self._files)
        if any(count > max(1, before_ids[key]) for key, count in _record_ids(files).items()):
            raise BoardError("duplicate board record id")

        # stage bytes directly without consulting repository attributes or ignore rules
        self._git("read-tree", self.revision)
        modes = {path: self._modes.get(path, "100644") for path in files}
        entries = {}
        for path in sorted(self._files.keys() - files.keys()):
            entries[os.fsencode("/".join(path))] = b"0 " + b"0" * len(self.revision)
        for path, content in sorted(files.items()):
            if content != self._files.get(path):
                blob = self._git("hash-object", "-w", "--stdin", data=content).strip()
                entries[os.fsencode("/".join(path))] = modes[path].encode("ascii") + b" " + blob
        index = b"".join(info + b"\t" + filename + b"\0" for filename, info in entries.items())
        self._git("update-index", "-z", "--index-info", data=index)
        tree = self._git("write-tree").decode("ascii").strip()
        diff = self._git("diff-tree", "-r", "--no-renames", "--name-only", "-z", self.revision, tree)
        if set(diff.split(b"\0")[:-1]) != entries.keys():
            raise BoardError("board edit would change files outside the projection")
        commit = self._git("commit-tree", tree, "-p", self.revision, "-m", "chore(backlog): update board")
        revision = commit.decode("ascii").strip()
        self._git(
            "push", "--no-verify", "--recurse-submodules=no",
            "--", self.remote, f"{revision}:refs/heads/main",
        )
        self.revision, self._files, self._modes = revision, files, modes

    def restore(self):
        self._project(self._files)
