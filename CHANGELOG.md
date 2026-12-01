# Changelog

## Unreleased — English interface and GitHub installation

- English default README, documentation, menu prompts, diagnostics and integration logs.
- Separate Dutch README with links to the English documentation.
- English color labels and preview input, preserving existing schema-1 configuration keys.
- Direct GitHub installation and update instructions, with authenticated private-repository
  access and a separate public route for a future public release.
- Documented successful initial GitHub CI and remaining hardware acceptance gaps.

## 3.1.0 — release candidate

- Imported the actual FINAL V3.1 proxy/auth watchdog and removed personal settings.
- Added validated configuration, setup menu, diagnostics and preview recovery.
- Isolated Linux services, pinned official release downloads, update and rollback.
- Ownership-aware uninstall preserves settings and files when stopping services fails.
- Added regression tests, CI, reversible legacy migration and protected media import.
- Fixed missing official WLED manifest and original executable asset naming after Pi testing.
- Basic Pi board/takeout/boot/shutdown behavior confirmed; see docs/TESTING.md for limits.
- No native Windows support.
