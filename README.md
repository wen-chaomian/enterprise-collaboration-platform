# 企业协同平台

面向有售后维修和采购付款需求的企业。客服、维修、采购、财务和出纳使用各自的工作台，在同一笔业务上交接进度、材料与处理结果。

## 业务流程

| 场景 | 各角色如何协作 |
| --- | --- |
| 售后维修 | 客服登记客户与维修单，维修人员补充检测结果、图片和处理进度，客服跟进完结。 |
| 退货与线下订单 | 客服维护退货、物流、线下收款和开票记录。财务可按权限查阅维修、退货和线下订单。 |
| 采购付款 | 采购发起付款申请，财务审核，出纳登记付款结果及凭证。平台记录办理过程，实际转账由出纳另行完成。 |
| 其他协作 | 研发人员维护项目进展，各岗位使用知识库、岗位指引和备忘录。管理员管理账号、权限和备份。 |

## 本地启动

准备 Python 3.13、Docker Compose 和 OpenSSL。以下命令在项目根目录执行，适用于 macOS 或 Linux。请确认本机 5432 和 8801 端口可用。

### 1. 启动 PostgreSQL 18

首次安装时生成本机数据库密码。已有数据库请沿用原来的 `.local/pg_password`，新生成的密码无法解锁旧数据卷。

```sh
mkdir -p .local
if [ ! -e .local/pg_password ]; then
  (umask 077 && openssl rand -hex 24 > .local/pg_password)
fi
docker compose up -d --wait
```

### 2. 安装依赖并运行

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python backend/app.py
```

打开 [统一登录页](http://127.0.0.1:8801/work)。首次启动时，空库会自动建表，只创建管理员账号 `admin`，初始密码为 `123456`。请登录后立即改密，再按岗位创建账号。已有账号和密码不会被重置。

在 PyCharm 中打开项目根目录，解释器选择 `.venv/bin/python`，运行 `backend/app.py` 即可。后续启动只需确保数据库已运行。

### 3. 修改前端时重新构建

仓库已包含运行所需的前端资源。使用 Node.js 22.16 或兼容版本，在项目根目录执行以下命令更新资源。

```sh
npm ci --prefix frontend/workspace-ui
npm run build --prefix frontend/workspace-ui
```

构建后一起提交 Vue 源码及更新的静态资源。合同 PDF 渲染还需要 Node.js、上述依赖和可用的 Chrome 或 Chromium。

## 代码导航

| 位置 | 内容 |
| --- | --- |
| [backend](backend/) | FastAPI 与 Uvicorn 服务、业务模块、权限校验和文件处理 |
| [backend/migrations](backend/migrations/) | 使用 Alembic 管理 PostgreSQL 表结构，后端通过 SQLAlchemy 和 Psycopg 访问数据库 |
| [frontend/workspace-ui](frontend/workspace-ui/) | Vue 3、Vue Router、Element Plus 和 Vite 源码及构建脚本 |
| [frontend](frontend/) | 后端直接提供的网页与静态资源 |
| [compose.yaml](compose.yaml) | 本地 PostgreSQL 服务及持久化数据卷 |

## 数据与运行边界

- [本地配置](backend/local_pg.py) 将应用和数据库连接限制在本机，AI 使用模拟模式。此配置用于本地运行。
- 数据库使用 Docker 命名卷，停止时可运行 `docker compose stop`。删除数据卷会丢失数据库内容。
- 仓库不含本机密码、业务数据库、上传附件、历史合同和印章样本。迁移业务数据时需另行备份数据库与文件目录。
- 合同渲染所用 Noto 中文字体的版权与许可见 [OFL.txt](backend/modules/contracts/assets/fonts/OFL.txt)。
