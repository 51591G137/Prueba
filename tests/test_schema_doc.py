"""Comprueba que docs/schema.dbml describe lo mismo que los modelos: tablas, columnas, tipos, obligatoriedad, valores por
defecto, claves únicas (marcando cuáles son parciales) y qué pasa al borrar cada relación.

Uso (desde la raíz del repositorio):  python tests/test_schema_doc.py
"""
import os
import re
import sys

import sqlalchemy as sa

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from backend import create_app  # noqa: E402
from backend.core.extensions import db  # noqa: E402

NOTE = re.compile(r"note:\s*'(?:[^'\\]|\\.)*'")


def attributes(bracket):
    """Atributos de un [corchete] de DBML sin las notas (que pueden llevar comas)."""
    return [a.strip() for a in NOTE.sub("", bracket).split(",") if a.strip()]


def read_dbml():
    tables, refs = {}, {}
    current, mode = None, None
    for raw in open(os.path.join(ROOT, "docs", "schema.dbml"), encoding="utf-8"):
        line = raw.strip()
        if mode == "note":  # nota de varias líneas: Note: ''' ... '''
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
            columns = frozenset(c.strip() for c in index.group(1).strip("()").split(","))
            if "unique" in attributes(index.group(2)):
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
            name, kind, bracket = column.group(1), column.group(2).strip('"'), column.group(3) or ""
            attrs = attributes(bracket)
            default = next((a.split(":", 1)[1].strip() for a in attrs if a.startswith("default:")), None)
            tables[current]["columns"][name] = {
                "type": kind, "required": "not null" in attrs or "pk" in attrs, "default": default,
            }
            if "unique" in attrs:
                tables[current]["unique"][frozenset([name])] = False
    return tables, refs


def model_type(column):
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


def model_default(column):
    if column.server_default is None:
        return None
    arg = column.server_default.arg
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


def read_models():
    tables, refs = {}, {}
    for name, table in db.metadata.tables.items():
        unique = {}
        for constraint in table.constraints:
            if isinstance(constraint, sa.UniqueConstraint):
                unique[frozenset(c.name for c in constraint.columns)] = False
        for index in table.indexes:
            if index.unique:
                partial = index.dialect_options["postgresql"]["where"] is not None
                unique[frozenset(c.name for c in index.columns)] = partial
        tables[name] = {
            "columns": {
                c.name: {"type": model_type(c), "required": not c.nullable, "default": model_default(c)}
                for c in table.columns
            },
            "unique": unique,
        }
        for fk in table.foreign_keys:
            refs[(name, fk.parent.name)] = (fk.column.table.name, (fk.ondelete or "NO ACTION").upper())
    return tables, refs


def main():
    app = create_app({"DATABASE_URL": "sqlite://", "AUTO_MIGRATE": False})
    with app.app_context():
        model_tables, model_refs = read_models()
    doc_tables, doc_refs = read_dbml()
    problems = []
    for name in sorted(set(model_tables) | set(doc_tables)):
        if name not in doc_tables:
            problems.append(f"Falta en docs/schema.dbml la tabla «{name}»")
            continue
        if name not in model_tables:
            problems.append(f"docs/schema.dbml tiene la tabla «{name}», que no existe en los modelos")
            continue
        m, d = model_tables[name], doc_tables[name]
        for column in sorted(set(m["columns"]) | set(d["columns"])):
            if column not in d["columns"]:
                problems.append(f"{name}.{column}: está en los modelos y falta en la documentación")
            elif column not in m["columns"]:
                problems.append(f"{name}.{column}: está en la documentación y no existe en los modelos")
            else:
                for field, label in (("type", "tipo"), ("required", "obligatoriedad (not null)"), ("default", "valor por defecto")):
                    if m["columns"][column][field] != d["columns"][column][field]:
                        problems.append(f"{name}.{column}: {label} distinto. Modelos={m['columns'][column][field]!r} documentación={d['columns'][column][field]!r}")
        for columns in sorted(set(m["unique"]) | set(d["unique"]), key=sorted):
            label = f"{name}({', '.join(sorted(columns))})"
            if columns not in d["unique"]:
                problems.append(f"{label}: clave única en los modelos y sin documentar")
            elif columns not in m["unique"]:
                problems.append(f"{label}: clave única documentada y sin crear en los modelos")
            elif m["unique"][columns] != d["unique"][columns]:
                problems.append(f"{label}: parcial en {'los modelos' if m['unique'][columns] else 'la documentación'} pero no en {'la documentación' if m['unique'][columns] else 'los modelos'}")
    for key in sorted(set(model_refs) | set(doc_refs)):
        if model_refs.get(key) != doc_refs.get(key):
            problems.append(f"Relación {key[0]}.{key[1]}: modelos={model_refs.get(key)} documentación={doc_refs.get(key)}")
    if problems:
        print("docs/schema.dbml NO coincide con los modelos:")
        print("\n".join("  - " + p for p in problems))
        sys.exit(1)
    columns = sum(len(t["columns"]) for t in model_tables.values())
    print(f"OK: docs/schema.dbml coincide con los modelos ({len(model_tables)} tablas, {columns} columnas, {len(model_refs)} relaciones)")


if __name__ == "__main__":
    main()
