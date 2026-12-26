# 换一种问法，选题还可靠吗？

**要查已填记录，直接选 `--topic log`。** 例如「看这次回填的检查表，还有哪些项目没测？」五个小模型都没选对。两个给了计划覆盖，三个拒答。按计划应当测什么和实际还剩什么，必须分开看。

[逐题切换和直接查询](https://jdk9.github.io/PinWitness/models/extra.html) · [全部 20 题及期望](evidence/holdout/questions.json) · [验证脚本](../tools/holdout.py) · [受测版本](https://github.com/jdk9/PinWitness/tree/ed409f8d900a3fdfa96a63532db03efa91d3c5c7)

## 先绕过选题，拿到证据

在源码根目录运行。不下载模型，不需要账号。

```sh
python3 -m pinwitness ask examples/LineCheck-B --base examples/LineCheck-A --log examples/simulated-old.json --topic log --json
```

查看 `evidence.pending`，其中有 22 个待测编号。`evidence.failed` 是已经填过且异常的 P012 和 W001。若去掉 `--json`，可看到两项预期与填报值及待测总数。这里用的是模拟日志。要求自动化检查的场景，请运行 `check` 与 `audit`。查询成功仅表示取到了相应主题的证据。

| 要核对的内容 | 明确指定 | 对这组样例应看到 |
|---|---|---|
| 新旧接口差异 | `--topic changes` | 两个换脚和来源行号 |
| 表笔落点 | `--topic probes` | J5.3、J5.4 对两个参照，网名见 JSON |
| 计划规模 | `--topic coverage` | 全部 24 步，不能推出尚余多少步 |
| 测量记录 | `--topic log --log examples/simulated-old.json` | 两项异常和 22 步待测 |
| 选型、额定电流、走线长度 | 不支持 | 即使收到其他主题的真实数据，也不能据此作答 |

## 两组问题分开统计

[开发回归](models.md)有 10 个中英文问题，曾用于调整示例。1.1.0 发布后，另一个没有看到原题、提示词及实现的 AI 助手根据工具功能和样板背景，另拟了 20 题及期望主题。每个主题两道中文、两道英文。在推理前固定题目和顺序，未按表现剔除问题。没有改提示、重试改分或合并成一个总分。新题是合成测试，未征集真实用户问法，工程与日志仍是原样板。

| 模型与新题原始记录 | 开发回归 | 新题中文 | 新题英文 | 新题合计 |
|---|---:|---:|---:|---:|
| [Qwen3-0.6B](evidence/holdout/qwen3.json) | 10/10 | 7/10 | 6/10 | 13/20 |
| [SmolLM2-360M-Instruct](evidence/holdout/smol.json) | 10/10 | 6/10 | 4/10 | 10/20 |
| [Granite-4.0-350m](evidence/holdout/granite.json) | 8/10 | 3/10 | 3/10 | 6/20 |
| [MiniCPM5-1B](evidence/holdout/mini.json) | 9/10 | 6/10 | 6/10 | 12/20 |
| [OLMo-2-0425-1B-Instruct](evidence/holdout/olmo.json) | 10/10 | 5/10 | 5/10 | 10/20 |
| 合计 | 47/50 | 27/50 | 24/50 | **51/100** |

新题按主题分别为接口变化 16/20、表笔 6/20、日志 4/20、覆盖 16/20、范围外拒答 9/20。共 25 次分错主题、13 次误拒答、11 次应拒答却返回了无关证据。没有一个模型在这组新题上全部通过。

模型只选择主题。我们核对原始选择、返回码和这一主题的证据，包括两处换脚、四个参照步骤、计划统计或模拟日志。程序提供整组证据，仍需使用者查阅具体脚号或条目。这里没有评价自由文本回答，也没有测量实际硬件。两组得分都不能推断实板合格率或赛事得分。

## 从主分支复核

发布后新增的脚本和归档放在主分支。使用 Python 3.9+，在仓库根目录执行。

```sh
python3 -B -I tools/holdout.py --verify
```

该命令只复核存档，无需权重。检查 20 题的摘要、每份模型的元数据、受测文件与原 1.1.0 存档的摘要，核对原题、顺序、退出码，重新按四个明确主题取证。选错时也比对实际选中主题的完整返回内容。返回 0 表示存档与重新计算一致，其中保留误选。

如需重新推理，按[原实验](models.md)准备相同的 `llama-completion` 和五份 GGUF。以下例子运行一个模型。其余四款沿用原实验的 `--name` 和 `--model` 配对，为每次运行指定空闲的新文件名。

```sh
python3 -B -I tools/holdout.py --name qwen3 --runner "$RUNNER" --model "$WEIGHTS/Qwen3-0.6B-Q8_0.gguf" --out qwen3-extra.json
```

重新推理时全对返回 0，有选题错误返回 1，保留实际输出。本次 Qwen3 为 13/20。运行环境、采样参数、选题器与判分函数和原实验相同。模型推理异常不能按正确拒答计分。
