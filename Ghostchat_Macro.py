import pyautogui
from pynput import keyboard
import time
import threading
import queue
import json
import os
import sys
from filelock import FileLock, Timeout
from PIL import Image, ImageDraw
import pystray
from tkinter import Tk, Toplevel, Label

# --- 경로 및 전역 변수 설정 ---
SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))
SETTINGS_FILE = os.path.join(SCRIPT_DIR, "macro_settings.json")
LOCK_FILE = os.path.join(SCRIPT_DIR, "macro.lock")
LOG_FILE = os.path.join(SCRIPT_DIR, "macro_log.txt")

config = {
    "position_0": None, "position_1": None, "position_2": None,
    "alt_number": 1,
    "main_trigger_key": None, "main_trigger_key_str": "F5",
    "backspace_count": 10,
    "current_state": "IDLE",
    "is_coord_setting_mode": False
}
icon = None
gui_queue = queue.Queue()

# --- 로그 기록 및 GUI 제어 함수 ---
def log(message):
    print(message)
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {message}\n")
    except Exception as e:
        print(f"로그 파일 쓰기 오류: {e}")

def notify(message, title="자동 매크로"):
    if icon:
        threading.Thread(target=icon.notify, args=(message, title), daemon=True).start()

def show_status_window(text):
    gui_queue.put({"action": "show_status", "text": text})

def hide_status_window():
    gui_queue.put({"action": "hide_status"})
    
# --- (이하 매크로 핵심 로직 및 설정 함수들은 이전과 동일합니다) ---
def first_macro():
    if config["position_0"] is None or config["position_1"] is None:
        log("경고: 0번, 1번 좌표 미설정")
        notify("먼저 0번, 1번 좌표를 설정해주세요.", "오류")
        return
    log("🚀 1단계 매크로 실행!")
    pyautogui.press('esc')
    pyautogui.moveTo(config["position_0"])
    pyautogui.click()
    pyautogui.moveTo(config["position_1"])
    pyautogui.click()
    pyautogui.press('backspace', presses=config["backspace_count"], interval=0.0)
    config["current_state"] = "WAITING_FOR_ENTER"
    log("✅ 1단계 완료. Enter 키로 2단계 진행. (상태: WAITING_FOR_ENTER)")

def second_macro():
    if config["position_2"] is None:
        log("경고: 2번 좌표 미설정")
        notify("먼저 2번 좌표를 설정해주세요.", "오류")
        return
    log("🚀 2단계 매크로 실행!")
    pyautogui.moveTo(config["position_2"])
    pyautogui.click()
    time.sleep(0.2)
    pyautogui.press('enter')
    pyautogui.hotkey('alt', str(config["alt_number"]))
    log(f"✅ 2단계 매크로 완료 (Alt+{config['alt_number']}).")
    config["current_state"] = "IDLE"
    log("\n--- ✅ 매크로 완료. 다시 시작 가능. (상태: IDLE) ---")

def on_press(key):
    global config
    state = config["current_state"]
    if key == keyboard.Key.f8:
        exit_app()
        return False
    if key == keyboard.Key.f4:
        toggle_coord_mode()
        return

    if config["is_coord_setting_mode"]:
        keys_actions = {
            keyboard.Key.f1: ("0", "position_0"),
            keyboard.Key.f2: ("1", "position_1"),
            keyboard.Key.f3: ("2", "position_2")
        }
        if key in keys_actions:
            num, pos_key = keys_actions[key]
            config[pos_key] = pyautogui.position()
            log(f"📌 {num}번 좌표 저장됨: {config[pos_key]}")
            save_config()
    else: # 일반 실행 모드
        if state == "IDLE":
            if key == config["main_trigger_key"]:
                first_macro()
        elif state == "WAITING_FOR_ENTER":
            if key == keyboard.Key.enter:
                second_macro()
        elif state == "SETTING_TRIGGER_KEY":
            try: key_name = key.char
            except AttributeError: key_name = key.name
            if key_name:
                config["main_trigger_key"] = key
                config["main_trigger_key_str"] = key_name.upper()
                config["current_state"] = "IDLE"
                hide_status_window()
                notify(f"시작 키가 '{key_name.upper()}'로 설정되었습니다.", "설정 완료")
                log(f"매크로 시작 키가 '{key_name.upper()}'로 설정됨.")
                save_config()
        elif state == "SETTING_ALT_NUM":
            try:
                if key.char.isdigit() and 0 <= int(key.char) <= 9:
                    config["alt_number"] = int(key.char)
                    config["current_state"] = "IDLE"
                    hide_status_window()
                    notify(f"Alt 조합 숫자가 '{config['alt_number']}'로 설정되었습니다.", "설정 완료")
                    log(f"Alt 조합 숫자가 '{config['alt_number']}'로 설정됨.")
                    save_config()
            except (AttributeError, ValueError): pass

def save_config():
    try:
        savable_config = {
            "position_0": config["position_0"], "position_1": config["position_1"], "position_2": config["position_2"],
            "alt_number": config["alt_number"],
            "main_trigger_key_str": config["main_trigger_key_str"],
            "backspace_count": config["backspace_count"]
        }
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(savable_config, f, indent=4)
        log("설정이 파일에 저장되었습니다.")
    except Exception as e:
        log(f"설정 저장 중 오류 발생: {e}")

def load_config():
    if os.path.exists(SETTINGS_FILE):
        try:
            with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
                loaded_config = json.load(f)
                config.update(loaded_config)
                config["main_trigger_key"] = parse_key(config["main_trigger_key_str"])
            log("저장된 설정을 불러왔습니다.")
        except Exception as e:
            log(f"설정 불러오기 중 오류 발생: {e}")
    else:
        log("저장된 설정 파일이 없습니다. 기본값으로 시작합니다.")

