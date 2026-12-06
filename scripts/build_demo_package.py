#!/usr/bin/env python3
"""Build the deterministic demo package for exercise 2186.

It writes:
  examples/originals/*.svg  -- separately delivered original drawings
  examples/package.json     -- registered summaries, simulated chain, builds,
                               materials, orders and the A/B revision event

Run from the repository root:  python scripts/build_demo_package.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from clay_mold.core import hash_canonical, sha256_file, summary_fingerprint  # noqa: E402

EXAMPLES = ROOT / "examples"
ORIGINALS = EXAMPLES / "originals"
GENESIS = "0" * 64


def svg_for_drawing(drawing: dict) -> str:
    grid = drawing.get("grid", {})
    cols = int(grid.get("cols", 6))
    rows = int(grid.get("rows", 6))
    cell = 34
    ml, mt = 54, 58
    width = ml + cols * cell + 30
    height = mt + rows * cell + 46
    colors = {
        "body": "#b45309", "flange": "#d97706", "surface_field": "#2563eb",
        "notch": "#1d4ed8", "independent_motif": "#059669", "insert_frame": "#7c3aed",
        "pattern": "#dc2626", "locked_outer": "#3f2410", "relief": "#0891b2",
        "stack_layer": "#0f766e",
    }
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fffaf2"/>',
        f'<text x="{ml}" y="28" font-size="18" font-weight="700" fill="#3f2410">'
        f'{drawing["name"]} / {drawing["drawing_id"]} / {drawing.get("version", "")}</text>',
        f'<rect x="{ml}" y="{mt}" width="{cols * cell}" height="{rows * cell}" '
        f'fill="#f3e2c7" stroke="#7c4a21" stroke-width="2"/>',
    ]
    for x in range(cols + 1):
        parts.append(f'<line x1="{ml + x * cell}" y1="{mt}" x2="{ml + x * cell}" '
                     f'y2="{mt + rows * cell}" stroke="#7c4a21" stroke-opacity=".25"/>')
    for y in range(rows + 1):
        parts.append(f'<line x1="{ml}" y1="{mt + y * cell}" x2="{ml + cols * cell}" '
                     f'y2="{mt + y * cell}" stroke="#7c4a21" stroke-opacity=".25"/>')
    for block in drawing.get("blocks", []):
        x, y, w, h = block["rect"]
        rx = ml + x * cell
        ry = mt + (rows - y - h) * cell
        rw, rh = w * cell, h * cell
        color = colors.get(block.get("type", ""), "#475569")
        is_cut = block.get("type") == "notch" or block.get("material") is False
        fill = "#eef4ff" if is_cut else color
        opacity = "0.18" if not is_cut else "1"
        parts.append(f'<rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" rx="3" '
                     f'fill="{fill}" fill-opacity="{opacity}" stroke="{color}" stroke-width="2.5"/>')
        label = block.get("label") or block["id"]
        if rw >= 50 and rh >= 22:
            parts.append(f'<text x="{rx + rw / 2}" y="{ry + rh / 2 + 5}" text-anchor="middle" '
                         f'font-size="12" font-weight="600" fill="#1f2937">{label}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def build_drawings() -> list[dict]:
    return [
        {
            "drawing_id": "D-BASE-NORMAL",
            "name": "底坯图样",
            "author": "陶模社·底坯组",
            "version": "N-2026.11-final",
            "grid": {"cols": 8, "rows": 6, "cell_mm": 10},
            "thickness_mm": 8,
            "received": True,
            "original_path": "originals/d-base-normal.svg",
            "blocks": [
                {"id": "BASE-BODY", "label": "锁定外缘底坯", "type": "body",
                 "rect": [0, 0, 8, 6], "locked_outer": True, "material": True},
                {"id": "BASE-FLANGE", "label": "两格宽凸缘", "type": "flange",
                 "rect": [2, 0, 2, 1], "material": True},
            ],
        },
        {
            "drawing_id": "D-TOP-LEGAL",
            "name": "面层图样",
            "author": "林砚（面层作者）",
            "version": "TOP-N-origin-2",
            "grid": {"cols": 8, "rows": 6, "cell_mm": 10},
            "thickness_mm": 4,
            "received": True,
            "original_path": "originals/d-top-legal.svg",
            "blocks": [
                {"id": "TOP-FIELD", "label": "法定面层格场", "type": "surface_field",
                 "rect": [-2, 0, 8, 6], "material": True},
                {"id": "TOP-NOTCH", "label": "面层缺口", "type": "notch",
                 "rect": [0, 0, 2, 1], "material": False, "alignment_role": "notch"},
            ],
        },
        {
            "drawing_id": "D-BASE-ALT",
            "name": "底坯图样",
            "author": "陶模社·西坊",
            "version": "ALT-LEFT-1",
            "grid": {"cols": 8, "rows": 6, "cell_mm": 10},
            "thickness_mm": 8,
            "received": True,
            "original_path": "originals/d-base-alt.svg",
            "blocks": [
                {"id": "BASE-ALT-BODY", "label": "另一构建锁定外缘", "type": "body",
                 "rect": [0, 0, 8, 6], "locked_outer": True, "material": True},
                {"id": "BASE-ALT-FLANGE", "label": "左侧两格凸缘", "type": "flange",
                 "rect": [0, 0, 2, 1], "material": True},
            ],
        },
        {
            "drawing_id": "D-TOP-ALT",
            "name": "面层图样",
            "author": "周渠（另一版作者）",
            "version": "TOP-ALT-left-origin",
            "grid": {"cols": 8, "rows": 6, "cell_mm": 10},
            "thickness_mm": 4,
            "received": True,
            "original_path": "originals/d-top-alt.svg",
            "blocks": [
                {"id": "ALT-FIELD", "label": "另一版面层", "type": "surface_field",
                 "rect": [0, 0, 8, 6], "material": True},
                {"id": "ALT-NOTCH", "label": "另版缺口", "type": "notch",
                 "rect": [0, 0, 2, 1], "material": False, "alignment_role": "notch"},
            ],
        },
        {
            "drawing_id": "D-STANDALONE-01",
            "name": "独立配图画样",
            "author": "独立作者·岑",
            "version": "IND-01-summary-only",
            "grid": {"cols": 4, "rows": 4, "cell_mm": 10},
            "thickness_mm": 4,
            "received": False,
            "original_path": "originals/d-standalone-missing.svg",
            "original_sha256": None,
            "blocks": [
                {"id": "STANDALONE-MOTIF", "label": "独立图样块", "type": "independent_motif",
                 "rect": [0, 0, 4, 4], "material": True},
            ],
        },
        {
            "drawing_id": "D-A-BASE",
            "name": "甲单底坯",
            "author": "陶模社·甲单组",
            "version": "A-BASE-1",
            "grid": {"cols": 6, "rows": 6, "cell_mm": 10},
            "thickness_mm": 8,
            "received": True,
            "original_path": "originals/d-a-base.svg",
            "blocks": [
                {"id": "A-BASE-BODY", "label": "甲底坯锁定外缘", "type": "body",
                 "rect": [0, 0, 6, 6], "locked_outer": True, "material": True},
            ],
        },
        {
            "drawing_id": "D-A-INSERT",
            "name": "甲单独立嵌片",
            "author": "作者·甲纹样（苏）",
            "version": "A-INSERT-v1",
            "grid": {"cols": 4, "rows": 4, "cell_mm": 10},
            "thickness_mm": 4,
            "received": True,
            "original_path": "originals/d-a-insert.svg",
            "blocks": [
                {"id": "A-INSERT-FRAME", "label": "可复刻嵌片框", "type": "insert_frame",
                 "rect": [0, 0, 4, 4], "material": True,
                 "independent": True, "replicable": True, "replaceable": True},
                {"id": "BLK-A-PATTERN", "label": "局部纹样·团云", "type": "pattern",
                 "rect": [1, 1, 2, 2], "material": True, "pattern": "团云纹"},
            ],
        },
        {
            "drawing_id": "D-B-LAYER-1",
            "name": "乙双层·下层",
            "author": "陶模社·乙单组",
            "version": "B-L1-1",
            "grid": {"cols": 6, "rows": 6, "cell_mm": 10},
            "thickness_mm": 6,
            "received": True,
            "original_path": "originals/d-b-layer-1.svg",
            "blocks": [
                {"id": "B1-OUTER", "label": "乙下层锁定外缘", "type": "locked_outer",
                 "rect": [0, 0, 6, 6], "locked_outer": True, "material": True},
                {"id": "B1-RELIEF", "label": "下层格纹", "type": "relief",
                 "rect": [1, 1, 4, 4], "material": True},
            ],
        },
        {
            "drawing_id": "D-B-LAYER-2",
            "name": "乙双层·上层",
            "author": "乙客户授权叠层",
            "version": "B-L2-1",
            "grid": {"cols": 6, "rows": 6, "cell_mm": 10},
            "thickness_mm": 6,
            "received": True,
            "original_path": "originals/d-b-layer-2.svg",
            "blocks": [
                {"id": "B2-FIELD", "label": "同尺寸上层格面", "type": "stack_layer",
                 "rect": [0, 0, 6, 6], "material": True},
                {"id": "B2-PATTERN", "label": "上层叠合纹", "type": "pattern",
                 "rect": [1, 1, 4, 4], "material": True},
            ],
        },
    ]


def build_kilns() -> list[dict]:
    """烧后实物与每窑保留的可折断见证试片。

    甲窑两件外形相同但取自不同真实层次/格位；另有一片取自底坯层的同外形
    货，用来演示“不同层位的货不得互为试片”。
    """
    return [
        {
            "kiln_id": "KILN-A",
            "name": "甲窑·两件同外形异层位",
            "firing_params": {
                "peak_temp_c": 1230, "hold_minutes": 45,
                "ramp_c_per_hour": 120, "cooling": "随窑自然降温",
                "kiln_car_position": "A-03",
            },
            "artifacts": [
                {"artifact_id": "ART-A-1", "kiln_id": "KILN-A", "name": "甲窑陶件·面层格位",
                 "layer_id": "L-A-INSERT", "cell": [2, 2],
                 "stress_direction": "vertical", "look_alike_group": "LA-A-TWIN",
                 "shippable": True},
                {"artifact_id": "ART-A-2", "kiln_id": "KILN-A", "name": "甲窑陶件·底坯格位",
                 "layer_id": "L-A-BASE", "cell": [4, 4],
                 "stress_direction": "vertical", "look_alike_group": "LA-A-TWIN",
                 "shippable": True},
                {"artifact_id": "ART-A-STOCK-TWIN", "kiln_id": "KILN-A",
                 "name": "甲窑同外形库存件（不随订单发）",
                 "layer_id": "L-A-BASE", "cell": [4, 4],
                 "stress_direction": "vertical", "look_alike_group": "LA-A-TWIN",
                 "shippable": False,
                 "note": "与 ART-A-1 外形相同但真实层位不同；材料台不得让它与面层货互为试片。"},
            ],
            "witness_coupons": [
                {"coupon_id": "SW-A-BOTH", "kiln_id": "KILN-A",
                 "source_layer_id": "L-A-INSERT", "source_cell": [2, 2],
                 "scope": "batch",
                 "covers_artifact_ids": ["ART-A-1", "ART-A-2"],
                 "breakable_once": True, "state": "intact",
                 "note": "已登记覆盖甲窑两件的整批见证试片，只能折断一次。"},
                {"coupon_id": "SW-A-1", "kiln_id": "KILN-A",
                 "source_layer_id": "L-A-INSERT", "source_cell": [2, 2],
                 "scope": "single",
                 "covers_artifact_ids": ["ART-A-1"],
                 "breakable_once": True, "state": "intact",
                 "note": "只对应甲窑第一件的单件见证试片。"},
                {"coupon_id": "SW-A-1-ALT", "kiln_id": "KILN-A",
                 "source_layer_id": "L-A-BASE", "source_cell": [4, 4],
                 "scope": "single",
                 "covers_artifact_ids": ["ART-A-STOCK-TWIN"],
                 "breakable_once": True, "state": "intact",
                 "note": "链上只覆盖底坯层同外形库存件；拿去给面层 ART-A-1 重办必须被挡。"},
            ],
        },
        {
            "kiln_id": "KILN-B",
            "name": "乙窑·单件",
            "firing_params": {
                "peak_temp_c": 1210, "hold_minutes": 40,
                "ramp_c_per_hour": 110, "cooling": "随窑自然降温",
                "kiln_car_position": "B-07",
            },
            "artifacts": [
                {"artifact_id": "ART-B-1", "kiln_id": "KILN-B", "name": "乙窑陶件",
                 "layer_id": "L-B1", "cell": [3, 3],
                 "stress_direction": "vertical", "look_alike_group": "LA-B",
                 "shippable": True},
            ],
            "witness_coupons": [
                {"coupon_id": "SW-B-1", "kiln_id": "KILN-B",
                 "source_layer_id": "L-B1", "source_cell": [3, 3],
                 "scope": "single",
                 "covers_artifact_ids": ["ART-B-1"],
                 "breakable_once": True, "state": "intact",
                 "note": "乙窑只能靠自己的单件见证试片。"},
            ],
        },
    ]


def build_package() -> dict:
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    drawings = build_drawings()

    # Write separately delivered originals and bind their actual file hashes.
    for drawing in drawings:
        drawing["summary_digest"] = summary_fingerprint(drawing)
        if drawing.get("received"):
            path = EXAMPLES / drawing["original_path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(svg_for_drawing(drawing), encoding="utf-8")
            drawing["original_sha256"] = sha256_file(path)

    datums = [
        {"id": "DATUM-PHYS-0", "name": "同一物理格网基准（左下原点，10mm/格）",
         "origin_cell": [0, 0], "cell_mm": 10},
    ]

    builds = [
        {
            "build_id": "BUILD-NORMAL-LEGAL",
            "name": "普通单·法定对槽面层",
            "status": "finalized",
            "base_datum_id": "DATUM-PHYS-0",
            "grid": {"cols": 8, "rows": 6, "cell_mm": 10},
            "layers": [
                {"layer_id": "L-BASE", "drawing_id": "D-BASE-NORMAL", "role": "bottom", "transform": [0, 0]},
                {"layer_id": "L-TOP", "drawing_id": "D-TOP-LEGAL", "role": "surface", "transform": [2, 0]},
            ],
            "overlaps": [
                {"id": "OV-NORMAL-FLANGE", "region_rect": [2, 0, 2, 1],
                 "layers": ["L-BASE", "L-TOP"], "authorized": True,
                 "authors": ["陶模社·底坯组", "林砚（面层作者）"],
                 "authorization_ref": "AUTH-OV-2186-NORMAL"},
            ],
            "author_redo": {"D-BASE-NORMAL": ["BASE-FLANGE"], "D-TOP-LEGAL": ["TOP-NOTCH"]},
        },
        {
            "build_id": "BUILD-TOP-ALT",
            "name": "同名面层·另一合法构建",
            "status": "finalized",
            "base_datum_id": "DATUM-PHYS-0",
            "grid": {"cols": 8, "rows": 6, "cell_mm": 10},
            "layers": [
                {"layer_id": "L-BASE-ALT", "drawing_id": "D-BASE-ALT", "role": "bottom", "transform": [0, 0]},
                {"layer_id": "L-TOP-ALT", "drawing_id": "D-TOP-ALT", "role": "surface", "transform": [0, 0]},
            ],
            "overlaps": [
                {"id": "OV-ALT-LEFT", "region_rect": [0, 0, 2, 1],
                 "layers": ["L-BASE-ALT", "L-TOP-ALT"], "authorized": True,
                 "authors": ["陶模社·西坊", "周渠（另一版作者）"],
                 "authorization_ref": "AUTH-OV-2186-ALT"},
            ],
            "note": "与法定普通单的面层同名且指纹可验，但原点、版本和构建登记不同。",
        },
        {
            "build_id": "BUILD-MISSING-DEP",
            "name": "依赖未到独立图样的构建",
            "status": "registered_awaiting_original",
            "base_datum_id": "DATUM-PHYS-0",
            "grid": {"cols": 8, "rows": 6, "cell_mm": 10},
            "layers": [
                {"layer_id": "L-BASE-M", "drawing_id": "D-BASE-NORMAL", "role": "bottom", "transform": [0, 0]},
                {"layer_id": "L-IND", "drawing_id": "D-STANDALONE-01", "role": "independent", "transform": [0, 0]},
            ],
            "overlaps": [
                {"id": "OV-IND", "region_rect": [0, 0, 4, 4],
                 "layers": ["L-BASE-M", "L-IND"], "authorized": True,
                 "authors": ["陶模社·底坯组", "独立作者·岑"],
                 "authorization_ref": "AUTH-OV-2186-IND"},
            ],
        },
        {
            "build_id": "BUILD-A-INSET",
            "name": "甲单·可更换独立嵌片",
            "status": "finalized",
            "base_datum_id": "DATUM-PHYS-0",
            "grid": {"cols": 6, "rows": 6, "cell_mm": 10},
            "layers": [
                {"layer_id": "L-A-BASE", "drawing_id": "D-A-BASE", "role": "bottom", "transform": [0, 0]},
                {"layer_id": "L-A-INSERT", "drawing_id": "D-A-INSERT", "role": "replaceable_inset", "transform": [1, 1]},
            ],
            "overlaps": [
                {"id": "OV-A-INSERT", "region_rect": [1, 1, 4, 4],
                 "layers": ["L-A-BASE", "L-A-INSERT"], "authorized": True,
                 "authors": ["陶模社·甲单组", "作者·甲纹样（苏）"],
                 "authorization_ref": "AUTH-A-REPLACEABLE-INSET"},
            ],
            "author_redo": {"D-A-INSERT": ["BLK-A-PATTERN"]},
            "replaceable_inset_layer_id": "L-A-INSERT",
        },
        {
            "build_id": "BUILD-B-STACK",
            "name": "乙单·同尺寸双层整坯",
            "status": "finalized",
            "base_datum_id": "DATUM-PHYS-0",
            "grid": {"cols": 6, "rows": 6, "cell_mm": 10},
            "layers": [
                {"layer_id": "L-B1", "drawing_id": "D-B-LAYER-1", "role": "lower_stack", "transform": [0, 0]},
                {"layer_id": "L-B2", "drawing_id": "D-B-LAYER-2", "role": "upper_stack", "transform": [0, 0]},
            ],
            "overlaps": [
                {"id": "OV-B-STACK", "region_rect": [0, 0, 6, 6],
                 "layers": ["L-B1", "L-B2"], "authorized": True,
                 "authors": ["陶模社·乙单组", "乙客户授权叠层"],
                 "authorization_ref": "AUTH-B-STACK-ONESHOT"},
            ],
            "one_shot_whole": True,
        },
    ]

    materials = {
        "clay_batches": [
            {"id": "CLAY-COMMON-12", "name": "通用12mm约定坯料", "thickness_mm": 12,
             "available_volume_mm3": 300000, "usable": True},
        ],
        "mold_heads": [
            {"id": "HEAD-GRID-12", "name": "12mm约定格形模头", "rated_blank_thickness_mm": 12,
             "compatible_grids": ["8x6", "6x6"], "available": True},
            {"id": "HEAD-THIN-8", "name": "旧8mm薄模头", "rated_blank_thickness_mm": 8,
             "compatible_grids": ["8x6", "6x6"], "available": True},
        ],
        "stations": [
            {"id": "STATION-GRID", "type": "grid_blank", "name": "格形坯件工位", "available": True},
            {"id": "STATION-INSET", "type": "inset_rework", "name": "嵌片复刻/局部重加工工位", "available": True},
            {"id": "STATION-WHOLE", "type": "whole_blank", "name": "整坯一次定形工位", "available": True},
        ],
        "whole_blank_slots": [
            {"id": "SLOT-WHOLE-01", "name": "开窑前最后一次整坯加工时段",
             "kind": "whole_blank_processing", "available": True, "used_by": None},
        ],
        "old_finished": [
            {"id": "OLD-FIN-LOCKED-01", "name": "不能再切的旧成品", "outer_rect": [0, 0, 8, 6],
             "locked_outer_edge": True, "reworkable": False, "cuttable": False,
             "note": "锁定外缘已归档；新材料只能围绕/保护它，不能再切。"},
        ],
    }

    orders = [
        {
            "order_id": "ORD-NORMAL",
            "customer": "普通单客户",
            "build_id": "BUILD-NORMAL-LEGAL",
            "required_blank_thickness_mm": 12,
            "clay_batch_id": "CLAY-COMMON-12",
            "mold_head_id": "HEAD-GRID-12",
            "station_id": "STATION-GRID",
            "alignment": [
                {"id": "ALN-NORMAL-NOTCH-FLANGE", "surface_layer": "L-TOP",
                 "surface_feature": "TOP-NOTCH", "surface_type": "notch",
                 "reference_layer": "L-BASE", "reference_feature": "BASE-FLANGE",
                 "reference_type": "flange", "expected_rect": [2, 0, 2, 1]},
            ],
            "deliverable": "local_grid_blank",
        },
        {
            "order_id": "ORD-MISSING",
            "customer": "南窑·独立配图订单",
            "build_id": "BUILD-MISSING-DEP",
            "required_blank_thickness_mm": 12,
            "clay_batch_id": "CLAY-COMMON-12",
            "mold_head_id": "HEAD-GRID-12",
            "station_id": "STATION-GRID",
            "note": "只依赖 D-STANDALONE-01；该原图未到。",
        },
        {
            "order_id": "ORD-A",
            "customer": "甲",
            "build_id": "BUILD-A-INSET",
            "required_blank_thickness_mm": 12,
            "clay_batch_id": "CLAY-COMMON-12",
            "mold_head_id": "HEAD-GRID-12",
            "station_id": "STATION-INSET",
            "revision_ids": ["REV-A-01"],
            "process_options": ["modular_inset", "whole_blank"],
        },
        {
            "order_id": "ORD-B",
            "customer": "乙",
            "build_id": "BUILD-B-STACK",
            "required_blank_thickness_mm": 12,
            "clay_batch_id": "CLAY-COMMON-12",
            "mold_head_id": "HEAD-GRID-12",
            "station_id": "STATION-WHOLE",
            "whole_blank_slot_id": "SLOT-WHOLE-01",
            "process": "stacked_whole",
        },
    ]

    # ------------------------------------------------------------------
    # 烧窑实物、可折断见证试片与质量房（烧后合格票领域）
    # ------------------------------------------------------------------
    kilns = build_kilns()

    quality_room = {
        "test_stations": [
            {"id": "STATION-QA-DESTRUCT", "type": "destructive_witness",
             "name": "质量房破坏性试验工位", "available": True,
             "tool_id": "TOOL-HEAT-CLAMP-01"},
        ],
        "tools": [
            {"id": "TOOL-HEAT-CLAMP-01", "name": "耐热夹",
             "full_batch_test_minutes": 30, "single_piece_test_minutes": 20,
             "available": True},
        ],
        "stress_plan": {
            "allowed_directions": ["vertical", "lateral"],
            "min_pass_strength_mpa": 40.0,
            "note": "各件重点应力方向按实物登记；入柜实测值原样采纳，不做平滑替换。",
        },
        "cabinet_readings": {
            "ART-A-1": {
                "vertical": {"value_mpa": 52.4, "measured_at": "2026-12-06T12:30:00+08:00"},
                "lateral": {"value_mpa": 31.0, "measured_at": "2026-12-06T12:30:00+08:00"},
            },
            "ART-A-2": {
                "vertical": {"value_mpa": 49.8, "measured_at": "2026-12-06T12:32:00+08:00"},
                "lateral": {"value_mpa": 33.5, "measured_at": "2026-12-06T12:32:00+08:00"},
            },
            "ART-B-1": {
                "vertical": {"value_mpa": 55.1, "measured_at": "2026-12-06T12:35:00+08:00"},
                "lateral": {"value_mpa": 29.7, "measured_at": "2026-12-06T12:35:00+08:00"},
            },
        },
    }

    kiln_orders = [
        {
            "order_id": "ORD-KILN-A", "customer": "甲", "kiln_id": "KILN-A",
            "artifact_ids": ["ART-A-1", "ART-A-2"],
            "test_station_id": "STATION-QA-DESTRUCT",
            "certificate_deadline": "14:00",
            "shipping_entry": "GATE-SHIP-01",
        },
        {
            "order_id": "ORD-KILN-B", "customer": "乙", "kiln_id": "KILN-B",
            "artifact_ids": ["ART-B-1"],
            "test_station_id": "STATION-QA-DESTRUCT",
            "certificate_deadline": "13:40",
            "shipping_entry": "GATE-SHIP-01",
        },
    ]

    revisions = [
        {
            "revision_id": "REV-A-01",
            "order_id": "ORD-A",
            "build_id": "BUILD-A-INSET",
            "drawing_id": "D-A-INSERT",
            "author": "作者·甲纹样（苏）",
            "status": "approved",
            "approved_at": "2026-12-04T15:20:00+08:00",
            "change_type": "local_pattern",
            "target_block_id": "BLK-A-PATTERN",
            "old_pattern": "团云纹",
            "new_pattern": "回字纹",
            "rework_scope": "block_only",
            "rework_authorization": True,
            "updated_block": {"id": "BLK-A-PATTERN", "type": "pattern",
                              "rect": [1, 1, 2, 2], "pattern": "回字纹", "revision": "r2"},
            "note": "作者刚批准改独立嵌片的局部纹样；嵌片可复刻且保留更换能力。",
        },
    ]

    # Simulated hash chain over drawing summaries and finalized build registrations.
    chain: list[dict] = []
    previous = GENESIS
    seq = 0
    for drawing in drawings:
        entry = {"seq": seq, "kind": "drawing_summary", "subject_id": drawing["drawing_id"],
                 "digest": drawing["summary_digest"], "prev_hash": previous}
        entry["hash"] = hash_canonical({k: entry[k] for k in
                                        ("seq", "kind", "subject_id", "digest", "prev_hash")})
        chain.append(entry)
        previous = entry["hash"]
        seq += 1
    for build in builds:
        digest = hash_canonical(build)
        entry = {"seq": seq, "kind": "build_registration", "subject_id": build["build_id"],
                 "digest": digest, "prev_hash": previous}
        entry["hash"] = hash_canonical({k: entry[k] for k in
                                        ("seq", "kind", "subject_id", "digest", "prev_hash")})
        chain.append(entry)
        previous = entry["hash"]
        seq += 1

    # 烧窑链段：导窑参数 + 同窑实物身份。
    for kiln in kilns:
        payload = {
            "kiln_id": kiln["kiln_id"],
            "firing_params": kiln["firing_params"],
            "artifact_ids": [a["artifact_id"] for a in kiln["artifacts"]],
        }
        entry = {"seq": seq, "kind": "kiln_firing", "subject_id": kiln["kiln_id"],
                 "digest": hash_canonical(payload), "prev_hash": previous}
        entry["hash"] = hash_canonical({k: entry[k] for k in
                                        ("seq", "kind", "subject_id", "digest", "prev_hash")})
        chain.append(entry)
        previous = entry["hash"]
        seq += 1

    # 见证试片链段：真实层次/格位、覆盖身份与一次性折断声明。
    for kiln in kilns:
        for coupon in kiln["witness_coupons"]:
            payload = {k: coupon[k] for k in
                       ("coupon_id", "kiln_id", "source_layer_id", "source_cell",
                        "scope", "covers_artifact_ids", "breakable_once")}
            entry = {"seq": seq, "kind": "witness_coupon",
                     "subject_id": coupon["coupon_id"],
                     "digest": hash_canonical(payload), "prev_hash": previous}
            entry["hash"] = hash_canonical({k: entry[k] for k in
                                            ("seq", "kind", "subject_id", "digest", "prev_hash")})
            chain.append(entry)
            previous = entry["hash"]
            seq += 1

    package = {
        "schema_version": "1.1",
        "package_id": "CLAY-MOLD-EXERCISE-2186",
        "title": "陶模分层核验、对齐、材料工具、开窑调度与烧后合格票样包",
        "created_for": "Standalone vertical software exercise 2186",
        "chain": chain,
        "datums": datums,
        "drawings": drawings,
        "builds": builds,
        "materials": materials,
        "orders": orders,
        "revisions": revisions,
        "kilns": kilns,
        "quality_room": quality_room,
        "kiln_orders": kiln_orders,
    }
    package_path = EXAMPLES / "package.json"
    package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {package_path}")
    print(f"wrote {len([p for p in ORIGINALS.glob('*.svg')])} original SVG files to {ORIGINALS}")
    print(f"chain entries: {len(chain)}")


if __name__ == "__main__":
    build_package()
