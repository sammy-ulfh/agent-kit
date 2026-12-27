#!/usr/bin/env python3
"""PreToolUse guard for agent-kit (Claude Code; Codex and Antigravity unverified).

Blocks shell commands, file edits, file reads and MCP calls that break the rules in
AGENTS.md, and asks a human before destructive-but-legitimate operations. Every value
(branches, team key, paths, commands) comes from `.agent-kit/config.toml`.

How a shell command is judged:
  * `shell.py` splits it into simple commands; every one of them is checked, also inside
    subshells, loops, `$(...)`, `bash -c` and a heredoc that a shell runs.
  * Pushing, opening a pull request and merging follow an allow list. The guard looks at the
    branch and the verification before the command starts, so these must run on their own.
  * Every other command is allowed unless a rule below recognises a problem.
Known limits: docs/agent-process.md, "What the guard cannot see".

Any internal error FAILS CLOSED: the action is blocked with a message that says why.

Usage (wired by scripts/agent-setup.sh):
    python3 .agent-kit/hooks/pre_tool_guard.py --agent {claude,codex,antigravity} < payload.json
"""
from __future__ import annotations

import fnmatch
import glob
import os
import re
import shlex
import sys
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hooklib  # noqa: E402
import kitconfig  # noqa: E402
import shell  # noqa: E402

SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "su"}
SHELL_WORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "function"}
WRAPPERS = {"sudo", "doas", "env", "command", "builtin", "exec", "time", "timeout", "nice", "nohup", "setsid",
            "stdbuf", "xargs", "find"}
TEXT_PROGRAMS = {"echo", "printf", "git", "gh"}  # they take messages, which can read like a command or a path
SEARCHES = {"grep", "egrep", "fgrep", "rgrep", "rg"}
SEARCH_OPTIONS_WITH_VALUE = ("-e", "-f", "-m", "-A", "-B", "-C", "--regexp", "--file", "--include", "--exclude",
                             "--exclude-dir", "--context", "--after-context", "--before-context", "--max-count")
RG_OPTIONS_WITH_VALUE = ("-g", "-t", "-T", "-M", "-d", "-j", "--glob", "--type", "--type-not", "--max-columns",
                         "--max-depth", "--threads", "--sort", "--color")  # in grep, -T and --color take none
INTERPRETER = re.compile(r"python[\d.]*|node|tsx|bun|deno|ruby|perl|php")
# Programs whose non-flag arguments are files they write, move or delete.
FILE_WRITERS = {"tee", "mv", "cp", "rm", "truncate", "ln", "install", "chmod", "chown",
                "touch", "dd", "unlink", "shred"}
FILE_REMOVERS = {"rm", "mv", "unlink"}
DANGEROUS_RM_TARGETS = {"/", "/*", "~", "~/", "~/*", "$HOME", "${HOME}", ".", "./", "./*",
                        "..", "../", "*", ".git", ".git/"}

GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
HISTORY_WRITERS = {"commit", "merge", "cherry-pick", "revert", "rebase", "am", "pull", "reset"}
SEQUENCE_FLAGS = {"--abort", "--quit", "--continue", "--skip"}
# Settings that decide which hooks run, what a command means or where a push goes.
GIT_SENSITIVE_SETTING = re.compile(r"(core\.hookspath|alias\.|remote\.|url\.|push\.|branch\.|include)", re.I)

# The options of gh that take a value: short form -> long form.
GH_OPTIONS = {
    "pr": {"-R": "--repo", "-B": "--base", "-H": "--head", "-t": "--title", "-b": "--body", "-F": "--body-file",
           "-a": "--assignee", "-l": "--label", "-m": "--milestone", "-p": "--project", "-r": "--reviewer",
           "-T": "--template"},
    "api": {"-R": "--repo", "-X": "--method", "-f": "--raw-field", "-F": "--field", "-H": "--header", "-q": "--jq",
            "-t": "--template", "-p": "--preview"},
}
GH_LONG_OPTIONS = {"--input", "--hostname", "--cache"}  # these have no short form
MERGE_ENDPOINT = re.compile(r"(pulls/[^/\s]+/merge|/merges)\b")
MERGE_MUTATION = re.compile(r"mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch", re.I)
# Linear's tools have had two naming styles: `merge_diff` and `MergePullRequest`.
LINEAR_DESTRUCTIVE_RE = re.compile(r"delete|remove|archive|merge|destroy|trash|retire", re.I)
LINEAR_PULL_REQUEST_RE = re.compile(r"(?!get|list|search|retrieve).*(diff|pull_?request|review|approve)", re.I)

