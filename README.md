# 反谱 · 社区室内植物交换标签误贴复核

五岔植物交换会在三个货架保管临时寄养的盆栽。半天里跨架换位多，旧纸标常按相似外观猜写，同一来源分出的盆容易有人只改一盆，原交换凭条也可能被拿错。底库登记捐带来源和实物，值班员核对当前标签与可见叶形，独立审核员确认全来源的更正单。

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://127.0.0.1:18639/health
docker compose down -v --remove-orphans
```

网关 18639，FastAPI 19639，PostgreSQL 18139。Python 3.11 加 scikit-learn，PostgreSQL 保存队列，Redis 维护心跳。HTTP 契约 `/openapi.json`。本机可在 `backend` 安装 requirements 配置 `DATABASE_URL`、`REDIS_URL`、`JWT_SECRET`、`PROJECT_ID`，运行 `uvicorn main:app` 与 `python -m core.queue_worker`。示例启用 `SEED_DEMO`，三账户 admin、operator、viewer，口令分别为 admin-wangxu-demo、operator-wangxu-demo、viewer-wangxu-demo。管理员录来源和核签，操作员录盆栽与实际可见叶形，viewer 读取校对结果。演示信息均为虚构。

1. 09:00 查来源 `ORG-MAPLE`，同卡压印有 `POT-A17` 与 `POT-A18` 两盆。
2. 09:15 发现 `TAG42-A` 和 `TAG42-B` 命名疑问，录当前值以及叶片比例、厚度和边缘变化。
3. 09:20 将两条报警分别送 QDA，查与来源卡类别 `fern` 一致的概率。
4. 09:35 值班员通过实物交换存根 `STUB-104` 与来源徽记 `DON-M04` 留证。
5. 09:45 添加当前来源每盆的完整更正行，不允许带入另外一张来源单。
6. 10:10 主管首签 `ACT-011`，旧标签、使用的分类证据和最新标签全部留档。

每类至少 8 条样本，对叶片比例、相对厚度和边缘起伏做标准化后训练正则化二次判别模型 QDA，`reg_param=.2`。输出含三类概率、参考计数和训练 SHA-256。签更正时，最高概率类别必须等于独立见证来源且概率至少 0.70。此工具只处理虚构植物寄存标识。状态及类型枚举见迁移 010/020、`domain/origins.py` 和 `domain/board.py`。许可证见 LICENSE。

### 周六换盆会 · 整批交班与判分

值班员在开场前把全部待签（`open`）报警一次性封成交班单，主管按来源回查核对名单、补签名单和每条判分。交班不新增录入入口：报警仍走 `POST /pots/{pot}/alerts`，参考仍走 `POST /shape-references`，更正仍走 `POST /origins/{origin}/board-updates`；交班只复用同一套 QDA（同标准化、`reg_param=.2`、同一参考 SHA-256）做一次批量评分。

- `POST /handover-batches`（`operator`/`admin`；别名 `POST /handovers`、`/shift-handovers`、`/handover`、`/alerts/handover`）：封单。请求体可选 `verify_limit`（默认且上限 45）、`origin`（只交一个来源线）、`as_of`（截止时间）与 `ref`/`idempotency_key`；也可用 `Idempotency-Key` 头。
- `GET /handover-batches/{id}`（任意已登录角色；别名 `/handovers/{id}`、`/shift-handovers/{id}`、`/handover/{id}`）：返回封单头、`scoring`（模型参数、权重、参考数、样本哈希）、`counts`、全量 `items`（每条含三类概率、综合 `score`、组成分量、排名与名单标记）、`verification`（核对名单，按判分取前 45）与 `supplement`（补签名单：QDA 最高类等于来源生长型且概率 ≥0.70，即现有更正入口可直接受理的证据），以及 `by_origin` 分组；`?origin=ORG-...` 只回查一个来源的完整判分。
- `GET /handover-batches`（可带 `?origin=`）与 `GET /origins/{origin}/handover-batches`：列出交班单/按来源回查所有涉及该来源的交班单及过滤后的明细。

判分 `score = 0.55·P(来源生长型) + 0.25·P(最高类) + 0.20·(最高概率−次高概率)`，越高越优先送实物核对；强且与来源一致的读数排在靠边读数之前，使 120 盆中 36 盆真需换签时核对名单不超过 45 盆、漏检不超过 3 盆。交班单在封单事务内把每条报警的结论快照到 `handover_items`：之后晚到的旧报警不进入已封单据，已签更正（报警转 `replaced`）保持封单时的原结论，新批次只收当前 `open` 报警。相同 `Idempotency-Key`、单据 `ref` 或同一报警集合的内容指纹重试/恢复都返回同一张交班单（重放返回 200），不会产生第二张。600 条报警同批封单并返回全部可回查明细在本机实测约 1 秒内，API 进程峰值常驻内存约 170 MiB。

## 目录结构

```text
├── backend/                     FastAPI 应用、业务处理和后台任务
│   ├── main.py                  应用入口，注册 API 路由并在启动时执行数据库迁移
│   ├── Dockerfile               构建 API 和 worker 共用的 Python 镜像
│   ├── requirements.txt         Python 依赖清单
│   ├── core/                    运行配置、权限、数据库、审计与任务队列
│   │   ├── config.py            读取数据库、Redis 和应用运行配置
│   │   ├── auth_routes.py       登录和身份查询接口
│   │   ├── jobs.py              后台任务入队与状态查询
│   │   └── queue_worker.py      从 PostgreSQL 取任务，执行后记录结果并更新 Redis 心跳
│   ├── domain/                  植物交换来源、盆栽标签识别、全批覆盖复核与更正
│   │   ├── routes.py            业务 API 的路由入口
│   │   ├── origins.py           登记盆栽的捐带及分株来源
│   │   ├── shape_classifier.py  按叶形特征辅助识别误贴标签
│   │   ├── coverage.py          检查更正是否覆盖同来源的盆栽
│   │   ├── alerts.py            登记实际盆栽与标签不一致的观测
│   │   ├── handover.py          整批交班封单、批量 QDA 判分、核对/补签名单与幂等快照
│   │   ├── handover_routes.py   交班单封单、明细与按来源回查接口
│   │   ├── tasks.py             为 worker 注册本项目的异步任务
│   │   └── seed.py              准备业务演示数据
│   ├── migrations/              按编号执行的 PostgreSQL 迁移，覆盖盆栽库存、叶形复核、更正单与交班单
│   │   └── 001_core.sql         创建账号、审计事件和任务队列表
│   │   └── 040_handover.sql     交班单与交班明细（名单、判分快照、幂等指纹）
│   └── scripts/                 演示环境初始化命令
│       └── seed_demo.py         初始化演示账号并导入业务样例
├── gateway/                     Nginx 网关配置
│   └── default.conf             转发 HTTP 请求到 API，并限制登录频率
├── .env.example                 本地启动所需的环境变量示例
└── docker-compose.yml           编排网关、API、worker、PostgreSQL 与 Redis
```