def parse_key(key_str):
    if not key_str: return None
    key_str_lower = key_str.lower()
    if hasattr(keyboard.Key, key_str_lower):
        return getattr(keyboard.Key, key_str_lower)
    elif len(key_str) == 1:
        return keyboard.KeyCode.from_char(key_str_lower)
    return None

def update_icon_title():
    mode_text = "좌표 지정" if config["is_coord_setting_mode"] else "일반"
    if icon:
        icon.title = f"자동 매크로 ({mode_text} 모드)"

def toggle_coord_mode():
    config["is_coord_setting_mode"] = not config["is_coord_setting_mode"]
    log(f"좌표 지정 모드 {'ON' if config['is_coord_setting_mode'] else 'OFF'}")
    update_icon_title()
    if config["is_coord_setting_mode"]:
        show_status_window("좌표 지정 모드 ON\n(F1, F2, F3로 좌표 지정)\n\nF4를 다시 눌러 모드 OFF")
    else:
        hide_status_window()

def setup_trigger_key():
    config["current_state"] = "SETTING_TRIGGER_KEY"
    log("매크로 시작 키 설정 대기 중...")
    show_status_window("매크로 시작 키 설정 중...\n\n원하는 키를 한 번 누르세요.")

def setup_alt_number():
    config["current_state"] = "SETTING_ALT_NUM"
    log("Alt 조합 숫자 설정 대기 중...")
    show_status_window("Alt 조합 숫자 설정 중...\n\n키보드의 숫자(0~9)를 누르세요.")

def setup_backspace_count():
    count = pyautogui.prompt(
        text='실행할 Backspace 횟수를 입력하세요 (0-30).', 
        title='Backspace 횟수 설정', default=str(config["backspace_count"])
    )
    if count and count.isdigit() and 0 <= int(count) <= 30:
        config["backspace_count"] = int(count)
        log(f"Backspace 횟수가 '{config['backspace_count']}'로 설정됨.")
        notify(f"Backspace 횟수가 {config['backspace_count']}로 설정되었습니다.", "설정 완료")
        save_config()
    elif count is not None:
        notify("0에서 30 사이의 숫자만 입력해주세요.", "입력 오류")

def exit_app():
    gui_queue.put({"action": "exit"})

# --- 메인 프로그램 실행 부분 ---
def main():
    global icon
    lock = FileLock(LOCK_FILE, timeout=0)

    try:
        with lock.acquire():
            # --- 변경된 부분: GUI 초기화를 main 함수 시작점으로 이동 ---
            root = Tk()
            root.withdraw()

            status_window = Toplevel(root)
            status_window.withdraw()
            status_window.attributes("-topmost", True)
            status_window.title("매크로 설정")
            status_label = Label(status_window, text="", padx=30, pady=20, justify='center')
            status_label.pack()

            # GUI 요청을 처리하는 작업자 함수
            def gui_worker():
                while True:
                    try:
                        message = gui_queue.get_nowait()
                        if message["action"] == "show_status":
                            status_label.config(text=message["text"])
                            status_window.deiconify()
                            status_window.update_idletasks()
                            x = (status_window.winfo_screenwidth() // 2) - (status_window.winfo_width() // 2)
                            y = (status_window.winfo_screenheight() // 2) - (status_window.winfo_height() // 2)
                            status_window.geometry(f'+{x}+{y}')
                        elif message["action"] == "hide_status":
                            status_window.withdraw()
                        elif message["action"] == "exit":
                            icon.stop()
                            break
                    except queue.Empty:
                        pass
                    # tkinter의 after를 사용하여 큐를 계속 확인
                    root.after(100, gui_worker)
                    break # 한번만 실행하고 after에게 넘김

            load_config()
            
            keyboard_listener = keyboard.Listener(on_press=on_press)
            threading.Thread(target=keyboard_listener.start, daemon=True).start()

            # 아이콘 생성 및 실행을 위한 별도 함수
            def run_icon():
                global icon
                width, height, c1, c2 = 64, 64, (200, 200, 200), (0, 0, 0)
                image = Image.new('RGB', (width, height), c1)
                dc = ImageDraw.Draw(image)
                dc.text((16, 16), "Auto\nMacro", fill=c2)
                menu = (
                    pystray.MenuItem('좌표 지정 모드 ON/OFF (F4)', toggle_coord_mode),
                    pystray.MenuItem('매크로 시작 키 설정', setup_trigger_key),
                    pystray.MenuItem('Alt 조합키 설정 (0-9)', setup_alt_number),
                    pystray.MenuItem('Backspace 횟수 설정', setup_backspace_count),
                    pystray.MenuItem('종료 (F8)', exit_app)
                )
                icon = pystray.Icon("AutoMacro", image, "자동 매크로 (일반 모드)", menu)
                log("--- 매크로 프로그램 시작 ---")
                icon.run()

            threading.Thread(target=run_icon, daemon=True).start()
            
            # 메인 스레드에서 GUI 작업자 루프 시작
            gui_worker()
            root.mainloop()

            # 프로그램 종료 시 정리
            keyboard_listener.stop()
            lock.release()
            log("프로그램 정상 종료.")

    except Timeout:
        log("프로그램이 이미 실행 중입니다.")
        root = Tk()
        root.withdraw()
        messagebox.showwarning("오류", "매크로 프로그램이 이미 실행 중입니다.")
        sys.exit()
    except Exception as e:
        log(f"프로그램 실행 중 심각한 오류 발생: {e}")
        sys.excepthook(type(e), e, e.__traceback__)
        sys.exit()

if __name__ == "__main__":
    main()