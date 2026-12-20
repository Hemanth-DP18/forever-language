const vscode = require("vscode");
const { LanguageClient } = require("vscode-languageclient/node");

let client;

function activate(context) {
    const config = vscode.workspace.getConfiguration("forever.languageServer");
    const command = config.get("command", "forever");
    const args = config.get("args", ["lsp"]);

    const serverOptions = {
        command,
        args,
        options: { env: process.env }
    };

    const clientOptions = {
        documentSelector: [{ scheme: "file", language: "forever" }]
    };

    client = new LanguageClient(
        "foreverLanguageServer",
        "Forever Language Server",
        serverOptions,
        clientOptions
    );

    context.subscriptions.push(client);
    client.start().catch(error => {
        vscode.window.showErrorMessage(
            "Could not start the Forever language server: " + String(error)
        );
    });
}

async function deactivate() {
    if (client) {
        await client.stop();
        client = undefined;
    }
}

module.exports = { activate, deactivate };
