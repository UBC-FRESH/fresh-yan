"""Documentation/release consistency checks (WP D)."""

from __future__ import annotations

import re
from pathlib import Path

from fresh_yan import __version__


def test_readme_author_order_matches_manuscript():
    readme = Path("README.md").read_text()
    first = readme.find("Paradis, G.")
    second = readme.find("Coupland, K.")
    assert first != -1 and second != -1
    assert first < second
    assert "TSA 08" in readme and "41" in readme


def test_release_and_package_versions_are_distinguished():
    pyproject = Path("pyproject.toml").read_text()
    m = re.search(r'^version = "([^"]+)"', pyproject, re.M)
    assert m and m.group(1) == __version__
    assert __version__ == "0.2.0rc1"
    notes = Path("RELEASE_NOTES.md").read_text()
    assert "v0.1.3" in notes and "10.5281/zenodo.23518081" in notes
    assert "v0.2.0-rc1" in notes and "10.5281/zenodo.25268482" in notes
    assert "archived" in notes.lower() and "not tagged" not in notes.lower()
    assert "v0.1.2" in notes and "10.5281/zenodo.23358263" in notes


def test_closeout_findings_corrections_present():
    near = Path("planning/near-optimal-harvest-findings.md").read_text()
    assert "0.47\u201310.4%" in near
    assert "two of 240 extrema" in near
    replay = Path("planning/managed-landscape-validation-findings.md").read_text()
    assert "split lineage" in replay
    assert "2.27% / 2.04% / 4.27% / 8.08%" in replay


def test_supplementary_readme_is_accurate():
    supp = Path("supplementary/README.md").read_text()
    assert "No curated supplementary pages are currently built" in supp
    assert not Path("scripts/build_supplement.py").exists() or "build_supplement.py" in supp
    assert Path("planning/release-candidate-v0.2.0rc1.md").exists()
    assert Path("planning/pre-submission-audit-report.md").exists()
