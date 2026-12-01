import sys
import time
import configparser
import ctypes
import os
import random
import hashlib
from datetime import datetime
import cv2
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QLabel, QSystemTrayIcon,
    QMenu, QMessageBox, QDialog, QTabWidget, QWidget,
    QFormLayout, QVBoxLayout, QPushButton, QColorDialog,
    QSpinBox, QDoubleSpinBox, QCheckBox, QTextBrowser,
    QComboBox, QFileDialog, QLineEdit
)
from PyQt5.QtCore import Qt, QTimer, QObject, pyqtSignal, QThread, QRect
from PyQt5.QtGui import (
    QFont, QIcon, QPixmap, QColor, QPainter, QImage, QPaintEvent,
    QFontMetrics, QGuiApplication
)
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
    "invert_mode": "xor",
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
        self.chk_pixel_invert = QCheckBox("逐像素反色文字（背景图上取反）")
        self.chk_pixel_invert.setChecked(config["SETTING"].getboolean("pixel_invert", False))
        self.chk_pixel_invert.toggled.connect(self._on_pixel_invert_toggled)
        layout.addRow(self.chk_pixel_invert)
        self.combo_invert_mode = QComboBox()
        self.combo_invert_mode.addItems([
            "XOR 硬反色（Windows 鼠标指针式）",
            "覆盖率混合（柔和抗锯齿）",
        ])
        self.combo_invert_mode.setCurrentIndex(0 if get_cfg("invert_mode") != "blend" else 1)
        layout.addRow("反色算法：", self.combo_invert_mode)

        self._on_invert_toggled(self.chk_invert.isChecked())
        self._on_image_enabled(self.chk_use_image.isChecked())
        self._on_video_enabled(self.chk_use_video.isChecked())
        self._update_invert_mode_enabled()
        btn_save = QPushButton("保存外观")
        btn_save.clicked.connect(self.save_config)
        layout.addRow(btn_save)
        w.setLayout(layout)
        return w

    def _on_invert_toggled(self, checked):
        self._update_text_color_btn()

    def _on_pixel_invert_toggled(self, checked):
        self._update_text_color_btn()
        self._update_invert_mode_enabled()

    def _update_invert_mode_enabled(self):
        """反色算法下拉框仅在启用逐像素反色时可用"""
        self.combo_invert_mode.setEnabled(self.chk_pixel_invert.isChecked())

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
        # 逐像素反色需要读取背景像素，纯色背景用不到，因此只在有图片/视频背景时可用
        self.chk_pixel_invert.setEnabled(has_bg)
        self._update_invert_mode_enabled()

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
        config["SETTING"]["invert_mode"] = (
            "xor" if self.combo_invert_mode.currentIndex() == 0 else "blend"
        )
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
FONT_FAMILY = "Microsoft YaHei"
FONT_PATH = "C:/Windows/Fonts/msyh.ttc"


