# A dependency with a known vulnerability

In this order. Take the next option only when the one before is not possible, and say why in the PR.

1. **Compatible fix.** Update inside the range that the project already accepts, with the package manager and without
   `--force`: `npm audit fix`, `npm update <package>`. `--force` can install a major version, or an older one.
   If the manifest has an exact version, `npm audit fix` only offers `--force`: install the fixed version of the same
   major yourself, `npm install <package>@<version>`.
2. **Upgrade, never downgrade.** If the fix is in a later major version, upgrade the direct dependency that brings the
   vulnerable one: read its migration notes and run the tests. An older version that the advisory does not list can
   have other problems, and it stops receiving fixes. A large upgrade is its own issue.
3. **Override.** If the direct dependency has no fixed version yet, force only the indirect one: `overrides` (npm, Bun),
   `resolutions` (Yarn), or `overrides` in the settings of pnpm. Write in the PR and in `AGENTS.project.md` which advisory it is for, and **the
   condition to remove it**: "remove when `<direct dependency>` uses `<package>` `<version>` or later".
4. **Exception, the last option.** Only a person adds one, in `[[scanners.exceptions]]`: one advisory, one file, the
   reason why it does not affect the project, and an end date. Never one for a whole package or for "what was already
   there": that would hide the next vulnerability.

Never edit, delete or move a lockfile by hand, and never delete it to "start clean": that changes every version at
once. If it must go, a person does it.
