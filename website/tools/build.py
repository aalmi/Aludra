#!/usr/bin/env -S python3 -B
"""Builds the pages of the website from the templates and one text file per language.

Usage: python3 website/tools/build.py [--check]
  --check  write nothing. Fail if a generated page differs from what the sources give
           (service/tests/test_website.py runs this in ./check)

Reads   website/src/site.json        constants for every language
        service/frame_service/kit/frame_kit/identity.py  the address of the project (PROJECT_URL)
        website/src/text/<lang>.json all visible texts of one language
        website/src/*.html           page templates, website/src/parts/*.html their parts
Writes  website/<lang>/index.html    one page per language
        website/<lang>/imprint.html  legal notice and privacy notice of the site, per language
        website/<lang>/privacy.html  (name, address and e-mail from site.json, `imprint`)
        website/index.html           the choice of language at the root
        website/404.html             the page GitHub Pages shows for an unknown address

Template syntax (small on purpose):
  {{ a.b }}            the text at that key, HTML-escaped
  {{# list }}…{{/ list }}  the block once per item. Inside, keys are looked up in the item first
  {{> name }}          the part website/src/parts/name.html
"""

from __future__ import annotations

import html
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any

WEBSITE = Path(__file__).resolve().parents[1]
SOURCE = WEBSITE / "src"
# The one place of the address of the project. The pages link to it.
IDENTITY = WEBSITE.parent / "service/frame_service/kit/frame_kit/identity.py"
# The pages of the legal notice and the privacy notice, in the folder of each language.
LEGAL_PAGES = ("imprint", "privacy")
PART = re.compile(r"\{\{>\s*([\w-]+)\s*\}\}")
LOOP = re.compile(r"\{\{#\s*([\w.]+)\s*\}\}(.*?)\{\{/\s*\1\s*\}\}", re.DOTALL)
VALUE = re.compile(r"\{\{\s*([\w.@]+)\s*\}\}")
BLOCK_START = re.compile(
    r"<(!doctype|html|head|/head|body|/body|meta|link|title|script|style|header|/header|main|/main"
    r"|footer|/footer|section|/section|nav|h[1-3]|p[ >]|ol|/ol|ul|/ul|li|details|figure|/figure"
    r"|video|div|/div|fieldset|a class=\"skip\")",
    re.IGNORECASE,
)


class TemplateError(Exception):
    """A template names a key that the texts do not have."""


def lookup(scopes: list[Any], path: str) -> Any:
    """Return the value at a dotted path, searching the innermost scope first."""
    for scope in reversed(scopes):
        value = scope
        for key in path.split("."):
            if not isinstance(value, dict) or key not in value:
                break
            value = value[key]
        else:
            return value
    raise TemplateError(f"unknown key: {path}")


def expand_parts(template: str) -> str:
    """Replace every part reference by the part, also inside parts."""
    while PART.search(template):
        template = PART.sub(
            lambda match: (SOURCE / "parts" / f"{match.group(1)}.html").read_text(encoding="utf-8"),
            template,
        )
    return template


def render(template: str, scopes: list[Any]) -> str:
    """Fill loops and values of a template from the given scopes."""

    def loop(match: re.Match[str]) -> str:
        items = lookup(scopes, match.group(1))
        if not isinstance(items, list):
            raise TemplateError(f"not a list: {match.group(1)}")
        return "".join(render(match.group(2), [*scopes, item]) for item in items)

    def value(match: re.Match[str]) -> str:
        found = lookup(scopes, match.group(1))
        if isinstance(found, (dict, list)):
            raise TemplateError(f"not a text: {match.group(1)}")
        return html.escape(str(found))

    return VALUE.sub(value, LOOP.sub(loop, template))


def project_url() -> str:
    """Return the address of the project, as the frame names it in its requests."""
    spec = importlib.util.spec_from_file_location("identity", IDENTITY)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {IDENTITY}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return str(module.PROJECT_URL)


