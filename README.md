# DrawER Studio

DrawER Studio is a desktop editor for Entity–Relationship (ER) diagrams. It is designed for database students, teachers, and anyone who models database schemas before implementing them.

## Features

- **ER modeling.** Draw entities, relationships, attributes, keys, and multivalued aggregates. Model 1:1, 1:N, and N:M relationships with minimum and maximum cardinalities in Chen notation.
- **ISA hierarchies.** Model total or partial, disjoint or overlapping specializations.
- **Direct editing.** Resize shapes from their corners, move cardinalities and labels, and adjust connection attachment points and bends.
- **Formatted notes.** Add text with bold, italic, underline, colors, and lists.
- **Saving and exporting.** Store editable projects in `.erdraw` format. Export PNG with a white background cropped to the content, SVG, or PDF. Generate preliminary SQL for SQLite and PostgreSQL.
- **Learning tools.** Follow the contextual guide or try exercises with optional hints in the **Help** menu, which also contains the university example.

## Canvas controls

- **Left-click** selects an object. Left-drag an empty area to select a region. **Right-drag** pans the view.
- **Left-drag** moves an attribute. **Shift+left-drag** moves other selected shapes. Select a connection to drag its attachment points, segments, and labels.
- Drag an attribute name around its dot. To move the dot or a note, drag the item itself.
- Toggle **Grid** in the top toolbar to show reference lines. They are hidden in exports. Note properties let you choose a transparent background or a custom color.
- Attributes can attach anywhere along their owner's outline. Their properties let you enable cardinality and choose (0,1), (1,1), (0,N), or (1,N).

Left-drag an entity or relationship to move it together with all its attributes. Smart guides snap edges and centers during movement. Toggle them from **Diagram → Smart alignment**.

The default diagram font is **Computer Modern Roman**, using the bundled **CMU Serif** Unicode variant. SVG references the font, while PDF and PNG retain their appearance on other systems.

## Running on Linux

The portable **1.0.9** package for Linux x86_64 was verified on Zorin OS 18.1, based on Ubuntu 24.04. Extract the entire archive and launch **DrawER Studio** from the extracted directory. Keep the `_internal` subdirectory next to the executable. The package includes the runtime.

## Running from source

Use **Python 3.11 or later** and the dependencies in `requirements.txt`. From the project directory, run the following on Linux or macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

On Windows, use PowerShell:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Open a project directly with `python main.py path/to/project.erdraw` or load the university example with `python main.py --demo`. The distributed executable was verified on Linux. Windows and macOS require dedicated builds and checks.

## Tests and builds

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python tools/build.py
```

The build uses PyInstaller and creates the package in `dist/DrawER Studio/`. On Linux, install it with `sh tools/install_linux.sh "dist/DrawER Studio" 1.0.9` and launch it from the desktop shortcut. Release sources are published on `main`.

## Saving and exporting

Save the project in `.erdraw` format before exporting. The suggested PNG, SVG, PDF, or SQL filename follows the saved project name. The app remembers the last save directory and the last successful export directory separately.

## SQL export

Generated SQL is a starting point for a relational schema. Review types, keys, and constraints before using it in a real database. Some rules, such as totality and disjointness in ISA hierarchies, may require triggers or application checks.

## Issues and contributions

To report a problem, open an **Issue** with the version, operating system, reproduction steps, and expected result. If an example file is needed, attach a diagram without confidential data. Suggestions and pull requests are welcome.

## License

DrawER Studio is distributed under the [MIT License](LICENSE).
