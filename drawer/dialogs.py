"""Editor properties and help dialogs.

Dialogs edit copies so cancellation preserves the document.
Domain validation and SQL generation remain in their respective modules."""

from __future__ import annotations

from copy import deepcopy

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
    QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QTextBrowser,
    QVBoxLayout, QWidget,
)

from .model import Document, Link, Node
from .sql import SQL_TYPES, normalize_type
from .richtext import RichTextEditor
from .note_html import MAX_NOTE_TEXT


CARDINALITIES = ("0,1", "1,1", "0,N", "1,N")
KIND_LABELS = {
    "entity": "entity", "relation": "relationship", "attribute": "attribute",
    "multivalue": "multivalued attribute", "isa": "ISA generalization", "text": "note",
}


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def _buttons(dialog: QDialog, accept_label: str = "Apply") -> QDialogButtonBox:
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.button(QDialogButtonBox.StandardButton.Ok).setText(accept_label)
    buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Cancel")
    buttons.rejected.connect(dialog.reject)
    return buttons


def _card_combo(value: str = "0,N") -> QComboBox:
    combo = QComboBox()
    combo.addItems(CARDINALITIES)
    combo.setCurrentText(value if value in CARDINALITIES else "0,N")
    combo.setToolTip(
        "Minimum and maximum relationship occurrences for a single "
        "entity instance. N means many."
    )
    return combo


def _run_dialog(dialog: QDialog) -> bool:
    """Schedule deletion after modal use, releasing signal closures and widgets."""
    try:
        return dialog.exec() == QDialog.DialogCode.Accepted
    finally:
        dialog.deleteLater()


