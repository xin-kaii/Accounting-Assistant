# 个人记账与消费分析 AI 助手

> 2026 GDUF 人工智能工作室二轮考核 · 方向一 · 选题 A · 4 人 · Python · 15 天

**一句话**：用人话记账、拍照记账、用一句话查账，超预算了提醒你。

一个把「记账 / 看账 / 查账 / 管预算」串起来的单机应用。打一句话或传一张小票/支付截图，
AI 解析成结构化账单，**用户确认后才入库**；统计页按类别和月份出饼图与趋势；预算页给类别
设月度上限、超支变红；还能用一句话问账，**金额一律由 SQL 算，模型只负责理解问题**。

**面向什么场景**：给「想记账但懒得逐项填表」的人——学生、刚工作的上班族。
典型用法是花完钱随手记一句，月底想知道钱花哪了、这个月餐饮是不是超了。
**不做多账本、多人共享、银行流水自动同步**——一个人一台电脑、一个 SQLite 文件就够。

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

两种方式跑起来是**同一个应用、同一套 120 笔示例账单**，看到的东西完全一样，机器上有什么就用哪种：
**装了 Docker 走方式一，有 Python 走方式二。**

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
>
> 下面四步，每步都写了「正常应该看到什么」。对不上就看本节末尾的「装不上怎么办」。

#### 第 0 步：确认 Python 在哪

按 `Win + R` 输入 `cmd` 回车，就是终端。

```bat
cd /d "你放项目的路径"
python --version
```

路径要指到**能看到 `README.md` 和 `requirements.lock.txt` 的那一层**。

| 你看到的 | 怎么办 |
|---|---|
| `Python 3.12.x` / `Python 3.13.x` | ✅ 继续第 1 步 |
| `Python 3.14.x` | ❌ 版本太高。再装一个 Python 3.13（勾 **Add python.exe to PATH**），下面第 1 步改用 `py -3.13 -m venv .venv` |
| `'python' 不是内部或外部命令` | ❌ Python 没装，或装了没勾 **Add python.exe to PATH**。重装一次并勾上 |

#### 第 1 步：装依赖（3–5 分钟，59 个包）

```bat
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
```

> 机器上装了多个 Python 时，第一行改成 `py -3.13 -m venv .venv` 指定版本。

**正常应该看到**最后一行是 `Successfully installed ...`。

> ⚠️ **第二行必须写 `.\.venv\Scripts\python.exe -m pip`，不要直接敲 `pip`。**
> 直接 `pip` 会装进系统 Python，`run.bat` 起来会报 `No module named streamlit`。

**装不上？** 见文末「装不上怎么办」——九成是镜像源的问题，不是包不存在。

#### 第 2 步：填 `.env`、灌示例数据

```bat
copy .env.example .env
```

**然后打开 `.env`，把 `LLM_API_KEY`（文本模型）和 `VLM_API_KEY`（视觉模型，只用文字记账可不填）换成自己的 Key。**
每个变量上面都有注释，两家供应商的备选也注释在里面，换模型把注释挪一下即可。

> **不想填就跳过**——不填也能跑：文本模型走离线规则，页面会如实标注，只有小票识别会提示先配 Key。

```bat
.\.venv\Scripts\python.exe scripts\generate_sample_data.py --anchor 2026-12-02 --import
```

**正常应该看到** `已写入数据库 120 条`（或 `已写入数据库 0 条（跳过了已存在的 120 条）`）。
`--anchor` 别省——生成器默认拿「今天」当锚点，日期金额都会漂。

#### 第 3 步：启动

```bat
run.bat
```

浏览器自动打开 <http://localhost:8501>；没弹就手动打开。

```bash
# macOS / Linux 对应命令
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.lock.txt
cp .env.example .env
./.venv/bin/python scripts/generate_sample_data.py --anchor 2026-12-02 --import
bash run.sh
```

#### 装不上怎么办

| 报错 | 原因 | 解决 |
|---|---|---|
| `from versions: none` / 版本找不到 | **镜像源连不上**（包都在 PyPI 上，不是没有） | 换官方源：`.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt -i https://pypi.org/simple`（慢就换 `-i https://mirrors.aliyun.com/pypi/simple/`） |
| `'python' 不是内部或外部命令` | Python 没进 PATH | 重装 Python，勾 **Add python.exe to PATH** |
| `No module named numpy._core` | Python 版本是 3.14 | 装 3.13，`py -3.13 -m venv .venv` 重建，再按第 1 步装依赖 |
| `run.bat` 闪一下就关 / 报 `No module named streamlit` | `.venv` 从别的机器拷来，或依赖装进了系统 Python | 删掉 `.venv`，重新执行第 1 步（两条命令都要） |

