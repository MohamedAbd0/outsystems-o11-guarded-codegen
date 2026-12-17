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
                        os_literal, os_text, remove_client_action, replace_each, replace_once, replaced, require_name,
                        require_resolved, require_unset, theme_editor_end)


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
    RULE = ".track-badge{display:none}"

    def test_removes_a_whole_rule_and_refuses_part_of_one(self):
        # What is left of the sheet, or None where the C# must refuse.
        part = ReplaceEachTests.PART
        cases = ((".a{gap: 0}\n" + self.RULE + "\n.b{gap: 0}", ".a{gap: 0}\n\n.b{gap: 0}"),
                 (part + self.RULE, part), (self.RULE, ""),
                 ("/* old */" + self.RULE + "/* new */", "/* old *//* new */"),
                 (".parent " + self.RULE + "\n.buy{display:flex}", None),  # .parent would join .buy
                 (".cover," + self.RULE + "\n.buy{display:flex}", None),
                 (self.RULE + self.RULE, None), ("/* " + self.RULE + " */", None), ("", None))
        for sheet, left in cases:
            with self.subTest(sheet=sheet):
                if left is None:
                    with self.assertRaises(ValueError):
                        replaced(sheet, [(self.RULE, "", 1)], whole_sheet=True)
                else:
                    self.assertEqual(replaced(sheet, [(self.RULE, "", 1)], whole_sheet=True), left)
        if not HAS_MONO:
            self.skipTest("needs csc and mono")
        results = run_csharp([(sheet, replace_once("theme.StyleSheet", self.RULE, "", "badge")) for sheet, _ in cases])
        for (sheet, left), result in zip(cases, results):
            with self.subTest(csharp=sheet):
                self.assertTrue(result.startswith("REFUSED ") if left is None else result == left, result)

    def test_rejects_what_is_unsafe_to_emit(self):
        for target, old, new in (("theme.StyleSheet; eSpace.Delete()", "a", "b"), ("theme.StyleSheet", ".a{}", ".a{} .b{}"),
                                 ("theme.StyleSheet", "", "x"), ("theme.StyleSheet", "/* a */.b{}", "")):
            with self.subTest(old=old), self.assertRaises(ValueError):
                replace_once(target, old, new, "x")

    def test_composes_inside_a_stage(self):
        stage = "eSpace => {\n" + replace_once("theme.StyleSheet", "a", "b", "x") + "\n}"
        code = combine(stage, stage)
        self.assertEqual(code.count("var eText"), 2)
        self.assertTrue(code.endswith("}"))


HAS_MONO = bool(shutil.which("csc") and shutil.which("mono"))


def run_program(source):
    with tempfile.TemporaryDirectory() as folder:
        file, program = Path(folder, "run.cs"), Path(folder, "run.exe")
        file.write_text(source, encoding="utf-8")
        built = subprocess.run(["csc", "-nologo", "-codepage:65001", f"-out:{program}", str(file)], capture_output=True)
        if built.returncode:
            raise AssertionError(built.stdout.decode("utf-8", "replace"))
        return subprocess.run(["mono", str(program)], check=True, capture_output=True).stdout.decode("utf-8")


def run_csharp(cases):
    """What each (style sheet, C# statements) leaves in theme.StyleSheet, or REFUSED and the message."""
    runs = "\n".join("{ var theme = new Theme { StyleSheet = " + cs(sheet) + " };\ntry {\n" + code
                     + '\nConsole.Write(theme.StyleSheet); } catch (Exception e) { Console.Write("REFUSED " + e.Message); } Console.Write("\\u0001"); }'
                     for sheet, code in cases)
    return run_program("using System; using System.Collections.Generic;\nclass Theme { public string StyleSheet; }\nclass Run { static void Main() {\n"
                       "Console.OutputEncoding = new System.Text.UTF8Encoding(false);\n" + runs + "\n} }").split("\x01")[:-1]


