// bib-curator for opencode: the commands as /bib-curator/<name>, from the same
// commands/*.md as Claude Code and GitHub Copilot CLI.
//
// Plain JavaScript on purpose: no TypeScript, no dependency (not even the
// plugin package of opencode), no build step; only Node's own modules.  No
// decision is made here: this file spawns scripts/opencode_commands.py, which
// renders the commands (frontmatter reduced to the description,
// ${CLAUDE_PLUGIN_ROOT} replaced by this package's directory, a preamble
// prepended), and registers what it prints.  Modelled on issue-pilot's plugin,
// without its hooks: bib-curator's commands are short and interactive.
//
// opencode unpacks the whole repository (`opencode plugin add
// git+https://github.com/INGEOTEC/bib-curator`), so scripts/, commands/ and
// skills/ are one level above this file.  The commands run
// `uvx --from <root> bib-curator ...`, so `uv` and `python3` must be on the PATH
// of the opencode server (whose environment is not the terminal's).  opencode's
// plugin API offers no way to register a skill; the commands that touch a .bib
// tell the model to read skills/bib-entry/SKILL.md instead.
import { spawnSync } from "node:child_process"
import path from "node:path"
import { fileURLToPath } from "node:url"

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")
const RENDER = path.join(ROOT, "scripts", "opencode_commands.py")
const RENDER_TIMEOUT_MS = 30000
const PREFIX = "bib-curator"

function say(message) {
  console.error(`bib-curator: ${message}`)
}

// [{name, description, body}] for the commands, rendered by Python.
function renderCommands() {
  const done = spawnSync("python3", [RENDER, "list", "--root", ROOT], {
    encoding: "utf8",
    timeout: RENDER_TIMEOUT_MS,
  })
  if (done.error) throw done.error
  if (done.status !== 0) throw new Error(`${RENDER} failed: ${(done.stderr || "").trim()}`)
  return JSON.parse(done.stdout)
}

// $ARGUMENTS replaced everywhere; a body with none gets the text after a blank
// line, as opencode does for a command file.
function withArguments(body, args) {
  if (body.includes("$ARGUMENTS")) return body.split("$ARGUMENTS").join(args)
  return args.trim() ? `${body}\n\n${args}` : body
}

async function register(ctx) {
  const commands = renderCommands()
  await ctx.command.transform((editor) => {
    for (const command of commands) {
      editor.add({
        name: `${PREFIX}/${command.name}`,
        description: command.description,
        execute: async ({ sessionID, prompt, delivery }) => {
          const args = prompt && typeof prompt.text === "string" ? prompt.text : ""
          const text = withArguments(command.body, args)
          await ctx.session.prompt({ ...prompt, sessionID, text, delivery })
        },
      })
    }
  })
}

export default {
  id: PREFIX,
  async setup(ctx) {
    try {
      await register(ctx)
    } catch (error) {
      // The plugin must never keep opencode from starting.
      say(`the plugin could not set itself up: ${error && error.message ? error.message : error}`)
    }
    return () => {}
  },
}
