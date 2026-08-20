"""Shared helper: escape a JS body into a single-quoted TypeScript string literal.

The n8n Workflow SDK rejects native array/string methods, so Code-node bodies
cannot be assembled with join(). They have to be one literal, and hand-escaping
them is where the bugs live.
"""


def ts_literal(js: str) -> str:
    escaped = (
        js.strip()
        .replace('\\', '\\\\')
        .replace("'", "\\'")
        .replace('\n', '\\n')
    )
    return "'" + escaped + "'"
