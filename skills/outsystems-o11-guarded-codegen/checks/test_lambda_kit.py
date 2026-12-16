import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from lambda_kit import (append_once, body, choose, combine, compile_check, cs, dry_run, find, layout, lint,
                        os_literal, os_text, remove_client_action, replace_each, replace_once, replaced, require_resolved,
                        require_unset, theme_editor_end)


class QuotingTests(unittest.TestCase):
    def test_cs_round_trips_and_has_no_raw_line_breaks(self):
        for value in ['Say "hi"', "back\\slash", "line\nbreak", "سلام", "a b\u0085c"]:
            literal = cs(value)
            self.assertEqual(json.loads(literal), value)
            for raw in "\n\r\u0085  ":
                self.assertNotIn(raw, literal)

    def test_outsystems_literal_doubles_quotes(self):
        self.assertEqual(os_literal('Copper "Live" Moon'), '"Copper ""Live"" Moon"')

    def test_outsystems_literal_keeps_line_breaks_out_of_the_literal(self):
        self.assertEqual(os_literal("one\r\ntwo"), '"one" + NewLine() + "two"')
        self.assertEqual(os_literal("one\rtwo"), '"one" + NewLine() + "two"')  # a lone CR is a line break too

    def test_cs_escapes_the_unicode_line_separators(self):
        self.assertEqual(cs("a\u2028b\u2029c"), '"a\\u2028b\\u2029c"')

    def test_nested_layers(self):
        # The C# string carries the OutSystems literal unchanged.
        self.assertEqual(json.loads(os_text('A "B"')), '"A ""B"""')

    def test_rejects_non_text(self):
        for fn in (cs, os_literal):
            with self.assertRaises(TypeError):
                fn(None)


class ComposeTests(unittest.TestCase):
    a = 'eSpace => {\n    var x = 1;\n}'
    b = 'eSpace => {\n    var x = 2;\n}'

    def test_each_stage_gets_its_own_scope_in_order(self):
        code = combine(self.a, self.b)
        self.assertTrue(code.startswith("eSpace => {") and code.endswith("}"))
        self.assertEqual(code.count("var x"), 2)  # same local name is legal only in separate scopes
        self.assertLess(code.index("x = 1"), code.index("x = 2"))
        self.assertEqual(code.count("{"), code.count("}"))

    def test_rejects_fragments(self):
        for bad in ("var x = 1;", "x => { }", ""):
            with self.assertRaises(ValueError):
                body(bad)
        with self.assertRaises(ValueError):
            combine()


class ReplaceOnceTests(unittest.TestCase):
    def test_guard_precedes_assignment(self):
        code = replace_once("theme.StyleSheet", ".badge{display:none}", "", "hidden badge")
        self.assertLess(code.index("throw"), code.index("theme.StyleSheet = "))
        self.assertIn('"Marker missing or not unique: hidden badge"', code)
        self.assertNotIn("System.", code)  # the Studio sandbox rejects System.* names
        self.assertIn("StringComparison.Ordinal", code)  # culture-free search, matters for Arabic text

    def test_rejects_unsafe_target_and_self_containing_replacement(self):
        with self.assertRaises(ValueError):
            replace_once("theme.StyleSheet; eSpace.Delete()", "a", "b", "x")
        with self.assertRaises(ValueError):
            replace_once("theme.StyleSheet", ".a{}", ".a{} .b{}", "x")

    def test_composes_inside_a_stage(self):
        stage = "eSpace => {\n" + replace_once("theme.StyleSheet", "a", "b", "x") + "\n}"
        code = combine(stage, stage)
        self.assertTrue(code.endswith("}"))
        self.assertEqual(code.count("{"), code.count("}"))

    def test_empty_marker_rejected(self):
        with self.assertRaises(ValueError):
            replace_once("theme.StyleSheet", "", "x", "nothing")

    def test_a_marker_that_occurs_twice_is_refused(self):
        code = replace_once("theme.StyleSheet", ".badge{display:none}", "", "hidden badge")
        self.assertIn("if (rAt < 0 || rText.IndexOf(rMarker, rAt + 1, StringComparison.Ordinal) >= 0)", code)


