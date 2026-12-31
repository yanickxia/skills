# DTK v5 OpenAPI reference

这是一份常用接口导航，不替代实例生成的契约。以下任何参数、枚举、最大值和可用性与文档不一致时，以目标实例 `/openapi.json` 的 `show` 输出为准。主要参考：[REST API 指南](https://github.com/Evil0ctal/Douyin_TikTok_Download_API/blob/main/documents/zh/11-api.md) 与 [下载/资料库](https://github.com/Evil0ctal/Douyin_TikTok_Download_API/blob/main/documents/zh/08-downloads-and-library.md)。

## 1. OpenAPI 客户端

| 命令 | 作用 | 网络请求 |
|---|---|---|
| `scripts/dtk-api spec [--refresh] [--output spec.json]` | 显示版本和 operation 数，或保存完整 spec | 公开 `GET /openapi.json` |
| `scripts/dtk-api list [FILTER] [--json]` | 列出或搜索 operation | 仅读取 spec |
| `scripts/dtk-api show OPERATION [--full]` | 展开参数、body；`--full` 加响应 | 仅读取 spec |
| `scripts/dtk-api schema NAME` | 展开 component schema | 仅读取 spec |
| `scripts/dtk-api call OPERATION [...]` | 调用任意 operation | 实际 API 请求 |
| `scripts/dtk-api --openapi spec.json list` | 离线使用本地 spec | 无 |

`OPERATION` 是完整 operationId 或 `'METHOD /path'`。常用请求 schema 可直接检查：`ParseRequest`、`DownloadRequest`、`TranscriptionRequest`。完整参数：

```text
--path-param NAME=VALUE   路径模板参数
--query NAME=VALUE        查询参数
--field NAME=VALUE        JSON body 的一个字段
--body JSON|@FILE|@-      完整 JSON body
--output FILE             流式保存响应，原子替换目标文件
--follow                  对 202 + data.task_id 轮询任务
--follow-timeout SECONDS  本地轮询总时限，默认 90
--poll-interval SECONDS   轮询间隔，默认 1
```

环境变量：`DTK_BASE_URL`、`DTK_API_KEY`、`DTK_LANG`（默认 `zh`）、`DTK_TIMEOUT`（默认 30 秒）、`DTK_SPEC_TTL`（默认 300 秒）、`DTK_OPENAPI`、`DTK_OPENAPI_CACHE`。

- `DTK_BASE_URL` 是服务根地址，例如 `https://dtk.vnet.yanick.site` 或 `https://dtk.example.com`，不以 `/api/v1` 结尾。
- 若 `--query wait=N`，HTTP timeout 应大于 N 和代理开销，例如 `DTK_TIMEOUT=$((N+15))`；服务端 `wait` 最大值从 spec 读取，超限时不会自动缩短。
- OpenAPI 缓存只含公开 spec，不含 API key。读取 spec 和跨 origin 重定向不会传 key。
- 只有公开 spec 的截断/传输失败会做最多 3 次安全重读；实际 API 请求（包括可能提交任务的 GET）不自动重试。
- query/path 中的布尔值编码为小写 `true/false`；数组按 OpenAPI 默认 form/explode 形式成为重复 query key；body 数组/对象仍是 JSON。
- spec 不支持远程 `$ref`，需要本地 `#/...` 引用；DTK 自己生成的 spec 满足这一点。

## 2. 鉴权与统一响应

程序使用：

```http
X-API-Key: dtk_...
Content-Type: application/json
```

服务端也接受 `Authorization: Bearer ...`，本脚本选择 `X-API-Key`。控制台 session cookie 不用于自动化。

所有版本化 JSON 响应（包括失败）使用统一信封：

```json
{
  "success": true,
  "data": {},
  "error": null,
  "meta": {"request_id": "..."}
}
```

只按稳定的 `error.code` 分支，不按可翻译的 `error.message`。`meta`、`data` 将来可能新增字段，客户端只读取需要的字段。排障保留响应头 `X-Request-ID` 和 `X-Response-Time-Ms`。

### Scope

| Scope | 主要用途 |
|---|---|
| `douyin:read` | 抖音内容任务和抖音链接 `/parse` |
| `tiktok:read` | TikTok 内容任务和 TikTok 链接 `/parse` |
| `archive:read` | 本地归档读取 |
| `archive:export` | 归档导出 |
| `media:read` | 下载记录和已存文件读取 |
| `media:write` | 发起、置顶、取消下载以及删除已存文件 |
| `transcription:read` | 转写记录和文本读取 |
| `transcription:write` | 发起、取消和删除转写；包含读取 |
| `identity:manage` | 身份池，以及 `identity` / `explain` 参数 |
| `admin` | 全部 |

部分管理操作还要求账号角色。角色次序：`demo < viewer < operator < admin`；key 的 scope 与账号角色是两道独立检查。读取 task 所需 scope 与创建该任务时相同。

## 3. 内容、任务与工具

`{platform}` 只接受 `douyin` 或 `tiktok`，并必须与链接/ID 的平台一致。实际能力以 `GET /api/v1/system/capabilities` 为准。

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/parse` | 识别并读取受支持链接、短链、整段分享文案 |
| POST | `/api/v1/tasks/batch` | 批量链接，最多 50 条，独立任务/结果 |
| GET | `/api/v1/tasks/{task_id}` | 任务状态和结果，可安全重复轮询 |
| DELETE | `/api/v1/tasks/{task_id}` | 取消尚未运行的任务，不删除记录 |
| GET | `/api/v1/tasks/{task_id}/events` | SSE 任务事件流 |
| GET | `/api/v1/{platform}/video` | 单个视频或图集；`url` 或 `aweme_id` |
| GET | `/api/v1/{platform}/video/comments` | 顶层评论，游标分页 |
| GET | `/api/v1/{platform}/video/comments/replies` | 评论回复，`comment_id` + 作品参数 |
| GET | `/api/v1/{platform}/video/related` | 相关推荐，一次一批 |
| GET | `/api/v1/{platform}/user` | 作者资料；`url` 或 `sec_user_id` |
| GET | `/api/v1/{platform}/user/posts` | 作者作品列表 |
| GET | `/api/v1/{platform}/user/likes` | 作者喜欢列表；可能要求登录身份 |
| GET | `/api/v1/{platform}/user/reposts` | 转发作品，TikTok |
| GET | `/api/v1/{platform}/user/followers` | 粉丝列表，TikTok |
| GET | `/api/v1/{platform}/user/following` | 关注列表，TikTok |
| GET | `/api/v1/{platform}/user/mixes` | 作者合集/播放列表 |
| GET | `/api/v1/{platform}/mix/posts` | 合集内容，按 `mix_id` |
| GET | `/api/v1/{platform}/user/collections` | 收藏夹列表；平台与身份约束见 capabilities |
| GET | `/api/v1/{platform}/collection` | 单个收藏夹详情 |
| GET | `/api/v1/{platform}/collection/posts` | 收藏夹中的作品 |
| GET | `/api/v1/{platform}/user/bookmarks` | 收藏作品；通常需指定本人身份 |
| GET | `/api/v1/{platform}/music` | 音乐详情 |
| GET | `/api/v1/{platform}/music/posts` | 使用该音乐的作品 |
| GET | `/api/v1/{platform}/hashtag` | 话题详情 |
| GET | `/api/v1/{platform}/hashtag/posts` | 话题作品，TikTok |
| GET | `/api/v1/{platform}/search/posts` | 作品搜索，TikTok，通常需登录 |
| GET | `/api/v1/{platform}/search/users` | 账号搜索，TikTok |
| GET | `/api/v1/{platform}/live` | 直播间和拉流地址 |
| GET | `/api/v1/{platform}/live/status` | 多场直播状态，`live_ids` 逗号分隔 |
| GET | `/api/v1/{platform}/live/ranking` | 观众榜，抖音 |
| GET | `/api/v1/{platform}/trending` | 热榜，抖音 |
| GET | `/api/v1/tools/parse-url` | 仅识别 URL，不抓平台数据 |
| POST | `/api/v1/tools/parse-batch` | 批量识别文字中的链接/ID |
| POST | `/api/v1/tools/sign` | 给平台 API URL 签名，通常仅排障使用 |
| POST | `/api/v1/tools/decode` | 解读签名参数 |
| GET | `/api/v1/system/status` | 版本、组件、身份池与存储状态 |
| GET | `/api/v1/system/capabilities` | 平台支持能力与身份限制 |

批量 body 示例（先 `schema BatchRequest` 核对实例版本）：

```json
{
  "items": [
    {"url": "https://v.douyin.com/example/", "include_raw": false},
    {"url": "https://www.tiktok.com/@user/video/7123456789012345678"}
  ]
}
```

每批最多 50 条，不支持 `?wait=`；逐项跟踪 task ID。批量接受不表示每条都成功，检查 `submitted`、`rejected` 和每项 error。

## 4. 归档与下载

### 归档常用操作

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/archive` | 本地归档搜索，`cursor` + `limit` |
| GET | `/api/v1/archive/stats` | 归档统计 |
| GET | `/api/v1/archive/{platform}/{content_id}` | 单个归档作品及媒体清单 |
| GET | `/api/v1/archive/export` | NDJSON 导出，需 `archive:export`，用 `--output` |
| POST | `/api/v1/archive/export` | 导出选中作品，body 为 ContentSelection |
| POST | `/api/v1/archive/recheck` | 重检作品可用性；每项消耗上游请求 |
| POST | `/api/v1/archive/backfill` | 作者历史回溯；每页一次真实上游请求 |
| GET/POST | `/api/v1/archive/collections` | 列出/创建归档合集 |
| PATCH/DELETE | `/api/v1/archive/collections/{collection_id}` | 改名/删除合集；后者不删作品 |
| POST | `/api/v1/archive/collections/{collection_id}/items` | 添加作品 |
| POST | `/api/v1/archive/collections/{collection_id}/items/remove` | 移除作品 |
| POST | `/api/v1/archive/delete` | 删除归档，默认连媒体一起删除；高风险 |

归档读取只查本地数据库，不消耗平台身份。`recheck` 和 `backfill` 则会产生真实平台请求，不属于零成本“本地读取”。`ContentRef.content_id` 用文字，不能用数字。

### 下载与文件

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/downloads` | 把作品媒体保存到 NAS media volume |
| GET | `/api/v1/downloads` | 下载列表，`limit` + `offset`，可按 state/q 等过滤 |
| GET | `/api/v1/downloads/{download_id}` | 状态、文件、digest、大小、实时 progress |
| GET | `/api/v1/downloads/{download_id}/files/{name}` | 读取 NAS 已存文件到调用方 |
| POST | `/api/v1/downloads/retry` | 从头重试已结束的下载，无跨任务断点续传 |
| DELETE | `/api/v1/downloads/{download_id}` | 取消下载，不删除已存文件 |
| DELETE | `/api/v1/downloads/{download_id}/files` | 删除 NAS 文件、保留下载记录；高风险 |
| POST | `/api/v1/downloads/{download_id}/pin` | 置顶/取消置顶，防止容量清理 |
| POST | `/api/v1/downloads/deduplicate` | 删除重复下载，可能删除 NAS 文件；先核对计划 |
| GET | `/api/v1/downloads/storage` | 媒体存储用量 |

下载状态：`queued`、`running`、`done`、`partial`、`failed`、`cancelled`。只有 `done` 是全部计划文件完成；`partial` 可能有可用文件但存在缺项。已清理的记录可能 `on_disk=false`，不应误报为“从未下载”。`progress=null` 只表示没有可用实时进度，不等于没有进展。

下载 body：

```json
{
  "platform": "douyin",
  "content_id": "7123456789012345678",
  "skip_existing": true
}
```

也可用 `{"url":"完整作品 URL"}`。短链接必须先 `/parse`；发布为 202 时保留 `download_id` 与 `task_id`。同作品的进行中请求可能合并；已存在记录时可能直接 HTTP 200。不要假设每个成功提交都返回新任务。

### 转写

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/transcriptions` | 对已落盘视频发起离线转写 |
| GET | `/api/v1/transcriptions` | 转写列表和搜索 |
| GET | `/api/v1/transcriptions/{transcription_id}` | 转写文本和元数据 |
| DELETE | `/api/v1/transcriptions/{transcription_id}` | 取消未完成转写，不删已完成文本 |
| POST | `/api/v1/transcriptions/delete` | 删除已结束转写记录，不删视频 |

body：`{"download_id":"uuid","normalize":true,"refresh":false}`。默认 normalize 将口语数字转换为阿拉伯数字。`refresh=true` 强制重新计算，不要作为默认参数。

## 5. 游标、成本与特殊参数

### 分页

- 平台列表与归档游标是**不透明字符串**。读取同步结果 `.data.cursor` / `.data.has_more`，轮询任务则再进入一层；发送下一页时保持不变。
- 无游标或 `has_more=false` 即停止。改变 count、过滤条件后不复用旧游标。
- 本地下载/转写列表常用 `limit` + `offset`，与游标不是同一模型；具体看 `show`。
- 不自动无限翻页。让用户确认页数/条数，特别是作者历史、评论和搜索。

### 高开销或敏感参数

| 参数 | 影响 |
|---|---|
| `refresh=true` | 绕过任务合并和缓存，强制真实上游请求 |
| `include_raw=true` | 附加原始平台载荷，单条也可能数百 KB，列表更大 |
| `identity=<uuid>` | 固定身份；要求 scope/角色，绕过正常轮换，且不使用普通缓存 |
| `proxy=<url>` | 更换上游出口；由实例安全设置控制，可能导致出口与 cookie 不匹配 |
| `explain=true` | 返回签名 URL、headers 和 cookie，属于敏感排障数据 |
| `callback_url` | 让实例发出 webhook；受 SSRF 安全设置限制，不是默认通知方式 |

结果的 signed CDN URL 可能要求特定 Referer、绑定身份会话并很快过期。需要可靠文件时使用 `/downloads`，不要把 CDN URL 当永久链接，也不要把身份 cookie 复制出来手工下载。

## 6. 错误处理决策

HTTP 状态、`success`、任务内 `state/error` 三层都要检查。常见稳定 code：

| Code | 决策 |
|---|---|
| `INVALID_URL` / `UNSUPPORTED_CONTENT` / `INVALID_PARAM` | 修改输入，不原样重试 |
| `UNAUTHENTICATED` / `FORBIDDEN_SCOPE` | 修正 key、角色或 scope；不要伪装成空结果 |
| `CONTENT_PRIVATE` / `MEDIA_WITHHELD` | 内容或媒体不可读，不绕过访问限制 |
| `NOT_FOUND` | 资源不存在或不可见 |
| `TASK_NOT_FOUND` | 结果可能过期；停止轮询，需要时重新提交 |
| `NOT_CONFIGURED` | 可选组件未部署；重试无意义 |
| `UPSTREAM_CHANGED` | 上游响应结构变化，保留 request_id 反馈 |
| `IDENTITY_LOGIN_REQUIRED` | 需要登录身份，普通重试无效 |
| `RATE_LIMITED` / `QUEUE_FULL` | 遵守 retry_after 后重试，控制并发 |
| `IDENTITY_POOL_EXHAUSTED` / `ENDPOINT_CIRCUIT_OPEN` | 等待身份池/熔断恢复 |
| `UPSTREAM_RISK_CONTROL` / `SIGNING_FAILED` | 可退避重试；持续出现则检查实例健康，不高速打满身份 |
| `UPSTREAM_UNREACHABLE` | 检查 NAS 出网/代理；单纯等待未必修复 |
| `DOWNLOADER_UNAVAILABLE` / `TRANSCRIBER_UNAVAILABLE` | 检查已配置 sidecar，区别于 NOT_CONFIGURED |
| `INTERNAL` | 可退避重试；排障附 X-Request-ID |

轮询任务时错误位于 `.data.error`，通常另有 `retryable`。顶层失败信封和 HTTP `Retry-After` 提供等待信息。客户端刻意不自动重放提交请求：连接中断时无法仅凭异常判断服务端是否已接受任务。

## 7. 管理接口发现

用户、API key、身份、代理、设置、审计、监控、watchlist、备份恢复等完整 operation 不需要背下来：

```bash
scripts/dtk-api list identities
scripts/dtk-api list settings
scripts/dtk-api list backup --json
scripts/dtk-api show 'POST /api/v1/admin/backup/restore' --full
```

只读列表和真正变更必须分开。对管理写操作，先向用户明确目标、影响和回滚方式；然后 `show` 核对当前实例的 required fields。身份 cookies reveal/export、备份恢复、设置 reset 和批量 watchlist pause 都不能被“诊断”名义隐式触发。
