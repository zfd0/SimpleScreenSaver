import sys
import time
import configparser
import ctypes
from datetime import datetime
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QLabel, QSystemTrayIcon,
    QMenu, QMessageBox, QDialog, QTabWidget, QWidget,
    QFormLayout, QVBoxLayout, QPushButton, QColorDialog,
    QSpinBox, QDoubleSpinBox, QCheckBox, QTextBrowser
)
from PyQt5.QtCore import Qt, QTimer, QObject, pyqtSignal, QThread
from PyQt5.QtGui import QFont, QIcon, QPixmap, QColor
import pyautogui
import numpy as np
from PIL import Image
import os

# ====================== 配置文件 ======================
CONFIG_PATH = "config.ini"
config = configparser.ConfigParser()

DEFAULT_CFG = {
    "idle_time": 300,               # 无操作等待秒数
    "screen_change_rate": 0.05,     # 屏幕变化灵敏度
    "check_interval": 2,            # 检测间隔
    "font_size": 120,               # 字体大小
    "text_color": "#FFFFFF",        # 文字颜色
    "bg_color": "#000000",          # 背景颜色
    "enable_system_input": "True"   # 是否启用系统输入检测（键盘/鼠标点击）
}

def load_config():
    if os.path.exists(CONFIG_PATH):
        config.read(CONFIG_PATH, encoding="utf-8")
    if "SETTING" not in config:
        config["SETTING"] = DEFAULT_CFG
    else:
        for k, v in DEFAULT_CFG.items():
            if k not in config["SETTING"]:
                config["SETTING"][k] = str(v)

def save_config():
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        config.write(f)

load_config()
def get_cfg(key):
    return config["SETTING"][key]

# ====================== Windows 空闲检测（系统级） ======================
class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

def get_idle_time_windows():
    """返回系统空闲秒数（键盘/鼠标最后输入以来的时间）"""
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
        return millis / 1000.0
    return 0

