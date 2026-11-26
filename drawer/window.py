"""Main window coordinating application commands, the model, and the scene."""
import copy
import json
import math
import os
import sys
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QStandardPaths, QSettings
from PySide6.QtGui import QAction, QActionGroup, QKeySequence, QFont
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGridLayout, QLabel, QPushButton, QToolBar, QToolButton, QDockWidget, QTreeWidget,
    QTreeWidgetItem, QLineEdit, QFrame, QFileDialog, QMessageBox, QMenu, QListWidget,
    QListWidgetItem, QInputDialog)

from .model import DEFAULT_TITLE, Document, Node, Link, new_id
from .storage import load_document, save_document
from .validation import validate
from .sql import generate_sql, SqlExportError
from .history import History
from .scene import DiagramScene, DiagramView, NAMES
from .dialogs import edit_node, edit_link, create_relationship, SqlPreviewDialog, HelpDialog
from .learning import LearningDock, EXERCISES
from .exports import export_diagram
from .theme import apply_theme
from . import __version__, APP_NAME


def resource_root():
    root=Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent.parent))
    return root if (root/'examples').exists() else Path(__file__).resolve().parent


def project_title(title, path, previous_path=None):
    if not title.strip() or title.strip().casefold() == DEFAULT_TITLE.casefold():
        return path.stem
    if previous_path and title == previous_path.stem:
        return path.stem
    return title


