# 维护 research-to-report-and-briefing

本文件只用于维护这份技能源码。执行调研或制作成果时使用 [SKILL.md](SKILL.md)，按任务读取其中的参考。安装目录中的同名文件不为使用者的研究项目设定规则。

## 修改范围与文件分工

- 以当前 Git 工作树为准。核对已有改动和实际调用路径，同名安装副本可能与开发稿版本号相同、内容不同。试用开发稿时明确指向本目录的入口。
- 选择条件与通用要求放在入口，详细判据放在对应参考。改默认行为时核对相关示例、项目记忆、交付检查和 [界面提示](agents/openai.yaml)。只改文案时保留项目数据格式、已有事实 ID 和历史验证结果。
- 安装流程与版本维护见 [贡献约定](CONTRIBUTING.md)。安装助手会复制未跟踪的普通文件，临时项目、调研资料、测试输出和备份放到包外。开发修改不自动同步到宿主。

## 修改后的验证方法

- 修改决策规则时，用有代表性的请求验证实际答案，先做任务再看预期。选用[任务边界](tests/skill-routing/inputs.json)、[中文篇章](tests/writing-coherence/README.md)、[中文术语和数字](tests/chinese-writing/README.md)、[页稿配合](tests/speaker-notes/README.md)、[技术表达](tests/ppt-language-clarity/README.md)或[听众走读](tests/audience-walkthrough/inputs.json)中相关案例，同时检查应保持不变的行为。
- 在本目录用 Python 3.9+ 运行 `python -B scripts/setup_skill.py check`。脚本只用标准库。改助手时先复现问题，再用隔离夹具跑受影响的测试。跨助手或交付前运行 `python -B -m unittest discover -s tests -p "test_*.py"`。
- 核对 `git diff --check` 和 `git status --short`，包括新文件。按[验证范围](docs/validation.md)分别说明实际检查的内容。脚本通过只能证明覆盖的行为，真实渲染、试讲或宿主加载另需相应证据。
