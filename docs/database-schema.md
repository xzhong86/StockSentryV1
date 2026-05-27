# 数据库主要表说明

本文档记录 StockSentry 当前主要业务表的字段含义，避免后续开发时对字段语义产生偏移。

表定义以 [backend/app/models/entities.py](../backend/app/models/entities.py) 为准。SQLite 默认数据库文件为 `backend/stocksentry.db`，连接配置来自 `backend/.env` 中的 `DATABASE_URL`，未配置时使用 `sqlite:///./stocksentry.db`。

## 通用约定

- 表名使用 SQLModel 默认表名，即模型类名小写，例如 `Stock` 对应 `stock`，`HoldingHistory` 对应 `holdinghistory`。
- 多数用户私有数据表都通过 `user_id` 归属到 `user`。
- 股票相关数据通过 `stock_id` 关联到 `stock`。
- 带 `TimestampMixin` 的表拥有 `created_at` 和 `updated_at`，表示该行记录创建和最后更新的时间。
- JSON 字段在 SQLite 中以 JSON 文本形式保存，在模型中以 `dict` 或 `list` 使用。

## 枚举值

| 枚举 | 字段场景 | 可选值 |
| --- | --- | --- |
| `Market` | 股票市场 | `SSE`、`SZSE`、`BSE` |
| `AttentionLevel` | 关注等级 | `low`、`medium`、`high` |
| `TradeType` | 买卖方向 | `buy`、`sell` |
| `AlertSeverity` | 提醒严重度 | `info`、`watch`、`warning`、`critical` |
| `ReportType` | 报告类型 | `pre_market`、`midday`、`post_market`、`event` |
| `ReportStatus` | 报告状态 | `generating`、`completed`、`failed` |
| `AiStyle` | AI 分析风格 | `conservative`、`balanced`、`aggressive` |

## `user` 用户表

保存系统用户。前端和 HTTP API 不创建用户，用户通过后台工具创建。

| 字段 | 作用 |
| --- | --- |
| `id` | 用户主键 |
| `username` | 登录用户名，唯一 |
| `password_hash` | 登录密码哈希，不能保存明文密码 |
| `display_name` | 展示名称 |
| `email` | 邮箱 |
| `is_active` | 用户是否启用 |
| `created_at` | 用户创建时间 |
| `updated_at` | 用户资料最后更新时间 |

## `usersession` 登录会话表

保存登录 token 的哈希和有效期。

| 字段 | 作用 |
| --- | --- |
| `id` | 会话主键 |
| `user_id` | 关联 `user.id` |
| `token_hash` | 会话 token 哈希，唯一 |
| `expires_at` | 会话过期时间 |
| `revoked_at` | 会话被撤销的时间，空表示未撤销 |
| `created_at` | 会话创建时间 |

## `stock` 股票基础表

保存用户名下的股票基础信息。即使股票代码相同，不同用户的数据也通过 `user_id` 隔离。

| 字段 | 作用 |
| --- | --- |
| `id` | 股票主键 |
| `user_id` | 关联 `user.id`，表示这条股票记录属于哪个用户 |
| `ts_code` | Tushare 标准代码，例如 `000001.SZ` |
| `symbol` | 股票代码主体，例如 `000001` |
| `name` | 股票名称 |
| `market` | 市场，见 `Market` |
| `industry` | 所属行业 |
| `sw_l1_code` | 申万一级行业代码 |
| `sw_l1_name` | 申万一级行业名称 |
| `sw_l2_code` | 申万二级行业代码 |
| `sw_l2_name` | 申万二级行业名称 |
| `sw_l3_code` | 申万三级行业代码 |
| `sw_l3_name` | 申万三级行业名称 |
| `area` | 所属地区 |
| `list_date` | 上市日期 |
| `shares_outstanding` | 流通股本或相关股本指标 |
| `eps_ttm` | TTM 每股收益 |
| `revenue_ttm` | TTM 营收 |
| `net_income_ttm` | TTM 净利润 |
| `book_value_per_share` | 每股净资产 |
| `dividend_per_share` | 每股股息 |
| `roe` | 净资产收益率 |
| `fundamentals_updated_at` | 基本面数据更新时间 |
| `is_active` | 股票记录是否启用 |
| `created_at` | 股票记录创建时间 |
| `updated_at` | 股票基础信息最后更新时间 |