def run_csharp(cases):
    """What each (style sheet, C# statements) leaves in theme.StyleSheet, or REFUSED and the message."""
    runs = "\n".join("{ var theme = new Theme { StyleSheet = " + cs(sheet) + " };\ntry {\n" + code
                     + '\nConsole.Write(theme.StyleSheet); } catch (Exception e) { Console.Write("REFUSED " + e.Message); } Console.Write("\\u0001"); }'
                     for sheet, code in cases)
    with tempfile.TemporaryDirectory() as folder:
        source, program = Path(folder, "run.cs"), Path(folder, "run.exe")
        source.write_text("using System;\nclass Theme { public string StyleSheet; }\nclass Run { static void Main() {\n"
                          "Console.OutputEncoding = new System.Text.UTF8Encoding(false);\n" + runs + "\n} }", encoding="utf-8")
        subprocess.run(["csc", "-nologo", "-codepage:65001", f"-out:{program}", str(source)], check=True, capture_output=True)
        return subprocess.run(["mono", str(program)], check=True, capture_output=True).stdout.decode("utf-8").split("\x01")[:-1]


class AppendOnceTests(unittest.TestCase):
    def test_refuses_a_second_run_before_it_writes(self):
        code = append_once("theme.StyleSheet", ".track-card{padding:16px}", "track card rule")
        self.assertLess(code.index('throw new Exception("Already present: track card rule")'), code.index("theme.StyleSheet = "))
        self.assertIn('var aNew = ".track-card{padding:16px}";', code)
        self.assertEqual(lint("eSpace => {\n" + code + "\n}"), [])

    @unittest.skipUnless(shutil.which("csc") and shutil.which("mono"), "needs csc and mono")
    def test_refuses_only_text_that_is_there_or_lost_its_first_characters(self):
        part, rule = ReplaceEachTests.PART, "a{color: red}\n.b{gap: 0}"
        cases = [(sheet, rule, refused) for sheet, refused in (
            (rule, True), (rule.replace("\n", "\r\n"), True), (part + "\n" + rule, True), (part + rule[1:], True), (part + "\n" + rule[2:], True),
            (part + ".c{gap: 0}\n" + rule, True), (".nav li{color: red}\n.b{gap: 0}", False), (part + ".nav li{color: red}\n.b{gap: 0}", False),
            ("", False), (part, False))]
        results = run_csharp([(sheet, append_once("theme.StyleSheet", text, "x")) for sheet, text, _ in cases])
        for (sheet, text, refused), result in zip(cases, results):
            with self.subTest(sheet=sheet):
                self.assertEqual(result.startswith("REFUSED Already present"), refused, result)
                self.assertTrue(refused or result.endswith(text + "\n"))

    def test_lint_reports_a_style_sheet_written_twice(self):
        once = append_once("theme.StyleSheet", ".a{}", "a")
        again = replace_once("theme.StyleSheet", ".b{}", "", "b")
        other = append_once("card.StyleSheet", ".c{}", "c")
        self.assertEqual(lint(combine("eSpace => {\n" + once + "\n}", "eSpace => {\n" + other + "\n}")), [])
        problems = lint(combine("eSpace => {\n" + once + "\n}", "eSpace => {\n" + again + "\n}"))
        self.assertEqual(len(problems), 1)
        self.assertIn("theme.StyleSheet is written more than once.", problems[0])

    def test_rejects_unsafe_target_and_empty_text(self):
        for target, text in (("theme.StyleSheet; eSpace.Delete()", ".a{}"), ("theme.StyleSheet", "  "), ("theme.StyleSheet", "ab")):
            with self.subTest(text=text), self.assertRaises(ValueError):
                append_once(target, text, "x")


