import os, sys, unittest, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import wt  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["WALKIETALKIE_ROOT"] = self.tmp.name
        os.environ.pop("WALKIETALKIE_FAKE_CODES", None)
        wt._FAKE = None

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("WALKIETALKIE_ROOT", None)


class CoreTests(Base):
    def test_init_creates_stage_dirs(self):
        self.assertEqual(wt.main(["init"]), 0)
        for s in ("new", "processed", "archive"):
            self.assertTrue((Path(self.tmp.name) / s).is_dir())

    def test_repo_slug_strips_branch_and_sanitizes(self):
        self.assertEqual(wt.repo_slug("api-svc / feature/x"), "api-svc")
        self.assertEqual(wt.repo_slug("weird name!"), "weird-name-")

    def test_frontmatter_roundtrip(self):
        meta = {"conversation": "a3f9", "from": "repoA / main", "to": "repoB",
                "type": "start", "turn": 1, "thread": ["a3f9"]}
        text = wt.serialize(meta, "hello body")
        got, body = wt.parse_frontmatter(text)
        self.assertEqual(got["turn"], 1)
        self.assertEqual(got["thread"], ["a3f9"])
        self.assertEqual(got["to"], "repoB")
        self.assertIn("hello body", body)

    def test_msg_filename_format(self):
        self.assertEqual(wt.msg_filename(3, "api-svc", "re", "a3f9"),
                         "03__api-svc__re__a3f9.md")

    def test_fake_codes_are_deterministic(self):
        os.environ["WALKIETALKIE_FAKE_CODES"] = "aaaa,bbbb"
        wt._FAKE = None
        self.assertEqual(wt.gen_code(), "aaaa")
        self.assertEqual(wt.gen_code(), "bbbb")

    def test_fake_codes_exhausted_raises(self):
        os.environ["WALKIETALKIE_FAKE_CODES"] = "only1"
        wt._FAKE = None
        self.assertEqual(wt.gen_code(), "only1")
        with self.assertRaises(RuntimeError) as ctx:
            wt.gen_code()
        self.assertIn("exhausted", str(ctx.exception))


class StartTests(Base):
    def test_start_creates_conversation_and_message(self):
        os.environ["WALKIETALKIE_FAKE_CODES"] = "conv1,msg01"
        wt._FAKE = None
        rc = wt.main(["start", "--from", "repoA / main", "--to", "repoB",
                      "--date", "2026-06-25", "--body", "please review the auth change"])
        self.assertEqual(rc, 0)
        conv = Path(self.tmp.name) / "new" / "repoA__repoB__2026-06-25__conv1"
        msg = conv / "01__repoA__start__msg01.md"
        self.assertTrue(msg.is_file())
        meta, body = wt.parse_frontmatter(msg.read_text())
        self.assertEqual(meta["type"], "start")
        self.assertEqual(meta["turn"], 1)
        self.assertEqual(meta["to"], "repoB")
        self.assertEqual(meta["thread"], ["conv1"])
        self.assertIn("please review the auth change", body)
        self.assertIn(wt.LOG_HEADER, body)
        self.assertIn("01 repoA start 01__repoA__start__msg01.md", body)

    def test_start_body_is_literal_not_file(self):
        # Fix 1: --body must never be treated as a file path
        os.environ["WALKIETALKIE_FAKE_CODES"] = "conv2,msg02"
        wt._FAKE = None
        # "README.md" is a path-like string; it must be written literally
        rc = wt.main(["start", "--from", "repoA / main", "--to", "repoB",
                      "--date", "2026-06-25", "--body", "README.md"])
        self.assertEqual(rc, 0)
        conv = Path(self.tmp.name) / "new" / "repoA__repoB__2026-06-25__conv2"
        msg = conv / "01__repoA__start__msg02.md"
        _, body = wt.parse_frontmatter(msg.read_text())
        self.assertIn("README.md", body)
        # The body should be the literal string, not file contents
        self.assertEqual(body.split(wt.LOG_HEADER)[0].strip(), "README.md")

    def test_start_body_file_reads_file_contents(self):
        # Fix 1: --body-file reads the file
        os.environ["WALKIETALKIE_FAKE_CODES"] = "conv3,msg03"
        wt._FAKE = None
        tmpfile = Path(self.tmp.name) / "message.txt"
        tmpfile.write_text("contents from file")
        rc = wt.main(["start", "--from", "repoA / main", "--to", "repoB",
                      "--date", "2026-06-25", "--body-file", str(tmpfile)])
        self.assertEqual(rc, 0)
        conv = Path(self.tmp.name) / "new" / "repoA__repoB__2026-06-25__conv3"
        msg = conv / "01__repoA__start__msg03.md"
        _, body = wt.parse_frontmatter(msg.read_text())
        self.assertIn("contents from file", body)

    def test_start_bad_date_returns_1_no_folder(self):
        # Fix 3: invalid --date must return 1, no folder created
        os.environ["WALKIETALKIE_FAKE_CODES"] = "conv4,msg04"
        wt._FAKE = None
        rc = wt.main(["start", "--from", "repoA / main", "--to", "repoB",
                      "--date", "tomorrow", "--body", "hi"])
        self.assertEqual(rc, 1)
        new_dir = Path(self.tmp.name) / "new"
        # No conversation folder should have been created
        if new_dir.exists():
            subdirs = list(new_dir.iterdir())
            self.assertEqual(subdirs, [])


