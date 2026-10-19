import sys
import time
import configparser
import ctypes
import os
import random
from datetime import datetime
import cv2
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QLabel, QSystemTrayIcon,
    QMenu, QMessageBox, QDialog, QTabWidget, QWidget,
    QFormLayout, QVBoxLayout, QPushButton, QColorDialog,
    QSpinBox, QDoubleSpinBox, QCheckBox, QTextBrowser,
    QComboBox, QFileDialog, QLineEdit
)
from PyQt5.QtCore import Qt, QTimer, QObject, pyqtSignal, QThread
from PyQt5.QtGui import QFont, QIcon, QPixmap, QColor, QPainter, QImage, QPaintEvent
import pyautogui
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import logging

# ====================== 配置文件 ======================
CONFIG_PATH = "config.ini"
config = configparser.ConfigParser()

DEFAULT_CFG = {
    "idle_time": 300,
    "screen_change_rate": 0.05,
    "check_interval": 2,
    "font_size": 120,
    "text_color": "#FFFFFF",
    "bg_color": "#000000",
    "invert_color": "False",
    "monitor_mouse_move": "True",
    "monitor_system_input": "True",
    "use_image_background": "False",
    "image_folder": "",
    "image_switch_interval": "10",
    "image_switch_order": "sequential",
    "pixel_invert": "False",
    "bg_type": "image",
    "video_path": "",
    "video_fps": "10"
}

