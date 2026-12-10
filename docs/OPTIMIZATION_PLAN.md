# paper-to-skill 修复计划 v3（对抗性审查后 · 最小范围）

> 依据：v2 计划 + 3 个独立对抗审查（目标对齐 / 最小实现 / 事实核验）+ 官方文档与实测复核。
> 原则：只修「不修就会让 PDF→技能 这条主链错误或不可用」的问题；质量改进只保留低成本的；不为本次 Windows/DSH 环境引入新组件；不偏离项目原定目标。

---

## 1. 审查结论：v2 中被否决/收敛的内容

| v2 任务 | 审查结论 | 处理 |
|---|---|---|
| P0-3 `install_skill.py` 安装器 | 完整 `git clone` 仓库实测开箱可用（`scripts/extract.py` 自带 `sys.path` 回退）；`~/.agents` 副本是**手工裁剪的旧版**，不是安装路径缺陷 | **删除**，改为 README 一条排障说明 |
| P0-4 Windows CI | 现有 smoke 是纯 ASCII；Windows runner 无 GBK 环境，复现不了 P0-1；单测断言 `encoding` 更有效 | **降为可选**（最多一个 Windows pytest job） |
| P0-5 平台矩阵 / `dsh` lens / PS5.1 规范 | 官方文档确认 `allowed-tools` 只是"预授权"，未列工具仍可调用；且本机其实**有 Git Bash**（`D:\Git\Git\bin\bash.exe`，不在 PATH）；"无 Git Bash 被阻断"前提不成立 | **收敛为 README 一段平台/命令说明** |
| P1-1 `find_python.py` | workflow 已有解释器探测；`--check` 里加 2–3 行版本信息即可 | **删除**，并入 `--check` |
| P1-3 非交互 `--yes` | BLOCKING 确认是技能质量门，不是缺陷 | **删除** |
| P1-5 tmp+rename 原子写入 | 增加 Windows 失败模式；SKILL.md 最后写即可 | **降为 workflow 一句话** |
| P1-6 paper-fetch 联动 | 直接越界：SKILL.md 已说明 PDF→技能，`paper-fetch` 用于单次阅读；输入应是 PDF | **删除** |
| P1-7 独立跨 shell 命令表 | 只剩 Step 2.6 等 2 处需要改 | **删除**，直接改那两处 |
| P2-5 多语言真实论文回归 | 检测与测试已有，成本大 | **延后** |
| P3-2/3/4 CLI JSON / 批处理缓存 / DSH bundle | 与主链无关；folder batch 已有 | **删除** |

---

## 2. 事实修正（审查发现）

1. **"静默回退"措辞不精确**：`subprocess.run(text=True)` 在 cp936 下返回 `rc=0, stdout=None`（解码线程抛 `UnicodeDecodeError`），`extract_with_pdftotext` 因 `stdout is None` 判定"不可用"回退 pypdf；stderr 有线程 traceback，但用户侧无明确警告。修复仍是加 `encoding="utf-8", errors="replace"`。
2. **完整 git clone 安装本来可用**：README 的 clone 安装无缺陷；缺包的是手工裁剪的 `~/.agents` 副本。
3. **本机有 Git Bash**：`D:\Git\Git\bin\bash.exe` 存在（MSYS），只是不在 PATH；`python3` 是 WindowsApps 桩（exit 9009）；DSH 的 `pwsh` 工具进程实为 `powershell.exe` 5.1。此前"无 Git Bash"的说法错误。
4. **`allowed-tools` 语义**：Claude Code 官方文档明确它是"临时预授权"，不是排他限制；DSH 忽略该字段。无需为 Windows 删除/改写 `allowed-tools`。
5. **Token 口径**：18,477 是 `words/0.75` 口径；cl100k 口径约 24,288；"10 文件"应为 11 个文件；"cheatsheet 首版 1437" 缺少可复查证据。
6. **README 8K 宣称已过时**：与自身 workflow 预算（≈15.5–29.5K）矛盾，属文档口径问题，不是代码 bug。
7. **PyPI 包不存在**：`https://pypi.org/pypi/paper-to-skill/json` 返回 404，README 的 `pip install paper-to-skill` 当前不可用。

