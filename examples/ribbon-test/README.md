# 12 芯排线的换脚与漏测

这两份 .epcb2 只含合成的元件、封装和网络映射。用途是检验导入、换版比较、测点选择和记录复核。它们没有走线，不能生产。模拟记录来自人为设置的通断值，没有测量实物。

## 重现问题

在源码根目录运行以下命令。解压离线包后也可以把 `python3 -m pinwitness` 换成 `python3 pinwitness.pyz`。

```sh
python3 -m pinwitness ask examples/ribbon-test/G.epcb2 --base examples/ribbon-test/F.epcb2 --skip K11.6 --skip K33.3 --skip K44.7 --isolation 5 --log examples/ribbon-test/readings.json --question "K11.6 被排除了吗？"
```

- 两个版本都有四个 12 芯接头。G 版把 K44.10 和 K44.11 的 SYNC_P、SYNC_N 对调了。两份源文件第 73、74 行记录了这两脚的网名。只想看线序可以把最后的提问换成 `--topic probes --explain`。
- 第 6 脚只在底面。这里从顶面测量，还手动排除 K11.6、K33.3 和 K44.7。K11.6 同时满足两条限制，只减一次。48 脚中，K22.8 没有网名，另 6 个点不可用，剩 41 点，其中 12 个可从两面接触。
- 11 个网络中有 10 个可达。同网从 73 次逐对检查减为 31 步。常规隔离选 5 对，补测 W001、W002 又覆盖了 SYNC_N 和 SYNC_P 这一对。用 `--net-pair SYNC_P SYNC_N` 可直接核对。55 个隔离网对中有 10 对涉及不可达的 SHIELD，39 对可达但未安排，实际安排 6 对。
- 总计 38 步，已有 32 个通断值。P004 和 P032 跳过，另有 4 步没填。P022、P025 填断，W001、W002 填通，与基准线序预期一致，与 G 版预期不符。只能据此决定复查哪些位置，不能判定实物版本或质量。

全量源码中可运行 `python3 -B -I tools/ribbon_fixture.py` 核对样板能否逐字节重建。