# Kit state in <git-common-dir>/agent-kit/: the verification stamps and the attempt counters.
KIT_STATE_PATH = re.compile(r"\.git/+agent-kit(/|\b)")
KIT_STATE_IN_SCRIPT = re.compile(r"/agent-kit/+(verified|attempts)\b")  # after a `$(git rev-parse ...)`
KIT_STATE_MSG = ("The verification stamp and attempt counter (<git-common-dir>/agent-kit/) are written only by "
                 "scripts/agent-verify.sh. Never create, edit or delete them: run the verification.")


class Verdict:
    def __init__(self) -> None:
        self.denials: list[str] = []
        self.asks: list[str] = []
        self.branch_changed = False  # an earlier part of the command switches to another branch

    def deny(self, reason: str) -> None:
        if reason not in self.denials:
            self.denials.append(reason)

    def ask(self, reason: str) -> None:
        if reason not in self.asks:
            self.asks.append(reason)


# --------------------------------------------------------------------------- arguments

def resolve_dir(base: str, target: str) -> str:
    if target in ("~", "$HOME", "${HOME}"):
        return str(Path.home())
    return hooklib.absolute(target, base)


def short_flags(tokens: list[str]) -> str:
    return "".join(t[1:] for t in tokens if re.match(r"^-[A-Za-z]", t))


def attached_value(token: str, names: tuple[str, ...]) -> str | None:
    """What follows an option inside its own word: `--name=x` and `-nx` give `x`; `--name`, `-n` and
    `-rn` give an empty text, so the value is the next word. None: the word is not that option."""
    if token.startswith("--"):
        name, _, value = token.partition("=")
        return value if name in names else None
    at = next((i for i, flag in enumerate(token) if f"-{flag}" in names), None) if token.startswith("-") else None
    return None if at is None else token[at + 1:]


def option_values(tokens: list[str], *names: str) -> list[str]:
    """Every value of an option, attached or in the next word."""
    found = [(attached_value(token, names), following) for token, following in zip(tokens, [*tokens[1:], ""])]
    return [value or following for value, following in found if value is not None]


def positionals(tokens: list[str], *opts_with_value: str) -> list[str]:
    out, is_value = [], False
    for token in tokens:
        if not is_value and not token.startswith("-"):
            out.append(token)
        is_value = not is_value and attached_value(token, opts_with_value) == ""
    return out


# --------------------------------------------------------------------------- path rules

def check_path(path: str, action: str, v: Verdict, removed_by: str = "") -> None:
    """action: read | write. Applies secret, protected, lockfile and setup rules.

    removed_by: the command, with its folder, when it deletes or moves the file."""
    root, rel = hooklib.relative_to_root(path)
    cfg = hooklib.config_for(root)
    name = PurePosixPath(path).name
    if kitconfig.is_secret_name(cfg, name):
        v.deny(f"`{path}` holds local secrets; agents never read or edit it (only the allowed "
               f"examples such as {', '.join(cfg['paths']['secrets_allowed']) or 'none'}).")
        return
    if action != "write":
        return
    if KIT_STATE_PATH.search(path):
        v.deny(KIT_STATE_MSG)
        return
    if ".git" in Path(path).parts:
        v.deny(f"`{path}` is inside git's internal directory. Change git state with git commands "
               "only (hooks, config and refs there control the safety checks).")
        return
    if root is None:
        return
    paths = cfg["paths"]
    if kitconfig.path_matches(rel, paths["protected"]):
        v.deny(f"`{rel}` is a protected path (paths.protected): agents never change it.")
    if kitconfig.path_matches(rel, paths["lockfiles"]) and removed_by:
        v.deny(f"`{rel}` is a lockfile. Only a person deletes, moves or replaces it. Say why it is necessary, and ask "
               f"them to run `{removed_by}` in their terminal. To change a version, use the package manager.")
    elif kitconfig.path_matches(rel, paths["lockfiles"]):
        v.deny(f"`{rel}` is a lockfile: change dependencies with the package manager, "
               "never by editing the lockfile.")
    if kitconfig.path_matches(rel, paths["setup"]):
        v.ask(f"`{rel}` is part of the agent setup (paths.setup). Changing it needs human approval.")


def command_in(cwd: str, words: list[str]) -> str:
    """For a person to paste: their terminal is in another folder, often in another checkout."""
    return f"cd {shlex.quote(cwd)} && {shlex.join(words)}"


