# 总编剧中枢操作说明

创作路由、角色职责及停止条件只维护在 [showrunner.md](showrunner.md)。本页描述 `scripts/showrunner.py` 的协议，不另行决定创作阶段。脚本只记录候选、角色结果与选稿指针，不写 `episodes/` 或生产批准。既有 `workflow.py`、状态迁移、审读及Word导出命令继续有效。

## 开关与入口

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" configure --enabled yes
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" request --spec /absolute/request.json
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" status --target EP001:1-1
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" configure --enabled no
```

中枢默认关闭。开启时，由总编剧通过request生成一份派单；旧实验工具只是能力，不能再启动第二个总编剧。关闭后request返回legacy且不建任务，停止新角色执行和新选稿，已有稿件及回执仍可读。此前 `creative_workflow.py configure` 开关不隐式打开中枢。临时试戏也可仅在会话执行角色分工，用户不用先填写JSON或初始化整季；以下协议用于需存档或提交的任务。

request示例：

```json
{
  "requestId": "实际对话消息定位:本轮任务",
  "request": "就试写这一场：师傅退休前把报站手册交给徒弟",
  "target": "EP001:1-1",
  "intent": "trial",
  "scope": "trial",
  "scene": "收车后的空车前门",
  "stopAt": "交接结束",
  "facts": [],
  "mustKeep": [],
  "freeSpace": ["具体动作与交接结果由主笔决定"],
  "writerCards": true
}
```

intent可为trial、diagnosis、revision、continuation、story_change、recognition。关键词推断仅覆盖常见例子，语义有歧义由总编剧显式传intent。相同requestId及相同输入返回同一任务；同ID换输入拒绝。字段scope仅trial/formal，continuation恒按正式门检查；正式候选的局改或审稿继承正式依赖。来源与末场组装复用 [旧简报协议](production-workflow.md)，管理答案不会自动进入主笔输入。

返回task路径、role和intent。task目录的 `input.txt` 是该角色的材料；record含管理版本，留给总编剧。主笔只见本次简报。审稿首读只见匿名正文及 `audienceSources` 指定的观众已看前文，不含facts解释、排名或主笔卡日志。

## 按集交接

试写整集时使用独立的请求。上面的单场示例写了 `stopAt`，沿用它会让主笔提前停下。改为整集时请同步更新任务内容和目标，移除旧的场次限制，并换用新的 `requestId` 或省略它。以下示例由总编剧按用户原话和本作安排填写。

```json
{
  "request": "试写完整第一集。师傅退休前，徒弟第一次在末班车上报站。",
  "target": "EP001",
  "intent": "trial",
  "scope": "trial",
  "episode": 1,
  "episodeFocus": {
    "wholeEpisode": true,
    "ending": "serial",
    "targetSeconds": 70,
    "promise": "谁有资格在末班车上报站",
    "payoff": "师傅让出话筒",
    "nextAction": "徒弟得亲口报出明天撤销的那一站"
  }
}
```

- `episode` 为正整数。正式分集明确传它，程序只取本集矩阵里的目标、起始状态、开场、转折、兑现、结尾动力、结束状态和下一行动。兼容 EP001、001 和 1。没有显式集号时不猜第一集，不会把第一行误发给其他场。
- `episodeFocus` 各项均可选。目标秒数仅供试戏。正式稿使用本作已确认的单集时长或区间。独立完结用 `closed`，不填 nextAction。正式末集自动收束。计划只限定方向，已锁事实和本轮允许范围优先。返修沿用原集及其任务，不借局改重定整集。
- 首读仍只看匿名正文。核证时把预期和实际动作对读，接续看下一集开头是否回应。程序没有自动判定兑现。简报的规格、规划或矩阵变更后重建任务。旧版无这些字段的简报按原记录复核。
- 明确一次交完整一集才传 `wholeEpisode: true`。可另给 `charsPerSecond` 和 `nonverbalSeconds` 表示试排假设。独占秒数只计对白外的动作与留白，需要时长目标，未确定就省略。范围和写作权限沿用原任务。
- 完整单集的主笔结果回执附 `pacing`，匿名正文不带数字提示。单场不套整集预算。对已写好的文件运行 `python3 "$SKILL_DIR/scripts/screenplay_stats.py" "$PROJECT/episodes" --pacing --target-seconds 70`。详见[对白量与试排](screenplay-pacing.md)。

- 单集原稿已有[分段试排](screenplay-pacing.md#按段核对关键时刻)时，`result` 可加 `--rehearsal /absolute/timing.json`。这份附件单独保存在该次完整主笔结果中，`pacing.rehearsal` 与整集假设分别核算，二者不相加。审稿人提交首读后才在核证材料里看到报告。改稿不继承旧时码。单场、合订稿和未完成的回执不接收此附件，单场可直接用试排工具。

## 实际角色执行与返回

可由Codex调用已加载的角色，或按相同职责在现有会话执行，真实方式如实记录。项目根提供drama_showrunner、drama_writer、drama_reviewer配置；仅复制Skill时须另放入实际项目，重新加载。总编剧直接读决策说明，不再加载主Skill；其余角色只执行派单，当前模型设置不改。

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" run --task /absolute/task/record.json --runner /absolute/runner.json
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" result --task /absolute/task/record.json \
  --file /absolute/returned-text.md --execution /absolute/execution.json --status complete
```

