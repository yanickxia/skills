---
name: douyin-tiktok-api
description: 通过自部署 Douyin_TikTok_Download_API（DTK）v5 的 OpenAPI/REST 接口解析抖音或 TikTok 分享链接，读取作品、作者、评论、合集、音乐、话题、搜索与直播数据，管理异步任务，将媒体保存到 NAS、取回已存文件、离线转写视频、查询归档及实例健康。用户提到 nas-home 的 DTK、抖音/TikTok 无水印下载、作品解析、批量采集、视频转写或 `/api/v1/...` 时使用；不是通用网页搜索或第三方 TikHub API。
---

# Douyin / TikTok OpenAPI（DTK v5）

## 目标与边界

使用用户自部署实例的 `/openapi.json` 发现真实接口，再调用 `scripts/dtk-api`。本 skill 以 **DTK v5** 为基线（已用 5.2.1 的 128 个操作验证发现流程），但不把该操作数作为兼容性判断：每次以目标实例的 spec 为准。

`nas-home` 是 SSH 部署线索，实际 API 通过本实例的反向代理域名访问。默认按用户环境读取：

```bash
export DTK_BASE_URL="https://dtk.vnet.yanick.site"  # 按实际域名、端口和反向代理调整；不含 /api/v1
export DTK_API_KEY="<DTK 控制台 API Keys 页面创建的 key>"
export DTK_LANG="zh"
# 可选：HTTP 超时、spec 缓存秒数、固定本地 spec
# export DTK_TIMEOUT="30"
# export DTK_SPEC_TTL="300"
# export DTK_OPENAPI="/path/to/openapi.json"
```

- 优先复用用户已有的环境变量或 secret manager；不要把 key 写进仓库、命令输出、任务交接或 URL。没有 key 时请用户配置，不自动创建管理员或高权限 key。
- `DTK_OPENAPI` 主要用于离线检查；设置它后 `list/show/schema` 不访问网络。`call` 仍需 `DTK_BASE_URL`。实例升级后用 `spec --refresh`，不要长期使用旧快照猜测接口。
- 如果 spec 中没有 `POST /api/v1/parse`，先确认是否为 v4 或其他版本，不能套用本文件的 v5 异步模型。可用通用 `list/show/call` 调查，但 unknown version 不宣称已验证。
- 以下命令从本 skill 目录执行；其他工作目录使用 `scripts/dtk-api` 的绝对路径。只需要 Python 3 标准库；`jq` 仅在用户选择过滤 JSON 时需要。

## 先发现，再调用

```bash
scripts/dtk-api spec --refresh                 # 版本、operation 数、spec 来源
scripts/dtk-api list video                    # 按路径、ID、摘要、tag 过滤
scripts/dtk-api list download --json
scripts/dtk-api show 'GET /api/v1/{platform}/video'
scripts/dtk-api show 'POST /api/v1/parse' --full
scripts/dtk-api schema ParseRequest
scripts/dtk-api call 'GET /api/v1/auth/me'    # 验证 key、角色、scope 和限额
```

`list` 列出全部操作，`show` 展开 `$ref` 后的参数和 JSON body，`schema` 查看组件；不熟悉的接口必须先 `show`，不要猜字段。operation 选择器使用精确的 operationId 或 `'METHOD /path'`。

通用调用形式：

```bash
scripts/dtk-api call 'GET /api/v1/{platform}/video' \
  --path-param platform=douyin \
  --query aweme_id='7123456789012345678' \
  --query wait=10 \
  --follow

scripts/dtk-api call 'POST /api/v1/parse' \
  --field url='完整的分享文案或 https://v.douyin.com/.../' \
  --field include_raw=false \
  --query wait=10 \
  --follow
```

- `--path-param` / `--query` / `--field` 可重复，类型由 OpenAPI 决定；布尔值写 `true` / `false`，数组和对象写 JSON。作品 ID 始终是字符串，不能转为 JS Number。
- 完整 body 用 `--body '{"url":"..."}'`、`--body @body.json` 或 `--body @-`；不能和 `--field` 混用。
- URL、分享文案、游标等值必须作为单个 shell 参数引用；脚本负责 URL 编码，禁止手动拼接含 secret 的 URL。
- `--output FILE` 以临时文件 + rename 流式保存响应，适合媒体、NDJSON 和大结果。不能与 `--follow` 同用；异步结果应在后续单独调用中保存。
- spec 请求永不携带 API key；API 请求使用 `X-API-Key`。跨 origin 重定向会被拒绝，以免泄露 key。

## 任务模型：不要在 202 时重复提交

数据接口通常先返回 `202 success=true data.task_id`。使用 `--follow` 轮询 `GET /api/v1/tasks/{task_id}`，直到 `done` / `failed`；`?wait=10` 只是让服务端先等，并不保证完成。

结果路径取决于返回方式：

- 等待后直接完成（HTTP 200）：业务结果在 `.data`。
- 轮询后的任务完成：业务结果在 **`.data.data`**，游标等元数据可在 `.data.result_meta`。
- 读取任务的 HTTP 请求可以是 200 且 `success=true`，但任务自身 `.data.state="failed"`；必须检查 `.data.error`。

退出码：`0` 成功，`1` API/任务失败，`2` 参数、发现或传输错误，`3` 轮询超时但任务仍在运行，`130` 用户中断。`3` 或轮询断线时保留 `task_id` 续查，**不要重新提交**。网络错误发生在提交响应之前时结果不明，先查已有任务/下载/归档，也不要盲目重放 POST。

典型续查：