def names_secret(cfg: dict, text: str, shell_glob: bool = True) -> bool:
    """Does this word name a secret file? Also `dir/.env*`, `{.env,x}`, `HEAD:.env` and `--env-file=.env`."""
    for piece in re.split(r"[{},:=]", text):
        name = piece.rpartition("/")[2]  # empty for `s/x.*/`, which is a pattern
        if kitconfig.is_secret_name(cfg, re.sub(r"[*?\[\]]", "", name)):
            return True
        # A wildcard that is not next to the whole name, such as `.en?`. Only for a whole word: a part
        # such as the `.*` of `version=.*` is a pattern. In a shell, a leading wildcard does not match
        # hidden files.
        if piece == text and re.search(r"[*?\[]", name) and re.search(r"[^*?\[\]]", name):
            for secret in (pattern.replace("*", "x") for pattern in cfg["paths"]["secrets"]):
                if fnmatch.fnmatchcase(secret, name) and not (shell_glob and secret[0] == "." and name[0] in "*?["):
                    return True
    return False


def expand(word: str, cwd: str) -> list[str]:
    """The paths that the shell makes from `{api,src}` or `api/*`."""
    if braces := re.search(r"\{([^{}]*,[^{}]*)\}", word):
        return [path for option in braces[1].split(",")
                for path in expand(word[:braces.start()] + option + word[braces.end():], cwd)]
    path = hooklib.absolute(word, cwd)
    return glob.glob(path) or [path]


def check_recursive_search(prog: str, args: list[str], cwd: str, cfg: dict, v: Verdict) -> None:
    """`grep -r KEY .` prints the lines of a secret file that nobody named."""
    flags = "".join(re.match(r"-([^-efmgtABCdD]*)", a)[1] for a in args if re.match(r"-[^-]", a))
    if prog == "rg":  # it skips hidden files unless it is told not to
        recursive = "--hidden" in args or "." in flags or flags.count("u") > 1
    else:
        recursive = prog == "rgrep" or "r" in flags.lower() or {"--recursive", "--dereference-recursive"} & set(args)
    if not recursive:
        return
    globs = option_values(args, "-g", "--glob")
    excluded = option_values(args, "--exclude") + [g[1:] for g in globs if g.startswith("!")]
    included = option_values(args, "--include") + [g for g in globs if not g.startswith("!")]
    skipped_dirs = [".git", *option_values(args, "--exclude-dir")]
    folders = positionals(args, *SEARCH_OPTIONS_WITH_VALUE, *(RG_OPTIONS_WITH_VALUE if prog == "rg" else ()))
    if not option_values(args, "-e", "-f", "--regexp", "--file"):
        folders = folders[1:]  # the first one is the pattern

    def matches(name: str, patterns: list[str]) -> bool:
        return any(fnmatch.fnmatchcase(name, PurePosixPath(p).name) for p in patterns)
    for path in (path for folder in folders or ["."] for path in expand(folder, cwd)):
        tree = os.walk(path) if os.path.isdir(path) else [(os.path.dirname(path), [], [os.path.basename(path)])]
        for parent, dirs, files in tree:
            dirs[:] = [d for d in dirs if not matches(d, skipped_dirs)]
            for name in files:
                if kitconfig.is_secret_name(cfg, name) and not matches(name, excluded) \
                        and (not included or matches(name, included)):
                    options = " ".join(f"--exclude='{p}'" for p in cfg["paths"]["secrets"])
                    v.deny(f"This search would read `{os.path.join(parent, name)}`, which holds local secrets. Use "
                           f"`git grep -n <pattern>`, or add {options} (for rg: `-g '!<name>'`).")
                    return


# --------------------------------------------------------------------------- git

def created_branch(sub: str, rest: list[str]) -> tuple[str | None, str | None]:
    """(new branch name, start point) for commands that create/rename a branch."""
    if sub == "switch":
        name = next(iter(option_values(rest, "-c", "-C", "--create", "--force-create")), None)
        if name is None:
            return None, None
        pos = [t for t in positionals(rest, "-c", "-C") if t != name]
        return name, (pos[0] if pos else None)
    if sub == "checkout":
        name = next(iter(option_values(rest, "-b", "-B")), None)
        if name is None:
            return None, None
        pos = [t for t in positionals(rest, "-b", "-B") if t != name and t != "--"]
        return name, (pos[0] if pos else None)
    if sub == "worktree" and rest[:1] == ["add"]:
        name = next(iter(option_values(rest[1:], "-b", "-B")), None)
        if name is None:
            return None, None
        pos = [t for t in positionals(rest[1:], "-b", "-B", "--reason") if t != name]
        return name, (pos[1] if len(pos) > 1 else None)
    if sub == "branch":
        shorts = set(short_flags(rest))
        longs = {t.split("=", 1)[0] for t in rest if t.startswith("--")}
        pos = positionals(rest)
        if shorts & set("mMcC") or longs & {"--move", "--copy"}:
            return (pos[-1] if pos else None), "rename"
        if shorts - set("ftq") or longs - {"--force", "--track", "--no-track", "--quiet"}:
            return None, None  # listing, deleting, upstream configuration…
        if not pos:
            return None, None
        return pos[0], (pos[1] if len(pos) > 1 else None)
    return None, None


