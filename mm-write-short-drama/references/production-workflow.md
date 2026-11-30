# 创作质量实验能力：可执行流程

此路线由 `scripts/creative_workflow.py` 提供。项目默认继续原流程，只有创作者明确试用后才 `configure --route lightweight`；`configure --route legacy` 随时回退。开关不改模型、不删除卡，不替代原规格、大纲确认、逐集批准、语义、连续性或Word实物验收。

## 调度归属

创作意图、派单、选稿及停止点统一见 [showrunner.md](showrunner.md)。中枢enabled开启时它是共同入口；下列creative_workflow命令是可复用能力，不自行触发下一阶段。旧实验开关不隐式启用中枢，主Skill与showrunner角色也不相互再启动。

## 从故事到本场

保留创作者最想看的关系／局面的原话，先讲到结局，再确认大纲。区分不可改的故事承诺、指定镜头／台词与暂拟拍法。只在校准人物确有必要时，选开场、中段两难、关系收束试戏；不把整季先写满当成必需步骤。

总编剧读批次管理包和账本，按场构造简报；主笔只拿原话、现场事实、人物知情、直接相连的原场、必须保留和可发挥范围。无具体难题不带方法卡；有难题只附一张实际 active 卡，保存卡的完整原文、来源、版本和摘要。策划与审稿仍可用原检索流程。

所有命令格式为 `python3 "$SKILL_DIR/scripts/creative_workflow.py" "$PROJECT" 命令`。项目记录保存在私有 `.drama/creative/`，不写公共知识库。相对原文路径以项目为根；其他输入输出参数建议使用绝对路径。

```bash
python3 "$SKILL_DIR/scripts/creative_workflow.py" "$PROJECT" configure --route lightweight
python3 "$SKILL_DIR/scripts/creative_workflow.py" "$PROJECT" brief --spec /absolute/project/scene-request.json
```

简报请求示例（内容必须换成当前原稿事实）：

```json
{
  "scope": "trial",
  "episode": 2,
  "request": "看母女如何当众结清工钱",
  "scene": "收工后的饭桌边",
  "stopAt": "这次结账结束",
  "facts": ["女儿的工钱已到账"],
  "knowledge": ["母亲看见女儿已收到钱"],
  "mustKeep": [],
  "freeSpace": ["母亲如何处理自己的工时由主笔决定"],
  "intentionalUnknown": [],
  "missingFacts": [],
  "sources": [{"path": "episodes/EP001.md", "kind": "previous", "start": 20, "end": 45}]
}
```

正式写作使用 `scope: formal`，建简报和发稿时均检查当前大纲门；已有项目未声明scope时默认为formal。trial明确是候选，不能成为正式批准。续作未给previous时，程序从上一集取最后一个完整场次，止于后续维护栏目（无后续栏目时至文件尾），不按字符数截断；无法定位则要求明确原文范围。上一集未提供需写 `missingPreviousReason`，不编造。来源 `kind` 可为 previous、scene、original；不接受管理或审稿目录作为主笔来源。行号是实际文件行号，来源后改动会阻止旧简报继续发送。

方法可选：在请求中增加 `difficulty` 和 `method: {"path": "/absolute/card.md"}`。脚本从卡文件读取实际状态、来源及版本，不相信手填active标记。返回的record旁 `input.txt` 是待发送的完整输入，record不是主笔正文的一部分。

## 实际发送与阶段快照

用户明确选择独立主笔时，可在Codex中将 `input.txt` 原样交给实际加载的 `drama_writer`，同一主笔接收返修。真实上下文、隐藏系统消息或实际模型无法取到时记unknown。仅在原线程再写短简报，不算已隔离上下文。

脚本还支持显式外部runner，参数以JSON数组传递，不经shell：

```json
{
  "argv": ["codex", "exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules", "-m", "gpt-6.2-astra", "-c", "model_reasoning_effort=\"medium\"", "-"],
  "model": "gpt-6.2-astra",
  "effort": "medium",
  "timeoutSeconds": 300
}
```

```bash
python3 "$SKILL_DIR/scripts/creative_workflow.py" "$PROJECT" dispatch \
  --brief /absolute/project/.drama/creative/briefs/返回ID/record.json --runner /absolute/project/runner.json
```

