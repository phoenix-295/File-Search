import sys
import time
import subprocess
import os
from threading import Thread
import sqlite3
import re
from PyQt5 import QtCore, QtGui, QtWidgets


class IndexWorker(QtCore.QObject):
    finished = QtCore.pyqtSignal()
    error = QtCore.pyqtSignal(str)
    progress = QtCore.pyqtSignal(str)

    def __init__(self, drive=None):
        super().__init__()
        self.drive = drive

    def run(self):
        try:
            start_time = time.time()
            drive_label = f"{self.drive}" if self.drive else "all drives"
            self.progress.emit(f"Scanning {drive_label}...")
            count = create_Index1(self.drive)
            elapsed = time.time() - start_time
            self.progress.emit(f"Index created! Found {count:,} items in {elapsed:.1f}s")
            self.finished.emit()
        except Exception as e:
            self.error.emit(str(e))


def get_drives():
    resp = os.popen('wmic logicaldisk get caption')
    drive = resp.read()
    return drive.split()[1:]


def peopen(cmd):
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    process = subprocess.Popen(cmd, startupinfo=startupinfo, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, stdin=subprocess.PIPE)
    res = process.stdout.read().split()[1:]
    final = []
    for each in res:
        each = each.decode('utf-8')
        final.append(each)
    return final


def creating_Dict(dr, results):
    """Collect files and folders into results list (size fetched on-demand)"""
    for root, dirs, files in os.walk(dr, topdown=True):
        # Add all directories (size is always 0 for folders)
        for d in dirs:
            d_lower = d.lower()
            results.append((d_lower, os.path.join(root, d), 1, 0))

        # Add all files (size is 0 initially, fetched on-demand)
        for f in files:
            f_lower = f.lower()
            results.append((f_lower, os.path.join(root, f), 0, 0))


