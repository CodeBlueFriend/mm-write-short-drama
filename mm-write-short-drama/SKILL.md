---
name: mm-write-short-drama
description: 分阶段创建、改编、续写、审核和去 AI 味短剧剧本，把每批全部集数合并为一个 Word 文档交付，并用项目文件维持人物、时间线、信息、道具和伏笔连续性，按当前阶段检索独立的个人编剧知识库。适用于从一句创意、人物、故事、小说、梗概或真实事件建立真人短剧、AI 真人剧或 AI 漫剧项目；设计故事圣经、整季结构、分集矩阵和场次卡；分批写完整剧本；检查跨集矛盾、原著忠实度、对白声纹、制作可行性；继续已有短剧项目；把用户粘贴或放入 inbox 的编剧技巧保存原文、提炼为知识卡、分类、查重、查冲突、检索和调用。不用于单纯小说润色、分镜或图片/视频提示词、剪辑配音、行业新闻和平台政策查询。
---

# 短剧编剧

把聊天视为协作界面，把项目文件视为唯一事实源。按“先决策、后扩写；先结构、后措辞；局部返修优先”的顺序工作，交付可进入制片或分镜环节的剧本。

## 唯一创作调度入口

普通创作请求统一进入 [总编剧决策说明](references/showrunner.md)。本Skill入口与 `drama_showrunner` 角色读取同一说明，只进入一次；角色不再递归唤起主Skill。用户仍按原习惯提出试戏、诊断、续写或局改，角色与模型分别配置。统一的是创作责任与知识取舍，独立首读和事实检查仍保留。

总编剧先依据本作材料独立构思，再决定是否查方法。新项目默认 unified，由 drama_showrunner 执笔。用户可指定独立主笔或沿用 delegated。每份候选一位主笔，试戏可零卡直接交稿，毋须初始化整季。审稿人先匿名读正文，记录感受后再核证。仅审核时交诊断即停，局改只回派授权行。原有事实门、审稿与签发权限不变。

