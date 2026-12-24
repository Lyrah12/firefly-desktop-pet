# 流萤桌宠 · Firefly Desktop Pet

一款用 Python 和 PySide6 编写的 Windows 桌宠。流萤可以坐在任务栏上晃腿、追逐萤火虫、吃橡木蛋糕卷，也可以安静地陪你工作。内置 30 项动作、专注计时和喝水提醒。运行时可离线使用，无需 API 密钥。

![流萤挥手、拍照、转身和进食的动作预览](docs/screenshots/gestures-preview.png)

## 第一次启动

**已有单文件版 `Firefly.exe`** 的用户直接双击即可，无需安装 Python。请先从托盘退出旧版，避免同时运行两份桌宠。单文件版未做代码签名，请只运行来源可信的文件。

**从 GitHub 下载的源码不包含 EXE**。按下面三步运行，只有首次安装依赖需要联网。

1. 安装 [Python 3.10 或更高版本](https://www.python.org/downloads/windows/)（Windows 64 位），安装时勾选 **Add Python to PATH**。本项目在 Windows 11 x64、Python 3.14 下测试。
2. [下载源码 ZIP](https://github.com/Lyrah12/firefly-desktop-pet/archive/refs/heads/main.zip) 并解压。打开能看到 `start.cmd` 和 `requirements.txt` 的文件夹，在资源管理器地址栏输入 `powershell` 并回车。
3. 在弹出的 PowerShell 窗口依次执行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.cmd
```

以后只需双击 **`start.cmd`**。首次启动时，流萤会出现在主屏幕右下角。按住左键拖动她，松手后会记住位置。

## 怎么互动

| 操作 | 效果 |
| --- | --- |
| 单击头部 | 摸头。睡着时会叫醒她，进食时会出现爱心 |
| 站立时单击脸颊 | 鼓起脸颊。连戳三次再摸头，可以看到和好动作 |
| 双击角色 | 打开环形菜单，点击中心的 × 关闭 |
| 拖到屏幕底部松手 | 坐在任务栏边缘。拖走或选择「日常动作 → 站起来」即可离开 |
| 右键 → 陪她玩 | 喂蛋糕卷、戳脸、拍照、许愿等。拍照仅播放动画 |
| 右键 → 动作图鉴 | 选择动作预览，点击「在桌面上播放」即可体验全部动作 |
| 右键 → 位置与显示 | 调整大小、切换显示器、开关鼠标穿透 |
| 右键 → 安静模式 | 暂停自动换姿、视线跟随和对话气泡 |
| 右键 → 隐藏到托盘 / 退出 | 暂时隐藏或完全关闭桌宠 |

单击需要等待 Windows 判定是否为双击。如果连续戳脸总是打开环形菜单，可以改用「陪她玩 → 戳脸」。

![双击环形菜单](docs/screenshots/ring-preview.png)

![动作图鉴](docs/screenshots/gallery-preview.png)

## 陪伴设置

右键选择 **陪伴设置**，调整后点击 **保存设置**。

- **日常**可开关视线跟随、底部吸附、窗口跟随、随机移动、全屏隐藏和登录启动。窗口跟随默认关闭。开启后，把角色鞋底上方约 30～50 像素的位置对准普通窗口上沿，松手即可跟随。最大化、最小化或关闭目标窗口会解除跟随。
- **动作**可调陪伴强度、动作间隔、跑动距离、目标帧率和光点数量。待机约 12 FPS，睡眠约 6 FPS，隐藏到托盘后暂停动画。
- **记忆与提醒**可填写称呼、生日（月-日），设置喝水、活动提醒和专注时长。喝水和活动提醒设为 0 即关闭。右键「开始专注」启动计时，默认 25 分钟，再次点击可取消。

![动作参数设置](docs/screenshots/settings-1.png)

称呼、生日、初见日期、累计陪伴时间和偏好保存在本机当前用户的 `HKEY_CURRENT_USER\Software\FireflyPet\FireflyPet`，不会上传。陪伴时间按桌宠可见时长累计。达到 30、120、300 分钟后，掌心萤火、仰望流星和点火变身会依次加入随机动作。手动播放无需等待。

## 常见问题

**桌宠消失了，或点击没有反应？**
先查看任务栏右侧的隐藏图标。单击流萤图标恢复窗口，右键托盘图标，进入「位置与显示」关闭「鼠标穿透」。开启全屏隐藏后，退出全屏也会恢复显示。

**双击启动脚本后没有出现桌宠？**
确认已解压完整目录并执行首次安装命令。若找不到 `python`，可尝试 `py -3 -m venv .venv`。在项目目录运行以下命令可看到报错信息。

```powershell
.\.venv\Scripts\python.exe firefly_pet.py
```

**移动 EXE 后登录启动失效？**
登录启动按文件路径注册。请在新位置打开桌宠，关闭登录启动并保存，再重新勾选并保存。

## 测试和打包

在已安装运行依赖的项目根目录执行。测试使用临时配置，会短暂打开测试窗口并自动关闭。

```powershell
.\.venv\Scripts\python.exe firefly_pet.py --smoke-test
.\.venv\Scripts\python.exe -m unittest -v test_companion
```

如需生成可单独复制的 Windows 程序，先退出正在运行的旧版 EXE，再执行以下命令。输出为 `dist\Firefly.exe`，重新打包会覆盖同名文件。

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller==6.22.3
.\.venv\Scripts\python.exe package_app.py
```

## 素材说明

本项目为非官方同人作品。角色图集基于提供的参考图，使用 imagegen 生成。流萤及《崩坏：星穹铁道》相关权利归原权利人所有。项目未附带游戏音频。

[素材生成记录](docs/ASSETS.md) · [早期动作设计稿](docs/MOTION.md)
