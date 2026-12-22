"""Run the native C runtime against shared Forever conformance fixtures."""
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from forever.errors import ForeverError
from forever.interpreter import run_source

SUPPORTED_CASES = {
    "arithmetic-precedence",
    "left-associative-division",
    "variables-and-reassignment",
    "conditional-branches",
    "multiple-elif-branches",
    "while-loop",
    "function-and-recursion",
    "lists-and-indexing",
    "dictionary-lookup",
    "dictionary-key-overwrite",
    "nested-dictionary-lookup",
    "string-escapes",
    "boolean-comparison",
    "undefined-variable-error",
    "for-each-list",
    "for-each-unicode-string",
    "for-each-dictionary-keys",
    "for-break-continue",
    "break-outside-loop",
    "continue-outside-loop",
    "match-number",
    "match-string-default",
    "match-boolean-null",
    "match-negative-number",
    "match-rejects-variable-case",
    "match-rejects-duplicate-default",
    "match-words-remain-identifiers",
    "match-identifier-reassignment",
    "match-parenthesized-expression",
    "match-word-as-function-name",
    "c-style-for-loop",
    "c-style-for-loop-break-continue",
    "builtin-length-list-string-dictionary",
    "builtin-append-list",
    "builtin-pop-list",
    "builtin-typed-list-append-valid",
    "builtin-type-of-primitives",
    "builtin-type-of-collections",
    "builtin-sum-and-mean",
    "builtin-dot-product",
    "builtin-zeros",
    "builtin-shape-vector",
    "builtin-shape-matrix",
    "builtin-transpose-matrix",
    "builtin-matrix-multiplication",
    "builtin-mean-fractional",
    "builtin-mse",
    "builtin-accuracy",
    "builtin-precision",
    "builtin-recall",
    "builtin-f1-score",
    "builtin-json-parse-object",
    "builtin-json-stringify-object",
    "string-indexing",
    "string-indexing-negative",
    "string-indexing-out-of-range",
    "logical-and-short-circuits-false-left",
    "logical-or-short-circuits-true-left",
    "logical-operators-evaluate-required-right",
    "logical-and-or-precedence",
    "logical-and-skips-function-call",
    "logical-or-skips-function-call",
    "logical-and-evaluates-required-function-call",
    "class-declaration-basic",
    "class-rejects-duplicate-name",
    "class-rejects-unknown-parent",
    "class-rejects-duplicate-method",
}


DEFERRED_CASES = {
    # Keep every Python/native gap explicit; new fixtures must be classified.
    "unknown-escape-error",
    "not-unary-precedence",
    "typed-nested-dictionary", "escaped-backslash-and-quotes",
    "dictionary-identifier-keys-are-literal", "try-catches-runtime-error",
    "parse-error-inside-try-is-not-caught", "reject-call-on-literal",
    "reject-indexed-assignment", "reject-duplicate-function-parameters",
    "reject-trailing-function-argument-comma",
    "recursive-factorial-zero",
    "recursive-sum-range",
    "nested-function-calls",
    "class-instance-fields-and-method",
    "class-method-mutates-instance-field",
    "class-inherits-parent-method",
    "class-override-calls-super",
    "interface-implemented-method",
    "try-catch-preserves-following-execution",
    "nested-loop-break-is-local",
    "nested-loop-continue-is-local",
    "typed-list-rejects-invalid-append",
}


def render(value):
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    return str(value)


def output_matches(expected_values, actual_lines):
    """Compare printed values, allowing only tiny numeric formatting differences."""
    if len(expected_values) != len(actual_lines):
        return False
    for expected, actual in zip(expected_values, actual_lines):
        if isinstance(expected, (int, float)) and not isinstance(expected, bool):
            try:
                observed = float(actual)
            except ValueError:
                return False
            if not math.isclose(float(expected), observed, rel_tol=1e-12, abs_tol=1e-12):
                return False
        elif actual != render(expected):
            return False
    return True


