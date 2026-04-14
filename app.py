import sys
import os
import numpy as np
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLineEdit, QPushButton, QLabel, QFrame, QProgressBar, QMessageBox, 
    QListWidget, QSplitter, QFileDialog, QComboBox, QScrollArea, QSlider, QInputDialog
)
from PySide6.QtCore import Qt, QUrl, QTimer, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QBrush
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from worker import DownloadWorker, ClipWorker, WaveformWorker

class WaveformCutter(QWidget):
    positionChanged = Signal(float)

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(150)
        self.waveform_data = np.array([])
        self.start_ratio = 0.1
        self.end_ratio = 0.3
        self.tagged_regions = []
        self.playhead_ratio = 0.0
        self.handle_width = 12
        self.dragging = None
        self.setMouseTracking(True)
        self.setStyleSheet("background-color: #0d1b2a; border-radius: 8px;")
        
        # Undo/Redo System
        self.undo_stack = []
        self.redo_stack = []

    def _save_state(self):
        """Saves current regions to undo stack."""
        self.undo_stack.append([dict(r) for r in self.tagged_regions])
        if len(self.undo_stack) > 50: self.undo_stack.pop(0)

    def undo(self):
        if self.undo_stack:
            # Capture current state into redo before going back
            self.redo_stack.append([dict(r) for r in self.tagged_regions])
            # Restore the last saved state
            self.tagged_regions = self.undo_stack.pop()
            self.update()
            return True
        return False

    def redo(self):
        if self.redo_stack:
            # Capture current state into undo before going forward
            self.undo_stack.append([dict(r) for r in self.tagged_regions])
            # Restore state
            self.tagged_regions = self.redo_stack.pop()
            self.update()
            return True
        return False

    def set_waveform(self, data):
        self.waveform_data = data
        self.update()

    def set_playhead(self, ratio):
        self.playhead_ratio = ratio
        self.update()

    def add_current_to_tagged(self, name=""):
        self._save_state()
        self.redo_stack.clear()
        self.tagged_regions.append({"start": self.start_ratio, "end": self.end_ratio, "name": name})
        self.update()
        return self.tagged_regions[-1]

    def clear_tagged(self):
        self._save_state()
        self.redo_stack.clear()
        self.tagged_regions = []
        self.update()

    def remove_tagged(self, index):
        if 0 <= index < len(self.tagged_regions):
            self._save_state()
            self.redo_stack.clear()
            self.tagged_regions.pop(index)
            self.update()

    def mousePressEvent(self, event):
        pos = event.position()
        x, w = pos.x(), self.width()
        start_x, end_x = self.start_ratio * w, self.end_ratio * w
        if abs(x - start_x) < 20: self.dragging = 'start'
        elif abs(x - end_x) < 20: self.dragging = 'end'
        else:
            self.dragging = 'seek'
            self.positionChanged.emit(x / w)
        self.update()

    def mouseMoveEvent(self, event):
        w, h, pos = self.width(), self.height(), event.position()
        x = pos.x()
        
        # Cursor Hover Logic (UX)
        start_x = self.start_ratio * w
        end_x = self.end_ratio * w
        if abs(x - start_x) < 20 or abs(x - end_x) < 20:
            self.setCursor(Qt.SizeHorCursor)
        else:
            self.setCursor(Qt.ArrowCursor)

        if not self.dragging: return
        
        x_clamped = max(0, min(x, w))
        ratio = x_clamped / w
        
        # Snap to Playhead Algorithm (Threshold: 10 pixels)
        snap_threshold_px = 10
        playhead_x = self.playhead_ratio * w
        snap_ratio = self.playhead_ratio
        
        if self.dragging == 'start':
            if abs(x_clamped - playhead_x) < snap_threshold_px:
                self.start_ratio = snap_ratio
            else:
                self.start_ratio = min(ratio, self.end_ratio - 0.01)
        elif self.dragging == 'end':
            if abs(x_clamped - playhead_x) < snap_threshold_px:
                self.end_ratio = snap_ratio
            else:
                self.end_ratio = max(ratio, self.start_ratio + 0.01)
        elif self.dragging == 'seek':
            self.positionChanged.emit(ratio)
        self.update()

    def mouseReleaseEvent(self, event): self.dragging = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(13, 27, 42)))
        painter.drawRect(0, 0, w, h)

        for i, reg in enumerate(self.tagged_regions):
            rx, rw = int(reg["start"] * w), int((reg["end"] - reg["start"]) * w)
            painter.setBrush(QBrush(QColor(255, 159, 28, 60)))
            painter.setPen(QPen(QColor(255, 159, 28, 100), 1, Qt.DashLine))
            painter.drawRect(rx, 0, rw, h)
            
            # Draw name label
            painter.setPen(QColor(255, 159, 28))
            painter.drawText(rx + 5, 20, reg["name"] if reg["name"] else f"Clip {i+1}")

        active_x, active_w = int(self.start_ratio * w), int((self.end_ratio - self.start_ratio) * w)
        painter.setBrush(QBrush(QColor(0, 180, 216, 70)))
        painter.setPen(Qt.NoPen)
        painter.drawRect(active_x, 0, active_w, h)

        if len(self.waveform_data) > 0:
            mid_y, step = h / 2, w / len(self.waveform_data)
            for i, val in enumerate(self.waveform_data):
                x, bar_h = int(i * step), int(val * (h * 0.7))
                # Highlight if inside ANY tagged region OR active selection
                in_selection = self.start_ratio * w <= x <= (self.start_ratio + (self.end_ratio - self.start_ratio)) * w
                in_tagged = any(r["start"] * w <= x <= r["end"] * w for r in self.tagged_regions)
                
                if in_selection: painter.setPen(QPen(QColor(0, 255, 240), 1))
                elif in_tagged: painter.setPen(QPen(QColor(255, 159, 28), 1))
                else: painter.setPen(QPen(QColor(65, 90, 119, 100), 1))
                painter.drawLine(x, int(mid_y - bar_h/2), x, int(mid_y + bar_h/2))

        # 4. Draw Playhead
        px = int(self.playhead_ratio * w)
        painter.setPen(QPen(Qt.white, 2))
        painter.drawLine(px, 0, px, h)
        
        # 5. Draw Active Selection Handles (Cyber-style thin lines)
        active_x = int(self.start_ratio * w)
        active_w = int((self.end_ratio - self.start_ratio) * w)
        end_x = active_x + active_w
        
        # Draw thin vertical lines for accuracy
        painter.setPen(QPen(QColor(0, 255, 240), 1))
        painter.drawLine(active_x, 0, active_x, h)
        painter.drawLine(end_x, 0, end_x, h)
        
        # Small "grabbers" at the top and bottom
        painter.setBrush(QBrush(QColor(0, 255, 240)))
        painter.setPen(Qt.NoPen)
        grab_h, grab_w = 12, 6
        painter.drawRect(int(active_x - grab_w/2), 0, grab_w, grab_h)
        painter.drawRect(int(active_x - grab_w/2), h - grab_h, grab_w, grab_h)
        painter.drawRect(int(end_x - grab_w/2), 0, grab_w, grab_h)
        painter.drawRect(int(end_x - grab_w/2), h - grab_h, grab_w, grab_h)

    def keyPressEvent(self, event):
        # Precise Nudging (0.1% increments)
        step = 0.001 
        if event.key() == Qt.Key_Left:
            self.start_ratio = max(0, self.start_ratio - step)
        elif event.key() == Qt.Key_Right:
            self.start_ratio = min(self.end_ratio - 0.005, self.start_ratio + step)
        elif event.key() == Qt.Key_A: # Nudge end left (A key)
            self.end_ratio = max(self.start_ratio + 0.005, self.end_ratio - step)
        elif event.key() == Qt.Key_D: # Nudge end right (D key)
            self.end_ratio = min(1.0, self.end_ratio + step)
        self.update()

