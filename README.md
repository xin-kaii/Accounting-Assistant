# 个人记账与消费分析 AI 助手

> 2026 GDUF 人工智能工作室二轮考核 · 方向一 · 选题 A · 4 人 · Python · 15 天

**一句话**：用人话记账、拍照记账、用一句话查账，超预算了提醒你。

一个把「记账 / 看账 / 查账 / 管预算」串起来的单机应用。打一句话或传一张小票/支付截图，
AI 解析成结构化账单，**用户确认后才入库**；统计页按类别和月份出饼图与趋势；预算页给类别
设月度上限、超支变红；还能用一句话问账，**金额一律由 SQL 算，模型只负责理解问题**。

### 界面速览

**① 记账：打一句话，AI 填好，人确认后才入库**

![记账页](assets/记账确认卡片.png)

**② 账单：按天分组、四维筛选（时间 / 类别 / 收支 / 来源），改一笔删一笔都在这**

![账单列表](assets/账单列表.png)

**③ 统计：分类占比 + 月度趋势，数字与账单页同条件合计一致**

![统计](assets/统计.png)

**④ 预算：给类别设月度上限，超支变红并写明超了多少**

![预算超支](assets/预算超支红条.png)

**⑤ 问账：一句话查账，回复里的金额全部来自 SQL，模型不生成数字**

![问账问答](assets/问账问答.png)

---

## 一、快速开始

两种方式任选其一：**方式一不用装 Python，方式二不用装 Docker**，跑起来是同一个应用、同一套 120 笔示例数据。

### 方式一：Docker（一条命令）

```bash
docker compose up -d --build
```

构建完用浏览器打开 <http://localhost:8501>（容器不会自动弹浏览器）。
首次启动自动灌 120 笔示例账单，打开就能看到统计和预算，**不用自己造数据**。

| 项 | 值 | 说明 |
|---|---|---|
| 端口 | `8501:8501` | 改宿主机端口改 `docker-compose.yml` 的 `ports` |
| 数据卷 | `./data:/app/data` | 账单落在这个目录，容器删了数据还在 |
| 环境变量 | `.env`（**可选**） | 缺省时应用照样启动：文本模型退回离线规则，图片识别不可用 |
| 健康检查 | `/_stcore/health` | `docker compose ps` 看到 `healthy` 就是起来了 |

**常用命令**：

```bash
docker compose ps               # 看状态（Up / healthy）
docker compose logs -f          # 跟随日志；Ctrl+C 只退出日志，不会停容器
docker compose stop             # 停止容器（容器还在，下次 start 秒起）
docker compose start            # 把停掉的容器再起来
docker compose down             # 停止并删除容器（data/ 里的账单和镜像都不受影响）
docker compose up -d --build    # 改完代码重新构建并启动
```

> 说明：**镜像是磁盘上的文件，不能「停止」；能停止的是容器**。
> 日常演示用 `stop` 就够；想彻底清掉容器用 `down`（`down -v` 也一样，本项目用的是
> 宿主机目录挂载，账单不会丢）。

> Compose 低于 v2.24 时，`env_file` 的 `required: false` 会报
> `additional property required is not allowed`：把那段改回 `env_file: [.env]`，
> 并先 `copy .env.example .env`。

### 方式二：本地 Python

> 需要 **Python 3.12 或 3.13（64 位）**，**不要用 3.14**——numpy 等库的二进制扩展按解释器
> 版本编译，装错会出现「`pip show` 说已安装、一导入却报 `No module named 'numpy._core...'`」。
> 目录下已有 `.venv` 先删掉再建，别原地覆盖。

```powershell
Remove-Item -Recurse -Force .venv
python -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.lock.txt
copy .env.example .env
& ".\.venv\Scripts\python.exe" scripts/generate_sample_data.py --anchor 2026-12-02 --import
run.bat
```

```bash
# macOS / Linux
rm -rf .venv && python -m venv .venv
./.venv/bin/python -m pip install -r requirements.lock.txt
cp .env.example .env
./.venv/bin/python scripts/generate_sample_data.py --anchor 2026-12-02 --import
bash run.sh
```

浏览器打开 <http://localhost:8501>。四条容易踩的：

