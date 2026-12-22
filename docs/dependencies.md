# 依赖清单与演示边界

应用依赖由 [requirements.txt](../requirements.txt) 与 [package-lock.json](../ui/package-lock.json) 固定。下列标识来自构建环境的软件包元数据。容器基础系统、语言运行时及其工具链另有各自的许可。

| 模块 | 许可证标识 |
|---|---|
| FastAPI、Pydantic、pydantic-core、PyJWT、redis 客户端、AnyIO、h11、annotated-types、typing-inspection | MIT |
| Starlette、Uvicorn、Click、idna | BSD-3-Clause |
| asyncpg | Apache-2.0 |
| typing_extensions | PSF-2.0 |
| React、React DOM、Ant Design、html2canvas、esbuild 与前端锁文件中列出的包 | MIT |
| PostgreSQL 16 | PostgreSQL |
| Valkey 8 | BSD-3-Clause |

特别注意，Python 依赖闭包中包含 typing_extensions 4.16.0，许可证为 PSF-2.0。若采购有封闭的许可白名单，请在采用前确认能否接受这一项。项目没有引入用于向量检索的扩展，也没有外部模型、第三方账号或真实数据依赖。

默认数据库口令仅是隔离演示用的占位值，可通过 BOOKING_DB_PASSWORD 覆盖。会话和通知签名在进程启动时生成，重启后需重新选择演示身份。仅以单进程运行。角色切换是演示入口，勿直接部署到公网。真实候选人资料、外部授权、生产 Webhook 网络投递、密钥持久化和实际业务接口均不在演示中。
