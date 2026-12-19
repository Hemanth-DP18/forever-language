#!/bin/sh
set -eu
binary="${1:-./build/forever-native}"
actual="$("$binary" examples/native_smoke.fr)"
expected='0
1
2
native runtime works'
if [ "$actual" != "$expected" ]; then
  printf 'native smoke output mismatch\nExpected:\n%s\nActual:\n%s\n' "$expected" "$actual" >&2
  exit 1
fi
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
printf 'print missing_name\n' > "$tmp"
if "$binary" "$tmp" >/dev/null 2>&1; then
  echo "native runtime accepted an undefined variable" >&2
  exit 1
fi
echo "native runtime smoke tests passed"
