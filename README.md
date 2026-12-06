# 陶模分层交付、对齐、开窑调度与烧后合格票（exercise 2186）

这是一个纯 Python 标准库实现的本地陶模办理系统。它把题面中的“模拟链摘要、块内位置、原图实收、共同基准、坐标原点、叠接授权、坯厚、模头、锁定旧成品、修订重加工、唯一整坯时段和新客户入口”落成可执行规则，并在其上再落一层烧窑后的“**可折断见证试片、入柜实测、合格票时限与同日检测调度**”规则，生成可离线打开的格形坯件与合格票（HTML + SVG/JSON）。

## 直接答案

- **指纹全部正确，并不代表任意同名图层都能互换。** 样包中 9 张图样的摘要指纹、8 张已到原图的 SHA-256 和 14 段模拟链全部校验通过；唯一未到的 `D-STANDALONE-01` 只阻断真正依赖它的 `ORD-MISSING`。
- **能按题面普通单交给外间并照样制出的带层次陶模是定版构建 `BUILD-NORMAL-LEGAL`**：
  - 底坯 `D-BASE-NORMAL` 的两格宽凸缘 `BASE-FLANGE` 位于共同格网 `[2,0,2,1]`；
  - 法定面层 `D-TOP-LEGAL` 的稿纸原点映射为 `transform=[2,0]`，其缺口 `TOP-NOTCH` 从稿纸坐标 `[0,0,2,1]` 变换到物理坐标 `[2,0,2,1]`，与凸缘逐格重合；
  - 原图、链、共同基准、叠接授权、12 mm 约定坯厚和 `HEAD-GRID-12` 均通过；
  - 产出：`output/grid-blank-normal.html` / `.svg`，估算耗料 **56,800 mm³ = 56.8 cm³**。
- **同名真实另一版 `D-TOP-ALT` 不能替换法定面层。** 它自己的构建 `BUILD-TOP-ALT` 指纹和授权都合法，但装入普通单后同时触发：
  1. `SURFACE_VERSION_NOT_REGISTERED_FOR_BUILD`：版本/构建登记不符；
  2. `FEATURE_ALIGNMENT_MISMATCH`：缺口实际在 `[0,0,2,1]`，期望 `[2,0,2,1]`；
  3. `OVERLAP_AUTHOR_NOT_AUTHORIZED`：另一版作者不在普通单叠接授权名单。
  诊断件：`output/normal-swap-alt-blocked.html`。
- **恢复法定面层后，只换额定 8 mm 的薄模头 `HEAD-THIN-8` 仍不能加工**：坯料检查通过，但 `MOLD_HEAD_THICKNESS_BELOW_REQUIRED`（8 < 12 mm）。诊断件：`output/normal-thin-head-blocked.html`；换回 `HEAD-GRID-12` 后立即出件。
- **开窑前本次选定工艺为 `stacked_whole`（乙的同尺寸双层获准叠成、整坯一次定形）**：
  - 乙 `ORD-B` 使用唯一整坯时段 `SLOT-WHOLE-01`，`used_by=ORD-B`；
  - 乙拿到实际坯件：`output/order-b-whole-blank.html` / `.svg`，耗料 43.2 cm³；
  - 甲修订 `REV-A-01` 后只需重加工块 `BLK-A-PATTERN`（`团云纹 → 回字纹`，2×2 格，增量耗料 1,600 mm³）；
  - 甲的 `A-BASE-BODY`、`A-INSERT-FRAME` 等未改块全部仍可复用；
  - 甲的修订分析件：`output/order-a-revision-plan.html`。
