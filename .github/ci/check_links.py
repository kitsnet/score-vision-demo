# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Check repository-local Markdown links without fetching remote content."""

from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


def parse_page(page):
    anchors = set()
    links = []
    fence = None
    for number, line in enumerate(page.read_text(encoding="utf-8").splitlines(), 1):
        if fence:
            if re.fullmatch(r" {0,3}" + fence + r"+\s*", line):
                fence = None
            continue
        if start := re.match(r" {0,3}(`{3,}|~{3,})", line):
            fence = start[1]
            continue
        if heading := re.match(r"^ {0,3}#{1,6}\s+(.+)", line):
            title = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", heading[1])
            slug = re.sub(r"[^\w -]", "", title.strip().lower()).replace(" ", "-")
            anchor = slug
            suffix = 0
            while anchor in anchors:
                suffix += 1
                anchor = f"{slug}-{suffix}"
            anchors.add(anchor)
        line = re.sub(r"`[^`]*`", "", line)
        anchors.update(re.findall(r"""<a\s+[^>]*?\b(?:id|name)=["']([^"']+)["']""", line, re.I))
        for match in re.finditer(r"(?:\]\(\s*|^ {0,3}\[[^]]+\]:\s+)(<[^>]+>|[^\s)]+)", line):
            url = match[1].strip("<>")
            if not re.match(r"^(?:[a-zA-Z][\w+.-]*:|//)", url):
                links.append((number, url))
    return anchors, links


def check(root, pages):
    parsed = {page: parse_page(page) for page in pages}
    for page, (_, links) in parsed.items():
        for number, url in links:
            parts = urlsplit(url)
            path = unquote(parts.path)
            target = (page.parent / path).resolve() if path else page
            location = f"{page.relative_to(root)}:{number}"
            if not target.is_relative_to(root) or not target.exists():
                yield f"{location}: missing or out-of-repository target {url}"
            elif parts.fragment and target.suffix == ".md":
                if target not in parsed or unquote(parts.fragment) not in parsed[target][0]:
                    yield f"{location}: missing anchor {url}"


def main():
    root = Path(__file__).resolve().parents[2]
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md"], cwd=root
    )
    pages = [root / name for name in files.decode().split("\0") if name]
    pages = [page for page in pages if page.is_file() and not page.is_symlink()]
    errors = list(check(root, pages))
    for error in errors:
        print(error, file=sys.stderr)
    print(f"Checked {len(pages)} Markdown files, found {len(errors)} broken local links.")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
