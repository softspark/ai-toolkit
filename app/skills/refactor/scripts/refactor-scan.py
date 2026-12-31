#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Detect code smells deterministically: long functions, deep nesting, large files.

With --oversized, list only the source files over a line limit instead.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

IGNORE_DIRS = {'.git', 'node_modules', '__pycache__', '.venv', 'venv', 'dist', 'build', '.next', 'vendor', '.cache'}

SOURCE_EXTS = {'.py', '.ts', '.js', '.tsx', '.jsx', '.go', '.php', '.dart'}

# --oversized only counts lines, so it covers more languages than the smell scan.
# Data files (JSON, SQL, ARB, SVG, lockfiles) are left out by not being listed.
OVERSIZED_EXTS = SOURCE_EXTS | {
    '.mjs', '.cjs', '.mts', '.cts', '.vue', '.svelte', '.java', '.kt', '.kts', '.swift', '.m', '.mm',
    '.c', '.cc', '.cpp', '.cxx', '.h', '.hpp', '.cs', '.rs', '.rb', '.scala', '.sh', '.css', '.scss',
}

OVERSIZED_IGNORE_DIRS = IGNORE_DIRS | {
    'migrations', 'Migrations', 'vendored', 'third_party', 'Pods', '.dart_tool', '.nuxt', '.output', 'coverage',
}

DEFAULT_MAX_LINES = 1000

GENERATED_NAME = re.compile(
    r'\.(?:g|freezed|gr|mocks|pb|pbenum|pbgrpc|pbjson)\.dart$'
    r'|^app_localizations(?:_\w+)?\.dart$'
    r'|\.generated\.\w+$|\.min\.(?:js|css)$|\.pb\.go$|_pb2(?:_grpc)?\.py$'
)

# Looked for in the first lines only: deeper in a file it is prose or a template.
GENERATED_HEADER = re.compile(r'@generated\b|\bGENERATED CODE\b|\bCode generated\b.*\bDO NOT EDIT\b')
GENERATED_HEADER_LINES = 10

THRESHOLDS = {
    'long_function_lines': 100,
    'deep_nesting_levels': 4,
    'large_file_lines': 300,
    'many_functions': 15,
}

FUNC_PATTERNS = {
    '.py': re.compile(r'^(\s*)def\s+(\w+)\s*\('),
    '.js': re.compile(r'^(\s*)(?:(?:async\s+)?function\s+(\w+)|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\()'),
    '.jsx': re.compile(r'^(\s*)(?:(?:async\s+)?function\s+(\w+)|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\()'),
    '.ts': re.compile(r'^(\s*)(?:(?:async\s+)?function\s+(\w+)|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\()'),
    '.tsx': re.compile(r'^(\s*)(?:(?:async\s+)?function\s+(\w+)|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\()'),
    '.go': re.compile(r'^(\s*)func\s+(?:\([^)]*\)\s+)?(\w+)\s*\('),
    '.php': re.compile(r'^(\s*)(?:public|private|protected|static|\s)*function\s+(\w+)'),
    '.dart': re.compile(r'^(\s*)(?:\w+\s+)?(\w+)\s*\([^)]*\)\s*(?:async\s*)?\{'),
}


def find_source_files(root: str, exts: set = SOURCE_EXTS, ignore_dirs: set = IGNORE_DIRS) -> list:
    result = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in ignore_dirs]
        for fn in filenames:
            if Path(fn).suffix in exts:
                result.append(os.path.join(dirpath, fn))
    return result


def measure_nesting(line: str, ext: str) -> int:
    """Measure nesting depth from indentation."""
    if not line.strip():
        return 0
    if ext == '.py':
        # Python: 4 spaces = 1 level
        spaces = len(line) - len(line.lstrip())
        return spaces // 4
    else:
        # Brace languages: count { minus } up to this point is complex,
        # so use indentation heuristic (2 or 4 spaces = 1 level)
        spaces = len(line) - len(line.lstrip())
        tab_count = line.count('\t')
        if tab_count > 0:
            return tab_count
        indent_size = 2 if spaces % 2 == 0 and spaces % 4 != 0 else 4
        return spaces // indent_size