| 注意 | 原因 |
|---|---|
| 用 `requirements.lock.txt`，不用 `requirements.txt` | 前者是 59 个包的完整快照，装出来和我们验证过的环境一致；后者只有 9 个直接依赖，间接依赖会随上游漂版本 |
| 命令里显式写解释器路径 | `run.bat` 用的是 `.venv`；终端若还激活着 Conda / PyCharm 的环境，`pip install` 会装到别处，启动就报缺库 |
| `--anchor 2026-12-02` 别省 | 生成器默认拿「今天」当锚点，日期金额都会漂，还会把仓库里的 `sample_transactions.csv` 改成另一套数据 |
| 没有 Key 也能跑 | 文字记账走离线规则，账单 / 统计 / 预算 / 示例数据全部正常；只有小票识别会提示先配 `VLM_API_KEY` |

> 数据库无需手动初始化：应用启动时自动建表（建表语句全是 `IF NOT EXISTS`）。
> 要重置就删掉 `data/app.db` 再启动。
>
> 灌数据是**只增不删**：库里如果还留着旧版本生成的行，脚本会列出来并提示重置
> （它不会自己删——多出来的那笔是真数据，不能替你决定）。
---

## 二、四项功能（4 / 4 全部打通）

考核要求「至少打通 3 项」。

| # | 功能 | 怎么做的 | 怎么验证 |
|---|---|---|---|
| ① | 自然语言记账 + 小票/截图识别 | `parse_record()` 走真模型、失败退离线规则；图片交给视觉模型；解析结果进确认卡片，每项可改，置信度 < 0.6 或字段缺失时必须勾选「我已逐项核对」才能存 | 记账页输入「午饭 25，和同事 AA」→ 改金额 → 保存 → 账单页可见；或上传 `samples/receipts/sample_01_shaxian.png` |
| ② | 消费自动分类与统计 | 10 个固定分类（`app/constants.py`）；`get_stats()` 出分类占比、笔数、单笔最高、月度趋势 | 统计页看饼图与折线，数字与账单页同条件合计一致 |
| ③ | 自然语言查账 | `parse_query()` 解析时间 + 类别 + 指标，再交给 SQL 统计；**模型只出查询条件，金额一律由 SQL 算** | 问账页点三个示例问题；`pytest tests/test_query_parser.py` |
| ④ | 预算设定与超支提醒 | `set_budget()` 按类别或总额设上限；三档 < 70% 绿 / 70–100% 黄 / > 100% 红（刚好 100% 算黄灯，不算超支） | 设 800 元餐饮预算、录 920 元餐饮 → 预算页进度条变红并提示超支 |

**加分项**：月度对比 `compare_months()` ✅｜图表可视化 ✅｜越界请求拒答 ✅｜薄 REST 接口 ✅（12 个端点，主链路不依赖）｜修正记录「越记越准」✅（改卡片自动记录 → 解析时当 few-shot 例子喂回去）

**越界拒答怎么做的**：查账意图门禁 `QUERY_INTENT_RE` 是**离线与真模型共用的唯一口径**，
真模型返回后再过一道事后校验。「帮我找个贷款口子」「今天天气怎么样」这类不含查账意图的
问法，两条路径都拒答，不会被硬凑成统计数据。

**一键复验**：

```bash
& ".\.venv\Scripts\python.exe" scripts/check_e2e.py    # 13 项：输入 → 解析 → 确认 → 入库 → 账单可见
& ".\.venv\Scripts\python.exe" -m pytest               # 291 个用例，全离线（临时库、不调模型、不花钱）
```

---

## 三、技术栈与架构

| 层 | 用什么 | 为什么 |
|---|---|---|
| 界面 | Streamlit 1.67 | 纯 Python；零基础团队 15 天内做出可点界面的唯一方案 |
| 文本理解 | OpenAI 兼容接口（默认 DeepSeek） | 配了 Key 走真模型，没配 / 断网 / 额度用完自动退离线规则 |
| 图片识别 | 智谱 glm-4v-flash | 中文小票版式乱、字迹杂，传统 OCR 抽字段撑不住演示（见 [`docs/04`](docs/04-未完成与取舍.md)） |
| 数据 | SQLite 单文件 + 手写 SQL | 无 ORM；评审 clone 下来零配置就能跑，不用装数据库服务 |
| 容器 | Docker（python:3.13-slim） | 非 root、带健康检查、数据卷持久化；一条 `docker compose up -d --build` 跑起来 |

**一次记账，数据怎么流**：

```
「午饭 25」
  → page_record（Streamlit 页面）
  → parse_record()（真模型，失败退规则）→ 9 个字段的 record（金额单位：元）
  → 确认卡片：用户可改，点「确认记账」才继续
  → add_transaction()（校验 → to_cents() → INSERT）
  → SQLite（amount 存「分」）→ 查询时 to_yuan() 转回元
  → 账单页 / 统计页 / 预算页显示
```

