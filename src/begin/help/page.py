"""A help page's text as a screen shows it [E]: live blocks filled in from the battle, bare [[id]] links given
their page's title, and the page's See also line. Shared by the Pygame manual and the game server (`help.page`)."""

from __future__ import annotations

import re

from .coach import HelpContext, expand
from .docs import HelpLibrary, Topic


def page_text(lib: HelpLibrary, t: Topic, ctx: HelpContext) -> str:
    body = expand(t.body, ctx)

    def titled(m: re.Match[str]) -> str:  # a bare [[id]] link shows the page's title
        other = lib.topics.get(m.group(1))
        return f"[[{m.group(1)}|{other.title}]]" if other is not None else m.group(0)

    body = re.sub(r"\[\[([^\]|]+)\]\]", titled, body)
    if t.see:
        links = []
        for s in t.see:
            other = lib.topics.get(s) or lib.resolve(s)
            if other is not None:
                links.append(f"[[{other.id}|{other.title}]]")
        if links:
            body += "\n\n---\n**See also:** " + " · ".join(links)
    return body


__all__ = ["page_text"]
