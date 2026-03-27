#!/usr/bin/env python3
from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

WORKSPACE_DIR = Path(__file__).resolve().parent.parent
CODE_DIR = WORKSPACE_DIR / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from collect_firmware_ids import CollectResult, collect_firmware_ids, split_ids


DEFAULT_MAPPING_FILE = WORKSPACE_DIR / "source" / "其他表盘模板对应firmware.xlsx"
DEFAULT_OUTPUT_FILE = WORKSPACE_DIR / "output" / "gui_deduped_firmware_ids.txt"


class FirmwareCollectorApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("表盘模板固件去重工具")
        self.root.geometry("920x720")
        self.root.minsize(840, 620)

        self.mapping_path = tk.StringVar(value=self._default_mapping_path())
        self.template_mode = tk.StringVar(value="manual")
        self.template_file_path = tk.StringVar()
        self.output_path = tk.StringVar(value=str(DEFAULT_OUTPUT_FILE))

        self._build_ui()
        self._update_mode_state()

    def _default_mapping_path(self) -> str:
        return str(DEFAULT_MAPPING_FILE if DEFAULT_MAPPING_FILE.exists() else WORKSPACE_DIR)

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        outer = ttk.Frame(self.root, padding=16)
        outer.grid(row=0, column=0, sticky="nsew")
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(4, weight=1)
        outer.rowconfigure(6, weight=2)

        title = ttk.Label(outer, text="表盘模板固件去重工具", font=("Helvetica", 20, "bold"))
        title.grid(row=0, column=0, sticky="w")

        desc = ttk.Label(
            outer,
            text="选择映射表和模板来源后，生成去重后的固件 ID 清单，可直接给通知系统使用。",
        )
        desc.grid(row=1, column=0, sticky="w", pady=(4, 14))

        mapping_frame = ttk.LabelFrame(outer, text="1. 映射表", padding=12)
        mapping_frame.grid(row=2, column=0, sticky="ew")
        mapping_frame.columnconfigure(0, weight=1)

        ttk.Entry(mapping_frame, textvariable=self.mapping_path).grid(
            row=0, column=0, sticky="ew", padx=(0, 8)
        )
        ttk.Button(mapping_frame, text="选择文件", command=self._choose_mapping_file).grid(
            row=0, column=1
        )

        source_frame = ttk.LabelFrame(outer, text="2. 模板来源", padding=12)
        source_frame.grid(row=3, column=0, sticky="nsew", pady=(12, 0))
        source_frame.columnconfigure(0, weight=1)
        source_frame.rowconfigure(2, weight=1)

        radio_row = ttk.Frame(source_frame)
        radio_row.grid(row=0, column=0, sticky="w")
        ttk.Radiobutton(
            radio_row,
            text="手动输入模板 ID",
            variable=self.template_mode,
            value="manual",
            command=self._update_mode_state,
        ).grid(row=0, column=0, sticky="w", padx=(0, 18))
        ttk.Radiobutton(
            radio_row,
            text="导入模板文件",
            variable=self.template_mode,
            value="file",
            command=self._update_mode_state,
        ).grid(row=0, column=1, sticky="w", padx=(0, 18))
        ttk.Radiobutton(
            radio_row,
            text="处理全部模板",
            variable=self.template_mode,
            value="all",
            command=self._update_mode_state,
        ).grid(row=0, column=2, sticky="w")

        manual_tip = ttk.Label(
            source_frame,
            text="手动输入支持逗号、空格、换行混合分隔，例如：1,2,6",
        )
        manual_tip.grid(row=1, column=0, sticky="w", pady=(10, 6))

        manual_frame = ttk.Frame(source_frame)
        manual_frame.grid(row=2, column=0, sticky="nsew")
        manual_frame.columnconfigure(0, weight=1)
        manual_frame.rowconfigure(0, weight=1)

        self.template_text = tk.Text(manual_frame, height=8, wrap="word")
        self.template_text.grid(row=0, column=0, sticky="nsew")
        manual_scroll = ttk.Scrollbar(manual_frame, orient="vertical", command=self.template_text.yview)
        manual_scroll.grid(row=0, column=1, sticky="ns")
        self.template_text.configure(yscrollcommand=manual_scroll.set)

        file_frame = ttk.Frame(source_frame)
        file_frame.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        file_frame.columnconfigure(0, weight=1)
        self.template_file_entry = ttk.Entry(file_frame, textvariable=self.template_file_path)
        self.template_file_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.template_file_button = ttk.Button(file_frame, text="选择模板文件", command=self._choose_template_file)
        self.template_file_button.grid(row=0, column=1)

        output_frame = ttk.LabelFrame(outer, text="3. 输出结果", padding=12)
        output_frame.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        output_frame.columnconfigure(0, weight=1)

        ttk.Entry(output_frame, textvariable=self.output_path).grid(
            row=0, column=0, sticky="ew", padx=(0, 8)
        )
        ttk.Button(output_frame, text="选择输出位置", command=self._choose_output_file).grid(
            row=0, column=1
        )

        button_row = ttk.Frame(outer)
        button_row.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(button_row, text="生成固件 ID 清单", command=self._run).grid(
            row=0, column=0, padx=(0, 8)
        )
        ttk.Button(button_row, text="清空结果", command=self._clear_result).grid(row=0, column=1)

        result_frame = ttk.LabelFrame(outer, text="4. 执行结果", padding=12)
        result_frame.grid(row=6, column=0, sticky="nsew", pady=(12, 0))
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(0, weight=1)

        self.result_text = tk.Text(result_frame, wrap="word", state="disabled")
        self.result_text.grid(row=0, column=0, sticky="nsew")
        result_scroll = ttk.Scrollbar(result_frame, orient="vertical", command=self.result_text.yview)
        result_scroll.grid(row=0, column=1, sticky="ns")
        self.result_text.configure(yscrollcommand=result_scroll.set)

    def _choose_mapping_file(self) -> None:
        path = filedialog.askopenfilename(
            title="选择模板与固件映射表",
            filetypes=[("Excel/CSV", "*.xlsx *.csv"), ("All files", "*.*")],
        )
        if path:
            self.mapping_path.set(path)

    def _choose_template_file(self) -> None:
        path = filedialog.askopenfilename(
            title="选择模板 ID 文件",
            filetypes=[("Template files", "*.txt *.list *.csv *.xlsx"), ("All files", "*.*")],
        )
        if path:
            self.template_file_path.set(path)

    def _choose_output_file(self) -> None:
        path = filedialog.asksaveasfilename(
            title="选择输出文件",
            defaultextension=".txt",
            filetypes=[("Text file", "*.txt"), ("CSV file", "*.csv")],
            initialfile=Path(self.output_path.get()).name or DEFAULT_OUTPUT_FILE,
        )
        if path:
            self.output_path.set(path)

    def _update_mode_state(self) -> None:
        mode = self.template_mode.get()
        manual_state = "normal" if mode == "manual" else "disabled"
        file_state = "normal" if mode == "file" else "disabled"
        self.template_text.configure(state=manual_state)
        self.template_file_entry.configure(state=file_state)
        self.template_file_button.configure(state=file_state)

    def _clear_result(self) -> None:
        self._set_result_text("")

    def _set_result_text(self, text: str) -> None:
        self.result_text.configure(state="normal")
        self.result_text.delete("1.0", tk.END)
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

    def _build_result_message(self, result: CollectResult) -> str:
        lines = [
            f"映射表文件：{result.input_file}",
            f"输出文件：{result.output_file}",
            "",
            "统计信息：",
            f"- 有效映射行数：{result.valid_mapping_rows}",
            f"- 映射表中的唯一模板数：{result.unique_template_ids_in_mapping}",
            f"- 请求模板数：{len(result.requested_template_ids)}",
            f"- 匹配成功模板数：{len(result.matched_template_ids)}",
            f"- 未匹配模板数：{len(result.missing_template_ids)}",
            f"- 去重后的固件数：{len(result.firmware_ids)}",
        ]

        if result.missing_template_ids:
            preview = ",".join(result.missing_template_ids[:30])
            suffix = "..." if len(result.missing_template_ids) > 30 else ""
            lines.extend(["", f"未匹配模板预览：{preview}{suffix}"])

        if result.firmware_ids:
            lines.extend(
                [
                    "",
                    "固件 ID 预览（前 50 个）：",
                    ",".join(result.firmware_ids[:50]),
                ]
            )
        return "\n".join(lines)

    def _run(self) -> None:
        mapping_path = Path(self.mapping_path.get().strip())
        if not self.mapping_path.get().strip():
            messagebox.showerror("缺少映射表", "请先选择模板与固件映射表文件。")
            return

        mode = self.template_mode.get()
        manual_template_ids: list[str] = []
        template_file: str | None = None
        process_all = mode == "all"

        if mode == "manual":
            raw_text = self.template_text.get("1.0", tk.END).strip()
            manual_template_ids = split_ids(raw_text)
            if not manual_template_ids:
                messagebox.showerror("缺少模板 ID", "请先输入一批模板 ID。")
                return
        elif mode == "file":
            template_file = self.template_file_path.get().strip()
            if not template_file:
                messagebox.showerror("缺少模板文件", "请选择模板 ID 文件。")
                return

        output_text = self.output_path.get().strip()
        output_path = Path(output_text) if output_text else Path.cwd() / DEFAULT_OUTPUT_FILE

        try:
            result = collect_firmware_ids(
                input_path=mapping_path,
                template_ids=manual_template_ids,
                template_file=template_file,
                process_all=process_all,
                output_path=output_path,
            )
        except Exception as exc:
            messagebox.showerror("执行失败", str(exc))
            return

        self.output_path.set(str(output_path))
        self._set_result_text(self._build_result_message(result))
        messagebox.showinfo("执行完成", f"已生成 {len(result.firmware_ids)} 个去重后的固件 ID。")


def main() -> None:
    root = tk.Tk()
    ttk.Style().theme_use("clam")
    FirmwareCollectorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
