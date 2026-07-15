import numpy as np
import pyqtgraph as pg
from PyQt5.QtCore import QTimer
import threading
import queue
from scipy.signal import firwin, lfilter, lfilter_zi, spectrogram
import sys
import time

# GLOBAL CONFIGURATIONS & NETWORK SETTINGS
TCP_IP = "0.0.0.0"   # Listens on all available network interfaces (Wi-Fi, Ethernet, Localhost)
TCP_PORT = 4444      # The specific port number designated for our TCP socket communication
CHUNK_BYTES = 4096
BYTES_PER_SAMPLE = 4
CHANNELS = 2
SAMPLES_PER_CHUNK = int(CHUNK_BYTES / (BYTES_PER_SAMPLE * CHANNELS))

FS = 44100                       # Sampling Rate (Hz) lowering it will anebale lowering BPF_NUMTAPS and than reduce pcu effort 
LOWCUT = 80.0                    # BPF lower cutoff (Hz)
HIGHCUT = 2000.0                 # BPF upper cutoff (Hz)
BPF_NUMTAPS = 2205                   # FIR filter length

# ARCHITECTURE TIMING & BUFFER SIZES
BUFFER_HISTORY_SEC = 10.0        # Total rolling memory in RAM
CALIBRATION_SEC = 3.0            # Wait time for NLMS convergence before display
DISPLAY_WINDOW_SEC = 2.0         # Data shown on screen simultaneously
GUI_REFRESH_RATE_MS = 50         # 20 FPS GUI refresh
NLMS_TAPS = 512
MAX_QUEUE = 100                  # Protection against memory overflow

class ContinuousDSPLogic:
    """
    Handles sequential mathematical DSP operations using a STATIC buffer
    to ensure zero dynamic memory allocation during real-time streaming.
    """
    def __init__(self, fs, lowcut, highcut, numtaps, nlms_taps, chunk_size):
        self.fs = fs
        self.nlms_taps = nlms_taps
        self.chunk_size = chunk_size
        self.eps = 1e-8
        # 1. Pre-allocate Adaptive Weights
        self.nlms_w = np.zeros(self.nlms_taps)
        # 2. Design Linear-Phase Causal FIR Filter (Runs strictly ONCE)
        nyquist = 0.5 * fs
        self.fir_coeff = firwin(numtaps, [lowcut/nyquist, highcut/nyquist], pass_zero=False, window='hamming')
        # 3. Initialize causal filter states for seamless boundaries
        self.zi_mic1 = lfilter_zi(self.fir_coeff, [1.0]) * 0.0
        self.zi_mic2 = lfilter_zi(self.fir_coeff, [1.0]) * 0.0
        # 4. FIXED-SIZE STATIC BUFFER (Zero dynamic memory allocation during runtime)
        # Size = (Past memory needed for NLMS) + (Current incoming chunk size)
        self.history_len = self.nlms_taps - 1
        total_buffer_size = self.history_len + self.chunk_size
        self.static_ref_buffer = np.zeros(total_buffer_size)

    def process_chunk(self, mic1_raw, mic2_raw):
        # 1. DC Removal
        mic1_raw = mic1_raw - np.mean(mic1_raw)
        mic2_raw = mic2_raw - np.mean(mic2_raw)
        # 2. Causal Bandpass Filtering
        mic1_bpf, self.zi_mic1 = lfilter(self.fir_coeff, [1.0], mic1_raw, zi=self.zi_mic1)
        mic2_bpf, self.zi_mic2 = lfilter(self.fir_coeff, [1.0], mic2_raw, zi=self.zi_mic2)
        n_samples = len(mic1_bpf)
        clean_out = np.zeros(n_samples) # Pre-allocated output array
        # 3. Update Static Buffer (Shift left, insert new chunk at the end)
        # This replaces the slow np.concatenate. 
        self.static_ref_buffer[:self.history_len] = self.static_ref_buffer[-self.history_len:]
        self.static_ref_buffer[self.history_len:] = mic2_bpf
        # 4. Real-Time NLMS Execution
        for i in range(n_samples):
            # Extract sliding window without dynamic allocation
            x_window = self.static_ref_buffer[i : i + self.nlms_taps][::-1]
            # Convolution and error estimation
            y = np.dot(self.nlms_w, x_window)
            e = mic1_bpf[i] - y
            clean_out[i] = e
            # Normalized weight update
            norm_factor = np.dot(x_window, x_window) + self.eps
            self.nlms_w = self.nlms_w + (0.005 / norm_factor) * e * x_window
            
        return clean_out