# ====================== 设置窗口（选项卡） ======================
class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SimpleScreenSaver 设置")
        self.setFixedSize(450, 400)
        self.init_ui()

    def init_ui(self):
        self.tabs = QTabWidget()
        self.tabs.addTab(self._create_detect_tab(), "检测设置")
        self.tabs.addTab(self._create_appearance_tab(), "外观设置")
        self.tabs.addTab(self._create_about_tab(), "关于")

        main_layout = QVBoxLayout()
        main_layout.addWidget(self.tabs)
        self.setLayout(main_layout)

    def _create_detect_tab(self):
        w = QWidget()
        layout = QFormLayout()
        self.spin_idle = QSpinBox()
        self.spin_idle.setRange(10, 3600)
        self.spin_idle.setValue(int(get_cfg("idle_time")))
        layout.addRow("空闲等待秒数：", self.spin_idle)

        self.spin_check = QSpinBox()
        self.spin_check.setRange(1, 10)
        self.spin_check.setValue(int(get_cfg("check_interval")))
        layout.addRow("检测间隔(秒)：", self.spin_check)

        self.spin_change = QDoubleSpinBox()
        self.spin_change.setRange(0.01, 1.0)
        self.spin_change.setSingleStep(0.01)
        self.spin_change.setDecimals(2)
        self.spin_change.setValue(float(get_cfg("screen_change_rate")))
        self.spin_change.setToolTip("越小越灵敏：屏幕稍有变化就认为用户仍然活跃")
        layout.addRow("屏幕变化灵敏度：", self.spin_change)

        # 系统输入检测选项（仅 Windows 可用）
        self.chk_sysinput = QCheckBox("启用系统输入检测（键盘和鼠标点击）")
        self.chk_sysinput.setChecked(config["SETTING"].getboolean("enable_system_input", True))
        if not sys.platform.startswith("win"):
            self.chk_sysinput.setEnabled(False)
            self.chk_sysinput.setToolTip("此功能仅支持 Windows")
        else:
            self.chk_sysinput.setToolTip("利用系统底层接口精确捕获键盘和鼠标点击")
        layout.addRow(self.chk_sysinput)

        btn_save = QPushButton("保存设置")
        btn_save.clicked.connect(self.save_config)
        layout.addRow(btn_save)
        w.setLayout(layout)
        return w

    def _create_appearance_tab(self):
        w = QWidget()
        layout = QFormLayout()
        self.spin_font = QSpinBox()
        self.spin_font.setRange(40, 200)
        self.spin_font.setValue(int(get_cfg("font_size")))
        layout.addRow("时间字体大小：", self.spin_font)

        self.text_color = QColor(get_cfg("text_color"))
        self.btn_text = QPushButton("选择文字颜色")
        self.btn_text.clicked.connect(
            lambda: self.text_color.setRgb(QColorDialog.getColor(self.text_color).rgb()))
        layout.addRow("文字颜色：", self.btn_text)

        self.bg_color = QColor(get_cfg("bg_color"))
        self.btn_bg = QPushButton("选择背景颜色")
        self.btn_bg.clicked.connect(
            lambda: self.bg_color.setRgb(QColorDialog.getColor(self.bg_color).rgb()))
        layout.addRow("背景颜色：", self.btn_bg)

        btn_save = QPushButton("保存外观")
        btn_save.clicked.connect(self.save_config)
        layout.addRow(btn_save)
        w.setLayout(layout)
        return w

    def _create_about_tab(self):
        w = QWidget()
        layout = QVBoxLayout()
        text = QTextBrowser()
        text.setOpenExternalLinks(True)
        text.setHtml("""
            <h2>SimpleScreenSaver</h2>
            <p>简单时钟屏保：电脑空闲时全屏显示时间。</p>
            <p>支持鼠标移动、键盘/鼠标点击、屏幕变化检测，<br>
            避免看视频时误弹屏保。</p>
            <hr>
            <p><b>作者：</b>zfd0</p>
            <p><b>GitHub：</b> <a href="https://github.com/zfd0/SimpleScreenSaver">zfd0/SimpleScreenSaver</a></p>
            <p><b>协议：</b>MIT License</p>
            <p><b>依赖：</b>PyQt5, pyautogui, numpy, Pillow</p>
        """)
        layout.addWidget(text)
        w.setLayout(layout)
        return w

    def save_config(self):
        config["SETTING"]["idle_time"] = str(self.spin_idle.value())
        config["SETTING"]["check_interval"] = str(self.spin_check.value())
        config["SETTING"]["screen_change_rate"] = str(self.spin_change.value())
        config["SETTING"]["enable_system_input"] = str(self.chk_sysinput.isChecked())
        config["SETTING"]["font_size"] = str(self.spin_font.value())
        config["SETTING"]["text_color"] = self.text_color.name()
        config["SETTING"]["bg_color"] = self.bg_color.name()
        save_config()
        QMessageBox.information(self, "提示", "设置已保存！")

# ====================== 屏保窗口 ======================
class ScreenSaverWindow(QMainWindow):
    reset_signal = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.time_label = QLabel()
        self.init_ui()
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_time)
        self.timer.start(1000)

    def init_ui(self):
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.time_label.setAlignment(Qt.AlignCenter)
        self.setCentralWidget(self.time_label)
        self.refresh_style()

    def refresh_style(self):
        self.setStyleSheet(f"background-color: {get_cfg('bg_color')};")
        self.time_label.setStyleSheet(f"color: {get_cfg('text_color')};")
        self.time_label.setFont(QFont("Microsoft YaHei", int(get_cfg("font_size")), QFont.Bold))

    def update_time(self):
        self.refresh_style()
        self.time_label.setText(datetime.now().strftime("%H:%M:%S"))

    def hideEvent(self, event):
        self.reset_signal.emit()
        super().hideEvent(event)

    def keyPressEvent(self, e): self.hide()
    def mousePressEvent(self, e): self.hide()
    def mouseMoveEvent(self, e): self.hide()

