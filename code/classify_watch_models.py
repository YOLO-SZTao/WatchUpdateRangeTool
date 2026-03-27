#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from collect_firmware_ids import BASE_DIR, collect_firmware_ids, iter_watch_model_stats


SOURCE_FIRMWARE_FILE = BASE_DIR / "source" / "其他表盘模板对应firmware.xlsx"
SOURCE_WATCH_MODEL_FILE = BASE_DIR / "source" / "bq-results-20260327-024315-1774579419407.xlsx"
CLASSIFICATION_DIR = BASE_DIR / "classification"

PRIMARY_RULE = re.compile(r"^MOY-([A-Z0-9]{3})([0-9])-([0-9]+(?:\.[0-9]+)*)$")
SUPPLEMENTAL_RULE = re.compile(r"^MOY-([A-Z0-9]{3})-([0-9]+(?:\.[0-9]+)*)$")
SUSPECTED_PREFIX_RULE = re.compile(r"^MOY-([A-Z0-9])([A-Z0-9]{3})-([0-9]+(?:\.[0-9]+)*)$")


def classify_watch_model(watch_model: str, firmware_ids: set[str]) -> tuple[str, dict]:
    primary_match = PRIMARY_RULE.fullmatch(watch_model)
    if primary_match:
        firmware_id = primary_match.group(1)
        if firmware_id in firmware_ids:
            return (
                "1_primary_rule",
                {
                    "matched_firmware_id": firmware_id,
                    "middle_segment": primary_match.group(1) + primary_match.group(2),
                    "version": primary_match.group(3),
                    "rule_note": "MOY-固件+数字-版本",
                },
            )

    supplemental_match = SUPPLEMENTAL_RULE.fullmatch(watch_model)
    if supplemental_match:
        firmware_id = supplemental_match.group(1)
        if firmware_id in firmware_ids:
            return (
                "2_supplemental_rule",
                {
                    "matched_firmware_id": firmware_id,
                    "middle_segment": supplemental_match.group(1),
                    "version": supplemental_match.group(2),
                    "rule_note": "MOY-固件-版本",
                },
            )

    suspected_match = SUSPECTED_PREFIX_RULE.fullmatch(watch_model)
    if suspected_match:
        firmware_id = suspected_match.group(2)
        if firmware_id in firmware_ids:
            return (
                "3_suspected_prefix_rule",
                {
                    "matched_firmware_id": firmware_id,
                    "middle_segment": suspected_match.group(1) + suspected_match.group(2),
                    "prefix_char": suspected_match.group(1),
                    "version": suspected_match.group(3),
                    "rule_note": "MOY-前缀+固件-版本",
                },
            )

    if watch_model.startswith("MOY-"):
        return (
            "4_other_moy_prefix",
            {
            "matched_firmware_id": "",
            "middle_segment": watch_model.split("-", 2)[1] if watch_model.count("-") >= 2 else "",
            "version": watch_model.rsplit("-", 1)[1] if "-" in watch_model else "",
            "prefix_char": "",
            "rule_note": "MOY开头，但不符合前三种规则",
        },
        )

    return (
        "5_non_moy_prefix",
        {
            "matched_firmware_id": "",
            "middle_segment": watch_model.split("-", 1)[0] if "-" in watch_model else watch_model,
            "version": watch_model.rsplit("-", 1)[1] if "-" in watch_model else "",
            "prefix_char": "",
            "rule_note": "不是MOY开头",
        },
    )


def write_category_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "watch_model",
        "distinct_user_count",
        "matched_firmware_id",
        "middle_segment",
        "version",
        "prefix_char",
        "rule_note",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    firmware_ids = set(collect_firmware_ids(SOURCE_FIRMWARE_FILE, process_all=True).firmware_ids)
    watch_model_rows = list(iter_watch_model_stats(SOURCE_WATCH_MODEL_FILE))

    category_rows: dict[str, list[dict]] = {
        "1_primary_rule": [],
        "2_supplemental_rule": [],
        "3_suspected_prefix_rule": [],
        "4_other_moy_prefix": [],
        "5_non_moy_prefix": [],
    }

    for watch_model, user_count in watch_model_rows:
        category, detail = classify_watch_model(watch_model, firmware_ids)
        row = {
            "watch_model": watch_model,
            "distinct_user_count": user_count,
            "matched_firmware_id": detail.get("matched_firmware_id", ""),
            "middle_segment": detail.get("middle_segment", ""),
            "version": detail.get("version", ""),
            "prefix_char": detail.get("prefix_char", ""),
            "rule_note": detail.get("rule_note", ""),
        }
        category_rows[category].append(row)

    file_map = {
        "1_primary_rule": "1_primary_rule.csv",
        "2_supplemental_rule": "2_supplemental_rule.csv",
        "3_suspected_prefix_rule": "3_suspected_prefix_rule.csv",
        "4_other_moy_prefix": "4_other_moy_prefix.csv",
        "5_non_moy_prefix": "5_non_moy_prefix.csv",
    }

    summary = {}
    for category, rows in category_rows.items():
        output_path = CLASSIFICATION_DIR / file_map[category]
        write_category_csv(output_path, rows)
        summary[category] = {
            "file": str(output_path),
            "row_count": len(rows),
            "user_count_sum": sum(int(row["distinct_user_count"]) for row in rows),
            "preview": rows[:10],
        }

    summary_path = CLASSIFICATION_DIR / "summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    readme_path = CLASSIFICATION_DIR / "README.md"
    readme_path.write_text(
        "\n".join(
            [
                "# watch_model 分类结果",
                "",
                "分类规则：",
                "",
                "1. 主规则：`MOY-固件+数字-版本`",
                "2. 补充规则：`MOY-固件-版本`",
                "3. 疑似规则：`MOY-前缀+固件-版本`",
                "4. 其他 `MOY-` 开头",
                "5. 非 `MOY-` 开头",
                "",
                "输出文件：",
                "",
                "- [1_primary_rule.csv](/Users/tom/Documents/data_processing/classification/1_primary_rule.csv)",
                "- [2_supplemental_rule.csv](/Users/tom/Documents/data_processing/classification/2_supplemental_rule.csv)",
                "- [3_suspected_prefix_rule.csv](/Users/tom/Documents/data_processing/classification/3_suspected_prefix_rule.csv)",
                "- [4_other_moy_prefix.csv](/Users/tom/Documents/data_processing/classification/4_other_moy_prefix.csv)",
                "- [5_non_moy_prefix.csv](/Users/tom/Documents/data_processing/classification/5_non_moy_prefix.csv)",
                "- [summary.json](/Users/tom/Documents/data_processing/classification/summary.json)",
                "",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    print(CLASSIFICATION_DIR)
    for category, item in summary.items():
        print(category, item["row_count"], item["user_count_sum"])


if __name__ == "__main__":
    main()
