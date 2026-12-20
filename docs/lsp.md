# Forever Language Server (v1.45)

## Start

```bash
forever lsp
```

The server uses JSON-RPC 2.0 over stdio with standard `Content-Length` framing. It does not print logs to stdout.

## Initial capabilities

- `initialize`, `initialized`, `shutdown`, `exit`;
- full-document `didOpen`, `didChange` and `didClose`;
- syntax diagnostics from the lexer/parser;
- optional static checker diagnostics as warnings;
- keyword/builtin/type completion;
- keyword/builtin/type hover documentation.

Document changes use full synchronization. A change with a version older than the stored document version is ignored.

## Security and scope

The LSP analyzes text supplied by the editor. It does not execute programs, import project modules, install packages, access the network, call host tools, invoke FFI or read arbitrary workspace files.

Not included yet: incremental text edits, semantic tokens, go-to-definition, references, rename, formatting, code actions, workspace indexing, project package resolution and debugger integration.