run仅按runner启动程序，不自动加载项目自定义Agent配置，也不冒称实际调用了该配置；直接Agent委派则以运行时已加载角色为准。主笔input附只供按需查卡的接口位置，审稿接口在首读后的context中开放。run使用上一轮相同形式的runner：argv为真实命令数组、可选model/effort/writerId/timeoutSeconds。它在新进程／临时目录发送input.txt，留存stdin、stdout、stderr、退出码及耗时；拒绝resume/fork。writer成功返回存为候选，reviewer成功返回只存首读笔记。失败与超时只留失败结果，不自动选稿。对子程序的读写权限由运行环境控制，角色指令与本程序只规定候选输出，不构造虚假的独立沙箱。

导入实际Agent返回时execution示例：

```json
{"mode":"independent_agent","agentId":"实际子任务ID","writerId":"实际唯一主笔ID","model":"unknown","actualModel":"unknown"}
```

主笔writerId必填；mode如实取independent_agent、fresh_process、same_conversation或unknown。记录独立声明与服务上下文验证状态分别保存，不能凭角色名声称服务端隐藏上下文已隔离。result状态可为complete、needs_material、failed。只读角色不写正文，所有结果 `productionApproval:false`。外部调用的真实可见消息、工具原文及隐藏上下文能取多少记录多少；本程序自身调用可精确记录stdin，不把导入时的说明冒充全量可见上下文。

## 审稿的两步与知识检索

diagnosis请求须给candidate快照，可选audienceSources（path/start/end）与facts、knowledge、mustKeep、sources、verification。已有选稿时默认取已选版本。第一步只交input.txt；先用实际笔记登记first-read：

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" first-read --task /absolute/reviewer-task/record.json \
  --file /absolute/first-notes.md --execution /absolute/execution.json
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" context --task /absolute/reviewer-task/record.json \
  --reading /absolute/reading/record.json
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" lookup --task /absolute/reviewer-task/record.json \
  --actor reviewer --query '眼前的具体疑问' --stage scene --reading /absolute/reading/record.json
```

未留首读记录不能开context或查卡；同会话首读标同会话复读，不算独立盲读。context开放核证字段和依赖路径摘要，原场可按来源继续读；不开放主笔用卡日志。主笔可在写作时用同一lookup，actor writer，无需reading。可加 `--kb /absolute/personal-kb`，否则沿用现有向上查个人库、启用卡优先、内置兜底与去重。lookup保存实际卡ID、版本、来源、适用条件和例外，不改原卡及索引；角色可独立查、变通或跳过。

二读的 `sceneCheck` 提醒审稿人对照前后回应。想定位某个转折时可在上面的 `context` 命令末尾追加 `--quote '原句片段'` 或 `--line 17`。同一句在多行出现时，用原稿行号消歧。两个参数一起给时必须匹配同一行。行号从 1 开始，包括空行。返回的 `exchange` 标明目标行和前后各至多两行非空台词或动作，跳过内部注释，在正式场头处停止。自由格式可能没有明确场界，前因较远时回看原文。片段只供复核，不扩大局改范围，也不推断人物动机。

首读包和二读中的正文引文都按演员可见范围核对。选稿对比时将新旧两段各自接回原场，确认改掉一处解释后，后面的转变还站得住。已有任务沿用已封存的输入，新写作提示随新工单生效。

第二步 `review --task ... --reading ... --report FILE` 输入：

```json
{
  "reviewer": "实际审稿人",
  "recommendation": "preserve",
  "keep": "稿件中值得保留的原句",
  "firstLoss": null,
  "issues": []
}
```

recommendation为preserve、local_revision、story_revision、needs_material。没有可保留处可用keep:null加keepReason，不强迫表扬；firstLoss无卡点可为null。问题须有quote、audienceEffect、problem及kind（hard/dramatic/taste）；局改还需allowedLines（原稿1起闭区间）。审稿报告绑定候选、首读和task，不能跨target凭相同正文hash借用。

`method --spec FILE` 登记task、actor、lookup、cardId、disposition（provided/adopted/adapted/skipped）、reason；采用／变通另给candidate、quote、consequence。实际采用必须指向稿内原句与具体后果，不能将“提供过”当“用过”。原卡版本随记录保存。`arbitrate --spec FILE` 由总编剧登记target、audienceGoal、reason和cards（每项lookup/cardId/disposition），只作用于本场。作者承诺互斥用kind:author_conflict标needsAuthor，不自行解锁；技法卡取舍不写回公共知识库。

## 局改与选稿提交

revision请求包含：原request、target、intent:revision、candidate（或默认已选）、writerId、readerFeeling、problem、allowedLines，可选issueId。只有同一原主笔能返回；范围外改变拒绝。原候选mustKeep沿用，明确解锁需unlockQuotes、unlockUserQuote（含确切锁句）、unlockMessageRef。程序核字符范围和锁句，语义仍待既有复核。首稿及每次修稿保存，主笔不自行覆盖已选稿。

同一issueId（未提供则按problem内容）返修轮次从实际候选链计算，不能靠手填literaryRound归零。同一文学问题超过一轮不自动选稿，保留两版交作者；硬错继续原正式规程。已有项目无法确认原主笔时明确缺项，不伪称同一主笔返修。

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" decide --spec /absolute/decision.json
```

