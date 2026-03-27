# Firebase watch_model 触达工具

## 交付目标

这个仓库当前交付的是一套可复用工具，用于处理“某一次上新的表盘与固件范围”，并结合某个时间点的 Firebase `watch_model` 切面，产出：

1. 可直接复制到 Firebase 控制台的正则文本
2. 理论预测关联用户数报告

它不依赖固定的历史输入文件。每次运行都动态传入两份 Excel：

- 上新表盘与固件映射表
- Firebase `watch_model` 切面表

## 目录结构

- 代码：[/Users/tom/Documents/data_processing/code](/Users/tom/Documents/data_processing/code)
- 文档：[/Users/tom/Documents/data_processing/doc](/Users/tom/Documents/data_processing/doc)
- 数据源：[/Users/tom/Documents/data_processing/source](/Users/tom/Documents/data_processing/source)
- 运行输出：[/Users/tom/Documents/data_processing/output](/Users/tom/Documents/data_processing/output)
- 分类分析目录：[/Users/tom/Documents/data_processing/classification](/Users/tom/Documents/data_processing/classification)
- 应用入口：[/Users/tom/Documents/data_processing/app](/Users/tom/Documents/data_processing/app)
- 历史归档：`archive/YYYY-MM-DD/`

主要文件：

- 固件去重核心：[collect_firmware_ids.py](/Users/tom/Documents/data_processing/code/collect_firmware_ids.py)
- Firebase 导出核心：[export_firebase_watch_model_regex.py](/Users/tom/Documents/data_processing/code/export_firebase_watch_model_regex.py)
- 浏览器入口：[collect_firmware_ids_web.py](/Users/tom/Documents/data_processing/app/collect_firmware_ids_web.py)
- 浏览器启动脚本：[launch_firmware_tool.command](/Users/tom/Documents/data_processing/app/launch_firmware_tool.command)
- Windows 启动脚本：[launch_firmware_tool.bat](/Users/tom/Documents/data_processing/app/launch_firmware_tool.bat)
- 本地验证文档：[local_validation.md](/Users/tom/Documents/data_processing/doc/local_validation.md)

## 业务流程

每次运行处理一个“上新批次”：

1. 读取上新表盘与固件映射表
2. 对固件做去重，得到本次固件范围
3. 用 Firebase `watch_model` 切面表估算理论可覆盖用户数
4. 生成可直接用于 Firebase 控制台的正则表达式

如果映射表本身就是本次上新范围，不需要额外筛模板。  
如果映射表里还包含更多模板，也支持进一步传入模板 ID 或模板文件筛选。

## 当前规则

当前按两层规则覆盖 `watch_model`：

1. 主规则  
   `MOY-固件[1位数字]-版本`

2. 补充规则  
   `MOY-固件-版本`

如果同一个固件同时满足两套规则，优先归到主规则，避免重复覆盖。

输出正则文本时：

- 每行一条合法正则
- 不带标题
- 不带注释
- 可以直接复制到 Firebase 控制台

## 交付物

每次运行会生成三份文件，其中前两份是主要交付物：

1. 正则文本 `.txt`  
   可直接复制到 Firebase 控制台

2. 预测报告 `.md`  
   包含：
   - 去重后固件数
   - 主规则可覆盖固件数
   - 补充规则可覆盖固件数
   - 当前未覆盖固件数
   - 预测关联用户数
   - 正则条数

3. 未覆盖固件清单 `.csv`  
   用于后续人工分析

## 浏览器使用

推荐直接双击：

[launch_firmware_tool.command](/Users/tom/Documents/data_processing/app/launch_firmware_tool.command)

如果在 Windows 上使用，双击：

[launch_firmware_tool.bat](/Users/tom/Documents/data_processing/app/launch_firmware_tool.bat)

也可以命令行运行：

```bash
/usr/bin/python3 /Users/tom/Documents/data_processing/app/collect_firmware_ids_web.py --open-browser
```