def read_json(path: Path) -> dict[str, Any]:
    """Return the object in a JSON file."""
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def languages(
    texts: dict[str, dict[str, Any]], current: str, base: str, page: str = ""
) -> list[dict[str, str]]:
    """Return the entries of the language switch, with links relative to the page.

    `page` is the file the link leads to in the folder of each language (default: its index).
    """
    return [
        {
            "code": code,
            "label": text["meta"]["language_name"],
            "dir": text["meta"]["dir"],
            "href": f"{base}{code}/{page}",
            "current": "page" if code == current else "false",
        }
        for code, text in texts.items()
    ]


def plugin_icons() -> dict[str, dict[str, str]]:
    """Return the icon (path and colour) of every plugin that has one, from its plugin.json.

    The icon is optional: a plugin without one gets none on the page.
    """
    icons = {}
    for description in sorted((WEBSITE.parent / "plugins").glob("*/plugin.json")):
        icon = read_json(description).get("icon")
        if isinstance(icon, dict) and {"path", "color"} <= set(icon):
            icons[description.parent.name] = {
                "icon_path": icon["path"],
                "icon_color": icon["color"],
            }
    return icons


def enrich(value: Any, icons: dict[str, dict[str, str]], repo: dict[str, str]) -> None:
    """Complete the objects of the texts: a `plugin` gets its icon, a `link` its address."""
    if isinstance(value, dict):
        if value.get("plugin") in icons:
            value.update(icons[value["plugin"]])
        if value.get("link") in repo:
            value["href"] = repo[value["link"]]
        for inner in value.values():
            enrich(inner, icons, repo)
    elif isinstance(value, list):
        for inner in value:
            enrich(inner, icons, repo)


def compact(page: str) -> str:
    """Return the page with one line per block: indentation dropped, inline parts joined.

    Keeps the generated pages short (the size rule counts their lines too) and still readable.
    The text of <pre> is left as it is.
    """
    lines: list[str] = []
    inside_pre = False
    for raw in page.splitlines():
        was_pre = inside_pre
        line = raw if was_pre else raw.strip()
        inside_pre = (was_pre or "<pre" in line) and "</pre>" not in line
        if not line:
            continue
        if lines and not was_pre and not BLOCK_START.match(line) and "<pre" not in line:
            lines[-1] += " " + line
        else:
            lines.append(line)
    return "\n".join(lines) + "\n"


def render_page(name: str, context: dict[str, Any]) -> str:
    """Render one template into the text of one page."""
    template = expand_parts((SOURCE / name).read_text(encoding="utf-8"))
    return compact(render(template, [context]))


def render_pages() -> dict[Path, str]:
    """Return every generated page by the file it belongs into."""
    site = read_json(SOURCE / "site.json")
    site["github"] = project_url()
    site["repo"] = {key: site["github"] + path for key, path in site["repo_paths"].items()}
    texts = {code: read_json(SOURCE / "text" / f"{code}.json") for code in site["languages"]}
    enrich(texts, plugin_icons(), site["repo"])
    first = site["languages"][0]
    pages = {}
    for code, text in texts.items():
        context = {"site": site, "base": "../", "languages": languages(texts, code, "../"), **text}
        pages[WEBSITE / code / "index.html"] = render_page("page.html", context)
        for name in LEGAL_PAGES:
            switch = languages(texts, code, "../", f"{name}.html")
            legal = {**context, "languages": switch, "page": text["legal"][name]}
            pages[WEBSITE / code / f"{name}.html"] = render_page("legal.html", legal)
    every = {"site": site, "base": "", "languages": languages(texts, first, ""), **texts[first]}
    every["all"] = [texts[code] for code in site["languages"]]
    pages[WEBSITE / "index.html"] = render_page("root.html", every)
    pages[WEBSITE / "404.html"] = render_page("404.html", every)
    return pages


def main() -> int:
    """Build every page (with --check: compare them instead). Return the exit code."""
    pages = render_pages()
    if "--check" in sys.argv[1:]:
        stale = [
            str(path.relative_to(WEBSITE))
            for path, text in pages.items()
            if not path.is_file() or path.read_text(encoding="utf-8") != text
        ]
        for name in stale:
            print(f"website/{name} differs from website/src: run website/tools/build.py")
        return 1 if stale else 0
    for path, text in pages.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    print(f"built {len(pages)} pages in {WEBSITE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
