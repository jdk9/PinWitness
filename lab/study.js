/* Read-only replay. The page never invokes a model, even when switching versions. */
function openStudy(doc, archive) {
  "use strict";
  const get = key => doc.getElementById(key);
  const {names, questions, labels, languages, scenes, field} = archive;
  const filters = {model:names, goal:labels, language:languages, scene:scenes};
  const keys = [...Object.keys(filters), "transition"];
  const list = get("questions"), results = get("results");
  let filtered = [], index = 0, active = [];
  function add(parent, tag, text, style) {
    const item = doc.createElement(tag);
    if (text !== null) item.textContent = text;
    if (style) item.className = style;
    parent.append(item);
    return item;
  }
  const stopped = r => !r.error && r.chosen !== r.selected;
  const conditions = {
    fixed: ([a,b]) => !a.ok && b.ok, lost: ([a,b]) => a.ok && !b.ok,
    neither: ([a,b]) => !a.ok && !b.ok, miss: ([,b]) => !b.ok,
    stopped: ([,b]) => stopped(b)
  };
  function summary(r) {
    if (r.interrupted) return "× 运行中断";
    if (r.error) return "× " + (r.error === "no output" ? "无标准输出" : r.error);
    const text = labels[r.chosen] + (stopped(r) ? " → 拦截" : "");
    return (r.ok ? "✓ " : "× ") + text;
  }
  function proof(parent, r, label) {
    if (r.interrupted) {
      add(parent, "p", label+"　·　运行中断，没有取得输出、退出码或耗时。计失败，未重试。","note");
      return;
    }
    add(parent, "p", label + "　·　退出码 " + r.exit + "　·　" +
      (r.error || ("原始 " + r.chosen + "　最终 " + r.selected)), "note");
    add(parent, "small", "SHA-256  " + r.ref, "mono");
    const pre = add(parent, "pre", archive.responses[r.ref] || "（无标准输出）");
    pre.setAttribute("tabindex", "0");
    pre.setAttribute("aria-label", label + "的原始输出");
  }
  function pinpoint(parent, q, r) {
    if (!field || !q.targets.length) return;
    const found = r.items.length ? r.items.join("、") : "无可核对的目标";
    const hint = r.strict ? "目标一致" : r.ok ? "目标有出入" : "主问题未通过";
    add(parent,"span",hint+"　·　返回 "+found, "exact "+(r.strict?"ok":"wrong"));
  }
  function row(q, key) {
    const [a,b] = q.answers[key], model = archive.models[key];
    const box = add(results, "section", null, "model");
    add(box,"b",names[key]);
    for (const x of (field?[a,q.middle[key],b]:[a,b])) add(box,"span",summary(x),x.ok?"ok":"wrong");
    if (field) pinpoint(box,q,b);
    else add(box,"span",a.ok ? (b.ok ? "都对" : "退步") : (b.ok ? "改对" : "都错"),b.ok?"ok":"wrong");
    const detail = add(box,"details",null);
    add(detail,"summary","展开 " + names[key] + (field?" 的三版输出":" 的两版输出"));
    add(detail,"p", model.repo + " · " + model.file, "note");
    add(detail,"small","revision " + model.revision + " · SHA-256 " + model.sha256, "mono");
    proof(detail,a,"1.1.0");
    if (field) proof(detail,q.middle[key],"第二轮检索版 · 1.2");
    proof(detail,b,field?"第三轮 · 1.3":archive.final?"第二轮检索版":"第一轮检索版");
  }
  function show(n) {
    index = n;
    get("previous").disabled = n <= 0;
    get("next").disabled = n >= filtered.length-1;
    const q = filtered[n];
    const chosen = list.children[n];
    for (const b of list.children) b.setAttribute("aria-current",String(b===chosen));
    // Scroll only the question list, never the whole document.
    const top = chosen.offsetTop - list.offsetTop;
    if (top < list.scrollTop) list.scrollTop = top;
    if (top + chosen.offsetHeight > list.scrollTop + list.clientHeight) {
      list.scrollTop = top + chosen.offsetHeight - list.clientHeight;
    }
    get("meta").replaceChildren();
    for (const text of ["第 "+q.id+" 题", languages[q.lang], scenes[q.scene], (n+1)+" / "+filtered.length]) {
      add(get("meta"),"span",text);
    }
    get("question").textContent=q.text;
    get("grade").textContent="预期　"+labels[q.goal]+"　·　"+q.goal;
    if (field && q.targets.length) {
      add(get("grade"),"span","应定位　"+q.targets.join("、"),"markedTarget");
    }
    const local = get("builtin");
    local.replaceChildren();
    if (field) {
      const prior = add(local,"details",null);
      add(prior,"summary","1.2 内置分类器　"+summary(q.middle.index),q.middle.index.ok?"ok":"wrong");
      proof(prior,q.middle.index,"1.2 内置分类器");
    }
    const details = add(local,"details",null);
    add(details,"summary","本轮内置分类器　"+summary(q.builtin),q.builtin.ok?"ok":"wrong");
    pinpoint(details,q,q.builtin);
    proof(details,q.builtin,"本轮内置分类器");
    results.replaceChildren();
    const title=add(results,"div",null,"model");
    const heads=field?["本地模型","1.1.0","1.2","1.3"]:["本地模型","1.1.0","检索版","变化"];
    for (const label of heads) add(title, "small", label);
    for (const key of active) row(q,key);
    get("try").href="../ask/index.html#"+q.scene+"?question="+encodeURIComponent(q.text);
  }
  function filter() {
    const previous = filtered[index];
    const read = key => get(key).value;
    active = read("model") ? [read("model")] : Object.keys(names);
    const term = read("search").trim().normalize("NFKC").toLowerCase();
    const num = /^(?:第\s*|#)?(\d+)\s*题?$/.exec(term);
    const transition = read("transition");
    filtered=questions.filter(q=>{
      if ((read("language") && q.lang!==read("language")) ||
          (read("goal") && q.goal!==read("goal")) ||
          (read("scene") && q.scene!==read("scene"))) return false;
      const searchable=[q.text,...(q.targets||[])].join(" ").normalize("NFKC").toLowerCase();
      if (num ? q.id!==Number(num[1]) : !searchable.includes(term)) return false;
      if (transition==="index") return !q.builtin.strict;
      if (transition==="marked") return q.targets.length>0;
      if (transition==="location") return active.some(k=>q.answers[k][1].ok && !q.answers[k][1].strict);
      if (transition==="strict") return active.some(k=>!q.answers[k][1].strict);
      if (transition==="different") return active.some(k=>!q.answers[k][1].error &&
        !q.builtin.error && q.answers[k][1].chosen!==q.builtin.chosen);
      if (transition === "allpass") return active.every(k=>q.answers[k][1].ok);
      return !transition || active.some(k=>conditions[transition](q.answers[k]));
    });
    get("deck").hidden = !filtered.length;
    get("count").textContent = "共 "+filtered.length+" / "+questions.length+" 题。"+
      (filtered.length ? (field?"变化比较 1.1 和 1.3。":"")+"除全对外，任一所选模型符合即列出。"
                       : "没有符合条件的问题，请调整筛选或重置。");
    list.replaceChildren();
    if (!filtered.length) {
      results.replaceChildren();
      for (const id of ["question","meta","grade","builtin"]) get(id).replaceChildren();
      get("try").href="../ask/index.html";
      get("previous").disabled = get("next").disabled = true;
      return;
    }
    filtered.forEach((q,i)=>{
      const b=add(list,"button",null);
      const hits=active.filter(k=>q.answers[k][1][field?"strict":"ok"]).length;
      add(b,"small","第 "+q.id+" 题　·　"+labels[q.goal]+(field?"　·　严格 ":"　·　检索版 ")+hits+"/"+active.length);
      add(b,"span",q.text,"q");
      b.addEventListener("click",()=>show(i));
    });
    show(Math.max(0,filtered.indexOf(previous)));
  }
  for (const [id, choices] of Object.entries(filters)) {
    for (const [value,text] of Object.entries(choices)) add(get(id),"option",text).value=value;
  }
  get("scene").disabled = Object.keys(scenes).length === 1;
  for (const key of keys) get(key).addEventListener("change",filter);
  get("search").addEventListener("input",filter);
  get("reset").addEventListener("click",()=>{
    for (const key of [...keys,"search"]) get(key).value="";
    filtered=[]; filter();
  });
  get("previous").addEventListener("click",()=>{if(index>0) show(index-1);});
  get("next").addEventListener("click",()=>{if(index+1<filtered.length) show(index+1);});
  const initial=typeof location==="undefined" ? "" : /^#q=(\d+)$/.exec(location.hash);
  if (initial && questions.some(q=>q.id===Number(initial[1]))) get("search").value="#"+initial[1];
  filter();
}
openStudy(document, JSON.parse(document.getElementById("records").textContent));
