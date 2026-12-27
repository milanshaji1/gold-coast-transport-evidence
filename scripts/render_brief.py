"""Publish the decision brief: copy the Markdown and render a dependency-free web page."""

import re
from html import escape
from pathlib import Path

SITE = "https://milanshaji.com/gold-coast-transport-evidence/"
DESCRIPTION = (
    "A short brief on the top 20 crash squares on the Gold Coast: who manages the roads, and "
    "how the list held up in 2024 and 2025. By Milan Shaji."
)
SHARE_TAGS = f"""<meta name="description" content="{DESCRIPTION}">
<link rel="canonical" href="{SITE}decision-brief.html">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<meta property="og:type" content="article">
<meta property="og:url" content="{SITE}decision-brief.html">
<meta property="og:title" content="Where should road-safety investigation start on the Gold Coast?">
<meta property="og:description" content="{DESCRIPTION}">
<meta property="og:image" content="{SITE}share.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="The main result beside a map of the top 20 crash squares on the Gold Coast">
<meta name="twitter:card" content="summary_large_image">
"""


def inline(text):
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def render(source):
    parts = []
    for block in source.strip().split("\n\n"):
        if block.startswith("# "):
            parts.append("<h1>" + inline(block[2:]) + "</h1>")
        elif block.startswith("|"):
            rows = [
                [cell.strip() for cell in line.strip().strip("|").split("|")]
                for line in block.splitlines()
            ]
            head = "".join('<th scope="col">' + inline(cell) + "</th>" for cell in rows[0])
            body = "".join(
                "<tr>" + "".join("<td>" + inline(cell) + "</td>" for cell in row) + "</tr>"
                for row in rows[2:]
            )
            parts.append(
                '<div class="table-wrap"><table><thead><tr>'
                + head
                + "</tr></thead><tbody>"
                + body
                + "</tbody></table></div>"
            )
        else:
            parts.append("<p>" + inline(block.replace("\n", " ")) + "</p>")
    return (
        """<!doctype html>
<html lang="en-AU"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Decision brief | Gold Coast serious crash hotspots</title>
<meta name="author" content="Milan Shaji">
"""
        + SHARE_TAGS
        + """<link rel="stylesheet" href="style.css?v=1.2.0">
<style>.brief{max-width:900px;margin:auto;padding:42px 0}.brief h1{max-width:none;font-size:clamp(32px,4vw,52px)}.brief p{max-width:none}.brief table{min-width:620px}.brief .table-wrap{margin:28px 0}</style>
</head><body><header><a class="brand" href="index.html">Gold Coast crash hotspots</a>
<a href="index.html#shortlist">Back to the dashboard</a><a class="byline" href="https://milanshaji.com">By Milan Shaji</a></header>
<main><article class="brief"><p class="context">Decision brief · Milan Shaji · Gold Coast crash data, 2020–2025</p>
"""
        + "\n".join(parts)
        + "\n</article></main></body></html>\n"
    )


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    source = (root / "docs/decision-brief.md").read_text()
    (root / "site/decision-brief.md").write_text(source)
    (root / "site/decision-brief.html").write_text(render(source))
