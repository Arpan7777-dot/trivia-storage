#!/usr/bin/env python3
"""Convert HTML note bodies to nested JSON while preserving other fields."""

import json
import os
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path


VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}


class Element:
    def __init__(self, tag, attrs):
        self.tag = tag
        self.attrs = dict(attrs)
        self.children = []
        self.text = []


class BodyParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.roots = []
        self.stack = []
        self.ignored_nodes = 0

    def handle_starttag(self, tag, attrs):
        self._add_element(tag, attrs, self_closing=tag.lower() in VOID_TAGS)

    def handle_startendtag(self, tag, attrs):
        self._add_element(tag, attrs, self_closing=True)

    def _add_element(self, tag, attrs, self_closing):
        element = Element(tag, attrs)
        (self.stack[-1].children if self.stack else self.roots).append(element)
        if not self_closing:
            self.stack.append(element)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index].tag.lower() == tag.lower():
                del self.stack[index:]
                return

    def handle_data(self, data):
        if self.stack:
            self.stack[-1].text.append(data)
        elif data.strip():
            raise ValueError("non-whitespace text outside the root element")

    def handle_comment(self, data):
        self.ignored_nodes += 1


def convert_element(element, parser):
    key = element.attrs["class"] if "class" in element.attrs else element.tag
    if element.children:
        parser.ignored_nodes += sum(bool(text.strip()) for text in element.text)
        return {
            key: [convert_element(child, parser) for child in element.children]
        }
    return {key: " ".join("".join(element.text).split())}


def convert_body(body):
    parser = BodyParser()
    parser.feed(body)
    parser.close()
    if len(parser.roots) != 1:
        raise ValueError(
            f"expected exactly one root element, found {len(parser.roots)}"
        )
    return convert_element(parser.roots[0], parser), parser.ignored_nodes


def main():
    notes_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "Notes")
    updated = 0
    skipped = 0
    errors = []
    skipped_nodes = 0

    for path in sorted(notes_dir.glob("*.json")):
        if path.name in {"index.json", "flashcards.json"}:
            continue
        try:
            with path.open(encoding="utf-8") as file:
                document = json.load(file)
            if not isinstance(document, dict) or not isinstance(
                document.get("body"), str
            ):
                skipped += 1
                continue

            converted, ignored = convert_body(document["body"])
            document["body"] = converted
            serialized = json.dumps(document, ensure_ascii=False, indent=2) + "\n"

            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=path.parent, delete=False
            ) as file:
                file.write(serialized)
                temporary_path = file.name
            os.replace(temporary_path, path)
            updated += 1
            skipped_nodes += ignored
        except Exception as error:
            errors.append((path.name, str(error)))

    print(f"Updated files: {updated}")
    print(f"Skipped files (body already converted or missing): {skipped}")
    print(f"Skipped non-element nodes: {skipped_nodes}")
    print(f"Files with errors: {len(errors)}")
    for filename, message in errors:
        print(f"  {filename}: {message}")


if __name__ == "__main__":
    main()