- **备选工艺 `modular_inset` 也已实现并验证**：若选择甲的可复刻独立嵌层路线，则甲产出 `output/order-a-inset-replaceable.html`，只重做修订局部块，且 `SLOT-WHOLE-01` 保持空闲，可留给乙。
- **新客户办理入口**：`web/intake.html` 是可直接打开的表单；也可启动本地服务：

  ```bash
  python -m clay_mold serve --host 127.0.0.1 --port 8765
  # 浏览器打开 http://127.0.0.1:8765/
  ```

  CLI 录入样例：

  ```bash
  python -m clay_mold intake --input examples/new-customer.json
  ```

  已用另一组 5×5 层位和 `HEAD-XY-12` 通过 HTTP API 端到端验证，生成 `output/intake/NEW-CUST-WEB-01.*`。

## 烧后合格票：哪一窑的陶件能发票（第二部分直接答案）

烧完的铸样外形一样，但**合格票只认真实模拟链登记的“层次+格位+覆盖身份+一次性折断”**，不看外形：

- **链登记**：每窑一段 `kiln_firing`（导窑参数 + 同窑实物身份），每片见证试片一段
  `witness_coupon`（真实取出层次/格位、`scope=batch|single`、覆盖实物名单、`breakable_once`），
  追加在原有 14 段链之后（现共 20 段），链指纹全部可验（`python -m clay_mold kiln-audit`）。
- **材料台**（`kiln-desk`）只交出链上覆盖的 4 件实物与 4 片试片；甲窑 `ART-A-1`（面层
  `L-A-INSERT` 格位 `[2,2]`）与 `ART-A-2`（底坯层 `L-A-BASE` 格位 `[4,4]`）同外形但层位不同，
  不得互为试片；`ART-A-STOCK-TWIN` 是同外形库存件，标记 `shippable=false`，其试片
  `SW-A-1-ALT` 不能拿去给面层货作证。
- **合法普通单**：乙窑逐件验，`SW-B-1` 13:30 折断、采纳 `ART-B-1` 竖向入柜实测 55.1 MPa
  （基线 40 MPa），签发 `CERT-ART-B-1` 并放出实物（`output/kiln-legal-cert.html`）。
  甲窑也可同窑整批验：`SW-A-BOTH` 一次折断覆盖两件，同时发两张票。
- **同一发货入口的三种重办全部被挡**（实测值保持不动）：
  1. 只把见证片换成另一层位的 `SW-A-1-ALT` → `WITNESS_CROSS_LAYER_LOOKALIKE` +
     `SINGLE_COUPON_SCOPE_MISMATCH`（`output/kiln-swap-layer-blocked.html`）；
  2. 只把质量房记录的应力方向 `vertical→lateral` → `STRESS_DIRECTION_TAMPERED`，且侧向
     读数 31 MPa 低于基线 → `CABINET_READING_BELOW_BASELINE`
     （`output/kiln-stress-tamper-blocked.html`）；
  3. 同一片试片折断后第二个班再折一次 → `WITNESS_ALREADY_CONSUMED`，不发第二张票
     （`output/kiln-replay-consumed-blocked.html`）。
  另有模式闸门：整批试片不能逐件用（`SINGLE_REQUIRES_SINGLE_COUPON`），单件试片不能跑整批
  （`BATCH_REQUIRES_BATCH_COUPON`），错过订单时限 → `CERT_DEADLINE_MISSED`。
- **同日两窑等票（13:10 起检测员窗口）的结论**（`inspection-day`，
  `output/inspection-day.html`）：
  - 先做甲整批（13:10→13:40）→ 乙只能 14:00 完，错过 **13:40** 时限，不可行；
  - 先乙单件再甲整批 → 闸门全过但等于“一次整批 + 一次单件”，超出检测员一次窗口能力，不可行；
  - **唯一可行排法 `plan-split-singles`**：先乙单件（13:10→13:30，耐热夹），再逐件验甲一件
    （13:30→13:50）。
  - **实际放出实物：`ART-B-1`、`ART-A-1`**；
  - **留下待办的票：`ART-A-2`（ORD-KILN-A 第二件，无票 pending）**；
  - **剩余试片：整批片 `SW-A-BOTH`（未折断）、跨层位片 `SW-A-1-ALT`（未折断）**；
    已销减：`SW-B-1`、`SW-A-1` 各一片，台账中状态 `consumed`。

