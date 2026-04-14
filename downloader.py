import os
import subprocess
import yt_dlp
import uuid
import libsql_client
import re

class TikTokDownloader:
    def __init__(self, download_dir="downloads", output_dir="output"):
        self.download_dir = download_dir
        self.output_dir = output_dir
        
        # Turso Cloud Config
        self.db_url = "https://sqlite-haldies.aws-ap-northeast-1.turso.io"
        self.db_token = "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9.eyJhIjoicnciLCJpYXQiOjE3NzYxNzA1MjIsImlkIjoiMDE5ZDhjMDMtMTcwMS03YWM3LWI5OGUtMDAyNmZhYmU4MzIwIiwicmlkIjoiZWJkYzJkODMtMWFmYS00OWM1LTg3ZTktMzU1N2M1ODg3MjI5In0.thW_IHBqAphWmLWBynQ28nEAmo9JyyRNWsKhwq-QPwrnCTi9q_ahVTij-0sHX-67LA4rJ-JO6AS4SXP6Uc-UCQ"
        
        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir)
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)
            
        self._init_db()

    def _get_db_client(self):
        """Returns a Turso client instance."""
        return libsql_client.create_client_sync(url=self.db_url, auth_token=self.db_token)

    def _init_db(self):
        """Initializes the Turso database for tracking processed URLs."""
        client = self._get_db_client()
        # 1. Ensure table exists
        client.execute('''
            CREATE TABLE IF NOT EXISTS processed_videos (
                video_id TEXT PRIMARY KEY,
                url TEXT,
                title TEXT,
                filepath TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # 2. MIGRATION: Ensure worker_name exists (for older tables)
        try:
            client.execute("ALTER TABLE processed_videos ADD COLUMN worker_name TEXT")
            print("Database migration: Added worker_name column.")
        except:
            # Column likely already exists
            pass
            
        client.close()

    def extract_video_id(self, url):
        """Extracts unique TikTok video ID from URL, ignoring query parameters."""
        # Common patterns: /video/12345 or v/12345
        match = re.search(r'video/(\d+)', url)
        if match:
            return match.group(1)
        return None

    def get_existing_video(self, url):
        """Checks if video ID already exists in Turso DB."""
        video_id = self.extract_video_id(url)
        if not video_id:
            return None
            
        client = self._get_db_client()
        result = client.execute('SELECT filepath, title, worker_name FROM processed_videos WHERE video_id = ?', (video_id,))
        client.close()
        
        if result.rows:
            row = result.rows[0]
            # Returns: path, title, worker_name
            return row[0], row[1], row[2]
        return None

    def mark_url_processed(self, video_id, url, title, filepath, worker_name="Unknown"):
        """Saves processed video info to Turso Cloud."""
        client = self._get_db_client()
        client.execute('''
            INSERT OR REPLACE INTO processed_videos (video_id, url, title, filepath, worker_name)
            VALUES (?, ?, ?, ?, ?)
        ''', (video_id, url, title, filepath, worker_name))
        client.close()

    def get_history(self, limit=50):
        """Retrieves download history from Turso."""
        client = self._get_db_client()
        result = client.execute("SELECT title, video_id, worker_name FROM processed_videos ORDER BY timestamp DESC LIMIT ?", (limit,))
        client.close()
        return result.rows

    def download_video(self, url):
        """Downloads video from TikTok URL and returns the local path. Checks DB for duplicates."""
        # 1. Check if already processed
        existing = self.get_existing_video(url)
        if existing:
            # Returns: path, title, from_db=True, worker_name
            return existing[0], existing[1], True, existing[2]

        # 2. Extract ID for later
        video_id = self.extract_video_id(url)
        
        # 3. Download if new
        random_name = str(uuid.uuid4())
        output_tmpl = os.path.join(self.download_dir, f"{random_name}.%(ext)s")
        
        ydl_opts = {
            'format': 'best[ext=mp4]/best',
            'outtmpl': output_tmpl,
            'quiet': True,
            'no_warnings': True,
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            ext = info.get('ext', 'mp4')
            title = info.get('title', 'Unknown Title')
            filepath = os.path.join(self.download_dir, f"{random_name}.{ext}")
            
            # (Path, Title, from_db, worker_name)
            return filepath, title, False, ""

    def clip_audio(self, input_path, start_time, end_time, filename=None, custom_export_dir=None):
        """Clips audio from start_time to end_time (in seconds) using ffmpeg."""
        if not filename:
            filename = f"clip_{uuid.uuid4().hex[:8]}.wav"
        
        if not filename.endswith(".wav"):
            # If user provided .mp3, swap it to .wav
            filename = filename.rsplit('.', 1)[0] + ".wav"
            
        export_dir = custom_export_dir if custom_export_dir else self.output_dir
        if not os.path.exists(export_dir):
            os.makedirs(export_dir)
            
        # Auto-numbering logic
        base_filename = filename.rsplit('.', 1)[0]
        extension = filename.rsplit('.', 1)[1]
        output_path = os.path.join(export_dir, filename)
        counter = 1
        
        while os.path.exists(output_path):
            new_filename = f"{base_filename}_{counter}.{extension}"
            output_path = os.path.join(export_dir, new_filename)
            counter += 1
        
        cmd = [
            'ffmpeg', '-y',
            '-ss', str(start_time),
            '-to', str(end_time),
            '-i', input_path,
            '-c:a', 'pcm_s16le',
            '-ar', '44100',
            output_path
        ]
        
        print(f"Running command: {' '.join(cmd)}")
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            raise Exception(f"FFmpeg Error: {result.stderr}")
            
        return output_path

    def get_waveform_data(self, input_path, samples=1000):
        """Extracts amplitude data for waveform visualization using ffmpeg."""
        import numpy as np
        
        # Command to extract raw PCM data at a low sample rate
        cmd = [
            'ffmpeg', '-y',
            '-i', input_path,
            '-ac', '1',          # mono
            '-filter:a', f'aresample=4000', # downsample
            '-f', 's16le',       # signed 16-bit little endian
            '-acodec', 'pcm_s16le',
            'pipe:1'
        ]
        
        result = subprocess.run(cmd, capture_output=True)
        if result.returncode != 0:
            return np.array([])

        # Convert bytes to numpy array
        raw_data = np.frombuffer(result.stdout, dtype=np.int16)
        if len(raw_data) == 0:
            return np.array([])

        # Downsample further to 'samples' count for UI rendering
        chunk_size = len(raw_data) // samples
        if chunk_size == 0:
            return raw_data.astype(float)
            
        # Take max value of each chunk to show peaks
        waveform = np.array([np.abs(raw_data[i:i+chunk_size]).max() for i in range(0, len(raw_data) - chunk_size, chunk_size)])
        
        # Normalize
        if waveform.max() > 0:
            waveform = waveform / waveform.max()
            
        return waveform
