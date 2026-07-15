import numpy as np
import matplotlib.pyplot as plt
from scipy.io import wavfile
from scipy.signal import welch, csd, firwin, filtfilt

# USER CONFIGURATION PARAMETERS
WAV_FILE = "FreqSweepOUTSIDE_30-4000HZ_0.5Vpp_8sec_3.wav"        # Path to your audio recording
SWEEP_DURATION_SEC = 8.0               # Length of a SINGLE sweep cycle in seconds
MAX_FREQ_HZ = 4000                     # Upper limit for the X-axis (Freq[Hz]) in the plots

# --- Bandpass Filter (BPF) Parameters ---
BPF_LOWCUT_HZ = 20.0                   # Lower cutoff frequency (Hz)
BPF_HIGHCUT_HZ = 4200.0                # Upper cutoff frequency (Hz)
BPF_NUMTAPS = 2205                     # FIR filter taps (Must be odd for zero-phase)


def bandpass_filter(data, fs, lowcut, highcut, numtaps):
    """
    Applies a zero-phase FIR bandpass filter using a Hamming window.
    Zero-phase filtering (filtfilt) is critical here to avoid introducing 
    artificial group delays into the cross-spectral density calculations.
    """
    nyquist = 0.5 * fs
    # Generate FIR coefficients
    fir_coeff = firwin(numtaps, [lowcut/nyquist, highcut/nyquist], pass_zero=False, window='hamming')
    # Apply filter forwards and backwards to cancel phase shift
    filtered_data = filtfilt(fir_coeff, [1.0], data)
    return filtered_data

