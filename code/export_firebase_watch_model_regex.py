#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from collect_firmware_ids import (
    BASE_DIR,
    CollectResult,
    RegexBatch,
    apply_watch_model_stats_to_batches,
    collect_firmware_ids,
    iter_watch_model_stats,
    split_regex_batches,
    validate_regex_batches,
)


DEFAULT_REGEX_OUTPUT = BASE_DIR / "output" / "firebase_watch_model_regex.txt"
DEFAULT_REPORT_OUTPUT = BASE_DIR / "output" / "firebase_watch_model_prediction_report.md"
DEFAULT_UNRESOLVED_OUTPUT = BASE_DIR / "output" / "firebase_watch_model_unresolved_firmware.csv"

PRIMARY_TAIL_PATTERN = r"[0-9]-[0-9]+(?:\.[0-9]+)*"
SUPPLEMENTAL_TAIL_PATTERN = r"-[0-9]+(?:\.[0-9]+)*"
PRIMARY_SAMPLE_TAIL = "3-2.0.0"
SUPPLEMENTAL_SAMPLE_TAIL = "-2.0.0"


@dataclass
class FirmwareRuleResolution:
    primary_firmware_ids: list[str]
    supplemental_firmware_ids: list[str]
    unresolved_firmware_ids: list[str]


@dataclass
class FirebaseExportResult:
    mapping_input: Path
    watch_model_input: Path
    regex_output: Path
    report_output: Path
    unresolved_output: Path
    collect_result: CollectResult
    resolution: FirmwareRuleResolution
    primary_batches: list[RegexBatch]
    supplemental_batches: list[RegexBatch]
    predicted_user_count: int
    primary_validations: list[dict]
    supplemental_validations: list[dict]

    @property
    def regex_line_count(self) -> int:
        return len(self.primary_batches) + len(self.supplemental_batches)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Export paste-ready Firebase watch_model regex lines and predicted user counts."
        )
    )
    parser.add_argument(
        "--mapping-input",
        "--input",
        dest="mapping_input",
        required=True,
        help="Path to the current batch mapping file (.xlsx or .csv).",
    )
    parser.add_argument(
        "--template-ids",
        nargs="*",
        default=[],
        help=(
            "Optional template IDs to process. If omitted, the whole mapping file is treated as "
            "the current batch."
        ),
    )
    parser.add_argument(
        "--template-file",
        help="Optional path to a template ID file (.txt, .csv, .xlsx).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Force processing all rows in the mapping file.",
    )
    parser.add_argument(
        "--watch-model-input",
        required=True,
        help="Path to the watch_model stats slice (.xlsx or .csv).",
    )
    parser.add_argument(
        "--brand",
        default="MOY",
        help="Brand prefix used in watch_model. Default: %(default)s",
    )
    parser.add_argument(
        "--max-regex-length",
        type=int,
        default=300,
        help="Maximum length per regex line. Default: %(default)s",
    )
    parser.add_argument(
        "--regex-output",
        "--output",
        dest="regex_output",
        default=str(DEFAULT_REGEX_OUTPUT),
        help="Paste-ready regex output file (.txt). Default: %(default)s",
    )
    parser.add_argument(
        "--report-output",
        default=str(DEFAULT_REPORT_OUTPUT),
        help="Prediction report output file (.md). Default: %(default)s",
    )
    parser.add_argument(
        "--unresolved-output",
        default=str(DEFAULT_UNRESOLVED_OUTPUT),
        help="CSV output for firmware IDs not covered by current rules. Default: %(default)s",
    )
    return parser.parse_args()


def compile_watch_model_rules(brand: str) -> tuple[re.Pattern[str], re.Pattern[str]]:
    escaped_brand = re.escape(brand)
    primary = re.compile(rf"^{escaped_brand}-([A-Z0-9]{{3}}){PRIMARY_TAIL_PATTERN}$")
    supplemental = re.compile(rf"^{escaped_brand}-([A-Z0-9]{{3}}){SUPPLEMENTAL_TAIL_PATTERN}$")
    return primary, supplemental


def resolve_firmware_ids_by_rule(
    firmware_ids: Sequence[str],
    watch_model_input: Path | str,
    brand: str,
) -> FirmwareRuleResolution:
    target_ids = set(firmware_ids)
    primary_pattern, supplemental_pattern = compile_watch_model_rules(brand)

    primary_hits: set[str] = set()
    supplemental_hits: set[str] = set()

    for watch_model, _user_count in iter_watch_model_stats(watch_model_input):
        primary_match = primary_pattern.fullmatch(watch_model)
        if primary_match:
            firmware_id = primary_match.group(1)
            if firmware_id in target_ids:
                primary_hits.add(firmware_id)
            continue

        supplemental_match = supplemental_pattern.fullmatch(watch_model)
        if supplemental_match:
            firmware_id = supplemental_match.group(1)
            if firmware_id in target_ids:
                supplemental_hits.add(firmware_id)

    primary_firmware_ids = sorted(primary_hits)
    supplemental_firmware_ids = sorted(supplemental_hits - primary_hits)
    unresolved_firmware_ids = sorted(
        target_ids - set(primary_firmware_ids) - set(supplemental_firmware_ids)
    )

    return FirmwareRuleResolution(
        primary_firmware_ids=primary_firmware_ids,
        supplemental_firmware_ids=supplemental_firmware_ids,
        unresolved_firmware_ids=unresolved_firmware_ids,
    )


