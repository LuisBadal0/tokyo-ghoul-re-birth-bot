"""What's new: this version's CHANGELOG.md section, shown once after an update.

CHANGELOG.md is packed into the exe (build.bat), so the notes always match the
version that is running. The section uses a small part of Markdown: "### "
headings, "- " bullets (wrapped bullets continue on indented lines),
paragraphs, **bold**, `code` and [links](url), which show as their text.
"""
import re

from . import paths
from .updater import RELEASES_PAGE

INLINE = re.compile(r"\*\*(.+?)\*\*|`([^`]+)`|\[([^\]]+)\]\([^)]*\)")


def section(changelog, version):
    """The text under "## [version] ..." in CHANGELOG.md, without its heading,
    or None when there is no such section or it is empty."""
    lines = changelog.replace("\r", "").split("\n")
    start = next((i for i, line in enumerate(lines) if line.startswith(f"## [{version}]")), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    body = "\n".join(lines[start + 1:end]).strip()
    return body or None


def inline(text):
    """[(text, style)] where style is "", "bold" or "code"."""
    parts, last = [], 0
    for m in INLINE.finditer(text):
        if m.start() > last:
            parts.append((text[last:m.start()], ""))
        if m.group(1) is not None:
            parts.append((m.group(1), "bold"))
        elif m.group(2) is not None:
            parts.append((m.group(2), "code"))
        else:
            parts.append((m.group(3), ""))
        last = m.end()
    if last < len(text):
        parts.append((text[last:], ""))
    return parts


def parse(markdown):
    """[(kind, parts)] with kind "heading", "bullet" or "paragraph"."""
    blocks, paragraph, bullet = [], [], None

    def flush():
        nonlocal paragraph, bullet
        if paragraph:
            blocks.append(("paragraph", inline(" ".join(paragraph))))
        if bullet is not None:
            blocks.append(("bullet", inline(bullet)))
        paragraph, bullet = [], None

    for raw in markdown.replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith(("- ", "* ")):
            flush()
            bullet = line[2:]
        elif bullet is not None and raw[:1].isspace():
            bullet += " " + line  # a wrapped bullet continues on an indented line
        elif re.match(r"#{1,6} ", line):
            flush()
            blocks.append(("heading", inline(re.sub(r"^#+ ", "", line))))
        elif bullet is not None:
            bullet += " " + line  # or on an unindented one
        else:
            paragraph.append(line)
    flush()
    return blocks


def for_version(version, path=None):
    """This version's notes from the CHANGELOG.md the app carries, or None."""
    try:
        with open(path or paths.CHANGELOG, encoding="utf-8") as f:
            return section(f.read(), version)
    except OSError:
        return None


def release_url(version):
    return f"{RELEASES_PAGE}/tag/v{version}"
