#!/usr/bin/env python3
"""
run_pipeline.py
~~~~~~~~~~~~~~~
CLI entry point for the Agentic SDLC Pipeline.

Usage:
    python run_pipeline.py --story PROJ-42
    python run_pipeline.py --story PROJ-42 --step requirements
    python run_pipeline.py --story PROJ-42 --dry-run
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from src.pipeline.orchestrator import PipelineConfig, SDLCOrchestrator

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Agentic SDLC Pipeline: JIRA story → GitHub PR"
    )
    parser.add_argument("--story", help="JIRA issue key (e.g. PROJ-42); required unless --pr/--diff-file")
    parser.add_argument(
        "--step",
        choices=SDLCOrchestrator.STEPS,
        help="Run a single step instead of the full pipeline",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Skip GitHub API calls; print PR body to stdout instead",
    )
    parser.add_argument(
        "--base-branch",
        default="main",
        help="Target branch for the PR (default: main)",
    )
    parser.add_argument(
        "--pr", type=int, help="Analyse this PR's diff and post the documentation-sync comment"
    )
    parser.add_argument(
        "--diff-file", type=Path, help="Analyse a local unified-diff file (offline demo); prints the comment"
    )
    parser.add_argument(
        "--run", help="Write artefacts to docs/run_<RUN> (e.g. --run v2) instead of docs/<story>"
    )
    return parser.parse_args()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args()
    if not (args.story or args.pr or args.diff_file):
        print("error: --story is required unless --pr or --diff-file is given", file=sys.stderr)
        return 2

    config = PipelineConfig(
        jira_story_id=args.story or "doc-sync",
        repo_root=Path("."),
        docs_root=Path("docs") / (f"run_{args.run}" if args.run else args.story or "doc-sync"),
        src_root=Path("src"),
        tests_root=Path("tests"),
        base_branch=args.base_branch,
        dry_run=args.dry_run,
        interactive=False,
    )

    orchestrator = SDLCOrchestrator(config)

    if args.pr or args.diff_file:
        print(orchestrator.sync_pr_docs(args.pr, args.diff_file))
    elif args.step:
        orchestrator.run_step(args.step)
        print(f"✅ Step '{args.step}' complete.")
    else:
        pr_url = orchestrator.run_all()
        print(f"\n🎉 Pipeline complete!\n📎 Pull Request: {pr_url}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