**为什么不做前后端分离**：页面同进程直接调 service 函数，一个人就能端到端跑通，
这是三个人能并行开发的前提。REST 层（`app/api.py`，12 个端点）只是加分项，主链路不依赖。

---

## 四、目录结构

```
accounting-assistant/
├── app/
│   ├── api.py            薄 REST 接口（12 个端点）
│   ├── config.py         配置（从 .env 读）
│   ├── constants.py      10 个分类、告警阈值
│   ├── money.py          金额换算（元 ↔ 分）
│   ├── db/               建表 SQL、数据库连接
│   ├── services/         账单存取、统计、预算判断
│   ├── llm/              模型调用、prompt、解析、离线兜底
│   ├── ocr/              小票 / 截图识别
│   └── ui/               5 个页面 + main.py 入口
├── scripts/              5 个工具：示例数据生成、模型连通性检查、端到端自检、
│                         小票测试图生成、启动等端口
├── tests/                单元测试（按模块分文件）
├── docs/                 01-08，见文末索引
├── data/                 运行时数据库（不提交）
├── assets/               README 用图
├── samples/receipts/     测试用小票图片
├── Dockerfile / docker-compose.yml
├── run.bat / run.sh      本地一键启动
└── requirements.lock.txt 完整依赖快照（59 个包）
```

| 模块 | 维护人 | 说明 |
|---|---|---|
| `app/db/` `app/services/` `app/api.py` `Dockerfile` | A | 建表、账单增删改查、统计、预算、薄 REST、容器化 |
| `page_stats.py` `page_budget.py` | A | 统计页、预算页（调自己写的 service） |
| `app/llm/` `page_chat.py` | B | 模型调用、3 个 prompt、3 个解析函数、离线兜底 |
| `app/ocr/` `page_record.py` `page_bills.py` `scripts/` | C | 小票 / 截图识别、记账页、账单页、示例数据 |

---

## 五、数据设计要点（答辩必问）

三张表：`transactions`（账单）、`budgets`（月度上限）、`corrections`（用户修正记录）。
字段注释见 [`app/db/schema.sql`](app/db/schema.sql)。

1. **金额存「分」，不存浮点**。浮点累加会出 `0.1 + 0.2 = 0.30000000000000004`，
   统计 120 笔后 `799.9999` 会把「刚好花完 800 元」误判成没超支。边界用元、存储用分，
   换算只走 [`app/money.py`](app/money.py) 的 `to_cents()` / `to_yuan()`。
2. **两个时间字段**。`occurred_at` 是钱什么时候花的，`created_at` 是什么时候入库；
   用户今天补记昨天的账时两者不同，**统计一律按 `occurred_at`**。
3. **预算表用 `''` 表示总预算，不用 NULL**。SQLite 里 `NULL != NULL`，
   `UNIQUE(month, category)` 拦不住重复插入（见 [`docs/03`](docs/03-问题与解决.md) 问题 3）。
4. **统计口径统一**。账单页与统计页共用
   `direction = 'expense' AND occurred_at >= ? AND occurred_at <= ?`（结束日包含当天）；
   预算页按 `substr(occurred_at, 1, 7) = 月份` 匹配。三者数字能互相对上。

---

## 六、已知问题与未完成

| 问题 | 影响 | 为什么不修 |
|---|---|---|
| 离线规则只认阿拉伯数字金额 | 「星巴克花了三十多」抓不到金额（`amount=None`），页面追问让用户手填 | 真模型路径能处理；离线只覆盖「数字 + 关键词」句式，够演示 |
| 相对时间不认，会静默落到今天 | 「上周五吃饭50」「三个月前买鞋300」**金额对、日期错成今天**，不报错也不提示 | 要处理中文星期 /「N 个月前」/ 节假日，性价比低；日期在确认卡片上可直接改 |
| 一张小票多笔明细只记总额 | 不拆单，用户要自己按总额记 | 拆单要处理明细行、折扣分摊 |
| 查账问法覆盖有限 | 太口语的问题会提示「没听懂，换个说法」 | `parse_query` 走真模型、失败退离线规则（覆盖四类指标） |
| 短数字日期歧义 | 「1-2人餐199」被当成 1 月 2 日（日期错，金额 199 不受影响） | 离线规则难以区分「1-2 人」与「1-2 日」，加量词黑名单易引入新误判 |
| 界面样式未打磨 | 窄窗口会挤，没有统一配色 | 优先保证四项功能可演示 |
| 无多用户 | 单机 SQLite，不做登录与账号隔离 | 题目不要求，明确不做 |

**未完成**：