def edit_node(parent: QWidget | None, node: Node, doc: Document | None = None) -> Node | None:
    """Return the edited node or None while preserving the original."""
    result = deepcopy(node)
    dialog = QDialog(parent)
    dialog.setWindowTitle(f"Edit {KIND_LABELS.get(node.kind, 'item')}")
    dialog.setMinimumWidth(460)
    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    rich_editor = None
    if node.kind == "text":
        dialog.setMinimumWidth(660)
        rich_editor = RichTextEditor(node.name, node.text_html)
        name = rich_editor.text_edit
    else:
        name = QLineEdit(node.name)
        # Match persistence limits so opening a legacy item never truncates its name.
        name.setMaxLength(1024)
    name.setObjectName("nodeName")
    name.setPlaceholderText("A descriptive name")
    form.addRow("Text" if node.kind == "text" else "Name", rich_editor or name)
    if rich_editor:
        transparent = QCheckBox("Transparent background")
        transparent.setObjectName("noteTransparent")
        transparent.setChecked(node.note_transparent)
        background = node.note_background
        color_button = QPushButton(background or "Default color")
        color_button.setObjectName("noteBackground")
        reset_color = QPushButton("Reset default color")
        color_controls = QHBoxLayout()
        color_controls.addWidget(color_button)
        color_controls.addWidget(reset_color)

        def set_background(value):
            nonlocal background
            background = value
            color_button.setText(value or "Default color")

        def choose_background():
            chosen = QColorDialog.getColor(QColor(background or "#fff9e7"), dialog, "Note background")
            if chosen.isValid():
                set_background(chosen.name())

        color_button.clicked.connect(choose_background)
        reset_color.clicked.connect(lambda: set_background(None))
        for button in (color_button, reset_color):
            button.setEnabled(not transparent.isChecked())
            transparent.toggled.connect(button.setDisabled)
        form.addRow("Background", transparent)
        form.addRow("Color", color_controls)
    owner = None
    if doc is not None and node.kind in ("attribute", "multivalue", "isa"):
        owner = QComboBox()
        owner.setObjectName("owner")
        owner.addItem("Select an owner…", None)
        allowed = {"entity", "relation", "multivalue"} if node.kind == "attribute" else {"entity"}
        for candidate in doc.nodes:
            if candidate.id != node.id and candidate.kind in allowed:
                owner.addItem(
                    f"{candidate.name} · {KIND_LABELS[candidate.kind]}",
                    candidate.id,
                )
        current = owner.findData(node.parent_id)
        owner.setCurrentIndex(max(0, current))
        if current < 0 or node.parent_id is None:
            owner.setItemText(0, "Missing owner: select…")
        form.addRow("Parent entity" if node.kind == "isa" else "Owner", owner)
    dimensions = QHBoxLayout()
    width = QSpinBox()
    width.setRange(20, 4000)
    width.setValue(round(node.width))
    width.setSuffix(" px")
    height = QSpinBox()
    height.setRange(20, 4000)
    height.setValue(round(node.height))
    height.setSuffix(" px")
    dimensions.addWidget(width)
    dimensions.addWidget(QLabel("×"))
    dimensions.addWidget(height)
    if node.kind != 'isa':
        form.addRow("Dimensions", dimensions)

    cardinality = use_cardinality = None
    data_type = None
    primary = nullable = unique = derived = None
    if node.kind in ("attribute", "multivalue"):
        data_type = QComboBox()
        data_type.setEditable(True)
        data_type.addItems(SQL_TYPES)
        data_type.setCurrentText(node.data_type)
        if node.kind=='multivalue' and doc is not None and doc.attributes(node.id):
            data_type.setEnabled(False)
            data_type.setToolTip('The type is defined by the component attributes of the aggregate.')
        form.addRow("SQL type", data_type)
        primary = QCheckBox("Part of the primary key")
        primary.setObjectName("primaryKey")
        primary.setChecked(node.is_pk and node.kind != "multivalue")
        primary.setEnabled(node.kind != "multivalue")
        primary.setToolTip("Select multiple attributes to define a composite key.")
        nullable = QCheckBox("Allow NULL values")
        nullable.setObjectName("nullable")
        nullable.setChecked(node.nullable)
        unique = QCheckBox("Unique value (UNIQUE)")
        unique.setChecked(node.unique)
        derived = QCheckBox("Derived: excluded from SQL generation")
        derived.setObjectName("derived")
        derived.setChecked(node.derived)
        form.addRow("Constraints", primary)
        form.addRow("", nullable)
        form.addRow("", unique)
        form.addRow("", derived)

        def sync_constraints() -> None:
            if primary.isChecked():
                nullable.setChecked(False)
                derived.setChecked(False)
            nullable.setEnabled(not primary.isChecked())
            derived.setEnabled(not primary.isChecked())

        primary.toggled.connect(sync_constraints)
        sync_constraints()
        if node.kind == "attribute":
            use_cardinality = QCheckBox("Specify cardinality")
            use_cardinality.setObjectName("attributeCardEnabled")
            use_cardinality.setChecked(node.attribute_card is not None)
            cardinality = _card_combo(node.attribute_card or "1,1")
            cardinality.setObjectName("attributeCard")
            form.addRow("Cardinality", use_cardinality)
            form.addRow("", cardinality)

            def sync_cardinality():
                enabled = use_cardinality.isChecked()
                cardinality.setEnabled(enabled)
                allows_key = not enabled or cardinality.currentText() == "1,1"
                if not allows_key:
                    primary.setChecked(False)
                primary.setEnabled(allows_key)

            use_cardinality.toggled.connect(sync_cardinality)
            cardinality.currentTextChanged.connect(sync_cardinality)
            sync_cardinality()


    hierarchy = None
    if node.kind == "isa":
        hierarchy = QComboBox()
        hierarchy.setObjectName('isaType')
        for label, flags in [('Total overlapping (t,s)',(True,False)),
                             ('Total disjoint (t,d)',(True,True)),
                             ('Partial overlapping (p,s)',(False,False)),
                             ('Partial disjoint (p,d)',(False,True))]:
            hierarchy.addItem(label,flags)
        hierarchy.setCurrentIndex(next(i for i in range(4)
            if tuple(hierarchy.itemData(i)) == (node.isa_total,node.isa_disjoint)))
        form.addRow('Hierarchy type', hierarchy)

    notes = QPlainTextEdit(node.notes)
    notes.setPlaceholderText("Description, domain rules, observations…")
    notes.setMaximumHeight(100)
    form.addRow("Note", notes)
    layout.addLayout(form)
    if node.kind == "isa":
        layout.addWidget(_hint(
            "Connect child entities to the ISA branch point. The triangle "
            "always points to the parent. The label uses t/p and d/s. Constraints are documented in the SQL, "
            "but require application checks or triggers."
        ))
    elif node.kind == "multivalue":
        layout.addWidget(_hint(
            "You can add component attributes to the multivalued oval. The aggregate "
            "becomes a separate table with an FK to the owning entity."
        ))
    buttons = _buttons(dialog)
    layout.addWidget(buttons)

    def accept() -> None:
        name_text = rich_editor.toPlainText() if rich_editor else name.text()
        if not name_text.strip():
            QMessageBox.warning(dialog, "Name required", "Enter a name or text.")
            name.setFocus()
            return
        maximum = MAX_NOTE_TEXT if rich_editor else 1024
        if (len(name_text) > maximum or len(notes.toPlainText()) > 16384
                or "\x00" in notes.toPlainText() or "\x00" in name_text):
            QMessageBox.warning(
                dialog, "Invalid text",
                f"The name or text can contain up to {maximum:,} characters. "
                "notes up to 16,384. "
                "Names and notes cannot contain null characters.",
            )
            return
        if owner is not None and owner.currentData() is None:
            QMessageBox.warning(
                dialog, "Owner required",
                "Select a valid owning entity or relationship before confirming.",
            )
            owner.setFocus()
            return
        result.name = name_text.strip()
        if rich_editor:
            try:
                result.text_html = rich_editor.get_html()
                result.note_transparent = transparent.isChecked()
                result.note_background = background
            except ValueError as error:
                QMessageBox.warning(dialog, "Note too complex", str(error))
                return
        if owner is not None:
            result.parent_id = owner.currentData()
        if cardinality is not None:
            result.attribute_card = cardinality.currentText() if use_cardinality.isChecked() else None
        result.width = width.value()
        result.height = height.value()
        result.notes = notes.toPlainText().strip()
        if data_type is not None:
            try:
                normalized = normalize_type(data_type.currentText(), "postgresql")
            except ValueError as exc:
                QMessageBox.warning(dialog, "Invalid SQL type", str(exc))
                data_type.setFocus()
                return
            result.data_type = normalized
            result.is_pk = primary.isChecked()
            result.nullable = nullable.isChecked() and not result.is_pk
            result.unique = unique.isChecked()
            result.derived = derived.isChecked() and not result.is_pk
        if hierarchy is not None:
            result.isa_total, result.isa_disjoint = hierarchy.currentData()
        dialog.accept()

    buttons.accepted.connect(accept)
    name.selectAll()
    name.setFocus()
    return result if _run_dialog(dialog) else None