> **为什么用 `requirements.lock.txt` 而不是 `requirements.txt`**：前者是 59 个包的完整快照，
> 装出来和我们验证过的环境一致；后者只有 9 个直接依赖，间接依赖会随上游漂版本。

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

```text
Accounting-Assistant/
├── README.md                    项目说明（本文件：简介 / 启动 / 功能 / 架构 / 分工）
├── run.bat                      本地一键启动（Windows）：查 .venv → 补 .env → 起 Streamlit → 等端口好了开浏览器
├── run.sh                       同上（macOS / Linux）
├── Dockerfile                   运行镜像：python:3.13-slim、非 root、健康检查、启动自动灌数据
├── docker-compose.yml           一条命令起服务：端口 8501、数据卷 ./data、.env 可选
├── .dockerignore                裁构建上下文（.venv / data / docs 不进镜像）
├── .env.example                 环境变量模板（复制成 .env 后填 Key）
├── .gitignore                   .env / data/*.db / .venv / __pycache__ 都不进仓库
├── .gitattributes               *.bat 强制 CRLF、*.sh / *.md / *.py 强制 LF
├── .streamlit/config.toml       关使用统计、固定端口 8501、上传上限 10MB
├── requirements.txt             9 个直接依赖（仅作说明，不要用它装）
├── requirements-runtime.txt     运行镜像用的精简依赖
├── requirements.lock.txt        59 个包的完整快照 ← 装环境用这个
│
├── app/                         应用代码
│   ├── ui/
│   │   ├── main.py              入口：建表、侧边栏（已记账 N 笔 / 模型状态）、5 个标签页
│   │   ├── page_record.py       ① 记账页 + 确认卡片（打字 / 传图共用一张卡片）
│   │   ├── page_bills.py        ② 账单页：按天分组、四维筛选、改一笔 / 删一笔
│   │   ├── page_stats.py        ③ 统计页：分类饼图 + 月度趋势
│   │   ├── page_budget.py       ④ 预算页：上限、进度条、超支变红
│   │   └── page_chat.py         ⑤ 问账页：口语提问，金额由 SQL 算
│   ├── services/                业务层，所有数字都在这儿算
│   │   ├── ledger.py            账单增删改查 + 修正记录读写
│   │   ├── stats.py             统计聚合（分类占比 / 月度趋势 / 环比）
│   │   ├── budget.py            预算上限与三档告警判断
│   │   └── corrections.py       修正记录的业务判断（只记真变了的字段）
│   ├── llm/                     只负责理解人话，不碰金额计算
│   │   ├── client.py            模型调用：JSON 输出四层回退、异常兜底
│   │   ├── prompts.py           3 个 system prompt + few-shot 拼接
│   │   ├── parser.py            记账解析 parse_record（真模型 → 离线规则）
│   │   ├── query_parser.py      查账解析 parse_query（只出条件，不出数字）
│   │   ├── classifier.py        分类兜底
│   │   └── mock_llm.py          离线规则：关键词 + 正则，没 Key 也能演示
│   ├── ocr/receipt.py           小票 / 截图识别：图片校验 → 视觉模型 → 字段清洗
│   ├── db/
│   │   ├── schema.sql           三张表的建表语句（含字段注释）
│   │   └── conn.py              连接、事务、建表
│   ├── money.py                 金额换算（元 ↔ 分），全项目唯一入口
│   ├── constants.py             10 个固定分类、告警阈值、方向枚举
│   ├── dates.py                 日期 / 月份格式校验
│   ├── config.py                从 .env 读配置，识别占位符（假 Key 自动退离线）
│   └── api.py                   薄 REST 接口（12 个端点，加分项，主链路不依赖）
│
├── scripts/                     6 个命令行工具
│   ├── generate_sample_data.py  生成 120 笔示例账单（--anchor 固定基准日，--import 直接写库）
│   ├── check_e2e.py             端到端自检：13 项，输入 → 解析 → 确认 → 入库 → 账单可见
│   ├── check_models.py          模型连通性检查（文本 / 视觉各一次调用）
│   ├── eval_accuracy.py         20 条评测集打分，四个维度分别计分
│   ├── make_test_receipts.py    生成合成小票测试图
│   └── wait_for_port.py         等端口就绪，好了再开浏览器
│
├── tests/                       单元测试 291 个，按模块分文件
│   ├── conftest.py              临时库 fixture（每个用例一个干净的 SQLite）
│   ├── test_{ledger,stats,budget}.py            账单增删改查 / 统计聚合 / 三档告警
│   ├── test_{parser,query_parser,mock_parse}.py 记账解析 / 查账解析 / 离线规则
│   ├── test_{receipt,api,corrections,page_record,sample_data}.py
│   │                            小票识别 / REST / 修正记录 / 确认卡片 / 示例数据
│   └── eval_cases.json          20 条评测集用例
│
├── docs/                        00–09 十份文档，逐份说明见文末「文档索引」
├── samples/receipts/            小票测试图：3 张样例 + 1 张非账单图 + expected.json
├── assets/                      README 用图（5 张截图）+ 演示.pptx
└── data/                        运行时目录
    ├── app.db                    SQLite 数据库（首次启动自动建表，不进仓库）
    └── sample_transactions.csv   120 笔示例账单（这份是提交的，全队共用）
```

