# 泊岸 · 面试日程台

这个分支提供一套可以在本机运行的招聘工作台。打开一份虚构档案、安排面试，再把同一站点的最后五个名额开放给五十个并发请求。可通过接口、PostgreSQL 和事件接收记录分别核对结果。

![本机演示数据与水印](docs/preview.png)

## 启动

需要 Docker Engine 和 Docker Compose v2，首轮构建需要拉取公开容器镜像、npm 和 PyPI 依赖。无需密钥、第三方账号或付费服务。请使用本分支的独立工作目录。

```sh
git clone --single-branch --branch booking-lab https://github.com/wangruiping/pier-ops-demo.git pier-booking
cd pier-booking
docker compose up --build -d --wait
```

- [浏览器工作台](http://127.0.0.1:8231/)仅绑定本机。可用 BOOKING_PORT 调整端口。
- [已保存的 OpenAPI 契约](docs/openapi.json)可离线查阅。实例提供 [JSON](http://127.0.0.1:8231/api/v1/openapi.json) 和 [Swagger UI](http://127.0.0.1:8231/api/v1/docs)，后者会载入公共 CDN 脚本。
- 直接运行下列脚本也能完成首次构建、服务就绪检查和全部自动测试。Windows 可用 WSL 或运行脚本中的两条 Compose 命令。

```sh
./test.sh
```

目前有 8 组检查。详见[复核步骤](docs/verification.md)、[一次实测记录](docs/results.txt)、[状态与事务](app/domain.py)及[HTTP 并发脚本](tests/check.py)。结束时运行 `docker compose down`，默认保留本项目的数据卷。

## 五分钟试用

1. 初次启动会导入 100 个演示编号，去重得到 90 份档案。其中 82 份待安排、6 份已预约、2 份待人工跟进。页眉可以切换专员、主管和只读访客。示例水印来自当前演示身份和会话签发日期。
2. 搜索尾号 0009。进入档案，修改到岗时间后查看修改记录。查看模拟号码需要先填写理由。号码在七秒后、窗口失焦、切换身份或退出详情时隐藏。响应禁止缓存。请勿在任何输入框中填入真实资料。
3. 选择确认面试。按街道坐标估算的推荐站点列出距离、余量与可约时段。样例日程固定在 2027 年 1 月 4 至 10 日，北京时间。改约时若新时段不可用，原预约和名额都保留。日视图或周视图均可点开预约并取消。
4. 以主管身份打开样例 007，检查人工跟进操作。标记不合适须先填理由。主管在站点管理页还可修改本周总容量，下限为已经使用的名额。事件统计点击刷新后更新。
5. 导入 [example.csv](docs/example.csv)。第一次应新增 90 份，第二次应新增 0 份。可用 `python3 tools/sample.py` 生成同一组编号。也支持单表 XLSX 与 JSON。不要上传实际报名表。

## 设计和限制

- 服务使用 Python 3.12、FastAPI、asyncpg、PostgreSQL 16、Valkey 8。界面使用 React 18 与 Ant Design 5。采用 MIT、BSD、Apache-2.0 和 PostgreSQL 等许可的组件，另有 Python 间接依赖 typing_extensions 的 PSF-2.0 许可。请在采用前查看[清单及例外](docs/dependencies.md)。
- 数据仅由演示编号生成。上游对话摘要和字段由固定样例提供，界面显示到岗意向与待核对事项。不会根据年龄、健康状况等信息给人打分。所有录用或不合适操作均由模拟主管手动发起，绝不作用于真实人员。
- 仅为本机单进程、合成数据验证。角色选择、令牌、保险箱、通知接收端均为模拟实现。模拟角色可自由切换。不会调用真实模型、发送短信或联系外部候选人。员工接口需 Bearer JWT，Valkey 存会话标识。演示密钥每次启动时重建。
- 事件与业务数据共同提交。后台向本容器的 HTTP 接收端投递 HMAC-SHA256 签名请求，非 200 响应触发退避。接收端按事件编号去重。接收端应容忍重试和乱序。未提供生产授权、真实数据保管、跨服务接入、运营后台或部署服务。
- 本原型由 Codex 辅助编写并在隔离环境验证，仅展示工作台和预约业务，不包含任何外部单位的内部资料。
