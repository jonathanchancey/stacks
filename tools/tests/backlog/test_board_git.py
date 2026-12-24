import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier


sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[3] / "flux/bastille/apps/automation/backlog/app/resources"),
)
from board_git import Board, BoardError


TASK = "backlog/tasks/task-001 - original.md"
CONFIG = "backlog/config.yml"


def record(task_id, title):
    return f"---\nid: {task_id}\ntitle: {title}\n---\n"


def write(root, path, content):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)
    return target


def git(cwd, *args):
    return subprocess.run(
        ("git", *args), cwd=cwd, capture_output=True, text=True, check=True,
    ).stdout.strip()


class BoardTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)
        self.remote = self.temp / "remote.git"
        self.agent = self.temp / "agent"
        self.remote.mkdir()
        self.agent.mkdir()
        git(self.remote, "init", "--bare", "-b", "main")
        git(self.agent, "init", "-b", "main")
        git(self.agent, "config", "user.name", "agent")
        git(self.agent, "config", "user.email", "agent@example.invalid")
        git(self.agent, "remote", "add", "origin", self.remote)
        write(self.agent, TASK, record("TASK-001", "original"))
        write(self.agent, CONFIG, "repository config\n")
        write(self.agent, "other.md", "outside backlog\n")
        write(self.agent, "backlog/docs/readme.txt", "other extension\n")
        write(self.agent, "backlog/docs/hook.sh", "exit 1\n")
        write(self.agent, ".gitignore", "backlog/\n")
        write(self.agent, ".gitattributes", "*.md filter=forbidden\n")
        self.agent_push()

    def agent_push(self):
        git(self.agent, "add", "-f", ".")
        git(self.agent, "commit", "-m", "update board records")
        git(self.agent, "push", "origin", "main")

    def web(self, name):
        root = self.temp / name
        write(root, CONFIG, "trusted config\n")
        return Board(str(self.remote), root, self.temp / f"{name}.git")

    def test_only_projects_and_publishes_markdown_in_allowed_sections(self):
        board = self.web("web")
        self.assertEqual(
            {CONFIG, TASK},
            {str(path.relative_to(board.root)) for path in board.root.rglob("*") if path.is_file()},
        )
        self.assertEqual("trusted config\n", (board.root / CONFIG).read_text())
        original = board.revision
        write(board.root, "outside.md", "browser-created file\n")
        write(board.root, "backlog/docs/notes.txt", "browser-created file\n")
        board.publish()
        self.assertEqual(original, board.revision)

        guide = "backlog/docs/guides/first guide.md"
        write(board.root, guide, record("doc-1", "first guide"))
        board.publish()
        self.assertEqual(board.revision, git(self.remote, "rev-parse", "main"))
        self.assertEqual(guide, git(self.remote, "diff", "--name-only", original, "main"))
        self.assertEqual("repository config", git(self.remote, "show", f"main:{CONFIG}"))
        self.assertEqual("backlog web", git(self.remote, "show", "-s", "--format=%an", "main"))

    def test_refresh_preserves_unchanged_files_and_restore_discards_changes(self):
        board = self.web("web")
        untouched = board.root / TASK
        unchanged_stat = untouched.stat()
        new_draft = "backlog/drafts/draft-001 - from agent.md"
        write(self.agent, new_draft, record("DRAFT-001", "from agent"))
        self.agent_push()
        board.refresh()
        self.assertEqual(unchanged_stat.st_ino, untouched.stat().st_ino)
        self.assertEqual(unchanged_stat.st_mtime_ns, untouched.stat().st_mtime_ns)
        self.assertTrue((board.root / new_draft).exists())

        untouched.unlink()
        write(board.root, new_draft, record("DRAFT-001", "failed edit"))
        failed = write(board.root, "backlog/tasks/task-002 - failed.md", record("TASK-002", "failed"))
        board.restore()
        self.assertTrue(untouched.exists())
        self.assertFalse(failed.exists())
        self.assertEqual(record("DRAFT-001", "from agent"), (board.root / new_draft).read_text())
        self.assertEqual(board.revision, git(self.remote, "rev-parse", "main"))

    def test_simultaneous_creates_only_publish_one_and_loser_recovers(self):
        first, second = self.web("first"), self.web("second")
        base = first.revision
        start = Barrier(2)

        def create(board, title):
            name = f"backlog/tasks/task-002 - {title}.md"
            write(board.root, name, record("TASK-002", title))
            start.wait(timeout=5)
            try:
                board.publish()
            except BoardError:
                return board, name, False
            return board, name, True

        with ThreadPoolExecutor() as pool:
            first_result = pool.submit(create, first, "first")
            second_result = pool.submit(create, second, "second")
            loser, winner = sorted((first_result.result(), second_result.result()), key=lambda result: result[2])
        rejected, failed_path, rejected_result = loser
        accepted, accepted_path, accepted_result = winner
        self.assertFalse(rejected_result)
        self.assertTrue(accepted_result)
        self.assertEqual(base, rejected.revision)
        self.assertEqual(accepted.revision, git(self.remote, "rev-parse", "main"))

        rejected.restore()
        self.assertFalse((rejected.root / failed_path).exists())
        self.assertFalse((rejected.root / accepted_path).exists())
        rejected.refresh()
        self.assertTrue((rejected.root / accepted_path).exists())
        self.assertEqual(accepted.revision, rejected.revision)
        write(rejected.root, TASK, record("TASK-001", "retry after reload"))
        rejected.publish()
        self.assertEqual(accepted.revision, git(self.remote, "rev-parse", "main^"))
        self.assertEqual(TASK, git(self.remote, "diff", "--name-only", accepted.revision, "main"))

    def test_duplicate_id_across_live_and_archived_records_fails_and_move_works(self):
        board = self.web("web")
        original = board.revision
        archive = "backlog/archive/tasks/task-1 - archived.md"
        write(board.root, archive, record("task-1", "archived"))
        with self.assertRaisesRegex(BoardError, "duplicate"):
            board.publish()
        self.assertEqual(original, git(self.remote, "rev-parse", "main"))
        self.assertEqual(original, board.revision)
        board.restore()
        self.assertFalse((board.root / archive).exists())

        (board.root / TASK).rename(board.root / archive)
        board.publish()
        self.assertEqual(board.revision, git(self.remote, "rev-parse", "main"))
        self.assertEqual(record("TASK-001", "original").strip(), git(self.remote, "show", f"main:{archive}"))

    def test_agent_edit_rejects_stale_web_edit(self):
        board = self.web("web")
        write(self.agent, TASK, record("TASK-001", "agent edit"))
        self.agent_push()
        write(board.root, TASK, record("TASK-001", "stale browser edit"))
        with self.assertRaisesRegex(BoardError, "push"):
            board.publish()
        board.restore()
        board.refresh()
        self.assertEqual(record("TASK-001", "agent edit"), (board.root / TASK).read_text())
        self.assertEqual(git(self.agent, "rev-parse", "main"), board.revision)

    def test_rejects_links_and_unsafe_names_and_recovers_without_following_them(self):
        board = self.web("web")
        outside = write(self.temp, "outside/secret.md", "outside file\n")
        link = board.root / "backlog/tasks/link.md"
        link.symlink_to(outside)
        with self.assertRaisesRegex(BoardError, "unsafe"):
            board.publish()
        board.restore()
        self.assertFalse(link.is_symlink())
        self.assertEqual("outside file\n", outside.read_text())

        invalid = write(board.root, "backlog/tasks/not\\a filename.md", "invalid\n")
        with self.assertRaisesRegex(BoardError, "unsafe"):
            board.publish()
        board.restore()
        self.assertFalse(invalid.exists())

        original = board.revision
        (self.agent / "backlog/docs/escape").symlink_to(outside.parent)
        self.agent_push()
        with self.assertRaisesRegex(BoardError, "unsafe"):
            board.refresh()
        self.assertEqual(original, board.revision)
        self.assertFalse((board.root / "backlog/docs/escape").is_symlink())
        self.assertEqual("trusted config\n", (board.root / CONFIG).read_text())

    def test_web_cannot_shadow_an_unprojected_repository_file(self):
        board = self.web("web")
        write(board.root, "backlog/docs/readme.txt/guide.md", record("doc-1", "guide"))
        with self.assertRaises(BoardError):
            board.publish()
        self.assertEqual("other extension", git(self.remote, "show", "main:backlog/docs/readme.txt"))


if __name__ == "__main__":
    unittest.main()
