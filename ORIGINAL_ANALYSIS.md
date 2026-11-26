# DrawER source analysis and refactoring plan

## Reviewed material and entry point

All twelve files supplied in `/home/mattia/Scrivania/DrawER` were reviewed, including `index.html`, `style.css`, `script.js`, and the nine modules in `js/`. Original files were preserved.

The actual entry point is `index.html:57`, which loads **only js/main.js** as a module. The earlier monolithic `script.js` has some more complete features, but is not executed by the supplied page. The analysis distinguishes the active implementation from unused code.

## Available features

The active version renders rectangular entities, diamond relationships, attributes with a primary-key marker, ISA hierarchies, and orthogonal connections. It supports dragging, Ctrl or rectangular multiselection, a 20-pixel grid, deletion, light/dark themes, history of up to 50 states, JSON .erdraw saving/loading, and PNG export. ISA supports the four partial/total and disjoint/overlapping combinations (`js/modal.js:37`).

There is no relational model yet. Connections are graphic objects without cardinalities, roles, or constraints. Attributes have names and PK flags without SQL types, nullability, or uniqueness. SQL generation is absent.

## Significant issues

1. **SVG is unimplemented.** `js/io.js:107–129` writes a header, background, and style without objects or connections, producing an empty image.
2. **The multivalue tool is inactive.** `js/main.js` sets multivalue mode, but `js/events.js:61–82` has no creation branch. The class exists and imported objects render.
3. **Regressions from the monolith.** The active version lacks double-click renaming, PK editing, free text creation, shape resizing, and panning. Those features exist in `script.js:350–504`.
4. **Orphan references after deletion.** `js/events.js:21–28` removes selected objects and links while leaving attributes and ISA pointing to deleted parents. The monolith used a direct cascade (`script.js:506`).
5. **Inconsistent child movement.** Attributes do not follow their entity automatically. Only ISA implements updatePosition. Attribute construction places them at the click inside the entity (`js/classes.js`), while the monolith placed them outside and prevented dragging them inside the parent.
6. **Incomplete ISA restoration.** `js/io.js:42–50` reconstructs ISA without restoring the saved endPoint, so default geometry replaces the endpoint.
7. **Weak input validation.** The format lacks versioning, stable IDs, property validation, index checks, and reference checks. Errors often appear only in the console. Loading keeps old history and may retain stale selection references.
8. **PNG clipping.** Bounds use x, y, w, h without actual attribute-label or ISA endpoint extents, potentially clipping content (`js/io.js:91–102`).
9. **Connections lack semantics.** Incompatible objects, duplicate edges, and self-links without roles are allowed. The L/Z routing does not avoid obstacles (`js/pathfinding.js`).
10. **Fixed canvas.** `index.html:35` defines a 2000×1500 area without zoom, fit-to-window, or navigation suited to large schemas.

## Original .erdraw format

The unversioned JSON document has two arrays (`js/io.js:7–24`).

```json
{
  "objects": [
    {"x": 100, "y": 100, "name": "Customer", "type": "entity", "w": 120, "h": 60},
    {"name": "id", "type": "attribute", "x": 80, "y": 60, "isPK": true, "parentIdx": 0},
    {"type": "isa", "parentIdx": 0, "label": "(p,d)", "stemHeight": 60,
     "x": 160, "y": 160, "endPoint": {"x": 160, "y": 220}}
  ],
  "links": [{"srcIdx": 0, "tgtIdx": 2}]
}
```

| Type | Specific properties | Meaning |
| --- | --- | --- |
| entity | name, x, y, w, h | Entity |
| relation | name, x, y, w, h | Graphic relationship without cardinality |
| multivalue | name, x, y, w, h | Standalone oval without required ownership |
| text | text, optional name, x, y, w, h | Free text note |
| attribute | name, isPK, parentIdx, x, y | Attribute associated with another object by index |
| isa | parentIdx, label, stemHeight, angle, optional endPoint, x, y, sometimes w, h | Hierarchy with geometry differing between implementations |
| link | srcIdx, tgtIdx | Object indices without IDs or metadata |

