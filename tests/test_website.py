"""The website in quarto/ must not drift from the rest of the repository.

Standard library only, and no Quarto: CI's test job does not have it. What is
checked is structure (a link that no longer resolves, a renamed command, a
changed install line), not prose. The render itself is checked locally and by
.github/workflows/website.yml.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
QUARTO = ROOT / "quarto"
PAGES = QUARTO / "pages"
README = (ROOT / "README.md").read_text()

NAVBAR_PAGES = [
    "index.qmd",
    "pages/install.qmd",
    "pages/usage.qmd",
    "pages/pandoc-quarto.qmd",
    "pages/review.qmd",
    "pages/configuration.qmd",
    "pages/library.qmd",
    "pages/api-keys.qmd",
    "pages/issue-pilot.qmd",
]
INSTALL_LINES = [
    "/plugin marketplace add INGEOTEC/plugins",
    "/plugin install bib-curator@ingeotec",
    "copilot plugin marketplace add INGEOTEC/plugins",
    "copilot plugin install bib-curator@ingeotec",
    "opencode plugin add git+https://github.com/INGEOTEC/bib-curator",
    "codex plugin marketplace add",
    "codex plugin add bib-curator@bib-curator-local",
    "uvx --from git+https://github.com/INGEOTEC/bib-curator bib-curator --help",
    "pip install bib-curator",
    "uvx bib-curator --help",
    "pipx install bib-curator",
]
HOST_LINKS = {
    "Claude Code": "https://claude.com/product/claude-code",
    "GitHub Copilot CLI": "https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli",
    "opencode": "https://opencode.ai",
    "Codex CLI": "https://developers.openai.com/codex/cli",
}
SITE_URL = "https://ingeotec.github.io/bib-curator/"


def qmd_files():
    return sorted(QUARTO.rglob("*.qmd"))


def is_external(target):
    return re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) is not None or target.startswith("#")


def github_slug(heading):
    slug = re.sub(r"[^\w\- ]", "", heading.strip().lower())
    return slug.replace(" ", "-")


def anchors_of(path):
    """Explicit {#id}s and the slug of every heading (fenced code skipped)."""
    anchors, in_code = set(), False
    for line in path.read_text().splitlines():
        if line.startswith("```"):
            in_code = not in_code
            continue
        match = re.match(r"^#{1,6} (.*)$", line)
        if in_code or not match:
            continue
        title = match.group(1)
        explicit = re.search(r"\{#([A-Za-z0-9_-]+)\}\s*$", title)
        if explicit:
            anchors.add(explicit.group(1))
            title = title[: explicit.start()]
        anchors.add(github_slug(title))
    return anchors


@pytest.fixture(scope="module")
def config():
    return (QUARTO / "_quarto.yml").read_text()


def page(name):
    return (QUARTO / name).read_text()


# --- _quarto.yml -------------------------------------------------------------


def test_every_local_href_exists(config):
    hrefs = [h.strip("\"'") for h in re.findall(r"^\s*-?\s*href:\s*(\S+)\s*$", config, re.M)]
    local = [h for h in hrefs if not is_external(h)]
    assert local
    for href in local:
        assert (QUARTO / href).is_file(), href


@pytest.mark.parametrize("name", NAVBAR_PAGES)
def test_every_page_is_in_the_navbar(config, name):
    assert re.search(r"href:\s*" + re.escape(name), config)


def test_there_is_no_page_outside_the_navbar(config):
    for path in qmd_files():
        assert str(path.relative_to(QUARTO)) in NAVBAR_PAGES


def test_site_metadata(config):
    assert f"site-url: {SITE_URL}" in config
    assert "repo-url: https://github.com/INGEOTEC/bib-curator" in config
    assert 'title: "bib-curator"' in config
    assert "Code under the Apache 2.0 license" in config
    assert re.search(r"(?m)^lang: en$", config)


def test_theme_file_exists(config):
    assert (QUARTO / "style.scss").is_file()
    assert "style.scss" in config


def test_build_products_are_not_tracked():
    ignore = (QUARTO / ".gitignore").read_text().split()
    assert "/_site/" in ignore
    assert "/.quarto/" in ignore
    assert "**/*.quarto_ipynb" in ignore


def test_favicon_and_navbar_logo_are_the_symbol_and_exist(config):
    for key in ("favicon", "logo"):
        values = re.findall(r"(?m)^\s*%s:\s*(\S+)\s*$" % key, config)
        assert values == ["logo/bib-curator-symbol.svg"], key
        assert (QUARTO / values[0]).is_file()


def test_navbar_logo_has_an_explicit_height():
    scss = (QUARTO / "style.scss").read_text()
    rules = re.findall(r"([^{}]*\.navbar-(?:brand img|logo)[^{}]*)\{([^}]*)\}", scss)
    assert any(re.search(r"(?<!-)height:\s*\d", body) for _, body in rules)


def test_style_uses_the_palette_accent():
    assert "#6d28d9" in (QUARTO / "style.scss").read_text().lower()


# --- links between pages -----------------------------------------------------


def test_relative_links_between_pages_resolve():
    checked = 0
    for path in qmd_files():
        for target in re.findall(r"\]\(([^)\s]+)\)", path.read_text()):
            if is_external(target):
                continue
            file = target.split("#", 1)[0]
            if not file:
                continue
            checked += 1
            assert (path.parent / file).is_file(), (str(path), target)
    assert checked > 0


def test_every_link_points_at_an_anchor_that_exists():
    checked = 0
    for path in qmd_files():
        for target in re.findall(r"\]\(([^)\s]+)\)", path.read_text()):
            if target.startswith("#"):
                file, anchor = path, target[1:]
            elif is_external(target) or "#" not in target:
                continue
            else:
                name, anchor = target.split("#", 1)
                file = path.parent / name
            checked += 1
            assert anchor in anchors_of(file), (str(path), target)
    assert checked > 0


def test_no_page_and_no_navbar_entry_points_at_the_readme(config):
    assert "README" not in config
    for path in qmd_files():
        assert "README" not in path.read_text(), str(path)


def test_the_readme_links_to_the_site():
    assert SITE_URL in README
    assert README.index(SITE_URL) < README.index("## Getting started")


# --- content that must match the README and the repository -------------------


def test_install_page_has_every_install_line_and_so_does_the_readme():
    install = page("pages/install.qmd")
    for line in INSTALL_LINES:
        assert line in install, line
        assert line in README, line


def test_install_page_has_a_section_for_each_way_to_install():
    anchors = anchors_of(PAGES / "install.qmd")
    for anchor in ("requirements", "claude-code", "github-copilot-cli", "opencode", "codex-cli", "the-cli-alone"):
        assert anchor in anchors


def test_every_command_is_on_the_usage_page():
    usage = page("pages/usage.qmd")
    stems = [p.stem for p in sorted((ROOT / "commands").glob("*.md"))]
    assert stems
    for stem in stems:
        assert f"/bib-curator:{stem}" in usage, stem


def test_codex_cli_examples_cover_every_plugin_command():
    for text in (README, page("pages/install.qmd")):
        skills = re.findall(r"(?m)^\| `\$bib-curator-([a-z]+)[ `]", text)
        assert sorted(skills) == sorted(path.stem for path in (ROOT / "commands").glob("*.md"))
        assert "`$bib-entry`" in text


def test_every_cli_subcommand_of_the_readme_is_on_the_usage_page():
    usage = page("pages/usage.qmd")
    section = README.split("## Subcommands", 1)[1].split("\n## ", 1)[0].split("\n### ", 1)[0]
    subcommands = re.findall(r"(?m)^\| `([a-z-]+)[ `]", section)
    assert len(subcommands) >= 13
    for name in subcommands:
        assert re.search(r"(?m)^\| `%s[ `]" % re.escape(name), usage), name


def test_every_cli_subcommand_is_documented():
    from bib_curator.cli import build_parser

    usage = page("pages/usage.qmd")
    parser = build_parser()
    (action,) = [a for a in parser._actions if a.dest == "command"]
    names = set(action.choices)
    assert len(names) >= 13
    for name in names:
        assert re.search(r"(?m)^\| `%s[ `\\]" % re.escape(name), usage), name


def test_home_page_lead_and_the_readme_name_the_hosts_with_their_links():
    home = page("index.qmd")
    lead = home.split("::: {.home-lead}", 1)[1].split(":::", 1)[0]
    flat_lead = re.sub(r"\s+", " ", lead)
    flat_readme = re.sub(r"\s+", " ", README)
    for host, link in HOST_LINKS.items():
        assert f"[{host}]({link})" in flat_lead, host
        assert host in flat_readme, host
    assert "Claude Code" in README and "opencode" in README


def test_home_page_shows_the_install_line_of_each_host():
    home = page("index.qmd")
    for line in (
        "/plugin install bib-curator@ingeotec",
        "copilot plugin install bib-curator@ingeotec",
        "opencode plugin add git+https://github.com/INGEOTEC/bib-curator",
        "codex plugin add bib-curator@bib-curator-local",
    ):
        assert line in home


def test_home_page_and_usage_page_give_the_opencode_spelling():
    assert "/bib-curator/" in page("index.qmd")
    assert "/bib-curator/" in page("pages/usage.qmd")


def test_home_page_has_the_where_it_runs_table_and_the_pillars():
    home = page("index.qmd")
    assert "## Where it runs" in home
    assert "| Host |" in home
    assert "{.pillars}" in home and home.count("{.pillar}") >= 3
    assert "/bib-curator:init" in home


def test_configuration_page_documents_every_field_and_action_of_the_readme():
    configuration = page("pages/configuration.qmd")
    for field in ("manuscripts", "checks", "guard_ref", "sources", "timeout"):
        assert f"`{field}`" in configuration, field
    for action in ("detect", "current", "write", "check", "show", "exclude", "tracking"):
        assert f"`config {action}" in configuration, action


def test_api_keys_page_names_every_variable_of_the_readme():
    keys = page("pages/api-keys.qmd")
    names = set(re.findall(r"\| `([A-Z][A-Z0-9_]+)` \|", README))
    assert {"OPENALEX_API_KEY", "S2_API_KEY", "BIB_CURATOR_MAILTO"} <= names
    for name in names:
        assert name in keys, name
    assert "credentials.json" in keys


def test_issue_pilot_page_links_to_its_site_and_has_the_test_command():
    text = page("pages/issue-pilot.qmd")
    assert "https://ingeotec.github.io/issue-pilot/" in text
    assert "uvx --from git+https://github.com/INGEOTEC/bib-curator bib-curator verify" in text


def test_pandoc_page_has_quarto_projects_and_review_page_its_outcomes():
    assert "quarto-projects" in anchors_of(PAGES / "pandoc-quarto.qmd")
    review = page("pages/review.qmd")
    for outcome in ("verified", "mismatch", "broken-link", "unverified-metadata", "not-found", "error"):
        assert f"`{outcome}`" in review, outcome


def test_each_page_has_a_title():
    for path in qmd_files():
        assert re.match(r'---\ntitle: "[^"]+"\n', path.read_text()), str(path)


# --- self-contained site -----------------------------------------------------


def test_nothing_is_fetched_from_a_third_party():
    scss = (QUARTO / "style.scss").read_text()
    assert "@import url(" not in scss
    assert "fonts.googleapis" not in scss and "fonts.gstatic" not in scss
    assert "url(http" not in scss
    for path in [QUARTO / "_quarto.yml", *qmd_files()]:
        text = path.read_text()
        assert "fonts.googleapis" not in text, str(path)
        assert not re.search(r"<(?:script|link)[^>]+(?:src|href)=\"https?://", text), str(path)
        assert not re.search(r"!\[[^\]]*\]\(https?://", text), str(path)


# --- the workflow ------------------------------------------------------------


@pytest.fixture(scope="module")
def workflow():
    return (ROOT / ".github" / "workflows" / "website.yml").read_text()


def test_workflow_renders_quarto_and_uploads_the_site(workflow):
    assert re.search(r"quarto render quarto", workflow)
    assert re.search(r"path:\s*quarto/_site", workflow)
    assert re.search(r"version:\s*1\.9\.38", workflow)


def test_workflow_builds_on_pull_requests_and_deploys_only_from_main(workflow):
    assert re.search(r"(?m)^\s*pull_request:", workflow)
    assert '"quarto/**"' in workflow
    assert "github.ref == 'refs/heads/main'" in workflow
    assert "github.event_name != 'pull_request'" in workflow


def test_workflow_comment_names_this_repository(workflow):
    assert "repos/INGEOTEC/bib-curator/pages" in workflow
    assert "issue-pilot" not in workflow


def test_manifest_homepages_are_untouched():
    # The plugin's two manifests keep the repository as their homepage. The Python package's
    # metadata is the exception (issue #25): on PyPI, Homepage and Documentation are the site.
    for name in (".claude-plugin/plugin.json", "package.json"):
        path = ROOT / name
        if path.is_file():
            assert "ingeotec.github.io" not in path.read_text(), name


def test_the_python_package_points_at_the_site():
    import tomllib

    urls = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["urls"]
    assert urls["Homepage"] == urls["Documentation"] == SITE_URL
    assert urls["Repository"] == "https://github.com/INGEOTEC/bib-curator"


def test_the_python_package_page_and_its_navbar_entry():
    library = page("pages/library.qmd")
    assert 'title: "Python package"' in library
    assert "python -m bib_curator" in library
    assert "usage.qmd#subcommands" in library
    assert "text: Python package" in (QUARTO / "_quarto.yml").read_text()


def test_python_dash_m_is_in_the_readme_and_the_install_page():
    line = "python -m bib_curator --help    # same as: bib-curator --help"
    assert line in README
    assert line in page("pages/install.qmd")


def test_api_keys_docs_show_python_dash_m_and_uvx_forms():
    # Added by review fix-1 (issue #28): these lines used to show only the git+https form.
    for text in (page("pages/api-keys.qmd"), README):
        assert "python -m bib_curator keys set" in text
        assert "uvx bib-curator keys set" in text
