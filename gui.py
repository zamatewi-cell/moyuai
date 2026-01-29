import tkinter as tk
from tkinter import ttk, scrolledtext
import threading
import os
import sys
import json
import re
import time
import ctypes

# 尝试导入后端逻辑，如果失败则提供模拟数据（方便在没有依赖的环境测试）
try:
    from app import call_model
except ImportError:
    def call_model(prompt, backend, base_url, model):
        return f"模拟回复: 你说了 '{prompt}' (请确保 app.py 在同一目录下且安装了依赖)"

class MoyuApp:
    def __init__(self, root):
        self.root = root
        self.root.title("摸鱼助手")
        self.root.geometry("400x500")
        self.root.minsize(300, 200) # 最小尺寸限制
        
        # 默认配置
        self.opacity = 0.9
        self.opacity_floor = 0.4
        self.focus_boost_alpha = 0.95
        self.enable_focus_protect = True
        self.is_frameless = False  # 默认带边框，方便调整，可切换
        self.was_frameless_minimize = False
        self.bg_color = "#1e1e1e"  # VSCode 默认深色背景
        self.fg_color = "#d4d4d4"  # VSCode 默认字体颜色
        self.accent_color = "#007acc" # VSCode 蓝色
        
        # 环境变量配置
        self.backend = os.environ.get("MODEL_BACKEND", "gemini")
        self.base_url = os.environ.get("API_BASE_URL", "http://127.0.0.1:8045")
        self.model_name = os.environ.get("MODEL_NAME", "gemini-3-flash")
        
        self.setup_ui()
        self.setup_styles()
        self.setup_bindings()
        
        # 标志位：是否因最小化而暂时取消了无边框
        self.temp_frameless_disabled = False

        # 初始化窗口属性
        self.root.attributes("-alpha", self.opacity)
        self.root.attributes("-topmost", True) # 默认置顶
        
    def setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')
        
        style.configure("TFrame", background=self.bg_color)
        style.configure("TLabel", background=self.bg_color, foreground=self.fg_color)
        style.configure("TButton", background=self.accent_color, foreground="white", borderwidth=0)
        style.map("TButton", background=[("active", "#005f9e")])
        
        # 自定义滚动条样式（尽可能简化）
        style.configure("Minimal.Vertical.TScrollbar", background=self.bg_color, troughcolor=self.bg_color, borderwidth=0, arrowsize=0)

    def setup_ui(self):
        self.root.configure(bg=self.bg_color)
        
        # --- 顶部控制栏 ---
        self.top_bar = tk.Frame(self.root, bg=self.bg_color, height=30)
        self.top_bar.pack(side="top", fill="x", padx=5, pady=5)
        
        # 拖拽句柄 (如果是无边框模式)
        self.drag_label = tk.Label(self.top_bar, text="::: 摸鱼助手 :::", bg=self.bg_color, fg="#555555", cursor="fleur")
        self.drag_label.pack(side="left", fill="x", expand=True)
        self.drag_label.bind("<Button-1>", self.start_move)
        self.drag_label.bind("<B1-Motion>", self.do_move)

        # 最小化按钮（右上角）
        # 注意：在无边框模式下，标准的最小化可能不工作，需要 withdraw + 托盘或特殊处理
        # 这里用 iconify() 是标准的最小化，但在 override_redirect(True) 下可能失效
        # 所以我们需要一种特殊处理：利用 Windows API 强制最小化
        self.min_btn = tk.Button(self.top_bar, text="—", bg=self.bg_color, fg="#888888",
                                 relief="flat", bd=0, highlightthickness=0, command=self.minimize_window)
        self.min_btn.pack(side="right", padx=(0, 6))

        # 透明度滑块
        self.alpha_scale = tk.Scale(self.top_bar, from_=self.opacity_floor, to=1.0, resolution=0.05, orient="horizontal", 
                                    showvalue=0, length=100, bg=self.bg_color, fg=self.fg_color, 
                                    troughcolor="#333333", highlightthickness=0, command=self.change_opacity)
        self.alpha_scale.set(self.opacity)
        self.alpha_scale.pack(side="right", padx=5)
        
        tk.Label(self.top_bar, text="透明度", bg=self.bg_color, fg="#666666", font=("Arial", 8)).pack(side="right")
        self.status_label = tk.Label(self.top_bar, text="", bg=self.bg_color, fg="#888888", font=("Consolas", 9))
        self.status_label.pack(side="left")

        # --- 底部输入区 (先 pack 底部，确保不被挤出) ---
        self.input_frame = tk.Frame(self.root, bg=self.bg_color)
        self.input_frame.pack(side="bottom", fill="x", padx=10, pady=10)

        # 调整 Pack 顺序：先 Pack 右侧固定宽度的按钮，最后 Pack 中间可伸缩的输入框
        # 这样可以防止在窗口变窄时，输入框挤出按钮
        
        self.focus_protect_btn = tk.Checkbutton(self.input_frame, text="🔒", bg=self.bg_color, fg="#888888",
                                               activeforeground=self.fg_color, selectcolor=self.bg_color,
                                               command=self.toggle_focus_protect, indicatoron=False,
                                               bd=0, highlightthickness=0, font=("Segoe UI Emoji", 10))
        # 使用 indicatoron=False 变成按钮样式，或者保持 Checkbox 但简化文本
        # 这里为了极致省空间，用 emoji 和无边框按钮样式
        self.focus_protect_btn.pack(side="right", padx=(5, 0))
        self.focus_protect_btn.select()

        # 发送按钮低调化，使用与背景一致的色，降低存在感
        self.send_btn = tk.Button(self.input_frame, text="↵", bg=self.bg_color, fg="#888888",
                                  relief="flat", bd=0, highlightthickness=0, activebackground="#2d2d2d",
                                  command=self.send_message, font=("Consolas", 12))
        self.send_btn.pack(side="right", padx=(5, 0))

        self.input_box = tk.Entry(self.input_frame, bg="#2d2d2d", fg=self.fg_color, 
                                  insertbackground="white", relief="flat", font=("Consolas", 10))
        self.input_box.pack(side="left", fill="x", expand=True, ipady=5, padx=0)
        self.input_box.focus_set()

        # --- 聊天显示区 (最后 pack，占据剩余空间) ---
        # 使用 Text + 自定义窄滚动条，降低存在感
        self.chat_wrap = tk.Frame(self.root, bg=self.bg_color)
        self.chat_wrap.pack(side="top", fill="both", expand=True, padx=10, pady=(5, 0))
        self.chat_area = tk.Text(self.chat_wrap, bg=self.bg_color, fg=self.fg_color,
                                 font=("Consolas", 10), insertbackground="white",
                                 borderwidth=0, highlightthickness=0, wrap="word")
        self.chat_area.pack(side="left", fill="both", expand=True)
        self.chat_scroll = ttk.Scrollbar(self.chat_wrap, orient="vertical", command=self.chat_area.yview)
        self.chat_scroll.pack(side="right", fill="y")
        self.chat_scroll.configure(style="Minimal.Vertical.TScrollbar")
        self.chat_area.configure(yscrollcommand=self.chat_scroll.set)
        self.chat_area.tag_config("user", foreground="#4ec9b0") # VSCode 青色
        self.chat_area.tag_config("bot", foreground="#ce9178")  # VSCode 橙色
        self.chat_area.tag_config("system", foreground="#6a9955", font=("Consolas", 9, "italic")) # VSCode 绿色注释
        self.chat_area.insert("end", ">>> 系统就绪. 按 Ctrl+Enter 发送. Esc 隐藏/显示.\n", "system")
        self.chat_area.configure(state="disabled")
        
        # --- 调整大小的手柄 (Sizing Grip) ---
        # 仅在无边框模式下需要模拟调整大小
        self.sizegrip = ttk.Sizegrip(self.root)
        # Sizegrip 通常放在右下角，但 ttk.Sizegrip 在无边框下可能不显示
        # 我们用一个 Label 模拟拖拽调整大小
        self.resize_handle = tk.Label(self.root, text="◢", bg=self.bg_color, fg="#555555", cursor="sizing")
        self.resize_handle.place(relx=1.0, rely=1.0, x=-15, y=-15, width=15, height=15)
        self.resize_handle.bind("<Button-1>", self.start_resize)
        self.resize_handle.bind("<B1-Motion>", self.do_resize)

    def setup_bindings(self):
        self.root.bind("<Control-Return>", lambda e: self.send_message())
        # 确保 Enter 键能发送，并阻止默认事件（如换行或响铃）
        self.input_box.bind("<Return>", self.on_enter_pressed)
        self.root.bind("<Escape>", self.toggle_visibility)
        self.input_box.bind("<FocusIn>", self.on_focus_in)
        self.chat_area.bind("<FocusIn>", self.on_focus_in)
        self.input_box.bind("<FocusOut>", self.on_focus_out)
        self.chat_area.bind("<FocusOut>", self.on_focus_out)
        
        # 绑定右键菜单切换无边框
        self.root.bind("<Button-3>", self.show_context_menu)
        
        # 监听窗口恢复事件 (Map)
        self.root.bind("<Map>", self.on_window_map)

    def start_move(self, event):
        self.x = event.x
        self.y = event.y

    def do_move(self, event):
        deltax = event.x - self.x
        deltay = event.y - self.y
        x = self.root.winfo_x() + deltax
        y = self.root.winfo_y() + deltay
        self.root.geometry(f"+{x}+{y}")
        
    def start_resize(self, event):
        self.rx = event.x
        self.ry = event.y
        
    def do_resize(self, event):
        # 计算鼠标移动的距离
        dx = event.x - self.rx
        dy = event.y - self.ry
        
        # 获取当前窗口大小
        w = self.root.winfo_width()
        h = self.root.winfo_height()
        
        new_w = max(300, w + dx)
        new_h = max(200, h + dy)
        
        self.root.geometry(f"{new_w}x{new_h}")

    def change_opacity(self, value):
        value = max(float(value), self.opacity_floor)
        self.opacity = value
        # 焦点保护时优先使用保护透明度
        self.root.attributes("-alpha", self.focus_boost_alpha if getattr(self, "focus_active", False) and self.enable_focus_protect else value)

    def toggle_visibility(self, event=None):
        if self.root.state() == 'normal':
            self.minimize_window()
        else:
            self.root.state('normal')
            self.root.deiconify()
            if getattr(self, "was_frameless_minimize", False) or self.is_frameless:
                self.root.overrideredirect(self.is_frameless)
                self.was_frameless_minimize = False
            self.root.attributes("-topmost", True)
            self.input_box.focus_set()

    def toggle_focus_protect(self):
        self.enable_focus_protect = not self.enable_focus_protect
        self.status_label.config(text="焦点保护: 开启" if self.enable_focus_protect else "焦点保护: 关闭")

    def on_focus_in(self, event=None):
        if self.enable_focus_protect:
            self.focus_active = True
            self.root.attributes("-alpha", self.focus_boost_alpha)

    def on_focus_out(self, event=None):
        if self.enable_focus_protect:
            self.focus_active = False
            self.root.attributes("-alpha", self.opacity)

    def show_context_menu(self, event):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="切换无边框模式", command=self.toggle_frameless)
        menu.add_command(label="清空历史", command=self.clear_history)
        menu.add_separator()
        menu.add_command(label="退出", command=self.root.quit)
        menu.post(event.x_root, event.y_root)

    def toggle_frameless(self):
        self.is_frameless = not self.is_frameless
        self.root.overrideredirect(self.is_frameless)
        # 切换模式后，如果开启了无边框，需要确保窗口在最上层
        if self.is_frameless:
            self.root.attributes("-topmost", True)

    def clear_history(self):
        self.chat_area.configure(state="normal")
        self.chat_area.delete(1.0, "end")
        self.chat_area.configure(state="disabled")

    def append_text(self, text, tag=None):
        self.chat_area.configure(state="normal")
        self.chat_area.insert("end", text + "\n", tag)
        self.chat_area.see("end")
        self.chat_area.configure(state="disabled")

    def minimize_window(self):
        # 如果当前是无边框模式，先临时恢复边框，以便能正常最小化到任务栏
        if self.is_frameless:
            self.temp_frameless_disabled = True
            self.root.overrideredirect(False)
        
        # 使用标准的 iconify 最小化
        # 由于上面已经恢复了边框（如果是无边框模式），所以 iconify 应该能正常工作并显示动画
        self.root.iconify()

    def on_window_map(self, event):
        # 当窗口被映射（显示/恢复）时触发
        # 检查是否是从最小化恢复，且之前是无边框模式
        if self.root.state() == 'normal':
            if self.temp_frameless_disabled:
                # 延时一小段时间恢复无边框，等待窗口管理器完成恢复动画
                self.root.after(100, self.restore_frameless)

    def restore_frameless(self):
        if self.temp_frameless_disabled:
            self.root.overrideredirect(True)
            self.temp_frameless_disabled = False
            # 确保置顶保持
            self.root.attributes("-topmost", True)

    def on_enter_pressed(self, event):
        self.send_message()
        return "break"

    def send_message(self):
        msg = self.input_box.get().strip()
        if not msg:
            return
        
        self.input_box.delete(0, "end")
        self.append_text(f"You: {msg}", "user")
        self.append_text("Thinking...", "system")
        
        # 开启线程处理，避免界面卡死
        threading.Thread(target=self.process_backend, args=(msg,), daemon=True).start()

    def process_backend(self, prompt):
        try:
            if prompt.startswith("!"):
                handled = self.handle_ai_command(prompt)
                if handled:
                    return

            response = call_model(prompt, self.backend, self.base_url, self.model_name)
            
            # 回到主线程更新 UI
            self.root.after(0, self.update_response, response)
        except Exception as e:
            self.root.after(0, self.update_response, f"Error: {str(e)}")

    def handle_ai_command(self, prompt) -> bool:
        cmd, *rest = prompt.split(maxsplit=1)
        arg = rest[0] if rest else ""

        if cmd == "!theme":
            spec = arg or "与 VS Code 深色主题协调的科技感"
            ask = (
                "请以 JSON 格式返回一个 GUI 主题方案，包含严格的十六进制颜色："
                '{"bg":"#xxxxxx","fg":"#xxxxxx","accent":"#xxxxxx"}. '
                "风格描述：" + spec
            )
            text = call_model(ask, self.backend, self.base_url, self.model_name)
            data = self.extract_json(text)
            if data and all(k in data for k in ("bg", "fg", "accent")):
                self.bg_color = data["bg"]
                self.fg_color = data["fg"]
                self.accent_color = data["accent"]
                self.apply_theme()
                self.root.after(0, self.update_response, f"主题已更新: {data}")
            else:
                self.root.after(0, self.update_response, "未能解析主题 JSON")
            return True

        if cmd == "!rename":
            ask = "帮这个摸鱼助手起个简洁又俏皮的中文名字，不超过8个字。只输出名字。"
            name = call_model(ask, self.backend, self.base_url, self.model_name).strip()
            self.root.title(name)
            self.drag_label.config(text=f"::: {name} :::")
            self.root.after(0, self.update_response, f"窗口名已更新为：{name}")
            return True

        if cmd == "!status":
            ask = "用一句话、幽默、简短总结当前聊天状态，适合作为状态栏文本。"
            status = call_model(ask, self.backend, self.base_url, self.model_name).strip()
            self.status_label.config(text=status[:60])
            self.root.after(0, self.update_response, f"状态已更新：{status}")
            return True

        if cmd == "!prompt":
            goal = arg or "提高工作效率的建议"
            ask = f"请为以下目标生成一个优秀提问词：{goal}。只输出提问词。"
            crafted = call_model(ask, self.backend, self.base_url, self.model_name).strip()
            reply = call_model(crafted, self.backend, self.base_url, self.model_name)
            self.root.after(0, self.update_response, f"[Prompt Crafted]\n{crafted}\n---\n{reply}")
            return True

        if cmd == "!macro":
            task = arg or "快速放松五分钟"
            ask = f"围绕任务“{task}”，给出3步小宏，每步一句简短命令式。"
            macro = call_model(ask, self.backend, self.base_url, self.model_name).strip()
            self.root.after(0, self.update_response, f"[Macro]\n{macro}")
            return True

        return False

    def extract_json(self, text: str):
        try:
            # 直接尝试解析
            return json.loads(text)
        except Exception:
            pass
        # 提取最外层 JSON 块
        m = re.search(r'\{.*\}', text, flags=re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
        return None

    def apply_theme(self):
        # 更新顶层与主要控件的颜色
        self.root.configure(bg=self.bg_color)
        self.top_bar.configure(bg=self.bg_color)
        self.drag_label.configure(bg=self.bg_color, fg="#555555")
        self.status_label.configure(bg=self.bg_color, fg="#888888")
        self.alpha_scale.configure(bg=self.bg_color, troughcolor="#333333")
        self.input_frame.configure(bg=self.bg_color)
        self.input_box.configure(bg="#2d2d2d", fg=self.fg_color, insertbackground="white")
        self.send_btn.configure(bg=self.accent_color, fg="white")
        self.chat_area.configure(bg=self.bg_color, fg=self.fg_color, insertbackground="white")
        self.min_btn.configure(bg=self.bg_color) # 最小化按钮
        self.resize_handle.configure(bg=self.bg_color) # 调整大小手柄
        # 轻量刷新
        self.root.update_idletasks()

    def update_response(self, response):
        # 删除最后的 "Thinking..."
        self.chat_area.configure(state="normal")
        # 获取最后一行
        end_index = self.chat_area.index("end-2l") # 倒数第二行（因为最后一行总是空的）
        # 这里简化处理，不删除 Thinking，直接追加，或者可以优化
        self.chat_area.insert("end", f"Bot: {response}\n", "bot")
        self.chat_area.insert("end", "-"*30 + "\n", "system")
        self.chat_area.see("end")
        self.chat_area.configure(state="disabled")

if __name__ == "__main__":
    root = tk.Tk()
    app = MoyuApp(root)
    root.mainloop()
