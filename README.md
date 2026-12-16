# 课迹 · Software-innovation

全国大学生软件创新大赛代码附件。课迹把课程通知整理成带原句依据的提交清单。导入后先预览差异，学生确认时再检查版本并写入。当前为本地联调版 0.1。

| 变更核对 | PDF 证据与冲突 | 版本记录 | 排期预览 |
| --- | --- | --- | --- |
| ![核对改期通知](docs/screens/change.png) | ![核对第 2 页](docs/screens/proof.png) | ![版本快照](docs/screens/history.png) | ![学习安排](docs/screens/plan.png) |

## 在已配置的 Windows 电脑上演示

双击根目录的 **run-demo.cmd**。脚本会按需启动本机 FastAPI 和 Keji 模拟器，连接 8000 端口，安装已有调试 APK 并打开课迹。首次冷启动需要等待模拟器进入桌面。模拟器中的测试内容均为合成数据。

1. 如果已有「课程设计 V2」，点进去查看「版本历史」。可预览恢复 V1，返回即可取消。点击「预览排期 → 填入示例安排 → 发送时段与工作，生成预览」查看计划。
2. 如果是空清单，点「载入示例通知」，滚动到底部发送文字并比对。核对原句后确认新建，得到 V1。再点「载入改期示例」，核实四项变化并确认 V2。
3. 在排期的锁定时段填入 `2026-12-21 20:00 21:00`，重新预览。可用时间从 7 小时变为 6 小时，至少缺 30 分钟。
4. 导入自选材料时，先在本地遮盖无关信息。截图整图离线识别，PDF 输入页码后选文件。核对或编辑文字，点击发送后才会把正文与课程信息交给后端。编辑识别结果会改标为手动补充。

启动器复用已编译的 APK。改过代码后先运行「构建调试 APK」。关闭模拟器窗口可释放模拟器资源，后台 API 会继续监听本机回环地址。若连接中断，重新运行启动器即可。不要将本地演示服务直接开放到公网。

## 开发环境

用 VS Code 打开仓库根目录，按 Ctrl+Shift+P 选择「任务: 运行任务」。可执行演示、后端、测试或 APK 构建。打开扩展面板搜索 `@recommended` 查看本项目建议的 Python、Pylance、Ruff 和 Gradle for Java。使用 Android Studio 时单独打开 `android/`，便于 Kotlin、Compose 和设备调试。

| 位置 | 内容 |
| --- | --- |
| `android/app/src/main/java/cn/keji/app/` | Kotlin、Jetpack Compose、ML Kit 中文识别、PDFBox、草稿和缓存 |
| `backend/main.py` | FastAPI、SQLAlchemy、用户隔离、候选、确认事务、历史、删除 |
| `backend/rules.py` | 原句定位、日期、交付物、任务匹配与差异 |
| `backend/planner.py` | 依赖排序、锁定时段、连续时间块、提交缓冲 |
| `backend/tests/` 和 `android/app/src/test/` | 后端及 Android JVM 自动化用例 |
| `.local/`、`.venv/` | 仅本机使用的工具、缓存、模拟器和 Python 环境，不随 Git 分发 |

## 新电脑从源码运行

准备 Python 3.12、JDK 17 和 Android SDK 35，安装 Build Tools 35.0.0 和 Platform Tools。将 JAVA_HOME 和 ANDROID_HOME 指向对应目录。也可将本机 JDK 路径写在忽略提交的 `.local/jdk-path.txt` 第一行。项目包含 Gradle Wrapper。

在仓库根目录执行以下 PowerShell 命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\scripts\dev.ps1 test
```

在 Android Studio 中启动一台 API 26 以上的模拟器，或接入已开启 USB 调试并授权的个人测试机。在 `adb devices` 查到序列号后替换下例的 emulator-5554。脚本会启动 API 并设置 adb reverse，调试应用通过 127.0.0.1 访问后端。

```powershell
.\scripts\dev.ps1 install -Serial emulator-5554
```

只做后端开发时可用 `.\scripts\dev.ps1 api` 前台运行，在浏览器打开本机 8000 端口的 `/docs` 查看交互接口。当前开发库为根目录的 `keji.db`。如需 PostgreSQL，先建立空库，在进程环境变量 DATABASE_URL 中配置 `postgresql+psycopg://` 连接串，启动时会创建表。切换数据库前停止原服务，数据库间数据不会自动迁移。

## 数据边界与现阶段限制

- 每次安装生成随机设备标识用于访问个人空间，后端存储摘要。清除应用数据或卸载会丢失该设备标识。尚未实现正式账号找回、多端同步与公网部署。
- 原文件留在原位置，应用私有空间保留一份文字草稿和最近同步的清单。后端保留候选、证据摘录和版本快照。删除任务会清除关联记录，不会删除手机原件、独立候选或已经分享的副本。分享前显示核对单，排除图片、证据原句和个人日程。
- 当前按中文规则识别常见字段，采用北京时间。支持完整日期和有发布时点的「下周五」，没有时刻的日期按日保存。候选仅按可用名称、交付物及明确引用排序。多义文本可能漏识别，请核对后再确认。
- 排期仅生成预览。工作按 30 分钟向上取整，每项需要连续时段。贪心策略可能错过可行解。现阶段未接入外部大模型、应用内图片裁切及区域高亮、组员回执或持久化个人计划。
- 已在 Android 11 模拟器验证合成截图、两页文本 PDF、V1 到 V2 变更、历史和排期。自动化测试覆盖重复与并发确认、隔离、跨班、证据、恢复、排期和分享等。尚未完成 PostgreSQL 实例联调、真机性能采样、封存集评测及用户试验。计划书中的准确率和性能数字均为目标。