The monolith serializes the same lists, storing ISA geometry with angle and stemHeight. The modular version primarily uses endPoint. The new importer must accept both, convert indices to stable IDs, validate references and numbers, preserve names and coordinates, and explain missing semantics. Original cardinalities were never saved. Types, nullability, and constraints also require explicit settings.

## Feature parity matrix and architectural goals

The desktop column describes the rewrite goals. Delivered features and usage are documented in the README.

| Feature | Active js/* version | script.js monolith | Python/Qt desktop goal |
| --- | --- | --- | --- |
| Chen entities and relationships | Yes | Yes | Preserve with a separate semantic model |
| Attributes and PK | Basic properties | Also editable | Types, nullability, uniqueness, composite keys |
| Multivalued attributes | Class and button, no creation | Creation and children | Explicit creation and representation, SQL mapping where defined |
| ISA | Four categories, movable endpoint | Four categories, rotation, length | Preserve categories and references, document SQL limitations |
| Free notes | Class/import only | Background double-click | Dedicated tool |
| Rename and edit | Missing from active events | Double-click | Consistent inspector and dialogs |
| Resize | Missing for shapes | Available | Editable dimensions and readable text |
| Multiple selection and movement | Yes | Yes | Preserve with correct geometric cascading |
| Child deletion | Missing | Direct cascade | Cascade over all references |
| History | Up to 50 states | Missing | Undo/redo for complete operations |
| Navigation | Fixed canvas, no zoom | Right-drag pan, no zoom | Zoom, pan, fit |
| Theme | Light/dark | Light/dark | Consistent themes including dialogs |
| .erdraw saving | Unversioned JSON | Unversioned JSON | Versioned JSON and safe writes |
| Legacy import | Fragile | Fragile | Validated import of both variants |
| PNG | Approximate cropping | Available | Complete bounds including labels |
| SVG | Empty file | Unimplemented button | Actual vector export |
| 1:1, 1:N, N:M cardinalities | Missing | Missing | Explicit min/max on roles |
| SQL | Missing | Missing | Preliminary DDL and warnings for undetermined choices |
| Educational validation | Missing | Missing | Contextual errors and guidance |
| Executable distribution | Browser | Browser | Reproducible platform-specific desktop package |

## Recommended architecture

The **Python with Qt/PySide6** rewrite retains graphical interaction while using a selectable-object scene. The GUI-independent data model uses stable IDs. The interface presents state, while services handle validation, persistence, and SQL generation. History records atomic operations or complete snapshots, and graphical modules do not own the semantics.

This supports checking formats and conversions without opening a window, creating reproducible university examples, and adding exporters or dialects. A desktop wrapper around the old page would retain the listed regressions and still need ER semantics, cardinalities, and SQL conversion.

Migration stages cover source inventory and useful behaviors, versioned format and importer, Qt scene and inspector, constraints and relational mapping, exports, data/DDL/interaction tests, and platform-specific packaging. Original sources remain reference material.

## Professional-use limitations

- Conceptual-to-relational DDL is **preliminary**. Surrogate keys, hierarchies, composite/multivalued attributes, n-ary relationships, totality, and cross-relation constraints need an explicit policy or human review. Unsupported constructs must produce warnings.
- Minimum participation on the inverse FK side and total participation of all objects in a relationship generally require more than PK/FK/UNIQUE constraints. Generated constraints must be distinguished from documented obligations.
- An exporter does not imply database connections, introspection, incremental changes, synchronization, or existing-data management.
- Each declared dialect needs tests for SQL compatibility, reserved names, FK cycles, identifiers, types, and DDL order. Passing on one engine does not verify another.
- ISA and educational extensions must remain visible when automatic mapping is limited. Legacy import cannot invent missing cardinalities or types.
- Each target OS needs a dedicated build and verification. Signing, notarization, installers, and automatic updates are separate work.
- Qt/PySide6 and packaged applications require checking dependency licenses and preserving notices. The supplied original files alone did not establish a source license.
- Large business schemas require further performance and usability checks with real datasets. The rewrite does not imply simultaneous collaboration, user management, auditing, or formal schema certification.
