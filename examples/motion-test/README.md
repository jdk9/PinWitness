# 同一张板上，区分换网和移位

M、N 是编码器转接板的两个合成版本，含 4 个不同朝向的 9 脚接口。没有走线，也没有生产文件。readings.json 是人为设置的底面检查记录。这里没有实物测量数据。

## 先看图纸

在源码根目录运行下列命令。离线包中可把 `python3 -m pinwitness` 换成 `python3 pinwitness.pyz`。

```sh
python3 -m pinwitness ask examples/motion-test/N.epcb2 --base examples/motion-test/M.epcb2 --face bottom --skip EX7.6 --skip EX10.7 --skip EX13.8 --isolation 4 --pin EX10.2 --pin EX13.3 --xy
```

| 焊盘 | M 版网名 | N 版网名 | X、Y 变化（mm） |
| --- | --- | --- | --- |
| EX10.2 | VCC | VCC | +0.635，−0.254 |
| EX13.3 | ENC_A | ENC_B | 0，0 |

EX10 的 9 个焊盘整体平移。EX13 的 3、4 脚互换网络。两份文件采用相同的原点和轴向。设计坐标不镜像，也不代表夹具坐标。报告里的底面视图则按从底面观察显示。

## 再看记录

```sh
python3 -m pinwitness ask examples/motion-test/N.epcb2 --base examples/motion-test/M.epcb2 --face bottom --skip EX7.6 --skip EX10.7 --skip EX13.8 --isolation 4 --log examples/motion-test/readings.json --step P007 --step W001 --xy
```

两步都涉及 EX13.3。P007 比较 EX4.4，预期通、表中填断。W001 比较 EX4.3，预期断、表中填通。单看这两项更接近 M 版，需复核记录及设计版本，无法仅凭这两项断定整板身份。

全表 27 步，其中填过通断 21 步，有 2 步异常。另外跳过 2 步、空白 4 步。SHIELD 仅有顶面点，在这份底面计划里不可达。EX10.7 还被显式排除，只计一个不可用焊盘。

## 复现

`python3 tools/motion_fixture.py` 按源参数重建两个文件并逐字节验证。生成器在源码包中，使用标准库与合成记录工具，未引入外部工程。
