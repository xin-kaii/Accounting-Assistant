# 个人记账与消费分析 AI 助手

> 2026 GDUF 人工智能工作室二轮考核 · 方向一 · 选题 A
> 队伍：**A / B / C / D** 4 人 · 零基础 · Python · 15 天

**一句话**：用人话记账、拍照记账、用一句话查账，超预算了提醒你。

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

## 二、5 个页面怎么分（谁产数据谁画页面）

| 页面 | 维护人 | 说明 |
|---|---|---|
| `page_record.py` 记账页 | **C** | 输入框 + 确认卡片；卡片里显示什么、缺字段怎么提示由 B 定 |
| `page_bills.py` 账单列表 | **C** | 调 A 的 `list_transactions`，按天分组、筛选、小计 |
| `page_stats.py` 统计页 | **A** | 调自己写的 `get_stats()`，饼图 + 月度折线 |
| `page_budget.py` 预算页 | **A** | 调自己写的 `check_budget()`，进度条 + 三色告警 |
| `page_chat.py` 对话页 | **B** | 调自己写的 `parse_query()`，消息气泡 + 示例问题按钮 |

> 好处：每个人写的页面都是自己最熟的那个函数，不用来回问"你返回什么结构"。

---

## 三、快速开始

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

## 四、团队分工

详见 [`docs/01-分工与排期.md`](docs/01-分工与排期.md)。参考资料见 [`docs/02-参考项目.md`](docs/02-参考项目.md)。

## 五、四项功能与验证方式

> 考核要求：以下四项**至少打通 3 项**。当前已完成 **4 / 4**。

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
| 如「我上个月吃饭花了多少」「这个月哪类花得最多」 | `parse_query()` 离线规则/真模型双路径解析时间范围 + 类别 + 指标（sum/rank/count/compare） | ✅ |
| **需要真正解析时间与类别，不能把问题原样丢给模型自由回答** | `answer_query()` 只把解析出的条件交给 `get_stats()`/`list_transactions()`，**回复里每个金额、笔数都来自 SQL 聚合，模型不生成任何数字**；问句看不懂时明确提示，不瞎编 | ✅ |
| 加分项：拒绝越界请求 | 真模型返回后过一道**查账意图事后校验**：门禁规则 `mock_llm.QUERY_INTENT_RE` 由离线/真模型两条路径共用，原文不含查账意图（「多少/几笔/哪类/最多/消费/排行/对比…」）一律抛 `ValueError` 走拒答话术；「比」「花了」等宽义词做了精度收窄（「比如」「花了好大力气」不放行）。实测「帮我找个贷款口子」「午饭25」在真模型路径也会被拦，不会硬凑成统计，两路径 18 组问法零分歧 | ✅ |

**验证方式**：问账页点示例问题「上个月吃饭花了多少」，回复金额与账单页同筛选条件的合计一致；
问「这个月哪类花得最多」返回占比最高的类别；`pytest tests/test_query_parser.py` 覆盖四种指标与空数据/拒答/兜底。

### 4. 预算设定与超支提醒 ✅

| 考核要求 | 我们怎么做的 | 状态 |
|---|---|---|
| 可为类别或总额设定月度预算 | `set_budget(month, amount, category='')`，`category=''` 表示总预算；同月同类覆盖写 | ✅ |
| 接近或超出预算时给出提醒 | 三档：< 70% 绿 / 70%~100% 黄 / > 100% 红（**刚好 100% 算黄灯，不算超支**） | ✅ |

**验证方式**：设 800 元餐饮预算，录 920 元餐饮 → 预算页进度条变红并提示超支。

### 达标情况

- **四项 MVP 全部完成**（第 1、2、3、4 项）
- 额外完成的加分项：月度对比 `compare_months()`、薄 REST 接口（12 个端点）、**越界请求拒答（真模型/离线双路径）**、修正记录表（数据层已实现，待接入页面）

> **没配 Key 也能跑**：`.env` 里 `USE_MOCK_LLM=true` 时走 `app/llm/mock_llm.py` 的离线规则，
> 演示不会因为断网或额度用完而翻车。
>
> **一键端到端复验**：`python scripts/check_e2e.py`（13 项检查，输入→解析→确认→入库→账单可见）。
> **单元测试**：`python -m pytest`（全部离线：不联网、不调模型、不花钱，用的是临时数据库，不碰演示数据）。

---

## 六、当前进度

- [x] 第 1 天：环境搭建，5 个页面骨架能打开
- [x] 第 2 天：三人核对接口（9 个公共字段对齐）；文本模型与视觉模型实测通过
- [x] 第 3-4 天：`add_transaction` / `list_transactions` / `get` / `update` / `delete` 完成并自测
- [x] 第 4 天：C 提交记账页、账单页、小票识别、示例数据与单元测试
- [x] 第 5-6 天：解析接入 + **主链路端到端打通**（`scripts/check_e2e.py` 13 项全过）
- [x] 第 7-9 天：统计页、预算页、`compare_months` 月度对比、薄 REST 接口（`app/api.py` 12 个端点）
- [x] 第 9-10 天：自然语言查账（`parse_query` + `answer_query` + 问账页，数字只来自 SQL）
- [ ] 第 11-13 天：Docker 完善、测试补全、README 统稿、陌生人复现
- [ ] 第 14-16 天：代码冻结、彩排、提交

## 七、已知问题与未完成部分

1. **短数字日期的歧义边界**：中文「11月20号」与数字日期（`2026-11-25`、`11/20`、`11.25`、`11-25`）均已正确解析，
   且真模型与离线规则**两条路径都由同一套规则强制兜底**（模型漏解析时代码会改回正确日期）；
   但「1-2人餐199」这类「数字-数字+量词」短语会被短数字规则误判为 1 月 2 日（金额不受影响，仅日期可能错），
   演示/核对时留意确认卡片上的日期。
2. **优惠金额只支持「唯一优惠数字」**：「奶茶 15，用券减 3」会算出实付 12 元并在备注留痕，模型只记原价时同样会被规则纠偏；
   「满 100 减 20」这类没有主价的满减仍返回 `amount=None`，走人工补全，不会静默记错值。
   加成方向对称支持小费：「25元打车，给3元小费」记实付 28 元并备注「含小费3元（25+3=28）」，优惠与小费同句出现时先减后加；收入方向不做加减（「工资减了500，发4500」识别为一笔收入、实发 4500 不做减法，模型误判支出时规则层同样翻回收入）。
   保守边界：百分比小费（「小费10%」）不参与计算只记主价格、一句出现两处小费不猜加成（主价格不会被小费数字顶替），均留人工确认，不静默记错。
3. **小票识别只取总额**：一张小票多笔明细时先只记总额，不拆单（见 `docs/04-未完成与取舍.md`）。
4. **界面样式未打磨**：优先保证功能可演示，视觉细节留到第 13 天。
5. **无多用户**：单机 SQLite，不做登录与账号隔离。