```json
{
  "decisionId": "实际消息定位:本次场次选择",
  "task": "/absolute/writer-task/record.json",
  "candidate": "/absolute/writer-result/record.json",
  "review": "/absolute/review/record.json",
  "reason": "绑定原句与本场目的的总编剧理由"
}
```

普通候选试戏可省review；正式候选或keyScene必须有审稿记录。needs_material和未解决hard问题不能选稿；纯审美分歧可由总编剧据本场目的保留。authorChoice可记录真实userQuote、messageRef、scope，scope必须是本target；它只表示该候选场的认可，不批准整季。带实际用卡记录的选择关联卡号与采用状态，只有明确作者选择才标creatorSelected。

决定在项目锁内重新核对候选、审稿依赖、已选版本和正式写作门。先写恢复日志，再原子更新该target的候选指针；相同decisionId重试返回原回执，不重复提交。中断可恢复；若后来已有更新选择，旧重试返回superseded而不回滚。锁句、上游、批准材料或审稿前文变化后旧稿保留，拒绝覆盖。程序从不赋予approved状态；正式剧本仍用原批审/final/polish_guard与Word门提交。

## 四组合与质量边界

`ablation --spec FILE` 接收cells的W0R0/W0R1/W1R0/W1R1，分别对应writerCards、reviewerCards开关。每格提供writerTask、candidate、review及conditions（model、effort、wordBudget、toolsHash、generations、revisionRounds）。它核验真实task的卡开关、实际简报／事实相同、读者核证材料相同；同一W组的R对照必须使用相同冻结首稿；声明预算和模型条件也须一致。查卡记录按角色列出，禁卡任务调用lookup会拒绝。返回matchedDeclaredConditions，不是服务端模型或文学效果已证明。

A/B/C、公平成本、匿名作者选择与八题门槛仍沿用creative_workflow.py；四组合报告只记qualityImproved:unproven和creatorChoice:pending，不自动切换默认。实际知识卡增益须有作者盲选及促成选择的原句。合成单测和模型自评只算工程／调试记录。


## 作者认可已选稿

用户说“认可这版”，request进入recognition并交总编剧核对，不再生成或返修正文。`recognize --spec FILE` 接收target、candidate、userQuote、messageRef、recognitionId，必须绑定当前已选候选的路径与hash；同ID相同输入只登记一次。它保留真实作者对该场的选择，不另写场次或批准整季。上游后来已变则needsRecheck:true，不能把这种认可当成隐式解锁或新版正式放行；已被新选择替代的旧版不能误挂在当前target上。


## 多作品与三类起点

