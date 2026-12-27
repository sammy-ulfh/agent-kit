---
name: secure-change
description: Security steps for a change that touches external input, authentication, permissions, business rules (limits, states, simultaneous requests), payments, webhooks, caches, sensitive or personal data, databases, network, files, commands, dependencies, CI or AI integrations. Use it before writing that code and when fixing a security review comment. Not for changes that only touch text, styles or docs.
---

# Secure change

Defensive work only: protect this project and test it locally. Never test against real
services or other people's systems.

## 1. Answer four questions (a few lines, no document)
1. **What does it touch?** The data and the permissions the change reads, writes or grants.
2. **Who could abuse it?** An anonymous visitor, another user, a hostile file or message, a
   compromised dependency.
3. **Which controls apply?** Open [references/risks.md](references/risks.md) and take only the
   rows that match the change. Look first for the control the project or its framework already
   has, and reuse it.
4. **Which test proves it?** Name it before you write the code.

If the answer needs a decision nobody has made (who may see this? how long do we keep it?
what does the law require?), stop and ask with `needs-human`.

## 2. Check the framework's advisories, when the change depends on them
If the change relies on a security feature of a framework or library (sessions, middleware,
escaping, uploads…), find the version in the lockfile and read its official security
advisories: the project's own security page or its GitHub "Security" tab, or
<https://osv.dev>. The table is general and does not cover your framework. If you could not
check, say so in the PR.

If the problem is a dependency with a known vulnerability, follow
[references/dependencies.md](references/dependencies.md).

## 3. Implement
Put each control in one place, next to the data, denying by default. Do not add controls for
risks that do not apply: they are code someone must read.

## 4. Write the abuse tests that apply
Each one must fail if the control is removed.
- Another user's data: user A asks for, changes and deletes a record of user B → refused.
- Anonymous user → refused.
- Hostile input: the payload for the row you took (quotes, `../`, HTML, an internal URL…).
- Invalid token: altered, expired, or for another audience → refused.
- Value decided by the client: another price, state or owner in the request → ignored or refused.
- Repeated request: the same purchase, step or event twice, and at once → one effect.
- Failure halfway: the second step fails → nothing from the first step remains.

Use invented data and fake secrets that are obviously fake.

## 5. Report
Fill in the "Security" section of the PR: applicable risks, controls, tests, and what is
still open or could not be verified. Never write that the code is completely secure.
