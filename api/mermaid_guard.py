import re

MERRAID_DIRECTIVE_RE = re.compile(r"(graph\s+\w+|flowchart\s+\w+)")

_BLOCK_KIND_RE = re.compile(
    r"^\s*(graph\s+\w+|flowchart\s+\w+|sequenceDiagram|classDiagram"
    r"|stateDiagram-v2|stateDiagram|erDiagram|mindmap|timeline"
    r"|gantt|pie|journey|gitGraph)\s*$", re.M
)

_BLOCK_RE = re.compile(r"```mermaid\n(.*?)\n?```", re.DOTALL)

_FATAL_CHARS_RE = re.compile(r'[():,"]')

_LABEL_RE = re.compile(r"\[(.*?)\]")
_SHAPE_NESTED_RE = re.compile(r"^([([])(.+)([)\]])$")
_DIAMOND_RE = re.compile(r"\{([^{}\n]*)\}")

_CLAUSE_QUOTE_RE = re.compile(r"^(graph|flowchart)\s")


def _needs_quote(text: str) -> bool:
    return bool(_FATAL_CHARS_RE.search(text))


def _escape(text: str) -> str:
    return text.replace('"', "&quot;")


def _quote_label(label: str) -> str | None:
    if label.startswith('"'):
        return None
    if not _needs_quote(label):
        return None
    return '"' + _escape(label.strip()) + '"'


def _rewrite_labels(line: str) -> str:
    def _repl(m: re.Match) -> str:
        content = m.group(1)
        nested = _SHAPE_NESTED_RE.match(content)
        target = nested.group(2) if nested else content
        quoted = _quote_label(target)
        if quoted is None:
            return m.group(0)
        if nested:
            return f'[{nested.group(1)}{quoted}{nested.group(3)}]'
        return f"[{quoted}]"

    return _LABEL_RE.sub(_repl, line)


def _rewrite_diamond(line: str) -> str:
    def _repl(m: re.Match) -> str:
        quoted = _quote_label(m.group(1))
        return "{" + quoted + "}" if quoted else m.group(0)

    return _DIAMOND_RE.sub(_repl, line)


def sanitize_block(block: str) -> str:
    header_match = _BLOCK_KIND_RE.search(block)
    if header_match and not header_match.group(1).startswith(("graph", "flowchart")):
        return block
    out_lines = []
    for line in block.splitlines():
        if _BLOCK_KIND_RE.match(line):
            out_lines.append(line)
            continue
        rewritten = _rewrite_labels(line)
        rewritten = _rewrite_diamond(rewritten)
        out_lines.append(rewritten)
    return "\n".join(out_lines)


def sanitize_content(content: str) -> str:
    def _repl(m: re.Match) -> str:
        return "```mermaid\n" + sanitize_block(m.group(1)) + "\n```"

    return _BLOCK_RE.sub(_repl, content)


def diagram_errors(block: str) -> list[str]:
    stripped = block.strip()
    if not stripped:
        return ["empty diagram"]
    head_match = _BLOCK_KIND_RE.match(stripped.splitlines()[0])
    if head_match is None:
        return ["missing diagram directive"]
    if head_match.group(1).startswith(("graph", "flowchart")):
        bad_labels = []
        for line in stripped.splitlines()[1:]:
            for m in _LABEL_RE.finditer(line):
                nested = _SHAPE_NESTED_RE.match(m.group(1))
                target = nested.group(2) if nested else m.group(1)
                if not target.startswith('"') and _needs_quote(target):
                    bad_labels.append(target)
            for m in _DIAMOND_RE.finditer(line):
                if not m.group(1).startswith('"') and _needs_quote(m.group(1)):
                    bad_labels.append(m.group(1))
        if bad_labels:
            return [
                f"unquoted special characters in label: {b}" for b in bad_labels[:5]
            ]
    bracket_balance = stripped.count("[") - stripped.count("]")
    if bracket_balance != 0:
        return ["unbalanced square brackets"]
    return []


MERMAID_REPAIR_INSTRUCTION = (
    "The following Mermaid diagram failed validation because node labels "
    'contain unquoted special characters such as (), :, ", , or ,. Rewrite '
    'the SAME diagram so EVERY node, shape and decision label text is placed '
    'in double quotes, e.g. A["CLI Layer: main()"] or A{"filename exists?"}. '
    'Escape embedded double quotes as &quot;. Do not add or remove nodes, '
    "arrows or explanations — reply with ONLY the fixed diagram source "
    "(no markdown fences, no commentary)."
)


def blocks_needing_repair(content: str) -> list[tuple[str, list[str]]]:
    needs = []
    for m in _BLOCK_RE.finditer(content):
        block = m.group(1)
        errs = diagram_errors(sanitize_block(block))
        if errs:
            needs.append((block, errs))
    return needs


def merge_repaired_content(content: str, old_block: str, repaired: str) -> str:
    stripped = re.sub(r"^```[a-zA-Z]*\n|\n?```$", "", repaired.strip())
    sanitized = sanitize_block(stripped)
    return content.replace(old_block, sanitized, 1)

