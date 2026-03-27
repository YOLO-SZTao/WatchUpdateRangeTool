# Mentor 交付说明

## 交付内容

本次交付的是一个本地可运行的小工具，用于把“某次上新的表盘与固件映射表”转换成：

1. 可直接复制到 Firebase 控制台的 `watch_model` 正则文本
2. 基于 Firebase `watch_model` 切面表计算出的理论预测关联用户数报告

工具不依赖固定历史数据。每次运行动态接收两份输入文件：

- 上新表盘与固件映射表
- Firebase `watch_model` 切面表

## 推荐使用方式

推荐直接使用浏览器版：

- 启动脚本：[launch_firmware_tool.command](/Users/tom/Documents/data_processing/app/launch_firmware_tool.command)
- Windows 启动脚本：[launch_firmware_tool.bat](/Users/tom/Documents/data_processing/app/launch_firmware_tool.bat)

启动后页面会要求上传两份 Excel：

1. 上新表盘与固件映射表
2. `watch_model` 切面表

点击生成后会下载三份文件：

1. 正则文本 `.txt`
2. 预测报告 `.md`
3. 未覆盖固件清单 `.csv`

其中前两份是主要交付物。

## 命令行入口

如果需要脚本化运行，可使用：

- 核心脚本：[export_firebase_watch_model_regex.py](/Users/tom/Documents/data_processing/code/export_firebase_watch_model_regex.py)

示例：

```bash
python3 /Users/tom/Documents/data_processing/code/export_firebase_watch_model_regex.py \
  --mapping-input /path/to/current_batch_mapping.xlsx \
  --watch-model-input /path/to/firebase_watch_model_slice.xlsx \
  --regex-output /path/to/firebase_watch_model_regex.txt \
  --report-output /path/to/firebase_watch_model_prediction_report.md
```

## 当前规则口径

当前工具按两层规则覆盖 `watch_model`：

1. 主规则  
   `MOY-固件[1位数字]-版本`

2. 补充规则  
   `MOY-固件-版本`

同一个固件如果同时满足两套规则，优先归到主规则，避免重复覆盖。

## 主要输出解释

### 1. 正则文本

- 每行一条合法正则
- 不带标题和注释
- 可以直接复制到 Firebase 控制台

### 2. 预测报告

会包含这些关键数字：

- 去重后固件数
- 主规则可覆盖固件数
- 补充规则可覆盖固件数
- 当前未覆盖固件数
- 预测关联用户数
- 生成正则条数

### 3. 未覆盖固件清单

这些固件没有被当前两套规则覆盖，需要后续继续做规则分析或人工判断。

## 仓库说明

- 代码和文档是当前交付内容
- `output/` 是运行输出目录
- `classification/` 预留给后续分类分析
- 历史实验结果已经移动到 `archive/`，不属于当前交付物

## 补充说明

- 浏览器版优先，因为当前机器上的 Tk 图形库兼容性不稳定
- 当前实现已经支持“整份映射表就是本次上新范围”以及“在映射表中进一步筛模板 ID”两种模式
- 如果后续 Firebase 规则发生变化，优先调整 [export_firebase_watch_model_regex.py](/Users/tom/Documents/data_processing/code/export_firebase_watch_model_regex.py) 中的匹配规则即可