class ReplaceEachTests(unittest.TestCase):
    PART = '/*  To modify this CSS, click "Open Theme Editor".  */\n:root {\n    --color-primary: #fff;\n    color: #fff;\n}\n'
    # Studio was seen to keep several copies of its generated part, so there are two here.
    SHEET = (PART + PART + ".a{color: #fff; background-color: #fff}\n.b{color: #ffffff}\n.c{\n  gap: 1px;\n  color: #fff;\n}\n"
             "/* color: #fff; */\n.d{color: #fff !important}\n.عنوان{color: red}\n.e{color: red}")
    INK = [("color: #fff", "color: var(--ink)", 2)]
    ROOT = ".start{}\n:root{--ink: #fff}"
    # sheet, swaps, options: what both languages must agree on.
    ACCEPTED = (
        (SHEET, INK, {}),
        (SHEET, INK, {"append": ROOT}),
        (SHEET, [("gap: 1px;\n  color: #fff", "gap: var(--gap);\n  color: var(--ink)", 1), ("color: #ffffff", "color: var(--ink)", 1)], {}),
        (SHEET, [("color: #fff", "color: var(--ink)", 2), ("background-color: #fff", "background-color: var(--paper)", 1)], {}),
        (SHEET, [(".عنوان{color: red", ".عنوان{color: var(--warn)", 1)], {}),
        (".a{color:red}", [("color:red", "color:var(--warn)", 1)], {"whole_sheet": True}),
        (SHEET, INK, {"append": "h1{color: red}"}),  # the sheet ends with .e{color: red}
    )
    REFUSED = (
        (SHEET, [("color: #fff", "color: var(--ink)", 3)], {}),
        (SHEET, [("gap: 2px", "gap: var(--gap)", 1)], {}),
        (".a{color: #fff} .b{color: #fff}", INK, {}),
        (SHEET + "\n" + ROOT, INK, {"append": ROOT}),
        (PART + ROOT[2:] + SHEET[len(PART + PART):], INK, {"append": ROOT}),
    )

    def test_changes_whole_declarations_after_the_generated_part(self):
        own = self.SHEET[2 * len(self.PART):]
        self.assertEqual(replaced(self.SHEET, self.INK), self.PART * 2 + own.replace(
            ".a{color: #fff", ".a{color: var(--ink)").replace("  color: #fff;\n}", "  color: var(--ink);\n}"))

    def test_accepts_what_it_can_do_exactly(self):
        for sheet, swaps, options in self.ACCEPTED:
            with self.subTest(swaps=swaps, options=options):
                self.assertNotEqual(replaced(sheet, swaps, **options), sheet)

    def test_one_of_two_equal_declarations_can_be_named_by_its_selector(self):
        self.assertEqual(replaced(".a{color: red}\n.b{color: red}", [(".b{color: red", ".b{color: var(--warn)", 1)], whole_sheet=True),
                         ".a{color: red}\n.b{color: var(--warn)}")

    def test_refuses_what_it_cannot_do_exactly(self):
        for sheet, swaps, options in self.REFUSED:
            with self.subTest(swaps=swaps, end=sheet[-20:]), self.assertRaises(ValueError):
                replaced(sheet, swaps, **options)

    def test_rejects_swaps_that_are_unsafe_to_emit(self):
        good = ("color: red", "color: var(--warn)", 1)
        for target, swaps, append in (
                ("theme.StyleSheet; eSpace.Delete()", [good], ""),
                ("theme.StyleSheet", [], ""),
                ("theme.StyleSheet", [(" ", "x", 1)], ""),
                ("theme.StyleSheet", [("color: red", "color: blue", 0)], ""),
                ("theme.StyleSheet", [good], "ab"),
                ("theme.StyleSheet", [good, good], ""),
                ("theme.StyleSheet", [good, (".b{color: red", ".b{color: blue", 1)], ""),
                ("theme.StyleSheet", [("color: red", "gap: 0; color: red", 1)], ""),
                ("theme.StyleSheet", [good, ("color: blue", "color: red", 1)], "")):
            with self.subTest(swaps=swaps, append=append), self.assertRaises(ValueError):
                replace_each(target, swaps, "x", append=append)

    def test_writes_the_sheet_once_after_every_check(self):
        code = replace_each("theme.StyleSheet", self.INK, "ink", append=self.ROOT)
        self.assertEqual(lint("eSpace => {\n" + code + "\n}"), [])
        self.assertEqual(code.count("theme.StyleSheet = "), 1)
        self.assertLess(code.rindex("throw new Exception("), code.index("theme.StyleSheet = "))

    @unittest.skipUnless(shutil.which("csc") and shutil.which("mono"), "needs csc and mono")
    def test_the_csharp_does_what_the_python_twin_does(self):
        cases = [(sheet.replace("\n", ending), swaps, options)
                 for sheet, swaps, options in self.ACCEPTED + self.REFUSED for ending in ("\n", "\r\n")]
        # What a real theme looked like: the generated part with \\r\\n, the rest with \\n.
        cases.append((self.SHEET.replace(self.PART, self.PART.replace("\n", "\r\n")), *self.ACCEPTED[2][1:]))
        results = run_csharp([(sheet, replace_each("theme.StyleSheet", swaps, "x", **options)) for sheet, swaps, options in cases])
        self.assertEqual(len(results), len(cases))
        for (sheet, swaps, options), result in zip(cases, results):
            with self.subTest(swaps=swaps, options=options, windows="\r" in sheet):
                try:
                    expected = replaced(sheet.replace("\r", ""), swaps, **options)
                except ValueError:
                    self.assertTrue(result.startswith("REFUSED "), result)
                else:
                    self.assertEqual(result.replace("\r", ""), expected)
                    if "whole_sheet" not in options:  # the generated part keeps every byte
                        end = theme_editor_end(sheet)
                        self.assertEqual(result[:end], sheet[:end])