def check_new_branch(cfg: dict, sub: str, rest: list[str], name: str, start: str | None,
                     v: Verdict) -> None:
    br = cfg["branches"]
    base_ref = f"{br['remote']}/{br['base']}"
    if not kitconfig.branch_regex(cfg).match(name):
        key = cfg["linear"]["team_key"].lower()
        v.deny(f"Branch name `{name}` is not valid. Use `<type>/{key}-<n>-<words>` with type in "
               f"{', '.join(br['types'])}, e.g. `{br['types'][0]}/{key}-42-email-login`.")
        return
    if start == "rename":
        return
    if start not in (base_ref, f"refs/remotes/{base_ref}"):
        v.deny(f"Work branches start from `{base_ref}` (got `{start or 'the current HEAD'}`). "
               f"Run `scripts/agent-worktree.sh {name}`.")
    elif "--no-track" not in rest:
        v.deny(f"Create the branch with `--no-track`: otherwise its upstream is `{base_ref}` and a "
               f"plain `git push` targets `{br['base']}`. Run `scripts/agent-worktree.sh {name}`.")


def check_delivery_gate(cwd: str, what: str, v: Verdict) -> None:
    if not hooklib.is_clean(cwd):
        v.deny(f"{what} refused: the worktree has uncommitted or untracked changes. Commit "
               "them, run `scripts/agent-verify.sh`, then try again.")
    elif not hooklib.head_verified(cwd):
        v.deny(f"{what} refused: `scripts/agent-verify.sh` has not passed on the current commit. "
               "Run it; if it fails, fix the cause (never skip it).")


def must_run_alone(what: str, command: str) -> str:
    return (f"Run {what} as its own command: `{command}`. Nothing may come before or after it except "
            "`2>&1`, `> file` and a final `| tail` or `| head`, because the branch and the verification are "
            "checked before it starts. If you are in another directory, `cd` in an earlier command.")


def check_push(cfg: dict, rest: list[shell.Word], cwd: str, branch: str, usage: str, v: Verdict) -> None:
    br = cfg["branches"]
    options = {t for t in rest if t.startswith("-")}
    place = [t for t in rest if not t.startswith("-")]  # <remote> <ref>...
    targets = [re.sub(r"^(refs/)?heads/", "", ref.rpartition(":")[2]) for ref in place[1:]] or [branch]
    if any(kitconfig.is_protected_branch(cfg, t) for t in targets):
        v.deny(f"Pushing to a protected branch ({', '.join(br['protected'])}) is not allowed. "
               "Changes reach them only through a pull request merged by a human.")
    if options - {"-u", "--set-upstream", "-d", "--delete"} or len(place) == 1 or "" in targets \
            or any(t.dynamic or t == "HEAD" or re.search(r"^\+|[*@]$", t) for t in rest):
        v.deny(f"Use exactly `git push` or `{usage}`: the remote and the branch by name, never forced, never with "
               f"--no-verify and without other options. To update your branch: `git merge {br['remote']}/{br['base']}`.")
    if v.denials:
        return
    if (place and place != [br["remote"], branch]) or options & {"-d", "--delete"}:
        v.ask(f"Agents push only their own issue branch (`{branch or 'detached HEAD'}`) to `{br['remote']}`. Another "
              "remote, URL or branch, or deleting a remote branch, needs human approval.")
    elif not place:
        check_plain_push(cfg, cwd, branch, usage, v)
    if not kitconfig.branch_regex(cfg).match(branch):
        v.ask(f"`{branch}` is not an issue branch name. Agents push only their own issue branch.")
    if not v.denials and not v.asks:
        check_delivery_gate(cwd, "Push", v)


def check_plain_push(cfg: dict, cwd: str, branch: str, usage: str, v: Verdict) -> None:
    """`git push` without arguments goes where git's settings say."""
    remote = cfg["branches"]["remote"]
    default = hooklib.git("config", "--get", "push.default", cwd=cwd).stdout.strip()
    settings = hooklib.git("config", "--get-regexp", r"^(remote\.pushdefault|branch\..*\.(pushremote|remote|merge))$",
                           cwd=cwd).stdout.splitlines()
    values = dict(line.split(" ", 1) for line in settings)
    own = f"branch.{branch}."
    target = values.get(own + "pushremote") or values.get("remote.pushdefault") or values.get(own + "remote") or remote
    merge = values.get(own + "merge", f"refs/heads/{branch}").removeprefix("refs/heads/")
    if default == "matching" or not branch or kitconfig.is_protected_branch(cfg, merge):
        v.deny(f"A plain `git push` would push to a protected branch from here. Run `{usage}`.")
    elif target != remote or merge != branch:
        v.ask(f"A plain `git push` would push to `{merge}` on `{target}`. Your own branch: `{usage}`.")