def analyze_file(filepath: str, project_root: str) -> dict:
    ext = Path(filepath).suffix
    rel_path = os.path.relpath(filepath, project_root)
    smells = []

    try:
        with open(filepath, 'r', errors='replace') as f:
            lines = f.readlines()
    except OSError:
        return {"file": rel_path, "smells": [], "functions": 0}

    total_lines = len(lines)
    func_pattern = FUNC_PATTERNS.get(ext)
    if not func_pattern:
        return {"file": rel_path, "smells": [], "functions": 0}

    # Find function boundaries
    functions = []
    for i, line in enumerate(lines):
        m = func_pattern.match(line)
        if m:
            name = next((g for g in m.groups()[1:] if g is not None), 'anonymous')
            indent = len(m.group(1).expandtabs(4))
            functions.append({"name": name, "start": i + 1, "indent": indent})

    # Calculate function lengths
    for idx, func in enumerate(functions):
        if idx + 1 < len(functions):
            end = functions[idx + 1]["start"] - 1
        else:
            end = total_lines
        func["length"] = end - func["start"] + 1

    # Detect max nesting per function
    for func in functions:
        start_idx = func["start"] - 1
        end_idx = start_idx + func["length"]
        max_depth = 0
        for i in range(start_idx, min(end_idx, total_lines)):
            depth = measure_nesting(lines[i], ext)
            # Relative nesting: subtract function's own indent level
            relative_depth = depth - (func["indent"] // 4) - 1
            if relative_depth > max_depth:
                max_depth = relative_depth
        func["max_nesting"] = max(max_depth, 0)

    # Flag smells
    for func in functions:
        if func["length"] > THRESHOLDS['long_function_lines']:
            smells.append({
                "type": "long_function",
                "severity": "high" if func["length"] > 2 * THRESHOLDS['long_function_lines'] else "medium",
                "file": rel_path,
                "function": func["name"],
                "line": func["start"],
                "detail": f"{func['length']} lines (threshold: {THRESHOLDS['long_function_lines']})",
            })
        if func["max_nesting"] > THRESHOLDS['deep_nesting_levels']:
            smells.append({
                "type": "deep_nesting",
                "severity": "high" if func["max_nesting"] > 6 else "medium",
                "file": rel_path,
                "function": func["name"],
                "line": func["start"],
                "detail": f"depth {func['max_nesting']} (threshold: {THRESHOLDS['deep_nesting_levels']})",
            })

    if total_lines > THRESHOLDS['large_file_lines']:
        smells.append({
            "type": "large_file",
            "severity": "high" if total_lines > 600 else "medium",
            "file": rel_path,
            "function": None,
            "line": None,
            "detail": f"{total_lines} lines (threshold: {THRESHOLDS['large_file_lines']})",
        })

    if len(functions) > THRESHOLDS['many_functions']:
        smells.append({
            "type": "too_many_functions",
            "severity": "medium",
            "file": rel_path,
            "function": None,
            "line": None,
            "detail": f"{len(functions)} functions (threshold: {THRESHOLDS['many_functions']}, possible God class)",
        })

    return {"file": rel_path, "smells": smells, "functions": len(functions)}


def find_oversized(target: str, project_root: str, max_lines: int) -> dict:
    """List source files over max_lines, longest first, with generated ones apart."""
    if os.path.isfile(target):
        files = [target] if Path(target).suffix in OVERSIZED_EXTS else []
    else:
        files = [f for f in find_source_files(target, OVERSIZED_EXTS, OVERSIZED_IGNORE_DIRS) if os.path.isfile(f)]

    oversized = []
    generated = []
    for fp in files:
        with open(fp, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
        if len(lines) <= max_lines:
            continue
        is_generated = GENERATED_NAME.search(os.path.basename(fp)) or any(
            GENERATED_HEADER.search(line) for line in lines[:GENERATED_HEADER_LINES]
        )
        entry = {"file": os.path.relpath(fp, project_root), "lines": len(lines)}
        (generated if is_generated else oversized).append(entry)

    for entries in (oversized, generated):
        entries.sort(key=lambda e: (-e["lines"], e["file"]))
    return {
        "target": os.path.relpath(target, project_root),
        "max_lines": max_lines,
        "files_scanned": len(files),
        "total_oversized": len(oversized),
        "oversized": oversized,
        "skipped_generated": generated,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="refactor-scan.py",
        description="Scan a file or directory for refactoring candidates and print JSON.",
    )
    parser.add_argument("target", nargs="?", metavar="file_or_directory")
    parser.add_argument(
        "--oversized",
        action="store_true",
        help="list only source files over the line limit, without vendored, data and migration files; "
        "generated files are listed apart",
    )
    parser.add_argument(
        "--max-lines",
        type=int,
        metavar="N",
        help=f"line limit for --oversized (default: {DEFAULT_MAX_LINES})",
    )
    args = parser.parse_args()
    if args.max_lines is not None and not args.oversized:
        parser.error("--max-lines needs --oversized")
    if args.max_lines is not None and args.max_lines < 1:
        parser.error("--max-lines must be at least 1")
    return args


def main():
    args = parse_args()
    if args.target is None:
        print(json.dumps({"error": "Usage: refactor-scan.py <file_or_directory>"}))
        sys.exit(1)

    target = os.path.abspath(args.target)
    if not os.path.exists(target):
        print(json.dumps({"error": f"Path not found: {target}"}))
        sys.exit(1)

    # Determine project root
    project_root = target if os.path.isdir(target) else os.path.dirname(target)
    check = project_root
    for _ in range(10):
        # A linked worktree has a .git file, not a directory.
        if os.path.exists(os.path.join(check, '.git')):
            project_root = check
            break
        parent = os.path.dirname(check)
        if parent == check:
            break
        check = parent

    if args.oversized:
        max_lines = DEFAULT_MAX_LINES if args.max_lines is None else args.max_lines
        print(json.dumps(find_oversized(target, project_root, max_lines), indent=2))
        return

    files = [target] if os.path.isfile(target) else find_source_files(target)

    all_smells = []
    files_scanned = 0

    for fp in files:
        result = analyze_file(fp, project_root)
        files_scanned += 1
        all_smells.extend(result["smells"])

    # Sort by severity (high first)
    severity_order = {"high": 0, "medium": 1, "low": 2}
    all_smells.sort(key=lambda s: severity_order.get(s["severity"], 99))

    # Generate recommendation
    if not all_smells:
        recommendation = "No code smells detected. Codebase looks clean."
    elif len(all_smells) <= 3:
        recommendation = "Minor issues found. Address them in your next refactoring pass."
    elif len(all_smells) <= 10:
        recommendation = "Several code smells detected. Prioritize high-severity items."
    else:
        recommendation = "Significant technical debt detected. Consider a dedicated refactoring sprint."

    output = {
        "target": os.path.relpath(target, project_root),
        "smells": all_smells,
        "files_scanned": files_scanned,
        "total_smells": len(all_smells),
        "recommendation": recommendation,
    }

    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
