"""Command line entry point: `mvpsync scan <portfolio>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mvpsync import DEFAULT_REQUIRED_TARGET_SDK, __version__
from mvpsync.checks import load_recipes, run_checks
from mvpsync.detect import detect_app
from mvpsync.report import AppResult, build_report, write_html, write_json
from mvpsync.portfolio import discover_projects


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mvpsync",
        description="Scan Android apps for target-SDK upgrade gaps.",
    )
    parser.add_argument("--version", action="version", version=f"mvpsync {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("recipes", help="list the checks and the API level each applies from")
    fix = sub.add_parser("fix", help="apply the safe, deterministic fixes to an app")
    fix.add_argument("app", type=Path, help="the app's folder (or a folder of apps)")
    fix.add_argument("--target-sdk", type=int, default=DEFAULT_REQUIRED_TARGET_SDK,
                     help=f"target SDK to upgrade to (default {DEFAULT_REQUIRED_TARGET_SDK})")
    fix.add_argument("--only", default="", help="comma-separated check ids to fix, e.g. SDK-001,SDK-002")
    fix.add_argument("--dry-run", action="store_true", help="show what would change without writing")
    fix.add_argument("--summary", type=Path, help="also write a markdown summary of the fixes here")
    skill = sub.add_parser("skill", help="export the checks as an agent skill (SKILL.md + reference)")
    skill.add_argument("--out", type=Path, default=None,
                       help="folder to write the skill into (default: skills/android-target-sdk-upgrade)")

    scan = sub.add_parser("scan", help="scan a folder of Android apps")
    scan.add_argument("portfolio", type=Path, help="one app, or a folder holding many")
    scan.add_argument(
        "--target-sdk", type=int, default=DEFAULT_REQUIRED_TARGET_SDK,
        help=f"target API level to check against (default {DEFAULT_REQUIRED_TARGET_SDK})",
    )
    scan.add_argument("--max-depth", type=int, default=4,
                      help="how deep to look for projects inside the portfolio")
    scan.add_argument("--out", type=Path, default=None,
                      help="write report.json and report.html into this folder")
    scan.add_argument("--quiet", action="store_true", help="only print the summary line")
    return parser


def cmd_scan(args: argparse.Namespace) -> int:
    if not args.portfolio.is_dir():
        print(f"error: {args.portfolio} is not a folder", file=sys.stderr)
        return 2
    projects = discover_projects(args.portfolio, max_depth=args.max_depth)
    if not projects:
        print("No Android projects found.")
        return 1
    if not args.quiet:
        print(f"Found {len(projects)} Android project(s); checking against API {args.target_sdk}:\n")
    recipes = load_recipes()
    results = []
    skipped = []
    for project in projects:
        app = detect_app(project, project.display_name(args.portfolio))
        if not app.app_modules:
            # A library or plugin build (e.g. a native helper) ships no app of its own.
            skipped.append({"name": app.name, "reason": "no app module found (library or plugin build)"})
            continue
        findings = run_checks(app, args.target_sdk, recipes)
        results.append(AppResult(app, findings))
        if not args.quiet:
            print(format_app(app, args.target_sdk))
            print(format_findings(findings))
    if skipped and not args.quiet:
        names = ", ".join(s["name"] for s in skipped)
        print(f"Skipped {len(skipped)} build(s) with no app module: {names}\n")
    report = build_report(results, args.target_sdk, args.portfolio, skipped)
    r = report["summary"]["readiness"]
    print(f"Summary: {r['at-risk']} at risk, {r['needs-work']} need work, "
          f"{r['minor']} minor fixes, {r['bump-only']} version bump only, {r['ready']} ready.")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        write_json(report, args.out / "report.json")
        write_html(report, args.out / "report.html")
        print(f"Wrote {args.out / 'report.html'} and {args.out / 'report.json'}")
    return 0


def cmd_fix(args: argparse.Namespace) -> int:
    from mvpsync.fix import fix_app
    projects = discover_projects(args.app, max_depth=4) if args.app.is_dir() else []
    if not projects:
        print(f"error: no Android project found in {args.app}", file=sys.stderr)
        return 2
    only = {x.strip() for x in args.only.split(",") if x.strip()} or None
    md = []
    for project in projects:
        app = detect_app(project, project.display_name(args.app))
        if not app.app_modules:
            continue
        results, left, ed = fix_app(app, args.target_sdk, only=only, dry_run=args.dry_run)
        verb = "Would fix" if args.dry_run else "Fixed"
        print(f"{app.name}  [{app.type_label}]")
        md.append(f"### {app.name}\n")
        md.append(f"Upgrade to target SDK {args.target_sdk}.\n")
        md.append("| Check | Result | Files |\n|---|---|---|")
        for r in results:
            mark = verb if r.applied else "Not fixed"
            print(f"  {mark:9} {r.id}: {r.note}")
            files = ", ".join(f"`{f}`" for f in r.files)
            md.append(f"| {r.id} | {'fixed' if r.applied else 'not fixed'}: {r.note} | {files} |")
        if left:
            print("  Left for review:")
            md.append("\nLeft for review:\n")
            for f in left:
                print(f"    {f.id} {f.recipe.title}")
                md.append(f"- {f.id}: {f.recipe.title}. {f.recipe.fix}")
        print()
        md.append("")
    if args.summary:
        args.summary.write_text("\n".join(md) + "\n", encoding="utf-8")
    return 0


STATUS_TEXT = {"live": "affects users now", "upcoming": "when you raise the target",
               "unknown": "target unknown"}


def format_findings(findings) -> str:
    if not findings:
        return "  No gaps found.\n"
    lines = [f"  {len(findings)} gap(s):"]
    for f in findings:
        r = f.recipe
        review = ", review" if r.confidence == "review" else ""
        lines.append(f"  [{r.severity.upper():6}] {r.id} {r.title}"
                     f"  (API {r.introduced_in or 'any'}, {STATUS_TEXT[f.status]}, autofix: {r.autofix}{review})")
        if f.detail:
            lines.append(f"           {f.detail}")
        for loc in f.locations[:3]:
            where = f"{loc.file}:{loc.line}" if loc.line else loc.file
            lines.append(f"           {where}  {loc.snippet}")
        if len(f.locations) > 3:
            lines.append(f"           ... and {len(f.locations) - 3} more")
    return "\n".join(lines) + "\n"


def format_sdk(value) -> str:
    if value.value is not None:
        return str(value.value)
    return "unknown"


def format_app(app, required: int) -> str:
    tgt = app.target_sdk
    gap = ""
    if tgt.value is not None:
        gap = "  (meets the target)" if tgt.value >= required else f"  (needs {required})"
    lines = [f"{app.name}  [{app.type_label}]"]
    if app.framework_version:
        lines.append(f"  framework: {app.framework_version}")
    lines.append(f"  target SDK: {format_sdk(tgt)}{gap}")
    if tgt.note:
        lines.append(f"    note: {tgt.note}")
    if app.primary is not None:
        lines.append(f"  compile SDK: {format_sdk(app.primary.compile_sdk)}"
                     f"   min SDK: {format_sdk(app.primary.min_sdk)}")
    lines.append(f"  modules: {len(app.app_modules)} app, "
                 f"{len(app.modules) - len(app.app_modules)} library")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "scan":
        return cmd_scan(args)
    if args.command == "fix":
        return cmd_fix(args)
    if args.command == "skill":
        from mvpsync.skill import SKILL_NAME, export_skill
        out = args.out or Path("skills") / SKILL_NAME
        for path in export_skill(out):
            print(f"Wrote {path}")
        return 0
    if args.command == "recipes":
        for r in sorted(load_recipes(), key=lambda r: (r.introduced_in, r.id)):
            print(f"{r.id:8} API {r.introduced_in or 'any':<3} {r.severity:6} autofix:{r.autofix:7} {r.title}")
        return 0
    return 2  # pragma: no cover - argparse enforces the choices


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
