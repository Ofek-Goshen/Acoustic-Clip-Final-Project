# Acoustic Clip Project: Real-Time Breathing Sound Extraction
**An Active Noise Cancellation (ANC) system for high-noise medical environments.**

Final project by **Ofir Windreich** and **Ofek Goshen**, supervised by **Arkady Rapulovitch**.

## Project Overview
This project presents the development of a hardware and software system designed to extract breathing sounds from medical acoustic tubes (e.g., ventilation pipes) in extremely noisy environments. The system utilizes dual-microphone inputs (Primary and Reference) and a real-time Adaptive NLMS (Normalized Least Mean Squares) algorithm.

## Repository Structure
- **Docs/**: Full project book and final presentation (PDF).
- **Scripts/**: Python source code for the DSP server and MCU (ESP32) communication code.
- **Recordings/**: Sample WAV files used for testing and validation.

## Technical Architecture
### 1. Data Acquisition (Hardware)
- **MCU**: ESP32 sampling dual-channel microphones at 32-bit resolution.
- **Communication**: Data transmission via TCP Sockets in 4096-byte blocks to prevent buffer overruns.
- **Safety**: Battery-powered for medical-grade galvanic isolation.

### 2. Signal Processing (DSP)
- **Preprocessing**: Removal of hardware-induced DC bias and Band-Pass Filtering (BPF) to isolate respiratory frequencies.
- **ANC Algorithm**: Dual-channel NLMS filter with a dynamic Step-Size mechanism. 
- **Convergence Strategy**: High step-size for rapid convergence during the first second, switching to a stable, low step-size for smooth signal tracking.
- **Data Integrity**: Implemented `try-finally` architecture to ensure WAV header finalization and file integrity during unexpected disconnections.

## Key Results
The system demonstrates robust performance in real-time scenarios, successfully isolating the target internal signal while significantly attenuating external noise energy across time, frequency, and time-frequency (Spectrogram) domains.

