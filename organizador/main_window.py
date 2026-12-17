from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .filesystem import FileService
from .worker import TaskWorker


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.service = FileService()
        self.worker = None
        self.empty_paths = []
        self.preview_items = []
        self.date_delete_items = []
        self.export_rows = []
        self.export_columns = []
        self.stats = {"analizados": 0, "vacias": 0, "organizados": 0, "recuperados": 0}
        self.setWindowTitle("Organizador Windows")
        self.setMinimumSize(1080, 700)
        self.setWindowIcon(QIcon(str(Path(__file__).parent.parent / "assets" / "organizador.svg")))
        self._build_ui()
        self._refresh_history()

    def _build_ui(self):
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(18, 22, 18, 18)
        brand = QLabel("Organizador\nWindows")
        brand.setObjectName("brand")
        side_layout.addWidget(brand)
        side_layout.addSpacing(18)
        self.stack = QStackedWidget()
        self.pages = [
            self._dashboard_page(),
            self._empty_page(),
            self._organizer_page(),
            self._date_delete_page(),
            self._tools_page(),
            self._history_page(),
        ]
        self.page_titles = [
            "Panel principal", "Carpetas vacías", "Organizar archivos",
            "Eliminar por fecha", "Herramientas", "Historial",
        ]
        for index, title in enumerate(self.page_titles):
            button = QPushButton(title)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self._navigate(i))
            side_layout.addWidget(button)
            if index == 0:
                self.nav_buttons = []
            self.nav_buttons.append(button)
        side_layout.addStretch()
        side_layout.addWidget(QLabel("Operaciones locales y seguras"))
        layout.addWidget(sidebar)

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(28, 22, 28, 24)
        header = QHBoxLayout()
        self.heading = QLabel(self.page_titles[0])
        self.heading.setObjectName("pageTitle")
        header.addWidget(self.heading)
        header.addStretch()
        self.clear_history_button = QPushButton("Vaciar historial")
        self.clear_history_button.setObjectName("danger")
        self.clear_history_button.clicked.connect(self._clear_history)
        header.addWidget(self.clear_history_button)
        self.cancel_button = QPushButton("Cancelar análisis")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self._cancel_worker)
        header.addWidget(self.cancel_button)
        content_layout.addLayout(header)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(7)
        self.progress.hide()
        content_layout.addWidget(self.progress)
        self.status = QLabel("Listo")
        self.status.setObjectName("status")
        content_layout.addWidget(self.status)
        for page in self.pages:
            self.stack.addWidget(page)
        content_layout.addWidget(self.stack, 1)
        layout.addWidget(content, 1)
        self.setCentralWidget(central)
        self.setStyleSheet("""
            QWidget { font-family: "Segoe UI"; font-size: 10pt; color: #202b3c; }
            QMainWindow { background: #f4f7fb; }
            #sidebar { background: #17243a; color: #eaf0f8; }
            #brand { color: white; font-size: 19pt; font-weight: 700; }
            #sidebar QLabel { color: #b8c5d8; }
            QPushButton#navButton { text-align: left; color: #dce5f2; border: 0; padding: 11px 12px; border-radius: 6px; }
            QPushButton#navButton:hover, QPushButton#navButton:checked { background: #2c4262; color: white; }
            #pageTitle { font-size: 21pt; font-weight: 700; }
            #status { color: #61728a; padding: 3px 0; }
            QFrame#card, QFrame#panel { background: white; border: 1px solid #e1e8f0; border-radius: 9px; }
            QLabel#metric { font-size: 23pt; font-weight: 700; color: #2463a8; }
            QLabel#cardTitle { color: #65758c; }
            QPushButton { background: #2463a8; color: white; border: 0; border-radius: 6px; padding: 8px 13px; }
            QPushButton:hover { background: #1b4f8a; }
            QPushButton#danger { background: #a53a40; }
            QPushButton#danger:hover { background: #842d33; }
            QPushButton:disabled { background: #aab8c8; }
            QPushButton#secondary { background: #e8eef5; color: #24364e; }
            QLineEdit, QComboBox, QSpinBox, QDateEdit { background: white; border: 1px solid #cbd6e2; border-radius: 5px; padding: 7px; }
            QTableWidget { background: white; border: 1px solid #e1e8f0; gridline-color: #edf1f5; }
            QHeaderView::section { background: #eef3f8; padding: 7px; border: 0; font-weight: 600; }
            QProgressBar { background: #e0e8f1; border: 0; border-radius: 3px; }
            QProgressBar::chunk { background: #23876f; border-radius: 3px; }
        """)
        self._navigate(0)

    def _navigate(self, index):
        self.stack.setCurrentIndex(index)
        self.heading.setText(self.page_titles[index])
        self.clear_history_button.setVisible(index == 5)
        for position, button in enumerate(self.nav_buttons):
            button.setChecked(position == index)
        if index == 5:
            self._refresh_history()

    @staticmethod
    def _page():
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 14, 0, 0)
        layout.setSpacing(14)
        return page, layout

    @staticmethod
    def _path_row(label_text, placeholder="Seleccione una carpeta"):
        row = QHBoxLayout()
        label = QLabel(label_text)
        label.setMinimumWidth(128)
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder + " (también unidades o carpetas sincronizadas)")
        edit.setToolTip(
            "Se admiten carpetas locales, unidades montadas y carpetas sincronizadas "
            "por Google Drive, OneDrive, Dropbox u otros clientes instalados."
        )
        browse = QPushButton("Examinar")
        browse.setObjectName("secondary")
        row.addWidget(label)
        row.addWidget(edit, 1)
        row.addWidget(browse)
        return row, edit, browse

    @staticmethod
    def _table(columns, checkable=False):
        table = QTableWidget(0, len(columns) + (1 if checkable else 0))
        headers = ([""] if checkable else []) + columns
        table.setHorizontalHeaderLabels(headers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setAlternatingRowColors(True)
        table.horizontalHeader().setStretchLastSection(True)
        table.setSortingEnabled(False)
        return table

    def _dashboard_page(self):
        page, layout = self._page()
        welcome = QLabel("Administre sus archivos con control y seguridad.")
        welcome.setStyleSheet("font-size: 12pt; color: #62738a;")
        layout.addWidget(welcome)
        cards = QHBoxLayout()
        self.metric_labels = {}
        for key, title in [
            ("analizados", "Archivos analizados"),
            ("vacias", "Carpetas vacías"),
            ("organizados", "Archivos organizados"),
            ("recuperados", "Espacio recuperado"),
        ]:
            card = QFrame()
            card.setObjectName("card")
            box = QVBoxLayout(card)
            value = QLabel("0")
            value.setObjectName("metric")
            caption = QLabel(title)
            caption.setObjectName("cardTitle")
            box.addWidget(value)
            box.addWidget(caption)
            cards.addWidget(card)
            self.metric_labels[key] = value
        layout.addLayout(cards)
        panel = QFrame()
        panel.setObjectName("panel")
        box = QVBoxLayout(panel)
        box.addWidget(QLabel("Acciones disponibles"))
        box.addWidget(QLabel(
            "Busque carpetas realmente vacías, previsualice la organización por año, "
            "localice archivos y detecte duplicados por SHA-256."
        ))
        box.addWidget(QLabel(
            "Las carpetas protegidas se omiten, no se sobrescriben archivos y los cambios "
            "se registran para poder deshacer movimientos."
        ))
        layout.addWidget(panel)
        layout.addStretch()
        return page

    def _empty_page(self):
        page, layout = self._page()
        row, self.empty_root, browse = self._path_row("Carpeta o unidad:")
        browse.clicked.connect(lambda: self._browse(self.empty_root))
        layout.addLayout(row)
        actions = QHBoxLayout()
        scan = QPushButton("Analizar carpetas vacías")
        scan.clicked.connect(self._scan_empty)
        select_all = QPushButton("Seleccionar todas")
        select_all.setObjectName("secondary")
        select_all.clicked.connect(lambda: self._set_checks(self.empty_table, True))
        deselect = QPushButton("Deseleccionar")
        deselect.setObjectName("secondary")
        deselect.clicked.connect(lambda: self._set_checks(self.empty_table, False))
        delete = QPushButton("Eliminar seleccionadas")
        delete.clicked.connect(self._delete_empty)
        for button in (scan, select_all, deselect, delete):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.empty_table = self._table(["Ruta completa"], checkable=True)
        layout.addWidget(self.empty_table, 1)
        return page

    def _organizer_page(self):
        page, layout = self._page()
        row, self.organizer_root, browse = self._path_row("Carpeta de origen:")
        browse.clicked.connect(lambda: self._browse(self.organizer_root))
        layout.addLayout(row)
        options = QHBoxLayout()
        options.addWidget(QLabel("Fecha para clasificar:"))
        self.date_kind = QComboBox()
        self.date_kind.addItems(["Modificación", "Creación"])
        options.addWidget(self.date_kind)
        self.by_type = QCheckBox("Separar por tipo de archivo")
        self.by_type.setChecked(True)
        options.addWidget(self.by_type)
        options.addStretch()
        layout.addLayout(options)
        backup_row, self.backup_root, backup_browse = self._path_row("Copia de seguridad:")
        self.backup_enabled = QCheckBox("Crear copia antes de mover")
        backup_browse.clicked.connect(lambda: self._browse(self.backup_root))
        backup_row.insertWidget(0, self.backup_enabled)
        layout.addLayout(backup_row)
        buttons = QHBoxLayout()
        analyze = QPushButton("Analizar y mostrar vista previa")
        analyze.clicked.connect(self._preview_organization)
        self.organize_button = QPushButton("Organizar seleccionados")
        self.organize_button.clicked.connect(self._organize_selected)
        self.organize_button.setEnabled(False)
        self.undo_organization_button = QPushButton("Deshacer última organización")
        self.undo_organization_button.setObjectName("secondary")
        self.undo_organization_button.clicked.connect(self._undo_last_organization)
        self.undo_organization_button.setEnabled(False)
        select_all = QPushButton("Seleccionar todos")
        select_all.setObjectName("secondary")
        select_all.clicked.connect(lambda: self._set_checks(self.organizer_table, True))
        select_none = QPushButton("Deseleccionar")
        select_none.setObjectName("secondary")
        select_none.clicked.connect(lambda: self._set_checks(self.organizer_table, False))
        buttons.addWidget(analyze)
        buttons.addWidget(select_all)
        buttons.addWidget(select_none)
        buttons.addWidget(self.organize_button)
        buttons.addWidget(self.undo_organization_button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.organizer_table = self._table(["Origen", "Destino previsto", "Tamaño"], checkable=True)
        layout.addWidget(self.organizer_table, 1)
        note = QLabel("La vista previa no cambia archivos. Revise los destinos antes de confirmar.")
        note.setStyleSheet("color:#61728a")
        layout.addWidget(note)
        return page

    def _date_delete_page(self):
        page, layout = self._page()
        row, self.date_delete_root, browse = self._path_row("Carpeta de origen:")
        browse.clicked.connect(lambda: self._browse(self.date_delete_root))
        layout.addLayout(row)

        options = QHBoxLayout()
        options.addWidget(QLabel("Buscar:"))
        self.date_delete_item_kind = QComboBox()
        self.date_delete_item_kind.addItems(
            ["Archivos y carpetas", "Solo archivos", "Solo carpetas"]
        )
        options.addWidget(self.date_delete_item_kind)
        options.addWidget(QLabel("Fecha de referencia:"))
        self.date_delete_kind = QComboBox()
        self.date_delete_kind.addItems(["Modificación", "Creación"])
        options.addWidget(self.date_delete_kind)
        options.addWidget(QLabel("Desde:"))
        self.date_delete_start = QDateEdit(QDate(2000, 1, 1))
        self.date_delete_start.setCalendarPopup(True)
        self.date_delete_start.setDisplayFormat("yyyy-MM-dd")
        options.addWidget(self.date_delete_start)
        options.addWidget(QLabel("Hasta:"))
        self.date_delete_end = QDateEdit(QDate.currentDate())
        self.date_delete_end.setCalendarPopup(True)
        self.date_delete_end.setDisplayFormat("yyyy-MM-dd")
        options.addWidget(self.date_delete_end)
        options.addStretch()
        layout.addLayout(options)

        actions = QHBoxLayout()
        scan = QPushButton("Buscar archivos y carpetas")
        scan.clicked.connect(self._scan_date_deletion)
        select_all = QPushButton("Seleccionar todos")
        select_all.setObjectName("secondary")
        select_all.clicked.connect(lambda: self._set_checks(self.date_delete_table, True))
        select_none = QPushButton("Deseleccionar")
        select_none.setObjectName("secondary")
        select_none.clicked.connect(lambda: self._set_checks(self.date_delete_table, False))
        delete = QPushButton("Enviar seleccionados a la Papelera")
        delete.setObjectName("danger")
        delete.clicked.connect(self._delete_by_date)
        for button in (scan, select_all, select_none, delete):
            actions.addWidget(button)
        layout.addLayout(actions)

        self.date_delete_table = self._table(
            ["Tipo", "Fecha", "Ruta completa", "Detalles"], checkable=True
        )
        layout.addWidget(self.date_delete_table, 1)
        warning = QLabel(
            "La fecha inicial y final son inclusivas. Si seleccionas una carpeta, se enviará "
            "a la Papelera con todo su contenido, aunque algunos elementos tengan otra fecha."
        )
        warning.setWordWrap(True)
        warning.setStyleSheet("color:#8a3940")
        layout.addWidget(warning)
        return page

    def _tools_page(self):
        page, layout = self._page()
        row, self.tools_root, browse = self._path_row("Carpeta a analizar:")
        browse.clicked.connect(lambda: self._browse(self.tools_root))
        layout.addLayout(row)
        filters = QHBoxLayout()
        self.name_filter = QLineEdit()
        self.name_filter.setPlaceholderText("Nombre contiene…")
        self.extension_filter = QLineEdit()
        self.extension_filter.setPlaceholderText("Extensión, p. ej. .pdf")
        self.min_size = QSpinBox()
        self.min_size.setRange(0, 2_000_000_000)
        self.min_size.setSuffix(" KB mín.")
        self.max_size = QSpinBox()
        self.max_size.setRange(0, 2_000_000_000)
        self.max_size.setSuffix(" KB máx. (0 = sin límite)")
        self.date_from = QLineEdit()
        self.date_from.setPlaceholderText("Desde AAAA-MM-DD")
        self.date_to = QLineEdit()
        self.date_to.setPlaceholderText("Hasta AAAA-MM-DD")
        for widget in (self.name_filter, self.extension_filter, self.min_size,
                       self.max_size, self.date_from, self.date_to):
            filters.addWidget(widget)
        layout.addLayout(filters)
        actions = QHBoxLayout()
        search = QPushButton("Buscar archivos")
        search.clicked.connect(self._search_files)
        duplicates = QPushButton("Detectar duplicados (SHA-256)")
        duplicates.clicked.connect(self._find_duplicates)
        size = QPushButton("Calcular tamaño de carpeta")
        size.clicked.connect(self._calculate_size)
        export_csv = QPushButton("Exportar CSV")
        export_csv.setObjectName("secondary")
        export_csv.clicked.connect(lambda: self._export(False))
        export_xlsx = QPushButton("Exportar Excel")
        export_xlsx.setObjectName("secondary")
        export_xlsx.clicked.connect(lambda: self._export(True))
        for button in (search, duplicates, size, export_csv, export_xlsx):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.tools_table = self._table(["Resultado", "Tamaño", "Fecha / detalle"])
        layout.addWidget(self.tools_table, 1)
        return page

    def _history_page(self):
        page, layout = self._page()
        actions = QHBoxLayout()
        refresh = QPushButton("Actualizar historial")
        refresh.clicked.connect(self._refresh_history)
        undo = QPushButton("Deshacer operación seleccionada")
        undo.clicked.connect(self._undo_selected)
        delete_selected = QPushButton("Eliminar seleccionada")
        delete_selected.setObjectName("secondary")
        delete_selected.clicked.connect(self._delete_selected_history)
        actions.addWidget(refresh)
        actions.addWidget(undo)
        actions.addWidget(delete_selected)
        actions.addStretch()
        layout.addLayout(actions)
        self.history_table = self._table(["Fecha", "Operación", "Cantidad", "Identificador"])
        self.history_table.setColumnHidden(3, True)
        layout.addWidget(self.history_table, 1)
        return page

    def _browse(self, edit):
        path = QFileDialog.getExistingDirectory(self, "Seleccione una carpeta", edit.text())
        if path:
            edit.setText(path)

    def _start_worker(self, function, callback, label):
        if self.worker and self.worker.isRunning():
            return
        self.status.setText(label)
        self.progress.setRange(0, 0)
        self.progress.show()
        self.cancel_button.setEnabled(True)
        self.worker = TaskWorker(function, self)
        self.worker.progress.connect(lambda count, message: self.status.setText(f"{label} — {count}: {message}"))
        self.worker.completed.connect(callback)
        self.worker.failed.connect(self._worker_failed)
        self.worker.cancelled.connect(self._worker_cancelled)
        self.worker.finished.connect(self._worker_finished)
        self.worker.start()

    def _worker_finished(self):
        self.progress.hide()
        self.cancel_button.setEnabled(False)
        self.worker = None

    def _worker_failed(self, message):
        self.status.setText("La operación no pudo completarse.")
        QMessageBox.critical(self, "Error", message)

    def _worker_cancelled(self):
        self.status.setText("Operación cancelada. Revise el historial por si hubo cambios parciales.")
        self._refresh_history()

    def _cancel_worker(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.status.setText("Cancelando…")

    def _complete_status(self, message, errors):
        self.status.setText(message)
        if errors:
            unique_errors = list(dict.fromkeys(errors))
            shown = "\n".join(unique_errors[:8])
            if len(unique_errors) > 8:
                shown += f"\n… y {len(unique_errors) - 8} errores distintos más."
            QMessageBox.warning(self, "Avisos de acceso u operación", shown)

    def _scan_empty(self):
        root = self.empty_root.text().strip()
        if not root:
            QMessageBox.information(self, "Seleccione una carpeta", "Indique una unidad o carpeta para analizar.")
            return
        self._start_worker(
            lambda cancel, progress: self.service.scan_empty_folders(root, cancel, progress),
            self._empty_scan_completed,
            "Buscando carpetas vacías",
        )

    def _scan_date_deletion(self):
        root = self.date_delete_root.text().strip()
        if not root:
            QMessageBox.information(self, "Seleccione una carpeta", "Indique la carpeta que desea analizar.")
            return
        start_date = self.date_delete_start.date().toPython()
        end_date = self.date_delete_end.date().toPython()
        date_kind = self.date_delete_kind.currentText()
        item_kind = self.date_delete_item_kind.currentText()
        self._start_worker(
            lambda cancel, progress: self.service.scan_by_date(
                root, start_date, end_date, date_kind, cancel, progress,
                item_kind,
            ),
            self._date_deletion_scan_completed,
            "Buscando archivos y carpetas por fecha",
        )

    def _date_deletion_scan_completed(self, result):
        self.date_delete_items = result["items"]
        self.date_delete_table.setRowCount(0)
        for item in self.date_delete_items:
            row = self.date_delete_table.rowCount()
            self.date_delete_table.insertRow(row)
            checkbox = QTableWidgetItem()
            checkbox.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            checkbox.setCheckState(Qt.CheckState.Unchecked)
            self.date_delete_table.setItem(row, 0, checkbox)
            values = [
                item["kind"],
                item["date"],
                item["path"],
                item["details"] if item["kind"] == "Carpeta"
                else f"Archivo de {self._format_size(item['size'])}",
            ]
            for column, value in enumerate(values, 1):
                self.date_delete_table.setItem(row, column, QTableWidgetItem(value))
        self.stats["analizados"] = len(self.date_delete_items)
        self._update_metrics()
        self._complete_status(
            f"Coincidencias encontradas: {len(self.date_delete_items)}. Nada se ha eliminado.",
            result["errors"],
        )

    def _delete_by_date(self):
        selected = [
            item for row, item in enumerate(self.date_delete_items)
            if self.date_delete_table.item(row, 0).checkState() == Qt.CheckState.Checked
        ]
        if not selected:
            QMessageBox.information(self, "Sin selección", "Marca los archivos o carpetas que deseas eliminar.")
            return
        folder_count = sum(item["kind"] == "Carpeta" for item in selected)
        file_count = len(selected) - folder_count
        details = (
            f"Se enviarán {file_count} archivos y {folder_count} carpetas a la Papelera. "
            "Cada carpeta seleccionada incluye todo su contenido, aunque los elementos internos "
            "no coincidan con el rango de fechas. Windows puede permitir restaurarlos desde la Papelera. "
            "¿Deseas continuar?"
        )
        answer = QMessageBox.question(
            self, "Confirmar eliminación por fecha", details,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        start_date = self.date_delete_start.date().toPython()
        end_date = self.date_delete_end.date().toPython()
        date_kind = self.date_delete_kind.currentText()
        item_kind = self.date_delete_item_kind.currentText()
        self._start_worker(
            lambda cancel, progress: self.service.delete_by_date(
                selected, date_kind, start_date, end_date, cancel, progress, item_kind
            ),
            self._date_deletion_completed,
            "Enviando elementos seleccionados a la Papelera",
        )

    def _date_deletion_completed(self, result):
        sent_paths = [Path(item["path"]).absolute() for item in result["sent"]]
        self.date_delete_items = [
            item for item in self.date_delete_items
            if not any(
                Path(item["path"]).absolute() == sent_path
                or sent_path in Path(item["path"]).absolute().parents
                for sent_path in sent_paths
            )
        ]
        self._date_deletion_scan_completed({"items": self.date_delete_items, "errors": []})
        self._complete_status(
            f"Elementos enviados a la Papelera: {len(result['sent'])}.",
            result["errors"],
        )

    def _empty_scan_completed(self, result):
        self.empty_paths = result["paths"]
        self.stats["vacias"] = len(self.empty_paths)
        self._update_metrics()
        self.empty_table.setRowCount(0)
        for path in self.empty_paths:
            row = self.empty_table.rowCount()
            self.empty_table.insertRow(row)
            checkbox = QTableWidgetItem()
            checkbox.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            checkbox.setCheckState(Qt.CheckState.Checked)
            self.empty_table.setItem(row, 0, checkbox)
            self.empty_table.setItem(row, 1, QTableWidgetItem(path))
        self._complete_status(f"Análisis completo: {len(self.empty_paths)} carpetas vacías.", result["errors"])

    def _delete_empty(self):
        paths = []
        for row in range(self.empty_table.rowCount()):
            if self.empty_table.item(row, 0).checkState() == Qt.CheckState.Checked:
                paths.append(self.empty_table.item(row, 1).text())
        if not paths:
            QMessageBox.information(self, "Sin selección", "Seleccione al menos una carpeta vacía.")
            return
        answer = QMessageBox.question(
            self, "Confirmar eliminación",
            f"Se eliminarán {len(paths)} carpetas vacías. Solo se usará rmdir; si una carpeta contiene "
            "cualquier elemento al momento de la acción, no será eliminada. ¿Desea continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            result = self.service.delete_empty_folders(paths)
        except OSError as error:
            QMessageBox.critical(self, "No se pudo completar la eliminación", str(error))
            return
        self.stats["vacias"] = max(0, self.stats["vacias"] - len(result["removed"]))
        self._update_metrics()
        self._refresh_history()
        self._complete_status(f"Carpetas eliminadas: {len(result['removed'])}.", result["errors"])
        self._empty_scan_completed({"paths": [p for p in self.empty_paths if p not in result["removed"]], "errors": []})

    @staticmethod
    def _set_checks(table, checked):
        state = Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        for row in range(table.rowCount()):
            table.item(row, 0).setCheckState(state)

    def _preview_organization(self):
        root = self.organizer_root.text().strip()
        if not root:
            QMessageBox.information(self, "Seleccione una carpeta", "Indique la carpeta de origen.")
            return
        date_kind = self.date_kind.currentText()
        by_type = self.by_type.isChecked()
        self._start_worker(
            lambda cancel, progress: self.service.preview_organization(root, date_kind, by_type, cancel, progress),
            self._preview_completed,
            "Analizando archivos para la vista previa",
        )

    @staticmethod
    def _format_size(value):
        units = ["B", "KB", "MB", "GB", "TB"]
        size = float(value)
        for unit in units:
            if size < 1024 or unit == units[-1]:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    def _preview_completed(self, result):
        self.preview_items = result["items"]
        self.organizer_table.setRowCount(0)
        for item in self.preview_items:
            row = self.organizer_table.rowCount()
            self.organizer_table.insertRow(row)
            checkbox = QTableWidgetItem()
            checkbox.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            checkbox.setCheckState(Qt.CheckState.Checked)
            self.organizer_table.setItem(row, 0, checkbox)
            self.organizer_table.setItem(row, 1, QTableWidgetItem(item["source"]))
            self.organizer_table.setItem(row, 2, QTableWidgetItem(item["destination"]))
            self.organizer_table.setItem(row, 3, QTableWidgetItem(self._format_size(item["size"])))
        self.organize_button.setEnabled(bool(self.preview_items))
        self.stats["analizados"] = len(self.preview_items)
        self._update_metrics()
        self._complete_status(f"Vista previa lista: {len(self.preview_items)} archivos.", result["errors"])

    def _organize_selected(self):
        selected = []
        for row, item in enumerate(self.preview_items):
            if self.organizer_table.item(row, 0).checkState() == Qt.CheckState.Checked:
                selected_item = dict(item)
                selected_item["root"] = self.organizer_root.text().strip()
                selected.append(selected_item)
        if not selected:
            QMessageBox.information(self, "Sin selección", "Seleccione al menos un archivo de la vista previa.")
            return
        backup_dir = None
        if self.backup_enabled.isChecked():
            backup_dir = self.backup_root.text().strip()
            if not backup_dir:
                QMessageBox.information(self, "Seleccione destino", "Indique dónde guardar la copia de seguridad.")
                return
        answer = QMessageBox.question(
            self, "Confirmar organización",
            f"Se moverán {len(selected)} archivos a las carpetas mostradas. No se sobrescribirán archivos. "
            "¿Confirma la operación?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._start_worker(
            lambda cancel, progress: self.service.organize(selected, backup_dir, cancel, progress),
            self._organization_completed,
            "Organizando archivos",
        )

    def _organization_completed(self, result):
        moved = result["moved"]
        self.stats["organizados"] += len(moved)
        self._update_metrics()
        self._refresh_history()
        self.organize_button.setEnabled(False)
        self._complete_status(f"Archivos organizados: {len(moved)}.", result["errors"])

    def _undo_last_organization(self):
        try:
            operation = self.service.latest_undoable_operation("files_organized")
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "No se pudo leer el historial", str(error))
            return
        if not operation:
            QMessageBox.information(
                self, "Nada para deshacer",
                "No hay una organización reciente disponible para deshacer. "
                "Vaciar el historial también elimina la opción de deshacer.",
            )
            self.undo_organization_button.setEnabled(False)
            return
        answer = QMessageBox.question(
            self, "Deshacer última organización",
            "Los archivos de la última organización se devolverán a sus ubicaciones originales. "
            "Si el nombre original está ocupado, se usará un nombre alternativo. ¿Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            result = self.service.undo_operation(operation["id"])
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "No se pudo deshacer", str(error))
            return
        self.preview_items = []
        self.organizer_table.setRowCount(0)
        self.organize_button.setEnabled(False)
        self.stats["analizados"] = 0
        self._update_metrics()
        self._refresh_history()
        self._complete_status(f"Elementos restaurados: {len(result['restored'])}.", result["errors"])

    def _parse_date(self, edit, label):
        value = edit.text().strip()
        if not value:
            return None
        try:
            return datetime.strptime(value, "%Y-%m-%d").date()
        except ValueError as error:
            raise ValueError(f"La fecha «{label}» debe tener formato AAAA-MM-DD.") from error

    def _search_files(self):
        root = self.tools_root.text().strip()
        if not root:
            QMessageBox.information(self, "Seleccione una carpeta", "Indique la carpeta que desea buscar.")
            return
        try:
            date_from = self._parse_date(self.date_from, "Desde")
            date_to = self._parse_date(self.date_to, "Hasta")
        except ValueError as error:
            QMessageBox.warning(self, "Fecha no válida", str(error))
            return
        minimum = self.min_size.value() * 1024 if self.min_size.value() else None
        maximum = self.max_size.value() * 1024 if self.max_size.value() else None
        if minimum and maximum and minimum > maximum:
            QMessageBox.warning(self, "Tamaño no válido", "El tamaño mínimo no puede superar al máximo.")
            return
        args = (root, self.name_filter.text().strip(), self.extension_filter.text().strip(),
                minimum, maximum, date_from, date_to)
        self._start_worker(
            lambda cancel, progress: self.service.search_files(*args, cancel_event=cancel, progress=progress),
            self._search_completed,
            "Buscando archivos",
        )

    def _search_completed(self, result):
        rows = result["items"]
        display = [{"Resultado": item["path"], "Tamaño": self._format_size(item["size"]),
                    "Fecha / detalle": item["modified"]} for item in rows]
        self._show_tool_rows(display)
        self._set_export(rows, ["path", "size", "modified"])
        self.stats["analizados"] = len(rows)
        self._update_metrics()
        self._complete_status(f"Archivos encontrados: {len(rows)}.", result["errors"])

    def _find_duplicates(self):
        root = self.tools_root.text().strip()
        if not root:
            QMessageBox.information(self, "Seleccione una carpeta", "Indique la carpeta que desea analizar.")
            return
        self._start_worker(
            lambda cancel, progress: self.service.find_duplicates(root, cancel, progress),
            self._duplicates_completed,
            "Calculando hashes SHA-256",
        )

    def _duplicates_completed(self, result):
        display = []
        export = []
        for group_number, group in enumerate(result["groups"], 1):
            for path in group:
                try:
                    size = Path(path).stat().st_size
                except OSError:
                    size = 0
                display.append({"Resultado": f"Grupo {group_number}: {path}",
                                "Tamaño": self._format_size(size), "Fecha / detalle": "Duplicado SHA-256"})
                export.append({"group": group_number, "path": path, "size": size})
        self._show_tool_rows(display)
        self._set_export(export, ["group", "path", "size"])
        self._complete_status(f"Grupos duplicados: {len(result['groups'])}; archivos implicados: "
                              f"{result['duplicate_count']}.", result["errors"])

    def _calculate_size(self):
        root = self.tools_root.text().strip()
        if not root:
            QMessageBox.information(self, "Seleccione una carpeta", "Indique la carpeta que desea medir.")
            return
        self._start_worker(
            lambda cancel, progress: self.service.folder_size(root, cancel, progress),
            self._size_completed,
            "Calculando tamaño de carpeta",
        )

    def _size_completed(self, result):
        self._show_tool_rows([{
            "Resultado": self.tools_root.text().strip(),
            "Tamaño": self._format_size(result["bytes"]),
            "Fecha / detalle": f"{result['files']} archivos",
        }])
        self._set_export([{"path": self.tools_root.text().strip(), "bytes": result["bytes"],
                           "files": result["files"]}], ["path", "bytes", "files"])
        self._complete_status(f"Tamaño total: {self._format_size(result['bytes'])}.", result["errors"])

    def _show_tool_rows(self, rows):
        self.tools_table.setRowCount(0)
        for record in rows:
            row = self.tools_table.rowCount()
            self.tools_table.insertRow(row)
            for col, key in enumerate(("Resultado", "Tamaño", "Fecha / detalle")):
                self.tools_table.setItem(row, col, QTableWidgetItem(str(record.get(key, ""))))

    def _set_export(self, rows, columns):
        self.export_rows = rows
        self.export_columns = columns

    def _export(self, excel):
        if not self.export_rows:
            QMessageBox.information(self, "Sin resultados", "Ejecute una búsqueda o análisis antes de exportar.")
            return
        extension = "xlsx" if excel else "csv"
        path, _ = QFileDialog.getSaveFileName(
            self, "Exportar resultados", f"resultados.{extension}",
            "Libro de Excel (*.xlsx)" if excel else "Archivo CSV (*.csv)",
        )
        if not path:
            return
        if not path.lower().endswith(f".{extension}"):
            path += f".{extension}"
        try:
            self.service.export_rows(path, self.export_rows, self.export_columns, excel)
        except (OSError, RuntimeError) as error:
            QMessageBox.critical(self, "No se pudo exportar", str(error))
            return
        self.status.setText(f"Resultados exportados: {path}")

    def _refresh_history(self):
        if not hasattr(self, "history_table"):
            return
        try:
            records = self.service.history()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "No se pudo leer el historial", str(error))
            return
        undoable_organization = self.service.latest_undoable_operation("files_organized")
        self.undo_organization_button.setEnabled(undoable_organization is not None)
        self.history_table.setRowCount(0)
        for record in records:
            row = self.history_table.rowCount()
            self.history_table.insertRow(row)
            values = [record.get("timestamp", ""), record.get("summary", record.get("action", "")),
                      str(record.get("count", 0)), record.get("id", "")]
            for column, value in enumerate(values):
                self.history_table.setItem(row, column, QTableWidgetItem(value))
        self.history_table.setColumnHidden(3, True)

    def _undo_selected(self):
        row = self.history_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Seleccione una operación", "Seleccione una operación del historial.")
            return
        record_id = self.history_table.item(row, 3).text()
        try:
            record = next((entry for entry in self.service.history() if entry["id"] == record_id), None)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "No se pudo leer el historial", str(error))
            return
        if (not record or record.get("action") not in {"files_organized", "empty_folders_deleted"}
                or not record.get("manifest")):
            QMessageBox.information(
                self, "No disponible",
                "Esta operación no tiene deshacer desde la aplicación. "
                "Si se envió a la Papelera, puede restaurarla desde Windows.",
            )
            return
        answer = QMessageBox.question(
            self, "Confirmar deshacer",
            "Se restaurarán las ubicaciones originales de los archivos o se recrearán las carpetas vacías. "
            "Si el nombre original está ocupado, se conservará el archivo usando un nombre alternativo. ¿Continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            result = self.service.undo_operation(record_id)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "No se pudo deshacer", str(error))
            return
        self._refresh_history()
        self._complete_status(f"Elementos restaurados: {len(result['restored'])}.", result["errors"])

    def _delete_selected_history(self):
        row = self.history_table.currentRow()
        if row < 0:
            QMessageBox.information(self, "Seleccione una operación", "Seleccione una operación del historial.")
            return
        record_id = self.history_table.item(row, 3).text()
        answer = QMessageBox.question(
            self, "Eliminar del historial",
            "Se eliminará esta entrada y su opción de deshacer. Los archivos y carpetas no se modificarán. "
            "¿Desea continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._delete_history(record_id)

    def _clear_history(self):
        try:
            has_history = bool(self.service.history())
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "No se pudo leer el historial", str(error))
            return
        if not has_history:
            QMessageBox.information(self, "Historial vacío", "No hay operaciones guardadas en el historial.")
            return
        answer = QMessageBox.question(
            self, "Vaciar historial",
            "Se borrarán todas las entradas y sus opciones de deshacer. Los archivos y carpetas no se modificarán. "
            "Esta acción no se puede deshacer. ¿Desea continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._delete_history()

    def _delete_history(self, operation_id=None):
        try:
            result = self.service.delete_history(operation_id)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "No se pudo eliminar el historial", str(error))
            return
        self._refresh_history()
        self._complete_status(f"Entradas eliminadas del historial: {result['removed']}.", result["warnings"])

    def _update_metrics(self):
        self.metric_labels["analizados"].setText(f"{self.stats['analizados']:,}")
        self.metric_labels["vacias"].setText(f"{self.stats['vacias']:,}")
        self.metric_labels["organizados"].setText(f"{self.stats['organizados']:,}")
        self.metric_labels["recuperados"].setText(self._format_size(self.stats["recuperados"]))

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait()
        event.accept()
