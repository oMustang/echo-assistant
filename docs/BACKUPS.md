# Saving Echo

The private repository is https://github.com/oMustang/echo-assistant . Code, tests, plans and reviewed reports belong in Git. Private chats, the saved personality/preferences, recordings, voices/models, runtime credentials and raw benchmark bundles stay local.

Run `./scripts/save "Describe the change"` to create a private local backup, stage source changes, check for known private paths/credential formats, commit and push. Run `./scripts/backup` for a backup without a commit. Neither command restarts Echo or changes the model. The source checks are a useful guard, not a complete secret detector.

Local backups live under ignored `local-backups/`, with owner-only permissions. Each contains a Git bundle, current non-ignored source archive, consistent SQLite snapshot when present, local service configuration and a hash manifest. They include private data and must not be uploaded wholesale. Actual model/voice weight caches are preserved in their existing locations, not duplicated.

The original source baseline is tagged `backup/pre-search-memory`. The pre-edit files and database snapshot also live under ignored `patch-backups/search-memory-20261110-134353/`. Prefer reverting the relevant Git commits to roll back code. Restoring a database is a separate operation: stop Echo, preserve current data, restore the selected SQLite snapshot and avoid stale WAL/SHM files. Code rollback does not require reverting chats.

A verified GitHub CLI is stored in ignored `.tools/`, with local authentication configured for this repository. If GitHub access expires, authenticate again; no credentials are embedded in tracked scripts or the remote URL. Pushes never include local backups or raw benchmark data.
