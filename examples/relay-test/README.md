# 两路继电器控制接口的换脚与旋转

U、V 用嘉立创 EDA 专业版 `.epcb2` 原生记录语法合成。两版都只有虚构的接口和焊盘映射，没有真实器件、板框或走线。**不得用于打样。** `readings.json` 是模拟填表，场景限定为断电、未装元件、无外接线的独立裸板。

RC2 是 8 脚控制口。RA5、RB9 各有 4 脚，朝向相反，分别引出 A、B 通道。RM12 是 6 脚监视口，TX20 是 5 脚检修口。以下命令在项目根目录运行。

## 从异常记录追到图纸

```sh
python3 -m pinwitness ask examples/relay-test/V.epcb2 --base examples/relay-test/U.epcb2 --face top --skip RM12.5 --isolation 4 --log examples/relay-test/readings.json --step P002 --step W002 --xy
```

RM12 的 2、4 脚交换网络，坐标不变。两版 `PAD_NET` 映射分别见第 59、61 行。RC2.2 在两版都接 DRIVE_A（第 34 行），RC2.6 都接 DRIVE_B（第 38 行），因此可以用这两个点分别核对。

| 固定点 | U → V | 另一端 | 步骤 | V 版预期 | 模拟填报 |
| --- | --- | --- | --- | --- | --- |
| RM12.4 | DRIVE_B → DRIVE_A | RC2.2 | P002 | 通 | 断 |
| RM12.4 | DRIVE_B → DRIVE_A | RC2.6 | W002 | 断 | 通 |
| RM12.2 | DRIVE_A → DRIVE_B | RC2.6 | P004 | 通 | 通 |
| RM12.2 | DRIVE_A → DRIVE_B | RC2.2 | W001 | 断 | 断 |

RM12.4 的两条填报符合 U，RM12.2 的两条符合 V。两组指向不同版本，不能据此认定整板版本。优先核对记录、脚号和参照点。

## 旋转后，哪只脚还在原位

```sh
python3 -m pinwitness ask examples/relay-test/V.epcb2 --base examples/relay-test/U.epcb2 --face top --skip RM12.5 --isolation 4 --pin TX20.3 --pin TX20.4 --xy
```

TX20 绕第 3 脚转了 180°，见两版第 64 行。第 3 脚仍在 (20.066, 30.734) mm。按脚号从 1 到 5，X 方向位移依次为 +12.954、+6.096、0、−7.874、−17.272 mm，Y 坐标均不变。第 4 脚虽未分配网络，位置变化仍会报告。这里使用两版共同的设计原点和轴向。

## 哪些点和网对仍缺证据

```sh
python3 -m pinwitness ask examples/relay-test/V.epcb2 --base examples/relay-test/U.epcb2 --face top --skip RM12.5 --isolation 4 --topic coverage --explain
python3 -m pinwitness ask examples/relay-test/V.epcb2 --base examples/relay-test/U.epcb2 --face top --skip RM12.5 --isolation 4 --log examples/relay-test/readings.json --topic log --explain
```

全板 27 点。顶面计划排除了 RM12.5。RC2.5、RM12.3、TX20.5 仅在底面，TX20.4 未分配网络。其余 22 点可达，含 8 个双面点。GUARD 无可达点，VREF 还剩 RC2.4 可参与隔离检查。

同网逐对检查需要 30 步，生成树用 15 步。再加 4 步常规隔离和 2 步双参照补测，共 21 步。W001、W002 都检查 DRIVE_A 与 DRIVE_B，去重后共安排 5 个隔离网对。其余 23 对中，7 对涉及 GUARD，16 对两端可达但未安排。

已有 17 步填了通断，其中 15 步符合预期，P002、W002 不符。P008、P016 显式跳过，P011、P018 留白，这 4 步都还待测。

## 离线复核

在源码根目录运行 `python3 -B -I tools/relay_check.py` 可逐字节重建两版输入，并按独立写出的坐标、网名、行号和点对清单核验计划与记录。`python3 -B -m unittest tests.test_relay_fixture` 还会检查错版记录、篡改的端点和排除条件能否被发现。