def analyze_acoustic_transfer_function(file_path):
    """
    Analyzes a continuous sweep recording to estimate the acoustic 
    isolation of the 3D-printed clip. Uses Welch's method to average out 
    uncorrelated ambient laboratory noise. The script dynamically adapts 
    to the exact recording length and hardware sampling rate.
    """
    
        # 1. DATA ACQUISITION & PRE-PROCESSING
    print(f"[INFO] Loading audio data from: {file_path}")
    try:
        # Automatically extract the hardware sampling frequency (fs) from the WAV header
        fs, data = wavfile.read(file_path)
        print(f"[INFO] Hardware sampling rate (fs) extracted: {fs} Hz")
    except Exception as e:
        print(f"[ERROR] Could not load file. Details: {e}")
        return

    # Extract channels. 
    # Assumption: Ch 0 = Internal Mic (Signal), Ch 1 = External Mic (Reference)
    mic_int = data[:, 0].astype(np.float64) 
    mic_ext = data[:, 1].astype(np.float64) 
    
    # DC Offset Removal (Zero-mean normalization)
    print("[INFO] Removing DC offset...")
    mic_int -= np.mean(mic_int)
    mic_ext -= np.mean(mic_ext)

    # Apply FIR Bandpass Filter
    print(f"[INFO] Applying FIR Bandpass Filter ({BPF_LOWCUT_HZ}Hz - {BPF_HIGHCUT_HZ}Hz, {BPF_NUMTAPS} taps)...")
    mic_int = bandpass_filter(mic_int, fs, BPF_LOWCUT_HZ, BPF_HIGHCUT_HZ, BPF_NUMTAPS)
    mic_ext = bandpass_filter(mic_ext, fs, BPF_LOWCUT_HZ, BPF_HIGHCUT_HZ, BPF_NUMTAPS)

    # 2. DYNAMIC DURATION & DSP PARAMETER CALCULATION
    # Dynamically calculate exact physical duration to prevent data loss or array overflow
    total_samples = len(mic_int)
    actual_duration_sec = total_samples / fs
    print(f"[INFO] Exact recording duration evaluated at: {actual_duration_sec:.4f} seconds")

    # NPERSEG is precisely calculated to match exactly ONE sweep cycle.
    # This ensures each Welch window captures the entire frequency range once.
    nperseg_calc = int(SWEEP_DURATION_SEC * fs)
    overlap_calc = nperseg_calc // 2 # 50% overlap for optimal variance reduction
    
    # Verify that the recording is long enough to support this window size
    if total_samples < nperseg_calc:
        print(f"[ERROR] Recording is too short ({actual_duration_sec:.1f}s) for a {SWEEP_DURATION_SEC}s sweep window.")
        return
        
    print(f"[INFO] Calculated NPERSEG: {nperseg_calc} samples ({SWEEP_DURATION_SEC} sec per window)")
    print(f"[INFO] Number of averaging windows generated: {(total_samples - nperseg_calc) // overlap_calc + 1}")

    # 3. POWER SPECTRAL DENSITY & TRANSFER FUNCTION (WELCH'S METHOD)
    print("[INFO] Computing Welch's PSD and CSD...")
    # Calculate PSD for External Mic (Pxx) - The Reference Excitation
    f, Pxx = welch(mic_ext, fs, nperseg=nperseg_calc, noverlap=overlap_calc)
    # Calculate PSD for Internal Mic (Pyy) - The Filtered Output
    _, Pyy = welch(mic_int, fs, nperseg=nperseg_calc, noverlap=overlap_calc)
    # Calculate Cross-Spectral Density (Pxy) 
    # This step eliminates uncorrelated background noise from the transfer function
    _, Pxy = csd(mic_ext, mic_int, fs, nperseg=nperseg_calc, noverlap=overlap_calc)
    epsilon = 1e-12 # Small constant to prevent log(0) domain errors
    # Convert linear power to Decibels (dB)
    # Using 10*log10 because Welch outputs power (variance)
    Pxx_dB = 10 * np.log10(Pxx + epsilon)
    Pyy_dB = 10 * np.log10(Pyy + epsilon)
    # Optimal Transfer Function Estimator: H(f) = Pxy(f) / Pxx(f)
    H_f = Pxy / (Pxx + epsilon)
    # Convert complex Transfer Function magnitude to Decibels (dB)
    # Using 20*log10 because H(f) represents an amplitude ratio
    H_f_dB = 20 * np.log10(np.abs(H_f) + epsilon)

    # 4. DATA VISUALIZATION
    print("[INFO] Generating engineering plots...")
    # Boolean mask to limit X-axis to the medical frequency range of interest
    valid_idx = f <= MAX_FREQ_HZ
    # Global Matplotlib settings for professional, academic aesthetics
    plt.rcParams.update({'font.size': 12, 'axes.titlesize': 14, 'axes.labelsize': 12})

    # PLOT 1: RELATIVE ACOUSTIC TRANSFER FUNCTION (ISOLATION)
    plt.figure(figsize=(12, 5))
    plt.plot(f[valid_idx], H_f_dB[valid_idx], color='#800080', linewidth=2)
    # Emphasize the filtered region visually (Stopband)
    plt.axvspan(0, BPF_LOWCUT_HZ, color='gray', alpha=0.3, label='Stopband (Ignored)')
    plt.title('Plot 2: Relative Acoustic Transfer Function (Clip Isolation)- External  Microphone')
    plt.xlabel('Frequency (Hz)')
    plt.ylabel('Magnitude Response (dB)')
    plt.grid(True, which="both", linestyle='--', alpha=0.7)
    plt.legend()
    plt.tight_layout()
    plt.show(block=False) # Non-blocking so Plot 2 can open simultaneously

    # PLOT 2: ABSOLUTE POWER SPECTRAL DENSITY
    plt.figure(figsize=(12, 5))
    plt.plot(f[valid_idx], Pxx_dB[valid_idx], color='blue', alpha=0.7, label='External Mic (Room + Speaker)')
    plt.plot(f[valid_idx], Pyy_dB[valid_idx], color='red', alpha=0.7, label='Internal Mic (Inside Clip)')
    # Emphasize the filtered region visually (Stopband)
    plt.axvspan(0, BPF_LOWCUT_HZ, color='gray', alpha=0.3)
    plt.title('Plot 1: Absolute Power Spectral Density (Post-BPF) - External  Microphone')
    plt.xlabel('Frequency (Hz)')
    plt.ylabel('Power (dB/Hz)')
    plt.legend(loc='upper right')
    plt.grid(True, which="both", linestyle='--', alpha=0.7)
    plt.tight_layout()
    # Display both plots to the screen and halt execution until user closes them
    plt.show()

# MAIN EXECUTION
if __name__ == "__main__":
    analyze_acoustic_transfer_function(WAV_FILE)