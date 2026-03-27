#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, List, Sequence, Set
import xml.etree.ElementTree as ET


BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_FILE = BASE_DIR / "source" / "其他表盘模板对应firmware.xlsx"
DEFAULT_OUTPUT_FILE = BASE_DIR / "output" / "deduped_firmware_ids.txt"
XML_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pkg": "http://schemas.openxmlformats.org/package/2006/relationships",
}
SPLIT_PATTERN = re.compile(r"[,，;；、\s]+")
CELL_REF_PATTERN = re.compile(r"([A-Z]+)(\d+)")
TEXT_FILE_SUFFIXES = {".txt", ".list"}


@dataclass
class CollectResult:
    input_file: Path
    output_file: Path | None
    valid_mapping_rows: int
    unique_template_ids_in_mapping: int
    requested_template_ids: List[str]
    matched_template_ids: List[str]
    missing_template_ids: List[str]
    firmware_ids: List[str]


@dataclass
class RegexBatch:
    batch_index: int
    firmware_ids: List[str]
    regex: str
    regex_length: int
    sample_matches: List[str]
    sample_non_matches: List[str]
    expected_user_count: int = 0
    matched_watch_model_count: int = 0
    matched_watch_model_preview: List[str] | None = None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect deduplicated firmware IDs for a batch of template IDs."
    )
    parser.add_argument(
        "--input",
        default=str(DEFAULT_INPUT_FILE),
        help="Path to the mapping file (.xlsx or .csv). Default: %(default)s",
    )
    parser.add_argument(
        "--template-ids",
        nargs="*",
        default=[],
        help="Template IDs to process. Supports comma-separated and/or space-separated input.",
    )
    parser.add_argument(
        "--template-file",
        help="Optional path to a template ID file (.txt, .csv, .xlsx).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Process all template IDs in the mapping file.",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT_FILE),
        help="Path to the output file. Supports .txt and .csv. Default: %(default)s",
    )
    parser.add_argument(
        "--regex-output",
        help="Optional path to write watch_model regex batches (.txt, .json, or .md).",
    )
    parser.add_argument(
        "--regex-max-length",
        type=int,
        help="Optional max length per regex batch. If omitted, all firmware IDs go into one regex.",
    )
    parser.add_argument(
        "--regex-brand",
        default="MOY",
        help="Brand prefix used in watch_model, for example MOY. Default: %(default)s",
    )
    parser.add_argument(
        "--regex-tail-pattern",
        default=r"[0-9]-[0-9]+(?:\.[0-9]+)*",
        help="Regex after firmware code in watch_model, for example digit-version. Default: %(default)s",
    )
    parser.add_argument(
        "--regex-sample-tail",
        default="3-2.0.0",
        help="Suffix used when generating local regex test samples. Default: %(default)s",
    )
    parser.add_argument(
        "--regex-experiment-lengths",
        help="Optional comma-separated length caps for batch-size experiments, for example 200,400,800.",
    )
    parser.add_argument(
        "--watch-model-stats-input",
        help="Optional watch_model stats table (.xlsx or .csv) used to estimate expected user counts.",
    )
    parser.add_argument(
        "--watch-model-sample-count",
        type=int,
        default=5,
        help="How many single-firmware sample regex suggestions to print when stats input is provided. Default: %(default)s",
    )
    return parser.parse_args()


def excel_col_to_index(cell_ref: str) -> int:
    match = CELL_REF_PATTERN.fullmatch(cell_ref)
    if not match:
        raise ValueError(f"Unsupported cell reference: {cell_ref}")

    letters = match.group(1)
    value = 0
    for char in letters:
        value = value * 26 + (ord(char) - ord("A") + 1)
    return value - 1


def normalize_id(value: str) -> str:
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def split_ids(value: str) -> List[str]:
    return [normalize_id(item) for item in SPLIT_PATTERN.split(value) if item.strip()]


def read_shared_strings(xlsx: zipfile.ZipFile) -> List[str]:
    shared_path = "xl/sharedStrings.xml"
    if shared_path not in xlsx.namelist():
        return []

    root = ET.fromstring(xlsx.read(shared_path))
    result: List[str] = []
    for item in root.findall("main:si", XML_NS):
        text = "".join(node.text or "" for node in item.findall(".//main:t", XML_NS))
        result.append(text)
    return result