class InboxTests(Base):
    def _seed(self):
        os.environ["WALKIETALKIE_FAKE_CODES"] = "conv1,msg01"
        wt._FAKE = None
        wt.main(["start", "--from", "repoA / main", "--to", "repoB",
                 "--date", "2026-06-25", "--body", "hi"])

    def test_inbox_shows_message_for_recipient(self):
        self._seed()
        import io, contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = wt.main(["inbox", "--repo", "repoB"])
        self.assertEqual(rc, 0)
        self.assertIn("conv=conv1", out.getvalue())
        self.assertIn("from=repoA / main", out.getvalue())

    def test_inbox_empty_for_non_recipient(self):
        self._seed()
        import io, contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            wt.main(["inbox", "--repo", "repoA"])
        self.assertIn("(inbox empty)", out.getvalue())

    def test_inbox_date_filter(self):
        self._seed()
        import io, contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            wt.main(["inbox", "--repo", "repoB", "--date", "2020-01-01"])
        self.assertIn("(inbox empty)", out.getvalue())


class ReplyTests(Base):
    def _start(self):
        os.environ["WALKIETALKIE_FAKE_CODES"] = "conv1,msg01,msg02,msg03,msg04,msg05,msg06,msg07"
        wt._FAKE = None
        wt.main(["start", "--from", "repoA / main", "--to", "repoB",
                 "--date", "2026-06-25", "--body", "question 1"])
        return (Path(self.tmp.name) / "new" / "repoA__repoB__2026-06-25__conv1"
                / "01__repoA__start__msg01.md")

    def test_reply_moves_handled_and_creates_response(self):
        src = self._start()
        rc = wt.main(["reply", "--to-file", str(src), "--from", "repoB / main",
                      "--body", "answer 1"])
        self.assertEqual(rc, 0)
        self.assertFalse(src.exists())  # moved out of new/
        moved = (Path(self.tmp.name) / "processed" / "repoA__repoB__2026-06-25__conv1"
                 / "01__repoA__start__msg01.md")
        self.assertTrue(moved.is_file())
        reply = (Path(self.tmp.name) / "new" / "repoA__repoB__2026-06-25__conv1"
                 / "02__repoB__re__msg02.md")
        self.assertTrue(reply.is_file())
        meta, body = wt.parse_frontmatter(reply.read_text())
        self.assertEqual(meta["type"], "response")
        self.assertEqual(meta["turn"], 2)
        self.assertEqual(meta["to"], "repoA")
        self.assertEqual(meta["in_reply_to"], "01__repoA__start__msg01.md")
        self.assertEqual(meta["thread"], ["conv1", "msg02"])
        self.assertIn("02 repoB re 02__repoB__re__msg02.md", body)
        self.assertIn("01 repoA start 01__repoA__start__msg01.md", body)

    def test_close_sets_type_close(self):
        src = self._start()
        rc = wt.main(["reply", "--to-file", str(src), "--from", "repoB / main",
                      "--body", "done", "--close"])
        self.assertEqual(rc, 0)
        reply = (Path(self.tmp.name) / "new" / "repoA__repoB__2026-06-25__conv1"
                 / "02__repoB__close__msg02.md")
        meta, _ = wt.parse_frontmatter(reply.read_text())
        self.assertEqual(meta["type"], "close")

    def test_hop_cap_blocks_reply(self):
        src = self._start()
        # forge a handled file already at turn 6 so the reply would be turn 7
        meta, body = wt.parse_frontmatter(src.read_text())
        meta["turn"] = 6
        src.write_text(wt.serialize(meta, body))
        rc = wt.main(["reply", "--to-file", str(src), "--from", "repoB / main",
                      "--body", "too far"])
        self.assertEqual(rc, 2)
        self.assertTrue(src.exists())  # not moved
        new_dir = Path(self.tmp.name) / "new" / "repoA__repoB__2026-06-25__conv1"
        self.assertEqual(len(list(new_dir.glob("*.md"))), 1)  # no reply created

    def test_reply_nonexistent_to_file_returns_1(self):
        # Fix 4: missing --to-file must return 1 cleanly
        os.environ["WALKIETALKIE_FAKE_CODES"] = "conv1,msg01"
        wt._FAKE = None
        wt.main(["init"])
        rc = wt.main(["reply", "--to-file", "/nonexistent/path/msg.md",
                      "--from", "repoB / main", "--body", "hi"])
        self.assertEqual(rc, 1)


