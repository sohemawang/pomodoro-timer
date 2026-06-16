"""
🍅 番茄时钟 (Pomodoro Timer)

一个基于 Tkinter 的图形化番茄钟应用，帮助用户使用番茄工作法管理时间。
核心流程：专注工作 25 分钟 → 短休息 5 分钟，每完成 4 个番茄后进行一次长休息 15 分钟。

功能：
- 计时圆环可视化进度
- 开始/暂停/重置/跳过阶段
- 桌面通知（Windows Toast + PowerShell 回退）
- 任务栏闪烁提醒
- 键盘快捷键（空格=开始/暂停，R=重置，Esc=退出）
"""

import tkinter as tk           # GUI 库
from tkinter import messagebox # 对话框
import threading                # 后台线程（预留，当前未直接使用）
import time                     # 时间处理（预留）
import os                       # 操作系统接口（预留）
import sys                      # 系统接口（预留）

# ═══════════════════════════════════════════════════════════════
#  配置常量
# ═══════════════════════════════════════════════════════════════

# ── 颜色方案 (番茄红主题) ──
COLORS = {
    "bg": "#2B2B2B",        # 主背景 — 深灰黑
    "fg": "#F5F5F5",        # 主文字 — 近白
    "accent": "#FF6B6B",    # 强调色（番茄红）— 专注阶段使用
    "accent2": "#FF8E8E",   # 浅强调色
    "green": "#51CF66",     # 绿色 — 开始按钮 / 高进度 (>50%)
    "blue": "#5C7CFA",      # 蓝色 — 长休息模式
    "yellow": "#FFD43B",    # 黄色 — 暂停按钮 / 中进度 (25%-50%)
    "gray": "#495057",      # 深灰 — 非活跃元素
    "light_gray": "#ADB5BD", # 浅灰 — 次要文字
    "card": "#363636",      # 卡片背景
    "success": "#69DB7C",   # 成功绿
}

# ── 时间参数（单位：分钟） ──
WORK_MIN = 25               # 专注时长
SHORT_BREAK_MIN = 5         # 短休息时长
LONG_BREAK_MIN = 15         # 长休息时长
POMODOROS_BEFORE_LONG = 4   # 几次番茄后触发长休息

