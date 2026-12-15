class CtxError(Exception):
    """An error for the user: `cli.main` prints it as `ctx: <message>` and exits 1."""


def describe(e: Exception) -> str:
    """What the user is told of `e`: a CtxError's own message; any other is an internal error."""
    return str(e) if isinstance(e, CtxError) else f"internal error: {type(e).__name__}: {e}"