def first_sheet_path(xlsx: zipfile.ZipFile) -> str:
    workbook_root = ET.fromstring(xlsx.read("xl/workbook.xml"))
    sheets = workbook_root.find("main:sheets", XML_NS)
    if sheets is None or not list(sheets):
        raise ValueError("No worksheet found in workbook.")

    first_sheet = list(sheets)[0]
    rel_id = first_sheet.get(f"{{{XML_NS['rel']}}}id")
    if not rel_id:
        raise ValueError("Worksheet relationship ID is missing.")

    rels_root = ET.fromstring(xlsx.read("xl/_rels/workbook.xml.rels"))
    for rel in rels_root.findall("pkg:Relationship", XML_NS):
        if rel.get("Id") == rel_id:
            target = rel.get("Target")
            if target:
                return f"xl/{target}"
            break

    raise ValueError("Could not resolve worksheet path.")


def cell_text(cell: ET.Element, shared_strings: Sequence[str]) -> str:
    cell_type = cell.get("t")
    if cell_type == "inlineStr":
        return "".join(node.text or "" for node in cell.findall(".//main:t", XML_NS))

    value_node = cell.find("main:v", XML_NS)
    if value_node is None or value_node.text is None:
        return ""

    value = value_node.text
    if cell_type == "s":
        return shared_strings[int(value)]
    return value


def iter_xlsx_rows(path: Path) -> Iterator[List[str]]:
    row_tag = f"{{{XML_NS['main']}}}row"
    cell_tag = f"{{{XML_NS['main']}}}c"

    with zipfile.ZipFile(path) as xlsx:
        shared_strings = read_shared_strings(xlsx)
        sheet_xml_path = first_sheet_path(xlsx)
        with xlsx.open(sheet_xml_path) as sheet_stream:
            for _, row in ET.iterparse(sheet_stream, events=("end",)):
                if row.tag != row_tag:
                    continue

                row_values: dict[int, str] = {}
                for cell in row.findall(cell_tag):
                    ref = cell.get("r")
                    if not ref:
                        continue
                    col_idx = excel_col_to_index(ref)
                    row_values[col_idx] = cell_text(cell, shared_strings)

                if row_values:
                    max_idx = max(row_values)
                    yield [row_values.get(idx, "").strip() for idx in range(max_idx + 1)]
                else:
                    yield []

                row.clear()


