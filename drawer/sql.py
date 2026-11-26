"""Translate binary conceptual ER diagrams into reviewable SQLite/PostgreSQL DDL.

Cardinalities use Chen min/max participation: an entity labelled (0,1) can
participate in at most one relationship instance. In a 1:N relationship this is
the entity that receives the FK. Identifiers are always quoted and data types
come from a whitelist; no user text is treated as executable SQL.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from .model import Document, Link, Node

SQL_TYPES = ("INTEGER", "BIGINT", "REAL", "NUMERIC", "BOOLEAN", "TEXT", "DATE",
             "TIMESTAMP", "UUID", "VARCHAR(255)", "DECIMAL(10,2)")


class SqlExportError(ValueError):
    """The diagram needs an explicit design decision before it can become SQL."""


def normalize_type(value: str, dialect: str = "sqlite") -> str:
    if dialect not in {"sqlite", "postgresql"}:
        raise ValueError("Unsupported SQL dialect: choose sqlite or postgresql.")
    if not isinstance(value, str):
        raise ValueError("Invalid SQL type.")
    kind = " ".join(value.strip().upper().split())
    aliases = {"INT": "INTEGER", "SMALLINT": "SMALLINT", "FLOAT": "REAL", "DOUBLE": "DOUBLE PRECISION",
               "DECIMAL": "NUMERIC", "BOOL": "BOOLEAN", "CHARACTER VARYING": "VARCHAR(255)"}
    kind = aliases.get(kind, kind)
    simple = {"INTEGER", "SMALLINT", "BIGINT", "REAL", "DOUBLE PRECISION", "NUMERIC", "BOOLEAN",
              "TEXT", "DATE", "TIME", "TIMESTAMP", "UUID", "BLOB", "BYTEA"}
    match = re.fullmatch(r"(VARCHAR|CHAR|NUMERIC|DECIMAL)\s*\(\s*(\d{1,5})\s*(?:,\s*(\d{1,4})\s*)?\)", kind)
    if match:
        base, first, second = match.groups()
        precision = int(first)
        if base in {"VARCHAR", "CHAR"}:
            if second is not None or not 1 <= precision <= 65535:
                raise ValueError("CHAR/VARCHAR length must be between 1 and 65535.")
            return f"{base}({precision})"
        if not 1 <= precision <= 1000 or second is not None and int(second) > precision:
            raise ValueError("Invalid NUMERIC/DECIMAL precision (1–1000, scale ≤ precision).")
        return f"NUMERIC({precision}{',' + str(int(second)) if second is not None else ''})"
    if kind not in simple:
        raise ValueError(f"Unsupported SQL type '{value}'. Use a simple type or VARCHAR(n)/DECIMAL(p,s).")
    if dialect == "sqlite":
        return {"UUID": "TEXT", "DATE": "TEXT", "TIME": "TEXT", "TIMESTAMP": "TEXT",
                "BOOLEAN": "INTEGER", "BYTEA": "BLOB"}.get(kind, kind)
    return {"BLOB": "BYTEA"}.get(kind, kind)


def quote(name: str) -> str:
    """SQL-standard identifier quoting, including embedded quote characters."""
    return '"' + name.replace('"', '""') + '"'


def _comment(value: str) -> str:
    return " ".join(value.replace("\x00", "").split())


@dataclass
class _Column:
    name: str
    data_type: str
    nullable: bool = True
    unique: bool = False


@dataclass
class _ForeignKey:
    columns: list[str]
    target: str
    target_columns: list[str]

    def sql(self) -> str:
        return (f"FOREIGN KEY ({', '.join(map(quote, self.columns))}) REFERENCES {quote(self.target)} "
                f"({', '.join(map(quote, self.target_columns))}) DEFERRABLE INITIALLY DEFERRED")


@dataclass
class _Table:
    name: str
    columns: list[_Column] = field(default_factory=list)
    pk: list[str] = field(default_factory=list)
    constraints: list[str] = field(default_factory=list)
    foreign_keys: list[_ForeignKey] = field(default_factory=list)

    def add(self, column: _Column) -> None:
        if any(c.name.casefold() == column.name.casefold() for c in self.columns):
            raise SqlExportError(f"Table '{self.name}': column name collision for '{column.name}'. Rename attributes, relationships, or roles.")
        self.columns.append(column)

    def column(self, name: str) -> _Column:
        return next(column for column in self.columns if column.name == name)


@dataclass
class _Participation:
    entity: Node
    card: str
    role: str


@dataclass
class _Relationship:
    name: str
    ends: list[_Participation]
    attributes: list[Node]


def generate_sql(doc: Document, dialect: str = "sqlite") -> str:
    """Return complete transactional DDL; reject ambiguous/incomplete mappings.

    This exports a new schema, never a migration or a connection to a live DB.
    Minima on referenced entities and total/disjoint ISA cannot be represented
    by ordinary foreign keys; explicit comments retain those obligations.
    """
    dialect = dialect.casefold()
    if dialect not in {"sqlite", "postgresql"}:
        raise SqlExportError("Unsupported SQL dialect: choose sqlite or postgresql.")
    from .validation import validate
    errors = [issue.message for issue in validate(doc) if issue.severity == "error"]
    if errors:
        raise SqlExportError("Fix the schema before exporting:\n• " + "\n• ".join(dict.fromkeys(errors)))
    entities = [node for node in doc.nodes if node.kind == "entity"]
    if not entities:
        raise SqlExportError("The diagram contains no entities to export.")
    by_id = {node.id: node for node in doc.nodes}
    tables: dict[str, _Table] = {}
    entity_tables: dict[str, _Table] = {}
    notes = ["Preliminary DDL generated by DrawER Studio. Review the design before production use.",
             "Cardinality (min,max) = participation of the entity in the relationship.",
             "Names are preserved and quoted. No database connection is opened."]
    if any(node.notes.startswith(("Imported from the web version", "Importato dalla versione web")) for node in doc.nodes):
        notes.insert(0, "WEB IMPORT: types/cardinalities were absent from the original file, "
                        "review the initial values (VARCHAR(255) and participation (0,N)).")

    for node in doc.nodes:
        if node.kind == "attribute" and node.attribute_card and not node.derived:
            if node.is_pk and node.attribute_card != "1,1":
                raise SqlExportError(f"'{node.name}': a key requires cardinality (1,1).")
            if node.attribute_card.endswith("N") and by_id[node.parent_id].kind != "entity":
                raise SqlExportError(f"'{node.name}': export of repeatable attributes is supported for entities.")

    def check_name(name: str) -> str:
        clean = name.strip()
        if not clean or "\x00" in clean:
            raise SqlExportError("Empty or invalid SQL identifier.")
        if dialect == "postgresql" and len(clean.encode("utf-8")) > 63:
            raise SqlExportError(f"Identifier '{clean}' exceeds 63 bytes: rename it for PostgreSQL.")
        return clean

    def table(name: str) -> _Table:
        name = check_name(name)
        if dialect == "sqlite" and name.casefold().startswith("sqlite_"):
            raise SqlExportError(f"Table name '{name}' is reserved by SQLite: choose a name without the sqlite_ prefix.")
        if name.casefold() in tables:
            raise SqlExportError(f"Table name collision for '{name}'. Rename the entity, relationship, or multivalued attribute.")
        result = _Table(name)
        tables[name.casefold()] = result
        return result

    def attribute_column(attr: Node, name: str | None = None, nullable: bool | None = None) -> _Column:
        optional = attr.attribute_card.startswith("0") if attr.attribute_card else attr.nullable
        return _Column(check_name(name if name is not None else attr.name), normalize_type(attr.data_type, dialect),
                       (optional and not attr.is_pk) if nullable is None else nullable,
                       attr.unique)

    # TPT: each subtype inherits exactly the supertype key. Multiple inheritance
    # needs a separate design decision and is intentionally not guessed.
    supertypes: dict[str, str] = {}
    for isa in [n for n in doc.nodes if n.kind == "isa"]:
        children = []
        for edge in doc.links:
            other = edge.target if edge.source == isa.id else edge.source if edge.target == isa.id else None
            if other:
                if other in supertypes:
                    raise SqlExportError(f"'{by_id[other].name}': multiple inheritance or duplicate ISA is not supported.")
                supertypes[other] = isa.parent_id
                children.append(by_id[other].name)
        notes.append(f"ISA {_comment(isa.name)}: supertype {_comment(by_id[isa.parent_id].name)}, "
                     f"subtypes {', '.join(map(_comment, children))}; "
                     f"{'total' if isa.isa_total else 'partial'}, {'disjoint' if isa.isa_disjoint else 'overlapping'}. "
                     "Totality and disjointness are not enforced by the DDL. Add application logic or triggers.")

    visiting: set[str] = set()

    def build_entity(entity: Node) -> _Table:
        if entity.id in entity_tables:
            return entity_tables[entity.id]
        if entity.id in visiting:
            raise SqlExportError("The ISA hierarchy contains a cycle.")
        visiting.add(entity.id)
        supertable = build_entity(by_id[supertypes[entity.id]]) if entity.id in supertypes else None
        result = table(entity.name)
        entity_tables[entity.id] = result
        simple = [attr for attr in doc.attributes(entity.id) if attr.kind == "attribute" and not attr.derived
                  and attr.attribute_card not in ("0,N", "1,N")]
        own_keys = [attr for attr in simple if attr.is_pk]
        if supertable:
            inherited_names = {name.casefold() for name in supertable.pk}
            shadowed = [attr for attr in doc.attributes(entity.id)
                        if attr.name.strip().casefold() in inherited_names
                        and (attr.derived or attr.kind == "multivalue" or attr.attribute_card in ("0,N", "1,N"))]
            if shadowed:
                raise SqlExportError(f"'{entity.name}.{shadowed[0].name}': a derived or multivalued attribute "
                                     "cannot replace a member of the inherited primary key.")
            if own_keys and {attr.name.strip().casefold() for attr in own_keys} != inherited_names:
                raise SqlExportError(f"'{entity.name}': the subtype inherits the PK of '{supertable.name}'. "
                                     "Remove the standalone PK or align it with the inherited key.")
            for key in supertable.pk:
                source_column = supertable.column(key)
                same_name = next((attr for attr in simple if attr.name.strip().casefold() == key.casefold()), None)
                if same_name:
                    if normalize_type(same_name.data_type, dialect) != source_column.data_type:
                        raise SqlExportError(f"'{entity.name}.{same_name.name}': the type must match the inherited key.")
                    simple.remove(same_name)
                result.add(_Column(key, source_column.data_type, nullable=False,
                                   unique=same_name.unique if same_name else False))
            result.pk = list(supertable.pk)
            result.foreign_keys.append(_ForeignKey(list(result.pk), supertable.name, list(supertable.pk)))
        else:
            result.pk = [check_name(attr.name) for attr in own_keys]
            if not result.pk:
                raise SqlExportError(f"'{entity.name}': define a primary key.")
        for attr in simple:
            result.add(attribute_column(attr))
        for attr in doc.attributes(entity.id):
            if attr.derived:
                notes.append(f"Derived attribute {_comment(entity.name)}.{_comment(attr.name)} excluded from DDL.")
        visiting.remove(entity.id)
        return result

    for entity in entities:
        build_entity(entity)

    relationships: list[_Relationship] = []
    for relation in [node for node in doc.nodes if node.kind == "relation"]:
        ends = []
        for edge in doc.links:
            if edge.source == relation.id:
                ends.append(_Participation(by_id[edge.target], edge.target_card, edge.role.strip()))
            elif edge.target == relation.id:
                ends.append(_Participation(by_id[edge.source], edge.source_card, edge.role.strip()))
        relationships.append(_Relationship(relation.name.strip(), ends, doc.attributes(relation.id)))
    for edge in doc.links:
        source, target = by_id[edge.source], by_id[edge.target]
        if source.kind == target.kind == "entity":
            relation_name = edge.role.strip() or f"{source.name.strip()}_{target.name.strip()}"
            relationships.append(_Relationship(relation_name,
                                 [_Participation(source, edge.source_card, source.name.strip()),
                                  _Participation(target, edge.target_card, target.name.strip())], []))

    def add_fk(host: _Table, target: _Table, prefix: str, nullable: bool) -> list[str]:
        columns = []
        for key in target.pk:
            name = check_name(f"{prefix}_{key}")
            host.add(_Column(name, target.column(key).data_type, nullable))
            columns.append(name)
        host.foreign_keys.append(_ForeignKey(list(columns), target.name, list(target.pk)))
        if nullable and len(columns) > 1:
            # SQLite MATCH SIMPLE alone would accept half-NULL composite keys.
            nulls = " AND ".join(f"{quote(col)} IS NULL" for col in columns)
            values = " AND ".join(f"{quote(col)} IS NOT NULL" for col in columns)
            host.constraints.append(f"CHECK (({nulls}) OR ({values}))")
        return columns

    for relation in relationships:
        left, right = relation.ends
        host_end = None
        optional = False
        attrs = [attr for attr in relation.attributes if not attr.derived]
        for attr in relation.attributes:
            if attr.derived:
                notes.append(f"Derived attribute {_comment(relation.name)}.{_comment(attr.name)} excluded from DDL.")
        left_many, right_many = left.card.endswith("N"), right.card.endswith("N")
        if left_many and right_many:
            bridge = table(relation.name)
            for end in (left, right):
                target = entity_tables[end.entity.id]
                prefix = end.role or end.entity.name.strip()
                bridge.pk.extend(add_fk(bridge, target, prefix, nullable=False))
            for attr in attrs:
                bridge.add(attribute_column(attr))
            notes.append(f"Relationship {_comment(relation.name)} N:M → junction table {_comment(bridge.name)} with a composite PK made of both FKs.")
        else:
            if left_many != right_many:
                host_end, target_end = (right, left) if left_many else (left, right)
            else:
                # Prefer a mandatory participant, then use stable visible names.
                host_end, target_end = sorted((left, right), key=lambda end: (not end.card.startswith("1,"),
                                                                            end.entity.name.casefold(), end.role.casefold(), end.entity.id))
            host, target = entity_tables[host_end.entity.id], entity_tables[target_end.entity.id]
            prefix = check_name(f"{relation.name}_{target_end.role or target.name}")
            optional = host_end.card.startswith("0,")
            fk_columns = add_fk(host, target, prefix, nullable=optional)
            if not left_many and not right_many:
                host.constraints.append(f"UNIQUE ({', '.join(map(quote, fk_columns))})")
            relation_columns = []
            for attr in attrs:
                name = check_name(f"{relation.name}_{attr.name.strip()}")
                host.add(attribute_column(attr, name, nullable=True if optional else None))
                relation_columns.append(name)
                if optional and not attribute_column(attr).nullable:
                    host.constraints.append(f"CHECK ({quote(fk_columns[0])} IS NULL OR {quote(name)} IS NOT NULL)")
            if optional and relation_columns:
                absent = " AND ".join(f"{quote(name)} IS NULL" for name in relation_columns)
                host.constraints.append(f"CHECK ({quote(fk_columns[0])} IS NOT NULL OR ({absent}))")
            shape = "1:1" if not left_many and not right_many else "1:N"
            notes.append(f"Relationship {_comment(relation.name)} {shape} → FK {'optional' if optional else 'mandatory'} "
                         f"in {_comment(host.name)} referencing {_comment(target.name)}"
                         + ("; UNIQUE on the FK." if shape == "1:1" else "."))
        for end in relation.ends:
            if end.card.startswith("1,"):
                # NOT NULL enforces a host-side minimum of one. Other minima
                # are cross-row/cross-table assertions, not ordinary FK checks.
                imposed = not (left_many and right_many) and end is host_end and not optional
                if not imposed:
                    notes.append(f"MINIMUM NOT ENFORCED: {_comment(end.entity.name)} ({end.card}) in relationship "
                                 f"{_comment(relation.name)} requires application checks or triggers.")

    # Each simple multivalued attribute gets its own table. The value and owner
    # key form a composite PK: a set (duplicates are deliberately disallowed).
    for attr in [n for n in doc.nodes if (n.kind == "multivalue" or n.attribute_card in ("0,N", "1,N"))
                 and not n.derived]:
        if attr.parent_id not in entity_tables:
            raise SqlExportError(f"'{attr.name}': define an owning entity for the multivalued attribute.")
        owner = entity_tables[attr.parent_id]
        result = table(f"{owner.name}_{attr.name.strip()}")
        result.pk = add_fk(result, owner, owner.name, nullable=False)
        children = doc.attributes(attr.id)
        if children:
            if any(child.kind != 'attribute' for child in children):
                raise SqlExportError(f"'{attr.name}': nested multivalued aggregates are not supported.")
            columns = [child for child in children if not child.derived]
            if not columns:
                raise SqlExportError(f"'{attr.name}': add at least one simple, non-derived attribute.")
            keys = [child for child in columns if child.is_pk]
            if not keys:
                index_name = '_index'
                while any(child.name.casefold() == index_name.casefold() for child in columns):
                    index_name = '_' + index_name
                result.add(_Column(index_name, 'INTEGER', nullable=False))
                result.pk.append(index_name)
                notes.append(f"Multivalued aggregate {_comment(owner.name)}.{_comment(attr.name)}: "
                    f"{index_name} identifies the occurrence for each owner. Set it when inserting. "
                    "Uniqueness of the entire value tuple requires an additional domain rule.")
            for child in columns:
                result.add(attribute_column(child))
                if child.is_pk:
                    result.pk.append(check_name(child.name))
            notes.append(f"Multivalued aggregate {_comment(attr.name)} → table {_comment(result.name)} "
                         "with component attributes and an FK to the owner.")
            continue
        value_column = attribute_column(attr, attr.name.strip(), nullable=False)
        result.add(value_column)
        result.pk.append(value_column.name)
        if attr.attribute_card == "1,N":
            notes.append(f"MINIMUM NOT ENFORCED: {_comment(owner.name)}.{_comment(attr.name)} (1,N) "
                         "requires at least one value per owner, to be checked by triggers or application logic.")
        notes.append(f"Multivalued {_comment(owner.name)}.{_comment(attr.name)} → table {_comment(result.name)}; "
                     "set of distinct values. No row represents the empty set.")

    lines = ["-- " + _comment(note) for note in notes]
    if dialect == "sqlite":
        lines += ["-- SQLite uses dynamic affinity: VARCHAR lengths, NUMERIC precision, and BOOLEAN/date domains are not enforced automatically."]
        lines += ["", "PRAGMA foreign_keys = ON;"]
    lines += ["", "BEGIN;", ""]
    for result in tables.values():
        definitions = []
        for column in result.columns:
            check_name(column.name)
            definitions.append(f"{quote(column.name)} {column.data_type}"
                               + (" NOT NULL" if not column.nullable else "")
                               + (" UNIQUE" if column.unique else ""))
        definitions.append(f"PRIMARY KEY ({', '.join(map(quote, result.pk))})")
        definitions.extend(result.constraints)
        if dialect == "sqlite":
            definitions.extend(fk.sql() for fk in result.foreign_keys)
        lines += [f"CREATE TABLE {quote(result.name)} (", "    " + ",\n    ".join(definitions), ");", ""]
    if dialect == "postgresql":
        # Separate ALTER statements support mutual references and any creation order.
        for result in tables.values():
            for fk in result.foreign_keys:
                lines.append(f"ALTER TABLE {quote(result.name)} ADD {fk.sql()};")
        lines.append("")
    lines += ["COMMIT;", ""]
    return "\n".join(lines)
