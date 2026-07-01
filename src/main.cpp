#include <Arduino.h>
#include <WiFi.h>
#include <Preferences.h>

#define TCP_PORT 54321
#define LED_PIN LED_BUILTIN

Preferences prefs;
WiFiServer server(TCP_PORT);
WiFiClient tcp_client;

enum Mode { MODE_SERIAL, MODE_KBD_BOOT, MODE_MOUSE_BOOT, MODE_KBD, MODE_MOUSE, MODE_TOUCH, MODE_GAMEPAD };
const char* mode_names[] = { "SERIAL", "KBD_BOOT", "MOUSE_BOOT", "KBD", "MOUSE", "TOUCH", "GAMEPAD" };
Mode current_mode = MODE_SERIAL;

enum State { ST_INIT, ST_SCAN, ST_CONFIG, ST_CONNECT, ST_ONLINE };
State state = ST_INIT;

String ssid = "", password = "";
String serial_buf = "";
unsigned long last_led_toggle = 0;
unsigned long led_interval = 1000;

bool has_client = false;
unsigned long last_tcp_activity = 0;

void load_creds() {
  prefs.begin("wifi", true);
  ssid = prefs.getString("ssid", "");
  password = prefs.getString("pass", "");
  prefs.end();
}

void save_creds(String s, String p) {
  prefs.begin("wifi", false);
  prefs.putString("ssid", s);
  prefs.putString("pass", p);
  prefs.end();
}

void save_mode(Mode m) {
  prefs.begin("settings", false);
  prefs.putInt("mode", (int)m);
  prefs.end();
}

Mode load_mode() {
  prefs.begin("settings", true);
  int m = prefs.getInt("mode", (int)MODE_SERIAL);
  prefs.end();
  return (Mode)constrain(m, 0, MODE_GAMEPAD);
}

void scan_networks() {
  Serial.println("\n--- ESCANEANDO REDES ---");
  int n = WiFi.scanNetworks();
  if (n == 0) {
    Serial.println("Ninguna red encontrada");
  } else {
    for (int i = 0; i < n; i++) {
      Serial.printf("%d: %s (%ddBm) %s\n", i + 1,
        WiFi.SSID(i).c_str(), WiFi.RSSI(i),
        WiFi.encryptionType(i) == WIFI_AUTH_OPEN ? "abierta" : "protegida");
    }
  }
  Serial.println("------------------------");
}

void set_mode(Mode m) {
  current_mode = m;
  save_mode(m);
  Serial.printf("MODO: %s\n", mode_names[m]);
  switch (m) {
    case MODE_SERIAL:     led_interval = 1000; break;
    case MODE_KBD_BOOT:
    case MODE_MOUSE_BOOT: led_interval = 200;  break;
    case MODE_KBD:
    case MODE_MOUSE:
    case MODE_TOUCH:
    case MODE_GAMEPAD:    led_interval = 300;  break;
  }
  Serial.printf("BIOS compatible: %s\n",
    (m == MODE_KBD_BOOT || m == MODE_MOUSE_BOOT) ? "SI" : "NO");
  Serial.printf("Android compatible: SI\n");
}

void execute_command(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  if (cmd.startsWith("MODE=")) {
    String m = cmd.substring(5);
    if (m == "SERIAL")     set_mode(MODE_SERIAL);
    else if (m == "KBD_BOOT")   set_mode(MODE_KBD_BOOT);
    else if (m == "MOUSE_BOOT") set_mode(MODE_MOUSE_BOOT);
    else if (m == "KBD")        set_mode(MODE_KBD);
    else if (m == "MOUSE")      set_mode(MODE_MOUSE);
    else if (m == "TOUCH")      set_mode(MODE_TOUCH);
    else if (m == "GAMEPAD")    set_mode(MODE_GAMEPAD);
    else Serial.printf("ERROR: modo desconocido: %s\n", m.c_str());
    return;
  }

  if (cmd == "STATUS") {
    Serial.println("--- STATUS ---");
    Serial.printf("Modo: %s\n", mode_names[current_mode]);
    Serial.printf("SSID: %s\n", ssid.c_str());
    Serial.printf("IP: %s\n", WiFi.localIP().toString().c_str());
    Serial.printf("Clientes TCP: %d\n", has_client ? 1 : 0);
    Serial.printf("BIOS compatible: %s\n",
      (current_mode == MODE_KBD_BOOT || current_mode == MODE_MOUSE_BOOT) ? "SI" : "NO");
    Serial.printf("Android: SI\n");
    Serial.printf("HID activo: %s\n", current_mode == MODE_SERIAL ? "NO" : "SI (simulado)");
    Serial.println("---------------");
    return;
  }

  if (cmd.startsWith("TYPE ")) {
    String text = cmd.substring(5);
    Serial.printf("[TECLADO] Escribir: \"%s\"\n", text.c_str());
    return;
  }

  if (cmd.startsWith("KBD ")) {
    String rest = cmd.substring(4);
    Serial.printf("[TECLADO] Tecla: %s\n", rest.c_str());
    return;
  }

  if (cmd.startsWith("MOUSE ")) {
    String rest = cmd.substring(6);
    Serial.printf("[MOUSE] %s\n", rest.c_str());
    return;
  }

  if (cmd.startsWith("TOUCH ")) {
    String rest = cmd.substring(6);
    Serial.printf("[TOUCH] %s\n", rest.c_str());
    return;
  }

  if (cmd.startsWith("GAMEPAD ")) {
    String rest = cmd.substring(8);
    Serial.printf("[GAMEPAD] %s\n", rest.c_str());
    return;
  }

  Serial.printf("COMANDO: %s\n", cmd.c_str());
}

