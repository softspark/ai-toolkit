#!/usr/bin/env node
// SPDX-License-Identifier: Apache-2.0
// Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
// Source: https://github.com/softspark/ai-toolkit

'use strict';

const { execFileSync, spawn, spawnSync } = require('child_process');
const path = require('path');
const fs = require('fs');
const { constants: osConstants } = require('os');

const TOOLKIT_DIR = path.dirname(__dirname);
const CWD = process.cwd();

/** Minimum Python the toolkit scripts require: [major, minor]. */
const PYTHON_MIN = [3, 11];
/** Bound captured generator output while allowing the complete skill/KB export. */
const GENERATOR_MAX_BUFFER_BYTES = 16 * 1024 * 1024;

if (!process.env.HOME) {
  console.error('Error: HOME environment variable is not set');
  process.exit(1);
}

// ---------------------------------------------------------------------------
// Generator map: command name -> { script, dest, mkdir? }
// Used by individual generator commands, `generate-all`, and the default case.
// ---------------------------------------------------------------------------

/** @type {Record<string, { script: string, dest: string, mkdir?: string }>} */
const GENERATORS = {
  'cursor-rules':         { script: 'generate_cursor_rules.py',  dest: '.cursorrules' },
  'windsurf-rules':       { script: 'generate_windsurf.py',      dest: '.windsurfrules' },
  'copilot-instructions': { script: 'generate_copilot.py',       dest: path.join('.github', 'copilot-instructions.md'), mkdir: '.github' },
  'gemini-md':            { script: 'generate_gemini.py',        dest: 'GEMINI.md' },
  'cline-rules':          { script: 'generate_cline.py',         dest: '.clinerules' },
  'roo-modes':            { script: 'generate_roo_modes.py',     dest: '.roomodes' },
  'augment-rules':        { script: 'generate_augment.py',       dest: path.join('.augment', 'rules', 'ai-toolkit.md'), mkdir: '.augment/rules' },
  'agents-md':            { script: 'generate_agents_md.py',     dest: 'AGENTS.md' },
  'codex-md':             { script: 'generate_codex.py',         dest: 'AGENTS.md' },
  'opencode-md':          { script: 'generate_opencode.py',      dest: 'AGENTS.md' },
};

// ---------------------------------------------------------------------------
// Simple script dispatch table: command -> { script, toolkitCwd? }
// Commands listed here are dispatched generically via `runScript()`.
// ---------------------------------------------------------------------------

/**
 * @type {Record<string, { script: string, toolkitCwd?: boolean, preserveSignal?: boolean }>}
 */
const SCRIPT_COMMANDS = {
  'install':              { script: 'install.py' },
  'uninstall':            { script: 'uninstall.py' },
  'validate':             { script: 'validate.py',           toolkitCwd: true },
  'doctor':               { script: 'doctor.py',             toolkitCwd: true },
  'eject':                { script: 'eject.py' },
  'benchmark-ecosystem':  { script: 'benchmark_ecosystem.py', toolkitCwd: true },
  'evaluate':             { script: 'evaluate_skills.py',    toolkitCwd: true },
  'stats':                { script: 'stats.py' },
  'compile-slm':          { script: 'compile_slm.py' },
  'pack-codebase':        { script: 'pack_codebase.py' },
  'claude-app':           { script: 'claude_app.py',          toolkitCwd: true },
  'claude-switch':        { script: 'claude_switch.py',        preserveSignal: true },
  'codex-switch':         { script: 'codex_switch.py',         preserveSignal: true },
  'llm-status':           { script: 'llm_status.py' },
  'gate':                 { script: 'project_gate.py' },
  'codex-plugin':         { script: 'codex_plugin.py',         toolkitCwd: true },
  'antigravity-plugin':   { script: 'antigravity_plugin.py',   toolkitCwd: true },
  'adopt-agents-md':      { script: 'agents_md.py' },
};

// ---------------------------------------------------------------------------
// Help text: every available command with a short description.
// ---------------------------------------------------------------------------

