"""The bib-curator logo files in quarto/logo/ and the README header that uses them."""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "quarto" / "logo"

LOGO_COLOURS = {
    "bib-curator-logo.svg": {"#6d28d9", "#14b8a6", "#1e1b4b"},
    "bib-curator-symbol.svg": {"#6d28d9", "#14b8a6"},
    "bib-curator-logo-negative.svg": {"#c4b5fd", "#2dd4bf", "#ffffff"},
    "bib-curator-logo-mono.svg": {"#1e1b4b"},
}
NAMES = sorted(LOGO_COLOURS)


def read(name):
    return (LOGO / name).read_text()


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


@pytest.mark.parametrize("name", NAMES)
def test_svg_exists_parses_and_has_a_viewbox(name):
    assert (LOGO / name).is_file()
    root = ET.fromstring(read(name))
    assert local_name(root.tag) == "svg"
    assert root.get("viewBox")


@pytest.mark.parametrize("name", NAMES)
def test_svg_size_matches_its_viewbox(name):
    # Without width and height an SVG has no intrinsic size and the navbar
    # image collapses to zero height.
    root = ET.fromstring(read(name))
    x, y, vw, vh = (float(v) for v in root.get("viewBox").split())
    assert (x, y) == (0, 0)
    assert float(root.get("width")) == vw
    assert float(root.get("height")) == vh
    assert vh == 100


@pytest.mark.parametrize("name", NAMES)
def test_svg_is_accessible(name):
    root = ET.fromstring(read(name))
    assert root.get("role") == "img"
    assert root.get("aria-label") == "bib-curator"


@pytest.mark.parametrize("name", NAMES)
def test_svg_is_self_contained_and_has_no_text(name):
    source = read(name)
    root = ET.fromstring(source)
    tags = {local_name(el.tag) for el in root.iter()}
    assert not tags & {"text", "image", "style", "script", "use", "foreignObject"}
    assert "font-family" not in source
    for el in root.iter():
        for attr, value in el.attrib.items():
            assert local_name(attr) != "href", attr
            assert not re.search(r"https?://", value), (attr, value)
    assert not re.search(r"url\(", source)
    # The only URL allowed is the SVG namespace itself.
    assert re.findall(r"https?://[^\s\"']+", source) == ["http://www.w3.org/2000/svg"]


@pytest.mark.parametrize("name", NAMES)
def test_svg_is_transparent(name):
    root = ET.fromstring(read(name))
    # No background rectangle covering the whole viewBox.
    assert "rect" not in {local_name(el.tag) for el in root.iter()}


@pytest.mark.parametrize("name", NAMES)
def test_svg_uses_exactly_its_palette(name):
    used = {c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b", read(name))}
    assert used == LOGO_COLOURS[name]
    assert not re.findall(r"#[0-9a-fA-F]{3}\b", read(name))


def test_full_logos_are_wider_than_the_symbol():
    symbol = ET.fromstring(read("bib-curator-symbol.svg"))
    assert float(symbol.get("width")) == 100
    widths = {
        float(ET.fromstring(read(n)).get("width"))
        for n in NAMES
        if n != "bib-curator-symbol.svg"
    }
    assert len(widths) == 1 and widths.pop() > 200


def test_symbol_is_two_braces_around_a_check():
    root = ET.fromstring(read("bib-curator-symbol.svg"))
    paths = [el for el in root.iter() if local_name(el.tag) == "path"]
    assert len(paths) == 3
    braces = [p for p in paths if p.get("stroke") == "#6d28d9"]
    checks = [p for p in paths if p.get("stroke") == "#14b8a6"]
    assert len(braces) == 2 and len(checks) == 1

    def xs(path):
        # The symbol's paths use only M, C, L and V; the V coordinate is a
        # single y, so drop it before pairing the numbers up as x y.
        d = re.sub(r"V\s*-?\d+\.?\d*", "", path.get("d"))
        nums = [float(n) for n in re.findall(r"-?\d+\.?\d*", d)]
        return nums[0::2]

    left, right = sorted(braces, key=lambda p: min(xs(p)))
    check = xs(checks[0])
    # The check sits strictly between the two braces' inner edges.
    assert max(xs(left)) < min(xs(right))
    assert min(check) > min(xs(left)) and max(check) < max(xs(right))
    assert min(check) > 26 and max(check) < 74
    group_attrs = {k: v for el in root.iter() for k, v in el.attrib.items()}
    assert group_attrs.get("stroke-linecap") == "round"
    assert group_attrs.get("stroke-width") == "9"


def test_logo_readme_documents_files_palette_and_font():
    text = (LOGO / "README.md").read_text()
    for name in NAMES:
        assert name in text
    for colour in set().union(*LOGO_COLOURS.values()):
        assert colour in text
    assert "Inter Bold" in text
    assert "4.001" in text
    assert "SIL Open Font License" in text


def test_readme_opens_with_the_picture_header():
    readme = (ROOT / "README.md").read_text()
    assert readme.lstrip().startswith("<p align=\"center\">")
    assert "<picture>" in readme.split("\n# bib-curator")[0]
    assert 'media="(prefers-color-scheme: dark)"' in readme
    assert 'alt="bib-curator"' in readme


def test_readme_references_both_logos_and_they_exist():
    readme = (ROOT / "README.md").read_text()
    assert "quarto/logo/bib-curator-logo.svg" in readme
    assert "quarto/logo/bib-curator-logo-negative.svg" in readme
    paths = re.findall(r'(?:src|srcset)="([^"]+)"', readme)
    assert paths
    for path in paths:
        if not path.startswith(("http://", "https://")):
            assert (ROOT / path).is_file(), path


def test_readme_still_has_its_title_and_anchors():
    readme = (ROOT / "README.md").read_text()
    assert re.search(r"(?m)^# bib-curator$", readme)
    assert re.search(r"(?m)^## Install$", readme)
    assert "(#install)" in readme


def test_no_font_zip_or_conversion_script_in_the_logo_directory():
    files = {p.name for p in LOGO.iterdir()}
    assert files == set(NAMES) | {"README.md"}
