# 目标与验收约定

每项均须给出可复现的输入、命令与期望输出。失败也输出可读的原因，避免「没有读到数据」变成「没有问题」。

| 目标 | 比重 | 通过条件 |
|---|---:|---|
| A. 从工程取证 | 25% | 直接打开自制 .eprj3 与 .epcb2，按封装、位号、焊盘编号和图元标识联结，复原旋转后的物理落点，保留来源行号；遇歧义停止。 |
| B. 接口兼容性 | 30% | 与基线或锁定规格比对，区别脚位换网、断开、消失、整体改名和纯位移，报告原值、新值与受影响的物理引脚。 |
| C. 双表笔计划 | 25% | 在裸板上为选中网络生成连通检查树，补充不同网络间的隔离抽查。说明覆盖边界，量化与逐对测试相比减少的次数。 |
| D. 复核交付 | 20% | 输出机器可读证据、离线交互图与可打印检查单。记录人工测量，拒绝把另一版记录混入当前项目。正常及故障样例均可本地重跑。 |

## 验收边界

- 输入取自 PCB 设计意图。结果不证明走线已经连好，不替代 DRC、制造厂飞针测试及实物验证。
- 仅面向断电、无器件、无外接线的独立裸板。任何网络间隔离结论都注明实际探测范围。未记录即未测。
- 规则判定可离线复现。使用 AI 辅助开发和编写测试，不以生成式模型猜测接线或测量结果。

## 1.0 交付实录

比重取自立项时的自定目标。表中列的是作者可复查的工程结果，实际评分由主办方决定。

| 目标 | 根目录下的复现命令 | 观察到的结果与证据 |
|---|---|---|
| A | `python3 -B -m unittest tests.test_examples tests.test_native tests.test_sources` | 两版各 20 脚，解析网名与[编辑器](evidence/B.json)及原理图网表一致。坐标误差均小于 0.001 mm。验证了选板、删除记录、压缩包和异常输入。 |
| B | `python3 demo.py` 和 `python3 tools/faults.py` | 同版兼容，B 对 A 找到 J5.3、J5.4 互换。锁定 J5 后仍能定位。掉网返回 1，平移只提示复核，缺封装返回 2。[注入与错误输出](evidence/faults.json) |
| C | `python3 -B -m unittest tests.test_plan tests.test_diagnose` | 40 次同网检查缩为 16 次，跨网 6/6，额外 2 步。四步线序对照中复用 P012 和 P016。底面筛选后剩 9 点，7 次同网及 1 次隔离。[测点图](cards/P012.svg) |
| D | `python3 tools/capture.py --verify` 和 `python3 -B -I tools/lab.py` | [5 组命令记录](evidence/console.json)可对照。两条模拟输入被标记为异常，22 条未填。换成 A 版报告后拒绝同一日志。三个发行包解压复跑通过。 |

完整测试执行 `python3 -B -m unittest discover -s tests -q`。Python 3.9.6 和 3.12.16 下均为 88 项通过。每个脚本单独运行，命令中的 `python3` 可替换为实际解释器路径。

### 浏览器手动验收

1. 解压发行包 `PinWitness-lab.zip` 并打开 `index.html`。保留默认 A 版，依次按四次模拟接触，观察 4/4 不符。改成 B 版，计数归零，同样四步均符合。模拟输入不会填入实测表。
2. 打开换脚报告，核对 J5 两脚和第 249、250 行。选 J5.3，依次进入 P012 和 W001，确认一支表笔保持在 J5.3。尝试导出图卡和记录。参见[网页实际导出的图卡](cards/W001.svg)。
3. 在换脚报告中导入 `examples/simulated-old.json`，两步应显示异常。再到正常基准报告导入同一文件，检查提示是否为计划指纹不符。用打印预览核对页首版本和两组诊断步骤。实际纸张输出和实板测试不在本次验证范围。

另有三份硬件设计参与对照，详见[方法、数据与局限](method.md)。

## 1.1 以来的增量验收

以上 88 项与演示片对应 1.0 的历史版本。以下验证保留原立项目标及比重。所有命令都从源码根目录运行。

| 目标 | 新增检查 | 可复核结果 |
|---|---|---|
| A | `python3 -B -I tools/verify_sources.py` | 10 份文件核对摘要。由两份原理图逐点重建 40 脚，与编辑器存档比对。改错 B 版原理图第 188 行后会定位到 J5.3 |
| B | `python3 -B -m unittest tests.test_connectivity_accuracy.ScopedNames` | 局部锁复用旧网名会阻断。穷举三脚的 3,969 组换版，逐组与独立判据比对 |
| C | `python3 -B -m unittest tests.test_connectivity_accuracy.ProbeCoverage` | 五端子两种可达范围，各验证 2,704 组连通划分。六网反例展示默认 12/15 抽查的盲区 |
| D | `python3 -B -m unittest tests.test_connectivity_accuracy.ContinuityEvidence tests.test_lab_view` | 4,096 种四端子日志对照全部 15 种连通划分。相同日志再核对网页与 Python 的矛盾结果、最短路径和顺序 |
| 可选查询 | `python3 -B -m unittest tests.test_query tests.test_model_runs tests.test_gallery` | 原始工程重算四类答案，与模型选中的主题逐条对照，包含选错和拒答。[本地模型实测](models.md)单独记分 |
| 新问法 | `python3 -B -I tools/field_verify.py --misses` | 三版共 1,500 次外部尝试、200 次内置查询。核对[新题和指定目标](field.md)，与[旧题回归](regression.md)分开记分 |

完整运行 `python3 -B -m unittest discover -s tests -q`。安装 Node.js 才会运行网页脚本测试，缺少时会报告跳过数量。脚本使用模拟 DOM，不需要第三方包。GBK、CP1252 是重定向编码测试，没有在 Windows 真机上运行。

### 不安装软件的复核路径

在[在线演练](https://jdk9.github.io/PinWitness/)或离线检查台选择「原记录」「跳过 P012」「W001 复测为断」。三个状态各自从相同的四条模拟读数开始，应分别出现 1 项异常且存在矛盾、1 项异常但通路证据不足、4 项符合且仍有 20 步未测。导入 [模拟矛盾日志](../examples/simulated-conflict.json) 至换脚报告，还可点选 W002、P012、W001、P016 逐一定位。

打开[五模型对照](https://jdk9.github.io/PinWitness/models/)，切换任意一道问题，先看预期，再核对模型原始输出和程序返回的证据。该页只回放归档。
