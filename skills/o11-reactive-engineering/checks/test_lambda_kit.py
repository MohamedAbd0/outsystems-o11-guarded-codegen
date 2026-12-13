import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from lambda_kit import (body, choose, combine, compile_check, cs, dry_run, find, layout, lint, os_literal,
                        os_text, remove_client_action, replace_once, require_resolved, require_unset)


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
        self.assertIn("title.Value != null", require_unset("title.Value", "Title"))
        self.assertIn("title.Value.Type == null", require_resolved("title.Value", "Title"))

    def test_delete_refuses_before_it_deletes(self):
        code = remove_client_action("LegacyPlay")
        for guard in ("dOld.Count != 1", ".Public", ".Function", "dCalls > 0"):
            self.assertLess(code.index(guard), code.index(".Delete()"))
        self.assertEqual(code.count(".Delete()"), 1)
        for search in ("IExecuteClientActionNode", "IBuiltinEvent", "IUILifeCycleEvent", "IEventHandler"):
            self.assertIn(search, code)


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


class WrapperTests(unittest.TestCase):
    code = 'eSpace => {\n    var x = 1;\n}'

    def test_compile_check_runs_nothing_and_dry_run_saves_nothing(self):
        check = compile_check(self.code)
        self.assertLess(check.index("if (eSpace == null) {"), check.index("var x = 1;"))
        self.assertTrue(check.endswith('throw new Exception("COMPILED");\n}'))
        dry = dry_run(self.code)
        self.assertLess(dry.index("var x = 1;"), dry.index('throw new Exception("DRYRUN");'))
        self.assertTrue(dry.endswith("}"))


class LintTests(unittest.TestCase):
    def problems(self, statements, **options):
        return lint("eSpace => {\n" + statements + "\n}", **options)

    def test_clean_code_passes(self):
        self.assertEqual(self.problems('var frame = card.CreateWidget<X.IContainer>("CardFrame");'), [])

    def test_names_say_what_the_element_is_for(self):
        for bad in ('card.CreateWidget<X.IContainer>();', 'card.CreateWidget<X.IContainer>("Container2");',
                    'flow.CreateBlock("my block");', 'card.CreateLocalVariable("Temp");'):
            with self.subTest(bad=bad):
                self.assertEqual(len(self.problems(bad)), 1)
        # an expression is not a name
        self.assertEqual(self.problems('stop.CreateAssignment("IsPlaying", "False");'), [])

    def test_custom_code_needs_approval(self):
        for bad in ("var js = act.CreateNode<N.IJavaScriptNode>(\"RunScript\");\n" + layout("act"),
                    'var html = card.CreateWidget<X.IAdvancedHtml>("RawMarkup");'):
            with self.subTest(bad=bad):
                self.assertEqual(len(self.problems(bad)), 1)
                self.assertEqual(self.problems(bad, allow_custom_code=True), [])
        # the words inside a text value are not code
        self.assertEqual(self.problems('title.SetValue("\\"IJavaScriptNode Console. System.IO\\"");'), [])

    def test_every_action_with_nodes_is_laid_out_and_labelled(self):
        nodes = 'var begin = save.CreateNode<N.IStartNode>();\nvar check = save.CreateNode<N.IIfNode>();'
        self.assertEqual(len(self.problems(nodes)), 2)  # no layout, no label
        self.assertEqual(self.problems(nodes + '\ncheck.Label = "HasTitle";\n' + layout("save")), [])

    def test_host_contract(self):
        self.assertTrue(lint("eSpace => {\n}\n"))  # trailing newline
        self.assertEqual(len(self.problems("eSpace.Save(path);")), 1)
        self.assertEqual(len(self.problems("System.IO.File.Delete(path);")), 1)
        self.assertEqual(self.problems("var t = OutSystems.Model.Logic.Nodes.IStartNode;"), [])


if __name__ == "__main__":
    unittest.main()
