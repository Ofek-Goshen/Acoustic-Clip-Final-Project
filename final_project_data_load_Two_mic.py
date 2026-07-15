import socket
import sys
import wave
import time

# Global Constants and Network and Audio Settings
TCP_IP = "0.0.0.0"          # Listen to all available network interfaces 
TCP_PORT = 4444             # Ourport number for TCP connection
CHUNK = 4096                # Size of each pcket of data in bytes (512 samples*4 bytes per sample*2 mic's per sample)        
SAMPLE_RES= 4               # RESOLOUTION=Size of each sound sample is 4 bytes - 32 bits 
CHANNELS = 2                #Number of audio chanels (Stero)
RATE = 44100                #Sampleing rate in Hz

def run_tcp_audio_server():
    #Cearte a TCP/IP socket object
    #AF_INET refers to the IPv4 address family. SOCK_STREAM define it as a TCP connection
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    #Change the new socket to allow immediate reuse of the port after the script is close
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
    #Bind the socket we created to the IP and Port we are using
        server_socket.bind((TCP_IP, TCP_PORT))
        print(f"Waiting for ESP32 connection on port {TCP_PORT}...")
    #If the Binding fails
    except Exception as e: 
        print(f"Error binding to port {TCP_PORT}: {e}")
        return
    
    #Start listening for incoming connections - 1= max queue size for waiting devices
    server_socket.listen(1)

    #Infanite loop - listen all the time when one clients end's it wait to the next
    while True:
        try:
            #Blocking and freaze the program until we have a conection
            client_socket, client_address = server_socket.accept() #The function that wait til connction astablished and returns the client socket and adrees
            print(f"Connection established with: {client_address}")

            #Create record file
            timestamp = time.strftime("%Y%m%d-%H%M%S")  # Save the computer's timestapm as a string
            filename = f"recording_{timestamp}.wav"     # Create a uniqe file name using the timestamp
            print(f"Recording to file: {filename} ... (Press Ctrl+C to stop)")
            wf = wave.open(filename, 'wb')              # Open's a new wav file named filename in 'wb" (Write Binary) mode
            wf.setnchannels(CHANNELS)                   #Set the number of audio chanels  (Mono)
            wf.setsampwidth(SAMPLE_RES)                 #Set the resoloution of each sample - Width in the memory (num of bytes)
            wf.setframerate(RATE)                       #Set the sampling rate of the record for correct playback
            
            # Read raw data from the established connection
            while True:
                # recv() is a blocking call that waits until CHUNK size (=2048 bytes) is received and save it to data var
                data = client_socket.recv(CHUNK)

                if not data: #If data is emepty string (0 bytes long) it means the TCP connection was closed
                    print("Client disconnected.")
                    break
            
                # Write the obtained data to the WAV file
                wf.writeframes(data)
        # Catch manual interruption by the user (Ctrl+C in the terminal)
        except KeyboardInterrupt:
            print("\nStopping by user...") # Break out of the main loop to shut down the server
            break
        
        # Catch any other unexpected errors during the connection or recording    
        except Exception as e:
            print(f"Error: {e}")

        # The 'finally' block executes NO MATTER WHAT (success, user stop, or crash)
        finally:
            # --- Graceful Cleanup for the current session ---
            if 'wf' in locals(): # Check if the 'wf' variable exists in the local memory before trying to close it
                wf.close()                  # CRITICAL: Finalizes the WAV header and saves the file properly
            if 'client_socket' in locals(): # Check if the client connection exists before closing it
                client_socket.close()       # Hang up the "private line" to the ESP32
            #Now we can countinue to the next ettrition and wait for a new connection

    server_socket.close()
    print("Server closed.")

# --- Execution Check ---
#Check if this code is being run directly -> his name is main or imported and than it's not
if __name__ == "__main__":
    run_tcp_audio_server() # Start the TCP server and listen to the ESP32