/** @type {Record<string, string>} */
const COMMANDS = {
  install: 'First-time global install into ~/.claude/ (use --local for project-local configs only)',
  update: 'Re-apply toolkit with saved modules from state.json (use --local for project-local only)',
  status: 'Show installed modules, version, profile, and registered external rules/hooks',
  reset: 'Wipe and recreate project-local configs from scratch (requires --local)',
  uninstall: 'Remove everything ai-toolkit installed, incl. registered projects and ~/.softspark/ai-toolkit (archived first; --local for one project)',
  'add-rule': 'Register a rule file or URL in ~/.softspark/ai-toolkit/rules/ (URL rules auto-refresh on update)',
  'remove-rule': 'Unregister a rule and remove its generated Claude rule file',
  'inject-hook': 'Inject external hooks (file or URL) into ~/.claude/settings.json (URL hooks auto-refresh on update)',
  'remove-hook': 'Remove injected hooks by source name from ~/.claude/settings.json (also unregisters URL source)',
  'inject-mcp': 'Inject external MCP template (file or URL) into ~/.mcp.json + all editor MCP configs (URL templates auto-refresh on update)',
  'remove-mcp': 'Remove injected MCP servers by source name from ~/.mcp.json and all editor configs',
  validate: 'Verify toolkit integrity',
  doctor: 'Check install health, hooks, and artifact drift',
  eject: 'Export standalone config (no symlinks, no toolkit dependency)',
  benchmark: 'Benchmark toolkit (--my-config to compare your setup vs defaults vs ecosystem)',
  'benchmark-ecosystem': 'Generate ecosystem benchmark snapshot (GitHub metadata + offline fallback)',
  evaluate: 'Run skill evaluation suite',
  stats: 'Show skill usage statistics (--summary for product telemetry, --reset to clear)',
  create: 'Scaffold new skill from template (e.g. create skill my-lint --template=linter)',
  mcp: 'Manage MCP templates and install native editor MCP configs',
  config: 'Manage config inheritance and project settings (validate, diff, init, create-base, check, show, get)',
  gate: 'Run the file size and line length gates (run [--changed] [--json]; limits in .ai-toolkit/config.json)',
  'private-names': 'Keep private names out of public repositories (check, install, remove; hooks for the current repository)',
  projects: 'List and manage registered projects (--prune, remove <path>)',
  plugin: 'Manage plugin packs (install, remove, update, clean, list, status)',
  sync: 'Sync config to/from GitHub Gist (--export, --push, --pull, --import)',
  'cursor-rules': 'Generate .cursorrules for Cursor IDE (legacy)',
  'cursor-mdc': 'Generate .cursor/rules/*.mdc for Cursor IDE (recommended)',
  'windsurf-rules': 'Generate .windsurfrules for Windsurf (legacy)',
  'windsurf-dir-rules': 'Generate .windsurf/rules/*.md for Windsurf (recommended)',
  'copilot-instructions': 'Generate .github/copilot-instructions.md',
  'gemini-md': 'Generate GEMINI.md for Gemini CLI',
  'cline-rules': 'Generate .clinerules for Cline (legacy)',
  'cline-dir-rules': 'Generate .cline/rules/*.md plus .clinerules/*.md compatibility for Cline',
  'cline-hooks': 'Generate .cline/hooks/<Event> plus .clinerules/hooks/<Event> compatibility',
  'roo-modes': 'Generate .roomodes for Roo Code',
  'roo-dir-rules': 'Generate .roo/rules/*.md shared rules for Roo Code',
  'aider-conf': 'Generate .aider.conf.yml for Aider',
  'conventions-md': 'Generate CONVENTIONS.md for Aider (auto-loaded)',
  'augment-rules': 'Generate .augment/rules/ai-toolkit.md for Augment (legacy)',
  'augment-dir-rules': 'Generate .augment/rules/ai-toolkit-*.md for Augment (recommended)',
  'antigravity-rules': 'Generate .agents/rules/ and .agents/workflows/ for Google Antigravity',
  'codex-md': 'Generate AGENTS.md (coding rules inlined) for OpenAI Codex CLI',
  'codex-hooks': 'Generate .codex/hooks.json for OpenAI Codex CLI',
  'opencode-md': 'Generate AGENTS.md for opencode',
  'opencode-agents': 'Generate .opencode/agents/ for opencode (subagents)',
  'opencode-commands': 'Generate .opencode/commands/ for opencode (slash commands)',
  'opencode-skills': 'Generate .opencode/skills/ for opencode (Agent Skills)',
  'opencode-plugin': 'Generate .opencode/plugins/ai-toolkit-hooks.js (lifecycle bridge)',
  'opencode-json': 'Merge .mcp.json servers into opencode.json',
  'agents-md': 'Regenerate AGENTS.md from agent definitions',
  'compile-slm': 'Compile toolkit into a minimal SLM system prompt (--budget, --model-size, --dry-run)',
  'pack-codebase': 'Pack the current codebase into a single AI-friendly markdown file (--budget, --include, --exclude, --dry-run)',
  'claude-app': 'Export or verify the uploadable Claude Chat/Desktop/Cowork plugin',
  'claude-switch': 'Assign Claude Code account profiles to project directories',
  'codex-switch': 'Assign Codex account profiles to projects and inspect usage limits',
  'llm-status': 'Show usage and routing for all configured Claude and Codex accounts',
  'codex-plugin': 'Export or verify the native Codex CLI plugin package',
  'antigravity-plugin': 'Export or verify the native Google Antigravity plugin package',
  'adopt-agents-md': 'Move CLAUDE.md project instructions into AGENTS.md and import it (--dry-run)',
  'llms-txt': 'Generate llms.txt and llms-full.txt',
  'generate-all': 'Generate all platform configs at once (agents, cursor, windsurf, copilot, gemini, cline, roo, aider, augment, antigravity, codex, opencode, llms)',
  help: 'Show this help message',
};

// ---------------------------------------------------------------------------
// Core execution helpers
// ---------------------------------------------------------------------------

/**
 * Resolve the absolute path to a script inside the toolkit's scripts/ dir.
 * @param {string} scriptName - Filename within scripts/ (e.g. "install.sh")
 * @returns {string} Absolute path
 */
function scriptPath(scriptName) {
  return path.join(TOOLKIT_DIR, 'scripts', scriptName);
}

/** Memoized result of requirePython(); null until the first check runs. */
let pythonOk = null;

/**
 * Verify `python3` exists and is >= PYTHON_MIN before any script is spawned.
 * Without this the caller sees a raw traceback from deep inside scripts/
 * (e.g. `dataclass() got an unexpected keyword argument 'slots'` on Python
 * 3.9, which is what macOS ships as /usr/bin/python3).
 * Exits with an actionable message when the interpreter is missing or too old.
 */
