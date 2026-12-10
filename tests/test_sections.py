import pathlib
import re
import unittest

SKILL_DIR = pathlib.Path(__file__).resolve().parents[1] / "skills" / "korean-writing"


class SectionSyncTest(unittest.TestCase):
    def test_checklist_and_reference_share_section_numbers(self):
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        reference = (SKILL_DIR / "reference.md").read_text(encoding="utf-8")
        cited = set(re.findall(r"§(\d+(?:-\d+)?)", skill))
        sections = set(re.findall(r"^#{2,3} (\d+(?:-\d+)?)\.", reference, re.M))
        self.assertEqual(cited - sections, set(), "SKILL.md cites sections missing from reference.md")
        self.assertEqual(sections - cited, set(), "reference.md sections not reachable from SKILL.md")


if __name__ == "__main__":
    unittest.main()
