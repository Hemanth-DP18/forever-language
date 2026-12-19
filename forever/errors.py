"""Error types used by the Forever interpreter."""

class ForeverError(Exception):
    """Base class for Forever language errors."""

class LexerError(ForeverError):
    """Raised when source text contains an invalid character."""

class ParseError(ForeverError):
    """Raised when source text does not follow the language grammar."""

class RuntimeError(ForeverError):
    """Raised when a program cannot be evaluated."""
