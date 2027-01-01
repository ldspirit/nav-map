"""Checks the migrations without a database: PostgreSQL's own grammar, and project rules.

It proves that every statement and function body parses. It does not prove that names,
types or permissions are right; only the database tests do that.

Usage: python db/check_sql.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pglast
from pglast import ast

HERE = Path(__file__).resolve().parent


def check(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^-- migrate:(up|down)\s*$", text, flags=re.M)
    if [parts[i] for i in range(1, len(parts), 2)] != ["up", "down"]:
        return ["needs one 'migrate:up' followed by one 'migrate:down'"]
    problems = []
    for name, sql in (("up", parts[2]), ("down", parts[4])):
        try:
            statements = pglast.parse_sql(sql)
        except pglast.parser.ParseError as error:
            problems.append(f"{name}: {error}")
            continue
        if not statements:
            problems.append(f"{name}: has no statement")
        for raw in statements:
            node = raw.stmt
            if isinstance(node, ast.CreateFunctionStmt):
                options = {o.defname: o.arg for o in node.options}
                function = ".".join(part.sval for part in node.funcname)
                body = options["as"][0].sval
                start, length = raw.stmt_location, raw.stmt_len or None
                source = sql.encode()[start:start + length if length else None].decode()
                try:
                    if options["language"].sval == "plpgsql":
                        pglast.parse_plpgsql(source)
                    else:
                        pglast.parse_sql(body)
                except pglast.parser.ParseError as error:
                    problems.append(f"{name}: body of {function}: {error}")
                if "security" in options and "set search_path" not in source.lower():
                    problems.append(f"{name}: {function} is security definer without a search_path")
            if isinstance(node, ast.CreateExtensionStmt):
                problems.append(f"{name}: extensions belong in bootstrap, not in a migration")
    if path.parent.parent.name == "platform" and re.search(r"\bosm\.", text):
        problems.append("the platform database refers to the osm schema (ADR 0008)")
    return problems


def main() -> int:
    files = sorted(HERE.glob("*/migrations/*.sql"))
    failed = False
    for path in files:
        problems = check(path)
        failed = failed or bool(problems)
        print(f"{'FAIL' if problems else 'ok  '} {path.relative_to(HERE)}")
        for problem in problems:
            print(f"     {problem}")
    return 1 if failed or not files else 0


if __name__ == "__main__":
    sys.exit(main())