def iter_csv_rows(path: Path) -> Iterator[List[str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        yield from csv.reader(handle)


def iter_rows(path: Path | str) -> Iterator[List[str]]:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        yield from iter_xlsx_rows(path)
        return
    if suffix == ".csv":
        yield from iter_csv_rows(path)
        return
    raise ValueError(f"Unsupported file type: {path.suffix}")


def read_rows(path: Path | str) -> List[List[str]]:
    return list(iter_rows(path))


def looks_like_header(first_row: Sequence[str]) -> bool:
    if len(first_row) < 2:
        return False
    left = first_row[0].strip().lower()
    right = first_row[1].strip().lower()
    return ("tpl" in left or "template" in left) and "firmware" in right


def is_template_header(value: str) -> bool:
    text = str(value).strip().lower().replace(" ", "").replace("-", "").replace(".", "")
    if not text:
        return False
    return (
        ("tpl" in text and "id" in text)
        or ("template" in text and "id" in text)
        or ("模板" in text and "id" in text)
    )


def is_ignorable_template_token(value: str) -> bool:
    text = normalize_id(value).strip()
    if not text:
        return True
    return is_template_header(text) or text.lower() in {"id", "tpl", "template"}


def load_template_ids_from_rows(rows: Sequence[Sequence[str]]) -> List[str]:
    if not rows:
        return []

    header_columns = [idx for idx, value in enumerate(rows[0]) if is_template_header(value)]
    non_empty_header_count = sum(1 for value in rows[0] if str(value).strip())
    data_rows = rows[1:] if header_columns else rows

    template_ids: List[str] = []
    for row in data_rows:
        if header_columns:
            if len(header_columns) == 1 and non_empty_header_count == 1:
                candidate_cells = row
            else:
                candidate_cells = [row[idx] for idx in header_columns if idx < len(row)]
        else:
            candidate_cells = row

        for cell in candidate_cells:
            for item in split_ids(str(cell)):
                if not is_ignorable_template_token(item):
                    template_ids.append(item)
    return template_ids


def load_template_ids_from_file(path: Path | str) -> List[str]:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in TEXT_FILE_SUFFIXES:
        return [item for item in split_ids(path.read_text(encoding="utf-8-sig")) if item]
    if suffix in {".csv", ".xlsx"}:
        return load_template_ids_from_rows(read_rows(path))
    raise ValueError(
        f"Unsupported template file type: {path.suffix}. Use .txt, .csv, or .xlsx."
    )


def dedupe_preserve_order(items: Iterable[str]) -> List[str]:
    return list(dict.fromkeys(normalize_id(item) for item in items if str(item).strip()))


def write_output(path: Path | str, firmware_ids: Sequence[str]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["firmware_id"])
            for firmware_id in firmware_ids:
                writer.writerow([firmware_id])
        return

    if suffix in {"", ".txt"}:
        path.write_text("\n".join(firmware_ids) + ("\n" if firmware_ids else ""), encoding="utf-8")
        return

    raise ValueError(f"Unsupported output file type: {path.suffix}. Use .txt or .csv.")


def parse_int_list(value: str | None) -> List[int]:
    if not value:
        return []
    result: List[int] = []
    for item in split_ids(value):
        try:
            result.append(int(item))
        except ValueError as exc:
            raise ValueError(f"Invalid integer value in list: {item}") from exc
    return result


def build_watch_model_regex(
    firmware_ids: Sequence[str],
    brand: str,
    tail_pattern: str,
) -> str:
    if not firmware_ids:
        raise ValueError("Cannot build a regex for an empty firmware list.")
    escaped_brand = re.escape(brand)
    firmware_part = "|".join(re.escape(firmware_id) for firmware_id in firmware_ids)
    return rf"^{escaped_brand}-(?:{firmware_part})(?:{tail_pattern})$"


def split_regex_batches(
    firmware_ids: Sequence[str],
    brand: str,
    tail_pattern: str,
    max_length: int | None,
    sample_tail: str,
) -> List[RegexBatch]:
    if not firmware_ids:
        return []

    if max_length is not None and max_length <= 0:
        raise ValueError("--regex-max-length must be greater than 0.")

    batches: List[RegexBatch] = []
    current_ids: List[str] = []

    def finalize(batch_ids: List[str]) -> RegexBatch:
        regex = build_watch_model_regex(batch_ids, brand, tail_pattern)
        next_index = len(batches) + 1
        sample_matches = [f"{brand}-{firmware_id}{sample_tail}" for firmware_id in batch_ids[:3]]
        sample_non_matches = [
            f"{brand}-ZZZ{sample_tail}",
            f"OTHER-{batch_ids[0]}{sample_tail}",
            f"{brand}-{batch_ids[0]}x-2.0.0",
        ]
        return RegexBatch(
            batch_index=next_index,
            firmware_ids=batch_ids.copy(),
            regex=regex,
            regex_length=len(regex),
            sample_matches=sample_matches,
            sample_non_matches=sample_non_matches,
        )

    for firmware_id in firmware_ids:
        candidate_ids = current_ids + [firmware_id]
        candidate_regex = build_watch_model_regex(candidate_ids, brand, tail_pattern)
        if max_length is None or len(candidate_regex) <= max_length:
            current_ids = candidate_ids
            continue

        if not current_ids:
            raise ValueError(
                f"Single firmware ID {firmware_id} already exceeds regex length limit {max_length}."
            )

        batches.append(finalize(current_ids))
        current_ids = [firmware_id]

    if current_ids:
        batches.append(finalize(current_ids))

    return batches


def validate_regex_batches(batches: Sequence[RegexBatch]) -> List[dict]:
    validations: List[dict] = []
    for batch in batches:
        compiled = re.compile(batch.regex)
        positive_ok = all(compiled.search(value) is not None for value in batch.sample_matches)
        negative_ok = all(compiled.search(value) is None for value in batch.sample_non_matches)
        validations.append(
            {
                "batch_index": batch.batch_index,
                "positive_ok": positive_ok,
                "negative_ok": negative_ok,
            }
        )
    return validations


def build_regex_experiment_summary(
    firmware_ids: Sequence[str],
    brand: str,
    tail_pattern: str,
    sample_tail: str,
    length_caps: Sequence[int],
) -> List[dict]:
    summary: List[dict] = []
    for length_cap in length_caps:
        batches = split_regex_batches(
            firmware_ids=firmware_ids,
            brand=brand,
            tail_pattern=tail_pattern,
            max_length=length_cap,
            sample_tail=sample_tail,
        )
        summary.append(
            {
                "max_length": length_cap,
                "batch_count": len(batches),
                "max_batch_length": max((batch.regex_length for batch in batches), default=0),
                "firmware_counts": [len(batch.firmware_ids) for batch in batches],
            }
        )
    return summary


def write_regex_output(
    path: Path | str,
    batches: Sequence[RegexBatch],
    *,
    brand: str,
    tail_pattern: str,
    validations: Sequence[dict],
    experiments: Sequence[dict],
    sample_report: Sequence[dict],
) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    def build_markdown() -> str:
        lines: List[str] = [
            "# Firebase Regex Samples",
            "",
            "这个文件里的 regex 可以直接复制到 Firebase 控制台使用，内容不带 JSON 转义。",
            "",
            "## Summary",
            "",
            f"- brand: `{brand}`",
            f"- tail_pattern: `{tail_pattern}`",
            f"- batch_count: `{len(batches)}`",
        ]

        if validations:
            all_positive_ok = all(item["positive_ok"] for item in validations)
            all_negative_ok = all(item["negative_ok"] for item in validations)
            lines.extend(
                [
                    f"- validation_positive_ok: `{all_positive_ok}`",
                    f"- validation_negative_ok: `{all_negative_ok}`",
                ]
            )

        if experiments:
            lines.extend(
                [
                    "",
                    "## Experiments",
                    "",
                ]
            )
            for item in experiments:
                lines.extend(
                    [
                        f"- max_length=`{item['max_length']}` batch_count=`{item['batch_count']}` max_batch_length=`{item['max_batch_length']}`",
                    ]
                )

        if sample_report:
            lines.extend(
                [
                    "",
                    "## Single Firmware Samples",
                    "",
                ]
            )
            for item in sample_report:
                lines.extend(
                    [
                        f"### {item['firmware_id']}",
                        "",
                        f"- expected_user_count: `{item['expected_user_count']}`",
                        f"- matched_watch_model_count: `{item['matched_watch_model_count']}`",
                    ]
                )
                if item["matched_watch_model_preview"]:
                    preview = " | ".join(item["matched_watch_model_preview"])
                    lines.append(f"- matched_watch_model_preview: `{preview}`")
                lines.extend(
                    [
                        "",
                        "```regex",
                        item["regex"],
                        "```",
                        "",
                    ]
                )

        if batches:
            lines.extend(
                [
                    "## Batch Regex",
                    "",
                ]
            )
            for batch in batches:
                lines.extend(
                    [
                        f"### Batch {batch.batch_index}",
                        "",
                        f"- firmware_count: `{len(batch.firmware_ids)}`",
                        f"- regex_length: `{batch.regex_length}`",
                        f"- expected_user_count: `{batch.expected_user_count}`",
                        f"- matched_watch_model_count: `{batch.matched_watch_model_count}`",
                    ]
                )
                if batch.matched_watch_model_preview:
                    preview = " | ".join(batch.matched_watch_model_preview)
                    lines.append(f"- matched_watch_model_preview: `{preview}`")
                lines.extend(
                    [
                        "",
                        "```regex",
                        batch.regex,
                        "```",
                        "",
                    ]
                )

        return "\n".join(lines).rstrip() + "\n"

    if path.suffix.lower() == ".json":
        payload = {
            "brand": brand,
            "tail_pattern": tail_pattern,
            "batch_count": len(batches),
            "validations": list(validations),
            "experiments": list(experiments),
            "sample_report": list(sample_report),
            "batches": [
                {
                    "batch_index": batch.batch_index,
                    "firmware_count": len(batch.firmware_ids),
                    "regex_length": batch.regex_length,
                    "expected_user_count": batch.expected_user_count,
                    "matched_watch_model_count": batch.matched_watch_model_count,
                    "matched_watch_model_preview": batch.matched_watch_model_preview or [],
                    "firmware_ids": batch.firmware_ids,
                    "regex": batch.regex,
                    "sample_matches": batch.sample_matches,
                    "sample_non_matches": batch.sample_non_matches,
                }
                for batch in batches
            ],
        }
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return

    if path.suffix.lower() == ".md":
        path.write_text(build_markdown(), encoding="utf-8")
        return

    if path.suffix.lower() in {"", ".txt"}:
        lines: List[str] = []
        for batch in batches:
            lines.append(f"# batch={batch.batch_index} firmware_count={len(batch.firmware_ids)} regex_length={batch.regex_length}")
            lines.append(batch.regex)
            lines.append("")
        path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        return

    raise ValueError("Regex output only supports .txt, .json, or .md.")


def collect_firmware_ids(
    input_path: Path | str,
    template_ids: Sequence[str] | None = None,
    template_file: Path | str | None = None,
    process_all: bool = False,
    output_path: Path | str | None = None,
) -> CollectResult:
    input_path = Path(input_path)
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    explicit_template_source = bool(template_ids) or bool(template_file)
    requested_template_ids: List[str] = []
    for item in template_ids or []:
        requested_template_ids.extend(split_ids(str(item)))
    if template_file:
        requested_template_ids.extend(load_template_ids_from_file(template_file))
    requested_template_ids = dedupe_preserve_order(requested_template_ids)

    target_template_ids = set(requested_template_ids)
    unique_template_ids_in_mapping: Set[str] = set()
    matched_template_ids_in_mapping: Set[str] = set()
    firmware_ids: Set[str] = set()
    valid_mapping_rows = 0

    for index, row in enumerate(iter_rows(input_path)):
        if index == 0 and looks_like_header(row):
            continue

        if len(row) < 2:
            continue

        template_id = normalize_id(row[0])
        firmware_text = row[1].strip()
        if not template_id or not firmware_text:
            continue

        row_firmware_ids = split_ids(firmware_text)
        if not row_firmware_ids:
            continue

        valid_mapping_rows += 1
        unique_template_ids_in_mapping.add(template_id)

        if process_all or (not explicit_template_source and not requested_template_ids):
            matched_template_ids_in_mapping.add(template_id)
            firmware_ids.update(row_firmware_ids)
            continue

        if template_id in target_template_ids:
            matched_template_ids_in_mapping.add(template_id)
            firmware_ids.update(row_firmware_ids)

    if process_all or (not requested_template_ids and not explicit_template_source):
        requested_template_ids = sorted(unique_template_ids_in_mapping, key=lambda item: (len(item), item))

    matched_template_ids = [
        template_id for template_id in requested_template_ids if template_id in matched_template_ids_in_mapping
    ]
    if process_all or (not requested_template_ids and not explicit_template_source):
        matched_template_ids = requested_template_ids.copy()

    missing_template_ids = [
        template_id for template_id in requested_template_ids if template_id not in matched_template_ids_in_mapping
    ]
    sorted_firmware_ids = sorted(firmware_ids)

    output_file = Path(output_path) if output_path else None
    if output_file:
        write_output(output_file, sorted_firmware_ids)

    return CollectResult(
        input_file=input_path,
        output_file=output_file,
        valid_mapping_rows=valid_mapping_rows,
        unique_template_ids_in_mapping=len(unique_template_ids_in_mapping),
        requested_template_ids=requested_template_ids,
        matched_template_ids=matched_template_ids,
        missing_template_ids=missing_template_ids,
        firmware_ids=sorted_firmware_ids,
    )


def iter_watch_model_stats(path: Path | str) -> Iterator[tuple[str, int]]:
    for index, row in enumerate(iter_rows(path)):
        if index == 0 and len(row) >= 2 and row[0].strip().lower() == "watch_model":
            continue
        if len(row) < 2:
            continue
        watch_model = row[0].strip()
        if not watch_model:
            continue
        try:
            user_count = int(float(row[1] or "0"))
        except ValueError:
            continue
        yield watch_model, user_count


def apply_watch_model_stats_to_batches(
    batches: Sequence[RegexBatch],
    stats_input: Path | str,
) -> None:
    compiled_batches = [(batch, re.compile(batch.regex)) for batch in batches]
    previews: dict[int, List[str]] = {batch.batch_index: [] for batch in batches}

    for watch_model, user_count in iter_watch_model_stats(stats_input):
        for batch, compiled in compiled_batches:
            if compiled.search(watch_model) is None:
                continue
            batch.expected_user_count += user_count
            batch.matched_watch_model_count += 1
            if len(previews[batch.batch_index]) < 10:
                previews[batch.batch_index].append(watch_model)

    for batch in batches:
        batch.matched_watch_model_preview = previews[batch.batch_index]


def build_single_firmware_sample_report(
    firmware_ids: Sequence[str],
    stats_input: Path | str,
    brand: str,
    tail_pattern: str,
    top_n: int,
) -> List[dict]:
    if top_n <= 0:
        return []

    rows = list(iter_watch_model_stats(stats_input))
    report: List[dict] = []
    for firmware_id in firmware_ids:
        regex = build_watch_model_regex([firmware_id], brand, tail_pattern)
        compiled = re.compile(regex)
        expected_user_count = 0
        matched_watch_models: List[str] = []
        matched_watch_model_count = 0
        for watch_model, user_count in rows:
            if compiled.search(watch_model) is None:
                continue
            expected_user_count += user_count
            matched_watch_model_count += 1
            if len(matched_watch_models) < 5:
                matched_watch_models.append(watch_model)
        report.append(
            {
                "firmware_id": firmware_id,
                "regex": regex,
                "expected_user_count": expected_user_count,
                "matched_watch_model_count": matched_watch_model_count,
                "matched_watch_model_preview": matched_watch_models,
            }
        )

    report.sort(key=lambda item: item["expected_user_count"], reverse=True)
    return report[:top_n]


def main() -> None:
    args = parse_args()
    result = collect_firmware_ids(
        input_path=args.input,
        template_ids=args.template_ids,
        template_file=args.template_file,
        process_all=args.all,
        output_path=args.output,
    )

    print(f"Input file: {result.input_file}")
    print(f"Valid mapping rows: {result.valid_mapping_rows}")
    print(f"Unique template IDs in mapping: {result.unique_template_ids_in_mapping}")
    print(f"Requested template IDs: {len(result.requested_template_ids)}")
    print(f"Matched template IDs: {len(result.matched_template_ids)}")
    print(f"Missing template IDs: {len(result.missing_template_ids)}")
    if result.missing_template_ids:
        preview = ",".join(result.missing_template_ids[:20])
        suffix = "..." if len(result.missing_template_ids) > 20 else ""
        print(f"Missing preview: {preview}{suffix}")
    print(f"Unique firmware IDs: {len(result.firmware_ids)}")
    print(f"Output file: {result.output_file}")

    experiment_lengths = parse_int_list(args.regex_experiment_lengths)
    regex_batches: List[RegexBatch] = []
    regex_validations: List[dict] = []
    regex_experiments: List[dict] = []
    sample_report: List[dict] = []

    if args.regex_output or args.regex_max_length or experiment_lengths:
        regex_batches = split_regex_batches(
            firmware_ids=result.firmware_ids,
            brand=args.regex_brand,
            tail_pattern=args.regex_tail_pattern,
            max_length=args.regex_max_length,
            sample_tail=args.regex_sample_tail,
        )
        regex_validations = validate_regex_batches(regex_batches)
        regex_experiments = build_regex_experiment_summary(
            firmware_ids=result.firmware_ids,
            brand=args.regex_brand,
            tail_pattern=args.regex_tail_pattern,
            sample_tail=args.regex_sample_tail,
            length_caps=experiment_lengths,
        )
        if args.watch_model_stats_input:
            apply_watch_model_stats_to_batches(regex_batches, args.watch_model_stats_input)
            sample_report = build_single_firmware_sample_report(
                firmware_ids=result.firmware_ids,
                stats_input=args.watch_model_stats_input,
                brand=args.regex_brand,
                tail_pattern=args.regex_tail_pattern,
                top_n=args.watch_model_sample_count,
            )

        print(f"Regex batches: {len(regex_batches)}")
        for batch in regex_batches[:5]:
            print(
                "Regex batch "
                f"{batch.batch_index}: firmware_count={len(batch.firmware_ids)} "
                f"regex_length={batch.regex_length} expected_users={batch.expected_user_count}"
            )
        if len(regex_batches) > 5:
            print(f"Regex batch preview truncated: {len(regex_batches) - 5} more batches")

    if regex_experiments:
        for item in regex_experiments:
            print(
                "Regex experiment "
                f"max_length={item['max_length']}: batch_count={item['batch_count']} "
                f"max_batch_length={item['max_batch_length']}"
            )

    if regex_validations:
        all_positive_ok = all(item["positive_ok"] for item in regex_validations)
        all_negative_ok = all(item["negative_ok"] for item in regex_validations)
        print(
            "Regex validation: "
            f"positive_ok={all_positive_ok} negative_ok={all_negative_ok}"
        )

    if sample_report:
        print("Suggested single-firmware regex samples:")
        for item in sample_report:
            print(
                f"  {item['firmware_id']}: expected_users={item['expected_user_count']} "
                f"matched_watch_models={item['matched_watch_model_count']}"
            )
            print(f"    regex={item['regex']}")
            if item["matched_watch_model_preview"]:
                print(
                    "    preview="
                    + ",".join(item["matched_watch_model_preview"])
                )

    if args.regex_output:
        write_regex_output(
            path=args.regex_output,
            batches=regex_batches,
            brand=args.regex_brand,
            tail_pattern=args.regex_tail_pattern,
            validations=regex_validations,
            experiments=regex_experiments,
            sample_report=sample_report,
        )
        print(f"Regex output file: {args.regex_output}")


if __name__ == "__main__":
    main()
