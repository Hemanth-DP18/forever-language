# Module system v2 and local packages (v1.42)

This specification describes the v1.42 implementation. The offline package manager, deterministic lockfile, local registry verification, explicit function/variable exports and namespace imports are implemented in the Python reference runtime. It does not download or execute arbitrary third-party install scripts.

## Project manifest: `forever.json`

```json
{
  "format": 1,
  "name": "study_app",
  "version": "1.0.0",
  "entry": "src/main.fr",
  "dependencies": {
    "math_tools": "^1.2.0"
  }
}
```

- Project and package versions use three-part SemVer: `MAJOR.MINOR.PATCH`.
- Initial dependency constraints support exact versions, `^`, `~`, and `*`.
- Package names are lowercase ASCII letters, digits, hyphens and underscores.
- The manifest is declarative data. It cannot run scripts.

## Local registry

The host/project may provide `.forever/registry.json`:

```json
{
  "format": 1,
  "packages": {
    "math_tools": {
      "1.2.0": {
        "source": "registry/math_tools/1.2.0",
        "entry": "src/main.fr",
        "sha256": "..."
      }
    }
  }
}
```

The registry source must remain inside the project root. The digest covers the sorted relative file paths and file contents. Symlinks and non-regular files are rejected. The first release resolves only this local index; remote registry access is a future host-authorized feature.

## Lockfile and commands

`forever.lock.json` records the manifest digest and exact package versions, entries and tree digests.

```bash
forever package lock
forever package install
forever package verify
```

- `lock` resolves the manifest constraints against the local registry and writes deterministic lock data.
- `install` verifies each registry tree and copies it into `vendor/<name>/<version>/`.
- `verify` checks that the lockfile matches the manifest and installed package contents.
- No network access, shell hooks, build hooks or package scripts are run.

## Package imports and exports

Legacy path imports remain valid:

```fr
import "helpers/math.fr"
```

The package form is namespaced and export-only:

```fr
import "package:math_tools" as math
print math.add(2, 3)
```

Package modules must explicitly export public declarations. Private variables/functions remain private. Namespace aliases avoid collisions in the importing program. Repeated imports reuse the same module namespace; circular dependencies produce a readable error chain.

## Security and compatibility gates

1. Keep existing relative imports unchanged.
2. Reject absolute paths, traversal, symlink escapes and untrusted registry source paths.
3. Verify SHA-256 digests before installing and when verifying.
4. Produce byte-for-byte deterministic lockfiles for identical inputs.
5. Never execute package scripts or access a remote registry implicitly.
6. Add shared fixtures only when Python and native implementations both support the semantics; until then, clearly mark the feature as Python-only.

The initial implementation does not include transitive dependency solving, optional features, platform-specific packages, remote registry clients, signatures, package publishing or native build plugins.

## Implemented v1.42 subset and limitations

- `forever package lock`, `install` and `verify` are implemented.
- `forever.json`, `.forever/registry.json` and `forever.lock.json` use JSON and Python standard-library APIs only.
- Direct dependencies resolve from the local registry using exact, caret, tilde or wildcard constraints. Highest matching stable SemVer wins.
- Package source trees are hashed with SHA-256; symlinks, traversal and digest mismatches are rejected.
- `import "relative.fr" as alias` and `import "package:name" as alias` are implemented. Only explicitly exported functions and variables are visible in the namespace.
- Legacy unaliased relative imports keep their original global behavior.
- Namespace imports are cached and circular alias imports are diagnosed. Tool-call limits are shared across isolated module interpreters.

Not implemented: transitive dependency solving, class/interface exports, package publishing, remote registry clients, signatures, optional/platform dependencies, build hooks, native C11 package imports, or bytecode compiler namespace imports. Package installation is offline and does not execute source files.