def check_generated_typed_collection_properties(binary, work, failures):
    """Compare deterministic generated typed-collection programs on both runtimes."""
    rng = random.Random(20261222)
    generated = []

    for case_id in range(50):
        values = [rng.randint(-100, 100) for _ in range(rng.randint(1, 12))]
        index = rng.randrange(len(values))
        source = (
            "list<int> values = [" + ", ".join(map(str, values)) + "]\n"
            + f"print values[{index}]"
        )
        generated.append((f"property-list-{case_id}", source, str(values[index])))

    for case_id in range(30):
        rows = [
            [rng.randint(-50, 50) for _ in range(rng.randint(2, 6))]
            for _ in range(rng.randint(2, 6))
        ]
        row = rng.randrange(len(rows))
        col = rng.randrange(len(rows[row]))
        literal = "[" + ", ".join(
            "[" + ", ".join(map(str, values)) + "]" for values in rows
        ) + "]"
        source = (
            "list<list<int>> matrix = " + literal + "\n"
            + f"print matrix[{row}][{col}]"
        )
        generated.append((f"property-nested-list-{case_id}", source, str(rows[row][col])))

    for case_id in range(20):
        entries = {f"k{i}": rng.randint(-100, 100) for i in range(rng.randint(1, 10))}
        selected = rng.choice(list(entries))
        literal = "{" + ", ".join(
            f'"{key}": {value}' for key, value in entries.items()
        ) + "}"
        source = (
            "dict<string,int> values = " + literal + "\n"
            + f'print values["{selected}"]'
        )
        generated.append((f"property-typed-dictionary-{case_id}", source, str(entries[selected])))

    for name, program, expected in generated:
        reference_output = []
        try:
            run_source(program, output=reference_output.append)
        except ForeverError as exc:
            failures.append(f"{name}: Python reference rejected generated valid program: {exc}")
            continue
        if reference_output != [int(expected)]:
            failures.append(
                f"{name}: Python expected result {expected!r}, got {reference_output!r}"
            )
            continue

        source = work / (name + ".fr")
        source.write_text(program, encoding="utf-8")
        result = subprocess.run(
            [str(binary), str(source)], cwd=work, text=True,
            capture_output=True, check=False,
        )
        actual = result.stdout.rstrip("\n")
        if result.returncode != 0 or actual != expected:
            failures.append(
                f"{name}: expected {expected!r}; got {actual!r}; "
                f"exit={result.returncode}; stderr={result.stderr!r}"
            )


