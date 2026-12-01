# 榆湾社区电台延时播出服务

早班编导登记主持声和内部提示，混音员按冻稿校样，播出值班员装载并逐拍放行。监听员可以停用误入节目的提示。收班员封存实际听到的声音，次班按班件号领取原记录。

## 运行

使用 Python 3.11 标准库。平台物化后执行完整回归 `python3 -B check_project.py`。也可从仓库根目录直接运行 `python3 -B -m unittest discover`。运行 `python3 -B demo.py` 可看一班完整流程。演示创建独立临时目录和三个本地 HTTP 服务，结束时释放它们。

可在三个终端手动启动服务。SQLite 文件由服务在指定路径建立，父目录须已存在。收班端使用播出端的数据库路径读取首执，并将班件保存在独立库中。

```sh
python3 -B -m radio.mix.studio_http studio.sqlite --port 8080
python3 -B -m radio.air.http_service air.sqlite --port 8081
python3 -B -m radio.archive.http_service editions.sqlite air.sqlite --port 8082
```

## 工作室请求

所有入口采用 POST 和 UTF-8 JSON 对象。下表中的 `P` 是提示标签。刊发会返回包含节目和稿次的完整任次，值班停用使用整个任次对象。

| 路径 | 请求示例 | 成功响应 |
| --- | --- | --- |
| `/intake` | `{"asset":"H","origin":"主持录音","samples":[80,90]}` | `asset`、`origin`、`sample_count`、`retired` |
| `/retire` | `{"asset":"H"}` | 原件信息，`retired` 为 `true` |
| `/publish` | `{"program":"S","revision":"R1","beats":[{"beat":1,"host":{"asset":"H","index":0},"cue":{"asset":"C","index":0},"occurrence":"P"}]}` | `program`、`revision`、`beat_count`、`occurrences` |
| `/preview` | `{"program":"S","revision":"R1","start":1,"end":1}` | `beats` 数组，每拍含节目、稿次、拍位、`sound` 和 `sources` |
| `/frames` | 同 `/preview` | `program` 与 `frames`，可原样递交播出端 `/load` |
| `/loadout` | 同 `/preview`，另加 `"air_port":8081` | 播出端的原装载确认或业务错误 |

刊发前须登记所引用的原件。拍表从拍位 1 开始并连续，素材样本下标 `index` 从 0 开始。`cue` 和 `occurrence` 可同时省略或同时为 `null`。同一稿内，一个提示标签可跨拍复用，须始终引用同一个原件。稿次同参重投返回原刊发结果。原件同号重投返回当前原件状态。停用素材后，已冻稿的原样本和出处仍可查。非法引用拒绝整个刊发。

校样按每拍一个无量纲合成整数样值计算。把参与的原始样值相加，再统一限幅到 −100 至 100。零值提示有任次和出处，缺省提示没有。`sources` 按节目声、提示声的顺序列出角色、原件号、来源和样本下标，提示出处另有 `occurrence`。演示和回归使用有限整数样本，无随机输入或墙钟调度。

## 播出请求

| 路径 | 请求 | 成功响应 |
| --- | --- | --- |
| `/load` | `{"program":"S","frames":[...]}`，帧取自 `/frames` | `program` 与 `loaded`，逐帧列出节目、稿次、拍位 |
| `/advance` | `{"program":"S","beat":1}` | 实播原执，或 `status` 为 `waiting_for_load` 的等待结果 |
| `/receipt` | 同 `/advance` | 原实播首执，缺少首执返回 404 |
| `/stop` | `{"program":"S","occurrence":{"program":"S","revision":"R1","label":"P"},"request_id":"REQ1"}` | 含原参数、`status` 为 `stopped` 的回执 |

装载帧含 `program`、`revision`、`beat`、`host`、可选的 `cue` 与 `occurrence`。每个声部有 `asset`、`origin`、`index`、整数 `sample`。提示任次须与帧的节目和稿次相符。批量装载以事务认领拍位。同节目同拍同帧复领原确认，同位异帧拒绝且整批保留旧状态。

晚拍可先到。首次放行须请求下一拍，缺件等待，跳拍返回冲突。原执包含 `status`、节目、稿次、拍位、`sound`、`sources` 和原实播 `sequence`。重投已播拍总是领回原执。停用可在混音端离线时受理，也可在对应帧抵达前按已知的具名任次受理。播出端按任次中的节目归属登记现场决定。首播按播出库已正式受理的停用选择参与声部，再计算音值和出处。相同音值的另一任次照常播出。停用请求号在播出库内唯一，同号改节目或任次均冲突。

## 收班请求

`/seal` 接受 `{"program":"S","request_id":"CLOSE1","start":1,"end":5}`。拍位与范围均为正整数，范围两端包含。缺首执时返回 `waiting_for_receipts` 和缺拍闭区间 `missing`，补播后可按原请求重试。正式结果含 `edition`、节目、请求号、范围及按原序号排列的 `records`。同号同参复领，已签发的请求号改参冲突。`/read` 接受 `{"edition":1}` 并返回签发时的同一明细。另发节目新稿或重开服务后依然可读旧班件。

结构或参数错误返回 400，未知资源返回 404，既有身份冲突返回 409。等待属于正常业务结果，返回 200。未知路由返回 404。相同数据库重复初始化保留经正常入口录入的数据。真实音频设备、流媒体、通用调音台与节目编辑历史不在此服务范围。
