# ESP-CAM Setup for Ophanim 📷

**Purpose:** Configure ESP-CAM modules to send motion alerts to NetPet

---

## Hardware Required

- ESP32-CAM module (AI-Thinker or similar)
- USB-to-Serial adapter (FTDI or CH340)
- Jumper wires
- Micro USB cable
- 5V power supply (for deployment)

---

## Step 1: Arduino IDE Setup

### Install ESP32 Board Support

1. Open Arduino IDE → Preferences
2. Add to "Additional Board Manager URLs":
   ```
   https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json
   ```
3. Tools → Board → Board Manager → Search "esp32" → Install

### Select Board

- Board: "AI Thinker ESP32-CAM"
- Partition Scheme: "Huge APP (3MB No OTA)"
- Upload Speed: 115200

---

## Step 2: Programming Mode (Button Method)

If your ESP32-CAM has **IO** and **RST** buttons (no jumper needed):

### To Enter Programming Mode:
1. Hold down **IO** button (GPIO0)
2. While holding IO, press and release **RST** button
3. Release **IO** button
4. Board is now in flash mode - upload your sketch

### After Upload:
- Press **RST** button once to reboot into normal mode

### Alternative: Jumper Wiring

| ESP32-CAM | USB-Serial |
|-----------|------------|
| 5V        | 5V         |
| GND       | GND        |
| U0R       | TX         |
| U0T       | RX         |
| IO0       | GND (only during upload) |

---

## Step 3: Flash Ophanim Firmware

Create new sketch with this code:

```cpp
#include "esp_camera.h"
#include <WiFi.h>
#include <HTTPClient.h>
#include <base64.h>

// ========== CONFIGURATION ==========
const char* WIFI_SSID = "skynet";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";

// NetPet webhook (replace with your Commander IP)
const char* WEBHOOK_URL = "http://100.72.32.3:5678/webhook/ophanim_motion";
const char* CAMERA_ID = "CAM1";  // Unique per camera
const char* AUTH_TOKEN = "YOUR_AUTH_TOKEN";  // From /camera register

// Motion detection
const int MOTION_PIN = 13;  // PIR sensor (optional)
const int LED_PIN = 4;      // Flash LED
// ===================================

// AI-Thinker ESP32-CAM pin configuration
#define PWDN_GPIO_NUM     32
#define RESET_GPIO_NUM    -1
#define XCLK_GPIO_NUM      0
#define SIOD_GPIO_NUM     26
#define SIOC_GPIO_NUM     27
#define Y9_GPIO_NUM       35
#define Y8_GPIO_NUM       34
#define Y7_GPIO_NUM       39
#define Y6_GPIO_NUM       36
#define Y5_GPIO_NUM       21
#define Y4_GPIO_NUM       19
#define Y3_GPIO_NUM       18
#define Y2_GPIO_NUM        5
#define VSYNC_GPIO_NUM    25
#define HREF_GPIO_NUM     23
#define PCLK_GPIO_NUM     22

void setup() {
  Serial.begin(115200);
  
  // Initialize camera
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sscb_sda = SIOD_GPIO_NUM;
  config.pin_sscb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_VGA;  // 640x480
  config.jpeg_quality = 12;
  config.fb_count = 1;
  
  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("Camera init failed: 0x%x", err);
    return;
  }
  
  // Connect WiFi
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected: " + WiFi.localIP().toString());
  
  // PIR motion sensor (optional)
  pinMode(MOTION_PIN, INPUT);
  pinMode(LED_PIN, OUTPUT);
}

void loop() {
  // Check for motion (PIR) or use software motion detection
  if (digitalRead(MOTION_PIN) == HIGH) {
    Serial.println("Motion detected!");
    captureAndSend();
    delay(5000);  // Cooldown
  }
  delay(100);
}

void captureAndSend() {
  digitalWrite(LED_PIN, HIGH);  // Flash on
  
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    Serial.println("Camera capture failed");
    return;
  }
  
  // Encode to base64
  String imageBase64 = base64::encode(fb->buf, fb->len);
  
  // Send to NetPet
  HTTPClient http;
  http.begin(WEBHOOK_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Auth-Token", AUTH_TOKEN);
  
  String payload = "{\"camera_id\":\"" + String(CAMERA_ID) + 
                   "\",\"image\":\"" + imageBase64 + 
                   "\",\"timestamp\":\"" + String(millis()) + "\"}";
  
  int code = http.POST(payload);
  Serial.printf("Webhook response: %d\n", code);
  
  http.end();
  esp_camera_fb_return(fb);
  digitalWrite(LED_PIN, LOW);
}
```

---

## Step 4: Register Camera with NetPet

```bash
# On Commander, via Telegram or SSH:
/camera register "Front Door" "entrance"
# Returns: camera_id and auth_token
# Update AUTH_TOKEN in firmware and re-flash
```

---

## Step 5: Deploy

1. Remove IO0-GND jumper
2. Connect 5V power supply
3. Camera will auto-connect to WiFi and start sending motion alerts

---

## Testing

```bash
# Test webhook manually:
curl -X POST http://100.72.32.3:5678/webhook/ophanim_motion \
  -H "Content-Type: application/json" \
  -H "X-Auth-Token: YOUR_TOKEN" \
  -d '{"camera_id":"CAM1","image":"BASE64_IMAGE_DATA"}'
```

---

## Camera Positions (Your 5 Cameras)

| Camera | Location | Coverage |
|--------|----------|----------|
| CAM1   | Front Door | Entrance |
| CAM2   | Back Door | Rear entry |
| CAM3   | Living Room | Main area |
| CAM4   | Garage | Vehicles |
| CAM5   | Hallway | Interior |

