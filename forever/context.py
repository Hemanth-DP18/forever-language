"""Context inspection and name suggestions for a live Forever session."""


class ContextEngine:
    """Expose declared program symbols without executing user code."""

    KEYWORDS = (
        "let", "var", "print", "if", "else", "elif", "while", "for", "in",
        "fn", "function", "return", "class", "new", "extends", "implements",
        "interface", "import", "try", "catch", "break", "continue", "true",
        "false", "null", "and", "or", "not", "match", "case", "default", "int", "float", "string",
        "bool", "list", "dict",
    )

    def __init__(self, interpreter):
        self.interpreter = interpreter

    def inspect(self):
        """Return a stable snapshot of names currently known to the interpreter."""
        runtime = self.interpreter
        variables = set(runtime.variables)
        for scope in runtime.scopes:
            variables.update(scope)
        return {
            "variables": sorted(variables),
            "functions": sorted(runtime.functions),
            "classes": sorted(runtime.classes),
            "interfaces": sorted(runtime.interfaces),
            "keywords": list(self.KEYWORDS),
        }

    def complete(self, prefix="", limit=20):
        """Suggest declared names and language keywords matching prefix."""
        if not isinstance(prefix, str):
            raise TypeError("completion prefix must be a string")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("completion limit must be a positive integer")
        context = self.inspect()
        names = set(context["keywords"])
        for category in ("variables", "functions", "classes", "interfaces"):
            names.update(context[category])
        return sorted(name for name in names if name.startswith(prefix))[:limit]