class ScreenSaverWindow(QMainWindow):
    reset_signal = pyqtSignal()
    shown_signal = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.time_label = QLabel()
        self.image_files = []
        self.current_image_path = None
        self.current_image_index = -1
        self.use_pixel_invert = False
        self.use_self_paint = False       # True = 由 paintEvent 自己绘制背景
        self.invert_mode = "xor"
        # 反色渲染缓存
        self._scaled_bg = None            # 屏幕物理尺寸的背景 ndarray
        self._canvas = np.empty((1, 1, 3), dtype=np.uint8)  # 复用的合成画布
        self._composited_image = None     # 直接引用 _canvas 内存的 QImage
        self._mask_array = None           # 当前文字蒙版 (uint8)
        self._mask_bbox = (0, 0, 0, 0)    # 蒙版在屏幕上的 ROI
        self._mask_key = None
        self._pil_font = None
        self._cached_pil_font_size = -1   # 缓存字体尺寸，避免重复加载
        self._last_time_str = ""          # 上次绘制的时间字符串，用于缓存优化
        # 视频背景相关
        self._bg_type = "image"           # image / video / none
        self._video_cap = None            # cv2.VideoCapture 实例
        self._video_start_time = None     # 视频播放起点（按墙钟推进）
        self._current_video_frame = None  # 当前视频帧 (numpy array, RGB)
        self._video_first_frame_logged = False
        self._video_bg_pixmap = None
        self._video_bg_size = None
        self._video_overlay_pixmap = None
        self._video_overlay_key = None
        self.init_ui()
        # 高频率刷新定时器（200ms），保证显示与系统时间同步
        self.clock_timer = QTimer()
        self.clock_timer.timeout.connect(self.update_time)
        self.clock_timer.start(200)
        self.image_timer = QTimer()
        self.image_timer.timeout.connect(self._switch_to_next_image)
        self.video_timer = QTimer()
        # 精确定时器：默认的 CoarseTimer 在 Windows 上精度约 5%（33ms 会拖到 35~40ms），
        # 是视频帧率上不去的直接原因之一。
        self.video_timer.setTimerType(Qt.PreciseTimer)
        self.video_timer.timeout.connect(self._update_video_frame)

    def init_ui(self):
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.time_label.setAlignment(Qt.AlignCenter)
        self.setCentralWidget(self.time_label)
        self.refresh_style()

    # ====================== 字体 / 渲染辅助 ======================
    def _surface_size(self):
        """返回窗口的物理像素尺寸（高分屏下比 size() 更大）。

        Windows 高 DPI 下 Qt 会把逻辑尺寸放大：例如物理 2560x1440 在 150% 缩放时
        逻辑尺寸会变成 3840x2160。之前代码用 size()*devicePixelRatioF() 去算画布，
        在缩放比例不是整数时（1.25/1.5）会算出一个远大于真实屏幕的画布，
        于是每一帧都要对 800 万像素做一次 float 混合——这就是视频卡顿的根因。
        这里直接查询屏幕的物理像素，保证画布与屏幕 1:1。
        """
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.geometry()
            if geo.width() > 0 and geo.height() > 0:
                return geo.width(), geo.height()
        size = self.size()
        dpr = self.devicePixelRatioF()
        return max(1, int(size.width() * dpr)), max(1, int(size.height() * dpr))

    def _qt_font(self):
        """屏保使用的 Qt 字体。

        注意：QFont 的第二个参数是“磅值(pt)”而不是像素。之前传的是
        font_size=120，在 144 DPI 下会被换算成约 230px，比 PIL 反色模式
        （120px）大了近一倍，所以两种模式的文字大小一直对不上。
        这里统一按像素设置，让所有模式字号一致。
        """
        font = QFont(FONT_FAMILY)
        font.setPixelSize(max(8, int(get_cfg("font_size"))))
        font.setBold(True)
        return font

    def _pil_font_for(self, size):
        """按需要的像素尺寸加载 PIL 字体（仅在尺寸变化时真正读取磁盘）。"""
        if self._pil_font is not None and size == self._cached_pil_font_size:
            return self._pil_font
        self._cached_pil_font_size = size
        try:
            if os.path.exists(FONT_PATH):
                self._pil_font = ImageFont.truetype(FONT_PATH, size)
                logger.info("PIL 字体已加载: %s, 尺寸=%d", FONT_PATH, size)
                return self._pil_font
            logger.warning("字体文件不存在: %s，使用默认字体", FONT_PATH)
        except Exception as e:
            logger.warning("PIL 字体加载失败: %s，使用默认字体", e)
        self._pil_font = ImageFont.load_default()
        return self._pil_font

    def _build_invert_mask(self, time_str):
        """生成文字反色蒙版，返回 (蒙版 uint8 [h,w], bbox)。

        蒙版只在“字号/文字/画布尺寸”变化时重建（每秒一次），
        不在每帧视频里重算，避免每帧都做一次全屏文字栅格化。
        """
        surf_w, surf_h = self._surface_size()
        key = (time_str, surf_w, surf_h, int(get_cfg("font_size")))
        if self._mask_key == key and self._mask_array is not None:
            return self._mask_array, self._mask_bbox

        font = self._pil_font_for(int(get_cfg("font_size")))
        canvas = Image.new("L", (surf_w, surf_h), 0)
        draw = ImageDraw.Draw(canvas)
        bbox = draw.textbbox((0, 0), time_str, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        x = (surf_w - text_w) // 2 - bbox[0]
        y = (surf_h - text_h) // 2 - bbox[1]
        draw.text((x, y), time_str, fill=255, font=font)

        # 只保留文字实际占据的矩形，后续所有混合都在这块 ROI 上进行
        pad = 2
        x0 = max(0, (surf_w - text_w) // 2 - pad)
        y0 = max(0, (surf_h - text_h) // 2 - pad)
        x1 = min(surf_w, (surf_w + text_w) // 2 + pad)
        y1 = min(surf_h, (surf_h + text_h) // 2 + pad)
        roi = canvas.crop((x0, y0, x1, y1))

        self._mask_array = np.array(roi, dtype=np.uint8)
        self._mask_bbox = (x0, y0, x1, y1)
        self._mask_key = key
        return self._mask_array, self._mask_bbox

    def _paint_time_text(self, painter, time_str, rect):
        """在给定 painter 上用 Qt 绘制时间文字（供非 PIL 路径复用）。"""
        font = self._qt_font()
        painter.setFont(font)
        fm = QFontMetrics(font)
        text_rect = fm.boundingRect(rect, Qt.AlignCenter, time_str)
        text_rect = text_rect.adjusted(-20, -10, 20, 10)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 128))
        painter.drawRoundedRect(text_rect, 20, 20)
        painter.setPen(Qt.white)
        painter.drawText(rect, Qt.AlignCenter, time_str)

    # ====================== 背景准备 ======================
    def refresh_style(self):
        self._bg_type = get_cfg("bg_type")
        has_picture_bg = (
            self._bg_type == "video"
            or config["SETTING"].getboolean("use_image_background", False)
        )
        # 逐像素反色：启发式混合需要能够读取到背景像素，所以只对
        # 图片/视频这种"有真实像素背景"的情况生效；纯色背景用 invert_color 即可。
        self.use_pixel_invert = (
            has_picture_bg and config["SETTING"].getboolean("pixel_invert", False)
        )
        self.invert_mode = (get_cfg("invert_mode") or "xor").strip().lower()
        if self.invert_mode not in ("xor", "blend"):
            self.invert_mode = "xor"

        # 有真实像素背景（图片/视频）时一律走"自己画"的路径（paintEvent 直绘合成图）。
        # 早期版本用透明窗口 + 带 alpha 的 QLabel 叠加文字，在 4K 下 Windows 会退化成
        # 分层窗口逐像素合成：实测每帧 paint 卡住合成器，重绘率被压到 1 次/秒，
        # 表现就是"视频不动/黑屏"。改成不透明窗口 + 自己绘制后不再有该瓶颈，
        # 顺带让图片与视频模式共用同一套字号和文字底板，样式保持一致。
        self.use_self_paint = has_picture_bg

        if self.use_self_paint:
            self.time_label.hide()
            # 不透明背景，避免 Qt/Windows 走透明窗口的慢速合成路径
            self.setStyleSheet("background-color: black;")
        else:
            self.time_label.show()
            bg_color = QColor(get_cfg("bg_color"))
            self.setStyleSheet(f"background-color: {bg_color.name()};")
            if config["SETTING"].getboolean("invert_color", False):
                text_color = QColor(255 - bg_color.red(), 255 - bg_color.green(),
                                    255 - bg_color.blue())
            else:
                text_color = QColor(get_cfg("text_color"))
            self.time_label.setStyleSheet(
                f"color: {text_color.name()}; background-color: transparent;")
            self.time_label.setFont(self._qt_font())

        # 字体/反色设置变化后文字蒙版失效；背景数组仍可复用，不用重新解码图片
        self._mask_key = None
        self._video_overlay_pixmap = None
        self._video_overlay_key = None
        # 图片背景在窗口显示后才会被加载；若此刻已有图片目录，直接重建缩放背景
        need_img_bg = (
            self.use_self_paint
            and not self.use_pixel_invert
            and config["SETTING"].getboolean("use_image_background", False)
        )
        if need_img_bg:
            if self._scaled_bg is None and self.current_image_path:
                self._load_and_scale_background()
        elif not self.use_pixel_invert:
            self._scaled_bg = None

    def update_time(self):
        """刷新显示（被高频定时器触发），仅在秒变化时更新文本/合成图"""
        if not self.isVisible():
            return
        now = datetime.now()
        time_str = now.strftime("%H:%M:%S")
        if time_str == self._last_time_str:
            return   # 同一秒内，无需更新
        self._last_time_str = time_str
        self._render(time_str)

    def _render(self, time_str):
        if self.use_pixel_invert:
            self._render_pixel_invert(time_str)
        elif self._bg_type == "video":
            self._render_video_overlay(time_str)
        elif self.use_self_paint:
            # 图片背景（非反色）：背景图 + 文字也都由 paintEvent 直绘
            self._render_image_background()
        else:
            self.time_label.setText(time_str)
        self.update()

    def _render_image_background(self):
        """图片背景（非反色）：把缩放好的背景图交给 paintEvent 绘制。

        文字由 paintEvent 叠加，不再每帧/每秒重建整屏内容。
        """
        if self._scaled_bg is None:
            if self.current_image_path:
                self._load_and_scale_background()
            if self._scaled_bg is None:
                return
        surf_w, surf_h = self._surface_size()
        self._ensure_canvas(surf_w, surf_h)
        np.copyto(self._canvas, self._scaled_bg)
        self._composited_image = QImage(
            self._canvas.data, surf_w, surf_h, surf_w * 3, QImage.Format_RGB888)

    def _load_image_list(self):
        folder = get_cfg("image_folder")
        if not folder or not os.path.isdir(folder):
            self.image_files = []
            self.current_image_path = None
            self._scaled_bg = None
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
            self._scaled_bg = None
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
        """加载当前图片，并直接缩放到屏幕物理尺寸（一次）。"""
        if not self.current_image_path:
            self._scaled_bg = None
            return
        try:
            surf_w, surf_h = self._surface_size()
            pil_img = Image.open(self.current_image_path).convert("RGB")
            pil_img = pil_img.resize((surf_w, surf_h), Image.Resampling.LANCZOS)
            self._scaled_bg = np.array(pil_img)
            logger.info("背景图片已加载并缩放: %s -> %dx%d",
                        self.current_image_path, surf_w, surf_h)
        except Exception as e:
            logger.error("背景图片加载失败: %s, 错误: %s", self.current_image_path, e, exc_info=True)
            self._scaled_bg = None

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
        """定时器回调：按“墙钟时间”读取应该显示的帧。

        QTimer 每次触发都会叠加渲染耗时（interval + work），30FPS 视频实际
        只能跑到 20FPS 左右。这里改为记录播放起点，用经过的时间推算目标帧号，
        渲染慢时自动跳帧，保证整段视频的播放速度与原始时长一致。
        """
        if self._video_cap is None:
            return
        try:
            total = int(self._video_cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
            src_fps = self._video_cap.get(cv2.CAP_PROP_FPS) or 25.0
            now = time.perf_counter()
            if self._video_start_time is None:
                self._video_start_time = now
            elapsed = now - self._video_start_time

            ret, frame = False, None
            if total > 0 and src_fps > 0:
                target = int(elapsed * src_fps) % total
                pos = int(self._video_cap.get(cv2.CAP_PROP_POS_FRAMES))
                # 只有落后较多（>2 帧）时才跳转，避免无谓的定位开销
                if target < pos or target - pos > 2:
                    self._video_cap.set(cv2.CAP_PROP_POS_FRAMES, target)
                ret, frame = self._video_cap.read()
                if not ret:
                    # 定位失败时退回顺序播放
                    self._video_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    self._video_start_time = now
                    ret, frame = self._video_cap.read()
            else:
                ret, frame = self._video_cap.read()
                if not ret:
                    self._video_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    self._video_start_time = now
                    ret, frame = self._video_cap.read()
            if not ret or frame is None:
                logger.warning("视频循环读取失败")
                return
            if not self._video_first_frame_logged:
                self._video_first_frame_logged = True
                logger.info("视频首帧已读取, 尺寸=%dx%d", frame.shape[1], frame.shape[0])
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self._process_frame_rgb(frame_rgb)
        except Exception as e:
            logger.error("视频帧更新失败: %s", e, exc_info=True)

    def _process_frame_rgb(self, frame_rgb):
        """收到新的视频帧。反色模式下直接重绘，否则把帧画到背景层。"""
        self._current_video_frame = frame_rgb
        now = datetime.now()
        time_str = now.strftime("%H:%M:%S")
        if self.use_pixel_invert:
            # 每帧都重绘，不能受"同一秒内跳过"的判断限制
            self._last_time_str = time_str
            self._render(time_str)
        else:
            # 非反色：文字层按秒缓存，每帧只重画视频背景 + 叠加缓存文字层
            self._last_time_str = time_str
            self._render_video_overlay(time_str)

    # ====================== 渲染实现 ======================
    def _render_video_overlay(self, time_str):
        """非反色视频模式：视频帧铺满窗口，时间文字叠在半透明底板上。

        文字不预先烤进一张 4K 的 ARGB 大图——那样每帧都要混合 830 万像素的
        透明层，实测会把重绘率拖到个位数。改为在 paintEvent 里直接绘制
        一个小矩形底板 + 文字，开销只与文字面积有关。
        """
        if self._current_video_frame is None:
            return
        self._compose_video_and_overlay()
        self.update()

    def _compose_video_and_overlay(self):
        """视频帧用 OpenCV 缩放到预分配画布，再由 paintEvent 绘制。

        实测 Qt 的缩放绘制（setWindow/setViewport）在 4K 下要 22~45ms，
        而 cv2.resize 只要 2~3ms，所以这里走 OpenCV，并用 QImage 直接引用
        画布内存，避免每帧再拷贝一份 24MB 的全屏数据。
        """
        surf_w, surf_h = self._surface_size()
        src = self._current_video_frame
        sh, sw = src.shape[:2]
        if (sw, sh) != (surf_w, surf_h):
            # 必须先把画布分配成目标尺寸：cv2.resize 的 dst 尺寸不匹配时会
            # 重新分配并让 dst 指向新数组，而 QImage 仍引用旧内存 -> 越界读取
            self._ensure_canvas(surf_w, surf_h)
            cv2.resize(src, (surf_w, surf_h), dst=self._canvas,
                       interpolation=cv2.INTER_LINEAR)
            bg = self._canvas
        else:
            bg = src
        self._composited_image = QImage(
            bg.data, surf_w, surf_h, surf_w * 3, QImage.Format_RGB888)
        return self._composited_image

    def _ensure_canvas(self, surf_w, surf_h):
        """保证复用的合成画布正好是 surf_w x surf_h（RGB888 连续内存）。"""
        c = self._canvas
        if (c is None or c.shape[0] != surf_h or c.shape[1] != surf_w
                or c.shape[2] != 3 or c.dtype != np.uint8 or not c.flags["C_CONTIGUOUS"]):
            self._canvas = np.empty((surf_h, surf_w, 3), dtype=np.uint8)

    def _render_pixel_invert(self, time_str):
        """逐像素反色渲染。

        xor   ：Windows 鼠标指针式反色——画面 XOR 0xFFFFFF，
                纯白背景会变成纯黑、黑色会变成白色，与系统光标取反一致；
        blend ：按字形覆盖率线性混合（抗锯齿更柔和的旧效果）。
        """
        surf_w, surf_h = self._surface_size()

        # 1) 准备背景画布（屏幕物理尺寸）。视频帧用 cv2 直接缩放写入预分配画布，
        #    省掉“每帧新建一个 4K 数组 + 整帧拷贝”的 20ms 开销。
        if self._bg_type == "video":
            if self._current_video_frame is None:
                return
            src = self._current_video_frame
            sh, sw = src.shape[:2]
            if (sw, sh) != (surf_w, surf_h):
                self._ensure_canvas(surf_w, surf_h)
                cv2.resize(src, (surf_w, surf_h), dst=self._canvas,
                           interpolation=cv2.INTER_LINEAR)
                bg = self._canvas
            else:
                bg = src
        else:
            if self._scaled_bg is None:
                # 背景还没准备好（首次显示 / 刚切换设置）：按需加载一次
                if self.current_image_path:
                    self._load_and_scale_background()
                if self._scaled_bg is None:
                    return
            self._ensure_canvas(surf_w, surf_h)
            np.copyto(self._canvas, self._scaled_bg)
            bg = self._canvas

        # 2) 只在文字 ROI 上做反色（整屏 830 万像素里只有约 2% 需要处理）
        mask, (x0, y0, x1, y1) = self._build_invert_mask(time_str)
        if mask.size == 0:
            return
        roi = bg[y0:y1, x0:x1]

        if self.invert_mode == "xor":
            # 画面 XOR 0xFFFFFF：纯黑变纯白、纯白变纯黑，与 Windows
            # 鼠标指针的反色方式一致（等价于 Qt 的 CompositionMode_Difference
            # 配上白色作为源，只是这里对完全覆盖的像素做精确按位取反）。
            # 用 OpenCV 的 SIMD 实现而不是 numpy 布尔索引：
            # 实测同一块 ROI 上 31us vs 628us，结果逐像素完全一致。
            glyph_mask = (mask > 127).astype(np.uint8) * 255
            cv2.bitwise_not(roi, roi, mask=glyph_mask)
        else:
            # 覆盖率混合：保留字形边缘的抗锯齿过渡
            m = (mask.astype(np.float32) / 255.0)[:, :, np.newaxis]
            f = roi.astype(np.float32)
            roi[...] = (f * (1.0 - m) + (255.0 - f) * m).astype(np.uint8)

        # 3) 直接用画布内存构造 QImage，paintEvent 里再绘制
        self._composited_image = QImage(
            bg.data, surf_w, surf_h, surf_w * 3, QImage.Format_RGB888)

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
        self._mask_key = None
        if self.use_pixel_invert:
            self._load_and_scale_background()
            self._last_time_str = ""
            self.update_time()
        else:
            self.refresh_style()
            self._last_time_str = ""
            self.update_time()

    def paintEvent(self, event: QPaintEvent):
        # 反色模式与视频模式都由 paintEvent 直接绘制合成图：
        # 不经过 QLabel，也不会触发透明窗口的慢速合成路径。
        img = self._composited_image
        if self.use_self_paint and img is not None and not img.isNull():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, False)
            painter.drawImage(self.rect(), img)
            if not self.use_pixel_invert:
                # 文字直接画在这里：只有一个几十万像素的矩形底板 + 一行字，
                # 不再需要一张 4K 的透明蒙版去逐像素混合。
                painter.setRenderHint(QPainter.Antialiasing, True)
                self._paint_time_text(painter, self._last_time_str or
                                      datetime.now().strftime("%H:%M:%S"),
                                      self.rect())
            painter.end()
            return
        super().paintEvent(event)

    def resizeEvent(self, event):
        # 尺寸变化后画布相关缓存全部失效
        self._mask_key = None
        self._scaled_bg = None
        self._video_bg_pixmap = None
        self._video_overlay_pixmap = None
        self._video_bg_size = None
        self._video_overlay_key = None
        super().resizeEvent(event)

    def showEvent(self, event):
        self.refresh_style()  # 先刷新样式，确保 use_pixel_invert 正确设置
        self._last_time_str = ""   # 强制刷新
        self.shown_signal.emit()
        super().showEvent(event)
        logger.info("屏保窗口已显示")
        # 窗口显示后再准备背景资源
        if self._bg_type == "video":
            self._load_video()
            if self._video_cap is not None:
                # 按视频自带帧率播放，避免 30FPS 视频被 10FPS 定时器拖成慢动作
                src_fps = self._video_cap.get(cv2.CAP_PROP_FPS) or 0
                want_fps = int(get_cfg("video_fps"))
                fps = want_fps if want_fps > 0 else int(src_fps) or 25
                interval = max(16, int(round(1000.0 / fps)))
                self.video_timer.start(interval)
                logger.info("视频定时器已启动, 帧率=%dFPS(视频原生 %.1fFPS), 实际间隔=%dms",
                            fps, src_fps, interval)
                self._video_start_time = None
                QTimer.singleShot(0, self._update_video_frame)
            else:
                logger.error("视频加载失败，无法播放")
        elif config["SETTING"].getboolean("use_image_background", False):
            self._load_image_list()
            interval = int(get_cfg("image_switch_interval")) * 1000
            if self.image_files and interval > 0:
                self.image_timer.start(interval)
        self._last_time_str = ""
        self.update_time()

    def hideEvent(self, event):
        self.image_timer.stop()
        self.video_timer.stop()
        self._release_video()
        self._video_start_time = None
        self._current_video_frame = None
        self._video_bg_pixmap = None
        self._video_overlay_pixmap = None
        self._composited_image = None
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