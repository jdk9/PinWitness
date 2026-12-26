# 串口接线查询样例

这是一对**合成解析输入**。用于验证新的位号、网名、换脚位置和不完整测试表。每份文件由源码中的 `tools/serial_fixture.py` 写出最小记录流，只有元件、焊盘和网络映射。没有完整原理图、板框、走线、编辑器检查或实物，不能直接生产。完整的 EDA 样板见上级目录的 LineCheck。

R 和 S 各有 4 个接头，每个 5 脚。R 按 GND、UART_RX、RESET、3V3、UART_TX 排列。S 只对调 CN4.2 与 CN4.5。顶面查五个网络，排除 CN1.1、CN2.4，抽查三对网络的隔离，再加两个旧版参照点。

在源码根目录依次运行以下命令。比较产生两条换脚差异，返回 1。导入模拟记录后的审核返回 3。

```sh
python3 -B -I tools/serial_fixture.py
python3 -m pinwitness check examples/serial-test/S.epcb2 --base examples/serial-test/R.epcb2 --skip CN1.1 --skip CN2.4 --isolation 3 --diagnose -o reports/serial
python3 -m pinwitness audit reports/serial/report.json examples/serial-test/readings.json
python3 -m pinwitness ask examples/serial-test/S.epcb2 --base examples/serial-test/R.epcb2 --skip CN1.1 --skip CN2.4 --isolation 3 --log examples/serial-test/readings.json --pin CN4.2 --pin CN1.1
```

计数时要分清两对概念。两个被排除的焊盘不占步骤号。P004、P010 是已列入计划、填了跳过的步骤，和三条未填的一起算作待测。18 个可达点生成 13 步同网、3 步隔离、2 步补测。模拟记录有 13 个确定读数，均符合预期，仍有 5 步待测。
