# LineCheck-4 双版本样板

这是为验证接口兼容性专门绘制的四线分配测试板。每版有五个 1×4 排针，2.54 mm 间距，板框 50.80 × 15.24 mm，左上角斜切，方焊盘为 1 脚。用嘉立创 EDA 专业版 4.1.128 打开各自目录内同名 .eprj3 即可检查图纸。保留原目录结构。

| 接口 | 第 1 脚 | 第 2 脚 | 第 3 脚 | 第 4 脚 |
|---|---|---|---|---|
| A 版全部插座 | GND | 3V3 | SDA | SCL |
| B 版 J1 到 J4 | GND | 3V3 | SDA | SCL |
| B 版 J5 | GND | 3V3 | SCL | SDA |

B 版特意改了原理图和布线，末段通过双面交叉实现在 J5 换脚。因此两版各自的原理图和 PCB 都一致。**不可把 B 版按 A 版线序直接投入使用**。验收数据见 [A 版](../docs/evidence/A.json) 与 [B 版](../docs/evidence/B.json)。两份数据是编辑器读取结果，未制作实物。

这两个样板由 eda_zyeedwbt 为 PinWitness 新设计，使用 [CERN-OHL-P-2.0](LICENSE-CERN-OHL-P-2.0.txt)。保留此声明，复制和修改时请随附相应源文件与许可说明。Copyright (c) 2026 eda_zyeedwbt。

## 三份模拟记录

以下前两份对应 B 对 A、默认顶面、启用 `--diagnose` 的 24 步计划。三份记录均为模拟。

- [旧线序](simulated-old.json) 在 J5.3 填入与旧版相符的两条读数，P012 与 W001 都不符，22 步待测。
- [互相矛盾的读数](simulated-conflict.json) 只在 W001 与 B 版预期不同。W002 的断开与其余三步形成的导通路径冲突，请整组复核。20 步待测。

### 用 A 版替换 B 版，观察相同编号为何不能跨计划复制

[备用板记录](simulated-return.json) 的基准改为 B，当前板为 A。仅检查底面的 SDA 和 SCL，排除 J1.3，得到 9 个可达点和 10 个步骤。接口差异仍比对全板。可以比较返回的两对焊盘。

```sh
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --log examples/simulated-old.json --step W001
python3 -m pinwitness ask examples/LineCheck-A --base examples/LineCheck-B --net SDA --net SCL --skip J1.3 --face bottom --log examples/simulated-return.json --step W001 --step W002 --step P002
```

上一份的 W001 是 J4.3 ↔ J5.3，这一份变成 J4.4 ↔ J5.3。两者不能混用。这一份有 6 步填了通断、4 步待测。P002 跳过，仍在待测中。W001 填报和设计相反。W002 单看符合预期，但和 P007 → W001 → P004 的导通路径冲突。

在仓库或离线检查台根目录运行 `python3 -B -I tools/verify_sources.py`，可独立核对两版原理图的引脚与编辑器存档。
