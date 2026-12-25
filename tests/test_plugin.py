"""The plugin and the skill go by the same name, and every link between the files leads somewhere."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class PluginTest(unittest.TestCase):
    def test_one_name(self):
        head = (ROOT / "SKILL.md").read_text(encoding="utf-8").split("---\n")[1]
        name, description = (re.search(rf"(?m)^{key}: (.+)$", head)[1] for key in ("name", "description"))
        self.assertEqual(name, json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["name"])
        self.assertLessEqual(len(description), 1024)

    def test_links(self):
        for page in ROOT.rglob("*.md"):
            for link in re.findall(r"\]\((?!https?://|#)([^)#]+)", page.read_text(encoding="utf-8")):
                with self.subTest(page=page.name, link=link):
                    self.assertTrue((page.parent / link).exists())


if __name__ == "__main__":
    unittest.main()
