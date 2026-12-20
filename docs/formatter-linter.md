# Formatter and linter (v1.46)

## Formatter

```bash
forever fmt program.fr
forever fmt --check program.fr
forever fmt --write program.fr
```

The formatter validates source with the parser, normalizes indentation to four spaces, operator/separator spacing and block layout, and preserves line comments and string values. It is deterministic and idempotent. Blank-line layout may be compacted.

## Linter

```bash
forever lint program.fr
forever lint --strict program.fr
```

The linter combines optional gradual type-checker warnings with conservative diagnostics for empty blocks, literal/variable expression statements with no observable effect, unreachable statements after return/break/continue, and loop-control statements outside loops. Warnings do not change program execution. Strict mode returns a non-zero status when any warning is present.

## Limitations

Nested diagnostics currently point to their containing top-level statement because AST nodes do not yet carry source spans. Unused-variable analysis, autofixes, configurable rules, semantic refactoring and a formatter configuration file are not implemented.