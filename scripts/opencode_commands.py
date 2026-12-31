#!/usr/bin/env python3
"""Render the bib-curator commands for opencode, from the one source: commands/*.md.

opencode reads no Claude Code plugin, so its commands are made from the same
files: the frontmatter is reduced to its ``description``, ``${CLAUDE_PLUGIN_ROOT}``
is replaced by the plugin's directory, and a preamble says up front what differs
there (the ``/bib-curator/<name>`` spelling, the ``question`` tool, where keys come
from). The opencode plugin (``opencode/index.js``) runs ``list`` and registers
what it prints; keeping the rendering here keeps it under pytest.

    opencode_commands.py render --root DIR FILE
        the markdown for one command file (frontmatter included)
    opencode_commands.py list --root DIR [COMMANDS_DIR]
        JSON: [{"name", "description", "body"}, ...], one per command file; the
        default COMMANDS_DIR is commands/ next to this script's directory

Standard library only (modelled on issue-pilot's script of the same name).
"""
import argparse
import json
import pathlib
import sys

PROMPTS = pathlib.Path(__file__).resolve().parent / "prompts"
COMMANDS = pathlib.Path(__file__).resolve().parent.parent / "commands"
PREAMBLE = "opencode-preamble.md"


class CommandError(Exception):
    pass


def split_frontmatter(path):
    """(frontmatter lines, body) of a command or skill file."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        raise CommandError(f"{path} has no frontmatter")
    end = lines.index("---", 1)
    return lines[1:end], "\n".join(lines[end + 1:]).lstrip("\n")


def split(path):
    """(description line, body) of a command file; the body has no frontmatter."""
    frontmatter, body = split_frontmatter(path)
    description = [line for line in frontmatter if line.startswith("description:")]
    if len(description) != 1:
        raise CommandError(f"{path} needs exactly one description line")
    return description[0], body


def field_value(line):
    """The value of a single-line frontmatter field, unquoted as YAML would."""
    value = line.partition(":")[2].strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def instructions(path, root):
    """(description line, preamble, body with the root substituted) for a command."""
    preamble = (PROMPTS / PREAMBLE).read_text(encoding="utf-8").strip("\n")
    description, body = split(path)
    return description, preamble, body.replace("${CLAUDE_PLUGIN_ROOT}", root)


def render(path, root):
    description, head, body = instructions(path, root)
    return "---\n%s\n---\n\n%s\n\n%s" % (description, head, body)


def listing(directory, root):
    if not pathlib.Path(directory).is_dir():
        raise CommandError(f"{directory} is not a directory of commands")
    out = []
    for path in sorted(pathlib.Path(directory).glob("*.md")):
        description, head, body = instructions(path, root)
        out.append({"name": path.stem, "description": field_value(description),
                    "body": "%s\n\n%s" % (head, body)})
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("render", "list"):
        p = sub.add_parser(mode)
        p.add_argument("--root", required=True, help="the directory written for ${CLAUDE_PLUGIN_ROOT}")
        p.add_argument("target", nargs="?" if mode == "list" else None)
    args = parser.parse_args(argv)
    try:
        if args.mode == "render":
            sys.stdout.write(render(pathlib.Path(args.target), args.root))
        else:
            json.dump(listing(args.target or COMMANDS, args.root), sys.stdout)
            sys.stdout.write("\n")
    except (CommandError, OSError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
