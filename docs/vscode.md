# Visual Studio Code extension (v1.49)

The extension source is in editors/vscode. It registers the .fr file extension, adds syntax highlighting and snippets, and launches the existing Forever LSP server.

## Requirements

- VS Code 1.85 or newer;
- the Forever CLI available on PATH, or a configured executable path;
- the Python package/runtime installed so that the CLI can run the language server.

## Setup

~~~bash
cd editors/vscode
npm install
npm run check
npx @vscode/vsce package
~~~

By default the extension launches the executable named forever with the lsp argument. Configure forever.languageServer.command and forever.languageServer.args when using a custom installation.

The extension launches a child process with a command and argument array, not a shell string built from source files.

## Current scope

Syntax highlighting, language registration, snippets and the existing LSP diagnostics/completion/hover are included. The extension is locally packageable; it has not been published to the VS Code Marketplace. Debug adapter support, semantic tokens, formatting, code actions and Marketplace release automation remain future work.