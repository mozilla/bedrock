# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

# /// script
# requires-python = ">=3.10"
# dependencies = ["defusedxml==0.7.1"]
# ///

"""Print a PR's project coverage, and its change from main, as markdown.

Usage: pipx run coverage_summary.py BASE_COVERAGE_XML PR_COVERAGE_XML

A missing or unreadable file is reported in the output instead of failing, because the
coverage report must never fail CI.
"""

import sys
from pathlib import Path

from defusedxml import ElementTree as ET


def get_line_rate_percent(coverage_xml_path: Path) -> float | None:
    """Return the overall line coverage in a Cobertura XML report, or None if it can't be read."""
    try:
        return float(ET.parse(coverage_xml_path).getroot().get("line-rate")) * 100
    except (OSError, ET.ParseError, TypeError, ValueError):
        return None


def build_summary(base_percent: float | None, pr_percent: float | None) -> str:
    """Return the markdown summary for the PR comment."""
    if pr_percent is None:
        return "No coverage report was produced for this PR."

    summary = f"**Project coverage:** {pr_percent:.2f}%"
    if base_percent is None:
        summary += " (no baseline from main was found)"
    else:
        summary += f" ({pr_percent - base_percent:+.2f} percentage points vs main at {base_percent:.2f}%)"
    return summary


if __name__ == "__main__":
    base_coverage_path, pr_coverage_path = Path(sys.argv[1]), Path(sys.argv[2])
    summary = build_summary(
        base_percent=get_line_rate_percent(base_coverage_path),
        pr_percent=get_line_rate_percent(pr_coverage_path),
    )
    print(summary)
