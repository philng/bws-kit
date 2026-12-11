# Working on this repo

- **The repo is public.** Never commit anything secret or identifying: access
  tokens, project or organization IDs, secret values, host or network names,
  email addresses. Use placeholders like `<project>` in examples.
  `scripts/check_public_safe.py` is the guard; extend it rather than weaken it.
- `mise run check` must pass (public-safety guard, lint, offline tests). Tests
  never talk to Bitwarden: `tests/fakebin/bws` stands in for it.
- bws-kit is one Python file with no dependencies beyond the standard library
  (Python 3.9+), so hosts install it without pip.
- Never print a secret value, except from `get` and `gen`, which exist to be
  piped. `ensure` never overwrites an existing secret.
- Releases: bump `VERSION` in `bws-kit`, update the README's install line and
  CHANGELOG, then the owner pushes the tag `vX.Y.Z`. Consumers pin a version
  and the archive's SHA-256, so never move a tag.
- CI stays least-privilege: `permissions: contents: read` (only the release
  job may write), no secrets, third-party actions pinned to full commit SHAs.
