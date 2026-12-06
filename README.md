# 社区木作教室试装服务

教师发布矩形合成框课件，值班员按版本和朝向领框，学员在人工作业确认后提交定位。验收员核对必做孔后签出成品，教师按当时课件讲评实际孔序。定位是模拟记录，所有坐标以零起算的整数 `[行,列]` 表示。

## 运行

需要 Python 3.11，无第三方依赖。从工程根目录在两个终端启动各自的桌端。

```sh
python3 -B -m app.bench.http_service --desk front --database front.sqlite3 --port 8011
python3 -B -m app.bench.http_service --desk back --database back.sqlite3 --port 8012
```

服务只监听 `127.0.0.1`。`--port 0` 由系统分配端口，启动行给出 `desk_id` 和 `port`。每桌使用自己的库文件，重开时沿用该桌和该文件。初始化保留既有数据。样例须通过 HTTP 明确提交。发行号、框号和成品号均为不透明字符串。

```sh
python3 -B check_project.py
python3 -B -m unittest -v tests.test_runtime.RuntimeTests.test_sample_workday
```

第一条为平台物化时提供的完整回归入口。第二条执行样例工作日，在临时目录启动两桌，读取 `samples/` 下三份 JSON，实际领取、实记、验收和讲评，并输出验证过的手算对照。

## JSON 接口

| 请求 | 输入与成功结果 |
| --- | --- |
| `POST /releases` | `course_id`、`width`、`height`、`required`、`suggested`。201 返回冻结 `release_id` 及已发行课件。相同课程可发行新版。 |
| `POST /frames` | `release_id`、`desk_id`、`claim_id`、`face`。201 返回 `frame_id`、固定装夹和 `guidance`，同号同参仍回该任次。 |
| `POST /frames/{frame_id}/marks` | `request_id`、`desk_id`、`desk_cell`。200 返回原首执，含 `canonical_cell`、`desk_cell`、`face` 和 `actual_sequence`。 |
| `GET /frames/{frame_id}/marks/{request_id}` | 200 回该请求的固定首执。路径参数按单个 URL 段编码。 |
| `POST /frames/{frame_id}/finish` | `request_id`。齐备时 200，返回 `piece_id` 和按实际序排列的 `sources`。同一已签任次回固定件。 |
| `GET /pieces/{piece_id}` | 200 返回原件及逐笔来源和 `receipt`。 |
| `GET /pieces?course_id=...` | 200 返回本桌该课程签出的 `piece_ids`，按签出顺序排列；无成品时返回空数组。 |
| `GET /reviews/{piece_id}` | 200 返回固定 `suggested`、`actual` 和一基 `deviations`。 |

ID 字段使用非空字符串。`face` 为 `front` 或 `back`。正面保持列，反面桌面列为 `width - 1 - 规范列`，行号不变。模板必做集合须非空且无重复，建议序必须恰好覆盖这些孔。指引按冻结建议序提供 `canonical_cell` 和 `desk_cell`。实际序按该任次成功提交顺序从 1 递增。

错误为 JSON 对象，含 `error` 和 `message`。未知发行、框、首执或成品返回 404。领框改参、非本桌请求、成功定位改参或新号重记同孔返回 409。无效课件、请求字段和模板外定位返回 422。欠孔交件返回 409 和 `missing`，按冻结建议序列出规范孔；补齐后可用同一请求号继续。拒办不占用定位序或孔位。原执与占位同一次提交，提交成功后即使回包遗失也可查回。原件和讲评保持签出时采用的课件及来源。
