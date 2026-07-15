/*
  AQUSTIC CLIP -STEREO VERSION
  Ofir & Ofeck Electrical Engeniring project 2025-2026
  Supervisor: Arkadi Reflovich
  */


//Importing libraries
#include <WiFi.h>
#include <WiFiUdp.h>
#include <driver/i2s.h>
//WiFi settings defnition
const char* ssid = "Galaxy A5121DC";// Name of the  wifi network that we want to connet to with ESP32                              --CHANGE THE YOUR  WIFI NAME HERE--
const char* password = "kkqb1618";// Password of the wifi network we are asking to connect                               --CHANGE THE WIFI PASSWORD   HERE--
const char* pcIp = "10.142.175.178";// IP of the computer we are conecting to                                                                              ---CHANGE   THE   YOUR IP   HERE---
const int tcpPort = 4444; // Data tranfer port 
WiFiClient client; // Data transfar protocol defention TCP - the client dectaites the comuniction

//I/O Wires defenitions
#define I2S_SCK 5 // BCLK of the micc- Clock input of the miccrophone synchronize the data transfer
#define I2S_WS  4 // LRC of the micc - word selcet that indicate left/right microphone 
#define I2S_SD  21 // DOUT the micc - the  data output srim of the mic
// Parameter defenition
#define I2S_PORT I2S_NUM_0 // Selects hardware I2S Controller 0 to handle audio data (out of 2 posible Controllers in the ESP32)
#define SAMPLE_RATE 44100 // Clock ferq: Determan the sample rate = 2*Maxhuman_Hearing - by nyquist law.                          --CHANGE THE SAMPLE RATE HERE--
#define SAMPLES_PER_PACKET 512 //Packet size                                                                                      --CHANGE THE PACKET SIZE HERE--

//WiFiUDP udp; //Creates UDP object for data transmission
int32_t i2sBuffer[SAMPLES_PER_PACKET*2];//defineing a buffer to store an array of samples in length of Packet size to store the data * 2 because we have two micc's data 

//Initailzion function:
void setup() {
  Serial.begin(115200);// Set the UART (ESP32 communication protocol with the pc) speed [bits per second]
  WiFi.begin(ssid, password); //Start the wifi connection to the rutter by the password and ssid given above
  while (WiFi.status() != WL_CONNECTED) { //Loop that prints "." entil we are connected to the rutter
    delay(100); //The board waits 100 clock cycles
    Serial.print("."); //prints "."
  }
  Serial.println("\nWiFi Connected!");// prints when we are connected to the WiFi
  WiFi.setSleep(false); // Turns off the power saving mode in the RF antena
// THE I2S DRIVER CONFIGRATION
  i2s_config_t i2s_config = { //Defing the i2s in a given clas i2s_config_t
    .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX), //define the ESP32 borad as the Master of the microphones (Rx=Adiuo)
    .sample_rate = SAMPLE_RATE, //Setting the microphone sample rate to the parameter in the code
    .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT, //setting the sample size to 32 bits (24 MSb are data 8 LSB are "0")
    .channel_format = I2S_CHANNEL_FMT_RIGHT_LEFT, //Recording two  -2- miccrophones right and left                                 ----- CHANGE when we add another micc------
    .communication_format = I2S_COMM_FORMAT_I2S, //Setting the communication to Standard Philips Format
    .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,//defining prioorty of the interupts to LOW (level 1) preventing audio from blocking critical OS function
    .dma_buf_count = 40, //Defing the buffer number to be 40                                                                      ------CHANGE HERE THE BUFFER SIZE----
    .dma_buf_len = SAMPLES_PER_PACKET,//Defing each buffesr size to be the parameter in the code
    .use_apll = false, //Set the i2s to use the standard clock not PLL (PLL takes more power)
    .tx_desc_auto_clear = false,//default parmeter of Auto-clearing TX buffer underflow (relevant only for outputs)
    .fixed_mclk = 0 //Let the driver calculate MasterClock automatically if needed (our microphone doesnt need it so =0)
  };
// THE WIRES CONFIGRATION
  i2s_pin_config_t pin_config = {
    .bck_io_num = I2S_SCK, // Set the pin 5 i/o=I2S_SCK to be the bit clock
    .ws_io_num = I2S_WS,  // Set the pin 4 i/o=I2S_ws i/o  to be the LRC
    .data_out_num = I2S_PIN_NO_CHANGE, // data out num not in use
    .data_in_num = I2S_SD // Set the pin 21 i/o=I2S_SD to be the output data of the micc
  };

  i2s_driver_install(I2S_PORT, &i2s_config, 0, NULL); // A function that alocate memory and start the inner clocks of the cpu by the defnition above --THIS FUNCTION CREAT THE DMA ACCSES OF THE MIC TO THE BUFFER---
  i2s_set_pin(I2S_PORT, &pin_config); //// A function that connects the wires by the defnitions above
  delay(100); // Setup time for the micc config to get stable
}

// THE INFNITE LOOP READ AND SEND -UDPs
/*void loop() {
  size_t bytesRead = 0; // Vrible that counts the input bits we got
  //Functionn that read the data from the micc
  esp_err_t result = i2s_read(I2S_PORT, // from wich hardwrae to take the data set to "0"
                              &i2sBuffer, // the pointer to the BUFFER ARRAY - where to save the data
                              sizeof(i2sBuffer), // the size of each buffer so we wont overrite data in the process
                              &bytesRead, // the pointer to byte counter so the function will save who many bites we counted
                              portMAX_DELAY); // synchrinze the loop speed to the microphone

  if (result == ESP_OK && bytesRead > 0) { //cheks that the data is ready to be sent - we red more than 0 bits and the result of the function is ok
    udp.beginPacket(pcIp, udpPort); // Set the IP and the port of the computer we want to sent to
    udp.write((const uint8_t*)i2sBuffer, bytesRead); // take the data we got and enters it to the pucket
    udp.endPacket(); // send the pucket
  }
}*/

// THE INFNITE LOOP READ AND SEND-TCP
void loop() {
  
  if (!client.connected()) {              // Cheks that we are not connected to a receving computer - by the tcp protocol
    Serial.println("Trying to connect..."); //Printing to the about the status
    if (client.connect(pcIp, tcpPort)) {  //Commend to the ESP32 to try astablish a connection via WIFI to the computer
      Serial.println("Connected!"); //Printing to the  about the status
      client.setNoDelay(true);
    } 
    else { // we still didnt mange to connect
      delay(50); // wait a bit and try again in the next iteration 50 cycle dely
      return;     
    }
  }
  //The computer and ESP32 are connected
  size_t bytesRead = 0;
  esp_err_t result = i2s_read(I2S_PORT, 
                              (void*)i2sBuffer, 
                              sizeof(i2sBuffer), 
                              &bytesRead, 
                              portMAX_DELAY);

  if (result == ESP_OK && bytesRead > 0) { //Cheks that we red the data and bytesRead!=None
    client.write((const uint8_t*)i2sBuffer, bytesRead); // Send the data to the computer
  }
}
