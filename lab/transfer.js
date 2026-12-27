/* Compare literal first answers without sending questions or opening an inference process. */
function compareTransfer(doc,data,hash) {
  "use strict";
  const $=id=>doc.getElementById(id);
  const {questions,names,models,titles,scenes,labels,languages,needs}=data;
  const filters={model:names,scene:scenes,lang:languages,goal:labels};
  const fields=[...Object.keys(filters),"mode","pair","metric"];
  const list=$("questions"), results=$("results");
  let active=[], visible=[], index=0, left="", metric="";
  function add(parent,tag,text,style) {
    const el=doc.createElement(tag);
    if(text!==undefined) el.textContent=text;
    if(style) el.className=style;
    parent.append(el);
    return el;
  }
  const yes=b=>b?"✓":"×";
  const tag=t=>labels[t]||"未取得选题";
  const ids=values=>values.length?values.join("、"):"未返回";
  const normalize=q=>q.normalize("NFKC").trim().toLowerCase();
  const same=(items,found)=>items.length===found.length&&items.every(k=>found.includes(k));
  const number=(q,n)=>q.answers.full[n][metric];
  const original=(q,n)=>q.answers[left][n][metric];
  function passFilter(q,n) {
    const a=q.answers[left][n], b=q.answers.full[n];
    const l=original(q,n), r=number(q,n);
    switch($("mode").value) {
      case "miss": return !r;
      case "fixed": return !l&&r;
      case "lost": return l&&!r;
      case "both": return l&&r;
      case "neither": return !l&&!r;
      case "moved": return a.raw&&b.raw&&a.raw!==b.raw;
      case "conflict": return n!=="index"&&((a.raw&&left!=="baseline"&&a.raw!==q.hints[left==="plain"?"full":left])||
                                      (b.raw&&b.raw!==q.hints.full));
      case "place": return q.items.length&&((a.ok&&left!=="baseline"&&!same(q.items,a.found))||
                                            (b.ok&&!same(q.items,b.found)));
      case "extra": return Boolean(q.need);
      case "marked": return q.items.length>0;
      case "safety": return ["powered","assembled"].includes(q.need);
      case "error": return a.error||b.error;
      default: return true;
    }
  }
  function why(q,r) {
    if(r.error) return "缺少有效输出，计失败";
    if(r.raw!==q.goal) return r.raw!==r.selected?"原始选择错误，已被程序拦下":"原始选择与预期不同";
    if(r.raw!==r.selected) return "模型选中了预期类别，程序未放行";
    if(!r.ok) return "证据或退出码未通过";
    if(r.strict===null) return "可比通过，本版无严格成绩";
    if(r.strict) return "严格通过";
    if(q.items.length&&!same(q.items,r.found)) return "可比通过，目标有多项、漏项或错项";
    return "可比通过，未满足附加要求";
  }
  function block(parent,label,text) {
    const details=add(parent,"details");
    add(details,"summary",label);
    const value=add(details,"pre",text);
    value.setAttribute("tabindex","0");
    value.setAttribute("aria-label",label);
  }
  function proof(parent,q,n,e,r) {
    const box=add(parent,"div",undefined,"summary");
    add(box,"b",titles[e]+"　"+why(q,r),r[metric]?"ok":"bad");
    add(box,"p","原始 "+tag(r.raw)+"　最终 "+(r.selected?tag(r.selected):"未返回")+
        "　退出码 "+(r.code===null?"未知":r.code)+"　"+(r.ms/1000).toFixed(2)+" 秒","note");
    if(q.items.length||r.found.length) {
      add(box,"p","定位　"+(e==="baseline"?"本版未单独记录目标":ids(r.found)));
    }
    if(e!=="baseline"&&n!=="index") {
      block(box,e==="plain"?"模型输入 · 不含类别提示":"模型输入 · 含建议",q.prompts[e]);
    }
    if(r.diagnostic) add(box,"p",r.diagnostic.trim(),"bad");
    block(box,"标准输出原文",data.responses[r.output]||"（空）");
    if(r.stderr) block(box,"标准错误与选题记录",r.stderr);
    add(box,"p","输出 SHA-256  "+r.output,"code");
  }
  function response(parent,r) {
    const valid=r[metric];
    const value=add(parent,"span",yes(valid)+" "+tag(r.raw),valid?"ok strong":"bad strong");
    if(r.error) add(value,"small"," · 无有效输出");
    else if(r.selected!==r.raw) add(value,"small"," → "+tag(r.selected));
    else if(r.ok&&!valid) add(value,"small"," · 严格未过");
  }
  function row(q,n) {
    const a=q.answers[left][n],b=q.answers.full[n];
    const parent=add(results,"section");
    const scores=add(parent,"div",undefined,"scoregrid");
    add(scores,"b",names[n]);
    response(scores,a);response(scores,b);
    const details=add(parent,"details");
    add(details,"summary",n==="index"?"核对本机查询结果":"看提示、判分和原始输出");
    if(models[n]) {
      const m=models[n];
      add(details,"p",m.repo+" · "+m.file,"code");
      add(details,"p","版本 "+m.revision+" · 权重 SHA-256  "+m.sha256,"code");
    }
    proof(details,q,n,left,a);
    proof(details,q,n,"full",b);
  }
  function select(position,scroll=false) {
    if(position<0||position>=visible.length) return;
    index=position;
    const {q,keys}=visible[index];
    Array.from(list.children).forEach((el,i)=>el.setAttribute("aria-current",i===index?"true":"false"));
    if(scroll)list.children[index].scrollIntoView({block:"nearest"});
    $("previous").disabled=index===0; $("next").disabled=index===visible.length-1;
    const meta=$("meta");meta.replaceChildren();
    for(const text of ["第 "+q.id+" 题",scenes[q.scene],languages[q.lang]]) add(meta,"span",text);
    $("question").textContent=q.text;
    $("target").textContent="预期　"+tag(q.goal)+(q.items.length?"　·　"+ids(q.items):"")+
                             (q.need?"　·　"+needs[q.need]:"");
    const core=q.answers.full.index;
    $("narrative").textContent="1.4 内置选择了"+tag(q.hints.full)+"，严格"+(core.strict?"通过":"未通过")+
      "。"+(keys[0]==="index"?"两侧都只用内置分类器。":
      "有提示时，这个建议会写给五款外部模型。"+(left==="plain"?"左边不给当前问题的建议。":""));
    $("left").textContent=keys[0]==="index"?"1.3 内置":titles[left];
    $("right").textContent=keys[0]==="index"?"1.4 内置":titles.full;
    results.replaceChildren();
    for(const key of keys) row(q,key);
    $("try").href="../ask/index.html#"+q.scene+"?question="+encodeURIComponent(q.text);
  }
  function refresh(stay=true) {
    const old=stay&&visible[index]&&visible[index].q.id;
    const built=$("model").value==="index";
    if(built) $("pair").value="prior";
    $("pair").disabled=built;
    left=$("pair").value;
    $("metric").disabled=left==="baseline";
    if(left==="baseline") $("metric").value="ok";
    metric=$("metric").value;
    active=$("model").value?[$("model").value]:Object.keys(models);
    const phrase=normalize($("search").value);
    const id=/^(?:q|第|#)?\s*([0-9]+)\s*题?$/.exec(phrase);
    visible=[];
    let total=0,before=0,after=0,won=0,lost=0;
    for(const q of questions) {
      if(["scene","lang","goal"].some(k=>$(k).value&&$(k).value!==q[k])) continue;
      if(id?q.id!==Number(id[1]):!normalize([q.text,...q.items].join(" ")).includes(phrase)) continue;
      const keys=active.filter(n=>passFilter(q,n));
      if(!keys.length)continue;
      for(const n of keys) {
        const a=original(q,n),b=number(q,n);
        total++; before+=Number(a);after+=Number(b);
        if(a&&!b)lost++;
        if(!a&&b)won++;
      }
      visible.push({q,keys});
    }
    $("deck").hidden=!total;
    $("count").textContent=!total?"未找到符合条件的答卷。可以取消部分筛选。":
      visible.length+" 题 · "+total+" 组对应答卷　"+(metric==="ok"?"可比":"严格")+
      "通过 "+before+" → "+after+"　改对 "+won+"　退步 "+lost;
    list.replaceChildren();
    for(const [i,{q,keys}] of visible.entries()) {
      const item=add(list,"button");
      add(item,"small","#"+q.id+"　"+tag(q.goal)+"　右侧 "+keys.filter(k=>number(q,k)).length+"/"+keys.length);
      add(item,"span",q.text,"q");
      item.onclick=()=>select(i);
    }
    if(!total) {
      results.replaceChildren();$("try").href="../ask/index.html";$("question").textContent="";
      index=0;return;
    }
    select(Math.max(0,visible.findIndex(({q})=>q.id===old)));
    if(list.children[index]) list.scrollTop=Number(list.children[index].offsetTop||0)-Number(list.offsetTop||0);
  }
  function reset() {
    for(const k of fields) $(k).value="";
    $("metric").value="strict";$("pair").value="plain";
    $("search").value="";refresh(false);
  }
  for(const [id,items] of Object.entries(filters)) {
    for(const [key,value] of Object.entries(items)) add($(id),"option",value).value=key;
  }
  for(const k of fields)$(k).onchange=()=>refresh();
  $("search").oninput=()=>refresh();
  $("previous").onclick=()=>select(index-1,true);
  $("next").onclick=()=>select(index+1,true);
  $("reset").onclick=reset;
  for(const e of ["baseline","prior","full"])
    add($("fingerprints"),"p",titles[e]+"　"+data.commits[e]);
  add($("fingerprints"),"p","题目 SHA-256　"+data.hash);
  reset();
  const m=/^#Q([0-9]{1,3})$/i.exec(hash);
  if(m&&questions.some(q=>q.id===Number(m[1]))) {
    $("search").value=m[1];refresh(false);
    $("replay").scrollIntoView({block:"start"});
  }
}
compareTransfer(document,JSON.parse(document.getElementById("records").textContent),
                typeof location==="undefined"?"":location.hash);