function requirePython() {
  if (pythonOk) return;
  const probe = spawnSync('python3', ['-c', 'import sys; sys.stdout.write("%d.%d.%d" % sys.version_info[:3])'], {
    encoding: 'utf8',
  });
  const want = PYTHON_MIN.join('.');

  if (probe.error || probe.status !== 0) {
    console.error(`Error: python3 not found on PATH — ai-toolkit requires Python >= ${want}`);
    console.error(pythonHint());
    process.exit(1);
  }

  const found = probe.stdout.trim();
  const [major, minor] = found.split('.').map(Number);
  if (major < PYTHON_MIN[0] || (major === PYTHON_MIN[0] && minor < PYTHON_MIN[1])) {
    console.error(`Error: ai-toolkit requires Python >= ${want}, found ${found}`);
    console.error(pythonHint());
    process.exit(1);
  }
  pythonOk = true;
}

/**
 * Platform-specific instructions for installing a supported Python.
 * @returns {string} Multi-line hint text
 */
function pythonHint() {
  const lines = [];
  if (process.platform === 'darwin') {
    lines.push('macOS ships Python 3.9 as /usr/bin/python3. Install a newer one:');
    lines.push('  brew install python@3.13');
    lines.push('Then make sure it comes first on PATH (`which python3` should not be /usr/bin/python3).');
  } else if (process.platform === 'win32') {
    lines.push('Install Python 3.11+ and make sure `python3` resolves to it:');
    lines.push('  winget install Python.Python.3.13');
  } else {
    lines.push('Install Python 3.11+ via your package manager, e.g.:');
    lines.push('  sudo apt install python3.13    # Debian/Ubuntu');
    lines.push('  sudo dnf install python3.13    # Fedora/RHEL');
  }
  return lines.join('\n');
}

/**
 * Execute a generator script synchronously via python3, returning its stdout.
 * Exits the process on failure.
 * @param {string} scriptName - Generator script filename in scripts/
 * @param {string[]} [extraArgs=[]] - Additional CLI arguments
 * @returns {Buffer} stdout output
 */
function runGenerator(scriptName, extraArgs = []) {
  requirePython();
  try {
    return execFileSync('python3', [scriptPath(scriptName), ...extraArgs], {
      cwd: TOOLKIT_DIR,
      maxBuffer: GENERATOR_MAX_BUFFER_BYTES,
    });
  } catch (err) {
    const detail = err.stderr?.toString().trim() || err.message;
    console.error(`Error running ${scriptName}: ${detail}`);
    process.exit(1);
  }
}

/**
 * Spawn a script with inherited stdio (interactive). Exits on non-zero status.
 * @param {string} script - Absolute path to the script
 * @param {string[]} [args=[]] - CLI arguments
 * @param {{ cwd?: string, preserveSignal?: boolean }} [opts={}] - Execution options
 */
function run(script, args = [], opts = {}) {
  requirePython();
  // Commands flagged toolkitCwd run with cwd inside the installed package so
  // their relative asset paths resolve; the user's own directory travels in
  // AI_TOOLKIT_USER_CWD so a relative --output still lands where they typed
  // the command, not inside node_modules (v4.32.2).
  const options = {
    stdio: 'inherit',
    cwd: opts.cwd || CWD,
    env: { ...process.env, AI_TOOLKIT_USER_CWD: CWD },
  };
  if (opts.preserveSignal) {
    runAccountCommand(script, args, options);
    return;
  }
  const result = spawnSync('python3', [script, ...args], options);
  if (result.status !== 0) {
    process.exit(result.status || 1);
  }
}

/** Keep account clients supervised when the terminal closes the Node wrapper. */
function runAccountCommand(script, args, options) {
  const child = spawn('python3', [script, ...args], options);
  const handlers = new Map();
  for (const signal of ['SIGHUP', 'SIGTERM']) {
    const forward = () => child.kill(signal);
    handlers.set(signal, forward);
    process.on(signal, forward);
  }
  // Terminal SIGINT already reaches the child's process group. Keep waiting
  // when the client handles Ctrl+C; forwarding again could interrupt it twice.
  const interrupt = () => {};
  process.on('SIGINT', interrupt);
  const cleanup = () => {
    for (const [signal, handler] of handlers) process.removeListener(signal, handler);
    process.removeListener('SIGINT', interrupt);
  };
  child.once('error', (error) => {
    cleanup();
    console.error(`Error starting account command: ${error.message}`);
    process.exitCode = 1;
  });
  child.once('exit', (code, signal) => {
    cleanup();
    process.exitCode = signal ? 128 + osConstants.signals[signal] : (code ?? 1);
  });
}

/**
 * Propagate changes to globally installed editors (from state.json).
 * Silently skips if no global editors are configured.
 * @param {...string} flags - Flags to pass: --rules, --hooks, --mcp
 */
function propagateGlobal(...flags) {
  requirePython();
  const result = spawnSync('python3', [scriptPath('propagate_global.py'), ...flags], {
    stdio: 'inherit',
    cwd: CWD,
    env: { ...process.env },
  });
  // Non-fatal — propagation failure shouldn't block the primary operation
  if (result.status !== 0) {
    console.error('Warning: global editor propagation had issues (non-fatal)');
  }
}

/**
 * Generic dispatcher for SCRIPT_COMMANDS entries.
 * Resolves the script path and selects the correct cwd.
 * @param {string} command - Command name (key in SCRIPT_COMMANDS)
 * @param {string[]} args - CLI arguments to forward
 */