```bash
scripts/dtk-api call 'GET /api/v1/tasks/{task_id}' \
  --path-param task_id="$TASK_ID" \
  --follow --follow-timeout=90
```

不要把 `--follow-timeout` 当成服务端任务取消时间；它只停止本地等待。

## 常用流程

### 1. 解析分享链接或整段口令

```bash
scripts/dtk-api call 'POST /api/v1/parse' \
  --field url="$SHARE_TEXT" --query wait=10 --follow
```

短链、作品页、作者页和分享文案优先走这里。需要“有没有变化”时才加 `--query refresh=true`；它会绕过缓存和任务合并并真实消耗身份。默认不要 `include_raw=true`，原始平台响应可能非常大。

### 2. 评论和列表翻页

```bash
scripts/dtk-api call 'GET /api/v1/{platform}/video/comments' \
  --path-param platform=douyin --query aweme_id="$CONTENT_ID" \
  --query count=20 --query wait=10 --follow
```

下一页原样传响应返回的 `cursor`。游标不透明：不要解析、加一或跨过滤条件复用；没有 cursor 或 `has_more=false` 即停止。不要未经用户确认自动抓取“全部”页。

### 3. 下载到 NAS，并可选取回当前电脑

```bash
# 非短链可直接提交；skip_existing 适合重复任务
scripts/dtk-api call 'POST /api/v1/downloads' \
  --field url="$POST_URL" --field skip_existing=true
```

下载接口不展开 `v.douyin.com` / TikTok 短链。遇到短链先做 `/parse`，再从解析结果取得 `platform` 和字符串 `content_id`，改用：

```bash
scripts/dtk-api call 'POST /api/v1/downloads' \
  --field platform=douyin --field content_id="$CONTENT_ID" \
  --field skip_existing=true
```

提交响应的 `data.download_id` 和 `data.task_id` 用途不同；任务排队不等于文件已落盘。轮询任务后再查记录，只有记录 `state=done`、`on_disk=true` 且文件列表存在时才声称下载完成。`partial` 要如实报告缺项。

```bash
scripts/dtk-api call 'GET /api/v1/downloads/{download_id}' \
  --path-param download_id="$DOWNLOAD_ID"

# name 必须逐字取自下载记录的 files[].name
scripts/dtk-api call 'GET /api/v1/downloads/{download_id}/files/{name}' \
  --path-param download_id="$DOWNLOAD_ID" --path-param name="$FILE_NAME" \
  --output "./dtk-${CONTENT_ID}-${FILE_NAME}"
```

`POST /downloads` 把媒体写入 **NAS 的 media volume**；最后的 files GET 才把已存文件传到当前执行环境。推荐优先后者唯一命名，避免许多 `video.mp4` 相互覆盖。

### 4. 将已下载视频离线转写

```bash
scripts/dtk-api call 'POST /api/v1/transcriptions' \
  --field download_id="$DOWNLOAD_ID" --field normalize=true \
  --query wait=10
```

只接受已完成且视频仍在 NAS 上的下载。用提交返回的 transcription ID 查询：

```bash
scripts/dtk-api call 'GET /api/v1/transcriptions/{transcription_id}' \
  --path-param transcription_id="$TRANSCRIPTION_ID"
```

默认普通话模型转写为一整段文本，无说话人和时间戳。`NOT_CONFIGURED` 表示实例未装可选转写组件，重试无效。

### 5. 实例与能力检查

```bash
scripts/dtk-api call 'GET /api/v1/system/status'
scripts/dtk-api call 'GET /api/v1/system/capabilities'
```

能力差异、登录身份需求和游客降级以 `/system/capabilities` 与实际 spec 为准。常见限制见 [api-reference.md](api-reference.md)。

## 成本、安全与确认

- 解析、`refresh`、批量、分页、归档重检、作者回溯都会消耗真实上游请求和身份；下载还占磁盘，转写占 CPU。严格按用户指定的范围与数量，不把“查一下”扩展为全量采集。
- 优先最小 scope：`douyin:read` / `tiktok:read`、`archive:read`、`media:read` 等。管理员账号的 key 仍受自身 scope 限制。
- `DELETE`、归档/媒体删除、去重、身份导入退休、Cookie 导出或 reveal、代理、API key、用户、设置、watchlist、备份恢复等，必须得到用户对这些目标和后果的明确授权。不得用管理写操作“顺便修复”普通读取错误。
- `explain=true` 会返回已签名 URL、请求头和 Cookie，等同敏感凭据；除非用户明确排障要求，不使用、不展示、不落盘。
- 上游限制、私密内容和登录要求应如实返回；不要尝试绕过平台访问控制。只处理用户有权访问和保存的内容。
- 对 `RATE_LIMITED`、`QUEUE_FULL`、`IDENTITY_POOL_EXHAUSTED`、熔断等错误遵守 `retry_after` / `Retry-After`。客户端不会自动重放可能产生副作用的 POST。
- 最终回复区分“已接受/排队”“NAS 已完成”“已复制到本地”；报告实际 ID、状态、文件路径或稳定错误码，不只翻译 message。

更多端点、scope、body 与错误决策见 [api-reference.md](api-reference.md)。

## 验证

```bash
tests/static-validation.sh
```

离线测试使用本地模拟 OpenAPI 服务，覆盖参数编码、认证隔离、任务完成/失败/超时、文件输出和错误诊断。需要真实联调时先运行 `spec` 与 `auth/me`，随后只调用用户明确授权的小规模操作；不要对公开 demo 或 nas-home 自动执行写操作。