class MainWindow(QMainWindow):
    def __init__(self, document=None, path=None, recovery=True):
        super().__init__()
        self.path = Path(path) if path else None
        self.document = document or Document()
        if self.path:
            self.document.title = project_title(self.document.title, self.path)
        self.history = History(self.document)
        self.saved_signature = History.signature(self.document)
        self.clipboard = None
        self.clipboard_is_cut = False
        self.settings = QSettings('DrawER', 'DrawER Desktop')
        self.dark = self.settings.value('dark', False, type=bool)
        self._recovery_enabled = recovery
        self.recovery_path = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation)) / 'recovery.erdraw'
        legacy_recovery=self.recovery_path.parent.parent/'DrawER Desktop'/'recovery.erdraw'
        if recovery and not self.recovery_path.exists() and legacy_recovery.exists():
            # The new public name must retain access to recovery from a
            # previous session. Manage that file until the project is saved.
            self.recovery_path=legacy_recovery
        self.setMinimumSize(1000,680)
        self.resize(1440,900)
        self.scene = DiagramScene(self.document, self)
        self.scene.show_grid = self.settings.value("showGrid", False, type=bool)
        self.scene.smart_alignment = self.settings.value("smartAlignment", True, type=bool)
        self.view = DiagramView(self.scene, self)
        self.actions, self.mode_buttons = {}, {}
        self._build_actions()
        self._build_central()
        self._build_left_panel()
        self._build_inspector()
        self._build_issues()
        self.learning = LearningDock(self)
        self.addDockWidget(Qt.BottomDockWidgetArea, self.learning)
        self.learning.starter_requested.connect(self.open_exercise_starter)
        self._build_menu_toolbar()
        self.hint_label = QLabel()
        self.count_label = QLabel()
        self.zoom_label = QLabel('100%')
        self.statusBar().addWidget(self.hint_label,1)
        self.statusBar().addPermanentWidget(self.count_label)
        self.statusBar().addPermanentWidget(self.zoom_label)
        self.scene.hint.connect(self.hint_label.setText)
        self.scene.changed_by_user.connect(self.commit)
        self.scene.edit_requested.connect(self.edit_object)
        self.scene.create_requested.connect(self.create_object)
        self.scene.connect_requested.connect(self.connect_objects)
        self.scene.direct_connect_requested.connect(self.connect_objects)
        self.scene.delete_requested.connect(self.delete_selection)
        self.scene.selectionChanged.connect(self.update_inspector)
        self.scene.selectionChanged.connect(self.update_learning_context)
        self.scene.hint.connect(self.update_learning_context)
        self.view.zoom_changed.connect(lambda value:self.zoom_label.setText(f'{value}%'))
        self.view.escape_pressed.connect(lambda:self.set_mode('select'))
        self.apply_theme()
        self.set_mode('select')
        self.refresh_panels()
        if recovery:
            self.recovery_timer = QTimer(self)
            self.recovery_timer.timeout.connect(self.autosave)
            self.recovery_timer.start(45000)
            if self.recovery_path.exists():
                QTimer.singleShot(150,self.offer_recovery)

    @property
    def dirty(self):
        return History.signature(self.document) != self.saved_signature

    def action(self,key,text,callback,shortcut=None,checkable=False):
        action = QAction(text,self)
        action.setCheckable(checkable)
        action.triggered.connect(callback)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        self.actions[key]=action
        self.addAction(action)
        return action

    def _build_actions(self):
        self.action('new','New',self.new_document,'Ctrl+N')
        self.action('open','Open…',self.open_document,'Ctrl+O')
        self.action('save','Save',self.save_document,'Ctrl+S')
        self.action('saveas','Save as…',lambda:self.save_document(True),'Ctrl+Shift+S')
        self.action('undo','Undo',self.undo,'Ctrl+Z')
        self.action('redo','Redo',self.redo,'Ctrl+Shift+Z')
        self.actions['redo'].setShortcuts([QKeySequence('Ctrl+Shift+Z'),QKeySequence('Ctrl+Y')])
        self.action('delete','Delete selection',self.delete_selection,'Delete')
        self.action('copy','Copy',self.copy_selection,'Ctrl+C')
        self.action('cut','Cut',self.cut_selection,'Ctrl+X')
        self.action('paste','Paste',self.paste_selection,'Ctrl+V')
        self.action('all','Select all',self.select_all,'Ctrl+A')
        self.action('edit','Edit selection…',self.edit_selected,'F2')
        self.action('fit','Fit diagram',self.view.fit_diagram,'Ctrl+0')
        self.action('zoomin','Zoom in',lambda:self.view.zoom(1.2),'Ctrl++')
        self.action('zoomout','Zoom out',lambda:self.view.zoom(1/1.2),'Ctrl+-')
        self.action('wizard','Relationship wizard…',self.relationship_wizard,'Ctrl+R')
        self.action('validate','Validate schema',self.show_validation,'F7')
        self.action('demo','Open university example',self.open_example)
        self.action('title','Rename project…',self.rename_document)
        self.action('help','Quick help',lambda:HelpDialog(self).exec(),'F1')
        self.action('tutorial','Learning guide…',self.show_tutorial)
        self.action('about','About DrawER Studio…',self.show_about)
        self.action('theme','Dark theme',self.toggle_theme,checkable=True)
        self.action('grid','Grid',self.toggle_grid,checkable=True).setChecked(self.scene.show_grid)
        self.action('smartalign','Smart alignment',self.toggle_smart_alignment,
                    checkable=True).setChecked(self.scene.smart_alignment)
        self.action('snap','Snap to grid',self.toggle_snap,checkable=True).setChecked(True)
        self.action('layout','Auto layout',self.auto_layout)
        self.action('alignleft','Align left',lambda:self.align('left'))
        self.action('aligntop','Align top',lambda:self.align('top'))
        self.action('aligncentery','Align centers horizontally',lambda:self.align('centery'))
        self.action('aligncenterx','Align centers vertically',lambda:self.align('centerx'))
        for kind in ('png','svg','pdf'):
            self.action(kind,'Export '+kind.upper()+'…',lambda checked=False,k=kind:self.export_image(k))
        for dialect,label in (('sqlite','SQLite'),('postgresql','PostgreSQL')):
            self.action(dialect,'SQL for '+label+'…',lambda checked=False,d=dialect:self.preview_sql(d))
        self.mode_group=QActionGroup(self)
        for mode,label,key in [('select','↖  Select','V'),('entity','▭  Entity','1'),('relation','◇  Relationship','2'),
                ('multivalue','◎  Multivalued','3'),('isa','△  ISA','4'),('connect','⌁  Connect','5'),('attribute','○  Attribute','6'),('text','T  Note','7')]:
            action=self.action('mode_'+mode,label,lambda checked=False,m=mode:self.set_mode(m),key,True)
            self.mode_group.addAction(action)

    def _build_central(self):
        central=QWidget()
        layout=QVBoxLayout(central)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        bar=QFrame()
        bar.setObjectName('canvasbar')
        row=QHBoxLayout(bar)
        row.setContentsMargins(22,12,18,12)
        titles=QVBoxLayout()
        eyebrow=QLabel('CONCEPTUAL DESIGN  /  ER NOTATION')
        eyebrow.setObjectName('eyebrow')
        self.canvas_title=QLabel(self.document.title)
        self.canvas_title.setTextFormat(Qt.PlainText)
        self.canvas_title.setObjectName('title')
        titles.addWidget(eyebrow)
        titles.addWidget(self.canvas_title)
        row.addLayout(titles,1)
        fit=QPushButton('Fit  ⤢')
        fit.clicked.connect(self.view.fit_diagram)
        row.addWidget(fit)
        layout.addWidget(bar)
        layout.addWidget(self.view,1)
        self.setCentralWidget(central)

    def _build_left_panel(self):
        dock=QDockWidget('WORKSPACE',self)
        dock.setFeatures(QDockWidget.NoDockWidgetFeatures)
        dock.setAllowedAreas(Qt.LeftDockWidgetArea)
        dock.setMinimumWidth(245)
        dock.setMaximumWidth(340)
        body=QWidget()
        layout=QVBoxLayout(body)
        layout.setContentsMargins(14,12,14,12)
        brand=QLabel('DrawER <span style="color:#87939d">Studio</span>')
        brand.setObjectName('brand')
        layout.addWidget(brand)
        subtitle=QLabel('From idea to schema.')
        subtitle.setObjectName('muted')
        layout.addWidget(subtitle)
        layout.addSpacing(16)
        title=QLabel('TOOLS')
        title.setObjectName('eyebrow')
        layout.addWidget(title)
        grid=QGridLayout()
        for index,mode in enumerate(('select','entity','relation','attribute','multivalue','isa','connect','text')):
            action=self.actions['mode_'+mode]
            button=QPushButton(action.text())
            button.setCheckable(True)
            button.setToolTip(action.text()+' · '+action.shortcut().toString())
            button.clicked.connect(lambda checked=False,m=mode:self.set_mode(m))
            grid.addWidget(button,index//2,index%2)
            self.mode_buttons[mode]=button
        layout.addLayout(grid)
        wizard=QPushButton('＋  Relationship wizard')
        wizard.setObjectName('primary')
        wizard.clicked.connect(self.relationship_wizard)
        layout.addWidget(wizard)
        layout.addSpacing(18)
        label=QLabel('DIAGRAM ELEMENTS')
        label.setObjectName('eyebrow')
        layout.addWidget(label)
        self.search=QLineEdit()
        self.search.setPlaceholderText('Search by name…')
        self.search.textChanged.connect(self.refresh_tree)
        layout.addWidget(self.search)
        self.tree=QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.itemClicked.connect(self.select_tree_item)
        self.tree.itemDoubleClicked.connect(lambda item,col:self.edit_object(item.data(0,Qt.UserRole)) if item.data(0,Qt.UserRole) else None)
        layout.addWidget(self.tree,1)
        dock.setWidget(body)
        self.addDockWidget(Qt.LeftDockWidgetArea,dock)

    def _build_inspector(self):
        dock=QDockWidget('PROPERTIES',self)
        dock.setFeatures(QDockWidget.NoDockWidgetFeatures)
        dock.setMinimumWidth(245)
        dock.setMaximumWidth(330)
        body=QWidget()
        layout=QVBoxLayout(body)
        layout.setContentsMargins(18,18,18,18)
        self.inspector_type=QLabel('NO SELECTION')
        self.inspector_type.setObjectName('eyebrow')
        self.inspector_name=QLabel('Start with an entity')
        self.inspector_name.setTextFormat(Qt.PlainText)
        self.inspector_name.setObjectName('title')
        self.inspector_name.setWordWrap(True)
        self.inspector_info=QLabel()
        self.inspector_info.setWordWrap(True)
        self.inspector_info.setTextFormat(Qt.PlainText)
        self.inspector_info.setObjectName('muted')
        self.edit_button=QPushButton('Edit properties…')
        self.edit_button.clicked.connect(self.edit_selected)
        self.add_attr_button=QPushButton('＋  Attribute')
        self.add_attr_button.clicked.connect(self.add_attribute_selected)
        for item in (self.inspector_type,self.inspector_name,self.inspector_info,self.edit_button,self.add_attr_button):
            layout.addWidget(item)
        layout.addStretch()
        legend=QLabel('READING THE DIAGRAM')
        legend.setObjectName('eyebrow')
        layout.addWidget(legend)
        explainer=QLabel('▭  Entity     ◇  Relationship\n●  Primary key\n○  Attribute     ◎  Multivalued aggregate\n▲  ISA: triangle points to parent\n(t,s) total overlapping · (t,d) total disjoint\n(p,s) partial overlapping · (p,d) partial disjoint\n\n(0,1) optional, at most one\n(1,1) mandatory, exactly one\n(0,N) optional, many\n(1,N) mandatory, at least one')
        explainer.setWordWrap(True)
        explainer.setObjectName('muted')
        layout.addWidget(explainer)
        check=QPushButton('✓  Validate schema  ·  F7')
        check.clicked.connect(self.show_validation)
        layout.addWidget(check)
        dock.setWidget(body)
        self.addDockWidget(Qt.RightDockWidgetArea,dock)

    def _build_issues(self):
        self.issues_dock=QDockWidget('Schema validation',self)
        self.issues_list=QListWidget()
        self.issues_list.itemClicked.connect(self.select_issue)
        self.issues_dock.setWidget(self.issues_list)
        self.addDockWidget(Qt.BottomDockWidgetArea,self.issues_dock)
        self.issues_dock.hide()

    def _build_menu_toolbar(self):
        for label,keys in [('File',['new','open','save','saveas','title','png','svg','pdf','sqlite','postgresql']),
                           ('Edit',['undo','redo','cut','copy','paste','all','edit','delete']),
                           ('Diagram',['wizard','validate','layout','alignleft','aligntop','aligncentery','aligncenterx','smartalign','snap']),
                           ('View',['fit','zoomin','zoomout','grid','theme']),('Help',['help','tutorial','about'])]:
            menu=self.menuBar().addMenu(label)
            for key in keys:
                menu.addAction(self.actions[key])
            if label=='Help':
                examples=menu.addMenu('Examples')
                examples.addAction(self.actions['demo'])
                exercises = menu.addMenu('Practice exercises')
                for exercise in EXERCISES:
                    action = exercises.addAction(exercise.title)
                    action.triggered.connect(lambda checked=False, entry=exercise:
                                             self.learning.open_exercise(entry))
        toolbar=QToolBar('Commands')
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        for key in ('new','open','save'):
            toolbar.addAction(self.actions[key])
        toolbar.addSeparator()
        for key in ('undo','redo'):
            toolbar.addAction(self.actions[key])
        toolbar.addSeparator()
        toolbar.addAction(self.actions['validate'])
        toolbar.addAction(self.actions['grid'])
        spacer=QWidget()
        from PySide6.QtWidgets import QSizePolicy
        spacer.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        toolbar.addWidget(spacer)
        for label,keys in [('Export ▾',('png','svg','pdf')),('SQL ▾',('sqlite','postgresql'))]:
            button=QToolButton()
            button.setText(label)
            button.setPopupMode(QToolButton.InstantPopup)
            menu=QMenu(button)
            for key in keys:
                menu.addAction(self.actions[key])
            button.setMenu(menu)
            toolbar.addWidget(button)
        toolbar.addAction(self.actions['help'])

    def set_mode(self,mode):
        self.scene.set_mode(mode)
        for key,button in self.mode_buttons.items():
            button.setChecked(key==mode)
        self.actions['mode_'+mode].setChecked(True)
        self.view.setDragMode(DiagramView.NoDrag)
        self.view.setCursor(Qt.ArrowCursor if mode=='select' else Qt.CrossCursor)
        self.view.setFocus()

    def apply_theme(self):
        apply_theme(QApplication.instance(),self.dark)
        self.scene.dark=self.dark
        self.actions['theme'].setChecked(self.dark)
        self.scene.refresh_edges()
        self.scene.update()

    def toggle_theme(self):
        self.dark=not self.dark
        self.apply_theme()

    def toggle_grid(self):
        self.scene.show_grid = self.actions['grid'].isChecked()
        self.settings.setValue("showGrid", self.scene.show_grid)
        self.scene.update()

    def toggle_smart_alignment(self):
        self.scene.smart_alignment = self.actions['smartalign'].isChecked()
        self.settings.setValue("smartAlignment", self.scene.smart_alignment)

    def toggle_snap(self):
        self.scene.snap=self.actions['snap'].isChecked()

    def refresh_panels(self):
        self.canvas_title.setText(self.document.title+(' • modified' if self.dirty else ''))
        self.setWindowTitle(APP_NAME)
        self.actions['undo'].setEnabled(self.history.can_undo)
        self.actions['redo'].setEnabled(self.history.can_redo)
        self.count_label.setText(f'{sum(n.kind=="entity" for n in self.document.nodes)} entities  ·  {sum(n.kind=="relation" for n in self.document.nodes)} relationships')
        self.refresh_tree()
        self.update_inspector()
        if self.issues_dock.isVisible():
            self.populate_issues()

    def refresh_tree(self):
        if not hasattr(self,'tree'):
            return
        self.tree.clear()
        query=self.search.text().casefold().strip()
        for kind in ('entity','relation','multivalue','isa','text'):
            group=QTreeWidgetItem([NAMES[kind]])
            count=0
            for node in self.document.nodes:
                children=self.document.attributes(node.id)
                if node.kind!=kind or (query and query not in node.name.casefold() and not any(query in a.name.casefold() for a in children)):
                    continue
                item=QTreeWidgetItem([node.name])
                item.setData(0,Qt.UserRole,node.id)
                group.addChild(item)
                count+=1
                for attr in children:
                    child=QTreeWidgetItem([('● ' if attr.is_pk else '○ ')+attr.name])
                    child.setData(0,Qt.UserRole,attr.id)
                    item.addChild(child)
                if query:
                    item.setExpanded(True)
            if count:
                group.setText(0,f'{NAMES[kind]}  ({count})')
                self.tree.addTopLevelItem(group)
                group.setExpanded(True)

    def update_inspector(self):
        ids=self.scene.selected_ids()
        self.edit_button.setText('Edit properties…')
        self.edit_button.setEnabled(len(ids)==1)
        node=self.document.node(ids[0]) if len(ids)==1 else None
        self.add_attr_button.setEnabled(bool(node and node.kind in ('entity','relation','multivalue')))
        if node:
            self.inspector_type.setText(NAMES[node.kind].upper())
            self.inspector_name.setText(node.name)
            info=[]
            if node.kind in ('attribute','multivalue'):
                if node.kind=='multivalue' and self.document.attributes(node.id):
                    info += [f'Aggregate of {len(self.document.attributes(node.id))} attributes','Separate table in the relational schema']
                else:info += [node.data_type,'Primary key' if node.is_pk else ('Optional (NULL)' if node.nullable else 'Required (NOT NULL)')]
                if node.attribute_card: info.append(f'Cardinality ({node.attribute_card})')
                if node.unique: info.append('Unique values')
                if node.derived: info.append('Derived · excluded from DDL')
                if node.kind == 'attribute': info += ['', 'Drag the name around the dot.']
            elif node.kind in ('entity','relation'):
                info.append(f'{len(self.document.attributes(node.id))} attributes')
            elif node.kind=='isa':
                info.append(('Total' if node.isa_total else 'Partial')+' · '+('disjoint' if node.isa_disjoint else 'overlapping'))
            info += [f'Position  {node.x:g}, {node.y:g}']
            if node.kind in ('entity','relation','multivalue','text'):
                info += ['', 'Drag a corner to resize.']
            if node.notes: info+=['',node.notes]
            self.inspector_info.setText('\n'.join(info))
        elif len(ids)==1:
            link=next((l for l in self.document.links if l.id==ids[0]),None)
            if link:
                src,tgt=self.document.node(link.source),self.document.node(link.target)
                self.inspector_type.setText('LINK')
                self.inspector_name.setText(link.role or 'Participation')
                isa=src if src.kind=='isa' else tgt if tgt.kind=='isa' else None
                if isa:
                    parent=self.document.node(isa.parent_id)
                    child=tgt if src is isa else src
                    code=('t' if isa.isa_total else 'p')+','+('d' if isa.isa_disjoint else 's')
                    self.inspector_type.setText('ISA HIERARCHY')
                    self.inspector_name.setText('('+code+')')
                    self.inspector_info.setText(f'{child.name} → {parent.name if parent else "Missing parent"}\n\nThe triangle points to the parent. Drag the label or handles. Double-click to edit the hierarchy type.')
                    self.edit_button.setText('Edit hierarchy…')
                else:
                    cards = [f'{node.name} ({card})' for node, card in
                             ((src, link.source_card), (tgt, link.target_card)) if node.kind == 'entity']
                    cards.append('Drag labels, attachment circles, or bend squares.')
                    self.inspector_info.setText('\n\n'.join(cards))
        else:
            self.inspector_type.setText('MULTIPLE SELECTION' if ids else 'NO SELECTION')
            self.inspector_name.setText(f'{len(ids)} items' if ids else 'Start with an entity')
            self.inspector_info.setText('Drag entities and relationships or use Shift+left to move selected items.' if ids else 'Left-drag to select an area and right-drag to pan. Use the arrows to connect objects directly on the canvas.')

    def commit(self,rebuild=False,selected=None):
        if rebuild:
            self.scene.document=self.document
            self.scene.rebuild(selected)
        else:
            self.scene.refresh_edges()
        changed=self.history.push(self.document)
        if changed or rebuild:
            self.refresh_panels()

    def replace_document(self,document,path=None):
        self.clear_recovery()
        self.document=document
        self.path=Path(path) if path else None
        if self.path:
            document.title = project_title(document.title, self.path)
        self.history=History(document)
        self.saved_signature=History.signature(document)
        self.scene.document=document
        self.scene.rebuild()
        self.set_mode('select')
        self.refresh_panels()
        self.view.fit_diagram()

    def create_object(self,kind,point,parent_id):
        parent=self.document.node(parent_id) if parent_id else None
        if kind in ('attribute','multivalue','isa'):
            allowed=('entity','relation','multivalue') if kind=='attribute' else ('entity',)
            if not parent or parent.kind not in allowed:
                self.hint_label.setText('Choose a valid owner first: '+('entity, relationship, or multivalued aggregate.' if kind=='attribute' else 'entity.'))
                return
        count=sum(n.kind==kind for n in self.document.nodes)+1
        node=Node(kind=kind,name=NAMES.get(kind,'Item')+'_'+str(count),x=round(point.x()/20)*20,y=round(point.y()/20)*20)
        if kind in ('attribute','multivalue','isa'):
            node.parent_id=parent.id
            index=len([n for n in self.document.nodes if n.parent_id==parent.id])
            if kind=='isa':
                node.width,node.height=20,20
                node.name='ISA'
                node.x,node.y=parent.x+parent.width/2-10,parent.y+parent.height+80
            else:
                angle=-math.pi/2+index*.65
                node.x=round((parent.x+parent.width/2+math.cos(angle)*160)/20)*20
                node.y=round((parent.y+parent.height/2+math.sin(angle)*150)/20)*20
                if kind=='attribute' and not self.document.attributes(parent.id) and parent.kind=='entity':
                    node.name='id'
                    node.data_type='INTEGER'
                    node.is_pk,node.nullable=True,False
                if kind=='multivalue':
                    node.width,node.height=150,60
        elif kind=='relation':
            node.width,node.height=140,80
        elif kind=='text':
            node.width,node.height=220,100
        edited=edit_node(self,node,self.document)
        if edited:
            self.document.nodes.append(edited)
            self.commit(True,[edited.id])
            self.set_mode('select')

    def connect_objects(self,source,target,source_port=None,target_port=None):
        s,t=self.document.node(source),self.document.node(target)
        if not s or not t or s.id==t.id:return
        for child,parent,child_side,parent_side in ((s,t,source_port,target_port),(t,s,target_port,source_port)):
            ownership=(child.kind=='attribute' and parent.kind in ('entity','relation','multivalue')) or (
                child.kind=='multivalue' and parent.kind=='entity') or (
                child.kind=='isa' and child.parent_id==parent.id)
            if ownership:
                old_parent=child.parent_id
                child.parent_id=parent.id;child.parent_port=parent_side;child.child_port=child_side
                child.connection_points=[]
                child.parent_anchor_angle = None
                if child.kind in ('attribute', 'multivalue'):
                    child.parent_port = child.child_port = None
                if child.kind in ('attribute','multivalue'):
                    self.document.links=[edge for edge in self.document.links if
                        {edge.source,edge.target} not in ({child.id,parent.id},{child.id,old_parent})]
                self.commit(True,[child.id]);self.set_mode('select');return
        allowed=(s.kind=='entity' and t.kind in ('entity','relation','isa')) or (t.kind=='entity' and s.kind in ('relation','isa'))
        if not allowed or (s.kind=='isa' and s.parent_id==t.id) or (t.kind=='isa' and t.parent_id==s.id):
            self.hint_label.setText('Connect an entity to a relationship, another entity, or its ISA supertype branch.')
            return
        link=Link(source=source,target=target,source_port=source_port,target_port=target_port)
        edited=link if 'isa' in (s.kind,t.kind) else edit_link(self,link,self.document)
        if edited:
            self.document.links.append(edited)
            self.commit(True,[edited.id])
        self.set_mode('select')

    def edit_object(self,id_):
        node=self.document.node(id_)
        if node:
            result=edit_node(self,node,self.document)
            if result:
                self.document.nodes[self.document.nodes.index(node)]=result
                if result.kind in ('attribute','multivalue') and result.parent_id:
                    if result.parent_id != node.parent_id:
                        result.parent_anchor_angle = result.parent_port = result.child_port = None
                        result.connection_points = []
                    # The newly confirmed owner replaces any graphic edge from
                    # web files. The scene generates the edge from parent_id.
                    self.document.links=[link for link in self.document.links
                        if {link.source,link.target}!={result.id,result.parent_id}]
                self.commit(True,[id_])
        else:
            link=next((l for l in self.document.links if l.id==id_),None)
            if link:
                isa=next((node for node in (self.document.node(link.source),self.document.node(link.target))
                          if node and node.kind=='isa'),None)
                if isa:
                    result=edit_node(self,isa,self.document)
                    if result:
                        self.document.nodes[self.document.nodes.index(isa)]=result
                        self.commit(True,[id_])
                    return
                result=edit_link(self,link,self.document)
                if result:
                    self.document.links[self.document.links.index(link)]=result
                    self.commit(True,[id_])

    def edit_selected(self):
        ids=self.scene.selected_ids()
        if len(ids)==1:
            self.edit_object(ids[0])

    def add_attribute_selected(self):
        ids=self.scene.selected_ids()
        if len(ids)==1:
            self.create_object('attribute',self.view.mapToScene(self.view.viewport().rect().center()),ids[0])

    def relationship_wizard(self):
        result=create_relationship(self,self.document)
        if result:
            node,links=result
            self.document.nodes.append(node)
            self.document.links.extend(links)
            self.commit(True,[node.id])
            self.set_mode('select')

    def delete_selection(self):
        ids=set(self.scene.selected_ids())
        if not ids:return
        # Transitive child closure prevents orphan attributes or ISA nodes.
        while True:
            children={n.id for n in self.document.nodes if n.parent_id in ids}
            if children.issubset(ids):break
            ids|=children
        self.document.nodes=[n for n in self.document.nodes if n.id not in ids]
        self.document.links=[l for l in self.document.links if l.id not in ids and l.source not in ids and l.target not in ids]
        self.commit(True)

    def select_all(self):
        for item in self.scene.node_items.values():item.setSelected(True)

    def copy_selection(self):
        ids=set(self.scene.selected_ids())
        if not ids:return
        while True:
            children={n.id for n in self.document.nodes if n.parent_id in ids}
            if children.issubset(ids):break
            ids|=children
        self.clipboard=copy.deepcopy(([n for n in self.document.nodes if n.id in ids],
            [l for l in self.document.links if l.id in ids or (l.source in ids and l.target in ids)]))
        self.clipboard_is_cut=False
        self.hint_label.setText('Selection copied. Ctrl+V to duplicate it.')

    def cut_selection(self):
        if not self.scene.selected_ids():return
        self.copy_selection()
        node_ids={node.id for node in self.clipboard[0]}
        present={link.id for link in self.clipboard[1]}
        self.clipboard[1].extend(copy.deepcopy([link for link in self.document.links if link.id not in present
            and (link.source in node_ids or link.target in node_ids)]))
        self.clipboard_is_cut=True
        self.delete_selection()
        self.hint_label.setText('Selection cut. Ctrl+V to paste it. Ctrl+Z to restore it.')

    def paste_selection(self):
        if not self.clipboard:return
        nodes,links=copy.deepcopy(self.clipboard)
        mapping={n.id:new_id() for n in nodes}
        current_ids={node.id for node in self.document.nodes}
        orphaned=False
        for node in nodes:
            old_parent=node.parent_id
            node.id=mapping[node.id]
            node.parent_id=mapping.get(node.parent_id,node.parent_id)
            if node.parent_id and node.parent_id not in current_ids|set(mapping.values()):
                node.parent_id=None;orphaned=True
            node.x+=60;node.y+=60
            if node.connection_points:
                if old_parent in mapping:node.connection_points=[[x+60,y+60] for x,y in node.connection_points]
                elif node.parent_id is None:node.connection_points=[]
        available={node.id for node in self.document.nodes}|set(mapping.values())
        copied_links=[]
        for link in links:
            both_moved=link.source in mapping and link.target in mapping
            link.id=new_id();link.source=mapping.get(link.source,link.source);link.target=mapping.get(link.target,link.target)
            if both_moved:link.route_points=[[x+60,y+60] for x,y in link.route_points]
            if link.source in available and link.target in available:copied_links.append(link)
        self.document.nodes.extend(nodes)
        self.document.links.extend(copied_links)
        if not nodes and not copied_links:
            self.hint_label.setText('The link endpoints are not present in this project.')
            return
        self.commit(True,list(mapping.values()) or [link.id for link in copied_links])
        if self.clipboard_is_cut:self.clipboard=None;self.clipboard_is_cut=False
        if orphaned:self.hint_label.setText('Items pasted: assign an owner in the attribute or hierarchy properties.')

    def align(self,direction):
        items=[i for i in self.scene.selectedItems() if hasattr(i,'node')]
        if len(items)<2:return
        anchor=min(i.pos().x() if direction=='left' else i.pos().y() for i in items)
        centers=[item.mapToScene(item.body_rect().center()) for item in items]
        snap=self.scene.snap;self.scene.snap=False
        try:
            for item in items:
                if direction=='centery':item.setY(centers[0].y()-item.body_rect().center().y())
                elif direction=='centerx':item.setX(centers[0].x()-item.body_rect().center().x())
                else:item.setPos(anchor if direction=='left' else item.pos().x(),anchor if direction=='top' else item.pos().y())
        finally:self.scene.snap=snap
        self.commit()

    def auto_layout(self):
        roots=[n for n in self.document.nodes if not n.parent_id]
        for index,node in enumerate(roots):
            item=self.scene.node_items[node.id]
            item.setPos((index%3)*420,(index//3)*340)
        self.commit()
        self.view.fit_diagram()

    def select_tree_item(self,item,column=0):
        id_=item.data(0,Qt.UserRole)
        graphic=self.scene.find_item(id_) if id_ else None
        if graphic:
            self.scene.clearSelection();graphic.setSelected(True)
            self.view.ensureVisible(graphic,70,70)

    def populate_issues(self):
        self.issues_list.clear()
        issues=validate(self.document)
        if not issues:self.issues_list.addItem('✓ No structural issues found. Review the model against the domain requirements.')
        for issue in issues:
            item=QListWidgetItem(('ERROR  ·  ' if issue.severity=='error' else 'WARNING  ·  ')+issue.message)
            item.setData(Qt.UserRole,issue.node_id)
            self.issues_list.addItem(item)

    def show_validation(self):
        self.populate_issues();self.issues_dock.show()

    def select_issue(self,item):
        id_=item.data(Qt.UserRole)
        graphic=self.scene.find_item(id_) if id_ else None
        if graphic:
            self.scene.clearSelection();graphic.setSelected(True);self.view.ensureVisible(graphic,60,60)

    def rename_document(self):
        title,ok=QInputDialog.getText(self,'Project name','Title:',text=self.document.title)
        if ok and title.strip():
            self.document.title=title.strip();self.commit()

    def undo(self):
        if self.history.can_undo:self._restore(self.history.undo())

    def redo(self):
        if self.history.can_redo:self._restore(self.history.redo())

    def _restore(self,document):
        self.document=document;self.scene.document=document;self.scene.rebuild();self.refresh_panels()

    def confirm_discard(self):
        if not self.dirty:return True
        answer=QMessageBox.question(self,'Unsaved changes','Save changes to the current project?',QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Save)
        if answer==QMessageBox.Cancel:return False
        return self.save_document() if answer==QMessageBox.Save else True

    def new_document(self):
        if self.confirm_discard():self.replace_document(Document())

    def open_document(self):
        path,_=QFileDialog.getOpenFileName(self,'Open diagram','','DrawER diagrams (*.erdraw *.json);;All files (*)')
        if path:self.load_path(path)

    def load_path(self,path):
        try:document=load_document(path)
        except (OSError,ValueError) as error:
            self.show_error('Open failed',error);return
        if self.confirm_discard():
            self.replace_document(document,path)
            if any('legacy' in n.notes.lower() or 'importat' in n.notes.lower() for n in document.nodes):
                self.show_validation()

    def open_example(self):
        self.load_path(resource_root()/'examples'/'university.erdraw')
        if self.path and self.path.name=='university.erdraw':
            self.path=None

    def maybe_show_tutorial(self):
        if not self.settings.value('didacticGuideSeen', False, type=bool):
            self.show_tutorial()

    def show_tutorial(self):
        self.settings.setValue('didacticGuideSeen', True)
        self.settings.sync()
        self.learning.start_tutorial()
        self.update_learning_context()

    def update_learning_context(self):
        if self.learning.isVisible():
            self.learning.update_context(self.scene)

    def open_exercise_starter(self, exercise):
        if self.confirm_discard():
            self.replace_document(exercise.starter())

    def last_directory(self, key, fallback):
        value = self.settings.value(key, '', type=str)
        return Path(value) if value and Path(value).is_dir() else fallback

    def remember_directory(self, key, path):
        self.settings.setValue(key, str(path.absolute().parent))
        self.settings.sync()

    def save_document(self, save_as=False, *, parent=None):
        # Imported JSON projects are saved as new .erdraw files.
        path = self.path
        native_path = path is not None and path.suffix.lower() == '.erdraw'
        if save_as or not native_path:
            if native_path:
                suggested = path
            else:
                title = self.document.title
                name = 'diagram' if title == DEFAULT_TITLE else title.replace('/', '_').replace('\\', '_')
                fallback = path.absolute().parent if path else Path.home()
                suggested = self.last_directory('lastProjectDirectory', fallback) / (name + '.erdraw')
            chosen, _ = QFileDialog.getSaveFileName(
                parent or self, 'Save project', str(suggested), 'DrawER diagram (*.erdraw)')
            if not chosen:
                return False
            path = Path(chosen)
            if path.suffix.lower() != '.erdraw':
                path = path.with_suffix('.erdraw')
        title = project_title(self.document.title, path, self.path)
        try:
            save_document(replace(self.document, title=title), path)
        except (OSError, ValueError) as error:
            self.show_error('Save failed', error)
            return False
        if title != self.document.title:
            self.history.update_filename_title(self.document.title, title)
            self.document.title = title
        self.path = path
        self.saved_signature = History.signature(self.document)
        self.remember_directory('lastProjectDirectory', path)
        self.clear_recovery()
        self.refresh_panels()
        self.hint_label.setText('Project saved: ' + str(path))
        return True

    def save_before_export(self, parent=None):
        path = self.path
        if path is None or path.suffix.lower() != '.erdraw':
            return self.save_document(parent=parent)
        if path.is_file() and not self.dirty:
            return True
        answer = QMessageBox.question(
            parent or self, 'Save before exporting',
            'Before exporting, save the .erdraw project with its current changes.',
            QMessageBox.Save | QMessageBox.Cancel, QMessageBox.Save)
        return answer == QMessageBox.Save and self.save_document(parent=parent)

    def export_file(self, extension, writer, parent=None):
        if not self.save_before_export(parent):
            return None
        directory = self.last_directory('lastExportDirectory', self.path.absolute().parent)
        suggested = directory / (self.path.stem + '.' + extension)
        label = 'SQL script' if extension == 'sql' else extension.upper()
        chosen, _ = QFileDialog.getSaveFileName(
            parent or self, 'Export ' + extension.upper(), str(suggested), f'{label} (*.{extension})')
        if not chosen:
            return None
        path = Path(chosen)
        if path.suffix.lower() != '.' + extension:
            path = path.with_suffix('.' + extension)
        try:
            writer(path)
        except (OSError, ValueError) as error:
            self.show_error('Export failed', error)
            return None
        self.remember_directory('lastExportDirectory', path)
        self.hint_label.setText('Exported: ' + str(path))
        return path

    def export_image(self, kind):
        self.export_file(kind, lambda path: export_diagram(self.scene, path, kind))

    def preview_sql(self, dialect):
        try:
            sql = generate_sql(self.document, dialect)
        except (ValueError, SqlExportError) as error:
            self.show_validation()
            self.show_error('Incomplete schema', error)
            return
        SqlPreviewDialog(self, sql, dialect, self.export_file).exec()

    def show_error(self,title,error):
        QMessageBox.warning(self,title,str(error))

    def show_about(self):
        QMessageBox.about(self,'About '+APP_NAME,
            f'<h3>DrawER <span style="color:#87939d">Studio</span></h3>'
            f'<p>Versione {__version__}</p><p>Entity–Relationship diagram editor.</p>'
            '<p>Local project storage, image export, and preliminary SQL.</p>'
            '<p>Projects from previous versions can still be imported.</p>')

    def autosave(self):
        if not self.dirty:return
        try:
            self.recovery_path.parent.mkdir(parents=True,exist_ok=True)
            save_document(self.document,self.recovery_path)
        except (OSError,ValueError):
            self.hint_label.setText('Autosave unavailable. Save the project manually.')

    def offer_recovery(self):
        answer=QMessageBox.question(self,'Automatic recovery','A recoverable diagram from a previous session is available. Open it?',QMessageBox.Yes|QMessageBox.No)
        if answer==QMessageBox.Yes:
            try:document=load_document(self.recovery_path)
            except (OSError,ValueError) as error:self.show_error('Recovery failed',error);return
            if self.confirm_discard():
                self.replace_document(document)
                self.saved_signature=''
                self.refresh_panels()
        else:self.clear_recovery()

    def clear_recovery(self):
        if not self._recovery_enabled:return
        try:self.recovery_path.unlink(missing_ok=True)
        except OSError:pass

    def closeEvent(self,event):
        if not self.confirm_discard():event.ignore();return
        self.clear_recovery()
        if self._recovery_enabled:
            self.settings.setValue('dark',self.dark)
        event.accept()
