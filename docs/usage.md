# 短剧编剧使用说明

本手册对应 2027-01-02 发布的 [v3.1.0](versions/v3.1.md)。[复核一场戏](#复核一场戏里的转折) · [试写一集](#在临时项目中生成主笔简报) · [按段试排](#按段复核反应和动作) · [正式项目](#正式项目工作流) · [架构设计](current-design.md)

直接在 Codex 对话里立项、续写或审稿即可，示例见[项目首页](../README.md)。下文命令从仓库根目录运行。试戏、局改和仅审核无需初始化整季。正式项目仍要经过创作者确认、审稿和交付检查。

本仓库会话和三个角色请求 6.3 / max。其他项目只装技能时沿用该项目模型。可[按难题选卡](../mm-write-short-drama/references/showrunner-operations.md#按场选读知识卡)，也可直接交独立稿。卡库不在作品上级目录时，给 `catalog` 或 `lookup` 加 `--kb` 指向个人库。

## 复核一场戏里的转折

可以直接说“这场他答应得太快了。先读正文，再从两人的来意、接话和态度变化找原因，暂时别改”。总编剧先保留首读感受，再把疑点放回对话，检查人物听到了什么、为什么愿意做、又凭什么知道具体该做什么。只想试写一场时，不需要建整季档案。

主笔写完后，可以遮住下一句，试着从对手的处境往下接。人物认了错，愿意付出多大代价？想帮忙，又从哪里知道怎么帮？返修时把新旧两段分别读到双方下一次选择，听听改顺了一个人的话，有没有剪掉另一个人改主意的理由。

### 已有首读回执时定位原句

启用中枢后，先把审稿任务的 `input.txt` 交给读者，只看匿名正文和观众已知的前文。用 `first-read` 保存实际笔记，再用 `context` 复核。将 `SKILL_DIR` 和 `PROJECT` 指向技能目录和作品目录，`REVIEW_TASK` 与 `READING` 分别指向这次审稿任务和首读回执的 `record.json` 文件。

```sh
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" context \
  --task "$REVIEW_TASK" --reading "$READING" --quote '你先走'
```

- `--quote` 按单行原文片段定位。多行匹配时，加 `--line` 和原稿行号。也可只给 `--line`。从第 1 行算起，空行也计数。两个参数并用时须指向同一行。
- `sceneCheck` 供二读时参考。传入定位参数后，`exchange` 另列目标行及前后各至多两条非空台词或动作。程序跳过人物表、注释和控制信息，遇到正式场头即停。自由格式稿件和相隔较远的前因仍需回看原场。
- 指定 `audienceSources` 提供前情时，程序会对照完整原文件检查可见范围。若选中维护段或跨行注释中的内容，请重新选择只含正文的起止行再提交。
- 读者判断是有意回避、默契还是漏写反应。片段不扩大局改授权。审稿报告里的保留句和问题引文须来自演员可见的正文。详见[主笔复读方法](../mm-write-short-drama/references/scene-and-dialogue.md#从对手那边再听一遍)和[审稿命令](../mm-write-short-drama/references/showrunner-operations.md#审稿的两步与知识检索)。

### 在临时项目里复核一句重复的对白

下面的示例只演示本地命令。它用预填的同会话笔记走一遍首读登记，不调用模型，不计作独立盲评。运行结束后临时项目自动清理。

```sh
python3 -B - <<'PY'
import json, subprocess, sys, tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    def run_hub(*args):
        cmd = [sys.executable, "-B", "mm-write-short-drama/scripts/showrunner.py", tmp, *args]
        return json.loads(subprocess.check_output(cmd))

    run_hub("configure", "--enabled", "yes")
    (work / "scene.md").write_text("""## 1-1 夜 内 裁缝铺
小冬：你先走。
阿满：我走了谁给你穿针？
小冬把线头捻了两遍，没穿进去。
小冬：你先走。
阿满把三根穿好线的针扎进针包，拎起书包。
""", encoding="utf-8")
    spec = work / "spec.json"
    spec.write_text(json.dumps({"path": "scene.md"}), encoding="utf-8")
    draft = run_hub("import-draft", "--spec", spec)
    spec.write_text(json.dumps({"intent": "diagnosis", "target": "1-1", "request": "只审稿",
                                "candidate": draft, "reviewerCards": False}), encoding="utf-8")
    task = run_hub("request", "--spec", spec)["task"]
    print(Path(task).with_name("input.txt").read_text(encoding="utf-8"))
    notes, mode = work / "notes.txt", work / "mode.json"
    notes.write_text("第二次说你先走，我开始怀疑小冬是怕阿满看见。", encoding="utf-8")
    mode.write_text(json.dumps({"mode": "same_conversation"}), encoding="utf-8")
    receipt = run_hub("first-read", "--task", task, "--file", notes, "--execution", mode)
    result = run_hub("context", "--task", task, "--reading", receipt, "--quote", "你先走", "--line", "5")
    for row in result["exchange"]["rows"]:
        print(row["line"], row["text"])
PY
```

末尾应显示第 3 至 6 行。第 5 行仍是“你先走”，但这次阿满看见小冬穿不进针。让读者先说这两句听起来有何不同，再决定该不该删。去掉最后一次调用里的 `"--line", "5"`，就能看到重复引文提示，候选行号为 2 和 5。

## V3.0 本机扩展

**只装公开技能就能写作和审核。** 可以直接说“只按本作写一稿。若人物改主意显得突然，再查一条能改变现场动作的方法。保留原稿，没改善就不用”。纯独立写作可说“本轮不查卡”。普通场无需多稿。仅审核时先交独立读感，确有疑问再按原句查证。

公开包提供 `request`、[原生选卡与方案](../mm-write-short-drama/references/showrunner-operations.md#按场选读知识卡)、五书方法摘要、[分段试排](#按段复核反应和动作)和 V3 接口。没有私有引擎时直接从[试写示例](#在临时项目中生成主笔简报)开始。用原生 `catalog` 和 `select` 选读一项方法，或用 `lookup` 查已知关键词。无须查卡或保存计划时直接交独立稿。若单独创建零卡 `plan`，填写 `noCardReason`。

### 只用公开技能保存一份零卡方案

下面的例子从仓库根目录运行，只创建临时作品。总编先确定女儿看见什么才改口。这里选择保留这个动作，不再检索。

```sh
HUB="$PWD/mm-write-short-drama/scripts/showrunner.py"
W="$(mktemp -d)"
python3 "$HUB" "$W" configure --enabled yes --mode unified
cat > "$W/request.json" <<'JSON'
{"intent":"trial","target":"门口","request":"本轮不查卡。试写女儿进门还钱，最后又把钱收了回去。","writerCards":false}
JSON
python3 "$HUB" "$W" request --spec "$W/request.json" > "$W/order.json"
python3 - "$W" <<'PY'
import json, pathlib, sys
w = pathlib.Path(sys.argv[1])
order = json.loads((w / 'order.json').read_text(encoding='utf-8'))
plan = dict(task=order['task'], problem='女儿收钱太突然',
            strategy='她看见收据上的付款人是自己，才把钱收回来',
            expectedEffect='观众看见她改主意的缘由',
            lookups=[], choices=[], noCardReason='本轮明确禁查')
(w / 'plan.json').write_text(json.dumps(plan, ensure_ascii=False), encoding='utf-8')
PY
python3 "$HUB" "$W" plan --action-only --spec "$W/plan.json"
```

最后一条返回方案回执路径。打开同目录的 `input.txt` 检查主笔实际会看到的内容。即使有选卡，`--action-only` 也只在原题与本作材料外附上难题、策略、预期和去重后的行动，卡片 ID、版本关联和取舍理由保留在回执。省略此选项沿用原生方案简报。需要实际委派时，再把回执路径传给 `run --plan`。

### 核对已有的私有引擎

统一书库、自动冻结原稿、多稿匿名对照和定时维护需要另行配置的本机私有引擎。公开发布包不附私有接入包、实战内容、个人库或采集账号。下列命令用于已部署的环境，`S` 取私有设置中登记的主技能目录。路径不同时请按安装位置调整。

```sh
T="${MM_CRAFT_STATE:-$HOME/.mm-drama/craft-v3}"
S="$HOME/.codex/skills/mm-write-short-drama"
PY="$T/venv/bin/python"
"$PY" -B "$T/engine/check_install.py" --state "$T" --project "$S"
"$PY" -B "$T/engine/schedule_local.py" --status
```

### 在临时作品里试一次关键场

沿用上面的变量。下面是一份只用于核对接口的示例。正式盲读时换成全新原题和独立上下文完成的 A 稿，先留住原稿，再判断是否有值得比较的不同做法。

```sh
W="$(mktemp -d)"
HUB="$S/scripts/showrunner.py"
"$PY" -B "$HUB" "$W" configure --enabled yes --mode unified
cat > "$W/request.json" <<'JSON'
{"intent":"trial","target":"关键场","keyScene":true,"request":"父女在修鞋摊收摊。女儿坚持扔掉旧凳子，最后却主动把它搬回去。只写两个人。"}
JSON
"$PY" -B "$HUB" "$W" request --spec "$W/request.json" > "$W/order.json"
cat > "$W/a.md" <<'TEXT'
女儿把旧凳子拎到门外。
父亲蹲下来，拿膝盖顶住卷帘门，腾出手去够锁。
女儿把凳子搬回来，往他身后一送。
女儿：坐着。钥匙给我。
TEXT
cat > "$W/brief.json" <<'JSON'
{"stage":"scene","genre":"家庭","problem":"女儿为什么改主意，能否把转折演清楚","tags":["场景转折","动作"]}
JSON
"$PY" -B - "$W" <<'PY'
import json, pathlib, sys
w = pathlib.Path(sys.argv[1])
order = json.loads((w / 'order.json').read_text(encoding='utf-8'))
if order.get('craft', {}).get('phase') != 'independent_first':
    raise SystemExit('未取得扩展入口，请停在原生工单并核对授权和配置。')
req = json.loads((w / 'request.json').read_text(encoding='utf-8'))
(w / 'question.txt').write_text(req['request'], encoding='utf-8')
(w / 'task.txt').write_text(order['task'], encoding='utf-8')
print(order['craft']['guide'])
PY
```

只有上一段成功返回指南路径才继续。常规任务可直接保留 A。只想查一次方法时，把 `craft.consult_argv` 作为参数数组，追加 `--stage scene --draft` 与稿件路径、`--brief` 与难题文件路径。用 `--freeze-only` 可仅锁定原稿。要做下面的关键场对照时，直接由 `prepare` 冻结并分开检索，避免重复调用。

```sh
TASK="$(cat "$W/task.txt")"
"$PY" -B "$T/engine/compare.py" prepare --state "$T" --project "$S" \
  --work "$W" --task "$TASK" --stage scene --draft "$W/a.md" \
  --question "$W/question.txt" --brief "$W/brief.json"
```

1. 记下返回的 `round`。命令只准备材料。将 `dispatch.B.packet`、`dispatch.C.packet` 分别交给新主笔上下文，B 参考专业方法，C 参考匿名实战。不要传 A、其他候选或私人回执。没有适用方法的分支可以跳过。
2. 按 `craft.guide` 的格式保存正文和取舍，使用 `compare.py submit` 提交有效分支。再用 `arena.py seal` 封稿。如果返回 `packet`，只把它指向的匿名原题和稿件交给独立读者。只有 A 时直接保留，不能记作盲评胜出。
3. 读者逐稿引句，用 `arena.py judge` 留下意见，总编用 `arena.py decide` 选稿。只有同一上下文时记为复读。允许全拒，融合后另审。需要签发方法方案时用 `bind_plan.py`，候选保存后用 `runtime.py --record` 登记真正改变的行号。原生审核和作者批准照常进行。

### 缺少入口或需要回退

- `request` 没有 `craft` 时，先检查是否明确禁查、角色是否获准、工单是否仍有效。只有已安装扩展的机器才需核对 `settings.json` 的 `project` 和 `enabled`。缺少引擎时沿用原生流程，禁查请求继续保持零卡。
- 审稿先交 `first-read`，再用 `context` 复核。已接入时默认返回可选查询入口，显式 `reviewerCards: true` 才会在首读后尝试自动查卡。只想读正文时设为 `false`。
- `status.json` 仅代表最近一次维护。核对历史补查、新增作品、正文、复核和方法发布时，分别查看各轮日志。遇到登录、验证或访问限制就停止相关访问，继续用已核实的方法。不要把作品私有材料放入共享库。
- 停用定时任务可运行 `"$PY" -B "$T/engine/schedule_local.py" --remove`。关闭私有接口时把 `$T/settings.json` 的 `enabled` 设为 `false`，保留原稿和历史回执。若还需关闭作品中枢，另用该作品的 `configure --enabled no`。

## 试写一集，检查下一集能否接上

在对话中可以说“试写七十秒。母亲当场把钥匙还给女儿，女儿才知道她昨夜一直在楼道里。用我的卡核对母亲为什么不进门。最后单列下一集的第一个动作。”只想改这场对白时，直接指定允许改的几句即可。

### 在临时项目中生成主笔简报

以下命令从仓库根目录运行，只在临时目录建立试写任务。`request` 返回任务路径，不调用模型写正文，也不批准成稿。

```bash
SKILL_DIR="$PWD/mm-write-short-drama"
PROJECT="$(mktemp -d)"
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" configure --enabled yes
cat > "$PROJECT/request.json" <<'JSON'
{
  "request": "试写第一集。女儿来取回钥匙，母亲当场还给她。",
  "target": "EP001",
  "intent": "trial",
  "scope": "trial",
  "episode": 1,
  "episodeFocus": {
    "wholeEpisode": true,
    "charsPerSecond": 4,
    "nonverbalSeconds": 18,
    "ending": "serial",
    "targetSeconds": 70,
    "promise": "母亲肯不肯还钥匙",
    "payoff": "母亲还了钥匙，女儿发现她昨夜一直在楼道里",
    "nextAction": "女儿去敲对门，想问清昨晚发生了什么"
  }
}
JSON
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" request --spec "$PROJECT/request.json"
```

返回的 `task` 指向 `record.json`。打开同目录的 `input.txt`，应看到“本集结束”和约 208 字的净台词参考量。这里假设 70 秒里有 18 秒留给不能与对白同时发生的动作，余下 52 秒按每秒 4 字试算。接下来按[角色执行说明](../mm-write-short-drama/references/showrunner-operations.md#实际角色执行与返回)提交候选稿。首读后可把本集结尾与下集开头并排读，检查人物为什么接着做这件事。

- **交一整集**才设 `wholeEpisode: true`。可填 `charsPerSecond` 和 `nonverbalSeconds`，分别为净口播字速和对白外独占秒数。字速须大于零，独占时间须在零和目标上限之间。拿不准独占时间时省略该字段，填 `0` 表示所有动作都与台词同步。
- **只写一场**可以省略 `episodeFocus`。从单场改写整集时请新建任务，移除旧的 `scene` 和 `stopAt` 限制，更新 `request` 和 `target`。试写的 `targetSeconds` 为正整数。独立完结把 `ending` 改成 `closed` 并删除 `nextAction`。
- **接续正式项目**要先满足原有批准条件。传入正整数 `episode` 指定集号，去掉 `targetSeconds`，使用项目已选时长。末集自动收束，不能要求 `serial` 或下集动作。返修沿用原任务范围。
- **遇到 `episode input changed`**，核对已绑定的制作规格、集数计划和矩阵，再用新的 `requestId` 生成简报，或省略该字段让程序生成。只改矩阵其他集也会触发复核。详见[按集交接](../mm-write-short-drama/references/showrunner-operations.md#按集交接)。

### 用整集正文对照时长

已有剧本时，把 `PROJECT` 设为作品目录。传目录只扫描该层的 `EP数字.md`，例如 `EP001.md`。要分析合订稿，直接传 Markdown 文件路径，各集用“第 N 集”标题分开。单集文件没有集标题时，整份按一集统计。

```bash
python3 mm-write-short-drama/scripts/screenplay_stats.py "$PROJECT/episodes" --pacing --target-seconds 70
python3 mm-write-short-drama/scripts/screenplay_stats.py "$PROJECT/episodes/EP001.md" --pacing --target-range 65 75 --chars-per-second 4 --nonverbal-seconds 18 --json
```

第一条按每秒 4.2 个净台词字试算，列出目标时间中还剩多少秒可供表演。第二条把时长设为 65 至 75 秒，假设有 18 秒留给对白外的动作。按每秒 4 字试算，这一集约能容纳 188 至 228 个净台词字。每集独占时间不同就分开运行。

| 需要核对什么 | JSON 字段 | 读法 |
|---|---|---|
| 哪些字要说出口 | `spoken_chars`、`action_text_chars`、`body_chars` | 分别为净台词、动作等净字、两者合计。角色名、空格和标点不计入 |
| 口播还剩多少时间 | `speech_seconds`、`remaining_min_seconds`、`remaining_max_seconds` | 余秒是目标上下限各自减去口播的结果。上限余秒为负表示光说话就已超时 |
| 依假设能否演满 | `planned_seconds`、`planned_delta_seconds` | 只有给出独占时间才提供。偏差在区间内为零，低于下限为负，超过上限为正 |

演员边说边做的动作只计超出对白的部分。语音和旁白按发声统计，数字、外语和读屏时间要根据实际读法复核。见[对白量与试排](../mm-write-short-drama/references/screenplay-pacing.md)。

### 按段复核反应和动作

可以直接说“先只读剧本，说说你看懂了什么。再按我给的试读时码，看清证据和角色改口之间最容易挤掉哪一下。保留原来的话，先试调整动作和接话位置。”没有音频时也可以做文字试排，明确写出估算依据。

下面用两句台词试排。第 2.5 秒女儿要开口，她在上一句结束后才看得到收据。先按每秒 4 字估算，再给辨认付款人预留 1 秒。

```bash
R="$(mktemp -d)"
TOOL="$PWD/mm-write-short-drama/scripts/rehearsal.py"
printf '%s\n' '母亲：钱都在这张单子上。' '女儿：是我付的？' > "$R/scene.md"
python3 "$TOOL" "$R/scene.md" --json > "$R/cues.json"
python3 - "$R" <<'PY'
import json, pathlib, sys
r = pathlib.Path(sys.argv[1])
sheet = json.loads((r / 'cues.json').read_text(encoding='utf-8'))
hold = dict(kind='information', cue='看清收据上的付款人', seconds=1, place='after')
plan = dict(script_sha256=sheet['script_sha256'],
            beats=[dict(through=1, end=2.5, holds=[hold]), dict(through=2, end=5)])
(r / 'timing.json').write_text(json.dumps(plan, ensure_ascii=False), encoding='utf-8')
PY
python3 "$TOOL" "$R/scene.md" --plan "$R/timing.json" --chars-per-second 4 --target-seconds 5
```

第一句 8 个净台词字，估算 2 秒。再加 1 秒读收据，第一段还缺 0.5 秒。试把收据提前亮出来，或让女儿晚半秒开口，再连读两句。整段时间有余也可能局部来不及。

实际复查时用原文副本，时码从片段零秒起。带真人试读或合成声时码时，按[分段输入与示例](../mm-write-short-drama/references/screenplay-pacing.md#按段核对关键时刻)填写 `source` 和 `speech`。确认正文指纹未变后，整集候选可用 `result --rehearsal` 附上试排计划。带道具再试一次，确认手能腾出来、镜头能看清。

还可以加 `--extra-per-hold 0.1`，比较每个已标观察点多花 0.1 秒时哪些段会变紧。按这次试演选择增量。未标的动作不会自动获得时长。此检查不修改输入和原有时码。

### 用一份临时合订稿验证安装

以下示例可独立运行。两集只用来检查计数，试完不会改已有项目。输出应为两行，净台词分别为 3 字和 4 字。第一集的纸条只计动作文字。

```bash
DEMO_DIR="$(mktemp -d)"
cat > "$DEMO_DIR/试排.md" <<'DRAFT'
# 第1集《留灯》
## 1-1 夜 内 门厅
人物：阿宁
▲ 纸条上写着：别关灯。
阿宁：回来了。
# 第2集《等门》
## 2-1 夜 内 门厅
人物：阿宁
阿宁（语音）：还没睡啊？
DRAFT
python3 mm-write-short-drama/scripts/screenplay_stats.py "$DEMO_DIR/试排.md" --pacing --target-seconds 70
```

旧脚本只用 `--target-seconds 70` 时，仍按文件输出含标点的篇幅估算与 `delta_seconds`。旧值供历史对照，不能与 `planned_delta_seconds` 混用。

### 使用市场调研材料

选择 `market_research` 时，用[调研表](../mm-write-short-drama/assets/market-research-template.md)整理看到的内容，再按[来源登记说明](../mm-write-short-drama/references/source-intake.md)填写 `source-evidence.json`。

1. 记录查询日期、时间窗口、平台、地区和题材，写明本作决定采用、改变或避开的内容。
2. 逐条写作品、材料类型、链接、访问日期、覆盖范围与限制。对读到的内容填 `accessStatus=read`，在 `visibleEvidence` 写可复查的依据。打不开的链接保留为 `unavailable`。
3. 分别写榜期和指标含义。只有简介时，可以据此分析简介里明示的悬念，热度未核实就填 `heatVerification=unverified`。榜期、口径和原始出处均已核对才填 `verified`。

底稿审读要求至少一条可读且有依据的记录。若全部不可读，可补充材料或由创作者明确改选原创。登记通过仍需人工判断材料的可信度和授权范围。

## 先确认当前能用什么

原有生产命令继续可用。[创作实验工具](../mm-write-short-drama/references/production-workflow.md)默认沿用 `legacy`，显式启用 `lightweight` 后可按场生成简报并独立发稿。这个设置与 `showrunner.py` 的中枢开关分开管理。快照、选稿、受限返修和匿名实验均不授予正式批准，也不自动更换模型。

| 你要做什么 | 当前操作 | 边界 |
|---|---|---|
| 只看一场效果 | 给原始请求、相关原场、必留事实与可发挥范围，直接试戏 | 候选稿不算大纲确认或逐集批准 |
| 独立主笔 | 在实际写作项目放入 `.codex/agents/drama-writer.toml`，明确要求委派 | 以真实子任务返回为准；不支持时说明限制 |
| 正式连续写作 | 按下文规格、故事、大纲确认、分批正文和审核操作 | 管理包保留给总编剧与核查；不能冒称已自动隔离输入 |
| 只审核或局改 | 指定原句、阅读感受和允许改动的范围 | 只审核不改稿；局改保留范围外原文 |
| 比较两稿 | 人工固定事实、模型、篇幅、反馈机会与工具后匿名选版 | 不当作已上线的自动实验，不从技术通过推导创作胜出 |

## 当前可人工使用的主笔简报

以下是聊天交接示例，不是新增脚本或项目必填格式。续作时从真实原场提取，不能把摘要猜测当作原文；原著事实注明位置。用户临时试戏的原始请求足够完整时可直接作为简报，无需补建整季项目。

```text
用短剧编剧试写这一场。创作者最想看的关系／局面：[保留用户原话]
本场已有事实：[人物、地点、物件及已经发生的事]
直接相连的上场原文：[含最后动作与原句，附文件位置]
人物分别知道什么：[区分有意未知与资料缺失]
必须保留：[确已锁定的事实、镜头或原句]
可自由发挥：[动作、回应或处理方式；暂拟拍法不冒充锁定]
本轮交稿范围：[只写这一场及停止位置]
```

需要独立主笔时明确说“请委派 drama_writer，只交本场必要材料，正文原样返回”。具备新上下文能力时可进行干净写作对照；不具备时如实记录限制，不能把原线程中重新整理一份简报算成输入隔离。实际发送的完整内容和原始返回可由创作者保存在私有项目中；人工交接时这属于人工留证；使用dispatch时脚本保存真实发送的stdin和原始返回。两种方式均不能据此声称取得了隐藏系统消息或服务端实际模型，未知字段写unknown。

## 审稿、局改与人工选版

只审稿可以说：“先读正文，指出一个愿意保留的动作、第一次失去兴趣的位置，再核对事实、知情和动作衔接。区分硬错与口味，不改写。”事实与文学判断分别记录，不能用喜欢某句台词来放行提前知情或锁句冲突。

局改可以说：“只处理这两句：[原行]。我读到的感受是：[原话]。要解决的问题：[具体问题]。允许改动：[范围]。其余逐字保留；交回同一主笔。”保存初稿后再修，逐处对读主客体、条件、金额、时间、承诺与声纹；没有改善可恢复原行。正式稿仍走后述语义与审读门。

人工比较时，两路拿同一事实、上场与创作者原话，匹配实际模型、推理档、字数、反馈轮数、生成次数和工具。比较上下文时固定指令，比较方法时固定上下文；双稿择优的成本不能与单稿直出混算。匿名后先问“明天花自己的钱拍，你选哪版？”，允许持平或都退，再圈原句说明理由。创作者意见、独立读者意见与硬错分开保存；标签映射单独保存，读者看过答案就不叫盲读。仅用户明确选定才记录项目偏好，后续反馈可替换；不把一次选择推广到其他项目。

正式批量写作目前仍按已发布流程执行。普通过场一稿、关键场按需双稿由总编剧调度，blind检查输入声明条件与预算；gate核验留出门槛但不自动推广默认路线。真实创作者阅读结果仍需实际取得。

## 知识库命令

### 日常录入一条技巧

用户已经确认、准备直接启用时：

```bash
python3 mm-write-short-drama/scripts/ingest_knowledge.py \
  --kb ./knowledge-base \
  --text "主角第一次有效反击必须改变资源、关系或信息状态，不能只获得口头胜利。" \
  --rule "主角第一次有效反击必须改变资源、关系或信息状态，不能只获得口头胜利。" \
  --source-name codex-conversation.md \
  --title "首次有效反击" \
  --rationale "可观察的状态变化才能让反击进入后续因果。" \
  --category "分集与卡点" \
  --stage episode \
  --genre "女频复仇" \
  --production-mode all \
  --priority preferred \
  --exceptions "经确认的前期压抑型结构" \
  --positive-example "女主公开账本后夺回项目表决权。" \
  --negative-example "女主只把反派骂走，局势没有变化。" \
  --status active
```

当用户粘贴的原文还包含适用范围、课程解释等内容时，`--text` 保留完整原文，`--rule` 只放提炼后的单条原子规则；二者不要互相替代。

需要先人工复核时省略覆盖字段，并保持默认 `draft`：

```bash
python3 mm-write-short-drama/scripts/ingest_knowledge.py \
  --kb ./knowledge-base \
  --text "这里粘贴课程、文章或自己的编剧总结" \
  --source-name lesson-12.md
```

### 批量录入多期资料

先把 `.md` / `.txt` 放入 `knowledge-base/inbox/`，再运行：

```bash
python3 mm-write-short-drama/scripts/ingest_knowledge.py \
  --kb ./knowledge-base \
  --all-inbox
```

脚本不会移动、改名或删除 Inbox 原文件。原文副本进入 `sources/`，重复规则只记日志，疑似冲突变为 `pending-conflict`。

### 检索当前阶段知识

```bash
python3 mm-write-short-drama/scripts/search_knowledge.py \
  "女主第一次反击和本集结尾卡点" \
  --kb ./knowledge-base \
  --stage episode \
  --genre "女频复仇" \
  --production-mode live-action \
  --limit 8 \
  --format context
```

默认只返回 `active`。当前项目明确要求和锁定事实始终优先；`pending-conflict` 不会被调用。

自 v1.3.0 起支持在语义诊断后用 `--capability <原能力ID>` 精确补查；卡片保留 `source_note / source_url / source_verification` 等来源字段。五书24项摘要、能力 ID 和核验边界见 [当前设计](current-design.md#五书方法与来源)。同能力个人已启用卡优先，当前随包摘要兜底；三张旧公开卡保留兼容。能力接口不表示仓库附带对应书籍全文或已审核私人卡。

### 校验知识库

```bash
python3 mm-write-short-drama/scripts/validate_knowledge.py \
  --kb ./knowledge-base \
  --fix-index
```

### 裁决冲突

```bash
python3 mm-write-short-drama/scripts/ingest_knowledge.py \
  --kb ./knowledge-base \
  --resolve KBC-XXXXXXXXXXXX \
  --decision keep-existing
```

也可选择 `activate-new`；若选择 `keep-both`，必须用 `--note` 写清两条规则已经分离的适用范围。

## 正式项目工作流

脚本负责证据、覆盖、版本、状态和文件检查，语义与创作判断由实际读稿的编剧/审核者完成。命令帮助以当前源码 `--help` 为准。可以先建空骨架，但首个用户选择仍是AI/真人。`init --mode` 只决定骨架，不能当作用户已选来源；用 `set-specs --source-mode` 记录来源回执后，程序按来源补齐空骨架，不覆盖已有正文。切换明确来源时，旧 `source-evidence.json` 按原字节归档至 `.drama/source-route-history/<sha>.json`，新路由证据重新登记，防止旧证据冒充新来源。

```bash
SKILL_DIR=./mm-write-short-drama
PROJECT=./projects/example
python3 "$SKILL_DIR/scripts/init_project.py" "$PROJECT" --mode original
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" status
```

来源回执分别用 `--source-mode original`、`--source-mode adaptation`、`--source-mode market_research`；骨架对应 `--mode original|adaptation|market-research`。旧 `--mode source-remix` 保留原素材再创作含义，不能自动改标为近期检索。`--through brief|story-bible|full` 仅决定创建骨架的范围，文件存在不等于内容完成。

缺规格的骨架保持 `awaiting_production_specs`，`status` 依次显示等待制作方式、创作来源、单集时长或期望集数。用以下命令逐步转录真实选择（所有引号示例须换成用户真实原话与消息定位）：

```bash
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" set-specs \
  --production-mode live_action --user-quote '用户选择真人的原话' --message-ref '真实消息定位'
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" set-specs \
  --source-mode original --user-quote '用户选择自己编写的原话' --message-ref '真实消息定位'
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" set-specs \
  --duration-seconds 90 \
  --user-quote '用户选择90秒的原话' --message-ref '真实消息定位'
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" set-specs \
  --episode-count '40-60' \
  --user-quote '用户期望40到60集的原话' --message-ref '真实消息定位'
```

来源选定后了解题材与其他普通需求，再记录时长和期望集数；题材等普通需求可先标待定。AI用 `--production-mode ai_drama`；`--source-mode` 支持 `original|adaptation|market_research`，`source_remix` 仅兼容旧项目；范围时长用 `--duration-range 50-60`。新增来源/时长/集数参数必须配真实回执；旧制作方式/骨架路线/总数参数不自动成为已选。四项未齐不能运行 treatment/outline 审读或进入分集、正文。

用户已明确四项选择后，可以一次初始化（例中的自己编写来源也已明确）：

```bash
python3 "$SKILL_DIR/scripts/init_project.py" ./projects/complete-example --mode original \
  --production-mode live_action --source-mode original --duration-seconds 90 --episode-count '40-60' \
  --specs-user-quote '用户实际说全四项规格的原话' --specs-message-ref '真实消息定位'
```

期望数保存在 `.drama/production-specs.json`；实际总数和理由另存 `.drama/episode-plan.json`，`state.totalEpisodes` 镜像实际数。规格齐全、写好来源证据和故事底稿后：

```bash
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" status
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" review-pack --stage treatment
```

命令返回本次 `READ-...` session ID及按顺序的正文分块。先实际读分块，保存首读笔记，再打开来源和大纲。以下使用返回的真实ID替换 `READ-...`：

```bash
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" report-template --session READ-... --output review-template.json
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" first-read --session READ-... --report first-read.json
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" reveal-context --session READ-...
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" record-review --session READ-... --report reviewed.json
```

模板包含 `firstRead` 与 `secondPass` 两个对象，需分别取出，在实际阅读后填写为上面的两个文件。空模板、`read:true` 或计分不能代替实读。每个检查域和问题都需可回指的原文证据；返回阻断问题时按根因返修，用新正文创建新会话复检。

底稿通过后补大纲和圣经，按完整故事记录实际规划数（58只是命令示例）：

```bash
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" set-plan \
  --total-episodes 58 --reason '当前故事各阶段的实际规划理由'
```

再运行 `review-pack --stage outline`，重复两遍审读。底稿绑定规格，大纲及后续审读另绑定实际规划；定实际数不无故使已审底稿失效。用户真实确认该版之后才执行：

```bash
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" confirm-outline \
  --decision confirm --quote '用户实际确认原话' --message-ref '真实对话定位' --scope '全剧大纲及本次交付范围'
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" check-writing
```

不能把示例中的引号内容当作用户授权。用户要求修改时用 `--decision revise` 记录实际意见，再改稿、重审、重新确认。`status` 在重启时发现内容变化会持久化失效状态。

正文阶段先用 `build_context_pack.py "$PROJECT" --episodes 1-5` 装配上下文，再用 `review-pack --stage batch --episodes 1-5` 批审。逐集状态仍由 `update_episode_state.py` 维护，但批准须有当前有效批审证据和实际文件，调用者不能自行声明问题数替代审核。上游影响分析仍用 `impact_analysis.py`；已有修改授权可按其范围执行，不能擅改锁定内容。

### 润色与正式 Word

先保存前后稿，按需局部编辑或原样通过，用 `polish_guard.py inspect|record|check` 留下当前hash的最终语义复核记录。程序是保守差异检查，金额、责任人、日期、否定、条件与承诺仍需逐处读。外部Humanizer的旧token检查单独通过不构成语义通过。

Word的“类型/短剧类型”填写题材，制作方式单独记录。正式Word的全剧集数按 `state.totalEpisodes` 实际规划填写，不用期望数或范围冒填。首集之前按顺序包含：剧本名、来源、类型/短剧类型、集数（全剧与本稿范围）、剧名寓意、热门元素、创作理由、故事梗概、主要角色。由已确认材料生成当前项目内容，不能套用样剧人物、空标题或虚构署名。分批稿写清本批收束与未来回收归属。

```bash
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" review-pack \
  --stage final --episodes 1-5 --front-matter "$PROJECT/front-matter.md"
```

完成最终两遍通读、当前问题清零和事实复核后检查并暂存：

```bash
python3 "$SKILL_DIR/scripts/workflow.py" "$PROJECT" check-release \
  --episodes 1-5 --front-matter "$PROJECT/front-matter.md"
python3 "$SKILL_DIR/scripts/export_screenplay_docx.py" \
  "$PROJECT/episodes/EP001.md" "$PROJECT/episodes/EP002.md" "$PROJECT/episodes/EP003.md" \
  "$PROJECT/episodes/EP004.md" "$PROJECT/episodes/EP005.md" \
  --project-dir "$PROJECT" --project-title 项目名 --front-matter "$PROJECT/front-matter.md" \
  --output "$PROJECT/deliverables/项目名_第01-05集.docx"
```

导出输入目录必须只含该批要交付的集；也可显式列出本批文件。命令先输出 `.drama/staging/` 中待验收的Word和清单，尚未写正式交付文件。用同一bundled Python执行实际渲染包装器，指定真实的文档渲染脚本；输出目录必须是新的，不能给旧图片补认证：

```bash
python3 "$SKILL_DIR/scripts/render_screenplay.py" /absolute/project/.drama/staging/returned-file.docx \
  --renderer /实际bundled路径/documents/render_docx.py \
  --output-dir /absolute/project/work/word-render-新版本
```

包装器实际调用渲染器，输出PDF、全部页图和 `render-manifest.json`。逐页打开图片检查，在视觉QA中记录准确docx hash、审核者、全部页图hash及观察；`QA.renderManifest` 必须指向本次包装器实际生成的 `render-manifest.json`，`renderDirectory` 指向其目录。发布时重新读取PDF真实页数、核对每页尺寸与摘要，并检查manifest绑定的Word和渲染器；1×1占位图、缺页或另一份Word的旧渲染不能用QA自报hash放行。然后执行：

```bash
python3 "$SKILL_DIR/scripts/export_screenplay_docx.py" \
  --publish /absolute/project/.drama/staging/returned-file.docx --visual-qa /absolute/project/visual-qa.json
```

正式文件不能覆盖；重试使用新版本路径。正文、大纲、前置内容或待交付Word变化后，相关审核/确认/实物验收失效。版式预览必须显式 `--preview`，页面标识预览，不计正式状态。详见 [Word规则](../mm-write-short-drama/references/word-delivery.md)。

默认版式保留宋体、13磅总标题、10.5磅正文、1.4倍行距、黄色标题行、蓝色台词和真实PAGE/NUMPAGES。各集连续流排，一批全部集数一个Word；不在Word里重新改对白。

### 其他工具

- `index_source.py`：索引原著，记录文件hash与章节/行号；
- `validate_project.py`、`validate_state.py`：检查文件、字段、依赖和状态；
- `screenplay_stats.py --pacing` 分集核对正文、净台词、口播和独占时间。
- `import_book_capabilities.py`：隔离导入、核查后启用、显式迁移旧六卡；
- `search_knowledge.py --format context`：查询落笔需要的完整执行字段；
- `validate_knowledge.py`：核来源hash、能力版本与索引。

### 润色设置与记录

默认 `local`，只改已定位的表达问题；`off` 使用相同前后稿并记录实际事实复核；`full` 仅在项目明确选择后使用。独立主笔稿把具体问题送回同一主笔，不在汇总时再合写。`polish_guard.py inspect` 生成差异和保守风险提示，`record` 接受真实逐差异语义复核，`check` 检查当前稿件与已审哈希。已使用随包或外部 Humanizer 时记录唯一实际调用链；其旧 token 校验不能替代语义复核。[完整字段与命令](../mm-write-short-drama/references/humanizer-adapter.md)

### 仅预览版式

```bash
python3 "$SKILL_DIR/scripts/export_screenplay_docx.py" "$PROJECT/episodes/EP001.md" \
  --project-title 格式预览 --output /tmp/screenplay-preview.docx --preview
```

预览明确标识尚未通过正式交付，不写正式状态，前置内容可省略。正式导出要求 `--project-dir`、`--front-matter`、当前有效的确认和审读，先暂存，实际渲染和逐页检查后才 `--publish`。

### 给原著建立稳定索引

```bash
python3 "$SKILL_DIR/scripts/index_source.py" ./source/novel.md \
  -o ./projects/my-adaptation/01-source-index.md
```

支持一个或多个 `.md` / `.txt` 文件或目录。章节索引包含稳定 Source ID、行号、字符数和内容摘要哈希，便于改编事实引用证据位置。

### 构建批次管理与核查包（当前命令）

```bash
python3 "$SKILL_DIR/scripts/build_context_pack.py" ./projects/my-drama \
  --episodes 6-10
```

默认输出到 `context-packs/EP006-EP010-context.md`。这是给总编剧、策划及事实核查使用的批次便利快照，含规格、状态、整季结构、变更记录和多份账本，不等于规划中的按场 writer-brief。当前脚本没有抽取上场正文的专用视图，部分文件按 `--max-file-chars` 截断，不能保证关键因果恰好保留。正式写作前仍需读相关原场与账本；快照不成为新的事实源，缺失材料不靠猜测补齐。

### 校验项目结构

```bash
python3 "$SKILL_DIR/scripts/validate_project.py" ./projects/my-drama --mode original
python3 "$SKILL_DIR/scripts/validate_project.py" ./projects/my-adaptation --mode adaptation --json
python3 "$SKILL_DIR/scripts/validate_project.py" ./projects/my-gate-a --mode original --stage gate-a
```

脚本检查必需文件、CSV 字段、剧本标题/控制信息/连续性更新、标准场景头和分集矩阵映射。错误返回非零退出码，警告不会阻断。

### 统计剧本

```bash
python3 "$SKILL_DIR/scripts/screenplay_stats.py" ./projects/my-drama/episodes
python3 "$SKILL_DIR/scripts/screenplay_stats.py" ./projects/my-drama/episodes --json
```

以上两条命令保留原有统计口径。写作和审稿请使用[整集试排](#用整集正文对照时长)，并用演员试读校准字速。

所有脚本的完整参数均可用 `--help` 查看。

### 个人知识库脚本

- `ingest_knowledge.py`：保留原文、提炼候选原子规则、分类、查重、冲突冻结、用户裁决和重建索引；
- `search_knowledge.py`：按任务、阶段、题材、制作模式和状态检索；
- `validate_knowledge.py`：检查卡片字段、来源哈希、冲突状态和索引；
- `knowledge_lib.py`：三套命令共享的标准库实现。

## 开发与验证

```bash
python3 /path/to/skill-creator/scripts/quick_validate.py ./mm-write-short-drama
python3 -m py_compile ./mm-write-short-drama/scripts/*.py
python3 -m unittest discover -s tests -v
python3 ./mm-write-short-drama/evals/test_p0.py
python3 ./tests/validate_seeded_knowledge.py
python3 ./mm-write-short-drama/scripts/validate_knowledge.py --kb ./mm-write-short-drama/knowledge-base
```

建议用 [测试提示集](test-prompts.md) 做触发、原创、改编、连续性陷阱、去 AI 味和技巧冲突回归测试。


## 创作质量实验工具入口

```bash
python3 "$SKILL_DIR/scripts/creative_workflow.py" "$PROJECT" configure --route lightweight
python3 "$SKILL_DIR/scripts/creative_workflow.py" "$PROJECT" brief --spec /absolute/project/scene-request.json
python3 "$SKILL_DIR/scripts/creative_workflow.py" "$PROJECT" snapshot --stage draft --file /absolute/project/first-draft.md
python3 "$SKILL_DIR/scripts/creative_workflow.py" "$PROJECT" configure --route legacy
```

brief、dispatch、editorial、revision、preference、preferences、blind、vote和gate的真实输入格式、来源限制、失败留证及验证边界见 [生产流程](../mm-write-short-drama/references/production-workflow.md)。批次管理包保持现有接口，不用它代替按场简报；人工交接示例仍可使用。以上记录全部留在项目私有`.drama/creative/`，不上传私稿或用户选择。


## 总编剧中枢：普通入口与持久化

创作路由只维护在 [总编剧说明](../mm-write-short-drama/references/showrunner.md)。普通对话仍可说“就试写这一场”“只审核”“只改这两句”或“按确认大纲续第八集”；不要求先填JSON或初始化整季。用户选择独立角色时实际委派，环境仅支持同会话则如实记复读；不伪造独立调用。

需要持久化、恢复或提交候选时：

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" configure --enabled yes
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" request --spec /absolute/request.json
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" status --target EP001:1-1
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" configure --enabled no
```

request返回唯一角色派单；run可实际调用runner，也可result导入实际Agent返回。first-read后才能context／reviewer lookup，review只交带原句的意见；decide由总编剧一次选择场次候选，不写正稿或approved。revision回原writerId，明确锁句解锁要有原话和定位。所有字段、真实命令、卡开关四组合及恢复边界见 [中枢操作说明](../mm-write-short-drama/references/showrunner-operations.md)。

项目根现提供drama-showrunner.toml、drama-writer.toml、drama-reviewer.toml；单装Skill需另复制所需配置到实际项目。Skill与showrunner直接角色共享决策说明，不互相重新启动。旧creative_workflow、workflow、审读、统计与Word命令保持兼容，中枢开关关闭后仍可读旧稿与回执。


## 原创、改编、旧稿与作品切换

多作品仍使用相同showrunner.py与角色配置，所有命令明确传作品目录。先按本作材料登记work，再request；原创和改编开发显式intent=development，接原source-intake与制作规格流程。陌生旧稿显式保存到本作、import-draft后可diagnosis，局部任务不强迫初始化整季。完整字段及命令见[多作品协议](../mm-write-short-drama/references/showrunner-operations.md#多作品与三类起点)。

A→B→A切换时再次传A目录，status恢复本场选择；原workflow status读取已确认大纲与正式集进度。另一作品不能直接引用A的候选快照。方法、条件、例外与出处经作者明确同意跨剧复用，才能experience留提案再走知识入库。作品选择默认只在作品内生效。


## 统一编剧智能体

使用`configure --enabled yes --mode unified`由同一drama_showrunner负责普通场构思和写作，需委派时用delegated。中枢`lookup --actor showrunner`取得实际卡，再用plan记录适用性和例外，`run --plan`将选择与原题合成实际输入；卡变更须重查重判。旧入口继续可用。详见[完整命令与字段](../mm-write-short-drama/references/showrunner-operations.md#统一智能体与知识方案)及[能力检查与修改方案](unified-brain-plan.md)。