function runScript(command, args) {
  const entry = SCRIPT_COMMANDS[command];
  const opts = {
    ...(entry.toolkitCwd ? { cwd: TOOLKIT_DIR } : {}),
    preserveSignal: entry.preserveSignal,
  };
  run(scriptPath(entry.script), args, opts);
}

/**
 * Write generator output to a destination file, creating parent dirs if needed.
 * @param {{ script: string, dest: string, mkdir?: string }} gen - Generator entry
 */
function writeGeneratorOutput(gen) {
  if (gen.mkdir) {
    const dir = path.join(CWD, gen.mkdir);
    if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });
  }
  const dest = path.join(CWD, gen.dest);
  const output = runGenerator(gen.script);
  // A project's AGENTS.md holds its own instructions; only replace a file a
  // generator wrote (same first line, or a toolkit marker section).
  if (gen.dest === 'AGENTS.md' && fs.existsSync(dest)) {
    const current = fs.readFileSync(dest, 'utf8');
    const firstLine = output.toString().split('\n', 1)[0];
    if (!current.startsWith('<!-- TOOLKIT:') && current.split('\n', 1)[0] !== firstLine) {
      console.error('Refusing to overwrite AGENTS.md: it holds project instructions. '
        + `Redirect the output instead: python3 ${scriptPath(gen.script)} > <file>`);
      process.exit(1);
    }
  }
  fs.writeFileSync(dest, output);
  console.log(`Generated: ${gen.dest}`);
}

/**
 * Generate llms.txt and llms-full.txt in the current working directory.
 */
function generateLlmsTxt() {
  fs.writeFileSync(path.join(CWD, 'llms.txt'), runGenerator('generate_llms_txt.py'));
  fs.writeFileSync(path.join(CWD, 'llms-full.txt'), runGenerator('generate_llms_txt.py', ['--full']));
  console.log('Generated: llms.txt, llms-full.txt');
}

// ---------------------------------------------------------------------------
// Help
// ---------------------------------------------------------------------------

/**
 * Print CLI usage information to stdout.
 */
