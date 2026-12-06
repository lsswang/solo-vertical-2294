"""烧窑、可折断见证试片与合格票规则。

本模块在 exercise 2186 既有“分层核验/出件/开窑调度”之上，再落一层烧后实物
交付规则：

1. 制坯组为每一窑保留可折断见证试片；试片从哪一个真实层次/格位取出、导窑
   参数、同窑实物身份都追加进本地模拟链（``kiln_firing`` /
   ``witness_coupon`` 两类链段）。
2. 见证试片是一次性破坏性耗材：折断销减后不能交给第二个班再折一次。
3. 材料台只交出被真实链上登记覆盖的实物；外形相同但层次/格位不同的货不得
   互为试片。
4. 质量房设试验工位与订单合格票时限，按各件重点应力方向采纳入柜实测值，
   一次实际破坏性试验耗用一片登记试片。
5. 同一发货入口重办时：只切换见证片层位、只改应力方向或重复耗用试片都必须
   被挡住——实测值不动也不能换“证据来源”。

整个模块仍然只用 Python 标准库。
"""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple

from .core import add_check, find_by_id, hash_canonical

GENESIS = "0" * 64

# 试验工位能力：一次完整破坏性试验（整批或单件）的耗时分钟数。
BATCH_TEST_MINUTES = 30
SINGLE_TEST_MINUTES = 20
INSPECTOR_START = "13:10"


# ---------------------------------------------------------------------------
# 时间与链段工具
# ---------------------------------------------------------------------------

def parse_hhmm(value: str) -> datetime:
    return datetime.strptime(value, "%H:%M")