## `watchlistgroup` 关注分组表

保存关注池分组。

| 字段 | 作用 |
| --- | --- |
| `id` | 分组主键 |
| `name` | 分组名称，唯一 |
| `description` | 分组说明 |
| `sort_order` | 排序值 |
| `created_at` | 分组创建时间 |
| `updated_at` | 分组最后更新时间 |

## `watchlistitem` 关注池条目表

保存用户对某只股票的关注信息。项目交流中的“关注池页面”主要读取和维护该表。

| 字段 | 作用 |
| --- | --- |
| `id` | 关注条目主键 |
| `user_id` | 关联 `user.id` |
| `stock_id` | 关联 `stock.id` |
| `group_id` | 关联 `watchlistgroup.id` |
| `attention_level` | 关注等级，见 `AttentionLevel` |
| `focus_type` | 关注类型或关注方向 |
| `reason` | 关注原因，AI 分析应重点参考 |
| `tags` | 标签列表，JSON |
| `note` | 个人备注 |
| `analysis_report` | 个股分析报告或分析记录 |
| `ai_profile_id` | 关联 `aianalysisprofile.id` |
| `created_at` | 关注条目创建时间 |
| `updated_at` | 关注条目最后更新时间 |

## `holding` 当前持仓表

保存用户当前持仓。项目交流中的“持仓信息”通常指该表中的当前状态。

| 字段 | 作用 |
| --- | --- |
| `id` | 持仓主键 |
| `user_id` | 关联 `user.id` |
| `stock_id` | 关联 `stock.id` |
| `quantity` | 当前持仓数量 |
| `average_cost` | 当前平均成本价 |
| `broker` | 所在券商 |
| `trade_strategy` | 当前持仓对应的交易策略描述或策略类型文本 |
| `position_note` | 持仓备注 |
| `updated_at` | 当前持仓信息最后更新时间。持仓数量、成本、券商、策略、备注发生变化时更新 |

注意：

- 当前价格、当前市值、浮动盈亏、浮动盈亏比例不存入 `holding`，由行情数据和持仓数量/成本实时计算。
- 当持仓数量或平均成本发生变化时，旧的 `holding` 状态会先写入 `holdinghistory`，然后 `holding` 更新为新状态。

## `holdinghistory` 历史持仓快照表

保存旧持仓快照。每一行表示某次持仓数量或平均成本变化前的原持仓状态。

| 字段 | 作用 |
| --- | --- |
| `id` | 历史快照主键 |
| `user_id` | 关联 `user.id` |
| `stock_id` | 关联 `stock.id` |
| `holding_id` | 关联原 `holding.id`，用于追踪该快照来自哪条当前持仓记录 |
| `quantity` | 原持仓数量 |
| `average_cost` | 原平均成本价 |
| `broker` | 原券商 |
| `trade_strategy` | 原交易策略 |
| `position_note` | 原持仓备注 |
| `updated_at` | 原持仓快照的更新时间，语义与 `holding.updated_at` 保持一致。前端“持仓历史”表格展示为“原更新时间” |
| `archived_at` | 归档时间，即旧持仓被写入历史表的时间 |

重要约定：

- `updated_at` 表示“这条旧持仓信息当时是什么时候更新的”。
- `archived_at` 表示“系统什么时候把这条旧持仓归档成历史记录”。
- 前端展示历史持仓时间时使用 `updated_at`，不要使用 `archived_at`。
- 历史列表默认按 `updated_at desc, id desc` 排序，更符合用户查看旧持仓状态时间线的直觉。
- 旧版本数据库可能存在 `previous_updated_at` 和 `changed_at` 字段；它们是历史遗留字段。兼容迁移会把 `previous_updated_at` 回填到 `updated_at`，把 `changed_at` 回填到 `archived_at`。新代码不应继续读写这两个旧字段。

## `traderecord` 交易记录表

保存用户手动录入或导入的买卖记录。

