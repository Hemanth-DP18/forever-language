# Native Forever runtime prototype

This directory contains the first standalone native runtime prototype, written in C11. It is intentionally a small, explicit subset of Forever 1.x and does not yet claim full language conformance.

Current supported subset:
- UTF-8 source files with comments, newlines and semicolon separators;
- numeric, string and Boolean literals;
- variables, declaration and reassignment;
- arithmetic and numeric comparisons;
- string concatenation and equality;
- `print`, `if/else`, and `while`;
- a native command-line executable that runs `.fr` files without Python.

Not yet supported by this prototype: functions, lists, dictionaries, imports, exceptions, model/ML APIs, agent APIs, and the host embedding API. Unsupported syntax returns an error instead of being silently ignored.

Build and run:

```sh
cc -std=c11 -Wall -Wextra -Werror -O2 native/forever.c -lm -o forever-native
./forever-native examples/native_smoke.fr
```

The Python interpreter remains the complete reference implementation for now. Native support will expand in small tested increments against the shared fixtures in `tests/conformance/core.json`. Do not use this prototype as a replacement for the full runtime yet.
