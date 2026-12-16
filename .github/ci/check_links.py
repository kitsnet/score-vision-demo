# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Check repository-local Markdown links without fetching remote content."""

import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote


def parse_page(page):
    anchors = set()
    suffixes = {}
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
            title = re.sub(r"\[([^\[\]]+)\]\([^()]+\)", r"\1", heading[1])
            slug = re.sub(r"[^\w -]", "", title.strip().lower()).replace(" ", "-")
            anchor = slug
            suffix = suffixes.get(slug, 0)
            while anchor in anchors:
                suffix += 1
                anchor = f"{slug}-{suffix}"
            suffixes[slug] = suffix
            anchors.add(anchor)
        line = re.sub(r"`[^`]*`", "", line)
        anchors.update(re.findall(r"""<a\s+[^<>]*?\b(?:id|name)=["']([^"']+)["']""", line, re.I))
        for match in re.finditer(r"(?:\]\(\s*|^ {0,3}\[[^]]+\]:\s+)(<[^<>]+>|(?:[^\s()]|\([^()\s]*\))+)", line):
            url = match[1].strip("<>")
            if not re.match(r"^(?:[a-zA-Z][\w+.-]*:|//)", url):
                links.append((number, url))
    return anchors, links


def local_path(root, directory, path):
    # Check each component before descending. Even a tracked page can have a
    # parent replaced by a symlink in the working tree.
    if path.startswith("/") or "\\" in path or not path.isprintable():
        raise ValueError("invalid local path")
    target = directory
    for part in Path(path).parts:
        if not target.is_dir():
            raise ValueError("missing directory")
        if part == "..":
            if target == root:
                raise ValueError("outside the repository")
            target = target.parent
        else:
            target /= part
            if target.is_symlink():
                raise ValueError("symlink in path")
    if path.endswith("/") and not target.is_dir():
        raise ValueError("expected a directory")
    return target


def check(root, pages):
    parsed = {}
    for page in pages:
        name = page.relative_to(root)
        try:
            local_path(root, root, str(name))
            if page.is_file():
                parsed[page] = parse_page(page)
        except (ValueError, OSError):
            yield f"Cannot safely read Markdown page {str(name)!a}"

    for page, (_, links) in parsed.items():
        for number, url in links:
            location = f"{page.relative_to(root)}:{number}"
            try:
                raw, _, fragment = url.partition("#")
                if not url.isprintable() or re.search(r"%(?![0-9a-fA-F]{2})", url):
                    raise ValueError("invalid URL")
                path = unquote(raw.partition("?")[0], errors="strict")
                anchor = unquote(fragment, errors="strict")
                target = local_path(root, page.parent, path) if path else page
                if not anchor.isprintable() or not target.exists():
                    raise ValueError("invalid target")
            except (ValueError, OSError):
                yield f"{location}: invalid or missing local target {url!a}"
                continue
            if anchor and target.suffix == ".md" and (target not in parsed or anchor not in parsed[target][0]):
                yield f"{location}: missing anchor {url!a}"


def main():
    root = Path(__file__).resolve().parents[2]
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "*.md"], cwd=root
    )
    pages = [root / os.fsdecode(name) for name in files.split(b"\0") if name]
    errors = list(check(root, pages))
    for error in errors:
        print(error, file=sys.stderr)
    print(f"Checked {len(pages)} Markdown files, found {len(errors)} broken local links.")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
