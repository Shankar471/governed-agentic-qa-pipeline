"""AST-based mutation-readiness and assertion-quality audit for generated tests."""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class AuditFinding:
    file: str
    test_name: str
    line: int
    reason: str


def _is_tautology(node: ast.Assert) -> bool:
    test = node.test
    if isinstance(test, ast.Constant) and bool(test.value) is True:
        return True
    if (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and ast.dump(test.left) == ast.dump(test.comparators[0])
    ):
        return True
    return False


def _is_expect_call(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "expect"
    )


def audit_file(path: Path) -> tuple[int, list[AuditFinding]]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    findings: list[AuditFinding] = []
    test_count = 0

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            test_count += 1
            asserts = [n for n in ast.walk(node) if isinstance(n, ast.Assert)]
            expects = [n for n in ast.walk(node) if _is_expect_call(n)]

            if not asserts and not expects:
                findings.append(
                    AuditFinding(str(path), node.name, node.lineno, "No assert or expect() call found")
                )

            for a in asserts:
                if _is_tautology(a):
                    findings.append(
                        AuditFinding(str(path), node.name, a.lineno, "Tautological assertion detected")
                    )

            for sub in ast.walk(node):
                if isinstance(sub, ast.ExceptHandler):
                    if len(sub.body) == 1 and isinstance(sub.body[0], ast.Pass):
                        findings.append(
                            AuditFinding(str(path), node.name, sub.lineno, "Swallowed exception (except: pass)")
                        )

    return test_count, findings


def run_audit(targets: list[str]) -> int:
    total_tests = 0
    all_findings: list[AuditFinding] = []

    for target in targets:
        root = Path(target)
        if not root.exists():
            continue
        for py_file in sorted(root.rglob("test_*.py")):
            count, findings = audit_file(py_file)
            total_tests += count
            all_findings.extend(findings)

    print(f"[mutation-audit] Scanned {total_tests} test(s); findings: {len(all_findings)}")
    for f in all_findings:
        print(f"  FAIL {f.file}:{f.line} ({f.test_name}) -> {f.reason}")

    return 1 if all_findings else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit test suites for weak or tautological assertions.")
    parser.add_argument(
        "--targets",
        nargs="+",
        default=["tests", "tests_playwright"],
        help="Directories to scan for test_*.py files.",
    )
    args = parser.parse_args()
    return run_audit(args.targets)


if __name__ == "__main__":
    sys.exit(main())