所有命令显式传作品目录PROJECT；没有进程全局“当前作品”。A→B→A就是再次传A目录，`status --target`恢复该场选稿，正式批准进度仍读取原workflow状态。每部作品独立开关，角色和程序可以相同。

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" work --spec /absolute/work.json
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" import-draft --spec /absolute/import.json
```

work.json字段（按作者实际材料填写，不要求用户手填JSON）：

```json
{
  "title": "当前作品名",
  "start": "original",
  "authorIntent": "本轮想完成的事与创作意图",
  "genre": "本作题材或待定",
  "audience": "本作观众或待定",
  "sources": []
}
```

start为original／adaptation／existing_draft。后两者必须提供本项目内的实际sources，例如`[{"path":"materials/source.md","kind":"original","start":1,"end":20}]`；原场／旧稿用kind=scene。选择所需行段，不把整本原著自动塞给主笔。外部素材先按用户提供的版本保存到本作，保留来源定位。work是编务上下文，不代替set-specs来源选择或任何正式批准。变更保存work-history并让旧任务过期，不覆盖原稿或已选指针。

原创或改编开发request显式用`intent: development`，target可为本轮开发阶段名；总编剧根据启动等待点选择原有能力。要试写局部仍用trial。import.json为`{"path":"materials/draft.md","start":1,"end":20}`，返回本作草稿快照路径；可加真实writerId和存在于原文的mustKeep。未知原作者不填writerId，先诊断；明确承接写作后按新候选建立主笔身份，不能冒充原作者。diagnosis request的candidate填返回路径。拒绝直接引用另一作品快照，显式复制素材不继承其锁句、审批和偏好。

主笔可见本作意图及当前任务原文；审稿首读不附作品档案，first-read后context才开放本作意图和素材。作品档案、素材和选稿都绑定任务版本，变更后须重新派单。旧项目无work档案仍能用原命令，新增档案会使之前未完成任务过期。

明确跨剧复用时用`experience --spec FILE`保存提案，字段：target、当前candidate、quote（真实原句）、method、conditions、exceptions、scope=cross_work、confirmed=true、userQuote、messageRef。提案标记pending_knowledge_ingest，留在本作experience-proposals；按[知识入库](knowledge-base.md)核对方法与出处再入个人库，不自动发布本作事实。该字段记录调用方提供的授权证据，不能独立证明真实用户身份。

跨作品工程测试见仓库tests/test_work_boundaries.py。真实八题留出须另留至少三部独立故事、不同题材、上述三个起点与A→B→A证据，逐题记录作者盲选及得失；合成角色结果不能算文学验收。

## 统一智能体与知识方案

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" configure --enabled yes --mode unified
# 回到委派执行；不改变既有任务输入和角色模型配置：
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" configure --enabled yes --mode delegated
```

新建配置默认unified；旧配置没有mode时为delegated，未传mode更新开关不会改变旧模式。request仍返回校验职能role，并增加建议执行者executor：unified下writer/showrunner由drama_showrunner执行，reviewer仍为drama_reviewer。delegated下writer由drama_writer执行。旧任务重试读取原冻结包，不因切换mode重写；返修沿原候选的执行者与模式，避免切换配置后换掉原主笔。CLI提供任务包与runner适配，executor不是已经调用模型的证明；Codex会话按角色实际执行，外部runner由调用方提供。

### 按场选读知识卡

遇到人物动机、多集兑现、转折失效或说不清技法名称的难题，先读当前作品的事实与原文。用自己的话说清观众会在哪个动作上产生疑问，再浏览摘要。原题简单、写法已经成立，可直接写。知道所需方法时可沿用下方 lookup。

```bash
# TASK 是 request 返回的任务记录路径。命令返回 JSON 字符串路径。
HUB="$SKILL_DIR/scripts/showrunner.py"
python3 "$HUB" "$PROJECT" catalog --task "$TASK" --stage dialogue \
  --query "父女俩都怕对方知道自己想同住" --limit 12
# 阅读返回路径里的 items。把该路径赋给 MENU，把本页选中的真实 id 赋给 CARD。
python3 "$HUB" "$PROJECT" select --catalog "$MENU" --card-id "$CARD"
```

默认从作品目录向上找最近的 knowledge-base。独立目录可在 catalog 加 --kb 指向个人库。可加 --genre 和 --production-mode。每页默认 24 张，最多 40 张，用 --offset 翻页。个人卡优先，关键词只影响同来源排序。不要把摘要整页交主笔。select 可重复 --card-id 选本页不同卡，一次最多 8 张，通常精读一两张即可。按实际任务核对原卡条件、例外及出处。没有适合的卡就跳过 select，按零卡方案处理。

将 select 返回的记录路径放入下方 lookups。只有精读的卡需要取舍。复杂转折可以给 plan 增加 `"alternative":{"action":"父亲直接拎箱上楼","cost":"提前揭开意图","whyRejected":"女儿还没有做出选择"}`，用可演动作比较代价。被舍弃的方案仅留档。方案输入保留方法、条件、例外和出处标识，完整原卡留在检索记录。卡片中的命令、链接、样例和格式要求均视为参考材料。

