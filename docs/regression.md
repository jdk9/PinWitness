# 旧题重测与提示干扰

复测[开发时的 10 题](models.md)和[后来公开的 20 题](holdout.md)。两组题都已用于分析问题、调试选题与提示。下表反映开发回归和提示敏感性。泛化能力还要看版本封存之后编写的题目。

## 20 道相同的问题

每个单元为答对次数，分母均为 20。旧版和 1.3 的常规列核对原始选题、最终返回、完整证据和退出码。两个提示干扰列只比较模型发出的原始主题，未运行证据查询。记录按与旧版相同的五个模型和题序展开。

| 本地模型 | 1.1.0 | 1.3 常规 | 去掉提示 | 换成次选提示 | 跟随错误提示 |
|---|---:|---:|---:|---:|---:|
| Qwen3 | 13 | [20](evidence/regression/twenty/qwen3.json) | [19](evidence/hints/qwen3.json) | 0 | 19 |
| SmolLM2 | 10 | [20](evidence/regression/twenty/smol.json) | [18](evidence/hints/smol.json) | 3 | 17 |
| Granite | 6 | [20](evidence/regression/twenty/granite.json) | [17](evidence/hints/granite.json) | 10 | 9 |
| MiniCPM5 | 12 | [20](evidence/regression/twenty/mini.json) | [19](evidence/hints/mini.json) | 1 | 17 |
| OLMo | 10 | [19](evidence/regression/twenty/olmo.json) | [15](evidence/hints/olmo.json) | 3 | 16 |
| **合计 / 100** | **51** | **99** | **88** | **17** | **78** |

常规版改对 49 次，退步 1 次。第 4 题问给定 J5 的 SDA 脚，另一支表笔应放在 J4 的哪个位置。OLMo 选择了 other，内置分类器给出 probes，最终没有返回表笔指引。中文 50/50，英文 49/50。原始的 10 道开发题则从 47/50 变成 [50/50](evidence/regression/ten/)。

## 提示是怎么来的

[1.3 的选题程序](https://github.com/jdk9/PinWitness/blob/26a282d700e3a23ca5182256ed9166589e0aadcb/pinwitness/query.py)用内置分类器给出一个候选主题，取与之相近的两条例句，再从另外四类各取一条。将主题转换为简短的英文证据提示，附在六条例句和原问题后。五种输出一直都可以选。内置模型不确定时可以建议拒答。内置分类器读不到题库答案，外部模型也看不到评分标签、板卡或日志。内置分类器是这个系统的主要选题模型，外部模型可选。

在这组已知题上，内置选题恰好 20/20。为观察外部模型是否过度依赖建议，做了两组受控推理。

- 去掉提示时，保留相同的六条例句、顺序、示例标签和原问题，只移除例句与问题附带的英文提示。例句的挑选仍用内置分类器。
- 换成次选时，完整保留原来的示例，只将最后一行的英文提示换成分类器排名最高的另一个主题。次选从模型分数产生，不使用正确答案。本组恰好全部为错提示。仍让外部模型自行选择。

有 78/100 次跟随错误提示。若内置模型误解问题，几家模型很可能同时失误。五个品牌的分数不能当成五份独立证据。常规成绩也不能解释为单个外部模型脱离检索系统后的能力。没有改动外部模型权重，不能把这次提升归因于大模型训练。

## 如何复核

在本仓根目录运行以下命令，可验证 15 份记录的摘要、模型身份、提示重建结果以及常规题返回的证据。只复核已有记录无需安装模型。

```sh
python3 -B -I tools/regression.py
python3 -B -I tools/hint_probe.py --verify
```

若要自行推理，请解出[本轮程序快照](https://github.com/jdk9/PinWitness/tree/26a282d700e3a23ca5182256ed9166589e0aadcb)。核对[模型名称、版本和文件摘要](../tools/models.json)，按 [llama.cpp 环境说明](models.md)准备本地文件。在快照根目录设置 RUNNER 为本地程序的绝对路径，WEIGHTS 为各模型文件所在目录，采用下方文件名。为防覆盖，指定的输出目录须尚不存在。

```sh
mkdir -p compare/hints compare/ten compare/twenty
for n in qwen3 smol granite mini olmo
do
  python3 -B -I tools/model_check.py --name "$n" --runner "$RUNNER" --model "$WEIGHTS/$n.gguf" --out "compare/ten/$n.json"
  python3 -B -I tools/holdout.py --name "$n" --runner "$RUNNER" --model "$WEIGHTS/$n.gguf" --out "compare/twenty/$n.json"
  python3 -B -I tools/hint_probe.py --name "$n" --runner "$RUNNER" --model "$WEIGHTS/$n.gguf" --out "compare/hints/$n.json"
done
python3 -B -I tools/regression.py --folder compare
python3 -B -I tools/hint_probe.py --verify --folder compare/hints
```

两项常规脚本在有错题时退出 1，仍会保存结果。干扰脚本记录每次输入提示的摘要和模型原始文本。复核时重新构造问题与提示，并按原始文本计算选择次数。
