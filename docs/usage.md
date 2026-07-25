# Usage

## First use with the TUI

Create a Personal Access Token on the [official Supabase token page](https://supabase.com/dashboard/account/tokens). Do not put the PAT in commands, files, logs, or reports.

Open the interactive interface:

```bash
supa.cc
```

The home keeps only the compact brand banner, account count, active-account state, and the four useful actions: Add, Switch, Remove, and Exit. Switch and Remove present the account list when needed, avoiding a separate list-only screen. Arrow-key navigation and the existing green visual identity are preserved; smaller terminals receive the compact banner automatically.

During an interactive session, the banner and application title stay fixed. Menus, forms, account state, and feedback messages reuse the same area below that frame, so navigating back to the home does not append another interface to the terminal. Exiting leaves one final Supa.cc frame with the goodbye message.

1. Choose **Add account**, enter a local name, and provide the PAT in the hidden prompt. The name must contain 1 to 50 ASCII letters, numbers, underscores, or hyphens (`[a-zA-Z0-9_-]{1,50}`).
2. Choose **Switch active account** and select the registered account.
3. Verify the activated session:

```bash
supabase projects list
```

Activation validates the PAT, asks the Supabase CLI to synchronize the official `supabase` profile, removes the PAT from the verification environment, and confirms that the CLI can recover its own persisted session. Only then does Supa.cc record the active account. Supa.cc treats the CLI credential format and identifiers as private implementation details. If activation fails, follow [Troubleshooting](troubleshooting.md); see [Security](security.md) for guarantees and limits.

## Use through a coding agent

Install the [portable Supa.cc skill](agent-skill.md) to operate the CLI through OpenCode, Claude Code, Codex, or Cursor. After discovery, ask in natural language, for example:

- “List my Supa.cc accounts.”
- “Switch Supa.cc to the work account.”
- “Check whether Supa.cc is installed correctly.”
- “Run `supabase projects list` with the active account.”
- “Run `supabase projects list` with the work account.”

The agent selects deterministic subcommands, checks exit status, and asks for missing account names rather than inventing them. For a specific account it prefers `supa.cc run --account <name> -- <arguments>`, which does not disturb the active account or the shared CLI session. Account creation and orphaned-alias reauthorization still require the user to enter the PAT in Supa.cc's hidden prompt. Never paste a PAT into agent chat.

## Workflows

### Manage accounts

```bash
supa.cc add <name>
supa.cc list
supa.cc switch <name>
supa.cc remove <name>
supa.cc remove <name> --yes
```

`add` requests the PAT in a hidden prompt and validates it before storing it. `list` shows names only and never opens the credential store. If a listed alias has lost its PAT, `switch` explains that the credential was removed, requests a replacement in a hidden prompt, validates it, and continues without requiring the alias to be recreated. `remove` asks for confirmation except with `--yes`; removing the active account also ends its associated official session.

To intentionally remove every known Supa.cc PAT and all Supa.cc local state:

```bash
supa.cc reset --all
supa.cc reset --all --yes
```

The first form confirms interactively. The command does not change projects, databases, project configuration, or remote resources. Uninstalling the package does not remove credentials automatically.

### Use the active account

After `switch`, use the Supabase CLI normally. For an optional isolated execution without changing arguments:

```bash
supa.cc run -- projects list
```

### Use an explicit account without switching

Run a Supabase CLI command with any registered account — including several accounts in parallel — without changing the active account or the machine-global Supabase CLI session:

```bash
supa.cc run --account <name> -- projects list
```

The `--account` option belongs to Supa.cc and must appear before the `--` separator; everything after `--` is forwarded to the Supabase CLI unchanged. This account-scoped mode pins the official `supabase` profile and refuses `login`, `logout`, `--profile` forwarding, and unrecognized global flags, because those would change shared session state. The PAT of the selected account reaches the CLI only through the child environment, where it takes precedence over the persisted session. The active account, `state.json`, and the persisted Supabase CLI session remain untouched; use `supa.cc switch <name>` when you intentionally want to change them. Without `--account`, `run` keeps its legacy behavior with the active account.

A project can record its preferred alias as non-secret agent guidance (for example, in its `AGENTS.md`); the portable skill explains the exact wording and confirmation rules. The alias is not a secret, but it is versioned metadata, so the agent asks before writing a concrete value.

### Diagnose

```bash
supa.cc doctor
supa.cc doctor --json
supa.cc doctor --installation-check
supa.cc doctor --installation-check --json
supa.cc doctor --account <name> --live
```

The first two commands are non-live and do not open a token or native credential store. Their standard human and JSON output omits the account name and sanitizes local paths. The explicit installation check validates only installation dependencies: the supported environment, Supabase CLI compatibility, a writable Supabase CLI operational directory (`SUPABASE_HOME` or its default), and one isolated native credential-store probe. The probe uses random identifiers and does not read an account or PAT. This mode does not load, create, migrate, validate, or recover account state; account, index, and activation fields outside its scope are reported as `not_checked` or **not checked**. Its `supabase_cli` object adds `minimum_version` and `compatibility` (`compatible`, `missing`, `incompatible`, `blocked`, or `not_checked`). It cannot be combined with `--live` or `--account`. `--live` requires `--account` and authorizes reading and online validation of the selected credential.

`sync_pending` belongs to the normal `doctor` consistency diagnostics, not the installation check. Recover it by rerunning the appropriate mutating Supa.cc account command, such as `switch` or `remove`; never edit the state document or native credentials manually. Follow the exact [platform remediation](troubleshooting.md) reported for other failures.

## Commands

| Command | Purpose |
| --- | --- |
| `supa.cc` | Open the TUI |
| `supa.cc add <name>` | Add or update an account |
| `supa.cc list` | List registered names |
| `supa.cc switch <name>` | Validate and activate an account |
| `supa.cc remove <name> [--yes]` | Remove an account |
| `supa.cc reset --all [--yes]` | Intentionally clear all Supa.cc accounts, PATs, and local state |
| `supa.cc run -- <arguments>` | Run the Supabase CLI with the active account |
| `supa.cc run --account <name> -- <arguments>` | Run the Supabase CLI with an explicit account, without changing the active account or the native session |
| `supa.cc doctor [--json]` | Generate a local non-live diagnostic |
| `supa.cc doctor --installation-check [--json]` | Validate supported-environment, CLI-compatibility, and native credential-store installation dependencies without reading account state |
| `supa.cc doctor --account <name> --live` | Authorize an authenticated diagnostic |
| `supa.cc --version` | Show the version and sanitized installation channel |
| `supa.cc version` | Show the installed version, installation channel, and deterministic official update guidance, without network access |

Installation, upgrades, and uninstallation are covered in the [installation guide](installation.md).
