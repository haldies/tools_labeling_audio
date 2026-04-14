import os
import subprocess
import argparse
import random
import shutil
from datetime import timedelta

def get_audio_duration(file_path):
    """Gets duration of audio file using ffprobe."""
    cmd = [
        'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
        '-of', 'default=noprint_wrappers=1:nokey=1', file_path
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(result.stdout.strip())
    except:
        return 0

def preprocess_audio(input_file, output_file, sample_rate=16000, start=0, duration=None):
    """Applies best practices for audio dataset preprocessing."""
    af_filters = [
        'loudnorm=I=-16:TP=-1.5:LRA=11',
        f'aresample={sample_rate}',
        'silenceremove=start_threshold=-50dB:start_duration=0.5:stop_threshold=-50dB:stop_duration=0.5:window=0'
    ]
    
    cmd = ['ffmpeg', '-y']
    if start > 0: cmd.extend(['-ss', str(start)])
    if duration: cmd.extend(['-t', str(duration)])
        
    cmd.extend([
        '-i', input_file,
        '-af', ",".join(af_filters),
        '-ac', '1',
        output_file
    ])
    
    try:
        subprocess.run(cmd, check=True, capture_output=True)
        return True
    except subprocess.CalledProcessError:
        return False

def main():
    parser = argparse.ArgumentParser(description="Professional Audio Dataset Preprocessor.")
    parser.add_argument("--input", default="output", help="Folder containing raw clips")
    parser.add_argument("--output", default="dataset_clean", help="Base output folder")
    parser.add_argument("--sr", type=int, default=16000, help="Sample Rate")
    parser.add_argument("--segment", type=float, default=0, help="Fixed length in seconds to auto-split")
    parser.add_argument("--split", type=float, default=0.8, help="Train/Test split ratio (default: 0.8)")
    
    args = parser.parse_args()
    
    if not os.path.exists(args.input):
        print(f"Error: Input directory '{args.input}' not found.")
        return

    # Clean previous output to avoid mixing old and new splits
    if os.path.exists(args.output):
        shutil.rmtree(args.output)
    os.makedirs(args.output)

    files = [f for f in os.listdir(args.input) if f.lower().endswith(('.mp3', '.wav', '.m4a'))]
    print(f"Found {len(files)} files. Analyzing, Processing & Splitting...\n")
    
    label_files_map = {} # {label: [processed_file_paths]}
    stats = {} # {label: {"count": 0, "total": 0, "min": inf, "max": 0}}
    
    overall_min = float('inf')
    overall_max = 0
    
    # First pass: Process all files into a temporary flat structure or just track them
    temp_dir = os.path.join(args.output, "_temp_")
    os.makedirs(temp_dir, exist_ok=True)

    for f in files:
        in_path = os.path.join(args.input, f)
        base_label = f.rsplit(".", 1)[0]
        parts = base_label.split("_")
        # If the last part is a number, it's likely an index from our auto-numbering
        if len(parts) > 1 and parts[-1].isdigit():
            cleaned_label = "_".join(parts[:-1])
        else:
            cleaned_label = base_label
        
        full_duration = get_audio_duration(in_path)
        if full_duration == 0: continue

        if cleaned_label not in stats:
            stats[cleaned_label] = {"count": 0, "total_duration": 0.0, "min": float('inf'), "max": 0.0}
            label_files_map[cleaned_label] = []
            
        # Segmenting Logic
        if args.segment > 0 and full_duration > args.segment:
            num_chunks = int(full_duration // args.segment)
            for i in range(num_chunks):
                chunk_name = f"{os.path.splitext(f)[0]}_seg{i+1}.wav"
                out_path = os.path.join(temp_dir, chunk_name)
                if preprocess_audio(in_path, out_path, args.sr, start=i*args.segment, duration=args.segment):
                    label_files_map[cleaned_label].append(out_path)
                    d = args.segment
                    stats[cleaned_label]["count"] += 1
                    stats[cleaned_label]["total_duration"] += d
                    stats[cleaned_label]["min"] = min(stats[cleaned_label]["min"], d)
                    stats[cleaned_label]["max"] = max(stats[cleaned_label]["max"], d)
                    overall_min = min(overall_min, d)
                    overall_max = max(overall_max, d)
        else:
            out_name = os.path.splitext(f)[0] + ".wav"
            out_path = os.path.join(temp_dir, out_name)
            if preprocess_audio(in_path, out_path, args.sr):
                actual_duration = get_audio_duration(out_path)
                if actual_duration > 0:
                    label_files_map[cleaned_label].append(out_path)
                    stats[cleaned_label]["count"] += 1
                    stats[cleaned_label]["total_duration"] += actual_duration
                    stats[cleaned_label]["min"] = min(stats[cleaned_label]["min"], actual_duration)
                    stats[cleaned_label]["max"] = max(stats[cleaned_label]["max"], actual_duration)
                    overall_min = min(overall_min, actual_duration)
                    overall_max = max(overall_max, actual_duration)
        
        print(f"[*] Processing: {f}", end="\r")

    print("\n\nOrganizing folders (Train/Test) and moving files...")
    
    # Second pass: Move files to final train/test folder structure
    for label, file_list in label_files_map.items():
        random.shuffle(file_list)
        split_idx = int(len(file_list) * args.split)
        
        train_files = file_list[:split_idx]
        test_files = file_list[split_idx:]
        
        # Create directories
        train_dir = os.path.join(args.output, "train", label)
        test_dir = os.path.join(args.output, "test", label)
        os.makedirs(train_dir, exist_ok=True)
        os.makedirs(test_dir, exist_ok=True)
        
        for p in train_files:
            shutil.move(p, os.path.join(train_dir, os.path.basename(p)))
        for p in test_files:
            shutil.move(p, os.path.join(test_dir, os.path.basename(p)))

    # Remove temp dir
    if os.path.exists(temp_dir):
        shutil.rmtree(temp_dir)

    # Print Report (Same as before)
    print("\n" + "="*75)
    print("                      DATASET QUALITY & SPLIT REPORT")
    print("="*75)
    print(f"{'LABEL':<25} | {'CLIPS':<6} | {'TRAIN':<6} | {'TEST':<6} | {'TOTAL DUR'}")
    print("-" * 75)
    
    total_all_duration = 0
    total_all_clips = 0
    total_train = 0
    total_test = 0
    
    for label, data in sorted(stats.items()):
        total_all_duration += data['total_duration']
        total_all_clips += data['count']
        
        n_train = len(os.listdir(os.path.join(args.output, "train", label)))
        n_test = len(os.listdir(os.path.join(args.output, "test", label)))
        total_train += n_train
        total_test += n_test
        
        dur_str = str(timedelta(seconds=int(data['total_duration'])))
        print(f"{label[:25]:<25} | {data['count']:<6} | {n_train:<6} | {n_test:<6} | {dur_str}")
        
    print("-" * 75)
    print(f"{'TOTAL ALL':<25} | {total_all_clips:<6} | {total_train:<6} | {total_test:<6} | {str(timedelta(seconds=int(total_all_duration)))}")
    print("="*75)
    print(f"\nFinal dataset split 80/20 ready in: {os.path.abspath(args.output)}")

if __name__ == "__main__":
    main()
