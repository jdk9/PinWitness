# 板证 · PinWitness

**同一根线束，换一版板还能直接用吗？**

[在线试四步验线](https://jdk9.github.io/PinWitness/) · [看 108 秒演示](https://jdk9.github.io/PinWitness/demo/) · [下载离线检查台](https://github.com/jdk9/PinWitness/releases/download/v1.1.0/PinWitness-lab.zip) · [演示视频 MP4](https://github.com/jdk9/PinWitness/releases/download/v1.1.0/PinWitness-demo.mp4) · [五个本地模型逐题对照](https://jdk9.github.io/PinWitness/models/) · [目标验收表](docs/acceptance.md) · [开发记录](docs/log.md)

#嘉立创EDA AI生态热身赛

> 这里是开发主线。上方 1.1 的下载和视频保留原始体验。下文新增的自然语言查询、焊盘检索、模型复核和本机问答页可直接从本仓源码运行，无需下载模型。

LineCheck 的 A、B 两版都通过了嘉立创 EDA 专业版的原理图和 PCB 检查，飞线都是 0。A 版的线束接到 B 版的 J5，数据和时钟却会接反。把两版工程交给板证，它能找到互换的脚，给出源文件行号，还会找出两个位置明确、前后都没换网的参照脚。

![板证生成的 LineCheck B 换脚图。J5.3 从 SDA 改成 SCL，J5.4 从 SCL 改成 SDA。](docs/cards/R001.svg)

这是给改版工程师、线束装配人员和开源硬件复刻者用的离线命令行工具。输入是嘉立创 EDA 专业版的工程目录、`.eprj3`、带嵌入封装的 `.epcb2`，或含单个 `.epru` 的 `.epro2` 归档。运行不需要账号、浏览器插件、网络或模型密钥。工具不改写原生工程。

## 先试两种线序

打开[公开样板](https://jdk9.github.io/PinWitness/)。让一支表笔留在 J5.3，按两次「模拟接触」，再换到 J5.4 做另外两次。A 版有 4 项不符，B 版为 0。想追查差异，可直接打开[换脚报告](https://jdk9.github.io/PinWitness/reports/diagnose/)，核对原板和新版的源文件行号。

再试下方的「为什么有一项异常，却要复测四步？」。一条读数不符合设计，另一条看似正确，却与其余三步连成的通路矛盾。切换到「跳过 P012」，看看少一条证据会改变什么。

公开页面只演示随附样板。网页不会要求上传你的工程。要核对自己的设计或记录真实测量，请在本机使用离线程序。

## 一分钟复现

下载 [Release](https://github.com/jdk9/PinWitness/releases/latest) 中的源码或克隆本仓库。环境为 **Python 3.9 或更高版本**，只用标准库。保留示例工程完整目录。进入仓库根目录，运行以下命令。Windows 可将 `python3` 改为 `py -3 -X utf8`。

```sh
python3 demo.py
python3 -B -m unittest discover -s tests -q
python3 tools/capture.py --verify
python3 tools/faults.py
```

第一条顺序执行 7 个案例并检查预期退出码，最后显示 `7/7`。第二条运行回归测试，有 Node.js 时会追加网页脚本检查。第三条重跑演示中的 5 组命令，核对输入摘要、退出码及实际输出。第四条依次在临时副本注入掉网、平移和封装缺失，预期返回码为 1、0、2，最后显示 `3/3`。脚本会更新 `reports/` 下的同名示例报告。测量日志请单独保存。

另可运行 `python3 -B -I tools/verify_sources.py`，不打开编辑器，直接从两版原理图追到每根引出线。预期 10 份文件摘要一致，40 个原理图引脚都能与存档网表和 PCB 引脚表对上。只支持随附样板。

双击 `reports/diagnose/index.html`，选中 **J5.3**。在「辨别新旧线序」中先选 **通 J4.4**，再选 **断 J4.3**。报告中的橙色和青色分别表示两支表笔。点「聚焦」可以放大当前一对焊盘。「导出图卡」保存当前视图和计划指纹，「导出记录」保存手工输入。关闭前请导出，页面不向外发送工程或记录。

**不想安装 Python** 时，可以解压 [离线检查台](https://github.com/jdk9/PinWitness/releases/download/v1.1.0/PinWitness-lab.zip)，打开其中的 `index.html`。选择 A 版按四次「模拟接触」，再切换到 B 版重试。四个点对按实际工程的网名判断通断，预期 A 有 4 处不符、B 有 0 处。模拟结果不会写入检查单。

要读自己的工程，可用源码或 1.1 检查台内的 [单文件程序](https://github.com/jdk9/PinWitness/releases/download/v1.1.0/pinwitness.pyz)，把下方 `python3 -m pinwitness` 替换为 `python3 pinwitness.pyz`。从源码重建离线包可执行 `python3 -B -I tools/lab.py`。在 `dist` 中找到生成的 ZIP，完整解压后打开。`lab/index.html` 是待填充数据的源模板。

## 先比设计，再把表笔落到具体脚号

```sh
python3 -m pinwitness check examples/LineCheck-B --base examples/LineCheck-A --diagnose -o reports/diagnose
```

本例**有意返回 1**。打开新报告，设计差异有两条。两版的 `pcb/PCB1.epcb2` 第 249、250 行是 J5 的第 3、4 脚网络记录，第 254 行给出位号。J4 的参照记录在第 240、241 行。软件用命令行返回值提示换版风险，仍然生成完整报告。

只对**断电、未装元件、没有外接线的独立裸板**做下列测量。先看方形焊盘认 1 脚，用铜环接触表笔。表中的通断是按设计推导的预期。

| 固定点 | 另一支表笔依次接触 | A 版预期 | B 版预期 | 报告编号 |
|---|---|---|---|---|
| J5.3 | J4.4 → J4.3 | 断、通 | 通、断 | P012、W001 |
| J5.4 | J4.3 → J4.4 | 断、通 | 通、断 | P016、W002 |

第一组用于初筛，第二组交叉核对。两点都通、都断或两组结论冲突时，保留原记录，检查方向、表笔接触和板上连接。报告解释线序特征，无法证明实际板号或制造质量。

[导通步骤图卡](docs/cards/P012.svg) · [模拟异常图卡](docs/cards/W001.svg) · [网页导出的两项模拟记录](examples/simulated-old.json)

### 记录有矛盾时，先复测哪几步

生成上方的换版报告后，在网页中导入 [四条模拟读数](examples/simulated-conflict.json)，或者运行下面的命令。

```sh
python3 -m pinwitness audit reports/diagnose/report.json examples/simulated-conflict.json --explain
```

预期返回 4。W001 是唯一与设计不符的项。W002 填为断，但 P012 → W001 → P016 连成一条两端相同的导通路径。在接触稳定、导通可传递的假设下，四步无法同时成立。报告中可点四个编号逐项查看。先导出原记录，再整组复测。不能直接把 W001 改成预期值。

导入记录会先定位异常。没有异常则依次查找待复测和未测的项目。三个计数按钮可在对应项目间循环。跳过仍算待测。[为什么抽查会漏掉短接，以及四点穷举如何验证矛盾](docs/method.md#小规模穷举与漏检反例)

### 七个可运行案例

在仓库根目录依次执行。第 5、6 项分别依赖第 4、1 项的报告。第 7 项使用新的锁文件名，已存在的锁不会被覆盖。

| 案例 | 输入与条件 | 预期 |
|---|---|---|
| 1 | A 对照 A | 返回 0，20 焊盘，4 网，锁定项一致 |
| 2 | B 对照 A | 返回 1，J5.3 与 J5.4 互换，16 次同网、6 次隔离 |
| 3 | 单读 PCB，底面，限定 SDA、SCL，排除 J1.3 | 返回 0，9 点、7 次同网、1 次隔离，未指定基线 |
| 4 | B 对照 A，增加线序辨别 | 返回 1，复用 2 步、新增 2 步，总计 24 步 |
| 5 | 对照第 4 项审核模拟日志 | 返回 4，P012 与 W001 异常，22 步未填 |
| 6 | 将同一日志交给 A 版报告 | 返回 2，拒绝跨版回填 |
| 7 | 仅冻结 A 版 J5，再检查 B | 锁定返回 0，检查返回 1。复现两脚换网和同一组诊断测点 |

```sh
# 1
python3 -m pinwitness check examples/LineCheck-A --base examples/LineCheck-A -o reports/ok
# 2
python3 -m pinwitness check examples/LineCheck-B --base examples/LineCheck-A -o reports/swap
# 3
python3 -m pinwitness check examples/LineCheck-A/pcb/PCB1.epcb2 --face bottom --skip J1.3 --net SDA --net SCL --isolation -1 -o reports/partial
# 4
python3 -m pinwitness check examples/LineCheck-B --base examples/LineCheck-A --diagnose -o reports/diagnose
# 5
python3 -m pinwitness audit reports/diagnose/report.json examples/simulated-old.json
# 6
python3 -m pinwitness audit reports/ok/report.json examples/simulated-old.json
# 7
python3 -m pinwitness lock examples/LineCheck-A --ref J5 -o reports/j5-v1.json
python3 -m pinwitness check examples/LineCheck-B --lock reports/j5-v1.json --diagnose -o reports/connector
```

## 用在自己的项目

- `check 新版 --base 旧版` 直接比对全板。`lock 旧版 --ref J1 --ref J5 -o 接口.json` 冻结指定接口。`check 新版 --lock 接口.json` 复用规格。先确认哪份设计定义现有线束，基准和新版不要放反。
- 多板用 `--board 名称或UUID`，基准另用 `--base-board`。脚号先按位号、封装、焊盘号和图元 ID 关联，再做坐标变换。底面装配的器件暂不解析。`--face bottom` 仅改变可用测点和观察方向，显示的毫米数仍是设计坐标。
- `--tolerance 0.05` 设置位移复核阈值，单位 mm。`--strict` 将复核项也视为检查失败。整体改名需网络成员完整一致，且新网名原先未被占用。1.0 的局部锁无法排除外部原有网名时会保守阻断，可用原工程重新生成锁。只锁住接口时，同网远端成员变化会提示人工复核。
- `--net 名称` 和 `--skip 位号.脚号` 可重复。隔离默认抽查距离最近的 12 个不同网络对，`--isolation -1` 覆盖选定范围内所有可达网对，`0` 关闭常规隔离。`--diagnose` 明确请求的补测独立计数。查看全部选项可执行 `python3 -m pinwitness check --help`。
- 输出目录包含 `index.html`、`report.json`、`probes.csv`。CSV 的「线序固定点」与「配对步骤」可在纸面交叉查找。报告会包含网名、坐标和局部线路，分享前请核准工程许可。
- 给 `check` 增加 `--explain`，同时列出基准和新版的证据行。给 `audit` 增加相同选项，在 `mismatches` 中逐条列出异常点对、预期与填报值。

| 返回码 | 含义 |
|---|---|
| 0 | 检查执行完毕且没有被指定规则阻断，或日志已填完且未见异常。没有旧版时仍会显示未指定基线 |
| 1 | 发现阻断项，或严格模式下有待复核项。仍输出报告 |
| 2 | 输入、范围、版本或写入有误。不要引用该目录遗留的结果 |
| 3 | 测量记录未完整，包括跳过、没有形成点对 |
| 4 | 已有不符合预期的记录。未测项仍单独列出 |

## 能测到哪里

对于同一网络的 n 个可达焊盘，连通具有传递性。无故障且测量可靠时，一棵覆盖这些点的树只需 n−1 次导通判断。工具用 Prim 算法最小化所选点对的直线距离总和，不优化手腕移动路线，也不把次数降幅当成时间降幅。示例每网 5 点、共 4 网，逐对检查 40 次，树检查 16 次。常规隔离另计 6 次，双参照再加 2 次。

可达性按表面和显式排除项估计。没有分配网络的点、不足两点的网和不可达点都要另外核实。走线示意只绘制支持的图元，底面装配、重复物理脚号、缺失或矛盾的映射会停止解析。文件指纹用来防止记录误配，不证明操作者身份、铜层连通、阻抗或生产质量。其他边界见 [复核方法](docs/method.md)。

## 看一次完整复核

下图为 1.0 核心流程的无声节选。1.1 增加了读数矛盾演练和模型对照，见上方体验页。[下载完整演示片](https://github.com/jdk9/PinWitness/releases/download/v1.1.0/PinWitness-demo.mp4)（1 分 48 秒，1080p，内嵌中文字幕）或[单独的字幕文本](https://github.com/jdk9/PinWitness/releases/download/v1.1.0/PinWitness-demo.srt)。00:19 换入 B 版，00:44 开始双参照测量演练，01:01 审核两条模拟记录，01:23 临时注入三种故障。

[![同一根线束还能用吗？板证从 J5 的差异到实测计划再到记录复核的演示节选](docs/preview.gif)](https://github.com/jdk9/PinWitness/releases/download/v1.1.0/PinWitness-demo.mp4)

## 与 AI 助手协作

### “应该通吗”和“测对了吗”

在同一块板、同一份模拟记录上，用两种说法问同一条 P012。前者查设计，后者核对实际填报。模型只负责决定先打开哪份证据。焊盘、预期、读数和源行都由程序读取。

```sh
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --question "P012 应该通吗？" --explain
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --log examples/simulated-old.json --question "P012 测对了吗？" --explain
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --pin J5.3
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --log examples/simulated-conflict.json --step W002
python3 -m pinwitness desk examples/LineCheck-B --base examples/LineCheck-A --log examples/simulated-old.json -o my-board.html
```

| 要查什么 | 可核对的结果 |
|---|---|
| P012 的设计 | J4.4 与 J5.3 同属 SCL，设计预期通。对应新版 PCB 第 241、249 行 |
| P012 的记录 | 模拟表填了断，与设计预期不符。整张表已填 2 步，仍有 22 步空白 |
| J5.3 的变化 | 从 SDA 变成 SCL。与它相关的步骤有 P012、P020、P022 和 W001 |
| 换成另一份模拟记录看 W002 | 本步应断且填断，但另三步填通构成了矛盾路径。要一起复测 |
| 给自己的设计生成问答页 | 双击 `my-board.html`。输入步骤号、脚号或中英文问题，页面在本地检索这份快照 |

不要用旧快照判断后续修改。换版或补测后，以新文件名重新生成。快照含网名、差异和所给读数，请按工程资料妥善保管。页面不联网，不会修改原生工程或回填日志。

### 只读查询

`ask` 从原生工程重新计算，不写报告。可直接指定变化、双参照、计划覆盖或日志四个主题。以下命令均无需模型。

```sh
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --topic changes
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --topic probes
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --topic coverage
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --topic log --log examples/simulated-old.json
```

依次看到两个换脚及源行、四步落点、24 步计划、两项模拟异常与 22 步待测。查询成功返回 0。自动化检查仍用 `check` 和 `audit`。有基准时查询默认启用双参照，复核未启用双参照的旧计划请加 `--no-diagnose`。板面、筛选和隔离参数也须一致。

### 可选本地模型

直接用 `--question` 即可调用随包分类器。另有本地 GGUF 时，可用 `--question "两支表笔分别要碰哪些焊盘？" --runner /path/to/llama-completion --model /path/to/model.gguf --explain --json`。外部模型接收问题、公开例句以及内置分类器给的提示。工程和日志不会作为提示传给模型。只运行自己信任的本地程序。默认不下载权重。

先核对返回的主题。若选错，用 `--pin`、`--step` 或 `--topic` 直接查证。范围外或意思不明确时可能拒答。外部模型和内置分类器意见不一致时，保留原始选择与分歧。即使程序及时拦住错误选择，测试仍计失败。

[五个模型逐题对照](https://jdk9.github.io/PinWitness/models/) · [精确版本、十道题、运行命令、预期与失败记录](docs/models.md)。仅核对存档可执行 `python3 -B -I tools/model_check.py --verify` 和 `python3 -B -m unittest tests.test_model_runs`。

### 换个问法还能查对吗

1.1 的 10 道开发题得 47/50，换 20 道新题后只有 [51/100](docs/holdout.md)。1.3 重测这 20 道已知题是 [99/100](docs/regression.md)。为了判断程序在没见过的问法上有没有改善，每轮都先固定程序，再由另一位 AI 助手拟题。每题交给五家各一款本地模型。只要原始选择、退出码或程序返回的证据有一项不符，就不给分。每轮单列，不能把相同题的五份答卷视为五个独立样本。

| 独立新题 | 同题 1.1 | 本轮主方案 | 检查重点 |
|---|---:|---:|---|
| [第一轮 50 题](docs/paired.md) | 108/250 | 201/250 | 用相近例句检索代替固定例句 |
| [第二轮 100 题](docs/challenge.md) | 177/500 | 357/500 | 反向换版、换表面、换记录 |
| [第三轮 100 题](docs/field.md) | 139/500 | 435/500 | 加入合成串口和矛盾记录。要求脚位、步骤也准确为 430/500 |
| [第四轮 150 题](docs/transfer.md) | 240/750 | 653/750 | 新增双面总线。严格通过 648/750，去掉类别提示为 623/750 |

第三轮有 490 份答卷可见原始选择，其中 489 份与内置建议一致。单用内置分类器也有 86/100 严格通过，建议先用这个免费入口。打开检查台的 `models/field.html`，选「定位有误」，可复核第 91 题多返回一步的反例。详见[分类、查询和证据的分工](docs/intent.md)。

这些是本地整套查询的实测成绩，未改动外部模型权重。错误提示会带偏多家模型，详见[移除提示和干扰提示实验](docs/regression.md)。没有模型或推理程序，也能用下列命令逐项核对归档、原始选题和程序证据。

```sh
python3 -B -I tools/paired_verify.py
python3 -B -I tools/challenge.py --verify
python3 -B -I tools/field_verify.py
python3 -B -I tools/transfer_verify.py
python3 -B -I tools/regression.py
python3 -B -I tools/hint_probe.py --verify
```

### 助手技能

随附 [可选技能](skills/pinwitness-review/SKILL.md) 把自然语言需求转成上述命令，再要求助手引用证据。下载 [技能包](https://github.com/jdk9/PinWitness/releases/download/v1.1.0/pinwitness-review.zip) 后完整解压，可让助手按该目录的 `SKILL.md` 工作。示例请求为「线束按 A 版制作，B 版能否继续用？请给出源行号、两个参照脚和复测顺序。」[独立复核过程与边界](docs/method.md#助手接入)。

## 许可与致谢

工具、网页、文档和原创脚本按 [MIT](LICENSE) 发布。两块自制样板的设计源文件按 [CERN-OHL-P-2.0](examples/README.md) 发布。项目使用 AI 辅助编程、测试和文档整理。编辑器证据来自嘉立创 EDA 专业版 4.1.128，详见 [A](docs/evidence/A.json)、[B](docs/evidence/B.json) 与 [控制台运行记录](docs/evidence/console.json)。没有实际制板测量，也未宣称获得认证或奖项。