---

## 3. 最终修复计划（约 2–3 人日）

### 第一批：P0（约 1–1.5 人日，修完主链即正确）

| # | 任务 | 改动 | 验收 |
|---|---|---|---|
| 1 | **抽取编码修复** | `paper_to_skill/parsers/pdf.py`：`extract_with_pdftotext()` 与 `count_pages()` 的 `subprocess.run` 增加 `encoding="utf-8", errors="replace"`；解码异常打印明确警告 | 新增测试 mock `subprocess.run` 断言 kwargs、并解码含 0x97 的 UTF-8 样例；本机手动跑测试 PDF，metadata 为 `pdftotext` |
| 2 | **章节识别回退** | `paper_to_skill/resolver.py`：加入**一级编号标题**回退（`^\s*(\d{1,2})\.?\s+([A-ZÀ-Þ][^.\n]{1,60})$` + 连接词白名单/长度守卫，避免误伤），与关键词结果合并；metadata 输出完整标题列表（含行号），供 workflow Step 3 与成本估算使用 | Attention PDF：主章节标题命中 1–7 + Abstract/References；`3 Experiments show...`、`1 This is item...` 不命中；原 52 测试全绿；新增 4 用例 |
| 3 | **文档口径修正** | README/README_zh：15 页论文改为"抽取 ≈8K tokens；生成技能 ≈15–20K tokens（按需加载）"；标注"如未发布 PyPI，请用源码安装"；安装说明强调"克隆完整仓库，不要只复制 SKILL.md/references/scripts" | 文档与实测/预算表一致；不再宣称不存在的 PyPI 安装 |
| 4 | **跨 shell 收尾** | `references/workflow.md` Step 2.6 的 `wc/grep/sed` 改为宿主工具/等价命令（read、grep、Select-String、Get-Content）；Step 6 补 pwsh 版本；Step 9 注明"最后写 SKILL.md"（降低 DSH 半成品暴露） | workflow 中不再有"Windows 无等价物"的 POSIX-only 命令 |
| 5 | **删除过时成本信息** | workflow Step 2.5 删除 Claude Sonnet/Haiku 固定价格，改为 token 数估算（价格可选/不写死） | 文档不再出现与 DSH/模型无关的价格 |

### 第二批：P1（约 1 人日，低成本质量项）

| # | 任务 | 改动 | 验收 |
|---|---|---|---|
| 6 | `--check` 增加解释器信息 | `check` 输出当前 `sys.executable` 与版本，提示 `>=3.9` 要求 | 本机 `python`=3.8 时给出明确升级提示 |
| 7 | 生成技能结构校验（轻量） | 已有原型 `validate_generated.py` 简化为脚本：必需文件、frontmatter、章节标题、链接、token 预算；**不接 CI golden** | 对本次 `vaswani-attention` 0 error；残缺样例报错 |
| 8 | 生成模板/派生标注 | workflow Step 7/8：固定标题、逐文件预算、`(paper)`/`(derived)` 标注、SKILL.md 最后写 | 下一轮转换人工修复 ≤2 处 |
| 9 | Windows CI（可选） | `ci.yml` 增加单版本 windows-latest pytest（不装 poppler、不做 GBK 断言） | 主分支可选开启；失败不阻塞主流程 |
| 10 | 平台说明（文档） | README 一段：Windows 可用 Git Bash（Claude Code Bash 工具）或 PowerShell（DSH / 无 Git Bash 场景）；给出两种命令入口；`allowed-tools` 无需改动 | 文档与官方文档/实测一致 |

### 明确不做（附原因）