class CodeQualityLintTests(unittest.TestCase):
    def wrap(self, statement):
        return "eSpace => {\n" + statement + "\n}"

    def test_reports_an_inline_style_unless_the_user_approved_it(self):
        for statement in ('card.CustomStyle = "margin-top: 8px";',
                          'var width = bar.CreateExtendedProperty();\nwidth.Property = "Style";\nwidth.SetValue("\"width:\" + Share");'):
            with self.subTest(statement=statement):
                problems = lint(self.wrap(statement))
                self.assertEqual(len(problems), 1)
                self.assertIn("inline style", problems[0])
                self.assertEqual(lint(self.wrap(statement), allow_inline_style=True), [])
                self.assertEqual(len(lint(self.wrap(statement), allow_custom_code=True)), 1)
                both = lint(self.wrap(statement + "\nflow.CreateScript(\"Meter\");"), allow_inline_style=True)
                self.assertTrue(any("a Script" in problem for problem in both), both)

    def test_leaves_classes_cleared_styles_and_other_attributes_alone(self):
        for statement in ('card.SetStyle("\"card card-wide\"");', "card.CustomStyle = null;",
                          'var name = icon.CreateExtendedProperty();\nname.Property = "aria-label";\nname.SetValue("\"Play\"");'):
            with self.subTest(statement=statement):
                self.assertEqual(lint(self.wrap(statement)), [])

    def test_reports_the_user_identity_passed_as_an_argument(self):
        problems = lint(self.wrap('use.SetArgumentValue(card.InputParameters.Single(input => input.Name == "OwnerId"), "GetUserId()");'))
        self.assertEqual(len(problems), 1)
        self.assertIn("GetUserId() is passed as an argument", problems[0])

    def test_leaves_the_user_identity_in_a_filter_or_another_statement_alone(self):
        for statement in ('tracks.AddFilter("Track.OwnerId = GetUserId()");',
                          'use.SetArgumentValue(titleInput, "Title");\nowner.SetValue("GetUserId()");'):
            with self.subTest(statement=statement):
                self.assertEqual(lint(self.wrap(statement)), [])


class GuardTests(unittest.TestCase):
    def test_choose_quotes_both_values(self):
        self.assertEqual(choose("UseEnglish", 'Say "hi"', "قل"), 'If(UseEnglish, "Say ""hi""", "قل")')
        with self.assertRaises(ValueError):
            choose("", "a", "b")

    def test_find_throws_unless_exactly_one(self):
        code = find("badge", "block.Widgets", 'Odd "Name"', "expression")
        self.assertLess(code.index("badgeFound.Count != 1"), code.index("var badge = badgeFound[0];"))
        self.assertIn(cs('Odd "Name"'), code)  # the name arrives quoted, never pasted in raw
        with self.assertRaises(ValueError):
            find("not a name", "x", "y", "z")

    def test_expression_checks(self):
        # Exact text: an inverted condition here would overwrite hand edits or pass broken expressions.
        self.assertEqual(require_unset("title.Value", "Title"),
                         'if (title.Value != null && !string.IsNullOrEmpty(title.Value.Text) && title.Value.Text != "\\"\\"")\n'
                         '    throw new Exception("Title already has a value: " + title.Value.Text);')
        self.assertEqual(require_resolved("title.Value", "Title"),
                         'if (title.Value == null || title.Value.Type == null)\n'
                         '    throw new Exception("Title did not resolve: " + (title.Value == null ? "(not set)" : title.Value.Text));')

    def test_delete_refuses_before_it_deletes(self):
        code = remove_client_action("LegacyPlay")
        for guard in ("dOld.Count != 1", ".Public", ".Function", "dCalls > 0"):
            self.assertLess(code.index(guard), code.index(".Delete()"))
        self.assertEqual(code.count(".Delete()"), 1)
        self.assertIn("eSpace.GetAllDescendantsOfType<OutSystems.Model.Logic.Nodes.IExecuteClientActionNode>", code)
        for refusal in ("if (dOld[0].Public) throw", "if (dOld[0].Function) throw", "if (dCalls > 0) throw"):
            self.assertIn(refusal, code)


