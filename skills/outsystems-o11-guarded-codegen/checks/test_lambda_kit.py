import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from lambda_kit import (append_once, body, choose, combine, compile_check, cs, dry_run, find, layout, lint,
                        os_literal, os_text, remove_client_action, replace_once, require_resolved, require_unset)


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


class AppendOnceTests(unittest.TestCase):
    def test_refuses_a_second_run_before_it_writes(self):
        code = append_once("theme.StyleSheet", ".track-card{padding:16px}", "track card rule")
        self.assertLess(code.index('throw new Exception("Already present: track card rule")'), code.index("theme.StyleSheet = "))
        self.assertIn('var aNew = ".track-card{padding:16px}";', code)
        self.assertIn('aText.Replace("\\r", "").IndexOf(aNew.Replace("\\r", "").Substring(2), StringComparison.Ordinal) >= 0', code)
        self.assertEqual(lint("eSpace => {\n" + code + "\n}"), [])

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
