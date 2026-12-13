import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from lambda_kit import body, combine, cs, os_literal, os_text, replace_once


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
        code = replace_once("script.JavaScript", ".badge{display:none}", "", "hidden badge")
        self.assertLess(code.index("throw"), code.index("script.JavaScript = "))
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


if __name__ == "__main__":
    unittest.main()