def edit_link(parent: QWidget | None, link: Link, doc: Document) -> Link | None:
    """Edit the participation cardinality and role of a link."""
    result = deepcopy(link)
    source, target = doc.node(link.source), doc.node(link.target)
    dialog = QDialog(parent)
    dialog.setWindowTitle("Link properties")
    dialog.setMinimumWidth(480)
    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    cards = {}
    if not any(node and node.kind == "isa" for node in (source, target)):
        two_entities = all(node and node.kind == "entity" for node in (source, target))
        for end, node in (("source", source), ("target", target)):
            if node and node.kind == "entity":
                field = end + "_card"
                cards[field] = _card_combo(getattr(link, field))
                form.addRow(f"Cardinality · {node.name}" if two_entities
                            else "Cardinality", cards[field])
    ports = {}
    if any(existing.id == link.id for existing in doc.links):
        for end, node in (("source", source), ("target", target)):
            if node and node.kind in ("entity", "relation", "multivalue"):
                field = end + "_port"
                combo = QComboBox()
                combo.addItem("Automatic", None)
                for label, side in zip(("Top", "Right", "Bottom", "Left"),
                                       ("top", "right", "bottom", "left")):
                    combo.addItem(label, side)
                combo.setCurrentIndex(combo.findData(getattr(link, field)))
                ports[field] = combo
                form.addRow(f"Attacco · {node.name}", combo)
    reset_route = QCheckBox("Recalculate the route automatically")
    if ports and link.route_points:
        form.addRow("", reset_route)
    role = QLineEdit(link.role)
    role.setObjectName("linkRole")
    role.setMaxLength(1024)
    role.setPlaceholderText("For example: manager, subordinate")
    form.addRow("Role / label", role)
    layout.addLayout(form)
    if cards:
        layout.addWidget(_hint("Minimum and maximum participation. 0 = optional, "
                               "1 = exactly one, N = many."))
    buttons = _buttons(dialog)
    layout.addWidget(buttons)

    def accept() -> None:
        for field, combo in cards.items():
            setattr(result, field, combo.currentText())
        changed_ports = any(combo.currentData() != getattr(link, field) for field, combo in ports.items())
        for field, combo in ports.items():
            setattr(result, field, combo.currentData())
        if changed_ports or reset_route.isChecked():
            result.route_points = []
        result.role = role.text().strip()
        dialog.accept()

    buttons.accepted.connect(accept)
    return result if _run_dialog(dialog) else None


