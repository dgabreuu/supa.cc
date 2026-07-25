# Changelog

All notable changes to this project will be documented in this file.
The format follows Keep a Changelog in a simplified form.

## [Unreleased]

## [0.6.0] - 2026-07-25

### Added

- `supa.cc run --account <name> -- <arguments>` runs the Supabase CLI with an explicit registered account without changing the active account or the machine-global CLI session. The account-scoped mode pins the official `supabase` profile, rejects `login`, `logout`, forwarded `--profile`, and unrecognized global flags, never prompts for a PAT, and takes no mutation lock, so concurrent runs with different accounts are safe. `supa.cc run -- <arguments>` keeps its legacy behavior with the active account.
- The portable `supa-cc` skill documents account-scoped execution and an explicit, confirmation-gated procedure for recording a project's preferred account alias in the canonical `## Supabase CLI (Supa.cc)` section of its `AGENTS.md`.

## [0.5.7] - 2026-07-19

### Fixed

- `supa.cc doctor --installation-check` now validates only installation dependencies and reports account, index, and activation fields outside that scope as not checked, so installers no longer treat unrelated local-state diagnostics as installation failures.

## [0.5.6] - 2026-07-19

### Fixed

- The POSIX bootstrap now recognizes supported Linux derivative families through ordered `ID_LIKE` compatibility metadata without interpreting a derivative's version as its parent distribution's version.

## [0.5.5] - 2026-07-17

### Added

- Portable `supa-cc` coding-agent skill with deterministic CLI command selection, credential safety rules, result interpretation, and installation guidance for OpenCode, Claude Code, Codex, and Cursor.

## [0.5.4] - 2026-07-17

### Fixed

- Corrected the published package metadata and immutable bootstrap references so PyPI, source archives, and installation guidance all resolve to the same release.

## [0.5.3] - 2026-07-17

### Fixed

- The TUI resolves semantic loading styles before passing output to Questionary, so switching the active account reaches activation consistently on every supported platform and unexpected switch failures retain safe operation context.

## [0.5.2] - 2026-07-15

### Fixed

- PowerShell bootstrap runs now return success after a completed dry-run or installation instead of leaking a non-zero native command status.

## [0.5.1] - 2026-07-15

### Added

- Cross-platform bootstrap installers for macOS, Linux, and Windows with dependency detection, checksum verification, PATH setup, and a final installation check.
- Explicit `supa.cc doctor --installation-check` diagnostics for Supabase CLI compatibility and native credential-store availability.

### Changed

- Installation guidance now detects conflicting channels, reports blocked requirements, and keeps stable Homebrew and pipx flows separate.

## [0.5.0] - 2026-07-15

### Changed

- Account state and transaction handling now use one versioned, secret-free state document with atomic migration and recovery metadata.
- Native Supabase session synchronization now relies on the official CLI profile and verifies the persisted session without retaining the PAT in the child environment.
- Account, session, credential, process, and platform boundaries were reorganized to keep authentication results typed and sanitized across the CLI and TUI.

### Security

- Internal subprocesses remove inherited token and profile overrides, block the plaintext access-token fallback, and keep CLI credential identifiers opaque.
- macOS Keychain routing and Homebrew executable trust checks are explicit; Windows CLI subprocesses are contained in a kill-on-close Job Object.

### Fixed

- Interrupted account additions, replacements, switches, removals, and legacy migrations now recover without advertising an unverified active account.
- Uninstall guidance now distinguishes package removal from intentional native credential and state cleanup.

[0.5.0]: https://github.com/dgabreuu/supa.cc/compare/v0.4.2...v0.5.0
[0.5.1]: https://github.com/dgabreuu/supa.cc/compare/v0.5.0...v0.5.1
[0.5.2]: https://github.com/dgabreuu/supa.cc/compare/v0.5.1...v0.5.2
[0.5.3]: https://github.com/dgabreuu/supa.cc/compare/v0.5.2...v0.5.3
[0.5.4]: https://github.com/dgabreuu/supa.cc/compare/v0.5.3...v0.5.4
[0.5.5]: https://github.com/dgabreuu/supa.cc/compare/v0.5.4...v0.5.5
[0.5.6]: https://github.com/dgabreuu/supa.cc/compare/v0.5.5...v0.5.6
[0.5.7]: https://github.com/dgabreuu/supa.cc/compare/v0.5.6...v0.5.7
[0.6.0]: https://github.com/dgabreuu/supa.cc/compare/v0.5.7...v0.6.0
[Unreleased]: https://github.com/dgabreuu/supa.cc/compare/v0.6.0...HEAD

