import numpy as np
import pyqtgraph as pg
import matplotlib.pyplot as plt
from scipy.io import wavfile
from scipy.signal import firwin, filtfilt, spectrogram


# Global Configurations
WAV_FILE = "test_1_kHz_tube_trimmed_10.0-20.0.WAV"  # Audio file path
FS = 44100                                  # Sampling Rate (Hz)
LOWCUT = 30                              # Lower cutoff frequency (Hz)
HIGHCUT = 2000.0                            # Upper cutoff frequency (Hz)
NUMTAPS = 2205                               # FIR filter taps (Must be odd)

# --- Analysis Time Windows (Seconds) ---
# We MUST adjust these based on the specific recording to get valid SNR/NR
NOISE_START_SEC = 1.0  # Start time of a segment containing ONLY background noise
NOISE_END_SEC = 3.0    # End time of the noise-only segment
SIGNAL_START_SEC =4.0 # Start time of a segment containing the target signal (e.g., breath/pulse)
SIGNAL_END_SEC = 6.0   # End time of the target signal segment


# DSP & Utility Functions

def read_and_split_wav(file_path):
    """
    Reads a stereo WAV file and splits it into two separate channels.
    Assumes Channel 0 is Mic 2 (External/Noise) and Channel 1 is Mic 1 (Internal/Signal).
    """
    print(f"[INFO] Loading WAV file: {file_path}")
    try:
        sample_rate, data = wavfile.read(file_path)
        if len(data.shape) != 2 or data.shape[1] != 2:
            print("[ERROR] The file is not stereo. Cannot proceed.")
            return None, None
            
        mic2_external = data[:, 1].astype(np.float64) # Right channel (GND)
        mic1_internal = data[:, 0].astype(np.float64) # Left channel (3.3V)
        
        # Mean Removal (DC Blocking)
        mic1_internal = mic1_internal - np.mean(mic1_internal)
        mic2_external = mic2_external - np.mean(mic2_external)

        return mic1_internal, mic2_external
    except Exception as e:
        print(f"[ERROR] Failed to read WAV file. Details: {e}")
        return None, None

def plot_raw_signals(mic1, mic2, fs):
    """
    Plots the raw data of both microphones in a synchronized Matplotlib window.
    Execution halts until the user closes the window.
    """
    print("[INFO] Displaying raw signals. Close the window to continue processing...")
    time_axis = np.linspace(0, len(mic1) / fs, num=len(mic1))
    
    plt.figure(figsize=(12, 6))
    
    # Mic 2 - External Noise
    ax1 = plt.subplot(2, 1, 1)
    plt.plot(time_axis, mic2, color='blue', linewidth=0.5)
    plt.title('Raw Data - Mic 2: External Noise (Reference)')
    plt.ylabel('Amplitude')
    plt.grid(True)
    
    # Mic 1 - Internal Signal
    plt.subplot(2, 1, 2, sharex=ax1) # Locked X-axis for synchronized zooming
    plt.plot(time_axis, mic1, color='red', linewidth=0.5)
    plt.title('Raw Data - Mic 1: Internal Signal (Primary)')
    plt.xlabel('Time (s)')
    plt.ylabel('Amplitude')
    plt.grid(True)
    plt.tight_layout()
    plt.show(block=True)

def bandpass_filter(data, fs, lowcut, highcut, numtaps):
    """
    Applies a zero-phase FIR bandpass filter using a Hamming window.
    """
    nyquist = 0.5 * fs
    fir_coeff = firwin(numtaps, [lowcut/nyquist, highcut/nyquist], pass_zero=False, window='hamming')
    filtered_data = filtfilt(fir_coeff, [1.0], data)
    return filtered_data

