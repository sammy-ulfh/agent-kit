"""Splits a shell command into the simple commands that bash would run.

It knows quotes, comments, separators, redirections, heredocs, subshells and command
substitution: enough to tell a command from text that only looks like one. It is not a complete
shell parser. It does not know the value of a variable, an alias, or what a script file does.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

SEPARATOR = re.compile(r"&&|\|\||;;&|;;|;&|\|&|[;&|]")
REDIRECTION = re.compile(r"\d*(&>>|&>|<<<|<<-|<<|<>|<&|>>|>\||>&|<(?!\()|>(?!\())")
BEFORE_CASE = {"if", "then", "else", "elif", "do", "while", "until", "!", "{"}
VARIABLE = re.compile(r"\$[\w{@*#?$!-]")


class ShellError(Exception):
    """The command is incomplete, for example because a quote is not closed."""


class Word(str):
    """One word without its quotes."""
    dynamic = False  # bash replaces a part of it: $NAME, $(command) or `command`


@dataclass
class Command:
    words: list[Word] = field(default_factory=list)  # the program and its arguments, no redirections
    writes: list[Word] = field(default_factory=list)  # files after `>`
    reads: list[Word] = field(default_factory=list)  # files after `<`
    stdin: str = ""  # the text of a heredoc or a here-string
    end: str = ""  # the separator after it


def parse(text: str) -> list:
    """The commands of `text` in order. A nested list is a subshell or a substitution, and comes
    before the command that uses it."""
    return _Parser(text.replace("\r\n", "\n")).script()


class _Parser:
    def __init__(self, text: str) -> None:
        self.text, self.pos = text, 0
        self.heredocs: list[tuple[Command, str, bool, bool, list]] = []  # announced on the current line

    def at(self, prefix: str) -> bool:
        return self.text.startswith(prefix, self.pos)

    def script(self, inside_parentheses: bool = False) -> list:
        items: list = []
        command = Command()
        open_cases = 0  # inside `case`, a `)` ends a pattern

        def finish(separator: str) -> None:
            nonlocal command, open_cases
            command.end = separator
            keyword = next((word for word in command.words if word not in BEFORE_CASE), "")
            open_cases += {"case": 1, "esac": -1}.get(keyword, 0)
            if command.words or command.writes or command.reads or command.stdin:
                items.append(command)
            command = Command()

        while self.pos < len(self.text):
            if self.at("\\\n"):
                self.pos += 2
            elif self.at("\n"):
                self.pos += 1
                self.read_heredocs()
                finish(";")
            elif self.text[self.pos].isspace():
                self.pos += 1
            elif self.at("#"):
                end = self.text.find("\n", self.pos)
                self.pos = end if end >= 0 else len(self.text)
            elif self.at("(("):
                self.parentheses(items)
            elif self.at("("):
                self.pos += 1
                items.append(self.script(inside_parentheses=True))
                if not items[-1]:  # `name() { ...`: what follows is another command
                    finish(";")
            elif self.at(")"):
                self.pos += 1
                finish(";")
                if inside_parentheses and open_cases <= 0:
                    return items
            elif match := REDIRECTION.match(self.text, self.pos):
                self.pos = match.end()
                self.redirection(match[1], command, items)
            elif match := SEPARATOR.match(self.text, self.pos):
                self.pos = match.end()
                finish("|" if match[0] == "|&" else match[0])
            else:
                command.words.append(self.word(items))
        if inside_parentheses:
            raise ShellError("a parenthesis is not closed")
        finish("")
        return items

    def redirection(self, operator: str, command: Command, items: list) -> None:
        while self.pos < len(self.text) and self.text[self.pos] in " \t":
            self.pos += 1
        start = self.pos
        target = self.word(items)
        if operator in ("<<", "<<-"):
            quoted = any(c in self.text[start:self.pos] for c in "'\"\\")
            self.heredocs.append((command, target, operator == "<<-", quoted, items))
        elif operator == "<<<":
            command.stdin = target
        elif operator in ("<", "<>", "<&"):
            command.reads.append(target)
        elif not (operator == ">&" and re.fullmatch(r"\d*-?", target)):  # `2>&1` writes no file
            command.writes.append(target)

    def read_heredocs(self) -> None:
        for command, delimiter, strip_tabs, quoted, items in self.heredocs:
            lines = []
            while self.pos < len(self.text):
                line, _, _ = self.text[self.pos:].partition("\n")
                self.pos += len(line) + 1
                line = line.lstrip("\t") if strip_tabs else line
                if line == delimiter:
                    break
                lines.append(line)
            command.stdin = "\n".join(lines)
            if not quoted:  # bash runs the substitutions of the text
                _Parser(command.stdin).quoted("", items)
        self.heredocs = []

    def word(self, items: list) -> Word:
        """Read one word. The commands it substitutes go to `items`."""
        parts: list[str] = []
        dynamic = False
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if self.at("$(") or self.at("`") or self.at("<(") or self.at(">("):
                parts.append(self.substitution(items))
                dynamic = True
            elif char.isspace() or char in ";&|<>()":
                break
            elif char == "\\":
                parts.append(self.text[self.pos + 1:self.pos + 2].strip("\n"))
                self.pos += 2
            elif self.at("$'"):
                match = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S).match(self.text, self.pos)
                if not match:
                    raise ShellError("a quote is not closed")
                parts.append(match[1])
                self.pos = match.end()
            elif char == "'":
                end = self.text.find("'", self.pos + 1)
                if end < 0:
                    raise ShellError("a quote is not closed")
                parts.append(self.text[self.pos + 1:end])
                self.pos = end + 1
            elif char == '"':
                self.pos += 1
                text = self.quoted('"', items)
                parts.append(text)
                dynamic = dynamic or text.dynamic
            else:
                dynamic = dynamic or bool(VARIABLE.match(self.text, self.pos))
                parts.append(char)
                self.pos += 1
        word = Word("".join(parts))
        word.dynamic = dynamic
        return word

    def quoted(self, closing: str, items: list) -> Word:
        """Read text where bash only replaces variables and substitutions, up to `closing`."""
        parts: list[str] = []
        dynamic = False
        while self.pos < len(self.text) and not (closing and self.at(closing)):
            if self.at("$(") or self.at("`"):
                parts.append(self.substitution(items))
                dynamic = True
            elif self.at("\\") and self.text[self.pos + 1:self.pos + 2] in ("$", "`", '"', "\\", "\n"):
                parts.append(self.text[self.pos + 1].strip("\n"))
                self.pos += 2
            else:
                dynamic = dynamic or bool(VARIABLE.match(self.text, self.pos))
                parts.append(self.text[self.pos])
                self.pos += 1
        if closing and self.pos >= len(self.text):
            raise ShellError("a quote is not closed")
        self.pos += len(closing)
        word = Word("".join(parts))
        word.dynamic = dynamic
        return word

    def substitution(self, items: list) -> str:
        """Read `$(...)`, `<(...)` or a pair of backticks: its commands go to `items`."""
        start = self.pos
        if self.at("`"):
            match = re.compile(r"`((?:[^`\\]|\\.)*)`", re.S).match(self.text, self.pos)
            if not match:
                raise ShellError("a backtick is not closed")
            items.append(parse(re.sub(r"\\([\\`$])", r"\1", match[1])))
            self.pos = match.end()
        elif self.at("$"):
            self.pos += 1
            self.parentheses(items)
        else:
            self.pos += 2
            items.append(self.script(inside_parentheses=True))
        return self.text[start:self.pos]

    def parentheses(self, items: list) -> None:
        """Read `(commands)`, or `((arithmetic))`, where `<<` and `#` mean something else."""
        if self.at("(("):
            depth = 0
            for end in range(self.pos + 1, len(self.text) - 1):
                depth += {"(": 1, ")": -1}.get(self.text[end], 0)
                if depth == 0:
                    if self.text[end + 1] == ")":
                        _Parser(self.text[self.pos + 2:end]).quoted("", items)
                        self.pos = end + 2
                        return
                    break
        self.pos += 1
        items.append(self.script(inside_parentheses=True))
