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
    ai = fix.add_argument_group("AI fixes", "let a model fix what the rules leave for review")
    ai.add_argument("--ai", action="store_true", help="hand the findings left for review to a model")
    ai.add_argument("--print-prompts", action="store_true",
                    help="with --ai: print what would be sent and a token estimate; send nothing")
    ai.add_argument("--config", type=Path, help="settings file with an [ai] table (default ./mvpsync.toml)")
    ai.add_argument("--provider", choices=("anthropic", "fake"), help="model provider (default anthropic)")
    ai.add_argument("--model", help="model name (default claude-opus-5-5)")
    ai.add_argument("--max-tokens", type=int, help="token cap for the whole run (input + output)")
    ai.add_argument("--fake-replies", help="folder of canned replies for the fake provider")
    ai.add_argument("--verify-cmd", action="append",
                    help="command that must pass after each AI fix, run in the app folder "
                         "(repeatable; replaces the default build, lint and unit tests)")
    ai.add_argument("--no-build", action="store_true",
                    help="check AI fixes by re-scanning only, without building (the summary says so)")
    ai.add_argument("--json", type=Path, help="with --ai: also write the results as JSON here")
    skill = sub.add_parser("skill", help="export the checks as an agent skill (SKILL.md + reference)")
    skill.add_argument("--out", type=Path, default=None,
                       help="folder to write the skill into (default: skills/android-target-sdk-upgrade)")

    dash = sub.add_parser("dashboard", help="build a static dashboard from scan reports and fix summaries")
    dash.add_argument("reports", type=Path, nargs="+",
                      help="folders (or files) holding report.json and any fix summary JSON")
    dash.add_argument("--out", type=Path, default=Path("site"), help="folder to write the site into (default: site)")
    dash.add_argument("--screenshots", type=Path, action="append",
                      help="folder with one subfolder of images per app, named like the app (repeatable)")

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
    if args.print_prompts and not args.ai:
        print("error: --print-prompts goes with --ai", file=sys.stderr)
        return 2
    config = None
    if args.ai:
        from mvpsync.ai.config import ConfigError, load_config
        try:
            config = load_config(args.config, provider=args.provider, model=args.model,
                                 max_tokens=args.max_tokens, fake_replies=args.fake_replies)
        except ConfigError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
        if not args.print_prompts:
            if args.dry_run:
                print("error: --ai changes files; use --ai --print-prompts to preview", file=sys.stderr)
                return 2
            return _cmd_ai_fix(args, projects, only, config)
        # Printing prompts must not change the app, so the rule fixes only plan.
        args.dry_run = True
    md = []
    previews = []
    for project in projects:
        app = detect_app(project, project.display_name(args.app))
        if not app.app_modules:
            continue
        skip = None
        if config:
            from mvpsync.ai.prompt import ai_owned
            skip = ai_owned(app, run_checks(app, args.target_sdk, load_recipes()))
        results, left, ed = fix_app(app, args.target_sdk, only=only, dry_run=args.dry_run, skip=skip)
        if config:
            from mvpsync.ai.fixer import preview
            previews += preview(app, [f for f in left if not only or f.id in only],
                                config, args.target_sdk, overlay=ed.texts)
            continue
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
    if config:
        from mvpsync.ai.fixer import print_prompts
        if not previews:
            print("No findings for the AI to fix.")
            return 0
        budget = print_prompts(previews, config)
        print(f"{len(previews)} prompt(s), about {budget.input_tokens:,} input tokens; "
              f"cap for a run is {config.max_tokens:,}. Nothing was sent.")
        return 0
    if args.summary:
        args.summary.write_text("\n".join(md) + "\n", encoding="utf-8")
    return 0


def _cmd_ai_fix(args, projects, only, config) -> int:
    import json
    from mvpsync.ai.budget import TokenBudget
    from mvpsync.ai.client import ModelError, make_client
    from mvpsync.ai.fixer import Verifier, ai_fix_app, run_summary, summary_markdown
    try:
        client = make_client(config)
    except ModelError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    budget = TokenBudget(config.max_tokens)
    verifier = Verifier(args.verify_cmd, build=not args.no_build)
    who = "fake model" if config.provider == "fake" else config.model
    print(f"AI fixes with {who}; token cap {config.max_tokens:,}; checked by {verifier.label}.\n")
    reports = []
    for project in projects:
        app = detect_app(project, project.display_name(args.app))
        if not app.app_modules:
            continue
        print(f"{app.name}  [{app.type_label}]")
        r = ai_fix_app(app, args.target_sdk, config, client, budget, verifier, only=only)
        reports.append(r)
        for x in r.rule_fixes:
            print(f"  {'Fixed' if x.applied else 'Not fixed':9} {x.id}: {x.note}")
        for x in r.ai_fixes:
            print(f"  {'AI fixed' if x.status == 'fixed' else 'Needs human':11} {x.id}: {x.summary}")
        if r.note:
            print(f"  {r.note}")
        print()
    print(f"Tokens: {budget.input_tokens:,} in, {budget.output_tokens:,} out in {budget.calls} call(s).")
    if args.summary:
        args.summary.write_text(summary_markdown(reports, config, budget), encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(run_summary(reports, config, budget), indent=2) + "\n",
                             encoding="utf-8")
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
    if args.command == "dashboard":
        from mvpsync.dashboard import build_site
        written, problems = build_site(args.reports, args.out, args.screenshots)
        for problem in problems:
            print(f"warning: {problem}", file=sys.stderr)
        apps = sum(p.parent.name == "apps" and p.suffix == ".html" for p in written)
        print(f"Wrote {args.out / 'index.html'} and {apps} app page(s)")
        return 0 if apps else 1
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