# ====================== 系统托盘 ======================
class TrayIcon(QSystemTrayIcon):
    def __init__(self, saver):
        super().__init__()
        self.saver = saver
        pix = QPixmap(32, 32)
        pix.fill(Qt.darkBlue)
        self.setIcon(QIcon(pix))
        self.setToolTip("SimpleScreenSaver")
        menu = QMenu()
        menu.addAction("设置").triggered.connect(lambda: SettingsDialog().exec_())
        menu.addAction("退出").triggered.connect(QApplication.quit)
        self.setContextMenu(menu)
        self.activated.connect(self.click_event)

    def click_event(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.saver.showFullScreen()

# ====================== 后台监控线程 ======================
class MonitorWork(QObject):
    show_sig = pyqtSignal()

    def __init__(self, saver):
        super().__init__()
        self.saver = saver
        self.last_active = time.time()
        self.last_mouse = pyautogui.position()
        self.last_screenshot = None
        self.run_flag = True

    def reset_timer(self):
        self.last_active = time.time()

    def _get_screen_diff_ratio(self, pool_size=(200, 200)):
        try:
            img = pyautogui.screenshot()
            if img.size[0] > pool_size[0] or img.size[1] > pool_size[1]:
                img = img.resize(pool_size, Image.Resampling.LANCZOS)
            if self.last_screenshot is None:
                self.last_screenshot = img
                return 0.0
            arr1 = np.array(self.last_screenshot)
            arr2 = np.array(img)
            diff = np.mean(arr1 != arr2)
            self.last_screenshot = img
            return float(diff)
        except Exception:
            return 1.0

    def loop(self):
        while self.run_flag:
            try:
                idle_t = int(get_cfg("idle_time"))
                interval = int(get_cfg("check_interval"))
                change_threshold = float(get_cfg("screen_change_rate"))
                use_system_input = config["SETTING"].getboolean("enable_system_input", True) and sys.platform.startswith("win")

                time.sleep(interval)

                if use_system_input:
                    # 使用 Windows 系统空闲计时器
                    sys_idle = get_idle_time_windows()
                    if sys_idle < idle_t:
                        # 用户近期有键盘/鼠标操作，程序内部立即重置
                        self.last_active = time.time()
                        self.last_screenshot = None
                    else:
                        # 系统空闲已达阈值，检查屏幕变化（可能在播放视频）
                        diff = self._get_screen_diff_ratio()
                        if diff > change_threshold:
                            self.last_active = time.time()   # 屏幕变化，视为活跃
                            self.last_screenshot = None
                else:
                    # 原有模式：鼠标位移 + 屏幕变化
                    now_mouse = pyautogui.position()
                    if now_mouse != self.last_mouse:
                        self.last_active = time.time()
                        self.last_screenshot = None
                    self.last_mouse = now_mouse
                    if time.time() - self.last_active >= idle_t * 0.5:
                        diff = self._get_screen_diff_ratio()
                        if diff > change_threshold:
                            self.last_active = time.time()
                            self.last_screenshot = None

                # 最终判断：如果内部空闲计时超过阈值，则弹屏保
                if time.time() - self.last_active >= idle_t:
                    if not self.saver.isVisible():
                        self.show_sig.emit()
            except Exception:
                continue

# ====================== 主函数 ======================
def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(None, "错误", "不支持系统托盘")
        return

    saver = ScreenSaverWindow()
    saver.hide()
    tray = TrayIcon(saver)
    tray.show()

    work = MonitorWork(saver)
    thread = QThread()
    work.moveToThread(thread)

    work.show_sig.connect(saver.showFullScreen)
    saver.reset_signal.connect(work.reset_timer)
    thread.started.connect(work.loop)

    # 退出时的清理函数
    def cleanup():
        work.run_flag = False
        thread.quit()
        thread.wait(1000)  # 等待线程安全退出

    app.aboutToQuit.connect(cleanup)

    thread.start()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()