class LayoutTests(unittest.TestCase):
    def test_layout_only_moves_nodes(self):
        code = layout("save")
        self.assertEqual(code.count("{"), code.count("}"))
        self.assertIn("var lNodes = save.Nodes", code)
        import re
        written = set(re.findall(r"\w\.(\w+) = ", code))  # every property the block assigns
        self.assertEqual(written, {"HorizontalPosition", "VerticalPosition"})
        for forbidden in ("Create", ".Delete(", "Target =", "SetCondition"):
            self.assertNotIn(forbidden, code)
        with self.assertRaises(ValueError):
            layout("save; eSpace")

    def test_layout_keeps_the_true_branch_straight_and_stops_on_loops(self):
        code = layout("save")
        for line in ("if (lNode == null || lPath.Contains(lNode)) return;",  # a back edge ends the walk
                     "lMain = lIf.TrueTarget;", "lSides.Add(lIf.FalseTarget);",
                     "lVisit(lMain, lHere, lR + 1);", "lVisit(lSide, lRight + 1, lR + 1);"):
            self.assertIn(line, code)


class WrapperTests(unittest.TestCase):
    code = 'eSpace => {\n    var x = 1;\n}'

    def test_compile_check_runs_nothing_and_dry_run_saves_nothing(self):
        check = compile_check(self.code)
        self.assertLess(check.index("if (eSpace == null) {"), check.index("var x = 1;"))
        self.assertTrue(check.endswith('throw new Exception("COMPILED");\n}'))
        dry = dry_run(self.code)
        self.assertLess(dry.index("var x = 1;"), dry.index('throw new Exception("DRYRUN");'))
        self.assertTrue(dry.endswith("}"))


class CommandLineTests(unittest.TestCase):
    tool = str(ROOT / "tools" / "lambda_kit.py")

    def run_tool(self, mode, text, **env):
        return subprocess.run([sys.executable, self.tool, mode, "-"], input=text.encode("utf-8"),
                              capture_output=True, env=dict(os.environ, **env))

    def test_exit_codes(self):
        self.assertEqual(self.run_tool("lint", 'eSpace => {\n}').returncode, 0)
        self.assertEqual(self.run_tool("lint", 'eSpace => {\neSpace.Save(p);\n}').returncode, 1)
        self.assertEqual(self.run_tool("dry-run", "not a lambda").returncode, 2)

    def test_each_mode_emits_its_own_wrapper(self):
        self.assertTrue(self.run_tool("compile-check", 'eSpace => {\n}').stdout.endswith(b'throw new Exception("COMPILED");\n}'))
        self.assertTrue(self.run_tool("dry-run", 'eSpace => {\n}').stdout.endswith(b'throw new Exception("DRYRUN");\n}'))

    def test_arabic_and_a_byte_order_mark_survive_any_console_encoding(self):
        code = 'eSpace => {\nbadge.SetValue("\\"صريح\\"");\n}'
        run = self.run_tool("dry-run", "\ufeff" + code, PYTHONIOENCODING="cp1252")
        self.assertEqual(run.stdout.decode("utf-8"), dry_run(code))

    def test_the_shipped_lambda_keeps_the_host_contract(self):
        listing = (ROOT / "tools" / "list_blocks.cs").read_bytes().decode("utf-8")
        self.assertEqual(lint(listing), [])

    def test_style_listing_reads_and_never_writes(self):
        listing = (ROOT / "tools" / "list_styles.cs").read_bytes().decode("utf-8")
        self.assertEqual(lint(listing), [])
        for part in ("throw new Exception(", "eSpace.MobileThemes", '"TEXTS\\n"',
                     "GetAllDescendantsOfType<OutSystems.Model.IExtendedProperty>()"):
            self.assertIn(part, listing)
        self.assertIn("if (!string.IsNullOrWhiteSpace(style))", listing)  # a null would lose the report, a blank is no finding
        self.assertIsNone(re.search(r"\.(StyleSheet|CustomStyle)\s*=(?!=)", listing))