# ====================== 日志配置（必须在 load_config 之前） ======================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s:%(lineno)d - %(message)s',
    handlers=[
        logging.FileHandler('screensaver.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger('SimpleScreenSaver')

def load_config():
    if os.path.exists(CONFIG_PATH):
        config.read(CONFIG_PATH, encoding="utf-8")
        logger.info("配置文件已加载: %s", CONFIG_PATH)
    else:
        logger.info("配置文件不存在，使用默认配置: %s", CONFIG_PATH)
    if "SETTING" not in config:
        config["SETTING"] = DEFAULT_CFG
    else:
        for k, v in DEFAULT_CFG.items():
            if k not in config["SETTING"]:
                config["SETTING"][k] = str(v)

def save_config():
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        config.write(f)
    logger.info("配置文件已写入磁盘: %s", CONFIG_PATH)

load_config()
def get_cfg(key):
    return config["SETTING"][key]

# ====================== Windows 空闲检测 ======================
class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

def get_idle_time_windows():
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
        millis = ctypes.windll.kernel32.GetTickCount() - lii.dwTime
        return millis / 1000.0
    return 0

# ====================== 设置窗口 ======================
class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("SimpleScreenSaver 设置")
        self.setMinimumSize(600, 600)
        self.resize(600, 650)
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
        layout.addRow("屏幕变化灵敏度：", self.spin_change)
        self.chk_mouse_move = QCheckBox("监控鼠标移动")
        self.chk_mouse_move.setChecked(config["SETTING"].getboolean("monitor_mouse_move", True))
        layout.addRow(self.chk_mouse_move)
        self.chk_sysinput = QCheckBox("监控键盘和鼠标点击")
        self.chk_sysinput.setChecked(config["SETTING"].getboolean("monitor_system_input", True))
        if not sys.platform.startswith("win"):
            self.chk_sysinput.setEnabled(False)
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
        layout.addRow("字体大小：", self.spin_font)
        self.chk_invert = QCheckBox("纯色背景下文字反色")
        self.chk_invert.setChecked(config["SETTING"].getboolean("invert_color", False))
        self.chk_invert.toggled.connect(self._on_invert_toggled)
        layout.addRow(self.chk_invert)
        self.text_color = QColor(get_cfg("text_color"))
        self.btn_text = QPushButton("文字颜色")
        self.btn_text.clicked.connect(self._pick_text_color)
        layout.addRow("", self.btn_text)
        self.bg_color = QColor(get_cfg("bg_color"))
        self.btn_bg = QPushButton("背景颜色")
        self.btn_bg.clicked.connect(self._pick_bg_color)
        layout.addRow("", self.btn_bg)

        # ====== 图片背景 ======
        self.chk_use_image = QCheckBox("启用图片背景")
        self.chk_use_image.setChecked(config["SETTING"].getboolean("use_image_background", False))
        self.chk_use_image.toggled.connect(self._on_image_enabled)
        layout.addRow(self.chk_use_image)
        self.image_folder_line = QLineEdit()
        self.image_folder_line.setText(get_cfg("image_folder"))
        btn_browse = QPushButton("浏览...")
        btn_browse.clicked.connect(self._browse_folder)
        hlayout_img = QVBoxLayout()
        hlayout_img.addWidget(self.image_folder_line)
        hlayout_img.addWidget(btn_browse)
        layout.addRow("图片文件夹：", hlayout_img)
        self.spin_img_interval = QSpinBox()
        self.spin_img_interval.setRange(3, 3600)
        self.spin_img_interval.setValue(int(get_cfg("image_switch_interval")))
        layout.addRow("切换间隔(秒)：", self.spin_img_interval)
        self.combo_order = QComboBox()
        self.combo_order.addItems(["顺序", "随机"])
        current_order = get_cfg("image_switch_order")
        self.combo_order.setCurrentIndex(0 if current_order == "sequential" else 1)
        layout.addRow("切换顺序：", self.combo_order)

        # ====== 视频背景 ======
        self.chk_use_video = QCheckBox("启用视频背景")
        self.chk_use_video.setChecked(get_cfg("bg_type") == "video")
        self.chk_use_video.toggled.connect(self._on_video_enabled)
        layout.addRow(self.chk_use_video)
        self.video_path_line = QLineEdit()
        self.video_path_line.setText(get_cfg("video_path"))
        btn_video_browse = QPushButton("选择视频...")
        btn_video_browse.clicked.connect(self._browse_video)
        hlayout_video = QVBoxLayout()
        hlayout_video.addWidget(self.video_path_line)
        hlayout_video.addWidget(btn_video_browse)
        layout.addRow("视频文件：", hlayout_video)
        self.spin_video_fps = QSpinBox()
        self.spin_video_fps.setRange(1, 60)
        self.spin_video_fps.setValue(int(get_cfg("video_fps")))
        layout.addRow("视频帧率(FPS)：", self.spin_video_fps)

        # ====== 逐像素反色 ======
        self.chk_pixel_invert = QCheckBox("逐像素反色文字 (实验性)")
        self.chk_pixel_invert.setChecked(config["SETTING"].getboolean("pixel_invert", False))
        self.chk_pixel_invert.toggled.connect(self._on_pixel_invert_toggled)
        layout.addRow(self.chk_pixel_invert)

        self._on_invert_toggled(self.chk_invert.isChecked())
        self._on_image_enabled(self.chk_use_image.isChecked())
        self._on_video_enabled(self.chk_use_video.isChecked())
        btn_save = QPushButton("保存外观")
        btn_save.clicked.connect(self.save_config)
        layout.addRow(btn_save)
        w.setLayout(layout)
        return w

    def _on_invert_toggled(self, checked):
        self._update_text_color_btn()

    def _on_pixel_invert_toggled(self, checked):
        self._update_text_color_btn()

    def _update_text_color_btn(self):
        """逐像素反色或纯色反色启用时，文字颜色由算法决定，禁用颜色按钮"""
        disabled = self.chk_invert.isChecked() or self.chk_pixel_invert.isChecked()
        self.btn_text.setEnabled(not disabled)

    def _pick_text_color(self):
        color = QColorDialog.getColor(self.text_color)
        if color.isValid():
            self.text_color = color

    def _pick_bg_color(self):
        color = QColorDialog.getColor(self.bg_color)
        if color.isValid():
            self.bg_color = color
        else:
            logger.warning("用户取消了背景颜色选择，背景颜色未变更")

    def _on_image_enabled(self, checked):
        self.image_folder_line.setEnabled(checked)
        self.spin_img_interval.setEnabled(checked)
        self.combo_order.setEnabled(checked)
        if checked and self.chk_use_video.isChecked():
            self.chk_use_video.setChecked(False)
        self._update_bg_controls()

    def _on_video_enabled(self, checked):
        self.video_path_line.setEnabled(checked)
        self.spin_video_fps.setEnabled(checked)
        if checked and self.chk_use_image.isChecked():
            self.chk_use_image.setChecked(False)
        self._update_bg_controls()

    def _update_bg_controls(self):
        """启用图片或视频背景时，禁用纯色背景相关控件"""
        has_bg = self.chk_use_image.isChecked() or self.chk_use_video.isChecked()
        self.chk_invert.setEnabled(not has_bg)
        self.btn_bg.setEnabled(not has_bg)

    def _browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择图片文件夹")
        if folder:
            self.image_folder_line.setText(folder)

    def _browse_video(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择视频文件", "",
            "视频文件 (*.mp4 *.avi *.mkv *.mov *.wmv *.flv *.webm);;所有文件 (*.*)"
        )
        if file_path:
            self.video_path_line.setText(file_path)

    def _create_about_tab(self):
        w = QWidget()
        layout = QVBoxLayout()
        text = QTextBrowser()
        text.setOpenExternalLinks(True)
        text.setHtml("""
            <h2>SimpleScreenSaver</h2>
            <p>智能时钟屏保，支持图片背景轮播与逐像素反色文字。</p>
            <hr>
            <p><b>作者：</b>zfd0</p>
            <p><b>GitHub：</b> <a href="https://github.com/zfd0/SimpleScreenSaver">zfd0/SimpleScreenSaver</a></p>
            <p><b>协议：</b>MIT License</p>
        """)
        layout.addWidget(text)
        w.setLayout(layout)
        return w

    def save_config(self):
        config["SETTING"]["idle_time"] = str(self.spin_idle.value())
        config["SETTING"]["check_interval"] = str(self.spin_check.value())
        config["SETTING"]["screen_change_rate"] = str(self.spin_change.value())
        config["SETTING"]["monitor_mouse_move"] = str(self.chk_mouse_move.isChecked())
        config["SETTING"]["monitor_system_input"] = str(self.chk_sysinput.isChecked())
        config["SETTING"]["invert_color"] = str(self.chk_invert.isChecked())
        config["SETTING"]["font_size"] = str(self.spin_font.value())
        config["SETTING"]["text_color"] = self.text_color.name()
        config["SETTING"]["bg_color"] = self.bg_color.name()
        config["SETTING"]["use_image_background"] = str(self.chk_use_image.isChecked())
        config["SETTING"]["image_folder"] = self.image_folder_line.text()
        config["SETTING"]["image_switch_interval"] = str(self.spin_img_interval.value())
        config["SETTING"]["image_switch_order"] = "sequential" if self.combo_order.currentIndex() == 0 else "random"
        config["SETTING"]["pixel_invert"] = str(self.chk_pixel_invert.isChecked())
        # 视频背景设置
        if self.chk_use_video.isChecked():
            config["SETTING"]["bg_type"] = "video"
        elif self.chk_use_image.isChecked():
            config["SETTING"]["bg_type"] = "image"
        else:
            config["SETTING"]["bg_type"] = "none"
        config["SETTING"]["video_path"] = self.video_path_line.text()
        config["SETTING"]["video_fps"] = str(self.spin_video_fps.value())
        save_config()
        logger.info("设置已保存: idle_time=%s, check_interval=%s, font_size=%s, bg_type=%s",
                     get_cfg("idle_time"), get_cfg("check_interval"),
                     get_cfg("font_size"), get_cfg("bg_type"))
        QMessageBox.information(self, "提示", "设置已保存！")

# ====================== 屏保窗口 ======================
class ScreenSaverWindow(QMainWindow):
    reset_signal = pyqtSignal()
    shown_signal = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.time_label = QLabel()
        self.image_files = []
        self.current_image_path = None
        self.current_image_index = -1
        self.composited_pixmap = None
        self.scaled_bg_array = None
        self.use_pixel_invert = False
        self._pil_font = None
        self._cached_pil_font_size = -1  # 缓存字体尺寸，避免重复加载
        self._last_time_str = ""          # 上次绘制的时间字符串，用于缓存优化
        # 视频背景相关
        self._bg_type = "image"           # image / video / none
        self._video_cap = None            # cv2.VideoCapture 实例
        self._current_video_frame = None  # 当前视频帧 (numpy array, RGB)
        self.init_ui()
        # 高频率刷新定时器（200ms），保证显示与系统时间同步
        self.clock_timer = QTimer()
        self.clock_timer.timeout.connect(self.update_time)
        self.clock_timer.start(200)
        self.image_timer = QTimer()
        self.image_timer.timeout.connect(self._switch_to_next_image)
        self.video_timer = QTimer()
        self.video_timer.timeout.connect(self._update_video_frame)

    def init_ui(self):
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.time_label.setAlignment(Qt.AlignCenter)
        self.setCentralWidget(self.time_label)
        self.refresh_style()

    def refresh_style(self):
        self._bg_type = get_cfg("bg_type")
        # 根据背景类型决定是否启用逐像素反色
        if self._bg_type == "video":
            self.use_pixel_invert = config["SETTING"].getboolean("pixel_invert", False)
        else:
            self.use_pixel_invert = (
                config["SETTING"].getboolean("use_image_background", False) and
                config["SETTING"].getboolean("pixel_invert", False)
            )
        if self.use_pixel_invert:
            self.time_label.hide()
            self.setStyleSheet("")
        else:
            self.time_label.show()
            if self._bg_type == "video":
                # 视频背景由合成图显示，窗口透明
                self.setStyleSheet("background-color: transparent;")
                self.time_label.setStyleSheet(
                    "color: #FFFFFF; background-color: rgba(0,0,0,0.5); border-radius: 20px; padding: 10px;"
                )
            elif config["SETTING"].getboolean("use_image_background", False) and self.current_image_path:
                img_path = self.current_image_path.replace("\\", "/")
                self.setStyleSheet(
                    f"border-image: url(\"file:///{img_path}\") 0 0 0 0 stretch stretch;"
                )
                self.time_label.setStyleSheet(
                    "color: #FFFFFF; background-color: rgba(0,0,0,0.5); border-radius: 20px; padding: 10px;"
                )
            else:
                bg_color = QColor(get_cfg("bg_color"))
                self.setStyleSheet(f"background-color: {bg_color.name()};")
                if config["SETTING"].getboolean("invert_color", False):
                    text_color = QColor(255 - bg_color.red(), 255 - bg_color.green(), 255 - bg_color.blue())
                else:
                    text_color = QColor(get_cfg("text_color"))
                self.time_label.setStyleSheet(f"color: {text_color.name()}; background-color: transparent;")
            font = QFont("Microsoft YaHei", int(get_cfg("font_size")), QFont.Bold)
            self.time_label.setFont(font)
        self._pil_font = self._load_pil_font()

    def _load_pil_font(self):
        font_size = int(get_cfg("font_size"))
        if self.use_pixel_invert:
            dpr = self.devicePixelRatioF()
            size = int(font_size * dpr)
        else:
            size = font_size
        # 如果字体尺寸未变化，复用缓存字体，避免频繁从磁盘加载
        if self._pil_font is not None and size == self._cached_pil_font_size:
            return self._pil_font
        self._cached_pil_font_size = size
        try:
            font_path = "C:/Windows/Fonts/msyh.ttc"
            if os.path.exists(font_path):
                font = ImageFont.truetype(font_path, size)
                logger.info("PIL 字体已加载: %s, 尺寸=%d", font_path, size)
                return font
            else:
                logger.warning("字体文件不存在: %s，使用默认字体", font_path)
        except Exception as e:
            logger.warning("PIL 字体加载失败: %s，使用默认字体", e)
        self._pil_font = ImageFont.load_default()
        return self._pil_font

    def update_time(self):
        """刷新显示（被高频定时器触发），仅在秒变化时更新文本/合成图"""
        if not self.isVisible():
            return
        now = datetime.now()
        time_str = now.strftime("%H:%M:%S")
        if time_str == self._last_time_str:
            return   # 同一秒内，无需更新
        self._last_time_str = time_str

        if self.use_pixel_invert:
            self._update_composited(time_str)
        elif self._bg_type == "video" and self._current_video_frame is not None:
            # 视频模式：合成视频帧+时间文字
            self._composite_video_frame(time_str)
        else:
            self.time_label.setText(time_str)
        # 仅当内容变化时请求重绘
        self.update()

    def _load_image_list(self):
        folder = get_cfg("image_folder")
        if not folder or not os.path.isdir(folder):
            self.image_files = []
            self.current_image_path = None
            self.scaled_bg_array = None
            logger.info("图片文件夹无效或不存在: %s", folder)
            return
        exts = ('.jpg', '.jpeg', '.png', '.bmp', '.gif', '.webp')
        files = []
        for f in os.listdir(folder):
            if f.lower().endswith(exts):
                files.append(os.path.join(folder, f))
        self.image_files = sorted(files)
        if not self.image_files:
            self.current_image_path = None
            self.scaled_bg_array = None
            logger.warning("图片文件夹中未找到支持的图片文件: %s", folder)
            return
        order = get_cfg("image_switch_order")
        if order == "random":
            self.current_image_index = random.randrange(len(self.image_files))
        else:
            self.current_image_index = 0
        self.current_image_path = self.image_files[self.current_image_index]
        logger.info("加载图片列表完成，共 %d 张，首张: %s", len(self.image_files), self.current_image_path)
        self._load_and_scale_background()

    def _load_and_scale_background(self):
        if not self.current_image_path or not self.use_pixel_invert:
            self.scaled_bg_array = None
            return
        try:
            size = self.size()
            dpr = self.devicePixelRatioF()
            width = int(size.width() * dpr)
            height = int(size.height() * dpr)
            pil_img = Image.open(self.current_image_path).convert("RGB")
            pil_img = pil_img.resize((width, height), Image.Resampling.LANCZOS)
            self.scaled_bg_array = np.array(pil_img)
            logger.info("背景图片已加载并缩放: %s -> %dx%d", self.current_image_path, width, height)
        except Exception as e:
            logger.error("背景图片加载失败: %s, 错误: %s", self.current_image_path, e, exc_info=True)
            self.scaled_bg_array = None

    # ====================== 视频背景方法 ======================
    def _load_video(self):
        """加载视频文件，初始化 OpenCV VideoCapture"""
        self._release_video()
        video_path = get_cfg("video_path")
        if not video_path or not os.path.isfile(video_path):
            logger.warning("视频文件不存在: %s", video_path)
            return
        try:
            self._video_cap = cv2.VideoCapture(video_path)
            if not self._video_cap.isOpened():
                logger.error("无法打开视频文件: %s", video_path)
                self._video_cap = None
                return
            total_frames = int(self._video_cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = self._video_cap.get(cv2.CAP_PROP_FPS)
            logger.info("视频已加载: %s, 总帧数=%d, 原始FPS=%.2f", video_path, total_frames, fps)
        except Exception as e:
            logger.error("视频加载失败: %s, 错误: %s", video_path, e, exc_info=True)
            self._video_cap = None

    def _release_video(self):
        """释放视频资源"""
        if self._video_cap is not None:
            try:
                self._video_cap.release()
            except Exception as e:
                logger.error("视频释放失败: %s", e)
            self._video_cap = None
            logger.info("视频资源已释放")

    def _update_video_frame(self):
        """定时器回调：读取下一帧并更新显示"""
        if self._video_cap is None:
            return
        try:
            ret, frame = self._video_cap.read()
            if not ret:
                # 视频播放完毕，从头循环
                self._video_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self._video_cap.read()
                if not ret:
                    logger.warning("视频循环读取失败")
                    return
            # 记录首帧日志（仅第一次）
            if not hasattr(self, '_video_first_frame_logged'):
                self._video_first_frame_logged = True
                logger.info("视频首帧已读取, 尺寸=%dx%d", frame.shape[1], frame.shape[0])
            # BGR → RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self._process_frame_rgb(frame_rgb)
        except Exception as e:
            logger.error("视频帧更新失败: %s", e, exc_info=True)

    def _process_frame_rgb(self, frame_rgb):
        """处理 RGB 帧：反色合成或直接合成视频帧+时间文字"""
        if self.use_pixel_invert:
            # 反色模式：缩放至窗口尺寸，更新 scaled_bg_array 供合成
            size = self.size()
            dpr = self.devicePixelRatioF()
            win_w = int(size.width() * dpr)
            win_h = int(size.height() * dpr)
            h, w = frame_rgb.shape[:2]
            if w != win_w or h != win_h:
                pil_img = Image.fromarray(frame_rgb).resize((win_w, win_h), Image.Resampling.LANCZOS)
                self.scaled_bg_array = np.array(pil_img)
            else:
                self.scaled_bg_array = frame_rgb.copy()
            # 强制刷新合成显示
            self._last_time_str = ""
            self.update_time()
        else:
            # 非反色模式：保存当前帧，合成到 time_label
            self._current_video_frame = frame_rgb.copy()
            # 用当前时间文字立即合成显示
            now = datetime.now()
            time_str = now.strftime("%H:%M:%S")
            self._composite_video_frame(time_str)
            self._last_time_str = time_str

    def _composite_video_frame(self, time_str):
        """将当前视频帧和时间文字合成到一张图，显示在 time_label 上"""
        frame = self._current_video_frame
        if frame is None:
            return
        try:
            h, w = frame.shape[:2]
            # 缩放至窗口尺寸
            win_size = self.size()
            if w != win_size.width() or h != win_size.height():
                pil_img = Image.fromarray(frame).resize(
                    (win_size.width(), win_size.height()), Image.Resampling.LANCZOS)
                scaled = np.array(pil_img)
            else:
                scaled = frame
            # 转为 QPixmap
            sh, sw = scaled.shape[:2]
            qimage = QImage(scaled.tobytes(), sw, sh, sw * 3, QImage.Format_RGB888)
            bg = QPixmap.fromImage(qimage)
            if bg.isNull():
                return
            # 绘制合成图
            result = QPixmap(bg.size())
            result.fill(Qt.transparent)
            painter = QPainter(result)
            painter.drawPixmap(0, 0, bg)
            # 半透明文字背景
            font = QFont("Microsoft YaHei", int(get_cfg("font_size")), QFont.Bold)
            painter.setFont(font)
            fm = painter.fontMetrics()
            text_rect = fm.boundingRect(result.rect(), Qt.AlignCenter, time_str)
            text_rect = text_rect.adjusted(-20, -10, 20, 10)
            painter.setBrush(QColor(0, 0, 0, 128))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(text_rect, 20, 20)
            # 白色文字
            painter.setPen(Qt.white)
            painter.drawText(result.rect(), Qt.AlignCenter, time_str)
            painter.end()
            self.time_label.setPixmap(result)
        except Exception as e:
            logger.error("视频帧合成失败: %s", e, exc_info=True)

    def _switch_to_next_image(self):
        if not self.image_files:
            return
        order = get_cfg("image_switch_order")
        if order == "random":
            self.current_image_index = random.randrange(len(self.image_files))
        else:
            self.current_image_index = (self.current_image_index + 1) % len(self.image_files)
        self.current_image_path = self.image_files[self.current_image_index]
        logger.info("切换到下一张图片 [%d/%d]: %s", self.current_image_index + 1,
                     len(self.image_files), self.current_image_path)
        # 切换图片后立即强制更新显示
        self._last_time_str = ""   # 迫使下次刷新
        if self.use_pixel_invert:
            self._load_and_scale_background()
            self.update_time()
        else:
            self.refresh_style()
            self.update_time()

    def _update_composited(self, time_str):
        if not self.use_pixel_invert or self.scaled_bg_array is None:
            self.composited_pixmap = None
            return
        try:
            font = self._pil_font
            dummy_img = Image.new("RGB", (1, 1))
            draw_dummy = ImageDraw.Draw(dummy_img)
            bbox = draw_dummy.textbbox((0, 0), time_str, font=font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]

            bg_h, bg_w = self.scaled_bg_array.shape[:2]
            x = (bg_w - text_w) // 2
            y = (bg_h - text_h) // 2

            composited = self.scaled_bg_array.copy()
            mask_canvas = Image.new("L", (bg_w, bg_h), 0)
            draw = ImageDraw.Draw(mask_canvas)
            draw.text((x, y), time_str, fill=255, font=font)
            # 使用平滑混合代替硬阈值，保留字体的抗锯齿信息
            mask_f = np.array(mask_canvas, dtype=np.float32) / 255.0
            composited_f = composited.astype(np.float32)
            inverted_f = 255.0 - composited_f
            # 逐通道混合：像素值 = 原值 * (1 - mask) + 反色值 * mask
            blended = composited_f * (1.0 - mask_f[:, :, np.newaxis]) + inverted_f * mask_f[:, :, np.newaxis]
            composited = blended.astype(np.uint8)

            qimage = QImage(composited.data, bg_w, bg_h, bg_w * 3, QImage.Format_RGB888)
            self.composited_pixmap = QPixmap.fromImage(qimage.copy())
        except Exception as e:
            logger.error("像素反色合成失败: %s", e, exc_info=True)
            # 后备：生成简单的黑底白字图像
            self.composited_pixmap = self._generate_fallback_pixmap(time_str)

    def _generate_fallback_pixmap(self, time_str):
        try:
            size = self.size()
            dpr = self.devicePixelRatioF()
            width = int(size.width() * dpr)
            height = int(size.height() * dpr)
            img = Image.new("RGB", (width, height), (0, 0, 0))
            draw = ImageDraw.Draw(img)
            font = self._pil_font or ImageFont.load_default()
            bbox = draw.textbbox((0, 0), time_str, font=font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
            x = (width - text_w) // 2
            y = (height - text_h) // 2
            draw.text((x, y), time_str, fill=(255, 255, 255), font=font)
            arr = np.array(img)
            qimage = QImage(arr.data, width, height, width * 3, QImage.Format_RGB888)
            return QPixmap.fromImage(qimage.copy())
        except Exception as e:
            logger.error("后备图像生成失败: %s", e, exc_info=True)
            return None

    def paintEvent(self, event: QPaintEvent):
        # 仅当使用逐像素反色时，由 paintEvent 绘制合成图
        if self.use_pixel_invert and self.composited_pixmap:
            painter = QPainter(self)
            painter.drawPixmap(self.rect(), self.composited_pixmap)
        else:
            super().paintEvent(event)

    def showEvent(self, event):
        self.refresh_style()  # 先刷新样式，确保 use_pixel_invert 正确设置
        self._last_time_str = ""   # 强制刷新
        self.update_time()
        self.shown_signal.emit()
        super().showEvent(event)
        logger.info("屏保窗口已显示")
        # 视频背景的加载和首帧读取放在 super().showEvent 之后，确保窗口已可见
        if self._bg_type == "video":
            self._load_video()
            if self._video_cap is not None:
                fps = int(get_cfg("video_fps"))
                interval = max(16, 1000 // fps)  # 最小 16ms ≈ 60fps
                self.video_timer.start(interval)
                logger.info("视频定时器已启动, 帧率=%dFPS, 实际间隔=%dms", fps, interval)
                # 延迟读取第一帧，确保窗口已完全显示
                QTimer.singleShot(0, self._update_video_frame)
            else:
                logger.error("视频加载失败，无法播放")
        elif config["SETTING"].getboolean("use_image_background", False):
            self._load_image_list()
            interval = int(get_cfg("image_switch_interval")) * 1000
            if self.image_files and interval > 0:
                self.image_timer.start(interval)

    def hideEvent(self, event):
        self.image_timer.stop()
        self.video_timer.stop()
        self._release_video()
        self._current_video_frame = None
        self.time_label.clear()
        self.reset_signal.emit()
        super().hideEvent(event)
        logger.info("屏保窗口已隐藏")

    def keyPressEvent(self, e):
        self.hide()

    def mousePressEvent(self, e):
        self.hide()

    def mouseMoveEvent(self, e):
        self.hide()

# ====================== 系统托盘 ======================
class TrayIcon(QSystemTrayIcon):
    settings_dialog = None

    def __init__(self, saver):
        super().__init__()
        self.saver = saver
        pix = QPixmap(32, 32)
        pix.fill(Qt.darkBlue)
        self.setIcon(QIcon(pix))
        self.setToolTip("SimpleScreenSaver")
        menu = QMenu()
        menu.addAction("设置").triggered.connect(self.show_settings)
        menu.addAction("退出").triggered.connect(QApplication.quit)
        self.setContextMenu(menu)
        self.activated.connect(self.click_event)

    def show_settings(self):
        self.saver.hide()
        if TrayIcon.settings_dialog is not None:
            try:
                TrayIcon.settings_dialog.reject()
            except Exception:
                pass
        # 设置窗口打开期间，阻止工作线程触发屏保（saver_visible = True）
        self.saver.shown_signal.emit()
        dlg = SettingsDialog()
        TrayIcon.settings_dialog = dlg
        logger.info("打开设置窗口")
        dlg.exec_()
        TrayIcon.settings_dialog = None
        # 设置窗口关闭后，重置空闲计时并恢复屏保检测
        self.saver.reset_signal.emit()
        logger.info("设置窗口已关闭")

    def click_event(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            if TrayIcon.settings_dialog is not None:
                TrayIcon.settings_dialog.raise_()
                TrayIcon.settings_dialog.activateWindow()
                return  # 设置窗口已打开，双击将其激活到前台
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
        self.force_reset = False
        self.saver_visible = False  # 线程安全标志，替代直接访问 GUI 对象
        self._stale_show_sig = False  # 标记过期的 show_sig 信号

    def _get_screen_diff_ratio(self, pool_size=(200, 200)):
        try:
            img = pyautogui.screenshot()
            if img.size[0] > pool_size[0] or img.size[1] > pool_size[1]:
                img = img.resize(pool_size, Image.Resampling.LANCZOS)
            if self.last_screenshot is None:
                self.last_screenshot = img
                return 0.0
            # 确保前后截图尺寸一致，避免因分辨率变化导致比较异常
            if img.size != self.last_screenshot.size:
                logger.warning("屏幕分辨率发生变化，重置截图基准 (old=%s, new=%s)",
                               self.last_screenshot.size, img.size)
                self.last_screenshot = img
                return 0.0
            arr1 = np.array(self.last_screenshot)
            arr2 = np.array(img)
            diff = np.mean(arr1 != arr2)
            self.last_screenshot = img
            return float(diff)
        except Exception as e:
            logger.error("屏幕变化检测异常: %s", e, exc_info=True)
            return 1.0

    def loop(self):
        while self.run_flag:
            # 循环开始时检查 force_reset
            if self.force_reset:
                self.last_active = time.time()
                self.force_reset = False
            try:
                idle_t = int(get_cfg("idle_time"))
                interval = int(get_cfg("check_interval"))
                change_threshold = float(get_cfg("screen_change_rate"))
                use_mouse_move = config["SETTING"].getboolean("monitor_mouse_move", True)
                use_sysinput = config["SETTING"].getboolean("monitor_system_input", True) and sys.platform.startswith("win")

                # 可中断的睡眠：每0.5秒检查一次 run_flag，确保线程能及时退出
                for _ in range(int(interval * 2)):
                    if not self.run_flag:
                        return
                    time.sleep(0.5)

                # 睡眠后再次检查 force_reset，避免睡眠期间被设置但未处理
                # 如果用户在睡眠期间隐藏了屏保，force_reset 会被设为 True
                if self.force_reset:
                    self.last_active = time.time()
                    self.force_reset = False
                    logger.debug("睡眠后检测到 force_reset，已重置 last_active")

                if use_sysinput:
                    sys_idle = get_idle_time_windows()
                    if sys_idle < idle_t:
                        self.last_active = time.time()

                if use_mouse_move:
                    now_mouse = pyautogui.position()
                    if now_mouse != self.last_mouse:
                        self.last_active = time.time()
                    self.last_mouse = now_mouse

                if time.time() - self.last_active >= idle_t * 0.7:
                    diff = self._get_screen_diff_ratio()
                    if diff > change_threshold:
                        self.last_active = time.time()

                if time.time() - self.last_active >= idle_t:
                    if not self.saver_visible:  # 使用线程安全标志，而非直接访问 GUI
                        # 清除过期标记，表示这是全新的合法信号
                        self._stale_show_sig = False
                        logger.info("检测到空闲超时，启动屏保")
                        self.show_sig.emit()
            except Exception as e:
                logger.error("监控线程发生异常: %s", e, exc_info=True)
                continue

# ====================== 主函数 ======================
def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        QMessageBox.critical(None, "错误", "系统托盘不可用")
        return

    saver = ScreenSaverWindow()
    saver.hide()
    tray = TrayIcon(saver)
    tray.show()

    work = MonitorWork(saver)
    thread = QThread()
    work.moveToThread(thread)

    def show_saver():
        if work._stale_show_sig:
            logger.debug("忽略过期的屏保启动信号")
            return
        if TrayIcon.settings_dialog is not None:
            logger.debug("设置窗口已打开，跳过屏保显示")
            return
        saver.update_time()
        saver.showFullScreen()

    work.show_sig.connect(show_saver)
    # 使用 DirectConnection 确保属性更新在主线程立即执行
    # 工作线程运行的是自定义 while 循环，没有 Qt 事件循环，QueuedConnection 无法生效
    saver.shown_signal.connect(lambda: setattr(work, 'saver_visible', True), Qt.DirectConnection)
    saver.reset_signal.connect(lambda: setattr(work, 'force_reset', True), Qt.DirectConnection)
    saver.reset_signal.connect(lambda: setattr(work, 'saver_visible', False), Qt.DirectConnection)
    saver.reset_signal.connect(lambda: setattr(work, '_stale_show_sig', True), Qt.DirectConnection)

    thread.started.connect(work.loop)

    def cleanup():
        logger.info("程序退出，正在停止监控线程...")
        work.run_flag = False
        thread.quit()
        if not thread.wait(5000):  # 可中断睡眠下最多0.5s即可退出，给5s安全余量
            logger.warning("监控线程未能在5秒内退出，将强制终止")
        logger.info("监控线程已停止")

    app.aboutToQuit.connect(cleanup)
    thread.start()
    logger.info("监控线程已启动")
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()