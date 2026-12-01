# 个人记账与消费分析 AI 助手

> 2026 GDUF 人工智能工作室二轮考核 · 方向一 · 选题 A
> 队伍：**A / B / C / D** 4 人 · 零基础 · Python · 15 天

**一句话**：用人话记账、拍照记账、用一句话查账，超预算了提醒你。

**做了什么**：一个把「记账 / 看账 / 查账 / 管预算」串起来的单机应用。
记账有两种入口——打一句话（"午饭 25，和同事 AA"）或传一张小票/支付截图，AI 解析成结构化账单，
**用户确认后才入库**；统计页按类别和月份出饼图与趋势；预算页给类别设月度上限、超支变红；
还能用一句话问账（"上个月吃饭花了多少"），数字一律由 SQL 算，模型只负责理解问题。

![界面骨架](assets/初始骨架.jpeg)

---

## 一、目录结构

> 代码按**功能**分文件夹，不按人分。每个人维护哪些文件夹见 [`docs/01-分工与排期.md`](docs/01-分工与排期.md)。
> 要动别人维护的文件，先在群里说一声。

```
accounting-assistant/
├── app/                     应用代码
│   ├── config.py            配置（从 .env 读）
│   ├── constants.py         10 个分类、告警阈值
│   ├── money.py             金额换算（元 ↔ 分）
│   ├── api.py               薄 REST 接口（加分项，12 个端点，见 docs/01 第 5.5 节）
│   ├── db/                  建表 SQL、数据库连接
│   ├── services/            账单存取、统计、预算判断
│   ├── llm/                 模型调用、prompt、解析、离线兜底
│   ├── ocr/                 小票 / 截图识别
│   └── ui/                  5 个页面
│       └── main.py          Streamlit 入口
├── scripts/                 工具脚本（生成示例数据）
├── tests/                   单元测试
├── docs/                    01 分工排期 / 02 参考项目 / 03 问题解决 / 04 未完成取舍 / 05 任务板 / 06 答辩素材
├── data/                    运行时数据库（不提交）
├── assets/                  截图、架构图（README 里要显示）
├── samples/receipts/        测试用的小票图片
├── requirements.txt         依赖清单（版本已锁定）
├── requirements.lock.txt    完整版本快照（装完后生成）
├── Dockerfile               容器化
├── docker-compose.yml       Docker 一键启动
├── run.bat / run.sh         本地一键启动
├── .env.example             环境变量模板（复制成 .env 后填 Key）
└── README.md                本文件
```

| 模块 | 主要维护人 | 放什么 |
|---|---|---|
| `app/db/` `app/services/` | A | 建表、账单增删改查、统计、预算判断 |
| `app/llm/` | B | 调模型、3 个 prompt、3 个解析函数、离线兜底 |
| `app/ocr/` | C | 小票 / 支付截图识别 |
| `app/ui/` | A / B / C | 5 个页面，按「谁产数据谁画页面」分，见下节 |
| `app/config.py` `app/constants.py` `app/api.py` `Dockerfile` | A | 配置、常量、接口、容器化 |
| `scripts/` | C | 生成示例数据 |
| `tests/` | 各模块作者 | 文件名前缀写模块名，见 `tests/README.md` |
| `docs/` | 全员 | 文档 |

---

## 二、技术栈与架构

| 层 | 用什么 | 为什么 |
|---|---|---|
| 界面 | Streamlit 1.67（5 个页面 + 侧边栏） | 纯 Python、不用写前端，零基础团队唯一能在 15 天内做出可点界面的方案 |
| 文本理解 | OpenAI 兼容接口（DeepSeek 等协议），失败自动退离线规则 | 一句话 → 结构化账单；断网/没额度也能演示 |
| 图片识别 | 智谱 glm-4v（视觉大模型） | 中文小票版式乱，传统 OCR 抽字段撑不住演示（见 docs/04 取舍 2） |
| 数据 | SQLite（单文件）+ 手写 SQL，无 ORM | 评审 clone 下来零配置就能跑，不用装数据库服务 |
| 容器 | Docker（python:3.13-slim，非 root、带健康检查、数据卷持久化） | 一条 `docker compose up -d --build` 就能跑 |
| 测试 | pytest，227 个用例，全部离线（临时库、不调模型） | 改一行就跑一遍，答辩前保证不回归 |

**一次记账，数据怎么流**：