| 字段 | 作用 |
| --- | --- |
| `id` | 交易记录主键 |
| `user_id` | 关联 `user.id` |
| `stock_id` | 关联 `stock.id` |
| `trade_type` | 买卖方向，见 `TradeType` |
| `trade_date` | 交易日期 |
| `price` | 成交价格 |
| `quantity` | 成交数量 |
| `amount` | 成交金额，通常为 `price * quantity` |
| `fee` | 手续费 |
| `reason` | 操作原因 |
| `note` | 交易备注 |
| `created_at` | 交易记录创建时间 |
| `updated_at` | 交易记录最后更新时间 |

## `aianalysisprofile` AI 分析配置表

保存 AI 分析风格和偏好配置。

| 字段 | 作用 |
| --- | --- |
| `id` | 配置主键 |
| `name` | 配置名称 |
| `scope` | 配置适用范围，例如全局或特定场景 |
| `style` | 分析风格，见 `AiStyle` |
| `focus_areas` | 重点关注方向列表，JSON |
| `avoid_areas` | 避免关注方向列表，JSON |
| `custom_instruction` | 自定义提示词或分析要求 |
| `report_length` | 报告长度偏好 |
| `advice_level` | 建议强度或建议边界 |
| `created_at` | 配置创建时间 |
| `updated_at` | 配置最后更新时间 |

## `marketsnapshot` 行情快照表

保存股票行情快照或行情缓存记录。

| 字段 | 作用 |
| --- | --- |
| `id` | 快照主键 |
| `stock_id` | 关联 `stock.id` |
| `trade_date` | 交易日期 |
| `open` | 开盘价 |
| `high` | 最高价 |
| `low` | 最低价 |
| `close` | 收盘价 |
| `pre_close` | 前收盘价 |
| `change` | 涨跌额 |
| `pct_chg` | 涨跌幅 |
| `volume` | 成交量 |
| `amount` | 成交额 |
| `source` | 数据来源 |
| `fetched_at` | 拉取时间 |

## `newsitem` 新闻表

保存股票或市场新闻、公告、事件等文本信息。

| 字段 | 作用 |
| --- | --- |
| `id` | 新闻主键 |
| `stock_id` | 关联 `stock.id`，为空时表示非单股新闻 |
| `title` | 标题 |
| `summary` | 摘要 |
| `url` | 原文链接 |
| `source` | 来源 |
| `published_at` | 发布时间 |
| `importance_level` | 重要性等级 |
| `raw_content` | 原始内容 |
| `fetched_at` | 拉取时间 |

## `alertevent` 提醒事件表

保存监控系统已经触发的提醒事件。事件通过 `fingerprint` 做冷却去重，提醒页面读取该表作为历史记录。

| 字段 | 作用 |
| --- | --- |
| `id` | 事件主键 |
| `user_id` | 关联 `user.id` |
| `stock_id` | 关联 `stock.id` |
| `run_id` | 关联 `monitorrun.id` |
| `monitor_type` | 监控类型，例如持仓成本偏离、连续涨跌、阶段新高新低 |
| `fingerprint` | 事件指纹，用于识别同类触发并去重 |
| `severity` | 严重度，见 `AlertSeverity` |
| `title` | 提醒标题 |
| `message` | 提醒内容 |
| `score` | 事件分数，用于重点关注聚合 |
| `status` | 事件状态，例如新建、已读、已处理等 |
| `event_time` | 事件发生时间 |
| `raw_context` | 触发时的上下文，JSON |

## `monitorrun` 监控扫描表

记录每次监控扫描的输入规模、输出数量、数据源和错误，便于排查定时扫描和手动扫描结果。

| 字段 | 作用 |
| --- | --- |
| `id` | 扫描主键 |
| `user_id` | 关联 `user.id` |
| `status` | 扫描状态 |
| `started_at` | 扫描开始时间 |
| `finished_at` | 扫描结束时间 |
| `checked_stocks` | 检查股票数量 |
| `checked_holdings` | 检查持仓数量 |
| `checked_watchlist` | 检查关注池条目数量 |
| `created_events` | 新增提醒事件数量 |
| `skipped_duplicates` | 因冷却去重跳过的事件数量 |
| `focus_count` | 本次生成的重点关注股票数量 |
| `source` | 行情数据源 |
| `errors` | 扫描错误列表，JSON |

## `monitorfocus` 重点关注表