## [0.4.2] - 2026-07-14

### Fixed

- Interactive sessions keep the Supa.cc banner and title fixed while replacing only the dynamic content below them.
- Completed Questionary prompts are erased so returning to the home screen does not append stale interface content to the terminal.

[0.4.2]: https://github.com/dgabreuu/supa.cc/compare/v0.4.1...v0.4.2

## [0.4.1] - 2026-07-14

### Fixed

- Homebrew installation now uses fully qualified names for the Supabase CLI dependency and Supa.cc so Homebrew trusts only the selected formulae, without requiring trust for either entire tap.
- Installation, upgrade, diagnostics, troubleshooting, release maintenance, and macOS validation now use the same trust-aware Homebrew flow.

[0.4.1]: https://github.com/dgabreuu/supa.cc/compare/v0.4.0...v0.4.1

## [0.4.0] - 2026-07-13

### Changed

- The minimum supported runtime is now Python 3.11.
- `doctor --json` represents `active_account` with `selected` and `indexed` booleans, sanitizes local paths, and includes `path_relation` for executable paths.
- `supa.cc version` is deterministic and no longer contacts the Git remote.
- The TUI keeps Questionary, arrow navigation, the banner, and the `#00D388` identity while using a shorter home with Add, Switch, Remove, and Exit. The redundant list-only action and Rich spinner were removed.
- Runtime dependencies are now Click, Questionary, and keyring; removing Rich also removes Markdown-It, mdurl, and Pygments from new installations.
- Account, session, and token policy code is grouped by feature while compatibility facades preserve existing internal import paths.

### Performance

- Streaming PAT redaction copies ordinary output in slices and preserves candidate state across chunks.
- Account mutations reuse a completed Supabase CLI preflight instead of spawning the same validation twice.
- TUI, installer, integration, and keyring imports are deferred until their handlers need them, reducing `--help` startup work.
- PyPI sdists exclude tests, screenshots, scripts, and packaging formulae.

### Security

- Account representations never include PATs, and unit tests isolate all user-state directories and native-storage access.
- Standard diagnostics omit account names and identifying local paths.
- Linux uses descriptor-bound CLI execution; macOS uses a validated path with an open handle, trusted ancestors, and immediate identity revalidation; Windows keeps its path/descriptor identity checks without unsupported ACL claims.
- CI and release gates scan tracked files, full reachable history, pytest metadata, wheel, and sdist without echoing matches.
- GitHub Actions are pinned by commit, checkout credentials are not persisted, container images are pinned by digest, and dependency auditing has no Python 3.9 exceptions.

[0.4.0]: https://github.com/dgabreuu/supa.cc/compare/v0.3.0...v0.4.0

## [0.3.0] - 2026-07-12

### Added

- Support for Debian/Ubuntu, Arch Linux, and Fedora with Secret Service, plus Windows Credential Manager support.
- Safe diagnostics with `doctor`, JSON output, and explicit authenticated validation through `--account <name> --live`.
- Native session synchronization for the official `supabase` profile when activating or removing the active account.

### Changed

- Account switching now verifies the Supabase CLI's effective native session and maintains coordination state without secrets.
- Credential storage and state paths are now selected according to macOS, Linux, or Windows.

### Security

- Credential backends are restricted to Keychain, Secret Service, or `WinVaultKeyring`, with no plaintext fallback.
- On macOS and Linux, the Supabase CLI executable is validated by type, executability, ownership, and modes; on Windows, regular-file and path identity checks avoid unsupported ACL or POSIX-mode claims.
- The native credential and recovery operations are verified before sensitive changes complete.
- Locks and recovery metadata make session updates resilient to interruptions between stages.

### Migration from 0.2.0

- On macOS, 0.3.0 preserves the `supa.cc.supabase.accounts.v2` credential service and `~/.config/supa.cc/accounts.json` index used by 0.2.0.
- Linux and Windows are new channels in 0.3.0 and therefore have no 0.2.0 state to migrate on those systems.

[0.3.0]: https://github.com/dgabreuu/supa.cc/compare/v0.2.0...v0.3.0
