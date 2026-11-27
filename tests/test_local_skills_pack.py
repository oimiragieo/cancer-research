from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = ROOT / ".agents" / "skills"
SKILL_NAMES = {
    "paper-lookup",
    "citation-management",
    "hypothesis-generation",
    "scientific-critical-thinking",
    "scientific-writing",
    "peer-review",
    "arbor",
    "sympy",
    "scikit-survival",
    "uncertainty-and-units",
    "statistical-power",
    "depmap",
    "cancer-math-paper-rsi",
}
SECRET_PATTERNS = (
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"(?:sk|ghp)_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----"),
)


def _frontmatter(path: Path) -> dict[str, object]:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n")
    _, raw, _ = text.split("---", 2)
    parsed = yaml.safe_load(raw)
    assert isinstance(parsed, dict)
    return parsed


def test_curated_skill_inventory_and_frontmatter() -> None:
    actual = {path.parent.name for path in SKILLS_ROOT.glob("*/SKILL.md")}
    assert actual == SKILL_NAMES
    for name in sorted(SKILL_NAMES):
        metadata = _frontmatter(SKILLS_ROOT / name / "SKILL.md")
        assert metadata["name"] == name
        assert isinstance(metadata["description"], str)
        assert metadata["description"].strip()


def test_upstream_license_and_attribution_are_present() -> None:
    license_text = (SKILLS_ROOT / "LICENSE-scientific-agent-skills.md").read_text(encoding="utf-8")
    readme = (SKILLS_ROOT / "README.md").read_text(encoding="utf-8")
    assert "MIT License" in license_text
    assert "Copyright (c) 2025 K-Dense Inc." in license_text
    assert "K-Dense-AI/scientific-agent-skills" in readme
    assert "arXiv:2609.00065" in readme
    assert "all 163" in readme
    assert "https://creativecommons.org/licenses/by/4.0/" in readme
    assert "https://github.com/sympy/sympy/blob/master/LICENSE" in readme
    for name in sorted(SKILL_NAMES):
        metadata = _frontmatter(SKILLS_ROOT / name / "SKILL.md")
        declared_license = metadata.get("license")
        if declared_license is not None:
            assert str(declared_license) in readme, (
                f"Skill {name} declares license {declared_license!r} missing from README.md"
            )


def test_local_skills_contain_no_cache_secrets_or_local_windows_paths() -> None:
    forbidden_names = {"__pycache__", ".DS_Store"}
    for path in SKILLS_ROOT.rglob("*"):
        assert path.name not in forbidden_names
        assert path.suffix not in {".pyc", ".pyo"}
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        assert "C:\\Users\\" not in text
        assert "C:\\dev\\" not in text
        for pattern in SECRET_PATTERNS:
            assert not pattern.search(text), f"secret-shaped text in {path}"
