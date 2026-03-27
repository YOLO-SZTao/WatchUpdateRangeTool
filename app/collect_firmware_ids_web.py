#!/usr/bin/env python3
from __future__ import annotations

import argparse
import cgi
import html
import mimetypes
import secrets
import sys
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict
from urllib.parse import parse_qs, urlparse

WORKSPACE_DIR = Path(__file__).resolve().parent.parent
CODE_DIR = WORKSPACE_DIR / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from export_firebase_watch_model_regex import (
    FirebaseExportResult,
    export_firebase_watch_model_regex,
)
from collect_firmware_ids import split_ids


WEB_OUTPUT_DIR = WORKSPACE_DIR / "output" / "web_runs"


class AppState:
    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace
        self.temp_dir = WEB_OUTPUT_DIR
        self.temp_dir.mkdir(parents=True, exist_ok=True)
        self.downloads: Dict[str, Path] = {}

    def register_download(self, path: Path) -> str:
        token = secrets.token_urlsafe(12)
        self.downloads[token] = path
        return token


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the local browser UI for Firebase regex export.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind. Default: %(default)s")
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Port to bind. Use 0 for an available random port. Default: %(default)s",
    )
    parser.add_argument(
        "--open-browser",
        action="store_true",
        help="Open the browser automatically after the local server starts.",
    )
    return parser.parse_args()


def save_uploaded_file(field: cgi.FieldStorage, target_dir: Path) -> Path:
    original_name = Path(field.filename or "upload.bin").name
    target_path = target_dir / f"{secrets.token_hex(6)}_{original_name}"
    with target_path.open("wb") as handle:
        data = field.file.read()
        if isinstance(data, str):
            data = data.encode("utf-8")
        handle.write(data)
    return target_path


