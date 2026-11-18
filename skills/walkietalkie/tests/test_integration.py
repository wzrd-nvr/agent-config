import os, sys, unittest, tempfile, io, contextlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import wt  # noqa: E402


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["WALKIETALKIE_ROOT"] = self.tmp.name
        os.environ["WALKIETALKIE_FAKE_CODES"] = "C,m1,m2,m3,m4"
        wt._FAKE = None

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("WALKIETALKIE_ROOT", None)
        os.environ.pop("WALKIETALKIE_FAKE_CODES", None)

    def _new(self, conv):
        return Path(self.tmp.name) / "new" / conv

    def test_full_lifecycle(self):
        conv = "repoA__repoB__2026-06-25__C"
        wt.main(["start", "--from", "repoA / main", "--to", "repoB",
                 "--date", "2026-06-25", "--body", "q1"])
        s1 = self._new(conv) / "01__repoA__start__m1.md"
        self.assertTrue(s1.is_file())

        wt.main(["reply", "--to-file", str(s1), "--from", "repoB / main",
                 "--body", "a1"])
        s2 = self._new(conv) / "02__repoB__re__m2.md"
        self.assertTrue(s2.is_file())

        wt.main(["reply", "--to-file", str(s2), "--from", "repoA / main",
                 "--body", "q2"])
        s3 = self._new(conv) / "03__repoA__re__m3.md"
        self.assertTrue(s3.is_file())

        wt.main(["reply", "--to-file", str(s3), "--from", "repoB / main",
                 "--body", "done", "--close"])
        s4 = self._new(conv) / "04__repoB__close__m4.md"
        meta, _ = wt.parse_frontmatter(s4.read_text())
        self.assertEqual(meta["type"], "close")
        self.assertEqual(meta["turn"], 4)

        wt.main(["archive", "--conv", "C"])
        arch = Path(self.tmp.name) / "archive" / conv
        names = sorted(f.name for f in arch.glob("*.md"))
        self.assertEqual(names, [
            "01__repoA__start__m1.md", "02__repoB__re__m2.md",
            "03__repoA__re__m3.md", "04__repoB__close__m4.md"])
        self.assertFalse(self._new(conv).exists())
        self.assertFalse((Path(self.tmp.name) / "processed" / conv).exists())


if __name__ == "__main__":
    unittest.main()