```
用户输入「午饭 25」
   ↓
page_record（Streamlit 页面）
   ↓ 调 parse_record()（真模型，失败走规则兜底）
9 个字段的 record（金额单位：元）
   ↓ 确认卡片：用户可改，点「确认记账」才往下走
add_transaction(record)          ← A 的数据层
   ↓ 校验 → to_cents() → INSERT
SQLite（amount 存「分」）
   ↓ 查询时 to_yuan() 转回元
page_bills / page_stats / page_budget 显示
```

**为什么不做前后端分离**：

- 零基础团队，HTTP 多一层就多一类故障（跨域、端口、序列化），而且要两个人同时改才跑得通；
- Streamlit 页面**直接调 service 函数**（同进程），一个人就能端到端跑通——这是三个人能并行开发的前提；
- 加分项里额外暴露了一层 REST（[`app/api.py`](app/api.py)，12 个端点），方便后续分离，但**主链路不依赖它**。

---

## 三、数据设计

三张表（字段注释见 [`app/db/schema.sql`](app/db/schema.sql)，字段定义见 [`docs/01-分工与排期.md`](docs/01-分工与排期.md) 第 5 节）：

| 表 | 存什么 | 关键字段 |
|---|---|---|
| `transactions` | 每一笔账单 | `occurred_at`（花钱的时间）、`amount`（分）、`direction`、`category`、`source`、`raw_input`、`confidence` |
| `budgets` | 某月某类的上限 | `month`（'YYYY-MM'）、`category`（`''` = 总预算）、`amount`（分） |
| `corrections` | 用户改过的识别结果（加分项，数据层已实现） | `raw_input`、`wrong_json`、`correct_json` |

**三个刻意的设计决定**（答辩必问）：

1. **金额存「分」，不存浮点**
   浮点累加会出现 `0.1 + 0.2 = 0.30000000000000004`；统计 120 笔后 `799.9999` 会让「刚好花完 800 元」误判成没超支。
   规则：**边界用元、存储用分**，换算只走 [`app/money.py`](app/money.py) 的 `to_cents()` / `to_yuan()`，业务代码不许手写 `*100` / `/100`。

2. **两个时间字段：`occurred_at` 和 `created_at`**
   `occurred_at` 是钱什么时候花的，`created_at` 是这条什么时候入库；用户今天补记昨天的账时两者不同。
   **统计一律按 `occurred_at`**，否则补记的账会算进错的月份。

3. **预算表用 `''` 表示总预算，不用 NULL**
   SQLite 里 `NULL != NULL`，`UNIQUE(month, category)` 拦不住重复插入；改成 `''` 才有唯一约束（见 `docs/03` 问题 3）。

**索引**：`occurred_at`（按时间查/统计）、`category`（按类别筛）、`direction`（收支筛选）。
**查询口径**：所有统计共用同一个 WHERE 片段（`direction='expense' AND occurred_at >= ? AND occurred_at < ?`），
保证账单页、统计页、预算页的数字互相对得上。

---

## 四、5 个页面怎么分（谁产数据谁画页面）

| 页面 | 维护人 | 说明 |
|---|---|---|
| `page_record.py` 记账页 | **C** | 输入框 + 确认卡片；卡片里显示什么、缺字段怎么提示由 B 定 |
| `page_bills.py` 账单列表 | **C** | 调 A 的 `list_transactions`，按天分组、筛选、小计 |
| `page_stats.py` 统计页 | **A** | 调自己写的 `get_stats()`，饼图 + 月度折线 |
| `page_budget.py` 预算页 | **A** | 调自己写的 `check_budget()`，进度条 + 三色告警 |
| `page_chat.py` 对话页 | **B** | 调自己写的 `parse_query()`，消息气泡 + 示例问题按钮 |

> 好处：每个人写的页面都是自己最熟的那个函数，不用来回问"你返回什么结构"。

---

## 五、快速开始

### 1. 装环境（第 1 天做一次）

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

> **国内网络装依赖慢的话**，可以先换镜像源（可选，不是必须的）：
> ```bash
> pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/
> ```

装完后留一条完整版本快照，方便队友和你装出完全一样的环境：

```bash
pip freeze > requirements.lock.txt
```

> ⚠️ **PowerShell 里用 `>` 生成的是 UTF-16 编码**，GitHub 网页会显示成乱码。
> 用 cmd 执行这条命令，或者 PowerShell 里改成：
> `pip freeze | Out-File -Encoding utf8 requirements.lock.txt`