| 不做项 | 原因 |
|---|---|
| 四宿主安装器 / find_python.py | 完整 clone 已可用；workflow 已有探测；新增组件维护成本大于收益 |
| 平台矩阵规范 / dsh lens / PS5.1 兼容层 | DSH 忽略 `allowed-tools`，真实工作流只需命令示例；过度设计 |
| paper-fetch 联动 | 输入契约是 PDF，越界 |
| 非交互 `--yes` / 原子目录 / CLI JSON / 批处理缓存 / DSH bundle | 与主链无关或已有替代 |
| 多语言真实论文回归、预算基准工程 | 现有检测+测试已覆盖语言逻辑；先修口径，真实基准延后到有需求 |
| 发 PyPI / 版本 1.0.1 | 若用户确认不发布，改 README 为源码安装；发布单独决定 |

---

## 4. 执行顺序与验证

```
1) 编码修复 + 测试                        ← 先做，立刻可验证 pdftotext 生效
2) 章节识别回退 + 测试 + metadata 标题列表
3) README/workflow 口径与跨 shell 收尾
4) --check 解释器信息 + 生成技能轻量校验 + 模板说明
5) 回归：pytest 全绿；测试 PDF 抽取 metadata=pdftotext；
   DSH 重新安装/重载技能，跑一次生成技能 linter
```

**关键验证命令（Windows / DSH）**

```powershell
# 单元测试
D:\Anaconda\envs\py312\python.exe -m pytest tests/ -q

# 抽取（期望 metadata.extraction_method == "pdftotext"）
$env:PAPER_SKILL_WORKDIR = "$env:TEMP\paper_skill_work"
D:\Anaconda\envs\py312\python.exe scripts\extract.py `
  D:\PycharmProjects\PapertoSkill\.paper-test\attention-is-all-you-need.pdf --mode text --install-missing no

