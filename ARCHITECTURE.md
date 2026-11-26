# DrawER Studio architecture

## Technology and implementation

The app uses **Python 3.11+ and PySide6/Qt**, with QtWidgets for windows and controls and QGraphicsScene/QGraphicsView for the diagram. The dependency is PySide6-Essentials==6.12.0. Object, scene, and view separation follows [Qt Graphics View](https://doc.qt.io/qt-6/graphicsview.html).

The rewrite preserves ER canvas editing, restores features available only in the old monolith, and completes missing features in the active modules. The model and SQL transformation are independent of the GUI and can be checked without Qt.

Implementation covers source inventory, a versioned model and importer, editing and history, persistence, validation, exports, and packaging. The original sources were preserved as references. Evidence and the feature parity matrix are in [ORIGINAL_ANALYSIS.md](ORIGINAL_ANALYSIS.md).

## Modules and responsibilities

| File | Responsibility |
| --- | --- |
| main.py, drawer/__main__.py | Entry points |
| drawer/app.py | Arguments, QApplication, demo, and smoke test |
| drawer/model.py | Node, Link, Document, v2 format, and legacy import |
| drawer/storage.py | Bounded JSON loading and atomic saving |
| drawer/validation.py | Semantic diagnostics with severity and item references |
| drawer/sql.py | Allowed types and ER-to-SQLite/PostgreSQL DDL mapping |
| drawer/history.py | JSON snapshots for undo and redo |
| drawer/scene.py | Shapes, labels, selection, movement, zoom, and navigation |
| drawer/routing.py | Orthogonal routes and constrained ports |
| drawer/geometry.py | Manual bends and endpoint adaptation |
| drawer/connections.py | Editable edges, handles, and ISA arrows |
| drawer/controls.py | Connection arrows and attachment/bend controls |
| drawer/window.py | Commands, document coordination, panels, and recovery |
| drawer/dialogs.py | Properties, relationship wizard, SQL, and help |
| drawer/richtext.py | Note editor and shared QTextDocument rendering |
| drawer/note_html.py | Allowed HTML formatting, independent of Qt |
| drawer/exports.py | PNG, SVG, and PDF rendering |
| drawer/theme.py | Palette and style |
| tools/build.py | PyInstaller build for the current platform |
| examples/university.erdraw | Editable example |
| tests/ | Domain and interface checks |

Editing follows **gesture/command → Document update → history commit → scene and panel refresh**. The scene keeps references to document objects and updates coordinates while dragging. A commit records the complete gesture.

## Model and format

Document contains a title, nodes, and links. Node and Link use stable IDs, so references remain valid regardless of array order.

Nodes represent entities, relationships, simple and multivalued attributes, ISA, and notes. Attributes carry SQL type, PK, nullability, uniqueness, and derived status. ISA distinguishes total/partial and disjoint/overlapping specialization. Coordinates, dimensions, and notes belong to the document.

Diagram notes retain plain text in `name` for searching and compatibility, with optional formatting in `text_html`. This optional v2 field lets earlier projects open without manual conversion. The model remains independent of Qt. Allowed HTML excludes external resources.

Attributes and ISA use **parent_id** for the owner or supertype. Links use **source** and **target**, source/target cardinalities, and a role. Attribute ownership connections are derived from the parent and need no duplicate link.

Read cardinality at the entity end of an entity–relationship connection. ISA links have no cardinality. Recursive relationships use a diamond and two connections to the same entity with distinct roles.

~~~json
{
  "format": "drawer-desktop",
  "schema_version": 2,
  "title": "New diagram",
  "nodes": [],
  "links": []
}
~~~

Document.from_dict validates the version, fields, types, finite numbers, IDs, references, and ownership cycles. Loading rejects duplicate keys and nonstandard values such as NaN. Limits are 10,000 nodes, 30,000 links, and 20 MiB per file.

Incomplete conceptual schemas can be saved. Structural file validity and the completeness required for SQL export are checked separately.

## Migrating web projects

The old format uses objects and links with parentIdx, srcIdx, and tgtIdx indices. The importer reconstructs IDs, adapts geometry, and handles both original ISA representations.

Cardinalities, types, nullability, and uniqueness were not stored. Initial defaults are placeholders that require review and generate warnings. Conversion cannot reconstruct constraints that were never saved.

The old multivalue was a standalone aggregate oval. Import preserves that distinction. The object remains orphaned until an owner is explicitly selected in properties. Old graphic links are preserved and should be removed if redundant with ownership. Imported aggregate children remain visible, but SQL export is blocked until they are explicitly restructured into supported entities and relationships.

## Validation and SQL mapping

Issue contains severity, message, and an ID when available. Validation detects duplicate names, missing PKs, incompatible owners, incomplete participation, ambiguous recursive roles, and unsupported connections.

The generator repeats validation and rejects errors. It quotes SQL names, normalizes types through an allowlist and bounded grammar, and detects generated name collisions. PostgreSQL identifiers have a 63-byte limit. The service returns text without opening database connections.

| ER construct | Mapping |
| --- | --- |
| Entity | Table of simple, non-derived attributes |
| PK attributes | Primary key, including composite keys |
| N:M | Junction table with both FKs as its PK and relationship attributes |
| 1:N | FK in the table whose Chen participation has maximum 1 |
| 1:1 | UNIQUE FK, preferring mandatory participation, then a deterministic choice |
| Recursive relationship | Distinct roles generate distinct FK names |
| Simple multivalued attribute | Table with owner key and value as a composite PK |
| Derived attribute | Excluded from DDL, with a note |
| ISA | Table-per-type, inherited PK, and parent FK |

Read the convention by participation. **Teacher (0,N) — Teaches — Course (1,1)** produces a required FK in Course. A teacher can participate many times, and a course exactly once.

For 1:N and 1:1, relationship attributes follow the FK and receive qualified names. Optional relationships preserve consistency between absent FKs and absent attributes. A CHECK on optional composite FKs prevents partially NULL values.

SQLite receives PRAGMA foreign_keys=ON and inline FKs. PostgreSQL receives ALTER TABLE statements after all table creations, allowing mutual dependencies. FKs are deferrable and DDL is transactional.

Types reflect the dialect. UUID and DATE become TEXT in SQLite, and BOOLEAN becomes INTEGER. Precision and value checks require review against the actual database.

### Documented constraints and rejected cases

NOT NULL enforces the minimum on the FK host side where appropriate. Minima on the referenced side and N:M need global checks. The generator documents those obligations in SQL comments.

Table-per-type ISA guarantees the parent reference. Totality and disjointness require triggers or application logic. An incompatible independent child PK raises an error. Cycles and multiple inheritance are rejected.

SQL export rejects relationships with other than two participations, nested multivalued aggregates, relationship multivalues, and ambiguous models. Simple aggregate attributes become columns in the aggregate table. If no local key exists, an occurrence index per owner is added. Nested aggregates and external identifiers need further model extensions.

The DDL describes a new schema. Reverse engineering, incremental migrations, synchronization, and database administration require separate features.

## Interaction, history, and rendering

Qt objects handle hit testing, dragging, and double-clicks. Attributes follow their owner unless independently selected. Copying and deletion compute child closure. Deletion also removes affected connections.

Current controls use left-click for selection, left-drag for entities, relationships, attributes, and notes, right-drag for panning, and Shift+left-drag for other selected shapes. Earlier interaction behavior is documented in the changelog. Panning leaves the document intact. The example is available under Help.

Cardinal ports are persistent constraints. Entity endpoints sit at side centers and diamond endpoints at corners. Bends are persistent orthogonal polylines. History commits geometry after scene updates to retain route adaptation when moving nodes.

Formatted notes use [QTextDocument](https://doc.qt.io/qtforpython-6/PySide6/QtGui/QTextDocument.html) in both the scene and exports. The editor formats selections or subsequent input. Text is clipped to the note rectangle.

History stores up to 150 snapshots and discards the redo branch after a new change. Dialogs edit copies and apply changes on confirmation. Opening or creating a document starts fresh history.

Routing evaluates ports and orthogonal paths, penalizing obstacle crossings. It is a local heuristic, so dense diagrams may need manual correction. Auto layout uses a simple grid.

PNG, SVG, and PDF share the scene renderer. Export hides selection and grid, and includes label bounds. PNG uses 2× scale and dimension limits to bound memory use. SVG is vector-based, and PDF uses a page sized to the diagram.

Saving writes a temporary file beside the destination, flushes and fsyncs it, then replaces the final file after completion. Periodic recovery uses the same service.

## Distribution and extensions

tools/build.py runs PyInstaller, bundles examples and notices, and creates an onedir package with an optional onefile mode. The interpreter and libraries are included. [PyInstaller documentation](https://pyinstaller.org/en/stable/operating-mode.html) explains that each target OS requires its own build and verification.

Further distribution priorities include testing target platforms and actual PostgreSQL versions, evaluating performance and usability with students and large schemas, defining policies for indices and advanced ER constructs, and adding installers, signing, notarization where needed, and updates. Introspection, migration, and cloud collaboration would be separate services.

Adding a dialect requires type normalization and DDL rendering with executable tests. A new ER construct requires coordinated model, format migration, validation, scene, and export changes.

Retain dependency notices when distributing. [Qt for Python](https://doc.qt.io/qtforpython-6/commercial/index.html) describes Community and Commercial options. Packaging alone does not resolve licensing requirements. Licensing of the original source must follow its owner's instructions.

## Version 1.0.2 geometry properties

Link stores `source_port`, `target_port` (top/right/bottom/left or auto), and `route_points` for manual polyline vertices. For ownership edges, Node stores `parent_port`, `child_port`, and `connection_points`. These optional fields allow earlier projects to load. The model validates bounds, finite coordinates, and orthogonality. Screen and export use the same geometry.

ISA remains a branch node in the model for compatibility and SQL semantics. It is drawn as a special connection with a child junction, a triangle at the parent end, and a constraint label along the stem.

Interactive controls are outside the document and hidden in exports. The public name is DrawER Studio. Legacy format identifiers and preference keys retain compatibility with previous files and settings.