def apply_nlms(primary, reference, fs, numtaps=256, mu_fast=0.5, mu_slow=0.005, calib_time=2.0, eps=1e-8):
    """
    Applies the Normalized Least Mean Squares (NLMS) adaptive filter.
    """
    n_samples = len(primary)
    w = np.zeros(numtaps)
    clean_out = np.zeros(n_samples)
    calib_samples = int(calib_time * fs)
    
    for i in range(numtaps - 1, n_samples):
        x_window = reference[i - numtaps + 1 : i + 1][::-1]
        y = np.dot(w, x_window)
        e = primary[i] - y
        clean_out[i] = e
        
        current_mu = mu_fast if i < calib_samples else mu_slow
        norm_factor = np.dot(x_window, x_window) + eps
        w = w + (current_mu / norm_factor) * e * x_window
        
    return clean_out

def calculate_power(signal_segment):
    """Calculates the average power (variance) of a discrete signal array."""
    return np.mean(np.square(signal_segment))

def calculate_metrics(original_signal, clean_signal, fs, noise_bounds, signal_bounds):
    """
    Calculates Noise Reduction (NR) and Signal-to-Noise Ratio (SNR) improvements.
    Requires predefined time bounds (in seconds) for valid calculation.
    """
    # Convert seconds to indices
    n_start, n_end = int(noise_bounds[0] * fs), int(noise_bounds[1] * fs)
    s_start, s_end = int(signal_bounds[0] * fs), int(signal_bounds[1] * fs)
    
    # 1. Noise Reduction (NR) Calculation
    noise_power_before = calculate_power(original_signal[n_start:n_end])
    noise_power_after = calculate_power(clean_signal[n_start:n_end])
    
    nr_db = 0
    if noise_power_after > 0:
        nr_db = 10 * np.log10(noise_power_before / noise_power_after)
        
    # 2. SNR Calculation
    signal_power_before = calculate_power(original_signal[s_start:s_end])
    signal_power_after = calculate_power(clean_signal[s_start:s_end])
    
    snr_before = 10 * np.log10(signal_power_before / noise_power_before) if noise_power_before > 0 else 0
    snr_after = 10 * np.log10(signal_power_after / noise_power_after) if noise_power_after > 0 else 0
    snr_improvement = snr_after - snr_before

    print("\n--- Quantitative Engineering Metrics ---")
    print(f"Noise Power Before NLMS: {noise_power_before:.2e}")
    print(f"Noise Power After NLMS:  {noise_power_after:.2e}")
    print(f"Total Noise Reduction:   {nr_db:.2f} dB")
    print(f"SNR Before Processing:   {snr_before:.2f} dB")
    print(f"SNR After Processing:    {snr_after:.2f} dB")
    print(f"Delta SNR (Improvement): {snr_improvement:.2f} dB")
    print("----------------------------------------\n")

def display_dashboard(clean_data, fs, highcut):
    """
    Creates a high-performance PyQtGraph dashboard showing Time, Frequency, and Spectrogram domains.
    """
    print("[INFO] Launching PyQtGraph Dashboard...")
    app = pg.mkQApp("Stethoscope Dashboard")
    win = pg.GraphicsLayoutWidget(show=True, title="Digital Stethoscope Analysis")
    win.resize(1000, 800)
    pg.setConfigOptions(antialias=True)
    
    # 1. Time Domain
    time_axis = np.arange(len(clean_data)) / fs
    p1 = win.addPlot(title="Time Domain (Cleaned Signal)", row=0, col=0)
    p1.plot(time_axis, clean_data, pen='c')
    p1.setLabel('left', "Amplitude")
    p1.setLabel('bottom', "Time", units='s')
    p1.showGrid(x=True, y=True)

    # 2. Frequency Domain (FFT)
    Y_k = np.abs(np.fft.rfft(clean_data))
    omega_k = np.fft.rfftfreq(len(clean_data), 1 / fs)
    p2 = win.addPlot(title="Frequency Spectrum (FFT)", row=1, col=0)
    p2.plot(omega_k, Y_k, pen='r')
    p2.setLabel('left', "Magnitude")
    p2.setLabel('bottom', "Frequency", units='Hz')
    p2.setXRange(0, highcut)
    p2.showGrid(x=True, y=True)

    # 3. Spectrogram
    f, t, Sxx = spectrogram(clean_data, fs, nperseg=4096, noverlap=2048)
    Sxx_db = 10 * np.log10(Sxx + 1e-10)
    p3 = win.addPlot(title="Spectrogram", row=2, col=0)
    img = pg.ImageItem()
    p3.addItem(img)
    colormap = pg.colormap.get('viridis')
    img.setColorMap(colormap)
    img.setImage(Sxx_db.T, autoLevels=True)
    img.setRect(pg.QtCore.QRectF(0, 0, t[-1], f[-1]))
    p3.setLabel('left', "Frequency", units='Hz')
    p3.setLabel('bottom', "Time", units='s')
    p3.setYRange(0, highcut)
    
    pg.exec()