| 模块 | 维护人 | 说明 |
|---|---|---|
| `app/db/` `app/services/` `app/api.py` `Dockerfile` | A | 建表、账单增删改查、统计、预算、薄 REST、容器化 |
| `page_stats.py` `page_budget.py` | A | 统计页、预算页（调自己写的 service） |
| `app/llm/` `page_chat.py` | B | 模型调用、3 个 prompt、3 个解析函数、离线兜底 |
| `app/ocr/` `page_record.py` `page_bills.py` `scripts/` | C | 小票 / 截图识别、记账页、账单页、示例数据 |

---

## 五、数据设计要点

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

## 六、AI 能力与兜底

### 用了什么模型

| 用途 | 模型 | 说明 |
|---|---|---|
| 文本理解 | OpenAI 兼容接口，默认 DeepSeek `deepseek-chat` | 记账解析、查账解析、分类兜底 |
| 图片识别 | 智谱 `glm-4v-flash` | 小票 / 支付截图，实测 4–13 秒 / 张 |

两家都配了备选（阿里云百炼 qwen 系列），改 `.env` 就换，代码不用动。

### prompt 怎么设计

三个 prompt，各管一件事：**记账解析**（`parse_record`）、**查账解析**（`parse_query`）、**分类兜底**（`classify`）。

四条原则：

- **只让模型输出结构化字段，不让它算钱。** 查账回复里的金额、笔数一律由 SQL 聚合得出，模型只负责把「上个月吃饭花了多少」翻成「指标 sum + 时间上月 + 类别餐饮」
- **要求 JSON 输出，并做四层回退。** 模型不支持 `json_object` 就自动去掉该参数重试；返回非法 JSON 就重发；再不行剥 markdown 代码块；最后截取首尾大括号
- **抓不到就留空，不猜。** 金额识别不出来返回 `amount=None`，页面追问让用户补——宁可多问一句，不记错一笔
- **用用户改过的账当例子。** 确认卡片上改过的字段会落库，下次解析取最近 5 条拼成 few-shot 追加到 system prompt

### 怎么兜底

| 情况 | 处理 |
|---|---|
| 没配 Key / 断网 / 额度用完 | 自动退离线规则（关键词 + 正则），页面**如实标注**当前走的哪条路，不假装是大模型 |
| 视觉模型调不通 | 直接提示「请先配 `VLM_API_KEY`」，不给假结果 |
| 置信度低于 0.6 或字段缺失 | 卡片标黄，必须勾选「我已逐项核对」才能入库 |
| 图片不合格（假图 / 坏图 / 超大） | 本地拦下直接提示，不花模型的钱 |

### 准确率（20 条评测集，有数字）

| 模式 | 全对 | 金额 | 类别 | 收支 | 日期 |
|---|---|---|---|---|---|
| 离线规则（CI 每次跑） | **17/20（85%）** | 19/20 | 17/18 | 16/17 | 4/4 |
| 真模型 glm-4-flash | **19/20（95%）** | 20/20 | 17/18 | 17/17 | 4/4 |

用例 `tests/eval_cases.json`，脚本 `scripts/eval_accuracy.py`，完整明细与失败分析见 [`docs/09`](docs/09-评测报告.md)。

**这 20 条不是只挑好过的**：10 条常规单笔 + 4 条相对日期 + 6 条已知边界（中文数字、多笔、红包、越界…），
第三类本来就写在「已知问题」里，如实统计。**离线基本盘够演示，真模型更稳。**

小票识别另算：合成小票 4 张金额全对（25.00 / 36.00、12.50 / 13.40），真实外卖截图识别出实付 13.40，非账单图正确拒绝。

> 口径说明：19/20 是**这 20 条上的比例**，不能外推成产品准确率；说「20 条里对了 19 条」就够稳。

---

## 七、已知问题与未完成