> 仓库里已经带了一份 `requirements.lock.txt`（59 个包，含全部间接依赖）。
> 想要和使用者**完全一致**的环境，可以改用它：`pip install -r requirements.lock.txt`

### 2. 配密钥

```bash
copy .env.example .env      # Windows
cp .env.example .env        # macOS / Linux
```

然后编辑 `.env`，填两家 API Key（文本模型 + 视觉模型）。

> ⚠️ **`.env` 绝对不能提交。** 它已经在 `.gitignore` 里了，别 `git add -f`。

### 3. 验证模型能不能用（30 秒）

```bash
python scripts/check_models.py
```

输出里 `text : OK` 才算文本模型配好（`vision` 要带一张图才会真测，不带图会显示 SKIP）：

```bash
python scripts/check_models.py samples/receipts/sample_01_shaxian.png
```

不通过时它会告诉你原因（Key 错 / 模型名错 / 额度不足）。

### 4. 数据库：无需手动初始化

首次启动应用时会**自动建表**（`app/ui/main.py` 启动时检测，建表语句全是 `IF NOT EXISTS`，重复执行安全），这步不用手动做。

```bash
python scripts/generate_sample_data.py --import   # 可选：灌入示例数据（重复执行不会灌重）
```

只有在**重置数据库**时才需要手动执行：

```bash
python -c "from app.db.conn import init_db; init_db()"
```

### 5. 启动

```bash
streamlit run app/ui/main.py
```

或者直接双击 `run.bat`（Windows）/ 运行 `bash run.sh`（macOS、Linux）。

浏览器打开 http://localhost:8501

### 6. Docker（第 5 天后可用）

```bash
docker compose up -d --build
```

或者手动：

```bash
docker build -t accounting-assistant .
docker run -p 8501:8501 --env-file .env -v "%cd%/data:/app/data" accounting-assistant
# macOS / Linux：把 %cd% 换成 $(pwd)
```

---

## 六、团队分工

详见 [`docs/01-分工与排期.md`](docs/01-分工与排期.md)。参考资料见 [`docs/02-参考项目.md`](docs/02-参考项目.md)。

## 七、四项功能与验证方式

> 考核要求：以下四项**至少打通 3 项**。当前已完成 **4 / 4**（全部打通，11/30 完成最后一项）。

### 1. 自然语言记账 + 小票/截图 OCR 录入 ✅

| 考核要求 | 我们怎么做的 | 状态 |
|---|---|---|
| 支持一句话记账，如「午饭 25，和同事 AA」 | 记账页输入框 → `parse_record()`（真模型 `glm-4-flash`，失败自动退离线规则）→ 确认卡片 | ✅ |
| 上传小票/支付截图，识别金额、商户、时间 | 视觉模型 `glm-4v-flash`；样例小票实测：沙县小吃 25.00／星巴克 36.00 | ✅ |
| 识别结果允许用户确认或修正后再入库 | 确认卡片每项可改；置信度 < 0.6 或字段缺失时，**必须勾选「我已逐项核对」才能保存** | ✅ |

**验证方式**：记账页输入「午饭 25」→ 解析 → 改金额 → 保存 → 账单页看到；或上传 `samples/receipts/sample_01_shaxian.png`。

### 2. 消费自动分类与统计 ✅

| 考核要求 | 我们怎么做的 | 状态 |
|---|---|---|
| 对每笔消费给出类别，类别体系自行设计 | **10 个固定分类**（餐饮/交通/购物/娱乐/居住/医疗/教育/通讯/人情/其他），写死在 `app/constants.py`，不做可配置 | ✅ |
| 按类别、按时间维度统计，结果可查询 | `get_stats(start, end, category)`：分类占比、笔数、单笔最高、月度趋势 | ✅ |

**验证方式**：统计页看饼图与月度折线；数字与账单页合计一致；REST 接口 `GET /stats?start=…&end=…`。

### 3. 自然语言查账 ✅

| 考核要求 | 我们怎么做的 | 状态 |
|---|---|---|
| 如「我上个月吃饭花了多少」「这个月哪类花得最多」 | `parse_query()` 解析出时间范围 + 类别 + 指标，再由 SQL 统计 | ✅ |
| **需要真正解析时间与类别，不能把问题原样丢给模型自由回答** | 明确约定：**模型只解析条件，金额一律由 SQL 算**，不许模型生成数字 | ✅ 已实现 |

