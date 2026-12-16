#!/usr/bin/env python3
"""Accuracy run: scan a fixed set of public Android apps, pinned to exact commits.

    python scripts/accuracy_run.py --cache .cache/accuracy --out reports/accuracy

Each app is fetched at its pinned commit (shallow, so it stays small), then
`mvpsync scan` runs over the whole set. The script prints a markdown table of
the results, which is what docs/accuracy/README.md was written from. Pinning
the commits keeps the numbers reproducible; bump them on purpose, then
re-check the findings by hand.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

# name, repository, commit
APPS = [
    ("AmazeFileManager", "https://github.com/TeamAmaze/AmazeFileManager", "80b6418b5f06d6677dba23ff2ed4bc9e17e673a9"),
    ("Anki-Android", "https://github.com/ankidroid/Anki-Android", "5f32ccef51497473c874dda90a63f6e2c601c4f6"),
    ("AntennaPod", "https://github.com/AntennaPod/AntennaPod", "682c97ea5403f17bee4633210e5ba1eeaf24c08f"),
    ("Calculator", "https://github.com/FossifyOrg/Calculator", "432fa85dc937e64cf60d962673ecd0d231d516fe"),
    ("Gallery", "https://github.com/FossifyOrg/Gallery", "9bb7d31bce47255c2131a3523d00b1cc0c772578"),
    ("NewPipe", "https://github.com/TeamNewPipe/NewPipe", "22992590548ae25cb23bfd0bbc2579f418a00aca"),
    ("Obtainium", "https://github.com/ImranR98/Obtainium", "c570dccb097e7d5593234c369a359b730a128d5a"),
    ("ReadYou", "https://github.com/Ashinch/ReadYou", "d2b979ccad9a3e54b9499929a9dc2824578b0fd9"),
    ("StreetComplete", "https://github.com/streetcomplete/StreetComplete", "3574168411e38aa3b5d01a309d3e55b3391e67a0"),
    ("localsend", "https://github.com/localsend/localsend", "c9c3e3fc01fbf96a835838b067a30f51787344bc"),
    ("mattermost-mobile", "https://github.com/mattermost/mattermost-mobile", "efb21cf39e218ab82cf2814f85db116cb802fc79"),
    ("nowinandroid", "https://github.com/android/nowinandroid", "2982e63cb691ad49cd009aab43dc206fee6699c2"),
    ("sunflower", "https://github.com/android/sunflower", "2a357a31551bb53f3fe80382a9ce6d30bcc8b960"),
]


def git(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def fetch(cache: Path, name: str, repo: str, commit: str) -> None:
    dest = cache / name
    head = dest / ".git" / "HEAD"
    if head.exists():
        current = subprocess.run(["git", "rev-parse", "HEAD"], cwd=dest, capture_output=True, text=True).stdout.strip()
        if current == commit:
            return
    else:
        dest.mkdir(parents=True, exist_ok=True)
        git("init", "-q", cwd=dest)
        git("remote", "add", "origin", repo, cwd=dest)
    git("fetch", "-q", "--depth", "1", "origin", commit, cwd=dest)
    git("checkout", "-q", "--force", "FETCH_HEAD", cwd=dest)


def table(report: dict) -> str:
    rows = ["| App | Type | Target | Readiness | High | Medium | Low |", "|---|---|---|---|---|---|---|"]
    for a in report["apps"]:
        c = a["counts"]
        target = a["target_sdk"]["value"] if a["target_sdk"] else None
        rows.append(f"| {a['name']} | {a['type_label']} | {target if target is not None else 'unknown'} "
                    f"| {a['readiness']} | {c.get('high', 0)} | {c.get('medium', 0)} | {c.get('low', 0)} |")
    for s in report.get("skipped", []):
        rows.append(f"| {s['name']} | not checked | | {s['reason']} | | | |")
    return "\n".join(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cache", type=Path, default=Path(".cache/accuracy"), help="where the apps are fetched")
    ap.add_argument("--out", type=Path, default=Path("reports/accuracy"), help="where the report goes")
    ap.add_argument("--target-sdk", type=int, default=37)
    args = ap.parse_args()

    args.cache.mkdir(parents=True, exist_ok=True)
    for name, repo, commit in APPS:
        print(f"fetching {name} @ {commit[:7]}", file=sys.stderr)
        fetch(args.cache, name, repo, commit)

    subprocess.run([sys.executable, "-m", "mvpsync", "scan", str(args.cache), "--quiet",
                    "--target-sdk", str(args.target_sdk), "--out", str(args.out)], check=True)
    report = json.loads((args.out / "report.json").read_text())
    print(table(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
