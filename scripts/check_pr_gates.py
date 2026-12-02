#!/usr/bin/env python3
"""
Stovo Toolchain - Static PR Quality & Cognitive Debt Gate.
Enforces:
1. Anti-test-weakening (prevents deleting tests, net-removal of assertions, or adding skip markers).
2. PR sizing limit (default <= 400 LOC) to minimize cognitive review fatigue.
3. Emergency bypass mechanism for P0 critical hotfixes.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_IGNORED_EXTENSIONS = {
    ".lock", ".png", ".jpg", ".jpeg", ".svg", ".ico", ".wasm",
    ".sqlite3", ".min.js", ".min.css", ".map", ".sum"
}

DEFAULT_IGNORED_PATHS = [
    ".okf-index/",
    "uv.lock",
    "Cargo.lock",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "vendor/",
    "target/",
    ".venv/",
    "node_modules/",
]


def run_git(args: list[str]) -> str:
    result = subprocess.run(
        ["git", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout.strip()


def run_git_diff(args: list[str], fallback_args: list[str]) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if result.returncode == 0:
        return result.stdout.strip()
    fallback = subprocess.run(["git", *fallback_args], capture_output=True, text=True, check=False)
    if fallback.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {result.stderr.strip()}; fallback failed: {fallback.stderr.strip()}")
    return fallback.stdout.strip()


def resolve_base_ref(specified_base: str | None) -> str:
    candidates: list[str] = []
    if specified_base:
        candidates.extend([specified_base, f"origin/{specified_base}"])
        for candidate in candidates:
            if subprocess.run(["git", "rev-parse", "--verify", candidate], check=False, capture_output=True).returncode == 0:
                return candidate
        raise ValueError(f"Specified base ref does not exist: {specified_base}")
    candidates.extend(["origin/main", "main", "origin/master", "master", "HEAD~1"])
    for candidate in candidates:
        if subprocess.run(["git", "rev-parse", "--verify", candidate], check=False, capture_output=True).returncode == 0:
            return candidate
    raise ValueError("Could not auto-detect a base ref (tried origin/main, main, origin/master, master, HEAD~1)")


def check_pr_sizing(
    base_ref: str,
    head_ref: str,
    max_loc: int,
    extra_ignored_paths: list[str] | None = None
) -> tuple[bool, int, str]:
    numstat = run_git_diff(
        ["diff", "--numstat", f"{base_ref}...{head_ref}"],
        ["diff", "--numstat", base_ref, head_ref],
    )

    total_added = 0
    total_deleted = 0
    file_details: list[str] = []

    ignored_paths = list(DEFAULT_IGNORED_PATHS)
    if extra_ignored_paths:
        ignored_paths.extend(extra_ignored_paths)

    for line in numstat.splitlines():
        parts = line.split("\t")
        if len(parts) != 3:
            continue
        add_str, del_str, file_path = parts
        if any(file_path.startswith(ignored) or f"/{ignored}" in file_path for ignored in ignored_paths):
            continue
        if Path(file_path).suffix.lower() in DEFAULT_IGNORED_EXTENSIONS:
            continue
        if add_str == "-" or del_str == "-":
            # Binary file
            continue

        try:
            added = int(add_str)
            deleted = int(del_str)
        except ValueError:
            continue

        total_added += added
        total_deleted += deleted
        file_details.append(f"  {file_path}: +{added} -{deleted}")

    total_changed = total_added + total_deleted
    passed = total_changed <= max_loc

    summary = (
        f"PR Size: {total_changed} LOC (+{total_added}/-{total_deleted}) "
        f"[Target: <= {max_loc} LOC]\n"
        + "\n".join(file_details[:15])
    )
    if len(file_details) > 15:
        summary += f"\n  ... and {len(file_details) - 15} more files"

    return passed, total_changed, summary


def check_anti_test_weakening(
    base_ref: str,
    head_ref: str,
    test_dirs: list[str] | None = None
) -> tuple[bool, list[str]]:
    test_args = ["--", *(test_dirs or ["tests/", "test/"])]

    diff = run_git_diff(
        ["diff", "-U0", f"{base_ref}...{head_ref}", *test_args],
        ["diff", "-U0", base_ref, head_ref, *test_args],
    )

    violations: list[str] = []
    current_file = ""
    removed_asserts: dict[str, list[str]] = {}
    added_asserts: dict[str, int] = {}

    # Regex patterns for Python, Rust, TS/Kotlin test weakening
    re_removed_assert = re.compile(r"^\-\s*(assert\b|self\.assert|assert_eq!|assert_ne!|assertThat|expect\()")
    re_added_assert = re.compile(r"^\+\s*(assert\b|self\.assert|assert_eq!|assert_ne!|assertThat|expect\()")
    re_test_def = re.compile(r"^\-\s*(def\s+test_|fn\s+test_|@Test\s+fun|it\(|test\()")
    re_raises = re.compile(r"^\-\s*(with\s+)?pytest\.raises|^\-\s*#\[should_panic\]")
    re_skip = re.compile(r"^\+\s*(@pytest\.mark\.(skip|xfail)|#\[ignore\]|@Disabled|@Ignore|xit\(|xtest\()")

    for line in diff.splitlines():
        if line.startswith("--- a/"):
            current_file = line[6:]
            continue
        if line.startswith("+++ b/"):
            current_file = line[6:]
            continue

        if line.startswith("-") and not line.startswith("---"):
            if re_removed_assert.search(line):
                removed_asserts.setdefault(current_file, []).append(line[1:].strip())
            elif re_test_def.search(line):
                violations.append(f"{current_file}: Deleted test definition: '{line[1:].strip()}'")
            elif re_raises.search(line):
                violations.append(f"{current_file}: Removed test expectation check: '{line[1:].strip()}'")
        elif line.startswith("+") and not line.startswith("+++"):
            if re_added_assert.search(line):
                added_asserts[current_file] = added_asserts.get(current_file, 0) + 1
            elif re_skip.search(line):
                violations.append(f"{current_file}: Added test suppression/skip marker: '{line[1:].strip()}'")

    # Allow in-place assertion updates; flag only net assertion removals per file.
    for file_path, removed in removed_asserts.items():
        replacements = added_asserts.get(file_path, 0)
        for item in removed[replacements:]:
            violations.append(f"{file_path}: Net removed assertion: '{item}'")

    passed = len(violations) == 0
    return passed, violations


def check_emergency_bypass() -> tuple[bool, str]:
    if os.environ.get("TOOLCHAIN_EMERGENCY_BYPASS") in {"1", "true", "TRUE"}:
        return True, "Triggered via environment variable TOOLCHAIN_EMERGENCY_BYPASS"

    commit_msg = run_git(["log", "-1", "--pretty=%B"])
    if "[hotfix-bypass]" in commit_msg.lower():
        return True, "Triggered via commit message tag '[hotfix-bypass]'"

    return False, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Stovo Toolchain - Quality & Cognitive Debt Gate.")
    parser.add_argument("--base", default=None, help="Base commit or branch (default: auto-detected)")
    parser.add_argument("--head", default="HEAD", help="Head commit or branch (default: HEAD)")
    parser.add_argument("--max-loc", type=int, default=400, help="Maximum allowed LOC (default: 400)")
    parser.add_argument("--strict-size", action="store_true", help="Fail if PR size exceeds limit")
    parser.add_argument("--test-dir", action="append", help="Directories to inspect for tests (default: tests, test)")
    parser.add_argument("--ignore-path", action="append", help="Extra paths to ignore from LOC calculation")
    parser.add_argument("--allow-bypass", action="store_true", help="Allow emergency bypass if flag or tag is present")
    args = parser.parse_args()

    is_bypassed, bypass_reason = check_emergency_bypass()
    if is_bypassed and args.allow_bypass:
        print(f"\n⚠️  EMERGENCY BYPASS ACTIVE: {bypass_reason}")
        print("Gates skipped for critical incident resolution.")
        return 0

    try:
        base = resolve_base_ref(args.base)
    except (RuntimeError, ValueError) as error:
        print(f"Unable to resolve PR base: {error}", file=sys.stderr)
        return 2
    head = args.head
    print(f"Checking PR gates: base={base}, head={head}")

    size_passed, total_loc, size_summary = check_pr_sizing(base, head, args.max_loc, args.ignore_path)
    print("\n--- 1. Cognitive Debt & PR Sizing Gate ---")
    print(size_summary)

    test_passed, test_violations = check_anti_test_weakening(base, head, args.test_dir)
    print("\n--- 2. Anti-Test-Weakening Gate ---")
    if test_passed:
        print("✅ No test deletions, removed assertions, or skip markers detected.")
    else:
        print("❌ Test weakening policy violations detected:")
        for v in test_violations:
            print(f"  - {v}")
        print("\nPolicy violation: AGENTS.md rule 'Never weaken or delete a test to make a change pass.'")

    # Write summary for GitHub Actions Step Summary if in CI
    gh_step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if gh_step_summary:
        with open(gh_step_summary, "a", encoding="utf-8") as f:
            f.write("### 🛡️ Stovo Toolchain Quality Gate Report\n\n")
            f.write(f"- **PR Sizing:** {'✅ Passed' if size_passed else '⚠️ Exceeded'} ({total_loc} / {args.max_loc} LOC)\n")
            f.write(f"- **Anti-Test-Weakening:** {'✅ Passed' if test_passed else '❌ Failed'}\n")
            if test_violations:
                f.write("\n<details><summary>Violations details</summary>\n\n")
                for v in test_violations:
                    f.write(f"- `{v}`\n")
                f.write("\n</details>\n")

    if not test_passed:
        return 1

    if not size_passed and args.strict_size:
        print(f"\n❌ PR size ({total_loc} LOC) exceeds limit of {args.max_loc} LOC. Split into smaller stacked PRs.")
        return 1

    print("\n✅ All quality gates passed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
