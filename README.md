# SimpleScreenSaver

一个简单的桌面时钟屏保，在电脑空闲时自动全屏显示当前时间。  
支持鼠标移动、键盘/鼠标点击、屏幕变化检测，避免在播放视频或展示PPT时误弹屏保。

## 特性
- 🖥️ 全屏时钟，无边框置顶，按任意键或移动鼠标即退出
- 🎨 可自定义字体大小、文字颜色、背景颜色
- ⚙️ 灵活的检测策略：
  - 鼠标位移检测（默认）
  - 系统输入检测（键盘、鼠标点击，仅Windows，精确捕获任何操作）
  - 屏幕变化检测（全屏池化，极低CPU占用，防止视频播放时屏保弹出）
- 🔧 直观的选项卡设置界面
- 📌 系统托盘驻留，右键菜单快速设置或退出
- 🧪 纯Python实现，依赖精简，方便定制

## 安装依赖
```bash
pip install PyQt5 pyautogui numpy Pillow
```

## 运行
```bash
python main.py
```

程序启动后自动隐藏到系统托盘，双击托盘图标可立即显示屏保。

## 设置说明
- **空闲等待秒数**：无任何操作后多久弹出屏保（默认300秒）
- **检测间隔**：后台检查空闲状态的时间间隔，建议1~5秒
- **屏幕变化灵敏度**：0.01~1.0，值越小越灵敏（例如0.05表示屏幕5%像素变化即认为活跃）
- **启用系统输入检测**：勾选后使用Windows `GetLastInputInfo`，可捕获所有键盘和鼠标点击（推荐勾选）

## 打包为可执行文件
使用 PyInstaller 生成单个 exe：
```bash
pip install pyinstaller
pyinstaller --onefile --noconsole --name SimpleScreenSaver main.py
```
生成的 `dist/SimpleScreenSaver.exe` 可直接运行。

## GitHub Release 发布流程
1. 在项目根目录执行打包命令
2. 将 `dist/SimpleScreenSaver.exe` 上传到 GitHub Release
3. 也可添加压缩包供其他平台源码运行

## 开源协议
本项目采用 [MIT License](LICENSE)。

## 作者
- GitHub: [zfd0](https://github.com/zfd0)
- 欢迎 Star 和 Issue