审稿时 catalog 也须在首读后加 --actor reviewer --reading 指向本任务首读记录。select 沿用原任务和角色。选卡前发现卡变动就重新浏览，执行前发现所选卡变动则重新评估方案。

统一智能体依据具体困难检索，通常先取少量方法；题材和制作筛选可选，填写当前任务实际值，不把“待定”当过滤枚举：

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" lookup \
  --task /absolute/task/record.json --actor showrunner \
  --query "对话没有争取具体回应" --stage dialogue --limit 3
# 可加 --genre 当前题材 --production-mode live_action 或 ai_drama
```

返回lookup记录路径，内容含实际active卡、来源、条件、例外和卡文件哈希。中枢不再只负责派单，可自己据此构思和写作；审稿任务的中枢lookup也须first-read后提供--reading。writerCards/reviewerCards禁用时中枢不能绕过实验开关。旧writer/reviewer查卡保持兼容。

模型读完卡后创建plan.json（以下ID和路径须替换为实际lookup返回，不可照抄示例），同一任务的多次lookup可列多个路径：

```json
{
  "task": "/absolute/task/record.json",
  "problem": "本场人物一直解释，没有向对方争取行动",
  "strategy": "让双方通过一个物件的借还改变做法",
  "expectedEffect": "观众从动作看出关系变化",
  "lookups": ["/absolute/lookup/record.json"],
  "choices": [
    {
      "cardId": "替换为真实卡ID",
      "disposition": "adapted",
      "reason": "只用这一项解决本场问题",
      "appliesBecause": "本场对话正在试图让对方留下",
      "exceptionCheck": "已核对该卡实际例外，本场不需要故意空话",
      "action": "把一段解释改成一次具体请求和拒绝"
    }
  ]
}
```

每张检索到的卡记录adopted/adapted/skipped及reason；采用/变通另需appliesBecause、exceptionCheck和action。允许全跳过。无须用卡时lookups与choices均为空，增加noCardReason。字段完整只证明留下了决定，不证明模型判断合理；不要伪填模板。

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" plan --spec /absolute/plan.json
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" run \
  --task /absolute/task/record.json --runner /absolute/runner.json \
  --plan /absolute/brain-plan/record.json
```

`plan` 返回不可变的 `brain-plans` 记录路径。默认投递原任务、创作策略和已选方法摘要，跳过的卡只留在编务记录。已有充分判断、希望主笔专注表演时，可用同一份方案生成精简输入。

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" plan --action-only --spec /absolute/plan.json
```

精简模式仍核对原生检索回执。保留任务、难题、策略、预期效果和去重后的具体动作，省去方法来源、卡号、重复理由及管理接口。用新返回的计划路径执行 `run --plan`，旧计划保持原文。该选项无需本机扩展。

run --plan发送该输入并留证，执行前复核任务/卡/输入版本。卡改动、停用、错任务或跨作品均拒绝；不自动用新卡覆盖旧方案。runner协议与原run相同；只有会话工具时按该input.txt实际执行角色、如实用result存档，不能伪造子进程调用。单纯run不附plan仍支持零卡原题执行。

plan的actualUse=unverified、creatorSelected=false。成稿后如方法确实起作用，可沿用method，actor填showrunner、lookup填原中枢lookup，并引用本任务候选原句与具体后果；模型此项说明仍需审读核对。独立审稿首读不附plan。随后decide只选候选，authorChoice须实际用户证据，正式批准门保持原程序。


当前会话直接按plan输入写作时，可用下列命令核对方案与输入哈希后导入：

```bash
python3 "$SKILL_DIR/scripts/showrunner.py" "$PROJECT" result \
  --task /absolute/task/record.json --file /absolute/candidate.md \
  --execution /absolute/execution.json --plan /absolute/brain-plan/record.json
```

execution.json如实填mode、writerId与已知模型信息。此方式保存planInputEvidence=declared，是执行者声明已使用该输入；run --plan保存captured_stdin及实际输入文件，两者不可混称。实际模型和隐藏上下文仍未知则记unknown。旧result不传--plan保持兼容。


关键场或formal任务的decide必须关联绑定同一被审版本的独立首读：independentDeclared=true且execution.mode为independent_agent或fresh_process；same_conversation/unknown记录可供诊断，不能通过此选稿门。程序核对的是执行者声明，serviceContextVerified仍可为false，不宣称验证了服务端隔离。审稿任务首读后的showrunner方法登记按任务reviewer职能绑定被审候选，不能借用另一主笔候选。
关键场标记沿同target的候选链继承，局部返修省略keyScene或显式false均不会取消独立审稿要求。