void handle_serial_config() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      String line = serial_buf;
      serial_buf = "";
      line.trim();
      if (line.length() == 0) continue;

      if (state == ST_CONFIG) {
        if (line == "ESCANEAR") { scan_networks(); Serial.println("\nSSID:"); return; }
        if (ssid.length() == 0) {
          ssid = line;
          Serial.printf("SSID: %s\nPassword:\n", ssid.c_str());
        } else {
          password = line;
          Serial.println("Conectando...");
          save_creds(ssid, password);
          state = ST_CONNECT;
        }
        return;
      }
    }
    serial_buf += c;
  }
}

bool connect_wifi() {
  WiFi.begin(ssid.c_str(), password.c_str());
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 50) {
    delay(200);
    digitalWrite(LED_PIN, !digitalRead(LED_PIN));
    attempts++;
  }
  digitalWrite(LED_PIN, LOW);
  return WiFi.status() == WL_CONNECTED;
}

void handle_tcp_client() {
  if (!tcp_client || !tcp_client.connected()) {
    tcp_client = server.available();
    has_client = tcp_client.connected();
    if (has_client) {
      Serial.printf("Cliente TCP conectado: %s\n", tcp_client.remoteIP().toString().c_str());
    }
    return;
  }

  if (tcp_client.available()) {
    String cmd = tcp_client.readStringUntil('\n');
    cmd.trim();
    if (cmd.length() > 0) {
      last_tcp_activity = millis();
      execute_command(cmd);
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, LOW);
  delay(500);

  Serial.println("\n=================================");
  Serial.println("   HID Controller v1.0");
  Serial.println("   Modo: SIMULADOR SERIAL (C3)");
  Serial.println("=================================");

  current_mode = load_mode();
  Serial.printf("Modo guardado: %s\n", mode_names[current_mode]);
  set_mode(current_mode);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  delay(100);

  load_creds();
  if (ssid.length() > 0) {
    Serial.printf("Red: %s\nConectando...\n", ssid.c_str());
    state = ST_CONNECT;
  } else {
    state = ST_SCAN;
  }
}

void loop() {
  switch (state) {
    case ST_SCAN:
      scan_networks();
      Serial.println("\nSSID:");
      state = ST_CONFIG;
      serial_buf = "";
      break;

    case ST_CONFIG:
      handle_serial_config();
      break;

    case ST_CONNECT:
      if (connect_wifi()) {
        Serial.printf("\nConectado! IP: %s\n", WiFi.localIP().toString().c_str());
        Serial.printf("Puerto TCP: %d\n", TCP_PORT);
        Serial.println("Comandos disponibles:");
        Serial.println("  MODE=SERIAL|KBD_BOOT|MOUSE_BOOT|KBD|MOUSE|TOUCH|GAMEPAD");
        Serial.println("  TYPE <texto>");
        Serial.println("  KBD <tecla>  MOUSE <x y boton>  TOUCH <x y>  GAMEPAD <btn>");
        Serial.println("  STATUS");
        Serial.println("=================================\n");
        server.begin();
        state = ST_ONLINE;
        led_interval = 1000 + (int)current_mode * 200;
        set_mode(current_mode);
      } else {
        Serial.println("\nFallo de conexion. BORRAR credenciales? (S/N)");
        serial_buf = "";
        while (true) {
          if (Serial.available()) {
            char c = Serial.read();
            if (c == 'S' || c == 's') {
              prefs.begin("wifi", false);
              prefs.clear();
              prefs.end();
              ssid = ""; password = "";
              WiFi.disconnect(true);
              state = ST_SCAN;
              break;
            }
            if (c == 'N' || c == 'n') {
              state = ST_CONNECT;
              break;
            }
          }
          delay(50);
        }
      }
      break;

    case ST_ONLINE:
      handle_tcp_client();
      handle_serial_config();

      if (has_client && !tcp_client.connected()) {
        has_client = false;
        Serial.println("Cliente TCP desconectado");
      }

      if (millis() - last_led_toggle >= led_interval) {
        digitalWrite(LED_PIN, !digitalRead(LED_PIN));
        last_led_toggle = millis();
      }
      break;
  }
}
