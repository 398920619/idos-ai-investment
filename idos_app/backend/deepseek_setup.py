"""Local, masked credential entry. No API key passed in arguments or web requests to IDOS."""
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser

import local_deepseek as keys


def build(root):
    root.title("IDOS · DeepSeek 密钥设置")
    root.resizable(False, False)
    card = ttk.Frame(root, padding=22)
    card.grid()
    title = ttk.Label(card, text="连接 DeepSeek 官方平台", font=("Microsoft YaHei UI", 14, "bold"))
    title.grid(row=0, columnspan=2, sticky="w")
    model = tk.StringVar(value=keys.MODELS[0])
    try:
        current = keys.read()
        if current:
            model.set(current[1])
        initial = "已启用本机密钥" if current else "当前沿用项目配置"
        del current
    except (OSError, ValueError):
        initial = "本机凭据无法读取，请重新验证"
    ttk.Label(card, text=initial + "   ·   新密钥仅保存在当前用户的 Windows 凭据管理器").grid(
        row=1, columnspan=2, sticky="w", pady=(6, 18))
    ttk.Label(card, text="完整 API Key（sk- 开头）").grid(row=2, column=0, sticky="w")
    ttk.Button(card, text="打开官方密钥页", command=lambda: webbrowser.open(
        "https://platform.deepseek.com/api_keys")).grid(row=2, column=1, sticky="e")
    secret = ttk.Entry(card, show="●", width=63, exportselection=False)
    secret.grid(row=3, columnspan=2, sticky="ew", pady=(6, 10))
    selection = ttk.Combobox(card, state="readonly", values=keys.MODELS, textvariable=model)
    selection.grid(row=4, column=0, sticky="w")
    ttk.Label(card, text="Flash 适合日常使用，Pro 单价更高").grid(row=4, column=1, sticky="e")
    note = tk.StringVar(value="请粘贴创建时复制的原始密钥。只向 DeepSeek 官方查询模型列表和可用余额，"
                              "不发送研究资料，也不生成回答。验证成功后启用所选模型。")
    ttk.Label(card, textvariable=note, foreground="#344e8a", wraplength=455, justify="left").grid(
        row=5, columnspan=2, sticky="w", pady=18)

    def restore():
        if messagebox.askyesno("恢复项目配置", "移除本次保存的本机密钥，重新使用项目的原配置？", parent=root):
            try:
                keys.restore()
                note.set("已移除本机密钥。下一次请求使用项目原配置。")
            except OSError:
                note.set("无法恢复，请检查 Windows 凭据管理器。")

    def save():
        value = secret.get().strip()
        secret.delete(0, "end")
        for control in (submit, undo, selection):
            control.configure(state="disabled")
        root.protocol("WM_DELETE_WINDOW", root.bell)
        note.set("正在向 DeepSeek 官方验证，请稍候…")
        with_pool = ThreadPoolExecutor(max_workers=1)
        job = with_pool.submit(keys.validate_and_save, value, model.get())
        with_pool.shutdown(wait=False)

        def finish():
            if not job.done():
                root.after(100, finish)
                return
            try:
                ok, info = job.result()
                note.set(info if ok else info + " 原配置未更改。")
            except Exception:
                note.set("验证或保存失败，请检查 Windows 凭据管理器。")
            submit.configure(state="normal")
            undo.configure(state="normal")
            selection.configure(state="readonly")
            root.protocol("WM_DELETE_WINDOW", root.destroy)
        finish()

    undo = ttk.Button(card, text="恢复项目配置", command=restore)
    undo.grid(row=6, column=0, sticky="w")
    submit = ttk.Button(card, text="验证并启用", command=save)
    submit.grid(row=6, column=1, sticky="e")
    secret.focus_set()


if __name__ == "__main__":
    window = tk.Tk()
    build(window)
    window.mainloop()
