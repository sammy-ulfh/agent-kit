# JavaScript: the package manager

Only for a project that uses JavaScript, or will use it. Versions and defaults change: read the current official docs
before you recommend anything, and say what you could not confirm.

**New project.** Recommend only pnpm, in a current version, with the reason. The user decides. By default it does not run
the install scripts of dependencies, waits one day before it accepts a new version, and refuses indirect dependencies
that come from Git or a URL ([pnpm docs](https://pnpm.io/supply-chain-security)).

**Existing project.** Keep its manager. During the installation of the kit, never migrate or upgrade it.
- npm older than 12: recommend npm 12 with `min-release-age=7` in `.npmrc` (days; without it there is no wait), or a
  migration to pnpm. Either one is its own issue, later: add it to the open questions, so that `/plan-issues` finds it.
- Bun, if the project uses it as its runtime, and a current Yarn: keep them, without proposing a change.

**Say it if you recommend a change:** another manager does not fix a vulnerable package, because the registry is the same.
For that: `secure-change`, `references/dependencies.md`.

**More than one lockfile in a folder**
1. Look at what the project really uses: `packageManager` and the scripts in `package.json`, CI, the deployment
   (Dockerfile, hosting config), the README, and the lockfile that changed last
   (`git log -1 --format=%cs -- <lockfile>`).
2. Show what you found and **ask which one is used**, also when everything points to one.
3. You never delete a lockfile. Give the person the exact command for the others, with its folder, such as
   `cd <folder> && git rm yarn.lock`, and wait.

**The same manager and version locally and in CI**
- Its version is in `packageManager`, in `package.json`. If it is missing, propose it with the version that the project uses.
- CI must use that version. GitHub's runners and `actions/setup-node` bring the npm of their Node version: for another
  version or manager, propose its setup step too.
- `install` uses the lockfile and never changes it: `npm ci`, `pnpm install --frozen-lockfile`,
  `yarn install --immutable` (Yarn 1: `--frozen-lockfile`) or `bun install --frozen-lockfile`. A folder with its own
  lockfile needs its own command.
