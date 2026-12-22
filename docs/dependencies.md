# 技术组成与许可边界

应用依赖见 [Python 锁定清单](../requirements.txt) 与 [H5 锁文件](../ui/package-lock.json)。浏览器验收工具单独构建，见 [测试锁文件](../tests/package-lock.json)。

| 组件 | 当前安装版本的许可标识 |
|---|---|
| FastAPI、Pydantic、pydantic-core、redis 客户端、anyio、h11、annotated-types、typing-inspection | MIT |
| Starlette、Uvicorn、Click、idna | BSD-3-Clause |
| asyncpg | Apache-2.0 |
| typing-extensions | PSF-2.0 |
| React、React DOM、scheduler、esbuild 和前端锁文件中其余依赖 | MIT |
| PostgreSQL 16 | PostgreSQL |
| Valkey 8 | BSD-3-Clause |
| playwright-core，单独验收用 | Apache-2.0 |

特别说明，FastAPI 等包依赖 typing-extensions。当前固定的 4.16.0 采用 PSF-2.0。若仅允许 MIT、Apache-2.0、BSD 或 PostgreSQL，应在选用前书面确认这一例外。此清单只列项目声明的应用依赖及主要服务。基础系统、解释器、构建工具、Chromium、浏览器字体与它们的系统组件各有独立许可，不构成对容器镜像中全部内容的许可承诺。界面插画和图标由项目内代码直接绘制，无远程字体、外部图库或第三方分析 SDK。