def create_relationship(
    parent: QWidget | None, doc: Document
) -> tuple[Node, list[Link]] | None:
    """Create a binary Chen relationship, including two roles for recursive relationships."""
    entities = [node for node in doc.nodes if node.kind == "entity"]
    if not entities:
        QMessageBox.information(
            parent, "Add an entity", "Create at least one entity before the relationship."
        )
        return None
    dialog = QDialog(parent)
    dialog.setWindowTitle("New relationship")
    dialog.setMinimumWidth(520)
    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    name = QLineEdit("Relationship")
    name.setObjectName("relationName")
    name.setMaxLength(120)
    form.addRow("Name", name)
    layout.addLayout(form)
    selectors: list[QComboBox] = []
    cards: list[QComboBox] = []
    roles: list[QLineEdit] = []
    for index in range(2):
        group = QGroupBox(f"Participation {index + 1}")
        group_form = QFormLayout(group)
        selector = QComboBox()
        selector.setObjectName(f"entity{index}")
        for entity in entities:
            selector.addItem(entity.name, entity.id)
        selector.setCurrentIndex(min(index, len(entities) - 1))
        card = _card_combo("0,N")
        card.setObjectName(f"card{index}")
        role = QLineEdit()
        role.setObjectName(f"role{index}")
        role.setMaxLength(120)
        role.setPlaceholderText("Optional. Required to distinguish recursive roles")
        group_form.addRow("Entity", selector)
        group_form.addRow("Cardinality (min, max)", card)
        group_form.addRow("Role", role)
        selectors.append(selector)
        cards.append(card)
        roles.append(role)
        layout.addWidget(group)
    layout.addWidget(_hint(
        "Example: Student (0,N) — Enrollment — Course (0,N) is an N:M relationship. "
        "For a 1:N relationship, the “one” side participates in N occurrences and the "
        "“many” side in just one. If you choose the same entity twice, assign two distinct roles."
    ))
    buttons = _buttons(dialog, "Create relationship")
    layout.addWidget(buttons)
    created: tuple[Node, list[Link]] | None = None

    def accept() -> None:
        nonlocal created
        if not name.text().strip():
            QMessageBox.warning(dialog, "Name required", "Enter the relationship name.")
            name.setFocus()
            return
        first = doc.node(selectors[0].currentData())
        second = doc.node(selectors[1].currentData())
        if first is None or second is None:
            QMessageBox.warning(dialog, "Missing entity", "Select two valid entities.")
            return
        if first.id == second.id:
            role_names = [field.text().strip() for field in roles]
            if not all(role_names) or role_names[0].casefold() == role_names[1].casefold():
                QMessageBox.warning(
                    dialog, "Roles required",
                    "For a recursive relationship, assign two different roles, "
                    "for example manager and subordinate.",
                )
                return
        center_x = (first.x + first.width / 2 + second.x + second.width / 2) / 2
        center_y = (first.y + first.height / 2 + second.y + second.height / 2) / 2
        if first.id == second.id:
            center_y -= 180
        elif abs(first.y - second.y) < 100 and abs(first.x - second.x) < 280:
            center_y -= 150
        relation = Node(
            kind="relation", name=name.text().strip(),
            x=round((center_x - 80) / 20) * 20,
            y=center_y - 40,
            width=160, height=80,
        )
        links = [
            Link(
                source=entity.id, target=relation.id,
                source_card=cards[index].currentText(), target_card="0,N",
                role=roles[index].text().strip(),
            )
            for index, entity in enumerate((first, second))
        ]
        created = relation, links
        dialog.accept()

    buttons.accepted.connect(accept)
    name.selectAll()
    name.setFocus()
    return created if _run_dialog(dialog) else None