这是会实际调用所选程序的生成操作，先确认runner与账号模型可用。每次在全新进程和临时工作目录发送确切stdin，拒绝resume/fork，保存输入、原始stdout、stderr、退出码、耗时和哈希；错误与超时也留证。stdout是否纯正文取决于runner，必要时使用只输出正文的包装器并保留原始返回。runner所写模型属于声明，`actualModel`、隐藏上下文仍记unknown，程序不伪装验证了服务端模型或全部上下文。工具无法执行时保留简报并说明限制。

历史大纲、初稿、反馈与交付稿使用 `snapshot --stage treatment|outline|draft|feedback|delivery --file /absolute/text.md --metadata /absolute/metadata.json` 留不可变副本；stage可使用其他真实阶段名。metadata保存实际输入来源、模型、推理档、反馈轮数、生成次数和生态环境；未知字段写unknown。历史无法找回不重构成“原稿”，新生成标重放。snapshot与dispatch每次新建ID，后续原文件变动不覆盖首稿；哈希变化拒绝复用。

## 文学选稿与局部返修

普通过场一稿；开篇、核心反转、高潮或被用户退回的场次按需要两稿。匹配生成次数与预算，总编剧选完整一版，有因果依据才局部移植。既有正式流程的事实编辑继续阻断硬错；文学编辑另用 `editorial --spec FILE`，输入：

```json
{
  "draft": "/absolute/snapshot/record.json",
  "reader": "实际读者",
  "keep": "稿件中愿意留下的原句",
  "firstLoss": "首次失去兴趣的位置和感受；没有则记无",
  "causalAction": "删掉会影响后文的原句或动作",
  "hardIssues": []
}
```

keep及causalAction须是稿内引文。hardIssues单列quote与problem；文学报告永久标 `productionApproval: false`。可以保留原稿，审美不确定时交创作者选，不强迫改字。

`revision --spec FILE` 接收before快照、after修改稿、readerFeeling、problem、writer、allowedLines（原稿1起闭区间）和mustKeep。只允许范围内差异，锁句出现次数须保持；越界拒绝存为合格修订。保存原稿、修稿和逐处差异，不覆盖原版；语义状态保持pending，仍需polish_guard和正式审读，不能用字符检查代替语义判断。无收益直接使用原快照恢复原行。

`preference --spec FILE` 接收character、sceneType、choice快照、reason、userQuote、messageRef和 `confirmed: true`；只有真实明确选定才登记。`preferences --character 母亲 --scene-type 结工钱` 只返回当前项目、相同人物与场景类型的最新选择，后续明确反馈替换旧偏好，旧记录留存。不从一次犹豫推断偏好，不升级为全库规则。

## 匿名对照与发布判断

`blind --spec FILE` 要求storyId、sceneType及candidates的A/B/C三个候选：A干净直接写、B原生产入口、C候选轻量路线。每个候选需提供draft快照、model、effort、factsHash、toolsHash、wordBudget、generations、revisionRounds及elapsedSeconds。条件不齐、未知模型或生成／反馈预算不等的对照拒绝混入公平实验，应另作生态对照记录；这些字段仍需由执行者如实采集，程序不证明声明为真。

生成目录中，`reader/` 只有随机甲乙丙稿和中性问题，给读者只发这个目录；映射和条件在父目录，不能一并交给读者。`vote --spec FILE` 保存experiment、reader、readerKind（creator/independent）、匿名choice（或tie/reject）、正文quote、reason、messageRef和informed。creator必须是真实创作者选择，已知映射的读者填informed，不把合成测试当用户选择。

`gate --spec FILE` 汇总votes、developmentStoryIds、continuity（drafts为至少三个不同快照路径、episodesRead与数量一致、newHardErrors、evidence）、advantageOverBQuotes（每项含bDraft、cDraft、bQuote、cQuote、reason，原句须匹配相应快照）。默认要求8个不同留出故事、C至少5个被选中、A至多1个被选中、至少三集连续审读无新增硬伤并有相对B的原文理由。选择B无法判断C相对A的胜负，或两稿都退，均保持证据未齐；其余只能是明确A/C胜或持平。阈值minWins/maxLosses可在实验前约定；同故事重复投票和开发／留出重叠拒绝。返回值只是 `eligibleForCreatorDecision`，不证明普遍胜率、不自动改默认模型；连续性和B优势的证据还须人工核对。未齐标未完成，不填零或造票。当前没有真实八题创作者盲选结论。
