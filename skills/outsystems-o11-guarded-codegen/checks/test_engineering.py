import json
import re
import os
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


class SkillFileTests(unittest.TestCase):
    def test_description_is_one_plain_yaml_line_within_the_limit(self):
        lines = (ROOT / "SKILL.md").read_text(encoding="utf-8").splitlines()
        self.assertEqual((lines[0], lines[1], lines[3]), ("---", "name: outsystems-o11-guarded-codegen", "---"))
        self.assertTrue(lines[2].startswith("description: "))
        value = lines[2][len("description: "):]
        self.assertFalse(": " in value or " #" in value or value[0] in "\"'[{>|*&!%@`", "this breaks an unquoted YAML value")
        self.assertLessEqual(len(value.encode("utf-8")), 1024)

    def test_every_linked_file_exists(self):
        for page in [ROOT / "SKILL.md", *sorted((ROOT / "guides").glob("*.md"))]:
            for target in re.findall(r"\]\(([^)#:]+\.(?:md|py|cs|json|mjs))\)", page.read_text(encoding="utf-8")):
                self.assertTrue((page.parent / target).is_file(), f"{page.name} links to {target}")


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
        for guard in ("payload.DataType.Equals", "Destination != signal", "Handler != receiver",
                      'sentBefore.Value.Text != "GetTracks.List.Current.Track.Id"', 'passedBefore.Value.Text != "TrackKey"'):
            self.assertLess(patch.index(guard), edit)

    def test_each_value_it_sets_is_checked_for_resolving(self):
        patch = generate(self.spec)
        for result, check in (("var sent = control.OnClick.SetArgumentValue(", "if (sent.Value == null || sent.Value.Type == null)"),
                              ("var passed = subscription.SetArgumentValue(", "if (passed.Value == null || passed.Value.Type == null)")):
            self.assertLess(patch.index(result), patch.index(check))

    def test_script_prints_exactly_the_lambda(self):
        import subprocess
        out = subprocess.run([sys.executable, str(ROOT / "tools" / "wire_button.py"), str(ROOT / "examples" / "music_button.json")],
                             capture_output=True, check=True).stdout.decode("utf-8")
        self.assertEqual(out, generate(self.spec))  # nothing after the closing brace

    def test_invalid_spec(self):
        for field, value in [("unexpected", "x"), ("row_member", "Tracks[0].Key"), ("button", None),
                             ("button", 'Play"); eSpace.Delete(); //')]:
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
        for guard in ("already on the screen", "must take no inputs"):
            self.assertLess(stage.index(guard), stage.index("CreateWidget"))
        self.assertEqual(stage.count("is already taken"), len(build_track_card.CARDS))  # a taken name is not accepted as Name2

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

    def messages(self, side, change, **response):
        path = self.folder / side / "messages.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        change(data["validationMessages"])
        data.update(response)
        path.write_text(json.dumps(data), encoding="utf-8")

    def saved(self):
        """Turn the example's dry-run response into the response of a real apply."""
        self.messages("after", lambda found: None, exceptionMessage="", mutatedOmlPath="candidate.oml")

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
        self.assertEqual(compare(self.before, self.after)[0], [])  # a dry run saved nothing, so there is nothing to read
        self.saved()
        self.assertIn("missing", compare(self.before, self.after)[0][0])

    def test_a_run_that_did_not_finish_is_refused(self):
        for stopped in ("Expected exactly one block named TrackPicker, found 0", "COMPILED", ""):
            with self.subTest(stopped=stopped):
                self.messages("after", lambda found: None, exceptionMessage=stopped, mutatedOmlPath="")
                with self.assertRaisesRegex(ValueError, "did not finish"):
                    compare(self.before, self.after)

    def test_an_exception_without_a_message_is_not_called_a_crash(self):
        self.messages("after", lambda found: None, exceptionMessage="", exceptionStackTrace="at Stage()", mutatedOmlPath="")
        with self.assertRaisesRegex(ValueError, "exceptionStackTrace"):
            compare(self.before, self.after)

    def test_a_baseline_must_be_a_run_that_finished(self):
        self.messages("before", lambda found: None, exceptionMessage="TrackCard already exists", mutatedOmlPath="")
        with self.assertRaisesRegex(ValueError, "before.*did not finish"):
            compare(self.before, self.after)

    def test_a_dry_run_that_also_saved_contradicts_itself(self):
        for side in ("before", "after"):
            with self.subTest(side=side):
                self.messages(side, lambda found: None, exceptionMessage="DRYRUN", mutatedOmlPath="candidate.oml")
                with self.assertRaisesRegex(ValueError, "contradicts"):
                    compare(self.before, self.after)
                self.messages(side, lambda found: None, mutatedOmlPath="")

    def test_an_expected_rule_is_set_apart_and_only_that_rule(self):
        self.messages("after", lambda found: found.extend([dict(found[0], id="InvalidIconLibrary", type="Error"),
                                                           dict(found[0], id="AnotherRule", type="Error")]))
        report = json.loads(self.run_tool("--expect", "InvalidIconLibrary").stdout)
        self.assertEqual((report["passed"], len(report["errors"]), len(report["warnings"])), (False, 1, 1))
        self.assertIn("AnotherRule", report["errors"][0])
        self.assertIn("expected error", report["warnings"][0])
        both = self.run_tool("--expect", "InvalidIconLibrary", "--expect", "AnotherRule")
        self.assertEqual((both.returncode, len(json.loads(both.stdout)["warnings"])), (0, 2))

    def run_tool(self, *options):
        import subprocess
        return subprocess.run([sys.executable, str(ROOT / "tools" / "verify_candidate.py"), str(self.before), str(self.after), *options],
                              capture_output=True)

    def test_command_line_exit_codes(self):
        import subprocess
        def run():
            return subprocess.run([sys.executable, str(ROOT / "tools" / "verify_candidate.py"), str(self.before), str(self.after)],
                                  capture_output=True, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        self.assertEqual(run().returncode, 0)
        self.messages("after", lambda found: found.append(dict(found[0], id="AnotherRule", type="Error", detail="صريح")))
        failed = run()
        self.assertEqual(failed.returncode, 1)
        self.assertIn("صريح", failed.stdout.decode("utf-8"))  # written as bytes, whatever the console
        self.messages("after", lambda found: None, exceptionMessage="guard stopped it")
        self.assertEqual(run().returncode, 2)

    def test_trailing_whitespace_is_not_a_change(self):
        target = self.after / "StartPreview.txt"
        target.write_text(target.read_text(encoding="utf-8").replace("\n", "  \r\n") + "\n\n", encoding="utf-8")
        self.assertEqual(compare(self.before, self.after)[0], [])

    def test_unusable_input_is_refused(self):
        for text in ("{}", '{"validationMessages": ["Warning: x"]}', '{"validationMessages": [null]}'):
            (self.after / "messages.json").write_text(text, encoding="utf-8")
            with self.subTest(text=text), self.assertRaises(ValueError):
                compare(self.before, self.after)


if __name__ == "__main__":
    unittest.main()
