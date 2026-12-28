"""The stand-in for wl-copy and wl-paste, with made-up clipboard programs. It must never lose the text."""
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "packaging/clipboard.sh"
XCLIP = """#!/bin/sh
echo "$@" >> "$BOX/asked"
[ -z "${BROKEN:-}" ] || { echo "Error: Can't open display" >&2; exit 1; }
case "$*" in
    *-i) cat > "$BOX/clip" ;;
    *TARGETS) [ -e "$BOX/clip" ] || { echo "Error: target TARGETS not available" >&2; exit 1; }; printf 'TIMESTAMP\\nTARGETS\\n%s\\n' "${HAS:-UTF8_STRING}" ;;
    *"${LACKS:-nothing}"*) echo "Error: target $LACKS not available" >&2; exit 1 ;;
    *) cat "$BOX/clip" ;;
esac
"""


class Clipboard(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.box = Path(folder.name)
        (self.box / "xclip").write_text(XCLIP)
        (self.box / "real").write_text('#!/bin/sh\necho "real $*"\n[ -t 0 ] || cat > "$BOX/real-got"\n')
        for tool in ("wl-copy", "wl-paste"):
            (self.box / tool).write_text(SCRIPT.read_text().replace("/usr/bin/${0##*/}", str(self.box / "real")))
        for f in self.box.iterdir():
            f.chmod(0o755)

    def call(self, tool, *args, said="", **more):
        env = {"PATH": f"{self.box}:/usr/bin:/bin", "BOX": str(self.box), "XDG_RUNTIME_DIR": str(self.box), **more}
        r = subprocess.run([self.box / tool, *args], input=said.encode(), capture_output=True, env=env, timeout=10)
        self.assertEqual([f.name for f in self.box.glob("wordkeep-clipboard*")], [], "the text stays behind in a file")
        return r.returncode, r.stdout.decode(), r.stderr.decode()

    def test_text_goes_there_and_back_unchanged(self):
        text = "Çok güzel, “dünya”\n  $HOME `x` \\n\n\n"
        self.assertEqual(self.call("wl-copy", "--type", "text/plain;charset=utf-8", said=text)[0], 0)
        self.assertEqual(self.call("wl-paste", "--list-types")[1], "UTF8_STRING\n")
        self.assertEqual(self.call("wl-paste", "--no-newline", "--type", "text/plain;charset=utf-8")[1], text)
        self.assertIn("-t UTF8_STRING", (self.box / "asked").read_text())

    def test_a_picture_keeps_its_type(self):
        self.call("wl-copy", "--type", "image/png", said="x")
        self.assertEqual(self.call("wl-paste", "--list-types", HAS="image/png")[1], "image/png\n")
        self.assertIn("-t image/png -i", (self.box / "asked").read_text())

    def test_an_empty_clipboard_says_what_the_engine_knows(self):
        self.assertEqual(self.call("wl-paste", "--list-types"), (1, "", "Nothing is copied\n"))

    def test_text_under_another_name_is_not_an_empty_clipboard(self):
        self.call("wl-copy", "--type", "text/plain", said="theirs")
        read = ("--no-newline", "--type", "text/plain")
        self.assertEqual(self.call("wl-paste", *read, HAS="text/plain", LACKS="UTF8_STRING")[:2], (0, "theirs"))
        self.assertEqual(self.call("wl-paste", *read, HAS="odd", LACKS="-o -t")[1], "real --no-newline --type text/plain\n")  # there is something, so it is never called empty
        self.assertEqual(self.call("wl-paste", "--list-types", HAS="odd")[1], "real --list-types\n")

    def test_half_a_text_is_never_handed_out(self):
        (self.box / "cat").write_text("#!/bin/sh\nhead -c 3\nexit 1\n")  # as on a full disk
        (self.box / "cat").chmod(0o755)
        self.assertEqual(self.call("wl-copy", "--type", "text/plain", said="my words")[0], 1)
        self.assertFalse((self.box / "asked").exists())

    def test_when_it_fails_the_real_one_gets_the_same_text(self):
        self.assertEqual(self.call("wl-copy", "--type", "text/plain", said="my words", BROKEN="1")[0], 0)
        self.assertEqual((self.box / "real-got").read_text(), "my words")
        self.assertEqual(self.call("wl-paste", "--list-types", BROKEN="1")[1], "real --list-types\n")

    def test_what_it_does_not_know_goes_to_the_real_one(self):
        self.assertEqual(self.call("wl-paste", "--watch", "cat")[1], "real --watch cat\n")


if __name__ == "__main__":
    unittest.main()
