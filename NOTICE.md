# 两拍通告

## 工作室刊发与送件

在原 `POST /publish` 请求上增加可选的 `notice` 对象。例如 `{"notice_id":"N1","opening_beat":1,"occurrence":"P","withdrawal_tail":{"asset":"W","index":0}}`。开头和原尾分别取 `opening_beat` 及紧接下一拍已经排入的同一提示任次。`occurrence` 填稿内标签。撤告尾引用独立于该任次的可用原件，样本下标仍从 0 开始。三句都由原刊发核验。成功时原刊发摘要增加 `notice_id`。原稿同参可复领，已刊稿次更换通告参数或同节目另刊通告返回 409。

`POST /frames` 沿原拍范围取件。范围含通告开头拍时，`notice_parts` 有 `opening` 件。范围含尾拍时，有 `original_tail` 和 `withdrawal_tail` 件。通告拍的件从 `notice_parts` 交付，`frames` 继续放普通帧。每份通告件是独立 JSON 对象，外部可读 `program`、`revision`、`notice_id` 和 `role`。播出端应能凭工作室随件交付的资料，在断联时核对节目、冻稿、通告、拍位及核准的原声出处。开头和原尾两件分别带本拍主持声。普通校样仍预听原排，普通稿的 `/frames` 和 `/loadout` 继续按原方式使用。覆盖通告拍的 `/loadout` 返回 409，可以用 `/frames` 分件交付。

## 播出收件与放行

`POST /notice-load` 接受 `{"program":"S","part":...}`，`part` 是 `/frames` 中取出的单件原样。部件可乱序交。成功响应带 `confirmation`（含 `program`、`revision`、`notice_id`、`role`）、`policy` 和 `ready`。`policy` 固定公布全台口径，`original` 表示开口后保留原尾，`switch` 表示开口后可按是否停用换撤告尾。`ready` 报当前是否已收开头件及该口径下开口所需的尾件。同件重送返回原 `confirmation`。串稿或同一装载身份接到其他内容返回 409，已收件保留。

第一份合格通告件收下后，两拍均为该通告拍，普通 `/load` 在其中任一拍占位返回 409。若普通帧已占其中一拍，通告办件返回 409，原帧及原执保留。工作室和播出端仍各管自己的库。

开头件已到且通告尚可出声时，缺该口径所需尾件的 `/advance` 返回 `{"status":"waiting_for_notice","program":"S","beat":1}`，没有首执。`/stop` 仍按原任次受理。开口前已停用时，只要各自的主持声件到齐，两拍可各自走拍，只播主持声。开口后按公布口径播完整尾句。末拍首播之后的停用不改原执。混音仍按参与的原始样值求和并统一限幅。

通告实播句在原首执的对应 `sources` 项增加 `notice_id` 和 `notice_role`。句别采用本页的 `opening`、`original_tail`、`withdrawal_tail`。原件号、来源和样本下标按实际采用项填写。只播主持声时仍只有主持声出处。`/receipt`、`/seal` 和 `/read` 沿原请求字段办理。

## 本地请求样例

主持 H 为 `[0,0]`，原通告 C 为 `[20,30]`，独立撤告尾 W 为 `[30]`。另用同值但异源的 D 试送尾件。只交开头后尝试第 1 拍，须待件。合格原尾到后，`original` 可开口，`switch` 仍须等撤告尾。开口实播 20 后停用并重开播出服务，尾拍均为 30，实用出处分别是 C 的下标 1 或 W 的下标 0。两份首执到齐后，收班件也按实际出处记。若在开口前停用，则两拍均为 0。

`python3 -B notice_scenarios.py baseline` 在现有服务上观察普通分批和批装的结果。功能实现后，`python3 -B notice_scenarios.py feature` 通过三端 HTTP 办理上述场景。演练各用独立临时库。

## 服务启动

原三端启动方法见 README.md。`.pointwise-runtime.json` 的 API 启动器也可在一个回环端口使用。工作室、播出和收班入口分别加 `/studio`、`/air` 和 `/archive` 前缀，例如 `POST /air/advance`。`GET /ready` 返回 200 后可办理。启动器默认使用独立临时目录，指定 `--state` 可在同一目录重开。核验与演示仍调用原回归和班次演示。
