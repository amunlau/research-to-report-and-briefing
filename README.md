# research-to-report-and-briefing

面向技术、产品与产业研究的Agent Skill，贯通独立调研、研究报告、汇报PPT、逐页演讲稿和作者技术解析，适用于Codex、Claude Code等支持Agent Skills的宿主。

当前版本：**v4.2.0**。本工作区以标签`v4.2.0`（`ef3047f`）为基线，修正包内沿用的旧版本号并补充中文科技写作规则。同一版本的修订按[变更记录](CHANGELOG.md)和实际提交区分。

技术PPT默认采用紧凑充实的报告风，以固定字号、选择性强调和清楚分组组织较多有效内容；关键机制的完整运行、代表算例与因果进入页面，完整口语稿写入备注，实际PPTX逐页复查。版本差异见[CHANGELOG](CHANGELOG.md)，方法与来源见[技术页面](references/technical-explanation-pages.md)，已有项目的兼容方式见[版本与项目升级](references/release-history.md)。

使用时从[技能入口](SKILL.md)按任务选取参考。维护源码时先读[仓库指令](AGENTS.md)。实际检查范围与历次结果见[验证说明](docs/validation.md)。

在段落组织、指代、句间关系及按权限修订的[中文写作能力](tests/writing-coherence/README.md)基础上，本技能强调专业口语备注、页面与讲稿共同设计，以及[PPT用语、对象与理解对应](references/ppt-language-clarity.md)。默认讲稿不附来源，完整记录和页块关联继续保全；共用技术限定按[集中简述](references/writing-and-editing.md#ppt技术限定的集中与简述)减少重复。行为复测入口见[备注回归](tests/speaker-notes/README.md)与[表达回归](tests/ppt-language-clarity/README.md)。

## 适用任务与默认要求

PPT制作遵守[页面与备注共同叙事](references/slide-notes-alignment.md)：专业口语须流畅、有当前图文落点，不能长时间游离；讲稿暴露缺口时，在授权范围内反向补图文、调布局或逻辑。逐页讲清楚是硬要求，全场时长通常是软目标，不按默认单页秒数压缩必要解释。新规则及外部方法的采用边界见该参考，时长处理见[时间预算](references/presentation-pacing.md)。

根据任务选择研究报告、可编辑PPTX、汇报文稿、作者技术详解及必要的项目记忆；只制作用户请求的成果。仅需PPT时，可以先组织内容母稿，无需额外生成整篇报告。

支持三种研究起点：

| 输入方式 | 工作方式 |
| --- | --- |
| 只有主题 | 建立研究问题，检索并阅读原始来源，形成证据和论证 |
| 已有材料 | 读取文档、报告和参考稿，区分材料保真与事实核查，再组织成果 |
| 混合资料 | 沿已有内容定位关键缺口，补充影响结论和页面的证据 |

可用于市场趋势调研、技术细节解析、产品与产业比较、工作汇报及成套材料修订。既有资料范围、保密要求和联网限制优先于默认研究流程。

### 调研、成稿与持续修订

以研究问题组织来源、事实与论证，定稿时区分已有充分依据的结论、仅有部分证据的判断和尚未解决的问题。摘要保留影响结论的条件。仅交付报告时，不要求PPT页面计划、演讲备注或时间账。转换为最终文件后，逐项核对章节、数字、图表、引用和必要限定，查找遗漏。

使用访谈、录屏或试讲材料时，分别核对[声音、画面、字幕和转写](references/material-intake.md#录音录屏与转写稿)，按版本和时段保留证据。仅凭文字可以检查讲稿是否顺口，实际语速和翻页配合需用相应的录音或录像核实。

按本轮范围恢复工作。只读审阅或只在对话中交一页备注时，不回写项目。获准维护的项目用[项目记忆](references/project-memory.md)保存成果、证据入口、缺口、变更影响和下一步。项目的成果范围和阶段以当前 `.research-briefing/project.json` 为准。工作快照可以保存未完成状态，验收记录只对应已检查的文件和范围。

### PPT与文字的默认要求

- 涉及技术时，报告与PPT第一版默认深入解剖最能体现对象价值的关键技术，面向相邻领域专业人士补足铺垫并保留实现细节；结合详细原理/框图、实验结果和细致配文，PPT附充分备注。技术点按重要性选择，不设数量配额；图证优先直接相关专利与高水平原始论文，核对方案、产品采用和实测结果的区别。详见[关键技术深剖](references/report-and-explanation.md#关键技术深剖的默认要求)。

- 新制与改稿都按[听众走读](references/audience-walkthrough.md)验证主线。限制在听众当时可获得的页面和口播，逐页复述、找出首次理解困难并回查。按[去模板化与成品审查](references/ppt-review-and-repair.md)检查构图、配色、重叠和重复备注。旧稿只在授权范围内修订，定向修复另存副本。
- 全稿按听众认识顺序组织：先建立对象与全貌，再分块深入，最后综合判断；复杂机制先追踪完整操作，再拆局部实现并接回系统。检查全场、章节与相邻页、单页的理解前提和读序，重排同步导航、首次解释、备注及时间账。专家专题可直接深入，不固定章数，标题不强制结论化，详见[讲述路径](references/briefing-and-teaching.md#从研究论证转为讲述路径)。
- 报告、PPT、讲稿和审阅意见默认采用[本领域自然的中文](references/chinese-technical-writing.md)。普通计数写“3456条”。章首先说共同问题，节首、加粗要点和相邻图文直接对应。按读者当前知道的信息引入新概念，技术动词与真实动作相符。
- 报告和PPT检查均在`chinese_review`单列中文措辞及数字等候选。报告的问句也在此列，PPT的问句按页和对象记录在`findings`。原有混排计数不能代替中文检查。检查结果需要结合原文及领域判断，详见[行为样例](tests/chinese-writing/README.md)。
- 中文语境下中英文相接处默认无空格，如“基于GPU和CPU”“采用TokenSim V3处理”。保留英文内部、单位、代码和原样引文所需的空格。报告、PPT、备注及审阅共用[混排规则](references/writing-and-editing.md#中文和西文的边界)与[文本检查助手](scripts/review_text.py)。
- 报告和PPT的[各级标题与正式正文](references/writing-and-editing.md#各级标题与正式行文)默认不用疑问句。章节、目录、页题、模块小标题、图表题名和要点均直述内容或有据判断。尚无实测时写明评估对象或待验证事项。PPT备注及配套演讲稿允许自然提问，单独审查演讲稿时给`review_text.py`加`--role speech`。
- PPT用微软雅黑，封面题名、“目录”两字和独立扉页题名用40pt加粗。内容页主标题20pt、概述16pt、分区标题14pt、正文12pt，密集区域可用10pt辅助说明。用户或明确模板优先。用[成稿检查](references/ppt-review-and-repair.md#自动定位与有限修复)复核真实字号、字重、颜色、页稿混排与空间利用。
- 技术内容页默认紧凑充实，允许较多完整解释与可读的小字号；固定层级、选择性加粗及逻辑配色辅助扫读，同级跨页稳定。按逻辑组织机制、算例、参数、比较和条件，回收过大标题、空列及内边距，不统一提高现场正文，也不以失控缩字、重复或编造凑密度，见[紧凑技术报告风](references/technical-explanation-pages.md#紧凑技术报告风与阅读层级)。
- 常规内容页优先用对齐、字号、邻近与留白建立层级。按关系选用列表、流程、层次或矩阵，需要明确分组时才加标题签、浅底色或边框。保留完整解释，避免装饰挤占证据。
- 分别检查整页均衡与模块内部排版；内容偏少时调整分栏、尺度和整组位置。专业原图检查有效显示区域，通过标注、编号或邻近说明建立图文对应。
- 检查标签与说明、长页码范围、密集时间轴的文字碰撞；按实际字体和行高安排位置，修复后重新渲染最终PPTX。
- 目录与其他同级条目先按完整组安排容量，编号、标题、必要解释及导航信息保持同一层级与样式；不能只给前几项完整展示、末项改为缺说明的底部标题行，见[同组字段与样式对等](references/visual-expression.md#同组字段与样式对等)。
- 普通条目编号默认与标题同行起排，长标题自然换行；合并后同步收回空段、数字槽位和过大的模块高度。章序导航及本身承载信息的关键数字按用途保留，见[紧凑编号](references/layout-engineering.md#22-编号标题与正文的紧凑组织)。
- 减少大面积纯色容器，重点复核整高/通栏及接近或超过整页1/8的容器；该比例是审阅触发点，不是硬上限。提供章序导读、对齐行、主图旁注、局部放大、小多图与参数矩阵等替代，见[容器与替代构图](references/visual-expression.md#大面积纯色容器与替代构图)。
- 默认不在PPT页面添加来源脚注或预留来源带；完整出处及页块关联保留在调研台账，默认不附入备注；明确要求时可按指定位置补充来源。备注只写面向听众、领域小同行能听懂的专业口语演讲稿，避免照读报告式长句。单位、图例、条件和关键限定仍在页面，报告引用规则不变。
- 检查文本框有效宽度和实际换行，处理不必要的提前折行、零碎短行和难读拆分；保留合理多行，在最终PPTX中核对，不靠缩字强凑一行。
- 按内容同时选择整页构图与文本模块样式：无框对齐、共享浅底、轻边框、编号导读、字段矩阵、主图旁注等均可采用；窄彩条仅作有明确用途的可选标识。全稿检查构图、模块和装饰重复，换色或将竖条移到顶部不算解决样式单调；连续推导与直接比较保留稳定布局，不设样式配额。
- 按内容选择专业原图、数据图、密集表格和架构图；技术讲解优先提取图本体与必要图例，避免用整页白皮书截图把关键框图挤小，按实际显示尺寸核对标签。文字、表格和适合的数据图优先采用原生可编辑对象。
- PPT常规标题和正文默认微软雅黑，采用浅底、深正文、蓝色系基础；同级或并列文本块默认同等视觉分量，特殊异色或深底反白须有明确语义，普通流程末项不自动突出。用户、品牌和指定模板可覆盖，具体方法见[视觉表达](references/visual-expression.md)。
- 主动选择辨识清楚的蓝、墨绿、紫、柔和粉红、淡黄、灰等克制配色，允许黄褐色；默认不主动使用橙、橙黄或亮黄。全稿只启用有用途的少量颜色并稳定复用，候选色不要求全部使用，原图有效编码保留。
- PPT默认每页写入可流畅讲述的专业口语备注，与页面双向配合并对应最终图文。逐页讲清楚为硬要求，全场时长通常为软目标，不设默认单页秒数；明确硬截止按范围取舍处理，用户可关闭备注。
- 文字强调具体对象、机制、依据和条件，减少空泛导语、夸饰、机械对仗及重复总结；不通过删掉必要细节来“去AI味”。
- PPT按实际误读定位问题，核对整体与部分、符号、索引、单位和数字对应，把决定理解的关系放上页面；跨页更换例子、定义或计算方向时同步图文与备注。十四类诊断沿用已有审阅分类，不强制结论标题、定义标签或全稿词表，见[用语与理解对应](references/ppt-language-clarity.md)。

### 报告排版与分页

- [报告按论证连续排版](references/report-formatting.md#正文连续排版与分页)。短小节可在同页自然接续，复杂技术分析可跨多页。默认不逐节另起、限一页或凑整页。总页数只用于整稿控制，双面章首规则仅用于章级边界。用[文本检查助手](scripts/review_text.py)筛查Word小节分页原因，再看实际文件中的图文与上下页衔接。
- 报告正文默认正常字重，标题使用实际层级样式，避免装饰性「」/『』与不必要的重复加粗；保留原文引述等合理例外，PPT保留帮助理解和扫读的选择性重点。
- 报告严禁使用方框或全角空格占位。编号与题名之间或标题后需要留空时只用半角空格或Tab。`review_text.py`的`report_spacing`单列异常分隔，含Word自动编号定义。详见[编号与目录](references/report-formatting.md#编号与目录)。
- 新建Word报告默认使用[空白底稿](assets/word-report-base.docx)，采用A4单栏、黑体章节标题、宋体小四正文、Times New Roman西文、黑色文字，正文首行缩进两字符、1.5倍行距。底稿提供四级编号、题注、三线表和奇偶页样式。按[报告格式](references/report-formatting.md)填写页眉并设置分节。每幅图、每张表默认只写一条与正文主语言一致的题注。可用项目模板或指定格式覆盖，PPT单独排版。

没有另行约定时，页数、字数和图片数量没有固定配额。报告核对连续论证和阅读效果，PPT核对单页密度和讲述顺序。

## 获取源码

有Git时，在准备存放源码的位置执行：

```bash
git clone https://github.com/amunlau/research-to-report-and-briefing.git
cd research-to-report-and-briefing
```

也可在仓库页面选择 **Code → Download ZIP**，解压后找到直接包含 `SKILL.md` 的目录。GitHub源码包可能使用 `research-to-report-and-briefing-main` 等目录名；无论手动复制还是使用安装助手，都先将这一层改名为 `research-to-report-and-briefing`，不要多套一层同名文件夹。

克隆或下载得到对应分支当时的内容；以其中 `SKILL.md` 的版本及Git提交为准，不能仅凭下载文件名判断版本。

## 安装

根目录的本节是安装说明的维护位置。按宿主查看简明入口：[Codex](docs/setup-codex.md)、[Claude Code](docs/setup-claude-code.md)。

### 方式一：复制目录

从干净源码复制完整技能目录，省略 `.git` 和缓存，保留全部配套资源；不要只复制 `SKILL.md`。选择一个适用位置：

| 使用范围 | Codex | Claude Code |
| --- | --- | --- |
| 当前用户 | `~/.agents/skills/research-to-report-and-briefing/` | `~/.claude/skills/research-to-report-and-briefing/` |
| 仅指定项目 | `<项目>/.agents/skills/research-to-report-and-briefing/` | `<项目>/.claude/skills/research-to-report-and-briefing/` |

`~` 表示运行宿主的用户主目录。Windows、Linux和WSL分别使用其宿主能读取的位置；自定义安装、旧版本或受组织管理的环境以实际发现路径为准。最终结构应为 `skills/research-to-report-and-briefing/SKILL.md`。

同一个宿主通常只需选择一个作用域，避免同名副本混淆；两种宿主可以分别安装同一份源码。手动复制不要求额外安装Python。

### 方式二：使用安装助手

已有Python 3.9+ 时，进入包含 `SKILL.md` 的源码目录，选择实际需要的宿主执行。

Windows PowerShell：

```powershell
py -3 scripts/setup_skill.py check
py -3 scripts/setup_skill.py install --host codex
# 安装给 Claude Code 时，将 codex 改为 claude。
```

Linux shell：

```bash
python3 scripts/setup_skill.py check
python3 scripts/setup_skill.py install --host codex
# 安装给 Claude Code 时，将 codex 改为 claude。
```

若实际命令是 `python` 或解释器绝对路径，用它替换命令开头。安装到已存在的指定项目时追加 `--scope project --project "实际项目路径"`；源码目录与安装目标不能互相包含。

使用已确认的其他技能父目录时，改用 `install --skills-dir "实际技能父目录"`，不要同时提供 `--host/--scope/--project`。助手在父目录下创建同名技能目录；检查和安装前，源码目录名称须为 `research-to-report-and-briefing`，与 `SKILL.md` 中的名称一致。

助手检查必需资源、内部文档引用、Word底稿的ZIP完整性、关键部件和四级标题分隔，不下载依赖、不修改宿主配置，也不安装PPT引擎。相同内容重复安装不改写；已有目标内容不同时拒绝覆盖。`check` 的环境概况只是候选发现，不能证明宿主已经加载或PPT可以渲染。

请从干净源码安装。研究项目、虚拟环境、生成成果及凭据放在仓库外；`.gitignore` 只控制Git跟踪，不决定安装助手的复制范围。

### 确认加载与升级

安装后在宿主的技能列表中确认实际路径；未出现时刷新或重新启动会话。Claude Code可使用 `/reload-skills`；Codex可检查技能选择器，必要时重启。本地安装不会自动同步到云端会话或另一台机器。

更新已安装副本时，先将旧目录移到技能搜索范围之外备份，使原目标目录不存在，再安装新源码。即使版本号相同，也按文件内容识别差异；不要把“下载了新源码”当作“宿主已加载新副本”。

继续已有研究项目时，保留原稿、稳定ID、台账与快照。项目配置继续使用`research-briefing/2`，旧`skill_version`记录配置来源，无需批量改号。当前助手新建或显式迁移旧版配置时记录`4.2.0`，正常更新已有`/2`配置保留其原始来源版本。按当前任务补充所需记录，详情见[项目升级说明](references/release-history.md)。

## 开始使用

以下内容输入宿主的**对话框**，不是终端命令。主题、材料位置和交付目标通常足够开始；已有受众、时长、模板和来源限制会被沿用。

Codex示例：

```text
$research-to-report-and-briefing
根据工作目录中的材料，制作一份面向技术评审的 PPT。
说明关键机制、证据和方案取舍，保留专业图表及完整演讲备注。
```

Claude Code示例：

```text
/research-to-report-and-briefing
从零调研指定技术方向，核对原始来源后制作 PPT，附逐页演讲备注。
受众为有相关基础的工程师，重点比较机制、性能条件和限制。
```

也可直接说“请使用`research-to-report-and-briefing`完成……”。自动匹配由宿主决定；明确调用便于确认使用的是哪份技能。

## 依赖与能力边界

| 工作 | 必要能力 |
| --- | --- |
| 读取技能、组织研究与写作 | 支持技能的宿主及资料读取能力 |
| 运行本包六个命令行助手 | Python 3.9+，仅标准库 |
| 从零联网调研 | 宿主可用的检索和来源阅读工具 |
| 录音、录屏与试讲 | 按任务确认音轨、画面、转写及时间定位的实际可用范围 |
| 制作PPTX | 可用制作引擎；优先已安装的 `ppt-master` 及其依赖，也可采用满足任务要求的替代能力 |
| 核对最终版面 | 能处理最终PPTX的渲染器、实际字体及查看能力 |

本仓库提供流程、参考说明、内容契约和检查助手，没有内置PPT Master、Office、LibreOffice、字体或搜索服务。制作前核对实际引擎和版本。[遇到阻碍时](references/execution-and-integration.md#遇到阻碍时)，能保持格式和编辑性的可换工具继续。需要改交网页或图片时，先交付其余能独立完成的成果，取得同意后再制作替代品。

按成果检查所需字体：PPT默认微软雅黑，Word报告默认宋体、黑体与Times New Roman。字体缺失时按项目约定处理，记录实际替代与未满足项，随后重新检查版面；严格指定字体或模板时不能静默替换。原生编辑性、完整备注及证据要求不会因换平台而自动降低。

Windows与Linux共用源文件；跨平台设计不等于所有系统与宿主组合均已实测，不同渲染器也可能产生差异。结构扫描不能证明事实正确、真实版面通过或演讲效果良好。已完成与未完成的验证分别列在[验证范围](docs/validation.md)。

## 目录导航

| 位置 | 内容 |
| --- | --- |
| [SKILL.md](SKILL.md) | 共享入口与按阶段加载流程 |
| [AGENTS.md](AGENTS.md) | 维护本仓库源码的指令，适用范围见 [Codex说明](docs/setup-codex.md#5-维护这份技能源码) |
| [references/](references/) | 研究、写作、图表、PPT制作、项目记忆与适配说明 |
| [assets/](assets/) | Word空白底稿、JSON契约、视觉与偏好配置、项目记忆模板、时间账及验收示例 |
| [scripts/](scripts/) | 安装、项目记忆、内容和讲述路线检查、中文措辞与数字、混排、Word分页、PPTX清单、视觉审查及有限修复 |
| [agents/openai.yaml](agents/openai.yaml) | 可选的Codex界面信息，核心流程不依赖它 |
| [docs/](docs/) | 宿主安装入口与验证范围 |
| [tests/](tests/) | 随仓库提供的回归检查；具体覆盖范围见验证说明 |

进一步阅读：[PPT制作](references/ppt-production.md)、[环境适配](references/portability.md)、[写作与编辑](references/writing-and-editing.md)、[贡献与维护](CONTRIBUTING.md)。

## 维护与检查

在包含 `SKILL.md` 的源码目录执行以下命令；将 `python` 换成实际的Python 3.9+ 命令，例如Windows的 `py -3` 或Linux的 `python3`。

```text
python -B scripts/setup_skill.py check
python -B -m unittest discover -s tests -p "test_*.py"
git diff --check
git diff --cached --check
```

回归使用本地隔离夹具，无需安装PPT制作引擎；实际覆盖范围和未验证部分见[验证说明](docs/validation.md)，贡献约定见[CONTRIBUTING](CONTRIBUTING.md)。测试通过不能代替研究内容审阅或最终PPT渲染。

本仓库的Git根目录就是包含 `SKILL.md` 的目录，外层研究工作区及其中的材料不属于技能包。提交前同时核对暂存区、未暂存修改和新增文件，方法见[提交前复核](CONTRIBUTING.md#提交前复核)。仅检查工作区文件不能证明提交内容完整。

## 来源与许可

本技能沿用原仓库的研究与写作体系，并参考公开研究、制片和排版方法；方法来源见[执行与集成](references/execution-and-integration.md)及[排版测量](references/layout-engineering.md)。参考外部方法不意味着其引擎、代码、模板或素材已随本仓库分发。

本仓库以 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/deed.zh)（署名-非商业性使用）授权，完整条款见 [LICENSE](LICENSE)。允许非商业使用、修改与再分发；**禁止商用**；**分发或二次开发（含改编、衍生作品）对外提供时，须署名并引用本源仓库** [amunlau/research-to-report-and-briefing](https://github.com/amunlau/research-to-report-and-briefing)。外部工具与引用材料仍遵循各自许可。商业使用请联系仓库维护者另行授权。

格式依据 [Agent Skills规范](https://agentskills.io/specification)。[Codex技能文档](https://learn.chatgpt.com/docs/build-skills)核对于2026-12-17，[Claude Code技能文档](https://code.claude.com/docs/en/skills)核对于2026-10-21。宿主规则变化时以实际版本为准。无需把本包复制到 `AGENTS.md` 或 `CLAUDE.md`，也无需先制作插件才能在本地使用。