class LintTests(unittest.TestCase):
    def problems(self, statements, **options):
        return lint("eSpace => {\n" + statements + "\n}", **options)

    def test_clean_code_passes(self):
        self.assertEqual(self.problems('var frame = card.CreateWidget<X.IContainer>("CardFrame");'), [])

    def test_names_say_what_the_element_is_for(self):
        for bad in ('card.CreateWidget<X.IContainer>();', 'card.CreateWidget<X.IContainer>("Container2");',
                    'flow.CreateBlock("my block");', 'card.CreateLocalVariable("Temp");',
                    'card.CreateWidget<X.IExpression>("Label");', 'card.CreateInputParameter("Text2");',
                    'card.CreateWidget<X.IButton>("Play\\x41");'):  # an escape is reported, not a crash
            with self.subTest(bad=bad):
                self.assertEqual(len(self.problems(bad)), 1)
        # an expression is not a name
        self.assertEqual(self.problems('stop.CreateAssignment("IsPlaying", "False");'), [])
        # an input or variable may be named after the plain thing it carries
        self.assertEqual(self.problems('card.CreateInputParameter("Label");\ncard.CreateLocalVariable("Value");'), [])

    def test_custom_code_is_reported_unless_allowed(self):
        for bad in ("var js = act.CreateNode<N.IJavaScriptNode>(\"RunScript\");\n" + layout("act"),
                    'var html = card.CreateWidget<X.IAdvancedHtml>("RawMarkup");',
                    'card.SetOnRenderJavascript("alert(1)");', 'card.JavaScript="alert(1)";'):
            with self.subTest(bad=bad):
                self.assertEqual(len(self.problems(bad)), 1)
                self.assertEqual(self.problems(bad, allow_custom_code=True), [])
        # the words inside a text value are not code
        self.assertEqual(self.problems('title.SetValue("\\"IJavaScriptNode Console. System.IO\\"");'), [])

    def test_every_action_with_nodes_is_laid_out_and_labelled(self):
        nodes = 'var begin = save.CreateNode<N.IStartNode>();\nvar check = save.CreateNode<N.IIfNode>();'
        self.assertEqual(len(self.problems(nodes)), 2)  # no layout, no label
        self.assertEqual(self.problems(nodes + '\ncheck.Label = "HasTitle";\n' + layout("save")), [])
        # an action the user asked not to rearrange is exempt from layout, never from Labels
        self.assertEqual(len(self.problems(nodes, keep_layout=("save",))), 1)

    def test_one_stage_cannot_hide_the_gaps_of_another(self):
        def stage(extra):
            return ('eSpace => {\nvar save = card.CreateScreenAction("SaveTrack");\n'
                    'var check = save.CreateNode<N.IIfNode>();\n' + extra + '\n}')
        good, bad = stage('check.Label = "HasTitle";\n' + layout("save")), stage("")
        self.assertEqual(lint(good), [])
        self.assertEqual(lint(combine(good, good)), [])
        self.assertEqual(len(lint(combine(good, bad, good))), 2)  # same variable names, separate scopes

    def test_host_contract(self):
        self.assertTrue(lint("eSpace => {\n}\n"))  # trailing newline
        self.assertEqual(len(self.problems("eSpace.Save(path);")), 1)
        self.assertEqual(len(self.problems("eSpace . Save (path);")), 1)
        # an early return skips the host's save; a return inside a nested lambda does not
        self.assertEqual(len(self.problems("if (flow == null) return;")), 1)
        self.assertEqual(self.problems("Action<int> skip = count => { if (count > 0) return; };"), [])
        self.assertEqual(self.problems(layout("save")), [])
        self.assertEqual(len(self.problems("System.IO.File.Delete(path);")), 1)
        self.assertEqual(self.problems("var t = OutSystems.Model.Logic.Nodes.IStartNode;"), [])


if __name__ == "__main__":
    unittest.main()