- **多轮追问与澄清**：信息不全时只做单轮追问，不做多轮对话（11/22 主动砍掉）
- **50 条评测集**：只有 291 个单元测试保证行为正确，没有端到端的准确率数字
- **修正记录的边界**：功能已通（改卡片自动记录 → 解析时当 few-shot 喂回 prompt），
  但只取**最近 5 条、不做过期判断**——如果用户改的是旧版本 prompt 下产生的记录，
  塞回去未必适用。答辩时说清「取最近 5 条」即可，不要答成「智能筛选」

取舍与降级方案的完整说明见 [`docs/04`](docs/04-未完成与取舍.md)。

---

## 七、团队分工

| 成员 | 姓名 · GitHub | 负责模块 | 主要交付 |
|---|---|---|---|
| **A** | 辛志楷 · [@xin-kaii](https://github.com/xin-kaii) | 数据层 + 集成与交付 | 建表与账单增删改查、统计、预算判断；薄 REST（12 个端点）；Docker 与自动灌数据；示例数据；README 与 8 份文档统稿；合并与联调 |
| **B** | 曹腾才 · [@XingHai-del](https://github.com/XingHai-del) | AI 层 | 3 个 prompt、3 个解析函数（记账 / 查账 / 分类）；离线规则兜底（`mock_llm.py`）；查账意图门禁与越界拒答；对话页 |
| **C** | 陈宇 · [@chenyu-code-dev](https://github.com/chenyu-code-dev) | 识别与界面 | 小票 / 截图识别（视觉模型 + 字段清洗）；记账页与确认卡片；账单页改删；示例小票与端到端自检 |
| **D** | 刘桓熹 · [@Mikaall](https://github.com/Mikaall) | 验收视角 | 界面走查（[`docs/07`](docs/07-界面走查.md)）、陌生人复现（[`docs/08`](docs/08-复现记录.md)）、README 校对、界面截图与答辩材料（11/22–11/29 住院，回归后转验收） |

详细的日程安排与任务转移见 [`docs/01-分工与排期.md`](docs/01-分工与排期.md)。

> 每人的提交记录可用 `git log --author=<邮箱> --oneline` 核对（下表为 12/4 在 **main 分支**上的统计）：
>
> | 成员 | git 作者名 | 提交数 |
> |---|---|---|
> | A | `xin-kaii` | 104（含合并、文档统稿与示例数据整理） |
> | B | `XingHai-del` | 10 |
> | C | `yu-chencc`（另有一次提交署名 `chenyu-code-dev`，同一邮箱 `ab18741@qq.com`） | 15 |
> | D | `Mikaall` | 5（11/30 回归后转验收视角） |
>
> **关于 PR**：只有 C 的页面部分走了 GitHub PR 流程（`#1`）；A/B 的部分是 A 按计划每天在本地
> `merge` 后 push 到 `main`，所以 PR 列表里看起来只有 C——**不代表只有 C 提交了代码**。
> 贡献以上面的作者统计、仓库里的提交记录和 [`docs/01`](docs/01-分工与排期.md) 的分工为准。

---

## 八、文档索引

| 文档 | 内容 |
|---|---|
| [`docs/01`](docs/01-分工与排期.md) | 分工、15 天排期、接口与表结构定义 |
| [`docs/02`](docs/02-参考项目.md) | 参考项目与比对 |
| [`docs/03`](docs/03-问题与解决.md) | 开发中遇到的 16 个问题与解决方式 |
| [`docs/04`](docs/04-未完成与取舍.md) | 完成度、未完成部分、已知问题、关键取舍 |
| [`docs/05`](docs/05-任务板.md) | 任务板与每日进度 |
| [`docs/06`](docs/06-答辩问答.md) | 答辩问答准备（全队统一口径） |
| [`docs/07`](docs/07-界面走查.md) | 陌生人视角的界面走查记录 |
| [`docs/08`](docs/08-复现记录.md) | 从零 clone 的复现记录与环境坑 |

**答辩演示 PPT**（每人 3 页，B 合并）：

| 文件 | 谁的 3 页 | 内容 |
|---|---|---|
| [`assets/答辩-C-3页.pptx`](assets/答辩-C-3页.pptx) | C | 两个入口 / 小票链路 / 已知问题与取舍 |
| [`assets/答辩-A-3页.pptx`](assets/答辩-A-3页.pptx) | A | 一套字段三人并行 / 金额存分时间分两个 / 评审打开就能跑 |

> B 与 D 的 3 页答辩前补齐后一并合入；四人的页面共用同一套版式（16:9、微软雅黑、标题 30pt）。
> 合并版会替换到 `assets/答辩演示.pptx`。
