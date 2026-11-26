"""Learning guide and exercise prompts for use on the canvas."""
from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QDockWidget, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .model import Document, Node


LESSONS = (
    ("Identify the entities", "Choose Entity or press 1. Click the canvas and enter "
     "a name for the object you want to model, such as Customer."),
    ("Add an identifier", "Press 6 and click the entity. Add an attribute "
     "such as customer_id and mark it as a primary key."),
    ("Connect two concepts", "Create a second entity and use the Relationship wizard. Decide "
     "how many times each instance of each entity can participate."),
    ("Check the result", "Press F7 to validate the schema. To keep the "
     "diagram, press Ctrl+S or choose PNG from the Export menu."),
)


@dataclass(frozen=True)
class Exercise:
    title: str
    entities: tuple[str, ...]
    prompt: str
    hint: str

    def starter(self):
        nodes = [Node(name=name, x=160 + index * 300, y=240)
                 for index, name in enumerate(self.entities)]
        return Document(title=self.title, nodes=nodes)


EXERCISES = (
    Exercise("Customers and orders", ("Customer", "Order"),
             "Each order belongs to one customer. A customer can place multiple orders. "
             "Add a key to each entity, draw the relationship, and set its cardinalities.",
             "Customer participates with (0,N) and Order with (1,1). The foreign key belongs in Order."),
    Exercise("Students and courses", ("Student", "Course"),
             "Each student can enroll in multiple courses, and each course can have multiple students. "
             "Record the date of each enrollment and validate the schema.",
             "Use an Enrollment relationship with (0,N) at both ends. The date is an attribute "
             "of the relationship and belongs in the junction table."),
    Exercise("People and contact details", ("Person", "Student", "Worker"),
             "A person can be a student, a worker, both, or neither. "
             "Each person can have multiple contact details, each with a type and value. Draw the "
             "hierarchy and the multivalued aggregate.",
             "Choose partial overlapping ISA (p,s). Connect Student and Worker to the "
             "branch. Add type and value to the ContactDetails multivalued aggregate of Person."),
)


class LearningDock(QDockWidget):
    starter_requested = Signal(object)

    def __init__(self, parent):
        super().__init__("Learning guide", parent)
        self.setAllowedAreas(Qt.TopDockWidgetArea | Qt.BottomDockWidgetArea)
        self._step = 0
        self._exercise = None
        panel = QWidget()
        layout = QVBoxLayout(panel)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.description = QLabel()
        self.description.setWordWrap(True)
        self.description.setTextFormat(Qt.PlainText)
        self.context = QLabel()
        self.context.setWordWrap(True)
        self.context.setTextFormat(Qt.PlainText)
        self.context.setObjectName("muted")
        for label in (self.title, self.description, self.context):
            layout.addWidget(label)
        buttons = QHBoxLayout()
        buttons.addStretch()
        self.starter = QPushButton("Open starter diagram")
        self.tip = QPushButton("Show hint")
        self.back = QPushButton("Back")
        self.next = QPushButton("Next")
        self.skip = QPushButton("Skip guide")
        for button in (self.starter, self.tip, self.back, self.next, self.skip):
            buttons.addWidget(button)
        layout.addLayout(buttons)
        self.starter.clicked.connect(self._request_starter)
        self.tip.clicked.connect(self._toggle_tip)
        self.back.clicked.connect(self._previous_lesson)
        self.next.clicked.connect(self._next_lesson)
        self.skip.clicked.connect(self.hide)
        self.setWidget(panel)
        self.hide()

    def start_tutorial(self):
        self._step = 0
        self._exercise = None
        self.setWindowTitle("Learning guide")
        self._show_lesson()
        self.show()
        self.raise_()

    def open_exercise(self, exercise):
        self._exercise = exercise
        self.setWindowTitle("Practice exercise")
        self.title.setText(exercise.title)
        self.description.setText(exercise.prompt)
        self.context.hide()
        self.tip.setText("Show hint")
        self._set_buttons(exercise=True)
        self.show()
        self.raise_()

    def update_context(self, scene):
        if self._exercise is not None:
            return
        mode_help = {
            'entity': 'Click the canvas to place the new entity.',
            'attribute': 'Click the object that owns the attribute.',
            'connect': 'Click the source, then the object to connect.',
            'isa': 'Choose the parent of the hierarchy and set the specialization type.',
        }
        selected = scene.selectedItems()
        item = selected[0] if len(selected) == 1 else None
        if scene.mode in mode_help:
            message = mode_help[scene.mode]
        elif getattr(getattr(item, 'node', None), 'kind', None) == 'entity':
            message = 'Entity selected. Add a key or use an arrow to connect it.'
        elif getattr(item, 'link', None):
            message = 'Link selected. Double-click to edit its properties.'
        else:
            message = 'Try the guide steps directly on the canvas.'
        self.context.setText(message)

    def _set_buttons(self, *, exercise):
        self.starter.setVisible(exercise)
        self.tip.setVisible(exercise)
        self.back.setVisible(not exercise)
        self.next.setVisible(not exercise)
        self.skip.setText("Close exercise" if exercise else "Skip guide")

    def _show_lesson(self):
        title, description = LESSONS[self._step]
        self.title.setText(f"{self._step + 1}/{len(LESSONS)}  {title}")
        self.description.setText(description)
        self.context.show()
        self._set_buttons(exercise=False)
        self.back.setEnabled(self._step > 0)
        self.next.setText("Finish" if self._step == len(LESSONS) - 1 else "Next")

    def _previous_lesson(self):
        self._step -= 1
        self._show_lesson()

    def _next_lesson(self):
        if self._step == len(LESSONS) - 1:
            self.hide()
        else:
            self._step += 1
            self._show_lesson()

    def _request_starter(self):
        self.starter_requested.emit(self._exercise)

    def _toggle_tip(self):
        visible = self.context.isHidden()
        self.context.setText(self._exercise.hint)
        self.context.setVisible(visible)
        self.tip.setText("Hide hint" if visible else "Show hint")
