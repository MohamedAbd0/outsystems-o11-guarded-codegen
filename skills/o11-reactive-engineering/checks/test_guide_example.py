"""The generator example in guides/generators.md must run and emit a well-formed lambda."""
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
        code = code.replace('Path(__file__).resolve().parent / "tools"', f"Path({str(ROOT / 'tools')!r})")
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "example.py"
            script.write_text(code, encoding="utf-8")
            run = subprocess.run([sys.executable, str(script)], capture_output=True, check=True)
        out = run.stdout.decode("utf-8")
        self.assertTrue(out.startswith("eSpace => {") and out.endswith("}"))
        self.assertEqual(out.count("{"), out.count("}"))
        sys.path.insert(0, str(ROOT / "tools"))
        from lambda_kit import lint
        self.assertEqual(lint(out), [])
        self.assertLess(out.index("already has a value"), out.index(".SetValue("))  # guards first
        self.assertIn("صريح", out)  # Arabic arrives intact through stdout


if __name__ == "__main__":
    unittest.main()
