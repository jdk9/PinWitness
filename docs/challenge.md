# 第二轮新题对照 · 方向倒过来还能答对吗

五款本地模型各回答同一组 100 道新问题。旧版 177/500，第二轮检索版 **357/500**。通过率从 35.4% 到 71.4%，增加 36.0 个百分点。内置分类器单独测试为 **80/100**。这组题使用两份不同的计划和模拟记录。题目在开发第二轮检索版时未用过，实测后已用于下一轮开发。

[先定协议](challenge-protocol.md) · [版本和输入摘要](evidence/challenge/manifest.json) · [原题与期望](evidence/challenge/questions.json) · [全部输出](evidence/challenge/) · [在线逐题查看](https://jdk9.github.io/PinWitness/models/challenge.html)

## 结果怎么看

| 本地模型 | 1.1.0 | 第二轮检索版 | 错转对 | 对转错 | 新版无输出 | 被拦截 |
|---|---:|---:|---:|---:|---:|---:|
| [Qwen3-0.6B](evidence/challenge/after-qwen3.json) | 43/100 | 79/100 | 42 | 6 | 1 | 2 |
| [SmolLM2-360M](evidence/challenge/after-smol.json) | 38/100 | 78/100 | 49 | 9 | 2 | 1 |
| [Granite-4.0-350m](evidence/challenge/after-granite.json) | 29/100 | 69/100 | 46 | 6 | 0 | 7 |
| [MiniCPM5-1B](evidence/challenge/after-mini.json) | 39/100 | 82/100 | 50 | 7 | 2 | 0 |
| [OLMo-2-0425-1B](evidence/challenge/after-olmo.json) | 28/100 | 49/100 | 33 | 12 | 2 | 4 |
| 合计 | **177/500** | **357/500** | **220** | **40** | **7** | **14** |

每次必须通过原始选项、最终选项、退出码、整份主题证据和展示文本的核对。模型选了某个主题、内置分类器要求拒答时，两者的分歧都会保留。14 次拦截全部计错。两版都答对的有 137 次，两版都错的有 103 次。按题目看，42 题五款都通过，15 题五款都未通过。

| 分组 | 1.1.0 | 第二轮检索版 | 错转对 | 对转错 |
|---|---:|---:|---:|---:|
| 中文 | 89/250 | 185/250 | 110 | 14 |
| 英文 | 88/250 | 172/250 | 110 | 26 |
| B 对 A，顶面全板 | 81/250 | 181/250 | 119 | 19 |
| A 对 B，底面两网 | 96/250 | 176/250 | 101 | 21 |
| 接口变化 | 50/100 | 72/100 | 35 | 13 |
| 表笔预期 | 17/100 | 66/100 | 54 | 5 |
| 测量记录 | 11/100 | 78/100 | 67 | 0 |
| 计划范围 | 48/100 | 74/100 | 35 | 9 |
| 应拒答 | 51/100 | 67/100 | 29 | 13 |

1.1.0 在 100 次范围外提问中给了 49 次不相关的证据。第二轮检索版给了 24 次，另有原始选题错误被拦截、无输出等情况。检索版在 400 次范围内提问中也有 73 次最终拒答。实际使用中应核对主题，不确定时直接按编号、指定主题或打开原报告。

## 查证到什么程度

- 第 2 题问 P012 的填报和结果。B 对 A 时，J4.4 和 J5.3 设计应通，记录填断。换回 A 的底面计划只有 10 步，根本不存在 P012。不能跨计划移用步骤号。
- 28 道记录或表笔题包含本轮程序能识别的明确步骤号或点号。要求逐一核实点对、网名、文件、源行号、通断预期、填报、状态和矛盾标志。内置分类器通过 24/28，五款模型合计通过 100/140。
- 第 57、79、94 题都提到了被排除的 J1.3。选错主题后，程序尝试读取该点的测量步骤，找不到就以 2 退出，没有标准输出。合计 7 次外部模型调用和 2 次内置调用，全部保留并计错。第 79 题问谁同意排除该脚，输入里没有这项人员信息。
- 第 1 题问 B 板 J5 的 3 脚是否仍为数据。五款都未通过。缺少针对自然脚号和跨版本比较的辨识，促使下一版补上按引脚查新旧网络的能力。
- 这一轮只核验模型能否选中正确主题，以及程序是否按主题给出真实、完整的证据。证据可能覆盖整组引脚，不能由通过数推断每个细节都有单独解答。这里没有实板测量，也没有改动五份 GGUF 的权重。

## 离线复核

在源码根目录执行下列命令。不需下载模型。

```sh
python3 -B -I tools/challenge.py --verify --misses
python3 -B -m unittest tests.test_challenge -q
```

如需自己复跑，请使用[协议](challenge-protocol.md)对应的两份源码，并保留本仓库作为评测入口。`--source` 指向待测版本，`--out` 只接收新文件。改成自己的模型路径，按各个版本和模型分别执行。用同一目录放齐 11 个输出，再执行末行。

```sh
python3 -B -I tools/challenge.py --source ../before --version before --name qwen3 --runner /path/to/llama-completion --model /path/to/qwen3.gguf --out runs/before-qwen3.json
python3 -B -I tools/challenge.py --source ../candidate --version after --name qwen3 --runner /path/to/llama-completion --model /path/to/qwen3.gguf --out runs/after-qwen3.json
python3 -B -I tools/challenge.py --source ../candidate --version after --name index --out runs/after-index.json
python3 -B -I tools/challenge.py --folder runs --verify
```

所有首次输出均按 SHA-256 保存，同样的标准输出只存一份。单次计时包含启动 Python、读工程、加载模型和生成证据，不宜用来比较其他机器的推理速度。各组问题由独立 AI 助手编写，同组的五个模型共享题目。早期的 [20 道题](holdout.md) 和[首轮 50 道题](paired.md)不能与本轮结果合并为一个泛化分数。