class ModernButton(QPushButton):
    def __init__(self, text, color="#00b4d8"):
        super().__init__(text)
        self.setStyleSheet(f"""
            QPushButton {{ background-color: {color}; color: white; border-radius: 5px; padding: 8px 15px; font-weight: bold; border: none; }}
            QPushButton:hover {{ background-color: #90e0ef; color: #03045e; }}
            QPushButton:disabled {{ background-color: #1b263b; color: #415a77; }}
        """)

class TikTokDatasetApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("TikTok Video Dataset Tool")
        self.resize(1100, 900)
        self.username = "Unknown"
        self.ask_for_username()
        
        self.current_path = None
        self.current_url = None
        self.duration = 0
        self.current_title = "video"
        self.export_dir = os.path.abspath("output")
        
        self.media_player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.video_widget = QVideoWidget()
        self.media_player.setAudioOutput(self.audio_output)
        self.media_player.setVideoOutput(self.video_widget)
        
        self.init_ui()
        
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_playback_ui)
        self.timer.start(50)

    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        self.setStyleSheet("QMainWindow { background-color: #000814; } QLabel { color: #caf0f8; font-family: 'Segoe UI'; }")

        top_bar = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Paste TikTok URL here...")
        self.url_input.setStyleSheet("background: #001d3d; color: white; border: 1px solid #003566; padding: 10px; border-radius: 5px;")
        self.download_btn = ModernButton("DOWNLOAD", "#0077b6")
        self.download_btn.clicked.connect(self.handle_download)
        top_bar.addWidget(self.url_input)
        top_bar.addWidget(self.download_btn)
        main_layout.addLayout(top_bar)

        self.progress = QProgressBar()
        self.progress.setVisible(False)
        main_layout.addWidget(self.progress)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #00b4d8; font-weight: bold;")
        self.status_lbl.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(self.status_lbl)

        export_box = QHBoxLayout()
        self.export_path_lbl = QLabel("Export Folder: " + self.export_dir)
        self.export_path_lbl.setStyleSheet("color: #90e0ef; font-size: 13px;")
        browse_btn = ModernButton("BROWSE", "#0077b6")
        browse_btn.clicked.connect(self.select_export_dir)
        export_box.addWidget(self.export_path_lbl)
        export_box.addStretch()
        export_box.addWidget(browse_btn)
        main_layout.addLayout(export_box)

        splitter = QSplitter(Qt.Vertical)
        
        video_wrap = QWidget()
        video_wrap_layout = QHBoxLayout(video_wrap)
        self.video_widget.setMinimumHeight(350)
        self.video_widget.setStyleSheet("background: black; border: 1px solid #003566;")
        video_wrap_layout.addWidget(self.video_widget)
        splitter.addWidget(video_wrap)

        bottom_wrap = QWidget()
        bottom_layout = QVBoxLayout(bottom_wrap)
        
        cutter_row = QHBoxLayout()
        waveform_part = QVBoxLayout()
        waveform_part.addWidget(QLabel("WAVEFORM TOOL"))
        
        # Zoom Controls
        zoom_box = QHBoxLayout()
        zoom_box.addWidget(QLabel("Zoom:"))
        self.zoom_slider = QSlider(Qt.Horizontal)
        self.zoom_slider.setRange(100, 1000) # 1x to 10x (multiplied by 100 for integer steps)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setFixedWidth(200)
        self.zoom_slider.valueChanged.connect(self.handle_zoom)
        zoom_box.addWidget(self.zoom_slider)
        zoom_box.addStretch()
        waveform_part.addLayout(zoom_box)

        # Scroll Area for Waveform
        self.waveform_scroll = QScrollArea()
        self.waveform_scroll.setWidgetResizable(True)
        self.waveform_scroll.setFixedHeight(220)
        self.waveform_scroll.setStyleSheet("background: #0d1b2a; border: 1px solid #003566;")
        
        self.cutter = WaveformCutter()
        self.cutter.positionChanged.connect(self.handle_seek)
        self.waveform_scroll.setWidget(self.cutter)
        waveform_part.addWidget(self.waveform_scroll)
        
        time_box = QHBoxLayout()
        self.cur_time_lbl, self.total_time_lbl = QLabel("00:00.0"), QLabel("00:00.0")
        time_box.addWidget(self.cur_time_lbl)
        time_box.addStretch()
        time_box.addWidget(self.total_time_lbl)
        waveform_part.addLayout(time_box)
        cutter_row.addLayout(waveform_part, 2)
        
        queue_part = QVBoxLayout()
        queue_part.addWidget(QLabel("BATCH QUEUE"))
        self.queue_list = QListWidget()
        self.queue_list.setStyleSheet("background: #001d3d; color: #ffb703; border: 1px solid #003566;")
        queue_part.addWidget(self.queue_list)
        
        queue_part.addWidget(QLabel("HISTORY (Local DB)"))
        self.history_list = QListWidget()
        self.history_list.setStyleSheet("background: #001d3d; color: #caf0f8; border: 1px solid #003566; font-size: 11px;")
        queue_part.addWidget(self.history_list)
        
        cutter_row.addLayout(queue_part, 1)
        
        bottom_layout.addLayout(cutter_row)

        ctrl_box = QHBoxLayout()
        self.play_btn = ModernButton("PLAY/PAUSE", "#219ebc")
        self.play_btn.clicked.connect(self.toggle_play)
        
        # Undo/Redo Buttons
        self.undo_btn = ModernButton("↺ UNDO", "#457b9d")
        self.undo_btn.clicked.connect(self.handle_undo)
        self.redo_btn = ModernButton("↻ REDO", "#457b9d")
        self.redo_btn.clicked.connect(self.handle_redo)
        
        self.label_combo = QComboBox()
        self.label_combo.setEditable(True)
        self.label_combo.addItems(["Speaker_1", "Speaker_2", "Background_Music", "Noise", "Funny_Sound"])
        self.label_combo.setStyleSheet("""
            QComboBox { background: #001d3d; color: white; border: 1px solid #003566; padding: 5px; border-radius: 3px; min-width: 150px; }
            QComboBox QAbstractItemView { background: #001d3d; color: white; selection-background-color: #0077b6; }
        """)
        
        self.add_clip_btn = ModernButton("+ ADD CLIP AREA", "#ffb703")
        self.add_clip_btn.clicked.connect(self.tag_current_selection)
        self.save_all_btn = ModernButton("SAVE ALL TO WAV", "#fb8500")
        self.save_all_btn.clicked.connect(self.process_batch)
        self.add_clip_btn.setEnabled(False)
        self.save_all_btn.setEnabled(False)
        
        ctrl_box.addWidget(self.play_btn)
        ctrl_box.addWidget(self.undo_btn)
        ctrl_box.addWidget(self.redo_btn)
        ctrl_box.addStretch()
        ctrl_box.addWidget(QLabel("Label:"))
        ctrl_box.addWidget(self.label_combo)
        ctrl_box.addWidget(self.add_clip_btn)
        ctrl_box.addWidget(self.save_all_btn)
        bottom_layout.addLayout(ctrl_box)

        splitter.addWidget(bottom_wrap)
        main_layout.addWidget(splitter)
        
        # Load initial labels from folder
        self.update_label_list()
        self.load_history()
        
        # Shortcuts
        from PySide6.QtGui import QShortcut, QKeySequence
        QShortcut(QKeySequence("Ctrl+Z"), self, self.handle_undo)
        QShortcut(QKeySequence("Ctrl+Y"), self, self.handle_redo)

    def handle_undo(self):
        if self.cutter.undo():
            self.update_queue_list()
            self.status_lbl.setText("Undo successful")

    def handle_redo(self):
        if self.cutter.redo():
            self.update_queue_list()
            self.status_lbl.setText("Redo successful")

    def update_queue_list(self):
        self.queue_list.clear()
        for reg in self.cutter.tagged_regions:
            start_s = (reg["start"] * self.duration) / 1000
            end_s = (reg["end"] * self.duration) / 1000
            display_name = reg["name"] if reg["name"] else "Clip"
            self.queue_list.addItem(f"{display_name}: {start_s:.1f}s - {end_s:.1f}s")

    def ask_for_username(self):
        name, ok = QInputDialog.getText(self, "Welcome", "Masukkan Nama Anda (untuk tag labeling):")
        if ok and name:
            self.username = name.strip()
        else:
            self.username = "User_" + str(np.random.randint(1000, 9999))

    def show_premium_alert(self, title, message):
        """Shows a styled dark-theme message box."""
        msg = QMessageBox(self)
        msg.setWindowTitle(title)
        msg.setText(message)
        msg.setIcon(QMessageBox.Information)
        msg.setStyleSheet("""
            QMessageBox { background-color: #001d3d; color: #caf0f8; }
            QLabel { color: #caf0f8; font-size: 14px; font-family: 'Segoe UI'; }
            QPushButton { background-color: #003566; color: white; border-radius: 5px; padding: 5px 15px; min-width: 80px; }
            QPushButton:hover { background-color: #00b4d8; }
        """)
        msg.exec()

    def load_history(self):
        """Loads processed videos from Turso into the history list."""
        self.history_list.clear()
        try:
            from downloader import TikTokDownloader
            db = TikTokDownloader()
            rows = db.get_history()
            for title, vid, worker in rows:
                self.history_list.addItem(f"[{worker}] {title}")
        except Exception as e:
            print(f"History Load Error: {e}")
            self.history_list.addItem("Error loading history from cloud.")

    def handle_zoom(self, value):
        zoom_factor = value / 100.0
        new_width = int(self.waveform_scroll.viewport().width() * zoom_factor)
        self.cutter.setFixedWidth(new_width)
        self.ensure_playhead_visible()

    def ensure_playhead_visible(self):
        # Auto-scroll to playhead if it's off-screen
        if self.duration > 0:
            px = int((self.media_player.position() / self.duration) * self.cutter.width())
            viewport_w = self.waveform_scroll.viewport().width()
            cur_scroll = self.waveform_scroll.horizontalScrollBar().value()
            
            if px < cur_scroll or px > cur_scroll + viewport_w:
                self.waveform_scroll.horizontalScrollBar().setValue(int(px - viewport_w/2))

    def select_export_dir(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Select Export Folder", self.export_dir)
        if dir_path:
            self.export_dir = dir_path
            self.export_path_lbl.setText("Export Folder: " + dir_path)
            self.update_label_list()

    def update_label_list(self):
        """Scans export_dir for existing filenames to populate labels."""
        if not os.path.exists(self.export_dir): return
        
        existing_labels = set()
        for f in os.listdir(self.export_dir):
            if f.endswith(".mp3"):
                # Try to extract the label part (before first underscore or before .mp3)
                label = f.split(".")[0]
                if "_" in label:
                    # If it has a counter like 'Speaker_1', take 'Speaker'
                    label = "_".join(label.split("_")[:-1])
                existing_labels.add(label)
        
        # Merge with presets and update combo
        presets = {"Speaker_1", "Speaker_2", "Background_Music", "Noise", "Funny_Sound"}
        all_labels = sorted(list(existing_labels.union(presets)))
        
        current_text = self.label_combo.currentText()
        self.label_combo.clear()
        self.label_combo.addItems(all_labels)
        self.label_combo.setEditText(current_text)

    def handle_download(self):
        url = self.url_input.text().strip()
        if not url: return
        
        self.status_lbl.setText("Checking database & downloading...")
        self.status_lbl.setStyleSheet("color: #00b4d8; font-weight: bold;")
        self.download_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, 0)
        self.worker = DownloadWorker(url)
        self.worker.finished.connect(self.on_dl_success)
        self.worker.error.connect(self.on_dl_error)
        self.worker.start()

    def on_dl_success(self, path, title, from_db, worker_name=""):
        self.progress.setVisible(False)
        self.download_btn.setEnabled(True)
        
        if from_db:
            self.status_lbl.setText(f"SKIP: ALREADY LABELED BY {worker_name.upper()}")
            self.status_lbl.setStyleSheet("color: #ffb703; font-weight: bold;")
            return

        self.status_lbl.setText("New video downloaded successfully!")
        self.status_lbl.setStyleSheet("color: #00f5d4; font-weight: bold;")
            
        self.duration = 0
        self.current_path = path
        self.current_url = self.url_input.text().strip()
        self.current_title = "".join(x for x in title if x.isalnum() or x in "._- ").strip()[:30]
        self.media_player.setSource(QUrl.fromLocalFile(os.path.abspath(path)))
        self.queue_list.clear()
        self.cutter.clear_tagged()
        self.wv_worker = WaveformWorker(path)
        self.wv_worker.finished.connect(self.cutter.set_waveform)
        self.wv_worker.start()
        self.load_history()

    def on_dl_error(self, err):
        self.download_btn.setEnabled(True)
        self.progress.setVisible(False)
        QMessageBox.warning(self, "Error", err)

    def toggle_play(self):
        if self.media_player.playbackState() == QMediaPlayer.PlayingState: self.media_player.pause()
        else: self.media_player.play()

    def update_playback_ui(self):
        if self.duration == 0:
            self.duration = self.media_player.duration()
            if self.duration > 0:
                self.total_time_lbl.setText(self.format_time(self.duration))
                self.add_clip_btn.setEnabled(True)
                self.save_all_btn.setEnabled(True)
                self.download_btn.setEnabled(True)
                self.progress.setVisible(False)
        pos = self.media_player.position()
        if hasattr(self, 'cur_time_lbl'):
            self.cur_time_lbl.setText(self.format_time(pos))
        if self.duration > 0: 
            ratio = pos / self.duration
            self.cutter.set_playhead(ratio)
            # Only auto-scroll if playback is active or zoom is high
            if self.media_player.playbackState() == QMediaPlayer.PlayingState:
                self.ensure_playhead_visible()

    def handle_seek(self, ratio):
        if self.duration > 0:
            self.media_player.setPosition(int(ratio * self.duration))

    def format_time(self, ms):
        s = ms / 1000
        m, s = divmod(s, 60)
        return f"{int(m):02d}:{s:04.1f}"

    def tag_current_selection(self):
        label = self.label_combo.currentText().strip()
        self.cutter.add_current_to_tagged(label)
        self.update_queue_list()
        
        # Add to combo items if it's a new label
        if self.label_combo.findText(label) == -1:
            self.label_combo.addItem(label)

    def update_queue_list(self):
        self.queue_list.clear()
        for reg in self.cutter.tagged_regions:
            start_s = (reg["start"] * self.duration) / 1000
            end_s = (reg["end"] * self.duration) / 1000
            display_name = reg["name"] if reg["name"] else "Clip"
            self.queue_list.addItem(f"{display_name}: {start_s:.1f}s - {end_s:.1f}s")

    def process_batch(self):
        if not self.cutter.tagged_regions: return
        self.save_all_btn.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, len(self.cutter.tagged_regions))
        self.batch_processing(0)

    def batch_processing(self, index):
        if index >= len(self.cutter.tagged_regions):
            # MARK AS PROCESSED IN CLOUD DB ONLY AFTER SUCCESSFUL EXPORT
            if self.current_url:
                from downloader import TikTokDownloader
                db = TikTokDownloader()
                vid = db.extract_video_id(self.current_url)
                if vid:
                    db.mark_url_processed(vid, self.current_url, self.current_title, self.current_path, self.username)
            
            self.save_all_btn.setEnabled(True)
            self.progress.setVisible(False)
            QMessageBox.information(self, "Success", "All clips saved as WAV and marked as processed!")
            self.queue_list.clear()
            self.cutter.clear_tagged()
            self.update_label_list() # Refresh labels from folder
            self.load_history() # Refresh history
            return
        reg = self.cutter.tagged_regions[index]
        start_s, end_s = (reg["start"] * self.duration) / 1000, (reg["end"] * self.duration) / 1000
        filename = f"{reg['name']}.wav" if reg["name"] else f"{self.current_title}_{index+1}.wav"
        
        self.clip_worker = ClipWorker(self.current_path, start_s, end_s, filename, export_dir=self.export_dir)
        self.clip_worker.finished.connect(lambda: self.on_clip_done(index))
        self.clip_worker.start()

    def on_clip_done(self, index):
        self.progress.setValue(index + 1)
        self.batch_processing(index + 1)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = TikTokDatasetApp()
    window.show()
    sys.exit(app.exec())
