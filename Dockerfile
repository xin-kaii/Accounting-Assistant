# A 负责。第 5 天：能 build + run；第 11 天完善：非 root、健康检查、时区、镜像体积。
# 用法：docker compose up -d --build
#
# 3.13 对齐本地实测环境：requirements.lock.txt 是在 Python 3.13.9 上生成的，
# 镜像里的 Python 版本要和"测过的组合"一致，不然等于跑一个没验证过的环境。
# 基础镜像版本做成可覆盖的（ARG 必须放在 FROM 之前）：
#   默认   docker compose build                          -> python:3.13-slim
#   离线   docker build --build-arg PYTHON_TAG=3.11 .    -> 用本地缓存的 3.11（国内拉不动 docker.io 时的退路）
ARG PYTHON_TAG=3.13
FROM python:${PYTHON_TAG}-slim

# ---------- 运行时环境 ----------
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    TZ=Asia/Shanghai \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

WORKDIR /app

# ---------- pip 源：国内构建快；评审想用官方源就加参数 ----------
# 默认用阿里云：2026-11-29 实测清华 tuna 返回 403（流式限流），构建会直接挂在
# pip install 那一步；阿里云和 pypi.org 都返回 200。镜像源会变，构建失败先换源：
#   官方源  docker compose build --build-arg PIP_INDEX_URL=https://pypi.org/simple
#   清华源  docker compose build --build-arg PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
ARG PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/
RUN pip config set global.index-url "$PIP_INDEX_URL"

# ---------- 先装依赖再拷代码：改代码时不用重装（Docker 层缓存）----------
# 装精简运行时版：接口/测试依赖（fastapi、uvicorn、pytest、httpx）只本地用，
# 不进镜像——镜像瘦一截，攻击面也小一截。依赖变更要同步 requirements-runtime.txt。
COPY requirements-runtime.txt .
RUN pip install -r requirements-runtime.txt

# ---------- 非 root 用户：root 跑容器是安全扣分项 ----------
RUN useradd --create-home --uid 1000 appuser
COPY --chown=appuser:appuser . .

# 数据库目录要在切到 appuser 之前建好并交出去：
# 宿主没挂卷时容器内也要能写；挂了卷则以宿主机目录权限为准。
RUN mkdir -p /app/data && chown -R appuser:appuser /app/data

USER appuser

# 数据库放这里，挂 volume 才能持久化（容器删了，账单还在）
VOLUME ["/app/data"]
EXPOSE 8501

# ---------- 健康检查：slim 里没有 curl，用 python 自带的 urllib，省一个依赖 ----------
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health').read().strip()==b'ok' else 1)"

# --server.address=0.0.0.0 必须：否则容器外访问不到
#
# 启动前先灌一次示例数据：考核要求「评审无需自行构造数据即可跑通主流程」，
# 否则评审 docker compose up 之后看到的是 0 笔的空库，统计和预算都是空的。
# 灌数据是幂等的（按 时间+金额+类别+商户 判重），重复启动不会翻倍；
# 锚点固定成 2026-12-02 是为了和仓库里的 sample_transactions.csv 完全一致。
# 灌库失败不拦启动：没数据的应用也还能用，总比起不来强。
CMD ["sh", "-c", "python scripts/generate_sample_data.py --anchor 2026-12-02 --import || true; exec streamlit run app/ui/main.py --server.address=0.0.0.0 --server.port=8501"]