def create_Index1(drive=None):
    """Create/update SQLite index by scanning drives (all or specific)"""
    threads = []
    thread_results = []
    is_single_drive = False

    # If specific drive selected, scan only that drive
    if drive and drive != "📀 All Drives":
        drives = [drive]
        is_single_drive = True
    else:
        # Scan all drives
        drives = peopen('wmic logicaldisk get caption')

    for drive in drives:
        results = []
        thread_results.append(results)
        t = Thread(target=creating_Dict, args=(drive + "\\", results))
        t.start()
        threads.append(t)

    # Wait for all threads to complete
    for t in threads:
        t.join()

    # Merge all results from threads
    all_results = [row for sublist in thread_results for row in sublist]

    # Write to SQLite database
    db_path = os.path.join(os.path.expanduser('~'), 'finder_index.db')
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Create table if it doesn't exist
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS files (
            name TEXT NOT NULL,
            full_path TEXT NOT NULL,
            is_folder INTEGER NOT NULL DEFAULT 0,
            size INTEGER NOT NULL DEFAULT 0
        )
    """)

    if is_single_drive:
        # Delete only files from this drive, keep others
        drive_prefix = drives[0] + "\\"
        cursor.execute("DELETE FROM files WHERE full_path LIKE ?", (drive_prefix + "%",))
    else:
        # Full reindex - clear everything
        cursor.execute("DELETE FROM files")

    # Batch insert all results
    cursor.executemany("INSERT INTO files VALUES (?, ?, ?, ?)", all_results)

    # Recreate index
    cursor.execute("DROP INDEX IF EXISTS idx_name")
    cursor.execute("CREATE INDEX idx_name ON files (name)")

    conn.commit()
    conn.close()

    return len(all_results)


def search(file1, drive=None, folder_f=None, dr1=None):
    """Search database for files matching the query"""
    db_path = os.path.join(os.path.expanduser('~'), 'finder_index.db')
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    params = [f'%{file1.lower()}%']
    query = "SELECT full_path, size FROM files WHERE name LIKE ?"

    # Filter by folder type
    if folder_f:
        query += " AND is_folder = 1"
    else:
        query += " AND is_folder = 0"

    # Filter by drive if specified
    if drive and dr1:
        query += " AND full_path LIKE ?"
        params.append(f'{dr1}%')

    query += " ORDER BY full_path"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()

    # Return dict with index as key, tuple (full_path, size) as value
    return {i: row for i, row in enumerate(rows)}


def get_modern_stylesheet():
    """Modern dark theme stylesheet for the application"""
    return """
        QMainWindow {
            background-color: #1e1e2e;
        }

        QWidget {
            background-color: #1e1e2e;
            color: #e0e0e0;
        }

        /* Header area */
        #headerWidget {
            background-color: #2d2d3d;
            border-bottom: 1px solid #3d3d4d;
            padding: 16px;
        }

        /* Search input */
        QLineEdit {
            background-color: #2d2d3d;
            color: #e0e0e0;
            border: 1px solid #3d3d4d;
            border-radius: 6px;
            padding: 10px 12px;
            font-size: 14px;
            selection-background-color: #0d9488;
        }

        QLineEdit:focus {
            border: 2px solid #0d9488;
        }

        QLineEdit::placeholder {
            color: #666666;
        }

        /* Buttons */
        QPushButton {
            background-color: #0d9488;
            color: white;
            border: none;
            border-radius: 6px;
            padding: 10px 16px;
            font-weight: 500;
            font-size: 13px;
            font-family: 'Segoe UI', sans-serif;
            margin: 0px 4px;
        }

        QPushButton:hover {
            background-color: #0f766e;
        }

        QPushButton:pressed {
            background-color: #115e59;
        }

        QPushButton:disabled {
            background-color: #4d4d5d;
            color: #999999;
        }

        /* Secondary button */
        #btnIndexStyle {
            background-color: #4d4d5d;
            color: #e0e0e0;
        }

        #btnIndexStyle:hover {
            background-color: #5d5d6d;
        }

        /* Checkboxes */
        QCheckBox {
            color: #e0e0e0;
            font-size: 13px;
            spacing: 6px;
            margin: 0px 8px;
        }

        QCheckBox::indicator {
            width: 18px;
            height: 18px;
            border-radius: 4px;
        }

        QCheckBox::indicator:unchecked {
            background-color: #2d2d3d;
            border: 1px solid #3d3d4d;
        }

        QCheckBox::indicator:checked {
            background-color: #0d9488;
            border: 1px solid #0d9488;
        }

        /* ComboBox */
        QComboBox {
            background-color: #2d2d3d;
            color: #e0e0e0;
            border: 1px solid #3d3d4d;
            border-radius: 6px;
            padding: 8px 10px;
            font-size: 13px;
            min-width: 120px;
        }

        QComboBox:focus {
            border: 1px solid #0d9488;
        }

        QComboBox::drop-down {
            border: none;
            background-color: transparent;
        }

        QComboBox QAbstractItemView {
            background-color: #2d2d3d;
            color: #e0e0e0;
            border: 1px solid #3d3d4d;
            selection-background-color: #0d9488;
            outline: none;
        }

        /* Table */
        QTableWidget {
            background-color: #252530;
            alternate-background-color: #2d2d3d;
            gridline-color: #3d3d4d;
            border: none;
        }

        QTableWidget::item {
            padding: 6px;
            border: none;
        }

        QTableWidget::item:selected {
            background-color: #0d9488;
        }

        QHeaderView::section {
            background-color: #2d2d3d;
            color: #e0e0e0;
            padding: 8px;
            border: none;
            border-right: 1px solid #3d3d4d;
            border-bottom: 1px solid #3d3d4d;
            font-weight: 500;
        }

        /* Scrollbars */
        QScrollBar:vertical {
            background-color: #252530;
            width: 12px;
            border: none;
        }

        QScrollBar::handle:vertical {
            background-color: #4d4d5d;
            border-radius: 6px;
            min-height: 20px;
        }

        QScrollBar::handle:vertical:hover {
            background-color: #5d5d6d;
        }

        QScrollBar:horizontal {
            background-color: #252530;
            height: 12px;
            border: none;
        }

        QScrollBar::handle:horizontal {
            background-color: #4d4d5d;
            border-radius: 6px;
            min-width: 20px;
        }

        QScrollBar::handle:horizontal:hover {
            background-color: #5d5d6d;
        }

        QScrollBar::add-line, QScrollBar::sub-line {
            border: none;
            background: none;
        }

        /* Status bar */
        QStatusBar {
            background-color: #2d2d3d;
            color: #e0e0e0;
            border-top: 1px solid #3d3d4d;
            padding: 4px;
        }

        /* Labels */
        QLabel {
            color: #e0e0e0;
            font-size: 13px;
        }
    """


class Ui_MainWindow(object):
    def __init__(self):
        self.drive1 = False
        self.folder1 = False
        self.item1 = ""
        self.item1_size = 0
        self.worker = None
        self.thread = None
        self.index_timer = None
        self.index_start_time = None

    def setupUi(self, MainWindow):
        MainWindow.setObjectName("MainWindow")
        MainWindow.resize(1200, 700)
        MainWindow.setWindowTitle("File Search")

        # Set window icon for taskbar
        self.set_window_icon(MainWindow)

        # Apply modern stylesheet
        MainWindow.setStyleSheet(get_modern_stylesheet())

        self.centralwidget = QtWidgets.QWidget(MainWindow)
        main_layout = QtWidgets.QVBoxLayout(self.centralwidget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header section
        header_widget = QtWidgets.QWidget()
        header_widget.setObjectName("headerWidget")
        header_layout = QtWidgets.QVBoxLayout(header_widget)
        header_layout.setContentsMargins(16, 16, 16, 16)
        header_layout.setSpacing(12)

        # Title
        title_label = QtWidgets.QLabel("File Search")
        title_font = QtGui.QFont()
        title_font.setFamily("Segoe UI")
        title_font.setPointSize(18)
        title_font.setBold(True)
        title_label.setFont(title_font)
        header_layout.addWidget(title_label)

        # Search bar
        search_layout = QtWidgets.QHBoxLayout()
        search_layout.setSpacing(8)

        self.inser = QtWidgets.QLineEdit()
        self.inser.setPlaceholderText("Search files, folders, or names...")
        search_font = QtGui.QFont("Segoe UI", 11)
        self.inser.setFont(search_font)
        self.inser.setMinimumHeight(40)
        search_layout.addWidget(self.inser)

        self.btnser = QtWidgets.QPushButton("🔍 Search")
        self.btnser.setMinimumHeight(40)
        self.btnser.setMinimumWidth(100)
        search_layout.addWidget(self.btnser)

        header_layout.addLayout(search_layout)

        # Filters section
        filters_layout = QtWidgets.QHBoxLayout()
        filters_layout.setSpacing(12)

        self.chkfolder = QtWidgets.QCheckBox("📁 Folders Only")
        self.chkfolder.setFont(QtGui.QFont("Segoe UI", 11))
        filters_layout.addWidget(self.chkfolder)

        self.chkdrive = QtWidgets.QCheckBox("💿 Search by Drive")
        self.chkdrive.setFont(QtGui.QFont("Segoe UI", 11))
        filters_layout.addWidget(self.chkdrive)

        self.drive_combo = QtWidgets.QComboBox()
        self.drive_combo.setFont(QtGui.QFont("Segoe UI", 11))
        filters_layout.addWidget(self.drive_combo)

        # Index drive selector
        index_label = QtWidgets.QLabel("Index:")
        index_label.setFont(QtGui.QFont("Segoe UI", 11))
        filters_layout.addWidget(index_label)

        self.index_drive_combo = QtWidgets.QComboBox()
        self.index_drive_combo.setFont(QtGui.QFont("Segoe UI", 11))
        self.index_drive_combo.addItem("📀 All Drives")
        filters_layout.addWidget(self.index_drive_combo)

        self.btnchk = QtWidgets.QPushButton("⚙️ Create Index")
        self.btnchk.setObjectName("btnIndexStyle")
        self.btnchk.setMinimumHeight(36)
        self.btnchk.setMinimumWidth(120)
        filters_layout.addWidget(self.btnchk)

        filters_layout.addStretch()
        header_layout.addLayout(filters_layout)

        main_layout.addWidget(header_widget)

        # Results section
        self.tableWidget = QtWidgets.QTableWidget()
        self.tableWidget.setColumnCount(2)
        self.tableWidget.setRowCount(0)
        self.tableWidget.setAlternatingRowColors(True)
        self.tableWidget.horizontalHeader().setStretchLastSection(True)
        self.tableWidget.verticalHeader().setVisible(False)
        self.tableWidget.setSelectionBehavior(QtWidgets.QTableWidget.SelectRows)
        self.tableWidget.setSelectionMode(QtWidgets.QTableWidget.SingleSelection)

        results_font = QtGui.QFont("Segoe UI", 11)
        results_font.setBold(True)

        path_header = QtWidgets.QTableWidgetItem("Path")
        path_header.setFont(results_font)
        self.tableWidget.setHorizontalHeaderItem(0, path_header)

        size_header = QtWidgets.QTableWidgetItem("Size")
        size_header.setFont(results_font)
        self.tableWidget.setHorizontalHeaderItem(1, size_header)

        # Set column widths
        self.tableWidget.setColumnWidth(0, 500)
        self.tableWidget.setColumnWidth(1, 100)

        main_layout.addWidget(self.tableWidget)

        # Footer section
        footer_layout = QtWidgets.QHBoxLayout()
        footer_layout.setContentsMargins(16, 12, 16, 12)
        footer_layout.setSpacing(8)

        self.pushButton = QtWidgets.QPushButton("📂 Open")
        self.pushButton.setMinimumHeight(36)
        self.pushButton.setMinimumWidth(80)
        self.pushButton.setEnabled(False)
        footer_layout.addWidget(self.pushButton)

        footer_layout.addStretch()

        footer_widget = QtWidgets.QWidget()
        footer_widget.setLayout(footer_layout)
        footer_widget.setObjectName("footerWidget")
        main_layout.addWidget(footer_widget)

        MainWindow.setCentralWidget(self.centralwidget)

        # Status bar
        self.statusbar = QtWidgets.QStatusBar(MainWindow)
        self.statusbar.setFont(QtGui.QFont("Segoe UI", 10))
        MainWindow.setStatusBar(self.statusbar)

        # Connect signals
        self.btnser.clicked.connect(self.on_Search)
        self.btnchk.clicked.connect(self.on_create)
        self.tableWidget.cellClicked.connect(self.cclicked)
        self.pushButton.clicked.connect(self.on_open)
        self.chkdrive.stateChanged.connect(self.on_drive_toggle)

        # Populate drives
        resp = peopen('wmic logicaldisk get caption')
        for each in resp:
            self.drive_combo.addItem(each)
            self.index_drive_combo.addItem(each)

    def set_window_icon(self, MainWindow):
        """Set a window icon - supports icon file or creates a simple icon"""
        icon_path = "app_icon.png"  # Change this to your icon file path

        if os.path.exists(icon_path):
            # Load from file if it exists
            icon = QtGui.QIcon(icon_path)
        else:
            # Create a simple colored icon as fallback
            pixmap = QtGui.QPixmap(64, 64)
            pixmap.fill(QtGui.QColor(13, 148, 136))  # Teal color
            icon = QtGui.QIcon(pixmap)

        MainWindow.setWindowIcon(icon)

    def on_drive_toggle(self):
        self.drive_combo.setEnabled(self.chkdrive.isChecked())

    @staticmethod
    def format_size(size_bytes):
        """Format file size to human-readable format"""
        if size_bytes == 0:
            return "-"
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} PB"

    @staticmethod
    def get_file_size(file_path):
        """Get file size safely, return 0 if not accessible"""
        try:
            return os.path.getsize(file_path)
        except (OSError, FileNotFoundError):
            return 0

    def showdata(self, dict_res):
        row = 0
        self.tableWidget.setRowCount(len(dict(dict_res)))
        if len(dict(dict_res)) > 0:
            for k, (full_path, _) in dict_res.items():
                path_item = QtWidgets.QTableWidgetItem(full_path)
                path_item.setFont(QtGui.QFont("Segoe UI", 11))
                self.tableWidget.setItem(row, 0, path_item)

                # Fetch actual file size on-demand
                size = self.get_file_size(full_path)
                size_item = QtWidgets.QTableWidgetItem(self.format_size(size))
                size_item.setFont(QtGui.QFont("Segoe UI", 11))
                size_item.setTextAlignment(QtCore.Qt.AlignCenter)
                self.tableWidget.setItem(row, 1, size_item)

                row += 1
            self.tableWidget.resizeColumnsToContents()
            self.pushButton.setEnabled(True)
        else:
            self.pushButton.setEnabled(False)
            self.statusbar.showMessage(f"No results found for '{self.inser.text()}'", 3000)

    def on_open(self):
        if self.chkfolder.isChecked():
            folder_path = self.item1
            os.chdir(folder_path)
            subprocess.Popen(r'explorer /E,"." ')
        else:
            file_name = self.item1
            os.startfile(file_name)

    def on_Search(self):
        if not self.inser.text():
            return

        self.pushButton.setEnabled(True)
        file_name = self.inser.text()
        drive = self.chkdrive.isChecked()
        folder_only = self.chkfolder.isChecked()
        drv1 = str(self.drive_combo.currentText()) if drive else None

        dict_res = search(file_name, drive, folder_only, drv1)
        self.showdata(dict_res)

    def cclicked(self, row, column):
        self.row = row
        self.column = column
        # Get full path from first column
        self.item1 = (self.tableWidget.item(self.row, 0)).text()
        # Get size from second column
        size_text = (self.tableWidget.item(self.row, 1)).text()
        try:
            self.item1_size = int(size_text) if size_text != "-" else 0
        except (ValueError, AttributeError):
            self.item1_size = 0

    def on_create(self):
        self.btnchk.setEnabled(False)
        self.btnchk.setText("Creating Index...")
        self.statusbar.showMessage("Scanning drives... 0s elapsed")

        # Start timer to update elapsed time
        self.index_start_time = time.time()
        self.index_timer = QtCore.QTimer()
        self.index_timer.timeout.connect(self.update_index_timer)
        self.index_timer.start(1000)  # Update every 1 second

        # Get selected drive for indexing
        selected_drive = self.index_drive_combo.currentText()
        if selected_drive == "📀 All Drives":
            selected_drive = None

        self.worker = IndexWorker(selected_drive)
        self.thread = QtCore.QThread()
        self.worker.moveToThread(self.thread)

        self.thread.started.connect(self.worker.run)
        self.worker.finished.connect(self.on_index_finished)
        self.worker.error.connect(self.on_index_error)
        self.worker.progress.connect(self.on_index_progress)

        self.thread.start()

    def update_index_timer(self):
        """Update elapsed time display"""
        if self.index_start_time:
            elapsed = int(time.time() - self.index_start_time)
            self.statusbar.showMessage(f"Scanning drives... {elapsed}s elapsed")

    def on_index_progress(self, message):
        # Just update the message, don't stop timer
        self.statusbar.showMessage(message)

    def on_index_finished(self):
        # Stop timer
        if self.index_timer:
            self.index_timer.stop()
            self.index_timer = None
        self.index_start_time = None

        self.btnchk.setEnabled(True)
        self.btnchk.setText("Create Index")
        self.thread.quit()
        self.thread.wait()

    def on_index_error(self, error_msg):
        # Stop timer
        if self.index_timer:
            self.index_timer.stop()
            self.index_timer = None
        self.index_start_time = None

        self.btnchk.setEnabled(True)
        self.btnchk.setText("Create Index")
        self.statusbar.showMessage(f"Error creating index: {error_msg}", 5000)


if __name__ == "__main__":
    app = QtWidgets.QApplication(sys.argv)
    MainWindow = QtWidgets.QMainWindow()
    ui = Ui_MainWindow()
    ui.setupUi(MainWindow)
    MainWindow.show()
    sys.exit(app.exec_())