def changes_branch(sub: str, rest: list[str], cwd: str) -> bool:
    if sub == "checkout":  # with a path, it only restores files
        return "--" not in rest[:-1] and not any(os.path.exists(Path(cwd, p)) for p in positionals(rest))
    return sub == "switch"


def check_git(args: list[shell.Word], cwd: str, alone: bool, v: Verdict) -> None:
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "-C" and i + 1 < len(args):
            cwd = resolve_dir(cwd, args[i + 1])
        if args[i] == "-c" and i + 1 < len(args) and GIT_SENSITIVE_SETTING.match(args[i + 1]):
            v.deny(f"`git -c {args[i + 1].split('=')[0]}` changes what git does for one command. Not allowed for agents.")
        i += 2 if args[i] in GIT_OPTS_WITH_VALUE else 1
    if i >= len(args):
        return
    sub, rest = args[i], args[i + 1:]
    cfg = hooklib.config_for(hooklib.repo_root(cwd))
    branch = hooklib.current_branch(cwd)
    br = cfg["branches"]
    continuing = SEQUENCE_FLAGS & set(rest)

    if sub in {"push", "send-pack", "http-push"} or (sub == "subtree" and "push" in rest):
        usage = f"git push -u {br['remote']} {branch or '<your branch>'}"
        if alone and i == 0 and sub == "push":
            check_push(cfg, rest, cwd, branch, usage, v)
        else:
            v.deny(must_run_alone("`git push`", usage))
        return

    if any(len(t) > 5 and "--no-verify".startswith(t) for t in rest) or \
            (sub == "commit" and any(re.match(r"-[^-mFCctSu]*n", t) for t in rest)):
        v.deny("`--no-verify` skips the git hooks (verification, commit message). Fix the cause instead.")
    if (sub == "rebase" and not continuing) or \
            (sub == "pull" and ("r" in short_flags(rest)
                                or any(t.startswith("--rebase") and t != "--rebase=false" for t in rest))):
        v.deny(f"Never rebase. Update your branch with `git fetch` and `git merge {br['remote']}/{br['base']}`.")
    if sub in HISTORY_WRITERS and not continuing:
        if v.branch_changed:
            v.deny(f"Run `git {sub}` on its own, after the branch change has finished: the guard checks the branch "
                   "before the command starts.")
        elif branch and kitconfig.is_protected_branch(cfg, branch):
            v.deny(f"You are on `{branch}`, a protected branch. Agents never commit, merge, pull, reset "
                   "or rewrite history there. Work in your issue worktree (scripts/agent-worktree.sh).")
    v.branch_changed = v.branch_changed or changes_branch(sub, rest, cwd)
    if sub in {"rm", "mv"}:
        for path in positionals(rest):
            check_path(hooklib.absolute(path, cwd), "write", v, removed_by=command_in(cwd, ["git", sub, *rest]))

    name, start = created_branch(sub, rest)
    if name is not None:
        check_new_branch(cfg, sub, rest, name, start, v)

    if sub == "revert" and not continuing:
        v.ask("`git revert` needs human approval (reverts follow the normal issue → branch → PR path).")
    elif sub == "reset" and "--hard" in rest:
        v.ask("`git reset --hard` discards uncommitted work. Confirm there is nothing to keep.")
    elif sub == "branch" and ("d" in short_flags(rest).lower() or "--delete" in rest):
        if any(kitconfig.is_protected_branch(cfg, t) for t in positionals(rest)):
            v.deny("Deleting a protected branch is not allowed.")
    elif sub == "update-ref" and any(kitconfig.is_protected_branch(cfg, t) for t in positionals(rest)):
        v.deny("Moving a protected branch with update-ref is not allowed.")
    elif sub == "config" and not any(t.startswith(("--get", "--list")) or t in {"get", "list", "-l"} for t in rest) \
            and any(GIT_SENSITIVE_SETTING.match(t) for t in rest):
        v.ask("This git setting decides which hooks run, what a command means or where a push goes.")
    elif sub == "remote" and {"add", "set-url", "rename", "remove", "rm"} & set(rest[:1]):
        v.ask("Changing the remotes changes where the code is pushed.")


# --------------------------------------------------------------------------- gh

