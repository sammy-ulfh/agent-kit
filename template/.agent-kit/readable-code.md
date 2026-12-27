# Readable code

The single copy of these rules: whoever implements applies them, and the `change-reviewer`
agent reviews against them. Security comes first; among secure solutions, choose the one
that is easiest to understand.

1. Solve the current need. No layers, options or abstractions "just in case".
2. Extract a function or module only when it names a real concept and can be understood
   without reading its internals.
3. If following a simple flow means jumping between several files, bring it back together.
4. Use clear names, early returns and little nesting.
5. Tolerate small duplication, **except** in authorization, security validation and escaping:
   each of those lives in one place, because a forgotten copy is a vulnerability.
6. Comments explain why. They do not repeat the code.
7. Follow the project's conventions. Do not refactor outside the scope of the issue.
8. Size and complexity are warnings to look twice, never a reason to block or split by
   themselves: no number decides.

**Final test:** someone new to the code can explain the main flow after one reading.