保存最近一次监控扫描后需要重点关注的股票，供监控系统页面展示。

| 字段 | 作用 |
| --- | --- |
| `id` | 重点关注主键 |
| `user_id` | 关联 `user.id` |
| `stock_id` | 关联 `stock.id` |
| `run_id` | 关联 `monitorrun.id` |
| `severity` | 聚合后的严重度 |
| `score` | 聚合分数 |
| `event_count` | 参与聚合的触发条件数量 |
| `reasons` | 重点关注原因列表，JSON |
| `raw_context` | 聚合上下文，JSON |
| `updated_at` | 重点关注更新时间 |

## `monitorscansnapshot` 监控扫描快照表

保存每次监控扫描的灵活历史记录。监控提醒会读取上一条快照中的轻量分数索引，只在本次出现新规则，或同一规则单条评分高于上一次扫描时创建提醒；随后再应用冷却去重。

| 字段 | 作用 |
| --- | --- |
| `id` | 快照主键 |
| `user_id` | 关联 `user.id` |
| `run_id` | 关联 `monitorrun.id` |
| `scan_date` | 扫描日期，用于查询每天最后一次扫描结果 |
| `scan_time` | 扫描时间 |
| `summary_text` | 人可读扫描记录文本，允许随着规则和算分方式演进 |
| `score_index` | 机器用轻量索引，记录 `fingerprint` 对应的单条规则分数等信息 |
| `raw_context` | 本次扫描的补充上下文，JSON |

## `monitorsetting` 监控设置表

保存监控系统的用户级配置。第一版以系统内置规则加参数为主，不再使用旧的价格上破、下破、涨跌幅规则表。

| 字段 | 作用 |
| --- | --- |
| `id` | 设置主键 |
| `user_id` | 关联 `user.id` |
| `enabled` | 是否启用监控 |
| `settings` | 监控参数，例如冷却时间、持仓成本偏离阈值、连续涨跌天数、阶段高低点窗口、规则开关和规则适用股票组等 |
| `created_at` | 设置创建时间 |
| `updated_at` | 设置最后更新时间 |

`settings` 中的常用键：

- `enabled_rules`：内置规则开关。关闭后该规则在下次扫描不再触发。
- `rule_target_groups`：非持仓类规则适用的股票组。可选组包括 `holding`（持仓股票）、`all_watchlist`（所有关注股票）、`high_attention`（高关注股票）、`medium_high_attention`（中高关注股票）。
- `focus_score_threshold`：重点关注分数线。监控事件会按股票聚合，单条事件分数、触发条数、Warning/Critical 等级会共同影响最终分数。

## `report` 报告表

保存 AI 生成的午间、盘后、事件等报告。

| 字段 | 作用 |
| --- | --- |
| `id` | 报告主键 |
| `user_id` | 关联 `user.id` |
| `report_type` | 报告类型，见 `ReportType` |
| `title` | 报告标题 |
| `summary` | 报告摘要 |
| `content_markdown` | Markdown 正文 |
| `content_html` | HTML 正文 |
| `ai_model` | 生成报告使用的模型 |
| `prompt_profile` | 生成报告时使用的提示词配置或上下文，JSON |
| `status` | 报告状态，见 `ReportStatus` |
| `generated_at` | 生成时间 |
| `sent_email` | 是否已邮件发送 |
| `sent_bark` | 是否已 Bark 发送 |

## `systemsetting` 系统设置表

保存用户级或系统级配置。

| 字段 | 作用 |
| --- | --- |
| `id` | 设置主键 |
| `user_id` | 关联 `user.id`，为空时可表示全局设置 |
| `key` | 设置键，唯一 |
| `value` | 设置值，JSON |
| `updated_at` | 设置最后更新时间 |

## 查询辅助工具

当前持仓和历史持仓可以通过后台工具直接查看：

```bash
tools/show-holdings.sh
tools/show-holdings.sh --user zpzhong
tools/show-holdings.sh --stock 002352.SZ
tools/show-holdings.sh --limit 20 --history-limit 50
```

该工具会输出 `holding` 和 `holdinghistory`，其中历史持仓同时展示 `updated_at` 和 `archived_at`，方便核对原更新时间和归档时间。