| 问题 | 影响 |
|---|---|
| **相对时间不认，会静默落到今天** | 「上周五吃饭50」「三个月前买鞋300」**金额对、日期错成今天**，不报错也不提示（日期在确认卡片上可直接改） |
| **短数字日期歧义** | 「1-2人餐199」被当成 1 月 2 日，金额 199 不受影响 |
| 离线规则只认阿拉伯数字金额 | 「星巴克花了三十多」抓不到金额，页面追问让用户手填（真模型路径能处理） |

> 另外四条——小票多笔不拆单、查账问法覆盖有限、界面未打磨、无多用户——以及每条的
> 「为什么不修」，见 [`docs/04`](docs/04-未完成与取舍.md) §三。

**未完成**：

- **多轮追问与澄清**：信息不全时只做单轮追问，不做多轮对话（11/22 主动砍掉）
- **评测集只做到 20 条**（原计划 50 条）：20 条能看出方向（离线 17/20、真模型 19/20），
  但样本量不足以下「准确率」结论；扩到 50 条没时间，且只评了记账解析、没评查账
- **修正记录的边界**：功能已通（改卡片自动记录 → 解析时当 few-shot 喂回 prompt），
  但只取**最近 5 条、不做过期判断**——如果用户改的是旧版本 prompt 下产生的记录，
  塞回去未必适用。被问到时说清「取最近 5 条」即可，不要答成「智能筛选」

取舍与降级方案的完整说明见 [`docs/04`](docs/04-未完成与取舍.md)。

---

## 八、团队分工

| 成员 | 姓名 · GitHub | 负责模块 | 主要交付 |
|---|---|---|---|
| **A** | 辛志楷 · [@xin-kaii](https://github.com/xin-kaii) | 数据层 + 集成与交付 | 建表与账单增删改查、统计、预算判断；薄 REST（12 个端点）；Docker 与自动灌数据；示例数据；README 与 9 份文档统稿；合并与联调 |
| **B** | 曹腾才 · [@XingHai-del](https://github.com/XingHai-del) | AI 层 | 3 个 prompt、3 个解析函数（记账 / 查账 / 分类）；离线规则兜底（`mock_llm.py`）；查账意图门禁与越界拒答；对话页 |
| **C** | 陈宇 · [@chenyu-code-dev](https://github.com/chenyu-code-dev) | 识别与界面 | 小票 / 截图识别（视觉模型 + 字段清洗）；记账页与确认卡片；账单页改删；示例小票与端到端自检 |
| **D** | 刘桓熹 · [@Mikaall](https://github.com/Mikaall) | 验收视角 | 界面走查（[`docs/07`](docs/07-界面走查.md)）、陌生人复现（[`docs/08`](docs/08-复现记录.md)）、README 校对、界面截图与演示材料（11/22–11/29 住院，回归后转验收） |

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

## 九、文档索引

| 文档 | 内容 |
|---|---|
| [`docs/00`](docs/00-方案设计.md) | **方案设计**：需求与场景、总体架构、数据设计、接口约定、技术选型 |
| [`docs/01`](docs/01-分工与排期.md) | 分工、15 天排期、接口与表结构定义 |
| [`docs/02`](docs/02-参考项目.md) | 参考项目与比对 |
| [`docs/03`](docs/03-问题与解决.md) | 开发中遇到的 16 个问题与解决方式 |
| [`docs/04`](docs/04-未完成与取舍.md) | 完成度、未完成部分、已知问题、关键取舍 |
| [`docs/05`](docs/05-任务板.md) | 任务板与每日进度 |
| [`docs/06`](docs/06-答辩问答.md) | 问答准备（全队统一口径） |
| [`docs/07`](docs/07-界面走查.md) | 陌生人视角的界面走查记录 |
| [`docs/08`](docs/08-复现记录.md) | 从零 clone 的复现记录与环境坑 |
| [`docs/09`](docs/09-评测报告.md) | 20 条评测集：离线 17/20、真模型 19/20，含失败分析 |

**演示 PPT**：[演示 PPT](assets/答辩演示.pptx)（13 页，B 合并）

| 页 | 谁 | 讲什么 |
|---|---|---|
| 1 | — | 封面：把功能，变成产品 |
| 2–4 | A | 字段契约 / 金额与时间 / 一条命令跑起来 |
| 5–7 | B | 九个字段 / 金额不是取第一个数字 / 问账只给条件 |
| 8–10 | C | 两个入口 / 小票链路 / 已知问题与取舍 |
| 11–12 | D | 验收视角 / 交付边界 |
| 13 | — | 收尾 |

> 全篇 16:9、微软雅黑，页码按合并后的 13 页重排，页脚保留每页负责人的署名
> （A 数据层 / B AI 理解层 / C 记账页与识别 / D 验收视角）。
