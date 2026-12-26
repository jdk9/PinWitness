/* Read-only replay. The page never invokes a model, even when switching versions. */
function openStudy(doc, archive) {
  "use strict";
  const get = key => doc.getElementById(key);
  const {names, questions, labels, languages, scenes} = archive;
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
    if (r.error) return "× " + (r.error === "no output" ? "无标准输出" : r.error);
    const text = labels[r.chosen] + (stopped(r) ? " → 拦截" : "");
    return (r.ok ? "✓ " : "× ") + text;
  }
  function proof(parent, r, label) {
    add(parent, "p", label + "　·　退出码 " + r.exit + "　·　" +
      (r.error || ("原始 " + r.chosen + "　最终 " + r.selected)), "note");
    add(parent, "small", "SHA-256  " + r.ref, "mono");
    const pre = add(parent, "pre", archive.responses[r.ref] || "（无标准输出）");
    pre.setAttribute("tabindex", "0");
    pre.setAttribute("aria-label", label + "的原始输出");
  }
  function row(q, key) {
    const [a,b] = q.answers[key], model = archive.models[key];
    const box = add(results, "section", null, "model");
    add(box,"b",names[key]);
    for (const x of [a,b]) add(box,"span",summary(x),x.ok?"ok":"wrong");
    add(box,"span",a.ok ? (b.ok ? "都对" : "退步") : (b.ok ? "改对" : "都错"),b.ok?"ok":"wrong");
    const detail = add(box,"details",null);
    add(detail,"summary","展开 " + names[key] + " 的两版输出");
    add(detail,"p", model.repo + " · " + model.file, "note");
    add(detail,"small","revision " + model.revision + " · SHA-256 " + model.sha256, "mono");
    proof(detail,a,"1.1.0");
    proof(detail,b,archive.final?"第二轮检索版":"第一轮检索版");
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
    const local = get("builtin");
    local.replaceChildren();
    const details = add(local,"details",null);
    add(details,"summary","本轮内置分类器　"+summary(q.builtin),q.builtin.ok?"ok":"wrong");
    proof(details,q.builtin,"本轮内置分类器");
    results.replaceChildren();
    const title=add(results,"div",null,"model");
    for (const label of ["本地模型","1.1.0","检索版","变化"]) add(title, "small", label);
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
      if (num ? q.id!==Number(num[1]) : !q.text.normalize("NFKC").toLowerCase().includes(term)) return false;
      if (transition === "allpass") return active.every(k=>q.answers[k][1].ok);
      return !transition || active.some(k=>conditions[transition](q.answers[k]));
    });
    get("deck").hidden = !filtered.length;
    get("count").textContent = "共 "+filtered.length+" / "+questions.length+" 题。"+
      (filtered.length ? "变化条件按所选模型筛选，除全对外，任一模型符合即列出。"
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
      const hits=active.filter(k=>q.answers[k][1].ok).length;
      add(b,"small","第 "+q.id+" 题　·　"+labels[q.goal]+"　·　检索版 "+hits+"/"+active.length);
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
  filter();
}
openStudy(document, JSON.parse(document.getElementById("records").textContent));