def render_page(*, result: str = "", error: str = "") -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Firebase watch_model 正则导出工具</title>
  <style>
    :root {{
      --bg: #f4efe5;
      --card: #fffaf2;
      --line: #d5c8b5;
      --text: #1f1d1a;
      --muted: #655f56;
      --accent: #0f5d4f;
      --accent-2: #b75d38;
      --error: #9d2424;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "PingFang SC", "Noto Sans SC", sans-serif;
      color: var(--text);
      background:
        radial-gradient(circle at 10% 10%, rgba(183, 93, 56, 0.14), transparent 22%),
        radial-gradient(circle at 90% 0%, rgba(15, 93, 79, 0.16), transparent 26%),
        linear-gradient(180deg, #f7f2e9 0%, #f0e8db 100%);
    }}
    .wrap {{
      max-width: 1060px;
      margin: 0 auto;
      padding: 32px 20px 56px;
    }}
    .hero {{
      margin-bottom: 24px;
    }}
    .hero h1 {{
      margin: 0 0 8px;
      font-size: 34px;
    }}
    .hero p {{
      margin: 0;
      color: var(--muted);
      line-height: 1.7;
      max-width: 860px;
    }}
    .card {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 20px;
      padding: 22px;
      box-shadow: 0 14px 40px rgba(73, 56, 28, 0.08);
    }}
    .result-card {{
      margin-top: 8px;
    }}
    .grid {{
      display: grid;
      grid-template-columns: 1fr;
      gap: 18px;
    }}
    .section-title {{
      font-size: 16px;
      font-weight: 700;
      margin: 0 0 10px;
    }}
    .split {{
      display: grid;
      gap: 14px;
      grid-template-columns: 1fr;
    }}
    label {{
      display: block;
      margin-bottom: 8px;
      font-size: 14px;
      color: var(--muted);
    }}
    textarea {{
      width: 100%;
      padding: 12px 14px;
      border-radius: 13px;
      border: 1px solid var(--line);
      background: #fff;
      color: var(--text);
      font: inherit;
    }}
    textarea {{ min-height: 96px; resize: vertical; }}
    input[type="file"] {{
      display: block;
      width: 100%;
      padding: 14px;
      border: 1px dashed var(--line);
      border-radius: 14px;
      background: rgba(255,255,255,0.85);
    }}
    .upload-box {{
      padding: 14px;
      border-radius: 16px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.5);
    }}
    .radio-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 18px;
      margin-bottom: 10px;
    }}
    .radio-row label {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      margin: 0;
      color: var(--text);
    }}
    .hint {{
      margin-top: 6px;
      color: var(--muted);
      font-size: 13px;
      line-height: 1.55;
    }}
    .btn {{
      appearance: none;
      border: 0;
      border-radius: 999px;
      padding: 11px 18px;
      background: linear-gradient(135deg, var(--accent), #167c69);
      color: #fff;
      font: inherit;
      font-weight: 700;
      cursor: pointer;
    }}
    .btn.secondary {{
      background: #fff;
      color: var(--accent);
      border: 1px solid rgba(15, 93, 79, 0.22);
    }}
    .alert {{
      padding: 16px 18px;
      border-radius: 16px;
      margin-bottom: 18px;
      line-height: 1.7;
      white-space: pre-wrap;
    }}
    .alert.error {{
      background: rgba(157, 36, 36, 0.08);
      border: 1px solid rgba(157, 36, 36, 0.2);
      color: var(--error);
    }}
    .result-card p {{
      margin: 0;
    }}
    .result-hero {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: flex-start;
      gap: 10px;
      margin-bottom: 14px;
    }}
    .result-hero h2 {{
      margin: 0 0 4px;
      font-size: 22px;
    }}
    .result-hero p {{
      color: var(--muted);
      line-height: 1.5;
    }}
    .result-summary {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      justify-content: flex-end;
    }}
    .stats {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
      gap: 10px;
      margin: 0;
    }}
    .stat {{
      padding: 14px;
    }}
    .stat .label {{
      display: block;
      color: var(--muted);
      font-size: 12px;
      margin-bottom: 4px;
    }}
    .stat .value {{
      font-size: 21px;
      font-weight: 700;
      color: var(--text);
      line-height: 1.15;
    }}
    .button-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin: 12px 0 0;
    }}
    .button-row a {{
      text-decoration: none;
    }}
    .pill {{
      display: inline-block;
      padding: 3px 8px;
      border-radius: 999px;
      background: rgba(15, 93, 79, 0.1);
      color: var(--accent);
      font-size: 12px;
      font-weight: 700;
      margin-right: 6px;
      margin-bottom: 4px;
    }}
    .result-section {{
      margin-top: 14px;
    }}
    .info-box {{
      padding: 14px;
      line-height: 1.55;
    }}
    .regex-blocks {{
      display: grid;
      gap: 10px;
      margin-top: 0;
    }}
    .regex-panel {{
      padding: 14px;
    }}
    .regex-header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      margin-bottom: 10px;
    }}
    .regex-title {{
      font-weight: 700;
      font-size: 14px;
    }}
    .regex-meta {{
      color: var(--muted);
      font-size: 12px;
      line-height: 1.35;
    }}
    .regex-panel textarea {{
      min-height: 66px;
      padding: 10px 12px;
      font-family: "SFMono-Regular", "Menlo", "Consolas", monospace;
      font-size: 12px;
      line-height: 1.4;
      white-space: pre;
      overflow: auto;
    }}
    @media (min-width: 900px) {{
      .grid.two {{
        grid-template-columns: 1fr 1fr;
      }}
      .split {{
        grid-template-columns: 1fr 1fr;
      }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hero">
      <h1>Firebase watch_model 正则导出工具</h1>
      <p>上传两份 Excel：一份是“本次上新表盘及其对应固件”的映射表，一份是“某个时点 Firebase watch_model 用户切面”。工具会自动做固件去重、预测关联用户数，并生成可直接复制到 Firebase 控制台的正则文本。</p>
    </div>

    {f'<div class="alert error">{error}</div>' if error else ''}

    <form class="card" method="post" enctype="multipart/form-data">
      <div class="grid">
        <section>
          <div class="section-title">1. 上传两份输入文件</div>
          <div class="split">
            <div class="upload-box">
              <label for="mapping_upload">上新表盘与固件映射表</label>
              <input id="mapping_upload" name="mapping_upload" type="file" accept=".xlsx,.csv">
              <div class="hint">推荐直接把本次上新的映射表拖进来。页面不再要求填写本地路径。</div>
            </div>
            <div class="upload-box">
              <label for="watch_model_upload">watch_model 切面表</label>
              <input id="watch_model_upload" name="watch_model_upload" type="file" accept=".xlsx,.csv">
              <div class="hint">这一份文件第一列是 model_name 或 watch_model，第二列是用户数量。</div>
            </div>
          </div>
        </section>

        <section>
          <div class="section-title">2. 模板范围</div>
          <div class="radio-row">
            <label><input type="radio" name="template_mode" value="all" checked>整份映射表就是本次上新范围</label>
            <label><input type="radio" name="template_mode" value="manual">只处理部分模板 ID</label>
          </div>
          <label for="template_ids">手动输入模板 ID</label>
          <textarea id="template_ids" name="template_ids" placeholder="仅在“只处理部分模板 ID”时填写，支持逗号、空格、换行混合分隔"></textarea>
          <div class="hint">命中模板数指：你输入的模板 ID 中，有多少个能在这次上传的映射表里找到。</div>
        </section>

        <section>
          <div class="section-title">3. 规则参数</div>
          <div class="split">
            <div>
              <label for="brand">品牌前缀</label>
              <textarea id="brand" name="brand" style="min-height:56px;resize:none;">MOY</textarea>
            </div>
          </div>
          <div class="hint">当前页面默认尽量输出为主规则一条、补充规则一条，方便复制到 Firebase 控制台。</div>
        </section>

        <section>
          <div class="section-title">4. 生成结果</div>
          <button class="btn" type="submit">生成 Firebase 正则与预测报告</button>
          <div class="hint">结果会生成三份文件：正则文本、预测报告、未覆盖固件清单。前两份是主要交付物。</div>
        </section>
      </div>
    </form>

    {result}
  </div>
  <script>
    function copyFromTextarea(id) {{
      const el = document.getElementById(id);
      if (!el) return;
      el.select();
      el.setSelectionRange(0, el.value.length);
      const done = function() {{
        const btn = document.querySelector('[data-copy-target=\"' + id + '\"]');
        if (btn) {{
          const original = btn.textContent;
          btn.textContent = '已复制';
          setTimeout(function() {{ btn.textContent = original; }}, 1200);
        }}
      }};
      if (navigator.clipboard && window.isSecureContext) {{
        navigator.clipboard.writeText(el.value).then(done);
        return;
      }}
      try {{
        document.execCommand('copy');
        done();
      }} catch (err) {{
      }}
    }}
  </script>
</body>
</html>"""


def render_result(
    result: FirebaseExportResult,
    regex_token: str,
    report_token: str,
    unresolved_token: str,
) -> str:
    collect_result = result.collect_result
    resolution = result.resolution
    primary_text = "\n".join(batch.regex for batch in result.primary_batches)
    supplemental_text = "\n".join(batch.regex for batch in result.supplemental_batches)
    missing = ""
    if collect_result.missing_template_ids:
        preview = ",".join(collect_result.missing_template_ids[:30])
        suffix = "..." if len(collect_result.missing_template_ids) > 30 else ""
        missing = f"<p><strong>未命中模板预览：</strong>{html.escape(preview + suffix)}</p>"

    unresolved = ""
    if resolution.unresolved_firmware_ids:
        preview = ",".join(resolution.unresolved_firmware_ids[:10])
        suffix = "..." if len(resolution.unresolved_firmware_ids) > 10 else ""
        unresolved = f"<p><strong>未覆盖固件预览：</strong>{html.escape(preview + suffix)}</p>"

    regex_panels = []
    if primary_text:
        regex_panels.append(
            f"""
            <div class="regex-panel">
              <div class="regex-header">
                <div>
                  <div class="regex-title">主规则正则</div>
                  <div class="regex-meta">覆盖固件数 {len(resolution.primary_firmware_ids)}，通常对应 `MOY-固件[1位数字]-版本`</div>
                </div>
                <button class="btn secondary" type="button" data-copy-target="primary_regex" onclick="copyFromTextarea('primary_regex')">复制主规则正则</button>
              </div>
              <textarea id="primary_regex" readonly>{html.escape(primary_text)}</textarea>
            </div>
            """
        )
    if supplemental_text:
        regex_panels.append(
            f"""
            <div class="regex-panel">
              <div class="regex-header">
                <div>
                  <div class="regex-title">补充规则正则</div>
                  <div class="regex-meta">覆盖固件数 {len(resolution.supplemental_firmware_ids)}，对应 `MOY-固件-版本`</div>
                </div>
                <button class="btn secondary" type="button" data-copy-target="supplemental_regex" onclick="copyFromTextarea('supplemental_regex')">复制补充规则正则</button>
              </div>
              <textarea id="supplemental_regex" readonly>{html.escape(supplemental_text)}</textarea>
            </div>
            """
        )
    regex_panels_html = "".join(regex_panels) if regex_panels else "<p>当前没有可复制的正则内容。</p>"

    return f"""
    <div class="card result-card">
      <div class="result-hero">
        <div>
          <h2>处理完成</h2>
          <p>本次输入已经完成固件去重、用户量预测和 Firebase 正则生成。</p>
        </div>
        <div class="result-summary">
          <span class="pill">去重固件 {len(collect_result.firmware_ids)}</span>
          <span class="pill">预测用户 {result.predicted_user_count}</span>
          <span class="pill">最多两条规则</span>
        </div>
      </div>

      <div class="stats">
        <div class="stat upload-box"><span class="label">命中模板数</span><span class="value">{len(collect_result.matched_template_ids)}</span></div>
        <div class="stat upload-box"><span class="label">主规则覆盖固件数</span><span class="value">{len(resolution.primary_firmware_ids)}</span></div>
        <div class="stat upload-box"><span class="label">补充规则覆盖固件数</span><span class="value">{len(resolution.supplemental_firmware_ids)}</span></div>
        <div class="stat upload-box"><span class="label">未覆盖固件数</span><span class="value">{len(resolution.unresolved_firmware_ids)}</span></div>
      </div>

      <div class="result-section info-box upload-box">
        <p><strong>命中模板数说明：</strong>输入模板 ID 中，能在当前映射表里找到的数量。</p>
        {missing}
        {unresolved}
      </div>

      <div class="result-section">
        <div class="section-title">下载文件</div>
        <div class="button-row">
          <a class="btn secondary" href="/download?token={regex_token}">下载正则文本</a>
          <a class="btn secondary" href="/download?token={report_token}">下载预测报告</a>
          <a class="btn secondary" href="/download?token={unresolved_token}">下载未覆盖固件清单</a>
        </div>
      </div>

      <div class="result-section">
        <div class="section-title">正则复制</div>
        <div class="regex-blocks">
        {regex_panels_html}
        </div>
      </div>
    </div>
    """


class FirmwareWebHandler(BaseHTTPRequestHandler):
    server_version = "FirebaseRegexToolHTTP/1.0"

    @property
    def state(self) -> AppState:
        return self.server.state  # type: ignore[attr-defined]

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send_html(render_page())
            return

        if parsed.path == "/download":
            query = parse_qs(parsed.query)
            token = query.get("token", [""])[0]
            path = self.state.downloads.get(token)
            if not path or not path.exists():
                self.send_error(HTTPStatus.NOT_FOUND, "Download not found")
                return
            self._send_file(path)
            return

        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self) -> None:
        try:
            form = cgi.FieldStorage(
                fp=self.rfile,
                headers=self.headers,
                environ={
                    "REQUEST_METHOD": "POST",
                    "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                },
            )
            result = self._process_form(form)
            regex_token = self.state.register_download(result.regex_output)
            report_token = self.state.register_download(result.report_output)
            unresolved_token = self.state.register_download(result.unresolved_output)
            self._send_html(
                render_page(
                    result=render_result(result, regex_token, report_token, unresolved_token)
                )
            )
        except Exception as exc:
            self._send_html(render_page(error=str(exc)), status=HTTPStatus.BAD_REQUEST)

    def _process_form(self, form: cgi.FieldStorage) -> FirebaseExportResult:
        run_dir = self.state.temp_dir / secrets.token_hex(8)
        run_dir.mkdir(parents=True, exist_ok=True)

        mapping_input = self._resolve_input_file(
            form=form,
            upload_name="mapping_upload",
            label="上新表盘与固件映射表",
            target_dir=run_dir,
        )
        watch_model_input = self._resolve_input_file(
            form=form,
            upload_name="watch_model_upload",
            label="watch_model 切面表",
            target_dir=run_dir,
        )

        template_mode = form.getfirst("template_mode", "all")
        template_ids: list[str] = []
        process_all = template_mode == "all"

        if template_mode == "manual":
            template_ids = split_ids(form.getfirst("template_ids", ""))
            if not template_ids:
                raise ValueError("当前是部分模板模式，请至少输入一个模板 ID。")

        brand = form.getfirst("brand", "MOY").strip() or "MOY"
        max_regex_length = 100000

        regex_output = run_dir / "firebase_watch_model_regex.txt"
        report_output = run_dir / "firebase_watch_model_prediction_report.md"
        unresolved_output = run_dir / "firebase_watch_model_unresolved_firmware.csv"

        return export_firebase_watch_model_regex(
            mapping_input=mapping_input,
            watch_model_input=watch_model_input,
            template_ids=template_ids,
            process_all=process_all,
            brand=brand,
            max_regex_length=max_regex_length,
            regex_output=regex_output,
            report_output=report_output,
            unresolved_output=unresolved_output,
        )

    def _resolve_input_file(
        self,
        *,
        form: cgi.FieldStorage,
        upload_name: str,
        label: str,
        target_dir: Path,
    ) -> Path:
        uploaded = form[upload_name] if upload_name in form else None
        if uploaded is not None and getattr(uploaded, "filename", ""):
            return save_uploaded_file(uploaded, target_dir)

        raise ValueError(f"请上传{label}。")

    def _send_html(self, content: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: Path) -> None:
        data = path.read_bytes()
        content_type, _ = mimetypes.guess_type(path.name)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    args = parse_args()
    state = AppState(WORKSPACE_DIR)
    server = ThreadingHTTPServer((args.host, args.port), FirmwareWebHandler)
    server.state = state  # type: ignore[attr-defined]
    url = f"http://{args.host}:{server.server_port}/"

    print("Firebase watch_model 正则导出工具已启动")
    print(f"访问地址: {url}")
    print("停止服务: 在当前终端按 Ctrl+C")

    if args.open_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