class PomodoroTimer:
    """番茄钟计时器主类

    管理三种状态循环：工作 → 短休息/长休息 → 工作 ...
    通过 tkinter 的 after() 方法实现秒级倒计时，避免阻塞主线程。
    """

    def __init__(self, root):
        """初始化计时器

        Args:
            root: tkinter.Tk 主窗口实例
        """
        self.root = root
        self.root.title("🍅 番茄时钟")
        self.root.configure(bg=COLORS["bg"])
        self.root.resizable(False, False)  # 固定窗口大小，禁止缩放

        # ── 窗口居中 ──
        win_w, win_h = 400, 520            # 窗口尺寸
        sw = root.winfo_screenwidth()       # 屏幕宽度
        sh = root.winfo_screenheight()      # 屏幕高度
        x = (sw - win_w) // 2
        y = (sh - win_h) // 2
        self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")  # 设置位置

        # ── 状态变量 ──
        self.state = "idle"          # 当前阶段: idle(空闲) / work(专注) / short_break(短休息) / long_break(长休息)
        self.seconds_left = WORK_MIN * 60   # 剩余秒数
        self.total_seconds = WORK_MIN * 60  # 阶段总秒数（用于计算进度百分比）
        self.pomodoro_count = 0             # 已完成的番茄数
        self.running = False                # 计时器是否正在运行
        self.timer_id = None                # after() 返回的定时器 ID，用于取消

        # ── 构建 UI ──
        self._build_ui()

        # ── 绑定窗口关闭事件 ──
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        """构建用户界面"""

        # ── 标题行 ──
        title_frame = tk.Frame(self.root, bg=COLORS["bg"])
        title_frame.pack(pady=(25, 5))
        tk.Label(title_frame, text="🍅 番茄时钟", font=("Segoe UI", 22, "bold"),
                 bg=COLORS["bg"], fg=COLORS["accent"]).pack()

        # ── 模式标签（显示当前阶段：准备开始 / 专注时间 / 短休息 / 长休息） ──
        self.mode_label = tk.Label(self.root, text="准备开始", font=("Segoe UI", 12),
                                   bg=COLORS["bg"], fg=COLORS["light_gray"])
        self.mode_label.pack(pady=(0, 10))

        # ── 计时器圆环 ──
        # 使用 Canvas 绘制圆形进度条，中心显示剩余时间
        self.canvas = tk.Canvas(self.root, width=260, height=260,
                                bg=COLORS["bg"], highlightthickness=0)
        self.canvas.pack()

        # 背景圆环（灰色底圈）
        self.canvas.create_oval(10, 10, 250, 250, outline=COLORS["gray"],
                                width=6, tags="bg_arc")
        # 进度弧（动态着色，从 12 点钟方向开始，顺时针递减）
        self.progress_arc = self.canvas.create_arc(
            10, 10, 250, 250, start=90, extent=360,
            outline="", fill="", width=6, style="arc", tags="arc"
        )
        # 中央时间文字
        self.time_text = self.canvas.create_text(
            130, 130, text="25:00", font=("Segoe UI", 48, "bold"),
            fill=COLORS["fg"], tags="time"
        )

        # ── 按钮行 ──
        # 三个控制按钮：开始/暂停、重置、跳过当前阶段
        btn_frame = tk.Frame(self.root, bg=COLORS["bg"])
        btn_frame.pack(pady=(15, 5))

        btn_style = {
            "font": ("Segoe UI", 11, "bold"),
            "bd": 0,            # 无边框
            "width": 8,
            "height": 1,
            "cursor": "hand2",  # 鼠标悬停时显示手型
        }

        # 开始/暂停按钮（功能复用：空闲时=开始，运行中=暂停，暂停中=继续）
        self.start_btn = tk.Button(btn_frame, text="▶ 开始", bg=COLORS["green"],
                                   fg="white", activebackground="#40C057",
                                   activeforeground="white",
                                   command=self.toggle_start, **btn_style)
        self.start_btn.grid(row=0, column=0, padx=5)

        # 重置按钮（回到空闲状态，清空计时）
        self.reset_btn = tk.Button(btn_frame, text="↺ 重置", bg=COLORS["gray"],
                                   fg="white", activebackground="#343A40",
                                   activeforeground="white",
                                   command=self.reset, **btn_style)
        self.reset_btn.grid(row=0, column=1, padx=5)

        # 跳过按钮（强制结束当前阶段，进入下一阶段）
        self.skip_btn = tk.Button(btn_frame, text="⏭ 跳过", bg=COLORS["yellow"],
                                  fg="#2B2B2B", activebackground="#FCC419",
                                   activeforeground="#2B2B2B",
                                   command=self.skip_phase, **btn_style)
        self.skip_btn.grid(row=0, column=2, padx=5)

        # ── 番茄计数显示 ──
        # 用 🍅 图标显示本轮进度（已完成的番茄/触发长休息所需的番茄数）
        self.count_frame = tk.Frame(self.root, bg=COLORS["bg"])
        self.count_frame.pack(pady=(10, 5))
        self.tomato_labels = []
        for i in range(POMODOROS_BEFORE_LONG):
            lbl = tk.Label(self.count_frame, text="🍅", font=("Segoe UI", 18),
                           bg=COLORS["bg"], fg=COLORS["gray"])
            lbl.pack(side=tk.LEFT, padx=3)
            self.tomato_labels.append(lbl)

        # 底部统计文字
        self.count_label = tk.Label(self.root, text="今日已完成: 0 个番茄",
                                    font=("Segoe UI", 10),
                                    bg=COLORS["bg"], fg=COLORS["light_gray"])
        self.count_label.pack(pady=(3, 10))

        # ── 键盘快捷键绑定 ──
        self.root.bind("<space>", lambda e: self.toggle_start())  # 空格 = 开始/暂停
        self.root.bind("<r>", lambda e: self.reset())             # R 键 = 重置
        self.root.bind("<Escape>", lambda e: self._on_close())    # Esc = 退出

        # 初始化显示
        self._update_display()

    # ═══════════════════════════════════════════════════════════════
    #  核心逻辑
    # ═══════════════════════════════════════════════════════════════

    def toggle_start(self):
        """切换开始/暂停状态

        根据当前状态决定行为：
        - idle（空闲）→ 开始一个专注阶段
        - running（运行中）→ 暂停
        - paused（已暂停）→ 继续
        """
        if self.state == "idle":
            self._start_work()
        elif self.running:
            self.pause()
        else:
            self.resume()

    def _start_work(self):
        """开始一个专注阶段

        将状态设为 work，重置倒计时，启动 tick 循环。
        """
        self.state = "work"
        self.seconds_left = WORK_MIN * 60
        self.total_seconds = WORK_MIN * 60
        self.running = True
        self.start_btn.config(text="⏸ 暂停", bg=COLORS["yellow"], fg="#2B2B2B")
        self.mode_label.config(text="💪 专注时间", fg=COLORS["accent"])
        self._tick()  # 启动递归定时器循环

    def pause(self):
        """暂停计时器

        取消 after 定时器，保留剩余时间，按钮变为"继续"。
        """
        if self.running:
            self.running = False
            if self.timer_id:
                self.root.after_cancel(self.timer_id)  # 取消待执行的 tick
                self.timer_id = None
            self.start_btn.config(text="▶ 继续", bg=COLORS["green"], fg="white")

    def resume(self):
        """恢复已暂停的计时器"""
        if not self.running and self.state != "idle":
            self.running = True
            self.start_btn.config(text="⏸ 暂停", bg=COLORS["yellow"], fg="#2B2B2B")
            self._tick()  # 重新启动定时器循环

    def reset(self):
        """重置到空闲状态

        取消所有定时器，清空剩余时间，回到初始界面。
        """
        self.running = False
        if self.timer_id:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None

        # 恢复默认状态
        self.state = "idle"
        self.seconds_left = WORK_MIN * 60
        self.total_seconds = WORK_MIN * 60
        self.start_btn.config(text="▶ 开始", bg=COLORS["green"], fg="white")
        self.mode_label.config(text="准备开始", fg=COLORS["light_gray"])
        self._update_display()
        self._update_progress(360)  # 进度弧全灰（=360°，完整一圈）

    def skip_phase(self):
        """跳过当前阶段，强制进入阶段切换

        将剩余时间置零并触发 _on_phase_end()，相当于"提前结束本阶段"。
        """
        if self.state == "idle":
            return  # 空闲状态下跳过无效
        self.running = False
        if self.timer_id:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None
        self._on_phase_end()

    def _tick(self):
        """核心计时循环（递归调用）

        每秒执行一次：
        1. 检查运行状态（暂停则退出）
        2. 倒计时减一秒
        3. 更新界面显示和进度弧
        4. 通过 after() 在 1000ms 后再次调用自身（实现"类 setInterval"效果）

        当剩余时间为 0 时触发阶段切换。
        """
        if not self.running:
            return
        if self.seconds_left <= 0:
            self._on_phase_end()  # 时间到，切换阶段
            return

        self.seconds_left -= 1
        self._update_display()
        self._update_progress()

        # 递归调度：1000ms 后再次执行 _tick
        self.timer_id = self.root.after(1000, self._tick)

    def _on_phase_end(self):
        """阶段结束时的处理逻辑

        决定下一个阶段的类型，更新状态变量和界面。
        状态迁移规则：
          work → short_break（或每第 4 次 → long_break）
          short_break/long_break → work

        注意：不重置 running 状态，下一个阶段自动继续计时。
        """
        if self.state == "work":
            # ── 完成一个番茄 ──
            self.pomodoro_count += 1
            self._flash_window()           # 任务栏闪烁提醒
            self._notify("🎉 番茄完成！", "休息一下吧 ~")
            self._update_tomato_display()  # 更新番茄图标高亮
            self.count_label.config(text=f"今日已完成: {self.pomodoro_count} 个番茄")

            # 根据累计番茄数决定休息类型
            if self.pomodoro_count % POMODOROS_BEFORE_LONG == 0:
                self.state = "long_break"
                self.seconds_left = LONG_BREAK_MIN * 60
                self.total_seconds = LONG_BREAK_MIN * 60
                self.mode_label.config(text="☕ 长休息", fg=COLORS["blue"])
            else:
                self.state = "short_break"
                self.seconds_left = SHORT_BREAK_MIN * 60
                self.total_seconds = SHORT_BREAK_MIN * 60
                self.mode_label.config(text="😌 短休息", fg=COLORS["green"])

        else:  # 休息结束（不论是短休息还是长休息，都回到工作状态）
            self.state = "work"
            self.seconds_left = WORK_MIN * 60
            self.total_seconds = WORK_MIN * 60
            self.mode_label.config(text="💪 专注时间", fg=COLORS["accent"])
            self._notify("⏰ 休息结束", "该干活了！")

        # 自动进入下一个阶段的计时
        self.running = True
        self.start_btn.config(text="⏸ 暂停", bg=COLORS["yellow"], fg="#2B2B2B")
        self._tick()

    # ═══════════════════════════════════════════════════════════════
    #  界面更新
    # ═══════════════════════════════════════════════════════════════

    def _update_display(self):
        """更新中央时间文字

        将 seconds_left（秒）格式化为 MM:SS 并显示在 Canvas 上。
        """
        m, s = divmod(self.seconds_left, 60)
        self.canvas.itemconfig(self.time_text, text=f"{m:02d}:{s:02d}")

    def _update_progress(self, extent=None):
        """更新进度弧环

        进度弧从 12 点钟方向（start=90°）顺时针绘制，extent 为绘制的角度。
        - 剩余 >50%：绿色
        - 剩余 25%-50%：黄色
        - 剩余 <25%：红色
        时间文字颜色同步变化，直观反映紧迫程度。

        Args:
            extent: 若传入，则直接设置该角度（用于重置时的"全灰"效果）；
                    若为 None，则根据时间比例自动计算。
        """
        if extent is not None:
            # 直接设置角度（用于重置状态）
            self.canvas.itemconfig(self.progress_arc, extent=extent)
            return

        # 根据剩余时间占总时间的比例计算弧的角度
        fraction = self.seconds_left / self.total_seconds
        extent = 360 * fraction

        # 三档颜色指示
        if fraction > 0.5:
            color = COLORS["green"]
        elif fraction > 0.25:
            color = COLORS["yellow"]
        else:
            color = COLORS["accent"]

        self.canvas.itemconfig(self.progress_arc, extent=extent,
                               outline=color, fill="")
        # 时间文字颜色同步
        self.canvas.itemconfig(self.time_text, fill=color)

    def _update_tomato_display(self):
        """更新番茄图标（🍅）的高亮状态

        在当前循环（长休息间隔）内已完成的番茄显示为红色（accent），
        未完成的保持灰色。例如 4 个番茄一轮，完成 2 个则第 1、2 个高亮。
        """
        for i, lbl in enumerate(self.tomato_labels):
            if i < self.pomodoro_count % POMODOROS_BEFORE_LONG:
                lbl.config(fg=COLORS["accent"])   # 已完成 → 番茄红
            else:
                lbl.config(fg=COLORS["gray"])     # 未完成 → 灰色

    # ═══════════════════════════════════════════════════════════════
    #  通知与提醒
    # ═══════════════════════════════════════════════════════════════

    def _flash_window(self):
        """任务栏闪烁提醒

        通过快速切换 -topmost 属性让窗口在任务栏闪烁，
        吸引用户注意。此方法仅在 Windows 下有效，静默忽略异常。
        """
        try:
            self.root.attributes("-topmost", True)
            self.root.attributes("-topmost", False)
        except:
            pass  # 非 Windows 系统或权限不足时忽略

    def _notify(self, title, message):
        """发送桌面通知

        优先使用 win10toast 库（更稳定美观），
        回退方案为 PowerShell 原生 Toast 通知，
        最后回退到控制台打印。

        Args:
            title: 通知标题
            message: 通知正文
        """
        try:
            # 方案一：win10toast 第三方库（需 pip install win10toast）
            from win10toast import ToastNotifier
            ToastNotifier().show_toast(title, message, duration=5, threaded=True)
        except ImportError:
            try:
                # 方案二：PowerShell Windows 原生 Toast（仅 Windows 10+）
                ps_cmd = f'''
                [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
                $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
                $textNodes = $template.GetElementsByTagName("text")
                $textNodes.Item(0).AppendChild($template.CreateTextNode("{title}")) > $null
                $textNodes.Item(1).AppendChild($template.CreateTextNode("{message}")) > $null
                $toast = [Windows.UI.Notifications.ToastNotification]::new($template)
                [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("番茄时钟").Show($toast)
                '''
                import subprocess, sys
                subprocess.Popen(["powershell", "-Command", ps_cmd],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except:
                # 方案三：最后的回退——控制台输出
                print(f"\n🔔 {title}: {message}")

    def _on_close(self):
        """窗口关闭事件处理

        如果计时器正在运行，弹出确认对话框防止误关闭。
        取消 after 定时器后销毁窗口。
        """
        if self.running:
            if not messagebox.askokcancel("退出", "计时器还在运行，确定要退出吗？"):
                return  # 用户取消 → 不关闭
        if self.timer_id:
            self.root.after_cancel(self.timer_id)
        self.root.destroy()


# ═══════════════════════════════════════════════════════════════
#  程序入口
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    """当脚本直接运行时创建 GUI 主窗口并启动事件循环"""
    root = tk.Tk()              # 创建主窗口
    app = PomodoroTimer(root)   # 初始化番茄钟应用
    root.mainloop()             # 进入 Tkinter 事件循环（阻塞）