def parse_gh(args: list[str]) -> tuple[list[str], dict[str, list[str]]]:
    """(words, {long option: values}) for every form gh accepts: `--base x`, `--base=x`, `-B x`,
    `-Bx`, `-B=x` and `-dBx`."""
    group = next((a for a in args if a in GH_OPTIONS), "pr")
    long_names = GH_LONG_OPTIONS | set(GH_OPTIONS[group].values())
    words, options = [], {}
    rest = iter(args)
    for arg in rest:
        if not arg.startswith("-"):
            words.append(arg)
            continue
        name, equals, value = arg.partition("=")
        if arg.startswith("--"):
            takes_value = name in long_names
        else:
            at = next((i for i, flag in enumerate(arg) if f"-{flag}" in GH_OPTIONS[group]), None)
            takes_value = at is not None
            if takes_value:
                name, value = GH_OPTIONS[group][f"-{arg[at]}"], arg[at + 1:].removeprefix("=")
                equals = value
        options.setdefault(name, []).append(next(rest, "") if takes_value and not equals else value)
    return words, options


def check_gh(args: list[shell.Word], cwd: str, alone: bool, v: Verdict) -> None:
    cfg = hooklib.config_for(hooklib.repo_root(cwd))
    words, options = parse_gh(args)
    group, action = (words + ["", ""])[:2]
    if group == "pr" and action == "merge":
        v.deny("Agents never merge pull requests: a human reviews and merges.")
    elif group == "pr" and action in {"create", "new"}:
        check_pr_create(cfg, options, cwd, alone and not any(a.dynamic for a in args), v)
    elif group == "pr" and action in {"checkout", "co"}:
        v.branch_changed = True
    elif group == "pr" and action == "edit" and "--base" in options:
        base = options["--base"][-1]
        if base == cfg["branches"]["production"]:
            v.deny(f"Agents never retarget pull requests to `{base}`.")
        elif base != cfg["branches"]["base"]:
            v.ask(f"Changing the PR base to `{base}` needs human approval.")
    elif group == "api":
        check_gh_api(cfg, action, options, any(a.dynamic for a in args), v)
    elif any(a == "delete" or a.endswith("-delete") for a in words[:3]):
        v.ask("Deleting GitHub resources needs human approval.")


def check_pr_create(cfg: dict, options: dict[str, list[str]], cwd: str, understood: bool, v: Verdict) -> None:
    br = cfg["branches"]
    base = options.get("--base", [""])[-1]
    head = options.get("--head", [""])[-1]
    branch = hooklib.current_branch(cwd)
    if base == br["production"]:
        v.deny(f"Agents never open pull requests to `{br['production']}`. Only a human opens "
               f"`{br['base']}` → `{br['production']}`.")
    elif not base:
        v.deny(f"Always pass the base explicitly: `gh pr create --base {br['base']} ...`.")
    if not understood:
        v.deny(must_run_alone("`gh pr create`", f"gh pr create --base {br['base']} --title '...' --body-file "
                              ".agent-kit-pr-body.md") + " Write the body to that file: no `$(...)` or variables.")
    if v.denials:
        return
    if base != br["base"]:
        v.ask(f"Pull requests from agents target `{br['base']}`, not `{base}`.")
    if head and head != branch:
        v.ask(f"`--head {head}` is not your current branch (`{branch}`).")
    if "--repo" in options:
        v.ask(f"`--repo {options['--repo'][-1]}` can open the pull request in another repository.")
    if v.asks:
        return
    if not kitconfig.branch_regex(cfg).match(branch):
        v.deny(f"Open the PR from your issue branch, not from `{branch or 'detached HEAD'}`.")
    else:
        check_delivery_gate(cwd, "Opening the PR", v)


def check_gh_api(cfg: dict, endpoint: str, options: dict[str, list[str]], dynamic: bool, v: Verdict) -> None:
    br = cfg["branches"]
    fields = options.get("--raw-field", []) + options.get("--field", [])
    sends_data = bool(fields) or "--input" in options
    method = options.get("--method", ["POST" if sends_data else "GET"])[-1].upper()
    endpoint = endpoint.partition("?")[0].rstrip("/")
    if endpoint.endswith("graphql"):
        content = " ".join(fields)
        if MERGE_MUTATION.search(content):
            v.deny("Merging through the GitHub API is not allowed: a human merges.")
        elif re.search(r"\bmutation\b|(^| )query=@", content) or "--input" in options or dynamic:
            v.ask("This GraphQL call changes data on GitHub, or its content is not visible here. Needs human approval.")
    elif MERGE_ENDPOINT.search(endpoint):
        v.deny("Merging through the GitHub API is not allowed: a human merges.")
    elif method == "GET":
        return
    elif f"base={br['production']}" in fields:
        v.deny(f"Agents never target `{br['production']}`.")
    elif method == "POST" and endpoint.endswith("/pulls"):
        v.deny(f"Open pull requests with `gh pr create --base {br['base']}`, not the API.")
    elif not (method == "POST" and re.search(r"(pulls/\d+/comments(/\d+/replies)?|issues/\d+/comments)$", endpoint)):
        v.ask(f"`gh api {method} {endpoint}` changes data on GitHub. Needs human approval.")


