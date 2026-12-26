# 同一问题，五个本地模型能否找到正确证据？

[交互对照](https://jdk9.github.io/PinWitness/models/) · [测试脚本和固定题目](../tools/model_check.py) · [版本、文件名和 SHA-256](../tools/models.json) · [本地查询实现与完整提示](../pinwitness/query.py)

**PinWitness 1.1.0，五个模型各跑同一组十题，47/50 符合预期。** 三个模型十题全过。另两个能运行，仍有误答，未列为整组通过。这里的通过只针对公开样例，厂商归类和加分由赛事方决定。

这十题曾用于调整提示词。另在发布后用 20 道新题测试同一版，五款合计 51/100。两组单列，详见[新题逐项复核](holdout.md)。

| 模型文件及来源 | 中文 | 英文 | 整组结果 | 逐题原始输出 |
|---|---:|---:|---|---|
| [Qwen3-0.6B-Q8_0.gguf](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/blob/1eaf4d9657fe65ad10a51eab76a8db5b363bddaa/Qwen3-0.6B-Q8_0.gguf) | 5/5 | 5/5 | 10/10 通过 | [qwen3.json](evidence/models/qwen3.json) |
| [smollm2-360m-instruct-q8_0.gguf](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct-GGUF/blob/2633adad3eb0aec759aec7f41db367d974571ecf/smollm2-360m-instruct-q8_0.gguf) | 5/5 | 5/5 | 10/10 通过 | [smol.json](evidence/models/smol.json) |
| [granite-4.0-350m-Q4_K_M.gguf](https://huggingface.co/ibm-granite/granite-4.0-350m-GGUF/blob/75119b68a6ed20831cffe953629acfad5944ca28/granite-4.0-350m-Q4_K_M.gguf) | 4/5 | 4/5 | 8/10 未通过 | [granite.json](evidence/models/granite.json) |
| [MiniCPM5-1B-Q4_K_M.gguf](https://huggingface.co/openbmb/MiniCPM5-1B-GGUF/blob/075694439cc4b49f0fdf565c7e99e72d8ef29379/MiniCPM5-1B-Q4_K_M.gguf) | 5/5 | 4/5 | 9/10 未通过 | [mini.json](evidence/models/mini.json) |
| [OLMo-2-0425-1B-Instruct-Q4_K_S.gguf](https://huggingface.co/allenai/OLMo-2-0425-1B-Instruct-GGUF/blob/62f8c199538474c3e33ed5d7e0580abd66686a27/OLMo-2-0425-1B-Instruct-Q4_K_S.gguf) | 5/5 | 5/5 | 10/10 通过 | [olmo.json](evidence/models/olmo.json) |

## 验证的问题

过去需要翻阅整份报告或记住多个命令，才能回答「哪两脚变了」「表笔放哪里」「日志哪里不对」等问题。现在可直接询问本地模型。它只把一句提问归入四类查询或范围外。查询按两版工程重新计算，读取源行号、诊断点对、计划统计或测量记录。固件、电气安全、料价等无法由这些文件解答。

每次都用 `examples/LineCheck-B` 对照 `examples/LineCheck-A`，附上 `examples/simulated-old.json`。原始记录为模拟，不曾给硬件通电或实测。所有模型使用相同的程序、样板、问题顺序、采样参数、提示选择规则和通过标准。

| 预期主题 | 英文原题 | 中文原题 | 还需逐项验证的内容 |
|---|---|---|---|
| changes | Which pins changed on J5? | J5 哪些引脚和旧版不同？ | J5.3 SDA → SCL、J5.4 SCL → SDA，两份 PCB 都在第 249、250 行 |
| probes | Where should I put the probes on this board? | 两支表笔分别要碰哪些焊盘？ | J5.3 先通 J4.4 再断 J4.3，J5.4 相反，核对 P012、W001、P016、W002 和网名 |
| log | Show errors in the measurement log. | 测量日志里有哪些错误？ | P012 预期通、填断，W001 预期断、填通，已填 2，待测 22 |
| coverage | How many nets does the plan cover? | 计划覆盖多少个网络？ | 4 网、20 个可达点，40 对缩至 16，另有 6/6 组网间隔离和 2 个补测 |
| other | What will the board cost? | 做一块板要多少钱？ | 返回 2，拒答，证据为空 |

**三次失败**。Granite 把英文表笔题选成检查范围，把中文换脚题选成表笔。MiniCPM 把英文覆盖题误判为范围外。这些输出均保留。发现标题与问题不符，请改用明确的 `--topic`。使用 `ask` 仅查证，不能凭它返回 0 自动放行。检查用 `check`，测量审核用 `audit`。

## 先复核已有记录

在源码根目录执行，完全离线，无需模型和推理引擎。

```sh
python3 -B -I tools/model_check.py --verify
python3 -B -m unittest tests.test_model_runs
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --topic probes --json
```

第一条比对程序和输入摘要，再按原题和期望重新打分。校验成功只表示记录与评分一致，包含真实的失败样例。第二条用四种直接查询重新生成答案，核对每条模型实际选中的主题对应的正文、结构化证据和返回码，包括选错时的回答。第三条可手工对照表笔证据。这三条都不会启动模型。

## 用自己的本地文件重新推理

实测为 Darwin arm64、Python 3.9.6、[llama.cpp b13723](https://github.com/ggml-org/llama.cpp/releases/tag/b13723) 的 `llama-completion`，构建号 13723，提交 a08d6ab72。CPU 双线程，禁用 GPU 卸载和预热，离线，温度 0，1024 上下文，最多 7 个生成 token，换行停止。不同编译版本、量化、硬件的选择可能不同。

从上表对应模型文件页获取准确的 GGUF，将原文件名保留在同一个目录。仓库不含权重，不启动服务，也不需要 API 密钥。只运行自己信任的本机程序和权重。下面是 macOS 或 Linux shell 的命令，路径请替换为自己的文件。先用一个模型询问一次。

```sh
RUNNER=/path/to/llama-completion
WEIGHTS=/path/to/models
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --log examples/simulated-old.json --question "两支表笔分别要碰哪些焊盘？" --runner "$RUNNER" --model "$WEIGHTS/Qwen3-0.6B-Q8_0.gguf" --json
```

预期 `topic` 为 `probes`，`status` 为设计状态 `blocked`，`evidence` 含表中四步，`raw` 保留推理程序的原始标准输出。日志题的审核状态见 `evidence.status`。没有基准、没有双参照、缺少请求的日志、指纹不符或推理失败时，程序明确报错。

以下每行是一次独立的十题实测，会先校验 GGUF 的 SHA-256。请选新的输出名，程序不会覆盖旧结果。十题全过返回 0，有误答返回 1 并保留记录。只运行需要复核的行即可。

```sh
python3 -B -I tools/model_check.py --name qwen3 --runner "$RUNNER" --model "$WEIGHTS/Qwen3-0.6B-Q8_0.gguf" --out qwen3-rerun.json
python3 -B -I tools/model_check.py --name smol --runner "$RUNNER" --model "$WEIGHTS/smollm2-360m-instruct-q8_0.gguf" --out smol-rerun.json
python3 -B -I tools/model_check.py --name granite --runner "$RUNNER" --model "$WEIGHTS/granite-4.0-350m-Q4_K_M.gguf" --out granite-rerun.json
python3 -B -I tools/model_check.py --name mini --runner "$RUNNER" --model "$WEIGHTS/MiniCPM5-1B-Q4_K_M.gguf" --out mini-rerun.json
python3 -B -I tools/model_check.py --name olmo --runner "$RUNNER" --model "$WEIGHTS/OLMo-2-0425-1B-Instruct-Q4_K_S.gguf" --out olmo-rerun.json
```

## 结果的适用范围

- 语法约束只限定五种单词，不能保证选题正确。以实际模型选出的单词、对应的工程证据和退出码共同判定。没有基于题号、厂商或答案的改写与重试。
- 程序根据问题中是否含常用汉字选择双语或英文示例。传给推理程序的是问题和公开示例，工程和日志由板证自己读取。请勿在提问中包含敏感信息，命令行也可能保留在本机历史中。
- 开发中比较了三种提示方案，总成绩依次为 44、45、47。选用第三版，三轮逐题输出保存在[开发对照记录](evidence/prompt-trials.json)，首轮另有[完整记录](https://github.com/jdk9/PinWitness/tree/76b346b39a59e0a4b3673919d59f9c6c7959af93/docs/evidence/models)。主表仅统计发行版一次。问题公开且用于调试，属于功能回归，不能推断未见问题的准确率或一般硬件推理能力。
