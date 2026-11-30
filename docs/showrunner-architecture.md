# 短剧总编剧Agent中枢：增量实现设计

更新日期：2026-11-30。开发基线为已推送的创作质量实验实现18b2ee7；本次在其上增量接线，不重写知识库与正式状态服务。所据材料《短剧总编剧Agent中枢_增量架构设计.md》中的e3f5b1b未在已核对的本仓库找到，以下均以实际代码为准。VERSION与正式发布标签仍为v1.3.0，本次为Unreleased功能开发，不据此发新稳定版。

## 已实现、复用与未验证

| 责任／能力 | 开发前 | 本次落实 |
|---|---|---|
| 唯一创作调度 | 主入口与多个指南各有路由要求 | SKILL与drama_showrunner直达同一showrunner.md，不递归启动；showrunner.py提供共同request入口 |
| 按场主笔输入 | creative_workflow已具备brief／snapshot／dispatch | 复用build_brief、source_excerpt、snapshot_text与revision，独立writer任务不拿排名或审稿答案 |
| 审稿角色 | 只有文学记录工具与正式两遍审核 | 新增reviewer派单、匿名首读、记录后开放核证、独立lookup、带原句与范围的意见；不写正文 |
| 唯一主笔与返修 | 范围检查已实现 | 结果绑定writerId；返修回原作者；默认文学一轮从真实候选链推导；锁句解锁需明确原话与消息定位 |
| 方法自主取用 | 现有知识检索、启用状态、来源版本 | writer和reviewer各自lookup；reviewer首读后才能查；provided/adopted/adapted/skipped分开记，采用指向原句后果 |
| 总编剧裁决 | 尚无统一选稿提交记录 | 候选选择只在decide，关联任务、审稿、方法与理由；arbitrate记录本场取舍，不改公共卡 |
| 版本、恢复和并发 | 已有正式版本门与单次快照 | 派单绑定输入、锁句、正式批准材料及已选指针；提交锁内复核；幂等恢复日志与原子指针；过期稿保留不覆盖 |
| 正式批准与Word | workflow、逐集状态、语义和渲染门 | 全部保留。中枢productionApproval恒false，正式与关键场需审稿，仍要原批审/final和导出资格 |
| 可回退 | 旧实验route开关 | 中枢独立enabled开关；关闭不建新任务、不调用角色或做新选择，旧档案可读，旧CLI不变 |
| 文学效果 | 无真实八题作者盲选 | 实际独立模型一场写作／两步审读／零改选稿已跑；A/B/C及四组合工具可用，真实增益仍未证明 |

## 调用与权限

```mermaid
flowchart TD
    U["用户试戏／诊断／续写／局改"] --> S["同一总编剧决策入口"]
    S --> W["唯一主笔：候选正文，可主动查卡"]
    S --> R["审稿：匿名首读"]
    W --> C["首稿及后续候选快照"]
    C --> R
    R --> N["先存阅读感受，再开放核证与查卡"]
    N --> O["保留／局改／退回故事意见"]
    O --> S
    S -->|有限域修订单| W
    S --> D["一次选稿决定，候选指针"]
    D --> P["原正式审读、状态与Word发布程序"]
```

角色职责决定创作中的权限，运行环境负责实际子进程工具权限。本程序只向候选区写结果，不构造未经验证的模型只读沙箱。主笔与审稿人只返回产物，总编剧决定采纳；作者决定承诺变更；生产程序决定资格。角色模型分开配置，新增showrunner/reviewer不指定模型，沿用会话设置，writer保留现有配置。

## 数据与原子提交

中枢数据位于私有项目 `.drama/creative/hub/`：config、tasks、results、readings、reviews、lookups、methods、arbitrations、decisions、selections、calls、ablations。复用原creative目录的brief和revision，避免第二套剧本批准状态。task与result可追溯输入版本、范围与执行方式；角色正文无需JSON，只有内部元数据结构化。

candidate结果永远保留首份字节及SHA-256；首读和审稿绑定同一候选、target与前文版本。重复requestId输入相同返回原任务，不同则拒绝。decide以项目锁串行检查，先写decision恢复日志，再原子替换候选指针。同一decisionId重试不重复生效；日志已写而指针未写可恢复，后续已有新选择则返回superseded不回滚。锁句、来源、批准材料或审稿前文变化均拒绝覆盖新版。历史稿和选择仍可只读。

正式写作门在任务发起、发送与选稿时复核；中枢审稿不是原batch/final回执的替代品。作者只认可一个候选场，不等于批准整季。角色只有相同会话可用时记same_conversation，不计独立盲读；服务实际模型或隐藏上下文不明时记unknown。

## 方法、实验与证据

保留所有原卡、版本、来源、状态及索引。正常入口优先适用个人active卡，再当前内置卡，再旧兼容卡；lookup保存实际返回，不把命中当采用。method将卡版本和原句／动作／后果关联，decide可关联这次选择的用法；只有真实authorChoice才能标creatorSelected。作者没有表态保持待验证，跨项目偏好需明确授权再走原入库程序。

ablation验证W0R0/W0R1/W1R0/W1R1的真实任务开关、固定简报及核证事实、冻结首稿和声明预算；不得仅手填相同条件却换掉事实。它只证明记录条件可核对，模型服务实际设置、读者行为与真实偏好仍需外部证据。现有creative_workflow的A/B/C与八题gate继续复用，不以单场好评替换默认模型。

## 验证与交付入口

本轮完整本地回归143项通过（既有117项与新增26项中枢测试），P0、知识种子、24张内置卡、Skill结构、角色TOML、语法和文档链接检查通过。个人库三份既存索引修改逐字节保持，未纳入提交。新增测试见 [test_showrunner.py](../tests/test_showrunner.py)。


- 单元行为覆盖试戏→局改→认可、角色边界、真实知识检索、锁句／版本失效、原稿保留、重复路由、并发覆盖、指针中断恢复、审稿提交竞态与四组合事实一致性。
- 独立隔离前向验证曾发现带审稿重试误拦、提交锁边界漏查及四组合只信条件的问题，已修复并复测。
- 真实模型的新题和实际首读／选稿见 [公交交班示例](examples/公交交班-showrunner.md)。该题是开发样本，不能再作未见过的留出题。
- 真实作者八题盲选、三集文学连读及四组合知识卡收益仍待实际采集；工程三集源版本变动测试不冒充三集文学评测。

[唯一调度说明](../mm-write-short-drama/references/showrunner.md) · [中枢操作与全部输入字段](../mm-write-short-drama/references/showrunner-operations.md) · [旧实验工具](../mm-write-short-drama/references/production-workflow.md)

所据材料SHA-256：`58775a1652d97d5d1b21c7f30c4e20e346a17a1648443bce55992e9f542bea2f`。这是材料版本标识，不代表其中基线或实验已经由本机复核。
