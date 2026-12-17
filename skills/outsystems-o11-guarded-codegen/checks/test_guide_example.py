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
    def test_example_runs_and_ends_with_closing_brace(self):
        guide = (ROOT / "guides" / "generators.md").read_text(encoding="utf-8")
        code = re.search(r"```python\n(.*?)```", guide, re.S).group(1)
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "example.py"
            script.write_text(code, encoding="utf-8")
            # The guide says to copy lambda_kit.py next to the generator; the search path stands in for that copy.
            run = subprocess.run([sys.executable, str(script)], capture_output=True, check=True,
                                 env=dict(os.environ, PYTHONPATH=str(ROOT / "tools")))
        out = run.stdout.decode("utf-8")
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
