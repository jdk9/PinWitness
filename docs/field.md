# 第三轮 · 选对证据，还要找对那根脚

同样的 100 道新题，五款模型的可比成绩从 1.1 的 **139/500**、1.2 的 **335/500** 到 1.3 的 **435/500**。再要求点名题只列出指定脚位或步骤，1.3 得 **430/500**。这是 100 道题上的五份答卷。五款模型共用分类器和提示，严格计分时有 86 道全对、14 道全错。

用解压后的 `models/field.html` 可以逐题查看三个版本的首答。先选「严格」相关筛选项，打开第 91 题。**“不看实测，只按图说，CN1 的四脚搭三脚应该断开吗？”** 1.3 查到了设计预期，但列了 P001 和 P016。只有 P016 对应这对脚。多返回一步也算定位失败。

## 实验顺序

1. 先固定[程序](https://github.com/jdk9/PinWitness/tree/26a282d700e3a23ca5182256ed9166589e0aadcb)和[评测协议](https://github.com/jdk9/PinWitness/blob/0b4738f28009493fed191a15421e020773a05d2d/docs/field-protocol.md)。三个版本都用相同的[五份模型](../tools/models.json)，无权重更新。1.2 使用相似问题，1.3 加入[分类器建议](intent.md)，也调整了训练例句和查脚逻辑。版本间有多处改动，不能把差值全部归因于模型本身。
2. 另一位 AI 助手按两份样板事实单独出题。串口是合成解析样例，矛盾和缺测记录都是模拟数据。排除与训练、以往公开题和开发题规范化后相同的文本。近义问题及同一组板上的事实可以重复。出题助手参与过早期拟题，未接触本轮实现、训练集和提示。没有人类用户抽样。
3. 运行前[封存题目和目标](https://github.com/jdk9/PinWitness/tree/a29173accca0e511488d974067fd63ad9617a721/docs/evidence/field)。[100 题](evidence/field/questions.json)各含场景、语言、问题、目标类别。[64 道定位题](evidence/field/targets.json)另附全部指定脚或步骤。模型收到问题和各版程序生成的提示，不会收到答案。
4. 按[协议](field-protocol.md)记录 1,500 次外部首答尝试，另有 200 次内置查询。原始选择、实际主题、退出码、程序证据均须吻合。拒答还要求模型自己选择 other。无输出、解析失败和拦下的错误选择均计错。定位和严格成绩只比较支持对应证据格式的 1.3。

## 同题逐项对照

| 同一款模型 | 1.1 | 1.2 | 1.3 | 1.3 指定目标 | 1.3 严格 | 比 1.2 改对 | 比 1.2 退步 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Qwen3-0.6B | [30/100](evidence/field/baseline/qwen3.json) | [72/100](evidence/field/retrieval/qwen3.json) | [87/100](evidence/field/current/qwen3.json) | 57/64 | 86/100 | 16 | 1 |
| SmolLM2-360M | [24/100](evidence/field/baseline/smol.json) | [76/100](evidence/field/retrieval/smol.json) | [87/100](evidence/field/current/smol.json) | 57/64 | 86/100 | 14 | 3 |
| Granite-4.0-350m | [27/100](evidence/field/baseline/granite.json) | [60/100](evidence/field/retrieval/granite.json) | [87/100](evidence/field/current/granite.json) | 57/64 | 86/100 | 31 | 4 |
| MiniCPM5-1B | [29/100](evidence/field/baseline/mini.json) | [78/100](evidence/field/retrieval/mini.json) | [87/100](evidence/field/current/mini.json) | 57/64 | 86/100 | 10 | 1 |
| OLMo-2-0425-1B | [29/100](evidence/field/baseline/olmo.json) | [49/100](evidence/field/retrieval/olmo.json) | [87/100](evidence/field/current/olmo.json) | 57/64 | 86/100 | 44 | 6 |
| 仅内置 | — | [79/100](evidence/field/retrieval/index.json) | [87/100](evidence/field/current/index.json) | 57/64 | 86/100 | 8 | 0 |
| 五款外部合计 | 139/500 | 335/500 | 435/500 | 285/320 | 430/500 | 115 | 15 |

| 按同一组问题拆分 | 答卷数 | 1.1 | 1.2 | 1.3 | 1.3 严格 |
|---|---:|---:|---:|---:|---:|
| 中文 | 250 | 60 | 175 | 220 | 215 |
| 英文 | 250 | 79 | 160 | 215 | 215 |
| 换脚与矛盾记录 | 250 | 72 | 163 | 210 | 210 |
| 串口与不完整记录 | 250 | 67 | 172 | 225 | 220 |
| 接口变化 | 100 | 38 | 70 | 95 | 95 |
| 表笔预期 | 100 | 15 | 65 | 90 | 85 |
| 测量记录 | 100 | 5 | 78 | 100 | 100 |
| 计划范围 | 100 | 33 | 66 | 80 | 80 |
| 应拒答 | 100 | 48 | 56 | 70 | 70 |

| 按场次统计 | 没有输出或中断 | 程序拦下模型的选择 | 范围外却返回了证据 | 可回答却拒答 |
|---|---:|---:|---:|---:|
| 1.1 | 1 | 0 | 52 | 125 |
| 1.2 | 5 | 15 | 34 | 72 |
| 1.3 | 10 | 0 | 25 | 20 |

1.2 到 1.3 的 500 组对应答卷中，320 组都对，115 组改对，15 组退步，50 组都错。按本机实际经过时间，1.1、1.2、1.3 的单次外部命令中位数分别约 1.29、1.37、1.36 秒，包含读取工程和启动推理程序。三版分别有 499、500、500 份计时，只反映这台机器和本轮负载。

## 从答错的地方看边界

- **外部模型的独立贡献有限。** 1.3 有输出的 490 份答卷中，489 份原始选择与内置分类器一致。唯一例外是 OLMo 在第 27 题选了接口变化，内置选了记录，正确答案是表笔预期。第 55、59 题合计 10 次没有标准输出，无法推断选择。五款模型与单用内置分类器得到相同的严格通过集合。建议先用内置方案。另见[同一批旧问题去掉提示和故意给错提示](regression.md)。
- **返回真实记录仍可能答非所问。** 问表的剩余电量、表笔插错插孔、探针压力、跳过的动机或主管是否签字，现有数据都不能回答。第 10、24、26、61、87 题共 25 份答卷给出了无关证据。即使测量记录类本轮全对，也不能据此推断现场操作细节。
- **换个说法就可能找不到。** 第 11、49 题问工装是否能够到达指定脚，第 45 题问遗漏的网络对。1.3 都没选对范围。第 55 题需要区分主动排除和表面限制，原始标准输出为空。第 59 题要求计算夹具避让距离，未给出可核对的拒答。两题均记错。旧采集器只归档标准输出和退出信息，无法复核标准错误中的警告内容。
- **中断保留原样。** 1.1 的 SmolLM2 第 40 题执行中断。已保存第 1 至 39 题，恢复时从第 41 题继续。第 40 题记失败，退出码和耗时留空，未用重试结果替换。归档校验只允许这一次中断例外。

## 不加载模型即可复核

```sh
python3 -B -I tools/field_verify.py --misses
python3 -B -m unittest tests.test_field tests.test_field_views tests.test_study_gallery
```

[清单](evidence/field/manifest.json)固定程序、样例、模型、题目和目标。[首答摘要](evidence/field/records.json)固定清单和 19 份文件。每条记录的 `sha256` 指向同一文件内 `responses` 的原始标准输出。复核程序从工程和读数重算证据，逐步检查脚号、状态、网络统计和矛盾路径。

## 重新采集

在源码根目录为三个版本分别展开清单中的 Git 提交。使用本地已有的 llama.cpp b13723 及[匹配摘要的 GGUF 文件](models.md)，CPU 双线程，贪心解码。首次运行必须选择空目录。例子使用 POSIX shell，`RUNNER` 和 `WEIGHTS` 由本机指定，权重文件按五个模型简称命名。

```sh
set -eu
trial=$(mktemp -d)
for edition in baseline retrieval current; do
  mkdir -p "$trial/src/$edition" "$trial/out/$edition"
  version=$(python3 -c 'import json,sys; print(json.load(open("docs/evidence/field/manifest.json"))[sys.argv[1]]["commit"])' "$edition")
  git archive "$version" | tar -xf - -C "$trial/src/$edition"
done
collect_answer() {
  source_name=$1
  model_name=$2
  shift 2
  python3 -B -I tools/field_run.py --edition "$source_name" --source "$trial/src/$source_name" \
    --name "$model_name" --out "$trial/out/$source_name/$model_name.json" "$@"
}
collect_answer retrieval index
collect_answer current index
for name in qwen3 smol granite mini olmo; do
  case "$name" in
    qwen3|mini) stages="baseline retrieval current" ;;
    smol|olmo) stages="retrieval current baseline" ;;
    granite) stages="current baseline retrieval" ;;
  esac
  for edition in $stages; do
    collect_answer "$edition" "$name" --runner "$RUNNER" --model "$WEIGHTS/$name.gguf"
  done
done
python3 -B -I tools/field_verify.py --folder "$trial/out" --misses
```

复测时使用自己的试验目录，保留原始归档。硬件和推理版本可能影响选题与时间。
