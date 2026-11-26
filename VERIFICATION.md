# DrawER Studio 1.0.9 verification

Original verification date was 10 November 2026. The environment was Zorin OS 18.1 (Ubuntu 24.04 base), Linux x86_64, glibc 2.39, Python 3.12.3, and PySide6/Qt 6.12.0.

## Recorded results

- **193 automated tests passed**, covering the domain, dialogs, rendering, navigation, notes, routing, and Studio interactive workflows.
- Verified required .erdraw saving before export, suggested names based on the saved file, and separate save/export directory persistence across sessions. Cancellation and failed writes preserve remembered directories.
- Verified dragging relationships with their attributes, updating entity connections, and undo.
- Verified grouped movement of entities, attributes, and multivalued components, including when selected together.
- Verified center snapping, temporary guides, undo, and Esc.
- Verified CMU Serif in names and notes.
- Verified attribute-name movement around the dot, persistence, and undo.
- Grid visibility changes the canvas preview. PNG and SVG remain identical with the grid enabled or disabled.
- Verified note dragging, background color, transparency, and project persistence.
- Verified left-drag movement of attributes and multivalued attributes, connection updates, and undo.
- Verified left-button region selection, right-button navigation, Shift+left shape movement, and segment dragging.
- Verified free attribute attachment and cardinalities after saving, reopening, and pasting. Executed DDL for a (1,N) attribute on SQLite.
- Saving and reopening update the default title to the filename. Copy/paste preserves item names.
- Connection arrows appear on hover. Dialogs request only applicable cardinalities.
- Verified corner resizing, undo/redo, and cardinality, role, and ISA label persistence through Qt interactions.
- Checked dark-theme PNG exports for white background, opacity, and cropping, including labels moved outside shape bounds.
- Verified first-launch guidance, skipping/reopening the guide, opening exercises, and retaining the current diagram while reading a prompt.
- Verified stability over 500 scene rebuilds across 100 windows.
- Tested attachment handles on all four sides/corners for both endpoints. Saving, reopening, and undo/redo preserve choices.
- Verified movable bends with fixed endpoints and orthogonal segments, center alignment without steps for older shapes of different heights, and no accumulating vertices over 1,000 manual-route updates.
- Connection arrows work without activating Connect. Esc and focus loss cancel incomplete gestures without altering the document.
- Verified all four ISA types, correct labels, triangles pointing to parents, and no cardinality on branches. Branch properties edit the hierarchy.
- Verified multivalued aggregate attributes in the editor and through SQLite DDL execution, with local keys tied to the owner.
- Tested Ctrl+X from the keyboard with children and external edges. Paste and undo restore the graph. Pasting attributes into another project creates no missing structural references in history.
- Editor controls and arrows are excluded from exports.
- Verified PNG, SVG, and PDF through rasterization. Formatted text, saving, copying, and history continue to work.
- Verified the DrawER Studio window name and version under Help → About.
- Renaming retains access to the previous version's recovery copy.
- Visually inspected the main interface, branding, ISA, and aggregate.
- Verified startup and exports from source and the standalone Linux executable.

## Repeating the checks

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python main.py --smoke-test --output-dir verification
python tools/build.py
"dist/DrawER Studio/DrawER Studio" --smoke-test --output-dir verification-binary
python tools/package_release.py
```

The project `verification-studio/studio.erdraw` shows a total overlapping hierarchy and a two-component aggregate. Previews are in the same directory. Release archive SHA256 checksums are written to `release/`.

## Verification limits

Automated GUI checks use Qt offscreen. PostgreSQL was verified through DDL generation without execution on a real server. Windows, macOS, and other Linux distributions require dedicated builds and checks.

SQL remains preliminary. ISA totality/disjointness, some participation minima, and semantic uniqueness of aggregate tuples require application rules or triggers. Automatic routing is heuristic. Manual routing provides explicit paths that may also need adjustment in congested diagrams.

## English localization verification

On 26 November 2026, all **195 automated tests passed**, including checks that saved web-import warnings remain available with both legacy Italian and English notes. The source smoke test completed startup, rendering, PNG, SVG, PDF, project saving, and SQLite/PostgreSQL SQL export. The English main window was also inspected visually. This verification covers the updated source, with the original standalone-binary checks recorded above.
