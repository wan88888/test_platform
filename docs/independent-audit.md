# 独立审计存储部署与核验

业务库保存可查询的事件和归档状态，每个事件有独立 UUID。事务提交后，业务进程把审计快照发往独立服务。服务在本地持久化卷上串行追加，使用 HMAC-SHA256 绑定序号、事件 UUID、前一条签名及完整快照，另存签名链头。相同 UUID 与相同内容可以重投，同一 UUID 不同内容会被拒绝。服务只提供追加、核验和摘要比对接口，业务端不能通过接口读取原文、修改或删除历史。

## 审计主机

每个业务环境使用独立目录、密钥和令牌。部署在独立主机或独立安全域，使用专用非特权账号。审计主机无需业务库、Django 配置或业务代码。只需复制空的 `apps/__init__.py`、`apps/governance/__init__.py` 和 `apps/governance/ledger.py`，保留目录结构。可使用项目所固定的 Uvicorn 版本作为 WSGI 容器。

由密钥管理系统提供至少 32 个随机字节的二进制签名密钥文件，仅审计服务账号可读，单独备份，禁止挂载到业务容器。另生成至少 32 个字符的高熵专用令牌，注入两端的 `AUDIT_STORE_TOKEN`。不要在命令行参数、版本库或日志中记录令牌。以下命令仅在审计端执行，示例使用反向代理终止 TLS。

```bash
umask 077
export AUDIT_STORE_DIR=/var/lib/testhub-audit
export AUDIT_STORE_KEY_FILE=/run/secrets/testhub-audit-key
# 仅在首次建立空库时执行
python -m apps.governance.ledger init
# 由进程管理器托管，重启时直接启动服务
python -m uvicorn apps.governance.ledger:application --interface wsgi --host 127.0.0.1 --port 8099
```

将持久化目录放在该主机本地磁盘，仅审计服务可写。生产反向代理应仅允许业务网段通过 HTTPS 访问 POST /append、/compare 和 /verify，保留 Authorization 和 Content-Length，禁止缓存，限制并发与请求体大小。业务端验证服务器证书且禁止重定向。使用内部 CA 时配置受信任证书包。定期轮换访问令牌，签名密钥不能直接覆盖，换签前应封存旧账本、旧密钥及检查点，并制定可复验的迁移方案。

## 业务端与上线

在 Web、调度器和 Celery 上设置 `DEBUG=False`、`AUDIT_STORE_URL=https://audit.example.internal` 及专用令牌。业务端不配置签名密钥。先部署审计服务，再备份业务库并在低流量窗口执行以下命令。

```bash
python manage.py check --deploy
python manage.py migrate
python manage.py sync_audit_archive --save-checkpoint /secure-export/initial.json
python manage.py sync_audit_archive --verify-only --checkpoint /secure-export/initial.json
```

首次同步将历史事件按当前内容归档，无法证明归档前的内容。检查点为记录总数和链头签名，文件必须使用新路径。核验通过后将它复制到业务和审计服务均无权覆盖的异地只读或 WORM 存储。定期在受控运维环境执行下列检查，非零退出应告警。

```bash
python manage.py sync_audit_archive --verify-only --checkpoint /secure-export/previous.json --save-checkpoint /secure-export/current.json
```

审计端可独立执行 `python -m apps.governance.ledger verify`。定期用 SQLite 在线备份或停服快照做异地不可变备份。备份、密钥和检查点分开保管并演练恢复。检查点可识别整个库回滚至该检查点之前，不能发现最后一次检查点之后两个存储同时回滚。部署原则参考 [OWASP 日志安全指南](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)。

## 异常处理与边界

- 审计端不可用、未配置或超时时，业务请求可继续，事件留在业务库待归档，服务记录错误。统一调度器每分钟最多补投 100 条。未启用调度器时安排定期执行 `python manage.py sync_audit_archive`。监控待归档数、投递错误、磁盘空间和核验结果。待归档记录在独立端确认前仍可能被业务库管理员更改或删除。
- 系统管理员访问 `GET /api/governance/audit/archive/` 查看配置模式和待归档数，追加 `?verify=1` 可核验全链及业务快照。项目管理员只能查看其项目事件及归档状态。页面核验不读取外部检查点。核验覆盖 UUID、时间、操作者、项目、资源、动作、方法、状态和详情，不含业务自增主键和回执时间。全量核验有开销，并发写入可能导致暂时的计数差异，请在低流量窗口复核。
- 出现冲突或校验失败时，先保全两端库、检查点与运维日志，暂停写入并独立核验。不要清空重建或直接修改回执。若切换归档服务，应迁移原有账本及对应密钥并核验，空库不会自动补齐已确认记录。
- 独立服务防止业务账号改写已归档记录。掌握业务令牌的人仍可追加，控制审计主机与密钥的人也可能重写数据。签名链提供篡改检测，硬件级不可变留存需另设外部存储。审计范围见[项目权限说明](project-permissions.md)，平台外的 ADB 操作、直接 SQL 和未产生审计事件的操作不会由该服务自动捕获。
- 调试且未指定远端时，默认目录为 `.local/audit-archive/`。如需保留旧版 SQLite 数据库的归档，新建 PostgreSQL 开发库时请配置 `DEBUG_AUDIT_DIR=.local/audit-archive-full`，避免写入旧账本。已有审计索引的库应保持原账本和签名文件配套。它们同属开发账号，不能提供生产级权限隔离。测试配置使用进程独立的临时目录。