function showHelp() {
  console.log('\nai-toolkit v' + require('../package.json').version);
  console.log('\nUsage: ai-toolkit <command> [options]\n');
  console.log('Commands:');
  for (const [cmd, desc] of Object.entries(COMMANDS)) {
    console.log(`  ${cmd.padEnd(16)} ${desc}`);
  }
  console.log('\nOptions for install / update:');
  console.log('  --only <list>   Apply only listed components (e.g. agents,hooks,rules,skills,constitution)');
  console.log('  --skip <list>   Skip listed components');
  console.log('  --local         Global layer first (as update), then project-local configs (AGENTS.md/CLAUDE.md,');
  console.log('                  settings, language rules, per-project editor files, git hooks)');
  console.log('  --no-global     With --local: skip the global layer');
  console.log('  --profile <p>   Install profile: minimal (agents+skills), standard (default), strict (all+git hooks)');
  console.log('  --persona <p>   Persona preset: backend-lead, frontend-lead, devops-eng, junior-dev');
  console.log('  --modules <list>  Install specific modules (e.g. core,agents,rules-typescript)');
  console.log('  --lang <list>   Explicitly select language rules (e.g. typescript, go,python)');
  console.log('  --editors <list> Install editor configs: cursor,windsurf,cline,roo,aider,augment,copilot,antigravity,codex,opencode (or "all")');
  console.log('                  Default with --local: auto-detect from existing project files');
  console.log('  --auto-detect   Detect project languages and install matching rule modules');
  console.log('  --language-skills <s>  detected (default): turn off <lang>-rules/<lang>-patterns skills for languages');
  console.log('                  no registered project uses (skillOverrides, reversible); all: keep every language skill on');
  console.log('  --opt-in-rules <list>  Enable opt-in registered rules (rag-mcp-legal-rules is opt-in by default);');
  console.log('                  stored per project with --local, globally otherwise; none clears');
  console.log('  --list, --dry-run  Dry-run: show what would be applied');
  console.log('\nOptions for create:');
  console.log('  skill <name> --template=<type>  Scaffold skill (types: linter, reviewer, generator, workflow, knowledge)');
  console.log('  --description "..."             Override default description');
  console.log('\nOptions for sync:');
  console.log('  --export              Export config snapshot as JSON to stdout');
  console.log('  --push                Push config to GitHub Gist (requires gh CLI)');
  console.log('  --pull [gist-id]      Pull config from Gist and apply');
  console.log('  --import <file|url>   Import config from local file or URL');
  console.log('\nOptions for reset:');
  console.log('  --local         Required. Wipe and recreate all project-local configs from scratch');
  console.log('\nOptions for remove-rule:');
  console.log('  <rule-name>     Name of rule to unregister (filename without .md)');
  console.log('  [target-dir]    Target dir containing .claude/CLAUDE.md (default: $HOME)');
  console.log('\nOptions for inject-hook:');
  console.log('  <hooks-file-or-url>  Path to JSON file or HTTPS URL with {"hooks": {"EventName": [...]}}');
  console.log('  [hook-name]          Override source name (default: filename/URL stem)');
  console.log('  [target-dir]         Target dir containing .claude/settings.json (default: $HOME)');
  console.log('\nOptions for remove-hook:');
  console.log('  <source-name>   Source tag to remove (also unregisters URL source if present)');
  console.log('  [target-dir]    Target dir containing .claude/settings.json (default: $HOME)');
  console.log('\nOptions for inject-mcp:');
  console.log('  <template-file-or-url>  Path to JSON file or HTTPS URL with {"mcpServers": {...}}');
  console.log('  [target-dir]            Target dir for .mcp.json + editor configs (default: $HOME)');
  console.log('  --name <name>           Override source name (default: filename/URL stem)');
  console.log('  --force                 Overwrite servers tagged with a different _source');
  console.log('\nOptions for remove-mcp:');
  console.log('  <source-name>   Source tag to remove (also unregisters URL source and cleans editor configs)');
  console.log('  [target-dir]    Target dir containing .mcp.json (default: $HOME)');
  console.log('\nOptions for add-rule:');
  console.log('  <rule-file>     Path to .md rule file or HTTPS URL to register globally');
  console.log('  [rule-name]     Override rule name (default: filename/URL stem without .md)');
  console.log('  --requires-mcp <servers>  MCP servers the rule needs (comma-separated; empty = none).');
  console.log('                  Rule files read by Antigravity, Gemini, Codex, Copilot or OpenCode get the rule');
  console.log('                  only when one of their readers has the server configured');
  console.log('  --opt-in        Emit the rule only where --opt-in-rules <name> enabled it (--no-opt-in reverts)');
  console.log('\nOptions for plugin:');
  console.log('  install <name>  Install a plugin pack (--editor claude|codex|all)');
  console.log('  install --all   Install all available plugin packs for selected editor(s)');
  console.log('  update <name>   Update a plugin pack (remove + reinstall)');
  console.log('  update --all    Update all installed plugin packs for selected editor(s)');
  console.log('  clean <name>    Prune old data (e.g. memory-pack --days 30)');
  console.log('  remove <name>   Remove a plugin pack');
  console.log('  remove --all    Remove all installed plugins');
  console.log('  list            Show available plugin packs with install status');
  console.log('  status          Show currently installed plugins with data stats');
  console.log('  --editor <list> Runtime target: claude, codex, cursor, gemini, or all (default: claude)');
  console.log('\nOptions for claude-app:');
  console.log('  export [--output FILE] [--no-custom-rules] [--verify]');
  console.log('                  Build a ZIP for Customize > Plugins and Cowork instructions');
  console.log('  verify          Run structural checks and the official Claude plugin validator');
  console.log('\nOptions for codex-plugin:');
  console.log('  export [--output FILE]  Build a deterministic native Codex plugin ZIP');
  console.log('  verify          Validate structure, schema, paths, hooks, and self-containment');
  console.log('                  Install/use through a local marketplace and /plugins in Codex CLI');
  console.log('                  Codex IDE does not support plugins');
  console.log('\nOptions for antigravity-plugin:');
  console.log('  export [output|--output FILE]  Build a deterministic Antigravity plugin ZIP');
  console.log('  verify <archive-or-dir>        Validate schema, paths, hooks, and self-containment');
  console.log('                  Install under .agents/plugins/<name>/ (workspace),');
  console.log('                  ~/.gemini/antigravity-cli/plugins/<name>/ (CLI), or');
  console.log('                  ~/.gemini/config/plugins/<name>/ (IDE/shared product)');
  console.log('\nOptions for mcp:');
  console.log('  list                          List available MCP templates');
  console.log('  editors                       List editors with native MCP config adapters');
  console.log('  show <name>                   Show template details');
  console.log('  add <name> [names..] [--target <path>]  Add servers to .mcp.json');
  console.log('  install --editor <name[,..]> [--scope project|global] [--target <path>] [names..]');
  console.log('                                Install templates into native editor MCP config');
  console.log('  remove <name> [--editor <name[,..]>] [--scope project|global] [--target <path>]');
  console.log('                                Remove from .mcp.json or native editor configs');
  console.log('\nOptions for doctor:');
  console.log('  --fix           Auto-repair detected issues');
  console.log('\nOptions for stats:');
  console.log('  --summary       Show aggregated product telemetry (usage coverage, top skills, unused catalog)');
  console.log('  --json          Emit raw stats, or machine-readable telemetry when combined with --summary');
  console.log('  --reset         Clear local usage stats');
  console.log('\nOptions for eject:');
  console.log('  [target-dir]    Target directory (default: current directory)');
  console.log('');
}

// ---------------------------------------------------------------------------
// Special-case command handlers
// Each receives the CLI args array and contains command-specific logic that
// cannot be expressed through the generic SCRIPT_COMMANDS dispatch table.
// ---------------------------------------------------------------------------

/**
 * Handle `ai-toolkit reset` -- requires --local, transforms args for install.sh.
 * @param {string[]} args
 */
function handleReset(args) {
  if (!args.includes('--local')) {
    console.error('Error: ai-toolkit reset requires --local flag');
    console.error('Usage: ai-toolkit reset --local');
    process.exit(1);
  }
  run(scriptPath('install.py'), ['--local', '--reset', ...args.filter(a => a !== '--local')]);
}

/**
 * Handle `ai-toolkit benchmark` -- branches on --my-config flag.
 * @param {string[]} args
 */
function handleBenchmark(args) {
  if (args.includes('--my-config')) {
    run(scriptPath('benchmark_config.py'), [TOOLKIT_DIR]);
  } else {
    run(scriptPath('benchmark_ecosystem.py'), args, { cwd: TOOLKIT_DIR });
  }
}

/**
 * Handle `ai-toolkit create` -- validates subcommand before dispatch.
 * @param {string[]} args
 */
