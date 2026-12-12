import copy
import json
from pathlib import Path
import pytest
from pydantic import ValidationError
from jsonschema import Draft202012Validator
from academic_report.models import Report, Preset, Table, walk_blocks, walk_sections
from academic_report.validation import validate_report, ReportValidationError, safe_asset
from academic_report.renderer import split_reports


def test_exported_schemas_match_models(report, preset):
    root = Path(__file__).resolve().parents[1] / "schemas"
    for name, model, instance in [("report", Report, report), ("preset", Preset, preset)]:
        schema = json.loads((root / f"{name}.schema.json").read_text())
        assert schema == model.model_json_schema()
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(instance.model_dump())


def test_unknown_fields_rejected(report):
    data = report.model_dump()
    data["approved"] = True
    with pytest.raises(ValidationError):
        Report.model_validate(data)


def test_block_specific_contract_rejects_fabricated_output(report):
    data = report.model_dump()
    output = data["sections"][1]["children"][2]["blocks"][0]
    output["stdout"] = "Hasil tebakan model"
    with pytest.raises(ValidationError):
        Report.model_validate(data)


def test_invalid_margins_rejected():
    with pytest.raises(ValidationError):
        Preset.model_validate({"page": {"margins_cm": {"left": 7, "right": 7}}})


def test_ragged_table_rejected():
    with pytest.raises(ValidationError):
        Table(id="table", caption="Test", columns=["A", "B"], rows=[["one"]])


def test_valid_report_marks_fixture_and_source(report, preset, assets):
    warnings = validate_report(report, preset, assets)
    assert any("fixture" in w for w in warnings)
    assert any("diverifikasi" in w for w in warnings)


@pytest.mark.parametrize("mutation,match", [
    ("duplicate", "ID harus unik"), ("dangling", "Rujukan silang"),
    ("uncited", "belum dirujuk"), ("source", "Sumber sitasi"),
    ("tampered_code", "Hash kode"), ("missing_section", "Bagian wajib"),
    ("wrong_order", "Urutan bagian"), ("missing_output", "Rekaman eksekusi"),
    ("asset_hash", "Checksum"), ("bad_mime", "MIME"),
    ("preset", "preset_ref"), ("reserved_filename", "perangkat Windows")
])
def test_semantic_failures(report, preset, assets, mutation, match):
    blocks = {b.id: b for b in walk_blocks(report)}
    if mutation == "duplicate":
        report.sections[1].id = report.sections[0].id
    elif mutation == "dangling":
        blocks["p-table-ref"].inlines[1].target_id = "missing"
    elif mutation == "uncited":
        blocks["p-table-ref"].inlines = blocks["p-background"].inlines
    elif mutation == "source":
        report.sources[0].verification = "rejected"
    elif mutation == "tampered_code":
        blocks["average-code"].code += "# changed\n"
    elif mutation == "missing_section":
        report.sections = report.sections[:-1]
    elif mutation == "wrong_order":
        report.sections.reverse()
    elif mutation == "missing_output":
        report.execution_records = []
    elif mutation == "asset_hash":
        report.assets[0].sha256 = "0" * 64
    elif mutation == "bad_mime":
        report.assets[0].media_type = "image/jpeg"
    elif mutation == "preset":
        report.preset_ref = "missing@1"
    elif mutation == "reserved_filename":
        blocks["average-code"].filename = "CON.py"
    with pytest.raises(ReportValidationError, match=match):
        validate_report(report, preset, assets)


def test_path_traversal_rejected(assets):
    with pytest.raises(ReportValidationError, match="direktori aset"):
        safe_asset(assets, "../pyproject.toml")


def test_cross_document_reference_fails_instead_of_fabricating(report, preset, assets):
    report.options.split_mode = "intro_practicum"
    report.sections[0].blocks.append(report.sections[1].children[0].blocks[1].model_copy(update={"id": "intro-ref"}))
    validate_report(report, preset, assets)
    intro = split_reports(report)[0][2]
    with pytest.raises(ReportValidationError, match="Rujukan silang"):
        validate_report(intro, preset, assets, partial=True)