class LiveStethoscopeApp:
    """
    Manages multi-threading and asynchronous PyQtGraph rendering.
    """
    def __init__(self):
        print("[INFO] Initializing Real-Time Architectures...")
        self.data_queue = queue.Queue(maxsize=MAX_QUEUE)
        self.dsp = ContinuousDSPLogic(FS, LOWCUT, HIGHCUT, BPF_NUMTAPS, NLMS_TAPS,SAMPLES_PER_CHUNK)
        # Master Rolling Buffer
        self.total_buffer_samples = int(BUFFER_HISTORY_SEC * FS)
        self.clean_history_buffer = np.zeros(self.total_buffer_samples)
        self.samples_processed_total = 0
        self.calibration_samples = int(CALIBRATION_SEC * FS)
        self.display_window_samples = int(DISPLAY_WINDOW_SEC * FS)
        self.buffer_lock = threading.Lock()                           # Mutex lock to prevent Race Conditions. Blocks the GUI thread from slicing the buffer while the DSP thread is shifting it.
        self.setup_gui()
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_gui_sliding_window)

    def setup_gui(self):
        print("[INFO] Building Engineering Dashboard...")
        self.app = pg.mkQApp("Live Digital Stethoscope")                                                #Opens gui window and infinte loop
        self.win = pg.GraphicsLayoutWidget(show=True, title="Continuous Acoustic Monitoring")           #Creat the graphic gread
        self.win.resize(1200, 800)
        pg.setConfigOptions(antialias=True)                                                             #Smouths the graphs
        # Plot 1: Time Domain
        self.p1 = self.win.addPlot(title="Time Domain", row=0, col=0)                                   #First row on the grid
        self.time_axis = np.linspace(-DISPLAY_WINDOW_SEC, 0, self.display_window_samples)           
        self.curve_time = self.p1.plot(self.time_axis, np.zeros(self.display_window_samples), pen='c')  #Creat a carve on the graph intialze it with 0's in cyan 
        self.p1.setLabel('left', "Amplitude")
        self.p1.setLabel('bottom', "Time", units='s')
        self.p1.showGrid(x=True, y=True)
        # Plot 2: Frequency Domain (FFT)
        self.p2 = self.win.addPlot(title="Frequency Spectrum (FFT)", row=1, col=0)                      #Second row on the grid
        self.curve_fft = self.p2.plot(pen='r')                                                          #Creat a carve on the graph intialze it with 0's in red
        self.p2.setLabel('left', "Magnitude")       
        self.p2.setLabel('bottom', "Frequency", units='Hz')
        self.p2.setXRange(0, HIGHCUT * 1.5)
        self.p2.showGrid(x=True, y=True)
        # Plot 3: Spectrogram
        self.p3 = self.win.addPlot(title="Spectrogram", row=2, col=0)                                   #Third row on the grid     
        self.img_spectrogram = pg.ImageItem()                                                           #Creat a 2d matrix image for the spectogram
        self.p3.addItem(self.img_spectrogram)
        self.img_spectrogram.setColorMap(pg.colormap.get('viridis'))                                    #Virdis is the coulr spectrom (from num to coulrs function)
        self.p3.setLabel('left', "Frequency", units='Hz')
        self.p3.setLabel('bottom', "Time", units='s')
        self.p3.setYRange(0, HIGHCUT * 1.5)

   #def network_receiver_thread2(self):
   #     """
   #     Simulates TCP socket behavior.
   #     TODO: Insert run_tcp_audio_server logic here.
   #     """
   #     print("[INFO] Network Listener Activated.")
   #     while True:
   #         # Simulated incoming data (replace with actual TCP socket read)
   #         time.sleep(SAMPLES_PER_CHUNK / FS) 
   #         dummy_mic1 = np.random.randn(SAMPLES_PER_CHUNK) 
   #         dummy_mic2 = np.random.randn(SAMPLES_PER_CHUNK)
   #         
   #         try:
   #             self.data_queue.put_nowait((dummy_mic1, dummy_mic2))
   #         except queue.Full:
   #             pass

    def network_receiver_thread(self):
        import socket
        print("[INFO] Starting TCP Server for Real-Time Audio...")
        
        # 1. Establish the TCP server
        server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        try:
            server_socket.bind((TCP_IP, TCP_PORT))
            server_socket.listen(1)
            print(f"[INFO] Waiting for ESP32 connection on port {TCP_PORT}...")
        except Exception as e:
            print(f"[ERROR] Failed to bind port: {e}")
            return

        # 2. Infinite listening loop for incoming client connections
        while True:
            try:
                client_socket, addr = server_socket.accept()
                print(f"[INFO] ESP32 Connected from {addr}")

                # 3. Continuous data reception loop from the connected ESP32
                while True:
                    data = client_socket.recv(CHUNK_BYTES)
                    
                    if not data:
                        print("[INFO] ESP32 Disconnected. Waiting for reconnect...")
                        break
                    
                    # Ensure a complete packet was received before processing
                    if len(data) == CHUNK_BYTES:
                        
                        # a. Convert raw network bytes to a 32-bit integer array
                        raw_samples = np.frombuffer(data, dtype=np.int32)
                        
                        # b. Reshape the array into 2 channels (Stereo: Mic 1 and Mic 2)
                        stereo_data = raw_samples.reshape(-1, CHANNELS)
                        
                        # c. Extract channels and cast to float64 for DSP pipeline compatibility
                        mic1_chunk = stereo_data[:, 0].astype(np.float64)
                        mic2_chunk = stereo_data[:, 1].astype(np.float64)

                        # d. Push the processed packet into the DSP data queue
                        try:
                            self.data_queue.put_nowait((mic1_chunk, mic2_chunk))
                        except queue.Full:
                            # Hardware protection: If the DSP thread lags, drop the packet to prevent buffer bloat
                            pass 

            except Exception as e:
                print(f"[ERROR] Connection lost or error: {e}")
            finally:
                # Graceful teardown of the specific client connection
                if 'client_socket' in locals():
                    client_socket.close()

    def dsp_processing_thread(self):
        """
        Consumes raw chunks, runs DSP continuously, and updates master buffer safely.
        """
        while True:
            try:
                mic1_chunk, mic2_chunk = self.data_queue.get()
                clean_chunk = self.dsp.process_chunk(mic1_chunk, mic2_chunk)
                
                chunk_len = len(clean_chunk)
                with self.buffer_lock:
                    # Roll left to drop oldest data, insert newest data at the end
                    self.clean_history_buffer = np.roll(self.clean_history_buffer, -chunk_len)
                    self.clean_history_buffer[-chunk_len:] = clean_chunk
                    self.samples_processed_total += chunk_len
            except Exception as e:
                print(f"[ERROR] DSP Thread Exception: {e}")

    def update_gui_sliding_window(self):
        """
        Triggered purely by QTimer. Slices the last N seconds of data for rendering.
        """
        with self.buffer_lock:
            if self.samples_processed_total < self.calibration_samples:
                progress = int((self.samples_processed_total / self.calibration_samples) * 100)
                self.p1.setTitle(f"CALIBRATING NLMS... PLEASE WAIT ({progress}%)")
                return
            else:
                self.p1.setTitle(f"Time Domain (Sliding {DISPLAY_WINDOW_SEC}s Window)")
            
            # Slice the exact 2-second window for the GUI
            window_data = self.clean_history_buffer[-self.display_window_samples:].copy()

        # Update Time
        self.curve_time.setData(self.time_axis, window_data)
        
        # Update FFT
        window_func = np.hanning(self.display_window_samples)
        Y_k = np.abs(np.fft.rfft(window_data * window_func))
        omega_k = np.fft.rfftfreq(self.display_window_samples, 1 / FS)
        self.curve_fft.setData(omega_k, Y_k)
        
        # Update Spectrogram (NPERSEG lowered slightly to ensure 50ms compute time)
        f, t, Sxx = spectrogram(window_data, FS, nperseg=512, noverlap=256)
        Sxx_db = 10 * np.log10(Sxx + 1e-10)
        self.img_spectrogram.setImage(Sxx_db.T, autoLevels=True)
        self.img_spectrogram.setRect(pg.QtCore.QRectF(-DISPLAY_WINDOW_SEC, 0, DISPLAY_WINDOW_SEC, f[-1]))

    def start(self):
        print("[INFO] Launching System Threads...")
        
        t1 = threading.Thread(target=self.network_receiver_thread, daemon=True)
        t1.start()
        
        t2 = threading.Thread(target=self.dsp_processing_thread, daemon=True)
        t2.start()
        
        self.timer.start(GUI_REFRESH_RATE_MS) 
        
        if (sys.flags.interactive != 1) or not hasattr(pg.QtCore, 'PYQT_VERSION'):
            pg.exec()

if __name__ == "__main__":
    app = LiveStethoscopeApp()
    app.start()