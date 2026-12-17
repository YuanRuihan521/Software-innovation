# 课迹 · Software-innovation

全国大学生软件创新大赛代码附件。课迹把课程通知整理成带原句依据的提交清单。导入后先预览差异，学生确认时再检查版本并写入。当前为本地联调版 0.2。

| 导入课程材料 | 变更核对 | 原文定位 | 学习排期 | 组内核对单 |
| --- | --- | --- | --- | --- |
| ![截图裁切](docs/screens/import2.png) | ![逐条核对](docs/screens/review2.png) | ![原文高亮](docs/screens/evidence2.png) | ![冲突排期](docs/screens/schedule2.png) | ![组内核对单](docs/screens/team2.png) |

以上为 Android 11 模拟器上的合成测试数据。[查看组员登记回执后的界面](docs/screens/reply2.png)

## 在已配置的 Windows 电脑上演示

双击根目录的 **run-demo.cmd**。脚本会按需启动本机 FastAPI 和 Keji 模拟器，连接 8000 端口，安装已有调试 APK 并打开课迹。首次冷启动需要等待模拟器进入桌面。模拟器中的测试内容均为合成数据。

1. 如果已有「课程设计 V2」，点进去查看「版本历史」。可预览恢复 V1，返回即可取消。点击「预览排期 → 填入示例安排 → 发送时段与工作，生成预览」查看计划。
2. 如果是空清单，点「载入示例通知」，点击底部「确认上传并解析」。核对原句后确认新建，得到 V1。再点「载入改期示例」，核实四项变化并确认 V2。
3. 在排期的锁定时段填入 `2026-12-21 20:00 21:00`，重新预览。可用时间从 7 小时变为 6 小时，至少缺 30 分钟。
4. 导入自选材料时，先在本地遮盖无关信息。截图可拖动四角框选，点击「识别选中区域」后在本机进行 OCR。PDF 输入页码后选文件，优先提取文字层，无文字层时在本机渲染并 OCR 指定页，处理超时上限为 300 秒。核对或编辑文字，点击发送后才会把正文与课程信息交给后端。编辑识别结果会改标为手动补充。

5. 在变更核对页可关闭不接受的变更。点「查看原文」核实截图行、原句或 PDF 页码。「人工修正」回到导入页，重新编辑并比对。未变化条款沿用，恢复历史版本时完整恢复快照。
6. 在任务详情或排期预览进入「组内核对单」。点击导出并核对分享内容，组员在首页选择「我是组员」，粘贴整份核对单或最后一行 KJ2 邀请码。点自己的角色提交确认或疑问，负责人点「刷新回执」查看结果。服务端登记成功后可复制回执摘要。

启动器复用已编译的 APK。改过代码后先运行「构建调试 APK」。关闭模拟器窗口可释放模拟器资源，后台 API 会继续监听本机回环地址。若连接中断，重新运行启动器即可。不要将本地演示服务直接开放到公网。

## 开发环境

用 VS Code 打开仓库根目录，按 Ctrl+Shift+P 选择「任务: 运行任务」。可执行演示、后端、测试或 APK 构建。打开扩展面板搜索 `@recommended` 查看本项目建议的 Python、Pylance、Ruff 和 Gradle for Java。使用 Android Studio 时单独打开 `android/`，便于 Kotlin、Compose 和设备调试。

| 位置 | 内容 |
| --- | --- |
| `android/app/src/main/java/cn/keji/app/` | Kotlin、Jetpack Compose、ML Kit 中文识别、PDFBox、草稿和缓存 |
| `backend/main.py` | FastAPI、SQLAlchemy、用户隔离、候选、确认事务、历史、删除与个人排期接口 |
| `backend/rules.py` | 原句定位、日期、交付物、任务匹配与差异 |
| `backend/storage.py` | Source、Task、Clause、Revision、Plan、Receipt 及候选/核对单记录 |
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

## 连接真机与复测

本机 Android 调试包需要连接开发电脑上的 FastAPI。多台设备使用同一个后端时，每台都要单独设置 adb reverse。当前没有云端同步。接入本人已授权 USB 调试的手机，打开 PowerShell 后执行以下命令。脚本只在明确识别出一台已授权真机时继续，多台真机时用 `-Serial` 指定。

```powershell
.\scripts\device-check.ps1
```

测试记录写入本地 `.local/device-check.json`，内容包括系统版本、机型、APK 摘要、端口转发和启动状态。该记录只代表安装启动检查。性能验收仍需在真机上分别对截图和两页 PDF 重复测量，记录成功率、P50、P95、流量和费用。

## PostgreSQL 与模型接口

- SQLite 仍是默认演示库。本次在 PostgreSQL 17.6 上独立跑通 14 项后端测试。复测时将 `KEJI_TEST_POSTGRES` 指向专用测试库的 SQLAlchemy 连接串，运行 `.\.venv\Scripts\python.exe -m pytest backend/tests -q`。测试账号需要创建 schema 的权限，每条用例只操作和清理自己创建的随机 schema。实际服务通过 `DATABASE_URL` 选择数据库。
- 可选模型适配兼容 Chat Completions 的 HTTPS 服务。仅给后端进程设置 `KEJI_MODEL_URL`（完整请求地址）、`KEJI_MODEL_NAME`、`KEJI_MODEL_KEY` 并重新启动服务。请勿提交密钥。每次比对需单独勾选同意。后端发送通知正文，按字段白名单、唯一原句和字符范围校验返回的交付物建议。规则已有结果优先，模型新增项默认不勾选。模型未配置、响应无效或超时时回退到本地规则。
- 组内邀请码按版本生效。持有者可查看脱敏清单并登记尚未被占用的角色，仅登记设备可以修改自己的反馈。邀请码只应分享给组员。任务更新后需导出新版，旧回执不会自动继承。删除任务会清除关联核对单及回执。

## 数据边界与现阶段限制

- 每次安装生成随机设备标识用于访问个人空间，后端存储摘要。清除应用数据或卸载会丢失该设备标识。尚未实现正式账号找回、多端同步与公网部署。
- 原文件留在原位置，应用私有空间保留文字草稿、已选截图裁片、证据文本和最近同步的清单。旧版任务没有本机材料时仅显示证据原句。后端保留来源元数据、条款证据、候选和版本快照。经确认的排期保存在所属设备的任务记录中，不进入组内核对单。删除任务会清除关联记录，不会删除手机原件、独立候选或已经分享的副本。分享前显示核对单，排除图片、证据原句和个人日程。
- 当前按中文规则识别常见字段，采用北京时间。支持完整日期和有发布时点的「下周五」，没有时刻的日期按日保存。候选仅按可用名称、交付物及明确引用排序。多义文本可能漏识别，请核对后再确认。
- 排期工作按 30 分钟向上取整，每项需要连续时段。个人排期按任务版本保存在本机服务端，组内核对单不包含排期。贪心策略可能错过可行解。
- 自动化测试覆盖 SQLite 后端流程、截止冲突拦截、匹配歧义、排期锁定与循环依赖、模型边界和 Android JVM 数据契约。本次修改后 SQLite 后端 19 项、Android JVM 7 项测试通过，Android 调试 APK 构建通过。PostgreSQL、真实供应商调用、真机性能采样、封存集评测和用户试验需在相应环境另行验证，计划书中的准确率和性能数字均为目标。