Windows 命令行也可以运行：

```bat
py -3 \Users\tom\Documents\data_processing\app\collect_firmware_ids_web.py --open-browser
```

页面主流程：

1. 上传“上新表盘与固件映射表”
2. 上传“watch_model 切面表”
3. 点击“生成 Firebase 正则与预测报告”
4. 下载结果文件

页面支持拖入或选择文件，也支持填写本地路径。

默认主流程会把整份映射表视为“本次上新范围”。  
如果确实需要只处理部分模板，也可以在页面中切换到：

- 手动输入模板 ID
- 从模板文件导入模板 ID

## 命令行使用

最常用用法：

```bash
python3 /Users/tom/Documents/data_processing/code/export_firebase_watch_model_regex.py \
  --mapping-input /path/to/current_batch_mapping.xlsx \
  --watch-model-input /path/to/firebase_watch_model_slice.xlsx \
  --regex-output /path/to/firebase_watch_model_regex.txt \
  --report-output /path/to/firebase_watch_model_prediction_report.md
```

如果只处理部分模板：

```bash
python3 /Users/tom/Documents/data_processing/code/export_firebase_watch_model_regex.py \
  --mapping-input /path/to/current_batch_mapping.xlsx \
  --watch-model-input /path/to/firebase_watch_model_slice.xlsx \
  --template-ids 123 456 789 \
  --regex-output /path/to/firebase_watch_model_regex.txt \
  --report-output /path/to/firebase_watch_model_prediction_report.md
```

从模板文件导入：

```bash
python3 /Users/tom/Documents/data_processing/code/export_firebase_watch_model_regex.py \
  --mapping-input /path/to/current_batch_mapping.xlsx \
  --watch-model-input /path/to/firebase_watch_model_slice.xlsx \
  --template-file /path/to/template_ids.xlsx \
  --regex-output /path/to/firebase_watch_model_regex.txt \
  --report-output /path/to/firebase_watch_model_prediction_report.md
```

## 关键参数

- `--mapping-input`
  上新表盘与固件映射表，必填

- `--watch-model-input`
  Firebase `watch_model` 切面表，必填

- `--template-ids`
  可选，仅当映射表里还需要进一步筛模板时使用

- `--template-file`
  可选，支持 `.txt`、`.csv`、`.xlsx`

- `--brand`
  `watch_model` 品牌前缀，默认 `MOY`

- `--max-regex-length`
  单条正则最大长度，默认 `300`

- `--regex-output`
  输出正则文本路径

- `--report-output`
  输出预测报告路径

- `--unresolved-output`
  输出未覆盖固件清单路径

## 实现说明

### 固件去重

`collect_firmware_ids()` 使用流式扫描：

1. 顺序读取映射表
2. 命中目标模板时，将固件加入 `set`
3. 扫描结束后输出去重结果

### 用户量预测

`export_firebase_watch_model_regex.py` 会：

1. 从上新映射表得到去重固件范围
2. 扫描 `watch_model` 切面表
3. 判断每个固件是否能被主规则或补充规则覆盖
4. 汇总对应 `watch_model` 的用户数量
5. 得到理论预测关联用户数

### 正则输出

工具会按最大长度自动分批。

例如输出文本可能是：

```text
^MOY-(?:JS4|VCA|DPT)(?:[0-9]-[0-9]+(?:\.[0-9]+)*)$
^MOY-(?:JW3|JE3)(?:-[0-9]+(?:\.[0-9]+)*)$
```

第一条是主规则批次，第二条是补充规则批次。

## 归档说明

`output/` 和 `classification/` 当前只保留干净的交付目录结构。  
历史实验结果、分析中间产物、旧版样例输出已经统一移动到按日期归档的目录中，例如：

- `archive/2026-03-27/output/`
- `archive/2026-03-27/classification/`

这些归档内容用于内部追溯，不属于当前交付物。
