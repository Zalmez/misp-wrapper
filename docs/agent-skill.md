---
title: Agent skill
nav_order: 6
---

# Agent skill

`misp-wrapper` ships a `misp-cli` [agent skill](https://agentskills.io/) that teaches AI coding agents
(OpenCode, Claude Code, Codex, Copilot, Cursor, Gemini CLI, …) to use the `misp` CLI correctly and safely:
verifying the target instance first, previewing bulk ingests, and asking before destructive or
high-impact commands such as deletes, publishing, sync and feed fetches.

## Install

```bash
# with the installed CLI (no Node.js needed)
misp skill install                          # ./.agents/skills/misp-cli
misp skill install --agent opencode -g      # user-global OpenCode skills
misp skill install --agent claude           # ./.claude/skills/misp-cli
misp skill install --dir ./my-skills        # custom location
misp skill install --force                  # overwrite an existing copy

# or with the Agent Skills CLI
npx skills add Zalmez/misp-wrapper --skill misp-cli
```

| `--agent` | Project location | Global location (`-g`) |
| --- | --- | --- |
| `agents` (default) | `.agents/skills` | `~/.agents/skills` |
| `opencode` | `.opencode/skills` | `~/.config/opencode/skills` |
| `claude` | `.claude/skills` | `~/.claude/skills` |
| `codex` | `.agents/skills` | `~/.codex/skills` |

## Read it

```bash
misp skill show               # SKILL.md
misp skill show --reference   # the full command reference
```

The skill's source lives in [`.agents/skills/misp-cli`](https://github.com/Zalmez/misp-wrapper/tree/main/.agents/skills/misp-cli)
and is bundled into the package, so the installed copy always matches your CLI version.
