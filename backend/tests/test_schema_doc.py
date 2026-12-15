"""Verify docs/schema.dbml matches SQLAlchemy 2.0 ORM models (tables, columns, indexes, FKs)."""

import re
from typing import Any

import sqlalchemy as sa

import app.models  # noqa: F401
from app.core.config import REPO_ROOT
from app.core.database import Base

NOTE = re.compile(r"note:\s*'(?:[^'\\]|\\.)*'")


def _attributes(bracket: str) -> list[str]:
    return [a.strip() for a in NOTE.sub("", bracket).split(",") if a.strip()]


def _read_dbml() -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], tuple[str, str]]]:
    tables: dict[str, dict[str, Any]] = {}
    refs: dict[tuple[str, str], tuple[str, str]] = {}
    current: str | None = None
    mode: str | None = None
    dbml_path = REPO_ROOT / "docs" / "schema.dbml"

    for raw in dbml_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if mode == "note":
            if "'''" in line:
                mode = None
            continue
        if not line or line.startswith("//"):
            continue
        match = re.match(r"Table (\w+) \{", line)
        if match:
            current, mode = match.group(1), None
            tables[current] = {"columns": {}, "unique": {}}
            continue
        ref = re.match(r"Ref: (\w+)\.(\w+) > (\w+)\.(\w+) \[delete: (cascade|set null|no action)\]", line)
        if ref:
            refs[(ref.group(1), ref.group(2))] = (ref.group(3), ref.group(5).upper())
            continue
        if current is None:
            continue
        if mode == "indexes":
            if line == "}":
                mode = None
                continue
            index = re.match(r"^(\([^)]*\)|\w+)\s*\[(.*)\]\s*$", line)
            assert index is not None, f"Unparseable DBML index line: {line}"
            columns = frozenset(c.strip() for c in index.group(1).strip("()").split(","))
            if "unique" in _attributes(index.group(2)):
                tables[current]["unique"][columns] = "parcial" in line.lower()
            continue
        if line.startswith("indexes {"):
            mode = "indexes"
        elif line.startswith("Note:"):
            if line.count("'''") == 1:
                mode = "note"
        elif line == "}":
            current = None
        else:
            column = re.match(r"^(\w+)\s+(\"[^\"]+\"|\S+)\s*(?:\[(.*)\])?\s*$", line)
            assert column is not None, f"Unparseable DBML column line: {line}"
            name, kind, bracket = column.group(1), column.group(2).strip('"'), column.group(3) or ""
            attrs = _attributes(bracket)
            default = next((a.split(":", 1)[1].strip() for a in attrs if a.startswith("default:")), None)
            tables[current]["columns"][name] = {
                "type": kind,
                "required": "not null" in attrs or "pk" in attrs,
                "default": default,
            }
            if "unique" in attrs:
                tables[current]["unique"][frozenset([name])] = False
    return tables, refs


def _model_type(column: sa.Column[Any]) -> str:
    t = column.type
    if isinstance(t, sa.Boolean):
        return "boolean"
    if isinstance(t, sa.Integer):
        return "integer"
    if isinstance(t, sa.String):
        return f"varchar({t.length})"
    if isinstance(t, sa.Float):
        return "double precision"
    if isinstance(t, sa.Numeric):
        return f"decimal({t.precision},{t.scale})"
    if isinstance(t, sa.DateTime):
        return "timestamptz" if t.timezone else "timestamp"
    if isinstance(t, sa.Date):
        return "date"
    if isinstance(t, sa.Time):
        return "time"
    if isinstance(t, sa.JSON):
        return "jsonb"
    return str(t)


def _model_default(column: sa.Column[Any]) -> str | None:
    if column.server_default is None:
        return None
    arg = getattr(column.server_default, "arg", None)
    if isinstance(arg, sa.sql.elements.True_):
        return "true"
    if isinstance(arg, sa.sql.elements.False_):
        return "false"
    if isinstance(arg, str):
        return f"'{arg}'"
    if isinstance(arg, sa.sql.elements.TextClause):
        return arg.text
    if getattr(arg, "name", "") == "current_timestamp":
        return "`now()`"
    return repr(arg)


def _read_models() -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], tuple[str, str]]]:
    tables: dict[str, dict[str, Any]] = {}
    refs: dict[tuple[str, str], tuple[str, str]] = {}
    for name, table in Base.metadata.tables.items():
        unique: dict[frozenset[str], bool] = {}
        for constraint in table.constraints:
            if isinstance(constraint, sa.UniqueConstraint):
                unique[frozenset(c.name for c in constraint.columns)] = False
        for index in table.indexes:
            if index.unique:
                partial = index.dialect_options["postgresql"]["where"] is not None
                unique[frozenset(c.name for c in index.columns)] = partial
        tables[name] = {
            "columns": {
                c.name: {
                    "type": _model_type(c),
                    "required": not c.nullable,
                    "default": _model_default(c),
                }
                for c in table.columns
            },
            "unique": unique,
        }
        for fk in table.foreign_keys:
            refs[(name, fk.parent.name)] = (fk.column.table.name, (fk.ondelete or "NO ACTION").upper())
    return tables, refs


def test_schema_dbml_matches_sqlalchemy_models() -> None:
    """Assert docs/schema.dbml has zero drift against SQLAlchemy ORM metadata."""
    model_tables, model_refs = _read_models()
    doc_tables, doc_refs = _read_dbml()

    assert set(model_tables) == set(doc_tables)
    assert len(model_tables) == 19

    for name in sorted(model_tables):
        m, d = model_tables[name], doc_tables[name]
        assert set(m["columns"]) == set(d["columns"]), f"Column mismatch in {name}"
        for col in m["columns"]:
            assert m["columns"][col] == d["columns"][col], f"Mismatch in {name}.{col}"
        assert m["unique"] == d["unique"], f"Unique index mismatch in {name}"

    assert model_refs == doc_refs
    assert len(model_refs) == 37
