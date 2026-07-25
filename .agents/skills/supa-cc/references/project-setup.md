# Project setup for Supa.cc

Apply this reference only when the user explicitly asks to document or configure Supa.cc usage for the current project. Never apply it implicitly.

## Preferred account declaration

A project may declare a preferred Supa.cc account alias as non-secret agent guidance. Resolution precedence:

1. An alias explicitly provided by the user in the current conversation.
2. The alias declared in the project instructions.
3. `supa.cc list` followed by asking the user.
4. Never infer or invent an alias.

The declaration never authorizes `add`, `switch`, `remove`, `reset`, or any destructive Supabase command by itself, and it never contains a PAT, an environment variable assignment, or a credential-store reference. Verify a declared alias with `supa.cc list` before use; when it is missing, report and ask — never create it automatically.

## Updating AGENTS.md

When the user asks to configure the project, update only the canonical section of the repository's `AGENTS.md`:

1. Read `AGENTS.md`. If it does not exist, ask before creating it.
2. Locate the `## Supabase CLI (Supa.cc)` section.
   - Present: replace only that section's content, keeping the rest of the file byte-for-byte identical.
   - Absent: append the section at the end, following the file's existing formatting conventions (heading levels, lists, tables, code fences).
3. Resolve the alias through the precedence above. Before writing a concrete alias into a versioned file, confirm with the user; without confirmation, keep the `<alias>` placeholder for manual completion.
4. Report what changed. Never commit the change automatically, never write a PAT, absolute local path, email address, or username, and never touch any other section or document.

Canonical section template:

```markdown
## Supabase CLI (Supa.cc)

Preferred Supa.cc account alias for this project: `<alias>`

- Run the Supabase CLI with the project account: `supa.cc run --account <alias> -- <arguments>`.
- The `--account` option belongs to Supa.cc and precedes the `--` separator; everything after `--` is forwarded unchanged.
- Legacy fallback, only when the user explicitly asks to change the global session: `supa.cc switch <alias>`, then `supa.cc run -- <arguments>`.
- Never set `SUPABASE_ACCESS_TOKEN`, never ask for a PAT in chat, and never inspect credential stores or state files.
- If the alias is not registered, run `supa.cc list` and ask the user; never invent or auto-create it.
- Confirm explicitly before any destructive Supabase command.
```

## After setup

Use `supa.cc run --account <alias> -- <arguments>` for project commands. Account-scoped runs do not change the active account or the machine-global Supabase CLI session, so concurrent agents and shells keep working.
