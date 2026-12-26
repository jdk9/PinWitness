/* Use only sample evidence produced by the Python auditor. All variable text is literal. */
function openDesk(doc, data, initial) {
  "use strict";
  const model = makeSelector(data.selector);
  const byId = id => doc.getElementById(id);
  const input = byId("question"), answer = byId("answer");
  const choices = [...doc.querySelectorAll("[data-topic]")];
  const value = data.value;
  let board, steps, samples = [], manual = "";
  function add(parent, tag, text, css) {
    const n = doc.createElement(tag);
    if (text !== null) n.textContent = text;
    if (css) n.className = css;
    parent.append(n);
    return n;
  }
  function button(parent, text, action, css) {
    const b = add(parent, "button", text, css);
    b.type = "button";
    b.addEventListener("click", action);
    return b;
  }
  function code(id) { return steps.get(id); }
  function chooseId(id) { input.value = id; run(); }
  function ids(parent, list) {
    for (const id of list) button(parent, id, () => chooseId(id));
  }
  function showRow(card) {
    const box = add(answer, "div", null, "step");
    const problem = card.result === "mismatch" || card.conflict;
    box.dataset.mood = problem ? "bad" : card.result === "match" ? "ok" : "idle";
    const line = add(box,"div",null,"bar");
    add(line, "strong", card.id, "mono");
    add(line, "strong", data.status[card.result]);
    const pair = add(box, "div", null, "pair");
    for (let i=0; i<2; i++) {
      const p = card.pins[i], node = add(pair, "div", null, "pad");
      add(node, "span", "", "ring").setAttribute("aria-hidden","true");
      add(node, "span", p.key, "pin");
      add(node, "span", p.net, "net");
      add(node, "span", p.source+":"+p.line, "ref");
      if (!i) add(pair, "div", "预期"+value[card.expected], "joint");
    }
    const read = value[card.recorded];
    const note = read ? "记录填报"+read : card.result === "skip" ? "跳过不算测完" : "没有填报通断值";
    add(box, "div", "设计预期"+value[card.expected]+"　·　"+note, "ribbon");
  }
  function conflictInfo() {
    const x = board.topics.log.conflicts;
    if (!x) return;
    const msg = add(answer, "div", null, "badNote");
    add(msg, "strong", "即使单步相符，也要整组复测。");
    add(msg, "p", x.open[0]+" 填断，"+x.path.join(" → ")+" 却连成了一条导通路径。在接触稳定的假设下，四条记录不能同时成立。");
    ids(add(msg,"div",null,"actions"),[...x.path,...x.open]);
  }
  function figures(entries) {
    const container = add(answer,"div",null,"figures");
    for (const [n, label] of entries) {
      const cell = add(container,"div",null,"cell");
      add(cell,"strong",String(n),"num");
      add(cell,"small",label);
    }
  }
  function related(text) {
    const part = model.normalize(text);
    const names = [...part.matchAll(new RegExp(data.selector.guards.CODE,"g"))].map(m => m[0].toUpperCase());
    const hits = [...part.matchAll(/(?<![a-z0-9_])([a-z]+[0-9]+\.[a-z0-9]+)(?![a-z0-9_])/g)];
    const pads = [...new Set(hits.map(m => m[1].toUpperCase()).filter(p => !/^V[0-9]+\.[0-9]+$/.test(p)))];
    if (pads.some(p=>!board.allPads.includes(p))) throw new Error("当前样板没有这个焊盘，请核对位号和脚号。");
    if (names.some(n=>!steps.has(n))) throw new Error("当前计划中没有这个步骤。请核对上方样板或改用右侧编号。");
    const selected = [...new Set(names)].map(code);
    if (selected.length) {
      if (pads.some(p=>!selected.some(s=>s.pins.some(pin=>pin.key===p)))) throw new Error("焊盘与步骤不对应，请核对编号。");
      return selected;
    }
    if (!pads.length) return [];
    if (pads.length > 2) throw new Error("一次请指定一对焊盘，或直接列出步骤号。");
    const cards = board.cards.filter(s=>pads.every(k=>s.pins.some(p=>p.key===k)));
    if (cards.length) return cards;
    const pairs = board.topics.probes;
    if (pads.length === 2 && pads.every(k=>Object.hasOwn(pairs,k)) && /各自|分别|参考脚|参照|两组|each|respective|anchors/.test(part)) {
      return [...new Set(pads.flatMap(k=>[pairs[k].current,pairs[k].previous]))].map(code);
    }
    throw new Error(pads.length === 2 ? "当前计划未单独测这一对，不能用其他点对的记录代替。" : "当前计划没有涉及这一焊盘的步骤。");
  }
  function stepAnswer(rows) {
    const s = rows[0], reading = value[s.recorded];
    byId("headline").textContent = rows.length === 1 ?
      s.id+" · 预期"+value[s.expected]+"，"+(reading ? "填报"+reading : data.status[s.result]) :
      "找到 "+rows.length+" 个相关步骤";
    if (rows.some(r=>r.conflict)) conflictInfo();
    for (const item of rows) showRow(item);
    add(answer,"p","脚号下方为当前 PCB 的网名、源文件和映射行号。","line quiet");
  }
  function renderTopic(t) {
    const {changes,probes,coverage:s,log:r} = board.topics;
    const head = byId("headline");
    if (t === "changes") {
      head.textContent = "J5 的数据与时钟换了位置";
      add(answer, "p", "原线束照接会把两个信号接反。下表按 "+board.old+" 版 → "+board.current+" 版列出变化。","intro");
      for (const item of changes) {
        const box = add(answer, "div", null, "line");
        add(box, "strong", item.key+"　"+item.old.net+"  →  "+item.new.net,"mono");
        add(box, "p", board.old+" 版 PCB1.epcb2:"+item.old.evidence.mapping+"　·　"+board.current+" 版 PCB1.epcb2:"+item.new.evidence.mapping, "quiet");
      }
    } else if (t === "probes") {
      head.textContent = "每支信号脚核对两个参照";
      add(answer, "p", "按 "+board.current+" 版的设计预期，前一对应通，后一对应断。点编号对照模拟填报。");
      for (const [key, p] of Object.entries(probes)) {
        const row = add(answer,"div",null,"line");
        add(row,"strong","固定 "+key+"　"+p.nets[0],"mono");
        const actions = add(row,"div",null,"actions");
        for (const [i,id] of [p.current,p.previous].entries()) {
          button(actions,id+"　"+p.anchors[i]+" "+p.nets[i]+" 应"+(i?"断":"通"),()=>chooseId(id));
        }
      }
    } else if (t === "log") {
      head.textContent = "异常 "+r.failed.length+" 步，待测 "+r.pending.length+" 步";
      figures([[r.tested,"已填通断"],[r.tested-r.failed.length,"与预期一致"],[r.failed.length,"与预期不符"]]);
      const skip = board.cards.filter(x=>x.result==="skip").map(x=>x.id);
      add(answer, "p", (skip.length ? skip.join("、")+" 已跳过，仍计入待测。" : "本次没有跳过的步骤。")+"未填写的项目不计为异常。");
      conflictInfo();
      r.failed.map(code).forEach(showRow);
      add(answer, "h3", "待测编号", "line");
      ids(add(answer,"div",null,"actions"),r.pending);
    } else if (t === "coverage") {
      head.textContent = "整份计划共 "+board.cards.length+" 步";
      figures([[s.selected.length+"/"+s.totalNets,"选中网络"],[s.accessible,"可达焊盘"],[s.hidden.length,"范围内排除"]]);
      const names = add(answer,"div",null,"nets");
      for (const net of s.selected) add(names,"span",net,"mono");
      add(answer,"p","同网逐对需要 "+s.naive+" 次。采用生成树后，查同网 "+s.joins+" 步，另查 "+s.isolate+"/"+s.possible+" 组隔离，再补 "+(s.extra||0)+" 步辨别线序。","line");
      if (s.hidden.length) add(answer,"p","已排除 "+s.hidden.join("、")+"。");
      add(answer,"p","计划包含尚未执行的步骤。查看实际进度，请查测量记录。","warn");
    }
  }
  function explain(route,topic) {
    byId("nearest").replaceChildren();
    byId("scores").replaceChildren();
    byId("explain").hidden = !route;
    byId("explain").open = false;
    if (!route) {
      byId("why").textContent = topic==="step" ? "按当前计划直接查编号，不经过选题模型。" : "你指定了主题，已直接调用对应的证据。";
      return;
    }
    const reasons = {insufficient:"线索不足。可以补充想查的动作，例如换脚、落笔或核对读数。",
      ambiguous:"两个主题太接近。请说明是查设计预期、已经填报的结果，还是整份计划。",
      powered:"涉及带电情形，板证无法给出表笔指引。",
      "out-of-scope":"所给工程和记录无法支持这个结论。"};
    byId("why").textContent = reasons[route.reason] || "本机模型将问题归到「"+data.label[topic]+"」。证据取自当前样板。主题不符合预期时，直接选择上面的分类。";
    for (const [,q,t] of route.nearest) add(byId("nearest"),"li",q+" · "+data.label[t]);
    for (const [n,t] of route.ranked) {
      const row=add(byId("scores"),"div",null,"score");
      add(row,"span",data.label[t]);add(row,"span",n.toFixed(3),"mono");
    }
  }
  function clear() {
    for (const id of ["headline","topic","raw","safety","why","notice"]) byId(id).textContent="";
    answer.replaceChildren();
    for (const id of ["proof","links","explain","notice"]) byId(id).hidden=true;
    byId("proof").open=false;
    byId("explain").open=false;
  }
  function run(topic="") {
    clear();
    manual = topic;
    const q=input.value;
    for (const b of choices) b.setAttribute("aria-pressed",String(b.dataset.topic===manual));
    for (const b of byId("quick").children) b.setAttribute("aria-pressed",String(!manual && q === b.textContent));
    try {
      let route=null, rows=[];
      if (!topic) {
        const word=model.validate(q);
        if (/^[pw][0-9]{3,}$/.test(model.normalize(word))) topic="step";
        else {
          if ([...word].length < 2) throw new Error("请用简短问题说明想查询的内容。");
          route=model.classify(q); topic=route.choice;
        }
        if (["step","probes","log"].includes(topic)) rows=related(word);
      }
      explain(route,topic);
      byId("topic").textContent = manual ? "直接查看 · "+data.label[topic] : data.label[topic];
      if (topic === "other") {
        byId("headline").textContent=route.reason==="powered" ? "不提供带电测量指引" : "这次没有返回证据";
        add(answer,"p",byId("why").textContent);
        if (route.reason==="powered") byId("safety").textContent=data.limit;
        else add(answer,"p","可以查询接口变化、表笔位置、已填记录和计划范围。输入步骤编号也能直接核对读数。","line quiet");
        return;
      }
      if (rows.length) stepAnswer(rows);
      else renderTopic(topic);
      if (topic !== "coverage") byId("safety").textContent=data.limit;
      const lines=topic==="step" ? [] : ["--topic "+topic,board.texts[topic]];
      for (const row of rows) lines.push("--step "+row.id,board.stepTexts[row.id]);
      lines.push("计划指纹",board.plan);
      byId("raw").textContent=lines.join("\n");
      byId("proof").hidden=false;
      byId("links").hidden=false;
    } catch (e) {
      clear();
      byId("topic").textContent="未定位";
      byId("headline").textContent="未返回读数";
      byId("notice").textContent=e.message;byId("notice").hidden=false;
      byId("why").textContent="请核对步骤号、焊盘和所选计划。相同的步骤号在不同计划里可能对应不同焊盘。";
    }
  }
  function change() {
    const defaultQuery = !board || (!manual && input.value === samples[0]);
    board=data.scenes[byId("scene").value];
    steps=new Map(board.cards.map(s=>[s.id,s]));
    const back=board.name==="return";
    byId("scope").textContent=board.old+" → "+board.current+" · "+(back?"底面":"顶面")+" · "+board.plan.slice(0,12);
    byId("report").href=back?"../reports/return/index.html":"../reports/diagnose/index.html";
    byId("source").href="../examples/"+board.file;
    const key=back?"P002":board.name==="conflict"?"W002":"P012";
    samples=[key+" 测对了吗？",key+" 应该通吗？","还剩几步没测？","整张表要测几步？","旧线束能照用吗？","能带电测吗？"];
    byId("quick").replaceChildren();
    for(const text of samples)button(byId("quick"),text,()=>{input.value=text;run();});
    byId("shortcuts").replaceChildren();
    ids(byId("shortcuts"),back?["W001","W002","P002","P004","P007","P008"]:["W001","W002","P012","P016"]);
    if(defaultQuery)input.value=samples[0];
    run(manual);
  }
  byId("scene").addEventListener("change",change);
  byId("go").addEventListener("click",()=>run());
  input.addEventListener("keydown",e=>{
    if (e.key==="Enter" && !e.isComposing) {e.preventDefault();run();}
  });
  for (const b of choices) b.addEventListener("click",()=>run(b.dataset.topic));
  // Replay links contain public sample questions only. A hash never leaves this page.
  const match = /^#(forward|conflict|return)\?question=([^#]{1,2400})$/.exec(initial);
  const seed = match && new URLSearchParams("question="+match[2]).get("question");
  if (seed) byId("scene").value=match[1];
  change();
  if (seed) {input.value=seed; run();}
}
openDesk(document, JSON.parse(document.getElementById("data").textContent),
         typeof location==="undefined" ? "" : location.hash);