def main():
    binary = Path(sys.argv[1] if len(sys.argv) > 1 else "build/forever-native")
    if not binary.is_absolute():
        binary = (ROOT / binary).resolve()
    fixture_path = ROOT / "tests" / "conformance" / "core.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    cases = {case["name"]: case for case in fixture["cases"]}
    missing = (SUPPORTED_CASES | DEFERRED_CASES) - cases.keys()
    untracked = cases.keys() - (SUPPORTED_CASES | DEFERRED_CASES)
    overlap = SUPPORTED_CASES & DEFERRED_CASES
    if missing or untracked or overlap:
        raise SystemExit(
            "Native conformance inventory mismatch: "
            f"missing={sorted(missing)}, untracked={sorted(untracked)}, "
            f"overlap={sorted(overlap)}"
        )

    native_cases = [
        ("else-if-branch-chain", 'let value = 2\nif value == 1 {\n print "one"\n} else if value == 2 {\n print "two"\n} else {\n print "other"\n}', "two", None),
        ("elif-skips-after-first-match", 'let value = 1\nif value == 1 {\n print "first"\n} elif value == 1 {\n print "second"\n} else {\n print "other"\n}', "first", None),
        ("unary-not-parenthesized-comparison", 'print not (2 > 1)\nprint not (2 < 1)', "false\ntrue", None),
        ("unary-not-uses-boolean-truth", 'print not false\nprint not true', "true\nfalse", None),
        ("string-indexing", 'let word = "Forever"\nprint word[0]\nprint word[3]\nprint word[-1]', "F\ne\nr", None),
        ("string-indexing-negative", 'print "Forever"[-1]', "r", None),
        ("string-indexing-unicode", 'print "café"[3]\nprint "😀x"[0]', "é\n😀", None),
        ("string-indexing-out-of-range", 'print "abc"[3]', None, "Cannot access item"),
        ("string-indexing-fraction-rejected", 'print "abc"[1.5]', None, "string index must be an integer"),
        ("typed-dictionary-int", 'dict<string,int> scores = {"math": 90, "science": 95}\nprint scores["math"]\nprint scores["science"]', "90\n95", None),
        ("typed-dictionary-string", 'dict<string,string> labels = {"status": "ready"}\nprint labels["status"]', "ready", None),
        ("typed-dictionary-rejects-wrong-value", 'dict<string,int> scores = {"math": "high"}', None, "value does not match declared variable type"),
        ("typed-dictionary-rejects-wrong-reassignment", 'dict<string,int> scores = {"math": 90}\nscores = {"math": "high"}', None, "value does not match declared variable type"),
        ("typed-nested-list", 'list<list<int>> matrix = [[1, 2], [3, 4]]\nprint matrix[1][0]', "3", None),
        ("typed-dictionary-of-lists", 'dict<string,list<int>> groups = {"a": [4, 5], "b": [6]}\nprint groups["a"][1]', "5", None),
        ("typed-list-rejects-nested-wrong-value", 'list<list<int>> matrix = [[1], ["bad"]]', None, "value does not match declared variable type"),
        ("typed-dictionary-rejects-nested-wrong-value", 'dict<string,list<int>> groups = {"a": [1, "bad"]}', None, "value does not match declared variable type"),
        ("typed-nested-list-reassignment", 'list<list<int>> matrix = [[1]]\nmatrix = [[8, 9]]\nprint matrix[0][1]', "9", None),
        ("typed-nested-list-rejects-bad-reassignment", 'list<list<int>> matrix = [[1]]\nmatrix = [[8, "bad"]]', None, "value does not match declared variable type"),
        ("division-by-zero-reports-operator-line", 'let x = 7\nlet y = 0\nlet z = x / y', None, "line 3: division by zero"),
        ("remainder-by-zero-reports-operator-line", 'let x = 7\nlet y = 0\nlet z = x % y', None, "line 3: division by zero"),
    ]

    # The tracing heap collects only after complete outermost statements.
    # Reassigning this temporary repeatedly creates unreachable object graphs;
    # the retained nested graph must remain valid across every collection.
    gc_lines = ["let retained = [{\"status\": \"alive\"}, [7, 8, 9]]"]
    gc_lines.extend('let temporary = [{\"iteration\": ' + str(i) + '}, [1, 2, 3]]' for i in range(600))
    gc_lines.append('print retained[0]["status"]')
    gc_lines.append('print retained[1][2]')
    gc_source = "\n".join(gc_lines)
    native_cases.append(("tracing-heap-safe-points", gc_source, "alive\n9", None))
    native_cases.append(("managed-string-concatenation", 'let greeting = "Forever" + " Language"\nprint greeting', "Forever Language", None))
    loop_gc_lines = [
        'let retained = {"status": "alive"}',
        'let counter = 0',
        'let temporary = []',
        'let nested_temporary = []',
        'if [1] {',
        '    while counter < 600 {',
        '        temporary = [{"iteration": counter}, [1, 2, 3]]',
        '        if true { nested_temporary = ["nested", {"ok": true}] }',
        '        counter = counter + 1',
        '    }',
        '} else {',
        '    print "wrong branch"',
        '}',
        'print retained["status"]',
        'print counter',
    ]
    native_cases.append(("loop-safe-point-gc", "\n".join(loop_gc_lines), "alive\n600", None))

    native_cases.append((
        "heap-stats-report-object-kinds",
        'let retained = ["text", {"value": 7}]\n'
        'let stats = heap_stats()\n'
        'print stats["objects"]\n'
        'print stats["strings"]\n'
        'print stats["lists"]\n'
        'print stats["dictionaries"]\n'
        'print stats["collection_threshold"]',
        "3\n1\n1\n1\n128",
        None,
    ))
    native_cases.append((
        "heap-stats-rejects-arguments",
        "print heap_stats(1)",
        "",
        "heap_stats expects no arguments",
    ))

    # Exercise geometric buffer growth beyond the initial capacities.
    growth_values = list(range(160))
    growth_list_source = "let values = [" + ", ".join(map(str, growth_values)) + "]\nprint values"
    growth_list_expected = "[" + ", ".join(map(str, growth_values)) + "]"
    growth_dict_entries = [f'"key_{i}": {i}' for i in range(48)]
    growth_dict_source = "let values = {" + ", ".join(growth_dict_entries) + "}\nprint values"
    growth_dict_expected = "{" + ", ".join(f'"key_{i}": {i}' for i in range(48)) + "}"
    long_text = "F" * 4096
    native_cases.extend([
        ("list-buffer-growth", growth_list_source, growth_list_expected, None),
        ("dictionary-buffer-growth", growth_dict_source, growth_dict_expected, None),
        ("long-string-token-growth", 'print "' + long_text + '"', long_text, None),
    ])

    failures = []
    with tempfile.TemporaryDirectory(prefix="forever-native-conformance-") as temp:
        work = Path(temp)
        for name in sorted(SUPPORTED_CASES):
            case = cases[name]
            source = work / (name + ".fr")
            source.write_text(case["source"], encoding="utf-8")
            result = subprocess.run(
                [str(binary), str(source)], cwd=work, text=True,
                capture_output=True, check=False,
            )
            combined = result.stdout + result.stderr
            if "error_contains" in case:
                if result.returncode == 0 or case["error_contains"] not in combined:
                    failures.append(
                        f"{name}: expected error containing {case['error_contains']!r}; "
                        f"exit={result.returncode}, output={combined!r}"
                    )
                continue
            expected = "\n".join(render(item) for item in case["output"])
            actual = result.stdout.rstrip("\n")
            actual_lines = result.stdout.rstrip("\n").split("\n") if result.stdout else []
            if result.returncode != 0 or (actual != expected and not output_matches(case["output"], actual_lines)):
                failures.append(
                    f"{name}: expected {expected!r}; got {actual!r}; "
                    f"exit={result.returncode}; stderr={result.stderr!r}"
                )

        for name, program, expected, error_contains in native_cases:
            source = work / (name + ".fr")
            source.write_text(program, encoding="utf-8")
            result = subprocess.run(
                [str(binary), str(source)], cwd=work, text=True,
                capture_output=True, check=False,
            )
            combined = result.stdout + result.stderr
            if error_contains:
                if result.returncode == 0 or error_contains not in combined:
                    failures.append(
                        f"{name}: expected error containing {error_contains!r}; "
                        f"exit={result.returncode}, output={combined!r}"
                    )
            elif result.returncode != 0 or result.stdout.splitlines() != expected.splitlines():
                failures.append(
                    f"{name}: expected lines {expected.splitlines()!r}; "
                    f"got lines {result.stdout.splitlines()!r}; "
                    f"exit={result.returncode}; stderr={result.stderr!r}"
                )

        check_generated_typed_collection_properties(binary, work, failures)

        malformed_utf8_cases = [
            ("utf8-overlong-sequence", b'print "\xc0\xaf"[0]'),
            ("utf8-surrogate-codepoint", b'print "\xed\xa0\x80"[0]'),
            ("utf8-codepoint-above-unicode", b'print "\xf4\x90\x80\x80"[0]'),
            ("utf8-truncated-sequence", b'print "\xe2\x82"[0]'),
        ]
        for name, program in malformed_utf8_cases:
            source = work / (name + ".fr")
            source.write_bytes(program)
            result = subprocess.run(
                [str(binary), str(source)], cwd=work, capture_output=True, check=False,
            )
            combined = result.stdout + result.stderr
            if result.returncode == 0 or b"Cannot access item" not in combined:
                failures.append(
                    f"{name}: expected invalid UTF-8 indexing error; "
                    f"exit={result.returncode}, output={combined!r}"
                )
    
    if failures:
        print("Native conformance failures:", file=sys.stderr)
        for failure in failures:
            print(" - " + failure, file=sys.stderr)
        return 1
    print(f"Native conformance passed: {len(SUPPORTED_CASES)} shared core cases; {len(DEFERRED_CASES)} explicitly deferred shared cases; {len(native_cases)} native-specific cases; and {len(malformed_utf8_cases)} malformed UTF-8 cases.")
    print("Native shared-case burn-down remaining: " + ", ".join(sorted(DEFERRED_CASES)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
