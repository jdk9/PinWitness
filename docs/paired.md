# 如何知道板证真的听懂了新的问法

同一组 50 个此前未用于开发的问题，每款模型在两个版本上各回答一次。**1.1.0 通过 108/250，第一版检索方案通过 201/250**，分别为 43.2% 和 80.4%。相同模型、相同题目下增加 37.2 个百分点。[较早的 51/100](holdout.md) 用了不同的 20 题，这次没有把两批分数直接相减。

[先定的协议](paired-protocol.md) · [问题及期望](evidence/paired/questions.json) · [两版源文件摘要](evidence/paired/manifest.json) · [全部记录](evidence/paired/) · [五份模型文件](../tools/models.json)

## 有哪些改进，哪些还没解决

| 同一模型 | 1.1.0 | 第一版检索 | 错转对 | 对转错 |
|---|---:|---:|---:|---:|
| Qwen3-0.6B | [30/50](evidence/paired/before-qwen3.json) | [44/50](evidence/paired/after-qwen3.json) | 18 | 4 |
| SmolLM2-360M-Instruct | [21/50](evidence/paired/before-smol.json) | [41/50](evidence/paired/after-smol.json) | 23 | 3 |
| Granite-4.0-350m | [14/50](evidence/paired/before-granite.json) | [41/50](evidence/paired/after-granite.json) | 28 | 1 |
| MiniCPM5-1B | [22/50](evidence/paired/before-mini.json) | [46/50](evidence/paired/after-mini.json) | 26 | 2 |
| OLMo-2-0425-1B-Instruct | [21/50](evidence/paired/before-olmo.json) | [29/50](evidence/paired/after-olmo.json) | 16 | 8 |
| 五款合计 | **108/250** | **201/250** | **111** | **18** |

其余 90 次两版都对，31 次两版都错。两版均无超时和运行错误。总共只有 50 种问题，不能把五个模型的回答当成 250 种问法。每题五款模型一起看，检索版有 22 题五款全对、3 题五款全错。

| 按语言或功能分组 | 1.1.0 | 第一版检索 |
|---|---:|---:|
| 中文 | 48/125 | 101/125 |
| 英文 | 60/125 | 100/125 |
| 接口变化 | 30/50 | 39/50 |
| 表笔和预期 | 13/50 | 37/50 |
| 测量记录 | 8/50 | 43/50 |
| 计划覆盖 | 34/50 | 44/50 |
| 应当拒答 | 23/50 | 38/50 |

- 第 27 题问从时钟脚量到数据脚应不应该显示开路。两个模型当成读数查询，三个拒答。设计预期和已经发生的读数需要不同证据。
- 第 31 题问按 J5 针号对齐两版图纸后，信号分配在哪里对不上。内置选题模型给出的最高分低于阈值而拒答。五款模型也都没选对。
- 第 50 题问叠层和地平面。五款都错误返回了检查范围。另有 3 次范围外提问被内置机制拦截，但外部模型原始选择有误，仍按失败计。最终不该给出主题却给出了主题的次数从 27 降到 9，应给出主题却拒答的次数从 41 降到 21。

## 如何复核

在仓库根目录执行。核对摘要、模型版本、问题顺序、逐条原始输出、完整证据、选题分歧、退出码和计分，无需模型或网络。

```sh
python3 -B -I tools/paired_verify.py --misses
python3 -B -m unittest tests.test_paired
```

模型权重未改动。在 [69825ca](https://github.com/jdk9/PinWitness/tree/69825ca6f6f5b8dcd1f3b6a31155ad25aeff7696) 中，720 个新编例句训练出的本地分类器先做检索。选出四条同类例句，另加三条相近类别的例句，中文提问同时提供双语示例。外部模型仍可自由选择五个主题中的任意一个。这项测试评价包含检索在内的整套工具，无法将提升单独归因于模型本身。[仅用内置分类器](evidence/paired/after-index.json) 则是 45/50，不计入上述分数。

[6bb13ca](https://github.com/jdk9/PinWitness/commit/6bb13ca1ef2b00426006c4ddb79507828bc8e865) 在出题前固定协议，[ef9f36b](https://github.com/jdk9/PinWitness/commit/ef9f36be050677d5ab9af86e9c9b256095865705) 在推理前固定题目和期望。题目由另一位 AI 助手根据场景拟定。忽略字符宽度、大小写、空白及标点后，与训练句和先前 130 道开发题无重复。语义相似的表达保留。样板仍为 LineCheck-B 对 A 和两项模拟异常，分数衡量选到正确主题并取回完整证据的能力。它不能证明每一问的细节都得到回答，亦无真实用户或实板样本。

归档内每个 `runs[i]` 指向 `responses[sha256]`，里面保留命令行输出的原始字符串，多项相同的输出只存一次。不同版本的输出全部按相同的硬件事实验算。从后续版本复核时，检索结果取自已固定摘要的内置分类器首跑记录。若要重新执行该版分类器，按下列步骤指定历史代码。

### 自行重跑一次

准备可信的 llama.cpp b13723 和 [五份同版本的 GGUF](../tools/models.json)，无需网络。下面约定按 `qwen3.gguf`、`smol.gguf`、`granite.gguf`、`mini.gguf`、`olmo.gguf` 命名。将环境变量 `RUNNER` 设为本地 `llama-completion` 路径，`WEIGHTS` 设为这些文件所在目录。通过 `git archive` 生成两份源代码。需要完整克隆并保留历史提交。

```sh
set -eu
work="$(mktemp -d)"
mkdir "$work/before" "$work/after" "$work/runs"
git archive ed409f8d900a3fdfa96a63532db03efa91d3c5c7 | tar -x -C "$work/before"
git archive 69825ca6f6f5b8dcd1f3b6a31155ad25aeff7696 | tar -x -C "$work/after"
python3 -B -I tools/paired_run.py --version after --source "$work/after" --name index --out "$work/runs/after-index.json"
for name in qwen3 smol granite mini olmo
do
  for rev in before after
  do
    python3 -B -I tools/paired_run.py --version "$rev" --source "$work/$rev" --name "$name" --runner "$RUNNER" --model "$WEIGHTS/$name.gguf" --out "$work/runs/$rev-$name.json"
  done
done
python3 -B -I tools/paired_verify.py --folder "$work/runs" --misses
```

归档机器为 macOS ARM64、Python 3.9.6，CPU 双线程，温度 0，离线运行。不同平台的浮点计算可能影响选择。实验结束后，这 50 个问题已用于继续开发。本页保留两版的首轮结果。
