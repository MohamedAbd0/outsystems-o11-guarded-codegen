"""The generator example in guides/generators.md must run and emit a well-formed lambda."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class GuideExampleTests(unittest.TestCase):
    def run_example(self, page):
        code = re.search(r"```python\n(.*?)```", page.read_text(encoding="utf-8"), re.S).group(1)
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "example.py"
            script.write_text(code, encoding="utf-8")
            # The guide says to copy lambda_kit.py next to the generator; the search path stands in for that copy.
            run = subprocess.run([sys.executable, str(script)], capture_output=True, check=True,
                                 env=dict(os.environ, PYTHONPATH=str(ROOT / "tools")))
        return run.stdout.decode("utf-8")

    def test_the_readme_shows_what_its_generator_prints(self):
        readme = ROOT.parents[1] / "README.md"
        if not readme.exists():
            self.skipTest("an installed copy has no README")
        shown = re.search(r"```csharp\n(.*?)```", readme.read_text(encoding="utf-8"), re.S).group(1)
        printed = self.run_example(readme)
        for line in shown.splitlines():
            if not line.startswith("//"):
                self.assertIn(line, printed)

    def test_example_runs_and_ends_with_closing_brace(self):
        out = self.run_example(ROOT / "guides" / "generators.md")
        self.assertTrue(out.startswith("eSpace => {") and out.endswith("}"))
        code = re.sub(r'"(?:[^"\\]|\\.)*"', "", out)  # a brace inside a string is text
        self.assertEqual(code.count("{"), code.count("}"))
        sys.path.insert(0, str(ROOT / "tools"))
        from lambda_kit import lint
        self.assertEqual(lint(out), [])
        self.assertLess(out.index("already has a value"), out.index(".SetValue("))  # guards first
        self.assertIn("صريح", out)  # Arabic arrives intact through stdout


if __name__ == "__main__":
    unittest.main()