人物突然松口、对白像套话或情绪转得生硬时，在原有自读或首读后的核证中[从对手那边再听一遍](references/scene-and-dialogue.md#从对手那边再听一遍)。单场也适用。匿名首读不预告疑点。

写连载首集、处理相邻集或用户想要爆款感时，按[观众为什么愿意再看一集](references/episode-reading.md)对读开场、本集所得和下一步。真实市场调研与普通试戏分开，不用固定秒数或反转次数代替判断。

指定时长、写整集或反馈“太薄、太赶、反应没演完、信息看不懂”时，按[对白量与试排](references/screenplay-pacing.md)处理。用 `screenplay_stats.py --pacing` 分计正文与净台词，再选最容易被挤掉的一处，对着前后原句走一遍。分开看信息何时能认清、人物何时改变选择、动作能否做完。有局部时间争议或试读时码时用 `rehearsal.py` 核对。仅审稿或更新技能时保留原稿。

原生 [catalog 和 select](references/showrunner-operations.md#按场选读知识卡) 供已有流程按需补查。不要就同一难题重复装配知识。独立首读前不查卡。

可执行中枢见 [showrunner.py](scripts/showrunner.py)，按项目开关试用并可回退；旧CLI保持原用法。已有轻量简报、快照与实验工具见 [production-workflow.md](references/production-workflow.md)，它们是能力，不另行决定创作阶段。阶段事实与正式检查见下文资源索引。

## 启动正式项目

1. 检查工作区是否已有短剧项目文件。续作时先读取 `.drama/project-state.json`、`.drama/artifact-index.json`、`00-project-brief.md`、`locked-decisions.md`、当前任务依赖的上游产物、相关连续性账本和最新变更记录，不凭聊天记忆续写。缺少新版状态文件的旧项目可继续只读处理；整季续作前先说明并迁移，不猜测状态。只改用户提供的局部文本时，从稿件摘取必要事实并限定范围，不以全项目迁移阻塞改稿。
2. 新项目按顺序推进：AI或真人 → 创作来源 → 题材等需求 → 单集时长 → 期望集数（具体数或范围，允许按故事合理浮动）。用户已明确的选择直接记录，不重复问；制作方式未选时首问必须是AI或真人，选完立即问创作来源，不能先问来源或题材；未齐前只建空骨架/启动单、保存原始素材，不构思故事底稿、大纲或分集，绝不默认真人6集。按 [production-modes.md](references/production-modes.md) 展示本次固定时长策略，不为此上网查平台规范。
3. 用 `scripts/init_project.py` 创建所需骨架；`--through brief|story-bible` 限定本轮范围。用 `workflow.py PROJECT set-specs` 分步保存真实原话与消息定位；来源用 `--source-mode original|adaptation|market_research`（`source_remix`仅兼容旧项目），`init --mode`仅决定骨架、不算来源选择。选定来源时补齐相应空骨架与索引依赖，不覆盖已有正文；切换明确来源时原字节归档旧来源证据，再重置新路由证据，详见 [source-intake.md](references/source-intake.md)。齐全前保持 `awaiting_production_specs`；新增来源/时长/集数初始化参数必须配真实回执；旧制作方式/总数参数单独出现只作待核候选。期望集数存 `.drama/production-specs.json`，实际规划总数用 `set-plan --total-episodes N --reason ...` 另存 `.drama/episode-plan.json`，`state.totalEpisodes` 镜像实际数，不冒填为同一个字段。来源后了解题材、屏幕、交付与协作等普通需求，再选时长和期望集数；题材等普通需求可先标待定。机器值与加载规则见 [routing-map.yaml](references/routing-map.yaml)。改编项记录素材位置、来源和用户授权声明，不代替法律判断。
4. 启动选择按当前等待点逐项提问；其他只追问会改变结果的关键缺口，一次最多三项。其余标记为“待定”，不得偷偷固化。
5. 按当前阶段读取资源，不要一次加载全部参考资料或全部原著。
6. 需要补查时，优先使用项目启动单指定的个人知识库或本剧私库。共用方法与本剧材料分开，参见 [knowledge-base.md](references/knowledge-base.md)。

作品切换、原创／改编／旧稿起点与长期经验的作用域由 [总编剧入口](references/showrunner.md#作品边界与起点) 统一判断；示例人物、剧名和集数不作为新作默认值。

## 选择路线与资源

- 正式项目：读取 [workflow.md](references/workflow.md)。新项目先读 [制作方式与规格](references/production-modes.md)，规格齐全后再读 [创作来源与故事底稿](references/source-intake.md)；恢复先运行 `scripts/workflow.py PROJECT status`，显示制作方式、创作来源、时长或集数中的当前等待点。试戏、局改和只审核按总编剧入口限定范围。
- 状态恢复、单集迁移、上游修改或失效传播：读取 [project-state.md](references/project-state.md)。
- 原创发现：再读取 [original-creation.md](references/original-creation.md)。
- 小说或素材改编：再读取 [adaptation.md](references/adaptation.md)；先运行 `scripts/index_source.py` 建索引。
- 故事圣经、整季结构、分集矩阵：读取 [story-structure.md](references/story-structure.md)。
- 场次卡、角色推演、剧本和对白：读取 [scene-and-dialogue.md](references/scene-and-dialogue.md)；落笔与主笔交接使用 [lead-writer.md](references/lead-writer.md)。
- 续写、跨集修改或审核：读取 [continuity.md](references/continuity.md)，必要时运行 `scripts/build_context_pack.py`。
- 去 AI 味或台词改写：读取 [anti-ai-style.md](references/anti-ai-style.md)。
- 真人/AI制作风险或旧混合项目评估：读取 [production-modes.md](references/production-modes.md)。
- 审核、返修或交付：读取 [最终文本审读](references/final-reading.md) 与 [review-rubrics.md](references/review-rubrics.md)。整集用 `scripts/screenplay_stats.py --pacing`。正式项目另运行 `scripts/validate_project.py`。单独试稿、合订试读本不查整季立项文件。
- 生成剧本 Word 交付件或维护其版式：读取 [word-delivery.md](references/word-delivery.md)，默认使用 [基础 Word 模板](assets/screenplay-base-template.docx)，运行 `scripts/export_screenplay_docx.py`，再按其中的渲染门逐页检查；模板仅提供格式，不提供剧本内容。
- 录入、检索和运用个人技巧：读取 [knowledge-base.md](references/knowledge-base.md)。知识卡规范见 [techniques-catalog.md](references/techniques-catalog.md)，对话或批量录入细节见 [techniques-inbox.md](references/techniques-inbox.md)。

## 分阶段检索个人知识

创作先有独立稿，再从人物、动作或因果找难题。已有稿足够就保留。教学、指定书目或方法分析可直接查 [五书写作能力](references/writing-capabilities.md)。纯润色不改变锁定剧情。

未接入统一检索时，可按难题使用 `scripts/search_knowledge.py` 的阶段参数。

- 故事发现、故事圣经：`--stage planning`；
- 整季结构：`--stage structure`；
- 分集矩阵、开场、卡点：`--stage episode`；
- 场次卡和行动设计：`--stage scene`；
- 对白、潜台词、去 AI 味：`--stage dialogue`，审核时可再查 `review`；
- 小说拆解与改编映射：`--stage adaptation`；
- 多轮审核和制作检查：`--stage review`。

同时传入当前题材与制作形式，并用一句任务摘要作为查询词；只取和本次决定有关的方法。不要读取整个 `cards/`。当前项目明确要求、锁定事实、安全与版权硬约束优先于知识卡；卡片例外命中时不应用；`draft`、`pending-conflict`、`rejected`、`deprecated`、`archived` 一律不得自动应用。把本轮真正影响创作或审核的规则 ID 记录在审核报告，不能把“检索到”冒充“已使用”。

## 正式状态与执行能力

总编剧按 [同一决策说明](references/showrunner.md) 决定本轮终点，正式状态由现有 `workflow.py`、逐集状态及Word发布程序维护。必须先取得制作规格、完成底稿和大纲两遍审读，并记录创作者对当前版本的真实确认，才能正式写分集；内容变化使旧批准失效。中枢只记录候选选择，不创建第二套批准状态。

正式批审与最终通读仍按 [final-reading.md](references/final-reading.md) 执行。新中枢的审稿记录可供读者与总编剧追因，不替代原批审／final回执。审核与交付所需的硬性事实规则保持如下。

## 强制约束

- 将事实分为 L0 不可变、L1 已确认、L2 当前计划、L3 临时假设、L4 废弃。只有 L0/L1 能作为后续既定事实引用。用户明确说“必须/禁止/锁定”的项目要求记为 L0；普通偏好与未审核创作方案先记 L2；通过审核门的创作事实升为 L1。
- 改编内容明确标注“原著事实、合理推断、改编决定、待确认项”，重大改编记录来源、原因和影响范围。
- 修改锁定内容或已批准上游产物前，先运行 `scripts/impact_analysis.py` 生成只读影响报告，列出直接/间接依赖、受影响集数和复检范围；等待用户批准后才用 `--apply` 标记失效并局部改写。不得静默全量重写。
- 关键创作选择只提供最多三种有明显差异的方案。不得泛化模仿在世作者或单一作品的独特风格；把参考作品拆成可借鉴维度。
- 心理尽量转成可见动作、停顿、选择和对白。对白服务人物行动，不用双方已知信息向观众作完整说明。
- 不用突然降智、无来源巧合、机械偷听/撞见或无状态变化的口头胜利代替因果。
- 去 AI 味先校准动机和信息，再处理潜台词、声纹、动作和节奏；不得靠随机语气词、方言、错字或流行梗伪装真人感。
- 制作审核报告风险和替代呈现，不得未经授权为“好拍/好生成”删除戏剧核心。
- Skill 工作流与 `knowledge-base/` 分开管理。升级 Skill 不覆盖个人知识；录入知识不改写 `SKILL.md`。
- 原始资料永不删除。上游能力修订与本地编辑版本分开；同能力通过审查后归档旧版、仅留一个当前生效版本；重复项只记日志，冲突项保持 `pending-conflict`，直到用户明确裁决。

## 审核与交付

以下用于正式稿，试戏与局改按总编剧入口的候选范围返回。原有结构与事实审查通过后，按 [Humanizer 适配规则](references/humanizer-adapter.md) 默认只定位和修改有表达问题的具体台词或动作，保存原稿和差异；优质原文可原样通过，项目可选择关闭改写。独立主笔稿把具体问题送回同一主笔修订，主会话不再合写一版。一个项目只选一个执行改写的位置，记录实际调用链，避免外部与内置门重复全量润色。金额、责任人、日期、否定、条件、时间和承诺须逐处核对。结构缺口退回上游，不能靠润色补设定。

用内置 `scripts/polish_guard.py` 留下逐差异复核与当前正文哈希。程序的敏感词差异检查只是保守信号，实际语义由编审读前后稿及关联集核对；未经批准的语义变化恢复原句或返修。编辑后在实际最终正文再审，批次/全稿报告绑定全部当前依赖与覆盖。Humanizer 的随包固定规则与兼容校验器、外部适配器均可选用，但不得跳过最终语义复核；不强制安装外部技能。

对每个问题给出：稳定 ID、位置、证据、等级、冲突来源、原因、影响范围、建议修法、状态和回归检查范围；结构见 `schemas/review-issue.schema.json`。审核报告增加“实际使用的知识规则 ID”和“不适用/被项目要求覆盖的规则”。P0/P1 必须为 0 或由用户明确接受；锁定事实冲突、角色提前获知、关键道具和时间线断裂必须为 0；重大改编必须有记录。评分只用于排序，不能抵消阻断问题。

交付至少包括定稿剧本、连续性更新和审核摘要。项目目录内继续维护含“控制信息/连续性更新”的逐集 Markdown 项目版；面向用户交付隐藏这些维护字段的演员/制片纯剧本 Word 版。

剧本 Word 版遵循以下硬规则：每次交付只生成一个 `.docx`；本批写了多少集，就把多少集按集号顺序合并进去，不得拆成“一集一个 Word”；各集连续流排，不强制下一集另起一页。文件名使用“项目名_第起始集-结束集.docx”，单集则使用“项目名_第NN集.docx”。若用户明确要求整季合订本，才合并全部已确认集数。默认使用 `assets/screenplay-base-template.docx` 的版式，导出前清除模板占位；正式交付必须自动从已确认项目资料生成并审查九项前置模块，通过 `--front-matter` 输入；不借样剧内容填空。正式 CLI 必须指定 `--project-dir`，先暂存并抽取正文核对，逐页实物验收后才 `--publish`。`--preview` 明示预览且不占正式交付状态。版式与字段取舍以 [word-delivery.md](references/word-delivery.md) 为准。

纯版式模板维护、导出程序修改和中性占位预览不触发剧情 Humanizer 或逐集创作状态迁移，仍须核对格式并渲染验收；真实正文的审核与 Humanizer 要求保持不变。

## 脚本约定

所有脚本仅负责初始化、依赖传播、状态迁移、上下文装配、字段校验、统计和文档导出，不用程序分数替代创作判断。状态 JSON 必须带 `schemaVersion`；上游 revision 改变后，下游在重新审核前保持 `stale`。知识库脚本只做确定性提取、启发式分类/冲突提示和检索；Codex 仍须语义复核知识卡。先运行 `python3 scripts/<name>.py --help` 查看参数；模板位于 `assets/`，复制后再填写，不直接覆盖模板。生成 `.docx` 时优先复用 Codex 工作区 Python；缺少依赖时按 [Word 环境说明](references/word-delivery.md#准备-word-导出环境) 安装随包清单，正式件仍须经过实际渲染和逐页检查。


<!-- mm-craft-v3 begin -->
### V3 · 方法可选
仅当工单返回 craft.phase=independent_first 且独立稿遇到具体难题时，按 craft.guide 查阅所需小节。用 consult_argv 加 --stage、--draft、--brief 冻结原稿后再查。保留原稿或全拒均可。普通场一稿，关键节点有不同走法才匿名对照。用 bind_plan.py 绑定方案，用 runtime.py --record 核实实际变动，正式审核与批准照旧。
<!-- mm-craft-v3 end -->
