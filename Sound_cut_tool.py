import argparse
from scipy.io import wavfile

if __name__ == "__main__":
    # --- Arguments Setup ---
    parser = argparse.ArgumentParser(description="Precision WAV File Trimmer")
    parser.add_argument("filename", type=str, help="Path to the input WAV file")
    parser.add_argument("start_sec", type=float, help="Start time for the cut (in seconds)")
    parser.add_argument("end_sec", type=float, help="End time for the cut (in seconds)")
    args = parser.parse_args()
    
    print(f"[INFO] Reading file: {args.filename}")
    fs, data = wavfile.read(args.filename)

    # --- Data Trimming ---
    # Must cast to integer because array indices cannot be floats
    start_sample = int(args.start_sec * fs)
    end_sample = int(args.end_sec * fs)
    
    # Boundary check (Engineering best practice)
    if start_sample >= len(data):
        print(f"[ERROR] Start time ({args.start_sec}s) exceeds file length!")
        exit(1)
        
    cut_data = data[start_sample:end_sample]

    # --- Dynamic File Naming ---
    # Creates a name like: recording_trimmed_5.0-15.0.wav
    output_filename = args.filename.replace(".wav", f"_trimmed_{args.start_sec}-{args.end_sec}.wav")
    
    # --- Saving ---
    wavfile.write(output_filename, fs, cut_data)
    print(f"[INFO] Success! Trimmed file saved as: {output_filename}")