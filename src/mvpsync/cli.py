"""Command line entry point: `mvpsync scan <portfolio>`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from mvpsync import DEFAULT_REQUIRED_TARGET_SDK, __version__
from mvpsync.detect import detect_app
from mvpsync.portfolio import discover_projects


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mvpsync",
        description="Scan Android apps for target-SDK upgrade gaps.",
    )
    parser.add_argument("--version", action="version", version=f"mvpsync {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan a folder of Android apps")
    scan.add_argument("portfolio", type=Path, help="one app, or a folder holding many")
    scan.add_argument(
        "--target-sdk", type=int, default=DEFAULT_REQUIRED_TARGET_SDK,
        help=f"target API level to check against (default {DEFAULT_REQUIRED_TARGET_SDK})",
    )
    scan.add_argument("--max-depth", type=int, default=4,
                      help="how deep to look for projects inside the portfolio")
    return parser


def cmd_scan(args: argparse.Namespace) -> int:
    if not args.portfolio.is_dir():
        print(f"error: {args.portfolio} is not a folder", file=sys.stderr)
        return 2
    projects = discover_projects(args.portfolio, max_depth=args.max_depth)
    if not projects:
        print("No Android projects found.")
        return 1
    print(f"Found {len(projects)} Android project(s); checking against API {args.target_sdk}:\n")
    for project in projects:
        app = detect_app(project)
        print(format_app(app, args.target_sdk))
    return 0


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
    return 2  # pragma: no cover - argparse enforces the choices


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