function handleCreate(args) {
  if (args[0] === 'skill') {
    run(scriptPath('create_skill.py'), args.slice(1), { cwd: TOOLKIT_DIR });
  } else {
    console.error('Usage: ai-toolkit create skill <name> --template=<type>');
    console.error('Templates: linter, reviewer, generator, workflow, knowledge');
    process.exit(1);
  }
}

/**
 * Handle `ai-toolkit sync` -- validates that at least one flag is provided.
 * @param {string[]} args
 */
function handleSync(args) {
  if (args.length === 0) {
    console.error('Usage: ai-toolkit sync [--export|--push|--pull <gist-id>|--import <file>]');
    process.exit(1);
  }
  run(scriptPath('sync.py'), args);
}

/**
 * Handle `ai-toolkit remove-rule` -- validates rule name, resolves target dir.
 * @param {string[]} args
 */
function handleRemoveRule(args) {
  const ruleName = args[0];
  if (!ruleName) {
    console.error('Usage: ai-toolkit remove-rule <rule-name> [target-dir]');
    process.exit(1);
  }
  const targetDir = args[1] || process.env.HOME;
  run(scriptPath('remove_rule.py'), [ruleName, targetDir]);
  propagateGlobal('--rules');
}

/**
 * Handle `ai-toolkit add-rule` -- validates rule file/URL, resolves absolute path.
 * @param {string[]} args
 */
function handleAddRule(args) {
  const policyArgs = [];
  const positional = [];
  for (let i = 0; i < args.length; i++) {
    if (args[i] === '--opt-in' || args[i] === '--no-opt-in' || args[i].startsWith('--requires-mcp=')) {
      policyArgs.push(args[i]);
    } else if (args[i] === '--requires-mcp') {
      policyArgs.push(`--requires-mcp=${args[i + 1] ?? ''}`);
      i++;
    } else {
      positional.push(args[i]);
    }
  }
  const ruleFile = positional[0];
  if (!ruleFile) {
    console.error('Usage: ai-toolkit add-rule <rule-file-or-url> [rule-name] [--requires-mcp <servers>] [--opt-in]');
    process.exit(1);
  }
  // Pass URLs through directly (don't resolve as filesystem path)
  if (ruleFile.startsWith('http://')) {
    console.error('Error: only HTTPS URLs are supported. Use https:// for security.');
    process.exit(1);
  }
  const isUrl = ruleFile.startsWith('https://');
  const absRuleFile = isUrl ? ruleFile : path.resolve(CWD, ruleFile);
  const ruleName = positional[1];
  run(scriptPath('add_rule.py'), [...(ruleName ? [absRuleFile, ruleName] : [absRuleFile]), ...policyArgs]);
  propagateGlobal('--rules');
}

/**
 * Handle `ai-toolkit inject-hook` -- injects external hooks (file or URL) into settings.json.
 * @param {string[]} args
 */
function handleInjectHook(args) {
  const source = args[0];
  if (!source) {
    console.error('Usage: ai-toolkit inject-hook <hooks-file-or-url> [hook-name] [target-dir]');
    process.exit(1);
  }
  const isUrl = source.startsWith('https://') || source.startsWith('http://');
  // For URLs pass as-is; for files resolve to absolute path
  const resolvedSource = isUrl ? source : path.resolve(CWD, source);
  // Pass remaining args through — Python CLI handles positional parsing
  const remaining = args.slice(1);
  run(scriptPath('inject_hook_cli.py'), [resolvedSource, ...remaining]);
}

/**
 * Handle `ai-toolkit remove-hook` -- removes injected hooks by source name.
 * @param {string[]} args
 */
function handleRemoveHook(args) {
  const sourceName = args[0];
  if (!sourceName) {
    console.error('Usage: ai-toolkit remove-hook <hook-source-name> [target-dir]');
    process.exit(1);
  }
  const targetDir = args[1] || process.env.HOME;
  run(scriptPath('inject_hook_cli.py'), ['--remove', sourceName, targetDir]);
}

/**
 * Handle `ai-toolkit inject-mcp` -- injects external MCP template (file or URL) into .mcp.json
 * and propagates to all editor MCP configs.
 * @param {string[]} args
 */
function handleInjectMcp(args) {
  const source = args[0];
  if (!source) {
    console.error('Usage: ai-toolkit inject-mcp <template-file-or-url> [target-dir] [--name <name>] [--force]');
    process.exit(1);
  }
  const isUrl = source.startsWith('https://') || source.startsWith('http://');
  const resolvedSource = isUrl ? source : path.resolve(CWD, source);
  const remaining = args.slice(1);
  run(scriptPath('inject_mcp_cli.py'), [resolvedSource, ...remaining]);
}

/**
 * Handle `ai-toolkit remove-mcp` -- removes injected MCP servers by source name.
 * @param {string[]} args
 */
function handleRemoveMcp(args) {
  const sourceName = args[0];
  if (!sourceName) {
    console.error('Usage: ai-toolkit remove-mcp <template-source-name> [target-dir]');
    process.exit(1);
  }
  const targetDir = args[1] || process.env.HOME;
  run(scriptPath('inject_mcp_cli.py'), ['--remove', sourceName, targetDir]);
}

/**
 * Handle `ai-toolkit mcp` -- delegates to mcp_manager.py with subcommand.
 * @param {string[]} args
 */