def build_rule_batches(
    firmware_ids: Sequence[str],
    brand: str,
    tail_pattern: str,
    max_regex_length: int,
    sample_tail: str,
    watch_model_input: Path | str,
) -> list[RegexBatch]:
    batches = split_regex_batches(
        firmware_ids=firmware_ids,
        brand=brand,
        tail_pattern=tail_pattern,
        max_length=max_regex_length,
        sample_tail=sample_tail,
    )
    apply_watch_model_stats_to_batches(batches, watch_model_input)
    return batches


def write_plain_regex_output(
    path: Path | str,
    primary_batches: Sequence[RegexBatch],
    supplemental_batches: Sequence[RegexBatch],
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    lines: list[str] = []
    for batch in primary_batches:
        lines.append(batch.regex)
    for batch in supplemental_batches:
        lines.append(batch.regex)

    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def write_unresolved_output(path: Path | str, firmware_ids: Sequence[str]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["firmware_id"])
        for firmware_id in firmware_ids:
            writer.writerow([firmware_id])


def write_report_output(
    path: Path | str,
    *,
    result: FirebaseExportResult,
    brand: str,
    max_regex_length: int,
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    collect_result = result.collect_result
    resolution = result.resolution
    all_validations = result.primary_validations + result.supplemental_validations
    all_positive_ok = all(item["positive_ok"] for item in all_validations) if all_validations else True
    all_negative_ok = all(item["negative_ok"] for item in all_validations) if all_validations else True

    lines = [
        "# Firebase watch_model 预测报告",
        "",
        "## 输入",
        "",
        f"- 上新表盘固件表：`{result.mapping_input}`",
        f"- watch_model 切面表：`{result.watch_model_input}`",
        "",
        "## 结果概览",
        "",
        f"- 品牌前缀：`{brand}`",
        f"- 单条正则最大长度：`{max_regex_length}`",
        f"- 请求模板数：`{len(collect_result.requested_template_ids)}`",
        f"- 命中模板数：`{len(collect_result.matched_template_ids)}`",
        f"- 未命中模板数：`{len(collect_result.missing_template_ids)}`",
        f"- 去重后固件数：`{len(collect_result.firmware_ids)}`",
        f"- 主规则可覆盖固件数：`{len(resolution.primary_firmware_ids)}`",
        f"- 补充规则可覆盖固件数：`{len(resolution.supplemental_firmware_ids)}`",
        f"- 当前未覆盖固件数：`{len(resolution.unresolved_firmware_ids)}`",
        f"- 预测关联用户数：`{result.predicted_user_count}`",
        f"- 生成正则条数：`{result.regex_line_count}`",
        f"- 本地校验 positive_ok：`{all_positive_ok}`",
        f"- 本地校验 negative_ok：`{all_negative_ok}`",
        "",
        "## 输出文件",
        "",
        f"- 正则文本：`{result.regex_output}`",
        f"- 预测报告：`{result.report_output}`",
        f"- 未覆盖固件：`{result.unresolved_output}`",
    ]

    if collect_result.missing_template_ids:
        preview = ", ".join(collect_result.missing_template_ids[:20])
        suffix = " ..." if len(collect_result.missing_template_ids) > 20 else ""
        lines.extend(["", f"- 未命中模板预览：`{preview}{suffix}`"])

    if resolution.unresolved_firmware_ids:
        preview = ", ".join(resolution.unresolved_firmware_ids[:30])
        suffix = " ..." if len(resolution.unresolved_firmware_ids) > 30 else ""
        lines.extend(["", f"- 未覆盖固件预览：`{preview}{suffix}`"])

    if result.primary_batches:
        lines.extend(["", "## 主规则批次", ""])
        for batch in result.primary_batches:
            lines.extend(
                [
                    f"- Batch {batch.batch_index}: firmware_count=`{len(batch.firmware_ids)}` regex_length=`{batch.regex_length}` expected_users=`{batch.expected_user_count}`",
                    f"- regex: `{batch.regex}`",
                ]
            )

    if result.supplemental_batches:
        lines.extend(["", "## 补充规则批次", ""])
        for batch in result.supplemental_batches:
            lines.extend(
                [
                    f"- Batch {batch.batch_index}: firmware_count=`{len(batch.firmware_ids)}` regex_length=`{batch.regex_length}` expected_users=`{batch.expected_user_count}`",
                    f"- regex: `{batch.regex}`",
                ]
            )

    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def export_firebase_watch_model_regex(
    *,
    mapping_input: Path | str,
    watch_model_input: Path | str,
    template_ids: Sequence[str] | None = None,
    template_file: Path | str | None = None,
    process_all: bool = False,
    brand: str = "MOY",
    max_regex_length: int = 300,
    regex_output: Path | str = DEFAULT_REGEX_OUTPUT,
    report_output: Path | str = DEFAULT_REPORT_OUTPUT,
    unresolved_output: Path | str = DEFAULT_UNRESOLVED_OUTPUT,
) -> FirebaseExportResult:
    if max_regex_length <= 0:
        raise ValueError("--max-regex-length must be greater than 0.")

    mapping_input = Path(mapping_input)
    watch_model_input = Path(watch_model_input)
    regex_output = Path(regex_output)
    report_output = Path(report_output)
    unresolved_output = Path(unresolved_output)

    collect_result = collect_firmware_ids(
        input_path=mapping_input,
        template_ids=template_ids,
        template_file=template_file,
        process_all=process_all,
    )

    resolution = resolve_firmware_ids_by_rule(
        firmware_ids=collect_result.firmware_ids,
        watch_model_input=watch_model_input,
        brand=brand,
    )

    primary_batches = build_rule_batches(
        firmware_ids=resolution.primary_firmware_ids,
        brand=brand,
        tail_pattern=PRIMARY_TAIL_PATTERN,
        max_regex_length=max_regex_length,
        sample_tail=PRIMARY_SAMPLE_TAIL,
        watch_model_input=watch_model_input,
    )
    supplemental_batches = build_rule_batches(
        firmware_ids=resolution.supplemental_firmware_ids,
        brand=brand,
        tail_pattern=SUPPLEMENTAL_TAIL_PATTERN,
        max_regex_length=max_regex_length,
        sample_tail=SUPPLEMENTAL_SAMPLE_TAIL,
        watch_model_input=watch_model_input,
    )

    primary_validations = validate_regex_batches(primary_batches)
    supplemental_validations = validate_regex_batches(supplemental_batches)
    predicted_user_count = sum(batch.expected_user_count for batch in primary_batches) + sum(
        batch.expected_user_count for batch in supplemental_batches
    )

    export_result = FirebaseExportResult(
        mapping_input=mapping_input,
        watch_model_input=watch_model_input,
        regex_output=regex_output,
        report_output=report_output,
        unresolved_output=unresolved_output,
        collect_result=collect_result,
        resolution=resolution,
        primary_batches=primary_batches,
        supplemental_batches=supplemental_batches,
        predicted_user_count=predicted_user_count,
        primary_validations=primary_validations,
        supplemental_validations=supplemental_validations,
    )

    write_plain_regex_output(regex_output, primary_batches, supplemental_batches)
    write_unresolved_output(unresolved_output, resolution.unresolved_firmware_ids)
    write_report_output(
        report_output,
        result=export_result,
        brand=brand,
        max_regex_length=max_regex_length,
    )
    return export_result


def main() -> None:
    args = parse_args()
    export_result = export_firebase_watch_model_regex(
        mapping_input=args.mapping_input,
        watch_model_input=args.watch_model_input,
        template_ids=args.template_ids,
        template_file=args.template_file,
        process_all=args.all,
        brand=args.brand,
        max_regex_length=args.max_regex_length,
        regex_output=args.regex_output,
        report_output=args.report_output,
        unresolved_output=args.unresolved_output,
    )

    collect_result = export_result.collect_result
    resolution = export_result.resolution
    print(f"Regex output file: {export_result.regex_output}")
    print(f"Report output file: {export_result.report_output}")
    print(f"Unresolved firmware file: {export_result.unresolved_output}")
    print(f"Requested template IDs: {len(collect_result.requested_template_ids)}")
    print(f"Matched template IDs: {len(collect_result.matched_template_ids)}")
    print(f"Missing template IDs: {len(collect_result.missing_template_ids)}")
    print(f"Deduped firmware IDs: {len(collect_result.firmware_ids)}")
    print(f"Primary-rule firmware IDs: {len(resolution.primary_firmware_ids)}")
    print(f"Supplemental-rule firmware IDs: {len(resolution.supplemental_firmware_ids)}")
    print(f"Unresolved firmware IDs: {len(resolution.unresolved_firmware_ids)}")
    print(f"Predicted users: {export_result.predicted_user_count}")
    print(f"Regex line count: {export_result.regex_line_count}")


if __name__ == "__main__":
    main()
