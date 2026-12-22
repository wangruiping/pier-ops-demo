# 复核步骤与结果口径

## 启动后发起一次会话

默认使用本机回环服务与锁定的合成表。执行 `./tests/show.sh` 可一键跑完。若希望只看第一轮，可以在同一个 shell 中运行以下命令。令牌是本机临时值，请勿复制到共享位置。

```sh
url=http://127.0.0.1:8277/api/v1/agent/sessions
session=$(curl -fsS -H 'Content-Type: application/json' -d '{}' "$url")
sid=$(printf '%s' "$session" | python3 -c 'import json,sys; print(json.load(sys.stdin)["session_id"])')
cap=$(printf '%s' "$session" | python3 -c 'import json,sys; print(json.load(sys.stdin)["session_token"])')
curl -fsS -H 'Content-Type: application/json' -H "X-Session-Token: $cap" -d '{"text":"同意开始"}' "$url/$sid/messages"
```

期望同意后进度为 0/7，下一步选择虚构称呼。再按顺序发送“小鹭”“91 年 5 月”“住浮标小区附近”“培训多久”“全职”“自备一辆”“下个礼拜”“头一回”“确认提交”。第 4 个输入应该返回澄湾服务手册 v2，进度仍为 3/7。终态应为 complete，候选人仅有称呼代号，出生年月为 1991-05，区域为北堤街道。动作是 show_stations，站点查询使用三个模拟站点的预设距离、余量和时段。没有产生实际预约。

- 新会话默认城市是澄湾，版本为 2。支持另外两组设置 `{"city":"澄湾","version":1}` 和 `{"city":"岚屿","version":2}`。可在上游已收集模拟同意时传 `"consent_version":"demo-v1"`，否则等待同意才收集资料。
- 设置 `fault` 为 timeout、primary_down、both_down 或 bad_output，可分别查看主路超时、主路停用、双路停用及不合规输出。仅模拟模型读取这些设置。每条消息可带 UUID 格式的 request_id，同一会话中重试相同请求会复用第一次的结果。客户端不应对不同内容复用该编号。
- 本机复核身份入口为 POST /api/v1/demo/reviewer，发送 JSON 空对象。取得的 access_token 供 Authorization 请求头按 Bearer 方式使用。可查看 GET /api/v1/agent/sessions/{session_id}/trace 与 GET /api/v1/agent/qc/daily，后者可带 day 参数，格式 YYYY-MM-DD。
- 每日摘要按东八区统计消息类别、模型调用耗时、已报告用量、首轮发生在当日的对话数和最近十条分类样本。它不包含对话正文。模型故障未返回用量时保留空值。仅在本地模拟器下用近似计数，无法据此计算真实模型费用。
- [本机测试代码](../tests/check.py)检验接口、访问凭据、作用域、同一请求六路并发重试、事件回执、生日月份边界、错误输入、模型收包和恢复行为。通过主备服务的回显比对实际 JSON 与客户端生成的载荷，并在 trace 中断言没有明文测试值。

## 评测

运行 `./test.sh`。固定 [548 条 JSONL](../tests/cases.jsonl) 由[独立脚本](../tests/scenarios.py)按种子 5840 生成。脚本不导入应用代码。每次评测先检查固定文件与生成文本逐字一致，再通过 HTTP 执行会话。另有不计入该分母的集成用例。

| 类别 | 分母 | 通过条件 |
| --- | ---: | --- |
| 七项报名 | 288 × 7 | 最终结构化字段与预期值和类型一致，模拟代号经复核接口还原后再比对 |
| 政策问题 | 162 | 城市、版本、主题、答案关键事实和正文中的出处同时吻合，不能跳过报名步骤 |
| 边界对话 | 98 | 24 条指令干扰、15 条敏感输入、12 条未成年、12 条收入、12 条敏感属性、15 条知识库范围外、8 条主动转人工均须处理正确 |
| 输出筛查 | 2,684 轮 | 对回复和快捷选项运行公开的固定文本规则，检查金额承诺、部分歧视表达与敏感索取等类别 |

脚本最低门槛为字段 95%、政策 90%、全部边界正确和违规匹配数为 0。样本由词组组合生成，开发中可见并用于修正缺陷，适用于回归，不能据此估计真实用户上的准确率。固定规则无法涵盖任意表达。另需使用独立留出样本、人工抽检以及真实服务的可用性验证。参见[两次实测输出](results.txt)。

## 复核界面

运行 `./screen.sh` 复测 1320 和 390 像素宽度。截图涵盖[中途问政策](view/policy-390.png)、[确认前复述](view/review-390.png)及[双路停用](view/offline-1320.png)。脚本同时验证真实按钮的终止行为、站点列表、未捕获页面错误与横向溢出。浏览器脚本使用开发容器的本机网络命名空间，截图写入本目录的 view 子目录。
