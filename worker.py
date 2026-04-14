from PySide6.QtCore import QThread, Signal
from downloader import TikTokDownloader

class DownloadWorker(QThread):
    finished = Signal(str, str, bool, str) # filepath, title, from_db, worker_name
    error = Signal(str)

    def __init__(self, url):
        super().__init__()
        self.url = url
        self.downloader = TikTokDownloader()

    def run(self):
        try:
            filepath, title, from_db, worker_name = self.downloader.download_video(self.url)
            self.finished.emit(filepath, title, from_db, worker_name)
        except Exception as e:
            self.error.emit(str(e))

class ClipWorker(QThread):
    finished = Signal(str) # output_path
    error = Signal(str)

    def __init__(self, input_path, start_time, end_time, filename, export_dir=None):
        super().__init__()
        self.input_path = input_path
        self.start_time = start_time
        self.end_time = end_time
        self.filename = filename
        self.export_dir = export_dir
        self.downloader = TikTokDownloader()

    def run(self):
        try:
            output_path = self.downloader.clip_audio(
                self.input_path, 
                self.start_time, 
                self.end_time, 
                self.filename,
                custom_export_dir=self.export_dir
            )
            self.finished.emit(output_path)
        except Exception as e:
            self.error.emit(str(e))

class WaveformWorker(QThread):
    finished = Signal(object) # numpy array
    error = Signal(str)

    def __init__(self, input_path):
        super().__init__()
        self.input_path = input_path
        self.downloader = TikTokDownloader()

    def run(self):
        try:
            data = self.downloader.get_waveform_data(self.input_path)
            self.finished.emit(data)
        except Exception as e:
            self.error.emit(str(e))
