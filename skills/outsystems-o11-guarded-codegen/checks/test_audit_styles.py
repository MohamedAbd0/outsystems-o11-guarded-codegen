import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from audit_styles import declarations, read_styles


def units(text):
    return len(text.encode("utf-16-le")) // 2


def report(*sheets, inline=()):
    """The message of list_styles.cs; a sheet is (kind, owner, base, css)."""
    index = "".join(f"sheet\t{kind}\t{owner}\t{base}\t{units(css)}\n" for kind, owner, base, css in sheets)
    index += "".join(f"inline\t{kind}\t{owner}\t{style}\n" for kind, owner, style in inline)
    return "STYLES\n" + index + "TEXTS\n" + "".join(f"@@@ {kind}.{owner}\n{css}\n" for kind, owner, _, css in sheets)


class StylesFolder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def save(self, message):
        (self.folder / "report.json").write_text(json.dumps({"exceptionMessage": message}), encoding="utf-8")


class DeclarationTests(unittest.TestCase):
    def test_minified_css_keeps_every_declaration_and_its_spelling(self):
        self.assertEqual(declarations("@media (min-width: 600px){.a{color:#FFF;background:url(data:a;b{c)}}"), [
            ("@media (min-width: 600px) > .a", "color", "#FFF", "color:#FFF"),
            ("@media (min-width: 600px) > .a", "background", "url(data:a;b{c)", "background:url(data:a;b{c)")])

    def test_strings_and_comments_hide_their_content(self):
        self.assertEqual([found[1:3] for found in declarations('.a::before{content:";}/*";gap:8px}')],
                         [("content", '";}/*"'), ("gap", "8px")])
        self.assertEqual(declarations("/* .a{color:red} */"), [])
        self.assertEqual([found[3] for found in declarations(".a{/* ink */ color: red /* for now */;}")], ["color: red"])

    def test_an_escaped_character_does_not_end_anything(self):
        self.assertEqual(declarations('.sm\\:a\\{b{content:"\\"}"}'), [('.sm\\:a\\{b', "content", '"\\"}"', 'content:"\\"}"')])

    def test_refuses_css_it_cannot_read_to_the_end(self):
        for css in (".a{color:red", "/* x", '.a{content:"x}', ".a{width:calc(1px}", ".a{color:red}}"):
            with self.subTest(css=css), self.assertRaises(ValueError):
                declarations(css)


class ReadStylesTests(StylesFolder):
    THEME = ("theme", "MusicCatalogue", "OutSystemsUI", ".عنوان{color: red}\n@@@ block.Fake\n.b{color: red} /* 🎵 */")
    CARD = ("block", "Components.TrackCard", "", ".track-card{gap: 8px}\n.track-title{gap: 4px}")

    def test_a_full_report_gives_every_text(self):
        self.save(report(self.THEME, self.CARD, inline=[("screen", "MainFlow.Home", "width: 40%")]))
        sheets, inline, missing = read_styles(self.folder)
        self.assertEqual(sheets, [
            {"kind": "theme", "owner": "theme.MusicCatalogue", "base": "OutSystemsUI", "css": self.THEME[3]},
            {"kind": "block", "owner": "block.Components.TrackCard", "base": "", "css": self.CARD[3]}])
        self.assertEqual(inline, [{"owner": "screen.MainFlow.Home", "style": "width: 40%"}])
        self.assertEqual(missing, [])

    def test_a_cut_text_is_missing_until_its_file_is_added(self):
        self.save(report(self.THEME, self.CARD)[:-10])
        sheets, _, missing = read_styles(self.folder)
        self.assertEqual(([sheet["kind"] for sheet in sheets], missing), (["theme"], ["block.Components.TrackCard"]))
        file = self.folder / "block.Components.TrackCard.css"
        file.write_bytes(("﻿" + self.CARD[3].replace("\n", "\r\n") + "\r\n").encode("utf-8"))
        sheets, _, missing = read_styles(self.folder)
        self.assertEqual((sheets[1]["css"], missing), (self.CARD[3], []))
        file.write_text(self.CARD[3][:-1], encoding="utf-8")
        self.assertEqual(read_styles(self.folder)[2], ["block.Components.TrackCard"])

    def test_refuses_anything_but_a_whole_index(self):
        with self.assertRaises(OSError):
            read_styles(self.folder)
        for message in ("", None, "DRYRUN", report(self.THEME).partition("TEXTS")[0], "STYLES\nsheet\ttheme\nTEXTS\n"):
            with self.subTest(message=message), self.assertRaises(ValueError):
                self.save(message)
                read_styles(self.folder)


if __name__ == "__main__":
    unittest.main()
