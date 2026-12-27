/* Inspect only the embedded report. User input and sample labels are always literal text. */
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
  function namedPair(q) {
    const keys = new Map(Object.entries(board.pairKeys));
    const text = references(q).toLowerCase();
    if (keys.get("ground") === "GND")
      for (const alias of ["接地","地网","地线","地"]) keys.set(alias,"GND");
    const tokens = text.match(/[a-z0-9_+-]+|接地|地网|地线|地/g) || [];
    const hits = [...new Set(tokens.filter(t=>keys.has(t)).map(t=>keys.get(t)))];
    if (hits.length !== 2 || hits.includes(null)) return null;
    for (const [,a,b] of text.matchAll(new RegExp(data.netPair,"g"))) {
      if (keys.get(a)!==keys.get(b) && hits.includes(keys.get(a)) && hits.includes(keys.get(b)))
        return [keys.get(a),keys.get(b)];
    }
    return null;
  }
  function pairIssue(q) {
    const keys=new Map(Object.entries(board.pairKeys));
    if (keys.get("ground")==="GND")
      for(const alias of ["接地","地网","地线","地"]) keys.set(alias,"GND");
    for(const [,a,b] of references(q).matchAll(new RegExp(data.netPair,"gi"))) {
      const left=keys.get(a.toLowerCase()),right=keys.get(b.toLowerCase());
      if(left && left===right) return left+" 两次指向同一网络。隔离查询需要两个不同的网络。";
      if(!!left===!!right) continue;
      const token=left?b:a;
      if((keys.has(token.toLowerCase()) || /^[A-Z][A-Z0-9_+-]{1,}$/.test(token)) &&
         !/^[A-Z]+[0-9]+$/.test(token) && !["I","II","III"].includes(token))
        return "无法按 "+token+" 唯一确定选中的网名，本次只列范围，不判断该对隔离。";
    }
    return null;
  }
  function showPair(parent, a, b) {
    const counts = board.work.counts;
    if (a === b || ![a,b].every(k=>Object.prototype.hasOwnProperty.call(counts,k))) {
      add(parent,"p","请选择两个不同的已选网络。","warn");
      return;
    }
    const names = [a,b].sort();
    const match = board.work.pairs.find(p=>p.nets.includes(a) && p.nets.includes(b));
    const missing = names.filter(n=>!counts[n]);
    const label = names.join(" ↔ ");
    const text = match ? label+" 已安排隔离，步骤 "+match.steps.join("、")+"。计划不代表读数。"
      : missing.length ? label+" 未安排隔离。“"+missing.join("、")+"”在本计划中无可达点。"
      : label+" 两边都可达，但计划未安排这对隔离。";
    add(parent,"p",text,match?"line":"warn");
    if (match) ids(add(parent,"div",null,"actions"),match.steps);
    return text;
  }
  function setupPairs() {
    const names = board.topics.coverage.selected;
    const pads = Object.keys(board.facts);
    byId("padList").replaceChildren();
    for (const key of pads.slice(0,500)) add(byId("padList"),"option",key).value=key;
    const start=code(board.start);
    for (const [i,id] of ["padA","padB"].entries())
      byId(id).value=start?start.pins[i].key:pads[i]||"";
    byId("designNote").replaceChildren();
    byId("pairControl").hidden = names.length < 2;
    for (const [i,id] of ["netA","netB"].entries()) {
      const column = byId(id);
      column.replaceChildren();
      for (const name of names) add(column,"option",name).value = name;
      column.value = names[i] || "";
    }
    byId("pairNote").replaceChildren();
  }
  function unplannedDesign(q) {
    const words=model.normalize(references(q)), terms=data.selector.guards;
    if (!new RegExp(terms.EXPECTED).test(words) || !new RegExp(data.designValue).test(words)
        || new RegExp(terms.OBSERVATION).test(words) || new RegExp(terms.CODE,"i").test(words)) return null;
    const pins=namedPads(q,true,true);
    if (pins.length!==2 || board.cards.some(c=>pins.every(k=>c.pins.some(p=>p.key===k)))) return null;
    return pins;
  }
  function compareDesign(parent,keys) {
    const [a,b]=keys.map(k=>board.facts[k]);
    if (keys[0]===keys[1]) throw new Error("请提供两个不同的完整焊盘号。");
    const box=add(parent,"div",null,"line design");
    const lines=[];
    for (const [side,name,label] of [["prior",board.old,"基准"],["current",board.current,"当前"]]) {
      const endpoints=[a[side],b[side]];
      const reason = side==="prior" && !(a.compared && b.compared)?"缺少基准或超出锁定范围":
        endpoints.some(p=>!p)?"缺少对应焊盘":endpoints.some(p=>!p.net)?"存在未分配网名的焊盘":"";
      if (reason) {
        lines.push(label+" "+(name||"")+" · "+reason+"，无法判断设计通断。");
        continue;
      }
      const expected=endpoints[0].net===endpoints[1].net?"通":"断";
      const detail=endpoints.map((p,i)=>keys[i]+" "+p.net+" ["+p.source+(p.line!==null?":"+p.line:"")+"]");
      lines.push(label+" "+name+" · 应"+expected+"　"+detail.join(" ↔ "));
    }
    for (const line of lines) add(box,"p",line);
    return lines;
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
    const x = board.topics.log && board.topics.log.conflicts;
    if (!x) return;
    const msg = add(answer, "div", null, "badNote");
    add(msg, "strong", "即使单步相符，也要整组复测。");
    add(msg, "p", x.open[0]+" 填断，"+x.path.join(" → ")+" 却连成了一条导通路径。在接触稳定的假设下，这组读数不能同时成立。");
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
  // The page imports the parser patterns from the CLI. Keys are resolved against the
  // embedded board. An unrecognized pin never becomes a guessed measurement.
  const forms = data.forms.map(([pattern, reverse])=>[new RegExp(pattern,"gi"), reverse]);
  const aliases = data.forms.map(([pattern])=>new RegExp("^"+pattern+"$","i"));
  const signals = data.signalForms.map(([pattern, style])=>[new RegExp(pattern,"gi"), style]);
  const join="(?: *(?:[、和及与跟到至对&↔]|以及) *| +(?:and|to|versus|against|with|vs\\.?) +)";
  const namedNet = data.signalForms.map(([pattern])=>new RegExp("^"+pattern+"$","i"));
  const isPin = /^[A-Za-z]+[0-9]+\.[A-Za-z0-9]+$/;
  const isStep = new RegExp("^"+data.selector.guards.CODE+"$");
  function references(word) {
    const text = word.normalize("NFKC").replace(/’/g,"'");
    const keep = text.split(/[，。;；,?!？！]+|(?<!rev)(?<!vs)[.](?=\s)/i)
      .filter(c=>c.trim() && !data.dismiss.some(p=>c.trim().toLowerCase().startsWith(p)));
    return keep.join(", ").trim().replace(new RegExp(data.omit,"gi")," ")
      .replace(new RegExp(data.connector,"gi"),"$1");
  }
  function findKey(raw, pool) {
    if (pool.includes(raw)) return raw;
    const hits = pool.filter(p=>p.toLowerCase()===raw.toLowerCase());
    if (hits.length!==1) throw new Error("找不到唯一焊盘 "+raw+"，请核对位号和脚号。");
    return hits[0];
  }
  function namedPads(word, all=false, byNet=false) {
    const part=references(word);
    const pool=all?Object.keys(board.facts):board.allPads;
    const refs=[];
    for (const [,pin,number] of part.matchAll(new RegExp(data.padClaim,"gi"))) {
      const n=data.numbers[number.toLowerCase()]||number;
      if (pin.split(".")[1].toLowerCase()!==n.toLowerCase())
        throw new Error("括注的脚号与焊盘不对应，请核对脚号。");
    }
    for(const m of part.matchAll(/(?<![a-z0-9_])([a-z]+[0-9]+\.[a-z0-9]+)(?![a-z0-9_])/gi)){
      if(pool.includes(m[1]) || !/^V[0-9]+\.[0-9]+$/i.test(m[1])) refs.push([m.index,m[1]]);
    }
    for(const [regex, reverse] of forms) {
      for(const match of part.matchAll(regex)) {
        const groups = match.slice(1);
        if(reverse) groups.unshift(groups.pop());
        const ref=groups.shift();
        for(const num of groups) if(num) refs.push([match.index,ref+"."+(data.numbers[num.toLowerCase()]||num)]);
      }
    }
    if (byNet) {
      let old=new RegExp(data.priorWords,"i").test(part), now=new RegExp(data.currentWords,"i").test(part);
      for (const m of part.matchAll(new RegExp(data.revision,"gi"))) {
        if (new RegExp("^"+data.revArticle).test(part.slice(m.index))) continue;
        const tag=m.slice(1).join("").toLowerCase();
        const matches=name=>name && [name,name.split("-").pop()].some(s=>s.toLowerCase()===tag);
        if (!matches(board.old) && !matches(board.current)) throw new Error("指定版本与所给图纸不符，请核对基准版和当前版。");
        old=old || matches(board.old);
        now=now || matches(board.current);
      }
      function resolve(ref,net,weak,fromPrior=old,fromCurrent=now) {
        const bound=side=>Object.keys(board.facts).filter(key=>
          key.slice(0,key.lastIndexOf(".")).toLowerCase()===ref.toLowerCase() &&
          (board.facts[key][side]?.net||"").toLowerCase()===net.toLowerCase());
        const current=bound("current"),hits=fromPrior?bound("prior"):current;
        if (weak && !current.length && !hits.length && /^[A-Za-z]+$/.test(net) && net!==net.toUpperCase()) return null;
        if (fromPrior && fromCurrent && JSON.stringify(hits)!==JSON.stringify(current))
          throw new Error(ref+" 的 "+net+" 在两版中不能确定同一个脚，请指定脚号。");
        if (hits.length!==1) throw new Error(ref+" 不能按"+(fromPrior?"基准":"当前")+"网名 "+net+" 确定唯一焊盘，请改用明确脚号。");
        return hits[0];
      }
      const named=[];
      let remaining=part;
      for (const [pattern,relation] of data.relations) for (const match of remaining.matchAll(new RegExp(pattern,"gi"))) {
        const [,ref,second,third]=match;
        if (relation==="replace") {
          refs.push([match.index,resolve(ref,second,false,false,true)]);
          refs.push([match.index,resolve(ref,third,false,true,false)]);
        } else {
          refs.push([match.index,resolve(ref,third,false)]);
          refs.push([match.index,resolve(second,third,false)]);
          named.push([match.index,third.toLowerCase()]);
        }
        remaining=remaining.slice(0,match.index)+" ".repeat(match[0].length)+remaining.slice(match.index+match[0].length);
      }
      for (const [regex,style] of signals) for (const match of remaining.matchAll(regex)) {
        if (style==="same") {
          const names=new Set(named.filter(([pos])=>pos<match.index).map(([,net])=>net));
          if (names.size!==1) throw new Error("同名脚缺少唯一的前置网名，请写明位号和网名。");
          refs.push([match.index,resolve(match[1],[...names][0],false)]);
          continue;
        }
        const groups=match.slice(1);
        if (style==="on") groups.unshift(...groups.splice(-3));
        let parts=groups.slice(0,3).filter(Boolean);
        if (parts.length>1 || style==="bare") parts=parts.filter(r=>!isStep.test(r.toLowerCase()) ||
          board.allPads.some(p=>p.split(".")[0].toLowerCase()===r.toLowerCase()));
        const nets=groups.slice(3).filter(Boolean);
        const number=n=>Object.prototype.hasOwnProperty.call(data.numbers,n.toLowerCase()) || /^[0-9]+(?:st|nd|rd|th)?$/i.test(n);
        if (parts.length>1 && nets.length>1) throw new Error("多个位号和网名不能唯一配对，请逐个写出位号和脚号。");
        if (nets.length>1 && new Set(nets.map(n=>n.toLowerCase())).size===1)
          throw new Error("两端指向同一焊盘，请提供两个不同的脚号。");
        if (parts.length===1 && nets.every(number)) continue;
        const weak=(style==="bare" || (style==="on" && /^(?:[0-9]+\.[0-9]+v|[a-z0-9_+#/-]+) +(?:on|of|at) +/i.test(match[0])))
          && !new RegExp(join+"$","i").test(part.slice(0,match.index))
          && !new RegExp("^"+join,"i").test(part.slice(match.index+match[0].length));
        for (const ref of parts) for (const net of nets) {
          if (number(net)) {
            refs.push([match.index,ref+"."+(data.numbers[net.toLowerCase()]||net.replace(/(st|nd|rd|th)$/i,""))]);
            continue;
          }
          const role=style==="on" && parts.length===1 && nets.length===1 &&
            new RegExp("^"+data.pinRole+"$").test(net) &&
            refs.some(([,p])=>isPin.test(p) && p.split(".")[0].toLowerCase()===ref.toLowerCase() &&
              part.toLowerCase().includes(p.toLowerCase()));
          const key=resolve(ref,net,weak || role);
          if (key) {
            const note=new RegExp("^"+data.pinNote,"i").exec(remaining.slice(match.index+match[0].length));
            if (note) {
              const n=data.numbers[note[1].toLowerCase()]||note[1];
              if (parts.length!==1 || nets.length!==1 || key.toLowerCase()!==(ref+"."+n).toLowerCase())
                throw new Error("括注的脚号与网名不能确定同一焊盘，请核对版本和脚号。");
            }
            named.push([match.index,net.toLowerCase()]);
            refs.push([match.index,key]);
          }
        }
      }
    }
    refs.sort((a,b)=>a[0]-b[0]);
    const keys=[...new Set(refs.map(([,key])=>findKey(key,pool)))];
    if (keys.length===1 && new RegExp(join,"i").test(part.slice(refs[0][0],refs[refs.length-1][0])))
      throw new Error("两端指向同一焊盘，请提供两个不同的脚号。");
    return keys;
  }
  function pinBox(key) {
    const fact=board.facts[key], box=add(answer,"div",null,"pinFact");
    const line=add(box,"div",null,"bar");
    add(line,"strong",fact.key,"mono");
    add(line,"strong",board.reasons[key]);
    add(box,"p",board.visitTexts[key],"quiet");
    function pad(p) {return p?(p.net||"未分配")+"　"+p.source+(p.line===null?"":":"+p.line):"无此焊盘";}
    if (fact.compared) add(box,"p","基准　"+pad(fact.prior),"quiet");
    else add(box,"p","基准　无对照或不在锁定范围","quiet");
    add(box,"p","当前　"+pad(fact.current),"quiet");
    if (fact.changes.length) add(box,"p",fact.changes.map(k=>data.kinds[k]||k).join("、"),"line");
    if (fact.steps.length) ids(add(box,"div",null,"actions"),fact.steps);
    else add(box,"p","当前计划没有该焊盘的测量步骤。","quiet");
  }
  function pinFilter() {
    const term = byId("filter").value.normalize("NFKC").trim().toLowerCase();
    const pool = Object.keys(board.facts).filter(key=>{
      const pin=board.facts[key].current;
      return key.toLowerCase().includes(term) || (pin && pin.net && pin.net.toLowerCase().includes(term));
    });
    const host=byId("pinOptions");
    host.replaceChildren();
    for (const key of pool.slice(0,10)) button(host,key,()=>{input.value=key;run("pin",key);});
    byId("pinCount").textContent=!pool.length?"未找到匹配的焊盘":
      (pool.length>10?"显示前 10 个，继续输入可缩小范围。共 ":"共 ")+pool.length+" 个焊盘";
  }
  function related(text) {
    const part = model.normalize(references(text));
    const pads = namedPads(text,false,true);
    const refs = new Set(board.allPads.map(p=>p.split(".")[0].toUpperCase()));
    const names = [];
    for (const m of part.matchAll(new RegExp(data.selector.guards.CODE,"g"))) {
      const token=m[0].toUpperCase();
      if (refs.has(token)) {
        if (pads.some(p=>p.split(".")[0].toUpperCase()===token)) continue;
        throw new Error(token+" 也是元件位号，请用右侧编号查步骤，或输入完整焊盘号。");
      }
      names.push(token[0]+token.slice(1).replace(/[ #]/g,"").padStart(3,"0"));
    }
    if (names.some(n=>!steps.has(n))) throw new Error("当前计划中没有这个步骤。请核对上方样板或改用右侧编号。");
    const selected = [...new Set(names)].map(code);
    const words=references(text), groups=[...words.matchAll(new RegExp(data.padPair,"gi"))];
    if (pads.length) {
      const owners=new Set(pads.map(p=>p.split(".")[0].toLowerCase()));
      for (const key of pads) for (const side of ["current","prior"]) {
        const net=board.facts[key][side]?.net;
        if (net && !refs.has(net.toUpperCase())) owners.add(net.toLowerCase());
      }
      for (const m of words.matchAll(new RegExp(data.unbound,"gi"))) {
        if (owners.has(m[1].toLowerCase()) || isStep.test(m[1].toLowerCase())) continue;
        if (new RegExp(data.pairLink+"$","i").test(words.slice(0,m.index)) ||
            new RegExp("^"+data.pairLink,"i").test(words.slice(m.index+m[0].length)))
          throw new Error("另一端的位号没有对应脚号，请写出两个完整焊盘号。");
      }
    }
    if (selected.length) {
      const byLabel=raw=>{
        const id=raw[0].toUpperCase()+raw.slice(1).replace(/[ #]/g,"").padStart(3,"0");
        return selected.find(s=>s.id===id);
      };
      for (const note of words.matchAll(new RegExp(data.stepNote,"gi"))) {
        const s=byLabel(note[1]);
        if (s && namedPads(note[2],false,true).some(k=>!s.pins.some(p=>p.key===k)))
          throw new Error("括注焊盘与相邻步骤不对应，请逐条核对。");
      }
      for (const group of groups) {
        const pair=group.slice(1).map(k=>findKey(k,board.allPads));
        const label=new RegExp(data.stepBefore,"i").exec(words.slice(0,group.index)) ||
          new RegExp(data.stepAfter,"i").exec(words.slice(group.index+group[0].length));
        const choices=label?[byLabel(label[1])]:selected;
        if (pair[0]===pair[1] || !choices.some(s=>s && pair.every(k=>s.pins.some(p=>p.key===k))))
          throw new Error("指定点对与步骤不对应，请逐条核对。");
      }
      if (pads.some(p=>!selected.some(s=>s.pins.some(pin=>pin.key===p)))) throw new Error("焊盘与步骤不对应，请核对编号。");
      return selected;
    }
    if (!pads.length) return [];
    if (pads.length>2 || groups.length>1) {
      const sep=new RegExp("^"+data.pairSeparator+"$","i");
      const num=(words.match(/(?<![a-z0-9_])[a-z]+[0-9]+\.[a-z0-9]+(?![a-z0-9_])/gi)||[]).length;
      if (groups.length<2 || 2*groups.length!==num || groups.some((g,i)=>i &&
          !sep.test(words.slice(groups[i-1].index+groups[i-1][0].length,g.index))))
        throw new Error("每组请明确写出一对焊盘，用逗号分隔，或直接列出步骤编号。");
      const used=new Set(), matches=[];
      for (const group of groups) {
        const pair=group.slice(1).map(p=>findKey(p,board.allPads));
        const direct=board.cards.filter(s=>pair.every(k=>s.pins.some(p=>p.key===k)));
        if (pair[0]===pair[1] || direct.length!==1 || matches.includes(direct[0]))
          throw new Error("有重复点对或未单独测量的点对，请核对当前计划。");
        for (const p of pair) used.add(p);
        matches.push(direct[0]);
      }
      if (used.size!==pads.length || pads.some(p=>!used.has(p))) throw new Error("点对之外还有焊盘，请逐对写出对应脚号。");
      return matches;
    }
    const cards = board.cards.filter(s=>pads.every(k=>s.pins.some(p=>p.key===k)));
    if (cards.length) return cards;
    const pairs = board.topics.probes || {};
    if (pads.length === 2 && pads.every(k=>Object.prototype.hasOwnProperty.call(pairs,k)) && /各自|分别|参考脚|参照|两组|each|respective|anchors/.test(part)) {
      return [...new Set(pads.flatMap(k=>[pairs[k].current,pairs[k].previous]))].map(code);
    }
    throw new Error(pads.length === 2 ? "当前计划未单独测这一对，不能用其他点对的记录代替。" : "当前计划没有涉及这一焊盘的步骤。");
  }
  function patterns(rows) {
    const given = new Set(rows.map(s=>s.id));
    const pairs = board.patterns.filter(pair=>!rows.length || pair.steps.every(id=>given.has(id)));
    if (!pairs.length) return;
    add(answer,"p",board.rule,"line");
    for (const pair of pairs) {
      const order=rows.length?rows.filter(c=>pair.steps.includes(c.id)).map(c=>c.id):pair.steps;
      const codes=order.map(id=>{
        const v=code(id).recorded;
        return id+" "+(value[v]||(v==="skip"?"跳过":"未填"));
      });
      add(answer,"p",pair.fixed+" · "+pair.roles+"。"+codes.join(" → ")+"。"+pair.explanation+"。",
        ["neither","conflict"].includes(pair.pattern)?"warn":"line");
    }
  }
  function stepAnswer(rows, topic) {
    const s = rows[0], reading = value[s.recorded];
    byId("headline").textContent = rows.length === 1 ?
      s.id+" · 当前 "+board.current+" 预期"+value[s.expected]+"，"+(reading ? "填报"+reading : data.status[s.result]) :
      "找到 "+rows.length+" 个相关步骤";
    if (topic==="probes") {
      add(answer,"p",board.designNote,"intro");
      for (const row of rows) compareDesign(answer,row.pins.map(p=>p.key));
      if (rows.length===1) add(answer,"p","按当前设计，两端"+(s.expected==="closed"?"属于同一网络，应通。":"分属不同网络，应断。"),"intro");
    }
    if (rows.length===1 && topic==="log") {
      add(answer,"p","核对提交的记录　"+data.status[s.result]+(s.conflict?"，涉及矛盾读数。":"。"),"intro");
    }
    if (rows.some(r=>r.conflict)) conflictInfo();
    if (topic==="probes") patterns(rows);
    if (topic==="log") add(answer,"p","整份记录　"+board.consistency,"line");
    if (rows.length>1 && topic==="probes") {
      const shared=s.pins.filter(p=>rows.every(r=>r.pins.some(x=>x.key===p.key)));
      if (shared.length===1) {
        const fixed=shared[0].key;
        const next=rows.slice(0,12).map(r=>{
          const end=r.pins.find(p=>p.key!==fixed);
          return end.key+"（"+r.id+" 应"+value[r.expected]+"）";
        }).join(" → ");
        add(answer,"p","公共焊盘 "+fixed+"。按所列顺序，另一端依次为 "+next+(rows.length>12?" …":"")+"。","line");
      } else add(answer,"p","这几步没有唯一的公共焊盘。请按各步的两个实际脚号复核。","line");
    }
    for (const item of rows) showRow(item);
    add(answer,"p","脚号下方为当前 PCB 的网名、源文件和映射行号。","line quiet");
  }
  function renderTopic(t) {
    const {changes,probes,coverage:s,log:r} = board.topics;
    const head = byId("headline");
    if (t === "changes") {
      head.textContent = changes.length ? "接口有 "+changes.length+" 项差异" : "比较范围内没有发现变化";
      add(answer, "p", board.old+" → "+board.current+"　·　"+board.status,"intro");
      const pin = p=>p?(p.net||"未分配"):"无此焊盘";
      for(const item of changes) {
        const box = add(answer, "div", null, "line");
        add(box,"strong",item.key+"　"+data.kinds[item.kind]+"　"+pin(item.old)+" → "+pin(item.new),"mono");
        if (item.partner) add(box,"p","互换脚 "+item.partner,"quiet");
        if (item.mm!=null) add(box,"p","位移 "+item.mm+" mm","quiet");
        if (item.kind==="peers") add(box,"p","远端移除 "+item.removed.join("、")+"　新增 "+item.added.join("、"),"quiet");
        if (board.facts[item.key]) button(box,"查 "+item.key,()=>{input.value=item.key;run("pin",item.key);});
      }
    } else if (t === "probes") {
      head.textContent = "每支信号脚核对两个参照";
      add(answer, "p", "按 "+board.current+" 版的设计预期，前一对应通，后一对应断。点编号查看点对和可用记录。");
      for (const [key, p] of Object.entries(probes)) {
        const row = add(answer,"div",null,"line");
        add(row,"strong","固定 "+key+"　"+p.nets[0],"mono");
        const actions = add(row,"div",null,"actions");
        for (const [i,id] of [p.current,p.previous].entries()) {
          button(actions,id+"　"+p.anchors[i]+" "+p.nets[i]+" 应"+(i?"断":"通"),()=>chooseId(id));
        }
      }
      patterns([]);
    } else if (t === "log") {
      head.textContent = "异常 "+r.failed.length+" 步，待测 "+r.pending.length+" 步";
      figures([[r.tested,"已填通断"],[r.tested-r.failed.length,"与预期一致"],[r.failed.length,"与预期不符"]]);
      add(answer,"p",board.consistency,"line");
      const skip = board.cards.filter(x=>x.result==="skip").map(x=>x.id);
      add(answer,"p","已跳过 "+skip.length+" 步，未填 "+(r.pending.length-skip.length)+" 步。","line");
      add(answer, "p", (skip.length ? skip.join("、")+" 已跳过，仍计入待测。" : "本次没有跳过的步骤。")+"未填写的项目不计为异常。");
      conflictInfo();
      r.failed.map(code).forEach(showRow);
      if (r.pending.length) add(answer, "h3", "待测编号", "line");
      ids(add(answer,"div",null,"actions"),r.pending);
    } else if (t === "coverage") {
      head.textContent = "整份计划共 "+board.cards.length+" 步";
      add(answer,"p","检查面为"+(board.face==="bottom"?"底面":"顶面")+"。本次选定的网络如下。","quiet");
      figures([[s.selected.length+"/"+s.totalNets,"选中网络"],[s.accessible,"可达焊盘"],[s.hidden.length,"排除或不可达"]]);
      const names = add(answer,"div",null,"nets");
      for (const net of s.selected) add(names,"span",net,"mono");
      add(answer,"p","同网逐对需要 "+s.naive+" 次。采用生成树后，查同网 "+s.joins+" 步，另查 "+s.isolate+"/"+s.possible+" 组隔离，再补 "+(s.extra||0)+" 步辨别线序。","line");
      for (const line of board.scopeText.split("\n")) add(answer,"p",line,"line");
      if (s.singles.length) add(answer,"p","不足两个可达点的网络　"+s.singles.join("、")+"。");
      const excluded=s.hidden.filter(k=>board.facts[k].excluded);
      const opposite=s.hidden.filter(k=>board.facts[k].wrongFace);
      const empty=board.allPads.filter(k=>board.facts[k].access==="unassigned");
      for (const [pads,label] of [[excluded,"参数排除"],[opposite,"不在所选检查面"],[empty,"全板未分配网络"]]) {
        if (!pads.length) continue;
        add(answer,"p",label+" "+pads.length+" 点"+(pads.length>20?"　·　显示前 20 个，其余可按焊盘查询":"")+"。","line");
        const names=add(answer,"div",null,"actions");
        for (const key of pads.slice(0,20)) button(names,key,()=>{input.value=key;run("pin",key);});
      }
      if (s.hidden.length<excluded.length+opposite.length)
        add(answer,"p","有些焊盘同时符合两种排除条件，统计可达点时只减一次。","quiet");
      for (const line of board.workText) add(answer,"p",line,"line");
      add(answer,"p","计划总数不代表完成量。查看实际进度，请查测量记录。","warn");
    }
  }
  function explain(route,topic) {
    byId("nearest").replaceChildren();
    byId("scores").replaceChildren();
    byId("explain").hidden = !route;
    byId("explain").open = false;
    if (!route) {
      byId("why").textContent = topic==="pin" ? "按焊盘号查当前工程和基准，无需选题。" : topic==="step" ? "按当前计划直接查编号，不经过选题模型。" : "你指定了主题，已直接调用对应的证据。";
      return;
    }
    const reasons = {insufficient:"线索不足。可以补充想查的动作，例如换脚、落笔或核对读数。",
      ambiguous:"两个主题太接近。请说明是查设计预期、已经填报的结果，还是整份计划。",
      powered:"涉及带电或外接情形，板证无法给出表笔指引。",
      assembled:"涉及已装元件的板，不能用裸板通断预期给出表笔指引。",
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
  function run(topic="", explicitPin="") {
    clear();
    manual = explicitPin?"":topic;
    const q=input.value;
    for (const b of choices) b.setAttribute("aria-pressed",String(b.dataset.topic===manual));
    for (const b of byId("quick").children) b.setAttribute("aria-pressed",String(!manual && q === b.textContent));
    try {
      let route=null, rows=[], direct=null, pins=explicitPin?[explicitPin]:[];
      if (!topic) {
        const word=model.validate(q);
        const normalized=word.normalize("NFKC").replace(/’/g,"'");
        if (isPin.test(normalized)) {
          pins=[findKey(normalized, Object.keys(board.facts))];topic="pin";
        } else if (aliases.some(re=>re.test(normalized))) {
          pins=namedPads(word,true);topic="pin";
        } else if (namedNet.some(re=>re.test(normalized)) && (pins=namedPads(word,false,true)).length) {
          topic="pin";
        } else if (isStep.test(model.normalize(word))) topic="step";
        else {
          if ([...word].length < 2) throw new Error("请用简短问题说明想查询的内容。");
          route=model.classify(q); topic=route.choice;
        }
        if (topic==="probes") direct=unplannedDesign(word);
        if (!direct && ["step","probes","log"].includes(topic)) rows=related(word);
        if (topic==="changes" || topic==="coverage") pins=namedPads(word,topic==="changes",true);
      }
      explain(route,topic);
      byId("topic").textContent = manual ? "直接查看 · "+data.label[topic] : data.label[topic];
      if (direct) {
        byId("headline").textContent=direct.join(" ↔ ")+" · 仅核对设计";
        add(answer,"p",data.noDirect,"intro");
        const lines=compareDesign(answer,direct);
        byId("safety").textContent=data.designLimit;
        byId("raw").textContent=["--design-pair "+direct.join(" "),data.noDirect,...lines,
                                  data.designLimit,"计划指纹",board.plan].join("\n");
        byId("proof").hidden=false;
        byId("links").hidden=!data.public;
        return;
      }
      if (topic === "other") {
        byId("headline").textContent=route.reason==="powered" ? "不提供带电测量指引" : route.reason==="assembled" ? "不提供装配后的测量指引" : "这次没有返回证据";
        add(answer,"p",byId("why").textContent);
        if (["powered","assembled"].includes(route.reason)) byId("safety").textContent=data.limit;
        else add(answer,"p","可以查询接口变化、表笔位置、已填记录和计划范围。输入步骤编号也能直接核对读数。","line quiet");
        return;
      }
      if (topic==="log" && !board.topics.log) throw new Error("未提供配套记录，无法查询填报结果。");
      if (topic==="changes" && !board.topics.changes) throw new Error("未提供基准，无法判断换版差异。");
      if (topic==="probes" && !rows.length && !board.topics.probes) throw new Error("没有双参照。请按步骤号或焊盘号直接查询。");
      const pair = !manual && topic==="coverage" && namedPair(q);
      const warning = !manual && !pair && topic==="coverage" && pairIssue(q);
      if (warning) add(answer,"p",warning,"warn");
      const pairNote = pair && showPair(answer,...pair);
      for (const pin of pins) pinBox(pin);
      if (topic==="pin") byId("headline").textContent=pins.join("、")+" · 网名和计划";
      else if (rows.length) stepAnswer(rows,topic);
      else renderTopic(topic);
      if (topic !== "coverage") byId("safety").textContent=data.limit;
      const lines=[];
      if (board.texts[topic]) lines.push("--topic "+topic,board.texts[topic]);
      if (topic==="coverage") lines.push(board.scopeText,...board.workText);
      if (pairNote) lines.push("--net-pair "+pair.join(" "),pairNote);
      if (warning) lines.push(warning);
      for (const key of pins) lines.push("--pin "+key,board.pointTexts[key],board.visitTexts[key]);
      for (const row of rows) lines.push("--step "+row.id,board.stepTexts[row.id]);
      lines.push("计划指纹",board.plan);
      byId("raw").textContent=lines.join("\n");
      byId("proof").hidden=false;
      byId("links").hidden=!data.public;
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
    const face=board.face==="bottom"?"底面":"顶面";
    byId("scope").textContent=(board.old?board.old+" → ":"")+board.current+" · "+face+" · "+board.plan.slice(0,12);
    byId("status").textContent=[board.status, board.topics.log?
      (data.public?"模拟读数":"使用所给记录"):"未提供记录",...board.notes].join("　·　");
    if (data.public) {
      byId("report").href="../reports/"+board.report+"/index.html";
      byId("source").href="../examples/"+board.file;
    }
    const key=board.start;
    samples=[];
    if (key && board.topics.log) samples.push(key+" 测对了吗？");
    if (key) samples.push(key+" 应该通吗？");
    if (board.topics.log) samples.push("还剩几步没测？");
    samples.push("整张表要测几步？");
    if (board.old) samples.push("旧线束能照用吗？");
    if (data.public && board.report==="bus") {
      samples.push("P004 和 W002 哪一支表笔可以不动？","X2@AUX 被排除了吗？","X3.6","X1.5");
    }
    if (data.public && board.report==="serial") {
      samples.push("CN1 的四脚搭三脚应该断开吗？","CN1.1 被排除了吗？");
    }
    if (data.public && board.report==="ribbon") {
      samples.push("K11.6 被排除了吗？","P025 和 W002 哪支表笔可以不动？",
                   "SYNC_N 和 SYNC_P 有没有安排隔离？","K44.10");
    }
    samples.push("能带电测吗？");
    for (const b of choices) {
      b.disabled=!board.topics[b.dataset.topic];
      b.title=b.disabled?"该工程未提供此类证据":"";
    }
    byId("filter").value="";
    setupPairs();
    pinFilter();
    byId("quick").replaceChildren();
    for(const text of samples)button(byId("quick"),text,()=>{input.value=text;run();});
    byId("shortcuts").replaceChildren();
    const ordered=board.shortcuts || [...new Set([...(board.topics.log?.failed||[]),...steps.keys()])].slice(0,8);
    ids(byId("shortcuts"),ordered);
    if(defaultQuery)input.value=samples[0];
    run(manual);
  }
  byId("filter").addEventListener("input",pinFilter);
  for (const id of ["netA","netB"]) {
    byId(id).addEventListener("change",()=>byId("pairNote").replaceChildren());
  }
  byId("checkPair").addEventListener("click",()=>{
    const note = byId("pairNote");
    note.replaceChildren();
    showPair(note,byId("netA").value,byId("netB").value);
  });
  for (const id of ["padA","padB"])
    byId(id).addEventListener("input",()=>byId("designNote").replaceChildren());
  byId("checkDesign").addEventListener("click",()=>{
    const box=byId("designNote");
    box.replaceChildren();
    try {
      const keys=["padA","padB"].map(id=>findKey(byId(id).value.trim().normalize("NFKC"),Object.keys(board.facts)));
      compareDesign(box,keys);
      add(box,"p","只比较设计网名，不代表实测导通、可达性或实物状态。","quiet");
    } catch(e) {add(box,"p",e.message,"warn");}
  });
  byId("scene").disabled=!data.public;
  byId("scene").addEventListener("change",change);
  byId("go").addEventListener("click",()=>run());
  input.addEventListener("keydown",e=>{
    if (e.key==="Enter" && !e.isComposing) {e.preventDefault();run();}
  });
  for (const b of choices) b.addEventListener("click",()=>run(b.dataset.topic));
  // Replay links contain public sample questions only. A hash never leaves this page.
  const match = data.public && /^#([a-z]+)\?question=([^#]{1,2400})$/.exec(initial);
  const seed = match && Object.prototype.hasOwnProperty.call(data.scenes,match[1]) &&
    new URLSearchParams("question="+match[2]).get("question");
  if (seed) byId("scene").value=match[1];
  change();
  if (seed) {input.value=seed; run();}
}
openDesk(document, JSON.parse(document.getElementById("data").textContent),
         typeof location==="undefined" ? "" : location.hash);