class SqlPreviewDialog(QDialog):
    """SQL preview with copy and explicit export."""

    def __init__(self, parent: QWidget | None, sql: str, dialect: str, export_file):
        super().__init__(parent)
        self.setWindowTitle(f"SQL preliminare · {dialect}")
        self.resize(900, 670)
        self.sql = sql
        self.export_file = export_file
        layout = QVBoxLayout(self)
        layout.addWidget(_hint(
            "DDL generated from the ER model. Check names, types, and domain rules "
            "before using it in a real database. Global minimum participation "
            "and ISA constraints that need triggers are described in the comments."
        ))
        self.editor = QPlainTextEdit(sql)
        self.editor.setReadOnly(True)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        layout.addWidget(self.editor, 1)
        actions = QHBoxLayout()
        copy = QPushButton("Copy SQL")
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.sql))
        save = QPushButton("Save .sql…")
        save.clicked.connect(self.save_sql)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        actions.addWidget(copy)
        actions.addWidget(save)
        actions.addStretch()
        actions.addWidget(close)
        layout.addLayout(actions)

    def save_sql(self) -> None:
        path = self.export_file('sql', lambda path: path.write_text(self.sql, encoding='utf-8'), self)
        if path:
            QMessageBox.information(self, "SQL exported", f"Script saved to:\n{path}")