# --------------------------------------------------------------------------- shell commands

def write_targets(prog: str, args: list[str]) -> list[str]:
    """Files that the program itself writes; redirections are not included."""
    if prog in FILE_WRITERS:
        return [a for a in args if not a.startswith("-")]
    if prog in {"sed", "perl"} and any(re.match(r"-[^-ef]*i|--in-place", a) for a in args):
        script_options = ("-e", "-f", "--expression", "--file")
        files = positionals(args, *script_options)
        return files if option_values(args, *script_options) else files[1:]  # or the first one is the script
    if prog == "git":
        return option_values(args, "--output")
    return []


def names_kit_state(word: str, cwd: str) -> bool:
    return bool(KIT_STATE_PATH.search(word) or KIT_STATE_PATH.search(hooklib.absolute(word, cwd))
                or getattr(word, "dynamic", False) and KIT_STATE_IN_SCRIPT.search(word))


def check_words(prog: str, args: list[str], stdin: str, cwd: str, cfg: dict, v: Verdict) -> None:
    """Rules about the secret files and the kit state, whatever the program."""
    words = [a for a in args if not (prog in TEXT_PROGRAMS and re.search(r"\s", a))]
    if prog in SEARCHES:
        check_recursive_search(prog, args, cwd, cfg, v)
        skipped = option_values(args, "--exclude", "--exclude-dir")
        words = [w for w in words if w not in skipped and not w.startswith(("--exclude", "!"))]
    code = " ".join([*args, stdin]) if INTERPRETER.fullmatch(prog) else ""
    for word in words + re.findall(r"""['"]([^'"\n]+)['"]""", code):
        if names_secret(cfg, word):
            v.deny(f"`{word}` holds local secrets; agents never read, copy or edit it.")
    for word in [*words, code]:
        if names_kit_state(word, cwd):
            v.deny(KIT_STATE_MSG)


def check_rm(args: list[str], cwd: str, v: Verdict) -> None:
    if "r" not in short_flags(args).lower() and "--recursive" not in args:
        return
    common = hooklib.git("rev-parse", "--path-format=absolute", "--git-common-dir",
                         cwd=hooklib.existing_dir(cwd)).stdout.strip()
    keep = {Path.home(), Path("/")}
    for path in (hooklib.repo_root(cwd), Path(common or "/")):  # the common .git is inside the main checkout
        keep |= {path, *path.parents} if path else set()
    for target in (a for a in args if not a.startswith("-")):
        if target in DANGEROUS_RM_TARGETS or Path(resolve_dir(cwd, target)) in keep:
            v.deny(f"`rm -r {target}` would delete the repository or more. Remove specific paths.")


def without_prefix(words: list[shell.Word]) -> list[shell.Word]:
    """`then NAME=1 git status` -> `git status`"""
    while words and (words[0] in SHELL_WORDS or re.match(r"[A-Za-z_]\w*=", words[0])):
        words = words[1:]
    return words


def check_command(words: list[shell.Word], stdin: str, cwd: str, alone: bool, v: Verdict) -> None:
    """One simple command, without its prefix and redirections."""
    if not words:
        return
    prog, args = PurePosixPath(words[0]).name, words[1:]

    # Programs that run other commands.
    if prog in SHELLS or prog in {"eval", "trap"}:
        if prog == "eval":
            scripts = [" ".join(args)]
        elif prog == "trap" or any(re.match(r"-[A-Za-z]*c", a) for a in args):
            scripts = [a for a in args if not a.startswith("-")]
        else:
            scripts = [stdin]
        for script in scripts:
            check_script(shell.parse(script), cwd, v)
    for i, word in enumerate(args):  # `sudo rm`, `uv run python`, `poetry run bash`
        name = PurePosixPath(word).name
        runs = name in SHELLS | {"git", "gh"} or INTERPRETER.fullmatch(name)
        if prog in WRAPPERS or (runs and prog not in TEXT_PROGRAMS | SEARCHES):
            check_command(args[i:], stdin, cwd, False, v)

    cfg = hooklib.config_for(hooklib.repo_root(cwd))
    check_words(prog, args, stdin, cwd, cfg, v)
    text = " ".join(words if prog in TEXT_PROGRAMS | {"cat", "tee"} else [*words, stdin])
    for rule in cfg["commands"]["forbidden"]:
        if rule["regex"].search(text):
            v.deny(rule["message"])
    for rule in cfg["commands"]["ask"]:
        if rule["regex"].search(text):
            v.ask(rule["message"])
    for target in write_targets(prog, args):
        check_path(hooklib.absolute(target, cwd), "write", v, command_in(cwd, words) if prog in FILE_REMOVERS else "")

    if prog == "git":
        check_git(args, cwd, alone, v)
    elif prog == "gh":
        check_gh(args, cwd, alone, v)
    elif prog == "rm":
        check_rm(args, cwd, v)
    elif prog in {"curl", "wget", "http", "https"} and \
            any(MERGE_ENDPOINT.search(a) or MERGE_MUTATION.search(a) for a in args):
        v.deny("Merging pull requests through the API is not allowed: a human merges.")


