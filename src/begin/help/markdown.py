"""The help pages' Markdown, parsed into blocks of styled spans [E].

Shared by every screen: the Pygame manual lays the blocks out itself (ui/markdown.py), and the game server sends
them as plain data (`help.page`) for the Godot screen to lay out. Supports what the help pages use: headings,
paragraphs, bullet and numbered lists, tables, fenced code (```console blocks become clickable examples), `---`
rules, `> **Tip**` style callouts, and inline `code`, **bold**, *italic*, [[topic]] / [[topic|label]] links, and
{#RRGGBB coloured text} (for colour legends).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Span:
    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    link: str | None = None
    color: tuple[int, int, int] | None = None


@dataclass
class Block:
    kind: str                    # h1 h2 h3 p li ol code table quote rule
    spans: list[Span] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)       # code
    rows: list[list[list[Span]]] = field(default_factory=list)  # table cells
    lang: str = ""
    level: int = 0
    number: int = 0
    tone: str = ""


_INLINE = re.compile(r"(\{#[0-9A-Fa-f]{6} [^}]+\}|`[^`]+`|\*\*[^*]+\*\*|\[\[[^\]]+\]\]|(?<![*\w])\*[^*\s][^*]*\*(?!\*))")


def inline(text: str) -> list[Span]:
    out: list[Span] = []
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            out.append(Span(text[pos:m.start()]))
        tok = m.group(0)
        if tok.startswith("{#"):
            hexa = tok[2:8]
            out.append(Span(tok[9:-1], bold=True,
                            color=(int(hexa[0:2], 16), int(hexa[2:4], 16), int(hexa[4:6], 16))))
        elif tok.startswith("`"):
            out.append(Span(tok[1:-1], code=True))
        elif tok.startswith("**"):
            out.extend(Span(s.text, bold=True, code=s.code, link=s.link) for s in inline(tok[2:-2]))
        elif tok.startswith("[["):
            inner = tok[2:-2]
            target, _, label = inner.partition("|")
            out.append(Span(label or target, link=target.strip().lower()))
        else:
            out.append(Span(tok[1:-1], italic=True))
        pos = m.end()
    if pos < len(text):
        out.append(Span(text[pos:]))
    return out


def _cells(row: str) -> list[str]:
    """Split a table row on '|', except inside [[link|label]] and `code`."""
    out, cur, depth, code = [], "", 0, False
    i = 0
    while i < len(row):
        ch = row[i]
        if row.startswith("[[", i) and not code:
            depth += 1
            cur += "[["
            i += 2
            continue
        if row.startswith("]]", i) and depth and not code:
            depth -= 1
            cur += "]]"
            i += 2
            continue
        if ch == "`":
            code = not code
        if ch == "|" and not depth and not code:
            out.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    out.append(cur)
    return out


def parse(text: str) -> list[Block]:
    blocks: list[Block] = []
    lines = text.splitlines()
    i = 0
    para: list[str] = []

    def flush() -> None:
        if para:
            blocks.append(Block("p", inline(" ".join(s.strip() for s in para))))
            para.clear()

    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()
        s = line.strip()
        if s.startswith("```"):
            flush()
            lang = s[3:].strip().lower()
            code: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i].rstrip())
                i += 1
            blocks.append(Block("code", lines=code, lang=lang))
            i += 1
            continue
        if not s:
            flush()
        elif s.startswith("#"):
            flush()
            level = min(3, len(s) - len(s.lstrip("#")))
            blocks.append(Block(f"h{level}", inline(s[level:].strip())))
        elif s in ("---", "***"):
            flush()
            blocks.append(Block("rule"))
        elif s.startswith("|"):
            flush()
            rows: list[list[list[Span]]] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in _cells(lines[i].strip().strip("|"))]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    rows.append([inline(c) for c in cells])
                i += 1
            blocks.append(Block("table", rows=rows))
            continue
        elif s.startswith(">"):
            flush()
            q: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip()[1:].strip())
                i += 1
            text_q = " ".join(q)
            m = re.match(r"\*\*(\w+)\*\*", text_q)
            tone = m.group(1).lower() if m else "note"
            blocks.append(Block("quote", inline(text_q), tone=tone))
            continue
        elif re.match(r"^\s*[-*] ", line):
            flush()
            indent = (len(line) - len(line.lstrip())) // 2
            item = [line.lstrip()[2:]]
            while i + 1 < len(lines) and lines[i + 1].startswith("  " * (indent + 1)) and lines[i + 1].strip() \
                    and not re.match(r"^\s*([-*]|\d+\.) ", lines[i + 1]):
                i += 1
                item.append(lines[i].strip())
            blocks.append(Block("li", inline(" ".join(item)), level=indent))
        elif re.match(r"^\s*\d+\. ", line):
            flush()
            n, _, rest = line.strip().partition(". ")
            blocks.append(Block("ol", inline(rest), number=int(n)))
        else:
            para.append(s)
        i += 1
    flush()
    return blocks


__all__ = ["Block", "Span", "inline", "parse"]
