# Source release privacy

This source copy was assembled from an explicit list of application, migration, frontend and synthetic test files. The working application directory was not copied wholesale.

Included:

- Generic source code, generic branding and newly created vector artwork.
- Schema migrations that create structure, without populated transaction tables.
- Tests with synthetic values and a generator for clearly labeled demo transactions.
- A dependency lockfile using the public npm registry.

Excluded:

- Databases, SQLite journals, uploads, transaction spreadsheets, exports and backups.
- Logs, access history, browser state, screenshots, photographs and private documents.
- Environment secrets, credential stores, certificates and private keys.
- Original project branding, company names and internal domains checked by a private local denylist.
- Legacy database migration utilities and original workflow/specification documents.
- Python environments, dependency folders, compiled output, installers and delivery archives.
- Existing Git history, remote configuration, author metadata and file extended attributes.

The local private denylist is not part of this repository or its scan report. The scan reports findings using relative paths and categories only. It cannot identify every possible sensitive value you might introduce later.

Before each future commit:

1. Run `python scripts/privacy_check.py`, adding your externally held private denylist if needed.
2. Run `git status --short` and `git diff --cached --stat`.
3. Review `git diff --cached`, including filenames, comments, examples and configuration.
4. Keep all demonstrations synthetic. Do not force-add ignored runtime files.
5. Avoid adding operational screenshots, old databases, generated reports or original work documents.

If uploading in the GitHub web interface, select the contents of this sanitized source folder only. It is not necessary to upload local runtime environments or generated examples. A new repository starts without old commit history.
