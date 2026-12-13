import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from verify_candidate import compare, validate
from wire_button import generate


def example(name):
    return json.loads((ROOT / "examples" / (name + ".json")).read_text(encoding="utf-8"))


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.spec = example("music_button")

    def test_repeat(self):
        patch = generate(self.spec)
        self.assertEqual(patch, generate(dict(reversed(list(self.spec.items())))))
        self.assertTrue(patch.startswith("eSpace => {") and patch.endswith("}"))

    def test_scopes(self):
        patch = generate(self.spec)
        self.assertIn('SetArgumentValue(payload, "Tracks.Current.Key")', patch)
        self.assertIn('subscription.SetArgumentValue(accepted, "TrackKey")', patch)
        self.assertIn('w.SourceBlock == component', patch)
        self.assertNotIn("CreateScreenAction", patch)
        self.assertNotIn(".Delete(", patch)

    def test_shape_type_and_conflict_guards_precede_edit(self):
        patch = generate(self.spec)
        edit = patch.index("control.OnClick.Destination = signal;")
        for guard in ("payload.DataType.Equals", "Destination != signal", "Handler != receiver"):
            self.assertLess(patch.index(guard), edit)

    def test_invalid_spec(self):
        for field, value in [("unexpected","x"), ("row_member","Tracks[0].Key"), ("button",None)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                generate(dict(self.spec, **{field:value}))


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.before = example("baseline")
        self.after = example("candidate")

    def test_clean(self):
        self.assertEqual(compare(self.before, self.after), ([], []))

    def test_manual_binding(self):
        self.after["protected"]["manual-a"]["bindings"]["on_finish"]["key"]="elsewhere"
        self.assertIn("changed protected element manual-a.bindings", compare(self.before,self.after)[0])

    def test_missing_manual_element(self):
        self.after["protected"].clear()
        self.assertTrue(compare(self.before,self.after)[0])

    def test_manual_body_and_branch(self):
        for field, value in [("nodes",{}), ("edges",[["start","next","end"]])]:
            with self.subTest(field=field):
                altered=copy.deepcopy(self.after)
                altered["protected"]["manual-a"][field]=value
                self.assertTrue(compare(self.before,altered)[0])

    def test_equal_error_counts(self):
        diag=self.before["diagnostics"][0]
        diag["severity"]="error"
        self.after["diagnostics"]=[dict(diag, element="new-location")]
        self.assertTrue(compare(self.before,self.after)[0])

    def test_new_warning(self):
        diag=dict(self.before["diagnostics"][0], rule="new-rule")
        self.after["diagnostics"]=[diag]
        errors,warnings=compare(self.before,self.after)
        self.assertFalse(errors)
        self.assertEqual(len(warnings),1)

    def test_wrong_revision(self):
        self.after["base_revision"]="unrelated"
        self.assertTrue(compare(self.before,self.after)[0])

    def test_incomplete_evidence(self):
        del self.before["protected"]["manual-a"]["bindings"]
        with self.assertRaises(ValueError):
            validate(self.before)


if __name__ == "__main__":
    unittest.main()