**当前状态**：`app/llm/query_parser.py` 走真模型、失败回离线规则；对话页 `page_chat.py` 已上线。
金额与明细全部来自 A 的 `get_stats()`，模型只输出查询条件。

**验证方式**：对话页点「上个月吃饭花了多少」→ 返回真实数字 + 明细，且与账单页合计一致。

### 4. 预算设定与超支提醒 ✅

| 考核要求 | 我们怎么做的 | 状态 |
|---|---|---|
| 可为类别或总额设定月度预算 | `set_budget(month, amount, category='')`，`category=''` 表示总预算；同月同类覆盖写 | ✅ |
| 接近或超出预算时给出提醒 | 三档：< 70% 绿 / 70%~100% 黄 / > 100% 红（**刚好 100% 算黄灯，不算超支**） | ✅ |

**验证方式**：设 800 元餐饮预算，录 920 元餐饮 → 预算页进度条变红并提示超支。

### 达标情况

- **四项全部完成**（11/30 最后一项查账打通）→ 超过考核「至少打通 3 项」的基本要求
- 额外完成的加分项：月度对比 `compare_months()`、薄 REST 接口（12 个端点）、修正记录表（数据层已实现，待接入页面）

> **没配 Key 也能跑**：`.env` 里 `USE_MOCK_LLM=true` 时走 `app/llm/mock_llm.py` 的离线规则，
> 演示不会因为断网或额度用完而翻车。
>
> **一键端到端复验**：`python scripts/check_e2e.py`（13 项检查，输入→解析→确认→入库→账单可见）。
> **单元测试**：`python -m pytest`（全部离线：不联网、不调模型、不花钱，用的是临时数据库，不碰演示数据）。

---

## 八、当前进度

- [x] 第 1 天：环境搭建，5 个页面骨架能打开
- [x] 第 2 天：三人核对接口（9 个公共字段对齐）；文本模型与视觉模型实测通过
- [x] 第 3-4 天：`add_transaction` / `list_transactions` / `get` / `update` / `delete` 完成并自测
- [x] 第 4 天：C 提交记账页、账单页、小票识别、示例数据与单元测试
- [x] 第 5-6 天：解析接入 + **主链路端到端打通**（`scripts/check_e2e.py` 13 项全过）
- [x] 第 7-9 天：统计页、预算页、`compare_months` 月度对比、薄 REST 接口（`app/api.py` 12 个端点）
- [x] 第 7-10 天：自然语言查账（`query_parser` + 对话页），**四项 MVP 全部打通**
- [x] 第 11-12 天：Docker 完善（非 root / 健康检查 / 镜像精简）、测试补全（227 个）、README 统稿
- [ ] 第 13 天：陌生人复现（D 负责，12/2-12/3）
- [ ] 第 14-16 天：代码冻结、彩排、提交

## 九、已知问题与未完成部分

### 已知问题（做出来了，但不够好）

| 问题 | 影响 | 现状 / 为什么不修 |
|---|---|---|
| 离线规则只认阿拉伯数字金额 | 「星巴克花了三十多」抓不到金额（`amount=None`），页面会追问让用户手填 | 真模型路径能处理；离线模式只覆盖「数字 + 关键词」句式，够演示 |
| 一张小票多笔明细只记总额 | 不拆单，用户要自己按总额记（见 [`docs/04`](docs/04-未完成与取舍.md)） | 拆单要处理明细行、折扣分摊，性价比低，明确取舍 |
| 查账问法覆盖有限 | 太口语的问题会提示「没听懂，换个说法」 | `parse_query` 走真模型、失败退离线规则（内置本月/上月/今年 + 类别几类） |
| 界面样式未打磨 | 窄窗口会挤，没有统一配色 | 优先保证四项功能可演示 |
| 无多用户 | 单机 SQLite，不做登录与账号隔离 | 题目不要求，明确不做 |

### 未完成部分（计划里有、没做完的）

- **多轮追问与澄清**：信息不全时只做单轮追问，不做多轮对话（11/22 主动砍掉）
- **越界请求拒答**：没有专门拦「帮我找贷款口子」这类请求
- **50 条评测集**：B 的模块只做了功能，没出准确率报告
- **修正记录表「越记越准」**：只有数据层（`record_correction` / `list_corrections`，6 个测试），
  闭环未接——页面要记录「AI 原始结果」、prompt 要拼 few-shot 例子
