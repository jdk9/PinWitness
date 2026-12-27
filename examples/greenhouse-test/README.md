# Mist 双探头转接板

这是给板证离线解析器使用的合成工程。虚构的小型温室采集器分别采集根区和冠层信号。两版文件仅包含工程索引、板框、封装、焊盘和网络映射。没有布线、原理图、实物或编辑器验收，不能用于制造或真实接线。所有读数都是刻意编造的测试数据。

| 接口 | 用途 |
| --- | --- |
| CN31 | 采集主机 |
| SD2、SD14 | 根区探头、冠层探头 |
| KM8 | 信号观察口，末脚预留 |
| VB5 | 供电与状态接口 |
| RD20 | 两路就绪信号 |

## 核对样例

在仓库根目录执行以下命令。第一条重新生成工程内容并与样例逐字节比对。第二条核对两版的坐标、网络、来源行、计划和模拟记录。

```sh
python3 -B -I tools/greenhouse_fixture.py
python3 -B -I tools/greenhouse_check.py
```

如需另存一套工程，可运行 `python3 -B -I tools/greenhouse_fixture.py --export mist-copy`。目标目录必须尚未创建。该选项仅导出两版工程，原始模拟记录保留在本目录。

[模拟记录](readings.json) 绑定到 [Mist-26](Mist-26/Mist-26.eprj3) 相对 [Mist-23](Mist-23/Mist-23.eprj3) 的计划。使用底面，手工排除 KM8.3 和 VB5.3，普通隔离数量为 5，启用版本诊断。对应参数如下。

```text
examples/greenhouse-test/Mist-26 --base examples/greenhouse-test/Mist-23 --face bottom --skip KM8.3 --skip VB5.3 --isolation 5 --diagnose
```

样例同时包含信号对调、同一网络更名和接口平移。记录中有相符、不符、跳过和空白项，且有一条断开记录与已有导通路径矛盾。核验脚本通过表示能复现这些预设现象，模拟记录的审核结果仍为 `failed`。更换版本方向、测量面或排除条件后应重新核对计划指纹。
