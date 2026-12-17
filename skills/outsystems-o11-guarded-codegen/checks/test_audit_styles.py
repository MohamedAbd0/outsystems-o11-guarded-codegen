import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from audit_styles import audit, declarations, read_styles
from lambda_kit import lint, replace_each, replaced, theme_editor_end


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


class AuditTests(StylesFolder):
    PART = '/* To modify this CSS, click "Open Theme Editor". */\n:root{--color-primary: #123456; color: #123456}\n'
    BASE = ":root{--color-text: #111; --token-space: 8px}"

    def audit(self, *sheets, base=BASE, exceptions=None, inline=()):
        """audit() of sheets given as {owner: css}, such as {"theme.Music": "..."}."""
        self.save(report(*((*owner.split(".", 1), "", css) for owner, css in sheets), inline=inline))
        return audit(self.folder, self.file("base.css", base), self.file("exceptions.json", exceptions and json.dumps(exceptions)))

    def file(self, name, text):
        if text is None:
            return None
        (self.folder / name).write_text(text, encoding="utf-8")
        return self.folder / name

    def test_equal_literals_are_one_finding_with_every_place(self):
        found = self.audit(("theme.Music", ".a{color:#FFF}\n.a{gap: 4px}"), ("block.Main.Card", "@media print{.b{color: #ffffff}}"))
        self.assertEqual(found["literals"], [
            {"value": "#ffffff", "count": 2, "variables": [], "places": [
                {"owner": "theme.Music", "selector": ".a", "property": "color", "spelling": "color:#FFF"},
                {"owner": "block.Main.Card", "selector": "@media print > .b", "property": "color", "spelling": "color: #ffffff"}]},
            {"value": "4px", "count": 1, "variables": [], "places": [
                {"owner": "theme.Music", "selector": ".a", "property": "gap", "spelling": "gap: 4px"}]}])
        self.assertEqual(found["outside_theme"], ["block.Main.Card"])

    def test_a_literal_names_the_variables_that_already_hold_its_value(self):
        found = self.audit(("theme.Music", self.PART + ":root{--brand: #123456; --x: #123456 !important}.a{color: #123456; gap: 8px}"))
        self.assertEqual([(literal["value"], literal["variables"]) for literal in found["literals"]],
                         [("#123456", ["--brand", "--color-primary"]), ("8px", ["--token-space"])])

    def test_a_variable_is_offered_only_where_it_can_be_read(self):
        for sheets, offered in (
                ([("theme.Music", ".dark{--ink:#fff}.buy{color:#fff}")], []),
                ([("theme.Music", "@media print{:root{--ink:#fff}}.buy{color:#fff}")], []),
                ([("theme.Music", ".buy{--ink:#fff;color:#fff}")], ["--ink"]),
                ([("theme.Music", ".buy{--ink:#fff;color:#fff}.sell{color:#fff}")], []),
                ([("theme.Music", "html, .dark{--ink:#fff}.buy{color:#fff}")], ["--ink"]),
                ([("theme.Music", ":root{--ink:#fff}"), ("block.Main.Card", ".buy{color:#fff}")], ["--ink"]),
                ([("block.Main.Card", ":root{--ink:#fff}"), ("theme.Music", ".buy{color:#fff}")], []),
                ([("theme.Music", ":root{--ink:#fff}.buy{color:#fff}:root{--ink:#000}")], []),
                ([("theme.Music", ":root{--token-space: 4px}.buy{gap: 8px}")], []),  # BASE gives it 8px
                ([("theme.Music", ".buy{--ink:#fff;color:#fff}:root{--ink:#000}")], ["--ink"]),
                ([("theme.Night", ":root{--ink:#fff}"), ("theme.Music", ".buy{color:#fff}")], [])):
            with self.subTest(sheets=sheets):
                self.assertEqual([literal["variables"] for literal in self.audit(*sheets)["literals"]], [offered])

    def test_colours_written_with_spaces_stay_apart(self):
        found = self.audit(("theme.Music", ":root{--k: rgb(11 0 0)}.a{color: rgb(1 10 0)}.b{color: rgb( 11  0 0 )}"))
        self.assertEqual([(literal["value"], literal["variables"]) for literal in found["literals"]],
                         [("rgb(1 10 0)", []), ("rgb(11 0 0)", ["--k"])])

    def test_what_counts_as_a_literal(self):
        for declaration, values in (
                ("border: 1px solid RGBA(0, 0, 0, .5)", ["rgba(0,0,0,.5)"]), ("background: White", ["white"]),
                ("margin-left: -8px", ["-8px"]), ("padding: 4px 8px 4px", ["4px", "8px"]), ("border-top-left-radius: .5rem", [".5rem"]),
                ("font-size: 12pt", ["12pt"]), ("padding: calc(var(--token-space) + 2px)", ["2px"]), ("fill: #abcd", ["#aabbccdd"]),
                ("--x: 8px", []), ("gap: 0", []), ("gap: 0px", []), ("width: 8px", []), ("color: transparent", []),
                ("padding: var(--token-space, calc(4px + 4px))", []), ("background: url(a.svg#fff)", []), ("content: '#fff'", []),
                ("color: rgba(var(--color-text), .5)", []), ("animation: red 2s", []), ("grid-area: gold", []), ("font: italic 14px/1.4 x", ["14px"]), ("grid-gap: 9px", ["9px"]),
                ("border: 1px solid lightgray", ["lightgray"]), ("color: oklch(60% .1 200)", ["oklch(60% .1 200)"]), ("color: LAB( 50% 1  2 / .5 )", ["lab(50% 1 2/.5)"]),
                ("background: var(--white)", []), ("background-image: image-set(red.png)", [])):
            with self.subTest(declaration=declaration):
                found = self.audit(("theme.Music", ".a{" + declaration + "}"), base=self.BASE + ":root{--white: #fff}")
                self.assertEqual(sorted(literal["value"] for literal in found["literals"]), sorted(values))

    def test_a_variable_defined_twice_under_one_selector(self):
        found = self.audit(("theme.Music", ":root{--ink:#111}.a{gap:0}:root{--ink:#222}"))
        self.assertEqual(found["defined_twice"], [{"variable": "--ink", "owner": "theme.Music", "selector": ":root", "count": 2}])

    def test_a_variable_may_be_defined_again_for_another_case(self):
        for sheets in ([("theme.Music", ":root{--ink:#111}@media print{:root{--ink:#222}}")],
                       [("theme.Music", self.PART + self.PART + ":root{--color-primary:#222}")],
                       [("theme.Music", ":root{--ink:#111}"), ("theme.Night", ":root{--ink:#222}")]):
            with self.subTest(sheets=sheets):
                self.assertEqual(self.audit(*sheets)["defined_twice"], [])

    def test_the_generated_part_defines_variables_and_has_no_findings(self):
        found = self.audit(("theme.Music", self.PART + ".a{color: var(--color-primary)}"))
        self.assertEqual((found["literals"], found["undefined"], found["not_checked"]), ([], [], []))

    def test_a_variable_used_but_defined_nowhere(self):
        css = ".a{gap: var(--gone); margin: var( --gone-too ,1px); color: var(--color-text)}"
        found = self.audit(("theme.Music", css))
        self.assertEqual(found["undefined"], [{"variable": "--gone", "places": [
            {"owner": "theme.Music", "selector": ".a", "property": "gap", "spelling": "gap: var(--gone)"}]}])

    def test_says_which_checks_did_not_run(self):
        used = ".a{gap: var(--gone)}"
        found = self.audit(("theme.Music", used), base=None)
        self.assertEqual((found["undefined"], len(found["not_checked"])), ([], 1))
        self.assertIn("--base", found["not_checked"][0])
        found = self.audit(("block.Main.Card", used))
        self.assertEqual(found["undefined"], [])
        self.assertIn("no theme of its own", " ".join(found["not_checked"]))
        self.save(report(("theme", "Music", "", used), ("block", "Main.Card", "", ":root{--gone: 1px}"))[:-8])
        found = audit(self.folder, self.file("base.css", self.BASE))
        self.assertEqual(found["undefined"], [])
        self.assertIn("block.Main.Card", " ".join(found["not_checked"]))

    def test_the_base_tells_the_generation(self):
        for base, generation in ((":root{--font-size-base: 16px}", "classic"), (":root{--color-text: #111}", "3.x"),
                                 (":root{--font-size-base: 16px; --color-text: #111}", "unknown"), (None, "unknown")):
            with self.subTest(base=base):
                self.assertEqual(self.audit(("theme.Music", ""), base=base)["generation"], generation)

    EXCEPTIONS = [
        {"kind": "literal", "owner": "theme.Music", "selector": ".a", "property": "color", "value": "#FFF", "reason": "brand"},
        {"kind": "variable", "owner": "theme.Music", "variable": "--progress", "reason": "set by a client action"},
        {"kind": "variable", "owner": "theme.Music", "variable": "--ink", "reason": "old browsers"},
        {"kind": "inline", "owner": "screen.Main.Home", "style": "width: 40%", "reason": "row data"},
        {"kind": "placement", "owner": "block.Main.Card", "reason": "used by another module"}]
    SHEETS = (("theme.Music", ":root{--ink: #111; --ink: #222}.a{color: #ffffff; width: var(--progress)}"), ("block.Main.Card", ".b{gap: 0}"))

    def test_an_exception_removes_its_finding_and_a_stale_one_is_reported(self):
        inline = [("screen", "Main.Home", "width: 40%")]
        before, after = (self.audit(*self.SHEETS, inline=inline, exceptions=entries) for entries in (None, self.EXCEPTIONS))
        for kind in ("literals", "defined_twice", "undefined", "outside_theme", "inline_styles"):
            self.assertEqual((len(before[kind]), after[kind]), (1, []), kind)
        self.assertEqual(after["unused_exceptions"], [])
        stale = dict(self.EXCEPTIONS[0], selector=".gone")
        self.assertEqual(self.audit(*self.SHEETS, exceptions=[stale])["unused_exceptions"], [stale])

    def test_an_exception_is_not_stale_when_its_check_did_not_run(self):
        self.assertEqual(self.audit(("theme.Music", ""), base=None, exceptions=self.EXCEPTIONS[1:2])["unused_exceptions"], [])

    def test_refuses_an_exception_without_a_reason_or_with_another_shape(self):
        for entries in ({}, ["x"], [{}], [dict(self.EXCEPTIONS[1], reason=" ")], [dict(self.EXCEPTIONS[1], kind="colour")],
                        [dict(self.EXCEPTIONS[1], selector=".a")], [dict(self.EXCEPTIONS[4], owner=3)]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.file("exceptions.json", json.dumps(entries))
                self.save(report())
                audit(self.folder, None, self.folder / "exceptions.json")

    def run_tool(self, *options):
        return subprocess.run([sys.executable, str(ROOT / "tools" / "audit_styles.py"), str(self.folder), *options],
                              capture_output=True, env=dict(os.environ, PYTHONIOENCODING="cp1252"))

    def test_exit_codes(self):
        base = ("--base", str(self.file("base.css", self.BASE)))
        clean, literal = ("theme", "Music", "", ".a{gap: 0}"), ("theme", "Music", "", ".عنوان{gap: 4px}")
        for message, options, code in (
                (report(clean), base, 0), (report(literal), base, 1), (report(literal), (), 1), (report(clean), (), 2),
                (report(clean)[:-4], base, 2), (report(), base, 2), (report(clean)[:9], base, 2)):
            with self.subTest(message=message, options=options):
                self.save(message)
                self.assertEqual(self.run_tool(*options).returncode, code)
        self.save(report(literal))
        self.assertIn(".عنوان", self.run_tool().stdout.decode("utf-8"))

    def test_broken_css_is_refused_with_its_owner(self):
        self.save(report(("block", "Main.Card", "", ".a{gap: 4px")))
        run = self.run_tool()
        self.assertEqual((run.returncode, run.stdout), (2, b""))
        self.assertIn(b"block.Main.Card", run.stderr)


class GuideTests(StylesFolder):
    def test_the_guide_examples_run_and_agree(self):
        guide = (ROOT / "guides" / "theme.md").read_text(encoding="utf-8")
        change, read_back = re.findall(r"```python\n(.*?)```", guide, re.S)
        entries = json.loads(re.search(r"```json\n(.*?)```", guide, re.S)[1])
        names = {"replace_each": replace_each, "replaced": replaced, "theme_editor_end": theme_editor_end, "read_styles": read_styles}
        exec(change, names)
        self.assertEqual(lint("eSpace => {\n" + names["edit"] + "\n}"), [])
        twice = eval(re.search(r"such as `(\(.*?\))`\.\n", guide)[1])
        self.assertEqual(replaced(":root{--ink: #111; --gap: 8px}:root{--ink: #222}", [twice], whole_sheet=True),
                         ":root{--gap: 8px}:root{--ink: #222}")
        sheet = AuditTests.PART + ".a{color: #1a79cb}" * 4 + ".btn-play{background: #1a79cb}"
        after = AuditTests.PART + replaced(sheet, names["SWAPS"], append=names["VARIABLES"])  # Studio added a copy of its part
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder)
        for folder, css in (("styles", sheet), ("after", after.rstrip())):
            self.folder = Path(folder)
            self.folder.mkdir()
            self.save(report(("theme", "MusicCatalogue", "", css)))
        exec(read_back, names)
        Path("exceptions.json").write_text(json.dumps(entries), encoding="utf-8")
        self.assertEqual(len(audit("styles", None, "exceptions.json")["unused_exceptions"]), 3)


if __name__ == "__main__":
    unittest.main()
