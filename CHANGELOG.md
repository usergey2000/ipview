# Changelog

All notable changes to this project are documented here.

## 2026-12-13

### Added

- `system_shield.sh`: command-line options for the previously hardcoded
  settings — `-d IPBKPDIR` (backup directory), `-e EMAIL`,
  `-t THRESHOLD`, `-i IPTABLES_FILE`, `-h` (help). Environment variables
  `IPBKPDIR`, `EMAIL`, `ATTEMPT_THRH`, `IPTABLES` are honored when the
  matching flag is not given (flag > environment > default).
  Added threshold validation and a root check. Script remains
  **uncommitted** (contains host-specific PII — see CLAUDE.md).
- `.gitignore`: `system_shield.sh` is ignored to enforce the never-commit
  rule (host-specific PII).
- README.md: new `system_shield.sh` section — workflow, usage, options
  table, environment overrides, OS/package/tool dependencies.
- CLAUDE.md: `system_shield.sh` documented in the project structure and in a
  new "Companion script" section (options, dependencies, never-commit rule).
- This `CHANGELOG.md` and `TOKEN_LOG.md` (required by project rules).

### Fixed

- CLAUDE.md: stale project-structure reference `ipt.log` → `ipt-example.log`;
  added `logdir` symlink entry.
