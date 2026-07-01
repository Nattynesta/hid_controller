import sys
import time
import serial
import serial.tools.list_ports
from pynput.keyboard import Key, Controller as KbdController
from pynput.mouse import Button, Controller as MouseController
import ctypes

# Win32 API for absolute mouse positioning (works with elevated windows)
user32 = ctypes.windll.user32

def mouse_move_abs(x, y):
    """Move mouse to absolute screen position"""
    user32.SetCursorPos(x, y)

def mouse_click_abs(x, y, button="left"):
    """Move to position and click"""
    user32.SetCursorPos(x, y)
    time.sleep(0.05)
    if button == "left":
        user32.mouse_event(0x0002 | 0x0004, 0, 0, 0, 0)  # LEFTDOWN + LEFTUP
    elif button == "right":
        user32.mouse_event(0x0008 | 0x0010, 0, 0, 0, 0)  # RIGHTDOWN + RIGHTUP
    elif button == "middle":
        user32.mouse_event(0x0020 | 0x0040, 0, 0, 0, 0)  # MIDDLEDOWN + MIDDLEUP
    time.sleep(0.1)

kbd = KbdController()
mouse = MouseController()

KEY_MAP = {
    "ENTER": Key.enter, "RETURN": Key.enter,
    "ESC": Key.esc, "ESCAPE": Key.esc,
    "TAB": Key.tab,
    "BACKSPACE": Key.backspace, "BS": Key.backspace,
    "SPACE": Key.space,
    "UP": Key.up, "DOWN": Key.down, "LEFT": Key.left, "RIGHT": Key.right,
    "CTRL": Key.ctrl, "CONTROL": Key.ctrl,
    "ALT": Key.alt,
    "SHIFT": Key.shift,
    "F1": Key.f1, "F2": Key.f2, "F3": Key.f3, "F4": Key.f4,
    "F5": Key.f5, "F6": Key.f6, "F7": Key.f7, "F8": Key.f8,
    "F9": Key.f9, "F10": Key.f10, "F11": Key.f11, "F12": Key.f12,
    "DEL": Key.delete, "DELETE": Key.delete,
    "HOME": Key.home, "END": Key.end,
    "PGUP": Key.page_up, "PGDN": Key.page_down,
    "CAPS": Key.caps_lock, "CAPSLOCK": Key.caps_lock,
    "WIN": Key.cmd, "WINDOWS": Key.cmd,
    "MENU": Key.menu,
    "INSERT": Key.insert, "INS": Key.insert,
}

def process_command(cmd):
    cmd = cmd.strip()
    if not cmd:
        return

    print(f"<< {cmd}")

    if cmd.startswith("TYPE "):
        text = cmd[5:]
        kbd.type(text)
        print(f"  -> type: {text}")

    elif cmd.startswith("KBD "):
        parts = cmd[4:].split("+")
        modifiers = []
        char_key = None
        for p in parts:
            p = p.strip().upper()
            if p in KEY_MAP:
                k = KEY_MAP[p]
                if k in (Key.ctrl, Key.alt, Key.shift, Key.cmd):
                    modifiers.append(k)
                else:
                    char_key = k
            elif len(p) == 1:
                char_key = p.lower()
            else:
                print(f"  -> tecla desconocida: {p}")
                return

        if modifiers:
            for m in modifiers:
                kbd.press(m)
        if char_key:
            kbd.press(char_key)
            kbd.release(char_key)
        else:
            kbd.press(Key.space)
            kbd.release(Key.space)
        for m in reversed(modifiers):
            kbd.release(m)
        print(f"  -> kbd: {cmd[4:]}")

    elif cmd.startswith("MOUSE "):
        rest = cmd[6:]
        parts = rest.split()
        if len(parts) >= 2:
            x = int(parts[0])
            y = int(parts[1])
            mouse_move_abs(x, y)
            print(f"  -> mouse abs: {x},{y}")
        if len(parts) >= 3:
            btn = parts[2].upper()
            mouse_click_abs(x, y, btn)
            print(f"  -> mouse click: {btn}")

    elif cmd.startswith("TOUCH "):
        print(f"  -> touch simulado (no implementado)")

    elif cmd.startswith("GAMEPAD "):
        print(f"  -> gamepad simulado (no implementado)")

    elif cmd == "STATUS":
        print("Companion App activa - esperando comandos...")

    elif cmd.startswith("MODE="):
        print(f"  -> modo cambiado (solo informativo en companion)")

    else:
        print(f"  -> comando desconocido: {cmd}")

def find_serial():
    ports = list(serial.tools.list_ports.comports())
    for p in ports:
        if "303A" in p.hwid or "ESP" in p.description or "CP2102" in p.description or "CH340" in p.description:
            return p.device
    if ports:
        return ports[0].device
    return None

def main():
    port = sys.argv[1] if len(sys.argv) > 1 else find_serial()
    if not port:
        print("ERROR: No se encontro puerto serial. Especifica: python companion.py COM3")
        sys.exit(1)

    baud = int(sys.argv[2]) if len(sys.argv) > 2 else 115200

    print(f"Conectando a {port} a {baud} baud...")
    ser = serial.Serial(port, baud, timeout=1)
    print("Companion App lista. Ctrl+C para salir.")
    print("Esperando comandos del ESP32...")

    buf = ""
    while True:
        try:
            c = ser.read().decode("utf-8", errors="ignore")
            if c == "\n" or c == "\r":
                if buf.strip():
                    process_command(buf.strip())
                buf = ""
            else:
                buf += c
        except KeyboardInterrupt:
            print("\nSaliendo...")
            break
        except Exception as e:
            print(f"Error: {e}")
            time.sleep(1)

    ser.close()

if __name__ == "__main__":
    main()