function handleMcp(args) {
  if (args.length === 0) {
    console.error('Usage: ai-toolkit mcp <list|editors|show|add|install|remove> [args..]');
    process.exit(1);
  }
  run(scriptPath('mcp_manager.py'), args);
  // After `mcp add`, propagate to global editors
  if (args[0] === 'add') {
    propagateGlobal('--mcp');
  }
}

/**
 * Handle `ai-toolkit config <subcommand>` -- config inheritance management.
 * @param {string[]} args - Subcommand and its arguments
 */
function handleConfig(args) {
  if (args.length === 0) {
    args = ['--help'];
  }
  run(scriptPath('config_cli.py'), args);
}

/**
 * Handle `ai-toolkit generate-all` -- runs every generator plus llms-txt.
 * @param {string[]} _args - Unused, kept for signature consistency
 */
function handleGenerateAll(_args) {
  for (const [name, gen] of Object.entries(GENERATORS)) {
    // Skip codex-md and opencode-md — they render the global $CODEX_HOME and
    // ~/.config/opencode AGENTS.md sections, not a standalone project file.
    // The native Cline generator below emits both current and compatibility rules;
    // generating the retired single-file surface first would block that directory.
    if (name === 'codex-md' || name === 'opencode-md' || name === 'cline-rules') continue;
    writeGeneratorOutput(gen);
  }
  // Directory-based generators (multi-file output)
  run(scriptPath('generate_aider_conf.py'), [CWD]);
  run(scriptPath('generate_antigravity.py'), [CWD]);
  run(scriptPath('generate_antigravity_hooks.py'), [CWD]);
  run(scriptPath('generate_antigravity_agents.py'), [CWD]);
  run(scriptPath('generate_cursor_mdc.py'), [CWD]);
  run(scriptPath('generate_windsurf_rules.py'), [CWD]);
  run(scriptPath('generate_cline_rules.py'), [CWD]);
  run(scriptPath('generate_cline_hooks.py'), [CWD]);
  run(scriptPath('generate_roo_rules.py'), [CWD]);
  run(scriptPath('generate_augment_rules.py'), [CWD]);
  run(scriptPath('generate_codex_hooks.py'), [CWD]);
  run(scriptPath('generate_opencode_agents.py'), [CWD]);
  run(scriptPath('generate_opencode_commands.py'), [CWD]);
  run(scriptPath('generate_opencode_skills.py'), [CWD]);
  run(scriptPath('generate_opencode_plugin.py'), [CWD]);
  run(scriptPath('generate_opencode_json.py'), [CWD]);
  // Single-file generators
  const conventionsOut = runGenerator('generate_conventions.py');
  fs.writeFileSync(path.join(CWD, 'CONVENTIONS.md'), conventionsOut);
  console.log('Generated: CONVENTIONS.md');
  generateLlmsTxt();
  // Re-inject registered custom rules into .claude/CLAUDE.md (idempotent markers)
  const rulesDir = path.join(process.env.HOME, '.softspark', 'ai-toolkit', 'rules');
  if (fs.existsSync(rulesDir)) {
    const ruleFiles = fs.readdirSync(rulesDir).filter(f => f.endsWith('.md')).sort();
    for (const rf of ruleFiles) {
      run(scriptPath('inject_rule_cli.py'), [path.join(rulesDir, rf), CWD]);
    }
  }
}

/**
 * Handle `ai-toolkit status` -- shows installed modules from state.json.
 * @param {string[]} _args
 */
function handleStatus(_args) {
  run(scriptPath('install.py'), ['--status']);
}

/**
 * Handle `ai-toolkit update` -- re-runs install with saved state.
 * Reads state.json to find previously installed modules and profile,
 * then re-runs install.py with those flags to perform an incremental update.
 * @param {string[]} args
 */
function handleUpdate(args) {
  const isLocal = args.includes('--local');
  const isDryRun = args.includes('--dry-run') || args.includes('--list');
  let statePath = path.join(process.env.HOME, '.softspark', 'ai-toolkit', 'state.json');
  // Fallback to legacy path for first run after upgrade (before migration runs)
  if (!fs.existsSync(statePath)) {
    const legacyState = path.join(process.env.HOME, '.ai-toolkit', 'state.json');
    if (fs.existsSync(legacyState)) statePath = legacyState;
  }
  let stateArgs = [];

  if (fs.existsSync(statePath)) {
    try {
      const state = JSON.parse(fs.readFileSync(statePath, 'utf8'));
      const modules = state.installed_modules;
      const profile = state.profile;

      // Pass the recorded profile and modules to install.py. The profile also
      // gates editor surfaces and is recorded again, so it must travel with the
      // modules; without it an update reset `full` or `minimal` to `standard`.
      if (profile) {
        stateArgs.push('--profile', profile);
      }
      if (Array.isArray(modules) && modules.length > 0) {
        stateArgs.push('--modules', modules.join(','));
      }
    } catch (_err) {
      // State file is corrupt or unreadable -- fall through to plain install
    }
  }

  // User-provided args override state-derived args
  run(scriptPath('install.py'), [...stateArgs, ...args]);

  // Installed plugin packs live under ~/.softspark/ai-toolkit and are global,
  // so --local (project-local config only) leaves them alone. The wiring is
  // generic: plugin.py decides per pack whether anything changed and stays
  // silent when nothing has, so this adds no noise for the common case.
  if (!isLocal) {
    const pluginArgs = ['update', '--editor', 'all', '--all'];
    if (isDryRun) pluginArgs.push('--dry-run');
    try {
      run(scriptPath('plugin.py'), pluginArgs);
    } catch (_err) {
      // A pack update never fails the core update that already succeeded.
      console.warn('WARN: plugin pack update skipped');
    }
  }

  // After global update (not --local), propagate to all registered projects
  if (!isLocal && !isDryRun) {
    const registryPath = path.join(process.env.HOME, '.softspark', 'ai-toolkit', 'projects.json');
    if (fs.existsSync(registryPath)) {
      try {
        const registry = JSON.parse(fs.readFileSync(registryPath, 'utf8'));
        const projects = registry.projects || [];
        if (projects.length > 0) {
          console.log('');
          console.log('## Updating registered projects');
          console.log('');
          // Pass project-relevant overrides through. In particular, an
          // explicit `--editors all` must override each project's saved editor
          // subset during this propagation run.
          const passthrough = [];
          for (let i = 0; i < args.length; i += 1) {
            const arg = args[i];
            if (arg.startsWith('--skip') || arg === '--refresh-base' || arg.startsWith('--editors=') || arg.startsWith('--profile=')) {
              passthrough.push(arg);
            } else if ((arg === '--editors' || arg === '--profile') && args[i + 1]) {
              passthrough.push(arg, args[i + 1]);
              i += 1;
            }
          }
          run(scriptPath('update_projects.py'), passthrough);
        }
      } catch (_err) {
        // Registry corrupt -- skip project updates
      }
    }
  }
}