def plot_final_comparison(mic1_raw, mic2_raw, clean_signal, fs):
    """
    Plots the raw signals vs the final cleaned signal on a single set of axes.
    Removes DC offset from raw signals purely for visual comparison.
    """
    print("[INFO] Displaying final comparison plot (Before vs After)...")
    time_axis = np.linspace(0, len(mic1_raw) / fs, num=len(mic1_raw))


    mic1_centered = mic1_raw - np.mean(mic1_raw)
    mic2_centered = mic2_raw - np.mean(mic2_raw)

    plt.figure(figsize=(14, 7))
    

    plt.plot(time_axis, mic2_centered, color='blue', alpha=0.3, label='Raw Mic 2 (External Noise)')
    plt.plot(time_axis, mic1_centered, color='red', alpha=0.3, label='Raw Mic 1 (Internal Signal)')
    
   
    plt.plot(time_axis, clean_signal, color='green', linewidth=1.5, label='Final Cleaned Signal (NLMS)')
    
    plt.title('System Performance: Raw Inputs vs. Cleaned Output')
    plt.xlabel('Time (s)')
    plt.ylabel('Amplitude')
    plt.legend(loc='upper right')
    plt.grid(True)
    plt.tight_layout()
    plt.show(block=True)
# ----------------------------------------------------------------------

# Main Execution Pipeline
if __name__ == "__main__":
    
    # 1. Read Audio Data
    mic1_internal, mic2_external = read_and_split_wav(WAV_FILE)
    
    if mic1_internal is not None:
        
        # 2. Plot Raw Data (Halt execution until closed)
        plot_raw_signals(mic1_internal, mic2_external, FS)
        
        # 3. Apply Bandpass Filter
        print("[INFO] Applying FIR Bandpass Filter to both channels...")
        mic1_bpf = bandpass_filter(mic1_internal, FS, LOWCUT, HIGHCUT, NUMTAPS)
        mic2_bpf = bandpass_filter(mic2_external, FS, LOWCUT, HIGHCUT, NUMTAPS)
        
        # 4. Apply Active Noise Cancellation (NLMS)
        print("[INFO] Applying NLMS Adaptive Filter...")
        clean_audio = apply_nlms(
            primary=mic1_bpf, 
            reference=mic2_bpf, 
            fs=FS, 
            numtaps=512, 
            mu_fast=0.1, 
            mu_slow=0.001, 
            calib_time=1.0
        )
        
        # 5. Calculate Metrics
        calculate_metrics(
            original_signal=mic1_bpf, 
            clean_signal=clean_audio, 
            fs=FS, 
            noise_bounds=(SIGNAL_START_SEC, SIGNAL_END_SEC), 
            signal_bounds=(SIGNAL_START_SEC, SIGNAL_END_SEC)
        )
        
        # 6. Display Final Dashboard
        start_idx = int(SIGNAL_START_SEC * FS) 
        end_idx = int(SIGNAL_END_SEC * FS)

        clean_audio_steady = clean_audio[start_idx:end_idx]
        mic1_steady = mic1_internal[start_idx:end_idx]
        mic2_steady = mic2_external[start_idx:end_idx]
        clean_audio_steady=clean_audio_steady-np.mean(clean_audio_steady)
        mic1_steady = mic1_steady-np.mean(mic1_steady)
        mic2_steady = mic2_steady-np.mean(mic2_steady)

        display_dashboard(clean_audio_steady, FS, HIGHCUT)

        #7
        plot_final_comparison(mic1_steady, mic2_steady, clean_audio_steady, FS)
        
        print("[INFO] Processing completed successfully.")