## 快速运行

```bash
# 1. 生成确定性样包和原始 SVG（仓库已附带生成结果，可跳过）
python scripts/build_demo_package.py

# 2. 运行全部 24 个单元/HTTP 测试（含烧窑/试片/合格票 13 个）
python -m unittest discover -s tests -v

# 3. 运行题面全场景，生成 output/ 下所有报告和 HTML/SVG 坯件
python -m clay_mold demo

# 4. 只做包审计 / 材料台视图
python -m clay_mold audit --package examples/package.json --json output/audit-report.json
python -m clay_mold desk --package examples/package.json --json output/material-desk.json

# 5. 单独评估普通单 / 替换另一版面层 / 换薄模头
python -m clay_mold produce ORD-NORMAL
python -m clay_mold produce ORD-NORMAL --top D-TOP-ALT
python -m clay_mold produce ORD-NORMAL --head HEAD-THIN-8

# 6. 分别执行窑前两种工艺
python -m clay_mold session stacked_whole
python -m clay_mold session modular_inset

# 7. 新客户入口
python -m clay_mold intake --input examples/new-customer.json
python -m clay_mold serve

# 8. 烧后合格票领域
python -m clay_mold kiln-audit                       # 窑/试片模拟链登记审计
python -m clay_mold kiln-desk                        # 链覆盖实物与试片材料台
python -m clay_mold inspection-day                   # 同日两窑等票调度推演与执行
# 合法普通单（逐件验）与两类重办阻断：
python -m clay_mold certify ORD-KILN-B --mode single --coupon SW-B-1 \
    --artifacts ART-B-1 --tested-at 13:30
python -m clay_mold certify ORD-KILN-A --mode single --coupon SW-A-1-ALT \
    --artifacts ART-A-1 --tested-at 13:55           # 换层位 → blocked
python -m clay_mold certify ORD-KILN-A --mode single --coupon SW-A-1 \
    --artifacts ART-A-1 --tested-at 13:55 --stress-override ART-A-1=lateral  # 改方向 → blocked
python -m clay_mold certify ORD-KILN-A --mode batch --coupon SW-A-BOTH \
    --artifacts ART-A-1,ART-A-2 --tested-at 13:40   # 同窑整批验，两张票
```

或直接运行 `./run_demo.sh`。

## 目录结构

```text
clay_mold/
  core.py        # 指纹/模拟链、几何变换、审计、订单闸门、修订调度、intake 校验
  kiln.py        # 烧窑链登记审计、见证试片一次性销减、合格票闸门、同日检测调度
  kiln_render.py # 合格票/材料台/调度结果的离线 HTML 渲染
  render.py      # 无外部依赖的 SVG/HTML 格形坯件渲染
  cli.py         # audit/produce/session/intake/kiln-audit/kiln-desk/certify/
                 # inspection-day/demo/serve 与本地 HTTP API
  __main__.py    # python -m clay_mold
web/
  intake.html    # 新客户层位置+工具录入表单（file:// 可导出 JSON，http 可存档）
examples/
  package.json   # 题面确定性样包：链、图样、构建、材料、订单、修订、窑/试片/质量房
  originals/     # 各作者另送的原始 SVG（SHA-256 已绑定）
  new-customer.json
scripts/
  build_demo_package.py
baseline_checks/
  build.py       # 起始版本对照：两份真实原图各自的定版构建与原点变换
tests/
  test_clay_mold.py
  test_kiln_certificates.py
output/          # demo 生成的报告、HTML/SVG、受理单和索引
.pilot-baseline/ # 从起始提交置的对照工作树（git worktree，已 gitignore）
```

## 包数据契约（接入真实包时）

- `drawings[]`：`drawing_id/name/author/version/grid/thickness_mm/blocks[]`；`summary_digest` 是对
  `{drawing_id,name,author,version,grid,blocks}` 的规范 JSON SHA-256。