/**
 * Handle `ai-toolkit private-names [check|install|remove]` -- the check itself
 * keeps its exit codes, 3 (NOT CHECKED) included.
 * @param {string[]} args
 */
function handlePrivateNames(args) {
  const flags = { install: '--private-names', remove: '--remove-private-names' };
  if (flags[args[0]]) {
    run(scriptPath('install_git_hooks.py'), [flags[args[0]], ...args.slice(1)]);
    return;
  }
  run(scriptPath('check_private_names.py'), args[0] === 'check' ? args.slice(1) : args);
}

/** @type {Record<string, (args: string[]) => void>} */
const SPECIAL_HANDLERS = {
  'status':       handleStatus,
  'update':       handleUpdate,
  'reset':        handleReset,
  'benchmark':    handleBenchmark,
  'create':       handleCreate,
  'sync':         handleSync,
  'mcp':          handleMcp,
  'config':       handleConfig,
  'private-names': handlePrivateNames,
  'projects':     (args) => run(scriptPath('projects_cli.py'), args),
  'plugin':       (args) => run(scriptPath('plugin.py'), args),
  'remove-rule':  handleRemoveRule,
  'add-rule':     handleAddRule,
  'inject-hook':  handleInjectHook,
  'remove-hook':  handleRemoveHook,
  'inject-mcp':   handleInjectMcp,
  'remove-mcp':   handleRemoveMcp,
  'llms-txt':     (_args) => generateLlmsTxt(),
  'antigravity-rules': (_args) => run(scriptPath('generate_antigravity.py'), [CWD]),
  'aider-conf': (_args) => run(scriptPath('generate_aider_conf.py'), [CWD]),
  'cursor-mdc':   (_args) => run(scriptPath('generate_cursor_mdc.py'), [CWD]),
  'windsurf-dir-rules': (_args) => run(scriptPath('generate_windsurf_rules.py'), [CWD]),
  'cline-dir-rules': (_args) => run(scriptPath('generate_cline_rules.py'), [CWD]),
  'cline-hooks': (_args) => run(scriptPath('generate_cline_hooks.py'), [CWD]),
  'roo-dir-rules': (_args) => run(scriptPath('generate_roo_rules.py'), [CWD]),
  'conventions-md': (_args) => { const out = runGenerator('generate_conventions.py'); fs.writeFileSync(path.join(CWD, 'CONVENTIONS.md'), out); console.log('Generated: CONVENTIONS.md'); },
  'augment-dir-rules': (_args) => run(scriptPath('generate_augment_rules.py'), [CWD]),
  'codex-hooks': (_args) => run(scriptPath('generate_codex_hooks.py'), [CWD]),
  'opencode-agents': (_args) => run(scriptPath('generate_opencode_agents.py'), [CWD]),
  'opencode-commands': (_args) => run(scriptPath('generate_opencode_commands.py'), [CWD]),
  'opencode-skills': (_args) => run(scriptPath('generate_opencode_skills.py'), [CWD]),
  'opencode-plugin': (_args) => run(scriptPath('generate_opencode_plugin.py'), [CWD]),
  'opencode-json': (_args) => run(scriptPath('generate_opencode_json.py'), [CWD]),
  'generate-all': handleGenerateAll,
};

// ---------------------------------------------------------------------------
// Main dispatch
// ---------------------------------------------------------------------------

const [,, command, ...args] = process.argv;

if (!command || command === 'help' || command === '--help' || command === '-h') {
  showHelp();
} else if (command === '--version' || command === '-v' || command === 'version') {
  console.log(require('../package.json').version);
} else if (SPECIAL_HANDLERS[command]) {
  SPECIAL_HANDLERS[command](args);
} else if (SCRIPT_COMMANDS[command]) {
  runScript(command, args);
} else if (GENERATORS[command]) {
  writeGeneratorOutput(GENERATORS[command]);
} else {
  console.error(`Unknown command: ${command}`);
  showHelp();
  process.exit(1);
}
