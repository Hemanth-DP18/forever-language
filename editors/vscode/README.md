# Forever Language for Visual Studio Code

This extension provides:

- .fr language registration;
- TextMate syntax highlighting;
- bracket and indentation configuration;
- starter snippets;
- LSP diagnostics, completion and hover through the Forever language server.

## Requirements

1. Install the Forever Python package or make the Forever CLI available on PATH.
2. Confirm that `forever lsp` starts successfully in a terminal.
3. Install the extension dependencies with `npm install` in this directory.
4. Open a .fr file in VS Code.

## Configure the server

The default executable is `forever` with argument `lsp`. If the command is installed elsewhere, set:

- `forever.languageServer.command` to the executable path;
- `forever.languageServer.args` to the argument array, normally `["lsp"]`.

The extension launches the server as a child process using argument arrays; it does not run a shell command assembled from workspace text.

## Package locally

~~~bash
cd editors/vscode
npm install
npm run check
npx @vscode/vsce package
~~~

This milestone provides a local extension package, not a Marketplace-published release.