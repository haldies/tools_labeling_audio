import os
import subprocess
import yt_dlp
import uuid

class TikTokDownloader:
    def __init__(self, download_dir="downloads", output_dir="output"):
        self.download_dir = download_dir
        self.output_dir = output_dir
        
        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir)
        if not os.path.exists(self.output_dir):
            os.makedirs(self.output_dir)

    def download_video(self, url):
        """Downloads video from TikTok URL and returns the local path."""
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
            # Find the actual file downloaded
            ext = info.get('ext', 'mp4')
            filepath = os.path.join(self.download_dir, f"{random_name}.{ext}")
            return filepath, info.get('title', 'Unknown Title')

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
