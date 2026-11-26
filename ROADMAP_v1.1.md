# DrawER Studio — proposed v1.1 roadmap

The goal is to make diagram editing faster and the transition from conceptual to relational design clearer. DrawER remains a local ER editor for learning and professional schema design.

This is a development proposal. Listed features were not implemented at the time of this roadmap. **P0** is the priority core, **P1** recommended additions, and **P2** deferrable if release scope becomes too large. **S/M/L** indicates relative effort, not calendar estimates.

## Baseline — v1.0.3

Three testing requests were addressed in v1.0.1 before this roadmap.

1. Left-drag navigation and right-click selection while retaining movement of selected objects.
2. Formatted diagram notes preserved in files and exports.
3. A university example under **Help → Examples**, outside the everyday workspace.

v1.0 already includes cardinalities, composite keys, multivalued attributes, ISA, history, search, automatic recovery, simple layout, and JSON, PNG, SVG, PDF, and SQLite/PostgreSQL SQL exports. v1.1 extends those capabilities.

v1.0.2 added left-click selection, manual attachments and bends, connection arrows, arrow-based ISA, multivalued aggregates, and Ctrl+X. v1.0.3 added corner resizing, movable labels, contextual learning guidance, and Help exercises. See [CHANGELOG.md](CHANGELOG.md).

## Seven recommended improvements

| # | Priority / effort | Implementation and benefit | Acceptance criteria |
| --- | --- | --- | --- |
| 1 | **P0 · M** | **Canvas alignment guides.** Temporary references align nearby items while moving or resizing. | Guides appear near edges and centers and disappear after the gesture. Geometry persists in projects and exports. |
| 2 | **P0 · L** | **Parallel connection distribution.** Separate overlapping paths and reduce crossings in dense diagrams. | Routes remain orthogonal. Attachments, bends, and labels survive undo/redo, reopening, and export. |
| 3 | **P0 · M** | **More robust project handling.** Recent files, per-document recovery, and detection of external changes before overwriting. | Two documents in separate instances have separate recovery copies. Recovery identifies the correct document. External changes are detected before overwriting. |
| 4 | **P1 · L** | **Derived relational schema preview.** Show tables, PKs, FKs, and junction tables beside the diagram. Allow explicit 1:1 FK placement when both mappings are valid. | Selecting a table highlights its ER source. The 1:1 choice is saved. Preview and SQL share a transformation, and the derived view does not automatically edit the conceptual model. |
| 5 | **P1 · M** | **Dialect-specific SQL validation.** Explain types, identifiers, and unenforced constraints. Test against an actual PostgreSQL server. | Sample schemas run on SQLite and PostgreSQL. Unsupported types and invalid names are associated with the affected item. Export reports every ungenerated constraint. |
| 6 | **P1 · M** | **Learning explanations and feedback.** Explain selected cardinalities, distinguish hints from SQL errors, and provide exercise feedback. | Selecting a participation explains its cardinality. Optional feedback compares the schema with exercise goals. |
| 7 | **P2 · M** | **Large-schema minimap.** Optional compact view showing the viewport and clickable navigation to distant areas. | Pan, zoom, and movement update the viewport without editing the document. The minimap can be hidden and is excluded from exports. A 100-entity example remains navigable. |

## Implementation order

### Milestone 1 — Editor and project protection

Implement **1 and 3**, first consolidating v1.0.1 interactions. Introduce persistent properties with migration and existing-file tests. Exit criteria include reopening old and new projects without losing content or formatting, with recovery isolated by document.

### Milestone 2 — Connection control

Implement **2** and measure small and dense diagrams before and after. Automatic routing, manual correction, node movement, and history must work together, with exports matching displayed connections.

### Milestone 3 — Conceptual to relational

Implement **4 and 5** using a shared intermediate representation for preview and SQL. Verify 1:1, 1:N, N:M, recursive relationships, composite keys, and ISA against both databases. Explain every choice and limitation before export.

### Milestone 4 — Learning tools and release

Implement **6** and add **7** if scope allows. Try workflows with students and designers and resolve ambiguities. Check keyboard navigation, focus, contrast, and high-density displays. Build and test each supported platform and publish a compatibility matrix.

## Beyond v1.1

- **Advanced ER constructs.** Composite attributes, weak entities, external identifiers, ternary relationships, and further ISA strategies need coordinated notation, model, validation, and mapping decisions.
- **Physical design.** Configurable indices, domain constraints, composite UNIQUE, MySQL/MariaDB, and naming policies should build on the relational representation.
- **Reverse engineering and migrations.** DDL/metadata import and schema-version comparison are separate design features.
- **Collaboration and distribution.** Revision comparison, sharing, automatic updates, and signed installers follow explicit decisions on required platforms and distribution.

Recommended v1.1 scope is **1–6**. The minimap can be deferred first. Advanced ER constructs warrant a dedicated release.
