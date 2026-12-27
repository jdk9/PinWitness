# 总线样例 · 为什么这只脚没有测

这是合成的最小解析输入，用来检查底面、两面可达、手动排除、未分配网络和双参照。它没有完整走线和制造资料，不能交付生产。两个文件均可用 [生成脚本](../../tools/bus_fixture.py) 逐字节复核。全部读数均为模拟值。

从仓库根目录运行以下命令。离线包内将 `python3 -m pinwitness` 换成 `python3 pinwitness.pyz`。Windows 可用 `py -3` 替代 `python3`。

```sh
python3 -m pinwitness ask examples/bus-test/E.epcb2 --base examples/bus-test/D.epcb2 --face bottom --skip X2.5 --skip X1.7 --isolation 4 --log examples/bus-test/readings.json --question "看一下 P004 和 W002 记录跟预期相符吗"
python3 -m pinwitness ask examples/bus-test/E.epcb2 --base examples/bus-test/D.epcb2 --face bottom --skip X2.5 --skip X1.7 --isolation 4 --pin X2.5 --pin X3.6 --pin X1.5 --pin X2.1
```

1. E 相比 D 互换了 X4.2 和 X4.3 的 BUS_H、BUS_L。P004 和 W002 共享 X4.3。前者按 E 应通却填了断，后者按 E 应断却填了通。22 项均有读数，20 项与预期相符。两项不符仍需复核，记录本身无法确定原因。
2. X2.5 是底面焊盘，参数将它排除。X3.6 只在顶面。X1.5 没有分配网络。X2.1 是两面可达的通孔，X2.7 同样接地。只写 X2@GND 无法指明其中哪一个，请给出完整脚号。
3. 28 个焊盘中，21 个可达，2 个手动排除，4 个在另一面，1 个无网名。6 个网之间有 15 对，WAKE 一点都摸不到，当前条件下只剩 10 对可选。常规隔离取 4 对。双参照另加 2 步，涉及的 BUS_H 和 BUS_L 已被常规隔离选中，去重后仍为 4 对，未覆盖 11 对。

按本样例的顶面元件坐标变换检查封装内不同铜面。程序遇到底面贴装元件会明确退出，未实现任意镜像和层替换。样例没有验证实物可探性。