class ArchiveThreadTests(Base):
    def _converse_to_close(self):
        os.environ["WALKIETALKIE_FAKE_CODES"] = "conv1,msg01,msg02"
        wt._FAKE = None
        wt.main(["start", "--from", "repoA / main", "--to", "repoB",
                 "--date", "2026-06-25", "--body", "q"])
        src = (Path(self.tmp.name) / "new" / "repoA__repoB__2026-06-25__conv1"
               / "01__repoA__start__msg01.md")
        wt.main(["reply", "--to-file", str(src), "--from", "repoB / main",
                 "--body", "a", "--close"])

    def test_archive_consolidates_all_files(self):
        self._converse_to_close()
        rc = wt.main(["archive", "--conv", "conv1"])
        self.assertEqual(rc, 0)
        arch = Path(self.tmp.name) / "archive" / "repoA__repoB__2026-06-25__conv1"
        names = sorted(f.name for f in arch.glob("*.md"))
        self.assertEqual(names, ["01__repoA__start__msg01.md",
                                 "02__repoB__close__msg02.md"])
        self.assertFalse((Path(self.tmp.name) / "new"
                          / "repoA__repoB__2026-06-25__conv1").exists())
        self.assertFalse((Path(self.tmp.name) / "processed"
                          / "repoA__repoB__2026-06-25__conv1").exists())

    def test_archive_unknown_conv_returns_1(self):
        self.assertEqual(wt.main(["archive", "--conv", "nope"]), 1)

    def test_thread_prints_ordered_history(self):
        self._converse_to_close()
        import io, contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            wt.main(["thread", "--conv", "conv1"])
        lines = [ln for ln in out.getvalue().splitlines() if ln.strip()]
        self.assertTrue(lines[0].startswith("01__repoA__start__msg01.md"))
        self.assertTrue(lines[1].startswith("02__repoB__close__msg02.md"))


class ProposeTests(Base):
    def test_propose_creates_log_with_header_then_appends(self):
        os.environ["WALKIETALKIE_FAKE_TS"] = "2026-06-25T10:00:00"
        repo = Path(self.tmp.name) / "repoB"
        repo.mkdir()
        wt.main(["propose", "--repo-path", str(repo), "--conv", "conv1",
                 "--action", "rename clearLayers() to clearAll()"])
        wt.main(["propose", "--repo-path", str(repo), "--conv", "conv1",
                 "--action", "bump timeout to 30s"])
        self.assertTrue((repo / "docs" / "walkietalkie").is_dir())
        log = (repo / "docs" / "walkietalkie" / "proposals.md").read_text()
        self.assertIn("Human approval required", log)
        self.assertIn("- [ ] 2026-06-25T10:00:00 (conv conv1): "
                      "rename clearLayers() to clearAll()", log)
        self.assertIn("bump timeout to 30s", log)
        self.assertEqual(log.count("# Walkie-talkie proposed actions"), 1)
        os.environ.pop("WALKIETALKIE_FAKE_TS", None)


if __name__ == "__main__":
    unittest.main()