class HelpDialog(QDialog):
    """Local help available offline for students and exercises."""

    def __init__(self, parent: QWidget | None):
        super().__init__(parent)
        self.setWindowTitle("DrawER Studio help")
        self.resize(780, 690)
        layout = QVBoxLayout(self)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        browser.setHtml("""
        <h1>DrawER <span style="color:gray">Studio</span></h1>
        <p>Draw a conceptual Entity–Relationship schema, validate the model, and export
        images or preliminary SQL. Projects are stored locally.</p>
        <h2>Building the diagram</h2>
        <ol>
          <li><b>Entity [1]</b> adds a rectangle. Give the concept a name.</li>
          <li><b>Relationship [2]</b> places a diamond on the canvas. Connect it to entities.
          <b>Relationship wizard / Ctrl+R</b> creates the diamond, participations,
          cardinalities, and roles, including two roles for the same entity.</li>
          <li><b>Multivalued [3]</b> adds a multivalued attribute, such as phone numbers,
          when you click its owning entity.</li>
          <li><b>ISA [4]</b> adds a generalization when you click the parent entity.
          Connect the ISA node to the child entities.</li>
          <li><b>Connect [5]</b> connects the source you click to the target.
          Connect entity–relationship for participation or ISA–entity for a subtype.</li>
          <li><b>Attribute [6]</b> adds an attribute when you click an owning entity or
          relationship. Click a multivalued aggregate to add its components.
          Mark identifiers as <b>primary key</b>.</li>
        </ol>
        <p>Double-click an item to edit its name, notes, dimensions, and, for attributes,
        SQL type and constraints. Derived attributes appear in the diagram and are
        excluded from the SQL.</p>
        <h2>Navigation and editing</h2>
        <ul>
          <li><b>Left-click</b> selects an item. Left-drag an empty area to select a region.
          Drag an attribute or note to move it. Hold <b>Ctrl</b> to extend the selection.</li>
          <li><b>Right-drag</b> pans the view. Left-drag an entity or relationship to move
          it with its attributes. <b>Shift+left-drag</b> moves any selected shape.</li>
          <li>Alignment guides snap edges and centers while moving. Toggle them in
          <b>Diagram → Smart alignment</b>. Drag a selected corner to resize a shape.</li>
          <li><b>Double-click</b> opens properties. <b>Shift+right-click</b> opens the context menu.</li>
          <li>The mouse wheel zooms. Middle-drag or hold Space while dragging to pan.</li>
          <li><b>Delete</b> removes selected items and their links. Deleting an entity also
          removes its attributes.</li>
          <li><b>Ctrl+Z</b> undoes, <b>Ctrl+Shift+Z</b> or <b>Ctrl+Y</b> redoes,
          <b>Ctrl+S</b> saves, and <b>Ctrl+O</b> opens a project.</li>
          <li><b>Ctrl+X</b> cuts, <b>Ctrl+C</b> copies, and <b>Ctrl+V</b> pastes.</li>
          <li><b>Esc</b> cancels the current tool and returns to selection.</li>
        </ul>
        <p>Toggle <b>Grid</b> in the top toolbar to show reference lines on the canvas.
        The grid is hidden in exports.</p>
        <h2>Connections on the canvas</h2>
        <p>Drag an attribute name around its dot to reposition it.</p>
        <p>Hover over an object and drag one of its arrows to another object to connect them.
        Drag a cardinality, role, or ISA label directly to move it. Select a link to show
        attachment circles and bend squares. Circles snap to an entity side center or
        a diamond corner. Squares move bends. Align centers from the Diagram menu for
        straight connections. Shift+right-click a link to reset its automatic route.</p>
        <h2>ISA hierarchies</h2>
        <p>The triangle points to the parent. Children connect to the branch point.
        Choose <b>(t,s)</b> total overlapping, <b>(t,d)</b> total disjoint,
        <b>(p,s)</b> partial overlapping, or <b>(p,d)</b> partial disjoint.
        The notation retains s for overlapping and d for disjoint.</p>
        <h2>Formatted notes</h2>
        <p><b>Note [7]</b> adds text to the diagram. In note properties, select text and
        apply <b>bold</b>, <i>italic</i>, <u>underline</u>, or strikethrough. Choose font,
        size, color, alignment, and lists. Use <b>Ctrl+B</b>, <b>Ctrl+I</b>, and
        <b>Ctrl+U</b> for formatting. Formatting is retained in projects and exports.</p>
        <h2>Reading cardinalities</h2>
        <p>Read (min,max) at the entity end. It describes how many occurrences of the
        relationship each entity instance participates in. (0,1) is optional and at
        most one, (1,1) mandatory and exactly one, (0,N) optional and many,
        and (1,N) mandatory and at least one.</p>
        <p>For example, Teacher (0,N) — Teaches — Course (1,1) means a teacher can teach
        multiple courses and each course has exactly one teacher.</p>
        <h2>From ER to SQL</h2>
        <p>Entities become tables. Key attributes define primary keys, including composite
        keys. A 1:N relationship becomes a foreign key on the N side. N:M becomes a
        junction table, and 1:1 uses a unique foreign key. Relationship attributes follow
        the same mapping. Multivalued entity attributes become separate tables.</p>
        <p>ISA uses table-per-type: each child primary key also references its parent.
        Totality and disjointness need additional checks, such as triggers or application
        logic. Minimum participation may require constraints beyond foreign keys.</p>
        <p>Validation reports incomplete or ambiguous schemas. Relationships with more
        than two participations and unsupported nested aggregates require explicit
        restructuring before SQL export.</p>
        <h2>Saving and exporting</h2>
        <p><b>.erdraw</b> retains the editable project. JSON projects from the web version
        can also be opened. PNG has a white background and is cropped to the content.
        SVG retains vector quality. PDF uses a page sized to the diagram.
        SQL export supports SQLite and PostgreSQL. Save the current project before
        exporting. The suggested export name follows the saved project name.
        Save and export directories are remembered separately.</p>
        """)
        layout.addWidget(browser, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.button(QDialogButtonBox.StandardButton.Close).setText("Close")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
