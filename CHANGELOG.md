# DrawER Studio changelog

## Unreleased

- Translate the interface, help, examples, diagnostics, and repository documentation into English.

## 1.0.9

- Require saving current changes to the .erdraw project before exporting and suggest the project name for the exported file.
- Remember the last save and export directories separately.

## 1.0.8

- Left-drag relationships together with their attributes.

## 1.0.7

- Drag entities directly with all their attributes.
- Add smart guides for edge and center alignment while moving.
- Bundle Computer Modern Roman (CMU Serif) as the default diagram font.

## 1.0.6

- Drag attribute names around their dots.
- Show or hide canvas reference lines with the **Grid** button.
- Drag notes with the left mouse button and choose transparent or custom-colored backgrounds.

## 1.0.5

- Left-drag simple and multivalued attributes.

## 1.0.4

- Left-click selects an object or region. Right-drag pans. Shift+left-drag moves shapes.
- Attach attributes freely along their owner's outline. Optional cardinalities appear on the connection and are saved in the project.
- Map repeatable entity attributes to separate SQL tables.
- Add segment handles and link properties for selecting attachment sides and resetting automatic routes.

## 1.0.3

- Update the default project title to the filename when saving.
- Show only applicable cardinalities in connection dialogs. Display connection arrows on hover.
- Resize entities, relationships, multivalued aggregates, and notes by dragging corners. Move cardinalities, roles, and ISA labels by dragging their text.
- Preserve original names when pasting items.
- Export PNG with a white background cropped to the diagram bounds.
- Show a skippable learning guide on first launch, available again from **Help**. Add three exercises with optional hints to the same menu.

## 1.0.2 — DrawER Studio

- Left-click selects objects and allows moving them. Drag the background to navigate. Right-click and rectangular selection remain available in this version.
- Add handles at entity side centers and diamond corners, plus orthogonal bend controls. Save, copy, and restore attachments and routes through history.
- Use center snapping and alignment commands to remove steps between aligned entities and relationships. Give new shapes a shared standard height.
- Add translucent arrows for creating connections directly on the canvas. Hide editor controls in exports.
- Render ISA as a special connection with child branches, a triangle pointing to the parent, and (t,s), (t,d), (p,s), or (p,d) labels. Choose the type in properties.
- Allow attributes to belong to multivalued aggregates. Map simple aggregates to tables with component columns, an owner FK, and a local key or occurrence index.
- Cut nodes and links with Ctrl+X, preserving names, children, and references when pasting in the same project.
- Name the app and executable **DrawER Studio**. Show Studio in gray in the branding, and version information in the About dialog.

## 1.0.1 — Navigation and notes

- Pan with left-drag. Right-click selects objects, right-drag selects a region, and Ctrl+right-click toggles selection. Move selected objects with left-drag.
- Format diagram notes with bold, italic, underline, strikethrough, font, size, color, alignment, and lists. Preserve formatting in projects and PNG, SVG, and PDF exports.
- Place the university example in **Help → Examples**. Focus the workspace and initial hints on the current project.
- Preserve relative offsets of imported off-grid attributes when moving their owning entity.
- Show the version in the window title and release archive names. Keep previous archives available.

Earlier projects remain readable. Formatted notes require DrawER Desktop 1.0.1 or later.

## 1.0.0 — First desktop version

Native ER editor, cardinalities, attributes and composite keys, ISA, web project import, validation, history, image exports, and preliminary SQLite/PostgreSQL DDL. See [ORIGINAL_ANALYSIS.md](ORIGINAL_ANALYSIS.md) for the web app analysis.