# 生成技能结构校验
D:\Anaconda\envs\py312\python.exe tools\validate_generated_skill.py D:\PycharmProjects\PapertoSkill\.dsh\skills\vaswani-attention
```

---

## 5. 风险与待确认

1. **测试环境**：pytest 依赖的 “pdftotext 可用” 断言在 CI Ubuntu 与 Windows 上默认都不装 poppler；编码修复的测试用 mock 保证跨平台可回归，真实 pdftotext 仅在本机/可选作业验证。
2. **README 口径**：15–20K 目前是本次单篇实测（words/0.75 口径）；若用户更在意"8K 目标"，需要先固定 tokenizer 并测 3–5 篇，再决定是调整文档还是调整生成预算——这属于后续决策，不在本次修复内。
3. **PyPI**：404 已确认；是否发布需要用户提供渠道/凭据，本次只做文档纠正。
4. **Git Bash**：本机已安装但不在 PATH；文档只说明"可用/可选"，不做自动检测。

**已确认**：按本最小计划执行；PyPI 暂不发布（README 改为源码安装）；Windows CI 已启用。

---

## 6. 已有改动与产物

- 仓库改动（本次已提交）：`SKILL.md`、`references/workflow.md`、`README.md`、`README_zh.md`、`CONTRIBUTING.md`、`paper_to_skill/{parsers/pdf,resolver,dependencies}.py`、`tests/`、`tools/validate_generated_skill.py`、`.github/workflows/ci.yml`、`docs/OPTIMIZATION_PLAN.md`。
- 产物：DSH 转换器 `~/.dsh/skills/paper-to-skill`；生成技能 `.dsh/skills/vaswani-attention`；测试 PDF `.paper-test/attention-is-all-you-need.pdf`；校验原型 `.tmp-inspect/validate_generated.py`（正式版为 `tools/validate_generated_skill.py`）。
- 验证状态：pytest 52 passed；生成技能 linter 0 error/0 warning；DSH 热发现与技能加载已验证。

---

## 7. 执行记录（2026-12-09）

用户确认执行后，按最小计划完成：

| 项 | 状态 | 验证 |
|---|---|---|
| P0-1 编码修复（`parsers/pdf.py` 两处 + 测试） | ✅ | 用 DSH 已安装技能抽取测试 PDF：`metadata.extraction_method=pdftotext`（修复前为 pypdf） |
| P0-2 编号章节回退 + metadata 标题列表 | ✅ | 同一 PDF 识别 9 条标题，含 `3 Model Architecture`、`4 Why Self-Attention`、`5 Training` |
| P0-3 文档口径/安装说明 | ✅ | README：PyPI 未发布提示、完整仓库安装提示、15 页≈8K 抽取 vs 15–20K 技能 |
| P0-4 workflow 收尾 | ✅ | Step 2.6 改为宿主工具说明、Step 6 补 pwsh、Step 2.5/5.5 去掉固定美元价格、Step 9 注明 SKILL.md 最后写 |
| P1-6 `--check` 解释器信息 | ✅ | 输出 `Interpreter: Python 3.12.4 (...)`；Python <3.9 时返回非 0 |
| P1-7 生成技能轻量校验器 | ✅ | 新增 `tools/validate_generated_skill.py`；对 `vaswani-attention` 校验 0 error / 1 warning（03 节超预算） |
| P1-9 Windows CI | ✅ 启用 | `ci.yml` 新增 `test-windows`（windows-latest, Python 3.12, pytest） |
| P1-10 平台说明 | ✅ | README/README_zh 增加 shell 支持段落 |

未执行（按计划明确不做）：PyPI 发布、四宿主安装器、`find_python.py`、`dsh` lens、paper-fetch 联动、批处理/缓存、DSH bundle、多语言真实论文回归。

最终验证：
- `pytest tests/ -q` → **64 passed**
- `ruff check --select E9,F ...` → All checks passed
- `tools/validate_skill.py SKILL.md` → Claude lens 0 error；OpenCode lens 1 条预期 WARN
- DSH 已安装技能抽取 → `pdftotext`、9 sections
- 生成技能校验器 → 0 error / 1 warning（历史产物 03 节 3,534 tokens 超 3,000 软预算）
- GitHub Actions：Windows 及 Python 3.10–3.13、smoke、lint、validate 作业通过；Python 3.9
  作业因 `ubuntu-latest` 升级到 Ubuntu 26.04（setup-python 无 3.9 构建）失败，已将该
  矩阵项固定到 `ubuntu-24.04`。

---

## 8. 后续新增：评测骨架（2026-12-09）

在“当前项目缺少技能质量评估标准”的讨论后，按“静态 L0/L1 优先、运行时 L2 后置”实现：

- `evals/`：Attention Is All You Need 的 20 道 golden questions、checklist、
  16 条 trigger prompts、`papers.json`、评测协议与阈值说明；
- `tools/eval_skill.py`：`--validate-datasets` 数据集校验；`--static` 静态评测
  （validator、章节覆盖率、golden 问题术语覆盖、checklist、词法触发代理、token 负载），
  支持 `--json` / `--out` / `--strict`；
- `tools/validate_generated_skill.py`：新增 `--metadata`，按
  `metadata.section_headings` 计算章节覆盖率（目标 ≥90%）；
- CI：新增 `eval-static` 作业（数据集校验 + 评测工具测试）；
- 文档：README/README_zh 增加 Evaluation 段与项目结构条目；CONTRIBUTING 增加评测命令；
- 实测（示例 `vaswani-attention` + Attention metadata）：section coverage 7/7、
  artifact 100%、required terms 12/12、trigger proxy F1 0.88、per-query load
  ≈3,754 tokens；唯一 warning 为历史 03 节超预算；
- 尚未实现（按计划后置）：L3 DSH 运行时遥测。新增测试后完整测试数：**70 passed**。
- **L2 运行时评测已实现并完成五篇论文 × 5 次重复基线**（2026-12-10，
  `deepseek-flash` executor + 同模型 judge，20 题/篇；数值为 mean [95% CI]，n=5）：
  - Attention：no-context 0.65 / full-text 0.98 / skill 1.00；
    skill vs no-context **+35pp [27, 43]**，vs full-text +2pp [−1, 5]；token 比 0.59。
  - TinyLlama：0.21 / 0.89 / 0.99；**+78pp [72, 84]** / **+10pp [6, 14]**；token 比 0.66。
  - LoRA：0.10 / 0.89 / 0.89；**+79pp [70, 88]** / 0.0pp [−10, 10]；token 比 0.28。
  - The New Calculator?（定性）：0.00 / 0.75 / 0.87；**+87pp [81, 93]** /
    **+12pp [1, 23]**；token 比 0.29。
  - 人体姿态估计（中文）：0.00 / 0.77 / 0.92；**+92pp [85, 99]** /
    **+15pp [6, 25]**；token 比 0.36。
  - 结论：技能相对无上下文显著更准；相对全文“不劣于、通常更省”，TinyLlama、定性论文、
    中文论文显著，Attention/LoRA 无显著差异。中文全文在修正抽取后提升到 0.77，
    但技能仍以 +15pp 显著领先且上下文成本更低。
  - **CJK 支持修复（2026-12-10）**：`estimate_tokens` 改为 CJK 字符按 ~1 token/字
    计数；检测到显著 CJK 内容时自动改用 `pdftotext -raw` 阅读顺序（`-layout` 会
    交错中文双栏）；标题检测支持 `0  引   言` 这类空格标题并补充“实验/结语”；
    过滤表格/图标题下的裸标签行（“方法”“methods”）；`metadata.json` 改为 UTF-8
    写出。回归：中文 PDF 现在精确识别 0–4 共 5 个顶层章节，静态 section coverage
    5/5；英文 Attention 抽取保持 9 个章节不变。
  - **效率指标口径调整（2026-12-10）**：新增 `static query-load ratio`
    =（SKILL.md + 中位章节）/ 论文 estimated_tokens，`eval_skill.py --static` 输出
    `tokens.query_load_ratio` 并在 >0.5 时告警；运行时新增
    `skill_vs_full_text_prompt_token_ratio` 与 `avg_prompt_tokens`。五篇上下文负载比
    （静态/运行时 prompt）：Attention 0.46/0.58、TinyLlama 0.66/0.65、LoRA
    0.24/0.26、New Calculator? 0.17/0.28、中文 0.31/0.34；总 token 比 0.59/0.66/
    0.28/0.29/0.36。静态上下文 ≤0.5 的四篇通过；短英文论文的 runtime prompt 比
    仍 >0.5。
  - 独立 judge（`deepseek-v4-pro`，run 1，五篇 reviewed2 报告）：Attention +30pp/0，
    TinyLlama +75pp/+15pp，LoRA +70pp/−5pp，定性 +95pp/+20pp，中文 +94.4pp/+9.4pp
    （相对 no-context / 相对 full-text）；方向与 flash judge 一致，技能远优于无上下文，
    但不保证优于全文（LoRA 单次 −5pp）。残存 judge 解析失败 1–4 条/报告，已记录。
  - **100 题数据集审查（2026-12-10）**：第一轮 **85 pass / 15 issues（2 medium +
    13 low）**，第二轮 **95/100 pass / 5 issues（1 medium + 4 low）**；全部 20 项
    问题已修复，受影响的 Attention/TinyLlama/LoRA/定性/中文论文均已重跑并更新基线。
    明细见 `evals/REVIEW.md`、`evals/REVIEW_ROUND2.md`；人工复核包见
    `evals/HUMAN_REVIEW.md`、`evals/human_review.csv`（human sign-off pending）。
  - judge 预算修复（2048 + 4096 重试）；残存失败记录在报告 JSON。
  - 完整测试数：**84 passed**。