class AppendOnceTests(unittest.TestCase):
    def test_refuses_a_second_run_before_it_writes(self):
        code = append_once("theme.StyleSheet", ".track-card{padding:16px}", "track card rule")
        self.assertLess(code.index('throw new Exception("Already present: track card rule")'), code.index("theme.StyleSheet = "))
        self.assertIn('var aNew = ".track-card{padding:16px}";', code)
        self.assertEqual(lint("eSpace => {\n" + code + "\n}"), [])

    @unittest.skipUnless(HAS_MONO, "needs csc and mono")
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

    def test_lint_sees_a_second_write_behind_another_name(self):
        theme = find("theme", "eSpace.MobileThemes", "TuneShelf", "theme")
        look = find("look", "eSpace.MobileThemes", "TuneShelf", "theme")
        other = find("look", "eSpace.MobileThemes", "Radio", "theme")
        one, two = append_once("theme.StyleSheet", ".a{}", "a"), append_once("look.StyleSheet", ".b{}", "b")
        for first, second, problems in ((theme, "var look = theme;", 1), (theme, look, 1), (theme, other, 0)):
            with self.subTest(second=second):
                self.assertEqual(len(lint("eSpace => {\n" + "\n".join((first, second, one, two)) + "\n}")), problems)
        self.assertEqual(len(lint(combine("eSpace => {\n" + theme + one + "\n}", "eSpace => {\n" + look + two + "\n}"))), 1)

    def test_lint_keeps_two_loops_over_different_blocks_apart(self):
        def loop(source):
            return f"foreach (var block in {source}.Nodes.OfType<X.IMobileBlock>()) {{\n{append_once('block.StyleSheet', '.a{}', 'a')}\n}}\n"
        self.assertEqual(lint("eSpace => {\n" + loop("first") + loop("second") + "}"), [])
        self.assertEqual(len(lint("eSpace => {\n" + loop("first") + loop("first") + "}")), 1)

    def test_lint_reports_a_style_sheet_added_to_in_place(self):
        problems = lint('eSpace => {\ntheme.StyleSheet += ".a{}";\n}')
        self.assertEqual(len(problems), 1)
        self.assertIn("append_once", problems[0])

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
        ("/* .old{color: red} */.live{color: red /* keep */;}", [("color: red", "color: var(--warn)", 1)], {"whole_sheet": True}),
        (PART + ".a{/* ink */color: red}/*/ .b{color: red}", [("color: red", "color: var(--warn)", 1)], {"whole_sheet": True}),
        (".a{gap: 0;color: red;}", [(";color: red", "", 1)], {"whole_sheet": True}),
    )
    REFUSED = (
        (SHEET, [("color: #fff", "color: var(--ink)", 3)], {}),
        (SHEET, [("gap: 2px", "gap: var(--gap)", 1)], {}),
        (".a{color: #fff} .b{color: #fff}", INK, {}),
        (SHEET + "\n" + ROOT, INK, {"append": ROOT}),
        (PART + ".a{gap: 0}", [("--color-primary: #fff", "--color-primary: #000", 1)], {"whole_sheet": True}),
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

    def test_a_commented_out_rule_is_left_alone(self):
        self.assertEqual(replaced(*self.ACCEPTED[7][:2], whole_sheet=True),
                         "/* .old{color: red} */.live{color: var(--warn) /* keep */;}")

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

    def test_rejects_a_swap_that_would_join_its_neighbours(self):
        for old, new in (("color: red;", "color: blue"), (";color: red;", ""), (";color: red", "color: blue"), (".a{color: red}", ".a{color: blue"),
                         ("{display:none}", ""), ("color: red}", ""), (".a{color: red", ""), ("color: red}.b{gap: 0", "gap: 0"),
                         (".a{color: red}", ".a{color: blue} .b")):
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                replace_each("theme.StyleSheet", [(old, new, 1)], "x", whole_sheet=True)
        for old, new in ((";color: red", ""), ("color: red;", ""), ("color: red;", "color: blue;"), ('content: "}"', 'content: "{"'),
                         (".a{color: red}", ""), (".a{color: red}", ".a{color: blue}"), (".a{color: red", ".a{color: blue")):
            with self.subTest(old=old, new=new):
                replace_each("theme.StyleSheet", [(old, new, 1)], "x", whole_sheet=True)

    def test_writes_the_sheet_once_after_every_check(self):
        code = replace_each("theme.StyleSheet", self.INK, "ink", append=self.ROOT)
        self.assertEqual(lint("eSpace => {\n" + code + "\n}"), [])
        self.assertEqual(code.count("theme.StyleSheet = "), 1)
        self.assertLess(code.rindex("throw new Exception("), code.index("theme.StyleSheet = "))

    @unittest.skipUnless(HAS_MONO, "needs csc and mono")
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

    def test_sees_the_user_identity_behind_a_variable(self):
        self.assertEqual(len(lint(self.wrap('var owner = "GetUserId()";\nuse.SetArgumentValue(ownerInput, owner);'))), 1)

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

    def test_a_taken_name_is_refused(self):
        self.assertEqual(require_name("play", "PlayButton"),
                         'if (play.Name != "PlayButton") throw new Exception("PlayButton is already taken: got " + play.Name);')
        with self.assertRaises(ValueError):
            require_name("play button", "PlayButton")

    def test_delete_refuses_before_it_deletes(self):
        code = remove_client_action("LegacyPlay")
        for guard in ("dOld.Count != 1", ".Public", ".Function", "dCalls > 0"):
            self.assertLess(code.index(guard), code.index(".Delete()"))
        self.assertEqual(code.count(".Delete()"), 1)
        self.assertIn("eSpace.GetAllDescendantsOfType<OutSystems.Model.Logic.Nodes.IExecuteClientActionNode>", code)
        for refusal in ("if (dOld[0].Public) throw", "if (dOld[0].Function) throw", "if (dCalls > 0) throw"):
            self.assertIn(refusal, code)


class LayoutTests(unittest.TestCase):
    """Runs the C# on a stand-in for the action model and reads back the cell of each node."""
    MODEL = """
using System; using System.Collections.Generic; using System.Linq;
namespace OutSystems.Model.Logic.Nodes {
  public class Edge { public IActionNode Target; }
  public class IActionNode { public string Name; public int HorizontalPosition = 700, VerticalPosition = 300;
    public IActionNode Target; public List<Edge> Connectors { get { return new List<Edge> { new Edge { Target = Target } }; } } }
  public class IStartNode : IActionNode {} public class IExceptionHandlerNode : IActionNode {}
  public class IIfNode : IActionNode { public IActionNode TrueTarget, FalseTarget; }
  public class ISwitchNode : IActionNode { public IActionNode OtherwiseTarget; public List<Edge> Conditions = new List<Edge>(); }
  public class IForEachNode : IActionNode { public IActionNode CycleTarget; public List<IActionNode> NodesWithinCycle = new List<IActionNode>(); }
}
class Flow { public List<OutSystems.Model.Logic.Nodes.IActionNode> Nodes = new List<OutSystems.Model.Logic.Nodes.IActionNode>(); }
class Run { static void Main() {
"""

    def cells(self, *flows):
        """{node: (column, row)} per flow. A flow is {node: (kind, {property: node or nodes})}; n0 is no node."""
        runs = []
        for flow in flows:
            lines = ["var save = new Flow();"]
            lines += [f'var {name} = new OutSystems.Model.Logic.Nodes.I{kind}Node {{ Name = "{name}" }}; save.Nodes.Add({name});'
                      for name, (kind, _) in flow.items()]
            for name, (_, links) in flow.items():
                for link, to in links.items():
                    if link == "Conditions":
                        lines += [f"{name}.Conditions.Add(new OutSystems.Model.Logic.Nodes.Edge {{ Target = {one} }});" for one in to]
                    elif link == "NodesWithinCycle":
                        lines += [f"{name}.NodesWithinCycle.Add({one});" for one in to]
                    else:
                        lines.append(f"{name}.{link} = {to};")
            runs.append("{" + "\n".join(lines) + "\n" + layout("save") + """
foreach (var n in save.Nodes) Console.Write(n.Name + " " + n.HorizontalPosition + " " + n.VerticalPosition + ";");
Console.Write("\\n"); }""")
        out = run_program(self.MODEL + "\n".join(runs) + "\n} }").splitlines()
        return [{name: ((int(x) - 700) / 1800, (int(y) - 300) / 1400) for name, x, y in
                 (node.split() for node in line.split(";") if node)} for line in out]

    BRANCHES = {"start": ("Start", {"Target": "check"}),
                "check": ("If", {"TrueTarget": "again", "FalseTarget": "other"}),
                "again": ("If", {"TrueTarget": "merge", "FalseTarget": "inner"}),
                "inner": ("Action", {"Target": "merge"}), "other": ("Action", {"Target": "more"}),
                "more": ("Action", {"Target": "late"}), "late": ("Action", {"Target": "merge"}),
                "merge": ("Action", {"Target": "end"}), "end": ("Action", {}),
                "loose": ("Action", {})}
    LOOP = {"start": ("Start", {"Target": "each"}),
            "each": ("ForEach", {"CycleTarget": "body", "Target": "pick", "NodesWithinCycle": ("body", "tail")}),
            "body": ("Action", {"Target": "tail"}), "tail": ("Action", {"Target": "each"}),
            "pick": ("Switch", {"OtherwiseTarget": "end", "Conditions": ("one", "two")}),
            "one": ("Action", {"Target": "end"}), "two": ("Action", {"Target": "end"}), "end": ("Action", {}),
            "failed": ("ExceptionHandler", {"Target": "tell"}), "tell": ("Action", {})}

    @unittest.skipUnless(HAS_MONO, "needs csc and mono")
    def test_branches_loops_and_handlers_get_their_own_cells(self):
        chain = {"start": ("Start", {"Target": "if0"}), "end": ("Action", {})}
        for at in range(40):  # a long run of Ifs, each with a False branch that comes back
            after = f"if{at + 1}" if at < 39 else "end"
            chain[f"if{at}"] = ("If", {"TrueTarget": after, "FalseTarget": f"no{at}"})
            chain[f"no{at}"] = ("Action", {"Target": after})
        branches, loop, chained = self.cells(self.BRANCHES, self.LOOP, chain)
        self.assertEqual(branches, {
            "start": (0, 0), "check": (0, 1), "again": (0, 2), "inner": (1, 3), "other": (2, 2), "more": (2, 3), "late": (2, 4),
            "merge": (0, 5), "end": (0, 6), "loose": (0, 0)})  # nothing leads to loose, so it stays where it was
        self.assertEqual(loop, {
            "start": (0, 0), "each": (0, 1), "body": (1, 1), "tail": (1, 2), "pick": (0, 3), "one": (1, 4), "two": (2, 4),
            "end": (0, 5), "failed": (4, 0), "tell": (4, 1)})
        self.assertEqual(len(set(chained.values())), len(chained))
        self.assertEqual(chained["end"], (0, 81))

    @unittest.skipUnless(HAS_MONO, "needs csc and mono")
    def test_a_loop_that_is_left_from_its_body_stays_compact(self):
        flow = {"start": ("Start", {"Target": "each"}), "store": ("Action", {"Target": "end"}), "end": ("Action", {}),
                "each": ("ForEach", {"CycleTarget": "found", "Target": "store", "NodesWithinCycle": ("found", "keep", "store", "end")}),
                "found": ("If", {"TrueTarget": "keep", "FalseTarget": "each"}), "keep": ("Action", {"Target": "store"})}
        cells, = self.cells(flow)
        self.assertEqual([cells[name][1] for name in ("found", "keep", "store", "end")], [1, 2, 3, 4])

    def test_layout_only_moves_nodes(self):
        code = layout("save")
        self.assertEqual(code.count("{"), code.count("}"))
        self.assertIn("var lNodes = save.Nodes", code)
        written = set(re.findall(r"\w\.(\w+) = ", code))  # every property the block assigns
        self.assertEqual(written, {"HorizontalPosition", "VerticalPosition"})
        for forbidden in ("Create", ".Delete(", "Target =", "SetCondition"):
            self.assertNotIn(forbidden, code)
        with self.assertRaises(ValueError):
            layout("save; eSpace")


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

    def test_an_exception_the_user_approved_can_be_passed_to_lint(self):
        act = 'eSpace => {\nvar js = act.CreateNode<N.IJavaScriptNode>();\njs.CustomStyle = "x";\n}'
        self.assertEqual(self.run_tool("lint", act).stdout.count(b"\n"), 3)
        for flags, left in ((["--keep-layout", "act"], 2), (["--keep-layout", "act", "--allow-inline-style"], 1),
                            (["--keep-layout", "act", "--allow-inline-style", "--allow-custom-code"], 0)):
            run = subprocess.run([sys.executable, self.tool, "lint", "-", *flags], input=act.encode("utf-8"), capture_output=True)
            with self.subTest(flags=flags):
                self.assertEqual((run.returncode, run.stdout.count(b"\n") if left else 0), (1 if left else 0, left))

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
        for member in ("widget.CustomStyle", "extra.Value.Text"):  # a null here would lose the whole report
            self.assertEqual(listing.count(member), listing.count(member + ' ?? ""'))
        self.assertIn('if (found.style.Trim() != "")', listing)  # a blank is no finding
        self.assertIsNone(re.search(r"\.(StyleSheet|CustomStyle)\s*=(?!=)", listing))


# A block the lambda itself creates, after looking for the name: what goes in it cannot be taken.
CARD = 'if (flow.Nodes.Any(known => known.Name == "TrackCard")) throw new Exception("x");\nvar card = flow.CreateBlock("TrackCard");\n'


class LintTests(unittest.TestCase):
    def problems(self, statements, **options):
        return lint("eSpace => {\n" + statements + "\n}", **options)

    def test_clean_code_passes(self):
        self.assertEqual(self.problems(CARD + 'var frame = card.CreateWidget<X.IContainer>("CardFrame");'), [])

    def test_names_say_what_the_element_is_for(self):
        for bad in ('card.CreateWidget<X.IContainer>();', 'card.CreateWidget<X.IContainer>("Container2");',
                    'flow.CreateBlock("my block");', 'card.CreateLocalVariable("Temp");',
                    'card.CreateWidget<X.IExpression>("Label");', 'card.CreateInputParameter("Text2");',
                    'card.CreateWidget<X.IButton>("Play\\x41");'):  # an escape is reported, not a crash
            with self.subTest(bad=bad):
                self.assertEqual(len(self.problems(CARD + bad.replace("flow.", "card."))), 1)
        for bad in ('eSpace.CreateEntity("Table1");', 'eSpace.CreateRole("Role1");', 'eSpace.CreateServiceAction("Action1");',
                    'eSpace.CreateClientVariable("Var1");', 'screen.CreateScreenAggregate("Aggregate1");', 'play.Name = "Button1";',
                    'var name = "Button1"; card.CreateWidget<X.IButton>(name);'):
            with self.subTest(bad=bad):
                problems = self.problems(bad)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn("what it is for", problems[0])
        # an expression is not a name
        self.assertEqual(self.problems('stop.CreateAssignment("IsPlaying", "False");'), [])
        # an input or variable may be named after the plain thing it carries
        self.assertEqual(self.problems(CARD + 'card.CreateInputParameter("Label");\ncard.CreateLocalVariable("Value");'), [])

    def test_a_name_on_an_existing_element_must_be_checked(self):
        create = 'var play = host.CreateWidget<X.IButton>("PlayButton");\n'
        problems = self.problems(create)
        self.assertEqual(len(problems), 1)
        self.assertIn("PlayButton2", problems[0])
        self.assertEqual(self.problems(create + require_name("play", "PlayButton")), [])
        free = 'if (host.Widgets.Any(known => known.Name == "PlayButton")) throw new Exception("PlayButton is there");\n'
        self.assertEqual(self.problems(free + create), [])
        self.assertEqual(self.problems('var wanted = "PlayButton";\n' + create.replace('"PlayButton"', "wanted")
                                       + 'if (play.Name != wanted) throw new Exception("x");'), [])
        # a new container on an old screen shares the screen's names
        self.assertEqual(len(self.problems('var frame = host.CreateWidget<X.IContainer>("CardFrame");\n' + require_name("frame", "CardFrame")
                                           + '\nframe.CreateWidget<X.IButton>("PlayButton");')), 1)
        # inside what the lambda created there is nothing to clash with, however deep
        inside = CARD + 'var frame = card.CreateWidget<X.IContainer>("CardFrame");\nframe.Branch.CreateWidget<X.IButton>("PlayButton");'
        self.assertEqual(self.problems(inside), [])
        self.assertEqual(self.problems(CARD.replace("flow.", "eSpace.MobileFlows.Single(one => one.Name == \"Components\").")
                                       + 'card.CreateEvent("PlayRequested");'), [])
        # a check in another stage is about another element
        self.assertEqual(len(lint(combine("eSpace => {\n" + create + "}", "eSpace => {\n" + create + require_name("play", "PlayButton") + "\n}"))), 1)
        # a taken node name comes back changed too; If and Assign nodes ignore the name
        announce = 'var announce = save.CreateNode<N.ITriggerNode>("AnnouncePlay");\n'
        self.assertEqual(len(self.problems(announce + layout("save"))), 1)
        self.assertEqual(self.problems(announce + require_name("announce", "AnnouncePlay") + "\n" + layout("save")), [])
        for ignored in ("N.IIfNode", "IAssignNode"):
            self.assertEqual(self.problems(f'var check = save.CreateNode<{ignored}>("WasPlaying");\ncheck.Label = "WasPlaying";\n' + layout("save")), [])
        # the check must name this element
        self.assertEqual(len(self.problems(create + require_name("play", "StopButton"))), 1)

    def test_a_block_that_may_be_an_old_one_is_not_a_new_scope(self):
        found = 'flow.Nodes.OfType<X.IMobileBlock>().SingleOrDefault(one => one.Name == "TrackCard")'
        rest = "\n" + require_name("card", "TrackCard") + '\nvar play = card.CreateWidget<X.IButton>("PlayButton");'
        for reuse in (f'var card = {found};\nif (card == null) card = flow.CreateBlock("TrackCard");',
                      f'var card = {found} ?? flow.CreateBlock("TrackCard");'):
            with self.subTest(reuse=reuse):
                problems = self.problems(reuse + rest)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn("PlayButton2", problems[0])

    def test_what_counts_as_checking_a_name(self):
        create = 'var play = host.CreateWidget<X.IButton>("PlayButton");\n'
        there = 'host.Widgets.Any(k => k.Name == "PlayButton")'
        stop = ' throw new Exception("x");\n'
        for guard in (f"if ({there})", f'if ({there} || host.Widgets.Any(k => k.Name == "StopButton"))', f"var taken = {there};\nif (taken)",
                      'if (host.Widgets.FirstOrDefault(k => k.Name == "PlayButton") != null)', 'if (host.Widgets.Count(k => k.Name == "PlayButton") > 0)'):
            with self.subTest(guard=guard):
                self.assertEqual(self.problems(guard + stop + create), [])
        self.assertEqual(self.problems(create + 'if ("PlayButton" != play.Name) {' + stop + "}"), [])
        for useless in (f"if (!{there})" + stop + create, f"if ({there}) count++;\n" + create, create + 'if (play.Name != "PlayButton") count++;'):
            with self.subTest(useless=useless):
                self.assertEqual(len(self.problems(useless)), 1)

    def test_custom_code_is_reported_unless_allowed(self):
        for bad in ("var js = act.CreateNode<N.IJavaScriptNode>();\n" + layout("act"),
                    CARD + 'var html = card.CreateWidget<X.IAdvancedHtml>("RawMarkup");',
                    'card.SetOnRenderJavascript("alert(1)");', 'card.JavaScript="alert(1)";'):
            with self.subTest(bad=bad):
                self.assertEqual(len(self.problems(bad)), 1)
                self.assertEqual(self.problems(bad, allow_custom_code=True), [])
        # reading a node that is already there, or naming it in a comment, adds nothing
        for fine in ("var old = act.Nodes.OfType<N.IJavaScriptNode>().Count();", "// Never use JavaScript here, nor Console.",
                     "/* we return; to CreateScript( later */"):
            with self.subTest(fine=fine):
                self.assertEqual(self.problems(fine), [])
        # the words inside a text value are not code
        self.assertEqual(self.problems('title.SetValue("\\"IJavaScriptNode Console. System.IO\\"");'), [])

    def test_every_action_with_nodes_is_laid_out_and_labelled(self):
        nodes = 'var begin = save.CreateNode<N.IStartNode>();\nvar check = save.CreateNode<N.IIfNode>();'
        self.assertEqual(len(self.problems(nodes)), 2)  # no layout, no label
        self.assertEqual(self.problems(nodes + '\ncheck.Label = "HasTitle";\n' + layout("save")), [])
        # an action the user asked not to rearrange is exempt from layout, never from Labels
        self.assertEqual(len(self.problems(nodes, keep_layout=("save",))), 1)

    def test_an_unlabelled_node_is_found_however_it_is_written(self):
        for node in ("N.IIfNode check = save.CreateNode<N.IIfNode>();", "var check=save.CreateNode<N.IIfNode>();",
                     "var check = save . CreateNode < N.IAssignNode > ();", "save.CreateNode<N.IIfNode>();"):
            with self.subTest(node=node):
                problems = self.problems(node + "\n" + layout("save"))
                self.assertEqual(len(problems), 1, problems)
                self.assertIn("Label", problems[0])
        problems = self.problems("flow.Actions.Single().CreateNode<N.IStartNode>();")
        self.assertEqual(len(problems), 1)
        self.assertIn("layout()", problems[0])

    def test_one_stage_cannot_hide_the_gaps_of_another(self):
        def stage(extra):
            return ('eSpace => {\n' + CARD + 'var save = card.CreateScreenAction("SaveTrack");\n'
                    'var check = save.CreateNode<N.IIfNode>();\n' + extra + '\n}')
        good, bad = stage('check.Label = "HasTitle";\n' + layout("save")), stage("")
        self.assertEqual(lint(good), [])
        self.assertEqual(lint(combine(good, good)), [])
        self.assertEqual(len(lint(combine(good, bad, good))), 2)  # same variable names, separate scopes
        self.assertEqual(len(lint(combine(good, combine(good, bad)))), 2)
        self.assertEqual(len(lint(dry_run(combine(good, bad)))), 2)

    def test_host_contract(self):
        self.assertTrue(lint("eSpace => {\n}\n"))  # trailing newline
        self.assertEqual(len(self.problems("eSpace.Save(path);")), 1)
        self.assertEqual(len(self.problems("eSpace . Save (path);")), 1)
        # an early return skips the host's save; a return inside a nested lambda does not
        self.assertEqual(len(self.problems("if (flow == null) return;")), 1)
        self.assertEqual(self.problems("eSpace.ApplyToTextResources(text => { if (text == null) return; });"), [])
        self.assertEqual(self.problems(layout("save")), [])
        self.assertEqual(len(self.problems("System.IO.File.Delete(path);")), 1)
        self.assertEqual(self.problems("var t = OutSystems.Model.Logic.Nodes.IStartNode;"), [])

    def test_reports_what_contract_6_rejects(self):
        for bad in ("for (var at = 0; at < 3; at++) count++;", "while (more) count++;", "do { count++; } while (more);",
                    "try { count++; } catch { }", "Action<int> skip = count => { };", "Func<int, int> twice = x => x + x;",
                    "var twice = new Func<int, int>(x => x);", "int Twice(int x) { return x + x; }", "int Twice(int x) => x + x;",
                    'var text = string.Format("{0}", 1);', "if (string.IsNullOrWhiteSpace(text)) count++;", "var all = Enumerable.Range(0, 3);",
                    'var count = int.Parse("3");', "var name = nameof(card);", "var pair = new { A = 1 };", "var row = new int[3];",
                    "var parts = card.GetType().GetInterfaces();", 'var part = card.GetType().GetProperty("Name");',
                    'var text = $"{string.Format("a")}";', 'var text = $"{{x}} {count} {Enumerable.Range(0, 3).Count()}";'):
            with self.subTest(bad=bad):
                problems = self.problems(bad)
                self.assertEqual(len(problems), 1, problems)
                self.assertIn("contract 6", problems[0])
        for fine in ("foreach (var one in all) { if (one == null) continue; else break; }", "var names = new[] { 1, 2 };",
                     "var pair = (A: 1, B: 2);", 'var text = string.Join(", ", all.Select(one => one.Name));', "var most = Math.Max(1, Math.Min(2, 3));",
                     'if (node.Action == action) { count++; } else if (count > 1) { count = 0; }', "var list = new List<int>();",
                     '// for (;;) while try\nvar text = "while (true) string.Format(";', "var name = card.GetType().Name;",
                     'var all = (from f in eSpace.MobileFlows where (f.Name == "a") orderby (f.Name) select (f.Name)).ToList();',
                     'var text = count switch { var v when v == lim => "a", _ => "b" };', 'var text = $"{{while (x)}} {count:0.0} {card.Name}";'):
            with self.subTest(fine=fine):
                self.assertEqual(self.problems(fine), [])

    def test_every_lambda_the_kit_emits_stays_inside_contract_6(self):
        for code in (layout("save"), replace_each("theme.StyleSheet", [("gap: 1px", "gap: 2px", 1)], "x", append=".a{gap: 0}"),
                     append_once("theme.StyleSheet", ".a{}", "x"), remove_client_action("LegacyPlay"), find("card", "flow.Nodes", "Card", "block"),
                     require_unset("title.Value", "Title"), require_resolved("title.Value", "Title")):
            self.assertEqual(self.problems(code), [])

    def test_strings_of_every_kind_are_not_code(self):
        for text in (r'@"a\"', "'\"'", '$"{count}"', '@"say ""hi"""'):
            with self.subTest(text=text):
                self.assertEqual(len(self.problems(f"var mark = {text}; Console.Write(mark);")), 1)


if __name__ == "__main__":
    unittest.main()
