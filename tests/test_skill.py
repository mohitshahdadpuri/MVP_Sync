import re
from pathlib import Path

from mvpsync.checks import load_recipes
from mvpsync.cli import main
from mvpsync.skill import SKILL_MD, SKILL_NAME, describe_match, export_skill, render_checks

REPO = Path(__file__).resolve().parents[1]
COMMITTED = REPO / "skills" / SKILL_NAME


def test_skill_front_matter_is_valid():
    text = SKILL_MD.read_text()
    m = re.match(r"^---\nname: (.+)\ndescription: (.+)\n---\n", text)
    assert m, "SKILL.md needs name and description front matter"
    name, description = m.groups()
    assert name == SKILL_NAME
    assert re.fullmatch(r"[a-z0-9-]{1,64}", name)
    assert 50 < len(description) <= 1024


def test_reference_lists_every_recipe():
    text = render_checks()
    for r in load_recipes():
        assert f"### {r.id}: {r.title}" in text
        assert r.fix in text


def test_committed_skill_matches_recipes():
    """Regenerate with `mvpsync skill` after changing a recipe."""
    assert (COMMITTED / "SKILL.md").read_text() == SKILL_MD.read_text()
    assert (COMMITTED / "references" / "checks.md").read_text() == render_checks()


def test_export_and_cli(tmp_path, capsys):
    files = export_skill(tmp_path / "a")
    assert sorted(p.relative_to(tmp_path / "a").as_posix() for p in files) == ["SKILL.md", "references/checks.md"]
    assert main(["skill", "--out", str(tmp_path / "b")]) == 0
    assert (tmp_path / "b" / "references" / "checks.md").exists()
    assert "Wrote" in capsys.readouterr().out


def test_describe_match_kinds():
    assert "android:screenOrientation" in describe_match(
        {"kind": "manifest_attr", "element": ["activity"], "attr": "screenOrientation", "values": ["portrait"]})
    assert "none of" in describe_match({"kind": "absent", "in": ["code"], "patterns": ["x"]})
    assert describe_match({"kind": "code", "pattern": "a`b"}) == "Kotlin or Java source matches `` a`b ``"
