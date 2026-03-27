# 本地验证流程

## 目标

验证当前交付版本的工具，能够完成以下链路：

1. 读取上新表盘与固件映射表
2. 对固件去重
3. 读取 Firebase `watch_model` 切面表
4. 预测理论关联用户数
5. 生成可直接贴到 Firebase 控制台的正则文本

## 推荐验证方式

优先用浏览器版做完整验证，因为这是当前推荐交付入口。

启动方式：

```bash
/Users/tom/Documents/data_processing/app/launch_firmware_tool.command
```

如果浏览器没有自动打开，可以手动访问终端里打印的本地地址。

## 本次准备好的测试样本

### 1. 映射表样本

[sample_batch_mapping_2026-03-27.xlsx](/Users/tom/Documents/data_processing/source/test_samples/sample_batch_mapping_2026-03-27.xlsx)

### 2. watch_model 切面样本

[sample_watch_model_slice_2026-03-27.xlsx](/Users/tom/Documents/data_processing/source/test_samples/sample_watch_model_slice_2026-03-27.xlsx)

### 3. 样本说明

[sample_manifest_2026-03-27.md](/Users/tom/Documents/data_processing/source/test_samples/sample_manifest_2026-03-27.md)

本次样本参数：

- 随机种子：`20260327`
- 抽样模板 ID：`28, 31, 101, 132`
- 映射表样本行数：`4`
- 去重后固件数：`242`
- watch_model 样本命中行数：`160`
- watch_model 样本噪声行数：`25`

## 浏览器版验证步骤

1. 启动浏览器工具
2. 在“上新表盘与固件映射表”里上传 [sample_batch_mapping_2026-03-27.xlsx](/Users/tom/Documents/data_processing/source/test_samples/sample_batch_mapping_2026-03-27.xlsx)
3. 在“watch_model 切面表”里上传 [sample_watch_model_slice_2026-03-27.xlsx](/Users/tom/Documents/data_processing/source/test_samples/sample_watch_model_slice_2026-03-27.xlsx)
4. 模板范围保持默认
   因为这份样本映射表本身就代表一个完整小批次
5. 品牌前缀保持 `MOY`
6. 单条正则最大长度保持 `300`
7. 点击“生成 Firebase 正则与预测报告”
8. 下载三份输出文件：
   - 正则文本
   - 预测报告
   - 未覆盖固件清单

## 你应该看到的预期结果

用这组样本跑当前工具时，预期结果是：

- 请求模板数：`4`
- 命中模板数：`4`
- 未命中模板数：`0`
- 去重后固件数：`242`
- 主规则可覆盖固件数：`101`
- 补充规则可覆盖固件数：`0`
- 当前未覆盖固件数：`141`
- 预测关联用户数：`84796`
- 生成正则条数：`2`

如果页面或报告里的核心数字和上面一致，就说明整条流程是通的。

## 输出文件检查点

### 正则文本 `.txt`

检查点：

- 文件非空
- 每行一条正则
- 没有说明性文字
- 第一行应该类似：

```text
^MOY-(?:...)
```

### 预测报告 `.md`

检查点：

- 能看到“去重后固件数”
- 能看到“主规则可覆盖固件数”
- 能看到“预测关联用户数”
- 能看到“生成正则条数”

### 未覆盖固件清单 `.csv`

检查点：

- 第一列是 `firmware_id`
- 文件非空
- 说明当前规则还没有覆盖到全部固件

## 命令行验证方式

如果你想绕开浏览器页面，也可以直接运行：

```bash
python3 /Users/tom/Documents/data_processing/code/export_firebase_watch_model_regex.py \
  --mapping-input /Users/tom/Documents/data_processing/source/test_samples/sample_batch_mapping_2026-03-27.xlsx \
  --watch-model-input /Users/tom/Documents/data_processing/source/test_samples/sample_watch_model_slice_2026-03-27.xlsx \
  --regex-output /tmp/firebase_watch_model_regex_sample.txt \
  --report-output /tmp/firebase_watch_model_prediction_report_sample.md \
  --unresolved-output /tmp/firebase_watch_model_unresolved_sample.csv
```

命令行预期输出：

- Deduped firmware IDs: `242`
- Primary-rule firmware IDs: `101`
- Supplemental-rule firmware IDs: `0`
- Unresolved firmware IDs: `141`
- Predicted users: `84796`
- Regex line count: `2`
