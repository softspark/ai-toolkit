# dart-lsp-pack

Dart language server for Claude Code. Claude gets diagnostics after each edit,
plus go-to-definition, references and hover for `.dart` files.

## Includes
- Claude Code plugin `dart-lsp` (`claude-plugins/dart-lsp/.claude-plugin/plugin.json`)
  with one `lspServers` entry: `dart language-server --protocol=lsp` for `.dart`

## Requirements
- The Dart SDK (or Flutter, which bundles it) with `dart` on `PATH`. The pack
  does not install the binary; Claude Code starts it from `PATH`.
- Claude Code only (`supported_editors: ["claude"]`). Plugin language servers
  do not run in Claude Code cloud sessions.

## Install
```bash
ai-toolkit plugin install --editor claude dart-lsp-pack
```

Install links the plugin directory to `~/.claude/skills/dart-lsp`. Claude Code
loads a directory with `.claude-plugin/plugin.json` under `~/.claude/skills/`
as a plugin at the next session start, so no marketplace or settings change is
needed. An existing `~/.claude/skills/dart-lsp` that the pack did not create
is left alone, with a warning.

`ai-toolkit plugin remove --editor claude dart-lsp-pack` removes only a link
that points back into this pack.

To try the plugin for one session without installing:
`claude --plugin-dir app/plugins/dart-lsp-pack/claude-plugins/dart-lsp`.

## Use When
- editing Dart or Flutter code with Claude Code and you want type errors
  reported right after an edit instead of at the next `dart analyze` run.