def minutes_between(start: str, end: str) -> int:
    return int((parse_hhmm(end) - parse_hhmm(start)).total_seconds() // 60)


def append_kiln_chain(chain: List[Dict[str, Any]], kind: str, subject_id: str,
                      payload: Dict[str, Any]) -> Dict[str, Any]:
    """把一段烧窑/试片登记按既有链约定追加到模拟链并返回新链段。"""
    previous = chain[-1]["hash"] if chain else GENESIS
    digest = hash_canonical(payload)
    seq = len(chain)
    entry = {
        "seq": seq,
        "kind": kind,
        "subject_id": subject_id,
        "digest": digest,
        "prev_hash": previous,
    }
    entry["hash"] = hash_canonical(
        {k: entry[k] for k in ("seq", "kind", "subject_id", "digest", "prev_hash")}
    )
    chain.append(entry)
    return entry


def _chain_index(pkg: Dict[str, Any]) -> Dict[Tuple[str, str], Dict[str, Any]]:
    return {(e.get("kind"), e.get("subject_id")): e for e in pkg.get("chain", [])}


def _kiln_map(pkg: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {k["kiln_id"]: k for k in pkg.get("kilns", [])}


def _coupon_map(pkg: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {c["coupon_id"]: c for k in pkg.get("kilns", []) for c in k.get("witness_coupons", [])}


def _all_artifacts(pkg: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [a for k in pkg.get("kilns", []) for a in k.get("artifacts", [])]


def _artifact_map(pkg: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {a["artifact_id"]: a for a in _all_artifacts(pkg)}


# ---------------------------------------------------------------------------
# 烧窑/试片链登记审计
# ---------------------------------------------------------------------------

def audit_kilns(pkg: Dict[str, Any]) -> Dict[str, Any]:
    """核验每窑导窑参数与每片见证试片是否在真实模拟链上登记。"""
    checks: List[Dict[str, Any]] = []
    chain_index = _chain_index(pkg)
    kiln_rows: List[Dict[str, Any]] = []
    coupon_rows: List[Dict[str, Any]] = []

    for kiln in pkg.get("kilns", []):
        kiln_id = kiln["kiln_id"]
        firing_payload = {
            "kiln_id": kiln_id,
            "firing_params": kiln.get("firing_params"),
            "artifact_ids": [a["artifact_id"] for a in kiln.get("artifacts", [])],
        }
        entry = chain_index.get(("kiln_firing", kiln_id))
        firing_ok = bool(entry and entry.get("digest") == hash_canonical(firing_payload))
        if not entry:
            add_check(checks, "KILN_NOT_REGISTERED", "error",
                      f"窑 {kiln_id} 的导窑参数与同窑实物身份未在模拟链登记", kiln_id=kiln_id)
        elif not firing_ok:
            add_check(checks, "KILN_CHAIN_DIGEST_MISMATCH", "error",
                      f"窑 {kiln_id} 链上登记的导窑参数/实物身份与本地数据不一致",
                      kiln_id=kiln_id, expected=hash_canonical(firing_payload),
                      actual=entry.get("digest"))
        else:
            add_check(checks, "KILN_CHAIN_OK", "info",
                      f"窑 {kiln_id} 导窑参数与同窑实物身份已在链上登记", kiln_id=kiln_id)
        kiln_rows.append({"kiln_id": kiln_id, "name": kiln.get("name"),
                          "firing_params": kiln.get("firing_params"), "chain_ok": firing_ok})

        for coupon in kiln.get("witness_coupons", []):
            coupon_id = coupon["coupon_id"]
            coupon_payload = {k: coupon.get(k) for k in (
                "coupon_id", "kiln_id", "source_layer_id", "source_cell",
                "scope", "covers_artifact_ids", "breakable_once")}
            entry = chain_index.get(("witness_coupon", coupon_id))
            chain_ok = bool(entry and entry.get("digest") == hash_canonical(coupon_payload))
            if not entry:
                add_check(checks, "WITNESS_NOT_REGISTERED", "error",
                          f"见证试片 {coupon_id} 未在模拟链登记", coupon_id=coupon_id)
            elif not chain_ok:
                add_check(checks, "WITNESS_CHAIN_DIGEST_MISMATCH", "error",
                          f"见证试片 {coupon_id} 链上登记的层位/覆盖身份与本地数据不一致",
                          coupon_id=coupon_id, expected=hash_canonical(coupon_payload),
                          actual=entry.get("digest"))

            # 试片取出的真实层次/格位必须指向同窑真实实物所在层。
            source_layer = coupon.get("source_layer_id")
            layer_artifacts = [a for a in kiln.get("artifacts", [])
                               if a.get("layer_id") == source_layer]
            cell_ok = any(a.get("cell") == coupon.get("source_cell") for a in layer_artifacts)
            if not layer_artifacts:
                add_check(checks, "WITNESS_SOURCE_LAYER_INVALID", "error",
                          f"试片 {coupon_id} 取出层次 {source_layer} 不是窑 {kiln_id} 的真实实物层",
                          coupon_id=coupon_id, source_layer_id=source_layer)
            elif not cell_ok:
                add_check(checks, "WITNESS_SOURCE_CELL_INVALID", "error",
                          f"试片 {coupon_id} 登记格位 {coupon.get('source_cell')} 在层 "
                          f"{source_layer} 没有对应同窑实物",
                          coupon_id=coupon_id, source_cell=coupon.get("source_cell"))

            # 覆盖名单只能是同窑实物。单件试片还必须与被证实物同层次/格位：
            # 外形相同但层位不同的货不得互为试片。整批试片以链登记覆盖名单为准。
            artifacts = _artifact_map(pkg)
            cross_layer = []
            wrong_kiln = []
            unknown = []
            is_batch_coupon = coupon.get("scope") == "batch"
            for artifact_id in coupon.get("covers_artifact_ids", []):
                artifact = artifacts.get(artifact_id)
                if artifact is None:
                    unknown.append(artifact_id)
                elif artifact.get("kiln_id") != kiln_id:
                    wrong_kiln.append(artifact_id)
                elif not is_batch_coupon and artifact.get("layer_id") != source_layer:
                    cross_layer.append(artifact_id)
            if unknown:
                add_check(checks, "WITNESS_COVERS_UNKNOWN_ARTIFACT", "error",
                          f"试片 {coupon_id} 覆盖了不存在的实物 {unknown}",
                          coupon_id=coupon_id, artifact_ids=unknown)
            if wrong_kiln:
                add_check(checks, "WITNESS_COVERS_OTHER_KILN", "error",
                          f"试片 {coupon_id} 不能覆盖别的窑的实物 {wrong_kiln}",
                          coupon_id=coupon_id, artifact_ids=wrong_kiln)
            if cross_layer:
                add_check(checks, "WITNESS_CROSS_LAYER_LOOKALIKE", "error",
                          f"单件试片 {coupon_id} 取自层 {source_layer}，不能为外形相同但层位不同的 "
                          f"{cross_layer} 作证；不同层位的货不得互为试片",
                          coupon_id=coupon_id, artifact_ids=cross_layer)

            if not coupon.get("breakable_once", True):
                add_check(checks, "WITNESS_NOT_SINGLE_USE", "error",
                          f"试片 {coupon_id} 未声明一次性折断", coupon_id=coupon_id)

            valid = chain_ok and cell_ok and not cross_layer and not unknown \
                and coupon.get("breakable_once", True) and bool(layer_artifacts)
            if valid:
                add_check(checks, "WITNESS_REGISTRATION_OK", "info",
                          f"试片 {coupon_id} 层位/覆盖身份链登记一致，且只可折断一次",
                          coupon_id=coupon_id, source_layer_id=source_layer,
                          source_cell=coupon.get("source_cell"),
                          covers_artifact_ids=coupon.get("covers_artifact_ids"))
            coupon_rows.append({
                "coupon_id": coupon_id, "kiln_id": kiln_id,
                "source_layer_id": source_layer, "source_cell": coupon.get("source_cell"),
                "covers_artifact_ids": coupon.get("covers_artifact_ids"),
                "chain_ok": chain_ok, "valid": valid,
            })

    errors = [c for c in checks if c["severity"] == "error"]
    return {
        "complete": not errors,
        "error_count": len(errors),
        "checks": checks,
        "kilns": kiln_rows,
        "coupons": coupon_rows,
    }


# ---------------------------------------------------------------------------
# 材料台：链上覆盖的实物与试片清单
# ---------------------------------------------------------------------------

def witness_material_desk(pkg: Dict[str, Any]) -> Dict[str, Any]:
    """材料台交出的只可能是被真实链上登记覆盖的件和试片。"""
    audit = audit_kilns(pkg)
    coupon_validity = {row["coupon_id"]: row["valid"] for row in audit["coupons"]}
    covered_ids: Set[str] = set()

    coupon_view: List[Dict[str, Any]] = []
    for kiln in pkg.get("kilns", []):
        for coupon in kiln.get("witness_coupons", []):
            covered_ids.update(coupon.get("covers_artifact_ids", []))
            coupon_view.append({
                "coupon_id": coupon["coupon_id"],
                "kiln_id": kiln["kiln_id"],
                "scope": coupon.get("scope"),
                "source_layer_id": coupon.get("source_layer_id"),
                "source_cell": coupon.get("source_cell"),
                "covers_artifact_ids": list(coupon.get("covers_artifact_ids", [])),
                "chain_registered": coupon_validity.get(coupon["coupon_id"], False),
                "state": coupon.get("state", "intact"),
            })

    artifact_view: List[Dict[str, Any]] = []
    for artifact in _all_artifacts(pkg):
        artifact_view.append({
            "artifact_id": artifact["artifact_id"],
            "name": artifact.get("name"),
            "kiln_id": artifact.get("kiln_id"),
            "layer_id": artifact.get("layer_id"),
            "cell": artifact.get("cell"),
            "stress_direction": artifact.get("stress_direction"),
            "chain_covered": artifact["artifact_id"] in covered_ids,
            "shippable": artifact.get("shippable", True),
            "look_alike_group": artifact.get("look_alike_group"),
        })

    return {
        "chain_covered_artifacts": artifact_view,
        "witness_coupons": coupon_view,
        "look_alike_boundary": "同外形组内层次/格位不同的件不得互为试片；试片只对登记覆盖名单负责。",
        "audit": {
            "complete": audit["complete"],
            "error_count": audit["error_count"],
        },
    }


# ---------------------------------------------------------------------------
# 质量房台账（试片销减 / 合格票 / 实物放出）
# ---------------------------------------------------------------------------

class QualityLedger:
    """质量房本地台账：记录折断耗用、合格票与实际放出的实物。"""

    def __init__(self) -> None:
        self.consumed_coupons: Dict[str, Dict[str, Any]] = {}
        self.tests: List[Dict[str, Any]] = []
        self.certificates: Dict[str, Dict[str, Any]] = {}
        self.released_artifacts: Set[str] = set()

    def is_consumed(self, coupon_id: str) -> bool:
        return coupon_id in self.consumed_coupons

    def released(self) -> List[str]:
        return sorted(self.released_artifacts)

    def pending_certificates(self, pkg: Dict[str, Any]) -> List[Dict[str, Any]]:
        rows = []
        for order in pkg.get("kiln_orders", []):
            for artifact_id in order.get("artifact_ids", []):
                cert = self.certificates.get(artifact_id)
                rows.append({
                    "order_id": order["order_id"],
                    "artifact_id": artifact_id,
                    "ticket": cert["certificate_id"] if cert else None,
                    "status": "issued" if cert else "pending",
                })
        return rows

    def remaining_coupons(self, pkg: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [{
            "coupon_id": c["coupon_id"],
            "kiln_id": k["kiln_id"],
            "scope": c.get("scope"),
            "state": "consumed" if c["coupon_id"] in self.consumed_coupons
            else c.get("state", "intact"),
            "source_layer_id": c.get("source_layer_id"),
            "source_cell": c.get("source_cell"),
            "covers_artifact_ids": list(c.get("covers_artifact_ids", [])),
        } for k in pkg.get("kilns", []) for c in k.get("witness_coupons", [])]

    def snapshot(self, pkg: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "consumed_coupon_ids": sorted(self.consumed_coupons),
            "tests": copy.deepcopy(self.tests),
            "certificates": copy.deepcopy(self.certificates),
            "released_artifact_ids": self.released(),
            "pending": self.pending_certificates(pkg),
            "remaining_coupons": self.remaining_coupons(pkg),
        }


def _stress_plan(pkg: Dict[str, Any]) -> Dict[str, Any]:
    return pkg.get("quality_room", {}).get("stress_plan", {})


def _cabinet_readings(pkg: Dict[str, Any]) -> Dict[str, Any]:
    return pkg.get("quality_room", {}).get("cabinet_readings", {})


def evaluate_certificate(pkg: Dict[str, Any], order_id: str, mode: str,
                         coupon_id: str, artifact_ids: List[str],
                         ledger: QualityLedger,
                         tested_at: Optional[str] = None,
                         stress_override: Optional[Dict[str, str]] = None,
                         dry_run: bool = False) -> Dict[str, Any]:
    """质量房同一发货入口的一次合格票办理。

    mode:
      - ``batch``：同窑整批验，一次折断一片覆盖整批的试片；
      - ``single``：独立见证逐件验，一次折断一片单件试片。

    一次实际破坏性试验恰好耗用一片登记试片；实测值原样采纳，不做平滑替换。
    ``dry_run`` 只评估不写台账，供同日调度推演使用。
    """
    stress_override = stress_override or {}
    checks: List[Dict[str, Any]] = []
    order = find_by_id(pkg.get("kiln_orders", []), order_id)
    if order is None:
        raise KeyError(f"烧窑订单不存在: {order_id}")
    if mode not in {"batch", "single"}:
        raise ValueError("mode 必须是 batch 或 single")

    kiln = _kiln_map(pkg).get(order.get("kiln_id", ""))
    coupon = _coupon_map(pkg).get(coupon_id)
    artifacts = _artifact_map(pkg)
    requested = list(artifact_ids)
    requested_set = set(requested)

    # 1) 订单合格票时限。
    deadline = order.get("certificate_deadline")
    if tested_at and deadline:
        if minutes_between(tested_at, deadline) < 0:
            add_check(checks, "CERT_DEADLINE_MISSED", "error",
                      f"试验完成时刻 {tested_at} 已错过订单 {order_id} 的合格票时限 {deadline}",
                      order_id=order_id, tested_at=tested_at, deadline=deadline)
        else:
            add_check(checks, "CERT_DEADLINE_OK", "info",
                      f"试验时刻 {tested_at} 在订单 {order_id} 时限 {deadline} 之内",
                      order_id=order_id, tested_at=tested_at, deadline=deadline)

    # 2) 试验工位/夹具可用性。
    station = find_by_id(pkg.get("quality_room", {}).get("test_stations", []),
                         order.get("test_station_id", ""))
    if station is None:
        add_check(checks, "TEST_STATION_NOT_FOUND", "error",
                  f"质量房试验工位未登记：{order.get('test_station_id')}")
    elif not station.get("available", True):
        add_check(checks, "TEST_STATION_UNAVAILABLE", "error",
                  f"试验工位 {station['id']} 不可用", station_id=station["id"])

    # 3) 试片必须存在、属于本窑、链上登记有效。
    audit = audit_kilns(pkg)
    valid_coupon_ids = {row["coupon_id"] for row in audit["coupons"] if row["valid"]}
    if coupon is None:
        add_check(checks, "WITNESS_COUPON_NOT_FOUND", "error",
                  f"见证试片不存在：{coupon_id}", coupon_id=coupon_id)
    else:
        if coupon.get("kiln_id") != order.get("kiln_id"):
            add_check(checks, "WITNESS_WRONG_KILN", "error",
                      f"试片 {coupon_id} 属于窑 {coupon.get('kiln_id')}，不能用于订单 {order_id}"
                      f"（窑 {order.get('kiln_id')}）",
                      coupon_id=coupon_id, order_kiln_id=order.get("kiln_id"))
        if coupon_id not in valid_coupon_ids:
            add_check(checks, "WITNESS_REGISTRATION_INVALID", "error",
                      f"试片 {coupon_id} 的链登记/层位/覆盖身份核验未过", coupon_id=coupon_id)
        if ledger.is_consumed(coupon_id):
            record = ledger.consumed_coupons[coupon_id]
            add_check(checks, "WITNESS_ALREADY_CONSUMED", "error",
                      f"试片 {coupon_id} 已在 {record.get('tested_at')} 的一次破坏性试验中断裂销减，"
                      "不能交给第二个班再折一次",
                      coupon_id=coupon_id, consumed_by=record)
        # 4) 同外形不同层位：单件试片的层位必须与被证实物一致。整批试片的
        # 跨层覆盖以链上登记的覆盖名单为准，不在这里按层位拦截。
        for artifact_id in requested:
            artifact = artifacts.get(artifact_id)
            if artifact and mode == "single" \
                    and artifact.get("layer_id") != coupon.get("source_layer_id"):
                add_check(checks, "WITNESS_CROSS_LAYER_LOOKALIKE", "error",
                          f"试片 {coupon_id} 取自层 {coupon.get('source_layer_id')}，"
                          f"实物 {artifact_id} 在层 {artifact.get('layer_id')}；"
                          "外形相同也不得跨层位互为试片",
                          coupon_id=coupon_id, artifact_id=artifact_id,
                          coupon_layer_id=coupon.get("source_layer_id"),
                          artifact_layer_id=artifact.get("layer_id"))

        # 5) 覆盖范围与试验模式。
        covers = set(coupon.get("covers_artifact_ids", [])) if coupon else set()
        coupon_scope = coupon.get("scope") if coupon else None
        if mode == "batch":
            if coupon_scope != "batch":
                add_check(checks, "BATCH_REQUIRES_BATCH_COUPON", "error",
                          f"同窑整批验必须使用 scope=batch 的整批试片；{coupon_id} 登记为 "
                          f"{coupon_scope}", coupon_id=coupon_id, scope=coupon_scope)
            order_set = set(order.get("artifact_ids", []))
            if covers != order_set:
                add_check(checks, "BATCH_COUPON_SCOPE_MISMATCH", "error",
                          f"整批试验要求试片恰好覆盖订单全部实物 {sorted(order_set)}，"
                          f"试片 {coupon_id} 实际覆盖 {sorted(covers)}",
                          coupon_id=coupon_id, expected=sorted(order_set), actual=sorted(covers))
            if requested_set != order_set:
                add_check(checks, "BATCH_SCOPE_MISMATCH", "error",
                          "同窑整批验必须一次验完订单全部实物，不能只验其中一件",
                          requested=sorted(requested_set), order_artifact_ids=sorted(order_set))
        else:
            if coupon_scope != "single":
                add_check(checks, "SINGLE_REQUIRES_SINGLE_COUPON", "error",
                          f"独立见证逐件验必须使用 scope=single 的单件试片；{coupon_id} 登记为 "
                          f"{coupon_scope}", coupon_id=coupon_id, scope=coupon_scope)
            if len(requested) != 1:
                add_check(checks, "SINGLE_TEST_ONE_ARTIFACT", "error",
                          "独立见证逐件验一次只能验一件实物", requested=sorted(requested))
            target = requested[0] if requested else None
            if target is not None and covers != {target}:
                add_check(checks, "SINGLE_COUPON_SCOPE_MISMATCH", "error",
                          f"单件试验要求试片只覆盖该件 {target}，试片 {coupon_id} 覆盖 {sorted(covers)}",
                          coupon_id=coupon_id, target=target, actual=sorted(covers))
            missing = requested_set - set(order.get("artifact_ids", []))
            if missing:
                add_check(checks, "ARTIFACT_NOT_IN_ORDER", "error",
                          f"实物 {sorted(missing)} 不属于订单 {order_id}", artifact_ids=sorted(missing))

    # 6) 重点应力方向：质量房记录必须与登记方向一致；只改记录方向不允许。
    readings = _cabinet_readings(pkg)
    measured_rows: List[Dict[str, Any]] = []
    plan = _stress_plan(pkg)
    for artifact_id in requested:
        artifact = artifacts.get(artifact_id)
        if artifact is None:
            continue
        registered_direction = artifact.get("stress_direction")
        recorded_direction = stress_override.get(artifact_id, registered_direction)
        if recorded_direction != registered_direction:
            add_check(checks, "STRESS_DIRECTION_TAMPERED", "error",
                      f"实物 {artifact_id} 登记重点应力方向为 {registered_direction}，"
                      f"质量房记录被改成 {recorded_direction}；只改应力方向不能重办合格票",
                      artifact_id=artifact_id, registered=registered_direction,
                      recorded=recorded_direction)
        allowed = plan.get("allowed_directions", [])
        if allowed and registered_direction not in allowed:
            add_check(checks, "STRESS_DIRECTION_NOT_PLANNED", "error",
                      f"实物 {artifact_id} 的应力方向 {registered_direction} 不在质量房试验方向表内",
                      artifact_id=artifact_id, allowed=allowed)

        # 7) 采纳入柜实测值（原值采纳），按登记方向读数判定基线。
        bundle = readings.get(artifact_id, {})
        raw = bundle.get(recorded_direction)
        if isinstance(raw, dict):
            value = raw.get("value_mpa")
            measured_at = raw.get("measured_at")
        else:
            value = raw
            measured_at = bundle.get("measured_at")
        threshold = plan.get("min_pass_strength_mpa")
        row = {
            "artifact_id": artifact_id,
            "stress_direction": recorded_direction,
            "measured_strength_mpa": value,
            "min_pass_strength_mpa": threshold,
            "measured_at": measured_at,
        }
        measured_rows.append(row)
        if value is None:
            add_check(checks, "CABINET_READING_MISSING", "error",
                      f"实物 {artifact_id} 缺少方向 {recorded_direction} 的入柜实测值",
                      artifact_id=artifact_id, stress_direction=recorded_direction)
        elif threshold is not None and float(value) < float(threshold):
            add_check(checks, "CABINET_READING_BELOW_BASELINE", "error",
                      f"实物 {artifact_id} 入柜实测 {value}MPa 低于合格基线 {threshold}MPa",
                      **row)
        else:
            add_check(checks, "CABINET_READING_ACCEPTED", "info",
                      f"实物 {artifact_id} 采纳方向 {recorded_direction} 入柜实测 {value}MPa"
                      f"（基线 {threshold}MPa）", **row)

    errors = [c for c in checks if c["severity"] == "error"]
    passed = not errors
    certificate_ids: List[str] = []

    test_record = {
        "order_id": order_id,
        "kiln_id": order.get("kiln_id"),
        "mode": mode,
        "coupon_id": coupon_id,
        "artifact_ids": requested,
        "tested_at": tested_at,
        "station_id": order.get("test_station_id"),
        "passed": passed,
        "measurements": measured_rows,
        "dry_run": dry_run,
    }

    if passed and not dry_run:
        # 一次实际破坏性试验：恰好登记销减一片见证试片。
        ledger.consumed_coupons[coupon_id] = {
            "order_id": order_id, "mode": mode, "tested_at": tested_at,
            "artifact_ids": requested,
        }
        for artifact_id in requested:
            certificate_id = f"CERT-{artifact_id}"
            ledger.certificates[artifact_id] = {
                "certificate_id": certificate_id,
                "order_id": order_id,
                "artifact_id": artifact_id,
                "kiln_id": order.get("kiln_id"),
                "coupon_id": coupon_id,
                "mode": mode,
                "tested_at": tested_at,
                "stress_direction": artifacts[artifact_id].get("stress_direction"),
            }
            ledger.released_artifacts.add(artifact_id)
            certificate_ids.append(certificate_id)
        ledger.tests.append(test_record)
    elif not dry_run:
        # 失败/阻断的试验也留痕，但不销减试片、不发票。
        ledger.tests.append(test_record)

    return {
        "order_id": order_id,
        "kiln_id": order.get("kiln_id"),
        "mode": mode,
        "coupon_id": coupon_id,
        "requested_artifact_ids": requested,
        "tested_at": tested_at,
        "status": "certified" if passed else "blocked",
        "checks": checks,
        "measurements": measured_rows,
        "certificate_ids": certificate_ids,
        "released_artifact_ids": sorted(requested_set) if passed else [],
        "dry_run": dry_run,
    }


# ---------------------------------------------------------------------------
# 同日两窑等票：检测员一次窗口的调度推演
# ---------------------------------------------------------------------------

def _make_plan(plan_id: str, description: str, jobs: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"plan_id": plan_id, "description": description, "jobs": jobs}


def build_inspection_plans(pkg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """枚举检测员 13:10 起的两种可行排法（先不写台账）。"""
    orders = {o["order_id"]: o for o in pkg.get("kiln_orders", [])}
    order_a = orders["ORD-KILN-A"]
    order_b = orders["ORD-KILN-B"]
    coupons = _coupon_map(pkg)

    plans: List[Dict[str, Any]] = []

    # 排法一：一次整批完整试验（先甲整批；先乙整批也错过乙时限，一并推演）。
    batch_jobs = [
        {"order_id": "ORD-KILN-A", "mode": "batch", "coupon_id": "SW-A-BOTH",
         "artifact_ids": list(order_a["artifact_ids"]), "start_at": INSPECTOR_START,
         "duration_minutes": BATCH_TEST_MINUTES,
         "end_at": "13:40", "deadline": order_a["certificate_deadline"]},
        {"order_id": "ORD-KILN-B", "mode": "single", "coupon_id": "SW-B-1",
         "artifact_ids": list(order_b["artifact_ids"]), "start_at": "13:40",
         "duration_minutes": SINGLE_TEST_MINUTES,
         "end_at": "14:00", "deadline": order_b["certificate_deadline"]},
    ]
    plans.append(_make_plan(
        "plan-batch-a-first",
        "13:10 起只做一次整批完整试验：甲整批（耐热夹 13:40 测完），乙只能排到其后",
        batch_jobs))

    b_first_jobs = [
        {"order_id": "ORD-KILN-B", "mode": "single", "coupon_id": "SW-B-1",
         "artifact_ids": list(order_b["artifact_ids"]), "start_at": INSPECTOR_START,
         "duration_minutes": SINGLE_TEST_MINUTES,
         "end_at": "13:30", "deadline": order_b["certificate_deadline"]},
        {"order_id": "ORD-KILN-A", "mode": "batch", "coupon_id": "SW-A-BOTH",
         "artifact_ids": list(order_a["artifact_ids"]), "start_at": "13:30",
         "duration_minutes": BATCH_TEST_MINUTES,
         "end_at": "14:00", "deadline": order_a["certificate_deadline"]},
    ]
    plans.append(_make_plan(
        "plan-batch-b-then-a",
        "先乙单件，再对甲做一次整批完整试验（30 分钟）",
        b_first_jobs))

    # 排法二：先乙单件，再在 14:00 前检完甲的一件（独立见证逐件验）。
    split_jobs = [
        {"order_id": "ORD-KILN-B", "mode": "single", "coupon_id": "SW-B-1",
         "artifact_ids": list(order_b["artifact_ids"]), "start_at": INSPECTOR_START,
         "duration_minutes": SINGLE_TEST_MINUTES,
         "end_at": "13:30", "deadline": order_b["certificate_deadline"]},
        {"order_id": "ORD-KILN-A", "mode": "single", "coupon_id": "SW-A-1",
         "artifact_ids": ["ART-A-1"], "start_at": "13:30",
         "duration_minutes": SINGLE_TEST_MINUTES,
         "end_at": "13:50", "deadline": order_a["certificate_deadline"]},
    ]
    plans.append(_make_plan(
        "plan-split-singles",
        "先给乙做单件试验，再在 14:00 前用单件试片检完甲的一件",
        split_jobs))

    # 标注每个作业的时序/时限可行性，并用 dry_run 跑全部质量房闸门。
    ledger = QualityLedger()
    for plan in plans:
        plan["jobs_feasible"] = True
        plan["timeline_ok"] = True
        batch_count = sum(1 for j in plan["jobs"] if j["mode"] == "batch")
        single_count = sum(1 for j in plan["jobs"] if j["mode"] == "single")
        # 检测员 13:10 起的硬能力边界：最多一次整批完整试验，或两次单件试验。
        plan["within_inspector_capacity"] = (
            (batch_count == 1 and single_count == 0) or
            (batch_count == 0 and single_count <= 2)
        )
        cursor = INSPECTOR_START
        for job in plan["jobs"]:
            if minutes_between(cursor, job["start_at"]) < 0:
                plan["timeline_ok"] = False
            if minutes_between(job["end_at"], job["deadline"]) < 0:
                job["meets_deadline"] = False
                plan["jobs_feasible"] = False
            else:
                job["meets_deadline"] = True
            result = evaluate_certificate(
                pkg, job["order_id"], job["mode"], job["coupon_id"],
                job["artifact_ids"], ledger, tested_at=job["end_at"], dry_run=True)
            job["dry_run_status"] = result["status"]
            job["error_codes"] = [c["code"] for c in result["checks"]
                                  if c["severity"] == "error"]
            if result["status"] != "certified":
                plan["jobs_feasible"] = False
            cursor = job["end_at"]
        plan["feasible"] = (plan["timeline_ok"] and plan["jobs_feasible"]
                            and plan["within_inspector_capacity"])
    return plans


def run_inspection_day(pkg: Dict[str, Any]) -> Dict[str, Any]:
    """执行题面同日两窑等票场景，返回各排法结论并实际落地推荐排法。"""
    plans = build_inspection_plans(pkg)
    recommended = next((p for p in plans if p["feasible"]), None)

    ledger = QualityLedger()
    job_reports: List[Dict[str, Any]] = []
    if recommended is not None:
        for job in recommended["jobs"]:
            result = evaluate_certificate(
                pkg, job["order_id"], job["mode"], job["coupon_id"],
                job["artifact_ids"], ledger, tested_at=job["end_at"])
            job_reports.append(result)

    return {
        "inspector_start": INSPECTOR_START,
        "capability": {
            "one_full_batch_test_minutes": BATCH_TEST_MINUTES,
            "one_single_test_minutes": SINGLE_TEST_MINUTES,
            "note": "13:10 起只来得及做一次整批完整试验，或先乙单件再检甲一件。",
        },
        "plans": plans,
        "recommended_plan_id": recommended["plan_id"] if recommended else None,
        "executed_jobs": job_reports,
        "released_artifact_ids": ledger.released(),
        "pending_certificates": ledger.pending_certificates(pkg),
        "remaining_coupons": ledger.remaining_coupons(pkg),
        "ledger": ledger.snapshot(pkg),
    }
