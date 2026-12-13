import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples")]
import build_track_card
from lambda_kit import lint
from verify_candidate import compare
from wire_button import generate


class WireButtonTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads((ROOT / "examples" / "music_button.json").read_text(encoding="utf-8"))

    def test_repeat(self):
        patch = generate(self.spec)
        self.assertEqual(patch, generate(dict(reversed(list(self.spec.items())))))
        self.assertEqual(lint(patch), [])

    def test_scopes(self):
        patch = generate(self.spec)
        self.assertIn('SetArgumentValue(payload, "GetTracks.List.Current.Track.Id")', patch)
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
        for field, value in [("unexpected", "x"), ("row_member", "Tracks[0].Key"), ("button", None)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                generate(dict(self.spec, **{field: value}))


class TrackCardExampleTests(unittest.TestCase):
    """The worked example is the reference for the house rules, so it must obey them."""

    def setUp(self):
        self.patch = build_track_card.patch()

    def test_deterministic_and_clean(self):
        self.assertEqual(self.patch, build_track_card.patch())
        self.assertEqual(lint(self.patch), [])

    def test_component_is_built_once_and_placed_per_card(self):
        self.assertEqual(self.patch.count('CreateBlock("TrackCard")'), 1)
        self.assertEqual(self.patch.count("use.SourceBlock = card;"), len(build_track_card.CARDS))

    def test_guards_come_before_the_first_creation(self):
        stage = build_track_card.card_stage()
        self.assertLess(stage.index("TrackCard already exists"), stage.index("CreateBlock"))
        stage = build_track_card.screen_stage()
        self.assertLess(stage.index("already on the screen"), stage.index("CreateWidget"))

    def test_text_values_are_quoted_for_both_languages(self):
        self.assertIn(r'"\"Glass \"\"Live\"\" Harbour\""', self.patch)

    def test_script_prints_exactly_the_lambda(self):
        import subprocess
        out = subprocess.run([sys.executable, str(ROOT / "examples" / "build_track_card.py")],
                             capture_output=True, check=True).stdout.decode("utf-8")
        self.assertEqual(out, self.patch)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        for side in ("before", "after"):
            shutil.copytree(ROOT / "examples" / side, self.folder / side)
        self.before, self.after = self.folder / "before", self.folder / "after"

    def messages(self, side, change):
        path = self.folder / side / "messages.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data["validationMessages"])
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_clean(self):
        self.assertEqual(compare(self.before, self.after), ([], [], []))

    def test_swapped_error_is_caught_at_equal_counts(self):
        self.messages("before", lambda found: found[0].update(type="Error"))
        self.messages("after", lambda found: found[0].update(type="Error", ownerKey="another-element", ownerPath="/Other"))
        errors, _, resolved = compare(self.before, self.after)
        self.assertEqual(len(errors), 1)
        self.assertIn("/Other", errors[0])
        self.assertEqual(len(resolved), 1)

    def test_new_warning_is_reported_not_failed(self):
        self.messages("after", lambda found: found.append(dict(found[0], id="AnotherRule")))
        errors, warnings, _ = compare(self.before, self.after)
        self.assertEqual((errors, len(warnings)), ([], 1))

    def test_protected_element_changed_or_missing(self):
        target = self.after / "StartPreview.txt"
        target.write_text(target.read_text(encoding="utf-8").replace("Selection", "Other"), encoding="utf-8")
        self.assertIn("StartPreview.txt", compare(self.before, self.after)[0][0])
        target.unlink()
        self.assertIn("missing", compare(self.before, self.after)[0][0])

    def test_trailing_whitespace_is_not_a_change(self):
        target = self.after / "StartPreview.txt"
        target.write_text(target.read_text(encoding="utf-8").replace("\n", "  \r\n") + "\n\n", encoding="utf-8")
        self.assertEqual(compare(self.before, self.after)[0], [])

    def test_unusable_input_is_refused(self):
        (self.after / "messages.json").write_text("{}", encoding="utf-8")
        with self.assertRaises(ValueError):
            compare(self.before, self.after)


if __name__ == "__main__":
    unittest.main()