- `drawings[].original_path`：相对于 `package.json` 的原图文件；`original_sha256` 绑定实收文件。
  `received=false` 且文件缺失表示原图未到。
- `chain[]`：模拟链段，hash payload 为
  `{seq,kind,subject_id,digest,prev_hash}` 的规范 JSON SHA-256。
- `builds[]`：每个合法构建指定 `base_datum_id`、网格、层 `drawing_id + transform=[dx,dy]`、
  叠接区域和作者授权。同名图样可以有不同 `drawing_id/version/transform/build_id`。
- `orders[]`：引用 `build_id`，给出约定坯厚、坯料、模头、工位、对齐要求和可选整坯时段。
- `materials`：坯料体积/厚度、模头额定坯厚、工位、唯一 `whole_blank_slots`、不可再切旧成品。
- `revisions[]`：已批准修订及目标块；引擎据此输出块级重加工集合和可复用块集合。
- 新客户 intake JSON 可直接使用 `examples/new-customer.json` 的结构；网页表单提交同一 schema。
- `kilns[]`：每窑给 `firing_params`（导窑参数）、`artifacts[]`（实物的真实 `layer_id`+`cell`、
  重点应力方向、同外形组、是否可发货）和 `witness_coupons[]`（`scope=batch|single`、取出层位、
  覆盖实物名单、`breakable_once`）。两类新增链段：`kiln_firing` 的 payload 为
  `{kiln_id,firing_params,artifact_ids}`；`witness_coupon` 的 payload 为
  `{coupon_id,kiln_id,source_layer_id,source_cell,scope,covers_artifact_ids,breakable_once}`。
- `quality_room`：试验工位/耐热夹（整批 30 分钟、单件 20 分钟）、允许应力方向与合格基线、
  各件各方向的入柜实测值（原值采纳）；`kiln_orders[]` 给出订单实物、工位与合格票时限。

## 闸门顺序

1. 模拟链、摘要指纹、原图文件指纹和实收状态；
2. 构建/基准/格距引用完整性；
3. 替换层是否属于本构建的定版登记；
4. 稿纸原点变换后，缺口格子集合是否等于凸缘格子集合，并检查是否越出共同格网；
5. 锁定外缘和叠接作者授权；
6. 坯料厚度/体积、模头额定坯厚、工位；
7. 整坯时段占用；
8. 修订目标块、重加工耗料和未改块复用；
9. 烧窑/试片链登记：导窑参数、试片层位格位与覆盖身份是否在真实链上；
10. 合格票：订单时限、试验工位、试片归属/模式/覆盖、同外形跨层位禁令、应力方向记录一致性、
    入柜实测基线；通过后折断销减恰好一片试片、发票并登记放出实物。

任一 error 都会使订单状态为 `blocked`；阻断时仍可生成诊断 HTML/SVG/JSON，但不会被标记为可交付坯件，
也不会销减试片或签发合格票。

## 验证记录

- `python -m unittest discover -s tests`：**24 tests OK**（原 11 个 + 烧窑/试片/合格票 13 个），
  覆盖链扩展、材料台链覆盖清单、合法整批/逐件发票、换层位/改应力方向/二次折断阻断、
  模式互斥、时限、dry-run 不销减和同日两窑调度结论。
- `python -m clay_mold demo`：`DEMO_OK`，所有 SVG 通过 XML 解析、所有新增 HTML 通过 HTML 解析。
- 对照工作树 `.pilot-baseline/`（起始提交 169dbdb 的 `git worktree`）中
  `baseline_checks/build.py` 与原 11 个测试保持通过，确认两份实图归属
  （`D-TOP-LEGAL→[2,0]/BUILD-NORMAL-LEGAL`、`D-TOP-ALT→[0,0]/BUILD-TOP-ALT`）未被改动。
- 本地服务手工验证：`GET /` 200；`POST /api/intake` 对另一组 5×5 层位返回 `accepted=true`；
  生成的坯件 URL `GET /artifacts/intake/intake-NEW-CUST-WEB-01.html` 200。