def runs_alone(script: list) -> bool:
    """One command, with only output redirections and a final `| head` or `| tail`."""
    if not script or not all(isinstance(item, shell.Command) for item in script):
        return False
    first, *after = script
    if without_prefix(first.words) != first.words:
        return False
    shortened = len(after) == 1 and first.end == "|" and after[0].words[:1] in (["head"], ["tail"])
    return (not after or shortened) and script[-1].end in ("", ";") and not (first.reads or first.stdin)


def check_script(script: list, cwd: str, v: Verdict, alone: bool = False) -> None:
    """Check commands in order. `cd` changes the directory for the next ones, not outside a subshell."""
    start, piped, in_pipe = cwd, "", False  # piped: what the previous command writes into this one, if visible
    for item in script:
        if isinstance(item, list):
            check_script(item, cwd, v)
            continue
        for path in item.reads:
            check_path(hooklib.absolute(path, cwd), "read", v)
        for path in item.writes:
            if names_kit_state(path, cwd):
                v.deny(KIT_STATE_MSG)
            check_path(hooklib.absolute(path, cwd), "write", v)
        words, stdin = without_prefix(item.words), item.stdin or piped
        check_command(words, stdin, cwd, alone, v)

        prog, args = (words or [""])[0], words[1:]
        if prog in {"cd", "pushd", "popd"} and not in_pipe and item.end not in ("|", "&"):
            back = prog == "popd" or "-" in args
            target = start if back else resolve_dir(cwd, (positionals(args) or ["~"])[0])
            cwd = target if os.path.isdir(target) else cwd  # `cd` fails and the next command runs here
        in_pipe = item.end == "|"
        if not in_pipe or prog not in TEXT_PROGRAMS | {"cat", "tee"}:
            piped = ""
        else:
            piped = " ".join(args) if prog in TEXT_PROGRAMS else stdin


def check_shell(command: str, cwd: str, v: Verdict) -> None:
    try:
        script = shell.parse(command)
        check_script(script, cwd, v, alone=runs_alone(script))
    except shell.ShellError as exc:
        v.deny(f"The guard cannot read this command: {exc}.")


# --------------------------------------------------------------------------- main

def evaluate(event: hooklib.ToolEvent) -> Verdict:
    v = Verdict()
    if event.kind == "shell" and event.command:
        check_shell(event.command, event.cwd, v)
    elif event.kind == "edit":
        for path in event.paths:
            check_path(path, "write", v)
    elif event.kind == "read":
        for path in event.paths:
            check_path(path, "read", v)
        cfg = hooklib.config_for(hooklib.repo_root(event.cwd))
        for pattern in event.patterns:
            if names_secret(cfg, pattern, shell_glob=False):
                v.deny(f"Searching `{pattern}` would read secret files. Narrow the glob.")
    elif event.kind == "mcp":
        tool = re.split(r"__|\.", event.tool_name)[-1]
        if "linear" not in event.tool_name.lower():
            return v
        if LINEAR_DESTRUCTIVE_RE.search(tool):
            v.deny(f"`{event.tool_name}` deletes, archives or merges in Linear. Agents never do that: "
                   "comment on the issue and add the needs-human label instead.")
        elif LINEAR_PULL_REQUEST_RE.match(tool):
            v.ask(f"`{event.tool_name}` changes a pull request or its review. A human reviews and approves.")
    return v


def main() -> None:
    args = hooklib.parse_args(__doc__.splitlines()[0])
    try:
        event = hooklib.parse_event(args.agent, hooklib.read_payload())
        verdict = evaluate(event)
    except Exception as exc:  # fail closed
        hooklib.deny(args.agent, f"the agent-kit guard hit an internal error and fails closed "
                                 f"({type(exc).__name__}: {exc}). A human should check "
                                 "`python3 .agent-kit/hooks/kitconfig.py check` and the hook tests.")
        return
    if verdict.denials:
        hooklib.deny(args.agent, " ".join(verdict.denials))
    elif verdict.asks:
        hooklib.ask(args.agent, " ".join(verdict.asks))
    hooklib.allow()


if __name__ == "__main__":
    main()
